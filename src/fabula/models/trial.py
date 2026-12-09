"""Las pruebas: arriesgarse con cartas (PLAN.md, apartado 4). Python reparte y resuelve; la IA solo arbitra y narra.

1. El árbitro (una llamada corta) lee lo que intentas y decide si hay riesgo, con qué aptitud y cómo de difícil es.
2. Robas tantas cartas de Números como tus puntos en esa aptitud, más dos. El mundo roba 1, 2 o 3 y juega la mejor.
   Simulado: en una prueba media aciertas el 51 % de las veces con 0 puntos y el 72 % con 3 (como 2d6 + atributo);
   el éxito total sube del 35 % con 0 puntos al 64 % con 3 y al 74 % con 5 (así cada punto ganado se nota).
3. Eliges qué carta juegas. El palo de la aptitud es el triunfo:
   - la tuya es de triunfo y la del mundo no, o las dos lo son y la tuya es más alta → éxito total (Miguel, 7 dic:
     antes, si el mundo sacaba triunfo nunca había éxito total);
   - empate de triunfo, o ninguna de triunfo y la tuya es igual o más alta (el As vale 11) → éxito con complicación;
   - si no → fallo, y algo cambia a peor.
"""
import random

from fabula.models import facts
from fabula.models import relics
from fabula.models.conversation import Message
from fabula.models.narrator_prompt import LANGUAGE
from fabula.models.tarot import VALUES, discard, draw
from fabula.models.world import APTITUDES

DIFFICULTY = {"fácil": 1, "media": 2, "difícil": 3}  # cartas que roba el mundo
HAND_BONUS = 2  # cartas que robas además de tus puntos en la aptitud
RANKS = {name: value for value, name in VALUES.items()} | {"As": 11}
SUIT_OF = {name.lower(): suit for suit, name in APTITUDES.items()}  # «vigor» → «Bastos»

ARBITER_SCHEMA = {"type": "object", "properties": {
    "riesgo": {"type": "boolean"},
    "aptitud": {"type": "string", "enum": list(SUIT_OF)},
    "dificultad": {"type": "string", "enum": list(DIFFICULTY)},
    "motivo": {"type": "string"}, "estorba": {"type": "boolean"}, "percepcion": {"type": "boolean"}},
    "required": ["riesgo", "aptitud", "dificultad", "motivo", "estorba", "percepcion"]}

ARBITER_PROMPT = """\
Eres el árbitro de un juego de rol narrativo. Lee lo que intenta el protagonista y decide:
- riesgo: true si el resultado es dudoso y algo de la escena está en juego: el objetivo, alguien que se resiste o \
se opone, el tiempo, un secreto, la confianza de alguien, la seguridad de alguien. Por ejemplo: pelear, huir, \
engañar, convencer o sonsacar a quien no quiere, colarse, forzar o arreglar algo difícil, curar una herida grave. \
Fallar no tiene por qué ser un daño: puede hacer girar la historia. Hablar, moverse o preguntar sin oposición y \
sin nada en juego: false. \
Percibir, buscar, examinar, rastrear o recordar: true si hay algo oculto, lejano, confuso o fácil de pasar por alto; \
false si lo que hay a la vista es evidente.
- aptitud: con cuál lo intenta, según CÓMO lo hace: ingenio (pensar, resolver, decidir rápido), vigor (fuerza, \
agilidad, pelear, habilidad manual), empatía (convencer, seducir, consolar, mentir, entender a alguien) o saber \
(conocimientos prácticos y oficio: medicina, mecánica, negociar, rastrear).
- dificultad: fácil, media o difícil, según las circunstancias.
- motivo: qué está en juego, en menos de 12 palabras.
- percepcion: true si lo que intenta es solo percibir, buscar, examinar, rastrear o recordar algo (ingenio para \
notar, saber para recordar o rastrear).
- estorba: true si alguna de estas consecuencias del protagonista le estorba en lo que intenta: {burdens}.
{player}{stakes}{climax}Devuelve solo JSON.
{language}
"""

RESULTS = {"total": "Éxito total", "complicacion": "Éxito con complicación", "fallo": "Fallo"}
# lo que recibe el narrador (una o dos líneas); el fallo nunca es «no pasa nada»
NARRATION = {
    "total": "Lo consigue limpiamente.",
    "precio": "Lo consigue, pero con un precio: algo que pierde, alguien que se entera, una herida leve o una deuda.",
    "retirarse": "No lo consigue, pero se retira a tiempo y sin daño.",
}  # el fallo depende de la trama: plots.PLOTS[…]["fallo"]
# percibir, buscar o recordar: el resultado decide cuánto descubre; fallar nunca trae daño ni peligro por sí solo
PERCEPTION = {
    "total": "Lo capta con claridad, y además algo útil que no esperaba: un detalle, una pista o una intención.",
    "complicacion": "Capta algo, pero a medias o con un pequeño precio: solo una parte, tarda, o alguien nota que "
                    "está atento.",
    "fallo": "No capta lo importante, o lo malinterpreta (un detalle que despista). Sin daño ni peligro por esto.",
}


def value(card: str) -> int:
    return RANKS[card.partition(" de ")[0]]


def suit(card: str) -> str:
    return card.partition(" de ")[2]


def best(cards: list[str], trump: str) -> str:
    """La que juega el mundo: la más alta de triunfo si tiene alguna; si no, la más alta."""
    return max(cards, key=lambda c: (suit(c) == trump, value(c)))


def resolve(mine: str, world: str, trump: str) -> str:
    """«total», «complicacion» o «fallo»."""
    mine_trump, world_trump = suit(mine) == trump, suit(world) == trump
    if mine_trump and (not world_trump or value(mine) > value(world)):
        return "total"
    if mine_trump == world_trump and value(mine) >= value(world):
        return "complicacion"
    return "fallo"


# «Lo que eres» en la prueba: tiene que apoyarse de verdad en ello, no basta con que tenga algo que ver
WHO_RULE = ("oficio: true si lo que intenta se apoya de verdad en quién es el protagonista («{who}»): lo hace "
            "gracias a su oficio, su saber, su fama, su vínculo o su rasgo. Si solo tiene algo que ver, false. "
            "Casi siempre false.")


def judge(client, text: str, scene: str = "", aptitudes: list[dict] = (), burdens: list[str] = (),
          climax: bool = False, facts_text: str = "", goal: str = "", challenge: str = "",
          specials: list[str] = (), who: str = "") -> dict:
    """El árbitro: {"riesgo", "aptitud", "palo", "dificultad", "motivo", "estorba"}.
    `burdens`: las consecuencias del protagonista; si una le estorba, robará una carta menos.
    `who`: su «Lo que eres» (world.DEFINERS); si la acción se apoya en ello, "oficio" y robará una carta más.
    Lanza OSError si Ollama falla y ValueError si no responde JSON."""
    notes = [f"{a['nombre']}: {a['descripcion']}" for a in aptitudes if a.get("descripcion")]
    player = f"Especialidades del protagonista: {'; '.join(notes)}.\n" if notes else ""
    user = (f"Escena:\n{scene}\n\n" if scene else "") + f"Lo que intenta el protagonista:\n{text}"
    stakes = f"Objetivo del protagonista ahora: {goal}.\n" if goal else ""
    system = ARBITER_PROMPT.format(
        stakes=stakes, player=player, language=LANGUAGE, burdens="; ".join(burdens) or "ninguna",
        climax="Es el clímax de la aventura: casi todo lo que intente para resolverlo tiene riesgo.\n" if climax else "")
    schema = ARBITER_SCHEMA
    if challenge:  # el reto de la misión está en escena: intentar superarlo es una prueba (y lo dice en "reto")
        schema = schema | {"properties": schema["properties"] | {"reto": {"type": "boolean"}},
                           "required": schema["required"] + ["reto"]}
        system = system.replace("Devuelve solo JSON.", f"- reto: true si intenta superar o rodear el obstáculo que se "
                                f"interpone en su objetivo ({challenge}); entonces riesgo también es true.\n"
                                "Devuelve solo JSON.")
    if specials:  # sus objetos especiales (relics.py): si la acción usa uno, la mano lleva una carta más
        schema = schema | {"properties": schema["properties"] | {"objeto": {"type": "string"}},
                           "required": schema["required"] + ["objeto"]}
        system = system.replace("Devuelve solo JSON.", "- " + relics.ARBITER_RULE.format(items="; ".join(specials))
                                + "\nDevuelve solo JSON.")
    if who:  # «Lo que eres» pesa en el juego (Miguel, 9 dic): si lo que intenta se apoya en ello, una carta más
        schema = schema | {"properties": schema["properties"] | {"oficio": {"type": "boolean"}},
                           "required": schema["required"] + ["oficio"]}
        system = system.replace("Devuelve solo JSON.", "- " + WHO_RULE.format(who=who) + "\nDevuelve solo JSON.")
    if facts_text:  # el juez de coherencia va en la misma llamada (facts.py): sin espera de más
        name, field = facts.CHECK_FIELD
        schema = schema | {"properties": schema["properties"] | {name: field}, "required": schema["required"] + [name]}
        system = system.replace("Devuelve solo JSON.", f"- {facts.CHECK_RULE}\nHechos:\n{facts_text}\nDevuelve solo JSON.")
    data = client.chat_json([Message("system", system), Message("user", user)], schema,
                            max_tokens=200 if facts_text else 150)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    aptitude = data.get("aptitud") if data.get("aptitud") in SUIT_OF else "ingenio"
    challenged = bool(challenge) and data.get("reto") is True
    return {"riesgo": data.get("riesgo") is True or challenged, "aptitud": APTITUDES[SUIT_OF[aptitude]], "palo": SUIT_OF[aptitude],
            "dificultad": data.get("dificultad") if data.get("dificultad") in DIFFICULTY else "media",
            "motivo": " ".join(str(data.get("motivo", "")).split()[:15]),
            "estorba": bool(burdens) and data.get("estorba") is True,
            "percepcion": data.get("percepcion") is True,
            **({"reto": data.get("reto") is True} if challenge else {}),
            **({"objeto": " ".join(str(data.get("objeto") or "").split()[:8])} if specials else {}),
            "oficio": bool(who) and data.get("oficio") is True,
            "no_cuadra": facts.clean_check(data.get(facts.CHECK_FIELD[0])) if facts_text else ""}


def deal(decks: dict, rng: random.Random, trump: str, points: int, difficulty: str) -> dict:
    """Reparte la prueba. Las cartas quedan en juego (fuera del mazo y del descarte) hasta que se juega (ver play)."""
    hand = [draw(decks, "numeros", rng, keep=True) for _ in range(max(1, points + HAND_BONUS))]
    world = [draw(decks, "numeros", rng, keep=True) for _ in range(DIFFICULTY[difficulty])]
    return {"palo": trump, "dificultad": difficulty, "mano": hand, "robadas_mundo": world, "mundo": best(world, trump)}


def play(decks: dict, trial: dict, card: str) -> str:
    """Juega `card` de la mano: devuelve el resultado y manda todas las cartas de la prueba al descarte."""
    result = resolve(card, trial["mundo"], trial["palo"])
    discard(decks, "numeros", trial["mano"] + trial["robadas_mundo"])
    return result


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.trial
    assert resolve("Dos de Copas", "Diez de Oros", "Copas") == "total"
    assert resolve("As de Oros", "Diez de Oros", "Copas") == "complicacion"  # ninguna de triunfo, el As vale 11
    assert resolve("Tres de Copas", "Tres de Copas", "Copas") == "complicacion"  # empate de triunfo: con complicación
    assert resolve("Cinco de Copas", "Tres de Copas", "Copas") == "total"  # triunfo más alto que el del mundo
    assert resolve("Nueve de Oros", "Dos de Copas", "Copas") == "fallo"  # solo el mundo tiene triunfo
    assert resolve("Dos de Bastos", "Cinco de Espadas", "Copas") == "fallo"
    assert best(["As de Oros", "Dos de Copas", "Cinco de Copas"], "Copas") == "Cinco de Copas"
    from fabula.models.tarot import new_decks
    rng = random.Random(3)
    decks = new_decks(rng)
    trial = deal(decks, rng, "Copas", 2, "difícil")
    assert len(trial["mano"]) == 4 and len(trial["robadas_mundo"]) == 3 and decks["descarte_numeros"] == []
    play(decks, trial, trial["mano"][0])
    assert len(decks["descarte_numeros"]) == 7 and len(decks["numeros"]) == 33
    print("ok")
