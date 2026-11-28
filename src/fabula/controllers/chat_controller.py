import threading
from collections.abc import Iterator
from pathlib import Path

from fabula.models.analyst import analyze
from fabula.models.characters import Character, CharacterBook, mentioned, same_person, slug
from fabula.models.conversation import Conversation, Message
from fabula.models.conversation_store import ConversationStore
from fabula.models.llm_client import OllamaClient
from fabula.models.story import Story

MAX_PRESENT = 3          # personajes en escena con ficha completa para el narrador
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
        """Guarda el género y el protagonista elegidos al empezar. Devuelve False si la partida no existe."""
        if not self.store.rename(conversation_id, f"{setup['nombre']} · {setup['genero']}"):
            return False
        self.story(conversation_id).save_setup(setup)
        return True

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
        extra = [m for m in [self._setup_message(story), self._characters_message(story, text)] if m]
        conversation.add("user", text)
        reply = []
        try:
            for chunk in self.client.stream_chat(conversation.context_window(self.history_tokens, extra)):
                reply.append(chunk)
                yield chunk
        except OSError as e:  # URLError y los errores de Ollama son OSError
            yield f"\n\n*No puedo hablar con Ollama: {e}. ¿Está encendido?*"
            return  # no se guarda nada: así no queda un turno sin respuesta
        self.store.add_message(conversation.id, "user", text)
        self.store.add_message(conversation.id, "assistant", "".join(reply))

    @staticmethod
    def _in_scene(characters: list[Character], state: dict, text: str) -> list[Character]:
        """Los que el analista vio en escena el turno pasado, más los que el jugador nombra ahora."""
        names = state.get("presentes", [])
        return [c for c in characters if c.name in names or mentioned(c.name, text)]

    @staticmethod
    def _setup_message(story: Story) -> Message | None:
        """Género y protagonista: van en cada turno, no solo en el primero, para que no se olviden."""
        setup = story.load_setup()
        if not setup:
            return None
        who = f", {setup['quien']}" if setup["quien"] else " (invéntale un pasado acorde al género)"
        return Message("system", f"Género de la historia: {setup['genero']}.\n"
                                 f"Protagonista (el jugador, a quien narras como «tú»): {setup['nombre']}{who}. "
                                 f"Pronombres: {setup['pronombres']}; concuerda el género gramatical "
                                 f"y que los demás personajes le llamen por su nombre.")

    def _characters_message(self, story: Story, text: str) -> Message | None:
        """Fichas para el narrador: completas para los que están en escena, una línea para el resto."""
        characters = story.characters.all()
        if not characters:
            return None
        present = self._in_scene(characters, story.load_state(), text)[:MAX_PRESENT]
        absent = [c for c in characters if c not in present]
        parts = ["Fichas de los personajes de esta historia. Respeta su carácter, lo que quieren y lo que recuerdan."]
        if present:
            parts.append("En escena:\n\n" + "\n\n".join(c.card(text) for c in present))
        if absent:
            parts.append("Fuera de escena (pueden volver):\n" + "\n".join(c.line() for c in absent))
        return Message("system", "\n\n".join(parts))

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
            return self._update_story(conversation_id, story, turns[-2].content, turns[-1].content, len(turns))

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
        try:
            analysis = analyze(self.client, player_text, narration, thinker.name if thinker else None,
                               setup.get("nombre", ""), setup.get("pronombres", ""))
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
