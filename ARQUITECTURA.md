<!-- Generado por Grasp. Se actualiza solo tras cada cambio en el código; los cambios a mano se perderán. -->
# Arquitectura: Fabula

Tipo de proyecto: Aplicación MVC (Python/Java).

Las dependencias deben ir en un solo sentido: **Vista → Controlador → Modelo**.

## Modelo

- `src/fabula/models/analyst.py`: Analiza una narración y devuelve un JSON con información sobre los personajes, pensamientos, y otros elementos de la historia.
  - Clases: `Analysis`
- `src/fabula/models/api_client.py`: Envía solicitudes HTTP a APIs compatibles para chatear con modelos de IA usando la clave del usuario.
  - Clases: `ApiClient`, `AIClient`
- `src/fabula/models/characters.py`: Parsea y gestiona fichas de personajes en formato Markdown.
  - Clases: `Character`, `CharacterBook`
- `src/fabula/models/consequences.py`: Define y gestiona las consecuencias en una aventura, clasificándolas por gravedad y tipo.
  - Funciones: `severity()`, `empty()`, `add()`, `heal()`, `label()`, `active()`
- `src/fabula/models/conversation.py`: Define una clase `Conversation` para manejar mensajes de una conversación.
  - Clases: `Message`, `Conversation`
- `src/fabula/models/conversation_store.py`: Guarda y administra conversaciones en una base de datos SQLite.
  - Clases: `ConversationStore`
- `src/fabula/models/feelings.py`: Almacena y transforma sentimientos de personajes hacia el protagonista en lenguaje vicario.
  - Funciones: `band()`, `word()`, `apply()`, `narrator_line()`, `for_panel()`
- `src/fabula/models/llm_client.py`: Interactúa con la API HTTP de Ollama para gestionar modelos y conversaciones.
  - Clases: `OllamaClient`
- `src/fabula/models/model_catalog.py`: Define y gestiona los modelos de IA disponibles para el usuario.
  - Clases: `ModelOption`
- `src/fabula/models/narrator_prompt.py`: Guarda configuración del narrador en español para mantener tono y reglas.
- `src/fabula/models/plots.py`: Guarda y define tramas por género en un mundo de juego de rol.
  - Funciones: `detect()`, `of()`, `main()`, `fill()`, `road()`
- `src/fabula/models/portraits.py`: Define el estilo artístico y personaliza el prompt para generar retratos de personajes coherentes con su ficha y la historia.
  - Clases: `ImageClient`, `CloudPainter`
- `src/fabula/models/settings.py`: Guarda las preferencias del usuario en un archivo JSON.
  - Clases: `Settings`
- `src/fabula/models/story.py`: Lee y guarda la configuración de historia, personaje y mundo desde `historia.md` y gestiona su estado entre turnos.
  - Clases: `Story`
- `src/fabula/models/tarot.py`: Define y gestiona las cartas de una baraja de tarot, incluyendo sus significados y mazos.
  - Funciones: `meaning()`, `label()`, `new_decks()`, `draw()`, `discard()`, `draw_vision()`
- `src/fabula/models/trial.py`: Arriesga cartas de Números y decide éxito, complicación o fallo con criterios narrativos.
  - Funciones: `value()`, `suit()`, `best()`, `resolve()`, `judge()`, `deal()`
- `src/fabula/models/used_names.py`: Guarda y administra nombres utilizados para evitar repeticiones en nuevas partidas.
  - Clases: `UsedNames`
- `src/fabula/models/world.py`: Genera el mundo inicial de la historia usando tarot y restricciones para evitar clichés.
  - Funciones: `schema()`, `wants_romance()`, `plot_fields()`, `titles()`, `definers()`, `player_line()`

## Controlador

- `src/fabula/controllers/chat_controller.py`: Coordina el flujo de la partida entre usuario, modelos y estado guardado.
  - Clases: `ChatController`
- `src/fabula/controllers/model_controller.py`: Selecciona, descarga y guarda el modelo de IA en Ollama o una API.
  - Clases: `ModelController`
- `tests/test_chat_controller.py`: Guarda conversaciones y sus mensajes en base de datos SQLite.
  - Clases: `FakeClient`, `BrokenClient`, `StoryClient`, `WorldClient`, `SummaryClient`, `NextClient`
- `tests/test_model_controller.py`: Realiza pruebas unitarias para el controlador de modelos en Fabula.
  - Clases: `FakeOllama`

## Vista

- `src/fabula/views/web.py`: Define y gestiona las rutas HTTP finas para interacción web entre navegador y controlador.
  - Clases: `ModelChoice`, `ApiChoice`, `Question`, `TrialStart`, `TrialChoice`, `CardPlay`, `StorySetup`, `PlayerSheet`, `Preferences`, `PortraitEngine`, `RepaintRequest`

## Otros

- `src/fabula/__main__.py`: Arranca el servidor de Fábula en segundo plano y abre su interfaz web tras preparar Ollama.
  - Funciones: `message()`, `ask()`, `error()`, `already_running()`, `wait_for_ollama()`, `ensure_ollama()`
- `src/fabula/config.py`: Lee configuración de variables de entorno para Fábula.
- `src/fabula/image_setup.py`: Descarga y prepara el motor de imágenes de Stable Diffusion para pintar retratos.
  - Clases: `ImageEngine`
- `src/fabula/ollama_setup.py`: Administra la instalación y ejecución de Ollama en Windows usando winget.
  - Funciones: `find_ollama()`, `start()`, `gpu_memory_gb()`, `install()`
- `tests/test_api_client.py`: Guarda y recuerda la API y su clave usada en cada sesión de Fábula.
  - Clases: `FakeApi`
- `tests/test_cartas.py`: Ejecuta pruebas para módulos de tarot, trial, consecuencias y retratos.
  - Funciones: `test_comprobaciones_de_la_baraja_y_las_pruebas()`
- `tests/test_characters.py`: Realiza pruebas unitarias para la clase `Character` y `CharacterBook` en el módulo `fabula.models.characters`.
  - Funciones: `test_leer_y_escribir_conserva_la_ficha_y_las_secciones_a_mano()`, `test_pensamientos_nuevos_arriba_y_con_limite()`, `test_recuerdos_con_limite_olvidan_el_mas_antiguo()`, `test_no_guarda_recuerdos_repetidos()`, `test_recuerdos_relevantes_aunque_sean_antiguos()`, `test_nombres()`
- `tests/test_image_setup.py`: Gestiona descargas y reinicios, descomprime y verifica instalación de modelos en SQLite.
  - Clases: `FakeResponse`
- `tests/test_portraits_cloud.py`: Guarda las conversaciones en base de datos y prueba el funcionamiento de generación de retratos con distintas condiciones.
  - Funciones: `test_el_prompt_corto_cabe_y_conserva_el_estilo()`, `test_la_composicion_es_la_misma_que_con_el_motor_local()`, `test_si_la_traduccion_falla_va_el_aspecto_en_castellano()`, `test_solo_el_interes_romantico_de_una_historia_intensa_puede_llevar_escote()`, `test_pinta_con_la_api_de_imagenes_de_infomaniak()`

## Conexiones

```mermaid
flowchart LR
  subgraph Modelo
    n0["analyst.py"]
    n1["api#95;client.py"]
    n2["characters.py"]
    n3["consequences.py"]
    n4["conversation.py"]
    n5["conversation#95;store.py"]
    n6["feelings.py"]
    n7["llm#95;client.py"]
    n8["model#95;catalog.py"]
    n9["narrator#95;prompt.py"]
    n10["plots.py"]
    n11["portraits.py"]
    n12["settings.py"]
    n13["story.py"]
    n14["tarot.py"]
    n15["trial.py"]
    n16["used#95;names.py"]
    n17["world.py"]
  end
  subgraph Controlador
    n18["chat#95;controller.py"]
    n19["model#95;controller.py"]
    n20["test#95;chat#95;controller.py"]
    n21["test#95;model#95;controller.py"]
  end
  subgraph Vista
    n22["web.py"]
  end
  subgraph Otros
    n23["#95;#95;main#95;#95;.py"]
    n24["config.py"]
    n25["image#95;setup.py"]
    n26["ollama#95;setup.py"]
    n27["test#95;api#95;client.py"]
    n28["test#95;cartas.py"]
    n29["test#95;characters.py"]
    n30["test#95;image#95;setup.py"]
    n31["test#95;portraits#95;cloud.py"]
  end
  n0 --> n4
  n0 --> n6
  n0 --> n9
  n1 --> n4
  n5 --> n4
  n7 --> n4
  n10 --> n14
  n11 --> n1
  n11 --> n2
  n11 --> n4
  n11 --> n17
  n13 --> n2
  n15 --> n4
  n15 --> n9
  n15 --> n14
  n15 --> n17
  n17 --> n4
  n17 --> n6
  n17 --> n9
  n17 --> n10
  n17 --> n14
  n18 --> n0
  n18 --> n2
  n18 --> n3
  n18 --> n4
  n18 --> n5
  n18 --> n6
  n18 --> n7
  n18 --> n10
  n18 --> n13
  n18 --> n14
  n18 --> n15
  n18 --> n16
  n18 --> n17
  n19 --> n1
  n19 --> n4
  n19 --> n7
  n19 --> n8
  n19 --> n12
  n20 --> n18
  n20 --> n2
  n20 --> n4
  n20 --> n5
  n20 --> n9
  n20 --> n13
  n20 --> n14
  n20 --> n15
  n20 --> n16
  n20 --> n17
  n21 --> n19
  n21 --> n8
  n21 --> n12
  n22 --> n24
  n22 --> n18
  n22 --> n19
  n22 --> n25
  n22 --> n1
  n22 --> n5
  n22 --> n7
  n22 --> n8
  n22 --> n9
  n22 --> n11
  n22 --> n12
  n22 --> n26
  n23 --> n24
  n23 --> n7
  n23 --> n12
  n23 --> n22
  n25 --> n24
  n25 --> n11
  n27 --> n19
  n27 --> n1
  n27 --> n4
  n27 --> n12
  n29 --> n0
  n29 --> n2
  n29 --> n17
  n30 --> n25
  n31 --> n2
  n31 --> n11
```

## Reglas de arquitectura

- Cumple: no hay dependencias prohibidas entre capas.
