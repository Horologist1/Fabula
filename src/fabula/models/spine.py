"""El esqueleto de la aventura (7 dic): lo fijo de la historia, escrito una vez al empezar.

Antes, al empezar solo se creaba el mundo (rostros, misión, lugares del acto I, secreto y objetivo final) y todo lo
demás se inventaba por el camino: cómo se logra el objetivo final o qué es de verdad el secreto no estaban escritos
en ningún sitio, y el final no mandaba. Escribirlo todo al principio (una «biblia») no cabe en los 8K de Gemma, tarda
minutos y se queda viejo en cuanto el jugador se sale del plan. El esqueleto es el término medio:

- hitos: lo que tiene que ser verdad al cerrar cada parte (una frase por parte; la última, el final);
- secreto: la respuesta concreta del secreto del mundo;
- final: cómo se puede lograr el objetivo final;
- objetos: 2 o 3 objetos que importan;
- lazos: cómo se llevan los rostros entre sí (van a sus fichas, «## Lazos»);
- plan (nueva estructura de la tirada, Miguel, 9 dic): una línea por misión con los elementos que entran en ella
  (elements.py; el de la carta N debuta en la misión N). Al empezar cada parte, sus misiones se piden con su línea
  (steps.prepare_event → omens.mission_lines); si el jugador se sale del plan, la misión se escribe con lo vivido y
  los elementos se quedan.

Se escribe en una llamada corta al guardar «Tu personaje» (en segundo plano, mientras se ve el resumen), para que
también use lo que pesa y lo que busca el protagonista. Se guarda en esqueleto.json, aparte de historia.md, para no
pisar lo que guarde la página a la vez. El narrador nunca lo ve entero: en cada turno, como mucho, el hito de la
parte en la que está (fuera de las misiones), la respuesta del secreto cuando toca dejar una pista y cómo se logra
el final en el clímax. El detalle de cada parte se sigue escribiendo al llegar (steps.prepare_event), ya hacia su hito;
si lo vivido lo hace imposible, ese hito se reescribe. El secreto y el final no cambian nunca.
Frases cortas, con sujeto, verbo y nombre propio: las palabras sueltas confunden a un modelo pequeño (quién hace
qué a quién) y la prosa bonita gasta sitio y se imita."""
import json
from pathlib import Path

from fabula.models.conversation import Message
from fabula.models.narrator_prompt import LANGUAGE
from fabula.models import files

FILE = "esqueleto.json"
HITO_WORDS = 18
SECRET_WORDS = 25
FINAL_WORDS = 25
OBJECT_WORDS = 10
LINK_WORDS = 8
MAX_OBJECTS = 3
MAX_LINKS = 3
PLAN_WORDS = 20
SPINE_TOKENS = 700
PLAN_TOKENS = 40  # por misión, además de SPINE_TOKENS

PROMPT = """Planeas el esqueleto de una historia interactiva antes de jugarla. Solo lo fijo: el detalle de cada parte \
se escribirá al llegar a ella, según lo que haga el jugador.
Tipo de historia: {genres}. {tone}
{plot}
{world}
Rostros:
{faces}
Protagonista: {player}
La aventura tiene {n} partes:
{parts}
{missions}Devuelve solo JSON. Frases cortas, una idea en cada una, con sujeto, verbo y nombre propio; sin adornos, metáforas \
ni palabras sueltas.
- hitos: {n} frases, una por parte y en orden (máximo {hito_words} palabras cada una): lo que tiene que ser verdad al \
acabar esa parte. Cada una acerca al objetivo final; la última es el final de la aventura. Que alguna toque lo que \
pesa o lo que busca el protagonista, si lo tiene.
- secreto: la respuesta concreta del secreto (qué pasó, quién lo hizo y por qué), máximo {secret_words} palabras.
- final: cómo se puede lograr el objetivo final (qué hace falta y de quién), máximo {final_words} palabras.
- objetos: 2 o 3 objetos que importan en esta historia: nombre y para (para qué sirve, máximo {object_words} palabras).
- lazos: cómo se llevan los rostros entre sí, no con el protagonista: de, con (sus nombres) y lazo (máximo \
{link_words} palabras: «le debe dinero», «la protege», «no se soportan»).
{plan}Solo nombres de personas y lugares que ya salen aquí.
{language}"""

_TEXT = {"type": "string"}
SCHEMA = {"type": "object", "properties": {
    "hitos": {"type": "array", "items": _TEXT},
    "secreto": _TEXT, "final": _TEXT,
    "objetos": {"type": "array", "items": {"type": "object", "properties": {"nombre": _TEXT, "para": _TEXT},
                                           "required": ["nombre", "para"]}},
    "lazos": {"type": "array", "items": {"type": "object", "properties": {"de": _TEXT, "con": _TEXT, "lazo": _TEXT},
                                         "required": ["de", "con", "lazo"]}},
}, "required": ["hitos", "secreto", "final", "objetos", "lazos"]}
PLAN_FIELD = {"type": "array", "items": _TEXT}
MISSIONS_HEAD = "Las misiones, en orden, con el elemento de la tirada que debuta en cada una:\n"
PLAN_RULE = ("- plan: {m} frases, una por misión y en orden (máximo {plan_words} palabras cada una): qué pasa en esa "
             "misión y qué elementos entran en ella (el suyo debuta ahí; los de antes pueden volver). Que choquen "
             "entre sí y lleven al hito de su parte.\n")


def _short(value, words: int) -> str:
    """Una frase recortada a `words` palabras, sin punto final ni comillas."""
    from fabula.models.world import whole  # sin palabras colgando al final («Marca del acuerdo en las»)
    return whole(str(value or "").split()[:words]).strip(" «»\"'").rstrip(".")


def signature(setup: dict) -> str:
    """A qué mundo y a qué protagonista pertenece un esqueleto: si cambian (otro mundo, otra aventura, otras
    frases de «Tu personaje»), hay que escribirlo de nuevo."""
    from fabula.models.world import definers
    world = setup.get("mundo") or {}
    return "|".join([str(world.get("nombre", "")), str(world.get("mision", "")), str(world.get("objetivo_final", "")),
                     *definers(setup).values()])


def load(folder: Path) -> dict:
    """El esqueleto guardado ({} si no hay o no se puede leer)."""
    try:
        data = json.loads((folder / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(folder: Path, spine: dict) -> None:
    files.write_text((folder / FILE), json.dumps(spine, indent=2, ensure_ascii=False))


def current(folder: Path, setup: dict) -> dict:
    """El esqueleto de este mundo, o {} si no hay o es de otro (otro mundo, otra aventura)."""
    spine = load(folder)
    world = setup.get("mundo") or {}
    # durante la partida no cambian las frases de «Tu personaje»: basta con que sea del mismo mundo y misión
    same = spine.get("firma", "").split("|")[:3] == [str(world.get("nombre", "")), str(world.get("mision", "")),
                                                     str(world.get("objetivo_final", ""))]
    return spine if spine and same else {}


def generate(client, setup: dict, faces: list[str], parts: list[str], missions: list[str] = ()) -> dict:
    """Una llamada: el esqueleto de esta aventura. `faces`: «Nombre (papel): quiere…; oculta…»; `parts`: con qué
    acaba cada parte («el enlace: …», «el clímax: …»); `missions`: una línea por misión con su parte y el elemento de
    la tirada que debuta en ella (sin elementos, no hay plan). Lanza OSError si la IA falla y ValueError si no da JSON."""
    from fabula.models.world import kinds, narrator_view, player_line, plot_fields, titles, tone_line
    prompt = PROMPT.format(
        genres=kinds(setup), tone=tone_line(setup), plot=plot_fields(setup)["plot"],
        world=narrator_view(setup["mundo"], titles(setup)), faces="\n".join(f"- {f}" for f in faces) or "-",
        player=player_line(setup) or "-", n=len(parts),
        parts="\n".join(f"- Parte {i + 1}, acaba con {p}" for i, p in enumerate(parts)),
        hito_words=HITO_WORDS, secret_words=SECRET_WORDS, final_words=FINAL_WORDS, object_words=OBJECT_WORDS,
        link_words=LINK_WORDS, language=LANGUAGE,
        missions=(MISSIONS_HEAD + "\n".join(f"- {m}" for m in missions) + "\n") if missions else "",
        plan=PLAN_RULE.format(m=len(missions), plan_words=PLAN_WORDS) if missions else "")
    schema = SCHEMA
    if missions:
        schema = SCHEMA | {"properties": SCHEMA["properties"] | {"plan": PLAN_FIELD},
                           "required": [*SCHEMA["required"], "plan"]}
    data = client.chat_json([Message("user", prompt)], schema, temperature=0.5,
                            max_tokens=SPINE_TOKENS + PLAN_TOKENS * len(missions))
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    return parse(data, len(parts), signature(setup), len(missions))


def parse(data: dict, n: int, firma: str = "", missions: int = 0) -> dict:
    """Lo que devuelve la IA, limpio y con el número de hitos justo (si faltan, los que haya; si sobran, fuera). Con
    `missions`, también el plan: una línea por misión (las que falten, vacías)."""
    hitos = [h for h in (_short(x, HITO_WORDS) for x in (data.get("hitos") or []) if isinstance(x, str)) if h][:n]
    objects = [{"nombre": _short(o.get("nombre"), 7), "para": _short(o.get("para"), OBJECT_WORDS)}
               for o in (data.get("objetos") or []) if isinstance(o, dict)]
    links = [{"de": _short(l.get("de"), 3), "con": _short(l.get("con"), 3), "lazo": _short(l.get("lazo"), LINK_WORDS)}
             for l in (data.get("lazos") or []) if isinstance(l, dict)]
    return {"firma": firma, "hitos": hitos,
            "secreto": _short(data.get("secreto"), SECRET_WORDS), "final": _short(data.get("final"), FINAL_WORDS),
            "objetos": [o for o in objects if o["nombre"]][:MAX_OBJECTS],
            "lazos": [l for l in links if l["de"] and l["con"] and l["lazo"]][:MAX_LINKS]} | (
        {"plan": ([_short(x, PLAN_WORDS) if isinstance(x, str) else "" for x in (data.get("plan") or [])]
                  + [""] * missions)[:missions]} if missions else {})


def hito(spine: dict, part: int) -> str:
    """El hito de la parte `part` (desde 1); "" si no lo hay."""
    hitos = spine.get("hitos") or []
    return hitos[part - 1] if 0 < part <= len(hitos) else ""


def objects_text(spine: dict) -> str:
    return "; ".join(f"{o['nombre']} ({o['para']})" if o.get("para") else o["nombre"] for o in spine.get("objetos", []))


def toward_line(spine: dict, part: int) -> str:
    """Para quien escribe el detalle de una parte (prepare_event) o el objetivo de una misión (refresh_goal): hacia
    dónde tiene que llevar. "" sin esqueleto."""
    if not spine:
        return ""
    lines = [f"Esta parte tiene que acabar en: {h}." if (h := hito(spine, part)) else "",
             f"Cómo se logra el objetivo final: {spine['final']}." if spine.get("final") else "",
             f"La verdad del secreto (no la desveles antes de tiempo): {spine['secreto']}." if spine.get("secreto") else "",
             f"Objetos que importan: {objects_text(spine)}." if spine.get("objetos") else ""]
    return "\n".join(x for x in lines if x)


def clue_line(spine: dict) -> str:
    """Al pedir una pista del secreto: la respuesta, para que las pistas apunten siempre a lo mismo."""
    return (f" La verdad, que solo sabes tú (deja ver solo un trozo pequeño): {spine['secreto']}."
            if spine.get("secreto") else "")


def set_hito(folder: Path, setup: dict, part: int, text: str) -> bool:
    """Reescribe el hito de una parte (el jugador se salió del plan y el de antes ya no puede ocurrir). El secreto y
    el final no se tocan. True si ha cambiado."""
    spine = current(folder, setup)
    text = _short(text, HITO_WORDS)
    hitos = spine.get("hitos") or []
    if not text or not 0 < part <= len(hitos) or hitos[part - 1] == text:
        return False
    hitos[part - 1] = text
    save(folder, spine)
    return True


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.spine
    demo = parse({"hitos": ["Nai roba el sello a Teles.", "Descubres que el sello abre la cripta.", "x"],
                  "secreto": "El alcalde quemó el archivo", "final": "Hace falta el sello y que Teles hable",
                  "objetos": [{"nombre": "el sello", "para": "abre la cripta"}],
                  "lazos": [{"de": "Nai", "con": "Teles", "lazo": "le debe dinero"}]}, 2)
    print(toward_line(demo, 1))
    planned = parse({"hitos": ["a"], "plan": ["Oslo cierra el puente.", 3]}, 1, "", 3)
    assert planned["plan"] == ["Oslo cierra el puente", "", ""] and "plan" not in demo
