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
Eres corrector de una novela interactiva escrita en segunda persona («tú» es el protagonista). Lee el turno frase \
a frase y busca errores claros:
- frases que no se entienden o no tienen sentido (también en boca de un personaje), y comparaciones absurdas;
- réplicas de un personaje que suenan ingeniosas pero no dicen nada claro, o que nadie diría hablando («aquí las \
apuestas se cruzan antes que las palabras»): cámbialas por lo que de verdad quiere decir, dicho llano y con su tono;
- frases o actos del protagonista que el jugador no escribió («—Venimos a matricularla —anuncias»): «bien» vacío \
para quitarlos;
- la persona equivocada: un verbo en «tú» que es de otro («Celia inclina la cabeza, como si sopesaras» → sopesara);
- palabras inventadas, mal escritas o que no son de España; concordancias rotas; el tiempo verbal equivocado.
{context}No toques el estilo, el contenido ni los nombres: solo lo que está mal.
Devuelve JSON: arreglos, cada uno con «mal» (el trozo exacto del texto, copiado letra a letra, lo más corto posible) \
y «bien» (cómo debe quedar). Si todo está bien: [].
{language}"""


# lo que el corrector necesita para ver que una réplica no cuadra (Miguel, 7 dic: «a veces lo que dicen no tiene mucho
# sentido»): a qué contesta el turno y el género del protagonista («No eres el único» a una protagonista)
GENDER = {"ella": "femenino (ella)", "él": "masculino (él)", "elle": "neutro (elle)"}


def context(player: str = "", pronouns: str = "") -> str:
    lines = []
    if player.strip():
        lines.append(f"El jugador acaba de escribir: «{player.strip()[:400]}». Una réplica que no cuadra con eso, "
                     "también es un error.")
    if pronouns in GENDER:
        lines.append(f"El protagonista es {GENDER[pronouns]}: lo que se le dice concuerda con eso.")
    return "".join(line + "\n" for line in lines)


def review(client, narration: str, player: str = "", pronouns: str = "") -> list[tuple[str, str]]:
    """[(mal, bien)] que de verdad están en el texto. Lanza OSError o ValueError si la IA falla."""
    data = client.chat_json([Message("system", PROMPT.format(language=LANGUAGE, context=context(player, pronouns))),
                             Message("user", narration)], SCHEMA, max_tokens=400)
    # solo trozos cortos (nada de reescribir párrafos) y que no se borran
    # «bien» vacío solo para quitar lo que el narrador puso en boca del protagonista (una réplica con «—»)
    return [(bad, good) for bad, good in _fixes(data, narration, MAX_FIXES)
            if (good or bad.lstrip().startswith("—")) and len(bad) <= 200 and len(good) <= 2 * len(bad) + 20]


def _fixes(data, narration: str, most: int) -> list[tuple[str, str]]:
    """Los arreglos de la respuesta que de verdad están en el texto y cambian algo."""
    fixes = []
    for item in (data.get("arreglos") or [])[:most] if isinstance(data, dict) else []:
        if isinstance(item, dict):
            bad, good = str(item.get("mal", "")), str(item.get("bien", "")).strip()
            if bad.strip() and bad in narration and bad != good:
                fixes.append((bad, good))
    return fixes


def apply(narration: str, fixes: list[tuple[str, str]]) -> str:
    for bad, good in fixes:
        narration = narration.replace(bad, good, 1)
    return narration


# La «Nota al narrador» (Miguel, 7 dic): el jugador corrige algo que se le ha ido a la historia («Iván sigue en la
# sala», «la taberna está en el puerto, no en la plaza»). Se arregla el último turno solo donde choca con la nota
NOTE_PROMPT = """\
Eres corrector de una novela interactiva escrita en segunda persona («tú» es el protagonista). El jugador ha visto \
un error en el último turno y lo corrige así: «{note}».
Cambia solo los trozos del turno que chocan con esa corrección, lo mínimo para que cuadren; lo demás, igual.
Devuelve JSON: arreglos, cada uno con «mal» (el trozo exacto del texto, copiado letra a letra) y «bien» (cómo debe \
quedar). Si nada choca: [].
{language}"""


def correct(client, narration: str, note: str) -> list[tuple[str, str]]:
    """[(mal, bien)] para que el turno cuadre con la nota del jugador. Lanza OSError o ValueError si la IA falla."""
    data = client.chat_json([Message("system", NOTE_PROMPT.format(note=note, language=LANGUAGE)),
                             Message("user", narration)], SCHEMA, max_tokens=500)
    return [(bad, good) for bad, good in _fixes(data, narration, MAX_FIXES + 2) if len(bad) <= 400]
