"""Clientes de IA falsos y datos de partida comunes a los tests: no necesitan Ollama ni internet.
Cada test los importa de aquí (antes vivían en test_chat.py y otros archivos los sacaban de allí)."""
from fabula.controllers.chat import ChatController
from fabula.models.conversation_store import ConversationStore


class FakeClient:
    """Sustituye a OllamaClient: no necesita Ollama encendido. Guarda lo que recibió."""
    model = "fake:7b"


    def __init__(self):
        self.received = None

    def stream_chat(self, messages):
        self.received = messages
        yield from ["ho", "la"]


class BrokenClient:
    model = "fake:7b"

    def stream_chat(self, messages):
        raise OSError("connection refused")
        yield  # convierte la función en generador


def make(tmp_path, client=None):
    store = ConversationStore(tmp_path / "test.db", "eres un narrador")
    return ChatController(client or FakeClient(), store, max_context_tokens=8192, stories_dir=tmp_path / "partidas"), store


class StoryClient(FakeClient):
    """Narra siempre lo mismo y devuelve, turno a turno, los análisis indicados."""

    def __init__(self, analyses):
        super().__init__()
        self.analyses = list(analyses)
        self.analyst_calls = []

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        self.analyst_calls.append(messages[0].content)
        return self.analyses.pop(0)


def analysis(presentes=(), pensamiento=("=", ""), cronica=""):
    return {"presentes": list(presentes),
            "pensamiento": {"tono": pensamiento[0], "texto": pensamiento[1]}, "cronica": cronica}


MIRA = {"nombre": "Mira", "quien": "posadera de El Cuervo", "quiere": "marcharse al sur"}


def scene_of(client) -> str:
    """La escena del último turno, aunque detrás vaya una pauta del turno (viaje, objetivo nuevo) antes de la voz."""
    return next(m.content for m in reversed(client.received) if m.role == "system" and "Paso de la aventura" in m.content)


def play(controller, conv_id, text):
    "".join(controller.send(conv_id, text))
    return controller.analyze_last(conv_id)


ARIA = {"concepto": "", "ideas": "", "edad": "", "personalidad": "", "criaturas": [], "criatura": "", "def_mios": "", "carta_acto1": "", "carta_acto2": "", "carta_acto3": "",
        **{f"carta_{i}": "" for i in range(1, 11)}, "generos": ["Fantasía oscura", "Dark romance"], "tono": "lento y opresivo", "intensidad": "intensa",
        "evitar": "arañas", "mecanicas": "sí", "libre": "", "obsesion": "nunca", "fantasia": "contenida", "situacion": "", "amenaza_vigente": "", "amenaza_acecho": "", "interes": "", "interes_pronombres": "", "romance": "sí", "pretendientes": "", "pretendientes_quien": "", "muerte": "no", "imagenes": "no", "trama": [], "ritmo": "equilibrado", "narrador": "clásico", "prosa": "equilibrada", "duracion": "media", "elementos_modo": "", "elementos": [], "elemento_propio": "",
        "ambientacion": [], "registro": "", "tramas_libres": {},
        "nombre": "Aria", "pronombres": "ella", "eres": "ladrona que huye de su gremio", "pesa": "", "buscas": "",
        "aspecto": "pelo rapado", "quien": "", "estilo_retratos": ""}


WORLD_JSON = {
    "nombre": "Brumagris",
    "situacion": "Un valle donde la niebla guarda las voces de los muertos. Nadie habla alto de noche.",
    "amenaza_vigente": "La niebla avanza cada noche hacia el pueblo.",
    "amenaza_acecho": "Los muertos de la niebla están a punto de recordar sus nombres.",
    "estilo_nombres": "Nombres cortos y ásperos: Orsk, Nela, Bram, Tieva.",
    "rostro_aprovecha": {"nombre": "Orsk", "pronombres": "él", "quien": "contrabandista de faroles", "quiere": "vender luz cara",
                         "oculta": "alimenta la niebla"},
    "rostro_acecho": {"nombre": "Tieva", "pronombres": "ella", "quien": "médium joven", "quiere": "hablar con su madre muerta",
                      "oculta": "conoce el nombre de todos"},
    "rostro_cambia": {"nombre": "Bram", "quien": "campanero viejo", "quiere": "despejar el valle",
                      "habla": "llano y pausado, frases cortas",
                      "oculta": "tiene miedo"},
    "interes_romantico": {"nombre": "Nela", "quien": "cazadora de ecos", "quiere": "vengar a su hermano",
                          "oculta": "trabaja para Orsk", "choque": "cree que la protagonista mató a su hermano"},
    "arranque": {"objetivo": "conseguir aceite para el farol de casa", "motivo": "sin luz la niebla entra",
                 "ubicacion": "el pueblo de Grisal"},
    "mision": {"descripcion": "Encender la vieja campana del valle", "rostro": "Bram"},
    "localizaciones": [{"nombre": "El Muelle Mudo", "descripcion": "tablones húmedos y faroles apagados",
                        "objetivo": "recoger aceite"},
                       {"nombre": "La Abadía", "descripcion": "campanas sin badajo", "objetivo": "encontrar el badajo"},
                       {"nombre": "La Abadía", "descripcion": "repetida"}, "basura"],
    "secreto": "La protagonista ya murió una vez.",
}


class WorldClient(StoryClient):
    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "ya están usados o prohibidos" in messages[0].content:
            return {"nombres": []}  # renombrado: sin propuestas, el mundo se queda como estaba
        if "pero no se ve" in messages[0].content:  # respect_mix: sin cambios, el mundo se queda como estaba
            return {}
        if "Diseñas el mundo" in messages[0].content:
            self.world_temperature = temperature
            self.world_prompt = messages[0].content
            self.world_schema = schema
            return WORLD_JSON
        return super().chat_json(messages, schema, temperature, max_tokens)


class FreePlotClient(WorldClient):
    """Como WorldClient, pero además inventa la plantilla de una trama libre (con un rol que no vale)."""
    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "Diseñas la plantilla de trama" in messages[0].content:
            self.plot_prompt = messages[0].content
            self.inventing = dict(self.controller.inventing)  # lo que vería la página mientras tanto
            return {"motor": "ajustar cuentas con quien te lo quitó todo", "pasos": ["La herida", "El plan", "El precio"],
                    "titulos": {"amenaza_vigente": "La deuda de sangre"},
                    "roles": {"rostro_aprovecha": "es tu interés romántico"}}
        return super().chat_json(messages, schema, temperature, max_tokens)


NEXT_JSON = {
    "cambio": "La campana suena de nuevo y la niebla se ha retirado al pantano.",
    "situacion": "El valle respira, pero el pantano crece.", "amenaza_vigente": "Los pantaneros cobran peaje.",
    "amenaza_acecho": "El pantano llegará al pueblo en otoño.",
    "rostro_aprovecha": {"nombre": "Orsk", "pronombres": "él", "quien": "contrabandista de faroles", "aparenta": "arrepentido",
                         "quiere": "cobrar el peaje", "oculta": "sigue alimentando la niebla"},
    "rostro_acecho": {"nombre": "Ilda", "quien": "barquera nueva", "aparenta": "servicial", "quiere": "el pantano",
                      "oculta": "es pantanera"},
    "rostro_cambia": {"nombre": "Bram", "quien": "campanero viejo", "aparenta": "tranquilo", "quiere": "drenar",
                      "oculta": "tiene miedo"},
    "arranque": {"objetivo": "hablar con los pantaneros", "motivo": "el peaje", "ubicacion": "el embarcadero"},
    "mision": {"descripcion": "Negociar el fin del peaje", "rostro": "Ilda"},
    "localizaciones": [{"nombre": "El Embarcadero", "descripcion": "tablas podridas", "objetivo": "encontrar a Ilda"},
                       {"nombre": "La Isla Baja", "descripcion": "juncos", "objetivo": "hablar con los pantaneros"}],
    "secreto": "El pantano es la niebla.", "resumen": "Te enfrentas a Orsk, cuyos planes provocarán la ruina.",
    "lecturas": {},
}


class NextClient(WorldClient):
    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "Continúas una historia" in messages[0].content:
            self.next_prompt = messages[0].content
            return NEXT_JSON
        return super().chat_json(messages, schema, temperature, max_tokens)


class NamesClient(FakeClient):
    def __init__(self, names):
        super().__init__()
        self.names, self.prompts = names, []

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        self.prompts.append(messages[0].content)
        return {"nombres": self.names}
