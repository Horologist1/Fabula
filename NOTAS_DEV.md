# Notas de desarrollo — Fábula

> Qué se construyó, por qué, y qué conceptos aparecen. Escrito para alguien que aprende mientras construye.

---

## Fase 1 — Mínimo jugable (2026-11-28)

### Qué se hizo

Se copió Grasp y se quitó todo lo que tenía que ver con leer código. En el fondo, Fábula es Grasp con otra personalidad.

| De Grasp | En Fábula | Por qué |
|---|---|---|
| `llm_client.py`, `conversation.py`, `conversation_store.py`, `settings.py`, `model_controller.py`, `ollama_setup.py`, `__main__.py` | **Igual** (solo cambia el nombre del paquete) | Hablar con Ollama, guardar mensajes y elegir modelo no depende de si se enseña o se narra |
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

## Próximas fases

3. **Estadísticas y stages:** afinidad, confianza, atracción, obsesión + 1-2 diseñadas por la IA para cada historia; el ánimo del analista (+/-/=) las mueve; yandere secreto.
4. **Escenas y crónica:** fase de cada escena (planteamiento → complicación → clímax), cierre con salto de tiempo.
5. **Arco de 3 actos:** generado al empezar, con beats fijos y de banco.
6. **Lazos, tensión y giros** entre personajes.
7. **Panel de personajes** en la página.
