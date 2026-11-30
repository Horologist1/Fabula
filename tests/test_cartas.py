import runpy


def test_comprobaciones_de_la_baraja_y_las_pruebas():
    """tarot.py y trial.py llevan su propia comprobación (python -m …): así también corre con pytest."""
    for module in ("fabula.models.tarot", "fabula.models.trial", "fabula.models.consequences",
                   "fabula.models.portraits"):
        runpy.run_module(module, run_name="__main__")
