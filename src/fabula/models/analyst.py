"""El analista: después de cada turno lee lo narrado y devuelve en JSON qué ha pasado.

No narra. Python usa su respuesta para crear fichas, guardar pensamientos y recuerdos.
Así el narrador solo tiene que contar la historia, sin acordarse de poner etiquetas.
"""
from dataclasses import dataclass, field

from fabula.models.conversation import Message
from fabula.models.feelings import BASE as BASE_FEELINGS
from fabula.models.narrator_prompt import LANGUAGE
from fabula.models import relics
from fabula.models.thoughts import ThoughtAsk, rule as thought_rule

THOUGHT_WORDS = 45   # tope de seguridad: se pide menos de 20, pero si se pasa se corta en frase entera, sin «…»
CHRONICLE_WORDS = 20
GOAL_WORDS = 18
THEME_WORDS = 14
CHARACTER_WORDS = 12
NOT_CHARACTERS = {"tu", "tú", "yo", "jugador", "protagonista", "narrador"}
# oficios y palabras genéricas: «el guardia» no es un nombre propio y no merece ficha
GENERIC = {"guardia", "guardias", "soldado", "soldados", "hombre", "mujer", "niño", "niña", "anciano", "anciana",
           "posadero", "posadera", "tabernero", "tabernera", "mercader", "comerciante", "vendedor", "vendedora",
           "sacerdote", "sacerdotisa", "capitán", "capitana", "jefe", "jefa", "desconocido", "desconocida",
           "extraño", "extraña", "figura", "criatura", "voz", "sombra", "guardián", "guardiana", "funcionario",
           "funcionaria", "médico", "médica", "ladrón", "ladrona", "mendigo", "mendiga", "cliente", "camarero",
           "camarera", "oficial", "sargento", "cochero", "criado", "criada", "chico", "chica", "monstruo", "bestia",
           "multitud", "gente", "alguien", "nadie"}

# Ollama obliga al modelo a responder con esta forma exacta (parámetro "format")
SCHEMA = {
    "type": "object",
    "properties": {
        "presentes": {"type": "array", "items": {
            "type": "object",
            # los pronombres, al final: delante, algún modelo los repetía al principio de «quien»
            "properties": {"nombre": {"type": "string"}, "quien": {"type": "string"}, "aspecto": {"type": "string"},
                           "quiere": {"type": "string"},
                           "pronombres": {"type": "string", "enum": ["ella", "él", "elle"]}},
            "required": ["nombre", "quien", "aspecto", "quiere", "pronombres"],
        }},  # schema() le añade «hacia_ti» con los sentimientos de la historia
        "pensamiento": {"type": "object", "properties": {
            "tono": {"type": "string", "enum": ["+", "-", "="]}, "texto": {"type": "string"},
        }, "required": ["tono", "texto"]},
        "cronica": {"type": "string"},
        "lugar": {"type": "string"},
        "paso_cumplido": {"type": "boolean"},
        "avanza": {"type": "boolean"},  # da un paso hacia el objetivo: sin él, la misión cuenta como atascada
        "logra_pendiente": {"type": "array", "items": {"type": "integer"}},  # misiones que quedaron pendientes
        "objetivo": {"type": "string"},
        "consecuencia": {"type": "string"},
        "tema": {"type": "string"},
        "hilos_nuevos": {"type": "array", "items": {"type": "string"}},
        "hilos_cerrados": {"type": "array", "items": {"type": "integer"}},
        "decision": {"type": "string"},
        "caracter": {"type": "string"},
        "pista_secreto": {"type": "boolean"},
        "contado": {"type": "boolean"},
        "pasado": {"type": "boolean"},  # afronta su pasado, que acaba de volver (world.DEFINERS, «Lo que te pesa»)
        "tambien": {"type": "array", "items": {"type": "integer"}},  # opcional: más cosas contadas (also_tell)
        "lazos": {"type": "array", "items": {"type": "object", "properties": {
            "de": {"type": "string"}, "a": {"type": "string"}, "lazo": {"type": "string"}},
            "required": ["de", "a", "lazo"]}},
        "consigues": {"type": "array", "items": {"type": "string"}},
        "pierdes": {"type": "array", "items": {"type": "string"}},
        "en_manos": {"type": "array", "items": {"type": "object", "properties": {
            "objeto": {"type": "string"}, "lo_tiene": {"type": "string"}}, "required": ["objeto", "lo_tiene"]}},
        relics.FIELD[0]: relics.FIELD[1],
        "se_van": {"type": "array", "items": {"type": "object", "properties": {
            "nombre": {"type": "string"}, "a_donde": {"type": "string"}}, "required": ["nombre", "a_donde"]}},
        "mueren": {"type": "array", "items": {"type": "string"}},
        "pistas": {"type": "array", "items": {"type": "string"}},
        "objetos": {"type": "array", "items": {"type": "string"}},
        "plazo": {"type": "string"},
        "momento": {"type": "string"},
        "nombrados": {"type": "array", "items": {"type": "object", "properties": {
            "nombre": {"type": "string"}, "dicho": {"type": "string"}}, "required": ["nombre", "dicho"]}},
    },
    "required": ["presentes", "pensamiento", "cronica", "lugar", "paso_cumplido", "avanza", "logra_pendiente", "objetivo", "consecuencia", "tema",
                 "hilos_nuevos", "hilos_cerrados", "decision", "caracter", "pista_secreto", "contado", "pasado",
                 "lazos", "consigues", "especial", "pierdes", "en_manos", "se_van", "mueren", "pistas", "objetos", "plazo", "momento", "nombrados"],
}

PROMPT = """\
Analizas un turno de una historia interactiva. El jugador es «tú»{player} y nunca cuenta como personaje.

Devuelve solo JSON:
- presentes: cada personaje con nombre propio que aparece en el turno (sin el jugador), con \
quien (quién es, menos de 12 palabras), aspecto (edad aproximada, género, complexión, pelo, ropa completa: lo que la narración diga o deje claro, sin poner lo que no dice; si no dice nada, \
""), quiere (qué desea, si se intuye; si no, ""), pronombres (solo «ella», «él» o «elle», según cómo le nombra \
la narración){known} y hacia_ti: para cada \
sentimiento hacia el jugador ({feelings}), «+» si lo ocurrido en este turno lo aumenta, «-» si lo reduce, \
«=» si no cambia. Juzga con los ojos de cada personaje: por cómo le ha tratado el jugador y por lo que ha pasado, \
aunque lo disimule, y según su brújula si la tiene (el mismo acto puede agradar a uno y ofender a otro).{compasses} Cualquier personaje puede sentirse atraído por el jugador, no solo el interés romántico: atracción + con coqueteo, cercanía, admiración o deseo. Obsesión + cuando no puede apartar su atención del jugador: celos, necesidad de verle, de saber dónde está, de controlarle o de tenerle cerca.
- pensamiento: {thought_rule}
- cronica: solo lo que de verdad ha pasado en la narración (lo pedido o intentado no es lo hecho). Si ha pasado algo importante para la historia (un hallazgo, una decisión, un giro, alguien que llega o \
se va) o que cambia la relación entre el jugador y algún personaje (una promesa, un regalo, una mentira, una pelea, \
un secreto...), cuéntalo en una frase en segunda persona de menos de 15 palabras, nombrando a quien toque. Si no, "".
- lugar: dónde termina la escena, en pocas palabras.{places}
- paso_cumplido: {step}
- avanza: {advance}
- logra_pendiente: {pending}
- objetivo: lo que el jugador intenta conseguir ahora mismo, según lo que él sabe (nada que no haya descubierto), \
en menos de 15 palabras y empezando por un verbo en infinitivo; un resultado que se pueda comprobar (llegar a…, \
hacerte con…, averiguar quién…), no un proceso (convencer, investigar, pedir). Si sigue siendo el mismo, cópialo: «{goal}».
- consecuencia: {consequence}
- tema: de qué va la escena ahora mismo, en menos de 12 palabras: la conversación, la pregunta o el problema que \
tiene el jugador entre manos al acabar el turno («Nela explica por qué huyó del puerto»).
Hilos abiertos:
{threads}
- hilos_nuevos: lo que este turno deja pendiente para más adelante y conviene no olvidar: una promesa, una pregunta \
sin respuesta, una pista, una deuda, un objeto que importa. Una frase corta cada uno, nombrando a quien toque. Como \
mucho dos; casi siempre ninguno ([]). No repitas los que ya están abiertos.
- hilos_cerrados: los números de los hilos abiertos que este turno ha resuelto o cumplido del todo. Si ninguno, [].
- caracter: {character}
- decision: si en este turno el jugador ha tomado una decisión con coste o con peso (perdonar o castigar a alguien, \
traicionar, prometer, mentir, elegir un bando, sacrificar algo, salvar a uno y no a otro), cuéntala en una frase en \
segunda persona de menos de 15 palabras, nombrando a quien toque. Lo normal (hablar, mirar, ir a un sitio) no es \
una decisión: "".
- pista_secreto: {secret}
- contado: {to_tell}{also}
- pasado: {past}
- lazos: si el turno deja ver cómo se lleva un personaje con OTRO personaje (no con el jugador): de (quién), a (con \
quién) y lazo (menos de 8 palabras: «le debe dinero», «la protege», «no se soportan»). Como mucho dos; casi siempre [].
- consigues: objetos que el jugador consigue y se queda en este turno (le dan, compra, roba, encuentra y coge), \
en menos de 6 palabras cada uno («la llave de hierro»). Solo si pasa a ser suyo y se lo puede llevar: que se lo \
enseñen, le pidan ayuda con ello, lo vea o lo arregle NO es conseguirlo (partida de Mei: «ayúdame con este regulador» \
no le daba el regulador). Solo los que pueden importar; casi siempre [].
- {special}
- pierdes: de lo que lleva ({carried}), lo que en este turno entrega, gasta, rompe, pierde o le quitan, con el \
mismo nombre. Casi siempre [].
- en_manos: objetos que importan en la historia (se piden, se buscan, se entregan) y en este turno cambian de manos o \
de sitio: objeto (mismo nombre que antes) y lo_tiene: «tú», el nombre de quien lo tiene o dónde se queda («en el \
suelo del pasillo»). Ahora: {hands}. Casi siempre [].
- se_van: personajes con nombre que se marchan de la escena en este turno, y a_donde (pocas palabras, o "" si no \
se sabe). Casi siempre [].
- mueren: nombres de los personajes que mueren en este turno, sin duda. Casi siempre [].
- pistas: hechos concretos nuevos que el jugador descubre y le sirven para lo que busca (algo que ve, o un dato \
dicho claro: quién, qué, dónde), una frase cada uno con quién lo dijo o dónde estaba; nunca opiniones, sospechas ni \
consejos. Como mucho dos; casi siempre [].
- objetos: objetos que importan en la escena y se describen por primera vez, con su material o rasgo, en menos de \
8 palabras («el esquema dibujado con carbón»). Como mucho dos; casi siempre [].
- nombrados: personas con nombre propio que se nombran pero NO están en la escena (ni el jugador), con dicho: lo \
que la narración cuenta de ellas, en menos de 12 palabras. Casi siempre [].
- plazo: {deadline}
- momento: el día y la hora en que acaba la escena, en pocas palabras («martes, al anochecer»), según la narración; \
si no lo dice, «{moment}».
{language}
"""

# la instrucción del pensamiento la escribe thoughts.rule (quién, voz, largo, sobre qué, si puede callar)
# sin ejemplo a propósito: los modelos pequeños lo copiaban palabra por palabra
THOUGHT_REMINDER = ("Pensamiento: escribe lo que piensa {name} de lo que acaba de pasar, "
                    "hablando {name} en primera persona y refiriéndose al jugador como {player_ref}.")
NO_THOUGHT = 'tono "=" y texto "".'



def schema(feelings: list[str]) -> dict:
    """SCHEMA con «hacia_ti»: un «+», «-» o «=» por cada sentimiento de esta historia."""
    item = SCHEMA["properties"]["presentes"]["items"]
    towards = {"type": "object", "properties": {f: {"type": "string", "enum": ["+", "-", "="]} for f in feelings},
               "required": list(feelings)}
    new_item = item | {"properties": item["properties"] | {"hacia_ti": towards},
                       "required": item["required"] + ["hacia_ti"]}
    presentes = SCHEMA["properties"]["presentes"] | {"items": new_item}
    return SCHEMA | {"properties": SCHEMA["properties"] | {"presentes": presentes}}


@dataclass
class Analysis:
    present: list[dict]                  # {"nombre", "quien", "quiere"}
    thought: tuple[str, str] | None      # (tono, texto)
    chronicle: str
    place: str = ""
    step_done: bool = False
    goal: str = ""                       # lo que el jugador intenta conseguir ahora
    consequence: str = ""                # el nombre de la consecuencia que ha sufrido el jugador («costilla rota»)
    theme: str = ""                      # de qué va la escena ahora: el narrador sigue con ello y no salta de tema
    new_threads: list[str] = field(default_factory=list)       # hilos que se abren (ver threads.py)
    closed_threads: list[int] = field(default_factory=list)    # números de los hilos abiertos que se cierran
    decision: str = ""                   # una decisión con coste del jugador (ver decisions.py)
    character: str = ""                  # cómo cambia la forma de ser del jugador (ver persona.py); casi siempre ""
    clue: bool = False                   # el turno deja ver una pista del secreto del mundo (ver offscreen.py)
    links: list[tuple[str, str, str]] = field(default_factory=list)  # (de, a, lazo) entre personajes (ver arcs.py)
    gained: list[str] = field(default_factory=list)      # objetos que consigue el jugador (ver facts.py)
    lost: list[str] = field(default_factory=list)        # objetos que pierde, gasta o entrega
    left: list[tuple[str, str]] = field(default_factory=list)  # (nombre, adónde) de quien se va de la escena
    dead: list[str] = field(default_factory=list)        # quien muere en este turno
    clues: list[str] = field(default_factory=list)       # datos que descubre el jugador: ya no cambian (state "halladas")
    objects: list[str] = field(default_factory=list)     # objetos de la escena con cómo son (state "objetos")
    deadline: str = ""                   # un plazo nuevo para lo que busca el jugador (state "plazo")
    moment: str = ""                     # día y hora al acabar la escena (state "momento")
    mentioned: list[tuple[str, str]] = field(default_factory=list)  # (nombre, lo dicho) de quien solo se nombra
    special: tuple[str, str] | None = None  # (objeto, palo) si consigues un objeto clave (ver relics.py)
    moved: list[tuple[str, str]] = field(default_factory=list)  # (objeto, quién lo tiene ahora) (facts.update)
    told: bool = False                   # ha salido en el relato lo que el paso tenía que contar (TurnPrompt._to_tell)
    also_told: list[int] = field(default_factory=list)  # cuáles de `also_tell` también han salido (desde 1)
    faced: bool = False                  # afronta su pasado, que acaba de volver (Influencia: ChatController)
    advanced: bool = False               # se acerca al objetivo de la misión (si no, cuenta como atascada)
    pending_done: list[int] = field(default_factory=list)  # misiones pendientes conseguidas ahora (desde 1)


def _clean_name(value) -> str:
    name = " ".join(str(value).split()).strip(" .,:;«»\"'")[:60]
    words = [w for w in name.lower().split() if w not in ("el", "la", "los", "las", "un", "una")]
    if not words or " ".join(words) in NOT_CHARACTERS or all(w in GENERIC for w in words):
        return ""
    return name


def _cut(text, words: int) -> str:
    parts = str(text).split()
    return " ".join(parts[:words]).strip(" «»\"") + ("…" if len(parts) > words else "")


def _whole_cut(text, words: int) -> str:
    """Como _cut, pero sin frases colgando ni «…» (el objetivo se ve en el panel: partida de Sirea)."""
    from fabula.models.world import _text
    return _text(str(text).strip(" «»\""), words)


def parse(data: dict, thinker: str | None, also: int = 0, pending: int = 0) -> Analysis:
    """Convierte la respuesta en datos fiables: el modelo puede devolver campos vacíos, raros o de más."""
    present = []
    for item in (data.get("presentes") or [])[:10]:
        if isinstance(item, dict) and (name := _clean_name(item.get("nombre", ""))):
            towards = item.get("hacia_ti") if isinstance(item.get("hacia_ti"), dict) else {}
            pronouns = item.get("pronombres") if item.get("pronombres") in ("ella", "él", "elle") else ""
            present.append({"nombre": name, "pronombres": pronouns, "quien": _cut(item.get("quien", ""), 20),
                            "aspecto": _cut(item.get("aspecto", ""), 25),
                            "quiere": _cut(item.get("quiere", ""), 20),
                            "hacia_ti": {k.lower(): v for k, v in towards.items() if v in ("+", "-")}})
    thought = None
    raw = data.get("pensamiento") or {}
    if thinker and isinstance(raw, dict) and (text := _whole_cut(raw.get("texto", ""), THOUGHT_WORDS)):
        thought = (raw.get("tono") if raw.get("tono") in ("+", "-", "=") else "=", text)
    place = " ".join(str(data.get("lugar") or "").split())[:60].strip(" .")
    analysis = Analysis(present, thought, _cut(data.get("cronica") or "", CHRONICLE_WORDS), place,
                    data.get("paso_cumplido") is True, _whole_cut(data.get("objetivo") or "", GOAL_WORDS).rstrip("."),
                    _cut(data.get("consecuencia") or "", 6).rstrip("."),
                    _cut(data.get("tema") or "", THEME_WORDS).rstrip("."),
                    [str(t) for t in (data.get("hilos_nuevos") or []) if isinstance(t, str) and t.strip()][:5]
                    if isinstance(data.get("hilos_nuevos"), list) else [],
                    [n for n in (data.get("hilos_cerrados") or []) if isinstance(n, int) and not isinstance(n, bool)]
                    if isinstance(data.get("hilos_cerrados"), list) else [],
                    _cut(data.get("decision") or "", CHRONICLE_WORDS) if isinstance(data.get("decision"), str) else "",
                    _cut(data.get("caracter") or "", CHARACTER_WORDS).rstrip("."),
                    data.get("pista_secreto") is True,
                    [(_clean_name(l.get("de", "")), _clean_name(l.get("a", "")), _cut(l.get("lazo", ""), 10))
                     for l in (data.get("lazos") or [])[:3] if isinstance(l, dict)]
                    if isinstance(data.get("lazos"), list) else [],
                    _strings(data.get("consigues"), 6), _strings(data.get("pierdes"), 6),
                    [(_clean_name(l.get("nombre", "")), _cut(l.get("a_donde", ""), 8).rstrip("."))
                     for l in (data.get("se_van") or [])[:4] if isinstance(l, dict)]
                    if isinstance(data.get("se_van"), list) else [],
                    [n for n in (_clean_name(x) for x in (data.get("mueren") or [])[:3] if isinstance(x, str)) if n]
                    if isinstance(data.get("mueren"), list) else [],
                    _strings(data.get("pistas"), CHRONICLE_WORDS, 2),
                    _strings(data.get("objetos"), 10, 2),
                    _cut(data.get("plazo") or "", 12).rstrip(".") if isinstance(data.get("plazo"), str) else "",
                    _cut(data.get("momento") or "", 8).rstrip(".") if isinstance(data.get("momento"), str) else "",
                    [(n, _cut(m.get("dicho", ""), 14).rstrip(".")) for m in (data.get("nombrados") or [])[:4]
                     if isinstance(m, dict) and (n := _clean_name(m.get("nombre", "")))]
                    if isinstance(data.get("nombrados"), list) else [], relics.parse(data.get("especial")),
                    [(o, h) for m in (data.get("en_manos") or [])[:4] if isinstance(m, dict)
                     and (o := _cut(m.get("objeto", ""), 8).rstrip(".")) and (h := _cut(m.get("lo_tiene", ""), 8).rstrip("."))]
                    if isinstance(data.get("en_manos"), list) else [], data.get("contado") is True,
                    sorted({n for n in (data.get("tambien") or []) if isinstance(n, int) and 1 <= n <= also})
                    if isinstance(data.get("tambien"), list) else [], data.get("pasado") is True)
    analysis.advanced = data.get("avanza") is True
    analysis.pending_done = (sorted({n for n in data.get("logra_pendiente") or [] if isinstance(n, int)
                                     and not isinstance(n, bool) and 1 <= n <= pending})
                             if isinstance(data.get("logra_pendiente"), list) else [])
    return analysis


def _strings(value, words: int, most: int = 3) -> list[str]:
    """Una lista de frases cortas, sin vacíos (el modelo puede devolver otra cosa)."""
    if not isinstance(value, list):
        return []
    return [t for t in (_cut(x, words).rstrip(".") for x in value[:most] if isinstance(x, str)) if t]


def analyze(client, player_text: str, narration: str, thinker: str | None,
            player_name: str = "", pronouns: str = "", places: list[str] = (), step: str = "",
            feelings: list[str] = (), goal: str = "", consequence: str = "", threads: str = "",
            personality: str = "", secret: str = "", carried: str = "",
            compasses: list[tuple[str, str]] = (), known: list[str] = (), deadline: str = "",
            moment: str = "", hands: str = "", last_thought: str = "", to_tell: str = "",
            also_tell: list[str] = (), thought: "ThoughtAsk | None" = None,
            story_items: list[str] = (), past: str = "", pending: list[str] = ()) -> Analysis:
    """Lanza OSError si Ollama no responde y ValueError si la respuesta no es JSON."""
    pronoun = {"él": "«él»", "ella": "«ella»", "elle": "«elle»"}.get(pronouns, "«él» o «ella»")
    player_ref = f"{player_name} o {pronoun}" if player_name else pronoun
    if thinker and thought is None:  # en la partida de Ilya, Iria pensaba lo mismo cada turno («no se arredra…»)
        thought = ThoughtAsk(thinker, last=[last_thought] if last_thought else [])
    rule = thought_rule(thought, player_ref) if thinker else NO_THOUGHT
    known_places = f" Si es uno de estos, escribe su nombre exacto: {', '.join(places)}." if places else ""
    step_rule = (f"true solo si, en lo narrado, el protagonista ya lo ha conseguido (o ha pasado) del todo: «{step}». "
                 "Intentarlo, planearlo, ir de camino o estar a punto no cuenta; conseguirlo por otro camino, sí: da "
                 "igual cómo, dónde o con ayuda de quién. Si dependía de que alguien aceptara y ya ha aceptado (aunque "
                 "ponga una condición menor), cuenta. "
                 "También true si ya no tiene sentido por lo ocurrido (ya está hecho, ya no hace falta o ya no se "
                 "puede). Si no, false."
                 if step else "false.")
    # misiones sin límite de tiempo (Miguel, 10 dic, partida de Dario): lo que se atasca es lo que no avanza, y lo
    # que se quedó pendiente se puede conseguir después (el agua de Berta, en la misión siguiente)
    advance = (f"true si en este turno el protagonista da un paso real hacia «{step}»: consigue algo que le sirve, "
               "averigua algo útil, llega adonde hace falta, cierra un trato o logra que alguien le ayude. Charlar "
               "sin más, dudar, esperar o dar vueltas no cuenta. Si no, false." if step else "false.")
    pending_rule = ("estas misiones se quedaron pendientes: " + "; ".join(f"{k}) «{w}»" for k, w in enumerate(pending, 1))
                    + ". Los números de las que el protagonista consigue del todo en este turno (da igual cómo). "
                    "Casi siempre []." if pending else "[].")
    feelings = list(feelings) or list(BASE_FEELINGS)
    system = PROMPT.format(thought_rule=rule, player=f", {player_name}," if player_name else "", places=known_places,
                           step=step_rule, advance=advance, pending=pending_rule, language=LANGUAGE, feelings=", ".join(feelings),
                           deadline=(f"ya hay uno en marcha («{deadline}»): \"\" salvo que cambie." if deadline else
                                     "si en este turno queda fijado un plazo para lo que busca el jugador (una hora, "
                                     "un día, antes de que pase algo), dilo en menos de 10 palabras; si no, \"\"."),
                           moment=moment or "sin datos", special=relics.rule(story_items),
                           goal=goal or "ninguno todavía", threads=threads or "(ninguno)",
                           carried=carried or "nada que conste", hands=hands or "nada que conste",
                           # quien, aspecto y quiere de quien ya tiene ficha no se usan: que no gaste en escribirlos
                           known=(f'. Ya tienen ficha ({", ".join(known)}): para ellos, quien, aspecto y quiere ""')
                           if known else "",
                           compasses=(" Brújulas: " + "; ".join(f"{n}: {c}" for n, c in compasses) + ".")
                           if compasses else "",
                           character=(f"su personalidad de partida es «{personality}». Si en este turno el jugador "
                                      "actúa claramente en contra de ella o muestra un rasgo nuevo, dilo en menos de 10 "
                                      "palabras («se vuelve desconfiado tras la traición»); si encaja o no se nota, "
                                      '"". Casi siempre "".') if personality else
                           ('si en este turno el jugador muestra con claridad un rasgo de su forma de ser (valiente, '
                            'cruel, generoso…), dilo en menos de 10 palabras; si no, "". Casi siempre "".'),
                           secret=(f"true si en este turno se ha dejado ver algo que apunta a este secreto, aunque sea "
                                   f"poco y sin desvelarlo: «{secret}». Si no, false." if secret else "false."),
                           to_tell=(f"true si en este turno ha ocurrido o ha salido en la narración, de forma clara y no "
                                    f"solo como algo que se dice de pasada: «{to_tell}». Si no, false."
                                    if to_tell else "false."),
                           past=(f"acaba de volver algo de su pasado («{past}»). true solo si en este turno el "
                                 "jugador lo afronta: le planta cara, lo enfrenta, lo asume o intenta arreglarlo. Si "
                                 "lo esquiva, huye, lo ignora o no ha salido, false." if past else "false."),
                           also=(("\n- tambien: los números de estos que también han ocurrido o salido así en este "
                                  "turno: " + "; ".join(f"{k}) «{w}»" for k, w in enumerate(also_tell, 1))
                                  + ". Si ninguno, [].") if also_tell else ""),
                           consequence=(f"el jugador acaba de sufrir una consecuencia {consequence}: nómbrala como "
                                        "se ve en la narración, en 2 a 5 palabras («un tobillo torcido», «el gremio "
                                        "desconfía de ti», «te has avergonzado», «has herido a alguien»). Nunca vacío: "
                                        "si no se ve clara, dedúcela del fallo." if consequence else '""'))
    user = f"Acción del jugador:\n{player_text}\n\nNarración:\n{narration}"
    if thinker:  # repetido al final: los modelos pequeños atienden más a lo último que leen
        user += "\n\n" + THOUGHT_REMINDER.format(name=thinker, player_ref=player_ref)
    data = client.chat_json([Message("system", system), Message("user", user)], schema(feelings), max_tokens=1050)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    return parse(data, thinker, len(also_tell), len(pending))


# --- resumen de turnos antiguos ---

SUMMARY_SCHEMA = {"type": "object", "properties": {"resumen": {"type": "string"}}, "required": ["resumen"]}
SUMMARY_PROMPT = """\
Resume estos turnos de una historia interactiva en 2 o 3 frases, en segunda persona («tú»{player}).
Conserva solo lo que importa para seguir la historia: qué hiciste y decidiste, nombres de personajes y lugares, \
promesas, secretos y cómo cambiaron tus relaciones. Sin adornos ni opiniones. Devuelve solo JSON.
{language}
"""
SUMMARY_WORDS = 70


def summarize(client, turns: list[Message], player_name: str = "") -> str:
    """Resume unos turnos en 2-3 frases. Lanza OSError si Ollama falla y ValueError si no responde JSON."""
    text = "\n\n".join(("Jugador: " if m.role == "user" else "Narrador: ") + m.content for m in turns)
    system = SUMMARY_PROMPT.format(player=f", {player_name}" if player_name else "", language=LANGUAGE)
    data = client.chat_json([Message("system", system), Message("user", text)], SUMMARY_SCHEMA, max_tokens=250)
    summary = _cut((data or {}).get("resumen", "") if isinstance(data, dict) else "", SUMMARY_WORDS)
    if not summary:
        raise ValueError("resumen vacío")
    return summary
