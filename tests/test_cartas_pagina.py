"""La página pinta en cada carta de la prueba lo que saldría si la juegas (cardOutcome en fabula.js), y el servidor
lo decide con trial.resolve. Son dos copias de la misma regla: este test comprueba que dicen lo mismo en todas las
combinaciones. Necesita Node; sin él, se salta."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from fabula.models.tarot import NUMBERS, SUITS
from fabula.models.trial import RANKS, resolve

JS = Path(__file__).resolve().parents[1] / "src" / "fabula" / "views" / "static" / "fabula.js"


def _piece(code: str, start: str) -> str:
    """La línea que empieza por `start` y, si es una función, hasta su llave de cierre."""
    end = r".*?\n}" if start.startswith("function") else r".*?;$"
    match = re.search(rf"^{re.escape(start)}{end}", code, re.S | re.M)
    assert match, start
    return match.group(0)


def test_los_valores_de_las_cartas_son_los_mismos():
    code = JS.read_text("utf-8")
    worth = _piece(code, "const CARD_WORTH")
    pairs = dict(re.findall(r"(\w+): (\d+)", worth))
    assert {k: int(v) for k, v in pairs.items()} == RANKS


@pytest.mark.skipif(not shutil.which("node"), reason="sin Node")
def test_lo_que_pinta_la_pagina_es_lo_que_decide_el_servidor():
    code = JS.read_text("utf-8")
    combos = [(mine, world, trump) for mine in NUMBERS for world in NUMBERS for trump in SUITS]
    script = (_piece(code, "const CARD_WORTH") + "\n" + _piece(code, "function cardOutcome") + "\n"
              + f"console.log(JSON.stringify({json.dumps(combos)}.map(c => cardOutcome(...c))));")
    out = subprocess.run(["node"], input=script, capture_output=True, text=True, check=True, timeout=60).stdout
    page = json.loads(out)
    server = [resolve(*c) for c in combos]
    wrong = [(c, p, s) for c, p, s in zip(combos, page, server) if p != s]
    assert not wrong, wrong[:5]
