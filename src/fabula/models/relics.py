"""Objetos clave (Miguel, 9 dic: «solo objetos clave y Recursos»): lo único que llevas que pesa en el juego. Lo demás
que consigues solo se apunta en «Lo que llevas» (facts.py) para que el relato no se contradiga, sin aviso ni efecto.

Un objeto clave es algo único que importa en la historia (lo que busca la misión, lo que varios quieren, la llave de
algo importante, el objeto que la tirada ha puesto en juego) o que de verdad ayuda (un arma con historia, un libro de
saberes, una prenda que impone).
1. El analista, al ver que lo consigues, dice que es clave y a qué aptitud ayuda, si a alguna (campo "especial").
2. Se guarda en state "especiales" [{"objeto", "palo"}], como mucho MAX; también queda en «Lo que llevas».
3. El narrador sabe cuáles son: la historia puede pedirlos, quererlos o abrir caminos con ellos.
4. Con mecánicas, el árbitro dice si la acción usa uno (campo "objeto"); si ayuda a esa aptitud, una carta más.
5. Si lo pierdes, lo entregas o lo rompes (o lo quitas de «Lo que llevas» en el Diario), deja de contar."""

from fabula.models import facts
from fabula.models.world import APTITUDES

MAX = 3  # objetos clave a la vez: los nuevos no entran si ya hay tantos
SUIT_OF = {name.lower(): suit for suit, name in APTITUDES.items()}  # «vigor» → «Bastos»

FIELD = ("especial", {"type": "object", "properties": {
    "objeto": {"type": "string"}, "aptitud": {"type": "string", "enum": [*SUIT_OF, ""]}},
    "required": ["objeto", "aptitud"]})
ARBITER_RULE = ("objeto: si para lo que intenta usa uno de estos objetos suyos ({items}), su nombre tal cual; "
                "si no, \"\".")


def rule(story_items: list[str] = ()) -> str:
    """La regla del analista; `story_items`: los objetos que la historia ha puesto en juego (elementos de la tirada)."""
    named = [i for i in story_items if i]
    story = (f" También lo es cualquiera de estos, que la historia ha puesto en juego: {'; '.join(named)}."
             if named else "")
    return ("especial: si en este turno el jugador consigue y se queda un OBJETO CLAVE, objeto con el mismo nombre "
            "que en consigues. Clave es algo único que importa en la historia (lo que busca, algo que varios "
            "quieren, la llave de algo importante) o que de verdad le ayudaría (un arma con historia, un libro de "
            f"saberes, una prenda que impone); nunca algo corriente ni de usar y tirar.{story} aptitud a la que "
            "ayuda: vigor (fuerza, pelea, agilidad), ingenio (resolver, engañar, pensar), empatía (convencer, "
            "impresionar, entender a la gente), saber (conocimientos, oficio) o \"\" si a ninguna. Solo uno que "
            "también esté en consigues. Casi siempre objeto \"\".")


def parse(value) -> tuple[str, str] | None:
    """(objeto, palo) de la respuesta del analista (palo "" si no ayuda a ninguna aptitud), o None."""
    if not isinstance(value, dict):
        return None
    item = " ".join(str(value.get("objeto") or "").split()[:8]).strip(" .«»\"")
    suit = SUIT_OF.get(str(value.get("aptitud") or "").lower().replace("í", "i").replace("empatia", "empatía"), "")
    return (item, suit) if item else None


def update(specials: list[dict], found: tuple[str, str] | None, carried: list[str],
           cards: bool = True) -> tuple[list[dict], list[str]]:
    """Quita los que ya no llevas y añade el nuevo (si cabe). `cards`: hay mecánicas (el aviso dice la carta de más).
    Devuelve (objetos clave, avisos del chat)."""
    kept, notes = [], []
    for s in specials or []:
        if any(facts.same_item(s["objeto"], c) for c in carried):
            kept.append(s)
        else:
            notes.append(f"Ya no tienes tu objeto clave: *{s['objeto']}*")
    if found and len(kept) < MAX and not any(facts.same_item(found[0], s["objeto"]) for s in kept):
        kept.append({"objeto": found[0], "palo": found[1]})
        # dicho claro: lo has conseguido y para qué sirve (Miguel, 9 dic: «Objeto especial · …» no se entendía)
        bonus = (f" Si lo usas en una prueba de {APTITUDES[found[1]]}, sacas una carta más."
                 if cards and found[1] in APTITUDES else "")
        notes.append(f"**Has conseguido un objeto clave: {found[0]}.**{bonus}")
    return kept, notes


def used(specials: list[dict], said: str, suit: str) -> str:
    """El objeto clave que el árbitro dice que se usa, si ayuda a la aptitud de la prueba; si no, ""."""
    return next((s["objeto"] for s in specials or [] if said and facts.same_item(s["objeto"], said)
                 and s["palo"] and s["palo"] == suit), "")


def narrator_line(specials: list[dict]) -> str:
    """Para el narrador: los objetos clave, para que la historia pueda pedirlos (vacío si no hay)."""
    items = [s["objeto"] for s in specials or []]
    return (f"Objetos clave del protagonista: {'; '.join(items)}. Importan en la historia: alguien puede quererlos, "
            "pueden hacer falta para avanzar o abrir un camino." if items else "")
