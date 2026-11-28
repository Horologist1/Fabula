import threading
from collections.abc import Iterator
from pathlib import Path

from fabula.models.analyst import analyze, summarize
from fabula.models.characters import Character, CharacterBook, mentioned, same_person, slug
from fabula.models.conversation import Conversation, Message
from fabula.models.conversation_store import ConversationStore
from fabula.models.llm_client import OllamaClient
from fabula.models.story import Story
from fabula.models.world import generate as generate_world, narrator_view, place_line, public_view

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
        # se reserva un cuarto del contexto para que quepa la respuesta del modelo
        self.history_tokens = max_context_tokens * 3 // 4
        self._analysis_lock = threading.Lock()  # dos análisis a la vez escribirían las mismas fichas

    def story(self, conversation_id: int) -> Story:
        return Story(self.stories_dir / str(int(conversation_id)))

    # --- partidas ---

    def list_conversations(self) -> list[dict]:
        return self.store.list()

    def create(self) -> Conversation:
        return self.store.create()

    def get(self, conversation_id: int) -> Conversation | None:
        return self.store.get(conversation_id)

    def start_story(self, conversation_id: int, setup: dict) -> bool:
        """Guarda lo elegido al empezar (tipo de historia y protagonista). Devuelve False si la partida no existe.
        El mundo se borra: hay que generarlo de nuevo para lo elegido."""
        if not self.store.rename(conversation_id, f"{setup['nombre']} · {' / '.join(setup['generos'])}"):
            return False
        self.story(conversation_id).save_setup(setup | {"mundo": None})
        return True

    def create_world(self, conversation_id: int) -> dict | None:
        """Genera (o vuelve a generar) el mundo de la historia. Devuelve {"world": markdown sin el secreto}
        o {"error": ...}; None si la partida no existe o no tiene historia elegida."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if setup is None or self.store.get(conversation_id) is None:
            return None
        if not self.client.model:
            return {"error": "Primero elige un modelo de IA."}
        try:
            world = generate_world(self.client, setup)
        except (OSError, ValueError) as e:
            return {"error": f"No se pudo crear el mundo: {e}"}
        story.save_setup(setup | {"mundo": world})
        return {"world": public_view(world)}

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
        if setup["mundo"]:
            lines.append(narrator_view(setup["mundo"]))
        who = f", {setup['quien']}" if setup["quien"] else " (invéntale un pasado acorde a la historia)"
        lines.append(f"Protagonista (el jugador, a quien narras como «tú»): {setup['nombre']}{who}. "
                     f"Pronombres: {setup['pronombres']}; concuerda el género gramatical "
                     f"y que los demás personajes le llamen por su nombre.")
        return Message("system", "\n".join(lines))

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
        parts = [line for line in [place_line(setup.get("mundo"), state.get("lugar", ""))] if line]
        characters = story.characters.all()
        present = self._in_scene(characters, state, text)[:MAX_PRESENT]
        seen = state.get("visto", {})
        absent = sorted((c for c in characters if all(c is not p for p in present)),
                        key=lambda c: seen.get(c.name, -1), reverse=True)[:MAX_ABSENT]
        if present:
            parts.append("Personajes en escena (respeta su carácter, lo que quieren y lo que recuerdan):\n\n"
                         + "\n\n".join(c.card(text) for c in present))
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
        # piensa, por turnos, el que más tiempo lleva sin pensar de los que estaban en escena
        candidates = self._in_scene(characters, state, player_text + "\n" + narration)
        thinker = min(candidates, key=lambda c: thought_turns.get(c.name, -1), default=None)

        setup = story.load_setup() or {}
        places = [p.partition(":")[0].strip() for p in (setup.get("mundo") or {}).get("lugares", [])]
        try:
            analysis = analyze(self.client, player_text, narration, thinker.name if thinker else None,
                               setup.get("nombre", ""), setup.get("pronombres", ""), places)
        except (OSError, ValueError) as e:  # el turno ya está guardado: solo se pierde la actualización
            return {"messages": [], "error": f"No se pudieron actualizar los personajes: {e}"}

        messages, changed = [], set()
        if setup.get("nombre"):  # el protagonista nunca tiene ficha de personaje, aunque el analista lo nombre
            analysis.present = [p for p in analysis.present if not same_person(p["nombre"], setup["nombre"])]
        present = self._present_after(analysis, characters, state, turn, story.characters, messages)

        if analysis.thought and thinker:
            tone, text = analysis.thought
            thinker.add_thought(tone, text)
            thought_turns[thinker.name] = turn
            changed.add(thinker.name)
            messages.append(("thought", f"💭 **{thinker.name}** ({tone}) «{text}»"))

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
        state["turno"] = turn
        story.save_state(state)
        for role, content in messages:  # se guardan para verlos al volver a abrir la partida
            self.store.add_message(conversation_id, role, content)
        return {"messages": [{"role": role, "content": content} for role, content in messages]}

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
                book.save(character)
                characters.append(character)
                del pending[slug(name)]
                messages.append(("note", f"📖 Nueva ficha: **{character.name}**"
                                         + (f" — {character.description}" if character.description else "")))
            if character not in present:
                present.append(character)
        for key in [k for k, e in pending.items() if turn - e["turnos"][-1] > PENDING_FORGET]:
            del pending[key]  # nombres que salieron una vez y nunca más
        return present
