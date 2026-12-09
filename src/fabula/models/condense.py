"""Ideas largas en el formulario (Miguel, 9 dic: «¿hay máximo en "De qué va tu historia"? por si alguien pega un
prompt hecho en otro sitio»).

Antes, «¿De qué va tu historia?», «Detalles y estilo», «¿Cómo es tu mundo?» y «¿Qué más quieres ver?» cortaban a 300-400
caracteres sin avisar: lo pegado se perdía. Ahora admiten hasta LONG caracteres (con contador en la página), pero esos
textos van en muchos prompts (el del mundo, cada turno del narrador, las misiones…) y Gemma e4b no da para tanto.

Así que, al crear el mundo, si alguno pasa de su tamaño corto (SHORT), UNA llamada corta los resume todos juntos sin
perder nada de lo que pide el jugador (personajes, lugares, relaciones, sucesos, lo que no quiere). El resumen ocupa el
sitio del texto (todo lo de después lo usa sin cambios) y el texto entero se guarda aparte («<campo>_jugador»): la idea
central (premise.py) lo lee entero, y la configuración de la partida lo devuelve tal como lo escribiste. Si la llamada
falla, se recorta por la última frase que quepa.
"""
import re

from fabula.models.conversation import Message
from fabula.models.narrator_prompt import LANGUAGE

LONG = 1500  # lo más que admite el formulario
SHORT = {"concepto": 300, "tono": 300, "situacion": 400, "ideas": 300}  # lo que cabe en los prompts de siempre
NAMES = {"concepto": "De qué va la historia", "tono": "Detalles y estilo", "situacion": "Cómo es el mundo",
         "ideas": "Qué más quiere ver en el mundo"}
FULL = "_jugador"  # sufijo del texto entero: setup["concepto_jugador"]
TOKENS = 700

PROMPT = """Un jugador ha escrito esto para crear su historia interactiva (quizá lo pegó de otro sitio):
{texts}
Resume cada apartado en como mucho los caracteres que se indican, con sus palabras. No pierdas nada de lo que pide: \
personajes, nombres, lugares, relaciones, sucesos, reglas del mundo, tono y lo que no quiere. Quita solo lo que sobra: \
repeticiones, adornos e instrucciones para una IA («eres un máster…», «responde en…»). No inventes nada.
Devuelve solo JSON con una clave por apartado.
{language}"""


def full(setup: dict, key: str) -> str:
    """El texto del jugador tal como lo escribió (entero aunque se haya resumido)."""
    return setup.get(key + FULL) or setup.get(key, "")


def cut(text: str, limit: int) -> str:
    """Recorta por la última frase (o, si no hay, la última palabra) que quepa en limit caracteres."""
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    head = text[:limit]
    end = max(head.rfind(m) for m in (". ", "! ", "? ", "; ", "… "))
    if end >= limit // 2:
        return head[:end + 1].strip()
    return head.rsplit(" ", 1)[0].rstrip(",;:") + "…"


def long_fields(setup: dict) -> dict[str, str]:
    """{campo: texto} de los que no caben en su tamaño corto."""
    return {k: " ".join(str(setup.get(k) or "").split()) for k, n in SHORT.items()
            if len(" ".join(str(setup.get(k) or "").split())) > n}


def apply(client, setup: dict) -> dict:
    """setup con los textos largos resumidos (y el entero en «<campo>_jugador»). Sin textos largos, sin llamada.
    Un campo ya resumido (cabe y guarda su texto entero) no se vuelve a resumir: «Regenerar mundo» no llama otra vez."""
    long = long_fields(setup)
    if not long:
        return setup
    texts = "\n".join(f"- {k} ({NAMES[k]}; como mucho {SHORT[k]} caracteres): {v}" for k, v in long.items())
    schema = {"type": "object", "properties": {k: {"type": "string"} for k in long}, "required": list(long)}
    try:
        data = client.chat_json([Message("user", PROMPT.format(texts=texts, language=LANGUAGE))], schema,
                                temperature=0.2, max_tokens=TOKENS)
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    new = dict(setup)
    for k, text in long.items():
        short = data.get(k) if isinstance(data.get(k), str) else ""
        short = re.sub(r"\s+", " ", short).strip()
        new[k] = cut(short or text, SHORT[k])  # si la IA se pasa, también se recorta
        new[k + FULL] = text
    return new
