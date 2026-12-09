"""La aventura paso a paso: los pasos (prólogo, mini-misiones, sucesos, clímax), qué cumple cada uno, el prólogo y
cuánto se describe, y preparar cada gran momento al llegar (prepare_event). El mundo en sí se crea en world.py."""
import re
import zlib

from fabula.models.conversation import Message
from fabula.models import plots, romance, starts
from fabula.models.narrator_prompt import LANGUAGE
from fabula.models.world import (_stems, RESULT_RULE, process_goal, BANNED_NAMES, BANNED_WORDS, DURATIONS, act_sizes, EVENT_TOKENS, REVELATIONS, SHAPE_VERSION, _TEXT, _clashes, _place_names, _places, _text, ending_hint, fix_objectives, face_name, kinds, mission_faces, names_fields, narrator_view, places_rule, player_line, plot_fields, premise, scale_rule, titles, tone_line)


# Cómo empieza el prólogo. Antes era siempre «vida diaria → cómo le afecta la amenaza → arranque», y todas las
# introducciones se parecían. Cada mundo tiene la suya (fija para ese mundo: los pasos se recalculan cada turno)
OPENINGS = [
    "en mitad de una acción que ya está pasando, sin presentar antes el lugar",
    "con una conversación ya empezada: alguien le pide, le reprocha o le cuenta algo",
    "con algo que se rompe, se pierde o sale mal en su día",
    "con un detalle pequeño y raro que nadie más ha notado",
    "con una noticia que llega: una carta, un rumor, alguien que viene corriendo",
    "con lo que hace siempre a esa hora, y lo que hoy no encaja",
    "con una visita que no esperaba",
    "con una frase de un recuerdo que la escena desmiente enseguida",
    "con un sonido que lo cambia todo, y luego el lugar",
    "con una pequeña victoria o una buena noticia que la amenaza estropea",
]


# las del estilo de narrador elegido se suman a las generales: un noir no abre como un bardo
STYLE_OPENINGS = {
    "noir": ["con un detalle sucio o cansado del lugar, antes que nada", "con una réplica seca de alguien que no se fía"],
    "bardo": ["como quien empieza a contar algo que vivió, con el lugar y el día en que empezó todo",
              "con una frase de leyenda que promete más de lo que cuenta"],
    "acogedor": ["con un pequeño ritual cotidiano (el desayuno, abrir la tienda, una visita de siempre)",
                 "con alguien que te pide un favor pequeño"],
    "romántico": ["con alguien que está más cerca de lo normal", "con una mirada que se sostiene un segundo de más"],
}


# Cuánto se describe el lugar al empezar y al llegar a uno nuevo, según el narrador (idea de Miguel); la prosa lo
# mueve un punto: directa, uno menos; elaborada, uno más
PLACE_DETAIL = [
    "del lugar, una o dos pinceladas",
    "sitúa el lugar en dos o tres frases",
    "un párrafo entero para pintar el lugar",
]
STYLE_DETAIL = {"noir": 1, "bardo": 2, "acogedor": 1, "romántico": 0}


def place_detail(style: str = "", prose: str = "") -> str:
    level = STYLE_DETAIL.get(style, 1) + {"directa": -1, "elaborada": 1}.get(prose, 0)
    return PLACE_DETAIL[max(0, min(level, len(PLACE_DETAIL) - 1))]


# A quién tienes al lado en la primera escena: antes el prólogo te soltaba sin nadie presentado (Miguel)
PEOPLE_DETAIL = ["quién es y qué es para ti, en una línea", "quién es, qué es para ti y un rasgo que lo defina",
                 "quién es, qué es para ti, cómo es y cómo te trata, con un gesto suyo"]
STYLE_PEOPLE = {"noir": 0, "bardo": 1, "acogedor": 2, "romántico": 2}


def people_detail(style: str = "") -> str:
    return PEOPLE_DETAIL[STYLE_PEOPLE.get(style, 1)]


def opening(world: dict, style: str = "") -> str:
    """La forma de abrir el prólogo de este mundo: al azar entre mundos, siempre la misma para el mismo.
    Según el tipo de arranque (starts.py): las suyas, más las del estilo si hay gente en escena; «Tu rutina se rompe»
    (y los mundos de antes), las de siempre."""
    start = starts.TYPES.get(world.get("comienzo")) or starts.TYPES[starts.DEFAULT]
    own = list(start["aperturas"]) or OPENINGS
    pool = (STYLE_OPENINGS.get(style, []) * 2 if start["gente"] else []) + own  # las del estilo, con más peso
    return pool[zlib.crc32((world.get("nombre", "") + world.get("ubicacion", "")).encode()) % len(pool)]


def alone_start(world: dict, main: dict) -> bool:
    """¿La aventura empieza sin gente al lado? Con el arranque «Solo y en apuros» o, en una historia de supervivencia,
    también «En plena acción»: entonces nadie trae la misión al momento (Miguel: «no te encuentras con gente siempre
    inmediatamente en todos los inicios»)."""
    start = world.get("comienzo", "")
    return start == "solo" or (start == "accion" and "superviv" in main.get("palabras", ()))


def contract(text: str) -> str:
    """«a el pueblo» → «al pueblo», «de el puerto» → «del puerto» al rellenar una plantilla con un lugar (auditoría,
    9 dic: salía «vuelve a el pueblo de Grisal»). «a El Cairo» se queda: con mayúscula, el artículo es del nombre."""
    return re.sub(r"\b([Aa]|[Dd]e) el\b", lambda m: ("al" if m.group(1).lower() == "a" else "del")
                  if m.group(1).islower() else ("Al" if m.group(1) == "A" else "Del"), text)


def prologue(world: dict, player: str, style: str = "", prose: str = "") -> str:
    """La guía del primer turno, según el tipo de arranque del mundo (starts.py). La longitud la dice solo la voz
    (narrator_prompt.voice_block): aquí pedía 160-220 palabras y la voz, 200-300, en el mismo turno (auditoría, 9 dic)."""
    start = starts.TYPES.get(world.get("comienzo")) or starts.TYPES[starts.DEFAULT]
    who = player or "el protagonista"
    fill = lambda text: contract(text.format(player=who, place=world["ubicacion"], people=people_detail(style),
                                             threat=world["amenaza_vigente"]))
    # de dónde parte (world "partida", Miguel, 9 dic): que el jugador sepa pronto si vive allí, qué hacía y por qué está
    # ahí; los mundos de antes no lo tienen
    where = (f" Que quede claro en las primeras frases, contado dentro de la escena y no como ficha, de dónde parte "
             f"{who}: {world['partida'].rstrip('. ')}." if world.get("partida") else "")
    return (f"Abre {fill(opening(world, style))}; {place_detail(style, prose)}.{where} "
            f"{fill(start['prologo'])} Termina con el arranque: {world['objetivo']} ({world['motivo']}).")


# una decisión dura por misión, la de cada trama (su «dilema»): en todas igual (Miguel, 9 dic: «no quiero que haya
# subsistemas condicionales»). Antes solo la tenía Supervivencia
DILEMMA = " Una vez en esta parte, {dilema}"
FREE = "libre"  # la «duración» de las partidas en modo libre (TurnPrompt._duration)
FREE_GUIDE = ("Historia libre: no hay misión ni final que alcanzar. Sigue lo que persigue el jugador y lo que ha "
              "quedado abierto; el mundo reacciona a lo que hace, con consecuencias. Los rumores son puertas que el "
              "jugador puede abrir o no: no lo empujes hacia ninguno.")


def adventure_steps(world: dict, player: str, romance_name: str = "", plot_keys: list = (),
                    cards: list[dict] = (), duration: str = "", style: str = "",
                    prose: str = "") -> list[tuple[str, str]]:
    """Los pasos de la aventura: (título, guía para el narrador). Python lleva la cuenta de por cuál va.
    Con duración, las 9Qs (ver DURATIONS); sin ella (partidas de antes), la aventura clásica:
    Prólogo → rostro y misión → una escena por lugar → el giro → clímax → después.
    La trama principal pone los títulos y los giros; la segunda, un hilo en cada escena; la tercera, en el giro y el
    clímax (ver plots.py). `cards`: las cartas de los pasos; la de cada lugar decide qué pasa por el camino."""
    return [(title, guide) for title, guide, _ in _steps(world, player, romance_name, plot_keys, cards, duration, style,
                                                         prose)]


def step_goal(title: str, guide: str, kind: str, happens: str = "") -> str:
    """Lo que el analista comprueba para dar el paso por cumplido, en una frase clara. Antes recibía la guía entera
    del narrador («Viaje hasta…; por el camino…; cobra protagonismo…»), y no sabía qué mirar (Miguel: «revisamos cómo
    funciona checkear objetivos»). Misión: su objetivo y su lugar; suceso o clímax: que haya ocurrido."""
    if kind == "prologo":
        return ""
    if kind == "mision":
        goal = guide.partition("Objetivo: ")[2].partition(".")[0].strip()
        if goal:
            return f"{goal} (en {title})"
        return f"conseguir lo que pide esta parte de la misión ({title})"
    what = happens or guide.partition(". ")[0]
    return f"que haya ocurrido esto: {what.strip().rstrip('.')}" if what else ""


def adventure_kinds(world: dict, duration: str = "") -> list[str]:
    """El tipo de cada paso: prologo, mision, suceso (lo mueve el mundo: Q3, Q5, Q6 o el giro), climax o despues."""
    return [kind for *_, kind in _steps(world, "", "", (), (), duration)]


def step_faces(world: dict, duration: str = "") -> dict[int, str]:
    """{paso: clave del rostro que protagoniza esa mini-misión} (ver mission_faces); vacío en la aventura clásica."""
    if duration not in DURATIONS:
        return {}
    missions = [i for i, kind in enumerate(adventure_kinds(world, duration)) if kind == "mision"]
    return dict(zip(missions, mission_faces(duration, world.get("rotacion", ""))))


def mission_index(kinds: list[str], step: int) -> int:
    """Qué mini-misión es el paso `step` (0 la primera), contando solo los pasos de misión anteriores."""
    return kinds[:step].count("mision")


def _steps(world, player, romance_name, plot_keys, cards, duration, style="", prose="") -> list[tuple[str, str, str]]:
    # las tramas llegan como plantillas (plots.resolve) o, en las comprobaciones, como claves de plots.PLOTS
    chosen = [p if isinstance(p, dict) else plots.PLOTS.get(p) for p in plot_keys]
    main, *threads = [p for p in chosen if p] or [plots.PLOTS[plots.DEFAULT]]
    adversary = face_name(world, main["roles"], "rostro_aprovecha")
    fill = lambda text: plots.fill(text, romance_name, world["amenaza_acecho"], adversary)
    scene_thread = f" Además, {fill(threads[0]['hilo'])}." if threads else ""
    end_thread = f" Que también asome {fill(threads[1]['hilo'])}." if len(threads) > 1 else ""
    if not romance_name:
        meet = ""
    elif romance_name.lower() == world.get("rostro_mision", "").lower():  # el rostro de la misión es el romántico
        meet = f" Que este primer encuentro con {romance_name} deje huella: es también el interés romántico del protagonista."
    else:
        meet = f" Presenta también a {romance_name} en un primer encuentro que deje huella."
    steps = [("Prólogo", prologue(world, player, style, prose), "prologo")]
    if alone_start(world, main):  # sin gente al momento (Miguel, 7 dic): la misión sale de la situación misma
        propose = (f"La misión sale de la propia situación, sin que nadie la traiga: {world['mision']}. Que el "
                   f"protagonista vea claro qué le falta o qué necesita y por qué. "
                   f"{world['rostro_mision'] or 'Un rostro'} aparece más adelante en esta parte, no de inmediato.{meet}")
    else:
        propose = (f"Haz que {world['rostro_mision'] or 'un rostro'} entre en escena y proponga o provoque la misión: "
                   f"{world['mision']}. Que lo diga claro: qué pasa, qué necesita del protagonista y por qué.{meet}")
    final = f" Lo que está en juego: {world['objetivo_final'].rstrip('.')}." if world.get("objetivo_final") else ""
    endings = (" Finales posibles según lo vivido (decisiones, cómo le has tratado): " + "; ".join(main["finales"]) + "."
               if main.get("finales") and romance_name else "")
    climax = (main["pasos"][2], fill(main["climax"]) + final + endings + end_thread + ending_hint(world) + starts.closing_line(world) + " Cuando se resuelva, cierra la historia "
                                                                            "con sus consecuencias.", "climax")
    # el vínculo por fases en las misiones antes del giro (tipos de romance, romance.py)
    loving = next((p for p in [main, *threads] if p.get("fases")), None) if romance_name else None
    bond = lambda i, total: (f" Vínculo con {romance_name}: {romance.phase(i, total)}."
                             if loving and i < total else "")
    hard = fill(DILEMMA.format(dilema=main["dilema"])) if main.get("dilema") else ""  # una decisión dura por misión
    after = ("Después", "La aventura principal ha terminado. La historia sigue libre: consecuencias, relaciones, "
                        "nuevos rumbos.", "despues")
    places = world.get("localizaciones", [])

    if duration == FREE:  # modo libre (rumors.py): sin misión, actos ni final; la historia va donde la lleve el jugador
        return [steps[0], ("Historia libre", FREE_GUIDE, "despues")]

    def road(card_index: int) -> str:
        card = cards[card_index] if card_index < len(cards) else None
        return fill(plots.road(main, card))

    if duration not in DURATIONS:  # la aventura clásica
        steps.append((main["pasos"][0], propose, "mision"))
        for entry in places:
            name, _, rest = entry.partition(":")
            goal = rest.partition("| Objetivo:")[2].strip()
            steps.append((name.strip(), f"Viaje hasta {name.strip()}; por el camino, {road(len(steps))}. Luego, escena "
                                        "allí." + (f" Objetivo: {goal}." if goal else "") + scene_thread
                          + bond(len(steps) - 2, len(places)) + hard, "mision"))
        return steps + [(main["pasos"][1], fill(main["giro"]) + end_thread, "suceso"), climax, after]

    act1, act2, act3 = act_sizes(duration, world)
    faces = mission_faces(duration, world.get("rotacion", ""))
    count = 0  # mini-misiones ya puestas

    def missions(n: int, extra_last: str = "", extra_all: str = "") -> None:
        nonlocal count
        for k in range(n):
            i, key = count, faces[count]
            face = face_name(world, main["roles"], key) or "un rostro"
            focus = f" En esta parte cobra protagonismo {face} ({main['roles'][key]})."
            if i < len(places):
                name, _, rest = places[i].partition(":")
                title, goal = name.strip(), rest.partition("| Objetivo:")[2].strip()
                guide = (f"Viaje hasta {title}; por el camino, {road(len(steps))}. Luego, escena allí (al llegar, " + place_detail(style, prose) + ")."
                         + (f" Objetivo: {goal}." if goal else ""))
            else:  # aún no preparada (se prepara al llegar a su acto): el narrador improvisa
                title = f"Misión {i + 1}"
                guide = (f"Una nueva parte de la misión, en un lugar nuevo y con un objetivo que acerque al final; por "
                         f"el camino, {road(len(steps))}.")
            guide = (propose + " Después: " if i == 0 else "") + guide + focus + scene_thread + extra_all + bond(i, act1 + act2)
            guide += hard
            if k == n - 1 and extra_last:
                guide += " " + extra_last
            steps.append((title, guide, "mision"))
            count += 1

    missions(act1)  # lo extraño del final del acto I lo añade el narrador al llegar (ChatController._odd_event)
    v3 = world.get("forma") == SHAPE_VERSION
    if v3:  # forma 3: un acto (corta), dos (media) o tres (larga); sin subtrama ni segunda revelación
        frame = (f" Que empuje la forma de esta historia: {world['estructura_ambiente']}."
                 if world.get("estructura_ambiente") else "")
        if act2:  # tres actos: el enlace, y la revelación a mitad del acto II
            steps.append((main["enlace"][0], fill(main["enlace"][1]) + frame, "suceso"))
            spot = min(int(world["revelacion_en"]), act2) if str(world.get("revelacion_en", "")).isdigit() else (act2 + 1) // 2
            for n in range(act2 + 1):
                if n == spot:
                    title, text = REVELATIONS.get(world.get("revelacion", ""), main["revelacion"])
                    steps.append((title, fill(text), "suceso"))
                if n < act2:
                    missions(1)
        moment = (f" En esta ambientación, con el giro llega además: {world['momento_ambiente']}."
                  if world.get("momento_ambiente") else "")
        steps.append((main["pasos"][1], fill(main["giro"]) + moment + frame + end_thread, "suceso"))
        missions(act3, f"Es la preparación del golpe final: que el protagonista elija cómo y dónde enfrentarse a "
                       f"{adversary or 'su adversario'}.")
        return steps + [climax, after]
    v2 = world.get("forma") == "2"
    frame = (f" Que empuje la forma de esta historia: {world['estructura_ambiente']}."
             if v2 and world.get("estructura_ambiente") else "")
    steps.append((main["enlace"][0], fill(main["enlace"][1]) + frame, "suceso"))
    spot = lambda key, default: min(int(world[key]), act2) if str(world.get(key, "")).isdigit() else default
    reveals = {}  # misiones del acto II que van antes → revelaciones que llegan ahí
    if not (v2 and duration == "corta"):  # la corta, lineal: sin revelación (forma 2)
        reveals.setdefault(spot("revelacion_en", (act2 + 1) // 2), []).append(  # mundos de antes: a la mitad
            REVELATIONS.get(world.get("revelacion", ""), main["revelacion"]))
    if v2 and world.get("segunda_revelacion"):
        second = REVELATIONS.get(world["segunda_revelacion"], main["revelacion"])
        if second in [r for rs in reveals.values() for r in rs]:
            second = main["revelacion"]
        reveals.setdefault(spot("segunda_en", act2), []).append((second[0] + " (II)", second[1]))
    subplot = (f" Subtrama de esta aventura (hilo propio, que avance aquí): {world['subtrama']}."
               if v2 and world.get("subtrama") else "")
    for n in range(act2 + 1):
        for title, text in reveals.get(n, []):
            steps.append((title, fill(text), "suceso"))
        if n < act2:
            missions(1, "Cierra la subtrama antes del giro." if subplot and n == act2 - 1 else "", subplot)
    moment = (f" En esta ambientación, con el giro llega además: {world['momento_ambiente']}."
              if v2 and world.get("momento_ambiente") else "")
    steps.append((main["pasos"][1], fill(main["giro"]) + moment + frame + end_thread, "suceso"))
    missions(act3, f"Es la preparación del golpe final: que el protagonista elija cómo y dónde enfrentarse a "
                   f"{adversary or 'su adversario'}.")
    return steps + [climax, after]


# --- las mini-misiones de los actos II y III: se preparan al llegar, con lo que ya ha pasado ---

MISSIONS_PROMPT = """Continúas una historia interactiva. Prepara las siguientes partes de la misión.
Tipo de historia: {genres}. {tone}
EL TIPO DE HISTORIA MARCA EL TONO Y LA ESCALA, por encima de todo lo demás. {scale}
{plot}
{premise}Protagonista: {player}. Lo que busca y lo que le pesa tienen que notarse en los momentos y en el objetivo de \
cada parte.
El mundo:
{world}
Lugares que ya han salido: {old_places}.
Personajes que existen: {people}. No inventes personajes con nombre: si hace falta alguien nuevo, sin nombre.
Lo que ha pasado en la historia:
{story}
Momento de la aventura: {moment}
{spine}{event}Devuelve solo JSON con localizaciones: {places} Lugares nuevos, distintos de los anteriores, coherentes con lo que \
ha pasado. {places_names}, sin repetir ninguno ya usado ni estos: {banned}. En los nombres evita palabras gastadas: {banned_words}.
{language}
"""
# el gran momento al que se acaba de llegar (enlace, revelación, giro o clímax): su plantilla es la intención; la IA
# la concreta con lo que ha pasado de verdad, para que no parezca escrito antes de empezar
EVENT_PROMPT = """El gran momento al que llega ahora la historia: {title}. Lo que debe ocurrir, en general: {guide}
{final}Escribe en «momento» cómo ocurre en ESTA historia (máximo 50 palabras): concreto, con los personajes, lugares y \
decisiones que ya han salido, y que sea consecuencia de lo que el protagonista ha hecho. Respeta la intención de lo \
que debe ocurrir; no lo resuelvas ni cierres la historia.
"""
# al empezar una parte nueva de la aventura (tras el enlace, la revelación o el giro): cómo acabó la anterior y qué
# persigue el protagonista en esta. Así la parte nueva tira de lo vivido en la anterior sin estar escrita de antemano
PART_PROMPT = """Empieza una parte nueva de la aventura. Escribe también:
- cierre: cómo terminó la parte anterior (máximo 50 palabras): lo que el protagonista consiguió y decidió, y lo que \
quedó abierto.
- objetivo_parte: lo que el protagonista persigue ahora, en esta parte (máximo 15 palabras, empezando por un verbo \
en infinitivo): concreto, consecuencia de lo que hizo y de lo que quedó abierto, y que le acerque al objetivo final; \
tiene que ser """ + RESULT_RULE + """. Si lo que ha hecho el protagonista no encaja con lo previsto, manda lo que ha \
hecho.
"""
# el esqueleto (spine.py, escrito al empezar): hacia dónde tiene que llevar esta parte. Si el jugador se ha salido del
# plan y su hito ya no puede ocurrir, se reescribe; el secreto y el final, nunca
SPINE_PROMPT = """El esqueleto de la historia (fijo, escrito al empezar; los momentos y los lugares llevan hacia ahí):
{toward}
"""
HITO_PROMPT = """- hito: lo que tiene que ser verdad al acabar esta parte (máximo 18 palabras, con sujeto, verbo y nombre \
propio). Si el del esqueleto aún puede ocurrir con lo vivido, cópialo; si choca con lo que ha hecho el protagonista, \
reescríbelo para que lleve igual al mismo final.
"""
# la carta del acto que empieza (la tirada de la historia, omens.py): el rumbo de esta parte, sin fijar lo que pasa
ACT_RULE = ("La tirada de la historia marca el rumbo de este acto con esta carta: {card}. Interprétala de forma "
            "concreta (sin nombrarla) para el objetivo de esta parte y el momento, siempre a partir de lo vivido.\n")
MOMENTS = {"enlace": "acaban de descubrir que lo extraño y la amenaza están unidos; ahora toca llevar la lucha al "
                     "adversario y ganar terreno.",
           "revelacion": "se acaba de descubrir algo que lo cambia todo y lo ganado se tambalea; toca "
                         "recuperarse y seguir avanzando.",
           "crisis": "acaba de estallar lo que acechaba y todo está en juego; toca preparar el golpe final."}


def prepare_event(client, setup: dict, story: str, start: int, count: int, moment: str, used: list[str] = (),
                  event: tuple[str, str] = (), part: dict | None = None, act: str = "",
                  toward: str = "", plan: list[str] = ()) -> tuple[list[str], str]:
    """Al llegar a un gran momento: (lugares de las mini-misiones `start`..`start+count-1`, «Nombre: descripción | Objetivo: …»; cómo
    ocurre ese momento en esta historia, según lo vivido). `event`: (título, guía de la plantilla); sin él, "".
    Con count 0 solo se escribe el momento. `part`: si llega (un dict), se pide además el cierre de la parte anterior y
    el objetivo de la nueva, y se guardan en él («cierre», «objetivo» y, con esqueleto, «hito»). `toward`: el
    esqueleto de esta parte (spine.toward_line); `plan`: una línea por misión (spine.py), para sus lugares.
    Lanza OSError si la IA falla y ValueError si no responde JSON."""
    world, main = setup["mundo"], plots.main(setup)
    prompt = MISSIONS_PROMPT.format(
        genres=kinds(setup), tone=tone_line(setup), scale=scale_rule(setup),
        plot=plot_fields(setup)["plot"], world=narrator_view(world, titles(setup)), premise=premise(setup),
        player=player_line(setup),
        old_places=", ".join(_place_names(world)) or "ninguno", story=story or "(sin resumen)",
        moment=MOMENTS.get(moment, ""), places=places_rule(setup, count, main["roles"], start=start, plan=plan,
                                                                used=[*used, *_place_names(world)]) if count else
        "una lista vacía (no hacen falta lugares).",
        event=EVENT_PROMPT.format(title=event[0], guide=event[1], final=(
            f"El objetivo final de la aventura, que no cambia: {world['objetivo_final']} Que este momento acerque o "
            "complique el camino hacia él.\n") if world.get("objetivo_final") else "")
        + (PART_PROMPT if part is not None else "")
        + (ACT_RULE.format(card=act) if part is not None and act else "")
        + (HITO_PROMPT if part is not None and toward else "") if event else "",
        spine=SPINE_PROMPT.format(toward=toward) if toward else "",
        people=", ".join(r.partition(":")[0].strip() for r in world.get("rostros", [])) or "ninguno",
        banned=", ".join([*BANNED_NAMES, *used]), banned_words=", ".join(BANNED_WORDS), language=LANGUAGE,
        **names_fields(setup))
    place = {"type": "object", "properties": {k: _TEXT for k in ("nombre", "descripcion", "objetivo", "porque")},
             "required": ["nombre", "descripcion", "objetivo", "porque"]}
    properties = {"localizaciones": {"type": "array", "items": place}} | ({"momento": _TEXT} if event else {})
    if event and part is not None:
        properties |= {"cierre": _TEXT, "objetivo_parte": _TEXT} | ({"hito": _TEXT} if toward else {})
    data = client.chat_json([Message("user", prompt)], {"type": "object", "properties": properties,
                                                        "required": list(properties)},
                            temperature=0.8, max_tokens=EVENT_TOKENS)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    data["localizaciones"] = fix_objectives(client, data.get("localizaciones"), world.get("mision", ""))
    known = {n.lower() for n in _place_names(world)}
    happens = _text(data.get("momento"), 60) if event else ""
    if event and part is not None:
        part["cierre"] = _text(data.get("cierre") or "", 60)
        part["objetivo"] = _text(data.get("objetivo_parte") or "", 18).rstrip(".")
        if toward and data.get("hito"):
            part["hito"] = _text(data["hito"], 18).rstrip(".")
    return [p for p in _places(data.get("localizaciones"), count) if p.partition(":")[0].strip().lower() not in known
            and not any(_clashes(word, [*BANNED_NAMES, *used]) for word in p.partition(":")[0].split()
                        if word[:1].isupper())][:count], happens  # «Torre Vark»: cuenta cada nombre propio


# --- el objetivo de cada mini-misión, al día con lo que ha pasado ---
# Los objetivos de los lugares se escriben al crear la aventura. En la partida de Celeste (Miguel, 7 dic 2026), al
# llegar a «La Sota» salió «Convencer a la muchacha de las trenzas para que os deje pasar», cuando la muchacha ya les
# había abierto en la aventura anterior y Teles había decidido ir al archivo a quemar el pliego. Al llegar a cada
# mini-misión, una llamada corta lo deja como está si aún encaja o lo cambia por el paso real desde donde va la historia

GOAL_MIN_WORDS = 4
INFINITIVE = re.compile(r"^[a-záéíóúñ]+(ar|er|ir|ír)(se|te|le|la|lo|les|los|las|me|nos|selo|sela)?$")
REFRESH_PROMPT = """Una historia interactiva llega a una parte nueva de su misión. Lo planeado para esta parte se escribió \
al empezar la aventura y puede que ya no encaje con lo que ha pasado.
Misión: {mission}
{toward}Esta parte ocurre en (o empieza en): {title}. Lo planeado: {planned}.
Lo que ha pasado (lo último, al final):
{story}
Hechos: {facts}
Ya conseguido o entregado (no lo pidas otra vez, ni con otras palabras): {done}
{kinds}Devuelve solo JSON con objetivo y porque:
- objetivo: lo que el protagonista tiene que conseguir ahora, en una frase entera que se entienda sola: verbo en \
infinitivo + qué + con quién o dónde, de 5 a 14 palabras. Tiene que ser {result}. Si lo planeado \
aún tiene sentido, déjalo igual o retócalo. Si ya se ha hecho, ya no hace falta o choca con lo ocurrido, escribe el \
siguiente paso de verdad hacia la misión desde donde está la historia (lo que los personajes ya han decidido hacer, si \
lo han dicho). Solo nombres que ya salen aquí.
- porque: por qué ese objetivo acerca a la misión, de 4 a 12 palabras, en minúscula y sin la palabra «porque», con su verbo («es la única que conoce la ruta», no «necesario para la ruta»).
- clave: lo que el protagonista descubre o consigue al cumplir ese objetivo, concreto y ya decidido (qué es, quién lo \
sabe o lo tiene, dónde está), de 8 a 25 palabras. Si el objetivo es averiguar o descifrar algo, aquí va la respuesta \
misma («la cifra es la fecha en que Antonio vendió la casa de los Robles»), no «la verdad sobre…».
- pistas: dos pistas cortas (menos de 15 palabras cada una) que acercan a la clave sin darla entera: quién puede \
contar algo, qué se puede mirar o dónde buscar.
{language}"""
REFRESH_SCHEMA = {"type": "object", "properties": {"objetivo": _TEXT, "porque": _TEXT, "clave": _TEXT,
                                                   "pistas": {"type": "array", "items": _TEXT}},
                  "required": ["objetivo", "porque", "clave", "pistas"]}


# palabras en -ar/-er/-ir tras «porque» que no son un infinitivo («porque el lugar…» no llega aquí: va tras el artículo)
NOT_INFINITIVE = {"lugar", "mujer", "poder", "deber", "placer", "hogar", "ser", "estar", "hay", "altar", "par", "mar",
                  "taller", "ayer", "collar", "pilar", "militar", "familiar", "particular", "popular", "nadir"}


def tidy_goal(text: str, names: list[str] = ()) -> str:
    """Un objetivo bien escrito para la barra y el narrador: mayúscula al principio, sin punto final ni comillas, y
    «porque» seguido de minúscula salvo nombre propio («porque Es quien controla…» → «porque es quien controla…»)."""
    text = " ".join(str(text).split())
    # partidas completas (9 dic): «en el Archivo,.», «,,», «porque necesario…» y «porque proteger…»
    text = re.sub(r"\s*,(\s*,)+", ",", text).strip(" .,«»\"")
    # «Debes conseguir el sello…» (comprobación, 9 dic: la misión del mundo como objetivo) → «Conseguir el sello…»
    text = re.sub(r"^(debes|tienes que|hay que|has de|necesitas)\s+", "", text, flags=re.IGNORECASE)
    if not text:
        return ""
    text = re.sub(r"\bporque (necesario|imprescindible|importante|urgente|vital|clave)\b", r"porque es \1", text)
    text = re.sub(r",?\s+porque\s+(\w+(?:ar|er|ir))(\s|$)",
                  lambda m: (m.group(0) if m.group(1).lower() in NOT_INFINITIVE else f", para {m.group(1)}{m.group(2)}"),
                  text)
    text = text[:1].upper() + text[1:]
    firsts = {n.split()[0] for n in names if n and n.split()}
    by_lower = {f.lower(): f for f in firsts}

    def lower(m: re.Match) -> str:
        word = m.group(2)
        if word.lower() in by_lower and word != by_lower[word.lower()]:  # «porque elvira…» → «porque Elvira…»
            return m.group(1) + by_lower[word.lower()]
        return m.group(0) if word in firsts or word.isupper() else m.group(1) + word[:1].lower() + word[1:]
    text = re.sub(r"(,?\s+porque\s+)(\w+)", lower, text)
    for name in names:  # los nombres completos, con su mayúscula («don álvaro» → «Don Álvaro»)
        if name and " " in name:
            text = re.sub(rf"\b{re.escape(name)}\b", name, text, flags=re.IGNORECASE)
    return text


def goal_ok(text: str) -> bool:
    """¿Se puede enseñar? Una frase de verdad que empieza por un verbo en infinitivo («Recuperar…», «Convencerle…»)."""
    words = text.split()
    return len(words) >= GOAL_MIN_WORDS and bool(INFINITIVE.match(words[0].lower().strip("¿¡«")))


def condition(goal: str) -> str:
    """El objetivo sin su «porque…» (Miguel, 8 dic): lo que comprueba el analista (le estorbaba para decidir) y lo que
    se ve en el aviso «Ahora: …». Lo que va detrás («(en El Archivo)», la clave de la misión) se queda."""
    return re.sub(r",?\s+porque\s[^(;]*?(?=\s\(en\s|;|$)", "", goal, count=1).strip(" .,")


def refresh_goal(client, mission: str, title: str, planned: str, story: str, facts_text: str = "",
                 done: list[str] = (), names: list[str] = (), toward: str = "", kinds: str = "") -> dict:
    """Al llegar a una mini-misión, una sola llamada: {"objetivo": «X, porque y» al día con lo que ha pasado ("" si
    lo que propone no es una frase de objetivo: entonces se queda el planeado), "clave": lo que se descubre o consigue
    al cumplirlo, "pistas": [dos pistas]}. La clave es la respuesta escrita de la misión (Miguel, tanda 3: con
    objetivos como «descifrar la cifra», el narrador no sabía la respuesta y la escena daba vueltas 8 turnos).
    {} si la IA falla. `toward`: el esqueleto de esta parte (spine.toward_line): el objetivo lleva hacia su hito."""
    prompt = REFRESH_PROMPT.format(mission=mission or "-", toward=(
        f"El esqueleto de la historia (el objetivo tiene que llevar hacia aquí):\n{toward}\n" if toward else ""), title=title, planned=planned or "-", story=story or "-",
                                   facts=facts_text or "-", done="; ".join(done) or "-", result=RESULT_RULE,
                                   kinds=(f"Objetivos propios de esta historia (que se note la trama, y no otra vez buscar un "
                                          f"documento o un registro si ya hubo uno): {kinds}\n" if kinds else ""),
                                   language=LANGUAGE)
    try:
        data = client.chat_json([Message("user", prompt)], REFRESH_SCHEMA, temperature=0.3, max_tokens=400)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    goal = tidy_goal(_text(data.get("objetivo", ""), 24).replace(".", ","), names)
    if process_goal(goal):  # «Convencer a…», «Investigar…»: un proceso no se sabe cuándo acaba; se queda el planeado
        goal = ""
    why = re.sub(r"^porque\s+", "", _text(data.get("porque", ""), 14).strip(" ."), flags=re.IGNORECASE).replace(".", ",")
    clues = data.get("pistas") if isinstance(data.get("pistas"), list) else []
    return {"objetivo": tidy_goal(f"{goal}, porque {why}" if why else goal, names) if goal_ok(goal) else "",
            "clave": _text(data.get("clave", ""), 30).rstrip("."),
            "pistas": [c for c in (_text(c, 18).rstrip(".") for c in clues if isinstance(c, str)) if c][:2]}


TITLE_STOP = {"de", "del", "la", "el", "los", "las", "en", "con", "a", "al", "para", "y", "que", "un", "una", "por",
              "sobre", "su", "sus"}


def goal_title(goal: str) -> str:
    """El título de una misión sin lugar preparado, sacado de su objetivo («Obtener la aprobación de la Reina para…» →
    «La aprobación de la Reina»): mejor que «Misión 3» (partidas completas, 9 dic)."""
    words = goal.split(", porque")[0].split()[1:7]
    while words and words[0].lower() in ("a", "al"):  # «Localizar a Sara…» → «Sara…»
        words.pop(0)
    words = words[:5]
    while words and words[-1].lower().strip(",.") in TITLE_STOP:
        words.pop()
    title = " ".join(words).strip(" ,.")
    return title[:1].upper() + title[1:]


def repeats_goal(goal: str, done: list[str]) -> bool:
    """¿Es casi el mismo objetivo que uno ya hecho? (Partida de Sanae: tras «Convencer a Haruki de cruzar» vino
    «Pedirle a Haruki que cruce sin apuesta».) Dos tercios de sus palabras con contenido en común, sin el «porque»."""
    words = _stems(goal.split(", porque")[0])
    for old in done:
        before = _stems(old.split(", porque")[0])
        if words and before and len(words & before) >= max(2, round(2 * min(len(words), len(before)) / 3)):
            return True
    return False


# --- cuando una mini-misión se acaba por tiempo: que pase algo de verdad ---
# El «empuje» le pedía al narrador que acercara al protagonista al objetivo, y Gemma lo ignoraba (tanda 3: 4 turnos de
# empuje sin cambio). Ahora, en el último turno de la misión, el juego escribe lo que ocurre: con la carta del paso
# derecha, alguien trae lo que se buscaba; invertida, el rival se adelanta y se sabe a un precio

SEEK_WORDS = re.compile(r"\b(averigu|descubr|descifr|encontr|busc|investig|saber|desentra|identific|localiz|"
                        r"entender|comprend|interrog|sonsac)", re.IGNORECASE)


def clue_line(key: dict, turns: int, most: int, goal: str = "") -> str:
    """Lo que el narrador sabe de la misión (su clave y sus pistas) y cuándo soltarlo, según los turnos que lleva.
    Sin clave (si la llamada falló), una regla corta, solo si el objetivo es averiguar o encontrar algo."""
    if not key or not key.get("clave"):
        return "Lo que hay que averiguar, decídelo tú y dalo cuando lo busque." if SEEK_WORDS.search(goal) else ""
    clues = "; ".join(key.get("pistas") or [])
    late = turns >= max(most // 2, 2)
    when = ("Ya toca: si el protagonista busca con sentido, dale la clave entera este turno." if late else
            "Si el protagonista busca, pregunta o actúa con sentido, dale una pista nueva; a la segunda o tercera, "
            "la clave entera.")
    return (f"Clave de esta misión (tú la sabes; el protagonista aún no): {key['clave']}."
            + (f" Pistas que puedes dar: {clues}." if clues else "") + f" {when} Cada turno de búsqueda trae algo "
            "nuevo: nadie da largas.")


def outcome_line(key: dict, goal: str, helper: str, rival: str, reversed_card: bool) -> str:
    """El último turno de una misión que no se ha cumplido: lo que pasa sí o sí, escrito por el juego."""
    clue, aim = (key or {}).get("clave", ""), goal.split(", porque")[0].rstrip(". ")
    # el objetivo es lo que se consigue; la clave, cómo (partida de Sirea: la clave era dónde estaban los apuntes y
    # el cierre solo contaba eso, mientras el panel decía «Conseguido: Recuperar los apuntes»)
    what = (f"{aim} (lo que faltaba: {clue})" if aim and clue else aim or clue or "lo que buscaba el protagonista")
    if reversed_card:
        who = rival or "quien se opone al protagonista"
        return (f"ESTE TURNO, sin falta, se cierra esta misión: {who} se adelanta. Que el protagonista se entere de "
                f"esto o lo consiga, pero a un precio (algo se pierde, alguien sale herido o {who} se lleva ventaja): "
                f"{what}. Narra cómo pasa, con claridad; después, la historia sigue adelante.")
    who = helper or "alguien de la historia"
    return (f"ESTE TURNO, sin falta, se cierra esta misión: {who} aparece o actúa y trae lo que faltaba. Que el "
            f"protagonista se entere de esto o lo consiga: {what}. Narra cómo pasa, con claridad; después, la historia "
            "sigue adelante.")
