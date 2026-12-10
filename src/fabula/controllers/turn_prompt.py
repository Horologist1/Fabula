"""Lo que recibe el narrador en cada turno: el mundo, la escena, el pulso, el suceso nuevo y la voz.

Todo lo que se le dice a la IA que narra se arma aquí, en un solo sitio, para que una regla no acabe repetida o
contradicha en otra parte (auditoría del 5 dic 2026). ChatController (chat.py) hereda de TurnPrompt; lo demás
(guardar, analizar, retratos, pruebas) sigue en chat.py."""
import re
import unicodedata
import zlib

from fabula.models.characters import (PRONOUNS, PROFILE, ROLE, WANTS, Character, CharacterBook,
                                      mentioned)
from fabula.models.conversation import Message
from fabula.models import feelings as feel
from fabula.models.story import Story
from fabula.models.tarot import label
from fabula.models import trial
from fabula.models import consequences as conseq
from fabula.models import arcs, cast, decisions, elements, facts, memory, offscreen, persona, plots, relics, threads
from fabula.models.narrator_prompt import beat_intensity, deal_shape, voice_block
from fabula.models import layers, repeats
from fabula.models.ideas import CLOSING_SEEDS, ENDING_SEEDS, ODD_SEEDS, ideas
from fabula.models.world import (definers, MINOR_LOVE, face_name, is_minor, age_rule, APTITUDES, intensities, fantasy_rule, ROMANCE_ROLE, aptitudes, custom_feelings, free_names, spare_line, narrator_view, place_line, kinds, setting_turn, player_line, scale_rule, titles, romance_wish)
from fabula.models.steps import FREE, adventure_kinds, adventure_steps, clue_line, goal_title, outcome_line, step_faces
from fabula.models import romance, libre, spine, suitors


MAX_PRESENT = 3          # personajes en escena con ficha completa para el narrador
MAX_ABSENT = 6           # personajes fuera de escena que se le recuerdan (los vistos más recientemente)
RECENT_TURNS = 6         # turnos que el narrador recibe enteros; los anteriores, resumidos
LOG_SENT = 12            # líneas del registro de la aventura que recibe el narrador (una por paso terminado)
SUMMARY_SENT = 15        # trozos de resumen que se envían (~40 tokens cada uno)
MAX_STEP_TURNS = 6       # tope de turnos de un suceso o de un clímax sin reloj (las misiones no tienen tope: ver abajo)
# las misiones no se cierran por tiempo (Miguel, 10 dic, partida de Dario: las dos misiones se cerraron a los 6 turnos,
# una con Berta recién aparecida y otra delante de la furgoneta). Cuentan los turnos ATASCADOS (state "atascado": el
# analista no ve avance, la charla no cuenta): a STUCK_HELP el mundo echa una mano (pulso «empuje»); a STUCK_ASK se
# pregunta al jugador si sigue o lo deja atrás (y si lo deja, queda pendiente: state "misiones_pendientes")
STUCK_HELP = 3
STUCK_ASK = 6
# el ritmo da forma a las misiones (Miguel): (turnos mínimos, máximos) de cada mini-misión. Tranquilo: más largas y
# empiezan con un respiro; trepidante: cortas y empiezan con tensión. Antes 3-12 / 2-10 / 1-7: en la tanda 3 la
# primera misión duraba 11-14 turnos y una partida corta no pasaba del paso 3 de 7 en 20 turnos; así cabe en unos 25
STEP_TURNS = {"tranquilo": (3, 8), "equilibrado": (2, MAX_STEP_TURNS), "trepidante": (1, 4)}


def step_turns(setup: dict) -> tuple[int, int]:
    return STEP_TURNS.get(setup.get("ritmo"), STEP_TURNS["equilibrado"])
PUSH_TURNS = 2           # los últimos turnos antes de ese tope: el pulso empuja hacia el paso en vez de cortarlo de golpe
COMEBACK_GAP = 6         # turnos sin tocar un hilo o sin ver a un rostro para que el pulso lo traiga de vuelta
COMEBACK_EVERY = 5       # turnos entre una vuelta y la siguiente
RISE = 0.3               # cuánto sube la probabilidad de tensión del principio al final de la aventura
DEADLINE_TURNS = 6       # turnos desde que se fija un plazo hasta que llega (en las pruebas, nunca llegaba)
CHALLENGE_AFTER = 1      # turnos de una misión antes de que aparezca su reto (con mecánicas, una vez por misión)
CHALLENGE_FRESH = 3      # turnos en que se le recuerda al narrador que el obstáculo solo cae si el jugador lo supera
PAST_FIRST = 4           # «Lo que te pesa» (world.DEFINERS) no vuelve antes de este turno…
PAST_EVERY = 10          # …ni más a menudo que esto; si lo afrontas, Influencia (ChatController._face_past)
PAST_WINDOW = 2          # turnos tras volver en los que afrontarlo cuenta
SEEK_FIRST = 6           # «Lo que buscas» (Paloma, PLAN 3.2): su tentación, no antes de este turno…
SEEK_FREE_PART = 15      # …y una por parte (sin partes, en el modo libre, una cada tantos turnos)
OPPOSE_AFTER = 2         # turnos de una misión antes de que lo que amenaza actúe en escena (una vez por misión)
THEME_TURNS = 3          # turnos seguidos con el mismo tema para pedir que algo cambie
STUCK_TURNS = THEME_TURNS + 3  # si ni así cambia, un suceso forzado
# partida de Sanae (8 dic): la crisis y el clímax escritos («la profecía de la monja ciega…») y el elemento de la
# misión (la profecía) no salieron nunca en el relato. Lo que tiene que salir en un paso es el suceso del turno hasta
# que el analista lo ve contado, como mucho estos turnos (si no, se deja: mejor seguir que atascarse)
MUST_TELL_TRIES = 3
# además de lo primero, el analista mira si también han salido estos de la cola (dos elementos en un mismo turno)
ALSO_TELL = 2
# y Haruki, ya convencido, ponía una condición nueva cada turno: lo logrado se respeta estos turnos después
DONE_TURNS = 2
SCENE_TURNS = 5          # turnos en el mismo lugar para sugerir cerrar la escena con una elipsis
RECALL_EVERY = 4         # cada cuántos turnos alguien saca de pasada algo que hiciste o dijiste antes
CLIMAX_CLOCK = 4         # casillas del reloj del clímax: un éxito total marca 2 y uno con precio, 1
CLIMAX_TURN_LIMIT = 10   # con reloj: si en estos turnos no se llena, el clímax termina igualmente (que nunca se atasque)
# Partidas completas (9 dic): en las tres el clímax pasó por tiempo sin enfrentamiento y el epílogo lo contó en un
# párrafo. Ahora, al CLIMAX_FACE_AT turno del clímax lo que amenaza entra en escena, y el último turno lo decide
CLIMAX_FACE_AT = 2
DILEMMA_AT = 2           # el turno de cada misión (contando desde 0) en que se plantea su dilema
# el pulso de cada turno lo echa Python a suertes, según el ritmo elegido (no la IA, que tiende a meter peligro siempre):
# ritmo → (probabilidad de tensión, máximo de turnos de tensión seguidos, máximo de respiros seguidos)
RHYTHM = {"tranquilo": (0.35, 1, 3), "equilibrado": (0.5, 2, 2), "trepidante": (0.65, 3, 1)}
PULSE = {
    # «tension» se completa con la tensión propia de la trama (plots.py: en romance, emocional, no peligro)
    "tension": "Pulso de este turno: tensión. Trae {tension}, aunque sea pequeño, ligado al tema de la escena y "
               "que estorbe o complique la misión.",
    "prueba_suave": "Ya ha habido mucha tensión seguida: narra el resultado de la prueba sin añadir complicaciones "
                    "nuevas, y que al final la escena respire.",
    "respiro": "Pulso de este turno: respiro. Nada de peligros ni problemas nuevos: calma, cercanía, humor, un "
               "descubrimiento o un momento entre personajes. Cierra con un gancho suave.",
    "empuje": "Pulso de este turno: la escena no avanza. Que algo o alguien le dé al protagonista una pista nueva de "
              "esta misión (una noticia, una visita, algo que aparece). Nadie repite lo dicho.",
    # «desenlace» se completa con lo que pasa sí o sí (steps.outcome_line): el último turno de una misión sin cumplir
    "desenlace": "",
    # el clímax (partidas completas, 9 dic): se completan en _climax_line con el objetivo final y quien se opone
    "enfrenta": "",
    "climax": "",
    "decide": "",
    # una vez por misión, el dilema de su trama en escena (partidas completas, 9 dic: estaba en la guía y no salía nunca)
    "dilema": "Pulso de este turno: una decisión dura. {dilema} Plantéala ya en escena, con las dos salidas claras "
              "y lo que cuesta cada una, y deja que elija el jugador (no decidas por él).",
    "rol": "Pulso de este turno: el jugador está roleando (charla, gestos, un momento con alguien). Acompáñalo: que "
           "le respondan con naturalidad y a la medida de lo que dice o hace; sin peligros, complicaciones, noticias "
           "ni empujones hacia la misión, y sin forzar consecuencias. Deja la conversación abierta para que siga.",
    # «retomar» se completa con lo que vuelve (_comeback): un hilo antiguo o un rostro que lleva tiempo sin salir
    "retomar": "Pulso de este turno: vuelve algo que se había quedado atrás: {retomar} Tráelo desde el tema de la "
               "escena, sin forzarlo y sin peligros nuevos.",
}


# No todo turno tiene que avanzar ni tener consecuencias (Miguel): si el jugador solo charla o rolea, el narrador le
# acompaña (pulso «rol») y el turno no cuenta para el tope del paso. Se reconoce sin IA: diálogo o gestos sociales,
# y ninguna acción de las que mueven la historia
ROLEPLAY_WORDS = re.compile(r"\b(digo|dices|le digo|les digo|pregunto|le pregunto|respondo|contesto|cuento|le cuento|"
                            r"hablo|charlo|bromeo|sonrío|me río|asiento|suspiro|abrazo|saludo|brindo|bebo|"
                            r"me siento|escucho|miro a|le miro|la miro|lo miro|me presento|invito|agradezco|confieso)\b",
                            re.IGNORECASE)
ACTION_WORDS = re.compile(r"\b(ataco|atacar|golpeo|disparo|corro|huyo|escapo|robo|entro|salgo|abro|fuerzo|busco|"
                          r"registro|investigo|sigo a|persigo|me escondo|salto|trepo|lucho|desenvaino|voy a|vamos a|"
                          r"me voy|nos vamos|cojo|agarro|amenazo|mato|rompo|quemo|empujo)\b", re.IGNORECASE)


# Viajes y esperas en una línea: «voy al puerto» no necesita un turno de camino, salvo que pase algo
TRAVEL_WORDS = re.compile(r"\b(voy|vamos|me voy|nos vamos|me dirijo|nos dirigimos|viajo|viajamos|camino|caminamos|"
                          r"me marcho|nos marchamos|me largo|nos largamos|parto|partimos|regreso|regresamos|vuelvo|"
                          r"volvemos) (a|al|hacia|hasta|para)\b(?! \w+(ar|er|ir|arme|erme|irme)\b)|\b(espero|esperamos|duermo|dormimos|descanso|"
                          r"descansamos) (hasta|a que)\b", re.IGNORECASE)
# Saltos de tiempo (tanda 2: «tres días después, ya en la capital» y quien estaba en la escena aparecía allí)
TIME_JUMP = re.compile(r"\b((un|una|dos|tres|cuatro|cinco|seis|siete|unos|unas|varios|varias|algunos|algunas|\d+) "
                       r"(horas?|días?|semanas?|meses|mes|años?) (después|más tarde)|al día siguiente|a la mañana "
                       r"siguiente|a la noche siguiente|al otro día|pasan (los|unos|varios|\w+) días)\b", re.IGNORECASE)
# Con quién va: si se mueve en plural o dice con quién, no se deja a nadie atrás. Solo cuentan el verbo del viaje y
# «con» seguido de alguien (tanda 3: «el móvil que nunca tuvimos» no es ir acompañada)
COMPANY = re.compile(r"\b((?i:vamos|nos \w+|viajamos|caminamos|partimos|regresamos|volvemos|juntos|juntas|acompañ\w*|"
                     r"conmigo|con (él|ella|ellos|ellas|los demás|todos))|(?i:con) [A-ZÁÉÍÓÚÑ]\w+)\b")


def step_duration(setup: dict) -> str:
    """La duración que decide los pasos: «libre» en el modo libre (solo prólogo y juego libre, libre.py)."""
    return FREE if libre.free(setup) else setup.get("duracion", "")


def leaves_alone(text: str) -> bool:
    """El jugador se va o deja pasar el tiempo sin decir que nadie le acompañe: la escena de antes se queda atrás."""
    return bool((TRAVEL_WORDS.search(text) or TIME_JUMP.search(text)) and not COMPANY.search(text))


def travel_line(text: str) -> str:
    """Va justo antes de la voz (lo último que lee el narrador): Gemma se saltaba esta pauta dentro de la escena."""
    jump = TIME_JUMP.search(text)
    if not (jump or TRAVEL_WORDS.search(text)):
        return ""
    line = ("El jugador va a otro sitio o deja pasar el tiempo: cierra en una frase lo de antes, resume el camino o "
            "la espera y sitúale ya allí, salvo que por el camino pase algo que pida el paso o el pulso.")
    if jump:
        line += " Si pasan días, di en una frase qué ha cambiado entretanto."
    if leaves_alone(text):
        line += (" Si cambia de sitio, va solo: quien estaba con él se queda donde estaba y no aparece allí; solo está quien ya vivía o "
                 "esperaba en ese sitio.")
    return line


def stuck_line(state: dict, open_threads: list[str]) -> str:
    """Una escena atascada mucho rato (Gemma, tanda 2): este turno pasa algo, mejor si retoma un hilo abierto."""
    turns = state.get("tema_turnos", 0)
    if turns < STUCK_TURNS:
        return ""
    line = (f"La escena lleva {turns + 1} turnos sin moverse: este turno pasa algo que la cambia aunque nadie lo "
            "pida (alguien llega o se va, una noticia, un plazo que vence) y el jugador queda ante lo nuevo.")
    if open_threads:
        line += f" Mejor si viene de un hilo que quedó abierto: {threads.text_of(open_threads[0])}"
    return line


# lo que «hace pasar algo» y no se puede juntar con otra orden del mismo tipo: con todo a la vez, Gemma elegía al azar
# (tanda 3: «respiro, nada de problemas nuevos» + «llega el plazo» + «la escena está atascada» en el mismo turno)
PULSE_ORDERS = ("desenlace", "decide", "enfrenta", "dilema", "empuje", "retomar")  # pulsos que ya son el suceso del turno
URGENT_EVENTS = ("cierre", "plazo", "momento")                 # sucesos que no esperan (salvo al desenlace de la misión)


def one_order(pulse: str, event: str, line: str, stuck: bool) -> tuple[str, str, str]:
    """Una sola orden por turno (auditoría, Miguel eligió «una sola orden»). Devuelve (suceso, su línea, orden), con
    orden = «pulso» (manda el pulso), «suceso» (manda el suceso del director: el pulso no se envía), «atasco» (la
    escena atascada: tampoco va el pulso) o «» (nada especial: el pulso y las pautas suaves de escena).
    Por prioridad: el desenlace de la misión; un suceso urgente (plazo, cierre); un pulso que ya trae algo (empuje,
    retomar); el suceso del director (salvo si el jugador rolea: espera); la escena atascada; el pulso."""
    if pulse in ("desenlace", "decide") and event != "cierre":
        return "", "", "pulso"
    if event in URGENT_EVENTS:
        return event, line, "suceso"
    if pulse in PULSE_ORDERS:
        return "", "", "pulso"  # lo demás espera a otro turno
    if event and pulse != "rol":  # al rol no se le interrumpe con un suceso: espera a otro turno
        return event, line, "suceso"
    if stuck:  # pero una charla que lleva seis turnos dando vueltas, sí (tanda 3: Raúl repetía la misma pregunta)
        return "", "", "atasco"
    return "", "", "pulso" if pulse == "rol" else ""


# Percibir, buscar o recordar (Miguel: «Me paro a escuchar… ¿qué escucho?» debe pedir tirada sin pedirla aparte):
# no es charla, así que va al árbitro, que decide si hay algo que descubrir (tirada de percepción, sin preguntar)
PERCEPTION_WORDS = re.compile(r"(\b(me paro a (escuchar|mirar|observar)|aguzo|agudizo|presto atención|observo|examino|"
                              r"inspecciono|me fijo|rastreo|rebusco|husmeo|vigilo|espío|echo un vistazo|"
                              r"miro (a mi |a nuestro |)alrededor|intento (recordar|oír|ver|escuchar)|"
                              r"trato de (recordar|oír|ver|escuchar)|hago memoria|recuerdo (algo|si|haber|dónde|quién|"
                              r"qué)|qué (oigo|escucho|veo|noto|percibo|recuerdo|hay)|oigo algo|veo algo|noto algo)\b|"
                              r"^\s*(escucho|miro|oigo)\b)", re.IGNORECASE)


# Objetivos que no se cumplen nunca (Miguel, 7 dic, partida de Ilya: «Me matriculo» y el conserje pedía avales que
# nadie había mencionado; nueve turnos para matricularse). Si el jugador va directo a su objetivo, que salga o que
# falle por algo ya dicho, sin trabas nuevas; en modo libre, además, si lleva GOAL_STALL turnos con el mismo
GOAL_STALL = 6
_GOAL_SKIP = {"conse", "consi", "hacer", "tiene", "quier", "puede", "antes", "donde", "cuand", "despu", "sobre",
              "entre", "hasta", "desde", "contr", "porqu", "mient"}


def _stems(text: str) -> set[str]:
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return {w[:5] for w in re.findall(r"[a-z]{5,}", plain)} - _GOAL_SKIP


def goes_for_goal(text: str, goal: str) -> bool:
    """¿La acción del jugador va directa a su objetivo? («Me matriculo» → «Matricularse en la Cátedra»)."""
    return bool(goal) and bool(_stems(text) & _stems(goal.split(", porque")[0]))


def goal_line(text: str, goal: str, turns: int, free: bool) -> str:
    goal = goal.split(", porque")[0].rstrip(". ")
    if goes_for_goal(text, goal):
        return (f"El jugador va directo a su objetivo ({goal}): si es razonable, que lo consiga ya o que falle por "
                "algo ya dicho; no inventes requisitos nuevos.")
    if free and goal and turns >= GOAL_STALL:
        return f"El protagonista lleva {turns} turnos con «{goal}»: que se resuelva ya, sin trabas nuevas."
    return ""


def challenge_line(goal: str) -> str:
    return (f"Suceso de este turno: algo o alguien de la escena se interpone en el objetivo ({goal}) y solo se supera "
            "arriesgándose. Acaba con él delante.")


def is_perception(text: str) -> bool:
    return bool(PERCEPTION_WORDS.search(text.strip()))


# «¿Qué falta?», «¿ya está?», «¿podemos volver a casa?»: el jugador cree que ha cumplido o no sabe qué más hace falta.
# En la partida de Celeste lo preguntó cuatro veces y cada vez salía una exigencia nueva: ahora se le contesta claro y,
# a la segunda en la misma misión, se da por cumplida (chat._update_story, ASKS_TO_CLOSE)
DONE_ASK = re.compile(r"(qu[eé] (m[aá]s )?(falta|necesit\w*|hace falta|queda por hacer)|\bya est[aá]\b|est[aá] todo|"
                      r"todo (resuelto|hecho|listo)|hemos (terminado|acabado|cumplido)|"
                      r"(podemos|puedo|podremos) (volver|irnos|irme|marcharnos|ir a casa|salir))", re.IGNORECASE)
ASKS_TO_CLOSE = 2
EARNED_TURNS = 3  # turnos que tiene que durar una misión sin pruebas para dar un punto de ficha (chat)


def asks_done(text: str) -> bool:
    return bool(DONE_ASK.search(text))


def done_ask_line(goal: str) -> str:
    return (f"El jugador pregunta qué falta o si ya ha terminado: que alguien presente le conteste claro, en una frase, "
            f"qué falta exactamente para esto: {goal}. Si ya no falta nada, que quede claro que está hecho. Ninguna "
            "condición nueva.") if goal else ""


# Gestos románticos (Miguel, partida de Celeste: «para ser una partida de romance, las escenas de romance no me ha
# permitido desarrollarlas»). Cuánto se deja llevar el otro depende de cuánto le atraes (su ficha): con mucha atracción
# se puede rolear la escena entera, sin que la corten peligros ni prisas, sin tirada y sin gastar turno de la misión
ROMANCE_WORDS = re.compile(r"\b(bes[aeoá]\w*|beso|besos|acaricio|caricias?|le abrazo|nos abrazamos|me abraza|"
                           r"(le )?cojo (de )?la mano|le cojo de la mano|le tomo de la mano|le doy la mano|entrelazo|"
                           r"me pego|me arrimo|me acerco (a él|a ella|a elle|más|mucho)|coquete\w*|flirte\w*|ojitos|"
                           r"le guiño|escote|le susurro|seduzco|seducirle|seducirla|rozo su|le rozo|me acurruco|"
                           r"me apoyo en (él|ella|su hombro|su pecho))\b", re.IGNORECASE)
ROMANCE_FREE = 6.0       # atracción desde la que el personaje se deja llevar y la escena se puede rolear entera
ROMANCE_SHY = 4.0        # desde aquí corresponde a medias; por debajo, reacciona según lo que siente (puede negarse)


# Cada trama con su peso (Miguel, 7 dic): la charla que es el corazón de la trama principal no es una pausa
TERROR_CALM = " Es una historia de terror: aunque nada ataque, la inquietud no se va del todo (un ruido, algo fuera de sitio)."


def main_plot(setup: dict) -> str:
    """La trama principal de la partida (la primera); "" sin ninguna."""
    return (setup.get("trama") or [""])[0]


def is_romantic(text: str) -> bool:
    return bool(ROMANCE_WORDS.search(text))


def romance_line(name: str, attraction: float, minor: bool = False) -> str:
    """Hasta dónde llega la escena romántica con `name`, según cuánto le atraes (sin números para el narrador).
    `minor`: protagonista de 14 a 17 años, un primer amor inocente (como mucho un beso)."""
    how = feel.word("atracción", attraction)
    if attraction >= ROMANCE_FREE and minor:
        return (f"Momento romántico con {name} ({how}): corresponde, con la timidez de un primer amor (confidencias, "
                "cogerse de la mano, como mucho un beso). Nada más íntimo. Este turno nadie lo interrumpe.")
    if attraction >= ROMANCE_FREE:
        return (f"Momento romántico con {name} ({how}): corresponde y deja que la escena se desarrolle sin prisa, al "
                "ritmo del jugador (besos, caricias, confidencias). Este turno nadie lo interrumpe ni lo aplaza: sin "
                "peligros, prisas, avisos ni campanas, y sin regatear el gesto. Lo más íntimo, con una elipsis.")
    if attraction >= ROMANCE_SHY:
        return (f"Momento romántico con {name} ({how}): corresponde con timidez o a medias, y puede dejarse llevar si "
                "el momento acompaña. Sin interrupciones de fuera.")
    return (f"Gesto romántico hacia {name}, a quien aún no le atraes lo bastante ({how}): reacciona según lo que "
            "siente (sorpresa, apuro, curiosidad o una negativa amable), sin humillar ni cortar la escena con peligros.")


def is_roleplay(text: str) -> bool:
    """¿Es un turno de rol (charla, gestos con alguien) sin una acción que mueva la historia?"""
    text = text.strip()
    if text and is_romantic(text) and not ACTION_WORDS.search(ROMANCE_WORDS.sub("", text)):
        return True  # «le cojo de la mano» es un gesto, no una acción
    if not text or ACTION_WORDS.search(text) or is_perception(text):
        return False
    speech = text[0] in "«\"—-“" or bool(re.search(r"[«“\"].{3,}[»”\"]", text))
    return speech or bool(ROLEPLAY_WORDS.search(text))


# hablar también puede tener riesgo: mentir, convencer, amenazar… eso sí va al árbitro
SOCIAL_RISK = re.compile(r"\b(miento|engaño|convenzo|persuado|soborno|intimido|chantajeo|seduzco|regateo|"
                         r"negocio|amenazo|te arrepentirás|o te mato|finjo|me hago pasar|insisto|presiono|interrogo|sonsaco|le exijo|"
                         r"le pido que|le ruego|le suplico|regateo)\b", re.IGNORECASE)


def just_talk(text: str) -> bool:
    """Charla o gestos sin acción ni riesgo social (sin IA): el árbitro no hace falta."""
    return is_roleplay(text) and not SOCIAL_RISK.search(text)


GENDER_WORD = ("ella", "él", "elle")
# con ejemplos, se nota más; los de diálogo porque ahí fallaba (Miguel, 7 dic: «No eres el único» a una chica)
PC_AGREE = {"ella": "quieta, la única", "él": "quieto, el único", "elle": "quiete, le única"}
MAX_PLACES = 8


def fixed_places(world: dict | None, visited: list[str]) -> list[str]:
    """Los nombres de lugar que ya existen (los del mundo y los visitados), para que no cambien de un turno a otro
    (en las pruebas, Valdeza acababa siendo Vallese)."""
    names = [e.partition(":")[0].partition("|")[0].strip() for e in (world or {}).get("localizaciones", [])]
    names += [v.strip() for v in reversed(visited)]
    return list(dict.fromkeys(n for n in names if n))[:MAX_PLACES]


# Guía para pensar (auditoría de velocidad, 9 dic): «piensa» sigue siempre encendido con Gemma, pero sin guía se iba
# por las ramas. Así piensa menos y en lo que da coherencia: lo que hizo el jugador, quién está, lo pendiente y el cierre.
THINK_GUIDE = ("Antes de escribir, piensa poco y en orden, en unas líneas y sin borradores del texto: 1) qué ha hecho "
               "o dicho el jugador; 2) quién está en escena y con qué género; 3) qué quedó en el aire en tu turno "
               "anterior; 4) qué cambia ahora y cómo cierras. Después escribe el turno de una vez.")

class TurnPrompt:
    """Arma los mensajes del narrador. Necesita de quien la herede: self.rng (azar) y self.used_names."""

    def _narrator_messages(self, story: Story, state: dict, text: str, choice: str = "",
                           own_telling: str = "", recent: list[str] = ()) -> tuple[list[Message], list[Message], str, str]:
        """Todo lo que recibe el narrador este turno, menos su prompt fijo y los turnos anteriores:
        (arriba, abajo, pulso, suceso). Arriba va lo que casi no cambia (Ollama lo reutiliza de un turno a otro:
        mundo, lo fijado en el Diario, resumen y registro); abajo, lo que cambia cada turno (escena, prueba y, lo
        último, la voz). El pulso y el suceso se devuelven para apuntarlos cuando el turno ya está narrado."""
        setup = story.load_setup() or {}
        extra = [m for m in [self._setup_message(story), self._always_message(story), self._summary_message(story),
                             self._log_message(story)] if m]
        pulse = self._pulse(setup, state, story, text)
        event, event_line = self._event(story, setup, state, pulse)
        event, event_line, order = one_order(pulse, event, event_line, state.get("tema_turnos", 0) >= STUCK_TURNS)
        tail = [m for m in [self._scene_message(story, state, text, pulse, event_line, order),
                            self._trial_message(state.get("prueba"), choice, own_telling, setup)] if m]
        # lo que cambia la escena, cerca de la acción: si va en medio de la escena, Gemma no lo sigue (tanda 2)
        stuck = stuck_line(state, threads.load(story.threads_path)[threads.OPEN]) if order == "atasco" else ""
        # lo que no cuadra (el juez de hechos), también aquí: en medio de la escena Gemma lo pasaba por alto (tanda 4)
        mismatch = facts.narrator_line(state["no_cuadra_ahora"]) if state.get("no_cuadra_ahora") else ""
        if move := " ".join(filter(None, [mismatch, travel_line(text), stuck, self._new_goal_line(setup, state),
                                         self._done_line(state), self._pending_line(setup, state)])):
            tail.append(Message("system", move))
        epilogue = state.get("final") == "epilogo"
        if epilogue:
            tail.append(Message("system", "La aventura ha terminado y el jugador quiere cerrar la historia aquí. "
                                          "Cuenta el final: un epílogo de 100 a 160 palabras con lo que fue del "
                                          "protagonista y de los personajes. No dejes nada abierto ni preguntes."))
        # voz, intensidad, forma y longitud: todo junto y solo aquí, lo último antes de la acción (es lo que más pesa)
        # los ganchos para cerrar, en un solo sitio: los de la trama y la bolsa común, sorteados para que no acaben
        # todos igual. En un respiro o un turno de rol, ninguno: su pulso ya pide un cierre suave o abierto, y la
        # bolsa trae amenazas y plazos que lo contradirían
        closing = ""
        if setup.get("mundo") and pulse not in ("respiro", "rol", "decide"):  # el final del clímax no se cierra en vilo
            own = [c.strip() for c in plots.fill(plots.main(setup)["cierre"]).split(",") if c.strip()]
            closing = ideas(own + CLOSING_SEEDS, 2, self.rng)
        if epilogue:
            tail[-1] = Message("system", tail[-1].content + " Un final posible: "
                               + ENDING_SEEDS[self.rng.randrange(len(ENDING_SEEDS))] + " (o el que pida lo vivido).")
        style = setup.get("narrador", "")
        shape, used = deal_shape(style, state.get("formas", []), self.rng)  # la forma, como una baraja
        state["formas"] = used
        story.save_state(story.load_state() | {"formas": used})  # ya (el estado se vuelve a leer tras narrar)
        intensity = beat_intensity(setup.get("intensidad", ""), self._beat(setup, state, pulse, text), intensities(setup))
        if voice := voice_block(style, setup.get("registro", ""), intensity, self.rng,
                                epilogue, closing, shape,
                                " ".join(filter(None, [repeats.note(list(recent)), repeats.echo_rule(text)])),
                                self._length(setup, state, pulse, text), setup.get("intensidad") == "intensa"):
            tail.append(Message("system", voice))
        if pulse == "decide":  # lo último que lee (comprobación, 9 dic: en medio del mensaje, Gemma dejó el clímax en vilo)
            tail.append(Message("system", "LO MÁS IMPORTANTE DE ESTE TURNO, por encima de lo de arriba (esta vez no acabes "
                                          "con la escena abierta ni con alguien mirando o esperando): "
                                          + self._climax_line(setup, state, "decide")))
        if self._thinks() and tail:  # el narrador local piensa antes de escribir: que piense poco y en lo que importa
            tail[-1] = Message("system", tail[-1].content + "\n\n" + THINK_GUIDE)  # con la voz, lo último que lee
        return extra, tail, pulse, event

    def _thinks(self) -> bool:
        """Si el narrador de este turno piensa antes de escribir: Gemma en el ordenador con «piensa» (llm_client)."""
        client = getattr(self, "client", None)
        return layers.on("piensa") and client is not None and not getattr(client, "remote", None)

    def _length(self, setup: dict, state: dict, pulse: str, text: str) -> str:
        """Corta para una réplica rápida (rol, o una frase breve del jugador); larga en los grandes momentos y al
        empezar; media en lo demás."""
        kinds = self._kinds(setup)
        i = state.get("paso", 0)
        if self._beat(setup, state, pulse) == "pico" or (kinds and i < len(kinds) and kinds[i] == "prologo"):
            return "larga"
        if self._love_scene(setup, pulse, text):  # en una historia de amor, la escena romántica es trama: con sitio
            return "larga"
        if self._core_scene(setup, pulse, text) or (pulse == "rol" and main_plot(setup) == "cozy"):
            return "media"  # la charla que es el corazón de la trama (o de una historia amable) no se despacha en corto
        if is_romantic(text) and pulse == "rol":  # una escena romántica necesita algo de sitio para desarrollarse
            return "media"
        if pulse == "rol" or (is_roleplay(text) and len(text.split()) <= 12):
            return "corta"
        return "media"

    def _beat(self, setup: dict, state: dict, pulse: str, text: str = "") -> str:
        """Cómo va la intensidad este turno: «pico» en los grandes momentos (suceso, clímax), «calma» en los
        respiros, "" en lo demás (la elegida, tal cual; también la escena romántica de una historia de amor)."""
        kinds = self._kinds(setup)
        i = state.get("paso", 0)
        if kinds and i < len(kinds) and kinds[i] in ("suceso", "climax"):
            return "pico"
        if self._core_scene(setup, pulse, text):
            return ""
        if main_plot(setup) == "terror" and pulse in ("respiro", "retomar", "rol"):
            return ""  # en el terror, la calma no quita el miedo: la intensidad elegida sigue (TERROR_CALM)
        return "calma" if pulse in ("respiro", "retomar", "prueba_suave", "rol") else ""

    @staticmethod
    def _love_scene(setup: dict, pulse: str, text: str) -> bool:
        """¿Un gesto romántico en una historia de amor (romance de trama principal)? Entonces no es un paréntesis:
        llega a la intensidad elegida, tiene sitio y hace avanzar el paso (Miguel, 7 dic)."""
        return pulse == "rol" and is_romantic(text) and romance.is_main(setup) and setup.get("romance") != "no" \
            and not is_minor(setup)

    @classmethod
    def _core_scene(cls, setup: dict, pulse: str, text: str) -> bool:
        """¿Un turno de charla que es el corazón de la trama principal (Miguel, 7 dic: «cada trama con su peso»)?
        Entonces no es un paréntesis: cuenta para el paso y llega a la intensidad elegida. En un romance, el gesto
        romántico; en las demás, lo que diga su «escena» (plots.py): en un misterio, preguntar o interrogar; en la
        intriga y los secretos, cualquier conversación; en un golpe, planear u observar… (Miguel, 9 dic: lo mismo
        para todas las tramas, cada una con su escena)."""
        if pulse != "rol":
            return False
        scene = plots.main(setup).get("escena")
        return cls._love_scene(setup, pulse, text) or bool(
            scene and (not scene[0] or re.search(scene[0], text, re.IGNORECASE)))

    def _core_line(self, setup: dict, pulse: str, text: str) -> str:
        """La línea para el narrador cuando la charla es trama (el romance lleva la suya en _love_line)."""
        if not self._core_scene(setup, pulse, text) or self._love_scene(setup, pulse, text):
            return ""
        return (plots.main(setup).get("escena") or ("", ""))[1]

    def _bond_stage(self, setup: dict, state: dict) -> str:
        """En qué punto está el vínculo con el interés romántico (romance.stage), para su ficha."""
        steps = self._steps(setup)
        return romance.stage(steps, self._kinds(setup), state.get("paso", 0), plots.main(setup)["pasos"][1])

    def _climax_clock(self, setup: dict, state: dict) -> int | None:
        """Las casillas llenas del reloj del clímax si estamos en el clímax y se juega con mecánicas; si no, None."""
        steps = self._steps(setup)
        if (len(steps) < 2 or state.get("paso", 0) != len(steps) - 2 or setup.get("mecanicas") == "no"
                or libre.free(setup)  # el modo libre no tiene clímax
                or not aptitudes(setup.get("mundo"))):
            return None
        return state.get("reloj", 0)

    @staticmethod
    def _trial_message(t: dict | None, choice: str, own_telling: str, setup: dict) -> Message | None:
        """La prueba resuelta, para el narrador: una o dos líneas, sin números."""
        if not t or "resultado" not in t:
            return None
        result = t["resultado"]
        if t.get("percepcion"):  # percibir, buscar o recordar: el resultado dice cuánto descubre, sin daño
            return Message("system", f"Prueba de percepción ({APTITUDES[t['palo']]}): {trial.RESULTS[result]}. "
                           f"{trial.PERCEPTION[result]} Lo que capte es real y encaja con la escena. "
                           "Narra lo que percibe al intentar lo que dice el jugador en su último mensaje.")
        choice = t.get("eleccion") or choice
        key = (choice if choice in ("precio", "retirarse") else "precio") if result == "complicacion" else result
        # el fallo, según la trama y con qué lo intentaba (en un romance, fallar con Empatía trae celos, no peligros)
        told = (f"No lo consigue y algo cambia a peor: {plots.main(setup)['fallo'][t['palo']]}. Nunca «no pasa nada»."
                if key == "fallo" else trial.NARRATION[key])
        line = f"Prueba de {APTITUDES[t['palo']]} ({t['dificultad']}): {trial.RESULTS[result]}. {told}"
        if result == "total" and own_telling.strip():
            line += f" El jugador cuenta cómo lo consigue: «{' '.join(own_telling.split())}». Respétalo y sigue desde ahí."
        if t.get("reto"):
            line += (" Con esto supera el obstáculo de la misión y consigue lo que pedía este paso."
                     if result == "total" or key == "precio" else
                     " El obstáculo sigue en pie, o se cierra este camino y se abre otro más difícil o más caro.")
        c = t.get("consecuencia")
        if t.get("climax_resuelto") and not (c and c.get("final")):
            line += " Con esto se resuelve el clímax a favor del protagonista: narra el desenlace y lo que le cuesta."
        if c and c.get("final"):
            line += (" Es el golpe final: la historia llega a un final dramático (muerte, captura o exilio, según lo "
                     "ocurrido). Narra ese final y un breve epílogo, sin dejar nada abierto ni preguntar.")
        elif c:
            line += (f" Le deja una consecuencia {c['gravedad']} y {c['tipo']} ({conseq.KIND_HINTS.get(c['tipo'], '')}): "
                     "que se vea claro en la escena, en cómo reaccionan los demás o en cómo se queda el protagonista; "
                     "no la pases por alto ni la arregles en el mismo turno.")
        return Message("system", line + " Narra el resultado de lo que intenta el jugador en su último mensaje.")

    @staticmethod
    def _in_scene(characters: list[Character], state: dict, text: str) -> list[Character]:
        """Los que el analista vio en escena el turno pasado, más los que el jugador nombra ahora. Si deja pasar días
        sin decir con quién, los de antes se quedan atrás: solo cuenta a quien nombra (al ir a otro sitio no se quitan,
        que «voy hacia la barra» no deja a nadie atrás; lo pide travel_line)."""
        names = [] if TIME_JUMP.search(text) and leaves_alone(text) else state.get("presentes", [])
        return [c for c in characters if c.name in names or mentioned(c.name, text)]

    def _romance(self, story: Story, setup: dict, state: dict, text: str) -> tuple[str, float]:
        """(nombre, atracción) de con quién es el gesto romántico del jugador: quien nombra o, si no nombra a nadie, el
        de la escena a quien más atrae. ("", 0) si no es un gesto romántico, no hay nadie o la partida no lo permite
        (sin romance o protagonista menor)."""
        if not is_romantic(text) or setup.get("romance") == "no":
            return "", 0.0
        present = self._in_scene(story.characters.all(), state, text)
        if is_minor(setup):  # un primer amor, solo con su interés romántico, que es de su edad (Miguel, 9 dic)
            present = [c for c in present if ROMANCE_ROLE[1] in c.sections.get(ROLE, "")]
        named = [c for c in present if mentioned(c.name, text)]
        target = max(named or present, key=lambda c: c.feelings.get("atracción", 0.0), default=None)
        return (target.name, target.feelings.get("atracción", 0.0)) if target else ("", 0.0)

    @staticmethod
    def _love_line(story: Story, setup: dict, state: dict, who: tuple[str, float]) -> str:
        """Hasta dónde llega el gesto romántico; con «Más de un pretendiente», insistir con quien te aprecia le ablanda."""
        name, attraction = who
        if not name:
            return ""
        if attraction < ROMANCE_SHY and suitors.can_insist(setup) and suitors.insisting(state, name):
            target = next((c for c in story.characters.all() if c.name == name), None)
            if target and target.feelings.get("afinidad", 0) >= suitors.INSIST_LIKE:
                return suitors.insist_line(name)
        line = romance_line(name, attraction, is_minor(setup))
        if romance.is_main(setup) and name == TurnPrompt._romance_name(setup):  # historia de amor: es la trama
            line += " " + romance.MAIN_SCENE.format(name=name)
        return line + (" " + MINOR_LOVE if is_minor(setup) else "")

    def _flirt_line(self, setup: dict, state: dict, present: list) -> str:
        """Un pretendiente en escena coquetea de vez en cuando (suitors.py); no si es la escena de otro gesto."""
        if not suitors.wanted(setup):
            return ""
        wooers = [c.name for c in present if c.name in state.get("pretendientes", [])]
        return suitors.flirt_line(wooers[0], self._romance_name(setup), state.get("turno", 0) + 1) if wooers else ""

    @staticmethod
    def _setup_message(story: Story) -> Message | None:
        """Tipo de historia, mundo y protagonista: van en cada turno, no solo en el primero, para que no se olviden."""
        setup = story.load_setup()
        if not setup:
            return None
        lines = [f"Tipo de historia: {kinds(setup)}."]
        if look := setting_turn(setup):  # la ambientación, que se note (antes solo era una palabra en la línea de arriba)
            lines.append(look)
        if setup.get("concepto"):  # la idea del jugador, en una frase
            lines.append(f"Concepto de la historia: {setup['concepto']}")
        if setup.get("registro"):  # el tono elegido en el formulario (las partidas de antes no lo tienen)
            lines.append(scale_rule(setup))
        if setup["tono"]:
            lines.append(f"Tono: {setup['tono']}")
        if setup["evitar"]:
            lines.append(f"Evita por completo, sin excepciones: {setup['evitar']}.")
        lines.append(fantasy_rule(setup))  # cada texto ya dice «Fantasía…»; con las criaturas que no existen
        if wish := romance_wish(setup):  # quién y qué relación pidió el jugador: que no se olvide a mitad de partida
            lines.append("Interés romántico: " + wish)
        if setup.get("romance") == "no":
            lines.append("Sin romance: nadie se enamora del protagonista ni coquetea; las relaciones son de "
                         "amistad, rivalidad, lealtad, deuda o familia.")
        if setup["mundo"]:
            lines.append(narrator_view(setup["mundo"], titles(setup)))
            main = plots.main(setup)
            lines.append(f"Trama: {main['motor']}.")  # sus ganchos de cierre van con la voz, abajo (un solo sitio)
            # cómo tratan los demás al protagonista: no es igual un thriller que una historia amable (Miguel)
            mood = main.get("actitud") or plots.PLOTS[plots.DEFAULT]["actitud"]
            if setup.get("registro") == "amable" and "cozy" not in main.get("palabras", ()):
                mood += "; con el tono amable, sin crueldad"
            elif setup.get("registro") == "oscuro":
                mood += "; con el tono oscuro, alguno puede ser cruel de verdad"
            lines.append(f"Cómo tratan los demás al protagonista: {mood}.")
        who = player_line(setup)
        if who == setup["nombre"]:
            who += " (invéntale un pasado acorde a la historia)"
        lines.append(f"Protagonista (el jugador, a quien narras como «tú»; su pasado y lo que quiere son contexto, "
                     f"no trama): {who}. "
                     f"Pronombres: {setup['pronombres']}"
                     # con ella/él/elle, la concordancia y quién dice tu nombre van en «Género fijo» (_scene_message)
                     + ("." if setup["pronombres"] in PC_AGREE else "; concuerda el género gramatical."))
        if character := persona.rule(setup, story.load_state().get("caracter", [])):
            lines.append(character)
        lines.append("Personajes nuevos. " + age_rule(setup))  # la misma regla que al crear el mundo
        return Message("system", "\n".join(lines))

    @staticmethod
    def _romance_name(setup: dict) -> str:
        return next((r.partition(":")[0].strip() for r in (setup.get("mundo") or {}).get("rostros", [])
                     if r.endswith(ROMANCE_ROLE[1])), "")

    def _steps(self, setup: dict, state: dict | None = None) -> list[tuple[str, str]]:
        """Los pasos de la aventura de esta historia (vacío si no tiene mundo). Con `state`, la guía de cada lugar
        dice qué pasa por el camino según su carta; sin él (para los títulos), lo de por defecto."""
        world = setup.get("mundo")
        if not world:
            return []
        steps = adventure_steps(world, setup.get("nombre", ""), self._romance_name(setup), plots.resolve(setup),
                                (state or {}).get("cartas_pasos", []), step_duration(setup),
                                setup.get("narrador", ""))
        # el objetivo de una mini-misión, al día con lo que ha pasado al llegar a ella (steps.refresh_goal)
        for key, goal in ((state or {}).get("objetivos_paso") or {}).items():
            i = int(key)
            if i >= len(steps):
                continue
            head, found, rest = steps[i][1].partition(" Objetivo: ")
            goal = goal.strip(" .,").replace(".", ",")  # sin punto ni coma al final: daba «en el Archivo,.» (9 dic)
            title = steps[i][0]
            if re.fullmatch(r"Misión \d+", title) and goal_title(goal):  # sin lugar preparado: el título, del objetivo
                title = goal_title(goal)
            steps[i] = (title, f"{head} Objetivo: {goal}.{rest.partition('.')[2]}" if found
                        else f"{head.rstrip()} Objetivo: {goal}.")
        return steps

    def _deal_steps(self, setup: dict, decks: dict) -> tuple[list[dict], list[dict]]:
        """Las cartas de los pasos (una boca abajo por paso, menos «Después») y los elementos de la historia. Con la
        tirada de la historia (Miguel), cada mini-misión lleva la carta de su posición y el elemento que trae."""
        from fabula.models import elements, omens
        from fabula.models.tarot import draw_vision
        kinds = self._kinds(setup)
        steps = [draw_vision(decks, self.rng) for _ in self._steps(setup)[:-1]]
        cards = omens.spread(setup)
        if not cards:
            return steps, []
        world = setup.get("mundo") or {}
        faces = [r.partition(":")[0].strip() for r in world.get("rostros", [])]
        made = elements.from_spread(cards, elements.marked(setup), setup.get("duracion", ""), elements.own(setup),
                                    world.get("elementos", []))
        if libre.free(setup):  # historia libre: sin misiones, los elementos van entrando uno a uno (libre.schedule)
            dealt = libre.schedule(elements.deal_spread(made, ["prologo", *["mision"] * len(made)], faces),
                                   len(kinds) - 1)
        else:
            dealt = elements.deal_spread(made, kinds, faces)
        missions = [i for i, kind in enumerate(kinds) if kind == "mision"]
        for step, card in zip(missions, cards):  # una sola carta tiñe cada misión: la suya de la tirada
            if step < len(steps):
                steps[step] = {"carta": card["carta"], "invertida": card["invertida"]}
        if kinds and kinds[0] == "prologo" and steps:  # el prólogo juega tu primera carta, el detonante (Miguel, 9 dic)
            steps[0] = {"carta": cards[0]["carta"], "invertida": cards[0]["invertida"]}
        if "climax" in kinds and kinds.index("climax") < len(steps):  # el clímax vuelve a leer la carta final (Miguel)
            steps[kinds.index("climax")] = {"carta": cards[-1]["carta"], "invertida": cards[-1]["invertida"]}
        for e in dealt:  # (y si hay más misiones que cartas, la del elemento)
            if e["paso"] < len(steps) and e["paso"] not in missions[:len(cards)]:
                steps[e["paso"]] = {"carta": e["carta"], "invertida": e["invertida"]}
        return steps, dealt

    @staticmethod
    def _kinds(setup: dict) -> list[str]:
        """El tipo de cada paso (ver steps.adventure_kinds); vacío si no hay mundo."""
        return adventure_kinds(setup["mundo"], step_duration(setup)) if setup.get("mundo") else []

    def _new_goal_line(self, setup: dict, state: dict) -> str:
        """El primer turno de una mini-misión nueva: que el objetivo salga en la historia (partida de Sirea: «Convencer a
        Noa de que firme el acta» solo estaba en el panel; nadie lo había dicho)."""
        i, kinds, goal = state.get("paso", 0), self._kinds(setup), (state.get("objetivo") or "").rstrip(". ")
        if not goal or i == 0 or i >= len(kinds) or kinds[i] != "mision" or self._step_age(state) > 0:
            return ""
        return (f"Empieza una parte nueva y el jugador aún no sabe qué toca: que alguien de la escena o algo que pase "
                f"le plantee con claridad, con palabras de la historia, lo que hay que hacer ahora y por qué ({goal}). "
                "Que se entienda sin mirar el panel.")

    def _pending_line(self, setup: dict, state: dict) -> str:
        """Lo que se quedó pendiente de misiones anteriores: el jugador puede retomarlo (y el analista lo reconoce)."""
        i, kinds, pending = state.get("paso", 0), self._kinds(setup), state.get("misiones_pendientes") or []
        if not pending or i >= len(kinds) or kinds[i] != "mision":
            return ""
        return ("Pendiente de antes, por si el jugador lo retoma (no lo fuerces ni lo des por hecho): "
                + "; ".join(p["texto"] for p in pending) + ".")

    def _step_line(self, setup: dict, state: dict, pulse: str = "", sp: dict | None = None) -> str:
        steps = self._steps(setup, state)
        if not steps:
            return ""
        i = min(state.get("paso", 0), len(steps) - 1)
        title, guide = steps[i]
        cards = state.get("cartas_pasos", [])
        # en un respiro, la carta solo tiñe el tono: una Torre («derrumbe, caos») no puede traer peligro ese turno
        tint = "solo el tono (este turno es de respiro)" if pulse == "respiro" else "el tono y lo que ocurre"
        card = (f" Carta de este paso: {label(cards[i]['carta'], cards[i]['invertida'])}; que tiña {tint}, "
                "sin nombrarla.") if i < len(cards) and layers.on("carta") else ""
        clock = self._climax_clock(setup, state)
        if clock is not None:
            progress = "sin avances" if clock == 0 else "a punto" if clock >= CLIMAX_CLOCK - 1 else "a medias"
            climax = plots.fill(plots.main(setup)["climax"], self._romance_name(setup)).rstrip(".")
            guide = (f"{climax} (va {progress}). Solo se resuelve cuando el "
                     "protagonista lo consiga arriesgándose; mientras, cada intento cambia la situación y sube la "
                     "tensión. No lo resuelvas por tu cuenta.")
            if (sp or {}).get("final"):  # el esqueleto (spine.py): cómo se puede lograr, escrito al empezar
                guide += f" Se puede lograr así: {sp['final']}."
        happens = state.get("momentos", {}).get(str(i), "")  # escrito al llegar, con lo vivido
        if happens:
            guide += f" En esta historia, ocurre así: {happens}"
        if odd := self._odd_event(setup, state, i):
            guide += " " + odd
        kinds = self._kinds(setup)
        plan = (sp or {}).get("plan") or []  # la línea de esta misión en el plan del esqueleto (nueva estructura)
        if i < len(kinds) and kinds[i] == "mision" and (k := kinds[:i].count("mision")) < len(plan) and plan[k]:
            guide += f" Lo previsto para esta misión, si aún encaja con lo vivido: {plan[k]}."
        if i < len(kinds) and kinds[i] == "mision" and not libre.free(setup):  # la respuesta escrita de la misión
            if clue := clue_line((state.get("claves_paso") or {}).get(str(i), {}), self._step_age(state),
                                 step_turns(setup)[1], guide.partition("Objetivo: ")[2].partition(".")[0]):
                guide += " " + clue
        if ((reto := state.get("reto")) and reto.get("paso") == i and not reto.get("superado")
                and state.get("turno", 0) - reto.get("turno", 0) < CHALLENGE_FRESH):  # recién puesto, que no lo resuelva
            guide += " Su obstáculo solo cae si el protagonista lo supera."
        head = (f"{title}:" if libre.free(setup) and i else  # libre: sin «paso 2/2», que suena a final
                f"Paso de la aventura ({i + 1}/{len(steps)}), {title}:")
        return " ".join([f"{head} {guide}{card} "
                         "Llévalo con naturalidad, sin anunciarlo ni ponerlo en boca de nadie.",
                         *(elements.narrator_lines(self._due(state), i,
                                                  [*state.get("contado", []), *self._dropped(state)])
                           if layers.on("elementos") else [])])

    def _odd_event(self, setup: dict, state: dict, i: int) -> str:
        """«Lo extraño» (plots.py), en la última mini-misión del acto I (la que va antes del enlace). Salía siempre
        igual y en el mismo turno; ahora cada partida elige una sola de sus formas y el turno del paso en que llega
        (el primero o el segundo), con una semilla fija por partida y aventura: no cambia de un turno a otro, pero
        no es predecible. "" si no toca. (Antes world lo metía en el texto del paso y aquí se recortaba buscando
        frases exactas: cambiar una coma en world.py lo rompía sin avisar.)"""
        if not layers.on("raro"):
            return ""
        kinds = self._kinds(setup)
        if "suceso" not in kinds or i != kinds.index("suceso") - 1:
            return ""
        world = setup.get("mundo") or {}
        seed = zlib.crc32(f"{world.get('nombre', '')}|{state.get('aventura', 1)}".encode())
        if state.get("turnos_en_paso", 0) != seed // 7 % 2:  # en un solo turno, y no siempre el mismo
            return ""
        text = plots.fill(plots.main(setup)["extraño"], self._romance_name(setup), world.get("amenaza_acecho", ""))
        head, _, options = text.partition(": ")
        items = [o.strip() for o in options.split(",") if o.strip()] + ODD_SEEDS  # los de la trama y la bolsa común
        odd = f"{head} ({items[seed % len(items)]})" if items else head
        return f"Además, una sola vez en esta escena, ocurre {odd}, sin explicarlo todavía; que nazca de lo que pasa."

    def _part(self, setup: dict, state: dict) -> tuple[int, str]:
        """(número de la parte de la aventura en que estamos, su objetivo). Cada gran momento que mueve el mundo
        (enlace, revelación, giro) abre una parte nueva, cuyo objetivo se escribe al llegar, con lo vivido
        (_prepare_missions); el de la primera es la misión. (0, "") si la partida no tiene pasos."""
        kinds = self._kinds(setup)
        if not kinds:
            return 0, ""
        n = kinds[:state.get("paso", 0) + 1].count("suceso") + 1
        goal = state.get("partes", {}).get(str(n), "")
        if not goal and n == 1:
            goal = (setup.get("mundo") or {}).get("mision", "").rstrip(".")
        return n, goal

    def _echo(self, setup: dict, state: dict) -> dict | None:
        """La decisión que vuelve en el turno que se va a narrar: en las mini-misiones o después de la aventura,
        y no cuando hay una prueba que narrar o un final (ya traen lo suyo). None si no toca ninguna."""
        kinds, i = self._kinds(setup), state.get("paso", 0)
        if (kinds and (i >= len(kinds) or kinds[i] not in ("mision", "despues"))) or state.get("final") \
                or "resultado" in state.get("prueba", {}):
            return None
        return decisions.due(state.get("decisiones", []), state.get("turno", 0) + 1)

    @staticmethod
    def _addressee_line(present: list[Character], text: str, pulse: str) -> str:
        """Si hablas con alguien, contesta esa persona (como en una mesa de rol), sin que intervengan todos."""
        if len(present) < 2 or not is_roleplay(text):
            return ""
        named = [c.name for c in present if mentioned(c.name, text)]
        who = named[0] if len(named) == 1 else ""
        if not who:
            return "Contesta a quien habla el jugador; los demás, como mucho, un gesto."
        return f"Contesta {who}; los demás, como mucho, un gesto."

    @staticmethod
    def _ellipsis_line(state: dict, pulse: str) -> str:
        """Una escena que ya ha dado de sí se cierra con una elipsis, salvo que el jugador esté roleando a gusto."""
        here = state.get("turnos_lugar", 0)
        if here >= 2 * SCENE_TURNS:  # en las pruebas, 20 turnos en el mismo taller: ya no se pregunta
            return ("Lleváis demasiado en esta escena: ciérrala en este turno con una elipsis o un cambio de lugar "
                    "hacia lo que persigue el protagonista.")
        if pulse == "rol" or here < SCENE_TURNS:
            return ""
        return "La escena ya ha dado de sí: si el jugador no la alarga, ciérrala con una elipsis («Al anochecer…») y sigue."

    @staticmethod
    def _memory_line(state: dict, present: list[Character]) -> str:
        """De vez en cuando, que alguien saque de pasada algo que hiciste o dijiste antes (de sus «Recuerda»)."""
        turn = state.get("turno", 0) + 1
        if turn % RECALL_EVERY or not any(c.memories for c in present):
            return ""
        return "Que alguien saque de pasada algo que el jugador hizo o dijo antes."

    @staticmethod
    def _purpose_line(state: dict, present: list[Character]) -> str:
        """Qué hace aquí cada uno (Miguel: «hablan mucho pero no tiene sentido, es humo»): que persigan lo que
        quieren (su «Quiere», ya en la ficha) y que lo que dicen apunte al tema de la escena o a tu objetivo ahora."""
        anchor = (state.get("tema") or state.get("objetivo") or "").rstrip(".")
        return ("En escena, cada uno está a lo suyo y habla desde lo que quiere"
                + (f"; la charla gira en torno a «{anchor}»" if anchor else "") + ".")

    def _arc_lines(self, setup: dict, state: dict, present: list[Character]) -> list[str]:
        """El arco de los rostros que están en escena, según la parte de la aventura."""
        kinds = self._kinds(setup)
        if not kinds:
            return []
        n, parts = self._part(setup, state)[0], kinds.count("suceso") + 1
        step = min(1, state.get("capitulo", 0)) if libre.free(setup) else arcs.stage(n, parts)  # libre: sin final
        return [arcs.arc_line(c.name, step, state.get("arcos", {}).get(c.name)) for c in present if c.sections.get(ROLE)]

    def _landmarks(self, setup: dict) -> tuple[int, int]:
        """(paso de la revelación, paso del giro): antes de la revelación se siembran pistas del secreto; antes del
        giro, lo que acecha se va acercando. (-1, -1) si la partida no tiene pasos."""
        events = [i for i, k in enumerate(self._kinds(setup)) if k == "suceso"]
        if not events:
            return -1, -1
        return (events[1] if len(events) >= 3 else events[-1]), events[-1]

    @staticmethod
    def _past_line(setup: dict, state: dict) -> str:
        """«Lo que te pesa» (world.DEFINERS) alcanza al protagonista: desde el turno PAST_FIRST, una vez cada PAST_EVERY
        turnos como mucho, y no mientras siga abierto el anterior. "" si no toca o no tiene pasado escrito."""
        past = definers(setup).get("pesa", "")
        turn = state.get("turno", 0) + 1
        last = (state.get("pasado") or {}).get("turno")
        if not past or turn < PAST_FIRST or (last is not None and turn - last < PAST_EVERY):
            return ""
        return (f"Suceso de este turno: el pasado del protagonista le alcanza («{past}»). Alguien o algo de entonces "
                "aparece aquí y ahora, y se cruza con lo que está haciendo: una persona, un recado, una deuda, un "
                "recuerdo que se hace real. Que pese y le complique, pero no lo resuelvas: deja al jugador decidir "
                "si lo afronta o lo esquiva.")

    def _seek_part(self, setup: dict, state: dict) -> int:
        """La parte de la aventura para «Lo que buscas» (una tentación en cada una); sin partes, bloques de turnos."""
        part, _ = self._part(setup, state)
        return part or 1 + (state.get("turno", 0) + 1) // SEEK_FREE_PART

    def _seek_line(self, setup: dict, state: dict) -> str:
        """«Lo que buscas» a prueba (Paloma, PLAN 3.2: «dilemas y tentaciones: el narrador lo pone a prueba»): una vez
        por parte, desde el turno SEEK_FIRST, algo que acerca al protagonista a lo que busca a cambio de un coste. Si lo
        paga, el analista lo apunta como decisión con coste y vuelve unos turnos después (decisions.py). "" si no toca."""
        seek = definers(setup).get("busca", "")
        if not seek or state.get("turno", 0) + 1 < SEEK_FIRST or state.get("tentado") == self._seek_part(setup, state):
            return ""
        return (f"Suceso de este turno: una tentación. Aparece algo que acerca al protagonista a lo que busca («{seek}»), "
                "pero tiene un coste claro: algo que pierde, alguien a quien falla o una regla que rompe. Que se vea "
                "lo que gana y lo que cuesta, y no lo decidas tú: deja al jugador aceptar o rechazar.")

    @staticmethod
    def _ending(setup: dict) -> str:
        """Cómo puede acabar, según tu última carta («El desenlace»): su sentido y lo que se convirtió en la historia.
        "" sin tirada."""
        from fabula.models import omens
        cards = omens.spread(setup)
        if not cards:
            return ""
        last = cards[-1]
        made = next((e for e in (setup.get("mundo") or {}).get("elementos", []) if e.get("n") == last["n"]), {})
        side = omens.slot_side(last["posicion"], last["invertida"]) or ("en contra" if last["invertida"] else "a favor")
        return (f"{side} (carta {label(last['carta'], last['invertida'])}, sin nombrarla)"
                + (f"; en esta historia es {made['nombre']}: {made.get('que_es', '').rstrip('. ')}" if made.get("nombre") else ""))

    def _event(self, story: Story, setup: dict, state: dict, pulse: str) -> tuple[str, str]:
        """El director del turno: de todo lo que quiere entrar en la escena, elige UNO y el resto espera a otro
        turno. Antes podían llegar hasta 9 encargos juntos (la decisión que vuelve, el rostro que mueve ficha, la
        amenaza, una pista, lo que se avecina…) mientras NARRATOR_PROMPT pedía «una sola cosa nueva por turno», y
        Gemma elegía al azar qué obedecer. Devuelve (clave, línea para el narrador); ("", "") si no toca nada.
        Por prioridad: la prueba de cartas y lo extraño del acto I (ya traen lo suyo), la decisión que vuelve, el rostro que ha movido ficha
        fuera de escena, el pasado del protagonista que vuelve («Lo que te pesa») y, solo en turnos de tensión, una pista del secreto,
        lo cerca que está lo que acecha o una señal de lo que se avecina. Los pulsos «retomar» y «empuje» ya son el
        suceso del turno: con ellos solo pasan la decisión y el movimiento (que llegan como noticia)."""
        if "resultado" in state.get("prueba", {}) or state.get("final"):
            return "", ""
        if self._odd_event(setup, state, state.get("paso", 0)):  # lo extraño del acto I ya es lo nuevo del turno
            return "", ""
        if "cierre" in state:  # historia libre, «Cerrar la historia»: el desenlace y el clímax mandan (libre.py)
            return "cierre", libre.close_line(state, threads.load(story.threads_path),
                                              plots.fill(plots.main(setup)["climax"], self._romance_name(setup)),
                                              self._ending(setup))
        if state.get("estalla") and pulse != "rol":  # historia libre: lo que acechaba llega al tope (libre.py)
            return "estalla", libre.BURST_LINE.format(
                threat=((setup.get("mundo") or {}).get("amenaza_acecho") or "lo que amenaza").rstrip(". "))
        if (deadline := state.get("plazo")) and state.get("turno", 0) + 1 - deadline["turno"] >= DEADLINE_TURNS:
            return "plazo", (f"Suceso de este turno: llega el plazo ({deadline['texto']}). Que pase lo anunciado, con "
                             "sus consecuencias, haya llegado a tiempo el protagonista o no.")
        if (key := self._force_tell(setup, state))[0]:
            return key[0].partition(":")[0], key[2]
        if echo := self._echo(setup, state):
            return "eco", decisions.narrator_line(echo, plots.main(setup).get("eco", ""))
        i = state.get("paso", 0)
        moves = state.get("movimientos", [])
        if moves and moves[-1]["paso"] == i and not moves[-1].get("contado"):
            who = CharacterBook.find(moves[-1]["nombre"], story.characters.all())
            return "movimiento", offscreen.narrator_line(moves[-1], who.sections.get(WANTS, "") if who else "")
        if self._challenge_due(setup, state, pulse):  # el reto de la misión: el paso clave se consigue tirando
            return "reto", challenge_line(state.get("objetivo", ""))
        if line := self._past_line(setup, state):  # «Lo que te pesa» vuelve de vez en cuando (Miguel, 9 dic)
            return "pasado", line
        if line := self._seek_line(setup, state):  # «Lo que buscas», a prueba una vez por parte (Paloma)
            return "tentacion", line
        if pulse != "tension":  # «retomar» y «empuje» ya son el suceso del turno; un respiro no trae nada
            return "", ""
        reveal, twist = self._landmarks(setup)
        kinds = self._kinds(setup)
        # en las pruebas, en 20 turnos nadie se oponía al jugador: todo era investigar y charlar. Una vez por misión,
        # lo que amenaza (o quien lo sirve) actúa en escena
        if (i < len(kinds) and kinds[i] == "mision" and state.get("turnos_en_paso", 0) >= OPPOSE_AFTER
                and state.get("opuesto") != i and (threat := (setup.get("mundo") or {}).get("amenaza_vigente"))):
            return "oposicion", offscreen.oppose_line(threat)
        if i < reveal and state.get("pistas", 0) < offscreen.CLUES_NEEDED and (setup.get("mundo") or {}).get("secreto"):
            # con esqueleto, la respuesta del secreto: así todas las pistas apuntan a lo mismo (spine.py)
            return "pista", offscreen.CLUE_LINE + spine.clue_line(spine.current(story.folder, setup))
        if (i < twist or libre.free(setup)) and (threat := offscreen.threat_line(state.get("amenaza", 0))):
            return "amenaza", threat
        if ahead := self._ahead_line(setup, state):
            return "avecina", ahead
        return "", ""

    @staticmethod
    def _done_line(state: dict) -> str:
        """Lo que se acaba de conseguir ya está hecho: quien aceptó o concedió algo actúa en consecuencia."""
        done = state.get("logrado_hace") or {}
        if not done or state.get("turno", 0) - done.get("turno", 0) >= DONE_TURNS:
            return ""
        return (f"Ya está conseguido: {done['texto'][0].lower()}{done['texto'][1:]}. Quien lo aceptó o lo concedió "
                "cumple ya y actúa en consecuencia: nada de condiciones nuevas, ni pedir que se lo repitan, ni "
                "volver a discutirlo.")

    @staticmethod
    def _dropped(state: dict) -> list[str]:
        """Lo que ya se exigió MUST_TELL_TRIES turnos sin que saliera: se deja (mejor seguir que atascarse). Ya no
        cuenta como pendiente ni pasa delante de lo siguiente (auditoría, 9 dic: un elemento que no salía bloqueaba
        a todos los de después y el narrador recibía «que entre ya» en cada turno, para siempre)."""
        return [k for k, n in (state.get("insistido") or {}).items() if n >= MUST_TELL_TRIES]

    @classmethod
    def _due(cls, state: dict) -> list[dict]:
        """Los elementos repartidos que ya pueden salir: todos, salvo los de la historia libre cuyo «turno» de juego
        (libre.schedule) aún no ha llegado y, de ellos, los ya contados (no hace falta recordarlos turno tras turno).
        El de un rostro no se cuenta (ya está en escena): se le recuerda solo hasta que toca el siguiente."""
        age, told = cls._step_age(state), {*state.get("contado", []), *cls._dropped(state)}
        return [e for e in state.get("elementos", []) if "turno" not in e or (
            age >= e["turno"] and (age < e["turno"] + libre.ELEMENT_EVERY if e.get("rostro")
                                   else elements.tell_key(e) not in told))]

    @classmethod
    def _tell_queue(cls, state: dict) -> list[tuple[str, str]]:
        """[(clave, qué)] de lo que este paso tiene que contar y aún no ha salido en el relato, por orden: el gran
        momento escrito al llegar («momento:3»), los elementos de misiones anteriores que no salieron y los que entran
        en esta misión (los de un rostro, no: ese ya está en escena). Lo que se dejó (_dropped) va al final: si sale
        solo, se apunta igualmente."""
        i, told = state.get("paso", 0), state.get("contado", [])
        dropped = cls._dropped(state)
        out = []
        if (happens := state.get("momentos", {}).get(str(i), "")) and f"momento:{i}" not in told:
            out.append((f"momento:{i}", happens.rstrip(". ")))
        for e in elements.pending(state.get("elementos", []), i, told):  # de antes, que no salieron
            out.append((elements.tell_key(e), f"{e['nombre']} ({e.get('que_es', '')})".rstrip(". ")))
        for e in cls._due(state):
            key = elements.tell_key(e)
            if e.get("paso") != i or e.get("rostro") or key in told:
                continue
            if e.get("nombre"):
                out.append((key, f"{e['nombre']} ({e.get('que_es', '')})".rstrip(". ")))
            elif e.get("clave") in elements.ELEMENTS:
                name, what = elements.ELEMENTS[e["clave"]][:2]
                out.append((key, (e.get("texto", "") if e["clave"] == elements.OWN
                                  else f"{name.lower()} ({what})").rstrip(". ")))
        seen, ordered = set(), []
        for item in [x for x in out if x[0] not in dropped] + [x for x in out if x[0] in dropped]:
            if item[0] not in seen:
                seen.add(item[0])
                ordered.append(item)
        return ordered

    @classmethod
    def _to_tell(cls, state: dict) -> tuple[str, str]:
        """(clave, qué) de lo primero que este paso tiene que contar (_tell_queue); ("", "") si nada."""
        queue = cls._tell_queue(state)
        return queue[0] if queue else ("", "")

    def _force_tell(self, setup: dict, state: dict) -> tuple[str, str, str]:
        """(clave, qué, línea para el narrador) si toca exigir que salga: el momento, desde el primer turno de su paso;
        el elemento, si va por la mitad de la misión sin salir. Como mucho MUST_TELL_TRIES turnos cada uno."""
        key, what = self._to_tell(state)
        if not key or state.get("insistido", {}).get(key, 0) >= MUST_TELL_TRIES:
            return "", "", ""
        if libre.free(setup):  # historia libre: el elemento entra cuando le toca, sin empujar hacia nada
            return key, what, (f"Suceso de este turno: que entre en la historia, de forma natural y en escena, {what}. "
                               "Es algo que pasa en el mundo del protagonista: no le empujes hacia ello.")
        if key.startswith("momento"):
            return key, what, (f"Suceso de este turno, lo principal: {what}. Que ocurra en escena y se entienda en este "
                               "turno; no lo dejes para luego ni lo cambies por otra conversación.")
        late = any(elements.tell_key(e) == key  # de una misión anterior: ya llega tarde, desde el primer turno
                   for e in elements.pending(state.get("elementos", []), state.get("paso", 0),
                                             [*state.get("contado", []), *self._dropped(state)]))
        if late or self._step_age(state) >= max(1, step_turns(setup)[1] // 2):
            return key, what, (f"Suceso de este turno: que salga ya, en escena y claro, {what}, y que pese en el "
                               "objetivo de la misión.")
        return "", "", ""

    def _challenge_due(self, setup: dict, state: dict, pulse: str) -> bool:
        """Con mecánicas, en cada misión llega un reto ligado a su objetivo (Miguel: más tiradas y más agencia)."""
        i, kinds = state.get("paso", 0), self._kinds(setup)
        return (pulse != "rol" and i < len(kinds) and kinds[i] == "mision" and bool(state.get("objetivo"))
                and state.get("turnos_en_paso", 0) >= CHALLENGE_AFTER and (state.get("reto") or {}).get("paso") != i
                and setup.get("mecanicas") != "no" and bool(aptitudes(setup.get("mundo"))))

    def _part_line(self, setup: dict, state: dict, sp: dict | None = None) -> str:
        """El rumbo, en una sola escalera: objetivo final → objetivo de esta parte (el del paso va en la línea del
        paso). Antes llegaban hasta cinco «metas» sueltas a la vez (misión, objetivo final, de la parte, del lugar
        y del paso). Pide además que lo que pase en la escena se ate al rumbo, sin nada suelto (idea de Miguel).
        Con esqueleto (`sp`, spine.py), también el hito con que acaba esta parte (en las misiones llega a través de
        su objetivo, que se escribe hacia él: ahí sigue habiendo un solo objetivo a la vista)."""
        if libre.free(setup):  # modo libre: sin rumbo fijo, lo que persigue y el repaso del capítulo
            return libre.narrator_line(state)
        kinds, i = self._kinds(setup), state.get("paso", 0)
        if i < len(kinds) and kinds[i] == "mision":  # un solo objetivo a la vista: el del paso (auditoría, tanda 3:
            return ""  # llegaban a la vez el de la parte, el final y el del paso, y Gemma no sabía cuál perseguir)
        n, goal = self._part(setup, state)
        final = ((setup.get("mundo") or {}).get("objetivo_final") or "").rstrip(".")
        end = spine.hito(sp or {}, n) if i < len(kinds) and kinds[i] != "climax" else ""
        if not goal and not final and not end:
            return ""
        ladder = [f"objetivo final de la aventura: {final}" if final else "",
                  f"objetivo de esta parte (parte {n}): {goal}" if goal else "",
                  f"esta parte acaba cuando: {end}" if end else ""]
        return ("Rumbo: " + " → ".join(x for x in ladder if x) + ". Lo que pase en la escena acerca o estorba "
                "este rumbo; si surge algo nuevo, átalo a él: nada suelto.")

    def _ahead_line(self, setup: dict, state: dict) -> str:
        """En los turnos de tensión de una mini-misión, el rumbo de lo que viene (el siguiente gran momento), para
        sembrar alguna señal y que no llegue de la nada. Oculto para el jugador."""
        kinds, i = self._kinds(setup), state.get("paso", 0)
        if i >= len(kinds) or kinds[i] != "mision":
            return ""
        nxt = next((j for j in range(i + 1, len(kinds)) if kinds[j] in ("suceso", "climax")), None)
        steps = self._steps(setup, state)
        if nxt is None or nxt >= len(steps):
            return ""
        return (f"Lo que se avecina más adelante (no lo reveles ni lo adelantes; como mucho, una señal pequeña que "
                f"encaje con el tema de la escena): {steps[nxt][1]}")

    @staticmethod
    def _always_message(story: Story) -> Message | None:
        """Lo que el jugador ha fijado en el Diario: va en cada turno (cambia poco: arriba, con el mundo)."""
        line = memory.always_line(memory.load(story.diary_path))
        return Message("system", line) if line else None

    @staticmethod
    def _recall(story: Story, state: dict, scene: str, names: list[str]) -> list[str]:
        """Lo de antes que viene al caso en esta escena: momentos de la crónica que ya no están en los turnos que el
        narrador recibe enteros (y que no se han archivado) y resúmenes antiguos que ya no se le envían."""
        archived = {memory.without_turn(t).lower() for t in memory.load(story.diary_path)[memory.ARCHIVE]}
        recent = state.get("turno", 0) - RECENT_TURNS
        moments = [l for l in story.load_chronicle() if (memory.turn_of(l) or 0) < recent
                   and memory.without_turn(l).lower() not in archived]
        old = story.load_summary()[:-SUMMARY_SENT]
        return [memory.without_turn(l) for l in memory.relevant(moments, scene, names, 2)] + memory.relevant(old, scene, names, 1)

    @staticmethod
    def _summary_message(story: Story) -> Message | None:
        """Lo que pasó en los turnos que ya no se envían enteros."""
        summary = story.load_summary()[-SUMMARY_SENT:]
        # ponytail: solo los últimos SUMMARY_SENT trozos; resumir el resumen si las partidas son muy largas
        return Message("system", "Lo que ha pasado hasta ahora:\n" + "\n".join(summary)) if summary else None

    @staticmethod
    def _consequences_line(state: dict) -> str:
        marks = [conseq.label(e) for e in conseq.active(state.get("consecuencias"))]
        return ("Consecuencias del protagonista (que se noten en lo que hace): " + "; ".join(marks) + ".") if marks else ""

    def _pulse(self, setup: dict, state: dict, story: Story | None = None, text: str = "") -> str:
        """El pulso de este turno, según lo que pide la escena: "" si el turno ya trae lo suyo (el prólogo, el giro,
        el clímax, el final, una prueba que narrar o una decisión que vuelve); «empuje» si el paso lleva demasiado sin
        avanzar; «retomar» si un hilo o un rostro lleva tiempo olvidado (con `story`); si no, «tension» o «respiro»,
        con topes de racha y, cuando nada lo decide, a suertes según el ritmo."""
        kinds = self._kinds(setup)
        i = state.get("paso", 0)
        chance, max_tension, max_calm = RHYTHM.get(setup.get("ritmo"), RHYTHM["equilibrado"])
        last, streak = state.get("pulso") or ["", 0]
        if kinds and i < len(kinds) and kinds[i] == "climax" and not state.get("final") and "cierre" not in state:
            return self._climax_pulse(setup, state)
        if not kinds or i >= len(kinds) or kinds[i] in ("prologo", "suceso", "climax") or state.get("final") \
                or "cierre" in state:  # el cierre del modo libre ya es un gran momento
            return ""
        if "resultado" in state.get("prueba", {}):  # la prueba ya trae tensión; si ya hubo de sobra, sin más
            return "prueba_suave" if last == "tension" and streak >= max_tension else ""
        # el jugador ha elegido «Dejarlo atrás»: en vez de pasar en silencio, el juego escribe lo que ocurre (outcome_line)
        if kinds[i] == "mision" and state.get("dejar_paso") == i:
            return "desenlace"
        if self._echo(setup, state):  # la decisión que vuelve ya es el suceso del turno
            return ""
        stalled = kinds[i] == "mision" and state.get("atascado", 0) >= STUCK_HELP
        # con mucha atracción, la escena romántica se rolea aunque la misión lleve rato parada (Miguel)
        romance = story is not None and self._romance(story, setup, state, text)[1] >= ROMANCE_FREE
        if is_roleplay(text) and (not stalled or romance):  # charla o rol: se le acompaña, sin empujar ni complicar
            return "rol"
        if stalled:
            return "empuje"
        if (self._dilemma_turn(setup, state) and plots.main(setup).get("dilema")
                and state.get("dilema_paso") != self.dilemma_key(setup, state)):
            return "dilema"
        if kinds[i] == "mision" and not state.get("turnos_en_paso") and setup.get("ritmo") in ("tranquilo", "trepidante"):
            return "respiro" if setup["ritmo"] == "tranquilo" else "tension"  # cómo arranca cada misión
        if i > 0 and kinds[i - 1] in ("suceso", "climax") and not state.get("turnos_en_paso"):
            return "respiro"  # tras un gran momento, un respiro
        if last == "tension" and streak >= max_tension:
            return "respiro"
        if last == "respiro" and streak >= max_calm:
            return "tension"
        turn = state.get("turno", 0) + 1
        if story and last != "tension" and turn - state.get("retomado", -COMEBACK_EVERY) >= COMEBACK_EVERY \
                and self._comeback(story, state):
            return "retomar"
        return "tension" if self.rng.random() < self._rising(chance, i, len(kinds)) else "respiro"

    def _dilemma_turn(self, setup: dict, state: dict) -> bool:
        """¿Es el turno del dilema de la trama? Una vez por misión (en su turno DILEMMA_AT); en la historia libre, una
        vez por capítulo, a mitad."""
        if libre.free(setup):
            return state.get("paso", 0) >= 1 and \
                state.get("turno", 0) + 1 - state.get("capitulo_turno", 0) >= libre.CHAPTER_TURNS // 2
        i, kinds = state.get("paso", 0), self._kinds(setup)
        return i < len(kinds) and kinds[i] == "mision" and state.get("turnos_en_paso", 0) == DILEMMA_AT

    @staticmethod
    def dilemma_key(setup: dict, state: dict) -> list[int]:
        """Lo que ya tuvo su dilema: la misión ([aventura, paso]) o, en la historia libre, el capítulo."""
        return [state.get("aventura", 1), state.get("paso", 0)] + ([state.get("capitulo", 0)] if libre.free(setup) else [])

    def _climax_last(self, setup: dict, state: dict) -> int:
        """El turno del clímax (contando desde 0) en que se decide: con reloj, el anterior al tope; sin él, el último
        de un paso normal."""
        most = CLIMAX_TURN_LIMIT if self._climax_clock(setup, state) is not None else step_turns(setup)[1]
        return most - 1

    def _climax_pulse(self, setup: dict, state: dict) -> str:
        """El pulso del clímax: el primer turno lo plantea su guía; al CLIMAX_FACE_AT, lo que amenaza entra en escena
        («enfrenta»); después la confrontación sigue («climax») y el último turno se decide («decide»)."""
        n = state.get("turnos_en_paso", 0)
        if n >= self._climax_last(setup, state) or self._step_age(state) >= self._climax_last(setup, state) + PUSH_TURNS:
            return "decide"
        if n == CLIMAX_FACE_AT:
            return "enfrenta"
        return "climax" if n > CLIMAX_FACE_AT else ""

    def _climax_line(self, setup: dict, state: dict, pulse: str) -> str:
        """Lo que pide cada pulso del clímax, con la meta final y quien se opone."""
        world = setup.get("mundo") or {}
        goal = (world.get("objetivo_final") or state.get("objetivo") or "lo que está en juego").rstrip(". ")
        rival = face_name(world, plots.main(setup).get("roles", {}), "rostro_aprovecha") or "lo que amenaza al protagonista"
        if pulse == "enfrenta":
            return (f"Pulso de este turno: el clímax se pone en marcha. {rival} entra en escena o actúa ya, de frente, "
                    f"y lo que está en juego se decide aquí y ahora: {goal}. Nada de preparativos, búsquedas ni "
                    "misiones nuevas: el protagonista está ante el momento final.")
        if pulse == "climax":
            return (f"El clímax sigue en marcha: la confrontación con {rival} continúa en esta misma escena. Lo que "
                    f"haga el jugador le acerca o le aleja de esto: {goal}. Nada de preparativos ni objetivos nuevos.")
        if pulse == "decide":
            # el juego decide cómo acaba, como en el desenlace de una misión (comprobación, 9 dic: con «que quede claro
            # cómo acaba», Gemma dejó a Torik mirando y el clímax en suspenso; el epílogo lo contó)
            clock = self._climax_clock(setup, state)
            won = len(state.get("objetivos_hechos", []))
            level = (2 if clock >= CLIMAX_CLOCK - 1 else 1 if clock else 0) if clock is not None else min(2, won)
            end = [f"el protagonista no lo consigue del todo: {rival} se sale con la suya en lo principal, y el "
                   "protagonista salva lo que puede y escapa o resiste",
                   f"el protagonista lo consigue, pero a un precio: pierde algo o a alguien, o {rival} se lleva una parte",
                   f"el protagonista lo consigue: {rival} queda vencido o sin salida"][level]
            done = ", ".join(g.split(", porque")[0] for g in state.get("objetivos_hechos", [])[-3:])
            return (f"ESTE TURNO termina el clímax, sin falta: {goal}. Narra, a partir de lo que intenta el jugador, el "
                    f"enfrentamiento con {rival} y su resultado, ya decidido: {end}." +
                    (f" Lo que logró antes le sirve ahora: {done}." if done else "") +
                    " Cuéntalo entero en este turno, hasta que se vea el resultado; la última frase lo deja cerrado "
                    "(nada de «se detiene a observarte» ni de suspense).")
        return ""

    @staticmethod
    def _time_line(state: dict) -> str:
        """El día y la hora, y el plazo que corre: en las pruebas, los días de la semana saltaban y el plazo del
        arranque no volvía a salir."""
        parts = [f"Ahora es: {state['momento']} (el tiempo solo avanza)." if state.get("momento") else ""]
        if deadline := state.get("plazo"):
            left = DEADLINE_TURNS - (state.get("turno", 0) + 1 - deadline["turno"])
            if deadline.get("nuevo"):  # puesto por Python al empezar la misión: el narrador lo trae a la historia
                parts.append(f"Plazo de esta misión: {deadline['texto']} (que alguien lo ponga o se sepa ya).")
            elif left > 0:
                parts.append(f"Plazo en marcha: {deadline['texto']} (que se note que el tiempo corre).")
        return " ".join(p for p in parts if p)

    def _outcome(self, setup: dict, state: dict) -> str:
        """Lo que pasa sí o sí en el último turno de una misión sin cumplir (steps.outcome_line): con la carta del
        paso derecha, quien protagoniza la misión (o quien la propuso) trae lo que faltaba; invertida, el rival se
        adelanta y se sabe a un precio."""
        world, i = setup.get("mundo") or {}, state.get("paso", 0)
        roles = plots.main(setup).get("roles", {})
        rival = face_name(world, roles, "rostro_aprovecha")
        face = face_name(world, roles, step_faces(world, step_duration(setup)).get(i, ""))
        helper = next((n for n in (face, world.get("rostro_mision", "")) if n and n != rival), "")
        # los recursos que ya tienes mandan (elements.USES): el rival que va detrás de lo mismo se adelanta; el mentor
        # o el aliado traen lo que faltaba
        dealt = [e for e in state.get("elementos", []) if e["paso"] <= i]
        for entry in world.get("rostros", []):
            name, _, role = entry.partition(":")
            keys = {e["clave"] for e in elements.character_elements(role, dealt)}
            if "rival" in keys:
                rival = name.strip()
            elif keys & {"mentor", "aliado"}:
                helper = name.strip()
        cards = state.get("cartas_pasos", [])
        reversed_card = bool(i < len(cards) and cards[i].get("invertida"))
        return outcome_line((state.get("claves_paso") or {}).get(str(i), {}), state.get("objetivo", ""), helper,
                            rival, reversed_card)

    @staticmethod
    def _step_age(state: dict) -> int:
        """Turnos que lleva el paso, contando también los de charla (que no gastan turnos_en_paso)."""
        return state.get("turno", 0) + 1 - state.get("inicio_paso", 1)

    @staticmethod
    def _rising(chance: float, i: int, n: int) -> float:
        """El ritmo crece con la historia: más calma y descubrimiento al principio, más tensión cerca del clímax."""
        progress = i / max(n - 1, 1)
        return min(max(chance + RISE * (progress - 0.5), 0.15), 0.85)

    @staticmethod
    def _comeback(story: Story, state: dict) -> str:
        """Lo que el pulso «retomar» trae de vuelta: el hilo abierto más antiguo, si lleva COMEBACK_GAP turnos o más,
        o el rostro que más tiempo lleva sin salir. "" si no hay nada olvidado."""
        turn = state.get("turno", 0) + 1
        for t in threads.load(story.threads_path)[threads.OPEN]:
            opened = t[7:].partition(")")[0] if t.startswith("(Turno ") else ""
            if opened.isdigit() and turn - int(opened) >= COMEBACK_GAP:
                return threads.text_of(t)
            break  # solo el más antiguo: los demás son más recientes
        seen = state.get("ultimo_turno_visto", {})
        known = facts.load(state)
        faces = [c for c in story.characters.all() if c.sections.get(ROLE) and c.name in seen
                 and turn - seen[c.name] >= COMEBACK_GAP and c.name not in state.get("presentes", [])
                 and not facts.is_dead(known, c.name)]
        if faces:
            face = min(faces, key=lambda c: seen[c.name])
            return f"{face.name}, que lleva tiempo sin aparecer, vuelve a cruzarse en tu camino o da señales."
        return ""

    def _scene_message(self, story: Story, state: dict, text: str, pulse: str = "", event: str = "",
                       order: str | None = None) -> Message | None:
        """Lo que cambia cada turno: el paso, el pulso, el suceso nuevo que elige el director (`event`, ver _event),
        el lugar actual y las fichas (completas para los que están en escena, una línea para los vistos hace poco)."""
        setup = story.load_setup() or {}
        if order is None:  # sin pasar por one_order (tests, llamadas sueltas): lo que habría decidido
            order = one_order(pulse, "x" if event else "", event, state.get("tema_turnos", 0) >= STUCK_TURNS)[2]
        pulse_line = PULSE.get(pulse, "").replace("{tension}", plots.main(setup)["tension"])
        if pulse in ("respiro", "rol") and pulse_line and main_plot(setup) == "terror":
            pulse_line += TERROR_CALM
        if order in ("suceso", "atasco"):  # el suceso o el atasco son la orden del turno: el pulso no se envía
            pulse_line = ""
        if pulse == "retomar":
            pulse_line = pulse_line.replace("{retomar}", self._comeback(story, state))
        if pulse == "desenlace":
            pulse_line = self._outcome(setup, state)
        if pulse in ("enfrenta", "climax", "decide"):
            pulse_line = self._climax_line(setup, state, pulse)
        if pulse == "dilema":
            world = setup.get("mundo") or {}
            pulse_line = pulse_line.replace("{dilema}", plots.fill(
                plots.main(setup)["dilema"][:1].upper() + plots.main(setup)["dilema"][1:], self._romance_name(setup),
                world.get("amenaza_acecho", ""), face_name(world, plots.main(setup).get("roles", {}), "rostro_aprovecha")))
        who = self._romance(story, setup, state, text)  # un gesto romántico: hasta dónde llega, según la atracción
        sp = spine.current(story.folder, setup) if setup.get("mundo") else {}  # el esqueleto (spine.py)
        parts = [line for line in [(f"Corrección del jugador, antes que nada (si algo de tus turnos anteriores "
                                    f"choca con ella, manda esto): {state['nota_ahora']}.") if state.get("nota_ahora") else "",
                                   self._step_line(setup, state, pulse, sp), self._part_line(setup, state, sp), pulse_line,
                                   done_ask_line(state.get("objetivo", "")) if asks_done(text) else "",
                                   self._love_line(story, setup, state, who),
                                   self._core_line(setup, pulse, text),
                                   event, place_line(setup.get("mundo"), state.get("lugar", "")),
                                   self._time_line(state),
                                   facts.carried_line(facts.load(state)), relics.narrator_line(state.get("especiales", [])), facts.hands_line(facts.load(state)), facts.clues_line(state.get("halladas", [])), facts.objects_line(state.get("objetos", [])),
                                   self._consequences_line(state)] if line]
        characters = story.characters.all()
        present = [c for c in self._in_scene(characters, state, text)
                   if not facts.is_dead(facts.load(state), c.name)][:MAX_PRESENT]
        seen = state.get("ultimo_turno_visto", {})
        absent = sorted((c for c in characters if all(c is not p for p in present)),
                        key=lambda c: seen.get(c.name, -1), reverse=True)[:MAX_ABSENT]
        scene = " ".join([state.get("tema", ""), state.get("lugar", ""), text])
        open_threads = threads.narrator_line(threads.load(story.threads_path), [c.name for c in present], scene)
        if open_threads:
            parts.append(open_threads)
        if recalled := self._recall(story, state, scene, [c.name for c in present]):
            parts.append("Viene al caso de lo que pasó antes (tenlo en cuenta si encaja): " + " ".join(recalled))
        stuck = state.get("tema_turnos", 0) >= STUCK_TURNS  # stuck_line pide un suceso: nada aquí que lo contradiga
        calm = not order  # sin otra orden: solo entonces van las pautas suaves (bucle, elipsis)
        if calm and STUCK_TURNS > state.get("tema_turnos", 0) >= THEME_TURNS:  # un bucle: nadie repite su argumento
            parts.append(f"La escena lleva {state['tema_turnos'] + 1} turnos igual: que alguien ceda, cambie de postura "
                         "o actúe; nadie repite lo dicho.")
        elif state.get("tema") and not stuck:  # que no salte de un tema a otro (la pauta completa está en NARRATOR_PROMPT)
            parts.append(f"Tema de la escena (sigue con él): {state['tema']}.")
        if pulse == "empuje" and not state.get("plazo") and main_plot(setup) != "cozy":  # lo amable va sin prisas
            parts.append("Si aún no hay plazo, que alguien ponga uno concreto (una hora, antes de que pase algo).")
        parts += self._arc_lines(setup, state, present)
        if links := arcs.links_between(present):
            parts.append("Entre ellos: " + "; ".join(links) + ".")
        if calm and not who[0] and layers.on("pretendientes") and (flirt := self._flirt_line(setup, state, present)):  # otros pretendientes
            parts.append(flirt)
        if present and (purpose := self._purpose_line(state | ({"tema": ""} if stuck else {}), present)):
            parts.append(purpose)
        reto = state.get("reto") or {}  # con un reto pendiente, lo decide la prueba (trials.py), no el narrador
        if not (reto.get("paso") == state.get("paso", 0) and not reto.get("superado")) and \
                (line := goal_line(text, state.get("objetivo", ""), state.get("objetivo_turnos", 0),
                                   libre.free(setup))):
            parts.append(line)
        parts += [line for line in [self._addressee_line(present, text, pulse),
                                    self._ellipsis_line(state, pulse) if calm else "",
                                    self._memory_line(state, present)] if line]
        if present:
            dealt, now = state.get("elementos", []), state.get("paso", 0)
            parts.append("Personajes en escena:\n\n"
                         + "\n\n".join("\n".join(filter(None, [
                             c.card(text, feel.narrator_line(c.feelings, self._hidden(setup))),
                             elements.use_line(c.name, dealt, c.sections.get(ROLE, ""), now) if layers.on("elementos") else ""]))  # lo que puedes usar
                                         for c in present))
        known = facts.load(state)
        if alive := [c for c in absent if not facts.is_dead(known, c.name)]:
            # en la tanda de pruebas, la contradicción más repetida: gente que estaba lejos aparecía en la escena sin más
            parts.append("Fuera de escena (si alguno vuelve, cuenta cómo llega):\n"
                         + "\n".join(c.line() + facts.whereabouts(known, c.name) for c in alive))
        if dead := [c.name for c in characters if facts.is_dead(known, c.name)]:
            parts.append("Han muerto (no vuelven; solo se les recuerda): " + ", ".join(dead) + ".")
        # el género de cada uno, fijo y junto (Miguel: el narrador cambiaba él/ella a mitad de historia): los que
        # tienen ficha y los que aún esperan la suya (han salido una vez y ya tienen género)
        # (los de la escena primero, para que nunca se queden fuera del tope); es el único sitio donde van
        listed = present + absent + [c for c in characters if all(c is not x for x in present + absent)]
        known = [(c.name, c.sections.get(PRONOUNS, "")) for c in listed] \
            + [(p["nombre"], p.get("pronombres", "")) for p in state.get("pendientes", {}).values()]
        # el protagonista, el primero (en las pruebas, «te quedas quieto» para una protagonista) y cada nombre de una
        # sola persona (salía el mismo nombre para el herrero y para el boticario)
        me = setup.get("pronombres", "")
        # y tu nombre, solo en boca de quien lo sabe (en las pruebas, un guardia te llamaba por él sin saberlo)
        mine = [f"tú ({me}: {PC_AGREE[me]}, también al hablarte; tu nombre solo lo usa quien ya lo sabe)"] if me in PC_AGREE else []
        if genders := mine + [f"{name} ({pron})" for name, pron in known if pron in GENDER_WORD][:12]:
            parts.append("Género fijo (concuerda todo con él) y un nombre por persona: " + ", ".join(genders) + ".")
        if places := fixed_places(setup.get("mundo"), state.get("visitados", [])):
            parts.append("Lugares (sin cambiarles el nombre): " + ", ".join(places) + ".")
        spare = free_names(setup.get("mundo"), [c.name for c in characters]
                           + [p["nombre"] for p in state.get("pendientes", {}).values()])
        if line := spare_line(spare):
            parts.append(line)
        if setup.get("mundo") and (line := cast.narrator_line(self._next_profile(story, state, characters))):
            parts.append(line)  # la figura del tarot de la próxima persona nueva (con mundo)
        return Message("system", "\n\n".join(parts)) if parts else None

    @staticmethod
    def _log_message(story: Story) -> Message | None:
        """Lo que va de esta aventura, por partes (los pasos ya terminados), para que el narrador lo tenga presente."""
        log = story.load_log()
        heads = [i for i, line in enumerate(log) if line.startswith("## Aventura")]
        lines = [line[2:] for line in log[heads[-1] + 1:] if line.startswith("- ")] if heads else []
        if not lines:
            return None
        return Message("system", "Lo que va de esta aventura, por partes (tenlo presente y no lo contradigas):\n"
                       + "\n".join(lines[-LOG_SENT:]))

    @staticmethod
    def _hidden(setup: dict) -> set[str]:
        """Sentimientos que los personajes esconden: la obsesión y los propios de la historia marcados como ocultos."""
        return feel.HIDDEN | {name for name, hidden in custom_feelings(setup.get("mundo")) if hidden}

    @staticmethod
    def _profiles(state: dict, characters: list[Character]) -> list[str]:
        """Las figuras ya en uso: las de las fichas y las de quien aún no la tiene."""
        return ([c.sections[PROFILE] for c in characters if c.sections.get(PROFILE)]
                + [p["perfil"] for p in state.get("pendientes", {}).values() if p.get("perfil")])

    def _next_profile(self, story: Story, state: dict, characters: list[Character]) -> str:
        """La figura del tarot para la próxima persona nueva (cast.py); se saca una si no hay, y se guarda ya (solo
        ella: el estado del turno se vuelve a leer tras narrar)."""
        if not state.get("perfil_nuevo"):
            state["perfil_nuevo"] = cast.draw(self.rng, self._profiles(state, characters))
            story.save_state(story.load_state() | {"perfil_nuevo": state["perfil_nuevo"]})
        return state["perfil_nuevo"]

