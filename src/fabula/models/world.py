"""Genera el mundo de una historia: una sola llamada al empezar, guardada en historia.md.

Para que no salga siempre lo mismo (los modelos pequeños tiran de tópicos):
- Python sortea 2 ingredientes de INGREDIENTS que el mundo debe incluir;
- se prohíben los nombres más gastados por las IA (BANNED_NAMES);
- se piden rasgos concretos, que cambien la vida diaria, no "un mundo lleno de magia y misterio".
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

SCHEMA = {
    "type": "object",
    "properties": {
        "nombre": {"type": "string"},
        "premisa": {"type": "string"},
        "rasgos": {"type": "array", "items": {"type": "string"}},
        "lugares": {"type": "array", "items": {"type": "object", "properties": {
            "nombre": {"type": "string"}, "descripcion": {"type": "string"}}, "required": ["nombre", "descripcion"]}},
        "facciones": {"type": "array", "items": {"type": "object", "properties": {
            "nombre": {"type": "string"}, "descripcion": {"type": "string"}}, "required": ["nombre", "descripcion"]}},
        "conflicto": {"type": "string"},
        "secreto": {"type": "string"},
    },
    "required": ["nombre", "premisa", "rasgos", "lugares", "facciones", "conflicto", "secreto"],
}

PROMPT = """\
Creas el mundo de una historia interactiva. Debe ser original, concreto y con ganas de explorarlo.
Tipo de historia: {genres}. {tone}
Incluye de forma importante estos dos ingredientes: {ingredients}.
Protagonista: {player}.

Devuelve solo JSON:
- nombre: nombre propio inventado del mundo o de la región (una o dos palabras, no una descripción).
- premisa: 2 frases sobre cómo es este mundo y qué está pasando ahora. No menciones géneros, tono ni al protagonista.
- rasgos: 3 rasgos que lo hacen único. Cada uno, una sola frase natural sobre una costumbre o ley concreta y a quién afecta (menos de 18 palabras), no algo vago como «un fenómeno misterioso».
- lugares: 4 lugares con nombre propio y una descripción sensorial de menos de 15 palabras.
- facciones: 2 grupos o poderes enfrentados, con nombre y lo que quieren (menos de 15 palabras).
- conflicto: el conflicto central en una frase, que afecte al protagonista.
- secreto: una verdad oculta del mundo que el protagonista descubrirá poco a poco (1 frase).
Nombres propios inventados, raros y con personalidad; nunca uses: {banned}. En los nombres de lugares y grupos evita palabras gastadas: {banned_words}.
Escribe en español.
"""


def _text(value, words: int) -> str:
    """Recorta a `words` palabras, terminando en el último punto si lo hay (sin frases a medias)."""
    parts = str(value).split()
    if len(parts) <= words:
        return " ".join(parts)
    cut = " ".join(parts[:words])
    end = max(cut.rfind(". "), cut.rfind("; "))
    return cut[:end + 1].rstrip(";") if end > len(cut) // 2 else cut + "…"


def _named(items, limit: int) -> list[str]:
    """«Nombre: descripción», sin nombres repetidos ni descripciones que solo repiten el nombre."""
    out, seen = [], set()
    for item in items or []:
        if not isinstance(item, dict) or not (name := _text(item.get("nombre", ""), 6)) or name.lower() in seen:
            continue
        seen.add(name.lower())
        desc = _text(item.get("descripcion", ""), 20)
        out.append(name if desc.strip(" .").lower() == name.lower() else f"{name}: {desc}".rstrip(": ."))
        if len(out) == limit:
            break
    return out


def parse(data: dict) -> dict:
    """Respuesta del modelo → mundo con campos fiables (recortados y del tipo esperado)."""
    return {
        "nombre": _text(data.get("nombre", ""), 6) or "Tierra sin nombre",
        "premisa": _text(data.get("premisa", ""), 45),
        "rasgos": [_text(r, 25) for r in (data.get("rasgos") or [])[:3] if isinstance(r, str) and r.strip()],
        "lugares": _named(data.get("lugares"), 5),
        "facciones": _named(data.get("facciones"), 3),
        "conflicto": _text(data.get("conflicto", ""), 30),
        "secreto": _text(data.get("secreto", ""), 30),
    }


def generate(client, setup: dict, rng: random.Random = random) -> dict:
    """Crea un mundo nuevo para la historia. Lanza OSError si Ollama falla y ValueError si no responde JSON."""
    tone = " ".join(filter(None, [
        f"Tono: {setup['tono']}." if setup.get("tono") else "",
        f"Intensidad: {setup['intensidad']}." if setup.get("intensidad") else "",
        f"Evita por completo: {setup['evitar']}." if setup.get("evitar") else "",
    ]))
    player = setup.get("nombre", "") + (f", {setup['quien']}" if setup.get("quien") else "")
    prompt = PROMPT.format(genres=", ".join(setup.get("generos") or ["libre"]), tone=tone,
                           ingredients=" y ".join(rng.sample(INGREDIENTS, 2)), player=player,
                           banned=", ".join(BANNED_NAMES), banned_words=", ".join(BANNED_WORDS))
    # temperatura alta: aquí sí se busca creatividad, y que «Otro mundo» dé algo distinto
    data = client.chat_json([Message("user", prompt)], SCHEMA, temperature=0.9, max_tokens=900)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    return parse(data)


def public_view(world: dict) -> str:
    """El mundo en Markdown para enseñarlo al jugador, sin el secreto."""
    lines = [f"### 🌍 {world['nombre']}", world["premisa"], "", "**Lo que lo hace único**"]
    lines += [f"- {r}" for r in world["rasgos"]] + ["", "**Lugares**"] + [f"- {p}" for p in world["lugares"]]
    lines += ["", "**Fuerzas en juego**"] + [f"- {f}" for f in world["facciones"]]
    lines += ["", f"**Conflicto:** {world['conflicto']}", "", "*🔒 El narrador guarda un secreto sobre este mundo.*"]
    return "\n".join(lines)


def narrator_view(world: dict) -> str:
    """La parte fija del mundo para el narrador: no cambia de un turno a otro, así Ollama la reutiliza (caché).
    De los lugares solo van los nombres; la descripción del lugar actual va aparte (place_line)."""
    places = ", ".join(p.partition(":")[0].strip() for p in world["lugares"])
    lines = [f"Mundo: {world['nombre']}. {world['premisa']}",
             "Rasgos: " + " ".join(world["rasgos"]),
             "Fuerzas: " + " ".join(f.rstrip(".") + "." for f in world["facciones"]),
             f"Conflicto: {world['conflicto']}"]
    if places:
        lines.append(f"Lugares: {places}")
    lines.append(f"Secreto (solo lo sabes tú; desvélalo con pistas, poco a poco): {world['secreto']}")
    return "\n".join(lines)


def place_line(world: dict | None, place: str) -> str:
    """«Lugar actual: nombre: descripción», con la descripción si es uno de los lugares del mundo."""
    if not place:
        return ""
    for entry in (world or {}).get("lugares", []):
        if entry.partition(":")[0].strip().lower() == place.strip().lower():
            return f"Lugar actual: {entry}"
    return f"Lugar actual: {place}"
