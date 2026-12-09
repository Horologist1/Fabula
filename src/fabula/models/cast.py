"""Perfiles de los personajes secundarios: las 16 figuras del tarot (Sota, Caballo, Reina y Rey de cada palo).

Antes, la gente nueva salía como al narrador se le ocurría, y se parecía. Ahora siempre hay una figura esperando
(estado «perfil_nuevo»): el narrador la recibe junto a los nombres libres y se la da a la próxima persona nueva con
nombre. Cuando el analista la ve por primera vez, la figura queda apuntada para ella (y su ficha, al nacer, la lleva
en «## Perfil»), y se saca otra para la siguiente. Invertida, el perfil se tuerce.
La figura dice su papel y su temperamento, no su edad (esa la marca world.age_rule) ni su género.
"""
import random

from fabula.models.tarot import COURT

# figura → su papel en la historia; palo → su temperamento
FIGURES = {
    "Sota": "alguien que aprende o empieza: aprendiz, mensajero, recién llegado; trae noticias y hace preguntas",
    "Caballo": "alguien en movimiento: viene de fuera o va de paso, actúa rápido y empuja a los demás",
    "Reina": "alguien con influencia callada: entiende a la gente, aconseja o mueve los hilos desde dentro",
    "Rey": "alguien con autoridad: manda en algo (un taller, una banda, una casa, un cargo) y lo defiende",
}
SUITS = {
    "Copas": "afectuoso, sensible y leal; se mueve por lo que siente",
    "Espadas": "agudo, directo y desconfiado; se mueve por la verdad o por ganar la discusión",
    "Bastos": "enérgico, orgulloso y valiente; se mueve por el impulso y la ambición",
    "Oros": "práctico, constante y desconfiado del riesgo; se mueve por lo que se puede tocar y conservar",
}
CARDS = [f"{f} de {s}" for f in FIGURES for s in SUITS]


def draw(rng=random, taken: list[str] = ()) -> str:
    """Una figura que no esté ya en uso («Reina de Espadas, invertida»); si se agotan, cualquiera."""
    free = [c for c in CARDS if c not in {t.removesuffix(", invertida") for t in taken}] or CARDS
    return free[rng.randrange(len(free))] + (", invertida" if rng.random() < 0.3 else "")


def profile(card: str) -> str:
    """El perfil en palabras, sin nombrar la carta; "" si no es una figura."""
    name = card.removesuffix(", invertida")
    figure, _, suit = name.partition(" de ")
    if figure not in FIGURES or suit not in SUITS:
        return ""
    text = f"{FIGURES[figure]}; de carácter {SUITS[suit]}"
    if name != card:  # invertida: su lado torcido
        text += f". Pero torcido: {COURT[figure][1]}"
    return text


# (auditoría, 9 dic) Sumar figura y palo daba voces opuestas: la Reina de Bastos, «frases tranquilas» y «tono alto,
# exclama y exagera». Cada una de las 16, escrita entera: la figura dice el ritmo y el palo, el tono
VOICES = {
    "Sota de Copas": "pregunta mucho, con ilusión y sin filtro; dice lo que siente aunque se le trabe",
    "Sota de Espadas": "pregunta mucho y directo, sin rodeos; quiere saber la verdad ya",
    "Sota de Bastos": "habla con prisa y entusiasmo, exclama y se adelanta a los demás",
    "Sota de Oros": "pregunta por lo práctico (cuánto, cómo, para qué); habla llano y con cuidado",
    "Caballo de Copas": "va al grano pero con calidez; frases rápidas que dicen lo que siente",
    "Caballo de Espadas": "va al grano e interrumpe; frases rápidas, secas y precisas",
    "Caballo de Bastos": "interrumpe, exclama y exagera; frases rápidas y apasionadas",
    "Caballo de Oros": "habla poco y en frases cortas, de cosas concretas; va a lo práctico sin rodeos",
    "Reina de Copas": "escucha antes de contestar; frases tranquilas, cálidas y cercanas",
    "Reina de Espadas": "escucha antes de contestar; frases tranquilas, secas y exactas",
    "Reina de Bastos": "escucha antes de contestar y luego habla con firmeza y pasión contenida",
    "Reina de Oros": "escucha antes de contestar; frases tranquilas y llanas, de cosas, trabajo y dinero",
    "Rey de Copas": "habla como quien manda, pero con calidez; frases firmes y cercanas",
    "Rey de Espadas": "habla como quien manda: frases firmes, secas y precisas, sin pedir permiso",
    "Rey de Bastos": "habla como quien manda, en voz alta y con orgullo; no pide permiso",
    "Rey de Oros": "habla como quien manda, llano y práctico: de cosas, trabajo y dinero",
}


def voice(card: str) -> str:
    """Cómo habla, en palabras; "" si no es una figura."""
    return VOICES.get(card.removesuffix(", invertida"), "")


def narrator_line(card: str) -> str:
    return (f"Si aparece alguien nuevo con nombre, que sea así (dale su propio oficio y manías, sin nombrar "
            f"ninguna carta): {profile(card)}. Habla así: {voice(card)}."
            ) if profile(card) else ""


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.cast
    assert len(CARDS) == 16 and all(profile(c) for c in CARDS)
    assert set(VOICES) == set(CARDS) and voice("La Luna") == ""
    assert "torcido" in profile("Rey de Oros, invertida") and profile("La Luna") == ""
    rng = random.Random(1)
    assert draw(rng, CARDS[:-1]).removesuffix(", invertida") == CARDS[-1]
    print("ok", narrator_line(draw(rng)))
