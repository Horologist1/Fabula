import random
import threading
from collections.abc import Iterator
from pathlib import Path

from fabula.models.analyst import analyze, summarize
from fabula.models.characters import (CLASH, HIDES, MEMORIES, PRONOUNS, ROLE, SEEMS, THOUGHTS, WANTS, Character, CharacterBook,
                                      mentioned, same_person, slug)
from fabula.models.conversation import Conversation, Message
from fabula.models import feelings as feel
from fabula.models.conversation_store import ConversationStore
from fabula.models.llm_client import OllamaClient
from fabula.models.story import Story
from fabula.models.tarot import discard, draw, draw_vision, label, new_decks
from fabula.models import trial
from fabula.models.used_names import UsedNames
from fabula.models.world import (APTITUDES, DEFINERS, FANTASY, POSITIONS, ROMANCE_ROLE, adventure_steps, aptitude_lines, aptitudes,
                                 card_name, custom_feelings, definers, generate as generate_world, narrator_view, place_line,
                                 player_line, public_view, spread_positions)

INTENSITY = {  # qué significa cada intensidad para el narrador
    "suave": "insinúa lo oscuro y lo íntimo sin detalles explícitos",
    "media": "muestra la tensión y la oscuridad, con detalles cuando aportan",
    "intensa": "no suavices la oscuridad, el miedo ni la tensión; detalles vívidos, siempre con calidad literaria",
}

MAX_PRESENT = 3          # personajes en escena con ficha completa para el narrador
MAX_ABSENT = 6           # personajes fuera de escena que se le recuerdan (los vistos más recientemente)
RECENT_TURNS = 6         # turnos que el narrador recibe enteros; los anteriores, resumidos
SUMMARY_CHUNK = 4        # turnos que se resumen de una vez (en 2-3 frases)
SUMMARY_SENT = 15        # trozos de resumen que se envían (~40 tokens cada uno)
MIN_STEP_TURNS = 2       # turnos mínimos en cada paso de la aventura (para que no corra)
MAX_STEP_TURNS = 10      # si en estos turnos no se cumple el paso, se pasa al siguiente igualmente
INFLUENCE_MAX = 3        # cartas de Influencia: se empieza con estas y no se pasa de aquí
OBSESSION_CHANCE = {"nunca": 0.0, "a veces": 0.25, "siempre": 1.0}  # de que haya un obsesivo secreto
APPEARANCES_TO_CREATE = 2  # turnos distintos en que debe salir un nombre para crearle ficha (evita figurantes)
PENDING_FORGET = 20      # turnos sin volver a salir tras los que se olvida un nombre pendiente


class ChatController:
    """Coordina la Vista con los modelos: partidas guardadas, sus fichas de personajes y el cliente de Ollama.

    Cada turno tiene dos pasos:
      1. send():         el narrador cuenta lo que pasa (en streaming, para leerlo según se escribe).
      2. analyze_last(): el analista lee ese turno y Python actualiza las fichas.
    """

    def __init__(self, client: OllamaClient, store: ConversationStore, max_context_tokens: int, stories_dir: Path):
        self.client = client  # se reciben desde fuera: en los tests se cambian por otros
        self.store = store
        self.stories_dir = stories_dir
        self.used_names = UsedNames(stories_dir.parent / "nombres_usados.json")  # para no repetirlos entre partidas
        # se reserva un cuarto del contexto para que quepa la respuesta del modelo
        self.history_tokens = max_context_tokens * 3 // 4
        self.rng = random.Random()
        self._analysis_lock = threading.Lock()  # dos análisis a la vez escribirían las mismas fichas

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
        if not self.store.rename(conversation_id, f"{setup['nombre']} · {' / '.join(setup['generos'])}"):
            return False
        story = self.story(conversation_id)
        before = story.load_setup() or {}  # «Cambiar datos»: lo que el jugador ya escribió de su personaje se conserva
        kept = {k: before.get(k, "") for k in (*DEFINERS, "aspecto") if not setup.get(k) and before.get(k)}
        story.save_setup(setup | kept | {"mundo": None})
        story.characters.clear()  # los rostros pertenecen al mundo, que hay que crear de nuevo
        return True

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
        decks = new_decks(self.rng)
        spread = [{"posicion": key} | draw_vision(decks, self.rng) for key in spread_positions(setup)]
        try:
            world, faces = generate_world(self.client, setup, spread, used=self.used_names.recent())
        except (OSError, ValueError) as e:
            return {"error": f"No se pudo crear el mundo: {e}"}
        story.save_setup(setup | {"mundo": world})
        story.characters.clear()  # «Otro mundo»: fuera los rostros del anterior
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
            if face["papel"].endswith(ROMANCE_ROLE[1]) and setup.get("interes_pronombres"):
                sections[PRONOUNS] = setup["interes_pronombres"]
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
                 "influencia": influence}
        story.save_state(state | ({"obsesivos": [obsessive]} if obsessive else {}))
        self.used_names.add(world["nombre"], *(f["nombre"] for f in faces),
                            *(p.partition(":")[0] for p in world["localizaciones"]))
        return {"world": public_view(world, faces), "tirada": self._spread_view(spread),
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
    def _spread_view(spread: list[dict]) -> list[dict]:
        return [{"posicion": c["posicion"], "titulo": POSITIONS.get(c["posicion"], c["posicion"]),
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
        if world and not spoilers:
            world.pop("secreto", None)
        present = set(state.get("presentes", []))
        characters = []
        for c in sorted(story.characters.all(), key=lambda c: (c.name not in present, c.name.lower())):
            role = c.sections.get(ROLE, "")
            sheet = {"nombre": c.name, "descripcion": c.description, "en_escena": c.name in present,
                     "papel": role, "aparenta": c.sections.get(SEEMS, ""), "quiere": c.sections.get(WANTS, ""),
                     "choque": c.sections.get(CLASH, ""), "pronombres": c.sections.get(PRONOUNS, ""), "pensamientos": c.thoughts, "recuerdos": c.memories,
                     "sentimientos": feel.for_panel(c.feelings, self._hidden(setup), spoilers)}
            if spoilers:
                sheet["oculta"] = c.sections.get(HIDES, "")
            characters.append(sheet)
        player = {k: setup.get(k, "") for k in ("nombre", "pronombres", "quien", "generos", "tono", "intensidad")}
        player |= (self._player_sheet(setup) | {"influencia": state.get("influencia", [])}) if setup else {}
        steps = self._steps(setup)
        step = steps[min(state.get("paso", 0), len(steps) - 1)][0] if steps else ""
        return {"protagonista": player if setup else None, "mundo": world or None, "personajes": characters,
                "tirada": self._spread_view(state.get("tirada", [])),
                "cartas_pasos": self._step_cards(setup, state, spoilers),
                "lugares": self._places(world, state),
                "lugar": state.get("lugar", ""), "paso": step if spoilers else "",
                "objetivo": self._goal(setup, state),
                "cronica": story.load_chronicle(), "resumen": story.load_summary()}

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
        # arriba lo que casi no cambia (Ollama lo reutiliza de un turno a otro); abajo lo que cambia cada turno
        extra = [m for m in [self._setup_message(story), self._summary_message(story)] if m]
        tail = [m for m in [self._scene_message(story, state, text),
                            self._trial_message(state.get("prueba"), choice, own_telling)] if m]
        conversation.add("user", text)
        window = conversation.context_window(self.history_tokens, extra, tail, skip=state.get("resumidos", 0))
        reply = []
        try:
            for chunk in self.client.stream_chat(window):
                reply.append(chunk)
                yield chunk
        except OSError as e:  # URLError y los errores de Ollama son OSError
            yield f"\n\n*No puedo hablar con Ollama: {e}. ¿Está encendido?*"
            return  # no se guarda nada: así no queda un turno sin respuesta
        self.store.add_message(conversation.id, "user", text)
        self.store.add_message(conversation.id, "assistant", "".join(reply))
        state = story.load_state()
        if "resultado" in state.get("prueba", {}):  # la prueba ya está narrada
            t = state.pop("prueba")
            if t["resultado"] == "complicacion" and choice != "retirarse":  # aceptar un precio devuelve Influencia
                self._recover_influence(conversation.id, state)
        if getattr(self.client, "last_usage", None):  # tokens reales, para medir (ver estado.json)
            state["tokens_ultimo_turno"] = self.client.last_usage
        story.save_state(state)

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
        try:
            return trial.judge(self.client, text, scene, apt)
        except (OSError, ValueError) as e:  # sin árbitro se sigue jugando: el jugador aún puede pulsar «Arriesgar»
            return {"riesgo": False, "error": f"El árbitro no ha respondido: {e}"}

    def has_mechanics(self, conversation_id: int) -> bool:
        """Si la partida juega con pruebas: con mecánicas elegidas y con aptitudes (las antiguas no las tienen)."""
        setup = self.story(conversation_id).load_setup() or {}
        return setup.get("mecanicas") != "no" and bool(aptitudes(setup.get("mundo")))

    def start_trial(self, conversation_id: int, suit: str, difficulty: str) -> dict | None:
        """Reparte una prueba: tu mano (puntos en la aptitud + 1) y la carta que juega el mundo."""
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
        state["prueba"] = trial.deal(decks, self.rng, suit, points, difficulty)
        state["mazos"] = decks
        story.save_state(state)
        t = state["prueba"]
        return {"mano": t["mano"], "mundo": t["mundo"], "palo": suit, "aptitud": APTITUDES[suit],
                "dificultad": difficulty, "influencia": state.get("influencia", [])}

    def play_card(self, conversation_id: int, card: str) -> dict | None:
        """Juega una carta de la mano o de la Influencia (esta se gasta). Devuelve {"resultado", "mensaje",
        "influencia"}, o None si no hay prueba o la carta no es tuya. Un fallo te devuelve una carta de Influencia."""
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
        if t["resultado"] == "fallo":  # sufrir un fallo devuelve Influencia
            messages.append(self._recover_influence(conversation_id, state))
        story.save_state(state)
        return {"resultado": t["resultado"], "mensajes": [m for m in messages if m],
                "influencia": state.get("influencia", [])}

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
    def _trial_message(t: dict | None, choice: str, own_telling: str) -> Message | None:
        """La prueba resuelta, para el narrador: una o dos líneas, sin números."""
        if not t or "resultado" not in t:
            return None
        result = t["resultado"]
        key = (choice if choice in ("precio", "retirarse") else "precio") if result == "complicacion" else result
        line = f"Prueba de {APTITUDES[t['palo']]} ({t['dificultad']}): {trial.RESULTS[result]}. {trial.NARRATION[key]}"
        if result == "total" and own_telling.strip():
            line += f" El jugador cuenta cómo lo consigue: «{' '.join(own_telling.split())}». Respétalo y sigue desde ahí."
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
        lines = [f"Tipo de historia: {', '.join(setup['generos']) or 'libre'}."]
        if setup["tono"]:
            lines.append(f"Tono: {setup['tono']}")
        if setup["intensidad"] in INTENSITY:
            lines.append(f"Intensidad {setup['intensidad']}: {INTENSITY[setup['intensidad']]}.")
        if setup["evitar"]:
            lines.append(f"Evita por completo, sin excepciones: {setup['evitar']}.")
        lines.append("Fantasía: " + FANTASY.get(setup.get("fantasia"), FANTASY["contenida"]))
        if setup["mundo"]:
            lines.append(narrator_view(setup["mundo"]))
        who = player_line(setup)
        if who == setup["nombre"]:
            who += " (invéntale un pasado acorde a la historia)"
        lines.append(f"Protagonista (el jugador, a quien narras como «tú»): {who}. "
                     f"Pronombres: {setup['pronombres']}; concuerda el género gramatical "
                     f"y que los demás personajes le llamen por su nombre.")
        return Message("system", "\n".join(lines))

    @staticmethod
    def _steps(setup: dict) -> list[tuple[str, str]]:
        """Los pasos de la aventura de esta historia (vacío si no tiene mundo)."""
        world = setup.get("mundo")
        if not world:
            return []
        romance = next((r.partition(":")[0].strip() for r in world.get("rostros", [])
                        if r.endswith(ROMANCE_ROLE[1])), "")
        return adventure_steps(world, setup.get("nombre", ""), romance)

    def _step_line(self, setup: dict, state: dict) -> str:
        steps = self._steps(setup)
        if not steps:
            return ""
        i = min(state.get("paso", 0), len(steps) - 1)
        title, guide = steps[i]
        cards = state.get("cartas_pasos", [])
        card = (f" Carta de este paso: {label(cards[i]['carta'], cards[i]['invertida'])}; que tiña el tono "
                "y lo que ocurre, sin nombrarla.") if i < len(cards) else ""
        return (f"Paso de la aventura ({i + 1}/{len(steps)}), {title}: {guide}{card} "
                "Llévalo con naturalidad, sin anunciarlo; el jugador puede desviarse y el mundo reacciona.")

    @staticmethod
    def _summary_message(story: Story) -> Message | None:
        """Lo que pasó en los turnos que ya no se envían enteros."""
        summary = story.load_summary()[-SUMMARY_SENT:]
        # ponytail: solo los últimos SUMMARY_SENT trozos; resumir el resumen si las partidas son muy largas
        return Message("system", "Lo que ha pasado hasta ahora:\n" + "\n".join(summary)) if summary else None

    def _scene_message(self, story: Story, state: dict, text: str) -> Message | None:
        """Lo que cambia cada turno: el lugar actual y las fichas (completas para los que están en escena,
        una línea para los vistos hace poco)."""
        setup = story.load_setup() or {}
        parts = [line for line in [self._step_line(setup, state), place_line(setup.get("mundo"), state.get("lugar", ""))]
                 if line]
        characters = story.characters.all()
        present = self._in_scene(characters, state, text)[:MAX_PRESENT]
        seen = state.get("visto", {})
        absent = sorted((c for c in characters if all(c is not p for p in present)),
                        key=lambda c: seen.get(c.name, -1), reverse=True)[:MAX_ABSENT]
        if present:
            parts.append("Personajes en escena (respeta su carácter, lo que quieren y lo que recuerdan):\n\n"
                         + "\n\n".join(c.card(text, feel.narrator_line(c.feelings, self._hidden(setup)))
                                         for c in present))
        if absent:
            parts.append("Fuera de escena (pueden volver):\n" + "\n".join(c.line() for c in absent))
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
        with self._analysis_lock:
            # si la narración falló no se guardó nada: no hay turno nuevo y no se vuelve a analizar el anterior
            if len(turns) < 2 or turns[-1].role != "assistant" or story.load_state().get("analizados") == len(turns):
                return {"messages": []}
            result = self._update_story(conversation_id, story, turns[-2].content, turns[-1].content, len(turns))
            self._summarize_old_turns(story, turns)
            return result

    def _summarize_old_turns(self, story: Story, turns: list[Message]) -> None:
        """Si hay más de RECENT_TURNS + SUMMARY_CHUNK turnos sin resumir, resume los SUMMARY_CHUNK más antiguos.
        Así el narrador recibe siempre entre 6 y 10 turnos enteros y el resto, en pocas frases."""
        state = story.load_state()
        done = state.get("resumidos", 0)  # mensajes (jugador + narrador) ya resumidos
        if len(turns) - done <= 2 * (RECENT_TURNS + SUMMARY_CHUNK):
            return
        chunk = turns[done:done + 2 * SUMMARY_CHUNK]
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
        steps = self._steps(setup)
        step = state.get("paso", 0)
        try:
            analysis = analyze(self.client, player_text, narration, thinker.name if thinker else None,
                               setup.get("nombre", ""), setup.get("pronombres", ""), places,
                               steps[step][1] if step < len(steps) - 1 else "",
                               feel.BASE + [name for name, _ in custom_feelings(setup.get("mundo"))],
                               self._goal(setup, state))
        except (OSError, ValueError) as e:  # el turno ya está guardado: solo se pierde la actualización
            return {"messages": [], "error": f"No se pudieron actualizar los personajes: {e}"}

        messages, changed = [], set()
        if setup.get("nombre"):  # el protagonista nunca tiene ficha de personaje, aunque el analista lo nombre
            analysis.present = [p for p in analysis.present if not same_person(p["nombre"], setup["nombre"])]
        present = self._present_after(analysis, characters, state, turn, story.characters, messages)
        self.used_names.add(*(content.split("**")[1] for role, content in messages if role == "note" and "**" in content))

        if analysis.thought and thinker and any(thinker is c for c in present):  # si se ha ido, no lo vio entero
            tone, text = analysis.thought
            thinker.add_thought(tone, text)
            thought_turns[thinker.name] = turn
            changed.add(thinker.name)
            messages.append(("thought", f"**{thinker.name}** ({tone}) «{text}»"))

        self._move_feelings(analysis, present, state, setup, changed)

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
        state.setdefault("visto", {}).update({c.name: turn for c in present})
        state["lugar"] = analysis.place or state.get("lugar", "")
        visited = state.setdefault("visitados", [])  # para el panel de lugares
        if analysis.place and analysis.place.lower() not in map(str.lower, visited):
            visited.append(analysis.place)
            del visited[:-30]  # ponytail: los 30 últimos bastan para el panel
        if step < len(steps) - 1:  # el último paso («Después») es juego libre: no avanza
            in_step = state.get("turnos_en_paso", 0) + 1
            least, most = (1, 1) if step == 0 else (MIN_STEP_TURNS, MAX_STEP_TURNS)  # el prólogo dura un turno
            if (analysis.step_done and in_step >= least) or in_step >= most:
                state["paso"], in_step = step + 1, 0
                cards = state.get("cartas_pasos", [])
                if step + 1 < len(cards):  # se revela la carta del paso al que se llega
                    c = cards[step + 1]
                    messages.append(("tarot", f"**{steps[step + 1][0]}** · {label(c['carta'], c['invertida'])}"))
            state["turnos_en_paso"] = in_step
        state["turno"] = turn
        state["objetivo"] = analysis.goal or self._goal(setup, state)
        story.save_state(state)
        for role, content in messages:  # se guardan para verlos al volver a abrir la partida
            self.store.add_message(conversation_id, role, content)
        return {"messages": [{"role": role, "content": content} for role, content in messages],
                "objetivo": state["objetivo"]}

    @staticmethod
    def _goal(setup: dict, state: dict) -> str:
        """Lo que el jugador intenta conseguir ahora: lo que anotó el analista o, al empezar, el objetivo del arranque."""
        return state.get("objetivo") or (setup.get("mundo") or {}).get("objetivo", "").rstrip(".")

    @staticmethod
    def _hidden(setup: dict) -> set[str]:
        """Sentimientos que los personajes esconden: la obsesión y los propios de la historia marcados como ocultos."""
        return feel.HIDDEN | {name for name, hidden in custom_feelings(setup.get("mundo")) if hidden}

    @staticmethod
    def _move_feelings(analysis, present: list[Character], state: dict, setup: dict, changed: set) -> None:
        """Sube o baja los sentimientos de los presentes según el analista; el obsesivo secreto, siempre a más."""
        names = feel.BASE + [name for name, _ in custom_feelings(setup.get("mundo"))]
        obsessive = set(state.get("obsesivos", []))
        for c in present:
            signals = next((p["hacia_ti"] for p in analysis.present
                            if CharacterBook.find(p["nombre"], [c]) is not None), {})
            current = c.feelings
            current = {name: current.get(name, feel.START.get(name, feel.CUSTOM_START)) for name in names}
            moved = feel.apply(current, signals, steady={"obsesión"} if c.name in obsessive else set())
            if moved != c.feelings:
                c.set_feelings(moved)
                changed.add(c.name)

    @staticmethod
    def _present_after(analysis, characters: list[Character], state: dict, turn: int,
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
                entry["quien"] = seen["quien"] or entry["quien"]
                entry["quiere"] = seen["quiere"] or entry["quiere"]
                if turn not in entry["turnos"]:
                    entry["turnos"].append(turn)
                if len(entry["turnos"]) < APPEARANCES_TO_CREATE:
                    continue
                character = Character(entry["nombre"], entry["quien"])
                character.sections["Quiere"] = entry["quiere"]
                character.set_feelings(dict(feel.START))  # los propios de la historia se añaden al moverse
                book.save(character)
                characters.append(character)
                del pending[slug(name)]
                messages.append(("note", f"Nueva ficha: **{character.name}**"
                                         + (f" — {character.description}" if character.description else "")))
            if character not in present:
                present.append(character)
        for key in [k for k, e in pending.items() if turn - e["turnos"][-1] > PENDING_FORGET]:
            del pending[key]  # nombres que salieron una vez y nunca más
        return present
