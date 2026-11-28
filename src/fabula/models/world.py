"""Genera el mundo inicial de una historia: una sola llamada al empezar, guardada en historia.md.

Estructura de «máquina de mundo», inspirada en la Máquina del Apocalipsis de Caucho y Cromo (Roberto Alhambra,
Devir) y adaptada a cualquier género: cómo está el mundo, una amenaza vigente y otra al acecho, tres rostros
(quién se aprovecha de la vigente, quién se beneficiaría de la que acecha, quién intenta cambiar las cosas),
el arranque, una misión y tres lugares con su objetivo. Con romance, también un interés romántico.

Para que no salga siempre lo mismo (los modelos pequeños tiran de tópicos):
- Python sortea 2 ingredientes de INGREDIENTS que el mundo debe incluir;
- se prohíben los nombres y palabras más gastados por las IA (BANNED_NAMES, BANNED_WORDS).
"""
import random

from fabula.models.conversation import Message

INGREDIENTS = [
    "mareas de ceniza", "un gremio de cartógrafos ciegos", "un dios que debe dinero", "campanas que nadie toca",
    "ciudades construidas sobre huesos de gigantes", "el olvido como moneda", "lluvia que borra la tinta",
    "faros que atraen en vez de guiar", "un tratado firmado con los muertos", "jardines que crecen hacia abajo",
    "espejos prohibidos", "una luna que se acerca cada año", "el oficio de comprar recuerdos", "trenes que no paran",
    "bosques que cambian de sitio", "nombres verdaderos que se pueden robar", "un invierno que dura una generación",
    "máscaras obligatorias en público", "sal sagrada", "una plaga de silencio", "muñecas que heredan almas",
    "ríos que corren al revés", "un imperio gobernado por niños", "cartas que llegan antes de escribirse",
    "la sangre como contrato", "una torre que crece cada noche", "ballenas que vuelan entre las nubes",
    "hambre que se contagia", "relojes que marcan cuánto te queda", "una biblioteca que devora lectores",
    "deudas que se heredan como apellidos", "humo que guarda voces", "ciudades flotantes atadas con cadenas",
    "sueños compartidos por todo un pueblo", "un mar de cristal", "la memoria se puede tatuar",
    "santos que se pudren", "un mercado nocturno de favores", "flores que solo crecen sobre tumbas",
    "canciones que abren puertas", "un sol que no se pone en una mitad del mundo", "esclavos de la propia sombra",
    "colmenas humanas", "templos móviles", "un pacto que se renueva con una boda", "ecos que responden",
    "la lepra de piedra", "estatuas que vigilan", "bestias de carga hechas de niebla", "cuervos mensajeros que mienten",
]

BANNED_NAMES = ["Eldoria", "Elara", "Aelar", "Kael", "Lyra", "Seraphina", "Thorne", "Valoria", "Aetheria",
                "Elysia", "Mystara", "Shadowfell", "Vex", "Zephyr", "Luna", "Nyx", "Orion", "Aurora", "Draven"]

# palabras que los modelos meten en todos los nombres («Bosque de los Susurros», «Torre de las Sombras»)
BANNED_WORDS = ["Sombra", "Sombras", "Susurros", "Oscuridad", "Estrellas", "Luz", "Eterno", "Olvido", "Olvidados",
                "Perdido", "Cristal", "Dragón", "Místico", "Antiguo"]

# Los tres rostros de la «máquina de mundo» (idea inspirada en la Máquina del Apocalipsis de Caucho y Cromo)
# más el interés romántico cuando la historia lleva romance: clave del JSON → su papel en la historia
ROLES = {
    "rostro_aprovecha": "se aprovecha de la amenaza vigente",
    "rostro_acecho": "se beneficiaría de la amenaza al acecho",
    "rostro_cambia": "intenta cambiar las cosas frente a la amenaza vigente",
}
ROMANCE_ROLE = ("interes_romantico", "interés romántico")

_TEXT = {"type": "string"}
_PERSON = {"type": "object", "properties": {k: _TEXT for k in ("nombre", "quien", "quiere", "oculta")},
           "required": ["nombre", "quien", "quiere", "oculta"]}
_ROMANCE = {"type": "object", "properties": {k: _TEXT for k in ("nombre", "quien", "quiere", "oculta", "choque")},
            "required": ["nombre", "quien", "quiere", "oculta", "choque"]}


def schema(romance: bool) -> dict:
    """Forma exacta del JSON. Con romance, se pide además el interés romántico."""
    props = {
        "nombre": _TEXT, "situacion": _TEXT, "amenaza_vigente": _TEXT, "amenaza_acecho": _TEXT,
        "estilo_nombres": _TEXT,
        **{key: _PERSON for key in ROLES},
        "arranque": {"type": "object", "properties": {k: _TEXT for k in ("objetivo", "motivo", "ubicacion")},
                     "required": ["objetivo", "motivo", "ubicacion"]},
        "mision": {"type": "object", "properties": {"descripcion": _TEXT, "rostro": _TEXT},
                   "required": ["descripcion", "rostro"]},
        "localizaciones": {"type": "array", "items": {"type": "object", "properties": {
            k: _TEXT for k in ("nombre", "descripcion", "objetivo")}, "required": ["nombre", "descripcion", "objetivo"]}},
        "secreto": _TEXT,
    }
    if romance:
        props[ROMANCE_ROLE[0]] = _ROMANCE
    return {"type": "object", "properties": props, "required": list(props)}


PROMPT = """\
Diseñas el mundo inicial de una historia interactiva. El mundo se define por sus dos amenazas \
y por las personas que se mueven a su alrededor. Original, concreto y con tensión desde el principio.
Tipo de historia: {genres}. {tone}
Incluye de forma importante estos dos ingredientes: {ingredients}.
Protagonista: {player}.
{answers}
Devuelve solo JSON:
- nombre: nombre propio inventado del mundo o la región (una o dos palabras).
- situacion: cómo está el mundo ahora y por qué (2 frases). No menciones géneros, tono ni al protagonista.
- amenaza_vigente: el peligro que ya está aquí y marca la vida diaria (1 frase).
- amenaza_acecho: un peligro mayor que se acerca y todavía no ha estallado (1 frase).
- estilo_nombres: cómo suenan los nombres de este mundo, con 4 ejemplos.
- rostro_aprovecha: quien se aprovecha de la amenaza vigente.
- rostro_acecho: quien se beneficiaría de la amenaza al acecho.
- rostro_cambia: quien intenta cambiar las cosas frente a la amenaza vigente.
{romance}- De cada rostro: nombre de pila con el estilo de nombres; quien (aspecto y carácter, menos de 20 palabras); \
quiere; oculta (un secreto suyo).
- arranque: objetivo, motivo y ubicacion con los que empieza el protagonista.
- mision: descripcion de una misión ligada a uno de los rostros, y rostro (su nombre).
- localizaciones: 3 lugares para la misión, con nombre, descripcion sensorial (menos de 15 palabras) \
y objetivo (qué hay que conseguir allí: recoger, destruir, entregar, sabotear, descubrir, rescatar, convencer...).
- secreto: una verdad oculta del mundo que el protagonista descubrirá poco a poco (1 frase).
Nombres inventados, raros y con personalidad; nunca uses: {banned}. \
En los nombres de lugares evita palabras gastadas: {banned_words}.
Escribe en español.
"""
ROMANCE_RULE = ("- interes_romantico: un personaje romanceable diseñado para el protagonista{pref}: atractivo y complejo, "
                "no perfecto. Además de lo de los rostros, choque: por qué choca con el protagonista y hace difícil "
                "la relación.\n")


def wants_romance(setup: dict) -> bool:
    text = " ".join(setup.get("generos") or []) + " " + setup.get("tono", "") + " " + setup.get("interes", "")
    return "romance" in text.lower() or "romántic" in text.lower() or bool(setup.get("interes"))


def _text(value, words: int) -> str:
    """Recorta a `words` palabras, terminando en el último punto si lo hay (sin frases a medias)."""
    parts = str(value).split()
    if len(parts) <= words:
        return " ".join(parts)
    cut = " ".join(parts[:words])
    end = max(cut.rfind(". "), cut.rfind("; "))
    return cut[:end + 1].rstrip(";") if end > len(cut) // 2 else cut + "…"


def _person(data, role: str) -> dict | None:
    if not isinstance(data, dict) or not (name := _text(data.get("nombre", ""), 4)):
        return None
    person = {"nombre": name, "papel": role}
    for key, words in (("quien", 35), ("quiere", 25), ("oculta", 30), ("choque", 40)):
        if data.get(key):
            person[key] = _text(data[key], words)
    return person


def _places(items) -> list[str]:
    """«Nombre: descripción | Objetivo: …», sin nombres repetidos."""
    out, seen = [], set()
    for item in items or []:
        if not isinstance(item, dict) or not (name := _text(item.get("nombre", ""), 6)) or name.lower() in seen:
            continue
        seen.add(name.lower())
        line = f"{name}: {_text(item.get('descripcion', ''), 20)}".rstrip(": .")
        if item.get("objetivo"):
            line += f" | Objetivo: {_text(item['objetivo'], 15)}"
        out.append(line)
        if len(out) == 3:
            break
    return out


def parse(data: dict) -> tuple[dict, list[dict]]:
    """Respuesta del modelo → (mundo, rostros). Los rostros se guardan como fichas de personaje."""
    faces = [p for key, role in [*ROLES.items(), ROMANCE_ROLE] if (p := _person(data.get(key), role))]
    start = data.get("arranque") if isinstance(data.get("arranque"), dict) else {}
    mission = data.get("mision") if isinstance(data.get("mision"), dict) else {}
    world = {
        "nombre": _text(data.get("nombre", ""), 6) or "Tierra sin nombre",
        "situacion": _text(data.get("situacion", ""), 50),
        "amenaza_vigente": _text(data.get("amenaza_vigente", ""), 30),
        "amenaza_acecho": _text(data.get("amenaza_acecho", ""), 30),
        "estilo_nombres": _text(data.get("estilo_nombres", ""), 30),
        "objetivo": _text(start.get("objetivo", ""), 25),
        "motivo": _text(start.get("motivo", ""), 25),
        "ubicacion": _text(start.get("ubicacion", ""), 25),
        "mision": _text(mission.get("descripcion", ""), 35),
        "rostro_mision": _text(mission.get("rostro", ""), 4),
        "secreto": _text(data.get("secreto", ""), 30),
        "rostros": [f"{p['nombre']}: {p['papel']}" for p in faces],
        "localizaciones": _places(data.get("localizaciones")),
    }
    return world, faces


def generate(client, setup: dict, rng: random.Random = random) -> tuple[dict, list[dict]]:
    """Crea un mundo nuevo para la historia. Lanza OSError si Ollama falla y ValueError si no responde JSON."""
    tone = " ".join(filter(None, [
        f"Tono: {setup['tono']}." if setup.get("tono") else "",
        f"Intensidad: {setup['intensidad']}." if setup.get("intensidad") else "",
        f"Evita por completo: {setup['evitar']}." if setup.get("evitar") else "",
    ]))
    answers = [f"{label}: {setup[key]}" for key, label in (
        ("situacion", "Cómo está el mundo"), ("amenaza_vigente", "Amenaza vigente"),
        ("amenaza_acecho", "Amenaza al acecho")) if setup.get(key)]
    romance = wants_romance(setup)
    pref = f" ({setup['interes']})" if setup.get("interes") else ""
    player = setup.get("nombre", "") + (f", {setup['quien']}" if setup.get("quien") else "")
    prompt = PROMPT.format(
        genres=", ".join(setup.get("generos") or ["libre"]), tone=tone,
        ingredients=" y ".join(rng.sample(INGREDIENTS, 2)), player=player,
        answers=("Ideas del jugador (respétalas y complétalas):\n" + "\n".join(answers) + "\n") if answers else "",
        romance=ROMANCE_RULE.format(pref=pref) if romance else "",
        banned=", ".join(BANNED_NAMES), banned_words=", ".join(BANNED_WORDS))
    # temperatura alta: aquí sí se busca creatividad, y que «Otro mundo» dé algo distinto
    data = client.chat_json([Message("user", prompt)], schema(romance), temperature=0.9, max_tokens=1600)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    return parse(data)


# --- lo que ve cada uno ---

def _place_names(world: dict) -> list[str]:
    return [p.partition(":")[0].strip() for p in world.get("localizaciones", [])]


def public_view(world: dict, faces: list[dict]) -> str:
    """El mundo en Markdown para enseñarlo al jugador: sin el secreto ni lo que ocultan los rostros."""
    lines = [f"### {world['nombre']}", world["situacion"], "",
             f"**Amenaza vigente:** {world['amenaza_vigente']}", "",
             f"**Amenaza al acecho:** {world['amenaza_acecho']}", "", "**Rostros**"]
    for p in faces:
        extra = f" *{p['choque']}*" if p.get("choque") else ""
        lines.append(f"- **{p['nombre']}**, {p['papel']}: {p.get('quien', '')}{extra}")
    lines += ["", f"**Empiezas en** {world['ubicacion']}: {world['objetivo']}", "",
              f"**Misión:** {world['mision']}", "",
              "**Lugares de la misión:** " + ", ".join(_place_names(world)), "",
              "*El narrador guarda un secreto sobre este mundo.*"]
    return "\n".join(lines)


def narrator_view(world: dict) -> str:
    """La parte fija del mundo para el narrador: no cambia de un turno a otro, así Ollama la reutiliza (caché).
    Los rostros le llegan como fichas de personaje; el lugar actual y el paso de la aventura, aparte."""
    return "\n".join([
        f"Mundo: {world['nombre']}. {world['situacion']}",
        f"Amenaza vigente: {world['amenaza_vigente']}",
        f"Amenaza al acecho (aún no ha estallado; anúnciala con señales): {world['amenaza_acecho']}",
        f"Estilo de nombres (úsalo para cualquier personaje nuevo): {world['estilo_nombres']}",
        f"Misión: {world['mision']}",
        "Lugares de la misión: " + ", ".join(_place_names(world)),
        f"Secreto (solo lo sabes tú; desvélalo con pistas, poco a poco): {world['secreto']}",
    ])


def place_line(world: dict | None, place: str) -> str:
    """«Lugar actual: …», con descripción y objetivo si es uno de los lugares de la misión."""
    if not place:
        return ""
    for entry in (world or {}).get("localizaciones", []):
        if entry.partition(":")[0].strip().lower() == place.strip().lower():
            return f"Lugar actual: {entry}"
    return f"Lugar actual: {place}"


# --- la aventura, paso a paso ---

def adventure_steps(world: dict, player: str, romance_name: str = "") -> list[tuple[str, str]]:
    """Los pasos de la aventura: (título, guía para el narrador). Python lleva la cuenta de por cuál va.
    Prólogo → rostro y misión → una escena por lugar (con el viaje como transición) → la amenaza al acecho
    despierta → clímax → después (juego libre)."""
    meet = f" Presenta también a {romance_name} en un primer encuentro que deje huella." if romance_name else ""
    steps = [
        ("Prólogo", f"Este turno, 200-250 palabras: presenta la vida diaria de {player or 'el protagonista'} en "
                    f"{world['ubicacion']} y cómo le afecta la amenaza vigente. Termina con el arranque: "
                    f"{world['objetivo']} ({world['motivo']})."),
        ("La misión", f"Haz que {world['rostro_mision'] or 'un rostro'} entre en escena y proponga o provoque "
                      f"la misión: {world['mision']}.{meet}"),
    ]
    for entry in world.get("localizaciones", []):
        name, _, rest = entry.partition(":")
        goal = rest.partition("| Objetivo:")[2].strip()
        steps.append((name.strip(), f"Viaje hasta {name.strip()}, con un peligro por el camino, y escena allí."
                                    + (f" Objetivo: {goal}." if goal else "")))
    steps += [
        ("La amenaza despierta", f"Estalla la amenaza al acecho: {world['amenaza_acecho']} "
                                 "Todo empeora de golpe y algún rostro aprovecha el caos."),
        ("Clímax", "El enfrentamiento final con lo que está en juego, con un precio. "
                   "Cuando se resuelva, cierra la historia con sus consecuencias."),
        ("Después", "La aventura principal ha terminado. La historia sigue libre: consecuencias, relaciones, "
                    "nuevos rumbos."),
    ]
    return steps
