<!-- Generado por Grasp. Se actualiza solo tras cada cambio en el código; los cambios a mano se perderán. -->
<!-- Regenerado el 9 dic 2026 desde el código (rama ines/new-version): docstring de cada módulo e imports. -->
# Arquitectura: Fabula

Tipo de proyecto: Aplicación MVC (Python/Java).

Las dependencias deben ir en un solo sentido: **Vista → Controlador → Modelo**.

## Modelo

- `src/fabula/models/analyst.py`: El analista: después de cada turno lee lo narrado y devuelve en JSON qué ha pasado.
  - Clases: `Analysis`
- `src/fabula/models/api_client.py`: IA en internet con la clave del usuario: cualquier API compatible con la de OpenAI (Groq, OpenRouter, Gemini…).
  - Clases: `ApiClient`, `AIClient`
- `src/fabula/models/arcs.py`: Personajes con arco: lo que cambia en ellos a lo largo de la aventura, y lo que se pone a prueba del protagonista.
  - Funciones: `stage()`, `arc_line()`, `clean_link()`, `set_link()`, `links_between()`
- `src/fabula/models/cast.py`: Perfiles de los personajes secundarios: las 16 figuras del tarot (Sota, Caballo, Reina y Rey de cada palo).
  - Funciones: `draw()`, `profile()`, `voice()`, `narrator_line()`
- `src/fabula/models/characters.py`: Fichas de personajes: un .md por personaje, legible y editable a mano.
  - Clases: `Character`, `CharacterBook`
- `src/fabula/models/consequences.py`: Consecuencias: las marcas que dejan los fallos y los precios (PLAN.md, apartado 5). Python las lleva; la IA las cuenta.
  - Funciones: `severity()`, `lasts()`, `empty()`, `add()`, `heal()`, `label()`
- `src/fabula/models/conversation.py`
  - Clases: `Message`, `Conversation`
- `src/fabula/models/conversation_store.py`: Guarda las conversaciones en un archivo SQLite (sqlite3 viene con Python).
  - Clases: `ConversationStore`
- `src/fabula/models/creatures.py`: Criaturas (Miguel, 8 dic): vampiros, hombres lobo, zombis… como tercer grupo de «lo que quieres sí o sí», junto a personajes y giros. Se combinan con cualquier trama y ambientación (romance con vampiros,…
  - Funciones: `wanted()`, `rule()`, `line()`, `player()`, `player_rule()`, `look()`
- `src/fabula/models/decisions.py`: Las decisiones del protagonista: lo que elige con un coste (perdonar, traicionar, prometer, elegir bando, mentir, sacrificar algo) no se queda en ese turno. Vuelve unos turnos después, a favor o en contra según una…
  - Funciones: `add()`, `due()`, `narrator_line()`, `reveal_line()`, `story_line()`, `panel()`
- `src/fabula/models/elements.py`: Los elementos de la historia: piezas sueltas (un mentor, una traición, una cuenta atrás…) que se reparten por los pasos de la aventura, cada una con su carta de Visión. Así cada partida se siente distinta aunque la…
  - Funciones: `side()`, `story_text()`, `tell_key()`, `own()`, `name()`, `cast_roles()`
- `src/fabula/models/facts.py`: Los hechos del mundo: lo que llevas, dónde está cada personaje y quién ya no está (muerto o ido para siempre).
  - Funciones: `empty()`, `load()`, `same_item()`, `is_player()`, `update()`, `is_dead()`
- `src/fabula/models/feedback.py`: Valoraciones del jugador: un pulgar (arriba o abajo) con nota en cada turno y una valoración breve al final de la partida. Se guardan en un archivo JSONL (una línea por valoración, la última de cada turno es la que…
  - Clases: `Feedback`
- `src/fabula/models/feelings.py`: Sentimientos de cada personaje hacia el protagonista, del 0 al 10. Se guardan en su ficha:
  - Funciones: `band()`, `word()`, `apply()`, `narrator_line()`, `for_panel()`
- `src/fabula/models/files.py`: Guardar archivos sin riesgo de dejarlos a medias (auditoría, 9 dic).
  - Funciones: `write_text()`
- `src/fabula/models/ideas.py`: Bolsas de ideas: listas que se sortean como inspiración para la IA (mundos, lugares, misiones, rostros, cierres, finales y las frases del protagonista). Solo datos: quien las usa (world.py, turn_prompt.py) saca unas…
  - Funciones: `ideas()`
- `src/fabula/models/layers.py`: Capas opcionales del narrador que se pueden apagar para medir si ayudan (Miguel, 7 dic: «¿empezamos a simplificar?»).
  - Funciones: `off()`, `on()`, `extra()`
- `src/fabula/models/llm_client.py`
  - Clases: `OllamaClient`
- `src/fabula/models/memory.py`: La memoria de la partida, por prioridades, y el Diario donde el jugador la ve y la corrige.
  - Funciones: `load()`, `save()`, `clean()`, `without_turn()`, `turn_of()`, `score()`
- `src/fabula/models/model_catalog.py`: Los modelos de IA que se ofrecen al usuario: uno ligero, uno potente y uno muy potente.
  - Clases: `ModelOption`
- `src/fabula/models/narrator_prompt.py`: Instrucciones del narrador. Es la "personalidad" de Fábula: cambiar este texto cambia cómo cuenta. Se envía con cada turno, así que está escrito corto: cada palabra cuenta (y gasta).
  - Funciones: `shapes()`, `deal_shape()`, `turn_shape()`, `beat_intensity()`, `voice_block()`
- `src/fabula/models/offscreen.py`: El mundo se mueve aunque el protagonista no mire: los rostros avanzan sus planes fuera de escena, la amenaza al acecho se acerca y el secreto deja pistas antes de desvelarse. Python lleva las cuentas; la IA lo cuenta.
  - Funciones: `threat_line()`, `oppose_line()`, `pace()`, `advance()`, `pick_mover()`, `move()`
- `src/fabula/models/omens.py`: Las tiradas del principio: la historia sale de las cartas, no de opciones predefinidas.
  - Funciones: `option_for()`, `cast_form()`, `slot_side()`, `positions()`, `spread()`, `stored()`
- `src/fabula/models/persona.py`: La personalidad de partida del protagonista: una carta de los Arcanos Mayores.
  - Funciones: `parse()`, `clean()`, `draw()`, `meaning()`, `line()`, `rule()`
- `src/fabula/models/plot_types.py`: Tipos de cada trama (Miguel, 6 dic: «revisa los tipos de historia de cada trama»). Antes cada trama era una sola plantilla (plots.PLOTS) y todos los misterios, por ejemplo, seguían el mismo arco. Ahora la trama…
  - Funciones: `score()`, `best()`, `detect()`, `choose()`, `overlay()`, `name()`
- `src/fabula/models/plot_types_more.py`: Tipos de las seis tramas que tenían una sola plantilla (plots_more.py): venganza, golpe, secretos de familia, intriga, supervivencia y competición. Miguel (7 dic): «que no salgan siempre iguales», tomando ideas de…
- `src/fabula/models/plots.py`: Las tramas: qué mueve la historia según su género. El esqueleto de la aventura es siempre el mismo (lo que ya está, lo que se avecina, tres rostros, el objetivo, tres escenas, el giro y el clímax); cada trama lo…
  - Funciones: `free_key()`, `detect()`, `of()`, `resolve()`, `summary()`, `deal_roles()`
- `src/fabula/models/plots_more.py`: Plantillas fijas para las tramas del formulario que antes inventaba la IA en cada partida (plots.invent): Venganza, Golpe o atraco, Secretos de familia, Intriga política, Supervivencia y Competición. Miguel eligió…
- `src/fabula/models/portraits.py`: Retratos de los personajes (PLAN.md, apartado 10). Python construye el prompt a partir de la ficha y de la historia; el motor de imágenes (sd-server, ver image_setup.py) solo pinta.
  - Clases: `ImageClient`, `CloudPainter`
- `src/fabula/models/premise.py`: La idea central, antes de crear el mundo (Miguel, 7 dic: «antes de generar el mundo y la quest, debería coger los elementos y darle una pasada a ver si la propuesta es coherente»).
  - Funciones: `choices()`, `generate()`, `rule()`, `check()`
- `src/fabula/models/presets.py`: Configuraciones guardadas (Miguel, 7 dic): lo elegido en el formulario («mundo») o en «Tu personaje» («personaje»), con un nombre, para cargarlo en otra partida. Un fichero JSON por configuración, en…
  - Clases: `Presets`
- `src/fabula/models/relics.py`: Objetos clave (Miguel, 9 dic: «solo objetos clave y Recursos»): lo único que llevas que pesa en el juego. Lo demás que consigues solo se apunta en «Lo que llevas» (facts.py) para que el relato no se contradiga, sin…
  - Funciones: `rule()`, `parse()`, `update()`, `used()`, `narrator_line()`
- `src/fabula/models/repeats.py`: Lo que el narrador ya ha usado en sus últimos turnos, dicho con palabras concretas (sin IA).
  - Funciones: `opening()`, `repeated()`, `phrases()`, `echoed()`, `asked()`, `note()`
- `src/fabula/models/review.py`: La pausa al final de cada parte: antes de planear la siguiente, la IA lee TODA la memoria de la partida.
  - Funciones: `digest()`, `chunks()`, `fit()`, `review()`
- `src/fabula/models/revise.py`: La revisión rápida de cada turno (pedida por Miguel, 7 dic: «Ahora nada de tontas» salió en una partida).
  - Funciones: `context()`, `review()`, `adds_facts()`, `apply()`, `correct()`, `dialogue_draft()`
- `src/fabula/models/romance.py`: Tipos de trama romántica (Miguel: «en romántico, ¿qué tramas pueden darse?»). Antes el romance era una sola plantilla (plots.PLOTS["romance"]) y todas las historias de amor seguían el mismo arco. Ahora cada partida…
  - Funciones: `detect()`, `choose()`, `overlay()`, `phase()`, `is_main()`, `stage()`
- `src/fabula/models/rumors.py`: El modo libre (Miguel, al estilo de Old Greg's Tavern): sin misión, actos ni final. La historia va donde la lleve el jugador, y lo que la mueve son los rumores y lo que va quedando fijado por el camino.
  - Funciones: `free()`, `parse_reading()`, `from_spread()`, `thread_text()`, `live()`, `add()`
- `src/fabula/models/settings.py`: Preferencias del usuario guardadas en un JSON (por ahora, solo el modelo elegido).
  - Clases: `Settings`
- `src/fabula/models/share.py`: Compartir (Miguel, 7 dic): un trozo de la partida (un turno, una escena o toda) en una página HTML que se abre en cualquier navegador o móvil, con los retratos de quien sale, para mandarla por mensaje. Todo va…
  - Funciones: `cast()`, `page()`, `plain()`, `free_name()`
- `src/fabula/models/spine.py`: El esqueleto de la aventura (7 dic): lo fijo de la historia, escrito una vez al empezar.
  - Funciones: `signature()`, `load()`, `save()`, `current()`, `generate()`, `parse()`
- `src/fabula/models/starts.py`: Cómo empieza la partida: el tipo de arranque (Miguel, 7 dic: «las introducciones son todas similares»).
  - Funciones: `card_favorites()`, `options()`, `name()`, `settings_of()`, `weights()`, `choose()`
- `src/fabula/models/steps.py`: La aventura paso a paso: los pasos (prólogo, mini-misiones, sucesos, clímax), qué cumple cada uno, el prólogo y cuánto se describe, y preparar cada gran momento al llegar (prepare_event). El mundo en sí se crea en…
  - Funciones: `place_detail()`, `people_detail()`, `opening()`, `alone_start()`, `contract()`, `prologue()`
- `src/fabula/models/story.py`: La carpeta de una partida:
  - Clases: `Story`
- `src/fabula/models/suitors.py`: Más de un pretendiente (Miguel, 7 dic: «¿una opción de múltiples romances para que más de una persona pueda flirtear contigo?»). Con la casilla, además del interés romántico (que sigue teniendo su arco), uno o dos…
  - Funciones: `wanted()`, `can_insist()`, `how_many()`, `pick()`, `flirt_line()`, `insisting()`
- `src/fabula/models/tarot.py`: La baraja de tarot de Fábula: Python saca las cartas; la IA solo las interpreta.
  - Funciones: `conflict()`, `meaning()`, `label()`, `glossary()`, `new_decks()`, `draw()`
- `src/fabula/models/thoughts.py`: Los pensamientos de los personajes: quién piensa en cada turno y qué se le pide al analista.
  - Clases: `ThoughtAsk`
- `src/fabula/models/threads.py`: Los hilos de la historia: lo que ha quedado pendiente (una promesa, una pregunta sin respuesta, una pista, una deuda, un objeto que importa) para que el narrador lo retome y no se pierda entre turnos.
  - Funciones: `load()`, `save()`, `text_of()`, `update()`, `for_analyst()`, `narrator_line()`
- `src/fabula/models/tidy.py`: «Otra aventura»: antes de empezarla, la IA lee TODA la memoria y la pone en orden.
  - Funciones: `norm()`, `remember_hand()`, `numbered()`, `ask()`, `plan()`, `with_turn()`
- `src/fabula/models/trial.py`: Las pruebas: arriesgarse con cartas (PLAN.md, apartado 4). Python reparte y resuelve; la IA solo arbitra y narra.
  - Funciones: `value()`, `suit()`, `best()`, `resolve()`, `judge()`, `deal()`
- `src/fabula/models/usage.py`: Lo que cuesta cada llamada a la IA, para medir con el modelo de verdad: segundos y tokens (lo que lee y lo que escribe), por tipo de llamada. Se guardan las últimas KEPT de cada tipo en consumo.json, en la carpeta…
  - Funciones: `load()`, `record()`, `view()`
- `src/fabula/models/used_names.py`: Nombres ya usados en otras partidas (mundos, rostros, lugares y personajes), para no repetirlos.
  - Clases: `UsedNames`
- `src/fabula/models/world.py`: Genera el mundo inicial de una historia: una sola llamada al empezar, guardada en historia.md.
  - Funciones: `act_sizes()`, `new_shape()`, `mission_faces()`, `face_name()`, `worn_words()`, `place_forms()`

## Controlador

- `src/fabula/controllers/adventure.py`: La aventura por partes: la pausa entre partes (tejer), preparar lo que viene, el progreso, terminar u otra aventura. ChatController hereda de esta clase: aquí solo se ordena el código, todo comparte el mismo estado.
  - Clases: `Adventure`
- `src/fabula/controllers/ai_model.py`
  - Clases: `AIModelController`
- `src/fabula/controllers/chat.py`
  - Clases: `ChatController`
- `src/fabula/controllers/painting.py`: Los retratos de los personajes: pintarlos, repintarlos o poner uno propio (ver models/portraits.py). ChatController hereda de esta clase: aquí solo se ordena el código, todo comparte el mismo estado.
  - Clases: `Painting`
- `src/fabula/controllers/trials.py`: Las pruebas con cartas: el árbitro, el juez de hechos, repartir, jugar, consecuencias e Influencia (ver models/trial.py). ChatController hereda de esta clase: aquí solo se ordena el código, todo comparte el mismo estado.
  - Clases: `Trials`
- `src/fabula/controllers/turn_prompt.py`: Lo que recibe el narrador en cada turno: el mundo, la escena, el pulso, el suceso nuevo y la voz.
  - Clases: `TurnPrompt`

## Vista

- `src/fabula/views/web.py`: Vista web: rutas HTTP finas que solo pasan datos entre el navegador y el Controlador.
  - Clases: `ModelChoice`, `ApiChoice`, `Question`, `TrialStart`, `TrialChoice`, `DiaryEdit`, `CardPlay`, `StorySetup`

## Otros

- `src/fabula/__main__.py`: Punto de entrada: `python -m fabula` (o Fabula.exe).
  - Funciones: `message()`, `ask()`, `error()`, `already_running()`, `wait_for_ollama()`, `ensure_ollama()`
- `src/fabula/bench.py`: Tanda de pruebas: `python -m fabula.bench` juega varias partidas de prueba (playtest.py) en configuraciones repartidas (modelo, modo guiado o libre, narrador, trama, mecánicas, prosa y perfil de jugador), las juzga…
  - Funciones: `config_of()`, `args_for()`, `transcript()`, `judge()`, `scores()`, `metrics()`
- `src/fabula/config.py`: Configuración leída de variables de entorno (así Docker puede cambiarla sin tocar código).
- `src/fabula/image_setup.py`: El motor de imágenes: sd-server (stable-diffusion.cpp) con Z-Image Turbo, instalado en <datos>/imagenes/.
  - Clases: `ImageEngine`
- `src/fabula/ollama_setup.py`: Encuentra, arranca o instala Ollama en Windows.
  - Funciones: `find_ollama()`, `start()`, `ram_gb()`, `gpu_memory_gb()`, `install()`
- `src/fabula/playtest.py`: Partida de prueba automática: `python -m fabula.playtest` (con la IA que tengas elegida en Fábula).
  - Funciones: `past_ratio()`, `player_turn()`, `retry()`, `narrate()`, `parser()`, `saved_api()`

## Conexiones

```mermaid
flowchart LR
  subgraph Modelo
    n0["analyst.py"]
    n1["api#95;client.py"]
    n2["arcs.py"]
    n3["cast.py"]
    n4["characters.py"]
    n5["consequences.py"]
    n6["conversation.py"]
    n7["conversation#95;store.py"]
    n8["creatures.py"]
    n9["decisions.py"]
    n10["elements.py"]
    n11["facts.py"]
    n12["feedback.py"]
    n13["feelings.py"]
    n14["files.py"]
    n15["ideas.py"]
    n16["layers.py"]
    n17["llm#95;client.py"]
    n18["memory.py"]
    n19["model#95;catalog.py"]
    n20["narrator#95;prompt.py"]
    n21["offscreen.py"]
    n22["omens.py"]
    n23["persona.py"]
    n24["plot#95;types.py"]
    n25["plot#95;types#95;more.py"]
    n26["plots.py"]
    n27["plots#95;more.py"]
    n28["portraits.py"]
    n29["premise.py"]
    n30["presets.py"]
    n31["relics.py"]
    n32["repeats.py"]
    n33["review.py"]
    n34["revise.py"]
    n35["romance.py"]
    n36["rumors.py"]
    n37["settings.py"]
    n38["share.py"]
    n39["spine.py"]
    n40["starts.py"]
    n41["steps.py"]
    n42["story.py"]
    n43["suitors.py"]
    n44["tarot.py"]
    n45["thoughts.py"]
    n46["threads.py"]
    n47["tidy.py"]
    n48["trial.py"]
    n49["usage.py"]
    n50["used#95;names.py"]
    n51["world.py"]
  end
  subgraph Controlador
    n52["adventure.py"]
    n53["ai#95;model.py"]
    n54["chat.py"]
    n55["painting.py"]
    n56["trials.py"]
    n57["turn#95;prompt.py"]
  end
  subgraph Vista
    n58["web.py"]
  end
  subgraph Otros
    n59["#95;#95;main#95;#95;.py"]
    n60["bench.py"]
    n61["config.py"]
    n62["image#95;setup.py"]
    n63["ollama#95;setup.py"]
    n64["playtest.py"]
  end
  n0 --> n6
  n0 --> n13
  n0 --> n20
  n0 --> n31
  n0 --> n45
  n0 --> n51
  n1 --> n6
  n2 --> n4
  n3 --> n44
  n4 --> n14
  n4 --> n3
  n7 --> n6
  n9 --> n44
  n10 --> n44
  n10 --> n22
  n11 --> n6
  n11 --> n20
  n17 --> n16
  n17 --> n6
  n18 --> n14
  n21 --> n44
  n22 --> n44
  n22 --> n10
  n23 --> n44
  n24 --> n25
  n26 --> n10
  n26 --> n24
  n26 --> n27
  n26 --> n35
  n26 --> n6
  n26 --> n44
  n28 --> n4
  n28 --> n8
  n28 --> n51
  n28 --> n6
  n28 --> n1
  n29 --> n6
  n29 --> n20
  n29 --> n10
  n29 --> n22
  n29 --> n26
  n29 --> n35
  n29 --> n40
  n29 --> n44
  n29 --> n51
  n29 --> n8
  n30 --> n14
  n31 --> n11
  n31 --> n51
  n33 --> n6
  n33 --> n20
  n34 --> n6
  n34 --> n20
  n35 --> n24
  n36 --> n46
  n36 --> n6
  n36 --> n20
  n36 --> n18
  n36 --> n4
  n37 --> n14
  n39 --> n6
  n39 --> n20
  n39 --> n14
  n39 --> n51
  n40 --> n14
  n41 --> n6
  n41 --> n26
  n41 --> n35
  n41 --> n40
  n41 --> n20
  n41 --> n51
  n42 --> n4
  n42 --> n14
  n43 --> n13
  n43 --> n51
  n45 --> n4
  n46 --> n14
  n46 --> n18
  n47 --> n6
  n47 --> n20
  n47 --> n18
  n47 --> n33
  n48 --> n11
  n48 --> n31
  n48 --> n6
  n48 --> n20
  n48 --> n44
  n48 --> n51
  n49 --> n14
  n50 --> n14
  n51 --> n6
  n51 --> n13
  n51 --> n8
  n51 --> n10
  n51 --> n23
  n51 --> n22
  n51 --> n26
  n51 --> n35
  n51 --> n36
  n51 --> n40
  n51 --> n29
  n51 --> n20
  n51 --> n44
  n51 --> n15
  n52 --> n4
  n52 --> n13
  n52 --> n42
  n52 --> n44
  n52 --> n5
  n52 --> n2
  n52 --> n9
  n52 --> n10
  n52 --> n18
  n52 --> n21
  n52 --> n22
  n52 --> n26
  n52 --> n46
  n52 --> n24
  n52 --> n33
  n52 --> n35
  n52 --> n36
  n52 --> n39
  n52 --> n40
  n52 --> n47
  n52 --> n57
  n52 --> n51
  n52 --> n41
  n53 --> n1
  n53 --> n6
  n53 --> n17
  n53 --> n19
  n53 --> n37
  n54 --> n0
  n54 --> n4
  n54 --> n6
  n54 --> n20
  n54 --> n8
  n54 --> n16
  n54 --> n36
  n54 --> n13
  n54 --> n7
  n54 --> n17
  n54 --> n42
  n54 --> n44
  n54 --> n11
  n54 --> n32
  n54 --> n34
  n54 --> n15
  n54 --> n5
  n54 --> n2
  n54 --> n3
  n54 --> n9
  n54 --> n10
  n54 --> n18
  n54 --> n21
  n54 --> n22
  n54 --> n23
  n54 --> n26
  n54 --> n46
  n54 --> n24
  n54 --> n31
  n54 --> n45
  n54 --> n35
  n54 --> n39
  n54 --> n40
  n54 --> n43
  n54 --> n49
  n54 --> n47
  n54 --> n50
  n54 --> n52
  n54 --> n55
  n54 --> n56
  n54 --> n57
  n54 --> n51
  n54 --> n41
  n55 --> n4
  n55 --> n42
  n55 --> n23
  n55 --> n28
  n55 --> n51
  n56 --> n6
  n56 --> n42
  n56 --> n44
  n56 --> n48
  n56 --> n11
  n56 --> n5
  n56 --> n21
  n56 --> n31
  n56 --> n57
  n56 --> n51
  n57 --> n4
  n57 --> n6
  n57 --> n13
  n57 --> n42
  n57 --> n44
  n57 --> n48
  n57 --> n5
  n57 --> n2
  n57 --> n3
  n57 --> n9
  n57 --> n10
  n57 --> n11
  n57 --> n18
  n57 --> n21
  n57 --> n23
  n57 --> n26
  n57 --> n31
  n57 --> n46
  n57 --> n20
  n57 --> n16
  n57 --> n32
  n57 --> n15
  n57 --> n51
  n57 --> n41
  n57 --> n35
  n57 --> n36
  n57 --> n39
  n57 --> n43
  n57 --> n22
  n58 --> n61
  n58 --> n54
  n58 --> n53
  n58 --> n37
  n58 --> n12
  n58 --> n63
  n58 --> n62
  n58 --> n7
  n58 --> n1
  n58 --> n17
  n58 --> n19
  n58 --> n8
  n58 --> n10
  n58 --> n23
  n58 --> n38
  n58 --> n44
  n58 --> n20
  n58 --> n28
  n58 --> n30
  n58 --> n51
  n59 --> n61
  n59 --> n63
  n59 --> n17
  n59 --> n37
  n59 --> n58
  n60 --> n61
  n60 --> n64
  n60 --> n6
  n60 --> n12
  n60 --> n58
  n62 --> n61
  n62 --> n28
  n64 --> n61
  n64 --> n63
  n64 --> n23
  n64 --> n32
  n64 --> n6
  n64 --> n58
  n64 --> n53
```

## Reglas de arquitectura

- Cumple: no hay dependencias prohibidas entre capas.
