"""«Otra aventura»: antes de empezarla, la IA lee TODA la memoria y la pone en orden.

Tras una aventura entera la memoria acumula de todo: hilos que ya se resolvieron (o que ya no importan), momentos de
la crónica que solo eran decorado, cosas que se contradicen («la posada se llama X»… y luego «Y») y un resumen hecho
de trozos. Antes de la siguiente aventura se hace limpieza, con una sola llamada (reutiliza review.fit/digest para
que todo quepa):

- **historia:** un resumen coherente de todo lo vivido, que sustituye a los trozos de resumen.md (los viejos se
  guardan en resumen-anterior.md, por si acaso).
- **cerrar:** hilos abiertos ya resueltos o que ya no importan → pasan a «Cerrados» (se pueden recuperar).
- **archivar:** momentos de la crónica que ya no importan → al Archivo del Diario (se pueden recuperar).
- **corregir:** lo que choca con otra cosa, reescrito con la versión que vale.

Lo que el jugador tocó a mano manda y no se toca: lo fijado en «Siempre presente» y todo lo que corrigió, añadió o
recuperó en el Diario (state "a_mano"). Lo fijado se le enseña a la IA para que, si algo choca con ello, gane lo
fijado. Los últimos turnos (cómo acabó la aventura) nunca se archivan.
"""
import re

from fabula.models.conversation import Message
from fabula.models.narrator_prompt import LANGUAGE
from fabula.models import memory, review

WORDS = 200          # largo del resumen de lo vivido
CONTEXT_BUDGET = 1000  # tokens para lo demás (rostros, decisiones…): si no cabe, se condensa (review.fit)
CHRONICLE_SHOWN = 40   # momentos de la crónica que se le enseñan (los más recientes)
KEEP_LAST = 3          # los últimos momentos no se archivan nunca
ARCHIVE_SHARE = 0.6    # como mucho, se archiva esta parte de lo enseñado
HAND_MAX = 60          # textos tocados a mano que se recuerdan

PROMPT = """Eres el archivero de una partida de rol narrada{player}. Ha terminado una aventura y va a empezar otra \
con el mismo protagonista. Lee TODA la memoria y ponla en orden para que tenga sentido:

- historia: lo vivido hasta ahora, en un máximo de {words} palabras, en orden y sin contradicciones: quién es quién, \
qué ha pasado, cómo terminó la aventura y qué queda pendiente. Solo hechos de la memoria; no inventes nada.
- cerrar: los hilos abiertos (H…) que ya se resolvieron o que ya no importan.
- archivar: los momentos (C…) que ya no importan para lo que viene (decorado, cosas sin consecuencias). Deja los \
que pesan: promesas, deudas, secretos, muertes, relaciones, decisiones.
- corregir: lo que se contradice con otra cosa de la memoria. Para cada uno, su código (R…, C…, H… o V…) y el texto \
bien escrito, en menos de 25 palabras, con la versión que vale (la más repetida o la más reciente).

Lo que el jugador ha fijado MANDA: si algo choca con ello, corrige lo otro. No toques lo fijado. Si todo está bien, \
deja las listas vacías. {language}

Responde en JSON: {{"historia": "...", "cerrar": ["H2"], "archivar": ["C5"], "corregir": [{{"id": "C3", "bien": "..."}}]}}"""

_SCHEMA = {"type": "object", "properties": {
    "historia": {"type": "string"},
    "cerrar": {"type": "array", "items": {"type": "string"}},
    "archivar": {"type": "array", "items": {"type": "string"}},
    "corregir": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"}, "bien": {"type": "string"}}, "required": ["id", "bien"]}}},
    "required": ["historia", "cerrar", "archivar", "corregir"]}


def norm(text) -> str:
    """Para comparar textos: sin «(Turno N)», sin mayúsculas ni puntuación final."""
    return " ".join(memory.without_turn(str(text)).lower().split()).rstrip(".…!? ")


def remember_hand(state: dict, text) -> None:
    """Apunta que el jugador ha tocado este texto a mano (la limpieza no lo tocará)."""
    if key := norm(text):
        hand = [h for h in state.get("a_mano", []) if h != key]
        state["a_mano"] = (hand + [key])[-HAND_MAX:]


def numbered(items: dict[str, list[str]]) -> str:
    """{"R": [...], "C": [...]} → apartados con cada línea numerada «C3. …» (lo que la IA puede tocar)."""
    titles = {"R": "Resumen de lo anterior", "C": "Crónica (momentos, turno a turno)", "H": "Hilos abiertos",
              "V": "Lo que es cierto"}
    return "\n\n".join(f"## {titles[k]}\n" + "\n".join(f"{k}{i}. {' '.join(memory.without_turn(t).split())}"
                                                       for i, t in enumerate(lines, 1))
                       for k, lines in items.items() if lines)


def ask(client, items: dict[str, list[str]], pinned: list[str], context: str, player: str = "") -> dict:
    """La llamada a la IA. `items` son las listas que puede tocar (R resumen, C crónica, H hilos, V cierto);
    `pinned`, lo fijado (manda); `context`, el resto de la memoria. Lanza OSError/ValueError si la IA falla."""
    text = "\n\n".join(t for t in (
        "## Lo que el jugador ha fijado (manda, no lo toques)\n" + "\n".join(f"- {p}" for p in pinned) if pinned else "",
        review.fit(client, context, player, CONTEXT_BUDGET) if context else "",
        numbered(items)) if t)
    system = PROMPT.format(player=f" (protagonista: {player})" if player else "", words=WORDS, language=LANGUAGE)
    data = client.chat_json([Message("system", system), Message("user", text)], _SCHEMA, temperature=0,
                            max_tokens=900)
    return data if isinstance(data, dict) else {}


def _code(value, kind: str, size: int) -> int | None:
    """«C3», «c3», 3 o «3» → índice 2 (de la lista `kind`); None si no vale."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        n = value
    else:
        found = re.fullmatch(rf"\s*{kind}?\s*(\d+)\s*\.?\s*", str(value), re.IGNORECASE)
        if not found:
            return None
        n = int(found.group(1))
    return n - 1 if 1 <= n <= size else None


def plan(answer: dict, items: dict[str, list[str]], hand: set[str]) -> dict:
    """Lo que de verdad se hará con la respuesta, ya filtrado: {"historia", "cerrar": [índices de H],
    "archivar": [índices de C], "corregir": {(clase, índice): texto}}. Nada de lo tocado a mano, nada fuera de
    rango, ni los últimos momentos, ni más de ARCHIVE_SHARE de la crónica."""
    free = lambda kind, i: norm(items[kind][i]) not in hand
    out = {"historia": review._cut(" ".join(str(answer.get("historia", "")).split()), WORDS + 20),
           "cerrar": [], "archivar": [], "corregir": {}}
    for value in answer.get("cerrar") or []:
        if (i := _code(value, "H", len(items.get("H", [])))) is not None and free("H", i) and i not in out["cerrar"]:
            out["cerrar"].append(i)
    chron = items.get("C", [])
    limit = int(len(chron) * ARCHIVE_SHARE)
    for value in answer.get("archivar") or []:
        i = _code(value, "C", len(chron))
        if (i is not None and i < len(chron) - KEEP_LAST and free("C", i) and i not in out["archivar"]
                and len(out["archivar"]) < limit):
            out["archivar"].append(i)
    for fix in answer.get("corregir") or []:
        if not isinstance(fix, dict) or not (text := memory.clean(fix.get("bien", ""))):
            continue
        code = str(fix.get("id", "")).strip().upper()[:1]
        if code in items and (i := _code(fix.get("id"), code, len(items[code]))) is not None and free(code, i):
            if norm(text) != norm(items[code][i]):
                out["corregir"][(code, i)] = text
    return out


def with_turn(old: str, text: str) -> str:
    """Conserva el «(Turno N)» del texto viejo."""
    turn = memory.turn_of(old)
    return f"(Turno {turn}) {text}" if turn is not None else text


def message(done: dict) -> str:
    """La línea para el jugador: lo que se ha hecho. "" si no se ha tocado nada."""
    bits = [f"{n} {one if n == 1 else many}" for n, one, many in (
        (len(done["cerrar"]), "hilo resuelto", "hilos resueltos"),
        (len(done["archivar"]), "momento archivado", "momentos archivados"),
        (len(done["corregir"]), "contradicción corregida", "contradicciones corregidas")) if n]
    if not bits and not done["historia"]:
        return ""
    said = ", ".join(bits[:-1]) + (" y " if len(bits) > 1 else "") + (bits[-1] if bits else "")
    return ("**Tu memoria, en orden** · Fábula ha repasado todo lo vivido"
            + (f": {said}" if said else "") + ". Lo tienes en el Diario, y puedes recuperar lo que quieras.")
