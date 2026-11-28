# 📖 Fábula

Narrador de historias de rol **local y privado**, tipo «elige tu propia aventura». Eliges el tipo de historia y quién eres; Fábula narra, te da tres opciones y también acepta cualquier cosa que escribas. Lo importante son los personajes y su relación contigo.

- **100 % local y gratis:** usa un modelo de IA en tu ordenador a través de [Ollama](https://ollama.com). Tus historias no salen de tu máquina.
- **Personajes con memoria:** cada personaje que aparece tiene su propia ficha (`.md`) con lo que quiere, lo que piensa de ti y lo que recuerda. Sus pensamientos se ven en el chat.
- **Fichas editables:** el botón **Fichas** abre la carpeta de la partida; puedes cambiar lo que quieras a mano.
- **Varias partidas** guardadas, que se pueden reiniciar o borrar.

## Requisitos

- Windows 10 u 11.
- 16 GB de RAM recomendados. Una tarjeta gráfica con 6 GB o más hace que vaya mucho más rápido, pero no es obligatoria.
- Unos 5-7 GB libres para el modelo de IA.

## Descarga

**[⬇ Descargar Fabula.exe](https://github.com/hopensource-st/Fabula/releases/latest/download/Fabula.exe)** (Windows, ~18 MB) · [todas las versiones](https://github.com/hopensource-st/Fabula/releases)

Ábrelo con doble clic; no hace falta instalarlo. Windows avisará de que el archivo no está firmado: **Más información → Ejecutar de todas formas**.

## Instalación desde el código

Si prefieres no usar el `.exe`, o quieres modificar Fábula:

### Opción A: con Python

1. Instala [Python 3.12 o superior](https://www.python.org/downloads/) (marca «Add Python to PATH» al instalar).
2. Descarga este repositorio (botón verde **Code → Download ZIP**, o `git clone`) y abre una terminal PowerShell en su carpeta.
3. Instala y arranca:

   ```powershell
   python -m venv .venv
   .venv\Scripts\pip install -e .
   .venv\Scripts\python -m fabula
   ```

### Opción B: crear tu propio `Fabula.exe`

Tras los pasos 1 y 2 de la opción A:

```powershell
python -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
.\build_exe.ps1
```

Se genera `dist\Fabula.exe`, un único archivo que se abre con doble clic y se puede copiar a cualquier ordenador con Windows. La primera vez Windows avisará de que no está firmado: **Más información → Ejecutar de todas formas**.

## Primer arranque

1. Si no tienes **Ollama**, Fábula ofrece instalarlo (usa `winget`, el instalador oficial de Windows).
2. Elige el modelo de IA. Fábula recomienda el que mejor encaja con tu tarjeta gráfica:
   - **Ligero** (`qwen2.5:7b`, ~5 GB): rápido, funciona en casi cualquier ordenador.
   - **Potente** (`mistral-nemo:12b`, ~7 GB): narra con más estilo. Más lento.

   Se descarga una sola vez; después funciona sin internet. Se puede cambiar desde la barra lateral.

## Cómo se juega

1. Pulsa **+ Nueva partida**, elige el tipo de historia (fantasía, terror, ciencia ficción…), el nombre y los pronombres de tu personaje y, si quieres, quién es.
2. Pulsa **Empezar historia**. Al final de cada respuesta tendrás tres opciones: escribe `1`, `2` o `3`, o lo que quieras hacer.
3. Tras cada turno, Fábula actualiza a los personajes (unos segundos). Verás sus pensamientos (💭) y un aviso cuando aparezca alguien nuevo.
4. **Fichas** abre la carpeta de la partida: `historia.md` (tu personaje), `personajes\*.md` y `cronica.md`.

Las partidas se guardan en `%LOCALAPPDATA%\Fabula`.

## Configuración (opcional)

| Variable de entorno | Por defecto | Para qué sirve |
|---|---|---|
| `FABULA_MODEL` | *(sin definir)* | Fija un modelo de Ollama y no pregunta (útil para probar otros) |
| `FABULA_MODEL_LIGERO` / `FABULA_MODEL_POTENTE` | `qwen2.5:7b` / `mistral-nemo:12b` | Modelos que se ofrecen |
| `FABULA_CONTEXT_TOKENS` | `8192` | Memoria de trabajo del modelo, en tokens |
| `OLLAMA_URL` | `http://localhost:11434` | Dónde está Ollama |
| `FABULA_PORT` | `8010` | Puerto del servidor interno |
| `FABULA_DATA` | `%LOCALAPPDATA%\Fabula` | Dónde se guardan las partidas |

## Para desarrolladores

```powershell
.venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\python -m pytest     # tests (no necesitan Ollama)
```

```
src/fabula/
├── __main__.py           arranque: prepara Ollama, servidor en segundo plano y ventana
├── config.py             configuración (variables FABULA_*)
├── ollama_setup.py       encuentra, arranca o instala Ollama (winget)
├── models/
│   ├── conversation.py         mensajes y recorte del contexto
│   ├── conversation_store.py   guarda las partidas en SQLite
│   ├── llm_client.py           habla con la API de Ollama
│   ├── model_catalog.py        los modelos que se ofrecen (Ligero / Potente)
│   ├── settings.py             preferencias guardadas (modelo elegido)
│   ├── narrator_prompt.py      instrucciones del narrador (su "personalidad")
│   ├── analyst.py              el analista: tras cada turno, qué ha pasado (JSON)
│   ├── characters.py           fichas .md de personajes: pensamientos, recuerdos
│   └── story.py                carpeta de cada partida (historia, fichas, crónica)
├── controllers/
│   ├── chat_controller.py      partidas y turnos (narrar + analizar)
│   └── model_controller.py     elegir, descargar y recordar el modelo
└── views/                rutas web (FastAPI) y la página
```

Las explicaciones de cada decisión están en [`NOTAS_DEV.md`](NOTAS_DEV.md).

## Licencia

[AGPL-3.0](LICENSE). Fábula nace de la base de [Grasp](https://github.com/hopensource-st/grasp), un tutor de programación local.
