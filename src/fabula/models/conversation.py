from dataclasses import dataclass


@dataclass
class Message:
    role: str  # "system" | "user" | "assistant" | "thought" | "note" | "tarot" (los tres últimos, solo para el jugador)
    content: str


CHARS_PER_TOKEN = 3.0      # por defecto, conservador para español y código
CHARS_PER_TOKEN_MAX = 4.5  # tope de lo medido: con Gemma el español va a ~4,2 caracteres por token


def estimate_tokens(text: str, chars_per_token: float = CHARS_PER_TOKEN) -> int:
    """Estimación aproximada. El narrador usa la proporción medida en su último turno (ChatController._calibrate):
    con 3 fijos, Gemma creía la ventana llena con la mitad vacía y no veía ni su turno anterior (tanda 3)."""
    return int(len(text) / chars_per_token) + 1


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
                       skip: int = 0, keep: int = 1, chars_per_token: float = CHARS_PER_TOKEN) -> list[Message]:
        """Prompt de sistema + `extra` + los turnos más recientes que quepan + `tail` + el último mensaje.

        - extra: lo que cambia poco (mundo, resumen). Va arriba: así el principio del mensaje se repite
          de un turno a otro y Ollama reutiliza lo que ya procesó (caché), en vez de leerlo de nuevo.
        - tail: lo que cambia en cada turno (lugar actual, fichas). Va justo antes del último mensaje.
        - skip: turnos antiguos que no se envían porque ya están resumidos.
        El último mensaje se incluye siempre, aunque sea muy largo; con `keep`, los `keep` últimos mensajes
        (p. ej. 5 = el del jugador y los dos turnos anteriores enteros), aunque no quepan: sin ellos el narrador
        no sabe qué acaba de pasar y se contradice o repite.
        Los pensamientos, avisos y cartas ("thought", "note", "tarot") son para el jugador: no se envían al modelo.
        """
        fixed = [self.system_prompt, *(m.content for m in extra), *(m.content for m in tail)]
        budget = max_tokens - sum(estimate_tokens(text, chars_per_token) for text in fixed)
        picked: list[Message] = []
        turns = self.turns()
        for i in range(len(turns) - 1, -1, -1):  # los `keep` últimos van aunque ya estén resumidos
            message = turns[i]
            if i < skip and len(picked) >= keep:
                break
            cost = estimate_tokens(message.content, chars_per_token)
            if cost > budget and len(picked) >= keep:
                break
            picked.append(message)
            budget -= cost
        picked.reverse()
        system = [Message("system", self.system_prompt)] if self.system_prompt else []
        return system + list(extra) + picked[:-1] + list(tail) + picked[-1:]
