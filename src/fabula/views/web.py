"""Vista web: rutas HTTP finas que solo pasan datos entre el navegador y el Controlador."""
import base64
import json
import os
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException
import re

from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from fabula import config
from fabula.controllers.chat import WORLD_CHARS, ChatController
from fabula.controllers.ai_model import AIModelController
from fabula.models.settings import Settings
from fabula.models import condense
from fabula.models.feedback import Feedback
from fabula.ollama_setup import gpu_memory_gb, ram_gb
from fabula import image_setup
from fabula.models.conversation_store import ConversationStore
from fabula.models.api_client import AIClient
from fabula.models.llm_client import OllamaClient
from fabula.models.model_catalog import build_options
from fabula.models import creatures, elements, persona, share, tarot
from fabula.models.narrator_prompt import NARRATOR_PROMPT
from fabula.models.portraits import CloudPainter
from fabula.models.presets import Presets, export, export_folder

STATIC = Path(__file__).parent / "static"

app = FastAPI(title="Fábula")
# no hay login: solo atiende peticiones dirigidas a este ordenador (evita ataques de "DNS rebinding")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.ALLOWED_HOSTS)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
ollama = OllamaClient(config.OLLAMA_URL, None, config.CONTEXT_TOKENS)  # el modelo lo pone AIModelController
client = AIClient(ollama)  # Ollama o, si se elige, una API en internet con la clave del usuario
settings = Settings(config.DATA_DIR / "settings.json")  # preferencias: modelo elegido, clave de la API y tema
ai_model_controller = AIModelController(ollama, settings, gpu_memory_gb(), config.MODEL_OVERRIDE,
                                        build_options(config.MODEL_LIGHT, config.MODEL_POWERFUL), ai=client,
                                        ram_gb=ram_gb())
controller = ChatController(
    client,
    ConversationStore(config.DATA_DIR / "fabula.db", NARRATOR_PROMPT),
    config.CONTEXT_TOKENS,
    config.DATA_DIR / "partidas",
)


def infomaniak_painter() -> CloudPainter | None:
    """Los retratos con Infomaniak, si hay una clave suya guardada (aunque el texto vaya ahora en local)."""
    api = settings.get("api") or {}
    if api.get("provider") == "infomaniak" and api.get("key") and api.get("url"):
        return CloudPainter(api["url"], api["key"], client)  # traduce el aspecto con la IA de texto que haya
    return None


def pick_painter():
    """Quién pinta los retratos. Lo que eligió el jugador («retratos»: local o infomaniak), si se puede; si no ha
    elegido: el motor local si está instalado (gratis y sin salir del ordenador) o Infomaniak si es la IA de texto."""
    local = image_setup.paint if image_setup.available() else None
    choice = settings.get("retratos")
    if choice == "local":
        return local
    if choice == "infomaniak":
        return infomaniak_painter()
    if local:
        return local
    return infomaniak_painter() if client.remote else None


controller.painter = pick_painter()
presets = Presets(config.DATA_DIR / "configuraciones")  # «Guardar como…» / «Cargar» del panel Configuraciones
feedback = Feedback(config.DATA_DIR / "valoraciones.jsonl")  # pulgares por turno y valoración final (feedback.py)


class ModelChoice(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    remove_previous: bool = False
    custom: bool = False  # escrito por el jugador en «Otro modelo»: puede no estar en la lista


class ApiChoice(BaseModel):
    """Una IA en internet: proveedor, dirección (solo para «otro»), clave (vacía: la guardada) y modelo."""
    provider: str = Field(min_length=1, max_length=40)
    url: str = Field(default="", max_length=300)
    key: str = Field(default="", max_length=500)
    model: str = Field(default="", max_length=200)


class Question(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)
    # tras una prueba: lo elegido en un éxito con complicación, y lo que cuenta el jugador en un éxito total
    eleccion: Literal["precio", "retirarse", ""] = ""
    relato: str = Field(default="", max_length=1000)
    forzado: bool = False  # el jugador pulsó «Tirar»: el árbitro prepara la prueba sí o sí
    apertura: bool = False  # parte nueva: el narrador abre la escena siguiente sin acción del jugador


class TrialStart(BaseModel):
    palo: Literal["Espadas", "Bastos", "Copas", "Oros"]
    dificultad: Literal["fácil", "media", "difícil"]
    estorba: bool = False  # una consecuencia le estorba: una carta menos
    percepcion: bool = False  # percibir, buscar o recordar: sin consecuencias, solo cuánto descubre


class TrialChoice(BaseModel):
    eleccion: Literal["precio", "retirarse"]


class DiaryEdit(BaseModel):
    seccion: str
    accion: str
    indice: int = -1
    texto: str = Field("", max_length=400)


class CardPlay(BaseModel):
    carta: str = Field(min_length=1, max_length=40)


class StorySetup(BaseModel):
    """Lo que se elige al empezar una historia."""
    generos: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(default=[], max_length=4)  # tramas
    ambientacion: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(default=[], max_length=3)
    # lo escrito en «¿Otra?» con el máximo ya marcado: no ocupa hueco, matiza lo marcado (world.kinds)
    trama_matiz: str = Field(default="", max_length=40)
    ambientacion_matiz: str = Field(default="", max_length=60)
    registro: Literal["", "neutro", "amable", "drama", "melancolico", "oscuro"] = ""  # el tono (world.REGISTERS); vacío: se deduce
    concepto: str = Field(default="", max_length=condense.LONG)  # la idea de la historia en una frase: el mundo gira en torno a ella
    tono: str = Field(default="", max_length=condense.LONG)  # detalles y estilo, con sus palabras
    intensidad: Literal["suave", "media", "intensa"] = "media"
    fantasia: Literal["ninguna", "contenida", "equilibrada", "desbordante"] = "contenida"
    ritmo: Literal["tranquilo", "equilibrado", "trepidante"] = "equilibrado"  # cuánta tensión y cuánto respiro
    narrador: Literal["clásico", "noir", "bardo", "acogedor", "romántico"] = "clásico"  # NARRATOR_STYLES
    duracion: Literal["corta", "media", "larga"] = "media"  # mini-misiones de la aventura (world.DURATIONS)
    elementos_modo: Literal["tirada"] = "tirada"  # «tirada»: los trae la tirada (elements.py)
    elementos: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(default=[], max_length=16)  # marcados: ocupan un hueco
    ideas: str = Field(default="", max_length=condense.LONG)  # otras ideas del jugador para la historia (escritas a mano)
    elemento_propio: str = Field(default="", max_length=120)  # un elemento que escribe el jugador: ocupa un hueco (elements.OWN)
    criaturas: list[Literal[tuple(creatures.CREATURES)]] = Field(default=[], max_length=8)  # creatures.py: no ocupan hueco
    evitar: str = Field(default="", max_length=300)  # temas que no deben aparecer
    comienzo: Literal["sorpresa", "rutina", "solo", "accion", "grupo", "forastero", "encargo", "regreso", "despertar", "publico"] = "sorpresa"  # starts.py
    libre: Literal["sí", "no"] = "no"  # «sí»: historia libre, sin misiones; los elementos van entrando (libre.py)
    mecanicas: Literal["sí", "no"] = "sí"  # «no»: solo narración, sin pruebas
    obsesion: Literal["nunca", "a veces", "siempre"] = "a veces"  # que alguien se obsesione contigo en secreto
    muerte: Literal["sí", "no"] = "no"  # «sí»: llenar la sexta consecuencia es el final
    imagenes: Literal["sí", "no", "propias"] = "no"  # retratos: «sí», los pinta la IA; «propias», los pone el jugador
    estilo_retratos: str = Field(default="", max_length=120)  # uno de portraits.ART_STYLES o uno escrito; vacío: óleo
    # ideas del jugador para el mundo (opcionales): la IA las respeta y completa lo demás
    situacion: str = Field(default="", max_length=condense.LONG)  # condense.py los resume al crear el mundo
    amenaza_vigente: str = Field(default="", max_length=300)
    amenaza_acecho: str = Field(default="", max_length=300)
    interes: str = Field(default="", max_length=200)  # interés romántico deseado
    interes_pronombres: Literal["", "ella", "él", "elle"] = ""  # vacío: da igual
    romance: Literal["sí", "no"] = "sí"  # «no»: sin interés romántico ni flirteos
    pretendientes: Literal["sí", "no"] = "no"  # «sí»: uno o dos rostros más coquetean contigo (suitors.py)
    pretendientes_quien: str = Field(default="", max_length=200)  # quiénes (opcional; vacío: según la trama)
    # el protagonista se crea después del formulario (paso «Tu personaje») y antes que el mundo
    nombre: str = Field(default="", max_length=60)
    pronombres: Literal["ella", "él", "elle"] = "ella"
    # la tirada de la historia (omens.py): 3, 5 o 10 cartas según la duración, «La Luna, invertida»
    carta_1: str = Field(default="", max_length=60)
    carta_2: str = Field(default="", max_length=60)
    carta_3: str = Field(default="", max_length=60)
    carta_4: str = Field(default="", max_length=60)
    carta_5: str = Field(default="", max_length=60)
    carta_6: str = Field(default="", max_length=60)
    carta_7: str = Field(default="", max_length=60)
    carta_8: str = Field(default="", max_length=60)
    carta_9: str = Field(default="", max_length=60)
    carta_10: str = Field(default="", max_length=60)
    edad: str = Field(default="", max_length=40)  # aproximada («25 a 35 años»): los demás tienden a una parecida
    personalidad: str = Field(default="", max_length=40)  # la carta de su personalidad (persona.py)
    # los dos Definidores y el aspecto (opcionales): los Definidores vacíos los propone la IA; el aspecto, no
    eres: str = Field(default="", max_length=200)
    pesa: str = Field(default="", max_length=200)
    aspecto: str = Field(default="", max_length=400)
    quien: str = Field(default="", max_length=200)  # cómo es, con sus palabras: aspecto, carácter o papel en la trama

    @model_validator(mode="after")
    def _fixed(self):
        """Lo que ya no se elige (Miguel, 7 dic): el arranque se sortea siempre, y en suave el protagonista no muere."""
        if self.comienzo != "sorpresa":  # sin tocar lo no enviado: update_settings solo guarda lo que llega
            self.comienzo = "sorpresa"
        if self.intensidad == "suave" and self.muerte != "no":
            self.muerte = "no"
        return self


class PlayerSheet(BaseModel):
    """Lo que el jugador cambia de su ficha en la vista previa del mundo."""
    puntos: list[Annotated[int, Field(ge=0, le=3)]] = Field(min_length=4, max_length=4)
    # la especialidad de cada aptitud (opcional), en el orden Ingenio, Vigor, Empatía, Saber
    descripciones: list[Annotated[str, Field(max_length=100)]] = Field(min_length=4, max_length=4)
    eres: str = Field(default="", max_length=200)
    pesa: str = Field(default="", max_length=200)
    busca: str = Field(default="", max_length=200)
    aspecto: str = Field(default="", max_length=400)


class Protagonist(BaseModel):
    """El paso «Tu personaje», antes de crear el mundo (Miguel, 9 dic)."""
    nombre: str = Field(min_length=1, max_length=60)
    pronombres: Literal["ella", "él", "elle"]
    quien: str = Field(default="", max_length=200)
    edad: str = Field(default="", max_length=40)
    personalidad: str = Field(default="", max_length=40)  # una carta de los Arcanos Mayores (persona.py)
    criatura: str = Field(default="", max_length=60)  # qué eres: humano (""), una de creatures.CREATURES o escrita


@app.put("/conversations/{conversation_id}/protagonist")
def save_protagonist(conversation_id: int, pc: Protagonist):
    if not controller.save_protagonist(conversation_id, pc.nombre, pc.pronombres, pc.quien, pc.edad,
                                       pc.personalidad, pc.criatura):
        raise HTTPException(404, "Partida no encontrada")
    return {"ok": True}


class StoryCard(BaseModel):
    """La tirada de la historia del formulario: la duración (decide cuántas cartas), las que ya hay y cuál se vuelve
    a tirar (0: todas)."""
    posicion: int = Field(default=0, ge=0, le=10)
    duracion: Literal["", "corta", "media", "larga"] = ""
    elementos: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(default=[], max_length=16)
    elemento_propio: str = Field(default="", max_length=120)  # el elemento escrito por el jugador (elements.OWN)
    tirar: bool = True  # False: no saca cartas, solo pone al día los elementos (al marcar uno)
    intensidad: Literal["", "suave", "media", "intensa"] = ""  # cuántas salen invertidas (omens.REVERSED)
    carta_1: str = Field(default="", max_length=60)
    carta_2: str = Field(default="", max_length=60)
    carta_3: str = Field(default="", max_length=60)
    carta_4: str = Field(default="", max_length=60)
    carta_5: str = Field(default="", max_length=60)
    carta_6: str = Field(default="", max_length=60)
    carta_7: str = Field(default="", max_length=60)
    carta_8: str = Field(default="", max_length=60)
    carta_9: str = Field(default="", max_length=60)
    carta_10: str = Field(default="", max_length=60)


@app.post("/tirada")
def draw_story(card: StoryCard):
    """La tirada de la historia (una carta por mini-misión), en el formulario, antes de crear el mundo."""
    return controller.draw_story(card.model_dump(exclude={"posicion", "tirar"}), card.posicion, card.tirar)


class FormCast(BaseModel):
    """«Echar las cartas»: las opciones del formulario que se sortean con cartas."""
    campos: list[Literal["trama", "ambientacion", "registro", "fantasia"]] = Field(default=[], max_length=4)
    menor: bool = False


@app.post("/cartas")
def cast_form(request: FormCast):
    return {"cartas": controller.cast_form(request.campos, request.menor)}


class Written(BaseModel):
    """Los definidores que el jugador ya ha escrito: la tirada solo saca carta para los vacíos."""
    eres: str = Field(default="", max_length=200)
    pesa: str = Field(default="", max_length=200)
    busca: str = Field(default="", max_length=200)


@app.post("/conversations/{conversation_id}/definidores")
def roll_definers(conversation_id: int, written: Written):
    """«Tirar cartas»: quién es tu personaje, a partir de una tirada de dos cartas."""
    try:
        result = controller.roll_definers(conversation_id, written.model_dump())
    except OSError as e:
        raise HTTPException(503, f"La IA no responde: {e}")
    if result is None:
        raise HTTPException(404, "Partida no encontrada o sin mundo")
    return result


@app.post("/conversations/{conversation_id}/descripcion")
def describe_protagonist(conversation_id: int):
    """«Proponer descripción»: el aspecto del protagonista, escrito por la IA según el mundo y su ficha."""
    try:
        text = controller.describe_protagonist(conversation_id)
    except OSError as e:
        raise HTTPException(503, f"La IA no responde: {e}")
    if text is None:
        raise HTTPException(404, "Partida no encontrada o sin mundo")
    return {"descripcion": text}


class ConceptRequest(BaseModel):
    """Lo marcado en el formulario, para sugerir ideas de partida que encajen."""
    generos: list[Annotated[str, Field(max_length=40)]] = Field(default=[], max_length=4)
    ambientacion: list[Annotated[str, Field(max_length=60)]] = Field(default=[], max_length=3)
    registro: str = Field(default="", max_length=20)
    narrador: str = Field(default="", max_length=20)
    tono: str = Field(default="", max_length=condense.LONG)


@app.post("/conceptos")
def suggest_concepts(request: ConceptRequest):
    """El botón «Sugerir ideas»: cada vez, otras ideas de partida."""
    try:
        return {"ideas": controller.suggest_concepts(request.model_dump())}
    except OSError as e:
        raise HTTPException(503, f"La IA no responde: {e}")


class NameRequest(BaseModel):
    """Lo elegido en el formulario hasta ahora, para sugerir nombres que encajen."""
    generos: list[Annotated[str, Field(max_length=40)]] = Field(default=[], max_length=4)
    ambientacion: list[Annotated[str, Field(max_length=60)]] = Field(default=[], max_length=3)
    tono: str = Field(default="", max_length=condense.LONG)
    pronombres: Literal["ella", "él", "elle"] = "ella"
    partida: int | None = None  # con mundo ya creado, los nombres siguen su estilo


@app.post("/nombres")
def suggest_names(request: NameRequest):
    """El botón «Sugerir nombres»: cada vez, otros nombres para el protagonista."""
    try:
        return {"nombres": controller.suggest_names(request.model_dump(exclude={"partida"}), request.partida)}
    except OSError as e:
        raise HTTPException(503, f"La IA no responde: {e}")


@app.put("/conversations/{conversation_id}/story")
def start_story(conversation_id: int, setup: StorySetup):
    if not controller.start_story(conversation_id, setup.model_dump()):
        raise HTTPException(404, "Partida no encontrada")
    return {"ok": True}


@app.put("/conversations/{conversation_id}/ajustes")
def update_settings(conversation_id: int, setup: StorySetup):
    """Cambios que no tocan el mundo (narrador, retratos…), desde el formulario o en mitad de la partida
    (pestaña «Narrador» de las fichas): solo cambia lo que se manda; lo demás se queda como estaba."""
    if not controller.update_settings(conversation_id, setup.model_dump(exclude_unset=True)):
        raise HTTPException(404, "Partida no encontrada")
    return {"ok": True, "ajustes": controller.voice_settings(conversation_id)}


@app.get("/conversations/{conversation_id}/player")
def player_sheet(conversation_id: int):
    """«Tu personaje», antes que el mundo: tus aptitudes, tus dos frases y tu aspecto."""
    sheet = controller.player_sheet(conversation_id)
    if sheet is None:
        raise HTTPException(404, "Partida no encontrada")
    return sheet


@app.put("/conversations/{conversation_id}/player")
def save_player(conversation_id: int, sheet: PlayerSheet):
    """Guarda los cambios a la ficha del protagonista (aptitudes y Definidores) antes de empezar."""
    if sum(sheet.puntos) != 4:
        raise HTTPException(422, "Las aptitudes deben sumar 4 puntos")
    if not controller.save_player(conversation_id, sheet.puntos, sheet.descripciones,
                                  {k: getattr(sheet, k) for k in ("eres", "pesa", "busca", "aspecto")}):
        raise HTTPException(404, "Partida no encontrada o sin mundo")
    return {"ok": True}


PresetName = Annotated[str, Field(min_length=1, max_length=60)]


@app.get("/configuraciones")
def list_presets():
    """Los nombres de las configuraciones guardadas."""
    return {"nombres": presets.names()}


class ShareMessage(BaseModel):
    rol: Literal["user", "assistant", "note", "tarot", "thought"]
    texto: str = Field(max_length=20000)


class ShareBody(BaseModel):
    mensajes: list[ShareMessage] = Field(min_length=1, max_length=2000)
    titulo: str = Field(default="", max_length=120)
    guardar: bool = True  # False: solo el texto, para copiarlo


@app.post("/conversations/{conversation_id}/compartir")
def share_story(conversation_id: int, body: ShareBody):
    """«Compartir»: los mensajes elegidos (un turno, una escena o toda la partida) en una página HTML con los
    retratos de quien sale, en Descargas, y el Explorador la enseña marcada. También devuelve el texto plano."""
    conversation = controller.get(conversation_id)
    if conversation is None:
        raise HTTPException(404, "Partida no encontrada")
    hero, world, portraits = controller.share_info(conversation_id)
    messages = [m.model_dump() for m in body.mensajes]
    if not body.guardar:
        return {"texto": share.plain(messages, hero)}
    title = body.titulo.strip() or conversation.title
    subtitle = " · ".join(filter(None, [hero, world]))
    path = share.free_name(export_folder(), f"Fábula - {title}", ".html")
    path.write_text(share.page(title, subtitle, messages, portraits, hero), encoding="utf-8")
    if hasattr(os, "startfile"):  # solo Windows: abre el Explorador con el fichero marcado
        import subprocess
        subprocess.Popen(["explorer", "/select,", str(path)])
    return {"ruta": str(path), "texto": share.plain(messages, hero)}


class PresetExport(BaseModel):
    nombre: str = Field(default="", max_length=60)
    datos: dict


@app.get("/conversations/{conversation_id}/configuracion")
def game_preset(conversation_id: int):
    """La configuración de una partida ya empezada (Miguel, 8 dic: «para poder recrearlas»): lo elegido en el
    formulario, con su tirada, y el personaje tal como empezó. La página lo guarda como una configuración más.
    Sin el mundo escrito ni sus secretos: al recrearla, el mundo se vuelve a crear con las mismas cartas."""
    setup = controller.story(conversation_id).load_setup()
    if not setup:
        raise HTTPException(404, "Partida no encontrada o sin historia")
    from fabula.models.world import aptitudes, definers, player_aptitudes
    sheet = aptitudes(setup.get("mundo")) or aptitudes({"aptitudes": player_aptitudes(setup)})
    player = {"nombre": setup.get("nombre", ""), "pronombres": setup.get("pronombres", ""), "quien": setup.get("quien", ""),
              "personalidad": setup.get("personalidad", ""), "aspecto": setup.get("aspecto", ""), **definers(setup),
              "descripciones": [a["descripcion"] for a in sheet]}
    if sum(a["puntos"] for a in sheet) == 4:  # con puntos ganados jugando ya no cabe en el reparto inicial de 4
        player["puntos"] = [a["puntos"] for a in sheet]
    story = {k: v for k, v in setup.items() if k not in ("mundo", "papeles") and k not in ("nombre", "pronombres", "quien",
                                                                                         "personalidad", "aspecto", "eres", "pesa", "aptitudes")}
    for key in condense.SHORT:  # lo que escribiste, entero (condense.py): al recrearla se vuelve a resumir
        if whole := story.pop(key + condense.FULL, ""):
            story[key] = whole
    return {"titulo": controller.get(conversation_id).title if controller.get(conversation_id) else "",
            "historia": story, "personaje": player}


@app.post("/configuraciones/exportar")
def export_preset(body: PresetExport):
    """«Exportar» de la barra de arriba: deja la configuración en un fichero (en Descargas) y lo enseña en el
    Explorador. La ventana de la app no descarga ficheros por sí sola, por eso lo escribe el servidor."""
    try:
        path = export(body.nombre, body.datos, export_folder())
    except ValueError as err:
        raise HTTPException(422, str(err))
    if hasattr(os, "startfile"):  # solo Windows: abre el Explorador con el fichero marcado
        import subprocess
        subprocess.Popen(["explorer", "/select,", str(path)])
    return {"ruta": str(path)}


@app.get("/configuraciones/{name}")
def load_preset(name: PresetName):
    try:
        data = presets.load(name)
    except ValueError as err:
        raise HTTPException(422, str(err))
    if data is None:
        raise HTTPException(404, "Configuración no encontrada")
    return data


@app.put("/configuraciones/{name}")
def save_preset(name: PresetName, data: dict):
    try:
        presets.save(name, data)
    except ValueError as err:
        raise HTTPException(422, str(err))
    return {"ok": True}


@app.delete("/configuraciones/{name}")
def delete_preset(name: PresetName):
    try:
        found = presets.delete(name)
    except ValueError as err:
        raise HTTPException(422, str(err))
    if not found:
        raise HTTPException(404, "Configuración no encontrada")
    return {"ok": True}


@app.post("/conversations/{conversation_id}/world")
def create_world(conversation_id: int):
    """Genera (o vuelve a generar, con «Otro mundo») el mundo de la historia."""
    result = controller.create_world(conversation_id)
    if result is None:
        raise HTTPException(404, "Partida no encontrada o sin historia elegida")
    return result


@app.post("/conversations/{conversation_id}/base")
def prepare_base(conversation_id: int):
    """El primer repaso, antes de «Tu personaje»: la idea central, el nombre del mundo y su estilo de nombres."""
    result = controller.prepare_base(conversation_id)
    if result is None:
        raise HTTPException(404, "Partida no encontrada o sin historia elegida")
    return result


@app.get("/conversations/{conversation_id}/base")
def base_view(conversation_id: int):
    """La base ya hecha ({"nombre", "para_ti"}, o {} si no hay)."""
    return {"base": controller.base_view(conversation_id)}


@app.get("/conversations/{conversation_id}/world/progress")
def world_progress(conversation_id: int):
    """Cuánto lleva escrito el mundo que se está creando: {"caracteres", "esperados"} (caracteres null si no se crea)
    y, antes del mundo, la trama libre que la IA está inventando: {"trama"} (null si no hay)."""
    return {"caracteres": controller.world_status(conversation_id), "esperados": WORLD_CHARS,
            "trama": controller.plot_status(conversation_id)}


@app.get("/")
def index():
    # tema y tamaño de texto elegidos se ponen ya en la página que se sirve: así no hay parpadeo al arrancar
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    attrs = ""
    theme = {"claro": "light", "oscuro": "dark"}.get(settings.get("tema"))
    if theme:
        attrs += f' data-theme="{theme}"'
    if settings.get("letra") in FONTS:
        attrs += f' data-font="{settings.get("letra")}"'
    if settings.get("interlineado") in LEADINGS:
        attrs += f' data-leading="{settings.get("interlineado")}"'
    size = settings.get("texto")
    if isinstance(size, (int, float)) and TEXT_MIN <= size <= TEXT_MAX:
        attrs += f' style="--fs: {size}"'
    if settings.get("lateral") == "oculta":
        attrs += ' data-side="hidden"'
    html = html.replace("{/*elementos*/}", json.dumps(elements.NAMES, ensure_ascii=False), 1)  # una sola lista
    html = html.replace("[/*personajes*/]", json.dumps(list(elements.CHARACTERS)), 1)  # los de personaje, aparte
    html = html.replace("{/*criaturas*/}", json.dumps(creatures.NAMES, ensure_ascii=False), 1)
    html = html.replace("{/*tarot*/}", json.dumps(tarot.glossary(), ensure_ascii=False), 1)
    html = html.replace("[/*personalidades*/]", json.dumps(persona.options(), ensure_ascii=False), 1)
    for name in ("fabula.css", "fabula.js"):  # con su fecha: tras actualizar, la ventana no se queda con el viejo
        html = html.replace(f"/static/{name}", f"/static/{name}?v={int((STATIC / name).stat().st_mtime)}", 1)
    return HTMLResponse(html.replace('<html lang="es">', f'<html lang="es"{attrs}>', 1))


TEXT_MIN, TEXT_MAX = 0.85, 3.0  # tamaño del texto: del 85 % al triple
FONTS = ("libro", "clasica", "sencilla", "dislexia")  # letra del relato («dislexia» va en toda la página)
LEADINGS = ("compacto", "normal", "amplio")  # espacio entre líneas del relato


class Preferences(BaseModel):
    """Preferencias de la página. Se guardan en Fábula porque la ventana de escritorio no conserva
    lo que guarda la página entre arranques."""
    tema: Literal["claro", "oscuro"] | None = None
    texto: float | None = Field(default=None, ge=TEXT_MIN, le=TEXT_MAX)
    lateral: Literal["visible", "oculta"] | None = None  # la barra lateral de partidas
    letra: Literal[FONTS] | None = None
    interlineado: Literal[LEADINGS] | None = None


@app.put("/preferences")
def save_preferences(prefs: Preferences):
    for key, value in prefs.model_dump(exclude_none=True).items():
        settings.set(key, value)
    return {"ok": True}


@app.get("/model")
def model_status():
    return ai_model_controller.status()


@app.post("/model")
def choose_model(choice: ModelChoice):
    def lines():
        for event in ai_model_controller.choose(choice.id, choice.remove_previous, choice.custom):
            yield json.dumps(event, ensure_ascii=False) + "\n"
        controller.painter = pick_painter()  # con un modelo local, los retratos ya no van a Infomaniak
    return StreamingResponse(lines(), media_type="application/x-ndjson")  # un JSON por línea: el progreso


@app.post("/model/api/models")
def api_models(choice: ApiChoice):
    return ai_model_controller.api_models(choice.provider, choice.url, choice.key)


@app.post("/model/api")
def use_api(choice: ApiChoice):
    result = ai_model_controller.use_api(choice.provider, choice.url, choice.key, choice.model)
    controller.painter = pick_painter()
    return result


@app.get("/conversations")
def list_conversations():
    return controller.list_conversations()


@app.post("/conversations")
def create_conversation():
    conversation = controller.create()
    return {"id": conversation.id, "title": conversation.title}


@app.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: int):
    conversation = controller.get(conversation_id)
    if conversation is None:
        raise HTTPException(404, "Partida no encontrada")
    return {"id": conversation.id, "title": conversation.title, "mecanicas": controller.has_mechanics(conversation_id),
            "influencia": controller.story(conversation_id).load_state().get("influencia", []),
            "objetivo": (controller.sheets(conversation_id) or {}).get("objetivo", ""),
            "objetivo_pendiente": bool((controller.sheets(conversation_id) or {}).get("objetivo_pendiente")),
            "consecuencias": ((controller.sheets(conversation_id) or {}).get("protagonista") or {}).get("consecuencias", []),
            "terminada": bool(controller.story(conversation_id).load_state().get("terminada")),
            "fin_aventura": bool((controller.sheets(conversation_id) or {}).get("fin_aventura")),
            "reloj": (controller.sheets(conversation_id) or {}).get("reloj"),
            "progreso": (controller.sheets(conversation_id) or {}).get("progreso"),
            "imagenes": controller.wants_portraits(conversation_id),
            "pista": controller.hint_ready(conversation_id),
            "mision": controller.mission(conversation_id),
            "libre": bool((controller.sheets(conversation_id) or {}).get("libre")),
            "mejora": controller.improvement(conversation_id),
            "atasco": controller.stuck(conversation_id),
            "messages": [{"role": m.role, "content": m.content} for m in conversation.messages]}


class Improvement(BaseModel):
    palo: str


@app.post("/conversations/{conversation_id}/mejora")
def improve(conversation_id: int, body: Improvement):
    """Pone el punto de ficha ganado al cumplir una misión en la aptitud elegida."""
    result = controller.improve(conversation_id, body.palo)
    if result is None:
        raise HTTPException(409, "No hay mejora pendiente o esa aptitud ya está al máximo")
    return result


class StuckChoice(BaseModel):
    seguir: bool


@app.post("/conversations/{conversation_id}/atasco")
def stuck_choice(conversation_id: int, body: StuckChoice):
    """La misión lleva varios turnos sin avanzar: seguir con ella o dejarla atrás (queda pendiente)."""
    result = controller.stuck_choice(conversation_id, body.seguir)
    if result is None:
        raise HTTPException(409, "No hay ninguna misión atascada")
    return result


class TurnRating(BaseModel):
    turno: int = Field(ge=1, le=100_000)  # el n.º de narración de la partida, desde 1
    voto: Literal["+", "-", ""]  # «» quita el voto
    nota: str = Field(default="", max_length=500)


class GameRating(BaseModel):
    estrellas: int = Field(ge=1, le=5)
    comentario: str = Field(default="", max_length=1000)


def _rating_context(conversation_id: int, turn: int = 0) -> dict:
    """Lo que se guarda junto a una valoración para compararla después: título, modelo y el principio del turno."""
    conversation = controller.get(conversation_id)
    if conversation is None:
        raise HTTPException(404, "Partida no encontrada")
    told = [m.content for m in conversation.messages if m.role == "assistant"]
    extra = {"titulo": conversation.title, "modelo": client.model or ""}
    if turn:
        extra["texto"] = " ".join(told[turn - 1].split())[:200] if turn <= len(told) else ""
    else:
        extra["turnos"] = len(told)
    return extra


@app.get("/conversations/{conversation_id}/valoraciones")
def ratings(conversation_id: int):
    return feedback.of(conversation_id)


@app.post("/conversations/{conversation_id}/valoracion")
def rate_turn(conversation_id: int, r: TurnRating):
    feedback.rate_turn(conversation_id, r.turno, r.voto, r.nota, **_rating_context(conversation_id, r.turno))
    return {"ok": True}


@app.post("/conversations/{conversation_id}/valoracion-final")
def rate_game(conversation_id: int, r: GameRating):
    feedback.rate_game(conversation_id, r.estrellas, r.comentario, **_rating_context(conversation_id))
    return {"ok": True}


@app.post("/conversations/{conversation_id}/pista")
def hint(conversation_id: int):
    """«Pedir pista»: una pista corta para avanzar, sin gastar turno."""
    result = controller.hint(conversation_id)
    if result is None:
        raise HTTPException(404, "Partida no encontrada")
    return result


@app.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int):
    if not controller.delete(conversation_id):
        raise HTTPException(404, "Partida no encontrada")
    return {"ok": True}


@app.delete("/conversations")
def delete_all_conversations():
    controller.delete_all()
    return {"ok": True}


@app.delete("/conversations/{conversation_id}/messages")
def clear_conversation(conversation_id: int):
    if not controller.clear(conversation_id):
        raise HTTPException(404, "Partida no encontrada")
    # con mundo, la partida vuelve al prólogo y la página la empieza otra vez; sin él, vuelve al creador
    return {"ok": True, "mundo": controller.has_world(conversation_id)}


@app.post("/conversations/{conversation_id}/chat")
def chat(conversation_id: int, q: Question):
    stream = controller.send(conversation_id, q.text, q.eleccion, q.relato, q.apertura)
    if stream is None:
        raise HTTPException(404, "Partida no encontrada")
    return StreamingResponse(stream, media_type="text/plain; charset=utf-8")


@app.post("/conversations/{conversation_id}/judge")
def judge(conversation_id: int, q: Question):
    """El árbitro: ¿tiene riesgo lo que intenta el jugador? Con qué aptitud y cómo de difícil."""
    result = controller.judge(conversation_id, q.text, q.forzado)
    if result is None:
        raise HTTPException(404, "Partida no encontrada")
    return result


@app.post("/conversations/{conversation_id}/prejudge")
def prejudge(conversation_id: int, q: Question):
    """El árbitro adelantado: mira la jugada que hay escrita mientras el jugador deja de teclear (no toca la partida)."""
    return {"ok": controller.prejudge(conversation_id, q.text)}


@app.post("/conversations/{conversation_id}/trial")
def start_trial(conversation_id: int, t: TrialStart):
    result = controller.start_trial(conversation_id, t.palo, t.dificultad, t.estorba, t.percepcion)
    if result is None:
        raise HTTPException(404, "Partida no encontrada")
    return result


@app.post("/conversations/{conversation_id}/trial/play")
def play_card(conversation_id: int, play: CardPlay):
    result = controller.play_card(conversation_id, play.carta)
    if result is None:
        raise HTTPException(409, "No hay ninguna prueba pendiente con esa carta")
    return result


@app.post("/conversations/{conversation_id}/trial/choice")
def choose(conversation_id: int, c: TrialChoice):
    """Tras un éxito con complicación: conseguirlo a un precio (deja una consecuencia leve) o retirarse."""
    result = controller.choose(conversation_id, c.eleccion)
    if result is None:
        raise HTTPException(409, "No hay ninguna prueba que esté esperando esa elección")
    return result


@app.post("/conversations/{conversation_id}/diario")
def edit_diary(conversation_id: int, edit: DiaryEdit):
    """El Diario: fijar, corregir, archivar o recuperar lo que la partida recuerda. Devuelve el Diario nuevo."""
    result = controller.diary_action(conversation_id, edit.seccion, edit.indice, edit.accion, edit.texto)
    if result is None:
        raise HTTPException(409, "No se pudo hacer ese cambio en el Diario")
    return result


class NarratorNote(BaseModel):
    texto: str = Field(..., min_length=1, max_length=400)


@app.post("/conversations/{conversation_id}/nota")
def narrator_note(conversation_id: int, note: NarratorNote):
    """«Nota al narrador»: corrige algo que se le ha ido a la historia (queda fijado y arregla el último turno)."""
    result = controller.note(conversation_id, note.texto)
    if result is None:
        raise HTTPException(404, "Partida no encontrada")
    return result


@app.post("/conversations/{conversation_id}/ending")
def end_story(conversation_id: int):
    """Tras el clímax, «Terminar aquí»: el siguiente turno es el epílogo."""
    if not controller.end_story(conversation_id):
        raise HTTPException(409, "La aventura aún no ha terminado")
    return {"ok": True}


@app.post("/conversations/{conversation_id}/cerrar")
def close_story(conversation_id: int):
    """Modo libre, «Cerrar la historia»: desenlace y clímax con lo que más pesa, y luego el epílogo."""
    if not controller.close_story(conversation_id):
        raise HTTPException(409, "Esta historia no se puede cerrar ahora")
    return {"ok": True}


@app.post("/conversations/{conversation_id}/next")
def next_adventure(conversation_id: int):
    """Tras el clímax, «Otra aventura» en el mismo mundo y con los mismos personajes."""
    result = controller.next_adventure(conversation_id)
    if result is None:
        raise HTTPException(409, "La aventura aún no ha terminado")
    return result


@app.get("/imagenes")
def images_status():
    """Si se pueden pintar retratos, con qué (motor local o Infomaniak) y cuánto ocupa descargar el motor."""
    return {"disponible": controller.painter is not None, "tamano_gb": image_setup.DOWNLOAD_GB,
            "nube": isinstance(controller.painter, CloudPainter),  # ahora pinta Infomaniak
            "infomaniak": infomaniak_painter() is not None}        # se puede elegir Infomaniak


class PortraitEngine(BaseModel):
    motor: Literal["local", "infomaniak"]


@app.post("/imagenes/motor")
def choose_portrait_engine(choice: PortraitEngine):
    """El jugador elige quién pinta los retratos; Fábula lo recuerda."""
    settings.set("retratos", choice.motor)
    controller.painter = pick_painter()
    return images_status()


@app.post("/imagenes")
def install_images():
    """Descarga el motor de imágenes (lo pide el jugador desde el formulario). Un JSON por línea: el progreso."""
    def events():
        for event in image_setup.install():
            if event.get("done"):
                controller.painter = pick_painter()  # desde ya, sin reiniciar Fábula
            yield json.dumps(event, ensure_ascii=False) + "\n"
    return StreamingResponse(events(), media_type="application/x-ndjson")


@app.delete("/imagenes")
def remove_images():
    """Borra el motor de imágenes y sus modelos. Los retratos ya pintados se quedan en cada partida."""
    controller.painter = None
    try:
        image_setup.remove()
    except OSError as e:  # p. ej. si está pintando: Windows no deja borrar lo que está en uso
        raise HTTPException(409, f"No se pudo borrar el motor de imágenes: {e}")
    finally:
        controller.painter = pick_painter()  # si la IA es Infomaniak, los retratos siguen con ella
    return {"ok": True}


@app.post("/conversations/{conversation_id}/retratos")
def paint_portraits(conversation_id: int):
    """Pinta los retratos que falten. Tarda: unos 30 s en arrancar el motor y unos 8 s por retrato."""
    result = controller.paint_portraits(conversation_id)
    if result is None:
        raise HTTPException(404, "Partida no encontrada")
    return result


class RepaintRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)


class OwnPortrait(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)
    imagen: str = Field(min_length=10, max_length=12_000_000)  # en base64 (con o sin «data:image/…;base64,»)


@app.post("/conversations/{conversation_id}/retratos/propio")
def own_portrait(conversation_id: int, r: OwnPortrait):
    """Pone como retrato una imagen del jugador (de internet o dibujada por él)."""
    try:
        image = base64.b64decode(r.imagen.partition("base64,")[2] or r.imagen, validate=True)
    except ValueError:
        raise HTTPException(422, "La imagen no llegó bien")
    result = controller.set_portrait(conversation_id, r.nombre, image)
    if result is None:
        raise HTTPException(404, "Personaje no encontrado")
    return result


@app.post("/conversations/{conversation_id}/retratos/repintar")
def repaint_portrait(conversation_id: int, r: RepaintRequest):
    """Vuelve a pintar el retrato de un personaje con otra semilla."""
    result = controller.repaint_portrait(conversation_id, r.nombre)
    if result is None:
        raise HTTPException(404, "Personaje no encontrado o partida sin retratos")
    return result


@app.get("/conversations/{conversation_id}/retratos/{filename}")
def portrait(conversation_id: int, filename: str):
    path = controller.portrait_file(conversation_id, filename) if re.fullmatch(r"[a-z0-9-]+\.png", filename) else None
    if path is None:
        raise HTTPException(404, "Retrato no encontrado")
    return FileResponse(path, media_type="image/png")


@app.post("/conversations/{conversation_id}/analyze")
def analyze_turn(conversation_id: int):
    """Paso 2 del turno: el analista lee lo narrado y se actualizan las fichas."""
    result = controller.analyze_last(conversation_id)
    if result is None:
        raise HTTPException(404, "Partida no encontrada")
    return result


@app.post("/conversations/{conversation_id}/tejer")
def weave_story(conversation_id: int):
    """La pausa entre partes: la IA repasa toda la memoria y planea lo que viene."""
    result = controller.weave(conversation_id)
    if result is None:
        raise HTTPException(404, "Partida no encontrada")
    return result


@app.get("/conversations/{conversation_id}/estructura")
def get_structure(conversation_id: int):
    """La estructura de la historia, para depurar (spoilers)."""
    result = controller.structure(conversation_id)
    if result is None:
        raise HTTPException(404, "Partida sin mundo")
    return result


@app.get("/conversations/{conversation_id}/sheets")
def get_sheets(conversation_id: int, spoilers: bool = False):
    """Fichas de la partida para el panel lateral (personajes, mundo, historia)."""
    result = controller.sheets(conversation_id, spoilers)
    if result is None:
        raise HTTPException(404, "Partida no encontrada")
    return result | {"ajustes": controller.voice_settings(conversation_id), "consumo": controller.usage(conversation_id)}


@app.post("/conversations/{conversation_id}/folder")
def open_story_folder(conversation_id: int):
    """Abre en el Explorador la carpeta con las fichas de la partida, para leerlas o editarlas."""
    if not hasattr(os, "startfile"):  # ponytail: solo Windows (app de escritorio); en Docker no hay Explorador
        raise HTTPException(501, "Solo disponible en la aplicación de Windows")
    folder = controller.story(conversation_id).folder
    folder.mkdir(parents=True, exist_ok=True)
    os.startfile(folder)
    return {"ok": True}
