<!-- Generado por Grasp. Se actualiza solo tras cada cambio en el código; los cambios a mano se perderán. -->
<!-- Puesto al día a mano el 7 dic 2026 con la lista real de módulos (docstring de cada uno e imports). -->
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
- `src/fabula/models/decisions.py`: Las decisiones del protagonista: lo que elige con un coste (perdonar, traicionar, prometer, elegir bando, mentir, sacrificar algo) no se queda en ese turno. Vuelve unos turnos después, a favor o en contra según una…
  - Funciones: `add()`, `due()`, `narrator_line()`, `reveal_line()`, `story_line()`, `panel()`
- `src/fabula/models/elements.py`: Los elementos de la historia: piezas sueltas (un mentor, una traición, una cuenta atrás…) que se reparten por los pasos de la aventura, cada una con su carta de Visión. Así cada partida se siente distinta aunque la…
  - Funciones: `own()`, `name()`, `cast_roles()`, `cast_keys()`, `seed_line()`, `keys_from()`
- `src/fabula/models/facts.py`: Los hechos del mundo: lo que llevas, dónde está cada personaje y quién ya no está (muerto o ido para siempre).
  - Funciones: `empty()`, `load()`, `same_item()`, `is_player()`, `update()`, `is_dead()`
- `src/fabula/models/feedback.py`: Valoraciones del jugador: un pulgar (arriba o abajo) con nota en cada turno y una valoración breve al final de la partida. Se guardan en un archivo JSONL (una línea por valoración, la última de cada turno es la que…
  - Clases: `Feedback`
- `src/fabula/models/feelings.py`: Sentimientos de cada personaje hacia el protagonista, del 0 al 10. Se guardan en su ficha:
  - Funciones: `band()`, `word()`, `apply()`, `narrator_line()`, `for_panel()`
- `src/fabula/models/ideas.py`: Bolsas de ideas: listas que se sortean como inspiración para la IA (mundos, lugares, misiones, rostros, cierres, finales y las frases del protagonista). Solo datos: quien las usa (world.py, turn_prompt.py) saca unas…
  - Funciones: `ideas()`
- `src/fabula/models/llm_client.py`
  - Clases: `OllamaClient`
- `src/fabula/models/memory.py`: La memoria de la partida, por prioridades, y el Diario donde el jugador la ve y la corrige.
  - Funciones: `load()`, `save()`, `clean()`, `without_turn()`, `turn_of()`, `score()`
- `src/fabula/models/model_catalog.py`: Los modelos de IA que se ofrecen al usuario: uno ligero, uno potente y uno muy potente.
  - Clases: `ModelOption`
- `src/fabula/models/narrator_prompt.py`: Instrucciones del narrador. Es la "personalidad" de Fábula: cambiar este texto cambia cómo cuenta. Se envía con cada turno, así que está escrito corto: cada palabra cuenta (y gasta).
  - Funciones: `shapes()`, `deal_shape()`, `turn_shape()`, `beat_intensity()`, `voice_block()`
- `src/fabula/models/offscreen.py`: El mundo se mueve aunque el protagonista no mire: los rostros avanzan sus planes fuera de escena, la amenaza al acecho se acerca y el secreto deja pistas antes de desvelarse. Python lleva las cuentas; la IA lo cuenta.
  - Funciones: `threat_line()`, `oppose_line()`, `advance()`, `pick_mover()`, `move()`, `narrator_line()`
- `src/fabula/models/omens.py`: Las tiradas del principio: la historia sale de las cartas, no de opciones predefinidas.
  - Funciones: `option_for()`, `cast_form()`, `positions()`, `spread()`, `stored()`, `draw_story()`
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
  - Funciones: `choices()`, `generate()`, `rule()`
- `src/fabula/models/presets.py`: Configuraciones guardadas (Miguel, 7 dic): lo elegido en el formulario («mundo») o en «Tu personaje» («personaje»), con un nombre, para cargarlo en otra partida. Un fichero JSON por configuración, en…
  - Clases: `Presets`
- `src/fabula/models/relics.py`: Objetos especiales (Miguel): algo único que consigues en la historia (una pistola, un libro, una prenda) y te da una carta más en las pruebas de la aptitud que encaja con él, cuando el árbitro ve que lo usas.
  - Funciones: `parse()`, `update()`, `used()`
- `src/fabula/models/repeats.py`: Lo que el narrador ya ha usado en sus últimos turnos, dicho con palabras concretas (sin IA).
  - Funciones: `opening()`, `repeated()`, `phrases()`, `echoed()`, `note()`, `echo_rule()`
- `src/fabula/models/review.py`: La pausa al final de cada parte: antes de planear la siguiente, la IA lee TODA la memoria de la partida.
  - Funciones: `digest()`, `chunks()`, `fit()`, `review()`
- `src/fabula/models/revise.py`: La revisión rápida de cada turno (pedida por Miguel, 7 dic: «Ahora nada de tontas» salió en una partida).
  - Funciones: `context()`, `review()`, `apply()`, `correct()`
- `src/fabula/models/romance.py`: Tipos de trama romántica (Miguel: «en romántico, ¿qué tramas pueden darse?»). Antes el romance era una sola plantilla (plots.PLOTS["romance"]) y todas las historias de amor seguían el mismo arco. Ahora cada partida…
  - Funciones: `detect()`, `choose()`, `overlay()`, `phase()`, `is_main()`, `stage()`
- `src/fabula/models/rumors.py`: El modo libre (Miguel, al estilo de Old Greg's Tavern): sin misión, actos ni final. La historia va donde la lleve el jugador, y lo que la mueve son los rumores y lo que va quedando fijado por el camino.
  - Funciones: `free()`, `parse_reading()`, `from_spread()`, `thread_text()`, `live()`, `add()`
- `src/fabula/models/settings.py`: Preferencias del usuario guardadas en un JSON (por ahora, solo el modelo elegido).
  - Clases: `Settings`
- `src/fabula/models/spine.py`: El esqueleto de la aventura (7 dic): lo fijo de la historia, escrito una vez al empezar.
  - Funciones: `signature()`, `load()`, `save()`, `current()`, `generate()`, `parse()`
- `src/fabula/models/starts.py`: Cómo empieza la partida: el tipo de arranque (Miguel, 7 dic: «las introducciones son todas similares»).
  - Funciones: `options()`, `name()`, `choose()`, `world_line()`, `recent()`, `remember()`
- `src/fabula/models/steps.py`: La aventura paso a paso: los pasos (prólogo, mini-misiones, sucesos, clímax), qué cumple cada uno, el prólogo y cuánto se describe, y preparar cada gran momento al llegar (prepare_event). El mundo en sí se crea en…
  - Funciones: `place_detail()`, `people_detail()`, `opening()`, `alone_start()`, `prologue()`, `adventure_steps()`
- `src/fabula/models/story.py`: La carpeta de una partida:
  - Clases: `Story`
- `src/fabula/models/suitors.py`: Más de un pretendiente (Miguel, 7 dic: «¿una opción de múltiples romances para que más de una persona pueda flirtear contigo?»). Con la casilla, además del interés romántico (que sigue teniendo su arco), uno o dos…
  - Funciones: `wanted()`, `can_insist()`, `how_many()`, `pick()`, `flirt_line()`, `insisting()`
- `src/fabula/models/supplies.py`: Provisiones (Miguel, 7 dic: «¿algo que mejorar en la trama survival? … que sea simple»). La regla de la trama Supervivencia decía «los recursos cuentan», pero nada los llevaba: dependía de que el narrador se acordara.
  - Funciones: `active()`, `level()`, `found()`, `gain()`, `spend()`, `narrator_line()`
- `src/fabula/models/tarot.py`: La baraja de tarot de Fábula: Python saca las cartas; la IA solo las interpreta.
  - Funciones: `conflict()`, `meaning()`, `label()`, `glossary()`, `new_decks()`, `draw()`
- `src/fabula/models/threads.py`: Los hilos de la historia: lo que ha quedado pendiente (una promesa, una pregunta sin respuesta, una pista, una deuda, un objeto que importa) para que el narrador lo retome y no se pierda entre turnos.
  - Funciones: `load()`, `save()`, `text_of()`, `update()`, `for_analyst()`, `narrator_line()`
- `src/fabula/models/tidy.py`: «Otra aventura»: antes de empezarla, la IA lee TODA la memoria y la pone en orden.
  - Funciones: `norm()`, `remember_hand()`, `numbered()`, `ask()`, `plan()`, `with_turn()`
- `src/fabula/models/trial.py`: Las pruebas: arriesgarse con cartas (PLAN.md, apartado 4). Python reparte y resuelve; la IA solo arbitra y narra.
  - Funciones: `value()`, `suit()`, `best()`, `resolve()`, `judge()`, `deal()`
- `src/fabula/models/usage.py`: Lo que cuesta cada llamada a la IA, para medir con el modelo de verdad: segundos y tokens (lo que lee y lo que escribe), por tipo de llamada. Se guardan las últimas KEPT de cada tipo en consumo.json, en la carpeta de…
  - Funciones: `load()`, `record()`, `view()`
- `src/fabula/models/used_names.py`: Nombres ya usados en otras partidas (mundos, rostros, lugares y personajes), para no repetirlos.
  - Clases: `UsedNames`
- `src/fabula/models/world.py`: Genera el mundo inicial de una historia: una sola llamada al empezar, guardada en historia.md.
  - Funciones: `act_sizes()`, `new_shape()`, `mission_faces()`, `face_name()`, `place_names_rule()`, `places_rule()`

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
  - Funciones: `past_ratio()`, `player_turn()`, `retry()`, `narrate()`, `parser()`, `play()`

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
    n8["decisions.py"]
    n9["elements.py"]
    n10["facts.py"]
    n11["feedback.py"]
    n12["feelings.py"]
    n13["ideas.py"]
    n14["llm#95;client.py"]
    n15["memory.py"]
    n16["model#95;catalog.py"]
    n17["narrator#95;prompt.py"]
    n18["offscreen.py"]
    n19["omens.py"]
    n20["persona.py"]
    n21["plot#95;types.py"]
    n22["plot#95;types#95;more.py"]
    n23["plots.py"]
    n24["plots#95;more.py"]
    n25["portraits.py"]
    n26["premise.py"]
    n27["presets.py"]
    n28["relics.py"]
    n29["repeats.py"]
    n30["review.py"]
    n31["revise.py"]
    n32["romance.py"]
    n33["rumors.py"]
    n34["settings.py"]
    n35["spine.py"]
    n36["starts.py"]
    n37["steps.py"]
    n38["story.py"]
    n39["suitors.py"]
    n40["supplies.py"]
    n41["tarot.py"]
    n42["threads.py"]
    n43["tidy.py"]
    n44["trial.py"]
    n45["usage.py"]
    n46["used#95;names.py"]
    n47["world.py"]
  end
  subgraph Controlador
    n48["adventure.py"]
    n49["ai#95;model.py"]
    n50["chat.py"]
    n51["painting.py"]
    n52["trials.py"]
    n53["turn#95;prompt.py"]
  end
  subgraph Vista
    n54["web.py"]
  end
  subgraph Otros
    n55["#95;#95;main#95;#95;.py"]
    n56["bench.py"]
    n57["config.py"]
    n58["image#95;setup.py"]
    n59["ollama#95;setup.py"]
    n60["playtest.py"]
  end
  n0 --> n6
  n0 --> n12
  n0 --> n17
  n0 --> n28
  n1 --> n6
  n2 --> n4
  n3 --> n41
  n4 --> n3
  n7 --> n6
  n8 --> n41
  n9 --> n19
  n9 --> n41
  n10 --> n6
  n10 --> n17
  n14 --> n6
  n18 --> n41
  n19 --> n41
  n20 --> n41
  n21 --> n22
  n23 --> n6
  n23 --> n9
  n23 --> n21
  n23 --> n24
  n23 --> n32
  n23 --> n41
  n25 --> n1
  n25 --> n4
  n25 --> n6
  n25 --> n47
  n26 --> n6
  n26 --> n9
  n26 --> n17
  n26 --> n19
  n26 --> n23
  n26 --> n32
  n26 --> n36
  n26 --> n41
  n26 --> n47
  n28 --> n10
  n28 --> n47
  n30 --> n6
  n30 --> n17
  n31 --> n6
  n31 --> n17
  n32 --> n21
  n33 --> n4
  n33 --> n6
  n33 --> n15
  n33 --> n17
  n33 --> n42
  n35 --> n6
  n35 --> n17
  n35 --> n47
  n37 --> n6
  n37 --> n17
  n37 --> n23
  n37 --> n32
  n37 --> n36
  n37 --> n40
  n37 --> n47
  n38 --> n4
  n39 --> n12
  n39 --> n47
  n42 --> n15
  n43 --> n6
  n43 --> n15
  n43 --> n17
  n43 --> n30
  n44 --> n6
  n44 --> n10
  n44 --> n17
  n44 --> n28
  n44 --> n41
  n44 --> n47
  n47 --> n6
  n47 --> n9
  n47 --> n12
  n47 --> n13
  n47 --> n17
  n47 --> n19
  n47 --> n20
  n47 --> n23
  n47 --> n26
  n47 --> n32
  n47 --> n33
  n47 --> n36
  n47 --> n41
  n48 --> n53
  n48 --> n2
  n48 --> n4
  n48 --> n5
  n48 --> n8
  n48 --> n9
  n48 --> n12
  n48 --> n15
  n48 --> n18
  n48 --> n19
  n48 --> n21
  n48 --> n23
  n48 --> n30
  n48 --> n32
  n48 --> n33
  n48 --> n35
  n48 --> n36
  n48 --> n37
  n48 --> n38
  n48 --> n41
  n48 --> n42
  n48 --> n43
  n48 --> n47
  n49 --> n1
  n49 --> n6
  n49 --> n14
  n49 --> n16
  n49 --> n34
  n50 --> n48
  n50 --> n51
  n50 --> n52
  n50 --> n53
  n50 --> n0
  n50 --> n2
  n50 --> n3
  n50 --> n4
  n50 --> n5
  n50 --> n6
  n50 --> n7
  n50 --> n8
  n50 --> n9
  n50 --> n10
  n50 --> n12
  n50 --> n13
  n50 --> n14
  n50 --> n15
  n50 --> n17
  n50 --> n18
  n50 --> n19
  n50 --> n20
  n50 --> n21
  n50 --> n23
  n50 --> n28
  n50 --> n29
  n50 --> n31
  n50 --> n32
  n50 --> n33
  n50 --> n35
  n50 --> n36
  n50 --> n37
  n50 --> n38
  n50 --> n39
  n50 --> n40
  n50 --> n41
  n50 --> n42
  n50 --> n43
  n50 --> n45
  n50 --> n46
  n50 --> n47
  n51 --> n4
  n51 --> n25
  n51 --> n38
  n51 --> n47
  n52 --> n53
  n52 --> n5
  n52 --> n6
  n52 --> n10
  n52 --> n18
  n52 --> n28
  n52 --> n38
  n52 --> n41
  n52 --> n44
  n52 --> n47
  n53 --> n2
  n53 --> n3
  n53 --> n4
  n53 --> n5
  n53 --> n6
  n53 --> n8
  n53 --> n9
  n53 --> n10
  n53 --> n12
  n53 --> n13
  n53 --> n15
  n53 --> n17
  n53 --> n18
  n53 --> n19
  n53 --> n20
  n53 --> n23
  n53 --> n29
  n53 --> n32
  n53 --> n33
  n53 --> n35
  n53 --> n37
  n53 --> n38
  n53 --> n39
  n53 --> n40
  n53 --> n41
  n53 --> n42
  n53 --> n44
  n53 --> n47
  n54 --> n57
  n54 --> n49
  n54 --> n50
  n54 --> n58
  n54 --> n1
  n54 --> n7
  n54 --> n9
  n54 --> n11
  n54 --> n14
  n54 --> n16
  n54 --> n17
  n54 --> n20
  n54 --> n25
  n54 --> n27
  n54 --> n34
  n54 --> n41
  n54 --> n59
  n55 --> n57
  n55 --> n14
  n55 --> n34
  n55 --> n59
  n55 --> n54
  n56 --> n57
  n56 --> n6
  n56 --> n11
  n56 --> n60
  n56 --> n54
  n58 --> n57
  n58 --> n25
  n60 --> n57
  n60 --> n6
  n60 --> n20
  n60 --> n29
  n60 --> n59
  n60 --> n54
```

## Reglas de arquitectura

- Cumple: no hay dependencias prohibidas entre capas.
