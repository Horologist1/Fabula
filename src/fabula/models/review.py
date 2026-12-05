"""La pausa al final de cada parte: antes de planear la siguiente, la IA lee TODA la memoria de la partida.

En los turnos normales el narrador solo recibe lo que viene al caso (memory.py). Al cambiar de parte se hace al
revés: se junta todo (resumen, pasos de la aventura, crónica, Diario, hilos, decisiones, fichas de los rostros, lo
que han movido fuera de escena) y la IA escribe un **repaso** corto: hacia dónde va la historia, qué debe pesar en la
parte nueva y dónde está cada rostro. Con ese repaso se planea la parte (world.prepare_event).

Si todo junto no cabe en lo que Gemma puede leer de una vez (BUDGET), se resume antes por trozos (CHUNK) y el repaso
se hace sobre esos resúmenes. Lo más antiguo es lo primero que se condensa; lo de esta parte llega casi entero.
"""
from fabula.models.conversation import Message, estimate_tokens
from fabula.models.narrator_prompt import LANGUAGE

BUDGET = 2600   # tokens de memoria que se leen de una vez (el contexto es de 8192: queda sitio de sobra)
CHUNK = 1800    # tamaño de cada trozo cuando hay que resumir antes
MAX_CHUNKS = 4  # como mucho, 4 llamadas de resumen: más de eso, lo más antiguo se corta
WORDS = 170     # largo del repaso

CONDENSE_PROMPT = """Eres el archivero de una partida de rol narrada. Condensa estas notas de la partida{player} en un \
máximo de 120 palabras. Conserva nombres, promesas, deudas, secretos, decisiones del protagonista y lo que quedó a \
medias; quita lo decorativo. No inventes nada. {language}

Responde en JSON: {{"resumen": "..."}}"""

REVIEW_PROMPT = """Eres el director de una partida de rol narrada{player}. Termina la parte {done} y va a empezar la \
parte {next}. Antes de planearla, lee TODA la memoria de la partida y escribe un repaso para quien la va a planear.

En un máximo de {words} palabras, en frases claras:
- Cuánto se ha acercado el protagonista al objetivo final y qué le falta.
- Qué hilos abiertos, promesas o decisiones deben pesar en la parte nueva (los dos o tres más importantes).
- Dónde está y qué quiere ahora cada rostro, y cómo está con el protagonista.
- Qué se ha olvidado y conviene recuperar.
No inventes hechos que no estén en la memoria. No escribas la escena: solo el repaso. {language}

Responde en JSON: {{"repaso": "..."}}"""

_SCHEMA = {"type": "object", "properties": {"resumen": {"type": "string"}}, "required": ["resumen"]}
_REVIEW_SCHEMA = {"type": "object", "properties": {"repaso": {"type": "string"}}, "required": ["repaso"]}


def digest(sections: list[tuple[str, list[str]]]) -> str:
    """[(título, líneas)] → texto en apartados «## Título». Los apartados vacíos no salen."""
    return "\n\n".join(f"## {title}\n" + "\n".join(f"- {' '.join(str(l).split())}" for l in lines)
                       for title, lines in sections if any(str(l).strip() for l in lines))


def chunks(text: str, size: int = CHUNK) -> list[str]:
    """Parte el texto por líneas en trozos de unos `size` tokens (una línea larga va sola en su trozo)."""
    out, current = [], []
    for line in text.splitlines():
        if current and estimate_tokens("\n".join([*current, line])) > size:
            out.append("\n".join(current))
            current = []
        current.append(line)
    if current:
        out.append("\n".join(current))
    return out


def _cut(text, words: int) -> str:
    parts = str(text).split()
    return " ".join(parts[:words]) + ("…" if len(parts) > words else "")


def fit(client, text: str, player: str = "", budget: int = BUDGET) -> str:
    """El texto tal cual si cabe; si no, condensado por trozos. Lo más reciente (al final) se condensa lo último:
    si hay más trozos de los que se pueden resumir, los más antiguos se quedan fuera."""
    if estimate_tokens(text) <= budget:
        return text
    pieces = chunks(text)
    old, recent = pieces[:-1][-(MAX_CHUNKS - 1):] if MAX_CHUNKS > 1 else [], pieces[-1]
    system = CONDENSE_PROMPT.format(player=f" (protagonista: {player})" if player else "", language=LANGUAGE)
    short = []
    for piece in old:
        data = client.chat_json([Message("system", system), Message("user", piece)], _SCHEMA, max_tokens=300)
        if summary := _cut((data or {}).get("resumen", "") if isinstance(data, dict) else "", 130):
            short.append(summary)
    result = "\n\n".join(["## Lo anterior, condensado", *short, recent]) if short else recent
    if estimate_tokens(result) > budget:  # lo último, aun así, demasiado largo: se queda su final
        result = result[-budget * 3:]
    return result


def review(client, sections: list[tuple[str, list[str]]], done: int, player: str = "") -> str:
    """El repaso de toda la memoria al terminar la parte `done`. "" si no hay nada que repasar.
    Lanza OSError si la IA falla y ValueError si no responde JSON."""
    text = digest(sections)
    if not text:
        return ""
    text = fit(client, text, player)
    system = REVIEW_PROMPT.format(player=f" (protagonista: {player})" if player else "", done=done, next=done + 1,
                                  words=WORDS, language=LANGUAGE)
    data = client.chat_json([Message("system", system), Message("user", text)], _REVIEW_SCHEMA, temperature=0,
                            max_tokens=450)
    return _cut((data or {}).get("repaso", "") if isinstance(data, dict) else "", WORDS + 20)
