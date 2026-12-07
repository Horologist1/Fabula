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
PHRASE_TURNS = 6     # para las frases hechas se mira más atrás: vuelven cada pocos turnos («tarda en responder»)
MAX_PHRASES = 3
ECHO_WORDS = 5       # palabras seguidas del jugador que, copiadas en la narración, ya son repetirle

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


def phrases(texts: list[str]) -> list[str]:
    """Frases de tres palabras que salen en dos o más turnos (las muletillas: «tarda en responder», «se muerde el
    labio», «una risa corta»). Al menos una palabra de la frase ha de ser de las que cuentan (no solo «que no se»)."""
    names = _proper(texts)
    seen: dict[str, set[int]] = {}
    for i, text in enumerate(texts):
        words = [w.lower() for w in _words(re.sub(r"«[^»]*»|—[^—\n]*", " ", text))]  # sin los diálogos
        for j in range(len(words) - 2):
            gram = words[j:j + 3]
            if any(w in names for w in gram) or not any(len(w) >= MIN_LENGTH and w not in COMMON for w in gram):
                continue
            seen.setdefault(" ".join(gram), set()).add(i)
    # en los diálogos, las muletillas de un personaje («pues ya ves», 8 veces en una partida): de palabras cortas,
    # así que cuentan todas, pero solo si salen en tres turnos o más
    spoken: dict[str, set[int]] = {}
    for i, text in enumerate(texts):
        for line in re.findall(r"«([^»]*)»|—([^—\n]*)", text):
            words = [w.lower() for w in _words(" ".join(line))]
            for j in range(len(words) - 2):
                spoken.setdefault(" ".join(words[j:j + 3]), set()).add(i)
    for g, turns in spoken.items():
        if len(turns) >= 3:
            seen[g] = seen.get(g, set()) | turns
    found = [g for g, turns in seen.items() if len(turns) >= 2]
    found.sort(key=lambda g: (-len(seen[g]), g))
    kept: list[str] = []
    for g in found:  # «tarda en responder» y «en responder cuando» son la misma muletilla
        if not any(len(set(g.split()) & set(k.split())) >= 2 for k in kept):
            kept.append(g)
    return kept[:MAX_PHRASES]


def echoed(player: str, narration: str) -> bool:
    """Si la narración copia ECHO_WORDS palabras seguidas de lo que escribió el jugador."""
    said = [w.lower() for w in _words(player)]
    told = " " + " ".join(w.lower() for w in _words(narration)) + " "
    return any(" " + " ".join(said[i:i + ECHO_WORDS]) + " " in told for i in range(len(said) - ECHO_WORDS + 1))


QUESTION = re.compile(r"¿[^¿?\n]{6,80}\?")
MAX_QUESTIONS = 3


def asked(texts: list[str]) -> list[str]:
    """Las últimas preguntas que hicieron los personajes en los turnos dados (sin repetir)."""
    found = [q for t in texts for q in QUESTION.findall(t)]
    return list(dict.fromkeys(reversed(found)))[:MAX_QUESTIONS][::-1]


def note(texts: list[str]) -> str:
    """«Ya usado en tus últimos turnos…» para los últimos turnos del narrador, o "" si no hay nada que avisar."""
    texts = [t for t in texts if t.strip()]
    older, texts = texts[-PHRASE_TURNS:], texts[-TURNS:]
    if not texts:
        return ""
    parts = []
    openings = [o for o in dict.fromkeys(opening(t) for t in texts) if o]
    if openings:
        # y la primera palabra, si se repite (en las pruebas, 10 de 20 turnos empezaban por «El…»)
        firsts = Counter(o.split()[0].lower() for o in openings)
        again = [w for w, n in firsts.items() if n >= 2]
        parts.append("no empieces como " + ", ".join(f"«{o}…»" for o in openings)
                     + (" ni por «" + "», «".join(again) + "»" if again else ""))
    words = repeated(texts)
    if words:
        parts.append("no uses " + ", ".join(words) + " (ni sus sinónimos de siempre): busca otra imagen")
    if said := phrases(older):
        parts.append("ni repitas " + ", ".join(f"«{p}»" for p in said))
    if again := asked(older):  # tanda 4: Raúl preguntaba «¿Qué buscas exactamente?» diez turnos seguidos
        parts.append("nadie vuelve a preguntar " + ", ".join(f"«{q}»" for q in again) + " (ya se preguntó: que la escena avance)")
    return ("Ya usado en tus últimos turnos: " + "; ".join(parts) + ".") if parts else ""


SAID = re.compile(r"«[^»]+»|\"[^\"]+\"|—\s*\w")


def echo_rule(player: str) -> str:
    """Si el jugador ha dicho algo (entre «» o con raya), que el narrador no se lo repita: en las pruebas, el
    narrador devolvía su frase casi palabra por palabra en vez de contar qué provoca."""
    return ("La frase del jugador ya está dicha: no la repitas ni la cites; cuenta cómo la dice y qué provoca."
            if SAID.search(player) else "")


COPY_WORDS = 10      # palabras seguidas de su turno anterior que, al empezar el nuevo, ya son copiarlo


def copies(paragraph: str, previous: str) -> bool:
    """Si un párrafo repite su turno anterior (Gemma a veces vuelve a escribir el turno entero antes de seguir):
    la mitad o más de sus tramos de COPY_WORDS palabras ya estaban allí."""
    said = [w.lower() for w in _words(paragraph)]
    if len(said) < COPY_WORDS or not previous:
        return False
    told = " " + " ".join(w.lower() for w in _words(previous)) + " "
    spans = [" " + " ".join(said[i:i + COPY_WORDS]) + " " for i in range(len(said) - COPY_WORDS + 1)]
    return sum(span in told for span in spans) * 2 >= len(spans)


HOLD_CHARS = 1200    # lo más que se retiene el principio del turno para ver si copia el anterior
# palabras de América que se cuelan (sobre todo con modelos pequeños) y su versión de España
AMERICAN = {"pendejo": "idiota", "pendejos": "idiotas", "pendeja": "idiota", "pendejas": "idiotas",
            "ahorita": "ahora", "platicar": "charlar", "platica": "charla", "platicas": "charlas",
            "enojado": "enfadado", "enojada": "enfadada", "enojados": "enfadados", "enojadas": "enfadadas",
            "enojo": "enfado", "celular": "móvil", "computadora": "ordenador", "chamaco": "chaval",
            "chamaca": "chavala", "plata": None, "carro": None}  # None: según el mundo puede ser correcto
SPAIN_WORD = re.compile(r"\b(" + "|".join(w for w, v in AMERICAN.items() if v) + r")\b", re.IGNORECASE)
# la pregunta de opciones al jugador al final del turno («¿A quién recurrirías… o seguirías…?»)
MENU = re.compile(r"^\W*¿[^?]*\b\w+(?:ías|rías|rás|arías)\b[^?]*\bo\b[^?]*\?\W*$", re.IGNORECASE)


def spain(text: str) -> str:
    def swap(m: re.Match) -> str:
        word = AMERICAN[m.group().lower()]
        return word.capitalize() if m.group()[0].isupper() else word
    return SPAIN_WORD.sub(swap, text)


def is_menu(line: str) -> bool:
    """Una pregunta al jugador con opciones, sin raya ni comillas (las de un personaje, sí valen)."""
    return bool(MENU.match(line.strip())) and not re.search(r"[«»—\"]", line)


def clean_stream(chunks, previous: str = ""):
    """Lo que escribe la IA, limpio, a trozos para que se vea según llega:
    1. el principio se retiene hasta tener una línea entera; si copia el turno anterior, se quita (Gemma a veces
       reescribía el turno entero antes de seguir);
    2. luego se suelta hasta la última palabra completa, con las palabras de América cambiadas;
    3. una línea que empieza por «¿» se retiene hasta acabar: si es la última y es una pregunta de opciones al
       jugador, no se muestra."""
    held, started = "", False
    for chunk in chunks:
        held += chunk
        if not started:
            lines = held.lstrip("\n").split("\n")
            while len(lines) > 1 and copies(lines[0], previous):
                lines = lines[1:]
            held = "\n".join(lines)
            if not ((len(lines) > 1 and lines[0].strip()) or len(held) > HOLD_CHARS):
                continue
            started = True
        line_start = held.rfind("\n") + 1
        if held[line_start:].lstrip().startswith("¿"):  # una pregunta: se espera a que acabe la línea
            cut = line_start
        else:
            cut = max(held.rfind(" "), held.rfind("\n")) + 1
        if cut > 0:
            yield spain(held[:cut])
            held = held[cut:]
    tail = held.rstrip()
    head, _, last = tail.rpartition("\n")
    if is_menu(last) and (started or head.strip()):  # nunca se queda un turno vacío
        tail = head.rstrip()
    if tail:
        yield spain(tail)
