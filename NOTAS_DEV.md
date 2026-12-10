# Notas de desarrollo — Fábula

> Qué se construyó, por qué, y qué conceptos aparecen. Escrito para alguien que aprende mientras construye.

---

## Fase 1 — Mínimo jugable (2026-11-28)

### Qué se hizo

Se copió Grasp y se quitó todo lo que tenía que ver con leer código. En el fondo, Fábula es Grasp con otra personalidad.

| De Grasp | En Fábula | Por qué |
|---|---|---|
| `llm_client.py`, `conversation.py`, `conversation_store.py`, `settings.py`, `ai_model.py`, `ollama_setup.py`, `__main__.py` | **Igual** (solo cambia el nombre del paquete) | Hablar con Ollama, guardar mensajes y elegir modelo no depende de si se enseña o se narra |
| `tutor_prompt.py` | `narrator_prompt.py` | La personalidad es lo único que convierte un chat en un tutor o en un narrador |
| `workspace`, `code_structure`, `architecture_map`, `project_profile` | **Fuera** | Fábula no lee carpetas |
| `model_catalog.py` | Otros modelos | Los `*-coder` explican bien código pero narran sin gracia |

**Concepto: reutilizar por capas.** Como Grasp separa Modelo, Vista y Controlador, se pudo cambiar el "qué hace" (el prompt y el controlador) sin tocar el "cómo habla con la IA" (el cliente) ni el "cómo se guarda" (el store). Si todo estuviera mezclado en un archivo, habría que haber reescrito mucho más.

### Decisiones

- **Copia, no librería compartida.** Sacar el código común a un paquete que usen los dos proyectos obliga a mantener versiones y compatibilidad. Con dos proyectos pequeños, copiar es más barato. Si algún día hay un tercero, se reconsidera.
- **Las opciones van como texto (`1. 2. 3.`)** al final de cada narración. El jugador escribe el número o cualquier otra cosa. Es lo más simple que funciona; en la fase 2 serán botones.
- **Puerto 8010 y carpeta `%LOCALAPPDATA%\Fabula`.** Así Grasp y Fábula pueden estar abiertos a la vez sin pisarse. La carpeta va sin tilde para evitar problemas con rutas en algunas herramientas.
- **Internamente se sigue diciendo `conversation`.** Una partida *es* una conversación (mensajes del jugador y del narrador). En la página se dice "partida"; renombrar clases y rutas no aportaría nada.
- **Se quitó Mermaid** (diagramas): un narrador no los necesita y eran ~3 MB.
- **`.exe` como Grasp.** `build_exe.ps1` es el de Grasp cambiando nombres: PyInstaller mete Python + Fábula en `dist\Fabula.exe` (~18 MB), sin consola, con su propia ventana (pywebview) y avisos de Windows. Al abrirlo instala Ollama si falta y pide elegir modelo. El nombre del archivo va sin tilde para evitar problemas con rutas.
- **Sin Docker todavía.** Se añadirá si hace falta (el de Grasp sirve casi tal cual).

### El prompt del narrador

Está en `models/narrator_prompt.py`. Claves:
- **Segunda persona** («abres la puerta»): el jugador es el protagonista.
- **"Nunca decidas por el jugador"**: el error típico de los modelos es escribir lo que el protagonista dice o siente.
- **Relaciones primero**: los personajes tienen nombre, deseos y memoria, y la confianza cambia poco a poco. Esto prepara el terreno para las fichas de personajes.
- **Exactamente tres opciones, una de relación**: da estructura y mantiene el foco en los personajes.

### Límite conocido

El modelo solo ve los últimos turnos que caben en 8.192 tokens (unos 20-30 turnos). En partidas largas olvidará a los primeros personajes. Lo resolverán las fases siguientes.

---

## Fase 2 — Fichas de personajes automáticas (2026-11-28)

> Basado en las ideas del motor LW de `ai-dungeon-affinity-script`, sin su código: allí había que adivinar con
> expresiones regulares; aquí Fábula controla todo el programa.

### La idea: dos llamadas por turno

```
1. Narrador  (streaming)    → la prosa y las 3 opciones           POST /conversations/{id}/chat
2. Analista  (JSON fijo)    → quién está, qué piensa, qué pasó    POST /conversations/{id}/analyze
```

La página llama al paso 2 en cuanto termina el 1, enseña «Actualizando personajes…» y no deja escribir hasta que acaba (unos 4-9 s). Así el siguiente turno ya tiene las fichas al día.

**Por qué separar:** un modelo pequeño narra peor si además tiene que acordarse de meter etiquetas (`{log: ...}` en LW). En cambio, *extraer* datos de un texto ya escrito lo hace bien. Y Ollama puede **obligarle a responder con una forma JSON exacta** (el parámetro `format` con un *JSON Schema*), así que Python nunca recibe algo que no pueda leer.

**Concepto: JSON Schema.** Es una descripción de la forma que debe tener un JSON: qué campos, de qué tipo, cuáles son obligatorios. Está en `models/analyst.py` (`SCHEMA`). Ollama lo convierte en reglas que impiden al modelo escribir otra cosa.

### Archivos de cada partida

```
%LOCALAPPDATA%\Fabula\partidas\<id>\
  personajes\mira.md    ficha: descripción, ## Pensamientos, ## Recuerdos, ## Quiere
  cronica.md            momentos que cambian relaciones, una línea cada uno
  estado.json           lo que Python recuerda: turno, presentes, quién pensó cuándo, nombres pendientes
```

El botón **Fichas** de la cabecera abre la carpeta en el Explorador. Las fichas se pueden editar a mano: Python las vuelve a leer en cada turno, y cualquier sección nueva (`## Notas mías`) se conserva.

### Reglas (Python decide, la IA solo informa)

- **Fichas nuevas:** un nombre sin ficha tiene que salir en **2 turnos distintos** (`APPEARANCES_TO_CREATE`) para que se cree su ficha. Así no se llena la carpeta de figurantes. Si en 20 turnos no vuelve a salir, se olvida. Es la versión automática del `suggest_after` de LW.
- **Quién piensa:** de los personajes en escena, el que lleva más tiempo sin pensar (por turnos, como en LW). El analista solo escribe el pensamiento de ese personaje.
- **Pensamientos visibles:** salen en el chat en cursiva con borde discontinuo (`💭 Mira (+) «...»`). Se guardan en la partida con el rol `thought` para verlos al volver a abrirla, pero **nunca se envían al narrador como mensajes**: le llegan a través de la ficha (los 2 últimos).
- **Recuerdos:** cuando el analista detecta algo que cambia una relación (una promesa, un regalo, una mentira…), lo apunta en la crónica y en los `## Recuerdos` de **todos los presentes** (lo vieron). Quien pensó ese turno guarda también su punto de vista: `(Turno 3) Le regalaste un anillo a Mira. — «Por fin alguien amable.»`. Se guardan 8 por personaje.
- **Recuerdos relevantes:** al narrador le llegan los 2 recuerdos que más palabras comparten con lo que acabas de escribir, por antiguos que sean (como en LW: dale una lámpara a Mira y recordará la que rompiste).
- **Qué ve el narrador:** ficha resumida de hasta 3 personajes en escena; una línea para cada uno de los demás.

### Decisiones

- **Si el analista falla, el turno no se pierde.** La narración ya está guardada; solo se avisa de que no se actualizaron los personajes.
- **No se analiza dos veces el mismo turno.** `estado.json` guarda cuántos turnos se han analizado. Si la narración falla (Ollama apagado), no hay turno nuevo y no se vuelve a procesar el anterior.
- **«Reiniciar partida» borra también los personajes.** La historia empieza de cero.
- **Analista a temperatura 0:** sin creatividad, siempre responde igual ante lo mismo.

### Lo que se aprendió probando con Ollama

1. **Lista `nuevos` aparte → el modelo la dejaba vacía.** Se cambió a que `presentes` lleve `nombre`, `quien` y `quiere` de *todos*; Python solo usa la descripción de los que no tienen ficha. Pedir lo mismo para todos es más fácil para un modelo pequeño que pedirle que compare con una lista.
2. **Pensamientos confusos** («Mira me mira…»). Se arregló repitiendo la instrucción **al final** del mensaje: los modelos pequeños atienden más a lo último que leen.
3. **Los ejemplos se copiaban palabra por palabra.** Con un ejemplo de estilo, el modelo lo devolvía tal cual. Se quitó el ejemplo.

### Preguntas abiertas
- ¿Con qué frecuencia detecta la crónica momentos importantes? Puede que sea demasiado estricto (o demasiado generoso).
- ¿2 apariciones es buen umbral, o hace falta 1 para personajes que solo salen una vez pero importan?
- ¿Narra bien `qwen2.5:7b` en español o hay que subir al potente? (Probado solo con los `*-coder`, que son los que hay instalados.)

---

## Fase 2.5 — Elegir historia y protagonista al empezar (2026-11-28)

**Elección de modelo:** ya venía de Grasp. La primera vez (o si el modelo elegido se borra) aparece la ventana para elegir entre Ligero y Potente, con su barra de descarga.

**Nueva historia:** en vez del mensaje de bienvenida, cada partida nueva (o reiniciada) muestra un formulario dentro del chat:
- **Tipo de historia:** Fantasía, Ciencia ficción, Terror, Misterio, Romance, Aventura, Histórica u **Otro** (texto libre).
- **Nombre** y **pronombres** (ella / él / elle): el castellano necesita saber el género gramatical («estás cansada» o «cansado»).
- **¿Quién eres?** (opcional): si se deja vacío, el narrador inventa un pasado acorde al género.

Al pulsar «Empezar historia»: se crea la partida, se guarda `historia.md` (`PUT /conversations/{id}/story`), la partida pasa a llamarse «Aria · Terror» y se juega el primer turno.

**Por qué en `historia.md` y en cada turno.** El primer mensaje acaba saliendo de la memoria del modelo cuando la conversación crece. Por eso el género y el protagonista se envían en cada turno como un mensaje de sistema aparte (`_setup_message`). En las próximas fases `historia.md` guardará también el arco de tres actos. Se puede editar a mano.

**El protagonista nunca tiene ficha.** El analista recibe su nombre: no lo cuenta como personaje, y en los pensamientos los demás lo llaman por su nombre o con sus pronombres.

**Un fallo de JavaScript que conviene recordar:** `form.reset()` vuelve a los valores *por defecto* (`defaultChecked`), no a los que se pusieron con `checked`. Se marcó el género así y se dejaba el formulario sin ninguno marcado. Se vio probando la página en el navegador, no en los tests de Python, porque es código de la Vista.

**Otra vez la copia de ejemplos:** con el ejemplo «la posadera, Mira» en el prompt del narrador, el modelo llamó Mira a una criatura de terror. Los prompts ya no llevan nombres de ejemplo.

---

## Fase 2.6 — Historias a medida, mundo original y estilo máster (2026-11-28)

### Formulario de nueva historia
- **Hasta 3 tipos combinados** (casillas; al llegar a 3 se bloquean las demás) + uno escrito a mano.
- **Tono y estilo** con tus palabras («dark romance lento con mucho terror psicológico…»).
- **Intensidad** suave / media / intensa: Python la traduce a una instrucción concreta para el narrador (`INTENSITY` en `chat.py`).
- **Evitar:** temas que no deben aparecer; va en cada turno como «evita por completo, sin excepciones».

### El mundo: una llamada al empezar, un resumen en cada turno
`models/world.py` crea una ficha de mundo (nombre, premisa, 3 rasgos, 4 lugares, 2 facciones, conflicto y **un secreto** que solo ve el narrador). Se guarda en `historia.md` (sección `## Mundo`) y se puede editar. El jugador la ve antes de empezar, sin el secreto, con **Otro mundo** y **Cambiar datos**.

**Ahorro de tokens:** el mundo se genera *una vez*. En cada turno el narrador recibe un resumen (~250-300 tokens reales): premisa, rasgos, fuerzas, conflicto, secreto, la descripción **solo del lugar actual** y el nombre de los demás. El lugar actual lo detecta el analista (nuevo campo `lugar`).

**Originalidad sin gastar tokens:**
- **Ingredientes al azar:** Python sortea 2 de una lista de 50 motivos («un dios que debe dinero», «cartas que llegan antes de escribirse»…) que el mundo tiene que incluir. Así cada partida es distinta aunque se elija lo mismo.
- **Nombres y palabras prohibidas:** los nombres típicos de IA (Eldoria, Elara, Kael…) y las palabras que acaban en todos los lugares (Sombra, Susurros, Olvido…).
- **Temperatura 0.9** para inventar (el analista sigue a 0).

**Concepto: `historia.md` por secciones.** «Nombre:» aparece en el protagonista y en el mundo, así que el lector (`_parse_sections` en `story.py`) recuerda en qué sección está cada línea.

### Estilo máster
Fuera las tres opciones: el narrador deja la escena abierta, con algo que reclame atención, y termina con «¿Qué haces?». El jugador escribe cualquier cosa y el mundo reacciona de forma creíble.

### Lo aprendido probando
- **Tope de longitud en las respuestas JSON** (`max_tokens` → `num_predict` de Ollama). Con temperatura alta el modelo puede entrar en bucle; sin tope, la pantalla se quedaba esperando.
- **Recortar sin dejar frases a medias:** `_text` corta en el último punto o termina en «…».
- **Los ejemplos se copian, también los negativos:** «nunca solo "la posadera" o "el guardia"» produjo personajes llamados «La Posadera» y «El Guardia». Las instrucciones ya no llevan ejemplos concretos.
- El modelo de 14B casi no cabe en una tarjeta de 12 GB con 8.192 tokens de contexto: parte va a la CPU y tarda 1-2 minutos en crear un mundo.

---

## Fase 2.7 — Ahorrar tokens sin perder descripción (2026-11-28)

**Diagnóstico:** el 75 % de cada turno eran turnos antiguos reenviados enteros (~4.700 de ~6.000 tokens), y a partir del turno ~16 se perdían. La prosa del narrador no era el problema, así que sigue igual de descriptiva.

| Cambio | Ahorro |
|---|---|
| **Resumen continuo** (`resumen.md`): el narrador recibe enteros los últimos 6-10 turnos; cada 4 turnos más antiguos se resumen en 2-3 frases (una llamada corta) | ~2.000 tokens por turno, y la historia ya no se olvida |
| **Instrucciones del narrador** reescritas cortas, mismas reglas | 567 → 314 |
| **Fichas:** 1 pensamiento en vez de 2; de los ausentes, solo los 6 vistos más recientemente | crece menos con el número de personajes |
| **Recuerdos repetidos** (70 % de palabras en común) no se guardan | memorias más útiles |
| **Orden para la caché de Ollama** | menos tiempo de proceso |

Simulación de una partida de 25 turnos con mundo y 5 personajes: **~6.000 → ~3.900 tokens por turno**.

**Concepto: caché de prefijo.** Ollama guarda lo que ya procesó del principio del mensaje. Si el siguiente turno empieza igual, se salta esa parte. Por eso `context_window` ahora coloca:

```
[instrucciones] [historia + mundo fijo] [resumen]   ← casi nunca cambia: se reutiliza
[turnos recientes]                                   ← solo se añade el último
[lugar actual + fichas] [mensaje del jugador]        ← cambia cada turno: al final
```

Antes, el lugar actual iba dentro del bloque del mundo, y al cambiar de lugar se invalidaba todo lo que venía detrás. Ahora `narrator_view` (fijo) y `place_line` (cambiante) están separados.

**Medir de verdad:** cada llamada a la IA (narrador, árbitro, juez, analista, resumen, repaso, preparar la parte, pista) apunta sus segundos y tokens reales (`contexto` y `respuesta`, contados por Ollama o la API) en `consumo.json` de la partida (models/usage.py, `ChatController._measure`); la pestaña «Narrador» enseña la media. Una llamada nueva a la IA va dentro de `self._measure(story, "tipo")`.

---

## Fase 2.8 — Modelo: Gemma 4 (2026-11-28)

**Catálogo:** Ligero = `gemma4:e4b` (~6,6 GB), Potente = `gemma4:12b` (~7,7 GB). Gemma 4 (Google) es multilingüe, escribe bien en español y sigue bien instrucciones y JSON. El mismo modelo hace de narrador, analista y creador de mundos.

**Descartados:**
- `qwen2.5` / `mistral-nemo`: correctos, pero Gemma 4 es más reciente y se recomienda más para 12 GB.
- Modelos de rol de Hugging Face (Rocinante X 12B, Qwen3-4B-RPG-Roleplay-V2…): entrenados solo en inglés. El de 4B, además, parte de un modelo *base* que no sigue bien las instrucciones, y Fábula depende de que las siga (JSON, no dar opciones, nombres).

**Prueba real con `gemma4:12b`** (RTX 4070, 12 GB): mundo en 17 s, narración ~9 s, análisis ~5 s. 1.059 tokens reales de contexto en el turno 2, con el mundo incluido.

**Concepto: modelos que «piensan».** Gemma 4 razona antes de responder, en un campo `thinking` que no se ve. En las llamadas JSON se gastaba el tope de longitud pensando (318 tokens frente a 21) y el JSON llegaba **vacío**. Solución: `"think": False` en todas las peticiones (`llm_client.py`). Los modelos que no piensan, como los de Grasp, lo ignoran sin error.

**Truco de descarga:** si el servidor de Ollama falla, el mismo modelo se puede bajar de Hugging Face y ponerle el nombre del catálogo:
```
ollama pull hf.co/unsloth/gemma-4-12b-it-GGUF:Q4_K_M
ollama cp hf.co/unsloth/gemma-4-12b-it-GGUF:Q4_K_M gemma4:12b
```
Fábula lo ve entonces como «Potente, ya descargado».

---

## Fase 3 — La máquina de mundo y la aventura por pasos (2026-11-28)

> Inspirado en la **Máquina del Apocalipsis** de *Caucho y Cromo* (Roberto Alhambra, Devir), que funciona sobre el sistema Roleína. No se copia su texto, solo la estructura, adaptada a cualquier género.

### La ficha del mundo
En *Caucho y Cromo* la mesa rellena una ficha antes de jugar. Fábula hace lo mismo (`models/world.py`):

| Pregunta | En Fábula |
|---|---|
| ¿Cómo está el mundo? | `situacion` |
| Amenaza vigente / amenaza al acecho | `amenaza_vigente`, `amenaza_acecho` |
| Rostro 1: ¿quién se aprovecha de la amenaza vigente? | `rostro_aprovecha` |
| Rostro 2: ¿quién se beneficiaría de la amenaza al acecho? | `rostro_acecho` |
| Rostro 3: ¿quién intenta cambiar las cosas? | `rostro_cambia` |
| La misión (al pie de la ficha) | `mision` + el rostro al que va ligada |
| (Fábula) Si hay romance | `interes_romantico`, con `choque`: por qué choca con el protagonista |
| (Fábula) Arranque y lugares | objetivo, motivo y ubicación + 3 lugares con su objetivo |

Se conservan el **secreto** del narrador, los **ingredientes al azar** y los nombres prohibidos. Además, cada mundo inventa su **estilo de nombres** para que todos los personajes suenen del mismo sitio.

**Creación compartida:** el formulario tiene un apartado plegable, «Diseña tú el mundo», con las preguntas de la máquina. Todas son opcionales: lo que respondas se respeta y la IA completa el resto. También hay un campo «Interés romántico» para decir quién te atrae y la dinámica que quieres.

**Los rostros nacen con su ficha** (`personajes/*.md`) con las secciones `Papel`, `Quiere`, `Oculta` y, en el interés romántico, `Choca contigo`. El narrador las ve completas cuando el rostro está en escena; si no, ve una línea con su papel. En la vista previa el jugador ve los rostros, pero no lo que ocultan.

### ¿Qué recibe la IA de todo esto en cada turno?
- **Bloque fijo** (siempre igual, así Ollama lo reutiliza): mundo y situación, las dos amenazas («la que acecha aún no ha estallado: anúnciala con señales»), estilo de nombres, misión, nombres de los lugares y el secreto. Unos 200 tokens.
- **Rostros:** como fichas de personaje, completas si están en escena y en una línea si no.
- **Bloque que cambia:** el paso actual de la aventura y el lugar actual, con su objetivo.
- Las respuestas que escribiste en el formulario no se reenvían aparte: ya están dentro del mundo generado.

### La aventura por pasos
`adventure_steps` convierte la ficha en pasos, siguiendo los 7 de *Caucho y Cromo*: **Prólogo** (un turno, 200-250 palabras: tu vida diaria y el arranque) → **La misión** (aparece su rostro y, si hay romance, el primer encuentro con el interés romántico) → **una escena por lugar**, con el viaje como transición → **la amenaza al acecho despierta** → **Clímax** → **Después** (juego libre).

Python lleva la cuenta en `estado.json` (`paso`, `turnos_en_paso`). Se avanza cuando el analista dice `paso_cumplido` y han pasado al menos 2 turnos, o al llegar a 10 aunque no se cumpla. El narrador lo recibe como «llévalo con naturalidad, sin anunciarlo»: el jugador puede desviarse.

### Prueba real (gemma4:12b)
Mundo de dark romance + terror en 27 s. Salieron 3 rostros con sus papeles y un interés romántico («enemigos a amantes», tal como se pidió) que aparece en el turno 2. Narración ~12 s y análisis ~7 s por turno.

**Pendiente:** con el mundo más rico, el narrador escribe más de las 150 palabras pedidas (unas 250). Los dados, las consecuencias y el cromo de Roleína quedan para otra fase.

---

## Fase 3.1 — Panel de fichas en la página (2026-11-28)

El botón **Fichas** ya no abre la carpeta: abre un panel a la derecha con cuatro pestañas.
- **Personajes:** una tarjeta por personaje, con su papel, «En escena», lo que quiere, por qué choca contigo, lo que piensa ahora, y recuerdos y pensamientos anteriores plegados. Los que están en escena van primero.
- **Lugares:** los de la misión, con su descripción y objetivo, más los que el narrador ha ido añadiendo («Descubierto»), con las marcas «Estás aquí» y «Visitado». Para eso `estado.json` guarda ahora `visitados`.
- **Mundo:** tu personaje y la ficha del mundo.
- **Historia:** el resumen y los momentos clave de la crónica.

**Sin spoilers por defecto:** lo que ocultan los personajes, el secreto del mundo y el paso de la aventura solo se ven con el interruptor «Ver secretos». Los filtra el servidor (`sheets(…, spoilers)`), no la página, así que esos datos ni siquiera llegan al navegador si no se piden. Debajo hay un enlace «Abrir carpeta» para editar las fichas a mano.

El panel se actualiza solo tras cada turno, si está abierto.

**Concepto: `textContent` en vez de `innerHTML`.** Las tarjetas se construyen elemento a elemento con `textContent` (función `el`). Así, aunque el modelo escribiera algo parecido a HTML en una ficha, se mostraría como texto y nunca se ejecutaría.

**Un error que conviene recordar:** la función auxiliar `list` chocaba con la variable `list` (la lista de partidas) que ya existía en la página. JavaScript no deja declarar dos veces el mismo nombre y toda la página dejaba de funcionar. `node --check` lo detectó antes de probar en el navegador; ahora se llama `bulletList`.

---

## Fase 3.2 — Tema oscuro «noche estrellada» (2026-11-28)

- **Dos temas:** el claro (rosa) y el oscuro, con fondo azul marino (#0f1228), barras casi negras, tu mensaje en morado, botones en lavanda rosada y el rosa del icono como acento. El fondo del chat tiene un cielo muy sutil: unas pocas estrellas de 1 px y dos nebulosas tenues, hecho solo con CSS (`radial-gradient`), sin imágenes.
- **Sin daño a la vista:** el texto no es blanco puro sino lavanda (#e7e5f6). Todos los pares de colores se midieron con la fórmula de contraste WCAG: entre 6,8:1 y 14,9:1, por encima del mínimo de 4,5:1 para texto.
- **Botón en la cabecera** (luna para ir al oscuro, sol para volver al claro, dibujados en SVG). Si no has elegido nada, se sigue el modo de Windows.

**Concepto: variables CSS.** Todos los colores son variables (`--bg`, `--fg`, `--btn`…). Cambiar de tema es solo cambiar sus valores con `data-theme="dark"` en `<html>`; el resto del CSS no se toca.

**Por qué el tema se guarda en Fábula y no en el navegador.** La ventana de escritorio (pywebview) no conserva entre arranques lo que la página guarda en `localStorage`. Por eso el botón avisa al servidor (`PUT /preferences/theme`), que lo apunta en `settings.json`. Al servir la página, el servidor ya pone `data-theme` en el HTML, así que no hay un instante de tema claro al arrancar (lo que se llama un «parpadeo»).

---

## Arreglo — Un rostro que también es el interés romántico (2026-11-28)

Gemma creó a «Vorgas» como rostro y como interés romántico a la vez. Salía dos veces en la vista previa, y como las dos fichas tenían el mismo nombre, la segunda pisaba a la primera (se perdía su papel de rostro).

Ahora es algo intencionado: el prompt permite que el interés romántico sea uno de los rostros, pero pide diseñarlo como **una sola persona con los dos papeles**. Si aun así llegan dos entradas con el mismo nombre, `_merge_same_person` las funde en una ficha («intenta cambiar las cosas… y interés romántico»), con lo que quiere y lo que oculta juntos y sin repetir. Si además es el rostro de la misión, el paso «La misión» le pide al narrador que ese primer encuentro deje huella, en vez de «presentar también» a la misma persona.

---

## Arreglo — Mundos menos cursis (2026-11-28)

**Problema:** los mundos salían demasiado fantasiosos y cursis («un mar de cristal hecho de las lágrimas de un gigante que llora cuando la gente pierde la esperanza»).

**Causas:**
- Los **ingredientes al azar** eran casi todos poéticos («un mar de cristal», «lluvia que borra la tinta»), y cada mundo tenía que incluir dos.
- El prompt pedía «original, raro, con personalidad» a temperatura 0,9, y Gemma lo interpretaba como prosa lírica.
- No había ninguna regla de sobriedad.

**Cambios:**
- **50 ingredientes nuevos, con los pies en el suelo:** conflictos humanos y concretos (una deuda que pasa de padres a hijos, un puerto en cuarentena, mercenarios sin contrato…) y unos pocos inquietantes pero concretos (un bosque donde desaparece gente, una brujería que siempre cobra un precio).
- **Regla de tono adulto** en el prompt del mundo: motivos humanos (dinero, poder, miedo, amor, venganza); ni metáforas hechas realidad, ni profecías, ni elegidos. Temperatura 0,9 → 0,8.
- **Selector «Fantasía»** en el formulario: *contenida* (por defecto: exactamente un elemento fantástico o sobrenatural, con reglas y un precio, que es obligatorio si el tipo de historia es de fantasía, terror, ciencia ficción o cuento), *equilibrada* y *desbordante*. El narrador también recibe esta regla en cada turno.
- **Narrador más sobrio:** «frases claras, pocas metáforas, nada cursi ni grandilocuente; muestra con hechos y diálogo».

**Lo que se aprendió:** la primera versión de «contenida» decía «si el tipo de historia lo pide», y Gemma quitó toda la fantasía incluso pidiendo fantasía oscura y terror. Hubo que hacer el elemento **obligatorio** en esos géneros. Ahora suele aparecer como la amenaza al acecho, donde da más miedo.

**Fusión de rostros:** si un rostro es también el interés romántico, se conserva la descripción más completa en lugar de pegar las dos, y no se suman deseos o secretos que digan casi lo mismo.

---

## Nombres sin repetir y tamaño del texto (2026-11-29)

### Nombres
Gemma repetía los mismos nombres de una partida a otra («Vultum», «Varkas», «Jurn», «Kest»…), y una vez «Varkas» llegó a ser el nombre de un mundo.
- **`models/used_names.py`** guarda en `nombres_usados.json` (junto a las partidas) los nombres de mundos, rostros, lugares y personajes que van apareciendo. Hasta 300, sin repetir y sin distinguir mayúsculas.
- Al crear un mundo, el prompt incluye los **80 más recientes** («tampoco repitas, ni con variantes parecidas, nombres de otras historias»). Son unos 150 tokens, solo al crear el mundo.
- Los **favoritos de Gemma** se añadieron a la lista fija de prohibidos.
- Prueba: dos mundos seguidos salieron con nombres nuevos (Velthun, Dras, Galt… / Osh, Mork, Tulla…). Aún se cuela algún parecido («Vurn» / «Vorn»).

### Tamaño del texto
- Botones **A−** y **A+** en la cabecera: 85 %, 100 %, 115 %, 130 %, 150 %, 175 %, 200 %, 250 % y 300 %.
- **Concepto: `rem`.** Todos los tamaños de letra pasaron de píxeles fijos a `rem`, que es relativo al tamaño base de la página (`html { font-size: calc(16px * var(--fs)) }`). Cambiando solo `--fs` crece todo el texto a la vez. La barra lateral, el panel de fichas y el chat se ensanchan un poco con el texto para que no quede apretado.
- Se recuerda igual que el tema: `PUT /preferences` (que ahora guarda tema y tamaño juntos) lo apunta en `settings.json`, y el servidor lo pone en la etiqueta `<html>` al servir la página, sin parpadeo. Solo acepta valores entre 0,85 y 3.

---

## Español de España y pensamientos solo de testigos (2026-11-29)

### Español de España
A veces se colaban giros de América («¿qué tan profundo…?», algún «notás» con voseo). Ahora hay **una sola regla de idioma**, `LANGUAGE` en `narrator_prompt.py`: castellano peninsular, tú y vosotros, sin voseo, léxico de España y ningún «¿qué tan…?» ni «ahorita». La usan las cuatro llamadas: narrador, creador de mundos, analista (pensamientos, recuerdos y crónica) y resumen. Antes, el analista y el resumen no tenían ninguna regla de idioma. Si un día se ofrecen otras variantes, solo hay que tocar ese sitio, o convertirlo en una opción del formulario.

### Solo piensa quien lo ha visto
**Fallo:** personajes que no estaban en escena tenían pensamientos sobre lo ocurrido («Aún no la he visto, pero Grendel dice que…»). El personaje que piensa se elegía entre los presentes del turno anterior *y cualquiera al que se nombrara* en el texto.

**Arreglo:**
- Solo pueden pensar los que **estaban en escena**; que se les nombre no basta.
- Si el analista dice que ese personaje ya no está al final del turno (se fue a mitad de escena), su pensamiento se descarta.

Los recuerdos ya funcionaban así: solo los reciben quienes estaban presentes. El narrador sí sigue recibiendo la ficha de alguien a quien se nombra, porque necesita saber quién es aunque no esté.

---
## Publicar versiones con GitHub Actions (2026-11-29)

Hasta ahora cada versión se compilaba en local y el `.exe` se subía a mano. Ahora lo hace GitHub (`.github/workflows/publicar.yml`): al subir una etiqueta `vX.Y.Z` arranca un Windows (gratis en repositorios públicos), instala Fábula, pasa los tests, ejecuta el mismo `build_exe.ps1` y sube `Fabula.exe` a la Release.

| Decisión | Por qué |
|----------|---------|
| Se dispara con etiquetas `v*` | Publicar es un acto explícito, no cada vez que se fusiona algo |
| Tests antes de compilar | Si algo falla, no se publica un `.exe` roto |
| Mismo `build_exe.ps1` que en local | Una sola forma de compilar: lo que funciona en tu PC funciona en GitHub |
| `append_body: true` | Si la versión se crea desde la web con notas escritas a mano, se conservan y solo se añaden el enlace y la huella al final |
| "Run workflow" sin etiqueta solo compila | Para probar sin publicar; el `.exe` queda como *artifact* |
| Huella SHA-256 en las notas | Quien descarga puede comprobar que el archivo es el original |

---

## Fase 4 — Sentimientos hacia el protagonista y subtexto (2026-11-29)

> Idea traída del motor LW (`ai-dungeon-affinity-script`): Python lleva los números y la IA solo dice si suben o bajan.

### Sentimientos con números (`models/feelings.py`)
- Cada ficha tiene una sección **`## Contigo`** con valores del 0 al 10: **afinidad, confianza, atracción, obsesión**, más **1-2 propios de cada historia** que propone el mundo (miedo, rencor, deuda…), algunos marcados como ocultos.
- **Valores iniciales:** neutros (afinidad 4,5, confianza 3). El interés romántico empieza con atracción 4 y algo menos de confianza.
- **Cómo se mueven:** para cada personaje presente, el analista devuelve `hacia_ti` con un «+», «-» o «=» por sentimiento (esquema JSON dinámico, porque los sentimientos propios cambian con cada historia). Python mueve **medio punto** por turno, así que nadie pasa del odio al amor de golpe.
- **Obsesivo secreto:** en una de cada cuatro partidas, el interés romántico (o un rostro al azar) tiene una obsesión que **sube sola** cada turno en que aparece, trate como le trate el protagonista. Solo lo sabe `estado.json`.

### Subtexto: que no se les note
- **Fachada:** los rostros nacen con una sección `Aparenta` (lo que muestran) además de `Oculta`.
- **Al narrador nunca le llegan números**, sino palabras: «Siente por ti (que no se le note más de la cuenta): indiferente; recela de ti; le atraes».
- **Lo oculto llega como lo que se escapa**, según su intensidad: obsesión baja → «lo disimula bien; como mucho, una atención excesiva a tus detalles»; alta → «ya no puede ocultarlo del todo; si se siente amenazado, actúa».
- **Regla de subtexto** en el narrador: nadie dice lo que siente ni anuncia lo que trama; se nota solo en detalles.
- **Pensamientos velados:** el analista no confiesa secretos, obsesiones ni intenciones; como mucho, las insinúa.

### En el panel
Barras con el nombre del sentimiento y su palabra. La obsesión y los sentimientos ocultos solo se ven con «Ver secretos», con la barra rayada. La atracción solo aparece en personajes romanceables o si ya existe.

### Arreglos que salieron al probar
- **Nombres prohibidos que Gemma ignora** (volvió «Varkas»): tras crear el mundo, `rename_repeated` busca nombres prohibidos o ya usados (también variantes: «Vark» / «Varkas») y, con una llamada corta, pide otros nuevos con el estilo del mundo y los sustituye en todo el texto.
- **Fichas para oficios** («Guardia»): el analista descarta oficios y palabras genéricas (guardia, soldado, posadera, hombre, desconocido…).
- **El narrador se pasó a tercera persona** («da un paso hacia ella»): regla explícita de segunda persona.
- **Barras de desplazamiento** finas y del color del tema (CSS `scrollbar-color` y `::-webkit-scrollbar`), en vez del gris de Windows.

---

## Fase 5 (A del plan) — La baraja y la adivinación del mundo (2026-11-29)

> Ver [`PLAN.md`](PLAN.md), apartados 1 y 2. Python saca las cartas; la IA solo las interpreta.

### La baraja (`models/tarot.py`)
- **Dos mazos**: Visiones (la baraja entera, 78 cartas, para la historia) y Números (otra copia de las 40 numeradas, del As al 10). Los Números aún no se usan: son para las pruebas (fase B).
- **Las numeradas también tienen sentido**: la numerología de su valor (del derecho e invertida) más el ámbito del palo. Por eso entran en Visiones: más variedad en las tiradas.
- Cada carta se guarda **por su nombre** («La Torre», «Reina de Copas») en `estado.json` (`mazos`), con su descarte: no se repite hasta agotar el mazo.
- Las de Visión salen **del derecho o invertidas**. Sentido con palabras nuestras; en figuras y numeradas, el rango o el número más el ámbito del palo.

### La adivinación del mundo
- **Sustituye a los «ingredientes al azar»**: una carta por posición (cómo está el mundo, las dos amenazas, los tres rostros, el interés romántico si hay romance, la misión y el primer paso). Las posiciones que el jugador respondió en «Diseña tú el mundo» no sacan carta.
- La IA recibe las cartas con su sentido y las interpreta «de forma concreta y humana, nunca mística ni literal».
- **Frase resumen** («Te enfrentas a…»), arriba en la vista previa y en `historia.md`.
- **«Otro mundo»** baraja de nuevo y vuelve a tirar todas las cartas. Se probó una «carta aclaratoria» (cambiar una sola carta), pero Gemma rehacía el mundo entero igualmente, así que se quitó.
- La tirada se guarda legible en `historia.md` (`### Tirada del mundo`) y estructurada en `estado.json` (`tirada`).

### La carta de cada paso
- Al crear el mundo se saca una carta boca abajo por paso de la aventura (menos «Después»), en `estado.json` (`cartas_pasos`).
- **El narrador recibe la del paso actual** en la línea del paso (unos 25 tokens): «que tiña el tono y lo que ocurre, sin nombrarla».
- **Se revela al llegar al paso**: un mensaje discreto en el chat (rol `tarot`, que no se envía al modelo). La del prólogo se ve ya en la vista previa.
- **Pestaña «Tirada»** en el panel: las cartas del mundo y las de los pasos (boca abajo las que no han llegado, salvo con «Ver secretos»).

---

## Fase B1 — La ficha del protagonista (2026-11-29)

> Ver [`PLAN.md`](PLAN.md), apartados 3.1 y 3.2.

- **Definidores y aspecto en lugar de «¿Quién eres?»**: «Lo que eres», «Lo que te pesa», «Lo que buscas» y «Aspecto». No están en el formulario (solo nombre y pronombres): la IA propone los Definidores al crear el mundo (`def_*` en el mundo de `historia.md`) y el jugador los cambia en «Tu personaje», en la vista previa, donde también escribe su aspecto (que no se inventa). Un Definidor pasa a ser del jugador solo si lo cambia; así «Otro mundo» conserva sus cambios y renueva lo demás, y «Cambiar datos» no borra nada. Las partidas antiguas siguen usando su «Quién es».
- **Aptitudes por palo, con nombre fijo**: ♠ Ingenio, ♣ Vigor, ♥ Empatía, ♦ Saber (como los elementos del tarot: aire, fuego, agua, tierra). Al crear el mundo, la IA solo reparte 4 puntos (0 a 3) según el personaje; Python corrige el reparto si no suma 4 (`fix_points`). Se guardan en `historia.md` como `- Bastos: Vigor (2) — forzar cerraduras`.
- **Se pueden cambiar en la vista previa**: los puntos (no deja empezar si no suman 4), una especialidad opcional en cada aptitud y los Definidores. Al pulsar «Empezar historia» se guardan (`PUT /conversations/{id}/player`) y los Definidores pasan a ser del jugador.
- **El narrador recibe los Definidores y el aspecto** en la línea del protagonista; **las aptitudes no** (son números, y hasta las pruebas no le sirven).
- **En el panel**: la tarjeta de tu personaje con el aspecto, las aptitudes en barras (de 0 a 3) y los Definidores.
- **Lo aprendido con Gemma**: al principio la IA inventaba el nombre de cada aptitud según la historia, pero copiaba el ámbito («Conflicto», «Impulso») o mezclaba palos («Cerrar heridas» en Espadas). Con nombres fijos no hay nada que liar, y la especialidad la pone el jugador.
- Los ámbitos de los palos en `tarot.py` pasan a ser los tradicionales (Espadas, la mente; Bastos, el cuerpo y la acción), a juego con las aptitudes.

---

## Fase B2 — Las pruebas: arriesgarse con cartas (2026-11-29)

> Ver [`PLAN.md`](PLAN.md), apartado 4. Python reparte y resuelve (`models/trial.py`); la IA solo arbitra y narra.

### Cómo va una prueba
1. **El árbitro** (una llamada corta, unos 3,5 s con `gemma4:12b`) lee lo que escribes y la última narración, y decide si hay riesgo, con qué aptitud (según *cómo* lo intentas) y la dificultad. Conoce tus especialidades.
2. Si hay riesgo, **te avisa** en el sitio de la caja de escribir: «Cambiar lo que hago», «Seguir sin prueba» o «Arriesgarme». El botón **«Arriesgar»**, junto a «Enviar», hace la prueba sí o sí.
3. **Tu mano**: puntos en la aptitud + 2 cartas de Números; el mundo roba 1, 2 o 3 (fácil, media, difícil) y juega la mejor. Al principio era + 1 y 2/3/4, pero simulado salía demasiado difícil (con 3 puntos, una prueba media fallaba el 43 %). Ahora, en una prueba media se acierta el 51 % con 0 puntos y el 72 % con 3, como en los juegos de 2d6 + atributo. Ves su carta y eliges la tuya. El palo de la aptitud es el triunfo y sus cartas salen resaltadas.
4. **Resultado** (en el chat, como carta): éxito total si solo la tuya es de triunfo; con complicación si las dos o ninguna lo son y la tuya es igual o más alta (el As vale 11); si no, fallo.
5. **Después**: con complicación eliges «Conseguirlo a un precio» o «Retirarme sin daño»; con éxito total, una caja opcional «Cuéntalo tú»; con fallo se narra directamente.
6. **El narrador recibe una línea** («Prueba de Empatía (media): Fallo. No lo consigue y algo cambia a peor; elige una…») y la prueba se olvida al terminar el turno.

### Detalles
- **La mano no tapa nada**: sustituye a la caja de escribir mientras dura la prueba; en el móvil, la fila de cartas se desliza de lado.
- **Arreglo del descarte**: `draw(..., keep=True)` deja las cartas en juego (ni en el mazo ni en el descarte) hasta que se juegan. Una prueba abandonada (al recargar) devuelve sus cartas al descarte en la siguiente.
- **«Con mecánicas de juego»**: casilla en el formulario (marcada por defecto). Sin ella, o en partidas antiguas sin aptitudes, no hay árbitro ni botón «Arriesgar».
- **Influencia (adelantada de la fase C, solo «salvar una prueba»)**: empiezas con 3 cartas de Números que guardas entre turnos (`influencia` en `estado.json`). Se ven en pequeño encima de la caja de escribir (con su nombre al pasar el ratón) y en el panel. En una prueba aparecen junto a tu mano: si juegas una, se gasta. Se recupera una (sin pasar de 3) al fallar una prueba o al elegir «Conseguirlo a un precio».
- **Cualquier personaje es romanceable**: la atracción se ve en el panel para todos, y el analista sabe que cualquiera puede sentirla (no solo el interés romántico) y cuándo sube la obsesión (celos, necesidad de verte o de controlarte).
- **Obsesión secreta, a elegir**: antes, una de cada cuatro partidas tenía un obsesivo secreto al azar. Ahora se elige en el formulario: «nunca», «a veces» (una de cada cuatro, como antes; por defecto) o «siempre». Es un rostro al azar y no sabes quién.
- **El interés romántico ya no nace con «Choca contigo»**: como el protagonista se define después del mundo, la IA no puede saber con quién chocaría. Las fichas antiguas que lo tienen lo conservan.
- `tarot.py` y `trial.py` llevan su propia comprobación (`python -m …`), que también corre con pytest (`tests/test_cartas.py`).

---

## Arreglo — El tono lo marca el tipo de historia (2026-11-30)

- **Problema**: aunque se pidiera «Cozy / slice of life» o «Cuento de hadas», los mundos salían de supervivencia, suministros y drama social. Lo que añadimos en «Mundos menos cursis» (tono sobrio y adulto; motivos como dinero, poder o supervivencia; «todo lo demás funciona como un mundo real: trabajo, dinero, comida, leyes») se aplicaba a cualquier historia y pesaba más que el tipo elegido.
- **Ahora** el prompt del mundo dice que el tipo de historia marca el tono y la escala, con una regla según el caso (`scale_rule`): en historias amables (cozy, cuento, comedia…), problemas pequeños y cercanos, calidez y humor, sin guerras, plagas ni miseria, y rostros que no son villanos; en las demás, peligro real pero variado (secretos, crímenes, pasiones, lo sobrenatural…), evitando escasez, deudas, suministros, burocracia o plagas. El narrador ya no pide prosa «sobria y adulta», sino el tono del tipo de historia. Se mantiene lo de no ser cursi: ni metáforas hechas realidad, ni profecías, ni elegidos.
- Nuevo tipo de historia en el formulario: **«Cozy / slice of life»**.
- **Lo oscuro manda** (arreglo del mismo día): «Fantasía oscura + Aventura + Cuento de hadas» salía como un festival, porque bastaba «cuento» para aplicar la escala amable. Ahora la amable solo se aplica si no hay nada oscuro (`DARK_WORDS`) ni intensidad «intensa»; si se mezclan, sale un **cuento oscuro**, como los cuentos antiguos (brujas, bosques vivos, pactos con trampa, peligro real). El creador del mundo recibe además qué significa la intensidad, no solo la palabra (`INTENSITY` vive ahora en `world.py`).
- Los nombres de mundo empezaban casi siempre por V (Vesperia, Velasca, Vinea…): se prohíben y se pide que no empiecen por V.
- **Pronombres del interés romántico**: «Da igual / ella / él / elle», junto al campo del interés romántico. Gemma lo diseña con ellos y quedan en su ficha (sección `Pronombres`), que el narrador recibe siempre.
- Probado con `gemma4:12b`: los cozy salen con festivales, escaparates o un jardín comunitario; los oscuros, más variados (una orden que purga linajes, un rito que controla cuerpos), aunque a veces aún mete alguna plaga.

---

## Tu objetivo ahora (2026-11-30)

- **Problema**: a veces te pierdes; solo se veía el objetivo del arranque, y el paso de la aventura, solo con «Ver secretos».
- **El analista mantiene tu objetivo actual** (`objetivo` en `estado.json`): lo que intentas conseguir ahora, según lo que sabes, en menos de 15 palabras («Conseguir la llave que el campanero esconde en la abadía»). Recibe el anterior y lo copia si no ha cambiado. Al empezar es el objetivo del arranque.
- **Se ve siempre encima de la caja de escribir** (🎯), en la misma fila que la Influencia, y en el panel («Tu objetivo ahora»). Sin spoilers. No se envía al narrador.

---

## Fase B3 — Consecuencias, muerte, clímax con reloj y otra aventura (2026-11-30)

> Ver [`PLAN.md`](PLAN.md), apartados 4.2, 5 y 7.

### Consecuencias (`models/consequences.py`)
- **Seis casillas** en `estado.json` (`consecuencias`): 1-2 leves, 3-4 moderadas, 5-6 graves.
- **Cada fallo deja una**, con la gravedad de las cartas: la del mundo menos la tuya (1-3 o si la tuya era más alta, leve; 4-6, moderada; 7 o más, grave). **«Conseguirlo a un precio»** deja una leve (`POST /trial/choice`). Si su casilla está ocupada, sube a la siguiente y pasa a ser tan grave como ella.
- **El tipo sale de la aptitud** de la prueba: Vigor → física; Empatía → social; Ingenio o Saber → mental.
- **El narrador** recibe en la línea de la prueba «le deja una consecuencia moderada y física» y, cada turno, tus consecuencias activas. **El analista** le pone nombre al leer la narración («un tobillo torcido»).
- **Recibir una consecuencia devuelve una carta de Influencia** (sustituye a «al fallar»).
- **Te estorban**: el árbitro conoce tus consecuencias y, si una afecta a lo que intentas, robas una carta menos.
- **Se curan solas**: las leves **a los cinco turnos o al cambiar de paso, lo que llegue antes** (solo al cambiar de paso era imprevisible: un paso dura de 2 a 10 turnos), las moderadas al acabar la aventura; las graves nunca. Se avisa en el chat.
- **Se ven** encima de la caja de escribir como **seis círculos** (amarillo leve, naranja moderada, rojo grave; vacíos si están libres), con el texto y la duración al pasar el ratón, y en el panel (las seis casillas).

### Muerte opcional
- Casilla en el formulario, **«El protagonista puede morir»** (sin marcar por defecto).
- **Marcada**: llenar la sexta casilla, o no tener hueco, es el final: el narrador cuenta un final dramático (muerte, captura o exilio) con epílogo y la partida se cierra (`terminada`).
- **Sin marcar**: sin hueco, la consecuencia sustituye a la más leve y la historia sigue.

### El clímax con reloj
- Con mecánicas, el clímax **solo acaba al llenar un reloj de 4 casillas**: un éxito total marca 2 y «conseguirlo a un precio», 1. El analista ya no lo cierra, y a los 20 turnos se cierra igualmente para que no se atasque. Sin mecánicas, como antes.
- El narrador sabe cómo va (en palabras: «sin avances», «a medias», «a punto») y no lo resuelve por su cuenta; el árbitro sabe que en el clímax casi todo tiene riesgo. El reloj se ve encima de la caja.

### Tras el clímax: otra aventura o terminar
- Al acabar el clímax aparece la elección en el sitio de la caja de escribir (también al volver a abrir la partida).
- **«Terminar aquí»** (`POST /ending`): el narrador cuenta un epílogo y la partida se cierra.
- **«Otra aventura»** (`POST /next`, `world.generate_next`): una carta de Visión decide qué **cambia en el mundo** por lo que pasó, y una tirada nueva trae situación, amenazas, rostros, misión, lugares y cartas de los pasos. Se conservan el mundo, su estilo de nombres, las aptitudes, los Definidores, la Influencia y **los personajes** (con su memoria y sentimientos): los que hacen de rostro cambian de papel, el interés romántico lo sigue siendo y puede aparecer alguno nuevo. Se curan las consecuencias leves y moderadas.
- **Las amenazas y el secreto pueden continuar** (tras probarlo): al principio se pedían siempre nuevos. Ahora cada amenaza continúa si la aventura no la resolvió, evoluciona si la cambió o se sustituye si quedó resuelta; el secreto se mantiene mientras no se descubra. La misión, el arranque y los lugares siempre son nuevos. Probado con `gemma4:12b`: la amenaza vigente sin resolver sigue, la que se frenó evoluciona y el secreto se conserva.
- Probado con `gemma4:12b`: la segunda aventura sigue a la primera («tu puesto de dulces es patrimonio del festival… pero con más vigilancia»), repite un rostro conocido y trae otros nuevos.

### En la página
- **La fila de encima de la caja de escribir reúne lo que hay que tener a la vista**, y ya no se esconde durante las pruebas: el progreso de la aventura («Aventura 1 · paso 3 de 7», solo números para no destripar; en el clímax, su reloj «Clímax ●●○○»), tu objetivo ahora, tus consecuencias y tu Influencia.
- **La caja de escribir es más grande** (unas tres líneas).
- **Iconos propios para los palos**: espada, basto (garrote con nudos), cáliz y moneda, dibujados en SVG de línea y del color del texto (`SUIT_SVG`). Sustituyen a ♠ ♣ ♥ ♦, que eran de la baraja francesa y confundían.
- **La barra lateral de partidas se puede esconder** con ☰ (antes solo en ventanas estrechas). Se recuerda entre arranques, como el tema (`lateral` en las preferencias, `data-side` en la página que se sirve).

### Arreglo
- Los botones de la prueba usaban la clase `.actions`, que ya era la de la cabecera (columna 3): salían en una columna estrecha a la derecha. Ahora son `.choices`.

---

## Retratos de los personajes (2026-11-30)

> Ver [`PLAN.md`](PLAN.md), apartado 10 (fase I2) y 3.5.

### Aspecto y carácter por separado (3.5)
- La ficha de cada personaje tiene una sección **`## Aspecto`** (físico, ropa, un rasgo reconocible); la descripción de arriba es quién es y su carácter. Los rostros nacen con las dos cosas; el analista rellena el aspecto de los personajes nuevos y de los que aún no lo tienen, si la narración lo describe. El narrador recibe el aspecto de quien está en escena.

### El motor de imágenes (`image_setup.py`)
- **Ollama no genera imágenes en Windows** (salió solo para Mac en enero de 2026 y se retiró en verano). Se usa **`sd-server` de stable-diffusion.cpp** (MIT), versión Vulkan, con **Z-Image Turbo** (Apache 2.0): `z_image_turbo-Q4_K.gguf`, el codificador `Qwen3-4B-Instruct-2507-Q4_K_M.gguf` y el VAE `ae.safetensors` (copia libre de Comfy-Org). Unos 6,3 GB.
- **Se descarga desde el formulario** (ver «Retratos sin beta» más abajo) en `<datos>/imagenes/` (`sd/sd-server.exe` y `modelos/`). Si está, la casilla **«Con retratos»** se puede marcar.
- **Gemma y el modelo de imagen no caben a la vez en 12 GB**: para cada tanda, Fábula saca a Gemma de la tarjeta (`OllamaClient.unload`), arranca el motor, pinta y lo para. Un candado (`_gpu_lock`) hace que narrar y pintar no coincidan: si se manda un turno mientras se pinta, espera.
- **Dos tarjetas** (integrada AMD y RTX 4070): Vulkan ve las dos y podía usar la integrada. El motor mira qué tarjetas ve y, si la primera es integrada (`uma: 1`), se reinicia solo con la dedicada (`GGML_VK_VISIBLE_DEVICES`).
- Con la RTX 4070: unos 8 s por retrato (más unos 10-30 s de arranque por tanda).

### El estilo (`models/portraits.py`)
- **Base de Fábula**: retrato de busto, al estilo del tarot antiguo y de los libros ilustrados clásicos de fantasía para adultos (tinta, plumilla, colores planos, papel envejecido), rostro expresivo con carácter, nada infantil. **Matiz leve** según la historia: oscuro (noche y luna), cozy (cálido y rosado), ciencia ficción (frío) o neutro.
- La figura sale del **aspecto**; la expresión, del **carácter**. **Semilla fija** por nombre: la misma cara si se repinta.
- Lo aprendido probando: con «carta de tarot» en el prompt los personajes sostenían cartas; con el nombre, lo escribían; con este modelo (CFG 1) las indicaciones negativas no hacen nada; hay que pedir el encuadre de busto lo primero. Por eso **el marco de carta y el nombre los pone la página**, encima de la ilustración (y tapan la «firma» falsa que a veces pinta).

- **Arreglo tras la primera partida**: salieron cuatro hombres muy parecidos (y con nombres casi iguales: Drax, Gark, Skar, Skod). No era la semilla: el aspecto que escribía Gemma solo hablaba de ropa, y sin edad ni rostro el modelo pinta su «hombre por defecto». Ahora el aspecto pide **edad, género, complexión, pelo y rostro**, además de ropa y un rasgo; el mundo pide **rostros muy distintos entre sí** (edades, géneros, orígenes) y nombres que no se parezcan; y el estilo exige un **fondo ilustrado** (con ciencia ficción salía papel en blanco).
- **Estilo de fantasía ilustrada** (tras probarlo): el de tinta y plumilla salía demasiado realista y los retratos seguían pareciéndose. Ahora es una ilustración de fantasía heroica pintada, al estilo del arte clásico de los juegos de rol y del tarot (línea marcada, colores saturados, halo o símbolo tras la cabeza). Y **cada personaje tiene una composición propia** que Python elige con su semilla: pose, luz y color dominante (`variation`). Ojo: con «carta de tarot» o «libro de rol» en el prompt, todos sostenían libros o cartas; se habla de «arte» del tarot y de los juegos de rol, y de qué llevan en las manos.
- **Y luego, óleo de fantasía clásica**: la ilustración saturada quedaba «de película de animación». Ahora es pintura al óleo como las portadas de novelas de fantasía y el arte de rol de los 80 y 90: pincelada visible, proporciones realistas, caras curtidas. No se nombra lo que no se quiere («nada de…»): con CFG 1, nombrarlo lo acerca.
- **Fondo liso**: con el matiz oscuro («noche», «luna») todos salían con la misma luna detrás. Ahora el fondo es un solo tono de óleo con una aureola tras la cabeza, sin paisaje ni objetos, y los matices son solo de paleta y ambiente.
- **Fantasía dibujada, sin aureola**: la aureola les daba aire de imagen religiosa y el óleo era demasiado realista. Ahora es ilustración de fantasía dibujada a mano (tinta y lápiz visibles, gouache y acuarela, sombreado sencillo) sobre un fondo liso con una mancha de acuarela.
- **Estilo definitivo (por ahora): fantasía en pintura digital con textura de óleo impresionista**, a partir de unos ejemplos de la autora: cara semirrealista y muy cuidada, ropa pintada con pinceladas de espátula, tejidos con detalle, **fondo de un solo color**, medio cuerpo en vertical 2:3.
- **Vestuario según la historia**: armaduras solo para quien lucha en fantasía, pastel en cozy, técnico en ciencia ficción, de época en histórica (`WARDROBE`). **Si el aspecto ya dice cómo viste, manda él** (Python lo detecta y no añade la regla general: al campanero de túnica le ponía armadura).
- **Intensidad**: suave, sin escotes ni transparencias; en «intensa», solo **el interés romántico** puede llevar **un pequeño escote o una postura algo sensual, sin exagerar** (nunca sin ropa ni enseñando de más; aplicado a todos, cada personaje salía provocativo). A los demás se les pide la ropa abrochada.
- Lo aprendido: no citar «portadas de novelas de fantasía romántica» (pintaba a los chicos con el pecho al aire); los ejemplos dentro del prompt se copian tal cual («una camisa abierta»). Con alguna combinación concreta de personaje y semilla, el modelo sigue sin hacer caso (un chico joven con chaqueta sale sin camiseta): de ahí la idea de un botón «Repintar» con otra semilla. Ayuda que el aspecto diga **la ropa completa** (qué lleva en el torso, no solo la capa) y que la regla del tipo de historia **rellene lo que el aspecto no diga**: el modelo rellenaba los huecos con sus clichés (la cazadora con el vientre al aire). Lo sensual (solo el interés romántico, en «intensa») va en la postura y la mirada, con un pequeño escote como mucho.
- **Sin emojis** en la fila de encima de la caja: «Objetivo actual:» y «Consecuencias:» en texto.

- **Botón «Repintar»** en cada retrato del panel: otra semilla (otra cara y otra composición) con lo que diga ahora la ficha; si se edita el aspecto antes, cuenta. Cuántas veces se ha repintado cada uno queda en `estado.json` (`repintados`).

### Cuándo se pintan y dónde se ven
- Al crear el mundo (los rostros), tras un turno con fichas nuevas y al empezar otra aventura. «Otro mundo» borra los del anterior. Se guardan en `partidas/<id>/imagenes/<nombre>.png`.
- En el panel de Fichas, cada personaje con su carta encima de la ficha.

### Pendiente
- Que el campo «Evitar» se aplique también a los retratos.
- Los retratos en el chat o en el modo novela visual (fases I3 e I4).

---

## Tramas por género, ritmo, escenario y retratos sin beta (2026-11-30)

### Tramas por género (`models/plots.py`)
- El género era solo una etiqueta: mundo, pasos, fallos y ganchos eran siempre de aventura con amenazas. Ahora cada **género de trama** (Aventura, Romance —también Dark romance—, Misterio, Terror, Thriller, Cozy) rellena el mismo esqueleto con su vocabulario: qué son las dos tensiones, los papeles de los rostros, la misión, el resumen, los títulos del giro y el clímax, los fallos y los ganchos para cerrar el turno. Las claves del JSON no cambian.
- Los géneros de **ambientación** (Fantasía, Ciencia ficción, Histórica…) no tienen trama. Sin ninguna de trama: Aventura.
- **El orden lo da el jugador al marcarlos** (se ve ①②③): la primera trama es el esqueleto, la segunda pone un hilo en cada escena y la tercera asoma en el giro y el clímax. Un interés romántico sin género Romance añade el romance como hilo.
- La trama se calcula una vez al crear el mundo y se guarda en `historia.md` («Trama: romance»). Las partidas de antes siguen como Aventura.
- Las etiquetas cambian con la trama («Lo que os separa» en vez de «Amenaza vigente»).
- Ojo: un papel no puede terminar en «interés romántico» (así se reconoce al romántico); lo comprueba `plots.py`.

### La carta decide el camino
- Entre lugar y lugar, la carta del paso elige qué pasa: su **palo**, el tipo de suceso (Copas, vínculos; Espadas, dilemas; Bastos, peligro; Oros, recursos); **del derecho**, a favor; **invertida**, en contra; un **arcano mayor**, un giro. Antes era siempre «un peligro por el camino».
- En las pruebas, **el fallo depende de la trama y de la aptitud**: en un romance, fallar con Empatía trae frialdad o celos, no una amenaza.

### Ritmo: tensión o respiro lo echa Python
- Selector **«Ritmo»** (tranquilo, equilibrado, trepidante): Python echa a suertes si el turno es de tensión o de respiro, con topes de racha (`RHYTHM`: 35/50/65 % de tensión; como mucho 1/2/3 tensiones y 3/2/1 respiros seguidos). El prólogo, el giro y el clímax no se sortean; una prueba cuenta como tensión.
- Con mucha atracción (6 o más), el personaje deja de esconderla del todo.

### En escena, bocadillos y cartas con imagen
- Columna **«En escena»** a la izquierda: las cartas de los presentes (retrato o inicial) con el nombre bien claro, como una tirada.
- **Bocadillos** con iconos de línea (corazón, cara, escudo; flecha con el nombre para los propios) cuando un sentimiento **cambia de tramo**. Lo oculto, solo con «Ver secretos». El controlador devuelve `emociones` tras analizar.
- Las cartas del tarot con la imagen de la **Rider-Waite-Smith de 1909** (dominio público), en `static/cartas/` (ver su `LEEME.txt`). Invertidas, giradas.

### Nombres libres
- Un guardia nuevo acabó llamándose como la viuda de una ficha: el modelo recicla los nombres que ve. El mundo trae **12 nombres de repuesto** y el narrador recibe cada turno los que nadie lleva aún, con la regla de que los nombres de las fichas ya tienen dueño.

### Retratos sin beta: el motor se descarga desde Fábula
- La opción «Con retratos» se ve siempre. Si falta el motor, un botón lo descarga (**6,7 GB**, con barra de progreso); si está, un enlace lo borra. `POST /imagenes` descarga (un JSON por línea, como los modelos de Ollama) y `DELETE /imagenes` borra.
- **Versiones fijas** en `image_setup.DOWNLOADS`, con su tamaño exacto: sd.cpp `master-1158-b3319c0` (Vulkan, Windows) y los tres modelos de Hugging Face. Se comprueba el espacio libre antes de empezar y el tamaño al terminar; una descarga cortada **sigue donde se quedó** (`.part` y `Range`).

---

## Nombres de archivo sin repetir la capa (2026-12-04)

Los controladores se llamaban `controllers/chat_controller.py` y `controllers/model_controller.py`: repetían la capa que ya dice la carpeta. Ahora son `controllers/chat.py` y `controllers/ai_model.py`, y sus tests, `test_chat.py` y `test_ai_model.py`. Es la convención de Python (PEP 8): módulos en `snake_case`, y la carpeta dice la capa, el archivo de qué trata.

| Decisión | Por qué |
|----------|---------|
| El sufijo se quita del archivo, pero no de la clase | La clase se usa lejos de su carpeta (`ChatController(...)` en `web.py`), y ahí el sufijo dice su papel en MVC. Es la convención de casi todos los frameworks MVC |
| `ai_model.py` y `AIModelController`, no `model.py` ni `ModelController` | En un proyecto MVC, «model» se confunde con la capa Modelo. Este controlador trata del modelo de IA |

## Próximas fases

Todo lo planeado (la baraja del tarot, la adivinación del mundo, pruebas con cartas, consecuencias, Influencia, Ases en la manga, relojes…), inspirado en los juegos de rol en solitario y con cartas de tarot, está en **[`PLAN.md`](PLAN.md)**, con lo decidido, las propuestas y las preguntas abiertas.

## Trama, ambientación y tono por separado; tramas libres (2026-12-05)

### Qué cambia en el formulario
- «Tipo de historia» mezclaba tres cosas: **trama** (qué mueve la historia), **ambientación** (dónde y cuándo) y **tono** (que se adivinaba buscando palabras como «oscura» o «cozy»). Ahora son tres preguntas:
  - **Trama** (hasta 3, la primera manda): las seis con plantilla y Venganza, Golpe o atraco, Secretos de familia, Intriga política, Supervivencia y Competición, o la que escriba el jugador.
  - **Ambientación** (hasta 2): además de las de fantasía, ambientaciones del mundo real (contemporánea urbana, pueblo, instituto o universidad, guerra…).
  - **Tono**: amable, drama, melancólico u oscuro (`setup["registro"]`, «Tono general» en historia.md), copiado de Forjamundos. Manda sobre lo que digan los géneros; un cuento con tono oscuro es un **cuento oscuro**. El cuadro libre pasa a «Detalles y estilo» (sigue siendo `tono`).
- **Fantasía «ninguna»**: un mundo realista, sin nada sobrenatural.
- «Dark romance» y «Fantasía oscura» desaparecen: son Romance o Fantasía con tono oscuro.

### Tramas libres (`plots.invent`)
- Escribir 25 entradas por cada trama nueva no escala, y dejar que la IA invente la trama sin forma rompería las mecánicas (cartas del camino, fallos, giro, clímax). Término medio: la IA rellena **la misma forma** que las plantillas, con una de ejemplo (Misterio, o Cozy si el tono es amable), y se le pasan la ambientación y el tono.
- Lo que falte o venga mal se rellena con la plantilla base (`build`): la partida nunca se rompe. Un rol que acabe en «interés romántico» se cambia por el de la base.
- Solo se gasta una llamada para la trama principal (unos 20-50 s con gemma4:12b en local); si la trama libre es un hilo, basta su nombre.
- Se guardan en `trama.json` y `load_setup` las devuelve en `setup["tramas_libres"]`. «Otro mundo» las inventa de nuevo.

### Partidas de antes
- Sin `registro`, la escala se sigue deduciendo de las palabras de los géneros. Al volver a crear el mundo, los géneros de ambientación antiguos («Fantasía oscura», «Histórica») no se toman por tramas libres (`plots.AMBIENT_WORDS`).

## Turnos más cortos y retratos con el género y la ropa claros (2026-12-05)

### Narración más breve
- El narrador pedía 80-150 palabras, pero gemma4:12b escribía 140-160. Las cifras de palabras casi no las respeta; las de párrafos y frases, algo más. Ahora: **dos párrafos como máximo, de dos o tres frases** (unas 80 palabras), una sola descripción y como mucho una intervención de cada personaje.
- Además, **un recordatorio de longitud al final de cada turno** (`LENGTH_REMINDER`, justo antes de la acción del jugador): lo último que lee el modelo pesa más que lo del principio. Medido con gemma4:12b: de 136-160 a 80-116 palabras, sin perder el final abierto.
- El prólogo pasa de 200-250 a 120-160 palabras y el epílogo, de 150-250 a 100-160. En el epílogo no va el recordatorio.

### Retratos: género explícito
- Una mujer salía pintada como un hombre cuando el aspecto no lo dejaba claro («treinta años, pelo corto…»). Ahora cada personaje tiene **pronombres** (ella, él o elle), aparte del aspecto: los pide el creador del mundo y el analista (con `enum`, así que el modelo no puede inventar otro valor) y se guardan en la ficha («Pronombres:»). De paso, el narrador concuerda mejor el género.
- El prompt del retrato empieza el personaje con «Es una mujer.» / «Es un hombre.» / «Es una persona no binaria, de aspecto andrógino.» (en inglés para FLUX). La protagonista usa los suyos del formulario.
- Las fichas de antes sin pronombres los reciben la próxima vez que el analista vea al personaje en escena.

### Retratos: sin torsos al aire
- «Lleva la ropa abrochada y el torso cubierto» no bastaba: con CFG 1 no hay negativos y el modelo pintaba a algunos chicos sin camiseta. Ahora se **nombran las prendas** (camisa o túnica cerrada hasta el cuello y, encima, chaqueta, chaleco, capa o abrigo) y se dice que el pecho, los hombros y el vientre quedan tapados.
- `dressed()` limpia del aspecto lo que el motor pintaría al pie de la letra: «sin camisa» o «pecho descubierto» fuera, «camisa abierta» → «camisa cerrada».

## Modelo «Muy potente»: gemma4:26b-a4b (2026-12-05)

- Probado contra gemma4:12b en una RTX 4070 (12 GB) con la misma prueba (cuatro turnos, una trama libre y un mundo):
  igual de rápido al jugar (5-6 s por turno; trama ~21 s; mundo ~32 s), respeta mejor la longitud (68-96 palabras
  frente a 82-144) y da aspectos y mundos más concretos. Es MoE: 26B parámetros, unos 4B activos por palabra.
- La pega: con 12 GB no cabe entero y **volver a cargarlo tarda ~80 s** (el de 12B, 5 s). Pasa tras pintar retratos
  en local (Fábula descarga el modelo de texto para dejar la tarjeta al pintor) o tras una pausa. Por eso se ofrece,
  pero solo se recomienda con 16 GB.
- `KEEP_ALIVE = "30m"`: Ollama lo mantiene cargado 30 minutos sin uso (antes, 5), y al cerrar Fábula se descarga.
- La prueba destapó que el **aspecto** de los rostros no era obligatorio: el 26B lo dejaba vacío (sin aspecto no hay
  retrato) y escribía los pronombres al principio de «quien». Ahora el aspecto es obligatorio, los pronombres van al
  final del esquema y del prompt, y si se cuelan en «quien» se quitan.

## Imágenes propias sin IA y la ventana de modelo que se pone al día (2026-12-05)

- **«Poner yo las imágenes»** (formulario, excluyente con «Con retratos»): `imagenes: "propias"`. No pinta nada; al crear el mundo, la tarjeta enseña las cartas de los rostros con «Poner imagen» (`showWorldFaces`). Ya se podía desde las fichas, pero no se veía.
- En cualquier partida, la carta de un personaje en escena **sin retrato** se puede pulsar para poner su imagen.
- **Ventana de modelo con Ollama caído**: el botón se quedaba desactivado aunque Ollama volviera (p. ej., tras actualizarse solo). Ahora, mientras está abierta, pregunta cada 3 s (`waitForOllama`) y se pone al día sin cambiar la pestaña elegida.

## Descripción del protagonista desde el principio (2026-12-05)

- Campo opcional **«Cómo es tu personaje»** en el formulario, junto al nombre (`quien`, que ya existía de antes de los Definidores): aspecto, carácter o papel en la trama, como cada cual quiera.
- El creador del mundo la recibe con la orden de que el mundo, los rostros, la misión y los Definidores propuestos encajen con ella. Probado con gemma4:26b: «la cartera que lee a escondidas las cartas ajenas» dio un mundo de documentos robados y un secreto de familia, y Definidores como «pesa la culpa de haber leído lo que no debías».
- El narrador la recibe en cada turno (`player_line`), y el retrato de la protagonista la usa si la ficha no tiene aspecto.

## Turnos de tres o cuatro párrafos con drama (2026-12-05)

- Con «dos párrafos, unas 80 palabras», gemma4:26b daba 70-95 palabras y se quedaba corto. Ahora la regla pide **tres o cuatro párrafos como máximo (unas 200 palabras)**, con una sola descripción y el resto para los personajes, y añade una regla de **drama en las reacciones** (se ofenden, se tensan, contraatacan…; réplicas con carga, gestos que delatan, silencios).
- Medido con gemma4:26b en 4 acciones: 245-312 palabras en 4-5 párrafos, 10-13 s por turno. Sin «como máximo» ni la cifra se iba a 6-7 párrafos.

---

## Sistema narrativo, fase 1 — Hilos, tema de la escena y objetivo de cada parte (2026-12-05)

### Qué se hizo
- **Hilos de la historia** (`models/threads.py`, `hilos.md`): lo que queda pendiente (una promesa, una pregunta, una pista, una deuda, un objeto). El analista dice qué hilos abre un turno (como mucho dos) y cuáles cierra, por su número; Python los apunta. El narrador recibe cuatro abiertos, primero los de quien está en escena. Se ven en el panel, pestaña de la historia, y se pueden editar a mano.
- **Tema de la escena**: el analista resume de qué va la escena al acabar el turno («Mira explica por qué huyó del puerto»). El narrador lo recibe con la pauta de seguir con él hasta que se resuelva o el jugador cambie, con una sola cosa nueva por turno. El pulso de tensión y el gancho final salen de ese tema.
- **Objetivo de cada parte**: cada gran momento que mueve el mundo (enlace, revelación, giro) abre una parte nueva. Al llegar, en la misma llamada que ya escribía el momento, la IA escribe el cierre de la parte anterior (va a `aventura.md`) y el objetivo de la nueva, con lo vivido y los hilos abiertos. El de la parte 1 es la misión. Se ve en el panel junto al objetivo final.
- **Rumbo oculto**: en los turnos de tensión de una mini-misión, el narrador ve la guía del siguiente gran momento para sembrar alguna señal, sin revelarlo.
- **Crónica**: apunta también hechos de la trama, no solo cambios de relación. Así el registro de cada paso ya no se queda en «pasó sin nada destacado».

### Por qué
Los personajes saltaban de tema: cada turno el narrador recibía a la vez un pulso de tensión al azar, la orden de cerrar con un gancho, el paso, su carta y los elementos, y un modelo pequeño intentaba cumplirlo todo. Y lo que quedaba abierto en una parte no llegaba a la siguiente.

## Sistema narrativo, fase 2 — Las decisiones pesan (2026-12-05)

- **Qué hace:** cuando el jugador elige algo con coste (perdonar, traicionar, prometer, mentir, elegir bando, sacrificar algo), el analista lo dice en una frase y Python lo guarda en `estado.json` («decisiones») con una carta de Visión y el turno en que volverá, entre 3 y 6 turnos después (`models/decisions.py`).
- **Cómo vuelve:** ese turno el narrador recibe la decisión y la carta: del derecho, vuelve a favor; invertida, se cobra un precio. En el chat sale «Vuelve tu decisión · …». Como mucho una por turno, solo en las mini-misiones o después de la aventura, y no cuando hay una prueba que narrar.
- **Dónde más pesa:** los grandes momentos, el objetivo de cada parte y «Otra aventura» reciben las últimas decisiones. En el panel, pestaña de la historia, «Tus decisiones».
- **Por qué con carta:** Python decide cuándo y hacia dónde vuelve; la IA solo lo cuenta (principio 1 del PLAN). Así una decisión no vuelve siempre para mal ni siempre para bien.

## Sistema narrativo, fase 5 — Ritmo con intención (2026-12-05)

El pulso de cada turno ya no se echa a suertes sin más: primero mira lo que pide la escena.
- **Sin pulso** si el turno ya trae lo suyo: el prólogo, un gran momento, el clímax, una prueba o una decisión que vuelve. Así no se juntan dos cosas nuevas.
- **«Empuje»** en los 3 últimos turnos antes del tope de un paso (10): algo o alguien acerca al protagonista a lo que pide el paso desde el tema de la escena, en lugar de cortarlo de golpe al llegar al tope.
- **«Retomar»**, como mucho cada 5 turnos y nunca justo tras la tensión: vuelve el hilo abierto más antiguo, si lleva 6 turnos o más, o el rostro que más tiempo lleva sin salir.
- Solo si nada de eso decide, tensión o respiro como antes (con topes de racha y según el ritmo elegido).

## Sistema narrativo, fase 3 — El mundo se mueve (2026-12-05)

`models/offscreen.py`. Python lleva las cuentas; la IA lo cuenta.
- **Los rostros mueven ficha fuera de escena:** al empezar cada mini-misión (salvo la primera), el rostro que no está en escena y más tiempo lleva sin moverse da un paso en sus planes, en el sentido de una carta de Visión (del derecho le sale bien; invertida se le tuerce o deja rastro). El narrador lo cuenta en el primer turno de esa mini-misión como rumor, noticia o señal. En el chat: «Mientras tanto · … mueve ficha».
- **Reloj de la amenaza** (PLAN, apartado 7): 6 casillas; avanza al terminar cada mini-misión y con cada prueba fallida. Al narrador le llega en palabras hasta el giro; en el panel del mundo, «Lo que acecha». Todavía no adelanta el giro al llenarse: solo se nota más en cada escena.
- **Pistas del secreto:** el analista dice si un turno deja ver una pista del secreto. Antes de la revelación, mientras haya menos de dos, en los turnos de tensión el narrador siembra una. Los grandes momentos saben cuántas ha visto el protagonista.

## Sistema narrativo, fase 4 — Personajes con arco (2026-12-05)

`models/arcs.py`.
- **Lazos entre personajes:** el analista dice cómo se llevan dos personajes entre sí (no con el protagonista). Se guardan en la ficha de cada uno («## Lazos», editable) y el narrador recibe los de quienes coinciden en escena («Brenn → Mira: le debe dinero»). Era una tarea pendiente del PLAN.
- **Arco de los rostros:** en la primera parte persiguen lo que quieren; en las de en medio se les ve la grieta; en la última llegan a su punto de no retorno, y una carta (al llegar a esa parte) decide si cambian o se rompen. El narrador lo recibe solo para los rostros en escena.
- **Tu pasado y tu deseo, a prueba:** una vez por parte, en el segundo turno de una mini-misión, lo que te pesa (partes impares) o lo que buscas (pares) se te pone delante y te obliga a elegir. No coincide con una decisión que vuelve ni con una prueba.

## Memoria por prioridades y el Diario (2026-12-05)

Idea de Miguel: no todo lo que se recuerda debe pesar igual en cada momento. `models/memory.py`, `diario.md`.
- **Siempre presente:** lo que el jugador fija en el Diario o escribe él. Va en cada turno, arriba con el mundo (cambia poco, así Ollama lo reutiliza).
- **Cuando venga al caso:** los hilos se ordenan por lo que tocan a la escena (quién está, el tema, el lugar, lo que escribe el jugador). Los momentos de la crónica que ya no están en los turnos enteros, y los resúmenes antiguos que ya no se envían, vuelven solo si la escena los toca («Viene al caso de lo que pasó antes»). Parecido por nombres y palabras en común, sin llamar a la IA.
- **Archivo:** lo archivado no se envía; se ve en el Diario y se puede recuperar.
- **El Diario** (la pestaña que antes era «Historia»): siempre presente (con caja para añadir), hilos abiertos, tus decisiones, momentos clave, resumen por tramos, archivo e hilos resueltos. Botones: fijar, corregir, archivar, quitar, recuperar (`POST /conversations/{id}/diario`). Corregir un momento conserva su turno.

## Todo se ata a la misión principal (2026-12-05)

Idea de Miguel: que los problemas y las misiones tengan que ver con la misión principal, no vayan sueltos.
- En cada turno, junto al objetivo de la parte, el narrador recibe el objetivo final con la pauta de que todo lo que pase en la escena (problemas, complicaciones, encargos, quien aparece) lo acerque o lo estorbe, y que lo nuevo se ate a eso.
- El pulso de tensión pide una complicación que estorbe la misión, no un peligro cualquiera.
- Cuando un rostro mueve ficha fuera de escena, eso afecta a la misión del protagonista.
- Al crear los lugares de las mini-misiones, cada objetivo debe ser un paso hacia el objetivo final.

## Arreglo: siempre había un ruido que interrumpía hacia el turno 3 (2026-12-05)

Lo vio Miguel. La causa: la última mini-misión del acto I lleva «lo extraño» de la trama («algo extraño… una desaparición, una señal, alguien que no debería estar ahí»; en terror, «un sonido»). En una aventura corta esa mini-misión es la primera después del prólogo, así que llegaba siempre en los turnos 2-3, y el modelo lo contaba casi siempre como un ruido que corta la escena. Ayudaban la pauta del narrador («a veces abre con… un sonido»), una forma de turno («empieza por un sonido») y los ganchos de cierre fijos («una puerta», «un ruido»).
- Ahora cada partida elige una sola forma de lo extraño y el turno del paso en que llega (el primero o el segundo), con una semilla fija por partida y aventura (`ChatController._odd_event`): no cambia de un turno a otro, pero no es predecible. Y llega una sola vez, saliendo de lo que pasa, no como ruido o llamada a la puerta.
- La tensión y la pauta del narrador piden no repetir el mismo recurso para complicar la escena; los ganchos de cierre son ejemplos que hay que variar.

## Auditoría: menos órdenes y ninguna contradicha (2026-12-05)

Miguel notó repeticiones e incoherencias tras un día de cambios rápidos. La causa de fondo: cuando algo salía mal se añadía «no hagas X» al prompt en vez de quitar X de donde salía, y la orden y la contraorden convivían (las plantillas de terror pedían «un ruido» y el narrador tenía prohibido el ruido). Un modelo pequeño, ante dos órdenes opuestas, elige al azar.

**Cómo se arma ahora un turno del narrador** (todo en `controllers/turn_prompt.py`, `TurnPrompt._narrator_messages`):

1. Arriba, lo que casi no cambia: `NARRATOR_PROMPT`, el mundo y el protagonista, lo fijado en el Diario, el resumen y el registro de la aventura.
2. Los turnos anteriores que quepan enteros.
3. La escena: el paso (con su carta), el rumbo (objetivo final → objetivo de esta parte), el pulso, **un solo suceso nuevo**, el lugar, hilos, fichas y nombres libres.
4. Lo último, la voz: estilo, prosa, ejemplo, intensidad, forma del turno y longitud (`narrator_prompt.voice_block`). Solo aquí.

**El director** (`TurnPrompt._event`): de todo lo que quiere entrar en la escena entra uno por turno, por prioridad (prueba de cartas y lo extraño del acto I → decisión que vuelve → rostro que mueve ficha → lo que te pesa o buscas → pista, amenaza o lo que se avecina, solo en tensión). Lo demás espera, no se pierde. Antes llegaban hasta 9 encargos juntos.

**Una sola orden por turno** (`turn_prompt.one_order`, auditoría del 7 dic tras la tanda 3): el pulso, el suceso del director y la escena atascada también se pisaban (en un mismo turno llegaban «respiro, nada de problemas nuevos», «llega el plazo» y «la escena lleva 7 turnos sin moverse»). Ahora manda uno, por prioridad: desenlace de la misión → plazo o cierre → empuje o retomar → suceso del director (si el jugador rolea, espera) → escena atascada → pulso. Con suceso o atasco no se envía la línea del pulso, y las pautas suaves (bucle, elipsis) solo van si no hay otra orden. En una misión el narrador ve un solo objetivo, el del paso (sin la línea «Rumbo»).

**Lo que ve el narrador** (`Conversation.context_window`, `KEEP_MESSAGES`): con Gemma el narrador acababa la partida sin ver ni su turno anterior («cabian» 0): la estimación de 3 caracteres por token creía llena una ventana medio vacía (4.400 de 8.192 tokens reales). Ahora se mide la proporción en cada turno con lo que cuenta la IA (state `car_token`, entre 3 y 4,5) y los 5 últimos mensajes van siempre enteros, aunque ya estén resumidos.

**Memoria:** el resumen empieza en cuanto un turno deja de caber entero (`state["cabian"]`). Antes esperaba a tener 10 sin resumir, y con un mundo grande algunos turnos no llegaban ni enteros ni resumidos.

**Cartas:** solo la carta del paso tiñe la escena con su significado; la decisión que vuelve, el rostro que mueve ficha y los elementos solo dicen si van a favor o en contra. El jugador sigue viendo todas.

**Reglas para lo que se añada después** (las vigila `tests/test_coherencia.py`):
- Si el narrador hace algo que no quieres, busca de dónde lo saca (plantillas de `plots.py`, formas del turno, cartas) y arréglalo ahí. No añadas un «no hagas X».
- Cada regla, en un solo sitio. La voz, solo en `voice_block`.
- Algo nuevo que pase en la escena entra por `_event`, con su prioridad, no como una línea más.
- Lo fijo de cada turno tiene un límite de tamaño en los tests: si lo superas, mira qué sobra antes de subirlo.

Otros cambios: `index.html` se queda con el esqueleto de la página; los estilos están en `static/fabula.css` y el código en `static/fabula.js` (el servidor les pone la fecha para que la ventana no use una copia vieja). En `estado.json`, `visto` pasa a llamarse `ultimo_turno_visto` y `vistos`, `veces_visto` (las partidas de antes se convierten solas al abrirlas).

## Pausa entre partes: la IA repasa toda la memoria (review.py)
- Al llegar a un suceso o al clímax, `_update_story` ya no planea: deja `state["tejer"] = paso` y devuelve `"tejer": true`.
- La página llama a `POST /conversations/{id}/tejer` (`ChatController.weave`) y muestra «La historia se está tejiendo…».
  Si no lo hace (o falla), `_stream` hace la pausa antes de narrar el siguiente turno.
- Si empieza una parte nueva (suceso), `review.review` lee TODO (`_memory_sections`: resumen, pasos, crónica sin lo
  archivado, Siempre presente, hilos, decisiones, rostros con papel/quiere/lazos/recuerdos, movimientos, amenaza,
  objetivos, secreto) y escribe un repaso (`state["repaso"]`) que va el primero en lo que recibe `prepare_event`.
- Si no cabe en `review.BUDGET` tokens, se condensa por trozos (como mucho `MAX_CHUNKS` llamadas; lo más antiguo
  primero). Si la IA falla, se planea sin repaso, como antes.

## Coherencia: hechos del mundo, brújula de los rostros y juez antes de narrar (2026-12-06)

Ideas sacadas de otros juegos con máster IA (Old Greg's Tavern, Friends & Fables, CriticaLLM). Sus fallos más vistos: objetos que reaparecen, personajes en dos sitios a la vez y el jugador dando por hecho algo que no tiene.

- **Hechos del mundo** (`models/facts.py`, estado «hechos»): el analista dice qué objetos consigues o pierdes, quién se marcha (y adónde) y quién muere. Python lleva la cuenta: quien sale en escena está en el lugar de la escena. El narrador recibe «Llevas: …», dónde está cada uno fuera de escena («ahora: en el puerto») y quién ha muerto (no vuelve: sin ficha en escena, no lo elige «retomar» ni mueve ficha fuera de escena). En el Diario: «Lo que llevas» (añadir, corregir, quitar) y «Dónde están» (quitar, por si el analista se equivoca).
- **Brújula de cada rostro** (sección `## Brújula` de la ficha): lo que aprueba y lo que no soporta, escrita al crear el mundo (y en cada aventura nueva). El narrador la ve en la ficha y el analista juzga con ella cómo cambian los sentimientos: el mismo acto puede agradar a uno y ofender a otro. Se ve en el panel cuando conoces al rostro. Las partidas antiguas no la tienen y siguen como antes.
- **Juez antes de narrar**: mira si lo que intenta el jugador da por hecho algo que contradice los hechos («no lleva ninguna llave»). Con mecánicas va dentro de la llamada del árbitro (sin espera de más). Sin mecánicas es una llamada corta, solo si la acción nombra a alguien que no está en escena o usa algo («saco», «le doy», «mi»…), `facts.worth_checking`. El narrador recibe lo que no cuadra junto a la escena y cuenta lo que pasa de verdad.
- El mundo pide 200 tokens más de respuesta (`WORLD_TOKENS` 3700) por la brújula.
- Sin probar con Gemma real: solo tests (`tests/test_hechos.py`). `test_lo_fijo_de_cada_turno_no_crece_sin_darnos_cuenta` falla a veces también sin estos cambios (sorteo).

## Orden del controlador y llamadas a la IA (2026-12-06)

Miguel pidió ordenar la estructura y gastar menos llamadas por turno.
- `ChatController` (controllers/chat.py) hereda de varias piezas, cada una en su archivo: `TurnPrompt` (turn_prompt.py, lo que recibe el narrador), `Trials` (trials.py, árbitro, juez de hechos, pruebas, consecuencias, Influencia), `Painting` (painting.py, retratos) y `Adventure` (adventure.py, la pausa entre partes, preparar lo que viene, terminar u otra aventura). Solo se ha movido código: todas comparten `self` y el estado. Un método nuevo va en la pieza de su tema.
- Por turno: árbitro (solo con mecánicas y si no es charla: `turn_prompt.just_talk`, que deja pasar al árbitro mentir, convencer, amenazar…), narrador y analista; el resumen, cada pocos turnos. Con charla sin árbitro, lo que no cuadre lo mira el juez de hechos solo si la acción nombra a alguien ausente o usa algo (`facts.worth_checking`).
- El analista no reescribe quién es, aspecto ni qué quiere de quien ya tiene ficha con aspecto y pronombres: no se usaban.
- `models/world.py` crea el mundo (prompt, tirada, rostros, nombres, sugerencias); `models/steps.py` es la aventura paso a paso (pasos, qué cumple cada uno, prólogo, cuánto se describe, `prepare_event`). steps importa de world, nunca al revés (si world necesita algo, se queda en world, como `first_places`).

## Lo que falló en la partida de Celeste (2026-12-07)

Partida real de romance con DeepSeek, 65 turnos. La historia perdía el hilo aunque Miguel intentaba redirigirla.
- **Ventana de la IA de internet**: con DeepSeek se usaban los 8.192 tokens de Ollama, y el prompt, el mundo y el
  resumen la llenaban (`cabian` = 0): el narrador no recibía ningún turno anterior entero. Ahora `ApiClient` lee
  `API_CONTEXT_TOKENS` (32.768), `AIClient.context_tokens` dice el de la IA en uso y `ChatController.history_tokens`
  sale de ahí; con historial grande se intentan dar 16 turnos enteros (`recent_turns`). Ollama sigue igual.
- **Quién tiene qué** (`facts` «manos»): el analista dice qué objetos que importan cambian de manos (`en_manos`).
  Si es el protagonista, pasa a «Llevas»; si es otro, sale de ahí. El narrador recibe «Quién tiene cada cosa», y el
  juez y la pista también.
- **Objetivos que no se mueven**: el analista da el paso por cumplido también si ya no tiene sentido por lo ocurrido.
  «¿Qué falta?», «¿ya está?», «¿podemos volver a casa?» (`turn_prompt.DONE_ASK`): el narrador contesta claro, sin
  condiciones nuevas, y a la segunda en la misma misión se da por hecha (`state["pide_cierre"]`).
- **Pista**: recibe los hechos y no puede dar por hecho lo que no pasó.
- **Otra aventura**: el mundo nuevo sabe qué perseguía la anterior (no la repite) y dónde está el protagonista
  (`world.finished_line`).
- **Romance que se rolea**: un gesto romántico (`ROMANCE_WORDS`) con alguien de la escena lleva una línea según cuánto
  le atraes: con mucha (≥ 6) corresponde y nada corta la escena, sin tirada y sin gastar turno de misión, aunque la
  misión lleve rato parada; con algo (≥ 4) a medias; con poca, reacciona según lo que siente. Nunca con «Sin romance»
  ni con protagonista menor. Tests en `tests/test_partida_celeste.py`.

## Limpieza tras el día de cambios en paralelo (2026-12-07)

Miguel pidió ordenar lo subido hoy desde varios hilos. Sin cambiar el juego:
- **Órdenes que chocaban en lo que recibe el narrador.** Con la escena atascada (`stuck_line`, 6 turnos con el mismo
  tema) llegaban a la vez «Tema de la escena (sigue con él)», «la charla gira en torno a…», «ciérrala con una elipsis»
  y «pasa algo que la cambia… un ruido» (el ruido, prohibido en `NARRATOR_PROMPT`). Ahora, atascada, solo manda el
  suceso. El protagonista: «que los demás le llamen por su nombre» (mundo) contra «tu nombre solo lo usa quien ya lo
  sabe» (Género fijo): queda lo segundo, en un solo sitio. Fuera repeticiones: los nombres libres (ya en su línea) y
  «el mundo reacciona al jugador» (ya en la prioridad de la voz).
- **Tope de lo fijo por turno**: de hasta 9.950 caracteres a 9.490-9.680; `FIXED_CHARS_MAX` baja de 9.900 a 9.750 y el
  test usa semillas fijas (antes fallaba al azar uno de cada diez).
- **Código muerto**: `_past_test`/`arcs.test_line` (el pasado ya no se pone a prueba desde el 6 dic),
  `repeats.drop_copied` (lo hace `clean_stream`), `omens.story_view`, constantes e imports sin uso, huecos que dejó
  mover código a `painting.py` y `trials.py`.
- **Repetido en el código**: `ChatController._apply_fixes` (revisión y «Nota al narrador» aplican y apuntan igual),
  `revise._fixes` y `Adventure._announce`.

### Objetivos al día (2026-12-07, segunda partida con Celeste)
- Los objetivos de los lugares se escriben al crear la aventura y se quedaban viejos («Convencer a la muchacha…» cuando
  ya les había abierto). Una vez por mini-misión (al llegar, o en el siguiente turno en partidas empezadas) una llamada
  corta, `steps.refresh_goal`, lo deja igual si encaja o lo cambia por el paso real desde lo ocurrido. Se guarda en
  `state["objetivos_paso"]` y `TurnPrompt._steps` lo pone en la guía del paso (narrador, analista y barra lo ven).
- `steps.tidy_goal`: mayúscula inicial, sin punto final, «porque» seguido de minúscula salvo nombre propio.
  `steps.goal_ok`: frase que empieza por infinitivo y tiene 4 palabras o más; lo que no lo es no entra.
- En los tests el repaso está apagado (conftest); `@pytest.mark.objetivo_al_dia` lo enciende.

### Revisión y analista a la vez (2026-12-07)
Miguel dijo que sí: con una IA de internet (`client.remote`), `analyze_last`
lanza la revisión rápida en otro hilo mientras el analista actualiza las fichas; el analista lee el turno sin los
arreglos (solo cambian palabras sueltas). Con Ollama sigue igual, una detrás de otra (la tarjeta hace una cosa cada
vez). `ApiClient.last_usage` es por hilo, para que `consumo.json` no mezcle los tokens de las dos llamadas.

## Estructura: misiones que se cumplen y caben en la partida (2026-12-07, tras la tanda 3)
Diagnóstico (partidas cortas de 20 turnos): ninguna pasaba del paso 3 de 7; la 1.ª misión duraba 11-14 turnos y casi
siempre se cerraba por tiempo; el «empuje» lo ignoraba Gemma; el enlace agotaba siempre sus 4 turnos; con objetivos
como «descifrar la cifra» el narrador no sabía la respuesta y la escena daba vueltas. Miguel eligió:
- **La respuesta escrita de cada misión.** La misma llamada de `steps.refresh_goal` (al llegar a cada mini-misión)
  devuelve ahora `{"objetivo", "clave", "pistas"}`: qué se descubre o consigue (la respuesta misma, no «la verdad
  sobre…») y dos pistas. Va en `state["claves_paso"]`. El narrador la recibe en la línea del paso (`steps.clue_line`):
  pistas cuando el jugador busca con sentido, y a media misión, la clave entera. Sin clave, una regla corta solo si
  el objetivo es averiguar o encontrar algo (`SEEK_WORDS`: el tope de `test_coherencia` no daba para más). El analista da la misión por
  cumplida en cuanto se descubre o consigue (`ChatController._step_goal`).
- **Tamaños.** `STEP_TURNS` 3-8 / 2-6 / 1-4 (antes 3-12 / 2-10 / 1-7), `PUSH_TURNS` 2, `EVENT_TURNS` (1, 2),
  `CLIMAX_TURN_LIMIT` 10. Una corta sin ninguna misión cumplida llega al clímax hacia el turno 23.
- **Desenlace al agotarse el tiempo.** El último turno de una misión sin cumplir, el pulso es «desenlace»
  (`TurnPrompt._pulse`): el juego escribe lo que pasa (`steps.outcome_line`, `TurnPrompt._outcome`). Carta del paso
  derecha: quien protagoniza la misión (o quien la propuso) trae lo que faltaba; invertida: el rival se adelanta y se
  sabe a un precio. `state["desenlace"]` hace que tras ese turno se pase de paso (no da punto de ficha).

### Elementos atados a la estructura (2026-12-07, 25573d4; SUSTITUIDO por la forma 3, abajo)
Menos elementos (solo en las cartas de acto), el elemento de personaje como arco de su rostro y todos cerrados antes
del clímax. La forma 3 deshizo el arco por elemento y el cierre obligatorio; queda en la historia de git.

### Forma 3: actos según la duración y elementos como recursos (2026-12-07, Miguel: «Sí, todo junto»)
Miguel: «un mentor o un rival o un love interest no deberían ser una trama en sí, solo elementos que el jugador puede
usar; la prioridad es el objetivo final, no cerrar todo e ir saltando de una cosa a otra». Deshace el arco por
elemento y el «cerrar todos antes del clímax» de la sección anterior.
- **Actos** (`world.ACTS`, `act_sizes`, `SHAPE_VERSION` "3"): corta, un acto (2 misiones, giro, 1); media, dos (2,
  giro, 3); larga, tres (3, enlace, 5 con una revelación, giro, 2). Sin subtrama ni segunda revelación (`new_shape` ya
  no las sortea). Los mundos de forma 1 y 2 siguen con `DURATIONS` y sus pasos de antes (`steps._steps`).
- **Un elemento por acto**, en la carta que lo abre (`omens.ACT_CARDS` corta (0,), media (0, 2), larga (0, 3, 8);
  `elements.element_cards`). Las demás cartas solo tiñen su misión.
- **Recursos, no tramas.** El elemento entra solo en su misión (`narrator_lines`: el de personaje se presenta como
  algo que el protagonista puede usar; el de giro cambia el camino hacia el objetivo sin abrir otra historia). Después
  no es una orden de cada turno: va junto a la ficha de quien está en escena (`elements.use_line`, `USES`) y en el
  panel «Lo que tienes» (`elements.resources`, `sheets()["recursos"]`). El desenlace por tiempo prefiere al rival del
  elemento como quien se adelanta y al mentor o aliado como quien ayuda (`TurnPrompt._outcome`).
- **Combinados.** `cast_roles` combina un elemento de personaje sin hueco libre con el rostro de su primera preferencia
  (dos como mucho: «mentor+aliado»); `cast_keys` da {elemento: rostro}. El interés romántico ya es uno de los rostros,
  así que un mentor o un rival pueden serlo.
- **En el resumen del mundo** (Miguel: «que quede claro»): «Tu meta final» va la primera y a la vista (antes,
  tapada); debajo, cómo va la historia según la duración (`STORY_SHAPES` en fabula.js, solo con `forma` 3, que
  `public_view` ahora envía) y qué son los elementos. En «Tu tirada»: la carta que abre cada acto trae su elemento.

## Limpieza de la tarde del 7 dic: instrucciones más cortas y sin choques

Miguel: «simplifica, ordena, optimiza cambios, y mira cómo el juego leerá mejor las instrucciones». Sin cambiar el
juego. Medido con una partida simulada de 30 turnos (misterio + fantasía, romance, larga), sin IA, a ~4,2 car/token
(Gemma) y 8.192 tokens de contexto. Máximo de cada llamada, antes → después:

| Llamada | Caracteres | ~Tokens | Respuesta máx. |
|---|---|---|---|
| Idea central (premise.py) | 1.895 → 1.839 | ~440 | 400 |
| Mundo (world.PROMPT) | 12.758 → 12.397 | ~2.950 | 3.700 |
| Ambientación que no se ve (respect_mix) | 1.519 → 1.463 | ~350 | 1.000 |
| Esqueleto (spine.py) | 3.890 → 3.741 | ~890 | 700 |
| Narrador, turno entero (noir) | 16.024 → 15.663 | ~3.730 | — |
| Narrador, lo fijo (noir) | 10.039 → 9.684 | ~2.300 | — |
| Analista | 7.669 → 7.613 | ~1.810 | 1.050 |
| Revisión rápida (revise.py) | 1.536 → 1.480 | ~350 | 300 |
| Objetivo al día (refresh_goal) | 4.187 → 4.131 | ~980 | 400 |
| Misiones (MISSIONS_PROMPT) | 6.940 → 6.824 | ~1.630 | 1.500 |

Todas caben en 8.192 tokens con su respuesta; la que más aprieta es el mundo (~6.650 con la respuesta). Lo fijo del
narrador con un mundo real (más largo que el de los tests) va de 9.200 (clásico) a 9.700 (bardo).
- **Prompt del narrador en frases cortas**, una idea por línea (sujeto + verbo + nombre); las mismas reglas.
- **Idioma** (`LANGUAGE`, en todas las llamadas): 260 → 190 caracteres.
- **Edad y raza** (`world.age_rule`, `RACE_RULE`), **fantasía contenida** (`FANTASY`; la línea del narrador ya no
  dice «Fantasía: Fantasía contenida») y **clave de la misión** (`steps.clue_line`), más cortas.
- **Choques quitados**: las bolsas de ideas pedían «se inventa refranes» y hablar con «refranes» (el narrador los
  prohíbe) y «una profecía…» en las ideas de fantasía (el mundo prohíbe profecías salvo con su elemento). Test nuevo
  `test_las_bolsas_no_piden_refranes_ni_profecias`.
- **Intensa**: «Intensa no es repetir…» solo va al narrador (`world.INTENSE_TURN`); al creador del mundo no le dice
  nada (`intensities(setup, turn=False)`).
- **Analista**: los hilos abiertos van justo antes de `hilos_nuevos` (antes, en medio de `caracter` y `decision`).
- **Código**: fuera `ideas.SUBPLOT_SEEDS` y `world.mixed_settings` (sin uso); `world.romance_allowed` junta «ni sin
  romance ni menor» (antes copiado en suitors.py y en `intensities`).
- `FIXED_CHARS_MAX` baja de 9.750 a 9.500 (el test da 9.126 con sus semillas; antes 9.409).


## Lo que se añadió del 5 al 7 de diciembre (resumen para ponerse al día)

Muchos cambios de estos días se hicieron en paralelo y solo quedaron en los mensajes de los commits. Aquí va un mapa
corto de dónde vive cada cosa; el porqué de cada una está en el docstring de su módulo y en su commit.

### Crear la partida
- **Pasos del creador:** Tu historia → Tu personaje → Tu mundo (`static/index.html`, `fabula.js`). «Antes de empezar» ya va dentro de «Tu mundo» (`showTuMundo`).
  La tirada es obligatoria para seguir. Desde el 9 dic el personaje va ANTES que el mundo (el mundo le daba un oficio
  y luego el jugador escribía otro): al salir del formulario, `POST /base` (`ChatController.prepare_base`) decide la
  trama, los papeles, el arranque y, con `premise.base`, la idea central, el nombre del mundo y su estilo de nombres
  (`base.json`), sin nada del protagonista. Se ve arriba de «Tu personaje» («Otra idea» la repite) y los nombres
  sugeridos ya suenan a ella. Después, `POST /world` crea el mundo con tu personaje (edad, quién eres, tu pasado,
  pronombres) y esa base; el mundo ya no propone frases ni aptitudes. Cambiar la edad, cómo es o tus frases con el
  mundo hecho lo borra (`_save_player_setup`); el nombre, la carta, el aspecto y los puntos, no.
- **Narrador y prosa:** cinco voces (`narrator_prompt.NARRATOR_STYLES`: clásico, noir, bardo, acogedor, romántico;
  el cronista se quitó el 9 dic por parecerse al clásico, y sus partidas siguen con el clásico) y su prosa fija (`STYLE_PROSE` → `PROSE_LEVELS`: noir directa, bardo elaborada, romántico contenida, el resto equilibrada; desde el 9 dic no se elige aparte). Cada voz = vocabulario, tono y tiempo verbal (el bardo, en
  pasado; el resto, en presente). Se pueden cambiar en mitad de la partida (pestaña «Ajustes», `PUT /ajustes`).
- **Intensidad** (`world.intensities`, `can_die`): suave sin violencia ni sexo explícitos y sin muerte del PJ; media,
  violencia sin recrearse y fundido en negro; intensa, explícita (solo adultos, nunca con «Sin romance» ni menores).
- **Idea central** (`premise.py`): antes de «Tu personaje», una llamada corta convierte lo elegido en una idea
  coherente (con el nombre del mundo y su estilo de nombres, `premise.base`).
- **Tramas y sus tipos** (`plot_types.py`, `plot_types_more.py`, `romance.py`): cada trama tiene varios tipos con su
  meta; como mucho 2 tramas (la segunda tiñe). Arranque sorteado (`starts.py`). Supervivencia con provisiones
  (`supplies.py`).
- **Tu tirada** (`omens.SPREADS`): corta 3 cartas, media la cruz (5), larga la cruz celta (10); también en la
  historia libre (`libre.py`), donde los elementos van entrando sin misiones. Cada carta es una mini-misión; las de acto traen un **elemento** (`elements.py`), que es un recurso
  que puedes usar, no una trama. Se pueden marcar elementos o escribir uno propio (`elements.OWN`).
- **Esqueleto de la aventura** (`spine.py`): hitos, la respuesta del secreto, cómo lograr el final, objetos y lazos,
  escritos una vez al empezar.
- **Tu personaje:** carta de personalidad obligatoria (`persona.py`), «Quién eres / Tu pasado» con
  ideas por tono (`ideas.DEFINER_TONES`), edad en franjas (`world.AGE_BANDS`; de 14 a 17, sin romance).
- **Romance:** el interés romántico es siempre uno de los tres rostros, de tu franja de edad y del género pedido
  (`world.respect_romance_gender`, `respect_romance_age`); «Otros intereses románticos» (`suitors.py`).
- **Configuraciones guardadas** (`presets.py`): «Configuraciones» en la cabecera; guardar, cargar, exportar a
  Descargas e importar.

### Jugar
- **Una sola orden por turno** (`turn_prompt.one_order`), misiones con respuesta escrita y pistas
  (`steps.refresh_goal`), plazo por misión y desenlace si se agota el tiempo.
- **Cartas:** triunfo más alto que el del mundo = éxito total; gravedad según dificultad e intensidad
  (`consequences.SEVERITY`); Influencia que se gana (éxito total o misión cumplida, máx. 3); **percepción** directa
  (`trial.PERCEPTION`); **reto** por misión (`CHALLENGE_AFTER`); **punto de aptitud** por misión cumplida
  (`world.APTITUDE_TOP`); **objetos especiales** (`relics.py`).
- **Botones del turno:** Enviar, **Tirar** (fuerza una tirada) y **Corregir** (antes «Nota al narrador»: arregla el
  último turno y lo fija en el Diario). «Pedir pista» tras 4 turnos atascado. Se quitaron «Fundido» y «Valorar».
- **Revisión de cada turno** (`revise.py`): tras narrar, una llamada corta arregla diálogos que no se entienden. Con IA
  de internet va a la vez que el analista.
- **Voz propia de cada personaje:** «## Habla» en la ficha (rostros: `world.voice_rule`; secundarios: figura del
  tarot, `cast.voice`). Sin frase de ejemplo desde el 7 dic (salían refranes).
- **Repeticiones** (`repeats.py`): avisa de arranques, palabras y muletillas repetidas y filtra la salida.

### Ver la partida sin spoilers
- **Información** (antes «Fichas»): pestañas Personajes, Lugares, «Tú y el mundo», Diario y Ajustes. Las fichas se
  llenan según conoces a cada uno; lo oculto, con «Ver secretos». El Diario tiene «Tu historia» y «La memoria del
  narrador».
- **En escena:** dónde estáis, quién está y el plazo. **Nombres resaltados** en el relato (`markNames` en `fabula.js`):
  rosa la primera vez, luego subrayado; clic abre la ficha.

### Herramientas de prueba
- `python -m fabula.playtest` (una partida con jugador simulado) y `python -m fabula.bench` (12 partidas juzgadas).
  `usage.py` mide segundos y tokens por llamada (`consumo.json`). Los pulgares por turno van a `valoraciones.jsonl`
  (`feedback.py`); la valoración final ya no sale en la página, solo por la API.

### IA en internet
- Con una API, la ventana es de 32.768 tokens (`api_client.API_CONTEXT_TOKENS`). Anthropic (Claude) se añadió y se
  quitó el mismo 7 dic (1234c57): Fábula no necesita la librería `anthropic`.


## Lo que se añadió el 8 y el 9 de diciembre (resumen para ponerse al día)

Como en el resumen anterior, el detalle está en los mensajes de los commits y en el docstring de cada módulo. Aquí va
qué cambió y dónde vive. Lo que sustituye a algo del resumen del 5 al 7 de diciembre lo dice.

### Crear la partida
- **Tu tirada, nueva estructura** (`omens.py`, `world.cards_block`): cada hueco se llama por la pieza de historia que
  crea y **cada carta se convierte en un elemento** de esta historia (persona, lugar, objeto, suceso o dilema), que la
  IA inventa al crear el mundo (`mundo["elementos"]`). La orientación matiza el hueco (`omens.SLOT_SIDES`), no le da la
  vuelta. La carta N debuta en la misión N; el esqueleto (`spine.py`) escribe una línea de plan por misión. Sustituye a
  «cada carta es una mini-misión y las de acto traen un elemento». La lista fija (`elements.py`) queda para lo que
  marca el jugador.
- **Tiradas anidadas** (`omens.NESTED`): la corta (El detonante, El antagonista, El desenlace) y la media (más El
  secreto y La promesa) son trozos de la larga (cruz celta, 10 huecos). Los huecos de antes siguen en `SLOT_SIDES` para
  las partidas empezadas.
- **Arranques por trama** (`starts.py`): favoritos y «no van» por trama (principal ×3, segunda ×1,5) y ambientación
  (×2); los elementos marcados y la primera carta (el detonante, por palo, arcano y orientación) empujan ×1,5.
  «Despiertas sin saber dónde» es un tipo aparte que solo sale donde encaja. Sin repetir los últimos.
- **Prólogo con punto de partida**: el mundo escribe `arranque.partida` (de dónde partes, qué hacías, por qué estás
  ahí); el prólogo juega la carta 1 de tu tirada y el clímax responde al tipo de arranque (`starts.TYPES` «cierre»).
  La siguiente aventura no sortea forastero ni despertar.
- **El mundo sigue la idea central** (`premise.check`): si no la sigue, reescribe situación, amenazas, arranque,
  misión, meta y resumen, y escribe el gancho «De qué va tu historia».
- **Nombres**: los de la gente salen del lugar, la época y la cultura de la ambientación, sin decir orígenes. Los de
  lugar llevan una forma sorteada (`ideas.SETTING_PLACE_FORMS`), prohíben palabras gastadas (`ideas.PLACE_WORN`,
  `world.worn_words`) y se renombran si comparten palabra (`rename_repeated`).
- **Texto propio en «¿Otra?»** (`premise.py`, `story.py`): con el máximo de tramas o ambientaciones marcado, lo escrito
  va como matiz (`trama_matiz`, `ambientacion_matiz`), con aviso y botones para que ocupe el sitio de una opción.
- **Criaturas** (`creatures.py`): tercer grupo de «sí o sí» (vampiros, hombres lobo, zombis, fantasmas, brujas, hadas,
  demonios, cambiaformas); el mundo escribe sus reglas y bandos. «¿No eres humano?» en «Tu personaje», plegado.
- **Edad**: se cambia sin rehacer el mundo (`ChatController._set_age`, `world.shift_face_ages`: los rostros se mueven
  tantas franjas como tú y tu retrato se repinta). Pasar a menor quita la muerte y el romance adulto. **Romance
  inocente de 14 a 17 años**, solo con alguien de su edad, nada sexual, sin adultos ni otros pretendientes; al cruzar
  los 18, tu interés romántico pasa contigo a la franja nueva.
- **Quién eres / Tu pasado / Qué quieres** vacíos por defecto, con la propuesta en gris (un clic la usa).
- **Narradores**: el acogedor tiene voz propia (aventura amable, charlas y maravillas pequeñas) y los ejemplos de todas
  las voces se rehicieron con la misma escena.
- **Configuración de una partida empezada**: guardarla en «Configuraciones» o exportarla para recrearla
  (`GET /conversations/{id}/configuracion`, sin el mundo ni sus secretos).

### Cada trama con su carácter (sin subsistemas de una sola trama)
Miguel (9 dic): «no quiero que haya subsistemas condicionales; quiero que la estructura funcione en cualquier escena
generada». Todas las plantillas (`plots.py`, `plots_more.py`) tienen las mismas claves, cada una con sus datos:
- **dilema**: la decisión dura de cada misión (antes solo en Supervivencia, como `steps.HARD_CHOICE`, que ya no existe).
- **plazos**: cuatro por trama; la lista general queda de reserva.
- **escena**: qué charla hace avanzar la trama (sustituye a `TALK_PLOTS` y `CORE_LINES`).
- **mueve**: en venganza, golpe, intriga y competición, el rostro de la trama se mueve fuera de escena una vez sí y
  otra no (`offscreen.py`).
- **amenaza**: rápida o lenta (sustituye a `amenaza_rapida`; `offscreen.pace`).
- **eco**: cómo vuelven las decisiones (`decisions.py`).
- **«Lo que sabes»** en la ficha en todas las tramas (antes solo en misterio).
- **Fuera Provisiones**: se quitó `supplies.py` (contador, aviso, línea al narrador, «Hambre y sed» y campo de la
  ficha). Sustituye a «Supervivencia con provisiones» del resumen anterior.

### Jugar
- **Objetos clave** (`relics.py`, como mucho 3): lo único que llevas que pesa en el juego (único e importante, también
  los de la tirada); llevan aviso, salen en En escena y en la ficha, el narrador los recibe y, con mecánicas, dan una
  carta más si encajan con una aptitud. Lo demás solo se apunta en «Lo que llevas» (Diario), sin aviso. Sustituye a
  «objetos especiales». Solo cuenta lo que consigues de verdad en el turno, no lo que te enseñan o te piden arreglar.
- **Las cartas se juegan**: un aviso por escena («Entra en juego tu carta N»), tu tirada en «Tú y el mundo» (jugadas
  boca arriba, la actual destacada, las que faltan boca abajo) y «Tu carta, X, se ha cumplido» al cerrar la escena. El
  elemento se destapa cuando el relato lo saca; si no sale en su misión, entra en la siguiente con prioridad.
- **Fin de escena**: «¡Misión cumplida!» o «Termina esta parte» con «Continuar la historia ›»; el narrador abre la
  escena siguiente con un «Hasta ahora…». No sale al salir del prólogo.
- **Objetivos que se comprueban** con un sí o un no (`RESULT_RULE`, `world.process_goal`); el analista mira solo la
  condición (`steps.condition`).
- **Pensamientos** (`thoughts.py`): piensa quien importa (a quien hablas, quien más sale), con su voz, no siempre sobre
  ti; en turnos de charla puede no pensar nadie. Borde rosa si le agradas, morado si no.
- **Botones**: «Arriesgar» vuelve en lugar de «Tirar». «Información» pasa a llamarse **Fichas**. Barra de arriba: la
  partida a la izquierda (partidas, Configuraciones, Compartir, Reiniciar) y lo que consultas a la derecha
  (Visualización, En escena, Fichas).
- **Visualización** (sustituye a A−, A+ y el sol): letra del relato (libro, clásica, sencilla por defecto o
  OpenDyslexic), tamaño, interlineado, tema y nombres resaltados.
- **Estética**: avisos de cartas en morado (sin dorado), cielo del tema oscuro con pocas estrellas intencionadas.

### Retratos
- Según el **carácter** (expresión, gesto y postura) y aspectos variados (`world.looks_rule`); del sorteo, solo el
  ángulo. Una mujer sin pelo descrito ya no sale de chico.
- **Técnicas** (`portraits.py`): cada una con material, línea, sombreado, color y cara. Óleo sin terciopelos ni joyas;
  nuevo **tinta y grabado** (blanco y negro, `MONOCHROME`); fuera «dibujos animados» del formulario (sigue para
  partidas viejas).
- **Se pintan en las pausas** (al cerrar escena, al acabar una parte o cuando esperan 2), con un aviso fijo mientras
  tanto. Al acabar, Gemma vuelve a la tarjeta en segundo plano; con Infomaniak no se la saca.

### Velocidad
- Gemma se **precarga** al abrir Fábula (`__main__.preload`) con el mismo `num_ctx` que la partida.
- **Gemma piensa antes de narrar** (sube la nota de la tanda de 8,1 a 8,9; `FABULA_SIN=piensa` lo apaga), con una
  guía corta para pensar (`turn_prompt.THINK_GUIDE`) y un tope (`NARRATOR_MAX_TOKENS = 3000`, 300 s sin recibir nada).
- **Revisión y analista a la vez también con Ollama** (`OLLAMA_NUM_PARALLEL=2`); `usage.record` con cerrojo.
- **Árbitro adelantado**: `POST /prejudge` al dejar de escribir 1,5 s.
- El resumen de los turnos viejos va en segundo plano; la jugada queda «En cola…» mientras el analista trabaja.
- `consumo.json` apunta carga, lectura, escritura y tokens de pensamiento.

### Auditoría (9 dic)
- **Guardado seguro** (`files.write_text`): temporal y cambio de una vez; un cierre a mitad ya no rompe `estado.json`.
- Un elemento o momento que no sale tras `MUST_TELL_TRIES` se deja (no bloquea a los siguientes).
- `elements.is_face` compara nombres propios y solo personas; las 16 figuras tienen voz propia (`cast.VOICES`); una
  sola longitud por turno; «a el» y «de el» se contraen (`steps.contract`); el analista puede apuntar dos cosas más por
  turno («tambien»).
- **Tests**: `tests/test_comprobaciones.py` corre las comprobaciones de los 16 módulos con `__main__`;
  `tests/fakes.py` reúne los clientes falsos; `test_cartas_pagina.py` compara `cardOutcome` (JS) con `trial.resolve`;
  `test_web_partida.py` prueba un turno por la web. `.github/workflows/tests.yml` pasa los tests en cada subida y PR.


## Lo que cambió la noche del 9 de diciembre (resumen para ponerse al día)

Lo que sustituye a algo de los resúmenes anteriores lo dice. Las partidas no se guardan entre versiones, así que ya no
hay código para partidas o configuraciones de antes (d7c4591).

### Crear la partida
- **Tu personaje antes que el mundo** (77748da, de833b4, 9765b47): Tu historia → Tu personaje → Tu mundo → Antes de
  empezar. `POST /base` (`ChatController.prepare_base`, `premise.base`, `base.json`) da la idea central, el nombre del
  mundo, su estilo de nombres y «para ti», sin el protagonista; sale arriba de «Tu personaje» y «Otra idea» la repite.
  `POST /world` crea el mundo con tu personaje (edad, cómo es, quién eres, tu pasado, pronombres): el mundo ya no te
  inventa oficio ni pasado y no propone frases ni aptitudes (tus puntos van en `historia.md`, «Aptitudes»). Los
  repasos del mundo (`premise.check`, lo pedido, interés romántico) y el dado de tus frases ven a tu personaje.
  Sustituye a «Tu mundo → Tu personaje» y a «Edad: se cambia sin rehacer el mundo»: fuera `_set_age`,
  `shift_face_ages`, `retouch_age`; cambiar edad, cómo es o tus frases con el mundo hecho pide otro (se confirma).
  Tu retrato, pintado en «Tu personaje», sobrevive a crear el mundo.
- **Quién eres y Tu pasado con mecánica** (c5c2247): «Qué quieres» se funde en «Tu pasado». Quién eres: el árbitro
  dice en su misma llamada si la acción se apoya en ello (campo `oficio`) y da una carta más. Tu pasado: suceso del
  director desde el turno 4, como mucho cada 10; si lo afrontas en los 2 turnos siguientes (campo `pasado` del
  analista), una carta de Influencia. Sustituye a «Quién eres / Tu pasado / Qué quieres» y a «contexto, no trama».
- **Descripción del PJ llana** (1119fce): «Proponer descripción» solo lee ambientación, matiz, idea del mundo, edad,
  pronombres y lo escrito; ficha de 30 palabras como mucho. En «Tu personaje» y el resumen ya no salen cartas en tus
  frases.
- **La prosa va con el narrador** (0a20c43): fuera la opción «Prosa» del formulario, Ajustes y pruebas.
- **Criaturas sin control propio** (4739ffa, ddddfce): fuera la casilla «Criaturas sobrenaturales», «Todas» y
  «¿Cuáles?», y «¿No eres humano?». La fantasía nombra las criaturas en todos sus niveles y las que escribas en tu
  idea, en «¿Qué más quieres ver?» o en tu elemento salen sí o sí (`creatures.wanted`). Qué es tu personaje se escribe
  en «Cómo es». Sustituye a «Criaturas: tercer grupo de sí o sí».
- **Elementos: solo los de la tirada** (669ba9d, e03eb17): fuera las casillas de personajes y giros y los modos
  «sorpresa» y «elegir» (`elements.deal`); queda «Un elemento tuyo».

### Jugar
- **Clímax que se juega** (d28b64d, e0a1499, be3b92c): objetivo fijo (la meta final), el rival entra al tercer turno
  y el último lo decide (pulsos «enfrenta», «climax», «decide»); «decide» trae un resultado ya escrito según el reloj o
  los objetivos logrados, y es lo último que lee el narrador. «Conseguido» solo si el analista lo ve hecho.
- **Lengua**: diálogos con raya, «a el», comas dobles y erratas fijas; la revisión devuelve aparte la ortografía.
- **Pensamientos enteros** (66ba724): el analista ya no los corta a 25 palabras con «…»; tope de 45 y corte en frase
  entera.
- **Pasos**: solo la forma 3 (actos); sin duración, la media.
- **Los tres Definidores de Paloma** (9 dic, noche): `world.DEFINERS` = eres «Lo que eres», pesa «Lo que te pesa», busca «Lo que buscas». «Lo que buscas»: `TurnPrompt._seek_line`, una tentación por parte (state `tentado`, `_seek_part`), desde el turno `SEEK_FIRST`. Fuera «Cómo es tu personaje» (`pcWho`). Sustituye a «Quién eres y Tu pasado con mecánica».
- **«Tu mundo» y «Antes de empezar», juntos** (9 dic, noche): una sola pantalla, `showTuMundo` (fuera `worldView`, `showRecap` y la fase «resumen»). Arriba «Cómo se juega» (1-4 en cuadrícula, con «Cambiar» al apartado del formulario; el narrador, fijo: en partida se cambia en Fichas › Ajustes); debajo «Tu historia»: 5 el mundo («De qué va», meta final, «Así empieza»), 6 la tirada y los actos, 7 tu personaje (carta de personalidad; el retrato solo si ya está pintado), 8 quién más hay (sin retratos ni spoilers; `world_card` da `aparenta`). Barra fija abajo con Cambiar personaje · Regenerar mundo | Empezar historia. Los retratos se empiezan a pintar al crearse el mundo.
- **Sin costumbrismo** (10 dic, partida de Aline): `narrator_prompt.PLAIN_FOLK` en la voz de cada turno (ni frases hechas, ni exclamaciones castizas, ni estampas de pueblo), salvo el narrador acogedor (`NO_FOLK_STYLES`).
- **Consecuencias siempre con nombre** (10 dic, partida de Aline): `consequences.KIND_HINTS` (qué puede ser cada tipo) para el narrador y el analista, `name_for` con nombre de reserva (`FALLBACK`), y aviso «Consecuencia: … (tipo, gravedad)» en el chat tras la narración.
- **Misiones que cuestan** (10 dic, partida de Aline: tres misiones de un turno, tres puntos): `steps.travel_goal`/`TRAVEL_VERBS` (el objetivo al día no puede ser solo ir, salir o llegar: se queda el planeado), punto de ficha solo con una prueba o `EARNED_TURNS` turnos (la Influencia, siempre), y `OPENING_ASK` sin salto de tiempo.

## Lo que cambió el 10 de diciembre (resumen para ponerse al día)

Lo que sustituye a algo de los resúmenes anteriores lo dice.

### Crear la partida
- **Configuraciones, una sola** (94695fb, 1ffa695): tu historia, tu personaje y, si quieres, la tirada, en cualquier
  paso del creador y jugando. Cargar rellena el formulario desde el principio y tu personaje espera a su ficha;
  jugando, Guardar guarda la de la partida (con su tirada) y Cargar empieza otra. Panel compacto: cargar en la línea
  del título; guardar, exportar e importar debajo. Sustituye a las dos configuraciones (formulario y «Tu personaje»).
- **Nombres según el sitio** (b0328a0, a8d5724): cada mundo inventado sortea cómo suenan sus nombres (aire
  mediterráneo, celta, nórdico…) y cada ambientación real (histórica, urbana, rural, instituto, guerra; ciencia
  ficción, cuento, postapocalíptica, cyberpunk con su sonido) de dónde y de cuándo es su gente, salvo que la idea fije
  otro sitio. Ningún nombre es una palabra del castellano (fantasía + pueblo ya no da Fresneda o Junquera).
- **Retratos «libro infantil» sin aire de 3D** (6a7c985): técnica de libro ilustrado a mano, fondo en aguadas, sin
  brillos ni ojos grandes; lo que no se quiere va al final del prompt.
- **Historia libre nueva** (b570a5d, `models/libre.py`, antes `rumors.py`): ya no es una duración sino una casilla
  («Historia libre», `#freeMode`, setup `libre`); la duración elige la tirada como siempre. El mundo sale de la misma
  tirada con sus elementos (`libre.CARDS_RULE`/`ELEMENTS_RULE`, sin «misión N»). Sustituye al modo libre del 7 dic
  (rumores, encargos, `cartas_rumor`).

### Jugar
- **Misiones sin límite de tiempo** (8ac8669, partida de Dario): una misión se cierra al lograrla o al dejarla atrás.
  State `atascado` (turnos sin avance según el analista, la charla también cuenta): a `STUCK_HELP` (3) pulso
  «empuje»; a `STUCK_ASK` (6) la página pregunta si sigues o lo dejas (`ChatController.stuck_choice`, state
  `dejar_paso`, que trae el pulso «desenlace»). Lo dejado atrás va a `misiones_pendientes` (hasta `PENDING_MAX` = 3),
  se recuerda al narrador (`_pending_line`) y, si el analista lo ve conseguido (`pending_done`), «Conseguido, aunque
  se había quedado pendiente» y una carta de Influencia. El aviso al cambiar de paso es «Conseguido» o «Queda
  pendiente». `MAX_STEP_TURNS` queda solo para sucesos y clímax sin reloj. Sustituye al cierre de misión por tope de
  turnos.
- **Fichas** (6e13a16): «Tú y el mundo» primero y tu tirada a lo ancho; el lateral de partidas en dos líneas (nombre
  y tipo de historia).
- **Historia libre** (b570a5d): pasos [prólogo, «Historia libre»] con `libre.guide` (el conflicto del mundo). Los
  elementos se reparten como si cada uno tuviera su misión y `libre.schedule` los pone todos en el paso libre con su
  «turno» de juego (uno cada `ELEMENT_EVERY` = 4); entran por la cola de siempre (`TurnPrompt._due`,
  `_tell_queue`, `_force_tell`, línea `elements._free_line`), y el de un rostro se recuerda solo hasta el siguiente.
  Capítulo cada `CHAPTER_TURNS` (8, hasta 4 más si lo que persigues no cambia): repaso, persigue, «Lo que es
  cierto», lo que acecha avanza con `offscreen.pace` y al tope pone `estalla` (suceso `libre.BURST_LINE`, y la
  amenaza vuelve a 0), un rostro mueve ficha. Dilema de la trama una vez por capítulo (`_dilemma_turn`,
  `dilemma_key`). «Cerrar la historia» (a los 10 turnos en «Más…») con el clímax de la trama y la última carta
  (`TurnPrompt._ending`). «¿Qué podría hacer?»: seguir algo abierto, una travesura o tu pasado.

