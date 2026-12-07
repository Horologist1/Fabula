# Fábula

Máster de rol narrado **local y privado**. Eliges qué historia quieres vivir y quién eres; Fábula crea un mundo original, narra como un director de juego y deja la escena abierta para que tú decidas. Puedes intentar cualquier cosa. Lo importante son los personajes y su relación contigo.

![Una partida en el tema «noche estrellada»: el narrador, los personajes en escena y lo que piensa uno de ellos](docs/capturas/partida-noche.png)

- **100 % local y gratis:** usa un modelo de IA en tu ordenador a través de [Ollama](https://ollama.com). Tus historias no salen de tu máquina.
- **O con una IA de internet:** si tu ordenador no tiene tarjeta gráfica y va lento, puedes usar tu propia clave de Infomaniak (Suiza, energía renovable), Groq (gratis), Gemini, OpenRouter, Anthropic (Claude), DeepSeek, OpenAI, Mistral u otra API compatible con OpenAI. Entonces lo que escribes se envía a ese servicio. Con Infomaniak, además, puedes elegir que pinte los retratos sin descargar el motor de imágenes (gasta créditos).
- **Un mundo nuevo en cada partida:** con una amenaza presente y otra al acecho, tres personajes clave enfrentados por ellas (y un interés romántico si hay romance), una misión y un secreto que solo conoce el narrador. Puedes diseñarlo tú en parte o dejarlo todo a Fábula.
- **Trama, ambientación y tono, por separado:** venganza en un pueblo con tono melancólico, un golpe en una ciudad actual, un misterio en un cuento oscuro… Las tramas sin plantilla (o la que escribas tú) las inventa Fábula con la misma forma que las demás. Y si no quieres nada fantástico, elige «Fantasía: ninguna».
- **Una tirada de tarot inspira cada mundo:** cada carta (baraja Rider-Waite-Smith de 1909, de dominio público) da una pieza de la historia: cómo está el mundo, el enigma, el sospechoso, el primer paso…
- **Aventuras en tres actos:** de 3, 5 o 10 mini-misiones (corta, media o larga), cada una con uno de los personajes clave. Entre acto y acto, el mundo mueve ficha: algo extraño que luego encaja, la verdadera cara de tu adversario y la amenaza que estalla. Fábula lleva un registro de cómo terminó cada parte para que el narrador no lo olvide.
- **Personajes con memoria:** cada personaje que aparece tiene su propia ficha (`.md`) con lo que quiere, lo que piensa de ti y lo que recuerda. Sus pensamientos se ven en el chat.
- **Sentimientos hacia ti:** afinidad, confianza, atracción, obsesión y otros propios de cada historia, con barras en el panel. Los personajes disimulan lo que sienten y traman: se les nota en detalles.
- **Tus propios retratos:** en la ficha de cada personaje y en la tuya, **Poner imagen** usa una imagen tuya (dibujada por ti o de internet) como retrato. Tu protagonista también puede pintarla la IA con su aspecto. No hace falta ninguna IA de imágenes, y se queda solo en tu partida. Si al crear la historia marcas **Poner yo las imágenes**, Fábula te pide una para cada personaje del mundo nuevo, y durante la partida basta con pulsar la carta de quien aún no tenga.
- **Panel de fichas:** el botón **Fichas** muestra personajes, lugares, mundo e historia en tarjetas, sin spoilers salvo que los pidas. Desde ahí también puedes abrir la carpeta para editarlas a mano.
- **Varias partidas** guardadas, que se pueden reiniciar o borrar.
- **Tema claro u oscuro:** rosa o «noche estrellada», cambiando con un clic desde la cabecera.
- **Texto a tu medida:** botones A− y A+ para hacerlo más pequeño o hasta tres veces más grande.

<img src="docs/capturas/mundo.png" alt="La tirada que inspira el mundo y la ficha de tu personaje" width="49%"> <img src="docs/capturas/fichas.png" alt="Panel de fichas: lo que siente cada personaje por ti, su aspecto, lo que quiere y lo que piensa" width="49%">

## Requisitos

- Windows 10 u 11.
- 16 GB de RAM recomendados. Una tarjeta gráfica con 6 GB o más hace que vaya mucho más rápido, pero no es obligatoria.
- Unos 7-8 GB libres para el modelo de IA.
- Con una IA de internet no hace falta nada de lo anterior: basta con conexión y una clave de API.

## Descarga

**[Descargar Fabula.exe](https://github.com/hopensource-st/Fabula/releases/latest/download/Fabula.exe)** (Windows, ~18 MB) · [todas las versiones](https://github.com/hopensource-st/Fabula/releases)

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

### Publicar una versión

No hace falta compilar en tu ordenador: lo hace GitHub ([`.github/workflows/publicar.yml`](.github/workflows/publicar.yml)).

1. Fusiona los cambios en `main`.
2. Crea la versión, de una de estas dos formas:
   - **Web:** *Releases → Draft a new release → Choose a tag → v0.5.0*, escribe las notas y pulsa **Publish release**.
   - **Terminal:** `git checkout main`, `git pull`, `git tag v0.5.0` y `git push origin v0.5.0`.
3. GitHub pasa los tests en un Windows suyo, compila `Fabula.exe` y lo sube a la versión, con su huella SHA-256 al final de las notas (las tuyas se conservan). Si un test falla, no se publica nada. Se sigue en la pestaña **Actions**.

El enlace de descarga (`releases/latest/download/Fabula.exe`) pasa a dar la versión nueva sin tocar nada. Para probar la compilación sin publicar: **Actions → Publicar versión → Run workflow** (el `.exe` queda en «Artifacts»).

## Primer arranque

1. Si no tienes **Ollama**, Fábula ofrece instalarlo (usa `winget`, el instalador oficial de Windows).
2. Elige el modelo de IA. Fábula recomienda el que mejor encaja con tu tarjeta gráfica:
   - **Ligero** (`gemma4:e4b`, ~7 GB): rápido, para ordenadores con poca tarjeta gráfica.
   - **Potente** (`gemma4:12b`, ~8 GB): narra con más estilo y recuerda mejor. Recomendado con 10 GB de tarjeta gráfica o más.
   - **Muy potente** (`gemma4:26b-a4b`, ~18 GB): el que mejor escribe e igual de rápido al jugar. Recomendado con 16 GB de tarjeta gráfica o más; con menos, tarda más de un minuto en volver a cargarse después de pintar retratos en tu ordenador.
   - **En internet, con tu clave**: eliges el servicio, pegas tu clave, pulsas «Ver modelos» y «Probar y usar». La clave se guarda solo en `settings.json`, en tu ordenador. Si no quieres instalar Ollama, di que no al principio y elige esta opción.

   Se descarga una sola vez; después funciona sin internet. Se puede cambiar desde la barra lateral.

## Cómo se juega

1. Pulsa **+ Nueva partida** y cuenta qué historia quieres: hasta 3 tipos combinados (fantasía oscura + dark romance + terror…), el tono con tus palabras, la intensidad y temas a evitar. Después, el nombre y los pronombres de tu personaje y, si quieres, quién es.
2. Pulsa **Crear mundo**: verás el mundo que ha inventado Fábula. Si no te convence, **Otro mundo**.
3. Pulsa **Empezar historia**. El narrador describe la escena y se detiene cuando te toca actuar: escribe tu acción o lo que dices, como en una partida de rol.
4. Tras cada turno, Fábula actualiza a los personajes (unos segundos). Verás sus pensamientos (en cursiva) y un aviso cuando aparezca alguien nuevo.
5. **Fichas** abre el panel lateral: personajes, lugares, mundo e historia. «Ver secretos» muestra lo oculto (spoilers) y «Abrir carpeta» te deja editar los archivos.

Las partidas se guardan en `%LOCALAPPDATA%\Fabula`.

## Configuración (opcional)

| Variable de entorno | Por defecto | Para qué sirve |
|---|---|---|
| `FABULA_MODEL` | *(sin definir)* | Fija un modelo de Ollama y no pregunta (útil para probar otros) |
| `FABULA_MODEL_LIGERO` / `FABULA_MODEL_POTENTE` | `gemma4:e4b` / `gemma4:12b` | Modelos que se ofrecen |
| `FABULA_CONTEXT_TOKENS` | `8192` | Memoria de trabajo del modelo, en tokens |
| `OLLAMA_URL` | `http://localhost:11434` | Dónde está Ollama |
| `FABULA_PORT` | `8010` | Puerto del servidor interno |
| `FABULA_DATA` | `%LOCALAPPDATA%\Fabula` | Dónde se guardan las partidas |

## Para desarrolladores

```powershell
.venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\python -m pytest     # tests (no necesitan Ollama)
.venv\Scripts\python -m fabula.playtest --perfil rompe --libre --turnos 20   # una partida de prueba con informe
.venv\Scripts\python -m fabula.bench                                       # tanda de 12 configuraciones, juzgada
```

La tanda (`bench.py`) juega 12 partidas de 20 turnos repartidas entre DeepSeek (la API elegida) y Gemma e4b, modo
guiado o libre, narradores, tramas, mecánicas, prosa y cinco perfiles de jugador simulado (`ronda`, `charla`,
`impulsivo`, `rompe`, `ignora`). La API juzga cada partida con una lista fija de fallos (nombres, objetos, plazos,
jugador, contradicciones, invenciones, repeticiones, ritmo, rumbo), con nota de 0 a 10 por tipo, y el informe compara
con la tanda anterior. Queda en `%LOCALAPPDATA%\Fabula\pruebas\tandas\`. Los pulgares por turno y la valoración final
que se dan en la página se guardan en `valoraciones.jsonl` y salen en el informe de la tanda si son de sus partidas.

```
src/fabula/
├── __main__.py           arranque: prepara Ollama, servidor en segundo plano y ventana
├── config.py             configuración (variables FABULA_*)
├── ollama_setup.py       encuentra, arranca o instala Ollama (winget)
├── models/
│   ├── conversation.py         mensajes y recorte del contexto
│   ├── conversation_store.py   guarda las partidas en SQLite
│   ├── llm_client.py           habla con la API de Ollama
│   ├── api_client.py           IA en internet (APIs compatibles con OpenAI) y el conmutador Ollama/API
│   ├── model_catalog.py        los modelos que se ofrecen (Ligero / Potente)
│   ├── settings.py             preferencias guardadas (modelo elegido)
│   ├── narrator_prompt.py      instrucciones del narrador (su "personalidad")
│   ├── world.py                crea el mundo de cada historia (una vez, al empezar)
│   ├── analyst.py              el analista: tras cada turno, qué ha pasado (JSON)
│   ├── characters.py           fichas .md de personajes: pensamientos, recuerdos
│   └── story.py                carpeta de cada partida (historia, fichas, crónica)
├── controllers/
│   ├── chat.py                 partidas y turnos (narrar + analizar)
│   └── ai_model.py             elegir, descargar y recordar el modelo
└── views/                rutas web (FastAPI) y la página
```

Las explicaciones de cada decisión están en [`NOTAS_DEV.md`](NOTAS_DEV.md).

## Licencia

[AGPL-3.0](LICENSE). Fábula nace de la base de [Grasp](https://github.com/hopensource-st/grasp), un tutor de programación local.

La creación del mundo (amenaza vigente, amenaza al acecho y rostros) se inspira en la «Máquina del Apocalipsis» de *[Caucho y Cromo](https://devir.es/catalogo/rol/caucho-y-cromo)*, de Roberto Alhambra (Devir), adaptada a cualquier género. La estructura de cada aventura sigue las *[9Qs](https://solonexus.blogspot.com)*, motor de rol en solitario de John Fiore (CC BY-NC-SA), con nuestras propias palabras.
