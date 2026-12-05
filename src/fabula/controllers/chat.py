import contextlib
import inspect
import random
import shutil
import threading
import zlib
from collections.abc import Iterator
from pathlib import Path

from fabula.models.analyst import analyze, summarize
from fabula.models.characters import (CLASH, HIDES, LOOKS, MEMORIES, PROFILE, PRONOUNS, ROLE, SEEMS, THOUGHTS, WANTS, Character, CharacterBook,
                                      mentioned, same_person, slug)
from fabula.models.conversation import Conversation, Message
from fabula.models import feelings as feel
from fabula.models.conversation_store import ConversationStore
from fabula.models.llm_client import OllamaClient
from fabula.models.story import Story
from fabula.models.tarot import discard, draw, draw_vision, label, new_decks
from fabula.models import trial
from fabula.models import consequences as conseq
from fabula.models import arcs, cast, decisions, elements, memory, offscreen, omens, persona, plots, portraits, threads
from fabula.models.narrator_prompt import voice_block
from fabula.models.used_names import UsedNames
from fabula.models.world import (world_card, roll_definers, is_minor, minor_safe, age_rule, describe_protagonist, suggest_concepts, suggest_names, APTITUDES, INTENSITY, generate_next, DEFINERS, FANTASY, POSITIONS, ROMANCE_ROLE, adventure_kinds, adventure_steps, aptitude_lines, aptitudes,
                                 card_name, custom_feelings, definers, free_names, generate as generate_world, narrator_view, place_line,
                                 kinds, player_line, public_view, scale_rule, spread_positions, titles, wants_romance, romance_wish,
                                 DURATIONS, mission_index, prepare_event)


MAX_PRESENT = 3          # personajes en escena con ficha completa para el narrador
MAX_ABSENT = 6           # personajes fuera de escena que se le recuerdan (los vistos más recientemente)
RECENT_TURNS = 6         # turnos que el narrador recibe enteros; los anteriores, resumidos
SUMMARY_CHUNK = 4        # turnos que se resumen de una vez (en 2-3 frases)
LOG_SENT = 12            # líneas del registro de la aventura que recibe el narrador (una por paso terminado)
SUMMARY_SENT = 15        # trozos de resumen que se envían (~40 tokens cada uno)
MIN_STEP_TURNS = 2       # turnos mínimos en cada paso de la aventura (para que no corra)
MAX_STEP_TURNS = 10      # si en estos turnos no se cumple el paso, se pasa al siguiente igualmente
PUSH_TURNS = 3           # los últimos turnos antes de ese tope: el pulso empuja hacia el paso en vez de cortarlo de golpe
COMEBACK_GAP = 6         # turnos sin tocar un hilo o sin ver a un rostro para que el pulso lo traiga de vuelta
COMEBACK_EVERY = 5       # turnos entre una vuelta y la siguiente
INFLUENCE_MAX = 3        # cartas de Influencia: se empieza con estas y no se pasa de aquí
OBSESSION_CHANCE = {"nunca": 0.0, "a veces": 0.25, "siempre": 1.0}  # de que haya un obsesivo secreto
CLIMAX_CLOCK = 4         # casillas del reloj del clímax: un éxito total marca 2 y uno con precio, 1
CLIMAX_TURN_LIMIT = 20   # si en estos turnos no se llena el reloj, el clímax termina igualmente (que nunca se atasque)
APPEARANCES_TO_CREATE = 2  # turnos distintos en que debe salir un nombre para crearle ficha (evita figurantes)
PENDING_FORGET = 20      # turnos sin volver a salir tras los que se olvida un nombre pendiente
# el pulso de cada turno lo echa Python a suertes, según el ritmo elegido (no la IA, que tiende a meter peligro siempre):
# ritmo → (probabilidad de tensión, máximo de turnos de tensión seguidos, máximo de respiros seguidos)
KNOWN_AFTER = 3  # escenas con un rostro para que su ficha diga lo que quiere y cómo choca contigo
RHYTHM = {"tranquilo": (0.35, 1, 3), "equilibrado": (0.5, 2, 2), "trepidante": (0.65, 3, 1)}
WORLD_CHARS = 5500       # lo que suele ocupar el JSON de un mundo: para enseñar el avance en porcentaje
SLOW_WORLD = ("La IA de este ordenador ha tardado demasiado en crear el mundo. Prueba el modelo Ligero o, mejor, "
              "una IA de internet: pulsa «Cambiar» junto al modelo y elige «En internet, con tu clave».")
PROTAGONIST_FILE = "protagonista.png"  # su retrato (no tiene ficha); ningún personaje se llama así por slug
PORTRAIT_MAX_BYTES = 8 * 1024 * 1024  # retratos que pone el jugador (la página ya los reduce antes de enviarlos)
IMAGE_SIGNATURES = (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"RIFF")  # PNG, JPG, GIF y WEBP (RIFF…WEBP)
EVENT_TURNS = (1, 4)    # turnos mínimos y máximos de un paso que mueve el mundo (Q3, Q5, Q6): un golpe, no una escena
PULSE = {
    # «tension» se completa con la tensión propia de la trama (plots.py: en romance, emocional, no peligro)
    "tension": "Pulso de este turno: tensión. Trae {tension}, aunque sea pequeño, ligado al tema de la escena y "
               "que estorbe o complique la misión.",
    "prueba_suave": "Ya ha habido mucha tensión seguida: narra el resultado de la prueba sin añadir complicaciones "
                    "nuevas, y que al final la escena respire.",
    "respiro": "Pulso de este turno: respiro. Nada de peligros ni problemas nuevos: calma, cercanía, humor, un "
               "descubrimiento o un momento entre personajes. Cierra con un gancho suave (una pregunta, una mirada, "
               "una invitación).",
    "empuje": "Pulso de este turno: la escena lleva tiempo sin avanzar. Desde el tema de la escena, que algo o alguien "
              "acerque al protagonista a lo que pide este paso, de forma natural (una noticia, una visita, una pista, "
              "una prisa). No lo resuelvas por él.",
    # «retomar» se completa con lo que vuelve (_comeback): un hilo antiguo o un rostro que lleva tiempo sin salir
    "retomar": "Pulso de este turno: vuelve algo que se había quedado atrás: {retomar} Tráelo desde el tema de la "
               "escena, sin forzarlo y sin peligros nuevos.",
}


class ChatController:
    """Coordina la Vista con los modelos: partidas guardadas, sus fichas de personajes y el cliente de Ollama.

    Cada turno tiene dos pasos:
      1. send():         el narrador cuenta lo que pasa (en streaming, para leerlo según se escribe).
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
                new, readings = roll_definers(self.client, setup, cards, keep)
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
            with self._text_turn():  # «Regenerar mundo» mientras se pintan retratos: tras el que esté a medias
                world, faces = generate_world(self.client, setup, spread, used=self.used_names.recent(),
                                              on_progress=lambda n: self.world_progress.__setitem__(conversation_id, n))
        except TimeoutError:
            return {"error": SLOW_WORLD}
        except (OSError, ValueError) as e:
            return {"error": SLOW_WORLD if "timed out" in str(e) else f"No se pudo crear el mundo: {e}"}
        finally:
            self.world_progress.pop(conversation_id, None)
            self.inventing.pop(conversation_id, None)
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
                 "elementos": elements.deal(elements.choose(setup, self.rng), self._kinds(setup | {"mundo": world}),
                                            decks, self.rng)}
        story.save_state(state | ({"obsesivos": [obsessive]} if obsessive else {}))
        self.used_names.add(world["nombre"], *(f["nombre"] for f in faces),
                            *(p.partition(":")[0] for p in world["localizaciones"]))
        return {"world": public_view(world, faces, titles(setup)), "mundo": world_card(world, faces, titles(setup)),
                "tirada": self._spread_view(spread, setup),
                "ficha": self._player_sheet(setup | {"mundo": world}),
                "prologo": label(steps[0]["carta"], steps[0]["invertida"]) if steps else ""}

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
                     "papel": role, "aspecto": c.sections.get(LOOKS, ""), "aparenta": c.sections.get(SEEMS, ""), "quiere": c.sections.get(WANTS, "") if known else "",
                     "lazos": c._items(arcs.LINKS), "choque": c.sections.get(CLASH, "") if known else "", "pronombres": c.sections.get(PRONOUNS, ""), "pensamientos": c.thoughts, "recuerdos": c.memories,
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
                "resueltos": rows([threads.text_of(t) for t in hilos[threads.CLOSED]])[::-1][:15]}

    DIARY_ACTIONS = {"siempre": ("añadir", "corregir", "quitar"), "hilos": ("fijar", "corregir", "archivar"),
                     "decisiones": ("corregir",), "momentos": ("fijar", "corregir", "archivar"),
                     "resumen": ("corregir",), "archivo": ("recuperar",), "resueltos": ("recuperar",)}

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
        # arriba lo que casi no cambia (Ollama lo reutiliza de un turno a otro); abajo lo que cambia cada turno
        extra = [m for m in [self._setup_message(story), self._always_message(story), self._summary_message(story),
                             self._log_message(story)] if m]
        pulse = self._pulse(story.load_setup() or {}, state, story)
        event, event_line = self._event(story, story.load_setup() or {}, state, pulse)
        tail = [m for m in [self._scene_message(story, state, text, pulse, event_line),
                            self._trial_message(state.get("prueba"), choice, own_telling,
                                                story.load_setup() or {})] if m]
        setup_now = story.load_setup() or {}
        epilogue = state.get("final") == "epilogo"
        if epilogue:
            tail.append(Message("system", "La aventura ha terminado y el jugador quiere cerrar la historia aquí. "
                                          "Cuenta el final: un epílogo de 100 a 160 palabras con lo que fue del "
                                          "protagonista y de los personajes. No dejes nada abierto ni preguntes."))
        # voz, intensidad, forma y longitud: todo junto y solo aquí, lo último antes de la acción (es lo que más pesa)
        if voice := voice_block(setup_now.get("narrador", ""), setup_now.get("prosa", ""), setup_now.get("registro", ""),
                                INTENSITY.get(setup_now.get("intensidad"), ""), self.rng, epilogue):
            tail.append(Message("system", voice))
        conversation.add("user", text)
        window = conversation.context_window(self.history_tokens, extra, tail, skip=state.get("resumidos", 0))
        fits = sum(1 for m in window if m.role in ("user", "assistant")) - 1  # turnos anteriores que han cabido…
        if fits >= len(conversation.turns()) - state.get("resumidos", 0) - 1:  # …si no ha quedado ninguno fuera
            fits = None
        reply = []
        try:
            with self._text_turn():  # si se están pintando retratos, espera al que está a medias
                for chunk in self.client.stream_chat(window):
                    reply.append(chunk)
                    yield chunk
        except OSError as e:  # URLError y los errores de Ollama o de la API son OSError
            yield f"\n\n*No puedo hablar con la IA: {e}*"
            return  # no se guarda nada: así no queda un turno sin respuesta
        self.store.add_message(conversation.id, "user", text)
        self.store.add_message(conversation.id, "assistant", "".join(reply))
        state = story.load_state()
        # la racha del pulso; una prueba narrada cuenta como tensión, y el prólogo, el giro y el clímax la cortan
        kind = "tension" if pulse == "prueba_suave" else pulse or ("tension" if "resultado" in state.get("prueba", {}) else "")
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
        if getattr(self.client, "last_usage", None):  # tokens reales, para medir (ver estado.json)
            state["tokens_ultimo_turno"] = self.client.last_usage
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

    def judge(self, conversation_id: int, text: str) -> dict | None:
        """El árbitro mira si lo que intenta el jugador tiene riesgo. None si la partida no existe.
        Sin mecánicas de juego o sin aptitudes (partidas antiguas), nunca hay riesgo."""
        conversation, setup = self.store.get(conversation_id), self.story(conversation_id).load_setup()
        if conversation is None or setup is None:
            return None
        apt = aptitudes(setup.get("mundo"))
        if setup.get("mecanicas") == "no" or not apt:
            return {"riesgo": False}
        turns = conversation.turns()
        scene = turns[-1].content[-600:] if turns and turns[-1].role == "assistant" else ""
        burdens = [conseq.label(e) for e in conseq.active(self.story(conversation_id).load_state().get("consecuencias"))]
        try:
            with self._text_turn():
                return trial.judge(self.client, text, scene, apt, burdens, self._climax_clock(setup, self.story(
                    conversation_id).load_state()) is not None)
        except (OSError, ValueError) as e:  # sin árbitro se sigue jugando: el jugador aún puede pulsar «Arriesgar»
            return {"riesgo": False, "error": f"El árbitro no ha respondido: {e}"}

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

    def _climax_clock(self, setup: dict, state: dict) -> int | None:
        """Las casillas llenas del reloj del clímax si estamos en el clímax y se juega con mecánicas; si no, None."""
        steps = self._steps(setup)
        if (len(steps) < 2 or state.get("paso", 0) != len(steps) - 2 or setup.get("mecanicas") == "no"
                or not aptitudes(setup.get("mundo"))):
            return None
        return state.get("reloj", 0)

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

    @staticmethod
    def _trial_message(t: dict | None, choice: str, own_telling: str, setup: dict) -> Message | None:
        """La prueba resuelta, para el narrador: una o dos líneas, sin números."""
        if not t or "resultado" not in t:
            return None
        result = t["resultado"]
        choice = t.get("eleccion") or choice
        key = (choice if choice in ("precio", "retirarse") else "precio") if result == "complicacion" else result
        # el fallo, según la trama y con qué lo intentaba (en un romance, fallar con Empatía trae celos, no peligros)
        told = (f"No lo consigue y algo cambia a peor: {plots.main(setup)['fallo'][t['palo']]}. Nunca «no pasa nada»."
                if key == "fallo" else trial.NARRATION[key])
        line = f"Prueba de {APTITUDES[t['palo']]} ({t['dificultad']}): {trial.RESULTS[result]}. {told}"
        if result == "total" and own_telling.strip():
            line += f" El jugador cuenta cómo lo consigue: «{' '.join(own_telling.split())}». Respétalo y sigue desde ahí."
        c = t.get("consecuencia")
        if t.get("climax_resuelto") and not (c and c.get("final")):
            line += " Con esto se resuelve el clímax a favor del protagonista: narra el desenlace y lo que le cuesta."
        if c and c.get("final"):
            line += (" Es el golpe final: la historia llega a un final dramático (muerte, captura o exilio, según lo "
                     "ocurrido). Narra ese final y un breve epílogo, sin dejar nada abierto ni preguntar.")
        elif c:
            line += f" Le deja una consecuencia {c['gravedad']} y {c['tipo']}: que se vea en lo que ocurre."
        return Message("system", line + " Narra el resultado de lo que intenta el jugador en su último mensaje.")

    @staticmethod
    def _in_scene(characters: list[Character], state: dict, text: str) -> list[Character]:
        """Los que el analista vio en escena el turno pasado, más los que el jugador nombra ahora."""
        names = state.get("presentes", [])
        return [c for c in characters if c.name in names or mentioned(c.name, text)]

    @staticmethod
    def _setup_message(story: Story) -> Message | None:
        """Tipo de historia, mundo y protagonista: van en cada turno, no solo en el primero, para que no se olviden."""
        setup = story.load_setup()
        if not setup:
            return None
        lines = [f"Tipo de historia: {kinds(setup)}."]
        if setup.get("concepto"):  # la idea del jugador, en una frase
            lines.append(f"Concepto de la historia: {setup['concepto']}")
        if setup.get("registro"):  # el tono elegido en el formulario (las partidas de antes no lo tienen)
            lines.append(scale_rule(setup))
        if setup["tono"]:
            lines.append(f"Tono: {setup['tono']}")
        if setup["evitar"]:
            lines.append(f"Evita por completo, sin excepciones: {setup['evitar']}.")
        lines.append("Fantasía: " + FANTASY.get(setup.get("fantasia"), FANTASY["contenida"]))
        if wish := romance_wish(setup):  # quién y qué relación pidió el jugador: que no se olvide a mitad de partida
            lines.append("Interés romántico: " + wish)
        if setup.get("romance") == "no":
            lines.append("Sin romance: nadie se enamora del protagonista ni coquetea; las relaciones son de "
                         "amistad, rivalidad, lealtad, deuda o familia.")
        if setup["mundo"]:
            lines.append(narrator_view(setup["mundo"], titles(setup)))
            main = plots.main(setup)
            lines.append(f"Trama: {main['motor']}. Para cerrar el turno, ganchos propios de esta historia (son ejemplos: varíalos y no repitas el del turno anterior): "
                         f"{plots.fill(main['cierre'])}.")
        who = player_line(setup)
        if who == setup["nombre"]:
            who += " (invéntale un pasado acorde a la historia)"
        lines.append(f"Protagonista (el jugador, a quien narras como «tú»): {who}. "
                     f"Pronombres: {setup['pronombres']}; concuerda el género gramatical "
                     f"y que los demás personajes le llamen por su nombre.")
        if character := persona.rule(setup, story.load_state().get("caracter", [])):
            lines.append(character)
        lines.append("Personajes nuevos. " + age_rule(setup))  # la misma regla que al crear el mundo
        return Message("system", "\n".join(lines))

    @staticmethod
    def _romance_name(setup: dict) -> str:
        return next((r.partition(":")[0].strip() for r in (setup.get("mundo") or {}).get("rostros", [])
                     if r.endswith(ROMANCE_ROLE[1])), "")

    def _steps(self, setup: dict, state: dict | None = None) -> list[tuple[str, str]]:
        """Los pasos de la aventura de esta historia (vacío si no tiene mundo). Con `state`, la guía de cada lugar
        dice qué pasa por el camino según su carta; sin él (para los títulos), lo de por defecto."""
        world = setup.get("mundo")
        if not world:
            return []
        return adventure_steps(world, setup.get("nombre", ""), self._romance_name(setup), plots.resolve(setup),
                               (state or {}).get("cartas_pasos", []), setup.get("duracion", ""),
                               setup.get("narrador", ""))

    @staticmethod
    def _kinds(setup: dict) -> list[str]:
        """El tipo de cada paso (ver world.adventure_kinds); vacío si no hay mundo."""
        return adventure_kinds(setup["mundo"], setup.get("duracion", "")) if setup.get("mundo") else []

    def _step_line(self, setup: dict, state: dict, pulse: str = "") -> str:
        steps = self._steps(setup, state)
        if not steps:
            return ""
        i = min(state.get("paso", 0), len(steps) - 1)
        title, guide = steps[i]
        cards = state.get("cartas_pasos", [])
        # en un respiro, la carta solo tiñe el tono: una Torre («derrumbe, caos») no puede traer peligro ese turno
        tint = "solo el tono (este turno es de respiro)" if pulse == "respiro" else "el tono y lo que ocurre"
        card = (f" Carta de este paso: {label(cards[i]['carta'], cards[i]['invertida'])}; que tiña {tint}, "
                "sin nombrarla.") if i < len(cards) else ""
        clock = self._climax_clock(setup, state)
        if clock is not None:
            progress = "sin avances" if clock == 0 else "a punto" if clock >= CLIMAX_CLOCK - 1 else "a medias"
            climax = plots.fill(plots.main(setup)["climax"], self._romance_name(setup)).rstrip(".")
            guide = (f"{climax} (va {progress}). Solo se resuelve cuando el "
                     "protagonista lo consiga arriesgándose; mientras, cada intento cambia la situación y sube la "
                     "tensión. No lo resuelvas por tu cuenta.")
        happens = state.get("momentos", {}).get(str(i), "")  # escrito al llegar, con lo vivido
        if happens:
            guide += f" En esta historia, ocurre así: {happens}"
        if odd := self._odd_event(setup, state, i):
            guide += " " + odd
        return " ".join([f"Paso de la aventura ({i + 1}/{len(steps)}), {title}: {guide}{card} "
                         "Llévalo con naturalidad, sin anunciarlo; el jugador puede desviarse y el mundo reacciona.",
                         *elements.narrator_lines(state.get("elementos", []), i)])

    def _odd_event(self, setup: dict, state: dict, i: int) -> str:
        """«Lo extraño» (plots.py), en la última mini-misión del acto I (la que va antes del enlace). Salía siempre
        igual y en el mismo turno; ahora cada partida elige una sola de sus formas y el turno del paso en que llega
        (el primero o el segundo), con una semilla fija por partida y aventura: no cambia de un turno a otro, pero
        no es predecible. "" si no toca. (Antes world lo metía en el texto del paso y aquí se recortaba buscando
        frases exactas: cambiar una coma en world.py lo rompía sin avisar.)"""
        kinds = self._kinds(setup)
        if setup.get("duracion") not in DURATIONS or "suceso" not in kinds or i != kinds.index("suceso") - 1:
            return ""
        world = setup.get("mundo") or {}
        seed = zlib.crc32(f"{world.get('nombre', '')}|{state.get('aventura', 1)}".encode())
        if state.get("turnos_en_paso", 0) != seed // 7 % 2:  # en un solo turno, y no siempre el mismo
            return ""
        text = plots.fill(plots.main(setup)["extraño"], self._romance_name(setup), world.get("amenaza_acecho", ""))
        head, _, options = text.partition(": ")
        items = [o.strip() for o in options.split(",") if o.strip()]
        odd = f"{head} ({items[seed % len(items)]})" if items else head
        return f"Además, una sola vez en esta escena, ocurre {odd}, sin explicarlo todavía; que nazca de lo que pasa."

    def _part(self, setup: dict, state: dict) -> tuple[int, str]:
        """(número de la parte de la aventura en que estamos, su objetivo). Cada gran momento que mueve el mundo
        (enlace, revelación, giro) abre una parte nueva, cuyo objetivo se escribe al llegar, con lo vivido
        (_prepare_missions); el de la primera es la misión. (0, "") si la partida no tiene pasos."""
        kinds = self._kinds(setup)
        if not kinds:
            return 0, ""
        n = kinds[:state.get("paso", 0) + 1].count("suceso") + 1
        goal = state.get("partes", {}).get(str(n), "")
        if not goal and n == 1:
            goal = (setup.get("mundo") or {}).get("mision", "").rstrip(".")
        return n, goal

    def _echo(self, setup: dict, state: dict) -> dict | None:
        """La decisión que vuelve en el turno que se va a narrar: en las mini-misiones o después de la aventura,
        y no cuando hay una prueba que narrar o un final (ya traen lo suyo). None si no toca ninguna."""
        kinds, i = self._kinds(setup), state.get("paso", 0)
        if (kinds and (i >= len(kinds) or kinds[i] not in ("mision", "despues"))) or state.get("final") \
                or "resultado" in state.get("prueba", {}):
            return None
        return decisions.due(state.get("decisiones", []), state.get("turno", 0) + 1)

    def _past_test(self, setup: dict, state: dict) -> str:
        """Una vez por parte, en el segundo turno de una mini-misión (arcs.TEST_TURN): lo que le pesa al protagonista (partes
        impares) o lo que busca (pares) se le pone delante. "" si no toca."""
        kinds, i = self._kinds(setup), state.get("paso", 0)
        if i >= len(kinds) or kinds[i] != "mision" or state.get("turnos_en_paso", 0) < arcs.TEST_TURN \
                or "resultado" in state.get("prueba", {}):  # desde el segundo turno: si otro suceso le gana, espera
            return ""
        part = self._part(setup, state)[0]
        if part in state.get("probado", []):
            return ""
        defs = definers(setup)
        kind = "pesa" if part % 2 else "buscas"
        if not defs.get(kind):
            kind = "buscas" if kind == "pesa" else "pesa"
        return arcs.test_line(kind, defs[kind].rstrip(".")) if defs.get(kind) else ""

    def _arc_lines(self, setup: dict, state: dict, present: list[Character]) -> list[str]:
        """El arco de los rostros que están en escena, según la parte de la aventura."""
        kinds = self._kinds(setup)
        if not kinds:
            return []
        n, parts = self._part(setup, state)[0], kinds.count("suceso") + 1
        step = arcs.stage(n, parts)
        return [arcs.arc_line(c.name, step, state.get("arcos", {}).get(c.name)) for c in present if c.sections.get(ROLE)]

    def _landmarks(self, setup: dict) -> tuple[int, int]:
        """(paso de la revelación, paso del giro): antes de la revelación se siembran pistas del secreto; antes del
        giro, lo que acecha se va acercando. (-1, -1) si la partida no tiene pasos."""
        events = [i for i, k in enumerate(self._kinds(setup)) if k == "suceso"]
        if not events:
            return -1, -1
        return (events[1] if len(events) >= 3 else events[-1]), events[-1]

    def _event(self, story: Story, setup: dict, state: dict, pulse: str) -> tuple[str, str]:
        """El director del turno: de todo lo que quiere entrar en la escena, elige UNO y el resto espera a otro
        turno. Antes podían llegar hasta 9 encargos juntos (la decisión que vuelve, el rostro que mueve ficha, la
        amenaza, una pista, lo que se avecina…) mientras NARRATOR_PROMPT pedía «una sola cosa nueva por turno», y
        Gemma elegía al azar qué obedecer. Devuelve (clave, línea para el narrador); ("", "") si no toca nada.
        Por prioridad: la prueba de cartas y lo extraño del acto I (ya traen lo suyo), la decisión que vuelve, el rostro que ha movido ficha
        fuera de escena, lo que le pesa o busca al protagonista y, solo en turnos de tensión, una pista del secreto,
        lo cerca que está lo que acecha o una señal de lo que se avecina. Los pulsos «retomar» y «empuje» ya son el
        suceso del turno: con ellos solo pasan la decisión y el movimiento (que llegan como noticia)."""
        if "resultado" in state.get("prueba", {}) or state.get("final"):
            return "", ""
        if self._odd_event(setup, state, state.get("paso", 0)):  # lo extraño del acto I ya es lo nuevo del turno
            return "", ""
        if echo := self._echo(setup, state):
            return "eco", decisions.narrator_line(echo)
        i = state.get("paso", 0)
        moves = state.get("movimientos", [])
        if moves and moves[-1]["paso"] == i and not moves[-1].get("contado"):
            who = CharacterBook.find(moves[-1]["nombre"], story.characters.all())
            return "movimiento", offscreen.narrator_line(moves[-1], who.sections.get(WANTS, "") if who else "")
        if pulse in ("retomar", "empuje"):
            return "", ""
        if test := self._past_test(setup, state):
            return "prueba_pasado", test
        if pulse != "tension":
            return "", ""
        reveal, twist = self._landmarks(setup)
        if i < reveal and state.get("pistas", 0) < offscreen.CLUES_NEEDED and (setup.get("mundo") or {}).get("secreto"):
            return "pista", offscreen.CLUE_LINE
        if i < twist and (threat := offscreen.threat_line(state.get("amenaza", 0))):
            return "amenaza", threat
        if ahead := self._ahead_line(setup, state):
            return "avecina", ahead
        return "", ""

    def _part_line(self, setup: dict, state: dict) -> str:
        """El objetivo de esta parte y, ligado a él, el de la aventura: que los problemas, las complicaciones y los
        encargos de la escena tengan que ver con la misión principal, no vayan sueltos (idea de Miguel)."""
        n, goal = self._part(setup, state)
        final = ((setup.get("mundo") or {}).get("objetivo_final") or "").rstrip(".")
        if not goal and not final:
            return ""
        lines = [f"Objetivo de esta parte de la aventura (parte {n}): {goal}." if goal else ""]
        if final:
            lines.append(f"Todo lo que pase en la escena (problemas, complicaciones, encargos, quien aparece) tiene que "
                         f"ver con la misión principal: acerca o estorba este objetivo{' a través del de esta parte' if goal else ''}: "
                         f"{final}. Si surge algo nuevo, átalo a eso; nada suelto.")
        return " ".join(l for l in lines if l)

    def _ahead_line(self, setup: dict, state: dict) -> str:
        """En los turnos de tensión de una mini-misión, el rumbo de lo que viene (el siguiente gran momento), para
        sembrar alguna señal y que no llegue de la nada. Oculto para el jugador."""
        kinds, i = self._kinds(setup), state.get("paso", 0)
        if i >= len(kinds) or kinds[i] != "mision":
            return ""
        nxt = next((j for j in range(i + 1, len(kinds)) if kinds[j] in ("suceso", "climax")), None)
        steps = self._steps(setup, state)
        if nxt is None or nxt >= len(steps):
            return ""
        return (f"Lo que se avecina más adelante (no lo reveles ni lo adelantes; como mucho, una señal pequeña que "
                f"encaje con el tema de la escena): {steps[nxt][1]}")

    @staticmethod
    def _always_message(story: Story) -> Message | None:
        """Lo que el jugador ha fijado en el Diario: va en cada turno (cambia poco: arriba, con el mundo)."""
        line = memory.always_line(memory.load(story.diary_path))
        return Message("system", line) if line else None

    @staticmethod
    def _recall(story: Story, state: dict, scene: str, names: list[str]) -> list[str]:
        """Lo de antes que viene al caso en esta escena: momentos de la crónica que ya no están en los turnos que el
        narrador recibe enteros (y que no se han archivado) y resúmenes antiguos que ya no se le envían."""
        archived = {memory.without_turn(t).lower() for t in memory.load(story.diary_path)[memory.ARCHIVE]}
        recent = state.get("turno", 0) - RECENT_TURNS
        moments = [l for l in story.load_chronicle() if (memory.turn_of(l) or 0) < recent
                   and memory.without_turn(l).lower() not in archived]
        old = story.load_summary()[:-SUMMARY_SENT]
        return [memory.without_turn(l) for l in memory.relevant(moments, scene, names, 2)] + memory.relevant(old, scene, names, 1)

    @staticmethod
    def _summary_message(story: Story) -> Message | None:
        """Lo que pasó en los turnos que ya no se envían enteros."""
        summary = story.load_summary()[-SUMMARY_SENT:]
        # ponytail: solo los últimos SUMMARY_SENT trozos; resumir el resumen si las partidas son muy largas
        return Message("system", "Lo que ha pasado hasta ahora:\n" + "\n".join(summary)) if summary else None

    @staticmethod
    def _consequences_line(state: dict) -> str:
        marks = [conseq.label(e) for e in conseq.active(state.get("consecuencias"))]
        return ("Consecuencias del protagonista (que se noten en lo que hace): " + "; ".join(marks) + ".") if marks else ""

    def _pulse(self, setup: dict, state: dict, story: Story | None = None) -> str:
        """El pulso de este turno, según lo que pide la escena: "" si el turno ya trae lo suyo (el prólogo, el giro,
        el clímax, el final, una prueba que narrar o una decisión que vuelve); «empuje» si el paso lleva demasiado sin
        avanzar; «retomar» si un hilo o un rostro lleva tiempo olvidado (con `story`); si no, «tension» o «respiro»,
        con topes de racha y, cuando nada lo decide, a suertes según el ritmo."""
        kinds = self._kinds(setup)
        i = state.get("paso", 0)
        chance, max_tension, max_calm = RHYTHM.get(setup.get("ritmo"), RHYTHM["equilibrado"])
        last, streak = state.get("pulso") or ["", 0]
        if not kinds or i >= len(kinds) or kinds[i] in ("prologo", "suceso", "climax") or state.get("final"):
            return ""
        if "resultado" in state.get("prueba", {}):  # la prueba ya trae tensión; si ya hubo de sobra, sin más
            return "prueba_suave" if last == "tension" and streak >= max_tension else ""
        if self._echo(setup, state):  # la decisión que vuelve ya es el suceso del turno
            return ""
        if kinds[i] == "mision" and state.get("turnos_en_paso", 0) >= MAX_STEP_TURNS - PUSH_TURNS:
            return "empuje"
        if last == "tension" and streak >= max_tension:
            return "respiro"
        if last == "respiro" and streak >= max_calm:
            return "tension"
        turn = state.get("turno", 0) + 1
        if story and last != "tension" and turn - state.get("retomado", -COMEBACK_EVERY) >= COMEBACK_EVERY \
                and self._comeback(story, state):
            return "retomar"
        return "tension" if self.rng.random() < chance else "respiro"

    @staticmethod
    def _comeback(story: Story, state: dict) -> str:
        """Lo que el pulso «retomar» trae de vuelta: el hilo abierto más antiguo, si lleva COMEBACK_GAP turnos o más,
        o el rostro que más tiempo lleva sin salir. "" si no hay nada olvidado."""
        turn = state.get("turno", 0) + 1
        for t in threads.load(story.threads_path)[threads.OPEN]:
            opened = t[7:].partition(")")[0] if t.startswith("(Turno ") else ""
            if opened.isdigit() and turn - int(opened) >= COMEBACK_GAP:
                return threads.text_of(t)
            break  # solo el más antiguo: los demás son más recientes
        seen = state.get("ultimo_turno_visto", {})
        faces = [c for c in story.characters.all() if c.sections.get(ROLE) and c.name in seen
                 and turn - seen[c.name] >= COMEBACK_GAP and c.name not in state.get("presentes", [])]
        if faces:
            face = min(faces, key=lambda c: seen[c.name])
            return f"{face.name}, que lleva tiempo sin aparecer, vuelve a cruzarse en tu camino o da señales."
        return ""

    def _scene_message(self, story: Story, state: dict, text: str, pulse: str = "", event: str = "") -> Message | None:
        """Lo que cambia cada turno: el paso, el pulso, el suceso nuevo que elige el director (`event`, ver _event),
        el lugar actual y las fichas (completas para los que están en escena, una línea para los vistos hace poco)."""
        setup = story.load_setup() or {}
        pulse_line = PULSE.get(pulse, "").replace("{tension}", plots.main(setup)["tension"])
        if pulse == "retomar":
            pulse_line = pulse_line.replace("{retomar}", self._comeback(story, state))
        parts = [line for line in [self._step_line(setup, state, pulse), self._part_line(setup, state), pulse_line,
                                   event, place_line(setup.get("mundo"), state.get("lugar", "")),
                                   self._consequences_line(state)] if line]
        characters = story.characters.all()
        present = self._in_scene(characters, state, text)[:MAX_PRESENT]
        seen = state.get("ultimo_turno_visto", {})
        absent = sorted((c for c in characters if all(c is not p for p in present)),
                        key=lambda c: seen.get(c.name, -1), reverse=True)[:MAX_ABSENT]
        scene = " ".join([state.get("tema", ""), state.get("lugar", ""), text])
        open_threads = threads.narrator_line(threads.load(story.threads_path), [c.name for c in present], scene)
        if open_threads:
            parts.append(open_threads)
        if recalled := self._recall(story, state, scene, [c.name for c in present]):
            parts.append("Viene al caso de lo que pasó antes (tenlo en cuenta si encaja): " + " ".join(recalled))
        if state.get("tema"):  # que no salte de un tema a otro (la pauta completa está en NARRATOR_PROMPT)
            parts.append(f"Tema de la escena (sigue con él): {state['tema']}.")
        parts += self._arc_lines(setup, state, present)
        if links := arcs.links_between(present):
            parts.append("Entre ellos: " + "; ".join(links) + ".")
        if present:
            parts.append("Personajes en escena (respeta su carácter, lo que quieren y lo que recuerdan):\n\n"
                         + "\n\n".join(c.card(text, feel.narrator_line(c.feelings, self._hidden(setup)))
                                         for c in present))
        if absent:
            parts.append("Fuera de escena (pueden volver):\n" + "\n".join(c.line() for c in absent))
        spare = free_names(setup.get("mundo"), [c.name for c in characters]
                           + [p["nombre"] for p in state.get("pendientes", {}).values()])
        if spare:
            parts.append("Nombres libres: si aparece alguien nuevo, dale el primero que encaje: " + ", ".join(spare[:6]) + ".")
        if setup.get("mundo") and (line := cast.narrator_line(self._next_profile(story, state, characters))):
            parts.append(line)  # la figura del tarot de la próxima persona nueva (con mundo)
        return Message("system", "\n\n".join(parts)) if parts else None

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
            analysis = analyze(self.client, player_text, narration, thinker.name if thinker else None,
                               setup.get("nombre", ""), setup.get("pronombres", ""), places,
                               steps[step][1] if step < len(steps) - 1 else "",
                               feel.BASE + [name for name, _ in custom_feelings(setup.get("mundo"))],
                               self._goal(setup, state), self._pending_consequence(state),
                               threads.for_analyst(open_threads), persona.line(setup),
                               (setup.get("mundo") or {}).get("secreto", ""))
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
        state.setdefault("ultimo_turno_visto", {}).update({c.name: turn for c in present})
        state["lugar"] = analysis.place or state.get("lugar", "")
        visited = state.setdefault("visitados", [])  # para el panel de lugares
        if analysis.place and analysis.place.lower() not in map(str.lower, visited):
            visited.append(analysis.place)
            del visited[:-30]  # ponytail: los 30 últimos bastan para el panel
        if step < len(steps) - 1:  # el último paso («Después») es juego libre: no avanza
            in_step = state.get("turnos_en_paso", 0) + 1
            kinds = self._kinds(setup)
            kind = kinds[step] if step < len(kinds) else ""
            least, most = ((1, 1) if step == 0 else EVENT_TURNS if kind == "suceso"  # el prólogo dura un turno
                           else (MIN_STEP_TURNS, MAX_STEP_TURNS))
            if self._climax_clock(setup, state) is not None:  # con reloj, el clímax acaba al llenarse
                done = bool(state.pop("climax_resuelto", False)) or in_step >= CLIMAX_TURN_LIMIT
            else:
                done = (analysis.step_done and in_step >= least) or in_step >= most
            if done:
                self._log_step(story, state, setup, steps, kinds, step, turn)
                if kind == "mision":  # cada mini-misión que pasa, lo que acecha se acerca
                    state["amenaza"] = offscreen.advance(state.get("amenaza", 0))
                # fuera de escena, un rostro mueve ficha (no en la primera mini-misión: ahí aún se están presentando)
                if step + 1 < len(kinds) and kinds[step + 1] == "mision" and mission_index(kinds, step + 1) > 0:
                    faces = [c.name for c in story.characters.all() if c.sections.get(ROLE)]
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
                    setup = self._prepare_missions(story, setup, step + 1, state)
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
                "progreso": self._progress_view(setup, state), "emociones": emotions}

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

    @staticmethod
    def _log_message(story: Story) -> Message | None:
        """Lo que va de esta aventura, por partes (los pasos ya terminados), para que el narrador lo tenga presente."""
        log = story.load_log()
        heads = [i for i, line in enumerate(log) if line.startswith("## Aventura")]
        lines = [line[2:] for line in log[heads[-1] + 1:] if line.startswith("- ")] if heads else []
        if not lines:
            return None
        return Message("system", "Lo que va de esta aventura, por partes (tenlo presente y no lo contradigas):\n"
                       + "\n".join(lines[-LOG_SENT:]))

    def _prepare_missions(self, story: Story, setup: dict, step: int, state: dict | None = None) -> dict:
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
        try:
            world, faces, changed = generate_next(self.client, setup, "\n".join(told), people, change, spread,
                                                  self.used_names.recent())
        except (OSError, ValueError) as e:
            return {"error": f"No se pudo preparar la siguiente aventura: {e}"}
        self._cast_next(story, characters, faces, world, setup)
        steps = [draw_vision(decks, self.rng) for _ in self._steps(setup | {"mundo": world})[:-1]]
        healed = (conseq.heal(state.get("consecuencias") or [], "moderada")
                  + conseq.heal(state.get("consecuencias") or [], "leve"))
        for key in ("fin_aventura", "reloj", "climax_resuelto", "prueba", "turnos_en_paso", "momentos", "partes", "tema", "amenaza", "arcos", "probado"):
            state.pop(key, None)
        state |= {"mazos": decks, "tirada": spread, "cartas_pasos": steps, "paso": 0,
                  "elementos": elements.deal(elements.choose(setup, self.rng), self._kinds(setup | {"mundo": world}),
                                             decks, self.rng),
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
                for section, key in ((SEEMS, "aparenta"), (WANTS, "quiere"), (HIDES, "oculta")):
                    if face.get(key):
                        c.sections[section] = face[key]
            story.characters.save(c)
        world["rostros"] = [f"{c.name}: {c.sections[ROLE]}" for c in characters if c.sections.get(ROLE)]

    @staticmethod
    def _pending_consequence(state: dict) -> str:
        """«moderada y física» si el turno que se analiza dejó una consecuencia sin nombre; si no, ""."""
        slots, i = state.get("consecuencias") or [], state.get("consecuencia_pendiente")
        return f"{slots[i]['gravedad']} y {slots[i]['tipo']}" if i is not None and i < len(slots) and slots[i] else ""

    @staticmethod
    def _goal(setup: dict, state: dict) -> str:
        """Lo que el jugador intenta conseguir ahora: lo que anotó el analista o, al empezar, el objetivo del arranque."""
        return state.get("objetivo") or (setup.get("mundo") or {}).get("objetivo", "").rstrip(".")

    @staticmethod
    def _hidden(setup: dict) -> set[str]:
        """Sentimientos que los personajes esconden: la obsesión y los propios de la historia marcados como ocultos."""
        return feel.HIDDEN | {name for name, hidden in custom_feelings(setup.get("mundo")) if hidden}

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

    @staticmethod
    def _profiles(state: dict, characters: list[Character]) -> list[str]:
        """Las figuras ya en uso: las de las fichas y las de quien aún no la tiene."""
        return ([c.sections[PROFILE] for c in characters if c.sections.get(PROFILE)]
                + [p["perfil"] for p in state.get("pendientes", {}).values() if p.get("perfil")])

    def _next_profile(self, story: Story, state: dict, characters: list[Character]) -> str:
        """La figura del tarot para la próxima persona nueva (cast.py); se saca una si no hay, y se guarda ya (solo
        ella: el estado del turno se vuelve a leer tras narrar)."""
        if not state.get("perfil_nuevo"):
            state["perfil_nuevo"] = cast.draw(self.rng, self._profiles(state, characters))
            story.save_state(story.load_state() | {"perfil_nuevo": state["perfil_nuevo"]})
        return state["perfil_nuevo"]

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
                entry["pronombres"] = seen.get("pronombres") or entry.get("pronombres", "")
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
