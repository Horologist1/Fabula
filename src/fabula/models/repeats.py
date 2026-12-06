"""Lo que el narrador ya ha usado en sus últimos turnos, dicho con palabras concretas (sin IA).

Pedirle «no repitas» no basta: un modelo pequeño no ve qué repite. Aquí se miran sus últimos turnos y se le dice
exactamente qué evitar: cómo empezaron (para no abrir igual) y las palabras que vuelven una y otra vez (sombras,
susurro, escalofrío…). Los nombres propios no cuentan: que salgan es normal."""
import re
from collections import Counter

TURNS = 3            # turnos del narrador que se miran
OPENING_WORDS = 4    # palabras del arranque que se le enseñan
MAX_WORDS = 6        # palabras repetidas que se le dicen, como mucho
MIN_LENGTH = 5       # las más cortas casi nunca son una imagen (y son de relleno)

# palabras largas que no son imagen ni muletilla: repetirlas es normal
COMMON = set("""
aunque porque cuando mientras entonces todavía después antes siempre alguien algo nadie nada ninguno ninguna
también tampoco quizá quizás donde dónde cómo cuánto cuánta mucho mucha muchos muchas poco pocos pocas otra otro
otros otras todos todas cada sobre entre hasta desde hacia contra según durante tiene tienes tenía había habías
puede puedes podía podrías hacer hace haces hacía estar están estás estaba estaban estoy sigue sigues ahora aquí allí
mismo misma mismos mismas tanto tanta tantos tantas parece parecía vuelve vuelves dice dices decir dijo sabes saber
quiere quieres quería tuyo tuya tuyos tuyas suyo suya nuestro nuestra vuestro vuestra ellos ellas usted esta estos
estas aquel aquella aquello luego apenas casi menos solo sólo bien mejor peor otra frente encima debajo dentro fuera
""".split())

WORD = re.compile(r"[a-záéíóúüñ]+", re.IGNORECASE)


def _words(text: str) -> list[str]:
    return WORD.findall(text)


def _proper(texts: list[str]) -> set[str]:
    """Las palabras que salen con mayúscula a mitad de frase: nombres de personas y de lugares."""
    names = set()
    for text in texts:
        for m in WORD.finditer(text):
            before = text[:m.start()].rstrip(" *_\"")
            if m.group()[0].isupper() and before and before[-1] not in ".!?¿¡«—:\n":
                names.add(m.group().lower())
    return names


def opening(text: str) -> str:
    """Las primeras palabras del turno, sin asteriscos ni comillas."""
    words = _words(re.sub(r"[*_«»\"—]", " ", text))[:OPENING_WORDS]
    return " ".join(words)


def repeated(texts: list[str]) -> list[str]:
    """Palabras que salen en dos o más de los turnos, o tres veces en total; las más repetidas primero."""
    names = _proper(texts)  # y lo que nunca sale en minúscula (un nombre al principio de frase)
    lower = {w for t in texts for w in _words(t) if w[0].islower()}
    names |= {w.lower() for t in texts for w in _words(t) if w.lower() not in lower}
    per_turn = [Counter(w.lower() for w in _words(t)) for t in texts]
    total, turns = Counter(), Counter()
    for counts in per_turn:
        total.update(counts)
        turns.update(counts.keys())
    found = [w for w in total if len(w) >= MIN_LENGTH and w not in COMMON and w not in names
             and (turns[w] >= 2 or total[w] >= 3)]
    found.sort(key=lambda w: (-turns[w], -total[w], w))
    return found[:MAX_WORDS]


def note(texts: list[str]) -> str:
    """«Ya usado en tus últimos turnos…» para los últimos turnos del narrador, o "" si no hay nada que avisar."""
    texts = [t for t in texts if t.strip()][-TURNS:]
    if not texts:
        return ""
    parts = []
    openings = [o for o in dict.fromkeys(opening(t) for t in texts) if o]
    if openings:
        parts.append("no empieces como " + ", ".join(f"«{o}…»" for o in openings))
    words = repeated(texts)
    if words:
        parts.append("no uses " + ", ".join(words) + " (ni sus sinónimos de siempre): busca otra imagen")
    return ("Ya usado en tus últimos turnos: " + "; ".join(parts) + ".") if parts else ""
