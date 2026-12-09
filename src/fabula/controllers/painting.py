"""Los retratos de los personajes: pintarlos, repintarlos o poner uno propio (ver models/portraits.py).
ChatController hereda de esta clase: aquí solo se ordena el código, todo comparte el mismo estado."""
import inspect
import threading
from pathlib import Path

from fabula.models.characters import (LOOKS, PRONOUNS, Character, CharacterBook,
                                      same_person, slug)
from fabula.models.story import Story
from fabula.models import persona, portraits
from fabula.models.world import definers

PROTAGONIST_LOOKS = "protagonista.txt"  # con qué descripción se pintó tu retrato («propio»: lo pusiste tú)
PROTAGONIST_FILE = "protagonista.png"  # su retrato (no tiene ficha); ningún personaje se llama así por slug
PORTRAIT_MAX_BYTES = 8 * 1024 * 1024  # retratos que pone el jugador (la página ya los reduce antes de enviarlos)
IMAGE_SIGNATURES = (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"RIFF")  # PNG, JPG, GIF y WEBP (RIFF…WEBP)


class Painting:
    """Parte de ChatController (ver la cabecera del archivo)."""

    @staticmethod
    def _portraits_dir(story: Story) -> Path:
        return story.folder / "imagenes"

    def _portrait_path(self, story: Story, character: Character) -> Path:
        return self._portraits_dir(story) / f"{slug(character.name)}.png"

    def _portrait_url(self, conversation_id: int, story: Story, character: Character | None,
                      path: Path | None = None) -> str:
        path = path or self._portrait_path(story, character)
        if not path.exists():
            return ""
        return f"/conversations/{int(conversation_id)}/retratos/{path.name}?v={int(path.stat().st_mtime)}"

    def portrait_file(self, conversation_id: int, filename: str) -> Path | None:
        path = self._portraits_dir(self.story(conversation_id)) / filename
        return path if path.is_file() else None

    def wants_portraits(self, conversation_id: int) -> bool:
        setup = self.story(conversation_id).load_setup() or {}
        return bool(self.painter) and setup.get("imagenes") == "sí"

    def paint_portraits(self, conversation_id: int) -> dict | None:
        """Pinta los retratos que falten (rostros recién creados, personajes nuevos) en una sola tanda: saca a Gemma
        de la tarjeta, arranca el motor, pinta y lo para. Devuelve {"pintados": [nombres]} o {"error"}."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if setup is None or self.store.get(conversation_id) is None:
            return None
        if not self.wants_portraits(conversation_id):
            return {"pintados": []}
        targets = [(c, self._portrait_path(story, c)) for c in story.characters.all()]
        if setup.get("nombre"):  # también el tuyo, en la misma tanda (cada tanda arranca y para el motor)
            targets.insert(0, (self._protagonist(setup), self._portraits_dir(story) / PROTAGONIST_FILE))
        missing = [(c, path) for c, path in targets if not path.exists() or self._outdated(story, setup, path)]
        if not missing:
            return {"pintados": []}
        error = self._paint(story, setup, [c for c, _ in missing], [path for _, path in missing])
        # si el narrador cortó la tanda, solo cuentan los que se pintaron; el resto, en la siguiente
        done = [(c, path) for c, path in missing if path.exists()]
        result = {"pintados": [c.name for c, _ in done], "faltan": len(missing) - len(done)}
        mine = next((path for c, path in done if path.name == PROTAGONIST_FILE), None)
        if mine:
            self._remember_looks(story, setup)
            result["protagonista"] = self._portrait_url(conversation_id, story, None, mine)
        return result | ({"error": error} if error else {})

    def repaint_portrait(self, conversation_id: int, name: str) -> dict | None:
        """«Repintar»: otra semilla al azar (otra cara y otra composición), con lo que diga ahora su ficha
        (si se ha editado el aspecto, cuenta). None si no existe el personaje; {"error"} si no se pudo."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        target = self._portrait_target(story, setup, name) if setup else None
        if target is None or not self.painter:  # con un pintor basta: la protagonista se pinta aunque la partida no
            return None
        character, path = target
        error = self._paint(story, setup, [character], [path])
        if not error and path.name == PROTAGONIST_FILE and path.exists():
            self._remember_looks(story, setup)
        return {"error": error} if error else {"retrato": self._portrait_url(conversation_id, story, character, path)}

    # Tu retrato sale de tu descripción («Descripción» en «Tu personaje»): si la cambias después de pintarlo (vuelves
    # del resumen a «Cambiar personaje»), el de antes ya no coincide y se repinta en la siguiente tanda
    @staticmethod
    def _looks_key(setup: dict) -> str:
        return " | ".join(str(setup.get(k, "")) for k in ("aspecto", "quien", "pronombres", "edad"))

    def _remember_looks(self, story: Story, setup: dict, own: bool = False) -> None:
        marker = self._portraits_dir(story) / PROTAGONIST_LOOKS
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("propio" if own else self._looks_key(setup), encoding="utf-8")

    def _outdated(self, story: Story, setup: dict, path: Path) -> bool:
        """Si tu retrato se pintó con otra descripción (los de partidas antiguas, sin marca, se respetan)."""
        marker = self._portraits_dir(story) / PROTAGONIST_LOOKS
        if path.name != PROTAGONIST_FILE or not marker.exists():
            return False
        return marker.read_text(encoding="utf-8") not in ("propio", self._looks_key(setup))

    @staticmethod
    def _protagonist(setup: dict) -> Character:
        """La protagonista como si fuera un personaje, para pintarla: su aspecto, lo que es y sus pronombres."""
        who = definers(setup).get("eres") or setup.get("quien", "")
        if setup.get("aspecto") and setup.get("quien"):  # su carácter, para la expresión y la postura del retrato
            who = setup["quien"]
        card = persona.clean(setup.get("personalidad", ""))  # su carta de personalidad, sin el nombre de la carta
        if card and persona.meaning(card):
            who = ". ".join(filter(None, [who.rstrip(". "), persona.meaning(card)]))
        # sin aspecto en la ficha, su descripción del formulario (puede que hable de su aspecto)
        sections = {LOOKS: setup.get("aspecto") or setup.get("quien", ""), PRONOUNS: setup.get("pronombres", "")}
        return Character(setup.get("nombre") or "Protagonista", who, {k: v for k, v in sections.items() if v})

    def share_info(self, conversation_id: int) -> tuple[str, str, list[tuple[str, Path]]]:
        """Para «Compartir»: (tu nombre, el del mundo, [(nombre, retrato)] de ti y de cada personaje con retrato)."""
        story = self.story(conversation_id)
        setup = story.load_setup() or {}
        folder = self._portraits_dir(story)
        hero = setup.get("nombre", "")
        portraits = [(hero, folder / PROTAGONIST_FILE)] if hero else []
        portraits += [(c.name, self._portrait_path(story, c)) for c in story.characters.all()]
        return hero, (setup.get("mundo") or {}).get("nombre", ""), [(n, p) for n, p in portraits if p.is_file()]

    def _portrait_target(self, story: Story, setup: dict, name: str) -> tuple[Character, Path] | None:
        """(personaje, archivo de su retrato) para ese nombre; la protagonista va en «protagonista.png»."""
        if setup.get("nombre") and same_person(name, setup["nombre"]):
            return self._protagonist(setup), self._portraits_dir(story) / PROTAGONIST_FILE
        character = CharacterBook.find(name, story.characters.all())
        return (character, self._portrait_path(story, character)) if character else None

    def set_portrait(self, conversation_id: int, name: str, image: bytes) -> dict | None:
        """«Poner imagen»: el jugador pone su propio retrato (de internet o dibujado por él), sin IA de imágenes.
        Sustituye al que hubiera. None si no existe el personaje; {"error"} si no es una imagen."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        target = self._portrait_target(story, setup, name) if setup else None
        if target is None:
            return None
        if len(image) > PORTRAIT_MAX_BYTES or not image.startswith(IMAGE_SIGNATURES):
            return {"error": "Esa imagen no vale: tiene que ser PNG, JPG, WEBP o GIF, de menos de 8 MB."}
        character, path = target
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.name == PROTAGONIST_FILE:  # tu imagen manda: no se repinta aunque cambie tu descripción
            self._remember_looks(story, setup, own=True)
        path.write_bytes(image)  # se llama .png aunque sea JPG, como los de Infomaniak: el navegador lo reconoce igual
        return {"retrato": self._portrait_url(conversation_id, story, character, path)}

    def _paint(self, story: Story, setup: dict, characters: list[Character], paths: list[Path] | None = None) -> str:
        """Pinta una tanda (sacando antes a Gemma de la tarjeta). Devuelve el error, o "" si ha ido bien."""
        build = getattr(self.painter, "prompt", portraits.prompt)  # los retratos en internet llevan su prompt corto
        paths = paths or [self._portrait_path(story, c) for c in characters]
        seeds = [portraits.new_seed(self.rng) for _ in characters]  # cada pintada, otra: más variedad
        jobs = [(path, build(c, setup, n), n) for c, path, n in zip(characters, paths, seeds)]
        # los retratos en internet no usan la tarjeta: Gemma se queda cargada
        local = not isinstance(self.painter, portraits.CloudPainter)
        unloaded = False
        with self._gpu_lock:
            if self._text_wants_gpu():  # el narrador va primero: esta tanda, después
                return ""
            try:
                if local and hasattr(self.client, "unload") and self.client.model:
                    self.client.unload()
                    unloaded = True
                if "stop" in inspect.signature(self.painter).parameters:
                    self.painter(jobs, stop=self._text_wants_gpu)
                else:
                    self.painter(jobs)
            except (OSError, ValueError) as e:
                return f"No se pudieron pintar los retratos: {e}"
            finally:
                if unloaded:
                    self._reload_text()
        return ""

    def _reload_text(self) -> None:
        """Gemma vuelve a la tarjeta en cuanto acaba la tanda, mientras el jugador lee o escribe (auditoría, 9 dic):
        antes la cargaba la siguiente jugada, y el juez tardó 15 s en escribir 17 palabras. Si el jugador manda algo
        mientras tanto, Ollama termina de cargar y le atiende: no se carga dos veces."""
        if not hasattr(self.client, "load") or not self.client.model:
            return

        def load():
            try:
                self.client.load()
            except OSError:
                pass  # ya lo cargará la siguiente jugada, como antes
        threading.Thread(target=load, daemon=True).start()
