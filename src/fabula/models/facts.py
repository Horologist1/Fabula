"""Los hechos del mundo: lo que llevas, dónde está cada personaje y quién ya no está (muerto o ido para siempre).

Idea traída de otros juegos con máster IA (Old Greg's Tavern, Friends & Fables, CriticaLLM): sus fallos de coherencia
más vistos son objetos que reaparecen, personajes en dos sitios a la vez y cosas que el jugador da por hechas sin
tenerlas. Aquí, como en todo Fábula, la IA solo informa y Python lleva la cuenta:

1. El analista dice, tras cada turno, qué objetos consigues o pierdes, quién se marcha (y adónde) y quién muere.
2. Python lo apunta en estado.json («hechos») y sabe dónde está cada uno: quien sale en escena está en el lugar.
3. El narrador recibe lo que llevas y dónde está quien no está en escena; los muertos no vuelven.
4. El juez (check), antes de narrar, mira si lo que intenta el jugador choca con estos hechos.
"""
import re
import unicodedata

from fabula.models.conversation import Message
from fabula.models.narrator_prompt import LANGUAGE

MAX_ITEMS = 15        # objetos que se recuerdan: los más antiguos salen primero
ITEM_WORDS = 8
PLACE_WORDS = 8
DEAD = "murió"
CHECK_WORDS = 25


MAX_HANDS = 8         # objetos que importan con quién los tiene ahora («manos»)
PLAYER = "tú"
PLAYER_WORDS = {"tú", "tu", "yo", "el jugador", "la jugadora", "el protagonista", "la protagonista", "protagonista",
                "jugador", "jugadora"}


def empty() -> dict:
    return {"llevas": [], "paradero": {}, "fuera": {}, "manos": {}}


def load(state: dict) -> dict:
    """Los hechos de la partida (las antiguas no los tienen: empiezan vacíos)."""
    facts = state.get("hechos") or {}
    return empty() | {k: v for k, v in facts.items() if k in ("llevas", "paradero", "fuera", "manos")}


def _words(text: str) -> set[str]:
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return {w for w in re.findall(r"[a-z0-9]{3,}", plain) if w not in ("del", "las", "los", "una", "uno", "con", "que")}


def same_item(a: str, b: str) -> bool:
    """«la llave de hierro» y «llave de hierro oxidada» son la misma; «la llave» y «el mapa», no."""
    wa, wb = _words(a), _words(b)
    return bool(wa and wb) and len(wa & wb) >= max(1, min(len(wa), len(wb)) * 0.6)


def _cut(text, words: int) -> str:
    return " ".join(str(text).split()[:words]).strip(" .,;«»\"")


def is_player(holder: str, player_name: str = "") -> bool:
    holder = " ".join(holder.lower().split()).strip(" .«»")
    return holder in PLAYER_WORDS or bool(player_name) and holder == player_name.lower()


def update(facts: dict, gained: list[str], lost: list[str], present: list[str], place: str,
           left: list[tuple[str, str]], dead: list[str], moved: list[tuple[str, str]] = (),
           player_name: str = "") -> dict:
    """Apunta lo que ha pasado este turno. `left`: (nombre, adónde va o «»). `moved`: (objeto, quién lo tiene o dónde
    se queda) de lo que cambia de manos: si es el protagonista, lo lleva; si es otro, deja de llevarlo."""
    hands = dict(facts.get("manos") or {})
    gained, lost = list(gained), list(lost)
    for item, holder in moved:
        item, holder = _cut(item, ITEM_WORDS), _cut(holder, PLACE_WORDS)
        if not item or not holder:
            continue
        key = next((k for k in hands if same_item(k, item)), item)
        hands.pop(key, None)
        hands[key] = PLAYER if is_player(holder, player_name) else holder  # al final: lo último que se movió
        (gained if hands[key] == PLAYER else lost).append(key)
    carried = [i for i in facts["llevas"] if not any(same_item(i, x) for x in lost)]
    for item in gained:
        if (item := _cut(item, ITEM_WORDS)) and not any(same_item(item, x) for x in carried):
            carried.append(item)
    for item in lost:  # lo entregó o lo perdió sin decir a quién: ya no lo tiene
        key = next((k for k in hands if same_item(k, item)), None)
        if key and hands[key] == PLAYER:
            hands.pop(key)
    facts["llevas"] = carried[-MAX_ITEMS:]
    facts["manos"] = dict(list(hands.items())[-MAX_HANDS:])
    where, gone = facts["paradero"], facts["fuera"]
    for name in present:
        if gone.get(name) != DEAD:  # un muerto «presente» es un recuerdo o su cuerpo: sigue muerto
            gone.pop(name, None)
            if place:
                where[name] = _cut(place, PLACE_WORDS)
    for name, to in left:
        if name and gone.get(name) != DEAD:
            where[name] = _cut(to, PLACE_WORDS) if to else (f"se fue de {_cut(place, PLACE_WORDS)}" if place else "se fue")
    for name in dead:
        if name:
            gone[name] = DEAD
            where.pop(name, None)
    return facts


def is_dead(facts: dict, name: str) -> bool:
    return facts["fuera"].get(name) == DEAD


def carried_line(facts: dict) -> str:
    """Para el narrador: lo que lleva el protagonista (vacío si no consta nada)."""
    return f"Llevas: {'; '.join(facts['llevas'])}." if facts["llevas"] else ""


def hands_line(facts: dict) -> str:
    """Para el narrador, el juez y la pista: quién tiene cada objeto que importa (en la partida de Celeste, el cuaderno
    pasaba de la muchacha a tus manos y al suelo sin que nadie lo moviera)."""
    others = [f"{item}: {holder}" for item, holder in (facts.get("manos") or {}).items() if holder != PLAYER]
    return ("Quién tiene cada cosa (no cambia sin que se narre): " + "; ".join(others) + ".") if others else ""


def whereabouts(facts: dict, name: str) -> str:
    """« (murió)», « (ahora: en el puerto)» o «»: para la línea de quien no está en escena."""
    if is_dead(facts, name):
        return " (murió: no vuelve)"
    return f" (ahora: {facts['paradero'][name]})" if facts["paradero"].get(name) else ""


def for_analyst(facts: dict) -> str:
    return "; ".join(facts["llevas"]) or "nada que conste"


def summary(facts: dict, present: list[str]) -> str:
    """Los hechos en pocas líneas, para el juez."""
    lines = [f"Lleva: {'; '.join(facts['llevas']) or 'nada que conste, salvo lo normal de su oficio y su ropa'}."]
    if hands := hands_line(facts):
        lines.append(hands)
    if present:
        lines.append(f"En escena: {', '.join(present)}.")
    elsewhere = [f"{n} ({p})" for n, p in facts["paradero"].items() if n not in present and not is_dead(facts, n)]
    if elsewhere:
        lines.append(f"En otra parte: {', '.join(elsewhere[:8])}.")
    if dead := [n for n in facts["fuera"] if is_dead(facts, n)]:
        lines.append(f"Muertos: {', '.join(dead)}.")
    return "\n".join(lines)


# --- el juez: antes de narrar, ¿cuadra lo que intenta el jugador con los hechos? ---

CHECK_FIELD = ("no_cuadra", {"type": "string"})
CHECK_RULE = ("no_cuadra: si lo que intenta el protagonista da por hecho algo que contradice los hechos (usar un "
              "objeto concreto que no lleva ni está en la escena, aunque sea pequeño: un arma, una llave, un sobre, dinero; "
              "hablar o tocar a alguien que no está en escena o que murió; estar donde no está; dar por pasado algo que no "
              "ha pasado, como «ya te lo dije» o «tú me diste esto»), dilo en menos de 20 palabras («no lleva ninguna "
              "navaja»). Intentar conseguir algo, buscarlo, preguntar por alguien, recordarlo, ir a donde está, viajar "
              "o dejar pasar días sí cuadra (se cuenta el camino). La ropa y lo normal de su oficio, también (pero no armas, llaves "
              'ni documentos que no consten). Casi siempre "".')
CHECK_SCHEMA = {"type": "object", "properties": {CHECK_FIELD[0]: CHECK_FIELD[1]}, "required": [CHECK_FIELD[0]]}
CHECK_PROMPT = """\
Comprueba la coherencia de una historia interactiva. Lee los hechos y lo que intenta el protagonista y devuelve:
- {rule}
Hechos:
{facts}
Devuelve solo JSON.
{language}
"""


def check_prompt(facts_text: str) -> str:
    return CHECK_PROMPT.format(rule=CHECK_RULE, facts=facts_text, language=LANGUAGE)


def clean_check(value) -> str:
    return _cut(value, CHECK_WORDS) if isinstance(value, str) else ""


def check(client, text: str, facts_text: str, scene: str = "") -> str:
    """Lo que no cuadra («no lleva ninguna llave») o «». Lanza OSError si la IA falla y ValueError si no da JSON."""
    user = (f"Escena:\n{scene}\n\n" if scene else "") + f"Lo que intenta el protagonista:\n{text}"
    data = client.chat_json([Message("system", check_prompt(facts_text)), Message("user", user)],
                            CHECK_SCHEMA, max_tokens=80)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    return clean_check(data.get(CHECK_FIELD[0]))


# Sin mecánicas no hay árbitro que haga la comprobación de paso: para no hacer esperar en cada turno, el juez solo se
# llama si la acción nombra a alguien que no está en escena o usa algo que se lleva («saco», «le doy», «mi»…)
USE_WORDS = ("saco", "uso", "utilizo", "doy", "entrego", "enseño", "muestro", "tengo", "llevo", "abro", "enciendo",
             "disparo", "pago", "bebo", "leo", "lanzo", "ofrezco", "blando", "desenvaino", "mi", "mis", "cojo", "agarro",
             "empuño", "clavo", "pongo", "dejo", "tiro", "rompo", "corto")
# lo que da por pasado algo que quizá no pasó: también se mira (en las pruebas colaba «como ya te dije…»). Saltar el
# tiempo no: es una jugada válida y se cuenta (turn_prompt.travel_line; el juez lo trataba como invento, 8 dic)
CLAIMS = re.compile(r"\b(?:ya te (?:lo )?dije|como (?:ya )?(?:te )?dije|me (?:diste|dio|dieron|prometiste)|acordamos|ya lo "
                    r"(?:hemos|habíamos))\b", re.IGNORECASE)


def worth_checking(text: str, facts: dict, absent_names: list[str]) -> bool:
    """Si merece la pena llamar al juez: la acción nombra a alguien fuera de escena (o muerto), usa algo propio, da
    algo por pasado o salta el tiempo."""
    words = set(re.findall(r"\w+", text.lower()))
    if any(_words(name) & _words(text) for name in absent_names):
        return True
    return (bool(words & set(USE_WORDS)) or bool(CLAIMS.search(text))
            or any(same_item(i, text) for i in facts["llevas"]))


# Lo que se saca de la nada (tanda 5: con Gemma de juez colaban la navaja «que jamás he tenido», un fajo de billetes y
# un revólver). Sin IA: armas y dinero que no están en «Llevas» ni en la escena, o algo que el jugador dice no tener
# también lo que se usa sin «sacarlo» (tanda 6: «dejo caer la navaja», «la palpo», «le arranco la navaja»)
PULL = re.compile(r"\b(saco|sacando|empuño|desenvaino|blando|enarbolo|apunto con|esgrimo|extraigo|dejo caer|palpo|uso|"
                  r"utilizo|clavo|disparo|le doy|le tiendo|muestro|enseño|amenazo con|golpeo con|corto con|abro con|"
                  r"aprieto|acaricio|giro|guardo)\b\s+(?:de\s+\w+\s+\w+\s+)?"
                  r"((?:el|la|los|las|un|una|unos|unas|mi|mis|su|sus)\s+[\wáéíóúñü]+(?:\s+(?:de|del)\s+[\wáéíóúñü]+)?)",
                  re.IGNORECASE)
NEVER_HAD = re.compile(r"\b(que )?(nunca|jamás) (he|había|habías) (tenido|llevado)|\bque no (llevo|tengo)\b", re.IGNORECASE)
RISKY = {"navaja", "cuchillo", "puñal", "daga", "espada", "sable", "revólver", "revolver", "pistola", "escopeta", "fusil",
         "rifle", "táser", "taser", "billetes", "fajo", "monedas", "bolsa", "granada", "machete", "hacha", "ballesta"}


def pulled_from_nowhere(text: str, carried: list[str], scene: str = "") -> str:
    """«no lleva la navaja de marfil» si el jugador saca algo que no tiene; «» si no se puede saber sin IA."""
    for m in PULL.finditer(text):
        item = m.group(2).strip()
        words = _words(item)
        if any(same_item(item, c) for c in carried) or (words and words <= _words(scene)):
            continue
        if NEVER_HAD.search(text) or words & RISKY:
            return f"no lleva {item}: no lo tiene ni está a su alcance"
    return ""


def narrator_line(mismatch: str) -> str:
    """Para el narrador, junto a la acción: lo que el jugador da por hecho y no es así."""
    return (f"Lo que intenta el protagonista no cuadra con lo ocurrido: {mismatch.rstrip('.')}. Narra lo que pasa de "
            "verdad (lo intenta y no puede, o se da cuenta de que no es así), sin dárselo por bueno.")


# Las pistas que ya ha descubierto el jugador (state "halladas"). En las pruebas, una pista cambiaba de sentido de un
# turno a otro (una testigo contaba tres versiones) y los secundarios soltaban una nueva a cada pregunta, como un
# oráculo: así el narrador las ve fijas y retoma estas antes de inventar otra
MAX_CLUES = 8


def add_clues(clues: list[str], new: list[str]) -> list[str]:
    kept = list(clues)
    for clue in new:
        if not any(len(_words(clue) & _words(old)) >= max(3, len(_words(clue)) // 2) for old in kept):
            kept.append(clue)
    return kept[-MAX_CLUES:]


def clues_line(clues: list[str]) -> str:
    if not clues:
        return ""
    return ("Lo que ya sabe el protagonista (no cambia; quien lo dijo lo sostiene). Antes de dar un dato nuevo, que "
            "la escena tire de uno de estos: " + "; ".join(c.rstrip(".") for c in clues) + ".")


# Los objetos importantes de la escena, con cómo son la primera vez que se describen (state "objetos"). En las pruebas,
# un esquema dibujado con carbón acababa siendo de bolígrafo, de tinta y de arcilla, y una puerta de hierro, de roble
MAX_OBJECTS = 8
ARTICLES = {"el", "la", "los", "las", "un", "una", "unos", "unas", "su", "sus", "tu", "tus", "mi", "mis"}


def object_key(text: str) -> str:
    """La palabra que nombra el objeto: la primera que no es artículo («la puerta de hierro» → puerta)."""
    words = [w for w in re.findall(r"\w+", text.lower()) if w not in ARTICLES]
    return words[0] if words else ""


def add_objects(objects: list[str], new: list[str]) -> list[str]:
    """La primera descripción manda: si el objeto ya está, no se cambia."""
    kept = list(objects)
    keys = {object_key(o) for o in kept}
    for item in new:
        if (key := object_key(item)) and key not in keys:
            kept.append(item)
            keys.add(key)
    return kept[-MAX_OBJECTS:]


def objects_line(objects: list[str]) -> str:
    return ("Objetos ya descritos (no les cambies material, color ni forma): " + "; ".join(objects) + ".") \
        if objects else ""


# El momento del día solo avanza (en las pruebas, del anochecer se volvía al crepúsculo). Si el analista apunta uno
# anterior del mismo día, se queda el que había; si cambia el día, vale el nuevo
DAY_PARTS = ["madrugada", "amanecer", "alba", "mañana", "mediodía", "tarde", "atardecer", "crepúsculo", "ocaso",
             "anochecer", "noche", "medianoche"]
DAY_RANK = {"madrugada": 0, "amanecer": 1, "alba": 1, "mañana": 2, "mediodía": 3, "tarde": 4, "atardecer": 5,
            "crepúsculo": 5, "ocaso": 5, "anochecer": 6, "noche": 7, "medianoche": 8}
WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo", "mañana siguiente",
            "al día siguiente", "otro día", "día después")


def _rank(text: str) -> int | None:
    found = [DAY_RANK[w] for w in DAY_PARTS if w in text.lower()]
    return max(found) if found else None


def later_moment(old: str, new: str) -> str:
    if not old or not new:
        return new or old
    days_old = [d for d in WEEKDAYS if d in old.lower()]
    days_new = [d for d in WEEKDAYS if d in new.lower()]
    if days_new and days_new != days_old:
        return new  # otro día
    a, b = _rank(old), _rank(new)
    return old if a is not None and b is not None and b < a else new


def mentions(text: str, deadline: str) -> bool:
    """Si la narración ya cuenta el plazo: sale alguna de sus palabras con peso («amanecer», «reunión», «días»)."""
    key = ({w for w in _words(deadline) if len(w) >= 5 and w not in ("antes", "acabe", "mucho", "vuelva")}
           or {w for w in _words(deadline) if len(w) >= 4})
    return bool(key & _words(text))


# Lo que apunta el analista como plazo tiene que serlo (partidas completas, 9 dic: «Determinar el tiempo antes del
# fallo catastrófico» o «En cuestión de segundos», que se quedó siete turnos como plazo)
DEADLINE = re.compile(r"^(antes de|antes del|hasta|para (el|la|esta|este|mañana|cuando)|en (menos de )?(\d+|un|una|dos|tres|"
                      r"cuatro|cinco|seis|siete|diez|unos|unas|pocos|pocas)\b|dentro de|mañana|esta (noche|tarde|mañana)|"
                      r"al (amanecer|anochecer|alba|mediodía)|el (agua|aire|tiempo|grano|dinero|combustible|plazo) )",
                      re.IGNORECASE)


def is_deadline(text: str) -> bool:
    """¿Tiene forma de plazo? «antes de que…», «en dos días», «mañana», «el agua da para dos días»; no «En cuestión de
    segundos» ni un objetivo («Determinar el tiempo…»)."""
    text = " ".join(text.split()).strip(" .«»\"")
    return bool(DEADLINE.match(text)) and "cuestión de" not in text.lower()
