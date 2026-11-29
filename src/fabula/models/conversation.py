from dataclasses import dataclass


@dataclass
class Message:
    role: str  # "system" | "user" | "assistant" | "thought" | "note" | "tarot" (los tres últimos, solo para el jugador)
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

    def context_window(self, max_tokens: int, extra: list[Message] = (), tail: list[Message] = (),
                       skip: int = 0) -> list[Message]:
        """Prompt de sistema + `extra` + los turnos más recientes que quepan + `tail` + el último mensaje.

        - extra: lo que cambia poco (mundo, resumen). Va arriba: así el principio del mensaje se repite
          de un turno a otro y Ollama reutiliza lo que ya procesó (caché), en vez de leerlo de nuevo.
        - tail: lo que cambia en cada turno (lugar actual, fichas). Va justo antes del último mensaje.
        - skip: turnos antiguos que no se envían porque ya están resumidos.
        El último mensaje se incluye siempre, aunque sea muy largo.
        Los pensamientos, avisos y cartas ("thought", "note", "tarot") son para el jugador: no se envían al modelo.
        """
        fixed = [self.system_prompt, *(m.content for m in extra), *(m.content for m in tail)]
        budget = max_tokens - sum(estimate_tokens(text) for text in fixed)
        picked: list[Message] = []
        for message in reversed(self.turns()[skip:]):
            cost = estimate_tokens(message.content)
            if cost > budget and picked:
                break
            picked.append(message)
            budget -= cost
        picked.reverse()
        system = [Message("system", self.system_prompt)] if self.system_prompt else []
        return system + list(extra) + picked[:-1] + list(tail) + picked[-1:]
