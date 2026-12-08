"""La revisión rápida de cada turno (pedida por Miguel, 7 dic: «Ahora nada de tontas» salió en una partida).

El narrador escribe en directo y, justo después, mientras se actualizan las fichas, otra llamada corta lee el turno y
devuelve SOLO las frases que hay que arreglar (sin sentido, mal construidas, con la persona o el tiempo verbal
equivocados, palabras inventadas o de América), cada una con su corrección. Python las cambia en el texto guardado y la
página sustituye el turno. Como la IA solo escribe los arreglos (casi siempre ninguno), tarda poco: un par de segundos
con una API; algo más con un modelo local. Si falla, el turno se queda como estaba."""
import re

from fabula.models.conversation import Message
from fabula.models.narrator_prompt import LANGUAGE

MAX_FIXES = 6  # editor de diálogos (Miguel, 7 dic): más arreglos y algo más largos, que una réplica clara ocupa más
SCHEMA = {
    "type": "object",
    "properties": {"arreglos": {"type": "array", "items": {
        "type": "object", "properties": {"mal": {"type": "string"}, "bien": {"type": "string"}},
        "required": ["mal", "bien"]}}},
    "required": ["arreglos"],
}
PROMPT = """\
Eres editor de una novela interactiva escrita en segunda persona («tú» es el protagonista). Lo más importante son \
los diálogos: lee cada réplica como alguien que acaba de llegar y solo sabe lo que se ha contado.
- Réplicas que no se entienden a la primera: medias palabras, cosas que dan por sabidas y nadie ha explicado, \
imágenes raras («o vas a quedarte aquí, con el aire que sube»), frases con aire de refrán o que suenan ingeniosas \
pero no dicen nada («aquí las apuestas se cruzan antes que las palabras»). Reescríbelas claras: lo que el personaje \
quiere decir, con su tono, como lo diría una persona de verdad.
- Lo mismo en la narración: frases bonitas que no dicen nada y comparaciones absurdas.
- frases o actos del protagonista que el jugador no escribió («—Venimos a matricularla —anuncias»): «bien» vacío \
para quitarlos;
- la persona equivocada: un verbo en «tú» que es de otro («Celia inclina la cabeza, como si sopesaras» → sopesara);
- palabras inventadas, mal escritas o que no son de España; concordancias rotas; el tiempo verbal equivocado.
{context}No toques el estilo, el contenido ni los nombres: solo lo que está mal. Nunca añadas nombres, lugares, \
hechos ni explicaciones que no estén ya en el texto: reformula con lo que hay.
Devuelve JSON: arreglos, cada uno con «mal» (el trozo exacto del texto, copiado letra a letra, lo más corto posible) \
y «bien» (cómo debe quedar). Si todo está bien: [].
{language}"""


# lo que el corrector necesita para ver que una réplica no cuadra (Miguel, 7 dic: «a veces lo que dicen no tiene mucho
# sentido»): a qué contesta el turno y el género del protagonista («No eres el único» a una protagonista)
GENDER = {"ella": "femenino (ella)", "él": "masculino (él)", "elle": "neutro (elle)"}


def context(player: str = "", pronouns: str = "", before: str = "", known: list[str] = (), me: str = "") -> str:
    lines = []
    if known:  # tanda 4: «pregunta por Eleni», «el bloqueo de las 23:40» sin decir quién o qué es
        lines.append(f"El jugador ya conoce a: {', '.join(known)}. Si una réplica nombra a alguien, un sitio o un hecho "
                     "que no está ahí ni se ha contado, añade en pocas palabras quién o qué es, solo si el propio texto lo "
                     "dice («pregunta por Eleni, la que lleva las cuentas del puerto»); si no lo dice, déjalo como está: "
                     "no lo inventes.")
    if me:  # tanda 4: desconocidos que llamaban a la protagonista por su nombre
        lines.append(f"El protagonista se llama {me}: si alguien que no le conoce le llama por su nombre sin que nadie "
                     "se lo haya dicho, cámbialo por un trato sin nombre.")
    if before.strip():  # lo que ya se contó no hace falta explicarlo otra vez
        lines.append(f"Final del turno anterior (ya contado): «…{before.strip()[-700:]}».")
    if player.strip():
        lines.append(f"El jugador acaba de escribir: «{player.strip()[:400]}». Una réplica que no cuadra con eso, "
                     "también es un error.")
    if pronouns in GENDER:
        lines.append(f"El protagonista es {GENDER[pronouns]}: lo que se le dice concuerda con eso.")
    return "".join(line + "\n" for line in lines)


def review(client, narration: str, player: str = "", pronouns: str = "", before: str = "", known: list[str] = (),
           me: str = "") -> list[tuple[str, str]]:
    """[(mal, bien)] que de verdad están en el texto. Lanza OSError o ValueError si la IA falla."""
    data = client.chat_json([Message("system", PROMPT.format(language=LANGUAGE,
                                                             context=context(player, pronouns, before, known, me))),
                             Message("user", narration)], SCHEMA, max_tokens=700)
    # solo trozos cortos (nada de reescribir párrafos) y que no se borran
    # «bien» vacío solo para quitar lo que el narrador puso en boca del protagonista (una réplica con «—»)
    said = " ".join([narration, player, before, *known, me])
    return [(bad, good) for bad, good in _fixes(data, narration, MAX_FIXES)
            if (good or bad.lstrip().startswith("—")) and len(bad) <= 300 and len(good) <= 3 * len(bad) + 40
            and not adds_facts(bad, good, said)]


# partida de Sanae (8 dic): «representarás a los Teshima en Iwayama» → «en Iwayama, el torneo de las islas». Iwayama
# era el santuario; el torneo de las islas no existía. Un arreglo que alarga el texto con palabras que no estaban en
# ninguna parte, o con un nombre nuevo, mete hechos: fuera
NEW_WORDS = 2     # palabras con contenido que no estaban en el texto, a partir de las que un añadido es un hecho nuevo
GROWS = 10        # caracteres de más para que cuente como añadido (reformular cambia palabras sin alargar)


def _roots(text: str) -> set[str]:
    return {w.lower()[:5] for w in re.findall(r"[^\W\d_]{5,}", text)}


def adds_facts(bad: str, good: str, said: str) -> bool:
    """¿El arreglo mete un nombre propio nuevo, o alarga el texto con dos o más palabras que no salían en ningún sitio?"""
    names = set(re.findall(r"(?<![.!?¿¡—«]\s)(?<!^)\b[A-ZÁÉÍÓÚÑ][a-záéíóúñü]{2,}", good)) - set(re.findall(r"\w+", said))
    new = _roots(good) - _roots(said)
    return bool(names) or (len(new) >= NEW_WORDS and len(good) > len(bad) + GROWS)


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


# Segundo borrador de los diálogos (8 dic, a prueba: se queda solo si la tanda mejora; layers.extra("borrador")).
# La revisión de arriba arregla pocas frases sueltas; esta pasada mira solo las réplicas y reescribe todas las que no
# se entienden a la primera (tandas 4-6: los diálogos eran lo más flojo, también con DeepSeek)
MAX_DIALOGUE_FIXES = 12
DIALOGUE_PROMPT = """\
Eres editor de diálogos de una novela interactiva en segunda persona. Lee SOLO las réplicas de los personajes (lo que \
va tras «—» o entre comillas) como alguien que acaba de llegar a la historia y solo sabe lo contado.
Reescribe cada réplica que no se entienda a la primera: sentencias o refranes, metáforas oscuras, medias palabras, \
alusiones a gente, sitios o hechos que no se han presentado. La nueva versión dice claro lo que el personaje quiere \
decir, con su tono y en pocas palabras más; si nombra algo nuevo, dice quién o qué es. Quien habla y lo que quiere \
conseguir no cambian. No toques la narración ni las réplicas que ya se entienden.
{context}Devuelve JSON: arreglos, cada uno con «mal» (la réplica o el trozo exacto, copiado letra a letra) y «bien» \
(cómo debe quedar). Si todas se entienden: [].
{language}"""


def dialogue_draft(client, narration: str, before: str = "", known: list[str] = (), me: str = "") -> list[tuple[str, str]]:
    """[(mal, bien)] para las réplicas que no se entienden. Lanza OSError o ValueError si la IA falla."""
    data = client.chat_json([Message("system", DIALOGUE_PROMPT.format(language=LANGUAGE,
                                                                      context=context("", "", before, known, me))),
                             Message("user", narration)], SCHEMA, max_tokens=1200)
    return [(bad, good) for bad, good in _fixes(data, narration, MAX_DIALOGUE_FIXES)
            if good and len(bad) <= 400 and len(good) <= 2 * len(bad) + 80]
