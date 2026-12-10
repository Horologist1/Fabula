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
- `src/fabula/models/condense.py`: Ideas largas en el formulario (Miguel, 9 dic: «¿hay máximo en "De qué va tu historia"? por si alguien pega un prompt hecho en otro sitio»).
  - Funciones: `full()`, `cut()`, `long_fields()`, `apply()`
- `src/fabula/models/consequences.py`: Consecuencias: las marcas que dejan los fallos y los precios (PLAN.md, apartado 5). Python las lleva; la IA las cuenta.
  - Funciones: `severity()`, `name_for()`, `lasts()`, `empty()`, `add()`, `heal()`
- `src/fabula/models/conversation.py`
  - Clases: `Message`, `Conversation`
- `src/fabula/models/conversation_store.py`: Guarda las conversaciones en un archivo SQLite (sqlite3 viene con Python).
  - Clases: `ConversationStore`
- `src/fabula/models/creatures.py`: Criaturas (Miguel, 8 dic): vampiros, hombres lobo, zombis… como tercer grupo de «lo que quieres sí o sí», junto a personajes y giros. Se combinan con cualquier trama y ambientación (romance con vampiros,…
  - Funciones: `wanted()`, `rule()`, `line()`, `clean()`, `player()`, `player_rule()`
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
- `src/fabula/models/libre.py`: La historia libre (Miguel, 10 dic, mirando Old Greg's Tavern): la misma partida de siempre (tirada con sus elementos, idea central, prólogo con el punto de partida y el conflicto), pero sin misiones ni objetivos que…
  - Funciones: `free()`, `guide()`, `schedule()`, `chapter_due()`, `chapter()`, `merge_canon()`
- `src/fabula/models/llm_client.py`
  - Clases: `OllamaClient`
- `src/fabula/models/memory.py`: La memoria de la partida, por prioridades, y el Diario donde el jugador la ve y la corrige.
  - Funciones: `load()`, `save()`, `clean()`, `without_turn()`, `turn_of()`, `score()`
- `src/fabula/models/model_catalog.py`: Los modelos de IA que se ofrecen al usuario: uno ligero, uno potente y uno muy potente.
  - Clases: `ModelOption`
- `src/fabula/models/narrator_prompt.py`: Instrucciones del narrador. Es la "personalidad" de Fábula: cambiar este texto cambia cómo cuenta. Se envía con cada turno, así que está escrito corto: cada palabra cuenta (y gasta).
  - Funciones: `prose_of()`, `shapes()`, `deal_shape()`, `turn_shape()`, `beat_intensity()`, `voice_block()`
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
  - Funciones: `choices()`, `generate()`, `base()`, `save_base()`, `load_base()`, `view()`
- `src/fabula/models/presets.py`: Configuraciones guardadas: todo lo elegido para crear una partida, con un nombre, para empezar otra igual. Antes (7 dic) había dos clases, «mundo» (el formulario) y «personaje» (Tu personaje), cada una en su paso;…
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
- `src/fabula/bench.py`: Tanda de pruebas: `python -m fabula.bench` juega varias partidas de prueba (playtest.py) en configuraciones repartidas (modelo, modo guiado o libre, narrador, trama, mecánicas y perfil de jugador), las juzga con una…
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
    n5["condense.py"]
    n6["consequences.py"]
    n7["conversation.py"]
    n8["conversation#95;store.py"]
    n9["creatures.py"]
    n10["decisions.py"]
    n11["elements.py"]
    n12["facts.py"]
    n13["feedback.py"]
    n14["feelings.py"]
    n15["files.py"]
    n16["ideas.py"]
    n17["layers.py"]
    n18["libre.py"]
    n19["llm#95;client.py"]
    n20["memory.py"]
    n21["model#95;catalog.py"]
    n22["narrator#95;prompt.py"]
    n23["offscreen.py"]
    n24["omens.py"]
    n25["persona.py"]
    n26["plot#95;types.py"]
    n27["plot#95;types#95;more.py"]
    n28["plots.py"]
    n29["plots#95;more.py"]
    n30["portraits.py"]
    n31["premise.py"]
    n32["presets.py"]
    n33["relics.py"]
    n34["repeats.py"]
    n35["review.py"]
    n36["revise.py"]
    n37["romance.py"]
    n38["settings.py"]
    n39["share.py"]
    n40["spine.py"]
    n41["starts.py"]
    n42["steps.py"]
    n43["story.py"]
    n44["suitors.py"]
    n45["tarot.py"]
    n46["thoughts.py"]
    n47["threads.py"]
    n48["tidy.py"]
    n49["trial.py"]
    n50["usage.py"]
    n51["used#95;names.py"]
    n52["world.py"]
  end
  subgraph Controlador
    n53["adventure.py"]
    n54["ai#95;model.py"]
    n55["chat.py"]
    n56["painting.py"]
    n57["trials.py"]
    n58["turn#95;prompt.py"]
  end
  subgraph Vista
    n59["web.py"]
  end
  subgraph Otros
    n60["#95;#95;main#95;#95;.py"]
    n61["bench.py"]
    n62["config.py"]
    n63["image#95;setup.py"]
    n64["ollama#95;setup.py"]
    n65["playtest.py"]
  end
  n0 --> n7
  n0 --> n14
  n0 --> n22
  n0 --> n33
  n0 --> n46
  n0 --> n52
  n1 --> n7
  n2 --> n4
  n3 --> n45
  n4 --> n15
  n4 --> n3
  n5 --> n7
  n5 --> n22
  n8 --> n7
  n10 --> n45
  n11 --> n45
  n11 --> n24
  n12 --> n7
  n12 --> n22
  n18 --> n47
  n18 --> n7
  n18 --> n22
  n19 --> n17
  n19 --> n7
  n20 --> n15
  n23 --> n45
  n24 --> n45
  n24 --> n11
  n25 --> n45
  n26 --> n27
  n28 --> n11
  n28 --> n26
  n28 --> n29
  n28 --> n37
  n28 --> n7
  n28 --> n45
  n30 --> n4
  n30 --> n9
  n30 --> n52
  n30 --> n7
  n30 --> n1
  n31 --> n15
  n31 --> n7
  n31 --> n22
  n31 --> n11
  n31 --> n24
  n31 --> n28
  n31 --> n37
  n31 --> n41
  n31 --> n45
  n31 --> n52
  n31 --> n5
  n31 --> n9
  n32 --> n15
  n33 --> n12
  n33 --> n52
  n35 --> n7
  n35 --> n22
  n36 --> n7
  n36 --> n22
  n37 --> n26
  n38 --> n15
  n40 --> n7
  n40 --> n22
  n40 --> n15
  n40 --> n52
  n41 --> n15
  n42 --> n7
  n42 --> n18
  n42 --> n28
  n42 --> n37
  n42 --> n41
  n42 --> n22
  n42 --> n52
  n43 --> n4
  n43 --> n15
  n44 --> n14
  n44 --> n52
  n46 --> n4
  n47 --> n15
  n47 --> n20
  n48 --> n7
  n48 --> n22
  n48 --> n20
  n48 --> n35
  n49 --> n12
  n49 --> n33
  n49 --> n7
  n49 --> n22
  n49 --> n45
  n49 --> n52
  n50 --> n15
  n51 --> n15
  n52 --> n7
  n52 --> n14
  n52 --> n9
  n52 --> n11
  n52 --> n25
  n52 --> n24
  n52 --> n28
  n52 --> n37
  n52 --> n18
  n52 --> n41
  n52 --> n31
  n52 --> n22
  n52 --> n45
  n52 --> n16
  n53 --> n4
  n53 --> n14
  n53 --> n43
  n53 --> n45
  n53 --> n6
  n53 --> n2
  n53 --> n10
  n53 --> n11
  n53 --> n20
  n53 --> n23
  n53 --> n24
  n53 --> n28
  n53 --> n47
  n53 --> n26
  n53 --> n35
  n53 --> n37
  n53 --> n18
  n53 --> n40
  n53 --> n41
  n53 --> n48
  n53 --> n58
  n53 --> n52
  n53 --> n42
  n54 --> n1
  n54 --> n7
  n54 --> n19
  n54 --> n21
  n54 --> n38
  n55 --> n0
  n55 --> n4
  n55 --> n7
  n55 --> n22
  n55 --> n5
  n55 --> n9
  n55 --> n17
  n55 --> n18
  n55 --> n14
  n55 --> n8
  n55 --> n19
  n55 --> n43
  n55 --> n45
  n55 --> n12
  n55 --> n34
  n55 --> n36
  n55 --> n16
  n55 --> n6
  n55 --> n2
  n55 --> n3
  n55 --> n10
  n55 --> n11
  n55 --> n20
  n55 --> n23
  n55 --> n24
  n55 --> n25
  n55 --> n28
  n55 --> n47
  n55 --> n26
  n55 --> n33
  n55 --> n46
  n55 --> n37
  n55 --> n40
  n55 --> n41
  n55 --> n44
  n55 --> n50
  n55 --> n48
  n55 --> n51
  n55 --> n31
  n55 --> n53
  n55 --> n56
  n55 --> n57
  n55 --> n58
  n55 --> n52
  n55 --> n42
  n56 --> n4
  n56 --> n43
  n56 --> n25
  n56 --> n30
  n56 --> n52
  n57 --> n7
  n57 --> n43
  n57 --> n45
  n57 --> n49
  n57 --> n12
  n57 --> n6
  n57 --> n23
  n57 --> n33
  n57 --> n58
  n57 --> n52
  n58 --> n4
  n58 --> n7
  n58 --> n14
  n58 --> n43
  n58 --> n45
  n58 --> n49
  n58 --> n6
  n58 --> n2
  n58 --> n3
  n58 --> n10
  n58 --> n11
  n58 --> n12
  n58 --> n20
  n58 --> n23
  n58 --> n25
  n58 --> n28
  n58 --> n33
  n58 --> n47
  n58 --> n22
  n58 --> n17
  n58 --> n34
  n58 --> n16
  n58 --> n52
  n58 --> n42
  n58 --> n37
  n58 --> n18
  n58 --> n40
  n58 --> n44
  n58 --> n24
  n59 --> n62
  n59 --> n55
  n59 --> n54
  n59 --> n38
  n59 --> n5
  n59 --> n13
  n59 --> n64
  n59 --> n63
  n59 --> n8
  n59 --> n1
  n59 --> n19
  n59 --> n21
  n59 --> n9
  n59 --> n11
  n59 --> n25
  n59 --> n39
  n59 --> n45
  n59 --> n22
  n59 --> n30
  n59 --> n32
  n59 --> n52
  n60 --> n62
  n60 --> n64
  n60 --> n19
  n60 --> n38
  n60 --> n59
  n61 --> n62
  n61 --> n65
  n61 --> n7
  n61 --> n13
  n61 --> n59
  n63 --> n62
  n63 --> n30
  n65 --> n62
  n65 --> n64
  n65 --> n11
  n65 --> n25
  n65 --> n34
  n65 --> n7
  n65 --> n59
  n65 --> n54
```

## Reglas de arquitectura

- Cumple: no hay dependencias prohibidas entre capas.
