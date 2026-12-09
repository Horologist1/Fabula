"""Punto de entrada: `python -m fabula` (o Fabula.exe).

Prepara Ollama, arranca el servidor en segundo plano y abre Fábula en su propia ventana.
Al cerrar la ventana se apaga todo. Sin consola: los avisos se muestran como ventanas de Windows.
"""
import ctypes
import socket
import sys
import threading
import time

import uvicorn
import webview

from fabula import config, ollama_setup
from fabula.models.llm_client import OllamaClient
from fabula.models.settings import Settings

URL = f"http://{config.HOST}:{config.PORT}"


# ponytail: avisos con MessageBox de Windows (solo Windows); usar tkinter.messagebox si algún día hay Mac/Linux
def message(text: str, flags: int = 0x40) -> int:  # 0x40 = icono de información
    return ctypes.windll.user32.MessageBoxW(0, text, "Fábula", flags)


def ask(text: str) -> bool:
    return message(text, 0x04 | 0x20) == 6  # botones Sí/No + icono de pregunta; 6 = "Sí"


def error(text: str) -> None:
    message(text, 0x10)  # icono de error


def already_running() -> bool:
    with socket.socket() as s:
        return s.connect_ex((config.HOST, config.PORT)) == 0


def wait_for_ollama(client: OllamaClient, seconds: int = 60) -> list[str] | None:
    for _ in range(seconds):
        try:
            return client.installed_models()
        except OSError:
            time.sleep(1)
    return None


NO_OLLAMA = "\n\nTambién puedes usar una IA de internet con tu propia clave: elígela al abrir Fábula."


def ensure_ollama(client: OllamaClient) -> bool:
    """Deja Ollama instalado y encendido, preguntando antes de instalar.
    El modelo se elige y descarga después, dentro de la ventana de Fábula. Si no se puede, Fábula se abre
    igualmente: se puede jugar con una IA de internet (API)."""
    try:
        client.installed_models()
        return True
    except OSError:
        pass
    exe = ollama_setup.find_ollama()
    if not exe:
        if not ask("Para usar la IA en este ordenador, Fábula necesita Ollama (gratuito y open source) y no está "
                   "instalado.\n\n¿Instalarlo ahora?\n\nSi dices que no, podrás usar una IA de internet con tu "
                   "propia clave (por ejemplo, Groq, que es gratis)."):
            return False
        exe = ollama_setup.find_ollama() if ollama_setup.install() else None
        if not exe:
            error("No se pudo instalar Ollama.\nDescárgalo desde https://ollama.com y vuelve a abrir Fábula." + NO_OLLAMA)
            return False
    ollama_setup.start(exe)
    if wait_for_ollama(client) is None:
        error("Ollama no responde.\nÁbrelo desde el menú Inicio y vuelve a abrir Fábula." + NO_OLLAMA)
        return False
    return True


def main():
    # .exe (o sin consola): los mensajes técnicos van a un archivo para poder diagnosticar fallos
    if getattr(sys, "frozen", False) or sys.stdout is None:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        log = config.DATA_DIR / "fabula.log"
        sys.stdout = sys.stderr = open(log, "a", encoding="utf-8", buffering=1)

    if already_running():
        message("Fábula ya está abierto.")
        return
    # con una IA de internet elegida no hace falta Ollama; sin él, Fábula se abre igual y deja elegir una
    if not Settings(config.DATA_DIR / "settings.json").get("usar_api"):
        ensure_ollama(OllamaClient(config.OLLAMA_URL, None))

    from fabula.views.web import app  # import directo (no "fabula.views.web:app") para que funcione dentro del .exe

    server = uvicorn.Server(uvicorn.Config(app, host=config.HOST, port=config.PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(200):  # hasta 10 s
        if server.started:
            break
        time.sleep(0.05)
    else:
        error(f"No se pudo arrancar Fábula en {URL}. ¿Otro programa usa el puerto {config.PORT}?")
        return

    # Gemma a la tarjeta mientras se abre la ventana (auditoría de velocidad, 9 dic): al cerrar se descarga, y sin esto
    # la primera llamada de la sesión (el árbitro, el narrador o el mundo) esperaba 10-15 s a que cargase
    threading.Thread(target=preload, daemon=True).start()
    webview.create_window("Fábula", URL, width=1100, height=760, min_size=(420, 500))
    webview.start()  # bloquea hasta que se cierra la ventana
    server.should_exit = True
    try:  # el modelo se quedaba 30 minutos en la tarjeta (KEEP_ALIVE): al cerrar, se libera para otros programas
        from fabula.views.web import ollama
        if ollama.model:
            ollama.unload()
    except OSError:
        pass



def preload() -> None:
    """Carga el modelo local elegido sin pedirle nada. Con una IA de internet, o sin modelo, no hace nada."""
    from fabula.views.web import ollama, settings
    if settings.get("usar_api") or not ollama.model:
        return
    try:
        ollama.load()
    except OSError:
        pass  # Ollama apagado o sin ese modelo: la página ya lo dice al elegir modelo


if __name__ == "__main__":
    main()
