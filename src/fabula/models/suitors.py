"""Más de un pretendiente (Miguel, 7 dic: «¿una opción de múltiples romances para que más de una persona pueda
flirtear contigo?»). Con la casilla, además del interés romántico (que sigue teniendo su arco), uno o dos rostros más
se sienten atraídos por ti y coquetean a ratos. No tienen arco propio ni una orden al narrador en cada turno: solo
una línea cuando están en escena, de vez en cuando, para que el modelo no se líe.

- Quiénes: lo que escriba el jugador («también el rival») manda; si no escribe nada, se eligen entre los rostros
  (adultos y del género que pidió para el romance). Se guardan en estado.json («pretendientes»).
- Insistir (Miguel: «que los NPC también puedan responder al flirteo si el jugador insiste»): con casilla o sin ella
  (la casilla solo añade quién da el primer paso; los demás no inician nada), quien
  recibe gestos románticos una y otra vez y te aprecia empieza a ceder (la atracción sube un poco cada vez que
  insistes). Si no te aprecia, se lo toma como quiera: puede negarse.
- Nunca con «Sin romance» ni con un protagonista menor.
"""
import random

from fabula.models import feelings as feel

START = 4.0          # la atracción con la que nacen: «le atraes», como el interés romántico
FLIRT_EVERY = 3      # coquetea en un turno de cada tantos (si está en escena): sin orden en cada turno
INSIST_AFTER = 1     # gestos anteriores hacia la misma persona para que cuente como insistir
INSIST_LIKE = 4.0    # afinidad mínima para que insistir sirva (le caes bien)


def wanted(setup: dict) -> bool:
    """¿La partida tiene «Más de un pretendiente»? Nunca con «Sin romance» ni un menor."""
    from fabula.models.world import is_minor
    return setup.get("pretendientes") == "sí" and setup.get("romance") != "no" and not is_minor(setup)


def can_insist(setup: dict) -> bool:
    """¿Insistir puede ablandar a alguien? Siempre que haya romance (Miguel: también sin la casilla; la casilla solo
    añade quién da el primer paso). Nunca con «Sin romance» ni un menor."""
    from fabula.models.world import is_minor
    return setup.get("romance") != "no" and not is_minor(setup)


def how_many(setup: dict) -> int:
    """Uno en las aventuras cortas, dos en las demás (si hay rostros para ello)."""
    return 1 if setup.get("duracion") == "corta" else 2


def pick(faces: list[dict], setup: dict, main: str, rng=random) -> list[str]:
    """Los nombres de los otros pretendientes, entre los rostros que no son el interés romántico (`main`)."""
    from fabula.models.world import WISH_FIELDS, _stems, wanted_pronouns, GENDER_WORDS
    if not wanted(setup):
        return []
    others = [f for f in faces if f.get("nombre") and f["nombre"] != main and _adult(f)]
    text = setup.get("pretendientes_quien", "").strip()
    asked = _stems(text) - _stems(" ".join(GENDER_WORDS))
    fields = ("papel", *WISH_FIELDS)
    named = [f for f in others if (asked and asked & _stems(" ".join(str(f.get(k, "")) for k in fields)))
             or (text and f["nombre"].lower() in text.lower())]
    gender = wanted_pronouns({"interes": text}) if text else ""
    gender = gender or wanted_pronouns(setup)
    rest = [f for f in others if f not in named and (not gender or f.get("pronombres", gender) == gender)]
    rng.shuffle(rest)
    return [f["nombre"] for f in (named + rest)[:how_many(setup)]]


def _adult(face: dict) -> bool:
    digits = "".join(ch for ch in str(face.get("edad", "")) if ch.isdigit())
    return not digits or int(digits) >= 18


def flirt_line(name: str, main: str, turn: int) -> str:
    """De vez en cuando, que un pretendiente en escena coquetee un poco (sin quitarle sitio al interés romántico)."""
    if turn % FLIRT_EVERY:
        return ""
    other = f", sin quitarle sitio a {main}" if main else ""
    return (f"Si encaja con la escena, {name} coquetea un poco contigo (una mirada, un cumplido, una broma): también "
            f"le atraes, sin forzarlo{other}.")


def insisting(state: dict, name: str) -> bool:
    return state.get("insistencia", {}).get(name, 0) >= INSIST_AFTER


def insist_line(name: str) -> str:
    return (f"Gesto romántico hacia {name}, y no es la primera vez: insistes y empieza a ceder (no lo esperaba, pero "
            "corresponde un poco, con apuro o una sonrisa). Si choca de verdad con quién es, lo dice claro y con "
            "cariño. Sin interrupciones de fuera.")


def count(state: dict, name: str) -> None:
    """Apunta un gesto romántico más hacia `name` (para saber si insiste)."""
    seen = state.setdefault("insistencia", {})
    seen[name] = seen.get(name, 0) + 1


def warm(feelings: dict, insisted: bool) -> dict:
    """Si insiste y le cae bien, la atracción sube un poco más (aparte de lo que diga el analista)."""
    if not insisted or feelings.get("afinidad", 0) < INSIST_LIKE:
        return feelings
    return dict(feelings, **{"atracción": min(feel.HIGH, feelings.get("atracción", 0) + feel.STEP)})
