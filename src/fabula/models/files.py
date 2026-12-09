"""Guardar archivos sin riesgo de dejarlos a medias (auditoría, 9 dic).

Con `Path.write_text` el archivo se vacía primero y se escribe después: si Fábula o Windows se cierran justo entonces,
queda roto. Con estado.json eso era perder la partida: load_state lo leía como {} y el siguiente guardado lo dejaba
vacío. Aquí se escribe en un archivo de al lado y, cuando está entero, se cambia por el bueno de una vez."""
import os
import threading
import time
from pathlib import Path

# Windows no deja reemplazar un archivo que otro programa tiene abierto un instante (el antivirus, el indexador)
RETRIES = 5
RETRY_WAIT = 0.05


def write_text(path: Path, text: str) -> None:
    """Como path.write_text(text, encoding="utf-8"), pero el archivo nunca queda a medias."""
    path = Path(path)
    tmp = path.with_name(f".{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    for attempt in range(RETRIES):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == RETRIES - 1:
                break
            time.sleep(RETRY_WAIT * (attempt + 1))
    try:  # no se ha podido cambiar: mejor guardarlo como antes que no guardarlo
        path.write_text(text, encoding="utf-8")
    finally:
        tmp.unlink(missing_ok=True)
