"""Los pensamientos de los personajes: quién piensa en cada turno y qué se le pide al analista.

Miguel (9 dic) aprobó estas mejoras:
- piensa quien importa (a quien hablas, quien más sale en el turno), no solo por turnos;
- con su manera de hablar («Habla» de su ficha);
- no siempre sobre el jugador: de vez en cuando, sobre otro, sobre lo que quiere o lo que acaba de pasar;
- si lo que siente por ti cambia, el pensamiento dice por qué;
- de vez en cuando deja asomar lo que oculta (ironía dramática: tú lo intuyes, tu personaje no);
- en un turno de charla sin cambios puede no pensar nadie;
- no repite los últimos pensamientos y el largo varía.
Sin IA: todo se decide aquí y el analista solo escribe el texto.
"""
import random
from dataclasses import dataclass, field

from fabula.models.characters import HIDES, Character, mentioned

LAST_SENT = 3        # pensamientos anteriores que se le enseñan para que no se repita
SILENCE_MAX = 2      # turnos seguidos sin pensamiento como mucho: al tercero, alguien piensa
OTHER_EVERY = 3      # uno de cada tantos pensamientos no va sobre el jugador
SHORT_CHANCE = 0.3   # a veces, muy breve: cinco palabras pesan más que veinte
IRONY_AFTER = 3      # escenas con el jugador antes de dejar asomar lo que oculta
IRONY_GAP = 6        # turnos entre dos pensamientos que dejan asomar algo
IRONY_CHANCE = 0.35


@dataclass
class ThoughtAsk:
    """Lo que el analista necesita para escribir el pensamiento de este turno."""
    name: str
    voice: str = ""
    last: list[str] = field(default_factory=list)  # sus últimos pensamientos, el más reciente primero
    about_other: bool = False   # esta vez, no sobre el jugador
    short: bool = False         # esta vez, muy breve
    may_skip: bool = False      # si no le ha movido nada, puede no pensar
    hides: str = ""             # lo que oculta, si esta vez deja asomar un poco


def score(c: Character, player_text: str, narration: str, last_turn: int, turn: int) -> float:
    """Cuánto le toca pensar: a quien habla el jugador y quien más sale en la escena, primero.
    El tiempo sin pensar desempata (y evita que piense siempre el mismo)."""
    s = 0.0
    if mentioned(c.name, player_text):
        s += 4  # le hablas o actúas sobre él
    first = c.name.split()[0]
    s += min(narration.count(first), 4)  # cuánto pesa en lo narrado
    s += min(turn - last_turn, 6) * 0.5 if last_turn >= 0 else 3
    return s


def choose(candidates: list[Character], player_text: str, narration: str, state: dict, turn: int) -> Character | None:
    """El que más le toca pensar de los que estaban en escena."""
    last = state.get("pensado", {})
    return max(candidates, key=lambda c: score(c, player_text, narration, last.get(c.name, -1), turn), default=None)


def ask(c: Character, state: dict, turn: int, seen: int, roleplay: bool, rng=random) -> ThoughtAsk:
    """Qué se le pide esta vez a quien piensa. Guarda en state lo que hace falta para variar."""
    count = state.get("pensamientos", 0)  # cuántos pensamientos lleva la partida
    silent = turn - 1 - state.get("ultimo_pensamiento", 0)  # turnos seguidos sin ninguno
    irony_at = state.get("ironia", {}).get(c.name, -IRONY_GAP)
    hides = c.sections.get(HIDES, "").strip()
    irony = bool(hides) and seen >= IRONY_AFTER and turn - irony_at >= IRONY_GAP and rng.random() < IRONY_CHANCE
    return ThoughtAsk(c.name, c.voice(), [t.partition(" ")[2].strip("«»") for t in c.thoughts[:LAST_SENT]],
                      about_other=count % OTHER_EVERY == OTHER_EVERY - 1 and not irony,
                      short=rng.random() < SHORT_CHANCE, may_skip=roleplay and silent < SILENCE_MAX,
                      hides=hides if irony else "")


def done(state: dict, ask: ThoughtAsk, turn: int) -> None:
    """Tras guardar un pensamiento: cuenta, último turno y, si dejó asomar algo, cuándo."""
    state["pensamientos"] = state.get("pensamientos", 0) + 1
    state["ultimo_pensamiento"] = turn
    state.setdefault("pensado", {})[ask.name] = turn
    if ask.hides:
        state.setdefault("ironia", {})[ask.name] = turn


def rule(a: ThoughtAsk, player_ref: str) -> str:
    """La instrucción del campo «pensamiento» para el analista."""
    about = ("Esta vez NO sobre el jugador: sobre otra persona de la escena, sobre lo que quiere o sobre lo que acaba "
             "de pasar. " if a.about_other else "Sobre el jugador o lo que acaba de pasar con él. ")
    size = "muy breve, menos de 8 palabras" if a.short else "menos de 20 palabras"
    text = (f"lo que {a.name} piensa para sí, como si escribiera en su diario: primera persona («yo»), al jugador lo "
            f"llama {player_ref}, {size}. {about}")
    if a.voice:
        text += f"Con su manera de hablar ({a.voice}). "
    text += "Si lo que siente por el jugador cambia en este turno (hacia_ti), que se entienda por qué. "
    if a.hides:
        text += (f"Esta vez deja asomar un poco lo que oculta («{a.hides}»), sin decirlo: que se intuya. ")
    else:
        text += "Velado: no confiesa sus secretos, obsesiones ni intenciones ocultas; como mucho, los insinúa. "
    if a.last:
        text += "Ya pensó: " + " / ".join(f"«{t}»" for t in a.last) + ". Ahora, algo distinto, sobre lo nuevo. "
    text += "tono: + si el jugador le agrada, - si le desagrada, = si ninguna de las dos."
    if a.may_skip:
        text += ' Si en este turno no le ha movido nada (charla sin cambios), texto "" (no piensa).'
    return text
