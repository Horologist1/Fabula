from fabula.models.analyst import parse
from fabula.models.characters import MEMORIES_KEEP, THOUGHTS_KEEP, Character, CharacterBook, same_person, slug

MIRA = """# Mira
Posadera de El Cuervo.

## Pensamientos
- (+) «Ha vuelto.»

## Recuerdos
- (Turno 1) Rompiste la lámpara de la posada.
- (Turno 4) Le regalaste un anillo de plata.

## Quiere
Marcharse al sur.

## Notas mías
Escrito a mano: no se debe perder.
"""


def test_leer_y_escribir_conserva_la_ficha_y_las_secciones_a_mano():
    mira = Character.parse(MIRA)
    assert mira.name == "Mira" and mira.description == "Posadera de El Cuervo."
    assert mira.thoughts == ["(+) «Ha vuelto.»"]
    assert len(mira.memories) == 2
    assert Character.parse(mira.render()) == mira
    assert "Escrito a mano: no se debe perder." in mira.render()


def test_pensamientos_nuevos_arriba_y_con_limite():
    c = Character("Tobin")
    for i in range(THOUGHTS_KEEP + 5):
        c.add_thought("=", f"pienso {i}")
    assert len(c.thoughts) == THOUGHTS_KEEP
    assert c.thoughts[0] == f"(=) «pienso {THOUGHTS_KEEP + 4}»"


def test_recuerdos_con_limite_olvidan_el_mas_antiguo():
    c = Character("Tobin")
    words = ["anillo", "lámpara", "carta", "espada", "promesa", "mentira", "beso", "traición", "secreto", "deuda", "huida"]
    for w in words:
        assert c.add_memory(f"Momento importante con la {w}")
    assert c.memories[0] == f"Momento importante con la {words[-MEMORIES_KEEP]}" and len(c.memories) == MEMORIES_KEEP


def test_no_guarda_recuerdos_repetidos():
    c = Character("Tobin")
    assert c.add_memory("(Turno 3) Le regalaste un anillo de plata a Tobin.")
    assert not c.add_memory("(Turno 4) Le regalaste a Tobin un anillo de plata.")  # lo mismo con otras palabras
    assert c.add_memory("(Turno 5) Le mentiste a Tobin sobre la carta.")
    assert len(c.memories) == 2


def test_recuerdos_relevantes_aunque_sean_antiguos():
    mira = Character.parse(MIRA)
    assert mira.relevant_memories("Le das una lámpara nueva", n=1) == ["(Turno 1) Rompiste la lámpara de la posada."]
    card = mira.card("Le das una lámpara nueva")
    assert "Quiere: Marcharse al sur." in card and "Ha pensado: (+) «Ha vuelto.»" in card


def test_nombres():
    assert slug("Lady Mírá") == "lady-mira"
    assert same_person("Mira", "Lady Mira") and not same_person("Mira", "Miranda")


def test_carpeta_de_fichas(tmp_path):
    book = CharacterBook(tmp_path / "personajes")
    assert book.all() == []
    book.save(Character("Mira", "Posadera."))
    found = book.find("lady mira", book.all())
    assert found.name == "Mira"
    found.name = "Mira la Roja"  # cambiar el nombre no crea otro archivo
    book.save(found)
    assert len(list((tmp_path / "personajes").glob("*.md"))) == 1


def test_el_analista_filtra_respuestas_raras():
    data = {"presentes": [{"nombre": "Mira", "pronombres": "ella"}, {"nombre": "tú"}, {"nombre": "  "}, "basura",
                          {"nombre": "Vex", "pronombres": "suyo", "quien": "guardia", "hacia_ti": {"Afinidad": "+", "confianza": "=", "miedo": "raro"}}],
            "pensamiento": {"tono": "!!", "texto": "Otro forastero."}, "cronica": None}
    a = parse(data, thinker="Mira")
    assert [p["nombre"] for p in a.present] == ["Mira", "Vex"]
    assert a.present[0]["pronombres"] == "ella"
    assert a.present[1] == {"nombre": "Vex", "pronombres": "", "quien": "guardia", "aspecto": "", "quiere": "",
                            "hacia_ti": {"afinidad": "+"}}
    assert a.thought == ("=", "Otro forastero.") and a.chronicle == ""
    assert parse(data, thinker=None).thought is None  # sin nadie a quien tocase pensar, no hay pensamiento


def test_el_mundo_se_recorta_sin_frases_a_medias():
    from fabula.models.world import _text
    assert _text("uno dos tres", 5) == "uno dos tres"
    assert _text("La niebla avanza cada noche. Nadie sabe por qué ni quién la llama", 9) == "La niebla avanza cada noche."
    assert _text("una dos tres cuatro cinco", 3) == "una dos tres"  # sin «…»: se veía en el panel (Sirea)
    assert _text("Recuperar los apuntes antes de que despejen la sala del ala", 8) == "Recuperar los apuntes antes de que despejen"


def test_el_tono_oscuro_manda_sobre_el_cuento():
    from fabula.models.world import SCALE, scale_rule
    assert scale_rule({"generos": ["Cozy / slice of life"]}) == SCALE["cozy"]
    assert scale_rule({"generos": ["Fantasía oscura", "Aventura", "Cuento de hadas"]}) == SCALE["cuento oscuro"]
    assert scale_rule({"generos": ["Cuento de hadas"], "intensidad": "intensa"}) == SCALE["cuento oscuro"]
    assert scale_rule({"generos": ["Terror"]}) == SCALE["drama"]


def test_el_tono_elegido_manda_sobre_los_generos():
    from fabula.models.world import SCALE, scale_rule
    assert scale_rule({"generos": ["Terror"], "registro": "amable"}) == SCALE["cozy"]
    assert scale_rule({"generos": ["Cozy / slice of life"], "registro": "oscuro"}) == SCALE["oscuro"]
    assert scale_rule({"ambientacion": ["Cuento de hadas"], "registro": "oscuro"}) == SCALE["cuento oscuro"]
    assert scale_rule({"generos": ["Venganza"], "registro": "melancolico"}) == SCALE["melancolico"]
