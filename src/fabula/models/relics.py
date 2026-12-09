"""Objetos especiales (Miguel): algo único que consigues en la historia (una pistola, un libro, una prenda) y te da
una carta más en las pruebas de la aptitud que encaja con él, cuando el árbitro ve que lo usas.

1. El analista, al ver que consigues un objeto, dice si es único y notable y a qué aptitud ayuda (campo "especial").
2. Se guarda en state "especiales" [{"objeto", "palo"}], como mucho MAX; también queda en «Lo que llevas».
3. El árbitro recibe la lista y dice si la acción usa uno (campo "objeto"); entonces la mano lleva una carta más.
4. Si lo pierdes, lo entregas o lo rompes (o lo quitas de «Lo que llevas» en el Diario), deja de contar.
Solo con mecánicas de juego."""

from fabula.models import facts
from fabula.models.world import APTITUDES

MAX = 3  # objetos especiales a la vez: los nuevos no entran si ya hay tantos
SUIT_OF = {name.lower(): suit for suit, name in APTITUDES.items()}  # «vigor» → «Bastos»

FIELD = ("especial", {"type": "object", "properties": {
    "objeto": {"type": "string"}, "aptitud": {"type": "string", "enum": [*SUIT_OF, ""]}},
    "required": ["objeto", "aptitud"]})
RULE = ("especial: si en este turno el jugador consigue y se queda un objeto ÚNICO y notable (no algo corriente ni "
        "de usar y tirar) que de verdad le ayudaría (un arma con historia, un libro de saberes, una prenda que "
        "impone), objeto con el mismo nombre que en consigues y aptitud a la que ayuda: vigor (fuerza, pelea, "
        "agilidad), ingenio (resolver, engañar, pensar), empatía (convencer, impresionar, entender a la gente) o "
        "saber (conocimientos, oficio). Solo uno que también esté en consigues. Casi siempre objeto \"\".")
ARBITER_RULE = ("objeto: si para lo que intenta usa uno de estos objetos suyos ({items}), su nombre tal cual; "
                "si no, \"\".")


def parse(value) -> tuple[str, str] | None:
    """(objeto, palo) de la respuesta del analista, o None."""
    if not isinstance(value, dict):
        return None
    item = " ".join(str(value.get("objeto") or "").split()[:8]).strip(" .«»\"")
    suit = SUIT_OF.get(str(value.get("aptitud") or "").lower().replace("í", "i").replace("empatia", "empatía"))
    return (item, suit) if item and suit else None


def update(specials: list[dict], found: tuple[str, str] | None, carried: list[str]) -> tuple[list[dict], list[str]]:
    """Quita los que ya no llevas y añade el nuevo (si cabe). Devuelve (especiales, avisos del chat)."""
    kept, notes = [], []
    for s in specials or []:
        if any(facts.same_item(s["objeto"], c) for c in carried):
            kept.append(s)
        else:
            notes.append(f"Ya no tienes tu objeto especial: *{s['objeto']}*")
    if found and len(kept) < MAX and not any(facts.same_item(found[0], s["objeto"]) for s in kept):
        kept.append({"objeto": found[0], "palo": found[1]})
        # dicho claro: lo has conseguido y para qué sirve (Miguel, 9 dic: «Objeto especial · …» no se entendía)
        notes.append(f"**Has conseguido un objeto especial: {found[0]}.** Si lo usas en una prueba de "
                     f"{APTITUDES[found[1]]}, sacas una carta más.")
    return kept, notes


def used(specials: list[dict], said: str, suit: str) -> str:
    """El objeto especial que el árbitro dice que se usa, si ayuda a la aptitud de la prueba; si no, ""."""
    return next((s["objeto"] for s in specials or [] if said and facts.same_item(s["objeto"], said)
                 and s["palo"] == suit), "")
