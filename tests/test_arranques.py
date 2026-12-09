"""Tipos de arranque (Miguel, 7 dic: «las introducciones son todas similares»): starts.py."""
import random

from fabula.models import starts
from fabula.models.steps import opening, prologue

WORLD = {"nombre": "Grisal", "ubicacion": "el puerto de Grisal", "amenaza_vigente": "La marea sube cada noche.",
         "objetivo": "averiguar quién cerró el faro", "motivo": "tu hermana trabaja allí"}


def test_el_jugador_elige_o_se_sortea_sin_repetir():
    assert starts.choose({"comienzo": "solo"}, "cozy") == "solo"  # lo elegido manda, aunque no le vaya a la trama
    rng = random.Random(1)
    drawn = {starts.choose({"comienzo": "sorpresa"}, "aventura", rng, avoid=["accion", "grupo"]) for _ in range(200)}
    assert drawn and not drawn & {"accion", "grupo"} and len(drawn) > 3
    cozy = {starts.choose({}, "cozy", rng) for _ in range(200)}
    assert not cozy & {"solo", "accion"}  # no le van nada
    every = list(starts.TYPES)
    assert starts.choose({}, "aventura", rng, avoid=every) in starts.TYPES  # si no queda otro, se repite


def test_la_trama_pesa_en_el_sorteo():
    rng = random.Random(3)
    terror = [starts.choose({}, "terror", rng) for _ in range(600)]
    assert terror.count("solo") > terror.count("publico") * 2


def test_cada_arranque_cambia_el_prologo():
    texts = {k: prologue(WORLD | {"comienzo": k}, "Mira", "clásico") for k in starts.TYPES}
    assert len(set(texts.values())) == len(starts.TYPES)
    assert "vida diaria" in texts["rutina"] and "vida diaria" in prologue(WORLD, "Mira")  # los mundos de antes, igual
    assert "solo" in texts["solo"] and "nadie le conoce" in texts["forastero"]
    for text in texts.values():
        assert "{" not in text and "Mira" in text and WORLD["objetivo"] in text
    # solo y en plena acción no abren con una visita ni con alguien al lado
    solo = {opening(WORLD | {"nombre": f"M{i}", "comienzo": "solo"}, "romántico") for i in range(30)}
    assert solo <= set(starts.TYPES["solo"]["aperturas"])


def test_el_mundo_sabe_como_empieza_y_se_recuerdan_los_ultimos(tmp_path):
    assert "nadie le conoce" in starts.world_line("forastero") and starts.world_line("") == ""
    path = tmp_path / "arranques_usados.json"
    for key in ("solo", "grupo", "nada", "encargo", "publico"):
        starts.remember(path, key)
    assert starts.recent(path) == ["grupo", "encargo", "publico"]
    assert starts.options()[0]["clave"] == "sorpresa" and len(starts.options()) == len(starts.TYPES) + 1


def test_el_prologo_cuenta_de_donde_partes():
    """Miguel, 9 dic: «que el prólogo te dé algo más de contexto; si eres un recién llegado, si vives aquí, qué
    estabas haciendo». El mundo escribe "partida" y el prólogo pide contarla al principio."""
    world = WORLD | {"comienzo": "forastero", "partida": "Llegaste anoche a Grisal para buscar trabajo en el faro."}
    text = prologue(world, "Mira")
    assert "de dónde parte Mira: Llegaste anoche a Grisal para buscar trabajo en el faro." in text
    assert text.index("de dónde parte") < text.index("acaba de llegar")  # primero el contexto, luego la receta
    assert "de dónde parte" not in prologue(WORLD, "Mira")  # los mundos de antes, igual
    for key, start in starts.TYPES.items():  # cada tipo dice qué contar, y va al prompt del mundo
        assert start["partida"] and start["partida"] in starts.world_line(key)


def test_el_mundo_guarda_y_ensena_la_partida():
    from fabula.models import world as w
    assert "partida" in w.schema(False)["properties"]["arranque"]["required"]
    world, _ = w.parse({"arranque": {"objetivo": "subir al faro", "motivo": "no hay luz", "ubicacion": "el muelle",
                                     "partida": "Vives en el muelle desde niña y hoy remendabas redes."}})
    assert world["partida"].startswith("Vives en el muelle")
    assert "partida" in w.NEXT_FIELDS
    assert "De dónde parte el protagonista: Vives" in w.narrator_view(world | {
        k: "x" for k in ("situacion", "amenaza_vigente", "amenaza_acecho", "estilo_nombres")})
    assert w.world_card(world, [])["partida"].startswith("Vives")


def test_cada_trama_y_ambientacion_pesan():
    """Miguel, 9 dic: un acogedor en una aldea empezó «sin saber dónde estaba». Favoritos y «no van» por trama y
    ambientación; despertar sin saber dónde, solo donde es favorito."""
    rng = random.Random(5)
    aldea = {"trama": ["cozy"], "ambientacion": ["Pueblo o vida rural"]}
    cozy = [starts.choose(aldea, "cozy", rng) for _ in range(600)]
    assert "despertar" not in cozy and not {"solo", "accion"} & set(cozy)
    assert cozy.count("rutina") > cozy.count("forastero") * 2 and "forastero" in cozy  # de paso, a veces
    misterio = {starts.choose({"trama": ["misterio"]}, "misterio", rng) for _ in range(300)}
    assert "despertar" in misterio
    assert not {"rutina", "publico"} & {starts.choose({}, "supervivencia", rng) for _ in range(300)}
    school = {"ambientacion": ["Instituto o universidad"]}
    assert "solo" not in {starts.choose(school, "terror", rng) for _ in range(300)}  # la ambientación también veta
    for plot, keys in starts.FAVORITES.items():  # todo lo que se nombra existe
        assert set(keys) <= set(starts.TYPES) and set(starts.CLASHES.get(plot, ())) <= set(starts.TYPES)


def test_lo_escrito_a_mano_y_los_elementos_tambien_pesan():
    assert starts.settings_of({"ambientacion": ["una aldea de pescadores"]}) == ["rural"]
    assert starts.settings_of({"ambientacion": ["Fantasía", "estación orbital"]}) == ["fantas", "ciencia ficci"]
    assert starts.settings_of({"ambientacion": ["algo raro"]}) == []
    plain = starts.weights({}, "aventura")
    assert starts.weights({}, "aventura", ["persecucion"])["solo"] > plain["solo"]
    assert "despertar" not in plain  # una trama libre o sin favorito: no desorienta
    # una trama y una ambientación que lo prohíben todo: mejor sin prohibiciones que sin arranque
    assert starts.weights({"ambientacion": ["instituto"]}, "cozy")


def test_sin_repetir_pero_sin_perder_los_de_la_trama():
    rng = random.Random(2)
    drawn = [starts.choose({}, "cozy", rng, avoid=["rutina", "grupo"]) for _ in range(300)]
    assert drawn.count("rutina") > 50 and "grupo" not in drawn  # vuelve el más antiguo, el último no


def test_el_final_responde_al_arranque_y_la_siguiente_aventura_no_desorienta():
    """Miguel, 9 dic: el clímax responde a cómo empezó; en la siguiente aventura ya te conocen."""
    for key, start in starts.TYPES.items():
        assert start["cierre"] and start["cierre"] in starts.closing_line({"comienzo": key})
    assert starts.closing_line({}) == ""  # los mundos de antes
    rng = random.Random(4)
    nxt = {starts.choose({"trama": ["misterio"]}, "misterio", rng, following=True) for _ in range(300)}
    assert not nxt & {"forastero", "despertar"} and "rutina" in nxt


def test_el_prologo_juega_tu_primera_carta():
    from types import SimpleNamespace
    from fabula.controllers.turn_prompt import TurnPrompt
    cards = [{"carta": "La Torre", "invertida": False}, {"carta": "As de Copas", "invertida": True}]
    fake = SimpleNamespace(rng=random.Random(1), _kinds=lambda s: ["prologo", "mision", "mision", "climax", "despues"],
                           _steps=lambda s: [0] * 5)
    import fabula.models.omens as omens, fabula.models.elements as elements, fabula.controllers.turn_prompt as tp
    from unittest import mock
    from fabula.models.tarot import new_decks
    with mock.patch.object(omens, "spread", lambda s: cards), mock.patch.object(tp.rumors, "free", lambda s: False), \
         mock.patch.object(elements, "deal_spread", lambda *a, **k: []), \
         mock.patch.object(elements, "from_spread", lambda *a, **k: []):
        steps, _ = TurnPrompt._deal_steps(fake, {"mundo": {}}, new_decks(random.Random(2)), [])
    assert steps[0]["carta"] == "La Torre" and steps[1]["carta"] == "La Torre"  # el detonante abre y lanza la 1.ª misión


def test_el_detonante_empuja_el_arranque():
    """Miguel, 9 dic: la primera carta de tu tirada pesa un poco en el sorteo (no decide)."""
    assert starts.card_favorites({"carta": "El Loco", "invertida": False}) >= {"forastero", "encargo"}
    assert starts.card_favorites({"carta": "Tres de Bastos", "invertida": True}) >= {"accion", "grupo", "solo"}
    assert starts.card_favorites(None) == set()
    plain = starts.weights({}, "aventura")
    assert starts.weights({}, "aventura", card={"carta": "El Loco", "invertida": False})["forastero"] > plain["forastero"]
    # La Luna no trae despertar donde no va (acogedor)
    assert "despertar" not in starts.weights({}, "cozy", card={"carta": "La Luna", "invertida": True})
