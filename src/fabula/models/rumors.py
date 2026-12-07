"""El modo libre (Miguel, al estilo de Old Greg's Tavern): sin misión, actos ni final. La historia va donde la lleve
el jugador, y lo que la mueve son los rumores y lo que va quedando fijado por el camino.

- **Rumores:** cada carta de la tirada se convierte en un rumor que corre por el mundo (lo escribe el creador del
  mundo en sus «lecturas»: «lo que se oye — lo sabe Nombre»). Un rumor apunta a alguien que sabe más. Si el
  jugador da con esa persona, el rumor pasa a **encargo**; cuando el analista cierra su hilo, queda **cerrado**. Si
  nadie lo sigue en EXPIRES turnos, se enfría y sale de la lista. Python lleva la cuenta; los rumores viven también
  como hilos (threads.py), así el narrador los recuerda y el analista los cierra sin un campo nuevo.
- **Capítulos:** cada CHAPTER_TURNS turnos, una pausa como la de entre partes («La historia se está tejiendo…»):
  la IA lee TODA la memoria (review.fit), escribe el repaso del capítulo (qué persigue el protagonista, qué pesa,
  dónde está cada uno y qué contradicciones hay, con la versión que vale) y saca rumores nuevos de lo vivido y de
  las cartas que quedan.

En state.json: "rumores" (lista), "cartas_rumor" (las cartas que aún no son rumor), "capitulo" (capítulos hechos),
"capitulo_turno" (turno del último) y "capitulo_repaso" (lo que recibe el narrador).
"""
from fabula.models import threads
from fabula.models.conversation import Message
from fabula.models.narrator_prompt import LANGUAGE

START = 3            # rumores con los que empieza la partida (las primeras cartas de la tirada)
MAX_ACTIVE = 4       # rumores vivos (sin cerrar) a la vez: más, y el jugador no sabe por dónde tirar
PER_CHAPTER = 2      # rumores nuevos por capítulo, como mucho
CHAPTER_TURNS = 8    # turnos entre un capítulo y el siguiente
EXPIRES = 16         # turnos que dura un rumor que nadie sigue
WORDS = 24           # largo de un rumor
REVIEW_WORDS = 150   # largo del repaso del capítulo
TAG = "Rumor: "
RUMOR, TASK, DONE, COLD = "rumor", "encargo", "cerrado", "enfriado"
WHO = " — lo sabe "
SPREAD_EVERY = 3     # turnos entre un rumor que llega a oídos del protagonista y el siguiente
# en las partidas de prueba, los rumores solo vivían como hilos y casi nunca salían en la narración: ahora el
# director hace que lleguen (uno cada SPREAD_EVERY turnos), y hasta entonces no cuentan ni se enfrían
HEAR_LINE = ("Suceso de este turno: que llegue a oídos del protagonista, de forma natural (alguien lo comenta, un "
             "papel, una noticia, algo que ve), este rumor: {text}.{who} Sin empujarle a seguirlo.")

# para el creador del mundo, en lugar de STORY_CARDS_RULE y CARDS_RULE (world.generate)
CARDS_RULE = ("Modo libre: esta historia no tiene misión ni final; va donde la lleve el jugador. Saca de estas cartas "
              "cómo está el mundo, las dos amenazas y a los rostros. Además, cada carta es un rumor que corre por el "
              "mundo: en lecturas, para cada carta, el rumor tal como se oye (menos de 20 palabras, concreto: un "
              "problema, una oportunidad, un misterio o una persona; cada uno hacia un lado distinto, sin resolverlo) "
              f"y quién sabe más, así: «lo que se oye{WHO}Nombre» (un rostro o alguien nuevo con el estilo de "
              "nombres). Las cartas no se nombran:\n")

CHAPTER_PROMPT = """Eres el director de una partida de rol narrada en modo libre{player}: no hay misión ni final, la \
historia va donde la lleva el jugador. Termina el capítulo {n}. Lee TODA la memoria de la partida y responde:
- repaso: en un máximo de {words} palabras, en frases claras: qué parece perseguir ahora el protagonista (por lo que \
hace, no por lo que le pidan), dónde está ahora y con quién (lo dice el apartado «Ahora mismo»: no lo deduzcas de \
turnos anteriores), qué hilos, promesas o decisiones pesan más, dónde está y qué quiere cada rostro, y si \
algo se contradice en la memoria (un nombre, un lugar, un hecho), cuál es la versión que vale: la más antigua, \
salvo que el jugador la haya corregido en lo que tiene siempre presente. Cuenta solo lo que pasó en la crónica: lo \
que el mundo tenía preparado y no ha salido aún no ha pasado. Si algo choca de verdad, nómbralo.
- persigue: lo que persigue ahora el protagonista, en una frase de menos de 15 palabras.
- cierto: hasta {canon} hechos ya establecidos en la historia que no pueden contradecirse (quién es quién, cómo se llaman los lugares, relaciones, lo que ya ha pasado), cada uno en menos de 15 palabras. Estos ya eran ciertos: {known_canon}. No los repitas; añade solo los nuevos que importen.
- rumores: {count} rumores nuevos que corren por el mundo, nacidos de lo que ha pasado (consecuencias, rostros que \
mueven ficha, hilos sueltos) y de estas cartas, sin nombrarlas: {cards}. Cada uno: texto (lo que se oye, menos de 20 \
palabras, concreto) y quien (quién sabe más: un rostro o alguien nuevo). Distintos de los que ya corren: {known}.
No inventes hechos que no estén en la memoria. {language}

Responde en JSON: {{"repaso": "...", "persigue": "...", "cierto": ["..."], "rumores": [{{"texto": "...", "quien": "..."}}]}}"""

IDEAS_PROMPT = """Eres el director de una partida de rol en modo libre (sin misión: el jugador decide adónde va la historia). El jugador pregunta qué podría hacer. Propón tres ideas distintas, como las escribiría él (primera persona, presente, una frase concreta, con el sitio o la persona que hace falta):
- sigue: seguir uno de los rumores o de lo que ha quedado abierto.
- travesura: algo atrevido o divertido que agite la escena.
- pasado: algo que tire de quién es el protagonista o de su pasado.
Que encajen con lo que ya ha pasado, sin desvelar secretos.
Lo que persigue ahora: {goal}
Rumores y asuntos abiertos: {open}
Quién es: {player}
Dónde está: {place}. En escena: {present}
Lo último que ha pasado:
{last}
{language}
Responde en JSON: {{"sigue": "...", "travesura": "...", "pasado": "..."}}"""

CLOSE_LINES = (
    "El jugador ha pedido cerrar la historia. Este turno empieza el desenlace: que converja lo que más pesa ({weights}) "
    "y quede planteado el momento decisivo, sin resolverlo aún.",
    "Clímax del cierre: lo decisivo se resuelve según lo que haga el jugador, con sus consecuencias; que no quede "
    "abierto lo que más pesaba ({weights}).",
)
CANON_MAX = 14       # «Lo que es cierto»: hechos que el narrador no puede contradecir

_TEXT = {"type": "string"}
_SCHEMA = {"type": "object", "properties": {
    "repaso": _TEXT, "persigue": _TEXT, "cierto": {"type": "array", "items": _TEXT},
    "rumores": {"type": "array", "items": {"type": "object", "properties": {"texto": _TEXT, "quien": _TEXT},
                                           "required": ["texto", "quien"]}}},
    "required": ["repaso", "persigue", "cierto", "rumores"]}


def free(setup: dict | None) -> bool:
    """¿Es una partida en modo libre?"""
    return (setup or {}).get("libre") == "sí"


def _cut(text, words: int) -> str:
    parts = " ".join(str(text).split()).strip(" «»\"'").split()
    return " ".join(parts[:words]).rstrip(",;") + ("…" if len(parts) > words else "")


def parse_reading(text: str) -> tuple[str, str]:
    """«Dicen que… — lo sabe Nela» → ("Dicen que…", "Nela"). Sin «lo sabe», quien queda vacío."""
    text = " ".join(str(text).split())
    for sep in (WHO, " - lo sabe ", " –lo sabe ", "; lo sabe ", ", lo sabe ", " (lo sabe "):
        if sep in text:
            what, _, who = text.partition(sep)
            return _cut(what, WORDS).rstrip(" ,;—-"), who.strip(" .)").strip()
    return _cut(text, WORDS), ""


def from_spread(spread: list[dict], start: int = START) -> tuple[list[dict], list[dict]]:
    """Las primeras `start` cartas de la tirada (con su lectura) → rumores; el resto se guarda para los capítulos."""
    out = []
    for c in spread[:start]:
        what, who = parse_reading(c.get("lectura", ""))
        if what:
            out.append({"texto": what, "quien": who, "carta": c["carta"], "invertida": c.get("invertida", False)})
    rest = [{"carta": c["carta"], "invertida": c.get("invertida", False)} for c in spread[start:]]
    return out, rest


def thread_text(r: dict) -> str:
    """El rumor como hilo de la historia (lo que ven el narrador y el analista)."""
    return TAG + r["texto"].rstrip(".…") + (f" (lo sabe {r['quien']})." if r.get("quien") else ".")


def live(state: dict) -> list[dict]:
    """Los rumores que siguen vivos (sin cerrar ni enfriar)."""
    return [r for r in state.get("rumores", []) if r["estado"] in (RUMOR, TASK)]


def add(state: dict, hilos: dict[str, list[str]], items: list[dict], turn: int) -> list[str]:
    """Pone a correr rumores nuevos (sin pasar de MAX_ACTIVE vivos ni repetir uno). Devuelve los mensajes."""
    known = {r["texto"].lower().rstrip(".…") for r in state.get("rumores", [])}
    room = MAX_ACTIVE - len(live(state))
    messages = []
    for item in items:
        what = _cut(item.get("texto", ""), WORDS)
        if room <= 0 or not what or what.lower().rstrip(".…") in known:
            continue
        r = {"texto": what, "quien": _cut(item.get("quien", ""), 4).strip(" .") if item.get("quien") else "",
             "estado": RUMOR, "turno": turn, "oido": False}
        r |= {k: item[k] for k in ("carta", "invertida") if k in item}
        r["hilo"] = thread_text(r)
        state.setdefault("rumores", []).append(r)
        hilos[threads.OPEN].append(f"(Turno {turn}) {r['hilo']}")
        known.add(what.lower().rstrip(".…"))
        room -= 1
        messages.append(f"**Se oye un rumor** · {r['texto'].rstrip('.…')}."
                        + (f" Quien sabe más: {r['quien']}." if r["quien"] else ""))
    del state.setdefault("rumores", [])[:-30]  # los cerrados, solo para el panel
    return messages


def to_hear(state: dict) -> dict | None:
    """El rumor que toca que llegue a oídos del protagonista este turno (el más antiguo sin oír), o None."""
    if state.get("turno", 0) + 1 - state.get("rumor_oido", -SPREAD_EVERY) < SPREAD_EVERY:
        return None
    return next((r for r in live(state) if not r.get("oido", True)), None)


def hear_line(r: dict) -> str:
    return HEAR_LINE.format(text=r["texto"].rstrip(".…"), who=f" Quien sabe más: {r['quien']}." if r.get("quien") else "")


def touches(r: dict, text: str) -> bool:
    """¿Habla `text` de este rumor? Dos palabras suyas con sustancia (sin contar quién lo sabe). Sin IA. En las
    pruebas, el rumor pasaba a encargo o a resuelto por calendario, sin que el texto hablara de él."""
    from fabula.models.memory import _words
    own = _words(r["texto"]) - _words(r.get("quien", ""))
    return len(own & _words(text)) >= min(2, len(own))


def heard(state: dict, r: dict, turn: int, narration: str = "") -> None:
    """Tras el turno en que el director pidió el rumor: si la narración habla de él, ya está en la historia (desde
    ahora cuenta para encargo y enfriarse). Si el narrador no lo trajo, se intenta otra vez más adelante; a la
    segunda, se da por oído igualmente para no atascar la cola."""
    state["rumor_oido"] = turn
    r["intentos"] = r.get("intentos", 0) + 1
    if not narration or touches(r, narration) or r["intentos"] >= 2:
        r["oido"], r["turno"] = True, turn


def sync(state: dict, hilos: dict[str, list[str]], present: list[str], turn: int, text: str = "") -> list[str]:
    """Tras el analista: un rumor cuyo hilo ya no está abierto, cerrado; si das con quien sabe más, encargo; si
    nadie lo sigue en EXPIRES turnos, se enfría (y su hilo se cierra). Devuelve los mensajes. Un rumor que aún no
    ha llegado a la historia ni se cierra (el analista lo cerraba sin haberse oído: vuelve a abrirse) ni pasa a
    encargo. Con `text` (lo que dijo el jugador y lo narrado), encargo y cierre solo si el turno habla del rumor."""
    from fabula.models.characters import same_person
    open_texts = {threads.text_of(t) for t in hilos[threads.OPEN]}
    messages = []
    for r in live(state):
        about = not text or touches(r, text)
        if not r.get("oido", True) or (r["hilo"] not in open_texts and not about):
            if r["hilo"] not in open_texts:  # cerrado sin haber salido (o sin hablar de él): sigue abierto
                hilos[threads.CLOSED] = [t for t in hilos[threads.CLOSED] if threads.text_of(t) != r["hilo"]]
                hilos[threads.OPEN].append(f"(Turno {r.get('turno', turn)}) {r['hilo']}")
            continue
        if r["hilo"] not in open_texts:
            r["estado"], r["fin"] = DONE, turn
            messages.append(f"**Rumor resuelto** · {r['texto'].rstrip('.…')}.")
        elif r["estado"] == RUMOR and r.get("quien") and about and any(same_person(r["quien"], p) for p in present):
            r["estado"] = TASK
            messages.append(f"**Has dado con quien sabe más** · {r['quien']}: {r['texto'].rstrip('.…')}.")
        elif r["estado"] == RUMOR and turn - r.get("turno", turn) >= EXPIRES:
            r["estado"], r["fin"] = COLD, turn
            hilos[threads.OPEN] = [t for t in hilos[threads.OPEN] if threads.text_of(t) != r["hilo"]]
    return messages


def view(state: dict, spoilers: bool = True) -> list[dict]:
    """Para el panel: los vivos primero, luego los cerrados más recientes. Sin spoilers, solo los que ya te han
    llegado (los que aún no has oído, con «Ver secretos», marcados "oido": False)."""
    rows = [{"texto": r["texto"], "quien": r.get("quien", ""), "estado": r["estado"], "oido": r.get("oido", True)}
            for r in live(state) if spoilers or r.get("oido", True) or r["estado"] != RUMOR]
    done = [r for r in state.get("rumores", []) if r["estado"] == DONE][::-1][:5]
    return rows + [{"texto": r["texto"], "quien": r.get("quien", ""), "estado": r["estado"]} for r in done]


# el capítulo espera a que lo que persigues cambie (lo consigues o pasas a otra cosa), hasta CHAPTER_WAIT turnos más:
# en la partida de Ilya cortaba justo delante del conserje, a mitad de la matrícula
CHAPTER_WAIT = 4
GENDER = {"ella": "en femenino (ella)", "él": "en masculino (él)", "elle": "en neutro (elle)"}


def chapter_due(state: dict) -> bool:
    """¿Toca cerrar capítulo? Cada CHAPTER_TURNS turnos desde el anterior (o desde el principio), en cuanto la
    objetivo cambia (state "objetivo_turnos" a 0); si no cambia, a los CHAPTER_TURNS + CHAPTER_WAIT."""
    since = state.get("turno", 0) - state.get("capitulo_turno", 0)
    return since >= CHAPTER_TURNS + CHAPTER_WAIT or (since >= CHAPTER_TURNS and not state.get("objetivo_turnos"))


def chapter(client, text: str, n: int, cards: list[str], known: list[str], player: str = "",
            count: int = PER_CHAPTER, canon: list[str] = (), pronouns: str = "") -> dict:
    """El repaso del capítulo `n` sobre toda la memoria (`text`, ya ajustada con review.fit) y `count` rumores
    nuevos. {"repaso", "persigue", "rumores": [{"texto", "quien"}]}. Lanza OSError o ValueError si la IA falla."""
    # con su género (partida de Ilya: «El nuevo que se matricula…» de una protagonista)
    who = f"{player}, {GENDER[pronouns]}" if player and pronouns in GENDER else player
    system = CHAPTER_PROMPT.format(player=f" (protagonista: {who})" if who else "", n=n, words=REVIEW_WORDS,
                                   count=count, cards="; ".join(cards) or "ninguna",
                                   known="; ".join(known) or "ninguno", language=LANGUAGE,
                                   canon=max(3, CANON_MAX - len(canon)), known_canon="; ".join(canon) or "ninguno")
    data = client.chat_json([Message("system", system), Message("user", text)], _SCHEMA, temperature=0.4,
                            max_tokens=700)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    items = [i for i in data.get("rumores") or [] if isinstance(i, dict)] if isinstance(data.get("rumores"), list) else []
    return {"repaso": _cut(data.get("repaso", ""), REVIEW_WORDS + 20),
            "persigue": _cut(data.get("persigue", ""), 18).rstrip("."),
            "cierto": [_cut(c, 18) for c in data.get("cierto") or [] if isinstance(c, str) and c.strip()]
            if isinstance(data.get("cierto"), list) else [],
            "rumores": [{"texto": str(i.get("texto", "")), "quien": str(i.get("quien", ""))} for i in items][:count]}


def merge_canon(old: list[str], new: list[str]) -> list[str]:
    """Lo que ya era cierto se queda (si algo choca, vale lo más antiguo); lo nuevo se añade sin repetir."""
    seen = {c.lower().rstrip(".…") for c in old}
    out = list(old)
    for c in new:
        key = c.lower().rstrip(".…")
        if key and key not in seen:
            out.append(c)
            seen.add(key)
    return out[:CANON_MAX]


def close_line(state: dict, hilos: dict[str, list[str]]) -> str:
    """Lo que recibe el narrador en cada turno de «Cerrar la historia» (state "cierre": 0 desenlace, 1 clímax)."""
    weights = [f"lo que persigue: {state['objetivo'].rstrip('.')}"] if state.get("objetivo") else []
    weights += [r["texto"].rstrip(".…") for r in live(state) if r["estado"] == TASK]
    weights += [threads.text_of(t).rstrip(".") for t in hilos[threads.OPEN] if not threads.text_of(t).startswith(TAG)][:3]
    return CLOSE_LINES[min(state.get("cierre", 0), 1)].format(weights="; ".join(weights[:5]) or "lo vivido")


def ideas(client, goal: str, open_items: list[str], player: str, place: str, present: list[str], last: str) -> list[str]:
    """«¿Qué podría hacer?»: tres ideas (seguir un rumor, una travesura, tirar del pasado). Lanza OSError/ValueError."""
    prompt = IDEAS_PROMPT.format(goal=goal or "aún nada concreto", open="; ".join(open_items) or "ninguno",
                                 player=player or "-", place=place or "-", present=", ".join(present) or "nadie",
                                 last=last or "-", language=LANGUAGE)
    schema = {"type": "object", "properties": {k: _TEXT for k in ("sigue", "travesura", "pasado")},
              "required": ["sigue", "travesura", "pasado"]}
    data = client.chat_json([Message("user", prompt)], schema, temperature=0.7, max_tokens=300)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    return [t for t in (_cut(data.get(k, ""), 30).strip('"«» ') for k in ("sigue", "travesura", "pasado")) if t]


def narrator_line(state: dict) -> str:
    """El rumbo en modo libre: lo que persigue el protagonista, lo que ya es cierto y el repaso del último capítulo."""
    parts = []
    if state.get("cierto"):
        parts.append("Ya es cierto en esta historia (no lo contradigas): " + " ".join(
            c if c[-1] in ".!?…" else c + "." for c in state["cierto"]))
    if state.get("objetivo"):
        parts.append(f"Lo que persigue ahora el protagonista (por lo que hace): {state['objetivo'].rstrip('.')}.")
    if state.get("capitulo_repaso"):
        parts.append(f"Repaso del capítulo anterior (lo que vale si algo choca): {state['capitulo_repaso']}")
    return " ".join(parts)


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.rumors
    assert parse_reading("Dicen que el faro se enciende solo — lo sabe Nela.") == ("Dicen que el faro se enciende solo", "Nela")
    assert parse_reading("Algo raro pasa en el puerto") == ("Algo raro pasa en el puerto", "")
    st, h = {"turno": 0}, {threads.OPEN: [], threads.CLOSED: []}
    first, rest = from_spread([{"carta": "La Luna", "lectura": "Un barco sin nadie — lo sabe Brenn"},
                               {"carta": "El Sol", "lectura": "Pagan bien por ir al norte"},
                               {"carta": "La Torre", "lectura": ""}, {"carta": "El Loco"}])
    assert len(first) == 2 and rest == [{"carta": "El Loco", "invertida": False}]
    assert len(add(st, h, first, 1)) == 2 and len(h[threads.OPEN]) == 2
    assert add(st, h, first, 2) == []  # repetidos
    assert sync(st, h, ["Brenn"], 2) == [] and to_hear(st) is st["rumores"][0]  # aún sin oír: no cuenta
    heard(st, st["rumores"][0], 1)
    heard(st, st["rumores"][1], 1)
    assert sync(st, h, ["Brenn"], 3)[0].startswith("**Has dado") and st["rumores"][0]["estado"] == TASK
    threads.update(h, [], [1], 4)
    assert sync(st, h, [], 4)[0].startswith("**Rumor resuelto") and st["rumores"][0]["estado"] == DONE
    assert sync(st, h, [], 1 + EXPIRES) == [] and st["rumores"][1]["estado"] == COLD and not h[threads.OPEN]
    assert touches({"texto": "Un barco llega sin tripulación", "quien": "Orsk"}, "El barco no lleva tripulación")
    assert not touches({"texto": "Un barco llega sin tripulación", "quien": "Orsk"}, "Orsk saluda desde el barco")
    st3, h3 = {"turno": 0}, {threads.OPEN: [], threads.CLOSED: []}
    add(st3, h3, [{"texto": "Un barco llega sin tripulación", "quien": "Orsk"}], 0)
    heard(st3, st3["rumores"][0], 1, "Llueve en el puerto.")  # el narrador no lo trajo: se reintenta
    assert not st3["rumores"][0]["oido"] and to_hear(st3) is None
    heard(st3, st3["rumores"][0], 4, "El barco llega sin nadie: ni tripulación ni carga.")
    assert st3["rumores"][0]["oido"]
    assert sync(st3, h3, ["Orsk"], 5, "Orsk me sirve vino.") == []  # está, pero no se habla del rumor
    threads.update(h3, [], [1], 6)
    assert sync(st3, h3, [], 6, "Hablamos del tiempo.") == [] and h3[threads.OPEN]  # cierre sin apoyo: sigue abierto
    st2, h2 = {"turno": 0}, {threads.OPEN: [], threads.CLOSED: []}
    add(st2, h2, [{"texto": "Algo"}], 0)
    threads.update(h2, [], [1], 1)  # el analista lo cierra sin que se haya oído: vuelve
    assert sync(st2, h2, [], 1) == [] and h2[threads.OPEN] and not h2[threads.CLOSED]
    print("ok")
