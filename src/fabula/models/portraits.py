"""Retratos de los personajes como ilustraciones de tarot (PLAN.md, apartado 10). Python construye el prompt a partir
de la ficha; el motor de imágenes (sd-server, ver image_setup.py) solo pinta.

- Un estilo base para toda Fábula (busto, tinta y colores planos, tarot antiguo y libro ilustrado clásico) con un
  matiz leve según la historia: oscuro, cozy, ciencia ficción o neutro.
- La figura sale del aspecto de la ficha; la expresión, de su carácter.
- Semilla fija por personaje (su nombre): así, si se repinta, es la misma cara.
- Sin el nombre del personaje ni la palabra «carta» en el prompt: el modelo los dibuja como texto. El marco y el
  nombre los pone la página.
"""
import base64
import json
import urllib.request
import zlib

from fabula.models.characters import LOOKS, Character, slug
from fabula.models.world import COZY_WORDS, DARK_WORDS

FRAMING = ("Primer plano de busto: solo la cabeza, los hombros y el pecho; el rostro ocupa buena parte de la imagen.")
STYLE = ("Pintura al óleo de ilustración de fantasía clásica, como las portadas de las novelas de fantasía y el arte "
         "de los juegos de rol de los años ochenta y noventa: pincelada visible, contorno sutil, colores ricos, luz "
         "dramática de claroscuro. Proporciones anatómicas realistas, ojos de tamaño natural, rostro curtido e "
         "imperfecto con arrugas, poros, cicatrices o pecas según su edad; rasgos muy característicos (nariz, "
         "mandíbula, cejas, peinado propios). Su personalidad se ve en la expresión, la mirada y el gesto de las manos, "
         "que están vacías o sujetan solo lo que menciona su aspecto. Fondo liso: un solo tono pintado con textura de "
         "óleo que llena toda la imagen hasta el borde, con una aureola de luz suave detrás de la cabeza, como en el "
         "arte del tarot; sin paisaje, sin cielo, sin objetos ni figuras detrás. "
         "Solo la ilustración: sin marco, sin texto ni letras. Ropa recatada.")
# Lo que distingue a cada personaje además de su ficha: el modelo rápido repite composición si no se le pide otra.
# Python elige una de cada lista con la semilla del personaje (siempre la misma para él)
POSES = ["mirando de frente", "girado de tres cuartos hacia la izquierda", "girado de tres cuartos hacia la derecha",
         "de perfil, mirando a un lado", "con la cabeza un poco inclinada", "visto ligeramente desde abajo"]
LIGHTS = ["luz cálida a un lado", "contraluz con el borde iluminado", "luz fría desde arriba",
          "luz dorada desde abajo", "luz gris y dura", "luz suave y difusa"]
COLORS = ["carmesí", "verde esmeralda", "azul cobalto", "ocre dorado", "violeta", "turquesa", "naranja óxido",
          "rosa ceniza"]
TINTS = {
    # solo paleta y ambiente: nada de escena (con «noche» o «luna», todos salían con la misma luna detrás)
    "oscuro": "Paleta apagada y sombría de granates, verdes oscuros y grises, sombras profundas, ambiente inquietante.",
    "cozy": "Paleta cálida de tonos miel, rosa y verde suave, ambiente acogedor y amable.",
    "scifi": "Paleta fría de azules, turquesas y plata, con un brillo metálico sutil.",
    "neutro": "Paleta de tierras, verdes y azules suaves.",
}
SCIFI_WORDS = ("ciencia ficc", "cyberpunk", "espacial", "futur", "robot", "galax")
SIZE, STEPS = (768, 960), 8  # Z-Image Turbo: 8 pasos y CFG 1 bastan


def tint(setup: dict) -> str:
    """El matiz de los retratos de una partida, según su tipo de historia, su tono y su intensidad."""
    text = " ".join([*(setup.get("generos") or []), setup.get("tono", "")]).lower()
    if any(w in text for w in SCIFI_WORDS):
        return "scifi"
    if any(w in text for w in DARK_WORDS) or setup.get("intensidad") == "intensa":
        return "oscuro"
    return "cozy" if any(w in text for w in COZY_WORDS) else "neutro"


def variation(character: Character) -> str:
    """«Composición: girado de tres cuartos…, luz de vela…, color dominante carmesí»: distinta para cada personaje."""
    n = seed(character)
    return (f"Composición: {POSES[n % len(POSES)]}, {LIGHTS[n // 7 % len(LIGHTS)]}, color dominante de su ropa y "
            f"del fondo: {COLORS[n // 53 % len(COLORS)]}.")


def prompt(character: Character, tint_key: str) -> str:
    looks = character.sections.get(LOOKS, "") or character.description
    who = character.description
    return " ".join(filter(None, [FRAMING, STYLE, TINTS.get(tint_key, TINTS["neutro"]), variation(character),
                                  f"Personaje: {looks}.", f"Carácter: {who}." if who and who != looks else ""]))


def seed(character: Character) -> int:
    return zlib.crc32(slug(character.name).encode()) % 2 ** 31


class ImageClient:
    """Habla con sd-server por HTTP (su API compatible con la de Stable Diffusion WebUI)."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def generate(self, text: str, seed_value: int) -> bytes:
        """PNG del retrato. Lanza OSError si el motor no responde y ValueError si no devuelve una imagen."""
        body = {"prompt": text, "width": SIZE[0], "height": SIZE[1], "steps": STEPS, "cfg_scale": 1.0,
                "seed": seed_value}
        req = urllib.request.Request(self.base_url + "/sdapi/v1/txt2img", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            images = json.loads(r.read()).get("images") or []
        if not images:
            raise ValueError("el motor de imágenes no ha devuelto ninguna imagen")
        return base64.b64decode(images[0])


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.portraits
    nela = Character("Nela", "cazadora de ecos orgullosa", {LOOKS: "mujer joven, trenza negra, capa verde"})
    p = prompt(nela, tint({"generos": ["Fantasía oscura"]}))
    assert "Nela" not in p and "trenza negra" in p and "orgullosa" in p and "sombría" in p and "luna" not in p
    assert tint({"generos": ["Cuento de hadas"]}) == "cozy" and tint({"generos": ["Ciencia ficción"]}) == "scifi"
    assert seed(nela) == seed(Character("Nela")) and seed(nela) != seed(Character("Bram"))
    assert variation(nela) == variation(Character("Nela")) and "Composición:" in p
    print("ok")
