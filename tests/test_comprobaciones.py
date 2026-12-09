"""Varios módulos llevan su propia comprobación rápida (python -m fabula.models.X). Aquí corren todas con pytest,
para que una que se rompa no pase desapercibida. Se buscan solas: un módulo nuevo con su bloque __main__ entra sin
tocar este archivo."""
import runpy
import warnings
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "fabula"
MODULES = sorted("fabula." + ".".join(p.relative_to(SRC).with_suffix("").parts)
                 for folder in ("models", "controllers") for p in (SRC / folder).glob("*.py")
                 if 'if __name__ == "__main__":' in p.read_text("utf-8"))  # playtest y bench son programas, no van


def test_hay_comprobaciones():
    assert len(MODULES) >= 16, MODULES


@pytest.mark.parametrize("module", MODULES)
def test_comprobacion_del_modulo(module, capsys):
    with warnings.catch_warnings():  # runpy avisa de que el módulo ya estaba importado: es lo esperado
        warnings.simplefilter("ignore", RuntimeWarning)
        runpy.run_module(module, run_name="__main__")
