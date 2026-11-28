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
    for i in range(MEMORIES_KEEP + 3):
        c.add_memory(f"recuerdo {i}")
    assert c.memories[0] == "recuerdo 3" and len(c.memories) == MEMORIES_KEEP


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
    data = {"presentes": [{"nombre": "Mira"}, {"nombre": "tú"}, {"nombre": "  "}, "basura",
                          {"nombre": "Vex", "quien": "guardia"}],
            "pensamiento": {"tono": "!!", "texto": "Otro forastero."}, "cronica": None}
    a = parse(data, thinker="Mira")
    assert [p["nombre"] for p in a.present] == ["Mira", "Vex"]
    assert a.present[1] == {"nombre": "Vex", "quien": "guardia", "quiere": ""}
    assert a.thought == ("=", "Otro forastero.") and a.chronicle == ""
    assert parse(data, thinker=None).thought is None  # sin nadie a quien tocase pensar, no hay pensamiento
