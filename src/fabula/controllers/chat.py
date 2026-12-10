import contextlib
from concurrent.futures import ThreadPoolExecutor
import random
import shutil
import threading
import time
from collections.abc import Iterator
from pathlib import Path

from fabula.models.analyst import analyze, summarize
from fabula.models.characters import (VOICE, CLASH, COMPASS, FOR_YOU, HIDES, JOB, LOOKS, MEMORIES, PROFILE, PRONOUNS, ROLE, SEEMS, THOUGHTS, WANTS, Character, CharacterBook,
                                      mentioned, same_person, slug)
from fabula.models.conversation import CHARS_PER_TOKEN, CHARS_PER_TOKEN_MAX, Conversation, Message
from fabula.models.narrator_prompt import LANGUAGE
from fabula.models import condense, creatures, layers, rumors, feelings as feel
from fabula.models.conversation_store import ConversationStore
from fabula.models.llm_client import OllamaClient
from fabula.models.story import Story
from fabula.models.tarot import draw, draw_vision, label, new_decks
from fabula.models import facts
from fabula.models.tarot import is_card_name
from fabula.models import repeats
from fabula.models import revise
from fabula.models.ideas import DEADLINE_SEEDS
from fabula.models import consequences as conseq
from fabula.models import arcs, cast, decisions, elements, memory, offscreen, omens, persona, plots, threads
from fabula.models import plot_types, relics, thoughts, romance, spine, starts, suitors, usage, tidy
from fabula.models.used_names import UsedNames
from fabula.models import premise as central
from fabula.controllers.adventure import Adventure
from fabula.controllers.painting import PROTAGONIST_FILE, PROTAGONIST_LOOKS, Painting
from fabula.controllers.trials import Trials
from fabula.controllers.turn_prompt import (PAST_WINDOW, ALSO_TELL, CLIMAX_TURN_LIMIT, main_plot, step_turns, RECENT_TURNS, PUSH_TURNS, asks_done, ASKS_TO_CLOSE, EARNED_TURNS, STUCK_ASK, STUCK_HELP,
                                            TurnPrompt, is_roleplay)
from fabula.models.world import (player_line, player_aptitudes, APTITUDE_SEP, world_card, face_ages, face_name, new_shape, roll_definers, is_minor, minor_safe, describe_protagonist, suggest_concepts, suggest_names, APTITUDES, DEFINERS, ROMANCE_ROLE, aptitude_lines, aptitudes, card_name, custom_feelings, definers, generate as generate_world, kinds, public_view, scale_rule, titles, wants_romance)
from fabula.models.steps import step_faces, step_goal, mission_index, refresh_goal, repeats_goal, tidy_goal, goal_ok, condition


SUMMARY_CHUNK = 4        # turnos que se resumen de una vez (en 2-3 frases)
RECENT_TURNS_BIG = 16    # con una IA de internet (contexto grande), turnos que el narrador recibe enteros
BIG_HISTORY = 16000      # a partir de este historial (tokens), se usa RECENT_TURNS_BIG
KEEP_MESSAGES = 5        # el mensaje del jugador y los dos turnos anteriores van siempre enteros al narrador
HINT_AFTER = 4           # turnos de una misión sin avanzar (sin contar los de charla) para ofrecer «Pedir pista»
# Al acabar una parte (Miguel, 8 dic): en vez de esperar a que escribas, el narrador abre la escena siguiente con un
# breve «Hasta ahora…». Es lo que recibe en lugar de tu acción; en la partida queda OPENING_SHOWN
# Sin salto de tiempo (Miguel, 10 dic, partida de Aline: acababa de anochecer, iba a pasar la noche preparando los
# adornos con Tomillo, y la escena siguiente empezó ya de día)
OPENING_ASK = ("(El jugador no actúa: abre tú la escena siguiente. Empieza con «Hasta ahora…» y dos o tres frases que "
               "recuerden lo que importa: qué ha logrado el protagonista, qué ha cambiado con quién y qué queda "
               "pendiente. Después, en un párrafo aparte, sigue en el mismo momento y lugar en que acabó la escena: sin "
               "saltar el tiempo (de la noche a la mañana) ni lo que el protagonista iba a hacer o con quién estaba, "
               "salvo que él lo haya dicho. Presenta la situación: dónde estás, quién está y qué pasa, y que alguien "
               "en escena plantee lo que toca ahora. "
               "Termina en un momento que pida reaccionar, sin decidir, hablar ni actuar por el protagonista.)")
OPENING_SHOWN = "(Sigue la historia)"
OPENING_KINDS = ("mision", "suceso", "climax")  # al llegar a estos pasos; no al «Después» ni al final

HINT_PROMPT = """\
Eres el director de una partida de rol. El jugador lleva rato sin avanzar y pide ayuda. Escribe la acción que de \
verdad le lleva a cumplir su objetivo ahora (o le deja a un paso): la más directa y concreta, con el sitio, la \
persona o el objeto que hace falta según el plan del paso. Nada de explorar, mirar alrededor ni preguntar en \
general. Como la escribiría el propio jugador: en primera persona y en presente, una sola frase \
(«Voy a la torre del faro y le pido a Mira la llave del sótano»). Que encaje con lo que ya ha pasado y no \
desvele secretos ni giros. Solo la acción, sin comillas ni explicaciones.
Los hechos mandan sobre el plan: no des por hecho nada que no haya pasado (dónde está cada cosa, quién la tiene, qué \
se ha entregado); si el plan ya no encaja con lo ocurrido, propón lo que de verdad falta.
Objetivo ahora: {goal}
Se cumple si: {check}
Plan de este paso (solo para ti): {plan}
Dónde está: {place}. En escena: {present}. Tema de la escena: {theme}
Hechos: {facts}
Lo último que ha pasado:
{last}
{language}"""
OBSESSION_CHANCE = {"nunca": 0.0, "a veces": 0.25, "siempre": 1.0}  # de que haya un obsesivo secreto
APPEARANCES_TO_CREATE = 2  # turnos distintos en que debe salir un nombre para crearle ficha (evita figurantes)
PENDING_FORGET = 20      # turnos sin volver a salir tras los que se olvida un nombre pendiente
MENTIONED_MAX = 30  # nombrados de pasada que se recuerdan (los últimos)
KNOWN_AFTER = 3  # escenas con un rostro para que su ficha diga lo que quiere y cómo choca contigo
WORLD_CHARS = 5500       # lo que suele ocupar el JSON de un mundo: para enseñar el avance en porcentaje
SLOW_WORLD = ("La IA de este ordenador ha tardado demasiado en crear el mundo. Prueba el modelo Ligero o, mejor, "
              "una IA de internet: pulsa «Cambiar» junto al modelo y elige «En internet, con tu clave».")
PENDING_MAX = 3         # misiones dejadas atrás que se recuerdan (y se reconocen si las consigues luego)
EVENT_TURNS = (1, 2)    # turnos mínimos y máximos de un paso que mueve el mundo (Q3, Q5, Q6): un golpe, no una escena


class ChatController(Trials, Painting, Adventure, TurnPrompt):
    """Coordina la Vista con los modelos: partidas guardadas, sus fichas de personajes y el cliente de Ollama.

    Cada turno tiene dos pasos:
      1. send():         el narrador cuenta lo que pasa (en streaming, para leerlo según se escribe). Lo que recibe
                         se arma en turn_prompt.py (TurnPrompt).
      2. analyze_last(): el analista lee ese turno y Python actualiza las fichas.
    """

    def __init__(self, client: OllamaClient, store: ConversationStore, max_context_tokens: int, stories_dir: Path,
                 painter=None):
        self.client = client  # se reciben desde fuera: en los tests se cambian por otros
        self.store = store
        self.stories_dir = stories_dir
        self.used_names = UsedNames(stories_dir.parent / "nombres_usados.json")  # para no repetirlos entre partidas
        self.recent_starts = stories_dir.parent / "arranques_usados.json"  # tipos de arranque recientes (starts.py)
        self.max_context_tokens = max_context_tokens  # el de Ollama; con una IA de internet, el suyo (history_tokens)
        self.rng = random.Random()
        self._analysis_lock = threading.Lock()  # dos análisis a la vez escribirían las mismas fichas
        self._summary_thread: threading.Thread | None = None  # el resumen de turnos viejos, tras el análisis
        # la tarjeta gráfica no da para narrar y pintar a la vez: quien la use, la coge entera
        self._gpu_lock = threading.Lock()
        self._prejudged: dict = {}  # el árbitro adelantado (trials.prejudge): partida → (lo que lee, respuesta)
        self._prejudge_lock = threading.Lock()
        # la IA de texto quiere la tarjeta: la tanda de retratos se corta antes del siguiente (ver _paint y _text_turn)
        self._text_waiters, self._waiters_lock = 0, threading.Lock()
        self.painter = painter  # pinta una tanda de retratos (image_setup.paint); None si no hay motor de imágenes
        self.world_progress: dict[int, int] = {}  # partida → caracteres que lleva escritos el mundo que se crea
        self.inventing: dict[int, str] = {}  # partida → trama libre que la IA está inventando (antes del mundo)

    def world_status(self, conversation_id: int) -> int | None:
        """Cuánto lleva escrito la IA del mundo que se está creando (caracteres), o None si no se está creando."""
        return self.world_progress.get(conversation_id)

    def plot_status(self, conversation_id: int) -> str | None:
        """La trama libre que la IA está inventando para esta partida, o None si no está en ello."""
        return self.inventing.get(conversation_id)

    def story(self, conversation_id: int) -> Story:
        return Story(self.stories_dir / str(int(conversation_id)))

    # --- partidas ---

    def list_conversations(self) -> list[dict]:
        """Cada partida con su protagonista («nombre») y su tipo de historia («tipo»: «Supervivencia urbana»), para
        el lateral en dos líneas (Miguel, 10 dic). Sin historia elegida, los dos vacíos."""
        items = self.store.list()
        for item in items:
            setup = self.story(item["id"]).load_setup() or {}
            item["nombre"] = setup.get("nombre", "")
            item["tipo"] = plots.kind_label(setup)
        return items

    def create(self) -> Conversation:
        conversation = self.store.create()
        # SQLite reutiliza los números de partidas borradas: si quedó algo de una anterior con este número
        # (p. ej. Windows no dejó borrar una ficha abierta), se limpia para no heredar sus personajes
        self.story(conversation.id).delete()
        return conversation

    def get(self, conversation_id: int) -> Conversation | None:
        return self.store.get(conversation_id)

    def start_story(self, conversation_id: int, setup: dict) -> bool:
        """Guarda lo elegido al empezar (tipo de historia y protagonista). Devuelve False si la partida no existe.
        El mundo se borra: hay que generarlo de nuevo para lo elegido."""
        if not self.store.rename(conversation_id, self._title(setup)):
            return False
        story = self.story(conversation_id)
        setup = minor_safe(setup)
        before = story.load_setup() or {}  # «Cambiar historia»: lo que el jugador ya hizo de su personaje se conserva
        kept = {k: before[k] for k in self.PLAYER_KEYS if not setup.get(k) and before.get(k)}
        story.save_setup(setup | kept | {"mundo": None})
        central.save_base(story.folder, {})  # la historia ha cambiado: hay que repasarla otra vez
        story.characters.clear()  # los rostros pertenecen al mundo, que hay que crear de nuevo
        self._clear_cast_portraits(story)
        return True

    # «Tu personaje» (Miguel, 9 dic: va antes que el mundo). Si cambia algo de lo que el mundo usa, hay que crearlo
    # otra vez; el aspecto, la carta de personalidad y los puntos, no (save_protagonist, save_player)
    PLAYER_KEYS = ("nombre", "pronombres", "edad", "criatura", "personalidad", *DEFINERS, "aspecto", "aptitudes")
    WORLD_PLAYER_KEYS = ("pronombres", "edad", "criatura", *DEFINERS)
    MINOR_STORY_KEYS = ("generos", "trama_matiz", "registro")  # lo que minor_safe cambia y la base ya usó

    # Lo que se puede cambiar en el formulario sin crear otro mundo: cómo se cuenta y cómo se juega, no de qué va
    SOFT_SETTINGS = ("narrador", "intensidad", "ritmo", "mecanicas", "muerte", "imagenes", "estilo_retratos")

    def update_settings(self, conversation_id: int, setup: dict) -> bool:
        """Vuelves al formulario y solo cambias opciones que no tocan el mundo (narrador, retratos…): se
        guardan sin borrar el mundo (ni su base), los rostros ni tu personaje. False si la partida no existe."""
        story = self.story(conversation_id)
        current = story.load_setup()
        if not current or self.store.get(conversation_id) is None:
            return False
        new = current | {k: setup[k] for k in self.SOFT_SETTINGS if k in setup}
        story.save_setup(minor_safe(new))
        return True

    VOICE_DEFAULTS = {"narrador": "clásico", "intensidad": "media", "ritmo": "equilibrado"}

    def usage(self, conversation_id: int) -> list[dict]:
        """La media de lo que tarda y gasta cada tipo de llamada a la IA en esta partida (usage.py)."""
        return usage.view(self.story(conversation_id).folder / "consumo.json")

    def voice_settings(self, conversation_id: int) -> dict:
        """Cómo se cuenta la partida ahora (narrador, intensidad, ritmo), para cambiarlo en mitad de la partida.
        «menor»: con protagonista menor, la intensidad no pasa de media."""
        setup = self.story(conversation_id).load_setup() or {}
        now = {k: setup.get(k) or v for k, v in self.VOICE_DEFAULTS.items()}
        return now | {"menor": is_minor(setup)}

    @staticmethod
    def _title(setup: dict) -> str:
        """«Aria · Misterio / Años 20»; sin protagonista todavía, solo el tipo de historia."""
        kinds = " / ".join(setup.get("generos", []) + setup.get("ambientacion", []))
        return f"{setup['nombre']} · {kinds}" if setup.get("nombre") else kinds or "Nueva historia"

    def save_protagonist(self, conversation_id: int, name: str, pronouns: str, who: str, age: str = "",
                         personality: str = "", creature: str = "") -> bool:
        """El paso «Tu personaje», antes que el mundo (Miguel, 9 dic): nombre, pronombres, edad y cómo es. Si ya había
        mundo y cambia algo que él usa (WORLD_PLAYER_KEYS), se borra: hay que crearlo otra vez con tu personaje.
        False si la partida no existe o no tiene historia elegida."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if not setup or self.store.get(conversation_id) is None:
            return False
        new = setup | {"nombre": " ".join(name.split()), "pronombres": pronouns, "quien": " ".join(who.split()),
                       "personalidad": persona.clean(personality),
                       "criatura": creatures.clean(creature)}  # o humano; también una escrita (Miguel, 9 dic)
        age = " ".join(str(age).split())
        if age:
            new["edad"] = age
        self._save_player_setup(story, setup, minor_safe(new))  # con 14 a 17 años: sin muerte, sin obsesión…
        self.store.rename(conversation_id, self._title(new))
        return True

    def _clear_cast_portraits(self, story) -> None:
        """Fuera los retratos de los rostros (otro mundo); el tuyo se queda: se pinta en «Tu personaje», antes que el
        mundo, y sigue siendo tuyo (si cambia tu descripción, se repinta solo: painting._outdated)."""
        folder = self._portraits_dir(story)
        for path in folder.glob("*") if folder.is_dir() else []:
            if path.name in (PROTAGONIST_FILE, PROTAGONIST_LOOKS):
                continue
            shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)

    def _save_player_setup(self, story, before: dict, after: dict) -> None:
        """Guarda tu personaje; si el mundo ya estaba hecho con otro (otra edad, otro oficio…), se quita con sus
        rostros y retratos, como al cambiar la historia (start_story)."""
        if any(before.get(k) != after.get(k) for k in self.MINOR_STORY_KEYS):  # pasar a 14-17 años cambia la historia
            central.save_base(story.folder, {})
        if before.get("mundo") and any(before.get(k, "") != after.get(k, "") for k in self.WORLD_PLAYER_KEYS):
            after = after | {"mundo": None}
            story.characters.clear()
            self._clear_cast_portraits(story)
        story.save_setup(after)

    def _need_model(self) -> None:
        """Para los botones que piden algo a la IA: OSError si aún no hay modelo elegido."""
        if not self.client.model:
            raise OSError("no hay modelo de IA elegido")

    def describe_protagonist(self, conversation_id: int) -> str | None:
        """Propone el aspecto del protagonista según la ambientación y su ficha. None si la partida no existe.
        Lanza OSError si la IA falla."""
        setup = self.story(conversation_id).load_setup()
        if not setup:
            return None
        self._need_model()
        with self._text_turn():  # tras el retrato que se esté pintando
            return describe_protagonist(self.client, setup)

    def draw_story(self, current: dict, only: int = 0, draw: bool = True) -> dict:
        """La tirada de la historia del formulario (3, 5 o 10 cartas según current["duracion"]), o una carta otra vez.
        `current`: las que ya hay ({"carta_1": …}) y los elementos marcados. Devuelve {"cartas": {carta_*: …},
        "tirada": vista con el elemento que trae cada carta, "huecos": las posiciones, "nombre": de la tirada}; las
        cartas viajan con el resto del formulario. Con draw=False no tira: solo pone al día los elementos."""
        cards = {k: v for k, v in current.items() if k.startswith("carta_") or k in ("duracion", "elementos", "elemento_propio", "intensidad")}
        if draw:
            cards |= omens.draw_story(cards, self.rng, only)
        view = omens.spread_view(cards)
        # nueva estructura: el elemento de cada carta lo inventa la IA al crear el mundo; aquí solo se ven los marcados
        marks = elements.spread_marks(cards)
        for card in view:
            key = marks.get(card["n"], "")
            card |= {"elemento": (elements.own(cards) if key == elements.OWN else elements.NAMES.get(key, "")) if key
                     else "", "elegido": bool(key)}
        return {"cartas": {k: v for k, v in cards.items() if k.startswith("carta_")}, "tirada": view,
                "huecos": omens.slots(cards), "nombre": omens.SPREAD_NAMES.get(cards.get("duracion", ""), "")}

    def cast_form(self, fields: list[str], minor: bool = False) -> list[dict]:
        """«Echar las cartas» en el formulario: una carta por cada opción sin tocar, que decide cuál sale."""
        return omens.cast_form([f for f in fields if f in omens.FIELDS], self.rng, minor)

    def roll_definers(self, conversation_id: int, written: dict[str, str]) -> dict | None:
        """«Tirar cartas» en «Tu personaje»: una carta por cada definidor que el jugador no ha escrito, y la IA
        escribe cada uno a partir de su carta. Las cartas se guardan (estado.json) para el resumen y las fichas.
        Devuelve {"tirada": [...], "definidores": {...}}; None si la partida no existe. Lanza OSError si la IA falla."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if not setup:
            return None
        self._need_model()
        state = story.load_state()
        decks = state.get("mazos") or new_decks(self.rng)
        keep = {k: " ".join(str(written.get(k, "")).split()) for k in DEFINERS}
        cards = [{"posicion": k} | draw_vision(decks, self.rng) for k in DEFINERS if not keep[k]]
        if not cards:
            return {"tirada": [], "definidores": keep}
        try:
            with self._text_turn():
                new, readings = roll_definers(self.client, setup, cards, keep, self.rng, central.load_base(story.folder))
        except ValueError:
            new, readings = {}, {}
        for c in cards:
            c["lectura"] = readings.get(c["posicion"], "")
        # las cartas de lo que ya estaba escrito se quedan (el dado de cada frase solo cambia la suya)
        before = {c["posicion"]: c for c in state.get("tirada_personaje", [])}
        drawn = {c["posicion"]: c for c in cards}
        spread = [drawn.get(k) or before[k] for k in DEFINERS if k in drawn or (keep[k] and k in before)]
        story.save_state(state | {"mazos": decks, "tirada_personaje": spread})
        return {"tirada": self._spread_view(spread, setup), "definidores": keep | {k: v for k, v in new.items() if v}}

    def suggest_concepts(self, setup: dict) -> list[str]:
        """Ideas de partida para «¿De qué va tu historia?». Lanza OSError si la IA falla."""
        self._need_model()
        return suggest_concepts(self.client, setup)

    def suggest_names(self, setup: dict, conversation_id: int | None = None) -> list[str]:
        """Nombres para el protagonista según la historia elegida en el formulario; si la partida ya tiene mundo,
        con su estilo de nombres y sin los de sus personajes. Lanza OSError si la IA falla."""
        self._need_model()
        taken = []
        saved = self.story(conversation_id).load_setup() if conversation_id is not None else None
        found = central.load_base(self.story(conversation_id).folder) if saved else {}
        if saved and (saved.get("mundo") or found):  # con mundo, o con su base (va antes que «Tu personaje»)
            setup = saved | {"pronombres": setup.get("pronombres", saved.get("pronombres", ""))}
            if not saved.get("mundo"):
                setup["mundo"] = {k: found.get(k, "") for k in ("nombre", "estilo_nombres")}
            taken = [c.name for c in self.story(conversation_id).characters.all()]
        with self._text_turn():
            return suggest_names(self.client, setup, [*taken, *self.used_names.recent()])

    def create_world(self, conversation_id: int) -> dict | None:
        """Genera (o vuelve a generar, con «Otro mundo») el mundo de la historia a partir de una tirada de cartas nueva.
        Devuelve {"world": markdown sin el secreto, "tirada": [...], "prologo": carta}
        o {"error": ...}; None si la partida no existe o no tiene historia elegida."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if setup is None or self.store.get(conversation_id) is None:
            return None
        result = self._create_world(conversation_id, story, setup)
        if "world" in result:  # con el mundo y tu personaje ya hechos, el esqueleto (spine.py), mientras miras el mundo
            self.plan_spine(conversation_id)
        return result

    def _prepare(self, conversation_id: int, setup: dict) -> tuple[dict, list[str]]:
        """Lo que se decide de la historia antes del mundo y sin tu personaje: la trama (una vez, para que la partida
        no cambie de estructura a mitad), la tirada si falta, los elementos, los textos largos resumidos, las tramas
        libres, el tipo de trama y de romance, los papeles de los rostros y cómo empieza. Devuelve (setup, elementos).
        Lanza OSError/ValueError/TimeoutError si la IA falla."""
        setup["trama"] = plots.detect(setup["generos"], wants_romance(setup))
        if setup.get("elementos_modo") == "tirada" and not omens.spread(setup):  # sin «Hacer tirada»: se tira ahora
            setup |= omens.draw_story(setup, self.rng)
        # los elementos se eligen antes del mundo: algunos (mentor, rival…) dan papel a un rostro
        chosen = elements.choose(setup, self.rng)
        try:
            # ideas largas (pegadas de otro sitio): una llamada corta las resume sin perder nada; el texto entero se guarda
            setup = condense.apply(self.client, setup)
            # las tramas sin plantilla las inventa la IA antes del mundo, que ya se crea con ellas
            if setup["trama"][0] not in plots.PLOTS:  # la principal es libre: tarda, y la página lo dice
                self.inventing[conversation_id] = setup["trama"][0]
            setup["tramas_libres"] = plots.invent(self.client, setup, kinds(setup), scale_rule(setup))
        finally:
            self.inventing.pop(conversation_id, None)
        setup["trama_tipo"] = plot_types.choose(setup["trama"][0], setup, self.rng, chosen_elements=chosen)  # tipo nuevo
        setup.pop("romance_tipo", None)  # tipo de romance nuevo (o el que delate «interés romántico»)
        if wants_romance(setup):
            setup["romance_tipo"] = romance.choose(setup, self.rng)
        setup["papeles"] = plots.deal_roles(setup, chosen, self.rng)  # cada historia, papeles distintos
        # y cómo empieza (starts.py): el que pidió el jugador o uno que encaje, distinto de los últimos
        setup["comienzo_tipo"] = starts.choose(setup, setup["trama"][0], self.rng, starts.recent(self.recent_starts)[-starts.RECENT_AVOID:],
                                               elements=chosen, card=next(iter(omens.spread(setup)), None))
        return setup, chosen

    def prepare_base(self, conversation_id: int) -> dict | None:
        """El primer repaso, antes de «Tu personaje» (Miguel, 9 dic: «input del mundo, check, nombres, input del PJ,
        hacemos la historia»): lo de _prepare y una llamada corta (premise.base) con la idea central, el nombre del
        mundo y su estilo de nombres, sin nada del protagonista. Se guarda en base.json; el mundo se crea después,
        con tu personaje, a partir de ella. Devuelve {"base": vista} o {"error"}; None si la partida no existe."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if setup is None or self.store.get(conversation_id) is None:
            return None
        if not self.client.model:
            return {"error": "Primero elige un modelo de IA."}
        try:
            setup, chosen = self._prepare(conversation_id, setup)
            with self._text_turn():
                found = central.base(self.client, setup, omens.world_spread(setup), chosen, self.used_names.recent())
        except TimeoutError:
            return {"error": SLOW_WORLD}
        except (OSError, ValueError) as e:
            return {"error": SLOW_WORLD if "timed out" in str(e) else f"No se pudo preparar la historia: {e}"}
        start = setup.pop("comienzo_tipo", "")
        story.save_plots(setup.get("tramas_libres") or {})
        if setup.get("mundo"):  # «Otra idea» con un mundo ya hecho: sus papeles y su idea ya no valen
            story.characters.clear()
            self._clear_cast_portraits(story)
        story.save_setup(setup | {"mundo": None})
        central.save_base(story.folder, found | {"comienzo_tipo": start, "elementos": chosen})
        return {"base": central.view(found)}

    def base_view(self, conversation_id: int) -> dict:
        """La base guardada, para enseñarla arriba de «Tu personaje» ({} si no hay)."""
        found = central.load_base(self.story(conversation_id).folder)
        return central.view(found) if found else {}

    def _create_world(self, conversation_id: int, story, setup: dict) -> dict:
        if not self.client.model:
            return {"error": "Primero elige un modelo de IA."}
        decks = new_decks(self.rng)
        self.world_progress[conversation_id] = 0
        found = central.load_base(story.folder)  # el primer repaso (prepare_base); sin él, se prepara ahora
        try:
            if found:
                chosen = list(found.get("elementos") or [])
                setup["comienzo_tipo"] = found.get("comienzo_tipo", "")
            else:
                setup, chosen = self._prepare(conversation_id, setup)
            # una sola tirada (Miguel): el mundo, las amenazas y los rostros salen de la de la historia, que ya ha visto
            spread = omens.world_spread(setup)
            decks["visiones"] = [v for v in decks["visiones"] if v not in {c["carta"] for c in spread}]
            setup["edades_rostros"] = face_ages(setup, self.rng)  # con tu edad ya decidida: dos cerca, uno libre
            shape = new_shape(setup.get("duracion", ""), self.rng, setup)  # y su forma: orden de rostros, revelación
            setup["rotacion"] = shape["rotacion"]
            setup["estructura_ambiente"] = shape.get("estructura_ambiente", "")  # el mundo se crea con ella
            with self._text_turn():  # «Regenerar mundo» mientras se pintan retratos: tras el que esté a medias
                world, faces = generate_world(self.client, setup, spread, used=self.used_names.recent(), seeded=chosen,
                                              on_progress=lambda n: self.world_progress.__setitem__(conversation_id, n),
                                              base=found)
        except TimeoutError:
            return {"error": SLOW_WORLD}
        except (OSError, ValueError) as e:
            return {"error": SLOW_WORLD if "timed out" in str(e) else f"No se pudo crear el mundo: {e}"}
        finally:
            self.world_progress.pop(conversation_id, None)
            self.inventing.pop(conversation_id, None)
        world |= shape | {"comienzo": setup.pop("comienzo_tipo", "")}
        setup.pop("rotacion", None)  # vive en el mundo
        setup.pop("estructura_ambiente", None)
        starts.remember(self.recent_starts, world["comienzo"])
        setup["aptitudes"] = APTITUDE_SEP.join(world["aptitudes"])
        free = rumors.free(setup)
        if free:  # modo libre: ni misión ni meta final; la tirada son rumores (rumors.py)
            world |= {"mision": "", "rostro_mision": "", "objetivo_final": ""}
        story.save_setup(setup | {"mundo": world})
        story.save_plots(setup["tramas_libres"])
        story.characters.clear()  # «Otro mundo»: fuera los rostros del anterior
        self._clear_cast_portraits(story)
        custom = custom_feelings(world)
        # obsesión secreta (se elige en el formulario; idea del motor LW): uno de los rostros, al azar, está obsesionado
        # contigo y lo esconde. Quién es (y si lo hay, con «a veces») solo lo sabe estado.json
        chance = OBSESSION_CHANCE.get(setup.get("obsesion"), OBSESSION_CHANCE["a veces"])
        obsessive = self.rng.choice(faces)["nombre"] if faces and self.rng.random() < chance else ""
        # «Más de un pretendiente» (suitors.py): uno o dos rostros más, además del interés romántico, se sienten atraídos
        loved = next((f["nombre"] for f in faces if f["papel"].endswith(ROMANCE_ROLE[1])), "")
        wooers = suitors.pick(faces, setup, loved, self.rng)
        for face in faces:  # los rostros nacen con su ficha completa
            sections = {ROLE: face["papel"], SEEMS: face.get("aparenta", ""), WANTS: face.get("quiere", ""),
                        HIDES: face.get("oculta", "")}
            if face.get("choque"):
                sections[CLASH] = face["choque"]
            if face.get("brujula"):
                sections[COMPASS] = face["brujula"]
            if face.get("aspecto"):
                sections[LOOKS] = face["aspecto"]
            if face.get("oficio"):
                sections[JOB] = face["oficio"]
            if face.get("habla"):
                sections[VOICE] = face["habla"]
            if face.get("contigo"):
                sections[FOR_YOU] = face["contigo"]
            if face["papel"].endswith(ROMANCE_ROLE[1]) and setup.get("interes_pronombres"):  # los elige el jugador
                sections[PRONOUNS] = setup["interes_pronombres"]
            elif face.get("pronombres"):
                sections[PRONOUNS] = face["pronombres"]
            character = Character(face["nombre"], face.get("quien", ""), sections | {THOUGHTS: "", MEMORIES: ""})
            start = dict(feel.ROMANCE_START if face["papel"].endswith(ROMANCE_ROLE[1]) else feel.START)
            if face["papel"].endswith(ROMANCE_ROLE[1]) and romance.is_main(setup):  # el romance es la trama principal
                start["atracción"] = romance.MAIN_START
            if face["nombre"] in wooers:
                start["atracción"] = suitors.START
            if face["nombre"] == obsessive:
                start["obsesión"] = 1.0
            character.set_feelings(start | {name: feel.CUSTOM_START for name, _ in custom})
            story.characters.save(character)
        # una carta boca abajo por cada paso de la aventura (menos «Después», que es juego libre); se revelan al llegar
        steps, dealt = self._deal_steps(setup | {"mundo": world}, decks)
        # la Influencia: cartas de Números que el jugador guarda (y ve) entre turnos; en una prueba puede jugarlas
        influence = []  # se empieza sin Influencia: se gana con éxitos totales y misiones cumplidas (Miguel, 7 dic)
        state = {"mazos": decks, "tirada": spread, "cartas_pasos": steps,  # la aventura empieza en el primer paso
                 "influencia": influence, "consecuencias": conseq.empty(),
                 # los elementos de la historia (mentor, traición…), cada uno en un paso y con su carta (elements.py)
                 "elementos": dealt}
        hilos = {threads.OPEN: [], threads.CLOSED: []}
        if free:
            first, rest = rumors.from_spread(spread)
            state["cartas_rumor"] = rest
            if world.get("objetivo"):  # el gancho del arranque, como hilo (en las pruebas se olvidaba a los 6 turnos)
                hilos[threads.OPEN].append(f"(Turno 0) {world['objetivo'].rstrip('. ')}"
                                           + (f", porque {world['motivo'].rstrip('. ')}." if world.get("motivo") else "."))
            rumors.add(state, hilos, first, 0)
        threads.save(story.threads_path, hilos)  # «Otro mundo»: sin los hilos del anterior
        story.save_state(state | ({"obsesivos": [obsessive]} if obsessive else {})
                         | ({"pretendientes": wooers} if wooers else {}))
        self.used_names.add(world["nombre"], *(f["nombre"] for f in faces),
                            *(p.partition(":")[0] for p in world["localizaciones"]))
        return {"world": public_view(world, faces, titles(setup)),
                "mundo": world_card(world, faces, titles(setup)) | {"tipo": plots.story_label(setup)}
                         | ({"rumores": rumors.view(state)} if free else {}),
                "tirada": self._spread_view(spread, setup),
                "historia": self.draw_story(setup, draw=False),  # tu tirada, con el elemento de cada carta
                "prologo": label(steps[0]["carta"], steps[0]["invertida"]) if steps else ""}

    def structure(self, conversation_id: int) -> dict | None:
        """Cómo está montada la historia, para depurar (Miguel; en el paso Mundo, bajo spoiler): partes y su carta de
        acto, cada paso con su tipo, carta, rostro y elementos, los papeles, el secreto y la meta. None sin mundo."""
        story = self.story(conversation_id)
        setup = story.load_setup() or {}
        world = setup.get("mundo")
        if not world:
            return None
        state = story.load_state()
        steps, kinds = self._steps(setup, state), self._kinds(setup)
        cards = state.get("cartas_pasos", [])
        faces = step_faces(world, setup.get("duracion", ""))
        face_names = {key: face_name(world, plots.main(setup)["roles"], key) for key in set(faces.values())}
        dealt = state.get("elementos", [])
        rows, part = [], 1
        for i, (title, _) in enumerate(steps):
            kind = kinds[i] if i < len(kinds) else ""
            if kind == "suceso" and i:
                part += 1
            rows.append({"n": i + 1, "titulo": title, "tipo": kind, "parte": part,
                         "carta": label(cards[i]["carta"], cards[i]["invertida"]) if i < len(cards) else "",
                         "rostro": face_names.get(faces.get(i, ""), ""),
                         "elementos": [elements.name(e) or e["clave"] for e in dealt if e["paso"] == i],
                         "objetivo": self._step_goal(setup, state, steps, i),
                         "momento": state.get("momentos", {}).get(str(i), ""),
                         "actual": i == state.get("paso", 0)})
        return {"pasos": rows, "actos": [omens.act_card(setup, n) for n in (1, 2, 4)],
                "papeles": world.get("rostros", []), "objetivo_final": world.get("objetivo_final", ""),
                "idea_central": world.get("idea_central", ""), "secreto": world.get("secreto", ""), "amenaza_acecho": world.get("amenaza_acecho", ""),
                "revelacion": f"{world.get('revelacion', '') or 'de la trama'}, tras la mini-misión "
                              f"{world.get('revelacion_en', '') or 'de la mitad'} del acto II",
                "partes": state.get("partes", {}),
                "estructura_ambiente": world.get("estructura_ambiente", ""),
                "trama_tipo": plot_types.name(plots.of(setup)[0], setup.get("trama_tipo", "")),
                "romance": romance.TYPES.get(setup.get("romance_tipo", ""), {}).get("nombre", "")}

    def player_sheet(self, conversation_id: int) -> dict | None:
        """«Tu personaje», antes que el mundo: aptitudes (un punto en cada una hasta que las repartas), tus dos
        frases y tu aspecto. None si la partida no existe o no tiene historia elegida."""
        setup = self.story(conversation_id).load_setup()
        if not setup or self.store.get(conversation_id) is None:
            return None
        return self._player_sheet(setup)

    @staticmethod
    def _player_sheet(setup: dict) -> dict:
        """Tus aptitudes (en partida, las del mundo, que suben al mejorar), tus dos frases y tu aspecto."""
        return {"aptitudes": aptitudes(setup.get("mundo")) or aptitudes({"aptitudes": player_aptitudes(setup)}),
                "definidores": definers(setup), "escritos": definers(setup), "aspecto": setup.get("aspecto", "")}

    def save_player(self, conversation_id: int, points: list[int], notes: list[str], defs: dict[str, str]) -> bool:
        """Guarda tu ficha en «Tu personaje»: reparto de las aptitudes (se corrige si no suma 4), su descripción, el
        aspecto y tus dos frases (una vacía se queda vacía). Si ya había mundo y cambian tus frases, se borra
        (_save_player_setup); los puntos y el aspecto no lo tocan. False si la partida no existe."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if not setup or self.store.get(conversation_id) is None:
            return False
        lines = aptitude_lines(points, notes)
        new = setup | {"aptitudes": APTITUDE_SEP.join(lines)}  # lo que no llega se queda como estaba
        new |= {k: " ".join(str(defs[k]).split()) for k in (*DEFINERS, "aspecto") if k in defs}
        if new.get("mundo"):
            new["mundo"] = new["mundo"] | {"aptitudes": lines}
        self._save_player_setup(story, setup, new)
        return True

    @staticmethod
    def _spread_view(spread: list[dict], setup: dict) -> list[dict]:
        names = titles(setup) | DEFINERS  # la tirada del personaje: «Lo que eres» y «Lo que te pesa»
        return [{"posicion": c["posicion"], "titulo": names.get(c["posicion"], c["posicion"]),
                 "carta": card_name(c),  # sin palabras clave: se ve cómo la leyó la IA (o, si no lo dijo, su sentido)
                 # la tirada de la historia: su elemento no se enseña aquí, se destapa al entrar en el relato
                 "lectura": (c.get("lectura") if "n" not in c else "")
                 or label(c["carta"], c["invertida"]).partition(" — ")[2]} for c in spread]

    @staticmethod
    def _card_name(cards: list[dict], i: int) -> str:
        return (cards[i]["carta"] + (", invertida" if cards[i]["invertida"] else "")) if i < len(cards) else ""

    @staticmethod
    def _played_line(setup: dict, kinds: list[str], i: int, title: str, card: dict,
                     arriving: list[dict]) -> tuple[str, list[dict]]:
        """El aviso de la carta que entra en juego al llegar al paso `i` (Miguel, 9 dic: no se sacan, se juegan):
        la de tu tirada, con su posición y el elemento que trae, o una del mundo. Devuelve (aviso, elementos dichos)."""
        from fabula.models.tarot import meaning
        shown = (f"*{ChatController._card_name([card], 0)}* — "
                 f"{meaning(card['carta'], card['invertida']).split(';')[0]}")
        missions = [k for k, kind in enumerate(kinds) if kind == "mision"]
        spread = omens.spread(setup)
        k = missions.index(i) if i in missions else -1
        if 0 <= k < len(spread) and spread[k]["carta"] == card["carta"]:
            same = [e for e in arriving if e["carta"] == card["carta"] and e["invertida"] == card["invertida"]]
            # los de la tirada nueva no se nombran aún: se destapan cuando el relato los saca (reveal_line)
            brings = "".join(f" · {elements.side(e)[:1].upper()}{elements.side(e)[1:]}" if e.get("nombre") else
                             f" · Trae {elements.name(e)[0].lower()}{elements.name(e)[1:]}, "
                             f"{'en tu contra' if e['invertida'] else 'a tu favor'}" for e in same)
            return (f"**Entra en juego tu carta {spread[k]['n']} ({spread[k]['posicion']}) · {title}** · "
                    f"{shown}{brings}"), same
        if (i < len(kinds) and kinds[i] == "climax" and spread and spread[-1]["carta"] == card["carta"]
                and spread[-1]["invertida"] == card["invertida"]):  # el clímax vuelve a leer la carta final
            return f"**Vuelve tu carta {spread[-1]['n']} ({spread[-1]['posicion']}) · {title}** · {shown}", []
        return f"**El mundo juega una carta · {title}** · {shown}", []

    def _played_spread(self, setup: dict, state: dict, spoilers: bool) -> dict | None:
        """Tu tirada en «Tú y el mundo» (Miguel, 9 dic): las jugadas boca arriba, la de ahora destacada y las que
        faltan boca abajo (salvo con spoilers). None sin tirada o en modo libre."""
        cards = omens.spread(setup)
        if not cards or rumors.free(setup):
            return None
        missions = [k for k, kind in enumerate(self._kinds(setup)) if kind == "mision"]
        step = state.get("paso", 0)
        played = [c["n"] for k, c in enumerate(cards) if k < len(missions) and missions[k] < step]
        now = next((c["n"] for k, c in enumerate(cards) if k < len(missions) and missions[k] == step), 0)
        dealt = {e["n"]: e for e in state.get("elementos", []) if e.get("n")} or \
            {e["n"]: e for e in elements.from_spread(cards, elements.marked(setup), setup.get("duracion", ""),
                                                     elements.own(setup))}
        told = state.get("contado", [])

        def shown(e: dict) -> str:  # los de la tirada nueva, solo cuando el relato ya los ha sacado
            if e.get("nombre") and not (spoilers or e.get("rostro") or elements.tell_key(e) in told):
                return ""
            return elements.name(e)
        view = [c | {"elemento": shown(dealt[c["n"]]) if c["n"] in dealt else ""}
                for c in omens.spread_view(setup) if spoilers or c["n"] in played or c["n"] == now]
        return {"cartas": view, "huecos": omens.slots(setup), "jugadas": played, "ahora": now,
                "duracion": setup.get("duracion") or "media"}

    def _step_cards(self, setup: dict, state: dict, spoilers: bool) -> list[dict]:
        """Las cartas de los pasos para el panel: las de pasos aún no alcanzados, boca abajo (salvo con spoilers)."""
        steps, cards = self._steps(setup), state.get("cartas_pasos", [])
        return [{"titulo": title, "carta": label(c["carta"], c["invertida"])
                 if i <= state.get("paso", 0) or spoilers else ""}
                for i, ((title, _), c) in enumerate(zip(steps, cards))]

    def delete(self, conversation_id: int) -> bool:
        self.story(conversation_id).delete()
        return self.store.delete(conversation_id)

    # «Reiniciar partida» (Miguel): vuelve al prólogo con la misma configuración, el mismo mundo y el mismo personaje.
    # Justo antes del primer turno se guarda una copia de la partida en START_DIR; reiniciar la pone otra vez.
    START_DIR = "inicio"
    RESTART_KEEP = {START_DIR, "imagenes", "consumo.json"}  # los retratos y el consumo no son parte de la historia

    def _save_start(self, story: Story) -> None:
        """La partida tal como está antes del primer turno (mundo, personajes, estado), para «Reiniciar partida»."""
        if not story.folder.is_dir():
            return
        start = story.folder / self.START_DIR
        shutil.rmtree(start, ignore_errors=True)
        start.mkdir()
        for path in story.folder.iterdir():
            if path.name in self.RESTART_KEEP:
                continue
            if path.is_dir():
                shutil.copytree(path, start / path.name)
            else:
                shutil.copy2(path, start / path.name)

    def has_world(self, conversation_id: int) -> bool:
        return bool((self.story(conversation_id).load_setup() or {}).get("mundo"))

    def clear(self, conversation_id: int) -> bool:
        """«Reiniciar partida»: la historia vuelve al prólogo. Se olvida lo jugado (turnos, estado, consecuencias,
        progreso, la memoria del narrador) y se conservan la configuración, el mundo y tu personaje.
        Sin mundo todavía, la partida queda vacía, como antes."""
        if self.store.get(conversation_id) is None:
            return False
        story = self.story(conversation_id)
        setup = story.load_setup()
        if not setup or not setup.get("mundo"):
            story.delete()
            return self.store.clear_messages(conversation_id)
        start = story.folder / self.START_DIR
        if not start.is_dir():  # la copia se guarda justo antes del primer turno: sin ella, aún no se ha jugado nada
            return self.store.clear_messages(conversation_id, keep_title=True)
        for path in story.folder.iterdir():
            if path.name not in self.RESTART_KEEP:
                shutil.rmtree(path) if path.is_dir() else path.unlink()
        for path in start.iterdir():
            if path.is_dir():
                shutil.copytree(path, story.folder / path.name)
            else:
                shutil.copy2(path, story.folder / path.name)
        return self.store.clear_messages(conversation_id, keep_title=True)

    def delete_all(self) -> None:
        for conversation in self.store.list():
            self.story(conversation["id"]).delete()
        self.store.delete_all()

    # --- fichas para el panel de la página ---

    def sheets(self, conversation_id: int, spoilers: bool = False) -> dict | None:
        """Todo lo que el jugador puede consultar de su partida, listo para mostrar.
        Sin spoilers, se tapan lo que ocultan los personajes y el secreto del mundo."""
        if self.store.get(conversation_id) is None:
            return None
        story = self.story(conversation_id)
        setup = story.load_setup() or {}
        state = story.load_state()
        world = dict(setup.get("mundo") or {})
        if world and not spoilers:  # lo que se descubre jugando: el secreto, lo que acecha y a dónde lleva todo
            for key in ("secreto", "amenaza_acecho", "objetivo_final"):
                world.pop(key, None)
        present = set(state.get("presentes", []))
        characters = []
        seen, unknown = state.get("veces_visto", {}), 0
        for c in sorted(story.characters.all(), key=lambda c: (c.name not in present, c.name.lower())):
            role = c.sections.get(ROLE, "")
            # Los rostros nacen con todo escrito (para que el narrador sea coherente), pero su ficha se descubre
            # jugando: sin conocerle, no sale; lo que quiere y cómo choca contigo, tras unas cuantas escenas juntos
            met = spoilers or not role or seen.get(c.name, 0) > 0 or c.name in present
            if not met:
                unknown += 1
                continue
            known = spoilers or not role or seen.get(c.name, 0) >= KNOWN_AFTER
            sheet = {"nombre": c.name, "descripcion": c.description, "en_escena": c.name in present,
                     "oficio": c.sections.get(JOB, ""), "para_ti": c.sections.get(FOR_YOU, ""),
                     # su papel cuenta sus motivos (o su traición): solo con «Ver secretos»; que es tu interés romántico, sí
                     "papel": role if spoilers else (ROMANCE_ROLE[1] if role.endswith(ROMANCE_ROLE[1]) else ""), "aspecto": c.sections.get(LOOKS, ""), "aparenta": c.sections.get(SEEMS, ""), "quiere": c.sections.get(WANTS, "") if known else "",
                     "lazos": c._items(arcs.LINKS), "choque": c.sections.get(CLASH, "") if known else "", "brujula": c.sections.get(COMPASS, "") if known else "", "pronombres": c.sections.get(PRONOUNS, ""), "pensamientos": c.thoughts, "recuerdos": c.memories,
                     "sentimientos": feel.for_panel(c.feelings, self._hidden(setup), spoilers),
                     "retrato": self._portrait_url(conversation_id, story, c)}
            if c.sections.get(PROFILE) and cast.profile(c.sections[PROFILE]):  # boca abajo en la página hasta que la gires
                sheet["perfil"] = {"carta": c.sections[PROFILE], "lectura": cast.profile(c.sections[PROFILE])}
            if spoilers:
                sheet["oculta"] = c.sections.get(HIDES, "")
            if role.endswith(ROMANCE_ROLE[1]) and romance.is_main(setup):  # en una historia de amor, en qué punto estáis
                sheet["vinculo"] = self._bond_stage(setup, state)
            characters.append(sheet)
        player = {k: setup.get(k, "") for k in ("nombre", "pronombres", "edad", "quien", "generos", "ambientacion", "registro", "tono", "intensidad")}
        if setup.get("personalidad") and persona.meaning(setup["personalidad"]):  # tu carta, en tu perfil
            player["personalidad"] = {"carta": persona.clean(setup["personalidad"]),
                                      "lectura": persona.meaning(setup["personalidad"]),
                                      "cambios": state.get("caracter", [])}
        player |= (self._player_sheet(setup) | {"influencia": state.get("influencia", []),
                                                # la aptitud solo con mecánicas: es la carta de más
                                                "especiales": [s | {"aptitud": APTITUDES.get(s["palo"], "")
                                                                    if setup.get("mecanicas") != "no" else ""}
                                                               for s in state.get("especiales", [])],
                                                "consecuencias": self._consequences_view(state),
                                                # las pistas halladas se ven: «Lo que sabes» (en todas las tramas, 9 dic)
                                                "pistas": state.get("halladas", []),
                                                "retrato": self._portrait_url(conversation_id, story, None,
                                                                              self._portraits_dir(story) / PROTAGONIST_FILE),
                                                # pintar o poner tu imagen, solo si se eligió al crear la partida
                                                "pintor": bool(self.painter) and setup.get("imagenes") == "sí",
                                                "imagenes": setup.get("imagenes", "no")}) if setup else {}
        steps = self._steps(setup)
        step = steps[min(state.get("paso", 0), len(steps) - 1)][0] if steps else ""
        return {"protagonista": player if setup else None, "mundo": world or None, "personajes": characters,
                "por_conocer": unknown,
                # nombrados de pasada, aún sin ficha a la vista: solo lo que ha dicho de ellos el relato
                "mencionados": [{"nombre": n, "dicho": d} for n, d in state.get("nombrados", {}).items()
                                if n not in {c["nombre"] for c in characters}],
                "tirada": self._spread_view(state.get("tirada", []), setup), "etiquetas": titles(setup),
                "cartas_pasos": self._step_cards(setup, state, spoilers),
                "tu_tirada": self._played_spread(setup, state, spoilers) if setup.get("mundo") else None,
                "elementos": elements.panel(state.get("elementos", []), state.get("paso", 0),
                                            spoilers, state.get("contado", [])),
                # «Lo que tienes» (Miguel: los elementos son recursos que puedes usar, no tramas)
                "recursos": elements.resources(state.get("elementos", []), state.get("paso", 0),
                                               {c.name: c.sections.get(ROLE, "") for c in story.characters.all()
                                                if c.sections.get(ROLE)}),
                "lugares": self._places(setup, state, spoilers),
                "lugar": state.get("lugar", ""), "paso": step if spoilers else "",
                "objetivo": self._goal_view(setup, state), "objetivo_pendiente": bool(state.get("objetivo_oculto")),
                "reloj": self._clock_view(setup, state),
                "progreso": self._progress_view(setup, state),
                "fin_aventura": bool(state.get("fin_aventura")),
                "objetivo_parte": self._part(setup, state)[1] if spoilers else "",
                "hilos": [threads.text_of(t) for t in threads.load(story.threads_path)[threads.OPEN]],
                "libre": rumors.free(setup), "rumores": rumors.view(state, spoilers) if rumors.free(setup) else [],
                # el plazo que corre, ya contado en el relato (para «En escena»)
                "plazo": "" if (state.get("plazo") or {}).get("nuevo") else (state.get("plazo") or {}).get("texto", ""),
                "decisiones": decisions.panel(state.get("decisiones", [])),
                "diario": self._diary_view(story, state),
                "amenaza": (f"{offscreen.THREAT_WORDS[state['amenaza']]} ({state['amenaza']}/{offscreen.THREAT_SLOTS})"
                            if state.get("amenaza") and spoilers else ""),
                "cronica": story.load_chronicle(), "resumen": story.load_summary()}

    # --- el Diario: lo que recuerda la partida, por prioridades (ver models/memory.py) ---

    @staticmethod
    def _diary_view(story: Story, state: dict) -> dict:
        """Cada sección con sus entradas ({"i": índice para diary_action, "texto"}). Los rumores no salen entre los
        hilos: tienen su apartado (sheets "rumores"), y los que aún no has oído son un secreto (Miguel)."""
        rows = lambda items: [{"i": i, "texto": t} for i, t in enumerate(items)]
        diary, hilos = memory.load(story.diary_path), threads.load(story.threads_path)
        archived = {memory.without_turn(t).lower() for t in diary[memory.ARCHIVE]}
        moments = [{"i": i, "texto": memory.without_turn(t)} for i, t in enumerate(story.load_chronicle())
                   if memory.without_turn(t).lower() not in archived]
        return {"siempre": rows(diary[memory.ALWAYS]), "hilos": [r for r in rows([threads.text_of(t) for t in hilos[threads.OPEN]])
                          if not r["texto"].startswith(rumors.TAG)],
                "cierto": rows(state.get("cierto", [])),  # modo libre: lo que ya no puede contradecirse
                "decisiones": rows([d["texto"] for d in state.get("decisiones", [])]), "momentos": moments[::-1],
                "resumen": rows(story.load_summary()), "archivo": rows([memory.without_turn(t) for t in diary[memory.ARCHIVE]]),
                "resueltos": rows([threads.text_of(t) for t in hilos[threads.CLOSED]])[::-1][:15],
                "llevas": rows(facts.load(state)["llevas"]), "paradero": rows(ChatController._whereabouts(state))}

    @staticmethod
    def _story_items(state: dict) -> list[str]:
        """Los objetos que la tirada ha puesto en juego (elementos de tipo objeto con nombre): si los consigues, son
        objetos clave (relics.py)."""
        return [e["nombre"] for e in state.get("elementos", []) if isinstance(e, dict) and e.get("nombre")
                and "objeto" in (e.get("tipo", ""), e.get("clave", ""))][:4]

    @staticmethod
    def _whereabouts(state: dict) -> list[str]:
        """«Mira: en el puerto», «Brenn: murió»: dónde está cada uno según los hechos (facts.py)."""
        known = facts.load(state)
        return [f"{n}: {p}" for n, p in known["paradero"].items() if not facts.is_dead(known, n)] \
            + [f"{n}: {facts.DEAD}" for n in known["fuera"] if facts.is_dead(known, n)]

    DIARY_ACTIONS = {"siempre": ("añadir", "corregir", "quitar"), "hilos": ("fijar", "corregir", "archivar"),
                     "decisiones": ("corregir",), "momentos": ("fijar", "corregir", "archivar"),
                     "resumen": ("corregir",), "archivo": ("recuperar",), "resueltos": ("recuperar",),
                     "llevas": ("añadir", "corregir", "quitar"), "paradero": ("quitar",),
                     "cierto": ("añadir", "corregir", "quitar")}

    def diary_action(self, conversation_id: int, section: str, index: int, action: str, text: str = "") -> dict | None:
        """Lo que el jugador hace en el Diario: fijar (pasa a «siempre presente»), corregir el texto, archivar (deja
        de enviarse), quitar de lo fijado (al archivo), recuperar del archivo o añadir algo a «siempre presente».
        Devuelve el Diario nuevo, o None si la partida no existe o la acción no vale."""
        if self.store.get(conversation_id) is None or action not in self.DIARY_ACTIONS.get(section, ()):
            return None
        story = self.story(conversation_id)
        text = memory.clean(text)
        if action in ("añadir", "corregir") and not text:
            return None
        if section in ("llevas", "paradero"):
            return self._facts_action(story, section, index, action, text)
        if section == "cierto":
            return self._canon_action(story, index, action, text)
        with self._analysis_lock:  # que no choque con el analista, que también escribe estos archivos
            state, diary, hilos = story.load_state(), memory.load(story.diary_path), threads.load(story.threads_path)
            chronicle, summary = story.load_chronicle(), story.load_summary()
            items = {"siempre": diary[memory.ALWAYS], "hilos": hilos[threads.OPEN],
                     "decisiones": state.get("decisiones", []), "momentos": chronicle, "resumen": summary,
                     "archivo": diary[memory.ARCHIVE], "resueltos": hilos[threads.CLOSED]}[section]
            if action != "añadir" and not 0 <= index < len(items):
                return None
            keep_turn = lambda old: f"(Turno {memory.turn_of(old)}) {text}" if memory.turn_of(old) is not None else text
            # lo que el jugador corrige, añade o recupera manda: la limpieza de «Otra aventura» no lo toca (tidy.py)
            if action in ("añadir", "corregir"):
                tidy.remember_hand(state, text)
            elif action == "recuperar":
                tidy.remember_hand(state, threads.text_of(items[index]) if section == "resueltos" else items[index])
            if action == "añadir":
                diary[memory.ALWAYS].append(text)
            elif action == "corregir" and section == "decisiones":
                items[index]["texto"] = text
            elif action == "corregir":
                items[index] = keep_turn(items[index])
            elif action == "fijar":
                plain = threads.text_of(items[index]) if section == "hilos" else memory.without_turn(items[index])
                diary[memory.ALWAYS].append(plain)
                if section == "hilos":  # fijado, ya no hace falta como hilo
                    items.pop(index)
            elif action == "archivar" and section == "hilos":
                threads.update(hilos, [], [index + 1], state.get("turno", 0))
            elif action == "archivar":  # un momento de la crónica: sigue en ella, pero deja de enviarse
                diary[memory.ARCHIVE].append(items[index])
            elif action == "quitar":
                diary[memory.ARCHIVE].append(items.pop(index))
            elif action == "recuperar" and section == "archivo":
                items.pop(index)
            elif action == "recuperar":  # un hilo resuelto vuelve a estar abierto
                hilos[threads.OPEN].append(items.pop(index))
            memory.save(story.diary_path, diary)
            threads.save(story.threads_path, hilos)
            if section == "momentos":
                story.save_chronicle(chronicle)
            if section == "resumen":
                story.save_summary(summary)
            if section == "decisiones" or action in ("añadir", "corregir", "recuperar"):
                story.save_state(state)
            return self._diary_view(story, state)

    def _canon_action(self, story: Story, index: int, action: str, text: str) -> dict | None:
        """«Lo que es cierto» (modo libre): el jugador añade, corrige o quita un hecho; lo suyo manda."""
        with self._analysis_lock:
            state = story.load_state()
            items = state.setdefault("cierto", [])
            if action == "añadir":
                items.append(text)
            elif not 0 <= index < len(items):
                return None
            elif action == "corregir":
                items[index] = text
            else:
                items.pop(index)
            if action != "quitar":
                tidy.remember_hand(state, text)
            story.save_state(state)
            return self._diary_view(story, state)

    def _facts_action(self, story: Story, section: str, index: int, action: str, text: str) -> dict | None:
        """El Diario sobre los hechos: añadir, corregir o quitar algo de lo que llevas, u olvidar dónde está alguien
        (o que murió, si el analista se equivocó)."""
        with self._analysis_lock:
            state = story.load_state()
            known = facts.load(state)
            if section == "llevas":
                items = known["llevas"]
                if action == "añadir":
                    items.append(text[:80])
                elif not 0 <= index < len(items):
                    return None
                elif action == "corregir":
                    items[index] = text[:80]
                else:
                    items.pop(index)
            else:
                rows = self._whereabouts(state)
                if not 0 <= index < len(rows):
                    return None
                name = rows[index].partition(":")[0]
                known["paradero"].pop(name, None)
                known["fuera"].pop(name, None)
            state["hechos"] = known
            story.save_state(state)
            return self._diary_view(story, state)

    def _places(self, setup: dict, state: dict, spoilers: bool = False) -> list[dict]:
        """Lugares de la misión y los que el narrador ha ido añadiendo, con dónde está y dónde ha estado.
        La misión de un lugar solo se ve cuando la historia ya la ha planteado (Miguel, partida de Mei: el globo de
        «El Caldero» la contaba antes); si no, «por descubrir»."""
        world = setup.get("mundo") or {}
        here = state.get("lugar", "").strip().lower()
        visited = {v.strip().lower() for v in state.get("visitados", [])}
        missions = [k for k, kind in enumerate(self._kinds(setup)) if kind == "mision"]
        step = state.get("paso", 0)
        places = []
        for k, entry in enumerate(world.get("localizaciones", [])):
            name, _, rest = entry.partition(":")
            desc, _, goal = rest.partition("| Objetivo:")
            known = (spoilers or not missions or k < len(missions) and (
                missions[k] < step or missions[k] == step and not state.get("objetivo_oculto")))
            places.append({"nombre": name.strip(), "descripcion": desc.strip(), "objetivo": goal.strip() if known else "",
                           "por_descubrir": bool(goal.strip()) and not known, "mision": True})
        known = {p["nombre"].lower() for p in places}
        places += [{"nombre": v, "descripcion": "", "objetivo": "", "mision": False}
                   for v in state.get("visitados", []) if v.strip().lower() not in known]
        for p in places:
            p["aqui"] = p["nombre"].lower() == here
            p["visitado"] = p["nombre"].lower() in visited
        return places

    @property
    def history_tokens(self) -> int:
        """Lo que se envía al narrador: un cuarto del contexto se reserva para su respuesta. Con una IA de internet
        (api_client.API_CONTEXT_TOKENS) cabe mucho más que con Ollama: más turnos enteros y menos olvidos."""
        size = getattr(self.client, "context_tokens", None)
        return (size if isinstance(size, int) and size > 0 else self.max_context_tokens) * 3 // 4

    @property
    def recent_turns(self) -> int:
        """Turnos que se intentan dar enteros antes de resumirlos: más si el contexto es grande."""
        return RECENT_TURNS_BIG if self.history_tokens >= BIG_HISTORY else RECENT_TURNS

    # --- paso 1: narrar ---

    def send(self, conversation_id: int, text: str, choice: str = "", own_telling: str = "",
             opening: bool = False) -> Iterator[str] | None:
        """Devuelve la narración trozo a trozo, o None si la partida no existe.
        Si hay una prueba resuelta, `choice` es lo elegido en un éxito con complicación («precio» o «retirarse»)
        y `own_telling`, lo que cuenta el jugador de su éxito total («Cuéntalo tú»). `opening`: el narrador abre la
        escena siguiente sin acción del jugador (OPENING_ASK; lo escrito en `text` no cuenta)."""
        conversation = self.store.get(conversation_id)
        if conversation is None:
            return None
        if opening:
            text = OPENING_ASK
        return self._stream(conversation, text, choice, own_telling)

    def _stream(self, conversation: Conversation, text: str, choice: str = "", own_telling: str = "") -> Iterator[str]:
        if not self.client.model:
            yield "*Primero elige un modelo de IA.*"
            return
        self.wait_summary()  # el resumen del turno anterior, si aún no ha acabado
        story = self.story(conversation.id)
        if not conversation.turns():  # el primer turno: la partida tal como empieza, para «Reiniciar partida»
            self._save_start(story)
        state = story.load_state()
        if state.get("terminada"):
            yield "*La historia ha terminado.*"
            return
        if state.get("tejer") is not None:  # la pausa entre partes no se hizo (la página no la pidió): se hace ahora
            self.weave(conversation.id)
            state = story.load_state()
        recent = [m.content for m in conversation.turns() if m.role == "assistant"][-6:]  # para no repetirse
        opening = text == OPENING_ASK
        if not opening and (mismatch := self._mismatch(conversation, story, state, text)):
            state["no_cuadra_ahora"] = mismatch  # solo para este turno (TurnPrompt._scene_message)
        extra, tail, pulse, event = self._narrator_messages(story, state, text, choice, own_telling, recent)
        setup_now = story.load_setup() or {}
        conversation.add("user", text)
        ratio = state.get("car_token") or CHARS_PER_TOKEN
        window = conversation.context_window(self.history_tokens, extra, tail, skip=state.get("resumidos", 0),
                                             keep=KEEP_MESSAGES, chars_per_token=ratio)
        fits = sum(1 for m in window if m.role in ("user", "assistant")) - 1  # turnos anteriores que han cabido…
        if fits >= len(conversation.turns()) - state.get("resumidos", 0) - 1:  # …si no ha quedado ninguno fuera
            fits = None
        reply = []
        try:
            with self._text_turn(), self._measure(story, "narrador"):  # tras el retrato que se esté pintando
                # lo que escribe la IA pasa por repeats.clean_stream: quita el principio si copia el turno anterior,
                # la pregunta de opciones del final y palabras de América, sin que llegue a verse
                for piece in repeats.clean_stream(self.client.stream_chat(window), recent[-1] if recent else ""):
                    reply.append(piece)
                    yield piece
        except OSError as e:  # URLError y los errores de Ollama o de la API son OSError
            yield f"\n\n*No puedo hablar con la IA: {e}*"
            return  # no se guarda nada: así no queda un turno sin respuesta
        self.store.add_message(conversation.id, "user", OPENING_SHOWN if opening else text)
        self.store.add_message(conversation.id, "assistant", "".join(reply))
        state = story.load_state()
        state.pop("no_cuadra", None)  # el juez ya ha servido a este turno
        state.pop("contra_reto", None)  # y lo que dijo el árbitro del reto, también
        # la racha del pulso; una prueba narrada cuenta como tensión, y el prólogo, el giro y el clímax la cortan
        kind = ("tension" if pulse == "prueba_suave" else "respiro" if pulse == "rol"
                else pulse or ("tension" if "resultado" in state.get("prueba", {}) else ""))
        # un turno de charla no cuenta para el tope del paso; en una historia de amor, la escena romántica sí
        state["turno_rol"] = pulse == "rol" and not self._core_scene(setup_now, pulse, text)
        if pulse in ("desenlace", "decide"):  # el juego ya ha escrito cómo se cierra el paso: tras este turno, se pasa
            state["desenlace"] = state.get("paso", 0)
        if "resultado" in state.get("prueba", {}):  # una misión no se cumple en el turno de una prueba fallada (9 dic)
            state["fallo_en"] = (state.get("turno", 0) + 1) if state["prueba"]["resultado"] == "fallo" else None
        last, streak = state.get("pulso") or ["", 0]
        state["pulso"] = [kind, streak + 1 if kind == last else 1] if kind else ["", 0]
        if pulse == "retomar":
            state["retomado"] = state.get("turno", 0) + 1
        if pulse == "dilema":  # una vez por misión
            state["dilema_paso"] = [state.get("aventura", 1), state.get("paso", 0)]
        if "resultado" in state.get("prueba", {}):  # la prueba ya está narrada
            state.pop("prueba")
        if state.get("final"):  # el final dramático ya está contado: la partida se cierra
            state["terminada"] = True
        if event == "rumor" and (rumor := rumors.to_hear(state)):  # modo libre: el rumor ya ha llegado a la historia
            rumors.heard(state, rumor, state.get("turno", 0) + 1, "".join(reply))
        if event == "cierre":  # «Cerrar la historia»: tras el desenlace y el clímax, el epílogo (y se cierra)
            state["cierre"] = state.get("cierre", 0) + 1
            if state["cierre"] >= len(rumors.CLOSE_LINES):
                state.pop("cierre")
                state["final"] = "epilogo"
        state.pop("nota_ahora", None)  # la nota del jugador ya ha mandado en este turno (sigue fijada en el Diario)
        if event == "plazo":  # el plazo ya ha llegado y está narrado
            state.pop("plazo", None)
        elif state.get("plazo", {}).get("nuevo") and (facts.mentions("".join(reply), state["plazo"]["texto"])
                                                      or state.get("turno", 0) + 1 - state["plazo"]["turno"] >= 2):
            state["plazo"].pop("nuevo")  # el narrador ya lo ha presentado (si no, se le vuelve a pedir)
        if event == "reto":  # el obstáculo de la misión ya está en escena: el árbitro lo sabe (trials.judge)
            state["reto"] = {"paso": state.get("paso", 0), "texto": state.get("objetivo", ""), "superado": False,
                            "turno": state.get("turno", 0) + 1}
        if event == "pasado":  # «Lo que te pesa» ya ha vuelto: afrontarlo en los próximos turnos da Influencia
            state["pasado"] = {"turno": state.get("turno", 0) + 1, "abierto": True}
        if event == "tentacion":  # «Lo que buscas» ya se ha puesto a prueba en esta parte
            state["tentado"] = self._seek_part(setup_now, state)
        if event == "oposicion":  # lo que amenaza ya ha actuado en esta misión
            state["opuesto"] = state.get("paso", 0)
        if event == "movimiento":  # el narrador ya ha contado que el rostro movió ficha
            state["movimientos"][-1]["contado"] = True
        if event == "eco" and (echo := self._echo(setup_now, state)):  # la decisión que volvía ya está narrada
            echo["vuelto"] = True
            state["eco_aviso"] = decisions.reveal_line(echo)
        state["cabian"] = fits  # para que el resumen alcance a lo que se ha quedado fuera (_summarize_old_turns)
        if measured := self._calibrate(window):
            state["car_token"] = measured
        story.save_state(state)

    @staticmethod
    def _past_open(setup: dict, state: dict, turn: int) -> str:
        """«Lo que te pesa» si acaba de volver (TurnPrompt._past_line) y aún cuenta afrontarlo en `turn`; si no, ""."""
        past = state.get("pasado") or {}
        if not past.get("abierto") or not 1 <= turn - past.get("turno", turn) <= PAST_WINDOW:
            return ""
        return definers(setup).get("pesa", "")

    def _face_past(self, setup: dict, state: dict, turn: int, faced: bool) -> str:
        """Si el jugador afronta su pasado cuando vuelve, gana una carta de Influencia (con mecánicas). Se cierra al
        afrontarlo o al pasar PAST_WINDOW turnos. Devuelve el aviso del chat o ""."""
        past = state.get("pasado") or {}
        if not self._past_open(setup, state, turn):
            if past.get("abierto") and turn - past.get("turno", turn) > PAST_WINDOW:
                past["abierto"] = False
            return ""
        if not faced:
            return ""
        past["abierto"] = False
        gained = self._gain_influence(state) if setup.get("mecanicas") != "no" else ""
        return gained.replace("Ganas", "Afrontas tu pasado: ganas", 1) if gained else ""

    def _calibrate(self, window: list[Message]) -> float | None:
        """Caracteres por token del último envío al narrador, según lo que contó la IA (Ollama o la API), entre
        3 y CHARS_PER_TOKEN_MAX. Con 3 fijos, Gemma creía llena una ventana medio vacía (tanda 3: 4.400 tokens
        de 8.192) y el narrador acababa sin ver ni su turno anterior. None si la IA no lo dice."""
        used = getattr(self.client, "last_usage", None)
        tokens = used.get("contexto") if isinstance(used, dict) else None
        if not isinstance(tokens, int) or tokens <= 0:
            return None
        chars = sum(len(m.content) for m in window)
        return round(min(CHARS_PER_TOKEN_MAX, max(CHARS_PER_TOKEN, chars / tokens)), 2)

    # --- llamadas a la IA de texto: medir y esperar a la tarjeta (retratos en painting.py, pruebas en trials.py) ---

    @contextlib.contextmanager
    def _measure(self, story: Story, kind: str):
        """Apunta cuánto ha tardado una llamada a la IA y cuántos tokens ha usado (usage.py), si ha ido bien.
        Va dentro de _text_turn: no cuenta la espera a que termine un retrato."""
        start = time.monotonic()
        yield
        try:
            usage.record(story.folder / "consumo.json", kind, time.monotonic() - start,
                         getattr(self.client, "last_usage", None))
        except OSError:
            pass  # medir nunca rompe la partida

    @contextlib.contextmanager
    def _text_turn(self):
        """La tarjeta para la IA de texto: avisa a la tanda de retratos para que se corte tras el que está pintando
        (antes se esperaba la tanda entera, y con el motor atascado la partida parecía colgada) y la coge.
        Con la IA de texto en internet (DeepSeek, Infomaniak…) no hace falta la tarjeta: no espera a nadie (antes
        esperaba a la tanda de retratos y DeepSeek se quedaba «pillado»)."""
        if getattr(self.client, "remote", None):
            yield
            return
        with self._waiters_lock:
            self._text_waiters += 1
        acquired = False
        try:
            self._gpu_lock.acquire()
            acquired = True
        finally:
            with self._waiters_lock:
                self._text_waiters -= 1
        try:
            yield
        finally:
            if acquired:
                self._gpu_lock.release()

    def _text_wants_gpu(self) -> bool:
        return self._text_waiters > 0


    # --- paso 2: analizar y actualizar las fichas ---

    def analyze_last(self, conversation_id: int) -> dict | None:
        """Analiza el último turno y actualiza las fichas. Devuelve los mensajes nuevos para el jugador
        (pensamiento, personajes nuevos), o None si la partida no existe."""
        conversation = self.store.get(conversation_id)
        if conversation is None:
            return None
        turns = conversation.turns()
        story = self.story(conversation_id)
        with self._analysis_lock, self._text_turn():
            # si la narración falló no se guardó nada: no hay turno nuevo y no se vuelve a analizar el anterior
            if len(turns) < 2 or turns[-1].role != "assistant" or story.load_state().get("analizados") == len(turns):
                return {"messages": []}
            narration = turns[-1].content
            label = f"Turno {story.load_state().get('turno', 0) + 1}"
            before = turns[-3].content if len(turns) >= 3 and turns[-3].role == "assistant" else ""
            # la revisión y el analista van a la vez (Miguel, 7 dic con la IA de internet; 9 dic también con Ollama, que
            # arranca con dos llamadas a la vez: ollama_setup.PARALLEL). El analista lee el turno sin los arreglos
            # (cambian palabras sueltas). Con un Ollama de una sola llamada, la segunda espera: tarda lo mismo que antes
            with ThreadPoolExecutor(1) as pool:
                revised = pool.submit(self._revise, conversation_id, story, narration, label, turns[-2].content, before)
                result = self._update_story(conversation_id, story, turns[-2].content, narration, len(turns))
                fixed = revised.result()
            if fixed != narration:  # la página cambia el turno por el corregido
                result["corregido"] = fixed
        # el resumen de los turnos viejos, sin que el jugador lo espere (auditoría, 9 dic): mientras escribe
        self._summary_thread = threading.Thread(target=self._summarize_later, args=(story, turns), daemon=True)
        self._summary_thread.start()
        return result

    def _summarize_later(self, story: Story, turns: list[Message]) -> None:
        with self._analysis_lock, self._text_turn():
            self._summarize_old_turns(story, turns)

    def wait_summary(self) -> None:
        """Espera al resumen que se esté haciendo (el narrador lo quiere al día; con Ollama, además, comparten tarjeta)."""
        if self._summary_thread is not None:
            self._summary_thread.join()

    def note(self, conversation_id: int, text: str) -> dict | None:
        """«Nota al narrador»: el jugador corrige algo que se le ha ido a la historia. La nota queda fijada en el
        Diario («Siempre presente»), el siguiente turno la obedece antes que nada (state "nota_ahora") y el último
        turno se arregla donde choca con ella. Devuelve {"corregido": texto nuevo o None, "nota": la nota}."""
        conversation = self.store.get(conversation_id)
        text = memory.clean(text)
        if conversation is None or not text:
            return None
        story = self.story(conversation_id)
        with self._analysis_lock:
            diary = memory.load(story.diary_path)
            if text not in diary[memory.ALWAYS]:
                diary[memory.ALWAYS].insert(0, text)  # la primera: llega aunque haya muchas fijadas
                memory.save(story.diary_path, diary)
            story.save_state(story.load_state() | {"nota_ahora": text})
        turns = conversation.turns()
        last = turns[-1].content if turns and turns[-1].role == "assistant" else ""
        fixed = last
        if last:
            try:
                with self._text_turn(), self._measure(story, "nota"):
                    fixes = revise.correct(self.client, last, text)
            except (OSError, ValueError):
                fixes = []
            fixed = self._apply_fixes(conversation_id, story, last, fixes, f"Nota «{text}»")
        return {"corregido": fixed if fixed != last else None, "nota": text}

    def _revise(self, conversation_id: int, story: Story, narration: str, label: str, player: str = "",
                before: str = "") -> str:
        """La revisión rápida del turno (revise.py): arregla frases sin sentido o mal construidas y guarda el texto
        corregido. Si falla, el turno se queda como estaba."""
        # antes, lo que se arregla sin IA: rayas en los diálogos, «a el», erratas fijas (partidas completas, 9 dic)
        narration = self._apply_fixes(conversation_id, story, narration, revise.polish_fixes(narration), label + " (fijo)")
        try:
            with self._measure(story, "revision"):
                setup, state = story.load_setup() or {}, story.load_state()
                known = [c.name for c in story.characters.all()] + state.get("visitados", [])[-12:] + list(
                    state.get("nombrados", {}))  # gente y sitios con nombre que ya han salido
                known = list(dict.fromkeys(k for k in known if k))
                fixes = revise.review(self.client, narration, player, setup.get("pronombres", ""), before,
                                      known, setup.get("nombre", ""))
        except (OSError, ValueError):
            return narration
        narration = self._apply_fixes(conversation_id, story, narration, fixes, label)
        if layers.extra("borrador"):  # a prueba (8 dic): segundo borrador de los diálogos
            try:
                with self._measure(story, "borrador"):
                    drafted = revise.dialogue_draft(self.client, narration, before, known, setup.get("nombre", ""))
            except (OSError, ValueError):
                return narration
            narration = self._apply_fixes(conversation_id, story, narration, drafted, label + " (borrador)")
        return narration

    def _apply_fixes(self, conversation_id: int, story: Story, text: str, fixes: list, why: str) -> str:
        """Aplica los arreglos {mal, bien} al último turno guardado y apunta el antes y el después en revisiones.md
        (carpeta de la partida), para ver qué arregla. Devuelve el texto, arreglado o no."""
        fixed = revise.apply(text, fixes)
        if fixed != text:
            self.store.replace_last(conversation_id, "assistant", fixed)
            story.folder.mkdir(parents=True, exist_ok=True)
            with (story.folder / "revisiones.md").open("a", encoding="utf-8") as log:
                log.writelines(f"- {why}: «{bad}» → «{good}»\n" for bad, good in fixes)
        return fixed

    def _summarize_old_turns(self, story: Story, turns: list[Message]) -> None:
        """Resume los turnos más antiguos sin resumir cuando ya no caben enteros: si hay más de RECENT_TURNS +
        SUMMARY_CHUNK, o más de los que cupieron en el último turno («cabian», lo apunta _stream). Sin lo segundo,
        con un mundo grande cabían 4-6 turnos y el resumen no empezaba hasta los 10: los de en medio no llegaban al
        narrador ni enteros ni resumidos. Resume SUMMARY_CHUNK turnos de una vez."""
        state = story.load_state()
        done = state.get("resumidos", 0)  # mensajes (jugador + narrador) ya resumidos
        limit = 2 * (self.recent_turns + SUMMARY_CHUNK)
        if state.get("cabian") is not None:
            limit = min(limit, max(2, state["cabian"]))
        if len(turns) - done <= limit:
            return
        chunk = turns[done:done + min(2 * SUMMARY_CHUNK, len(turns) - done - 2)]  # el último turno, siempre entero
        try:
            with self._measure(story, "resumen"):
                story.add_summary(summarize(self.client, chunk, (story.load_setup() or {}).get("nombre", "")))
        except (OSError, ValueError):
            return  # se reintenta en el próximo turno; mientras, esos turnos siguen yendo enteros
        state = story.load_state()  # lo que se haya guardado mientras se resumía (el resumen ya no va en la espera)
        state["resumidos"] = done + len(chunk)
        story.save_state(state)

    def _update_story(self, conversation_id: int, story: Story, player_text: str, narration: str,
                      analyzed: int) -> dict:
        state = story.load_state()
        state["analizados"] = analyzed
        turn = state.get("turno", 0) + 1
        characters = story.characters.all()
        # piensa quien importa en la escena (a quien hablas, quien más sale; el tiempo sin pensar desempata).
        # Solo los que estaban: que se les nombre no basta (no pueden pensar sobre lo que no han presenciado)
        was_there = set(state.get("presentes", []))
        candidates = [c for c in characters if c.name in was_there]
        thinker = thoughts.choose(candidates, player_text, narration, state, turn)
        thought_ask = (thoughts.ask(thinker, state, turn, state.get("veces_visto", {}).get(thinker.name, 0),
                                    is_roleplay(player_text)) if thinker else None)

        setup = story.load_setup() or {}
        places = [p.partition(":")[0].strip() for p in (setup.get("mundo") or {}).get("localizaciones", [])]
        steps = self._steps(setup, state)
        step = state.get("paso", 0)
        open_threads = threads.load(story.threads_path)
        try:
            with self._measure(story, "analista"):
                analysis = analyze(self.client, player_text, narration, thinker.name if thinker else None,
                                   setup.get("nombre", ""), setup.get("pronombres", ""), places,
                                   condition(self._step_goal(setup, state, steps, step)),  # sin el «porque»
                                   feel.BASE + [name for name, _ in custom_feelings(setup.get("mundo"))],
                                   self._goal(setup, state), self._pending_consequence(state),
                                   threads.for_analyst(open_threads), persona.line(setup),
                                   (setup.get("mundo") or {}).get("secreto", ""), facts.for_analyst(facts.load(state)),
                                   [(c.name, c.sections[COMPASS]) for c in characters if c.sections.get(COMPASS)],
                                   [c.name for c in characters if c.sections.get(LOOKS) and c.sections.get(PRONOUNS)],
                                   (state.get("plazo") or {}).get("texto", ""), state.get("momento", ""),
                                   hands="; ".join(f"{o}: {h}" for o, h in facts.load(state)["manos"].items()),
                                   thought=thought_ask,
                                   story_items=self._story_items(state),
                                   to_tell=(telling := ((queue := self._tell_queue(state)) or [("", "")])[0])[1],
                                   past=self._past_open(setup, state, turn),
                                   pending=[p["texto"] for p in state.get("misiones_pendientes") or []],
                                   also_tell=[what for _, what in queue[1:1 + ALSO_TELL]])
        except (OSError, ValueError) as e:  # el turno ya está guardado: solo se pierde la actualización
            return {"messages": [], "error": f"No se pudieron actualizar los personajes: {e}"}

        messages, changed = [], set()
        pending_missions = state.get("misiones_pendientes") or []
        for n in sorted(analysis.pending_done, reverse=True):  # lo que dejaste atrás y ahora consigues (partida de Dario)
            if n <= len(pending_missions):
                messages.append(("note", f"Conseguido, aunque se había quedado pendiente: {pending_missions.pop(n - 1)['texto']}."))
                if setup.get("mecanicas") != "no" and (gained := self._gain_influence(state)):
                    messages.append(("tarot", gained))
        if pending_missions:
            state["misiones_pendientes"] = pending_missions
        else:
            state.pop("misiones_pendientes", None)
        if gained := self._face_past(setup, state, turn, analysis.faced):
            messages.append(("tarot", gained))
        pending = state.pop("consecuencia_pendiente", None)
        slots = state.get("consecuencias") or []
        if pending is not None and pending < len(slots) and slots[pending]:
            # siempre con nombre, y dicho en el chat tras la narración (Miguel, 10 dic: «consecuencia social leve» a secas)
            slots[pending]["texto"] = conseq.name_for(analysis.consequence, slots[pending]["tipo"])
            messages.append(("tarot", f"Consecuencia: {conseq.label(slots[pending])}"))
        if setup.get("nombre"):  # el protagonista nunca tiene ficha de personaje, aunque el analista lo nombre
            analysis.present = [p for p in analysis.present if not same_person(p["nombre"], setup["nombre"])]
        present = self._present_after(analysis, characters, state, turn, story.characters, messages,
                                      f"{player_text}\n{narration}")
        seen = state.setdefault("veces_visto", {})  # cuántos turnos ha salido cada uno: la ficha se descubre jugando
        for c in present:
            seen[c.name] = seen.get(c.name, 0) + 1
        self.used_names.add(*(content.split("**")[1] for role, content in messages if role == "note" and "**" in content))

        if analysis.thought and thinker and any(thinker is c for c in present):  # si se ha ido, no lo vio entero
            tone, text = analysis.thought
            thinker.add_thought(tone, text)
            thoughts.done(state, thought_ask, turn)
            changed.add(thinker.name)
            messages.append(("thought", f"**{thinker.name}** ({tone}) «{text}»"))

        emotions = self._move_feelings(analysis, present, state, setup, changed)
        if suitors.can_insist(setup) and (wooed := self._romance(story, setup, state, player_text)[0]):
            # con romance (con o sin «Más de un pretendiente»): insistir con quien te aprecia le ablanda un poco más cada vez (suitors.py)
            insisted = suitors.insisting(state, wooed)
            suitors.count(state, wooed)
            if (target := CharacterBook.find(wooed, characters)) is not None:
                warmer = suitors.warm(target.feelings, insisted)
                if warmer != target.feelings:
                    target.set_feelings(warmer)
                    changed.add(target.name)
        for who, other, link in analysis.links:  # cómo se llevan entre ellos (no contigo)
            if (a := CharacterBook.find(who, characters)) and (b := CharacterBook.find(other, characters)) \
                    and a is not b and arcs.set_link(a, b.name, link):
                changed.add(a.name)

        free = rumors.free(setup)
        if analysis.new_threads or analysis.closed_threads:
            threads.update(open_threads, analysis.new_threads, analysis.closed_threads, turn)
            threads.save(story.threads_path, open_threads)
        if free and state.get("rumores"):  # modo libre: rumor → encargo (das con quien sabe) → cerrado (rumors.py)
            told = rumors.sync(state, open_threads, [c.name for c in present], turn, f"{player_text} {narration}")
            messages += [("tarot", m) for m in told]
            threads.save(story.threads_path, open_threads)
        # cuántos turnos lleva la escena con lo mismo (en las pruebas con Gemma, 8-10 turnos con la misma exigencia)
        theme = analysis.theme or state.get("tema", "")
        state["tema_turnos"] = (state.get("tema_turnos", 0) + 1
                                if theme and facts.same_item(theme, state.get("tema", "")) else 0)
        state["tema"] = theme
        if aviso := state.pop("eco_aviso", ""):
            messages.append(("tarot", aviso))
        if analysis.clue:
            state["pistas"] = state.get("pistas", 0) + 1
        if telling[0]:  # el gran momento o el elemento del paso: contado, o un intento más (TurnPrompt._force_tell)
            # y lo que venía detrás en la cola, si también ha salido (auditoría, 9 dic: antes, uno por turno)
            now = ([telling[0]] if analysis.told else []) + [queue[n][0] for n in analysis.also_told if n < len(queue)]
            for key in dict.fromkeys(now):
                if key in state.get("contado", []):
                    continue
                state["contado"] = [*state.get("contado", []), key]
                # un elemento de tu tirada ya ha salido en el relato: se destapa (nueva estructura, elements.py)
                messages += [("tarot", elements.reveal_line(e)) for e in state.get("elementos", [])
                             if e.get("nombre") and elements.tell_key(e) == key and not e.get("vuelve")]
            if not analysis.told and self._force_tell(setup, state)[0]:
                tries = state.setdefault("insistido", {})
                tries[telling[0]] = tries.get(telling[0], 0) + 1
        if analysis.decision:
            if not state.get("mazos"):
                state["mazos"] = new_decks(self.rng)
            decisions.add(state.setdefault("decisiones", []), analysis.decision, turn, state["mazos"], self.rng)
        if analysis.character:  # la forma de ser del protagonista cambia con lo que hace (persona.py)
            state["caracter"] = [*state.get("caracter", []), analysis.character][-persona.CHANGES_KEPT:]
            messages.append(("note", f"Tu forma de ser: *{analysis.character}*"))

        if analysis.chronicle:
            story.add_chronicle(f"(Turno {turn}) {analysis.chronicle}")
            for c in present:  # todos los presentes lo vieron; quien pensó guarda además su punto de vista
                view = f" — «{analysis.thought[1]}»" if analysis.thought and c is thinker else ""
                c.add_memory(f"(Turno {turn}) {analysis.chronicle}{view}")
                changed.add(c.name)

        for c in characters:
            if c.name in changed:
                story.characters.save(c)
        state["presentes"] = [c.name for c in present]
        # los hechos (facts.py): lo que llevas, dónde está cada uno y quién ya no está
        canon = lambda name: (c.name if (c := CharacterBook.find(name, characters)) else name)
        special = analysis.special  # objetos clave: relics.py (con o sin mecánicas; la carta de más, solo con ellas)
        # solo si de verdad lo consigues en este turno (partida de Mei: le dio «regulador» porque se lo pidieron
        # arreglar, y el turno siguiente se lo quitó)
        if special and not any(facts.same_item(special[0], g) for g in analysis.gained):
            special = None
        gained = analysis.gained
        state["hechos"] = facts.update(facts.load(state), gained, analysis.lost, state["presentes"],
                                       analysis.place or state.get("lugar", ""),
                                       [(canon(n), to) for n, to in analysis.left], [canon(n) for n in analysis.dead],
                                       [(o, canon(h)) for o, h in analysis.moved], setup.get("nombre", ""))
        # solo los objetos clave llevan aviso (Miguel, 9 dic: «solo objetos clave y Recursos»); lo demás que
        # consigues se apunta en «Lo que llevas» (Diario) para la coherencia, sin aviso
        if special or state.get("especiales"):
            state["especiales"], notes = relics.update(state.get("especiales", []), special,
                                                       state["hechos"]["llevas"], setup.get("mecanicas") != "no")
            messages += [("tarot", n) for n in notes]
        for name in analysis.dead:
            messages.append(("note", f"Ha muerto: **{canon(name)}**"))
        # quien solo se nombra (sin escena): una ficha corta de «mencionado» para el relato; la de verdad, al aparecer
        said = state.get("nombrados", {})
        for name, what in analysis.mentioned:
            if canon(name) not in state["presentes"] + [canon(p["nombre"]) for p in analysis.present] and what:  # un rostro aún oculto, también: es lo que dijo el relato
                said[canon(name)] = what
        for name in state["presentes"] + [p["nombre"] for p in analysis.present]:  # ya en escena: tendrá su ficha
            said.pop(canon(name), None)
        if said or "nombrados" in state:
            state["nombrados"] = dict(list(said.items())[-MENTIONED_MAX:])
        if analysis.clues:
            state["halladas"] = facts.add_clues(state.get("halladas", []), analysis.clues)
        if analysis.deadline and facts.is_deadline(analysis.deadline) and not state.get("plazo") \
                and main_plot(setup) != "cozy":  # el plazo del arranque, que antes se evaporaba (en lo amable, sin prisas)
            state["plazo"] = {"texto": analysis.deadline, "turno": turn}
        if analysis.moment and analysis.moment.lower() not in ("sin datos", "-"):  # el día y la hora: el narrador los recibe y solo avanzan (facts.later_moment)
            state["momento"] = facts.later_moment(state.get("momento", ""), analysis.moment)
        if analysis.objects:
            state["objetos"] = facts.add_objects(state.get("objetos", []), analysis.objects)
        state.setdefault("ultimo_turno_visto", {}).update({c.name: turn for c in present})
        place = analysis.place or state.get("lugar", "")  # turnos en el mismo sitio: para cerrar la escena a tiempo
        # «el taller» y «taller de Greta» son el mismo sitio (con la comparación exacta, la cuenta nunca subía), y
        # volver a uno de los últimos sitios no cuenta como cambiar de escena (taller → cobertizo → taller)
        recent_places = state.get("lugares_recientes", [])
        same = any(place.lower() == p.lower() or facts.same_item(place, p)
                   for p in [state.get("lugar", "")] + recent_places if p)
        state["turnos_lugar"] = state.get("turnos_lugar", 0) + 1 if same else 0
        if place and not any(place.lower() == p.lower() for p in recent_places):
            state["lugares_recientes"] = (recent_places + [place])[-3:]
        if not same:
            state["lugares_recientes"] = [place]
        state["lugar"] = place
        visited = state.setdefault("visitados", [])  # para el panel de lugares
        if analysis.place and analysis.place.lower() not in map(str.lower, visited):
            visited.append(analysis.place)
            del visited[:-30]  # ponytail: los 30 últimos bastan para el panel
        won, change_at = False, len(messages)  # ¿logrado o pasado por tiempo?; dónde van los avisos del cambio de paso
        closed = ""  # «Conseguido: …» o «Se queda sin hacer: …», para el aviso de fin de escena de la página
        if step < len(steps) - 1:  # el último paso («Después») es juego libre: no avanza
            in_step = state.get("turnos_en_paso", 0) + (0 if state.get("turno_rol") else 1)  # charlar no gasta
            kinds = self._kinds(setup)
            kind = kinds[step] if step < len(kinds) else ""
            least, most = ((1, 1) if step == 0 else EVENT_TURNS if kind == "suceso"  # el prólogo dura un turno
                           else step_turns(setup))
            achieved = False
            if self._climax_clock(setup, state) is not None:  # con reloj, el clímax acaba al llenarse
                won = bool(state.pop("climax_resuelto", False))
                closed = state.pop("desenlace", None) == step  # o cuando el juego lo ha decidido (pulso «decide»)
                done = won or closed or in_step >= CLIMAX_TURN_LIMIT
            else:
                # charlar no gasta, pero tampoco puede atascar el paso para siempre (en las pruebas, una partida de
                # mucha charla no avanzaba nunca): contados todos los turnos, se pasa igualmente un poco después
                beaten = (state.get("reto") or {}).get("paso") == step and state["reto"].get("superado")
                # una misión lograda se da por cumplida aunque sea pronto (partida de Sanae, 7 dic: con ritmo
                # tranquilo, el mínimo de 3 turnos dejaba el objetivo colgado después de convencer a Haruki); el
                # mínimo sigue frenando los sucesos y el prólogo
                achieved = (analysis.step_done or beaten) and (in_step >= least or kind == "mision" and in_step >= 1)
                # con la prueba de este turno fallada no se cumple (partidas completas, 9 dic: tres fallos de Empatía
                # y «Conseguido»); superar el reto sí cuenta, que eso es la prueba ganada
                if state.get("fallo_en") == turn and not beaten:
                    achieved = False
                closed = state.pop("desenlace", None) == step  # el desenlace escrito por el juego ya se narró
                if kind == "mision":
                    # sin tope de tiempo (Miguel, 10 dic): se cierra al lograrla o al dejarla atrás (tras su desenlace);
                    # mientras, se cuentan los turnos sin avance para echar una mano y preguntar
                    # (la charla también cuenta: rolear está bien, pero si no avanza se te pregunta; nada se cierra solo)
                    state["atascado"] = 0 if analysis.advanced or achieved else state.get("atascado", 0) + 1
                    done = achieved or closed
                else:
                    done = achieved or closed or in_step >= most or self._step_age(state) >= most + PUSH_TURNS
                # «Conseguido» solo si se ha conseguido: el cierre forzado no lo es si el analista no lo ve hecho
                # (partidas completas, 9 dic: «Conseguido: Localizar a Sara» sin Sara; en el clímax, el cierre vale)
                won = bool(achieved or closed and kind == "climax" and state.get("objetivos_hechos"))
                if kind == "mision" and asks_done(player_text):  # «¿qué falta?, ¿ya está?»: a la segunda, hecho
                    asked = state.get("pide_cierre") or {}
                    times = (asked.get("veces", 0) if asked.get("paso") == step else 0) + 1
                    state["pide_cierre"] = {"paso": step, "veces": times}
                    done = done or times >= ASKS_TO_CLOSE
            if done:
                self._log_step(story, state, setup, steps, kinds, step, turn)
                if (gone := (state.get("objetivo") or self._step_goal(setup, state, steps, step) or "").rstrip(". ")) \
                        and kind == "mision":  # lo logrado (o pasado), para no volver a pedirlo (partida de Sanae)
                    state["objetivos_hechos"] = [*state.get("objetivos_hechos", []), gone][-8:]
                    if not won:  # dejada atrás: queda pendiente y se reconoce si la consigues luego (partida de Dario)
                        state["misiones_pendientes"] = [*(state.get("misiones_pendientes") or []),
                                                        {"texto": condition(gone), "paso": step}][-PENDING_MAX:]
                for key in ("atascado", "dejar_paso", "atasco_preguntado"):
                    state.pop(key, None)
                    if won:  # y quien lo concedió cumple ya, sin condiciones nuevas (TurnPrompt._done_line)
                        state["logrado_hace"] = {"texto": gone, "turno": turn}
                # el punto de ficha, solo si la misión ha costado: una prueba o EARNED_TURNS turnos (Miguel, 10 dic,
                # partida de Aline: tres misiones de un turno, tres puntos); la carta de Influencia, siempre
                earned = bool(state.get("usadas")) or turn - state.get("inicio_paso", turn) + 1 >= EARNED_TURNS
                if kind == "mision" and not earned:
                    state["usadas"] = {}
                if kind == "mision" and achieved and earned and (offer := self._offer_improvement(setup, state)):
                    messages.append(("tarot", offer))  # cumplida (no pasada por tiempo): un punto de ficha
                if kind == "mision" and achieved and setup.get("mecanicas") != "no" \
                        and (gained := self._gain_influence(state)):  # y una carta de Influencia
                    messages.append(("tarot", gained))
                if kind == "mision":  # cada mini-misión que pasa, lo que acecha se acerca, al ritmo de su trama
                    state["amenaza"] = offscreen.advance(state.get("amenaza", 0),
                                                         offscreen.pace(plots.main(setup).get("amenaza", ""),
                                                                        mission_index(kinds, step)))
                # fuera de escena, un rostro mueve ficha (no en la primera mini-misión: ahí aún se están presentando)
                if step + 1 < len(kinds) and kinds[step + 1] == "mision" and mission_index(kinds, step + 1) > 0                         and layers.on("mientras"):
                    faces = [c.name for c in story.characters.all()
                             if c.sections.get(ROLE) and not facts.is_dead(facts.load(state), c.name)]
                    plot = plots.main(setup)  # el rostro de su trama se mueve más (en la venganza, el culpable)
                    key, how = plot.get("mueve") or ("", "")
                    first = face_name(setup.get("mundo") or {}, plot["roles"], key) if key else ""
                    if mover := offscreen.pick_mover(faces, [c.name for c in present], state.get("movimientos", []),
                                                     first):
                        if not state.get("mazos"):
                            state["mazos"] = new_decks(self.rng)
                        entry = offscreen.move(mover, step + 1, state["mazos"], self.rng,
                                               hidden=mover in [c.name for c in present])
                        if mover == first and how:
                            entry["como"] = how
                        state.setdefault("movimientos", []).append(entry)
                        del state["movimientos"][:-offscreen.KEPT_MOVES]
                        messages.append(("tarot", offscreen.reveal_line(entry)))
                state["paso"], in_step = step + 1, 0
                if (step + 1 < len(kinds) and kinds[step + 1] == "mision" and not state.get("plazo")
                        and main_plot(setup) != "cozy"):  # una historia amable va sin plazos (Miguel, 7 dic)
                    seeds = list(plots.main(setup).get("plazos") or DEADLINE_SEEDS)  # los de su trama (Miguel, 9 dic)
                    state["plazo"] = {"texto": seeds[self.rng.randrange(len(seeds))],
                                      "turno": turn + 1, "nuevo": True}
                state["inicio_paso"] = turn + 1
                for healed in conseq.heal(state.get("consecuencias") or [], "leve", turn):  # cambia la escena
                    messages.append(("tarot", f"Se te pasa: {conseq.label(healed)}"))
                if step + 1 == len(steps) - 1 and not state.get("final") and not free:  # fin de la aventura: elige qué sigue
                    state["fin_aventura"] = True
                if step + 1 < len(kinds) and kinds[step + 1] in ("suceso", "climax"):
                    state["tejer"] = step + 1  # se planea en la pausa (weave), tras leer toda la memoria
                n, parts = self._part(setup, state)[0], kinds.count("suceso") + 1
                if arcs.stage(n, parts) == 2 and not state.get("arcos"):  # la última parte: hacia dónde van
                    if not state.get("mazos"):
                        state["mazos"] = new_decks(self.rng)
                    state["arcos"] = {c.name: draw_vision(state["mazos"], self.rng)
                                      for c in story.characters.all() if c.sections.get(ROLE)}
                    steps = self._steps(setup, state)
                cards = state.get("cartas_pasos", [])
                arriving = [e for e in state.get("elementos", [])
                            if e["paso"] == step + 1 and e["clave"] in elements.ELEMENTS]
                if step + 1 < len(cards):  # la carta del paso al que se llega entra en juego (con su elemento)
                    line, merged = self._played_line(setup, kinds, step + 1, steps[step + 1][0], cards[step + 1], arriving)
                    messages.append(("tarot", line))
                    arriving = [e for e in arriving if e not in merged]
                messages += [("tarot", elements.reveal_line(e)) for e in arriving]
            state["turnos_en_paso"] = in_step
        state["turno"] = turn
        # al cambiar de paso, «Tu objetivo ahora» pasa al del paso nuevo (el analista aún miraba el anterior)
        now = state.get("paso", 0)
        kinds_now = self._kinds(setup)
        # en una misión, el objetivo es el del paso y no cambia hasta cumplirlo (Miguel: «me piden varios objetivos
        # y no veo la relación»: antes el analista lo reescribía cada turno con lo que estuvieras haciendo)
        before = state.get("objetivo") or self._goal(setup, state)
        # una vez por mini-misión: al llegar a ella (y, en las partidas empezadas antes, en el siguiente turno)
        mark = [state.get("aventura", 1), now]
        if now < len(kinds_now) and kinds_now[now] == "mision" and now < len(steps) - 1 \
                and state.get("objetivo_revisado") != mark:
            steps = self._refresh_step_goal(conversation_id, story, setup, state, steps, now,
                                            before if now != step else "")
            state["objetivo_revisado"] = mark
        step_now = self._step_goal(setup, state, steps, now) if now < len(steps) else ""
        done_goals = state.get("objetivos_hechos", [])
        first_mission = now < len(kinds_now) and mission_index(kinds_now, now) == 0
        if now < len(kinds_now) and kinds_now[now] == "mision" and (
                " (en " in step_now or (self._mission(setup) and first_mission)
                or (self._mission(setup) and not repeats_goal(self._mission(setup), done_goals))):
            # sin objetivo propio (el encuentro con quien la propone), el objetivo es la misión misma; pero solo si
            # no se ha hecho ya (partidas completas, 9 dic: la misión del mundo volvía en la 3.ª misión y el diagrama
            # de Jorvin salió cinco veces)
            goal = step_now.partition(" (en ")[0] if " (en " in step_now else self._mission(setup)
            state["objetivo"] = tidy_goal(goal, self._names(story, setup))
        elif now < len(kinds_now) and kinds_now[now] == "climax":
            # el clímax persigue la meta final, siempre la misma: el analista no la reescribe (partidas completas,
            # 9 dic: «averiguar cómo presentar la evidencia / el fraude / la verdad al Conde», un objetivo por turno)
            state["objetivo"] = tidy_goal(self._stage_goal(setup, state, now), self._names(story, setup))
        else:
            new = tidy_goal(analysis.goal, self._names(story, setup))  # lo que no es una frase de objetivo no entra
            if now != step and (not goal_ok(new) or (before and facts.same_item(new, before))):
                # paso nuevo (un suceso o el clímax): el objetivo de la misión de antes ya no vale (partida de Sanae,
                # 8 dic: tras cruzar las estelas con Haruki, «La elección» seguía con «Pedirle a Haruki que cruce…»)
                new = tidy_goal(self._stage_goal(setup, state, now), self._names(story, setup))
            state["objetivo"] = new if goal_ok(new) else tidy_goal(self._goal(setup, state), self._names(story, setup))
        # cuántos turnos lleva el mismo objetivo: para no inventar trabas sin fin (TurnPrompt._goal_line) y para que
        # el capítulo del modo libre no corte a mitad (rumors.chapter_due)
        same_goal = facts.same_item(state.get("objetivo", ""), before) if before else False
        state["objetivo_turnos"] = state.get("objetivo_turnos", 0) + 1 if same_goal else 0
        if free and state.get("paso", 0) > 0 and "cierre" not in state and not state.get("final") \
                and rumors.chapter_due(state):  # modo libre: cierre de capítulo
            state["tejer"] = len(self._steps(setup, state)) - 1  # se hace en la pausa (weave → _chapter), tras leer toda la memoria
        if now != step and state.get("objetivo") and now < len(kinds_now) \
                and kinds_now[now] in ("mision", "suceso", "climax"):
            # al cambiar de paso, qué has conseguido; lo que toca ahora, cuando la historia te lo haya planteado
            # (partida de Sanae, 7 dic: «Ahora: …» y la barra lo contaban antes que el relato). El narrador lo plantea
            # en el primer turno de la parte; hasta entonces, «Objetivo actual: por descubrir».
            # «Conseguido» solo si se logró (partida de Sirea: salía también al pasar el paso por tiempo). El aviso
            # va antes que los demás del cambio de paso (lugar, elemento, «Mientras tanto»…), que lo tapaban
            left = before.split(', porque')[0].rstrip('. ')
            done_line = (f"{'Conseguido' if won else 'Queda pendiente'}: {left}."
                         if step < len(kinds_now) and kinds_now[step] == "mision" and left else "")
            if done_line:
                messages.insert(change_at, ("note", done_line))
            closed = done_line
            state["objetivo_oculto"] = True
        elif state.pop("objetivo_oculto", None) and state.get("objetivo"):
            # el turno que acaba de narrarse ya lo planteaba: ahora sí, a la vista; corto, sin el «porque» (Miguel,
            # 8 dic: la frase larga, repetida en el aviso y en la barra, confundía; el porqué, en el globo de la barra)
            messages.insert(change_at, ("note", f"Ahora: {condition(state['objetivo'])}."))
        # las leves se curan solas a los LIGHT_TURNS turnos, si antes no ha cambiado el paso
        # (recibida en el turno t, dura de t a t+LIGHT_TURNS-1 y se cura al terminar ese)
        for healed in conseq.heal(state.get("consecuencias") or [], "leve", turn - conseq.LIGHT_TURNS + 2):
            messages.append(("tarot", f"Se te pasa: {conseq.label(healed)}"))
        story.save_state(state)
        for role, content in messages:  # se guardan para verlos al volver a abrir la partida
            self.store.add_message(conversation_id, role, content)
        return {"messages": [{"role": role, "content": content} for role, content in messages],
                "objetivo": self._goal_view(setup, state), "objetivo_pendiente": bool(state.get("objetivo_oculto")),
                "consecuencias": self._consequences_view(state),
                "influencia": state.get("influencia", []),
                "fin_aventura": bool(state.get("fin_aventura")), "reloj": self._clock_view(setup, state),
                "progreso": self._progress_view(setup, state), "emociones": emotions,
                "tejer": state.get("tejer") is not None, "pista": self._hint_ready(setup, state),
                "mision": self._mission(setup), "mejora": self.improvement(conversation_id),
                # parte nueva: la página pide al narrador que abra la escena (OPENING_ASK) sin esperar al jugador
                # (no al salir del prólogo, Miguel 8 dic: tras un solo turno, «Termina esta parte» no tenía sentido;
                # sigues respondiendo y el narrador plantea la primera misión en el turno siguiente)
                "cerrado": closed, "logrado": bool(won), "atasco": self._stuck_ask(setup, state),
                # la carta de la escena que se cierra: «se ha cumplido» o «queda atrás» (Miguel, 9 dic)
                "carta_cerrada": self._card_name(state.get("cartas_pasos", []), step) if now != step else "",
                "abrir": (now != step and step > 0 and now < len(kinds_now) and kinds_now[now] in OPENING_KINDS and not free
                          and not state.get("fin_aventura") and not state.get("final"))}

    # --- la pausa entre partes: leer toda la memoria y planear lo que viene ---


    # --- tras el clímax: terminar aquí u otra aventura en el mismo mundo ---


    @staticmethod
    def _pending_consequence(state: dict) -> str:
        """«moderada y física» si el turno que se analiza dejó una consecuencia sin nombre; si no, ""."""
        slots, i = state.get("consecuencias") or [], state.get("consecuencia_pendiente")
        return f"{slots[i]['gravedad']} y {slots[i]['tipo']}" if i is not None and i < len(slots) and slots[i] else ""

    def _step_goal(self, setup: dict, state: dict, steps: list, i: int) -> str:
        """Lo que el analista comprueba en el paso i (steps.step_goal); "" en el último («Después»)."""
        if i >= len(steps) - 1:
            return ""
        kinds = self._kinds(setup)
        goal = step_goal(steps[i][0], steps[i][1], kinds[i] if i < len(kinds) else "",
                         state.get("momentos", {}).get(str(i), ""))
        key = (state.get("claves_paso") or {}).get(str(i), {}).get("clave", "")
        if goal and key and i < len(kinds) and kinds[i] == "mision":  # cumplida en cuanto se sepa o se consiga
            # saber dónde está algo no es conseguirlo (partida de Sirea: «los apuntes están en el archivo bajo»
            # cerró «Recuperar los apuntes» en cuanto Íñigo lo dijo)
            goal += (f"; o, si lo que pide es averiguar algo, en cuanto el protagonista descubra esto: {key}. Si pide "
                     "conseguir, recuperar, convencer o hacer algo, saber dónde está o cómo se hace no basta")
        return goal

    def _names(self, story: Story, setup: dict) -> list[str]:
        """Nombres propios de la historia (personajes, protagonista y lugares), para escribir bien los objetivos."""
        places = [p.partition(":")[0].strip() for p in (setup.get("mundo") or {}).get("localizaciones", [])]
        return [c.name for c in story.characters.all()] + [setup.get("nombre", "")] + places

    def _refresh_step_goal(self, conversation_id: int, story: Story, setup: dict, state: dict, steps: list,
                           i: int, before: str) -> list:
        """Al llegar a la mini-misión i, su objetivo al día con lo que ha pasado (steps.refresh_goal): si lo planeado
        al crear la aventura ya se hizo o choca con lo ocurrido, se cambia. Guarda state["objetivos_paso"] y devuelve
        los pasos con el objetivo nuevo. Si la IA falla, se queda el planeado."""
        planned = steps[i][1].partition("Objetivo: ")[2].partition(".")[0].strip()
        conversation = self.store.get(conversation_id)
        last = "\n".join(m.content for m in (conversation.turns() if conversation else [])[-6:])[-3500:]
        told = "\n".join([*story.load_summary()[-4:], *story.load_log()[-6:], last])
        finished = [g for g in [before.split(", porque")[0], *state.get("objetivos_hechos", [])] if g]
        done = list(dict.fromkeys(finished)) + [h for h in state.get("halladas", [])][-3:]
        part = self._kinds(setup)[:i + 1].count("suceso") + 1
        toward = spine.toward_line(self._spine(story, setup), part)  # hacia el hito de esta parte (spine.py)
        try:
            with self._measure(story, "objetivo"):
                fresh = refresh_goal(self.client, self._mission(setup), steps[i][0], planned, told,
                                     facts.summary(facts.load(state), state.get("presentes", [])), done,
                                     self._names(story, setup), toward=toward,
                                     kinds=plots.main(setup).get("objetivos", "")) or {}
        except (OSError, ValueError):
            fresh = {}
        goal = fresh.get("objetivo", "") if isinstance(fresh, dict) else ""
        if goal and repeats_goal(goal, finished):  # el mismo de antes con otras palabras: se queda el planeado
            goal = ""
        if isinstance(fresh, dict) and fresh.get("clave"):  # la respuesta escrita de esta misión (steps.clue_line)
            state.setdefault("claves_paso", {})[str(i)] = {"clave": fresh["clave"], "pistas": fresh.get("pistas", [])}
        if goal and goal.split(", porque")[0].lower() != planned.split(", porque")[0].lower():
            state.setdefault("objetivos_paso", {})[str(i)] = goal
            return self._steps(setup, state)
        return steps

    @staticmethod
    def _mission(setup: dict) -> str:
        """La misión de la aventura (la que se ve en la tarjeta del mundo): a qué sirve el objetivo de ahora."""
        return ((setup.get("mundo") or {}).get("mision") or "").rstrip(". ")

    def _stuck_ask(self, setup: dict, state: dict) -> bool:
        """¿Toca preguntar al jugador si sigue con la misión o la deja atrás? (STUCK_ASK turnos sin avanzar)"""
        i, kinds = state.get("paso", 0), self._kinds(setup)
        return (i < len(kinds) and kinds[i] == "mision" and state.get("atascado", 0) >= STUCK_ASK
                and state.get("dejar_paso") is None and not rumors.free(setup))

    def stuck(self, conversation_id: int) -> bool:
        story = self.story(conversation_id)
        return self._stuck_ask(story.load_setup() or {}, story.load_state())

    def stuck_choice(self, conversation_id: int, keep: bool) -> dict | None:
        """La respuesta del jugador a la misión atascada: seguir (se le vuelve a preguntar si sigue sin avanzar) o
        dejarla atrás (el turno siguiente narra su desenlace y queda pendiente). None si no tocaba preguntar."""
        story = self.story(conversation_id)
        setup, state = story.load_setup() or {}, story.load_state()
        if not self._stuck_ask(setup, state):
            return None
        if keep:
            state["atascado"] = STUCK_HELP
            message = "Sigues con la misión."
        else:
            state["dejar_paso"] = state.get("paso", 0)
            message = "Lo dejas atrás: la escena se cierra y la misión queda pendiente, por si puedes retomarla."
        story.save_state(state)
        self.store.add_message(conversation_id, "note", message)
        return {"mensaje": message, "dejar": not keep}

    def mission(self, conversation_id: int) -> str:
        return self._mission(self.story(conversation_id).load_setup() or {})

    def hint_ready(self, conversation_id: int) -> bool:
        story = self.story(conversation_id)
        return self._hint_ready(story.load_setup() or {}, story.load_state())

    def _hint_ready(self, setup: dict, state: dict) -> bool:
        """¿Se ofrece «Pedir pista»? En una misión, tras HINT_AFTER turnos sin avanzar (charlar no cuenta). En el modo
        libre, «¿Qué podría hacer?», siempre que se esté jugando."""
        if rumors.free(setup):
            return state.get("paso", 0) >= 1 and not state.get("final") and not state.get("terminada")
        kinds = self._kinds(setup)
        i = state.get("paso", 0)
        return bool(kinds) and i < len(kinds) and kinds[i] == "mision" \
            and state.get("turnos_en_paso", 0) >= HINT_AFTER and not state.get("final")

    def hint(self, conversation_id: int) -> dict | None:
        """«Pedir pista»: una acción propuesta para avanzar hacia el objetivo, que el jugador manda o edita (va a su
        caja de escribir; no gasta turno). None si la partida no existe; {"accion"} o {"error"}."""
        conversation = self.store.get(conversation_id)
        if conversation is None:
            return None
        story = self.story(conversation_id)
        setup, state = story.load_setup() or {}, story.load_state()
        steps = self._steps(setup, state)
        if not steps:
            return {"error": "Esta partida no tiene objetivo ahora."}
        if rumors.free(setup):  # modo libre: tres ideas en vez de una acción hacia un objetivo
            hilos = threads.load(story.threads_path)
            try:
                with self._text_turn(), self._measure(story, "pista"):
                    found = rumors.ideas(self.client, self._goal(setup, state),
                                         [threads.text_of(t) for t in hilos[threads.OPEN]][:6], player_line(setup),
                                         state.get("lugar", ""), state.get("presentes", []),
                                         "\n".join(m.content for m in conversation.turns()[-4:])[-2000:])
            except (OSError, ValueError) as e:
                return {"error": f"No se pudieron pedir ideas: {e}"}
            return {"ideas": found} if found else {"error": "La IA no ha propuesto nada."}
        i = min(state.get("paso", 0), len(steps) - 1)
        last = "\n".join(m.content for m in conversation.turns()[-6:])[-3500:]
        prompt = HINT_PROMPT.format(goal=self._goal(setup, state) or "seguir la historia",
                                    check=self._step_goal(setup, state, steps, i) or "-",
                                    plan=f"{steps[i][0]}: {steps[i][1]}"[:900],
                                    present=", ".join(state.get("presentes", [])) or "nadie con nombre",
                                    place=state.get("lugar", "") or "-", theme=state.get("tema", "") or "-",
                                    facts=facts.summary(facts.load(state), state.get("presentes", [])).replace("\n", " "),
                                    last=last or "-", language=LANGUAGE)
        try:
            with self._text_turn(), self._measure(story, "pista"):
                text = "".join(self.client.stream_chat([Message("user", prompt)]))
        except OSError as e:
            return {"error": f"No se pudo pedir la pista: {e}"}
        text = " ".join(text.split()).strip('"«» ')
        return {"accion": text} if text else {"error": "La IA no ha propuesto nada."}

    @staticmethod
    def _goal(setup: dict, state: dict) -> str:
        """Lo que el jugador intenta conseguir ahora: lo que anotó el analista o, al empezar, el objetivo del arranque."""
        return state.get("objetivo") or (setup.get("mundo") or {}).get("objetivo", "").rstrip(".")

    def _stage_goal(self, setup: dict, state: dict, i: int) -> str:
        """El objetivo al llegar a un paso que no es misión: en el clímax, la meta final; si no, el de su parte o,
        sin él, la misión de la aventura."""
        kinds, world = self._kinds(setup), setup.get("mundo") or {}
        final = world.get("objetivo_final", "") if i < len(kinds) and kinds[i] == "climax" else ""
        return (final or self._part(setup, state)[1] or world.get("mision", "")).rstrip(".")

    @classmethod
    def _goal_view(cls, setup: dict, state: dict) -> str:
        """El objetivo que ve el jugador: "" mientras la historia aún no se lo ha planteado (objetivo_oculto)."""
        return "" if state.get("objetivo_oculto") else cls._goal(setup, state)

    def _move_feelings(self, analysis, present: list[Character], state: dict, setup: dict,
                       changed: set) -> dict[str, list[dict]]:
        """Sube o baja los sentimientos de los presentes según el analista; el obsesivo secreto, siempre a más.
        Devuelve los que han cambiado de tramo («le caes bien» → «te aprecia de verdad»), para los bocadillos de la
        página: {nombre: [{"sentimiento", "sube", "oculto"}]}. Los pasitos dentro de un tramo no se avisan."""
        names = feel.BASE + [name for name, _ in custom_feelings(setup.get("mundo"))]
        hidden, emotions = self._hidden(setup), {}
        obsessive = set(state.get("obsesivos", []))
        for c in present:
            signals = next((p["hacia_ti"] for p in analysis.present
                            if CharacterBook.find(p["nombre"], [c]) is not None), {})
            if is_minor(setup):  # con protagonista menor, sin obsesión; atracción, solo su interés romántico (de su edad)
                loved = ROMANCE_ROLE[1] in c.sections.get(ROLE, "") and setup.get("romance") != "no"
                signals = {k: v for k, v in signals.items() if k != "obsesión" and (k != "atracción" or loved)}
            current = c.feelings
            current = {name: current.get(name, feel.START.get(name, feel.CUSTOM_START)) for name in names}
            moved = feel.apply(current, signals, steady={"obsesión"} if c.name in obsessive else set())
            if moved != c.feelings:
                c.set_feelings(moved)
                changed.add(c.name)
            crossed = [{"sentimiento": n, "sube": moved[n] > current[n], "oculto": n in hidden}
                       for n in names if feel.band(moved[n]) != feel.band(current[n])]
            if crossed:
                emotions[c.name] = crossed
        return emotions

    def _present_after(self, analysis, characters: list[Character], state: dict, turn: int,
                       book: CharacterBook, messages: list, text: str = "") -> list[Character]:
        """Quién queda en escena. Los nombres sin ficha esperan en "pendientes" hasta salir en
        APPEARANCES_TO_CREATE turnos distintos; entonces se crea su ficha. Con `text` (lo jugado y lo narrado), quien
        tiene ficha y no estaba solo entra si se le nombra: en la partida de Mira (8 dic), el analista puso a Danea en
        escena tres turnos antes de que llegara."""
        pending = state.setdefault("pendientes", {})
        before = set(state.get("presentes", []))
        present = []
        for seen in analysis.present:
            name = seen["nombre"]
            character = book.find(name, characters)
            if character is None and is_card_name(name):  # una carta no es una persona (partidas completas, 9 dic)
                continue
            if character is None:
                entry = pending.setdefault(slug(name), {"nombre": name, "quien": "", "quiere": "", "turnos": []})
                if not entry.get("perfil"):  # la figura que esperaba es suya; la siguiente persona nueva, otra
                    entry["perfil"] = state.pop("perfil_nuevo", "") or cast.draw(self.rng, self._profiles(state, characters))
                entry["quien"] = seen["quien"] or entry["quien"]
                entry["aspecto"] = seen.get("aspecto") or entry.get("aspecto", "")
                entry["quiere"] = seen["quiere"] or entry["quiere"]
                # el primero que se vio se queda: si el narrador lo cambia luego, el analista no lo sigue
                entry["pronombres"] = entry.get("pronombres") or seen.get("pronombres", "")
                if turn not in entry["turnos"]:
                    entry["turnos"].append(turn)
                if len(entry["turnos"]) < APPEARANCES_TO_CREATE:
                    continue
                character = Character(entry["nombre"], entry["quien"])
                character.sections["Quiere"] = entry["quiere"]
                if entry.get("aspecto"):
                    character.sections[LOOKS] = entry["aspecto"]
                if entry.get("pronombres"):
                    character.sections[PRONOUNS] = entry["pronombres"]
                if entry.get("perfil"):
                    character.sections[PROFILE] = entry["perfil"]
                    character.sections[VOICE] = cast.voice(entry["perfil"])
                character.set_feelings(dict(feel.START))  # los propios de la historia se añaden al moverse
                book.save(character)
                characters.append(character)
                del pending[slug(name)]
                messages.append(("note", f"Nueva ficha: **{character.name}**"
                                         + (f" — {character.description}" if character.description else "")))
            else:  # lo que aún no tenía su ficha (aspecto o pronombres) se apunta
                if text and character.name not in before and not any(
                        mentioned(n, text) for n in {character.name, character.name.split()[0]}):
                    continue  # no estaba y nadie la nombra: el analista se la ha imaginado
                missing = {s: seen.get(k) for s, k in ((LOOKS, "aspecto"), (PRONOUNS, "pronombres"))
                           if seen.get(k) and not character.sections.get(s)}
                if missing:
                    character.sections.update(missing)
                    book.save(character)
            if character not in present:
                present.append(character)
        for key in [k for k, e in pending.items() if turn - e["turnos"][-1] > PENDING_FORGET]:
            del pending[key]  # nombres que salieron una vez y nunca más
        return present
