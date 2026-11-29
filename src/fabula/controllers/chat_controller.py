import random
import threading
from collections.abc import Iterator
from pathlib import Path

from fabula.models.analyst import analyze, summarize
from fabula.models.characters import (CLASH, HIDES, MEMORIES, ROLE, SEEMS, THOUGHTS, WANTS, Character, CharacterBook,
                                      mentioned, same_person, slug)
from fabula.models.conversation import Conversation, Message
from fabula.models import feelings as feel
from fabula.models.conversation_store import ConversationStore
from fabula.models.llm_client import OllamaClient
from fabula.models.story import Story
from fabula.models.tarot import draw_vision, label, new_decks
from fabula.models.used_names import UsedNames
from fabula.models.world import (DEFINERS, FANTASY, POSITIONS, ROMANCE_ROLE, adventure_steps, aptitude_lines, aptitudes,
                                 custom_feelings, definers, generate as generate_world, narrator_view, place_line,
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
OBSESSIVE_CHANCE = 0.25  # probabilidad de que un personaje esté obsesionado en secreto (idea del motor LW)
MIN_STEP_TURNS = 2       # turnos mínimos en cada paso de la aventura (para que no corra)
MAX_STEP_TURNS = 10      # si en estos turnos no se cumple el paso, se pasa al siguiente igualmente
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
        story.save_setup(setup | {"mundo": None})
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
        # obsesivo secreto: a veces alguien (el interés romántico si lo hay) está obsesionado y lo esconde
        romantic = [f for f in faces if f["papel"].endswith(ROMANCE_ROLE[1])]
        obsessive = ((romantic or faces)[0]["nombre"] if romantic else self.rng.choice(faces)["nombre"]) \
            if faces and self.rng.random() < OBSESSIVE_CHANCE else ""
        for face in faces:  # los rostros nacen con su ficha completa
            sections = {ROLE: face["papel"], SEEMS: face.get("aparenta", ""), WANTS: face.get("quiere", ""),
                        HIDES: face.get("oculta", "")}
            if face.get("choque"):
                sections[CLASH] = face["choque"]
            character = Character(face["nombre"], face.get("quien", ""), sections | {THOUGHTS: "", MEMORIES: ""})
            start = dict(feel.ROMANCE_START if face["papel"].endswith(ROMANCE_ROLE[1]) else feel.START)
            if face["nombre"] == obsessive:
                start["obsesión"] = 1.0
            character.set_feelings(start | {name: feel.CUSTOM_START for name, _ in custom})
            story.characters.save(character)
        # una carta boca abajo por cada paso de la aventura (menos «Después», que es juego libre); se revelan al llegar
        steps = [draw_vision(decks, self.rng) for _ in self._steps(setup | {"mundo": world})[:-1]]
        state = {"mazos": decks, "tirada": spread, "cartas_pasos": steps}  # la aventura empieza en el primer paso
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

    def save_player(self, conversation_id: int, names: list[str], points: list[int], defs: dict[str, str]) -> bool:
        """Guarda los cambios del jugador a su ficha en la vista previa del mundo: nombres y reparto de las
        aptitudes (se corrige si no suma 4) y Definidores (pasan a ser suyos). False si no hay mundo."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if not setup or not setup.get("mundo") or self.store.get(conversation_id) is None:
            return False
        setup["mundo"]["aptitudes"] = aptitude_lines(names, points)
        setup |= {k: " ".join(defs.get(k, "").split()) for k in DEFINERS}
        story.save_setup(setup)
        return True

    @staticmethod
    def _spread_view(spread: list[dict]) -> list[dict]:
        return [{"posicion": c["posicion"], "titulo": POSITIONS.get(c["posicion"], c["posicion"]),
                 "carta": label(c["carta"], c["invertida"])} for c in spread]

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
                     "choque": c.sections.get(CLASH, ""), "pensamientos": c.thoughts, "recuerdos": c.memories,
                     "sentimientos": feel.for_panel(c.feelings, self._hidden(setup), spoilers,
                                                    romance=ROMANCE_ROLE[1] in role)}
            if spoilers:
                sheet["oculta"] = c.sections.get(HIDES, "")
            characters.append(sheet)
        player = {k: setup.get(k, "") for k in ("nombre", "pronombres", "quien", "generos", "tono", "intensidad")}
        player |= self._player_sheet(setup) if setup else {}
        steps = self._steps(setup)
        step = steps[min(state.get("paso", 0), len(steps) - 1)][0] if steps else ""
        return {"protagonista": player if setup else None, "mundo": world or None, "personajes": characters,
                "tirada": self._spread_view(state.get("tirada", [])),
                "cartas_pasos": self._step_cards(setup, state, spoilers),
                "lugares": self._places(world, state),
                "lugar": state.get("lugar", ""), "paso": step if spoilers else "",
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

    def send(self, conversation_id: int, text: str) -> Iterator[str] | None:
        """Devuelve la narración trozo a trozo, o None si la partida no existe."""
        conversation = self.store.get(conversation_id)
        if conversation is None:
            return None
        return self._stream(conversation, text)

    def _stream(self, conversation: Conversation, text: str) -> Iterator[str]:
        if not self.client.model:
            yield "*Primero elige un modelo de IA.*"
            return
        story = self.story(conversation.id)
        state = story.load_state()
        # arriba lo que casi no cambia (Ollama lo reutiliza de un turno a otro); abajo lo que cambia cada turno
        extra = [m for m in [self._setup_message(story), self._summary_message(story)] if m]
        tail = [m for m in [self._scene_message(story, state, text)] if m]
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
        if getattr(self.client, "last_usage", None):  # tokens reales, para medir (ver estado.json)
            state = story.load_state()
            state["tokens_ultimo_turno"] = self.client.last_usage
            story.save_state(state)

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
                               feel.BASE + [name for name, _ in custom_feelings(setup.get("mundo"))])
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
        story.save_state(state)
        for role, content in messages:  # se guardan para verlos al volver a abrir la partida
            self.store.add_message(conversation_id, role, content)
        return {"messages": [{"role": role, "content": content} for role, content in messages]}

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
