import runpy


def test_comprobaciones_de_la_baraja_y_las_pruebas():
    """tarot.py y trial.py llevan su propia comprobación (python -m …): así también corre con pytest."""
    for module in ("fabula.models.tarot", "fabula.models.trial", "fabula.models.consequences",
                   "fabula.models.portraits"):
        runpy.run_module(module, run_name="__main__")


def test_triunfo_mas_alto_gana_del_todo_y_la_tirada_invierte_segun_la_intensidad():
    import random
    from fabula.models import omens
    from fabula.models.trial import resolve
    assert resolve("Siete de Copas", "Tres de Copas", "Copas") == "total"
    assert resolve("Tres de Copas", "Tres de Copas", "Copas") == "complicacion"
    assert resolve("Dos de Copas", "Tres de Copas", "Copas") == "fallo"

    def reversed_share(intensity):
        rng, n, total = random.Random(5), 0, 0
        for _ in range(400):
            cards = omens.draw_story({"duracion": "larga", "intensidad": intensity}, rng)
            n += sum(v.endswith(", invertida") for v in cards.values())
            total += 10
        return n / total
    assert 0.2 < reversed_share("suave") < 0.3 and 0.35 < reversed_share("") < 0.45 \
        and 0.45 < reversed_share("intensa") < 0.55
