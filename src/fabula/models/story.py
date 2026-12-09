"""La carpeta de una partida:

    partidas/<id>/
        historia.md       tipo de historia, protagonista y mundo (se pueden editar a mano)
        personajes/*.md   una ficha por personaje (ver characters.py)
        cronica.md        lo importante que ha pasado, una línea por momento
        resumen.md        resumen de los turnos antiguos (lo que el narrador ya no recibe entero)
        aventura.md       registro por actos y misiones: qué pasó en cada paso de cada aventura
        estado.json       lo que Python necesita recordar entre turnos (no hace falta tocarlo)
        trama.json        las tramas libres que inventó la IA (ver plots.py), si las hay
        hilos.md          lo que ha quedado pendiente en la historia (ver threads.py)
        diario.md         lo que el jugador fija o archiva en el Diario (ver memory.py)

historia.md se lee por secciones, porque «Nombre:» aparece en el protagonista y en el mundo:

    # Historia
    Géneros: Venganza, Romance
    Ambientación: Pueblo o vida rural
    Tono general: melancolico
    Trama: venganza, romance
    Tono: ...
    ## Protagonista (el jugador)
    Nombre: Aria
    ## Mundo
    Nombre: Velmora
    ### Lugares de la misión
    - Puerto Ceniza: muelles donde ... | Objetivo: ...
"""
import json
import re
import shutil
from pathlib import Path

from fabula.models.characters import CharacterBook
from fabula.models import files

STORY, PLAYER, WORLD = "Historia", "Protagonista (el jugador)", "Mundo"
# (sección, etiqueta en el .md) de cada dato
SETUP_FIELDS = {
    "concepto": (STORY, "Concepto"), "generos": (STORY, "Géneros"), "ambientacion": (STORY, "Ambientación"),
    "trama_matiz": (STORY, "Matiz de la trama"), "ambientacion_matiz": (STORY, "Matiz de la ambientación"), "registro": (STORY, "Tono general"),
    "tono": (STORY, "Tono"), "intensidad": (STORY, "Intensidad"), "fantasia": (STORY, "Fantasía"),
    "sobrenatural": (STORY, "Criaturas sobrenaturales"), "sobrenatural_tipos": (STORY, "Criaturas sobrenaturales permitidas"), "sobrenatural_cuales": (STORY, "Qué criaturas sobrenaturales"),
    "ritmo": (STORY, "Ritmo"), "narrador": (STORY, "Estilo del narrador"), "prosa": (STORY, "Prosa"), "duracion": (STORY, "Duración de la aventura"),
    "elementos_modo": (STORY, "Elementos de la historia"), "elementos": (STORY, "Elementos elegidos"),
    "elemento_propio": (STORY, "Elemento propio"), "criaturas": (STORY, "Criaturas"),
    "ideas": (STORY, "Otras ideas del jugador"),
    # los textos largos, enteros (condense.py): arriba va su resumen, que es lo que leen los prompts
    "concepto_jugador": (STORY, "Concepto (entero)"), "tono_jugador": (STORY, "Tono (entero)"),
    "situacion_jugador": (STORY, "Tu idea del mundo (entera)"), "ideas_jugador": (STORY, "Otras ideas del jugador (enteras)"), "evitar": (STORY, "Evitar"), "mecanicas": (STORY, "Mecánicas de juego"),
    "libre": (STORY, "Modo libre"),
    "obsesion": (STORY, "Obsesión secreta"), "muerte": (STORY, "El protagonista puede morir"),
    "imagenes": (STORY, "Retratos"), "estilo_retratos": (STORY, "Estilo de los retratos"),
    # la tirada de la historia (omens.py): una carta por mini-misión, «La Luna, invertida»
    "carta_1": (STORY, "Carta 1 de la tirada"),
    "carta_2": (STORY, "Carta 2 de la tirada"),
    "carta_3": (STORY, "Carta 3 de la tirada"),
    "carta_4": (STORY, "Carta 4 de la tirada"),
    "carta_5": (STORY, "Carta 5 de la tirada"),
    "carta_6": (STORY, "Carta 6 de la tirada"),
    "carta_7": (STORY, "Carta 7 de la tirada"),
    "carta_8": (STORY, "Carta 8 de la tirada"),
    "carta_9": (STORY, "Carta 9 de la tirada"),
    "carta_10": (STORY, "Carta 10 de la tirada"),
    # partidas de antes: una carta por acto
    "carta_acto1": (STORY, "Carta del acto I"), "carta_acto2": (STORY, "Carta del acto II"),
    "carta_acto3": (STORY, "Carta del acto III"),
    "trama": (STORY, "Trama"),  # la decide Python al crear el mundo (ver plots.py); sin ella, Aventura
    # ideas del jugador para el mundo (opcionales; la IA las respeta y completa el resto)
    "situacion": (STORY, "Tu idea del mundo"), "amenaza_vigente": (STORY, "Tu amenaza vigente"),
    "amenaza_acecho": (STORY, "Tu amenaza al acecho"), "interes": (STORY, "Interés romántico deseado"), "romance": (STORY, "Romance"),
    "interes_pronombres": (STORY, "Pronombres del interés romántico"),
    "pretendientes": (STORY, "Más de un pretendiente"), "pretendientes_quien": (STORY, "Otros pretendientes deseados"),
    "trama_tipo": (STORY, "Tipo de trama"),  # plot_types.TYPES: de «¿De qué va tu historia?» o al azar
    "romance_tipo": (STORY, "Tipo de romance"),
    "comienzo": (STORY, "Cómo empiezas"),  # starts.TYPES o «sorpresa»: el arranque que pidió el jugador  # romance.TYPES: de lo que escribe en «interés romántico» o al azar
    "nombre": (PLAYER, "Nombre"), "pronombres": (PLAYER, "Pronombres"), "edad": (PLAYER, "Edad"),
    "eres": (PLAYER, "Lo que eres"), "pesa": (PLAYER, "Lo que te pesa"), "buscas": (PLAYER, "Lo que buscas"),
    "aspecto": (PLAYER, "Aspecto"), "personalidad": (PLAYER, "Personalidad (carta)"), "criatura": (PLAYER, "Qué eres"),
    "quien": (PLAYER, "Quién es"),  # partidas de antes de los Definidores
    "def_mios": (PLAYER, "Frases solo tuyas"),  # «sí»: lo vacío se queda vacío (world.definers)
}
# los papeles de los rostros sorteados para esta partida (plots.deal_roles): setup["papeles"] = {clave: papel}
ROLE_FIELDS = {"rostro_aprovecha": "Papel del adversario", "rostro_acecho": "Papel de quien espera lo que acecha",
               "rostro_cambia": "Papel de quien quiere cambiar las cosas"}
WORLD_FIELDS = {"nombre": "Nombre", "situacion": "Situación", "amenaza_vigente": "Amenaza vigente",
                "amenaza_acecho": "Amenaza al acecho", "estilo_nombres": "Estilo de nombres",
                "objetivo": "Objetivo inicial", "motivo": "Motivo", "ubicacion": "Ubicación inicial",
                "partida": "De dónde partes",
                "mision": "Misión", "rostro_mision": "Rostro de la misión",
                "secreto": "Secreto (solo lo sabe el narrador)", "causa": "Qué llevó a esta situación", "criaturas": "Las criaturas de este mundo", "idea_central": "Idea central", "gancho": "De qué va tu historia", "objetivo_final": "Objetivo final", "resumen": "Resumen",
                "def_eres": "Lo que eres (propuesto)", "def_pesa": "Lo que te pesa (propuesto)",
                "def_buscas": "Lo que buscas (propuesto)",
                # la forma sorteada de la aventura (world.new_shape; ver SHAPE_FIELDS)
                "rotacion": "Orden de los rostros", "revelacion_en": "Revelación tras la misión",
                "revelacion": "Tipo de revelación", "forma": "Forma", "segunda_en": "Segunda revelación tras la misión",
                "segunda_revelacion": "Tipo de la segunda revelación", "subtrama": "Subtrama",
                "momento_ambiente": "Momento de la ambientación", "estructura_ambiente": "Forma de la ambientación",
                "comienzo": "Tipo de arranque"}
SHAPE_FIELDS = ("rotacion", "revelacion_en", "revelacion", "forma", "segunda_en", "segunda_revelacion", "subtrama",
                "momento_ambiente", "estructura_ambiente", "comienzo")
WORLD_LISTS = {"rostros": "Rostros", "localizaciones": "Lugares de la misión", "sentimientos": "Sentimientos propios",
               "tirada": "Tirada del mundo", "aptitudes": "Aptitudes del protagonista",
               "nombres_libres": "Nombres libres (para la gente nueva)"}


# los elementos de la tirada (nueva estructura, elements.py): uno por carta, en una línea legible de historia.md
ELEMENTS_LABEL = "Elementos de la tirada"
_ELEMENT_LINE = re.compile(r"Carta (\d+) · (.*?) · (\w*) · (a favor|en contra) · (.*?)(?: — (.*))?$")


def element_line(e: dict) -> str:
    """«Carta 2 · El antagonista · persona · en contra · Orsk — cobra la luz cada vez más cara»."""
    return (f"Carta {e.get('n', 0)} · {e.get('posicion', '')} · {e.get('tipo', '')} · {e.get('lado', 'a favor')} · "
            f"{e.get('nombre', '')}" + (f" — {e['que_es']}" if e.get("que_es") else ""))


def parse_element(line: str) -> dict | None:
    m = _ELEMENT_LINE.match(line.strip())
    if not m:
        return None
    n, slot, kind, side, name, what = m.groups()
    return {"n": int(n), "posicion": slot, "tipo": kind, "nombre": name, "que_es": what or "", "lado": side}


def _one_line(value) -> str:
    return " ".join(str(value).split())


def _parse_sections(text: str) -> dict[str, dict]:
    """{título de sección: {"fields": {etiqueta en minúsculas: valor}, "items": [líneas con guion]}}"""
    sections, current = {}, ""
    for line in text.splitlines():
        if line.startswith("#"):
            current = line.lstrip("#").strip()
        elif line.startswith("- "):
            sections.setdefault(current, {"fields": {}, "items": []})["items"].append(line[2:].strip())
        elif ":" in line:
            label, _, value = line.partition(":")
            sections.setdefault(current, {"fields": {}, "items": []})["fields"][label.strip().lower()] = value.strip()
    return sections


class Story:
    def __init__(self, folder: Path):
        self.folder = folder
        self.characters = CharacterBook(folder / "personajes")
        self.state_path = folder / "estado.json"
        self.chronicle_path = folder / "cronica.md"
        self.setup_path = folder / "historia.md"
        self.summary_path = folder / "resumen.md"
        self.log_path = folder / "aventura.md"
        self.plots_path = folder / "trama.json"
        self.threads_path = folder / "hilos.md"
        self.diary_path = folder / "diario.md"

    # --- historia.md ---

    def save_setup(self, setup: dict) -> None:
        """Guarda tipo de historia, protagonista y (si lo hay) el mundo: setup["mundo"]."""
        self.folder.mkdir(parents=True, exist_ok=True)
        value = lambda key: _one_line(", ".join(setup[key]) if isinstance(setup.get(key), list) else setup.get(key, ""))
        lines = [f"# {STORY}", ""]
        for section in (STORY, PLAYER):
            if section == PLAYER:
                lines += ["", f"## {PLAYER}", ""]
            lines += [f"{label}: {value(key)}" for key, (sec, label) in SETUP_FIELDS.items() if sec == section]
            if section == STORY:
                lines += [f"{label}: {_one_line(setup['papeles'][key])}" for key, label in ROLE_FIELDS.items()
                          if (setup.get("papeles") or {}).get(key)]
        world = setup.get("mundo")
        if world:
            lines += ["", f"## {WORLD}", ""] + [f"{label}: {_one_line(world.get(k, ''))}" for k, label in WORLD_FIELDS.items()]
            for key, label in WORLD_LISTS.items():
                lines += ["", f"### {label}"] + [f"- {_one_line(item)}" for item in world.get(key, [])]
            if world.get("elementos"):
                lines += ["", f"### {ELEMENTS_LABEL}"] + [f"- {_one_line(element_line(e))}" for e in world["elementos"]
                                                          if isinstance(e, dict)]
        files.write_text(self.setup_path, "\n".join(lines) + "\n")

    def load_setup(self) -> dict | None:
        """Lo elegido al empezar, con "mundo" (dict o None). None en partidas sin historia.md."""
        try:
            sections = _parse_sections(self.setup_path.read_text(encoding="utf-8"))
        except OSError:
            return None
        empty = {"fields": {}, "items": []}
        setup = {key: sections.get(sec, empty)["fields"].get(label.lower(), "")
                 for key, (sec, label) in SETUP_FIELDS.items()}
        for key in ("generos", "ambientacion", "trama", "elementos", "criaturas"):
            setup[key] = [g.strip() for g in setup[key].split(",") if g.strip()]
        setup["sobrenatural_tipos"] = [g.strip() for g in setup["sobrenatural_tipos"].split(",") if g.strip()]
        if not setup["sobrenatural"]:  # partidas de antes de la casilla: todas (creatures.allowed)
            del setup["sobrenatural"], setup["sobrenatural_tipos"], setup["sobrenatural_cuales"]
        elif not setup["sobrenatural_cuales"]:
            del setup["sobrenatural_cuales"]
        # solo en las partidas con tipo (romance.py, plot_types.py, starts.py) o con matiz escrito (world.kinds)
        for key in ("romance_tipo", "trama_tipo", "comienzo", "trama_matiz", "ambientacion_matiz",
                    "concepto_jugador", "tono_jugador", "situacion_jugador", "ideas_jugador"):  # condense.py: solo si se resumió
            if not setup[key]:
                del setup[key]
        story_fields = sections.get(STORY, empty)["fields"]
        if roles := {key: story_fields[label.lower()] for key, label in ROLE_FIELDS.items() if story_fields.get(label.lower())}:
            setup["papeles"] = roles  # solo en los mundos con papeles sorteados
        world = None
        if WORLD in sections:
            fields = sections[WORLD]["fields"]
            world = {key: fields.get(label.lower(), "") for key, label in WORLD_FIELDS.items()}
            world |= {key: sections.get(label, empty)["items"] for key, label in WORLD_LISTS.items()}
            if made := [e for e in map(parse_element, sections.get(ELEMENTS_LABEL, empty)["items"]) if e]:
                world["elementos"] = made
            for key in SHAPE_FIELDS:  # la forma sorteada solo está en los mundos nuevos
                if not world[key]:
                    del world[key]
        setup["mundo"] = world
        try:
            plots = json.loads(self.plots_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            plots = {}
        setup["tramas_libres"] = plots if isinstance(plots, dict) else {}
        return setup

    def save_plots(self, plots: dict) -> None:
        """Las tramas libres de la partida ({clave: plantilla}); sin ninguna, se borra el archivo."""
        if not plots:
            self.plots_path.unlink(missing_ok=True)
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        files.write_text(self.plots_path, json.dumps(plots, indent=2, ensure_ascii=False))

    # --- estado y crónica ---

    # claves de estado.json con otro nombre en las partidas de antes: antigua → nueva
    RENAMED = {"visto": "ultimo_turno_visto", "vistos": "veces_visto"}

    def load_state(self) -> dict:
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):  # partida nueva o archivo dañado: empezar de cero
            return {}
        for old, new in self.RENAMED.items():
            if old in state and new not in state:
                state[new] = state.pop(old)
        return state

    def save_state(self, state: dict) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        files.write_text(self.state_path, json.dumps(state, indent=2, ensure_ascii=False))

    def load_summary(self) -> list[str]:
        """Resumen de los turnos antiguos, un párrafo corto por cada tramo resumido."""
        try:
            text = self.summary_path.read_text(encoding="utf-8")
        except OSError:
            return []
        return [line[2:].strip() for line in text.splitlines() if line.startswith("- ")]

    def save_summary(self, lines: list[str]) -> None:
        """Reescribe el resumen entero (al corregirlo en el Diario)."""
        self.folder.mkdir(parents=True, exist_ok=True)
        files.write_text(self.summary_path, "# Lo que ha pasado\n\n" + "".join(f"- {' '.join(l.split())}\n" for l in lines))

    def add_summary(self, text: str) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        new = not self.summary_path.exists()
        with self.summary_path.open("a", encoding="utf-8") as f:
            f.write(("# Lo que ha pasado\n\n" if new else "") + f"- {' '.join(text.split())}\n")

    def load_log(self) -> list[str]:
        """El registro de la aventura: «## Aventura N» y, debajo, una línea por paso terminado."""
        try:
            return [line for line in self.log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        except OSError:
            return []

    def add_log(self, adventure: int, line: str) -> None:
        """Apunta un paso terminado; abre la sección de la aventura si es la primera línea de esa aventura."""
        self.folder.mkdir(parents=True, exist_ok=True)
        header = f"## Aventura {adventure}"
        lines = self.load_log()
        start = "" if header in lines else (("\n" if lines else "# Registro de la aventura\n\n") + header + "\n")
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(start + f"- {' '.join(line.split())}\n")

    def load_chronicle(self) -> list[str]:
        try:
            text = self.chronicle_path.read_text(encoding="utf-8")
        except OSError:
            return []
        return [line[2:].strip() for line in text.splitlines() if line.startswith("- ")]

    def save_chronicle(self, lines: list[str]) -> None:
        """Reescribe la crónica entera (al corregirla en el Diario)."""
        self.folder.mkdir(parents=True, exist_ok=True)
        files.write_text(self.chronicle_path, "# Crónica\n\n" + "".join(f"- {' '.join(l.split())}\n" for l in lines))

    def add_chronicle(self, line: str) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        new = not self.chronicle_path.exists()
        with self.chronicle_path.open("a", encoding="utf-8") as f:
            f.write(("# Crónica\n\n" if new else "") + f"- {line}\n")

    def delete(self) -> None:
        shutil.rmtree(self.folder, ignore_errors=True)
