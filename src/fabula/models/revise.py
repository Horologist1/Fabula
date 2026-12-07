"""La revisión rápida de cada turno (pedida por Miguel, 7 dic: «Ahora nada de tontas» salió en una partida).

El narrador escribe en directo y, justo después, mientras se actualizan las fichas, otra llamada corta lee el turno y
devuelve SOLO las frases que hay que arreglar (sin sentido, mal construidas, con la persona o el tiempo verbal
equivocados, palabras inventadas o de América), cada una con su corrección. Python las cambia en el texto guardado y la
página sustituye el turno. Como la IA solo escribe los arreglos (casi siempre ninguno), tarda poco: un par de segundos
con una API; algo más con un modelo local. Si falla, el turno se queda como estaba."""
from fabula.models.conversation import Message
from fabula.models.narrator_prompt import LANGUAGE

MAX_FIXES = 4
SCHEMA = {
    "type": "object",
    "properties": {"arreglos": {"type": "array", "items": {
        "type": "object", "properties": {"mal": {"type": "string"}, "bien": {"type": "string"}},
        "required": ["mal", "bien"]}}},
    "required": ["arreglos"],
}
PROMPT = """\
Eres corrector de estilo de una novela interactiva escrita en segunda persona («tú» es el protagonista). Lee el \
turno y busca solo errores claros: frases sin sentido o que no se entienden, palabras inventadas o mal escritas, \
concordancias rotas, la persona o el tiempo verbal equivocados, palabras que no son de España. No toques el estilo, \
el contenido, los nombres ni lo que dicen los personajes si se entiende.
Devuelve JSON: arreglos, cada uno con «mal» (el trozo exacto del texto, copiado letra a letra, lo más corto posible) \
y «bien» (cómo debe quedar). Casi siempre no hay ninguno: [].
{language}"""


def review(client, narration: str) -> list[tuple[str, str]]:
    """[(mal, bien)] que de verdad están en el texto. Lanza OSError o ValueError si la IA falla."""
    data = client.chat_json([Message("system", PROMPT.format(language=LANGUAGE)), Message("user", narration)],
                            SCHEMA, max_tokens=300)
    fixes = []
    for item in (data.get("arreglos") or [])[:MAX_FIXES] if isinstance(data, dict) else []:
        if not isinstance(item, dict):
            continue
        bad, good = str(item.get("mal", "")), str(item.get("bien", "")).strip()
        # solo trozos que existen, cortos (nada de reescribir párrafos) y que cambian algo
        if bad.strip() and good and bad in narration and bad != good and len(bad) <= 200 and len(good) <= 2 * len(bad) + 20:
            fixes.append((bad, good))
    return fixes


def apply(narration: str, fixes: list[tuple[str, str]]) -> str:
    for bad, good in fixes:
        narration = narration.replace(bad, good, 1)
    return narration
