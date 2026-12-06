import contextlib
import inspect
import random
import shutil
import threading
import time
from collections.abc import Iterator
from pathlib import Path

from fabula.models.analyst import analyze, summarize
from fabula.models.characters import (CLASH, COMPASS, HIDES, LOOKS, MEMORIES, PROFILE, PRONOUNS, ROLE, SEEMS, THOUGHTS, WANTS, Character, CharacterBook,
                                      same_person, slug)
from fabula.models.conversation import Conversation, Message
from fabula.models.narrator_prompt import LANGUAGE
from fabula.models import feelings as feel
from fabula.models.conversation_store import ConversationStore
from fabula.models.llm_client import OllamaClient
from fabula.models.story import Story
from fabula.models.tarot import discard, draw, draw_vision, label, new_decks
from fabula.models import trial
from fabula.models import facts
from fabula.models import consequences as conseq
from fabula.models import arcs, cast, decisions, elements, memory, offscreen, omens, persona, plots, portraits, threads
from fabula.models import plot_types, review, romance, usage
from fabula.models.used_names import UsedNames
from fabula.controllers.turn_prompt import (just_talk, CLIMAX_CLOCK, LOG_SENT, MAX_STEP_TURNS, step_turns, RECENT_TURNS,
                                            SUMMARY_SENT, TurnPrompt)
from fabula.models.world import (world_card, face_name, step_faces, step_goal, new_shape, roll_definers, is_minor, minor_safe, describe_protagonist, suggest_concepts, suggest_names, APTITUDES, generate_next, DEFINERS, POSITIONS, ROMANCE_ROLE, aptitude_lines, aptitudes,
                                 card_name, custom_feelings, definers, generate as generate_world, kinds, public_view, scale_rule, spread_positions, titles, wants_romance, DURATIONS, mission_index, prepare_event)


SUMMARY_CHUNK = 4        # turnos que se resumen de una vez (en 2-3 frases)
MIN_STEP_TURNS = 2       # turnos mínimos en cada paso de la aventura (para que no corra)
HINT_AFTER = 4           # turnos de una misión sin avanzar (sin contar los de charla) para ofrecer «Pedir pista»
HINT_PROMPT = """\
Eres el director de una partida de rol. El jugador lleva rato sin avanzar y pide ayuda. Escribe la acción que de \
verdad le lleva a cumplir su objetivo ahora (o le deja a un paso): la más directa y concreta, con el sitio, la \
persona o el objeto que hace falta según el plan del paso. Nada de explorar, mirar alrededor ni preguntar en \
general. Como la escribiría el propio jugador: en primera persona y en presente, una sola frase \
(«Voy a la torre del faro y le pido a Mira la llave del sótano»). Que encaje con lo que ya ha pasado y no \
desvele secretos ni giros. Solo la acción, sin comillas ni explicaciones.
Objetivo ahora: {goal}
Se cumple si: {check}
Plan de este paso (solo para ti): {plan}
Dónde está: {place}. En escena: {present}. Tema de la escena: {theme}
Lo último que ha pasado:
{last}
{language}"""
INFLUENCE_MAX = 3        # cartas de Influencia: se empieza con estas y no se pasa de aquí
OBSESSION_CHANCE = {"nunca": 0.0, "a veces": 0.25, "siempre": 1.0}  # de que haya un obsesivo secreto
CLIMAX_TURN_LIMIT = 20   # si en estos turnos no se llena el reloj, el clímax termina igualmente (que nunca se atasque)
APPEARANCES_TO_CREATE = 2  # turnos distintos en que debe salir un nombre para crearle ficha (evita figurantes)
PENDING_FORGET = 20      # turnos sin volver a salir tras los que se olvida un nombre pendiente
KNOWN_AFTER = 3  # escenas con un rostro para que su ficha diga lo que quiere y cómo choca contigo
WORLD_CHARS = 5500       # lo que suele ocupar el JSON de un mundo: para enseñar el avance en porcentaje
SLOW_WORLD = ("La IA de este ordenador ha tardado demasiado en crear el mundo. Prueba el modelo Ligero o, mejor, "
              "una IA de internet: pulsa «Cambiar» junto al modelo y elige «En internet, con tu clave».")
PROTAGONIST_FILE = "protagonista.png"  # su retrato (no tiene ficha); ningún personaje se llama así por slug
PORTRAIT_MAX_BYTES = 8 * 1024 * 1024  # retratos que pone el jugador (la página ya los reduce antes de enviarlos)
IMAGE_SIGNATURES = (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"RIFF")  # PNG, JPG, GIF y WEBP (RIFF…WEBP)
EVENT_TURNS = (1, 4)    # turnos mínimos y máximos de un paso que mueve el mundo (Q3, Q5, Q6): un golpe, no una escena


class ChatController(TurnPrompt):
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
        # se reserva un cuarto del contexto para que quepa la respuesta del modelo
        self.history_tokens = max_context_tokens * 3 // 4
        self.rng = random.Random()
        self._analysis_lock = threading.Lock()  # dos análisis a la vez escribirían las mismas fichas
        # la tarjeta gráfica no da para narrar y pintar a la vez: quien la use, la coge entera
        self._gpu_lock = threading.Lock()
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
        return self.store.list()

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
        before = story.load_setup() or {}  # «Cambiar datos»: lo que el jugador ya escribió de su personaje se conserva
        kept = {k: before.get(k, "") for k in (*DEFINERS, "aspecto") if not setup.get(k) and before.get(k)}
        story.save_setup(setup | kept | {"mundo": None})
        story.characters.clear()  # los rostros pertenecen al mundo, que hay que crear de nuevo
        shutil.rmtree(self._portraits_dir(story), ignore_errors=True)
        return True

    # Lo que se puede cambiar en el formulario sin crear otro mundo: cómo se cuenta y cómo se juega, no de qué va
    SOFT_SETTINGS = ("narrador", "prosa", "intensidad", "ritmo", "mecanicas", "muerte", "imagenes", "estilo_retratos")

    def update_settings(self, conversation_id: int, setup: dict) -> bool:
        """Vuelves al formulario y solo cambias opciones que no tocan el mundo (narrador, prosa, retratos…): se
        guardan sin borrar el mundo, los rostros ni tu personaje. False si la partida no existe o no tiene mundo."""
        story = self.story(conversation_id)
        current = story.load_setup()
        if not current or not current.get("mundo") or self.store.get(conversation_id) is None:
            return False
        story.save_setup(minor_safe(current | {k: setup[k] for k in self.SOFT_SETTINGS if k in setup}))
        return True

    VOICE_DEFAULTS = {"narrador": "clásico", "prosa": "equilibrada", "intensidad": "media", "ritmo": "equilibrado"}

    def usage(self, conversation_id: int) -> list[dict]:
        """La media de lo que tarda y gasta cada tipo de llamada a la IA en esta partida (usage.py)."""
        return usage.view(self.story(conversation_id).folder / "consumo.json")

    def voice_settings(self, conversation_id: int) -> dict:
        """Cómo se cuenta la partida ahora (narrador, prosa, intensidad, ritmo), para cambiarlo en mitad de la partida.
        «menor»: con protagonista menor, la intensidad no pasa de media."""
        setup = self.story(conversation_id).load_setup() or {}
        return {k: setup.get(k) or v for k, v in self.VOICE_DEFAULTS.items()} | {"menor": is_minor(setup)}

    @staticmethod
    def _title(setup: dict) -> str:
        """«Aria · Misterio / Años 20»; sin protagonista todavía, solo el tipo de historia."""
        kinds = " / ".join(setup.get("generos", []) + setup.get("ambientacion", []))
        return f"{setup['nombre']} · {kinds}" if setup.get("nombre") else kinds or "Nueva historia"

    def save_protagonist(self, conversation_id: int, name: str, pronouns: str, who: str, age: str = "",
                         personality: str = "") -> bool:
        """El paso «Tu personaje», con el mundo ya aceptado: guarda nombre, pronombres y cómo es sin tocar el mundo.
        False si la partida no existe o aún no tiene mundo."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if not setup or not setup.get("mundo") or self.store.get(conversation_id) is None:
            return False
        age = " ".join(age.split())
        if is_minor({"edad": age}) != is_minor(setup):  # el mundo ya se creó para un adulto o para un menor
            age = setup.get("edad", "")
        setup |= {"nombre": " ".join(name.split()), "pronombres": pronouns, "quien": " ".join(who.split()), "edad": age,
                  "personalidad": persona.clean(personality)}
        story.save_setup(setup)
        self.store.rename(conversation_id, self._title(setup))
        return True

    def _need_model(self) -> None:
        """Para los botones que piden algo a la IA: OSError si aún no hay modelo elegido."""
        if not self.client.model:
            raise OSError("no hay modelo de IA elegido")

    def describe_protagonist(self, conversation_id: int) -> str | None:
        """Propone el aspecto del protagonista según el mundo y su ficha. None si la partida no tiene mundo.
        Lanza OSError si la IA falla."""
        setup = self.story(conversation_id).load_setup()
        if not setup or not setup.get("mundo"):
            return None
        self._need_model()
        with self._text_turn():  # tras el retrato que se esté pintando
            return describe_protagonist(self.client, setup)

    def draw_story(self, current: dict, only: str = "") -> dict:
        """La tirada de la historia (una carta por acto) del formulario, o una de sus cartas otra vez.
        `current`: las que ya hay ({"carta_acto1": …}). Devuelve {"cartas": {carta_*: …}, "tirada": vista}; las cartas
        viajan con el resto del formulario y se guardan con él."""
        cards = {k: v for k, v in current.items() if k.startswith("carta_")}
        cards |= omens.draw_story(cards, self.rng, only if only in omens.STORY_CARDS else "")
        return {"cartas": cards, "tirada": omens.story_view(cards)}

    def cast_form(self, fields: list[str], minor: bool = False) -> list[dict]:
        """«Echar las cartas» en el formulario: una carta por cada opción sin tocar, que decide cuál sale."""
        return omens.cast_form([f for f in fields if f in omens.FIELDS], self.rng, minor)

    def roll_definers(self, conversation_id: int, written: dict[str, str]) -> dict | None:
        """«Tirar cartas» en «Tu personaje»: una carta por cada definidor que el jugador no ha escrito, y la IA
        escribe cada uno a partir de su carta. Las cartas se guardan (estado.json) para el resumen y las fichas.
        Devuelve {"tirada": [...], "definidores": {...}}; None si la partida no tiene mundo. Lanza OSError si la IA falla."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if not setup or not setup.get("mundo"):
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
                new, readings = roll_definers(self.client, setup, cards, keep, self.rng)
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
        if saved and saved.get("mundo"):
            setup = saved | {"pronombres": setup.get("pronombres", saved.get("pronombres", ""))}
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
        if not self.client.model:
            return {"error": "Primero elige un modelo de IA."}
        # la trama se decide una vez, aquí, y se guarda: así la partida no cambia de estructura a mitad
        setup["trama"] = plots.detect(setup["generos"], wants_romance(setup))
        decks = new_decks(self.rng)
        # los elementos se eligen antes del mundo: algunos (mentor, rival…) dan papel a un rostro
        chosen = elements.choose(setup, self.rng)
        # primero la tirada de la historia (una carta por acto), que el jugador ya ha visto; luego la del mundo
        story_cards = omens.stored(setup)
        decks["visiones"] = [v for v in decks["visiones"] if v not in {c["carta"] for c in story_cards}]
        spread = story_cards + [{"posicion": key} | draw_vision(decks, self.rng) for key in spread_positions(setup)]
        self.world_progress[conversation_id] = 0
        try:
            # las tramas sin plantilla las inventa la IA antes del mundo, que ya se crea con ellas
            if setup["trama"][0] not in plots.PLOTS:  # la principal es libre: tarda, y la página lo dice
                self.inventing[conversation_id] = setup["trama"][0]
            setup["tramas_libres"] = plots.invent(self.client, setup, kinds(setup), scale_rule(setup))
            self.inventing.pop(conversation_id, None)
            setup["trama_tipo"] = plot_types.choose(setup["trama"][0], setup, self.rng)  # mundo nuevo: tipo de trama nuevo
            setup.pop("romance_tipo", None)  # mundo nuevo: tipo de romance nuevo (o el que delate «interés romántico»)
            if wants_romance(setup):
                setup["romance_tipo"] = romance.choose(setup, self.rng)
            setup["papeles"] = plots.deal_roles(setup, chosen, self.rng)  # cada mundo, papeles distintos
            shape = new_shape(setup.get("duracion", ""), self.rng, setup)  # y su forma: orden de rostros, revelación
            setup["rotacion"] = shape["rotacion"]
            setup["estructura_ambiente"] = shape.get("estructura_ambiente", "")  # el mundo se crea con ella
            with self._text_turn():  # «Regenerar mundo» mientras se pintan retratos: tras el que esté a medias
                world, faces = generate_world(self.client, setup, spread, used=self.used_names.recent(), seeded=chosen,
                                              on_progress=lambda n: self.world_progress.__setitem__(conversation_id, n))
        except TimeoutError:
            return {"error": SLOW_WORLD}
        except (OSError, ValueError) as e:
            return {"error": SLOW_WORLD if "timed out" in str(e) else f"No se pudo crear el mundo: {e}"}
        finally:
            self.world_progress.pop(conversation_id, None)
            self.inventing.pop(conversation_id, None)
        world |= shape
        setup.pop("rotacion", None)  # vive en el mundo
        setup.pop("estructura_ambiente", None)
        story.save_setup(setup | {"mundo": world})
        story.save_plots(setup["tramas_libres"])
        story.characters.clear()  # «Otro mundo»: fuera los rostros del anterior
        shutil.rmtree(self._portraits_dir(story), ignore_errors=True)
        custom = custom_feelings(world)
        # obsesión secreta (se elige en el formulario; idea del motor LW): uno de los rostros, al azar, está obsesionado
        # contigo y lo esconde. Quién es (y si lo hay, con «a veces») solo lo sabe estado.json
        chance = OBSESSION_CHANCE.get(setup.get("obsesion"), OBSESSION_CHANCE["a veces"])
        obsessive = self.rng.choice(faces)["nombre"] if faces and self.rng.random() < chance else ""
        for face in faces:  # los rostros nacen con su ficha completa
            sections = {ROLE: face["papel"], SEEMS: face.get("aparenta", ""), WANTS: face.get("quiere", ""),
                        HIDES: face.get("oculta", "")}
            if face.get("choque"):
                sections[CLASH] = face["choque"]
            if face.get("brujula"):
                sections[COMPASS] = face["brujula"]
            if face.get("aspecto"):
                sections[LOOKS] = face["aspecto"]
            if face["papel"].endswith(ROMANCE_ROLE[1]) and setup.get("interes_pronombres"):  # los elige el jugador
                sections[PRONOUNS] = setup["interes_pronombres"]
            elif face.get("pronombres"):
                sections[PRONOUNS] = face["pronombres"]
            character = Character(face["nombre"], face.get("quien", ""), sections | {THOUGHTS: "", MEMORIES: ""})
            start = dict(feel.ROMANCE_START if face["papel"].endswith(ROMANCE_ROLE[1]) else feel.START)
            if face["nombre"] == obsessive:
                start["obsesión"] = 1.0
            character.set_feelings(start | {name: feel.CUSTOM_START for name, _ in custom})
            story.characters.save(character)
        # una carta boca abajo por cada paso de la aventura (menos «Después», que es juego libre); se revelan al llegar
        steps = [draw_vision(decks, self.rng) for _ in self._steps(setup | {"mundo": world})[:-1]]
        # la Influencia: cartas de Números que el jugador guarda (y ve) entre turnos; en una prueba puede jugarlas
        influence = [draw(decks, "numeros", self.rng, keep=True) for _ in range(INFLUENCE_MAX)]
        state = {"mazos": decks, "tirada": spread, "cartas_pasos": steps,  # la aventura empieza en el primer paso
                 "influencia": influence, "consecuencias": conseq.empty(),
                 # los elementos de la historia (mentor, traición…), cada uno en un paso y con su carta (elements.py)
                 "elementos": elements.deal(chosen, self._kinds(setup | {"mundo": world}), decks, self.rng,
                                            step_faces(world, setup.get("duracion", "")))}
        story.save_state(state | ({"obsesivos": [obsessive]} if obsessive else {}))
        self.used_names.add(world["nombre"], *(f["nombre"] for f in faces),
                            *(p.partition(":")[0] for p in world["localizaciones"]))
        return {"world": public_view(world, faces, titles(setup)), "mundo": world_card(world, faces, titles(setup)),
                "tirada": self._spread_view(spread, setup),
                "ficha": self._player_sheet(setup | {"mundo": world}),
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
                         "elementos": [elements.NAMES.get(e["clave"], e["clave"]) for e in dealt if e["paso"] == i],
                         "objetivo": self._step_goal(setup, state, steps, i),
                         "momento": state.get("momentos", {}).get(str(i), ""),
                         "actual": i == state.get("paso", 0)})
        return {"pasos": rows, "actos": [omens.act_card(setup, n) for n in (1, 2, 4)],
                "papeles": world.get("rostros", []), "objetivo_final": world.get("objetivo_final", ""),
                "secreto": world.get("secreto", ""), "amenaza_acecho": world.get("amenaza_acecho", ""),
                "revelacion": f"{world.get('revelacion', '') or 'de la trama'}, tras la mini-misión "
                              f"{world.get('revelacion_en', '') or 'de la mitad'} del acto II",
                "partes": state.get("partes", {}),
                "estructura_ambiente": world.get("estructura_ambiente", ""),
                "trama_tipo": plot_types.name(plots.of(setup)[0], setup.get("trama_tipo", "")),
                "romance": romance.TYPES.get(setup.get("romance_tipo", ""), {}).get("nombre", "")}

    @staticmethod
    def _player_sheet(setup: dict) -> dict:
        """Lo que el jugador puede ver y cambiar de su personaje: aptitudes, Definidores y aspecto."""
        return {"aptitudes": aptitudes(setup.get("mundo")), "definidores": definers(setup),
                "aspecto": setup.get("aspecto", "")}

    def save_player(self, conversation_id: int, points: list[int], notes: list[str], defs: dict[str, str]) -> bool:
        """Guarda los cambios del jugador a su ficha en la vista previa del mundo: reparto de las aptitudes
        (se corrige si no suma 4), su descripción, el aspecto y los Definidores. Un Definidor pasa a ser del
        jugador solo si lo ha cambiado: los que no toca siguen siendo propuesta del mundo y «Otro mundo» los renueva.
        False si no hay mundo."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if not setup or not setup.get("mundo") or self.store.get(conversation_id) is None:
            return False
        setup["mundo"]["aptitudes"] = aptitude_lines(points, notes)
        shown = definers(setup)
        for k in DEFINERS:
            value = " ".join(defs.get(k, "").split())
            if value != shown[k]:
                setup[k] = value
        setup["aspecto"] = " ".join(defs.get("aspecto", "").split())
        story.save_setup(setup)
        return True

    @staticmethod
    def _spread_view(spread: list[dict], setup: dict) -> list[dict]:
        names = titles(setup) | DEFINERS  # la tirada del personaje: «Lo que eres», «Lo que te pesa», «Lo que buscas»
        return [{"posicion": c["posicion"], "titulo": names.get(c["posicion"], c["posicion"]),
                 "carta": card_name(c),  # sin palabras clave: se ve cómo la leyó la IA (o, si no lo dijo, su sentido)
                 "lectura": c.get("lectura") or label(c["carta"], c["invertida"]).partition(" — ")[2]} for c in spread]

    def _step_cards(self, setup: dict, state: dict, spoilers: bool) -> list[dict]:
        """Las cartas de los pasos para el panel: las de pasos aún no alcanzados, boca abajo (salvo con spoilers)."""
        steps, cards = self._steps(setup), state.get("cartas_pasos", [])
        return [{"titulo": title, "carta": label(c["carta"], c["invertida"])
                 if i <= state.get("paso", 0) or spoilers else ""}
                for i, ((title, _), c) in enumerate(zip(steps, cards))]

    def delete(self, conversation_id: int) -> bool:
        self.story(conversation_id).delete()
        return self.store.delete(conversation_id)

    def clear(self, conversation_id: int) -> bool:
        """Reinicia la partida: la historia empieza de cero y sus personajes desaparecen."""
        self.story(conversation_id).delete()
        return self.store.clear_messages(conversation_id)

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
                     # su papel cuenta sus motivos (o su traición): solo con «Ver secretos»; que es tu interés romántico, sí
                     "papel": role if spoilers else (ROMANCE_ROLE[1] if role.endswith(ROMANCE_ROLE[1]) else ""), "aspecto": c.sections.get(LOOKS, ""), "aparenta": c.sections.get(SEEMS, ""), "quiere": c.sections.get(WANTS, "") if known else "",
                     "lazos": c._items(arcs.LINKS), "choque": c.sections.get(CLASH, "") if known else "", "brujula": c.sections.get(COMPASS, "") if known else "", "pronombres": c.sections.get(PRONOUNS, ""), "pensamientos": c.thoughts, "recuerdos": c.memories,
                     "sentimientos": feel.for_panel(c.feelings, self._hidden(setup), spoilers),
                     "retrato": self._portrait_url(conversation_id, story, c)}
            if c.sections.get(PROFILE) and cast.profile(c.sections[PROFILE]):  # boca abajo en la página hasta que la gires
                sheet["perfil"] = {"carta": c.sections[PROFILE], "lectura": cast.profile(c.sections[PROFILE])}
            if spoilers:
                sheet["oculta"] = c.sections.get(HIDES, "")
            characters.append(sheet)
        player = {k: setup.get(k, "") for k in ("nombre", "pronombres", "quien", "generos", "ambientacion", "registro", "tono", "intensidad")}
        if setup.get("personalidad") and persona.meaning(setup["personalidad"]):  # tu carta, en tu perfil
            player["personalidad"] = {"carta": persona.clean(setup["personalidad"]),
                                      "lectura": persona.meaning(setup["personalidad"]),
                                      "cambios": state.get("caracter", [])}
        player |= (self._player_sheet(setup) | {"influencia": state.get("influencia", []),
                                                "consecuencias": self._consequences_view(state),
                                                "retrato": self._portrait_url(conversation_id, story, None,
                                                                              self._portraits_dir(story) / PROTAGONIST_FILE),
                                                "pintor": bool(self.painter)}) if setup else {}
        steps = self._steps(setup)
        step = steps[min(state.get("paso", 0), len(steps) - 1)][0] if steps else ""
        return {"protagonista": player if setup else None, "mundo": world or None, "personajes": characters,
                "por_conocer": unknown,
                "tirada": self._spread_view(state.get("tirada", []), setup), "etiquetas": titles(setup),
                "cartas_pasos": self._step_cards(setup, state, spoilers),
                "elementos": elements.panel(state.get("elementos", []), state.get("paso", 0),
                                            setup.get("elementos_modo", ""), spoilers),
                "lugares": self._places(world, state),
                "lugar": state.get("lugar", ""), "paso": step if spoilers else "",
                "objetivo": self._goal(setup, state), "reloj": self._clock_view(setup, state),
                "progreso": self._progress_view(setup, state),
                "fin_aventura": bool(state.get("fin_aventura")),
                "objetivo_parte": self._part(setup, state)[1] if spoilers else "",
                "hilos": [threads.text_of(t) for t in threads.load(story.threads_path)[threads.OPEN]],
                "decisiones": decisions.panel(state.get("decisiones", [])),
                "diario": self._diary_view(story, state),
                "amenaza": (f"{offscreen.THREAT_WORDS[state['amenaza']]} ({state['amenaza']}/{offscreen.THREAT_SLOTS})"
                            if state.get("amenaza") and spoilers else ""),
                "cronica": story.load_chronicle(), "resumen": story.load_summary()}

    # --- el Diario: lo que recuerda la partida, por prioridades (ver models/memory.py) ---

    @staticmethod
    def _diary_view(story: Story, state: dict) -> dict:
        """Cada sección con sus entradas ({"i": índice para diary_action, "texto"})."""
        rows = lambda items: [{"i": i, "texto": t} for i, t in enumerate(items)]
        diary, hilos = memory.load(story.diary_path), threads.load(story.threads_path)
        archived = {memory.without_turn(t).lower() for t in diary[memory.ARCHIVE]}
        moments = [{"i": i, "texto": memory.without_turn(t)} for i, t in enumerate(story.load_chronicle())
                   if memory.without_turn(t).lower() not in archived]
        return {"siempre": rows(diary[memory.ALWAYS]), "hilos": rows([threads.text_of(t) for t in hilos[threads.OPEN]]),
                "decisiones": rows([d["texto"] for d in state.get("decisiones", [])]), "momentos": moments[::-1],
                "resumen": rows(story.load_summary()), "archivo": rows([memory.without_turn(t) for t in diary[memory.ARCHIVE]]),
                "resueltos": rows([threads.text_of(t) for t in hilos[threads.CLOSED]])[::-1][:15],
                "llevas": rows(facts.load(state)["llevas"]), "paradero": rows(ChatController._whereabouts(state))}

    @staticmethod
    def _whereabouts(state: dict) -> list[str]:
        """«Mira: en el puerto», «Brenn: murió»: dónde está cada uno según los hechos (facts.py)."""
        known = facts.load(state)
        return [f"{n}: {p}" for n, p in known["paradero"].items() if not facts.is_dead(known, n)] \
            + [f"{n}: {facts.DEAD}" for n in known["fuera"] if facts.is_dead(known, n)]

    DIARY_ACTIONS = {"siempre": ("añadir", "corregir", "quitar"), "hilos": ("fijar", "corregir", "archivar"),
                     "decisiones": ("corregir",), "momentos": ("fijar", "corregir", "archivar"),
                     "resumen": ("corregir",), "archivo": ("recuperar",), "resueltos": ("recuperar",),
                     "llevas": ("añadir", "corregir", "quitar"), "paradero": ("quitar",)}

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
        with self._analysis_lock:  # que no choque con el analista, que también escribe estos archivos
            state, diary, hilos = story.load_state(), memory.load(story.diary_path), threads.load(story.threads_path)
            chronicle, summary = story.load_chronicle(), story.load_summary()
            items = {"siempre": diary[memory.ALWAYS], "hilos": hilos[threads.OPEN],
                     "decisiones": state.get("decisiones", []), "momentos": chronicle, "resumen": summary,
                     "archivo": diary[memory.ARCHIVE], "resueltos": hilos[threads.CLOSED]}[section]
            if action != "añadir" and not 0 <= index < len(items):
                return None
            keep_turn = lambda old: f"(Turno {memory.turn_of(old)}) {text}" if memory.turn_of(old) is not None else text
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
            if section == "decisiones":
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

    @staticmethod
    def _places(world: dict, state: dict) -> list[dict]:
        """Lugares de la misión y los que el narrador ha ido añadiendo, con dónde está y dónde ha estado."""
        here = state.get("lugar", "").strip().lower()
        visited = {v.strip().lower() for v in state.get("visitados", [])}
        places = []
        for entry in world.get("localizaciones", []):
            name, _, rest = entry.partition(":")
            desc, _, goal = rest.partition("| Objetivo:")
            places.append({"nombre": name.strip(), "descripcion": desc.strip(), "objetivo": goal.strip(),
                           "mision": True})
        known = {p["nombre"].lower() for p in places}
        places += [{"nombre": v, "descripcion": "", "objetivo": "", "mision": False}
                   for v in state.get("visitados", []) if v.strip().lower() not in known]
        for p in places:
            p["aqui"] = p["nombre"].lower() == here
            p["visitado"] = p["nombre"].lower() in visited
        return places

    # --- paso 1: narrar ---

    def send(self, conversation_id: int, text: str, choice: str = "", own_telling: str = "") -> Iterator[str] | None:
        """Devuelve la narración trozo a trozo, o None si la partida no existe.
        Si hay una prueba resuelta, `choice` es lo elegido en un éxito con complicación («precio» o «retirarse»)
        y `own_telling`, lo que cuenta el jugador de su éxito total («Cuéntalo tú»)."""
        conversation = self.store.get(conversation_id)
        if conversation is None:
            return None
        return self._stream(conversation, text, choice, own_telling)

    def _stream(self, conversation: Conversation, text: str, choice: str = "", own_telling: str = "") -> Iterator[str]:
        if not self.client.model:
            yield "*Primero elige un modelo de IA.*"
            return
        story = self.story(conversation.id)
        state = story.load_state()
        if state.get("terminada"):
            yield "*La historia ha terminado.*"
            return
        if state.get("tejer") is not None:  # la pausa entre partes no se hizo (la página no la pidió): se hace ahora
            self.weave(conversation.id)
            state = story.load_state()
        recent = [m.content for m in conversation.turns() if m.role == "assistant"][-3:]  # para no repetirse
        if mismatch := self._mismatch(conversation, story, state, text):
            state["no_cuadra_ahora"] = mismatch  # solo para este turno (TurnPrompt._scene_message)
        extra, tail, pulse, event = self._narrator_messages(story, state, text, choice, own_telling, recent)
        setup_now = story.load_setup() or {}
        conversation.add("user", text)
        window = conversation.context_window(self.history_tokens, extra, tail, skip=state.get("resumidos", 0))
        fits = sum(1 for m in window if m.role in ("user", "assistant")) - 1  # turnos anteriores que han cabido…
        if fits >= len(conversation.turns()) - state.get("resumidos", 0) - 1:  # …si no ha quedado ninguno fuera
            fits = None
        reply = []
        try:
            with self._text_turn(), self._measure(story, "narrador"):  # tras el retrato que se esté pintando
                for chunk in self.client.stream_chat(window):
                    reply.append(chunk)
                    yield chunk
        except OSError as e:  # URLError y los errores de Ollama o de la API son OSError
            yield f"\n\n*No puedo hablar con la IA: {e}*"
            return  # no se guarda nada: así no queda un turno sin respuesta
        self.store.add_message(conversation.id, "user", text)
        self.store.add_message(conversation.id, "assistant", "".join(reply))
        state = story.load_state()
        state.pop("no_cuadra", None)  # el juez ya ha servido a este turno
        # la racha del pulso; una prueba narrada cuenta como tensión, y el prólogo, el giro y el clímax la cortan
        kind = ("tension" if pulse == "prueba_suave" else "respiro" if pulse == "rol"
                else pulse or ("tension" if "resultado" in state.get("prueba", {}) else ""))
        state["turno_rol"] = pulse == "rol"  # un turno de charla no cuenta para el tope del paso
        last, streak = state.get("pulso") or ["", 0]
        state["pulso"] = [kind, streak + 1 if kind == last else 1] if kind else ["", 0]
        if pulse == "retomar":
            state["retomado"] = state.get("turno", 0) + 1
        if "resultado" in state.get("prueba", {}):  # la prueba ya está narrada
            state.pop("prueba")
        if state.get("final"):  # el final dramático ya está contado: la partida se cierra
            state["terminada"] = True
        if event == "prueba_pasado":  # lo que le pesa o lo que busca ya se ha puesto a prueba
            state.setdefault("probado", []).append(self._part(setup_now, state)[0])
        if event == "movimiento":  # el narrador ya ha contado que el rostro movió ficha
            state["movimientos"][-1]["contado"] = True
        if event == "eco" and (echo := self._echo(setup_now, state)):  # la decisión que volvía ya está narrada
            echo["vuelto"] = True
            state["eco_aviso"] = decisions.reveal_line(echo)
        state["cabian"] = fits  # para que el resumen alcance a lo que se ha quedado fuera (_summarize_old_turns)
        story.save_state(state)

    # --- retratos de los personajes (ver models/portraits.py e image_setup.py) ---

    @staticmethod
    def _portraits_dir(story: Story) -> Path:
        return story.folder / "imagenes"

    def _portrait_path(self, story: Story, character: Character) -> Path:
        return self._portraits_dir(story) / f"{slug(character.name)}.png"

    def _portrait_url(self, conversation_id: int, story: Story, character: Character | None,
                      path: Path | None = None) -> str:
        path = path or self._portrait_path(story, character)
        if not path.exists():
            return ""
        return f"/conversations/{int(conversation_id)}/retratos/{path.name}?v={int(path.stat().st_mtime)}"

    def portrait_file(self, conversation_id: int, filename: str) -> Path | None:
        path = self._portraits_dir(self.story(conversation_id)) / filename
        return path if path.is_file() else None

    def wants_portraits(self, conversation_id: int) -> bool:
        setup = self.story(conversation_id).load_setup() or {}
        return bool(self.painter) and setup.get("imagenes") == "sí"

    def paint_portraits(self, conversation_id: int) -> dict | None:
        """Pinta los retratos que falten (rostros recién creados, personajes nuevos) en una sola tanda: saca a Gemma
        de la tarjeta, arranca el motor, pinta y lo para. Devuelve {"pintados": [nombres]} o {"error"}."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if setup is None or self.store.get(conversation_id) is None:
            return None
        if not self.wants_portraits(conversation_id):
            return {"pintados": []}
        targets = [(c, self._portrait_path(story, c)) for c in story.characters.all()]
        if setup.get("nombre"):  # también el tuyo, en la misma tanda (cada tanda arranca y para el motor)
            targets.insert(0, (self._protagonist(setup), self._portraits_dir(story) / PROTAGONIST_FILE))
        missing = [(c, path) for c, path in targets if not path.exists()]
        if not missing:
            return {"pintados": []}
        error = self._paint(story, setup, [c for c, _ in missing], [path for _, path in missing])
        # si el narrador cortó la tanda, solo cuentan los que se pintaron; el resto, en la siguiente
        done = [(c, path) for c, path in missing if path.exists()]
        result = {"pintados": [c.name for c, _ in done], "faltan": len(missing) - len(done)}
        mine = next((path for c, path in done if path.name == PROTAGONIST_FILE), None)
        if mine:
            result["protagonista"] = self._portrait_url(conversation_id, story, None, mine)
        return result | ({"error": error} if error else {})

    def repaint_portrait(self, conversation_id: int, name: str) -> dict | None:
        """«Repintar»: otra semilla al azar (otra cara y otra composición), con lo que diga ahora su ficha
        (si se ha editado el aspecto, cuenta). None si no existe el personaje; {"error"} si no se pudo."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        target = self._portrait_target(story, setup, name) if setup else None
        if target is None or not self.painter:  # con un pintor basta: la protagonista se pinta aunque la partida no
            return None
        character, path = target
        error = self._paint(story, setup, [character], [path])
        return {"error": error} if error else {"retrato": self._portrait_url(conversation_id, story, character, path)}

    @staticmethod
    def _protagonist(setup: dict) -> Character:
        """La protagonista como si fuera un personaje, para pintarla: su aspecto, lo que es y sus pronombres."""
        who = definers(setup).get("eres") or setup.get("quien", "")
        # sin aspecto en la ficha, su descripción del formulario (puede que hable de su aspecto)
        sections = {LOOKS: setup.get("aspecto") or setup.get("quien", ""), PRONOUNS: setup.get("pronombres", "")}
        return Character(setup.get("nombre") or "Protagonista", who, {k: v for k, v in sections.items() if v})

    def _portrait_target(self, story: Story, setup: dict, name: str) -> tuple[Character, Path] | None:
        """(personaje, archivo de su retrato) para ese nombre; la protagonista va en «protagonista.png»."""
        if setup.get("nombre") and same_person(name, setup["nombre"]):
            return self._protagonist(setup), self._portraits_dir(story) / PROTAGONIST_FILE
        character = CharacterBook.find(name, story.characters.all())
        return (character, self._portrait_path(story, character)) if character else None

    def set_portrait(self, conversation_id: int, name: str, image: bytes) -> dict | None:
        """«Poner imagen»: el jugador pone su propio retrato (de internet o dibujado por él), sin IA de imágenes.
        Sustituye al que hubiera. None si no existe el personaje; {"error"} si no es una imagen."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        target = self._portrait_target(story, setup, name) if setup else None
        if target is None:
            return None
        if len(image) > PORTRAIT_MAX_BYTES or not image.startswith(IMAGE_SIGNATURES):
            return {"error": "Esa imagen no vale: tiene que ser PNG, JPG, WEBP o GIF, de menos de 8 MB."}
        character, path = target
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(image)  # se llama .png aunque sea JPG, como los de Infomaniak: el navegador lo reconoce igual
        return {"retrato": self._portrait_url(conversation_id, story, character, path)}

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

    def _paint(self, story: Story, setup: dict, characters: list[Character], paths: list[Path] | None = None) -> str:
        """Pinta una tanda (sacando antes a Gemma de la tarjeta). Devuelve el error, o "" si ha ido bien."""
        build = getattr(self.painter, "prompt", portraits.prompt)  # los retratos en internet llevan su prompt corto
        paths = paths or [self._portrait_path(story, c) for c in characters]
        seeds = [portraits.new_seed(self.rng) for _ in characters]  # cada pintada, otra: más variedad
        jobs = [(path, build(c, setup, n), n) for c, path, n in zip(characters, paths, seeds)]
        with self._gpu_lock:
            if self._text_wants_gpu():  # el narrador va primero: esta tanda, después
                return ""
            try:
                if hasattr(self.client, "unload") and self.client.model:
                    self.client.unload()
                if "stop" in inspect.signature(self.painter).parameters:
                    self.painter(jobs, stop=self._text_wants_gpu)
                else:
                    self.painter(jobs)
            except (OSError, ValueError) as e:
                return f"No se pudieron pintar los retratos: {e}"
        return ""

    # --- pruebas: arriesgarse con cartas (ver models/trial.py) ---

    def judge(self, conversation_id: int, text: str, forced: bool = False) -> dict | None:
        """El árbitro mira si lo que intenta el jugador tiene riesgo. None si la partida no existe.
        Sin mecánicas de juego o sin aptitudes (partidas antiguas), nunca hay riesgo."""
        conversation, setup = self.store.get(conversation_id), self.story(conversation_id).load_setup()
        if conversation is None or setup is None:
            return None
        apt = aptitudes(setup.get("mundo"))
        if setup.get("mecanicas") == "no" or not apt:
            return {"riesgo": False}
        if not forced and just_talk(text):  # charla sin acción ni engaño: sin riesgo y sin gastar una llamada
            return {"riesgo": False}  # lo que no cuadre lo mira _mismatch, como sin mecánicas
        turns = conversation.turns()
        scene = turns[-1].content[-600:] if turns and turns[-1].role == "assistant" else ""
        burdens = [conseq.label(e) for e in conseq.active(self.story(conversation_id).load_state().get("consecuencias"))]
        story = self.story(conversation_id)
        try:
            with self._text_turn(), self._measure(story, "arbitro"):
                verdict = trial.judge(self.client, text, scene, apt, burdens, self._climax_clock(
                    setup, story.load_state()) is not None, self._facts_text(story, story.load_state()))
        except (OSError, ValueError) as e:  # sin árbitro se sigue jugando: el jugador aún puede pulsar «Arriesgar»
            return {"riesgo": False, "error": f"El árbitro no ha respondido: {e}"}
        # lo que no cuadra con los hechos lo recibe el narrador de este turno (_mismatch), si la acción es la misma
        state = story.load_state()
        state["no_cuadra"] = {"texto": text, "motivo": verdict.pop("no_cuadra", "")}
        story.save_state(state)
        return verdict

    def _facts_text(self, story: Story, state: dict) -> str:
        """Los hechos para el juez (facts.py): lo que llevas, quién está en escena, dónde están los demás, los muertos."""
        return facts.summary(facts.load(state), state.get("presentes", []))

    def _mismatch(self, conversation: Conversation, story: Story, state: dict, text: str) -> str:
        """Lo que la acción da por hecho y no es así, o «». Con mecánicas lo dice el árbitro en su misma llamada;
        sin ellas, el juez solo se llama si la acción nombra a alguien que no está o usa algo (facts.worth_checking)."""
        judged = state.pop("no_cuadra", None)
        if isinstance(judged, dict) and judged.get("texto") == text:
            return judged.get("motivo", "")
        if self.has_mechanics(conversation.id) and not just_talk(text):  # el árbitro no llegó a mirarla
            return ""  # (falló, o se forzó la prueba); si era charla, no se le preguntó: se sigue como sin mecánicas
        known = facts.load(state)
        absent = [c.name for c in story.characters.all() if c.name not in state.get("presentes", [])]
        if not facts.worth_checking(text, known, absent):
            return ""
        turns = conversation.turns()
        scene = turns[-1].content[-600:] if turns and turns[-1].role == "assistant" else ""
        try:
            with self._text_turn(), self._measure(story, "juez"):
                return facts.check(self.client, text, self._facts_text(story, state), scene)
        except (OSError, ValueError):  # sin juez se narra igual
            return ""

    def has_mechanics(self, conversation_id: int) -> bool:
        """Si la partida juega con pruebas: con mecánicas elegidas y con aptitudes (las antiguas no las tienen)."""
        setup = self.story(conversation_id).load_setup() or {}
        return setup.get("mecanicas") != "no" and bool(aptitudes(setup.get("mundo")))

    def start_trial(self, conversation_id: int, suit: str, difficulty: str, burdened: bool = False) -> dict | None:
        """Reparte una prueba: tu mano (puntos en la aptitud + 2; una menos si te estorba una consecuencia)
        y la carta que juega el mundo."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if setup is None or self.store.get(conversation_id) is None:
            return None
        state = story.load_state()
        decks = state.get("mazos") or new_decks(self.rng)
        old = state.get("prueba")
        if old and "resultado" not in old:  # una prueba abandonada (p. ej. al recargar): sus cartas vuelven al descarte
            discard(decks, "numeros", old["mano"] + old["robadas_mundo"])
        points = next((a["puntos"] for a in aptitudes(setup.get("mundo")) if a["palo"] == suit), 0)
        state["prueba"] = trial.deal(decks, self.rng, suit, points - (1 if burdened else 0), difficulty)
        state["mazos"] = decks
        story.save_state(state)
        t = state["prueba"]
        return {"mano": t["mano"], "mundo": t["mundo"], "palo": suit, "aptitud": APTITUDES[suit],
                "dificultad": difficulty, "influencia": state.get("influencia", []), "estorba": burdened}

    def play_card(self, conversation_id: int, card: str) -> dict | None:
        """Juega una carta de la mano o de la Influencia (esta se gasta). Devuelve {"resultado", "mensajes",
        "influencia", "consecuencias"}, o None si no hay prueba o la carta no es tuya.
        Un fallo deja una consecuencia, más grave cuanto más pierdas."""
        story = self.story(conversation_id)
        state = story.load_state()
        t = state.get("prueba")
        influence = state.get("influencia", [])
        if not t or "resultado" in t or self.store.get(conversation_id) is None:
            return None
        if card in t["mano"]:
            t["resultado"] = trial.play(state["mazos"], t, card)
            spent = ""
        elif card in influence:
            t["resultado"] = trial.resolve(card, t["mundo"], t["palo"])
            influence.remove(card)
            discard(state["mazos"], "numeros", t["mano"] + t["robadas_mundo"] + [card])
            spent = " (de tu Influencia)"
        else:
            return None
        t["jugada"] = card
        message = (f"**Prueba de {APTITUDES[t['palo']]}** ({t['dificultad']}) · juegas *{card}*{spent} "
                   f"contra *{t['mundo']}* → **{trial.RESULTS[t['resultado']]}**")
        self.store.add_message(conversation_id, "tarot", message)
        messages = [message]
        if t["resultado"] == "fallo":
            state["amenaza"] = offscreen.advance(state.get("amenaza", 0))  # cada fallo acerca lo que acecha
            gravity = conseq.severity(trial.value(t["mundo"]), trial.value(card))
            messages += self._add_consequence(conversation_id, state, t, gravity)
        elif t["resultado"] == "total":
            messages += self._advance_clock(conversation_id, state, t, 2)
        story.save_state(state)
        return self._trial_update(t, messages, state)

    def choose(self, conversation_id: int, choice: str) -> dict | None:
        """Tras un éxito con complicación: «precio» (lo consigues, con una consecuencia leve) o «retirarse»."""
        story = self.story(conversation_id)
        state = story.load_state()
        t = state.get("prueba")
        if not t or t.get("resultado") != "complicacion" or "eleccion" in t or choice not in ("precio", "retirarse"):
            return None
        t["eleccion"] = choice
        messages = (self._add_consequence(conversation_id, state, t, "leve") + self._advance_clock(
            conversation_id, state, t, 1)) if choice == "precio" else []
        story.save_state(state)
        return self._trial_update(t, messages, state)

    def _trial_update(self, t: dict, messages: list[str], state: dict) -> dict:
        return {"resultado": t["resultado"], "mensajes": [m for m in messages if m],
                "influencia": state.get("influencia", []), "consecuencias": self._consequences_view(state),
                "final": bool(state.get("final"))}

    def _add_consequence(self, conversation_id: int, state: dict, t: dict, gravity: str) -> list[str]:
        """Apunta la consecuencia de la prueba (su tipo sale de la aptitud) y devuelve los avisos del chat.
        Recibir una consecuencia devuelve una carta de Influencia. Con la muerte activada, puede ser el final."""
        setup = self.story(conversation_id).load_setup() or {}
        slots = state.setdefault("consecuencias", conseq.empty())
        slot, dead = conseq.add(slots, gravity, conseq.KIND[t["palo"]], setup.get("muerte") == "sí",
                                state.get("turno", 0) + 1)  # el turno que se va a narrar
        if dead:
            state["final"] = "muerte"
        if slot is None:
            t["consecuencia"] = {"final": True}
            message = "**Es demasiado.** No te quedan fuerzas: la historia llega a su final."
        else:
            entry = slots[slot]
            t["consecuencia"] = {"gravedad": entry["gravedad"], "tipo": entry["tipo"], "final": dead}
            state["consecuencia_pendiente"] = slot  # el analista le pondrá nombre al leer la narración
            message = f"**Consecuencia {entry['gravedad']}** ({entry['tipo']})" + (
                " · **es la última: la historia llega a su final**" if dead else "")
        self.store.add_message(conversation_id, "tarot", message)
        return [message, self._recover_influence(conversation_id, state)]

    def _advance_clock(self, conversation_id: int, state: dict, t: dict, amount: int) -> list[str]:
        """En el clímax, un éxito llena casillas del reloj; al llenarse, el clímax se resuelve."""
        clock = self._climax_clock(self.story(conversation_id).load_setup() or {}, state)
        if clock is None or state.get("climax_resuelto"):
            return []
        state["reloj"] = min(CLIMAX_CLOCK, clock + amount)
        dots = "●" * state["reloj"] + "○" * (CLIMAX_CLOCK - state["reloj"])
        message = f"**Reloj del clímax** {dots}"
        if state["reloj"] >= CLIMAX_CLOCK:
            state["climax_resuelto"] = t["climax_resuelto"] = True
            message += " · **¡lo consigues!**"
        self.store.add_message(conversation_id, "tarot", message)
        return [message]

    @staticmethod
    def _consequences_view(state: dict) -> list[dict | None]:
        return [dict(e, etiqueta=conseq.label(e)) if e else None
                for e in state.get("consecuencias") or conseq.empty()]

    def _recover_influence(self, conversation_id: int, state: dict) -> str:
        """Roba una carta de Influencia, sin pasar de INFLUENCE_MAX, y lo avisa en el chat. Devuelve el aviso."""
        influence = state.setdefault("influencia", [])
        if len(influence) >= INFLUENCE_MAX or "mazos" not in state:
            return ""
        influence.append(draw(state["mazos"], "numeros", self.rng, keep=True))
        message = f"Recuperas una carta de Influencia: *{influence[-1]}*"
        self.store.add_message(conversation_id, "tarot", message)
        return message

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
            result = self._update_story(conversation_id, story, turns[-2].content, turns[-1].content, len(turns))
            self._summarize_old_turns(story, turns)
            return result

    def _summarize_old_turns(self, story: Story, turns: list[Message]) -> None:
        """Resume los turnos más antiguos sin resumir cuando ya no caben enteros: si hay más de RECENT_TURNS +
        SUMMARY_CHUNK, o más de los que cupieron en el último turno («cabian», lo apunta _stream). Sin lo segundo,
        con un mundo grande cabían 4-6 turnos y el resumen no empezaba hasta los 10: los de en medio no llegaban al
        narrador ni enteros ni resumidos. Resume SUMMARY_CHUNK turnos de una vez."""
        state = story.load_state()
        done = state.get("resumidos", 0)  # mensajes (jugador + narrador) ya resumidos
        limit = 2 * (RECENT_TURNS + SUMMARY_CHUNK)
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
        state["resumidos"] = done + len(chunk)
        story.save_state(state)

    def _update_story(self, conversation_id: int, story: Story, player_text: str, narration: str,
                      analyzed: int) -> dict:
        state = story.load_state()
        state["analizados"] = analyzed
        turn = state.get("turno", 0) + 1
        characters = story.characters.all()
        thought_turns = state.setdefault("pensado", {})  # turno en que pensó cada personaje por última vez
        # piensa, por turnos, el que más tiempo lleva sin pensar de los que estaban en escena.
        # Solo los que estaban: que se les nombre no basta (no pueden pensar sobre lo que no han presenciado)
        was_there = set(state.get("presentes", []))
        candidates = [c for c in characters if c.name in was_there]
        thinker = min(candidates, key=lambda c: thought_turns.get(c.name, -1), default=None)

        setup = story.load_setup() or {}
        places = [p.partition(":")[0].strip() for p in (setup.get("mundo") or {}).get("localizaciones", [])]
        steps = self._steps(setup, state)
        step = state.get("paso", 0)
        open_threads = threads.load(story.threads_path)
        try:
            with self._measure(story, "analista"):
                analysis = analyze(self.client, player_text, narration, thinker.name if thinker else None,
                                   setup.get("nombre", ""), setup.get("pronombres", ""), places,
                                   self._step_goal(setup, state, steps, step),
                                   feel.BASE + [name for name, _ in custom_feelings(setup.get("mundo"))],
                                   self._goal(setup, state), self._pending_consequence(state),
                                   threads.for_analyst(open_threads), persona.line(setup),
                                   (setup.get("mundo") or {}).get("secreto", ""), facts.for_analyst(facts.load(state)),
                                   [(c.name, c.sections[COMPASS]) for c in characters if c.sections.get(COMPASS)],
                                   [c.name for c in characters if c.sections.get(LOOKS) and c.sections.get(PRONOUNS)])
        except (OSError, ValueError) as e:  # el turno ya está guardado: solo se pierde la actualización
            return {"messages": [], "error": f"No se pudieron actualizar los personajes: {e}"}

        messages, changed = [], set()
        pending = state.pop("consecuencia_pendiente", None)
        slots = state.get("consecuencias") or []
        if pending is not None and pending < len(slots) and slots[pending]:
            slots[pending]["texto"] = analysis.consequence
        if setup.get("nombre"):  # el protagonista nunca tiene ficha de personaje, aunque el analista lo nombre
            analysis.present = [p for p in analysis.present if not same_person(p["nombre"], setup["nombre"])]
        present = self._present_after(analysis, characters, state, turn, story.characters, messages)
        seen = state.setdefault("veces_visto", {})  # cuántos turnos ha salido cada uno: la ficha se descubre jugando
        for c in present:
            seen[c.name] = seen.get(c.name, 0) + 1
        self.used_names.add(*(content.split("**")[1] for role, content in messages if role == "note" and "**" in content))

        if analysis.thought and thinker and any(thinker is c for c in present):  # si se ha ido, no lo vio entero
            tone, text = analysis.thought
            thinker.add_thought(tone, text)
            thought_turns[thinker.name] = turn
            changed.add(thinker.name)
            messages.append(("thought", f"**{thinker.name}** ({tone}) «{text}»"))

        emotions = self._move_feelings(analysis, present, state, setup, changed)
        for who, other, link in analysis.links:  # cómo se llevan entre ellos (no contigo)
            if (a := CharacterBook.find(who, characters)) and (b := CharacterBook.find(other, characters)) \
                    and a is not b and arcs.set_link(a, b.name, link):
                changed.add(a.name)

        if analysis.new_threads or analysis.closed_threads:
            threads.update(open_threads, analysis.new_threads, analysis.closed_threads, turn)
            threads.save(story.threads_path, open_threads)
        state["tema"] = analysis.theme or state.get("tema", "")
        if aviso := state.pop("eco_aviso", ""):
            messages.append(("tarot", aviso))
        if analysis.clue:
            state["pistas"] = state.get("pistas", 0) + 1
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
        state["hechos"] = facts.update(facts.load(state), analysis.gained, analysis.lost, state["presentes"],
                                       analysis.place or state.get("lugar", ""),
                                       [(canon(n), to) for n, to in analysis.left], [canon(n) for n in analysis.dead])
        for name in analysis.dead:
            messages.append(("note", f"Ha muerto: **{canon(name)}**"))
        state.setdefault("ultimo_turno_visto", {}).update({c.name: turn for c in present})
        place = analysis.place or state.get("lugar", "")  # turnos en el mismo sitio: para cerrar la escena a tiempo
        state["turnos_lugar"] = state.get("turnos_lugar", 0) + 1 if place.lower() == state.get("lugar", "").lower() else 0
        state["lugar"] = place
        visited = state.setdefault("visitados", [])  # para el panel de lugares
        if analysis.place and analysis.place.lower() not in map(str.lower, visited):
            visited.append(analysis.place)
            del visited[:-30]  # ponytail: los 30 últimos bastan para el panel
        if step < len(steps) - 1:  # el último paso («Después») es juego libre: no avanza
            in_step = state.get("turnos_en_paso", 0) + (0 if state.get("turno_rol") else 1)  # charlar no gasta
            kinds = self._kinds(setup)
            kind = kinds[step] if step < len(kinds) else ""
            least, most = ((1, 1) if step == 0 else EVENT_TURNS if kind == "suceso"  # el prólogo dura un turno
                           else step_turns(setup))
            if self._climax_clock(setup, state) is not None:  # con reloj, el clímax acaba al llenarse
                done = bool(state.pop("climax_resuelto", False)) or in_step >= CLIMAX_TURN_LIMIT
            else:
                done = (analysis.step_done and in_step >= least) or in_step >= most
            if done:
                self._log_step(story, state, setup, steps, kinds, step, turn)
                if kind == "mision":  # cada mini-misión que pasa, lo que acecha se acerca (en el terror, el doble)
                    state["amenaza"] = offscreen.advance(state.get("amenaza", 0),
                                                         2 if plots.main(setup).get("amenaza_rapida") else 1)
                # fuera de escena, un rostro mueve ficha (no en la primera mini-misión: ahí aún se están presentando)
                if step + 1 < len(kinds) and kinds[step + 1] == "mision" and mission_index(kinds, step + 1) > 0:
                    faces = [c.name for c in story.characters.all()
                             if c.sections.get(ROLE) and not facts.is_dead(facts.load(state), c.name)]
                    if mover := offscreen.pick_mover(faces, [c.name for c in present], state.get("movimientos", [])):
                        if not state.get("mazos"):
                            state["mazos"] = new_decks(self.rng)
                        entry = offscreen.move(mover, step + 1, state["mazos"], self.rng)
                        state.setdefault("movimientos", []).append(entry)
                        del state["movimientos"][:-offscreen.KEPT_MOVES]
                        messages.append(("tarot", offscreen.reveal_line(entry)))
                state["paso"], in_step = step + 1, 0
                state["inicio_paso"] = turn + 1
                for healed in conseq.heal(state.get("consecuencias") or [], "leve", turn):  # cambia la escena
                    messages.append(("tarot", f"Se te pasa: {conseq.label(healed)}"))
                if step + 1 == len(steps) - 1 and not state.get("final"):  # fin de la aventura: elige qué sigue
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
                if step + 1 < len(cards):  # se revela la carta del paso al que se llega
                    c = cards[step + 1]
                    messages.append(("tarot", f"**{steps[step + 1][0]}** · {label(c['carta'], c['invertida'])}"))
                messages += [("tarot", elements.reveal_line(e)) for e in state.get("elementos", [])
                             if e["paso"] == step + 1 and e["clave"] in elements.ELEMENTS]
            state["turnos_en_paso"] = in_step
        state["turno"] = turn
        # al cambiar de paso, «Tu objetivo ahora» pasa al del paso nuevo (el analista aún miraba el anterior)
        now = state.get("paso", 0)
        kinds_now = self._kinds(setup)
        new_goal = self._step_goal(setup, state, steps, now) if now != step else ""
        if " (en " in new_goal and now < len(kinds_now) and kinds_now[now] == "mision":
            goal = new_goal.partition(" (en ")[0]
            state["objetivo"] = goal[:1].upper() + goal[1:]
        else:
            state["objetivo"] = analysis.goal or self._goal(setup, state)
        # las leves se curan solas a los LIGHT_TURNS turnos, si antes no ha cambiado el paso
        # (recibida en el turno t, dura de t a t+LIGHT_TURNS-1 y se cura al terminar ese)
        for healed in conseq.heal(state.get("consecuencias") or [], "leve", turn - conseq.LIGHT_TURNS + 2):
            messages.append(("tarot", f"Se te pasa: {conseq.label(healed)}"))
        story.save_state(state)
        for role, content in messages:  # se guardan para verlos al volver a abrir la partida
            self.store.add_message(conversation_id, role, content)
        return {"messages": [{"role": role, "content": content} for role, content in messages],
                "objetivo": state["objetivo"], "consecuencias": self._consequences_view(state),
                "fin_aventura": bool(state.get("fin_aventura")), "reloj": self._clock_view(setup, state),
                "progreso": self._progress_view(setup, state), "emociones": emotions,
                "tejer": state.get("tejer") is not None, "pista": self._hint_ready(setup, state)}

    # --- la pausa entre partes: leer toda la memoria y planear lo que viene ---

    def weave(self, conversation_id: int) -> dict | None:
        """La pausa al llegar a un gran momento («La historia se está tejiendo…»). Si empieza una parte nueva, la IA
        lee antes TODA la memoria (review.py) y escribe un repaso; con él se planea la parte (_prepare_missions).
        None si la partida no existe; sin mensajes si no había nada pendiente."""
        if self.store.get(conversation_id) is None:
            return None
        story = self.story(conversation_id)
        with self._analysis_lock, self._text_turn():
            return self._weave(conversation_id, story)

    def _weave(self, conversation_id: int, story: Story) -> dict:
        state = story.load_state()
        step = state.pop("tejer", None)
        setup = story.load_setup() or {}
        kinds = self._kinds(setup)
        if step is None or not setup.get("mundo") or step >= len(kinds):
            story.save_state(state)
            return {"mensajes": []}
        new_part = kinds[step] == "suceso"
        summary = ""
        if new_part:
            n = kinds[:step + 1].count("suceso") + 1
            try:
                with self._measure(story, "repaso"):
                    summary = review.review(self.client, self._memory_sections(story, setup, state), n - 1,
                                            setup.get("nombre", ""))
            except (OSError, ValueError):
                summary = ""  # sin repaso se planea como antes: con lo último que ha pasado
            if summary:
                state["repaso"] = summary
        setup = self._prepare_missions(story, setup, step, state, summary)
        messages = []
        if new_part:
            n, goal = self._part(setup, state)
            messages.append(("tarot", f"**La historia se teje** · Parte {n}" + (f": {goal}" if goal else "")))
        story.save_state(state)
        for role, content in messages:
            self.store.add_message(conversation_id, role, content)
        return {"mensajes": [{"role": role, "content": content} for role, content in messages],
                "objetivo": state.get("objetivo") or self._goal(setup, state)}

    def _memory_sections(self, story: Story, setup: dict, state: dict) -> list[tuple[str, list[str]]]:
        """Toda la memoria de la partida, por apartados, para el repaso entre partes. Lo archivado en el Diario no
        entra (el jugador lo ha apartado). De lo más antiguo a lo más reciente: si hay que condensar, se condensa
        antes lo antiguo."""
        world = setup.get("mundo") or {}
        diary = memory.load(story.diary_path)
        archived = {memory.without_turn(a) for a in diary[memory.ARCHIVE]}
        chronicle = [c for c in story.load_chronicle() if memory.without_turn(c) not in archived]
        n, goal = self._part(setup, state)
        hilos = threads.load(story.threads_path)
        faces = []
        for c in story.characters.all():
            if not c.sections.get(ROLE):
                continue
            bits = [f"papel: {c.sections[ROLE]}"]
            if c.sections.get(WANTS):
                bits.append(f"quiere: {c.sections[WANTS]}")
            if c.sections.get(arcs.LINKS):
                bits.append("lazos: " + " ".join(c.sections[arcs.LINKS].split()))
            last = state.get("ultimo_turno_visto", {}).get(c.name)
            bits.append(f"visto por última vez en el turno {last}" if last else "aún no ha salido en escena")
            bits += [memory.without_turn(m) for m in c.memories[-3:]]
            faces.append(f"{c.name}: " + "; ".join(" ".join(str(b).split()) for b in bits))
        moves = [f"{m['nombre']} movió ficha fuera de escena ({'le salió bien' if not m.get('invertida') else 'se le torció'})"
                 for m in state.get("movimientos", [])]
        situation = [f"Objetivo final: {world['objetivo_final']}" if world.get("objetivo_final") else "",
                     f"Objetivo de la parte {n}, que termina: {goal}" if goal else "",
                     f"Secreto del mundo (el protagonista ha visto {state.get('pistas', 0)} pistas): {world['secreto']}"
                     if world.get("secreto") else "",
                     offscreen.threat_line(state.get("amenaza", 0))]
        return [("Lo que pasó hace tiempo (resumen)", story.load_summary()),
                ("Los pasos de la aventura", story.load_log()),
                ("Crónica, turno a turno", chronicle),
                ("Lo que el jugador quiere tener siempre presente", diary[memory.ALWAYS]),
                ("Hilos abiertos", [threads.text_of(t) for t in hilos[threads.OPEN]]),
                ("Decisiones del protagonista", [d["texto"] for d in state.get("decisiones", [])]),
                ("Los rostros", faces),
                ("Fuera de escena", moves),
                ("Dónde estamos", situation)]

    @staticmethod
    def _act(kinds: list[str], step: int) -> str:
        """«Acto II · » para las mini-misiones de las 9Qs (según los sucesos que van antes); "" en lo demás."""
        if step >= len(kinds) or kinds[step] != "mision" or "climax" not in kinds or kinds.count("suceso") < 3:
            return ""
        before = kinds[:step].count("suceso")
        return ("Acto I · ", "Acto II · ", "Acto II · ", "Acto III · ")[min(before, 3)]

    def _log_step(self, story: Story, state: dict, setup: dict, steps: list, kinds: list[str], step: int,
                  turn: int) -> None:
        """Apunta en aventura.md cómo terminó el paso: lo que la crónica recogió mientras duraba (sin llamar a la IA)."""
        since = state.get("inicio_paso", 0)
        facts = [line.partition(") ")[2] for line in story.load_chronicle()
                 if line.startswith("(Turno ") and since <= int(line[7:].partition(")")[0] or 0) <= turn]
        result = " ".join(facts[-3:]) or "pasó sin nada destacado."
        story.add_log(state.get("aventura", 1), f"{self._act(kinds, step)}{steps[step][0]}: {result}")

    def _prepare_missions(self, story: Story, setup: dict, step: int, state: dict | None = None,
                          summary: str = "") -> dict:
        """Al llegar a un gran momento (lo que mueve el mundo o el clímax), con lo que ya ha pasado: la IA concreta
        cómo ocurre ese momento en esta historia (se guarda en state["momentos"], si llega `state`) y prepara los
        lugares de las mini-misiones que vienen detrás (hasta el siguiente suceso o el clímax). Una sola llamada.
        Si la IA falla, el narrador sigue con la plantilla e improvisa los lugares."""
        kinds, world = self._kinds(setup), setup["mundo"]
        missing, first = 0, 0
        if setup.get("duracion") in DURATIONS:
            after = kinds[step + 1:]
            coming = next((i for i, k in enumerate(after) if k != "mision"), len(after))
            start = mission_index(kinds, step + 1)
            missing = max(0, start + coming - len(world.get("localizaciones", []))) if coming else 0
            first = start + coming - missing
        steps = self._steps(setup, state)
        event = steps[step] if state is not None and step < len(steps) else ()
        if not missing and not event:
            return setup
        moment = {0: "enlace", 1: "revelacion"}.get(kinds[:step].count("suceso"), "crisis")
        told = story.load_log()[-LOG_SENT:] + story.load_chronicle()[-6:]
        if summary:  # el repaso de toda la memoria (la pausa entre partes): va primero, es lo que más pesa
            told.insert(0, f"Repaso de toda la historia hasta aquí: {summary}")
        pending = threads.load(story.threads_path)[threads.OPEN]
        if pending:
            told.append("Hilos que siguen abiertos: " + " ".join(threads.text_of(t) for t in pending))
        if state is not None and (chosen := decisions.story_line(state.get("decisiones", []))):
            told.append(chosen)
        if state is not None:
            told.append(f"Pistas del secreto que ha visto el protagonista: {state.get('pistas', 0)}.")
        if fixed := memory.always_line(memory.load(story.diary_path)):
            told.append(fixed)
        part = {} if event and kinds[step] == "suceso" else None  # empieza una parte nueva
        try:
            act = omens.act_card(setup, kinds[:step + 1].count("suceso") + 1) if part is not None else ""
            with self._measure(story, "parte"):
                new, happens = prepare_event(self.client, setup, "\n".join(told), first, missing, moment,
                                             self.used_names.recent(), event, part, act)
        except (OSError, ValueError):
            return setup
        if happens:
            state.setdefault("momentos", {})[str(step)] = happens
        if part:
            n = kinds[:step + 1].count("suceso") + 1
            if part.get("cierre"):
                story.add_log(state.get("aventura", 1), f"Cierre de la parte {n - 1}: {part['cierre']}")
            if part.get("objetivo"):
                state.setdefault("partes", {})[str(n)] = part["objetivo"]
        if not new:
            return setup
        # si faltaban lugares de antes (una llamada fallida), se rellenan en orden
        world = world | {"localizaciones": world.get("localizaciones", [])[:first] + new}
        setup = setup | {"mundo": world}
        story.save_setup(setup)
        self.used_names.add(*(p.partition(":")[0] for p in new))
        return setup

    def _progress_view(self, setup: dict, state: dict) -> dict | None:
        """Por dónde va la aventura, sin spoilers (solo números): {"aventura", "paso", "total"} o, tras el clímax,
        {"aventura", "terminada": True}. None si la partida no tiene pasos."""
        steps = self._steps(setup)
        if not steps:
            return None
        i, n = min(state.get("paso", 0), len(steps) - 1), state.get("aventura", 1)
        return {"aventura": n, "terminada": True} if i == len(steps) - 1 else {"aventura": n, "paso": i + 1,
                                                                             "total": len(steps) - 1}

    def _clock_view(self, setup: dict, state: dict) -> dict | None:
        clock = self._climax_clock(setup, state)
        return {"valor": clock, "total": CLIMAX_CLOCK} if clock is not None else None

    # --- tras el clímax: terminar aquí u otra aventura en el mismo mundo ---

    def end_story(self, conversation_id: int) -> bool:
        """«Terminar aquí»: el próximo turno, el narrador cuenta el epílogo y la partida se cierra."""
        story = self.story(conversation_id)
        state = story.load_state()
        if not state.pop("fin_aventura", False) or self.store.get(conversation_id) is None:
            return False
        state["final"] = "epilogo"
        story.save_state(state)
        return True

    def next_adventure(self, conversation_id: int) -> dict | None:
        """«Otra aventura»: una carta decide qué cambia en el mundo y una tirada nueva trae amenazas, misión,
        lugares y pasos nuevos, con el mismo mundo y los mismos personajes. Devuelve {"mensajes"} o {"error"}."""
        story = self.story(conversation_id)
        setup, state = story.load_setup(), story.load_state()
        if not setup or not setup.get("mundo") or not state.get("fin_aventura") or self.store.get(conversation_id) is None:
            return None
        decks = state.get("mazos") or new_decks(self.rng)
        change = draw_vision(decks, self.rng)
        # una tirada de actos nueva: con las mismas cartas, la segunda aventura repetía el rumbo de la primera
        acts = {omens.SETUP_KEY.format(key): c["carta"] + (", invertida" if c["invertida"] else "")
                for key, c in ((key, draw_vision(decks, self.rng)) for key in omens.STORY_CARDS)}
        setup = setup | acts
        spread = omens.stored(setup) + [{"posicion": key} | draw_vision(decks, self.rng) for key in POSITIONS
                                        if key not in (ROMANCE_ROLE[0], "situacion")]
        characters = story.characters.all()
        people = [f"{c.name} ({c.sections[ROLE]})" if c.sections.get(ROLE) else c.name for c in characters]
        told = story.load_summary()[-SUMMARY_SENT:] + story.load_log()[-LOG_SENT:] + story.load_chronicle()[-6:]
        if chosen := decisions.story_line(state.get("decisiones", [])):
            told.append(chosen)
        if fixed := memory.always_line(memory.load(story.diary_path)):
            told.append(fixed)
        # como en el primer mundo: elementos de esta aventura, papeles nuevos (los de personaje mandan) y giros sembrados
        chosen = elements.choose(setup, self.rng)
        main_key = plots.of(setup)[0]  # aventura nueva, tipo de trama nuevo (sin repetir el anterior al azar)
        setup["trama_tipo"] = plot_types.choose(main_key, setup, self.rng, avoid=setup.get("trama_tipo", ""))
        if wants_romance(setup) and not setup.get("romance_tipo"):  # el romance sigue siendo del mismo tipo
            setup["romance_tipo"] = romance.choose(setup, self.rng)
        setup["papeles"] = plots.deal_roles(setup, chosen, self.rng)
        shape = new_shape(setup.get("duracion", ""), self.rng, setup)
        setup["rotacion"] = shape["rotacion"]
        setup["estructura_ambiente"] = shape.get("estructura_ambiente", "")
        try:
            world, faces, changed = generate_next(self.client, setup, "\n".join(told), people, change, spread,
                                                  self.used_names.recent(), seeded=chosen)
        except (OSError, ValueError) as e:
            return {"error": f"No se pudo preparar la siguiente aventura: {e}"}
        world |= shape
        setup.pop("rotacion", None)
        setup.pop("estructura_ambiente", None)
        self._cast_next(story, characters, faces, world, setup)
        steps = [draw_vision(decks, self.rng) for _ in self._steps(setup | {"mundo": world})[:-1]]
        healed = (conseq.heal(state.get("consecuencias") or [], "moderada")
                  + conseq.heal(state.get("consecuencias") or [], "leve"))
        for key in ("fin_aventura", "reloj", "climax_resuelto", "prueba", "turnos_en_paso", "momentos", "partes", "tema", "amenaza", "arcos", "probado",
                    "tejer", "repaso"):
            state.pop(key, None)
        state |= {"mazos": decks, "tirada": spread, "cartas_pasos": steps, "paso": 0,
                  "elementos": elements.deal(chosen, self._kinds(setup | {"mundo": world}), decks, self.rng,
                                             step_faces(world, setup.get("duracion", ""))),
                  "inicio_paso": state.get("turno", 0) + 1,
                  "aventura": state.get("aventura", 1) + 1, "objetivo": world["objetivo"].rstrip(".")}
        story.save_setup(setup | {"mundo": world})
        story.save_state(state)
        self.used_names.add(*(f["nombre"] for f in faces), *(p.partition(":")[0] for p in world["localizaciones"]))
        messages = [f"**El mundo cambia** · {label(change['carta'], change['invertida'])}" + (f"\n\n{changed}" if changed else ""),
                    *(f"Se te cura: {conseq.label(h)}" for h in healed),
                    "**La tirada de esta aventura** · " + " · ".join(f"{c['titulo']}: {c['carta']}"
                                                                    for c in omens.story_view(setup)),
                    f"**Nueva aventura** · {world['resumen']}" if world.get("resumen") else "**Nueva aventura**"]
        for m in messages:
            self.store.add_message(conversation_id, "tarot", m)
        return {"mensajes": messages, "objetivo": state["objetivo"], "consecuencias": self._consequences_view(state),
                "progreso": self._progress_view(setup | {"mundo": world}, state)}

    @staticmethod
    def _cast_next(story: Story, characters: list[Character], faces: list[dict], world: dict, setup: dict) -> None:
        """Los rostros de la nueva aventura: los que ya existían cambian de papel (el interés romántico lo sigue
        siendo); los nuevos nacen con su ficha. Los que no tienen papel en esta aventura se quedan sin él."""
        romance = ROMANCE_ROLE[1]
        roles = {}
        for face in faces:
            known = CharacterBook.find(face["nombre"], characters)
            if known is None:
                known = Character(face["nombre"], face.get("quien", ""), {THOUGHTS: "", MEMORIES: ""}
                                  | ({PRONOUNS: face["pronombres"]} if face.get("pronombres") else {}))
                known.set_feelings(dict(feel.START) | {name: feel.CUSTOM_START for name, _ in custom_feelings(world)})
                characters.append(known)
            roles[known.name] = face
        for c in characters:
            was_romantic = c.sections.get(ROLE, "").endswith(romance)
            face = roles.get(c.name)
            role = face["papel"] if face else ""
            if was_romantic:
                role = f"{role} y {romance}" if role else romance
            c.sections[ROLE] = role
            if face:
                for section, key in ((SEEMS, "aparenta"), (WANTS, "quiere"), (HIDES, "oculta"), (COMPASS, "brujula")):
                    if face.get(key):
                        c.sections[section] = face[key]
            story.characters.save(c)
        world["rostros"] = [f"{c.name}: {c.sections[ROLE]}" for c in characters if c.sections.get(ROLE)]

    @staticmethod
    def _pending_consequence(state: dict) -> str:
        """«moderada y física» si el turno que se analiza dejó una consecuencia sin nombre; si no, ""."""
        slots, i = state.get("consecuencias") or [], state.get("consecuencia_pendiente")
        return f"{slots[i]['gravedad']} y {slots[i]['tipo']}" if i is not None and i < len(slots) and slots[i] else ""

    def _step_goal(self, setup: dict, state: dict, steps: list, i: int) -> str:
        """Lo que el analista comprueba en el paso i (world.step_goal); "" en el último («Después»)."""
        if i >= len(steps) - 1:
            return ""
        kinds = self._kinds(setup)
        return step_goal(steps[i][0], steps[i][1], kinds[i] if i < len(kinds) else "",
                         state.get("momentos", {}).get(str(i), ""))

    def hint_ready(self, conversation_id: int) -> bool:
        story = self.story(conversation_id)
        return self._hint_ready(story.load_setup() or {}, story.load_state())

    def _hint_ready(self, setup: dict, state: dict) -> bool:
        """¿Se ofrece «Pedir pista»? En una misión, tras HINT_AFTER turnos sin avanzar (charlar no cuenta)."""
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
        i = min(state.get("paso", 0), len(steps) - 1)
        last = "\n".join(m.content for m in conversation.turns()[-4:])[-2000:]
        prompt = HINT_PROMPT.format(goal=self._goal(setup, state) or "seguir la historia",
                                    check=self._step_goal(setup, state, steps, i) or "-",
                                    plan=f"{steps[i][0]}: {steps[i][1]}"[:900],
                                    present=", ".join(state.get("presentes", [])) or "nadie con nombre",
                                    place=state.get("lugar", "") or "-", theme=state.get("tema", "") or "-",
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
            if is_minor(setup):  # con protagonista menor, ni atracción ni obsesión
                signals = {k: v for k, v in signals.items() if k not in ("atracción", "obsesión")}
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
                       book: CharacterBook, messages: list) -> list[Character]:
        """Quién queda en escena. Los nombres sin ficha esperan en "pendientes" hasta salir en
        APPEARANCES_TO_CREATE turnos distintos; entonces se crea su ficha."""
        pending = state.setdefault("pendientes", {})
        present = []
        for seen in analysis.present:
            name = seen["nombre"]
            character = book.find(name, characters)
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
                character.set_feelings(dict(feel.START))  # los propios de la historia se añaden al moverse
                book.save(character)
                characters.append(character)
                del pending[slug(name)]
                messages.append(("note", f"Nueva ficha: **{character.name}**"
                                         + (f" — {character.description}" if character.description else "")))
            else:  # lo que aún no tenía su ficha (aspecto o pronombres) se apunta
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
