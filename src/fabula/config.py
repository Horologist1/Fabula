"""Configuración leída de variables de entorno (así Docker puede cambiarla sin tocar código)."""
import os
from pathlib import Path

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
# Si se define, fija el modelo y Fábula no pregunta cuál usar (útil en Docker o para probar otros).
# Si no, el usuario elige al primer arranque entre los de models/model_catalog.py.
MODEL_OVERRIDE = os.environ.get("FABULA_MODEL") or None
# Sustituyen los modelos que se ofrecen como "Ligero" y "Potente" (nombres exactos de Ollama).
MODEL_LIGHT = os.environ.get("FABULA_MODEL_LIGERO") or None
MODEL_POWERFUL = os.environ.get("FABULA_MODEL_POTENTE") or None
HOST = os.environ.get("FABULA_HOST", "127.0.0.1")
PORT = int(os.environ.get("FABULA_PORT", "8010"))
# Tamaño de la "memoria de trabajo" del modelo en tokens. qwen2.5 admite hasta 32768;
# más contexto = recuerda más mensajes, pero usa más memoria de la tarjeta gráfica.
CONTEXT_TOKENS = int(os.environ.get("FABULA_CONTEXT_TOKENS", "8192"))
# Dónde se guardan las partidas y el registro.
DATA_DIR = Path(os.environ.get("FABULA_DATA") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Fabula")
# Nombres con los que se puede llamar al servidor. Solo este ordenador: no hay login.
ALLOWED_HOSTS = os.environ.get("FABULA_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
