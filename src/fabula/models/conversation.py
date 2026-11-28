from dataclasses import dataclass


@dataclass
class Message:
    role: str  # "system" | "user" | "assistant" | "thought" | "note" (estos dos, solo para el jugador)
    content: str


def estimate_tokens(text: str) -> int:
    # ponytail: estimación aproximada (1 token ≈ 3 caracteres, conservadora para español y código);
    # usar el recuento real de Ollama (prompt_eval_count) si hiciera falta precisión
    return len(text) // 3 + 1


class Conversation:
    """Una conversación: su id, su título y los mensajes del jugador y del narrador.

    El prompt de sistema no se guarda con los mensajes: se añade al enviarlos al modelo,
    así un cambio en las instrucciones del narrador se aplica también a conversaciones antiguas.
    """

    def __init__(self, system_prompt: str = "", id: int | None = None,
                 title: str = "Nueva partida", messages: list[Message] | None = None):
        self.system_prompt = system_prompt
        self.id = id
        self.title = title
        self.messages = messages if messages is not None else []

    def add(self, role: str, content: str) -> None:
        self.messages.append(Message(role, content))

    def turns(self) -> list[Message]:
        """Solo lo que dicen el jugador y el narrador."""
        return [m for m in self.messages if m.role in ("user", "assistant")]

    def context_window(self, max_tokens: int, extra: list[Message] = ()) -> list[Message]:
        """Prompt de sistema + `extra` (p. ej. fichas de personajes) + los mensajes más recientes que quepan.

        El último mensaje se incluye siempre, aunque sea muy largo.
        Los pensamientos y avisos ("thought", "note") son para el jugador: no se envían al modelo.
        """
        budget = max_tokens - estimate_tokens(self.system_prompt) - sum(estimate_tokens(m.content) for m in extra)
        picked: list[Message] = []
        for message in reversed(self.turns()):
            cost = estimate_tokens(message.content)
            if cost > budget and picked:
                break
            picked.append(message)
            budget -= cost
        system = [Message("system", self.system_prompt)] if self.system_prompt else []
        return system + list(extra) + picked[::-1]
