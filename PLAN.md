# Plan de Fábula: mecánicas de juego

> Lo que estamos planeando y aún no está hecho. Lo ya construido está en [`NOTAS_DEV.md`](NOTAS_DEV.md).
> Última revisión: 9 de diciembre de 2026. Lo que ha quedado viejo no se borra: va marcado con ⚠️ **Obsoleto** y qué lo sustituye. Lo añadido va marcado con 🆕; lo del 8 y el 9 de diciembre lleva además la fecha («🆕 9 dic»).
>
> **Inspiración:** los juegos de rol en solitario y los que usan cartas de tarot.

Cada apartado indica su estado:
- ✅ **Decidido**: lo acordamos así.
- 💡 **Propuesta**: mi propuesta, pendiente de tu visto bueno.
- ❓ **Por decidir**: preguntas abiertas.

---

## 0. Principios que no cambian

1. **Python lleva el azar y las cuentas; la IA solo narra e interpreta.** El modelo nunca saca cartas ni decide números. Así el azar es de verdad y la IA no hace trampas ni repite sus tópicos.
2. **Al narrador le llegan palabras, no números.** «Recela de ti», no «confianza 3».
3. **Pocos tokens:** cada mecánica nueva añade como mucho una o dos líneas al narrador.
4. **Todo es visible y editable:** las cartas, las tiradas y las fichas se ven en el chat y en el panel, y se guardan en archivos `.md` y en `estado.json`.
5. **Español de España** en todo lo que escribe la IA.
6. **Todo se puede desactivar:** una casilla «Con mecánicas de juego» / «Solo narración» en el formulario, para quien solo quiera leer.
7. **Ideas, no textos:** tomamos ideas de otros juegos, pero las descripciones de las cartas y las reglas las escribimos nosotros. Los significados tradicionales del tarot y sus ilustraciones clásicas de 1909 son de dominio público.

---

## 1. La baraja (base de todo lo demás)

✅ **Dos mazos**, barajados para cada partida y guardados en `estado.json`:

| Mazo | Cartas | Para qué sirve |
|---|---|---|
| **Números** | Una copia de las 40 cartas numeradas, del As al 10 de los cuatro palos | **Resolver acciones** (pruebas) y la **Influencia** |
| **Visiones** | La baraja entera: 22 Arcanos Mayores, 16 figuras y 40 numeradas (78 cartas) | **La historia**: crear el mundo, giros, presagios, personajes |

- Cada mazo tiene su **descarte**. Una carta no vuelve a salir hasta que se agota el mazo y se baraja el descarte.
- ⚠️ **Para la fase B:** ahora `draw()` manda la carta al descarte en cuanto se roba. Con cartas en la mano o de Influencia, deben ir al descarte **solo al jugarse**; si no, al barajar el descarte podrían salir repetidas mientras las tienes.
- **Orientación:** cada carta de Visión sale **del derecho o invertida**, y la invertida da la vuelta a su sentido.
- **Datos de cada carta** (`models/tarot.py`): nombre en español, palo, valor y 3-4 palabras clave del derecho y otras 3-4 invertida. Las numeradas combinan la numerología de su valor con el ámbito del palo.
- **Qué significa cada palo:**

| Palo | Ámbito |
|---|---|
| **Espadas** (aire) | La mente, la resolución y el conflicto: pensar, decidir, enfrentarse |
| **Bastos** (fuego) | El cuerpo, la fuerza y la acción: actuar, arriesgar, aguantar, las manos |
| **Copas** (agua) | Las emociones y los vínculos: consolar, seducir, convencer |
| **Oros** (tierra) | Lo material y el saber práctico: el oficio, la técnica, el dinero |
| **Arcanos Mayores** | El destino: revelaciones, giros, lo trascendente |

---

## 2. La adivinación del mundo (crear la historia)

⚠️ **Obsoleto (6 dic):** ya no hay tirada aparte para el mundo, ni la tabla de 9 posiciones de abajo. El mundo sale de **tu tirada** del formulario, según la duración: corta, tres cartas (Pasado, Presente, Futuro); media, la cruz (5); larga, la cruz celta (10) (`omens.SPREADS`). Cada carta es una mini-misión y la que abre cada acto trae un elemento (`elements.py`). La tirada es obligatoria.

🆕 **Nueva estructura (9 dic):** los huecos se llaman por la pieza de historia que crean (⚠️ **Obsoleto** en los nombres de la corta y la media: corta: El detonante, El obstáculo, Lo que está en juego; media: El aliado, El antagonista, La llave, El precio, El corazón; los sustituyen las tiradas anidadas, abajo; larga: El detonante, El antagonista, El secreto, La herida, La promesa, La amenaza, Tu carga, Tu gente, La tentación, El desenlace). **Cada carta** se convierte en un elemento de esta historia (persona, lugar, objeto, suceso o dilema) que inventa la IA al crear el mundo (`world.cards_block`, `mundo["elementos"]`); del derecho va a favor, invertida en contra. La carta N debuta en la misión N, el esqueleto escribe una línea por misión (`spine.py`, «plan»), el juego empuja los que no han salido (`elements.pending`) y los destapa cuando el relato los saca. El clímax vuelve a leer la última carta. La lista fija (mentor, rival…) queda solo para lo que marca el jugador (⚠️ **Obsoleto (9 dic):** ya no se marcan elementos; solo se escribe «Un elemento tuyo», y lo demás lo trae la tirada). 🆕 (10 dic) La historia libre también: los elementos entran uno cada pocos turnos, sin misiones (`libre.py`).

🆕 9 dic **Tiradas anidadas** (`omens.NESTED`): la corta y la media son trozos de la larga, con los mismos nombres y en el mismo orden, para que una carta signifique lo mismo en cualquier duración. Corta: El detonante, El antagonista, El desenlace. Media: El detonante, El antagonista, El secreto, La promesa, El desenlace. La orientación **matiza** el hueco en vez de darle la vuelta (`omens.SLOT_SIDES`: «El antagonista» del derecho es un rival con un punto débil, no un aliado).

🆕 9 dic **Arranque y prólogo:** el tipo de arranque se sortea con peso según la trama, la ambientación, los elementos marcados y la primera carta (`starts.py`); «Despiertas sin saber dónde» solo sale donde encaja. El prólogo juega la carta 1 (el detonante) y cuenta de dónde partes, qué hacías y por qué estás ahí (`arranque.partida`); el clímax responde al arranque.

🆕 9 dic **Tu personaje antes que el mundo:** Tu historia → Tu personaje → Tu mundo («Antes de empezar» va ya dentro de «Tu mundo»). Al salir del formulario, una llamada corta (`premise.base`) da la idea central, el nombre del mundo y su estilo de nombres, sin nada del protagonista; se ven arriba de «Tu personaje» («Otra idea» la repite) y los nombres sugeridos ya suenan a ese mundo. Después el mundo se crea **con** tu personaje (edad, cómo es, quién eres, tu pasado), así que ya no te inventa un oficio ni un pasado, ni propone frases ni aptitudes. Los repasos del mundo (idea central, lo pedido, interés romántico) también lo ven. ⚠️ **Obsoleto:** el orden anterior (Tu mundo antes que Tu personaje).

🆕 9 dic **Criaturas sin control propio:** la fantasía decide cuántas hay (en todos sus niveles) y las que nombras en tu idea, en «¿Qué más quieres ver?» o en tu elemento salen sí o sí. ⚠️ **Obsoleto:** la casilla «Criaturas sobrenaturales» con «Todas» y «¿Cuáles?».

🆕 8 dic **El mundo sigue la idea central** (`premise.check`) y la cuenta en «De qué va tu historia». Los nombres de lugar varían (formas sorteadas, palabras gastadas prohibidas) y los de la gente salen de la ambientación. 🆕 10 dic **Cómo suenan los nombres:** cada mundo inventado sortea un sonido (mediterráneo, celta, nórdico…) y cada ambientación real, de dónde y de cuándo es su gente, salvo que la idea fije otro sitio; ningún nombre es una palabra corriente del castellano (plantas, terreno, oficios).

✅ Al pulsar «Crear mundo», Fábula hace un **ritual de tirada** con el mazo de Visiones y Gemma interpreta cada carta en su posición. **Sustituye a los «ingredientes al azar»**, porque cumple su misma función con más riqueza.

| Posición | Pregunta |
|---|---|
| 1 | ¿Cómo está el mundo? (✅ ya existe en la ficha del mundo) |
| 2 | Amenaza vigente |
| 3 | Amenaza al acecho: ¿qué pasará si no intervienes? |
| 4 | Rostro que se aprovecha de la amenaza vigente: tu adversario |
| 5 | Rostro que se beneficiaría de lo que acecha |
| 6 | Rostro que intenta cambiar las cosas |
| 7 | Interés romántico (si hay romance) |
| 8 | El objetivo de la misión |
| 9 | El primer paso: una pista o la primera escena |

- **Frase resumen:** *«Te enfrentas a [adversario], cuyos planes provocarán [lo que está en juego]. Debes ir a [primer paso] para descubrir cómo [objetivo].»*
- **Vista previa:** las cartas que salieron, cada una en su posición, junto al mundo resultante. «Otro mundo» vuelve a tirar.
- ❌ **Carta aclaratoria:** descartada. Gemma rehacía el mundo entero aunque cambiara una sola carta; basta con «Otro mundo», que vuelve a tirar todas.
- Las respuestas que escribas en «Diseña tú el mundo» **tienen prioridad**: esa posición no saca carta.
- **Una carta boca abajo para cada paso de la aventura** (prólogo, misión, cada lugar, la amenaza que despierta, el clímax), como un mapa simbólico. Cada una se **revela al llegar a su paso** y le marca el tono al narrador.

---

## 3. Tu personaje: aptitudes, Definidores y habilidad especial

### 3.1 Aptitudes
- ✅ **Una aptitud por palo, con nombre fijo** (más claro para el jugador y para el árbitro, y la IA no se lía):

| Palo | Aptitud | Abarca |
|---|---|---|
| ♠ Espadas | **Ingenio** | Resolución, inteligencia |
| ♣ Bastos | **Vigor** | Fuerza, agilidad, habilidad manual |
| ♥ Copas | **Empatía** | Carisma, persuasión, entender a la gente |
| ♦ Oros | **Saber** | Conocimientos prácticos, oficio |

- ✅ **Reparto:** 4 puntos (0 a 3 en cada una). Lo propone la IA según tu personaje y lo cambias en la vista previa. ⚠️ **Obsoleto (9 dic):** el mundo ya no propone aptitudes; los repartes tú en «Tu personaje», antes de crear el mundo.
- ✅ **Especialidad:** cada aptitud tiene una descripción opcional que escribes tú («Vigor: sobre todo con las manos, forzar cerraduras»). Da color y el árbitro la tiene en cuenta.
- ~~Nombres según la historia~~: se probó, pero Gemma mezclaba los palos y los nombres eran confusos.

### 3.2 Definidores y aspecto
- 🆕 **(9 dic, noche) Vuelven los tres de Paloma:** **Lo que eres** (una carta más si la jugada se apoya en ello), **Lo que te pesa** (vuelve como complicación; afrontarlo da Influencia) y **Lo que buscas** (una tentación con coste una vez por parte; si la pagas, vuelve como decisión). Frases de 3 a 10 palabras, llanas. Fuera «Cómo es tu personaje» (el carácter lo da la carta y el aspecto la descripción); si no eres humano, va en «Lo que eres». Lo de abajo sobre «Quién eres / Tu pasado» ⚠️ Obsoleto.
- 🆕 **(9 dic) Ahora son dos y los dos hacen algo:** «Quién eres» da una carta más en la prueba si lo que intentas se apoya en ello (lo dice el árbitro en su misma llamada); «Tu pasado» (con lo que quieres por ello) vuelve en la historia como suceso del director, como mucho una vez cada 10 turnos desde el 4.º, y si lo afrontas en los 2 turnos siguientes (lo dice el analista) ganas una carta de Influencia. «Qué quieres» ya no va aparte. Lo de abajo (Influencia para comprar ventaja, Ases) ⚠️ Obsoleto.
- ⚠️ **Obsoleto en parte (6 dic):** ahora se llaman **Quién eres**, **Tu pasado** y **Qué quieres**; son frases sencillas, sin «dos caras», y dan **contexto, no trama**: ya no se pone a prueba «lo que te pesa». El dado sortea ideas según el tono (`ideas.DEFINER_TONES`).
- ✅ **Tres Definidores**, frases cortas con dos caras, que **sustituyen al campo «¿Quién eres?»**. No van en el formulario: la IA los propone con el mundo y se cambian en la vista previa («Tu personaje»):

| Definidor | Para qué sirve | Ejemplo |
|---|---|---|
| **Lo que eres** (tu oficio o tu don) | Ventaja cuando lo usas; el As de tipo A se apoya en él | «Contrabandista de los muelles: conozco cada escondite… y cada guardia me conoce a mí» |
| **Lo que te pesa** (tu pasado o tu herida) | La fuente principal de complicaciones (con las que recuperas Influencia) y de tramas del pasado | «Delaté a mi hermano para salvarme» |
| **Lo que buscas** (tu deseo) | Dilemas y tentaciones: el narrador lo pone a prueba | «Comprar mi libertad antes del invierno» |

- ✅ **Aspecto físico:** un campo corto y opcional, solo descriptivo, para que el narrador pueda aludir a él («Pelo rapado y una cicatriz en la ceja»). No tiene efecto en las mecánicas.
- ✅ **Todo es opcional:** si dejas los Definidores vacíos, los propone la IA a partir del tipo de historia; el aspecto, si lo dejas vacío, no se inventa.
- 🆕 9 dic Quién eres / Tu pasado / Qué quieres (⚠️ **Obsoleto:** «Qué quieres» ya no va aparte, ver arriba) salen **vacíos por defecto**, con la propuesta en gris: lo que dejas vacío se queda vacío.
- 🆕 9 dic **Edad editable** sin rehacer el mundo: los rostros se mueven contigo de franja y tu retrato se repinta. ⚠️ **Obsoleto (9 dic, noche):** con el personaje antes que el mundo, cambiar la edad, cómo es o tus frases con el mundo ya hecho pide crear otro (se confirma); el nombre, la carta, el aspecto y los puntos se cambian sin rehacerlo. De 14 a 17 años, **romance inocente** y solo con alguien de su edad (nada sexual, ningún adulto); al cruzar los 18, tu interés romántico pasa contigo a la franja nueva.
- 🆕 8 dic **Qué eres** (plegado, «¿No eres humano?»): puedes ser una criatura (`models/creatures.py`); el narrador lo sabe y los demás no, salvo que se lo cuentes. ⚠️ **Obsoleto (9 dic):** fuera «¿No eres humano?»; qué es tu personaje se escribe en «Cómo es tu personaje».
- 🆕 9 dic **Descripción llana:** «Proponer descripción» solo mira la ambientación, la idea del mundo, la edad y los pronombres: ropa y peinado según la ambientación, cuerpo y cara neutros, 30 palabras como mucho.
- **Para qué sirven los Definidores:**
  - A favor: si uno encaja con lo que intentas, puedes **gastar Influencia** para tener ventaja (ver 3.4).
  - En contra: Fábula puede proponerte que uno **te complique** las cosas, sobre todo «Lo que te pesa». Si lo aceptas, recuperas Influencia (ver 3.4).
  - El narrador los recibe, junto con el aspecto, en la ficha del protagonista.
- Se descartaron el físico y el carácter como Definidores aparte: casi nunca deciden una prueba ni una complicación.

### 3.3 Habilidad especial: los Ases en la manga
Dos tipos:

| Tipo | Cómo es | 💡 En Fábula |
|---|---|---|
| **A: ventaja en una situación** | «Definidor + un elemento»: cuando se da esa combinación, tienes ventaja sin gastar nada. Ejemplo: «Soy la piloto más rápida *cuando conduzco mi moto*». | Cuando la situación encaja (lo decide el árbitro), **robas una carta más** en la prueba, gratis. |
| **B: golpe de suerte, una vez por partida** | «Como [Definidor], una vez por partida [algo extraordinario]». | Un botón **«Usar mi as»**, una sola vez por partida: la prueba es un **éxito total**, o el narrador introduce ese suceso extraordinario. Después se tacha. |

- ✅ **Cuántos tienes:** uno de cada tipo, apoyados normalmente en «Lo que eres». Los propone la IA al crear el mundo, a partir de tus Definidores, y los cambias en «Tu personaje» de la vista previa.
- ✅ **Los dos desde el principio.**
- ✅ **El de tipo B, una vez por aventura** (no por partida): con «Otra aventura», las partidas pueden ser largas. Botón «Usar mi as»: en una prueba, éxito total; fuera de ella, el narrador introduce el suceso extraordinario. Después se tacha hasta la siguiente aventura.
- ✅ **Se ven** en tu ficha y en la fila de encima de la caja de escribir; el de tipo A se avisa en la prueba cuando el árbitro ve que encaja.

### 3.4 Influencia
- ✅ Se llama **Influencia**.
- 💡 **La Influencia son cartas:** empiezas con **3 cartas de Números** que solo ves tú, en tu ficha. Cada carta sirve para una de estas tres cosas:
  1. **Salvar una prueba:** juegas una carta de Influencia en lugar de una de tu mano.
  2. **Ventaja con un Definidor:** la gastas para robar una carta más en una prueba en la que encaja un Definidor.
  3. **Añadir un hecho a la historia:** la gastas y escribes algo que el narrador debe aceptar como cierto («Ese guardia es mi antiguo amante»).
- ⚠️ **Obsoleto (7 dic):** ya no se recupera así; ver el cambio de abajo. **Recuperarla:** aceptando una complicación que venga de un Definidor (normalmente «Lo que te pesa»), o al sufrir una consecuencia. Robas una carta nueva, sin pasar de 3.
- ✅ **Adelantado en la B2/B3:** las cartas, visibles encima de la caja de escribir y en el panel, y el uso 1 (salvar una prueba).
- ✅ **Cambio (Miguel, 7 dic):** se empieza **sin Influencia** y se **gana jugando bien**: una carta por cada éxito total (no en percepción) y otra por cada misión cumplida, sin pasar de 3. Ya no se recupera al recibir una consecuencia. En la prueba se ve como «Tu Influencia ganada».
- ✅ **Decidido para la fase C** (pendiente de hacer):
  - **Qué carta se gasta** para la ventaja o para un hecho: **la eliges tú**, pinchándola (las altas valen más para salvar pruebas).
  - **Ventaja con un Definidor:** si el árbitro ve que encaja, en la mano aparece «Robar una más (gastas 1 Influencia)».
  - **Añadir un hecho:** un botón junto a la caja de escribir; el narrador lo acepta como cierto y queda en la crónica. **Límite:** no puede resolver la misión de golpe («el villano muere» no vale); si se pasa, el narrador lo acepta a medias.
  - **Complicaciones de «Lo que te pesa»:** Fábula las propone **solo si te falta Influencia y como mucho una vez cada 5 turnos**; siempre puedes rechazarlas. Si aceptas, el narrador la mete y recuperas una carta.

### 3.4 bis 🆕 Progreso del personaje (hecho, 7 dic)
- **Un punto de aptitud por misión cumplida** (🆕 10 dic: solo si costó, con una prueba o varios turnos; ⚠️ **Obsoleto** «no si se cierra por tiempo»: las misiones ya no se cierran por tiempo, ver el apartado 7): Fábula sugiere la aptitud que más usaste y eliges tú. Tope 5 (`world.APTITUDE_TOP`).
- ⚠️ **Obsoleto (9 dic):** lo sustituyen los objetos clave, abajo. **Objetos especiales** (`models/relics.py`): algo único que consigues por tu cuenta y da **una carta más** en las pruebas donde sirve. Como mucho 3. Solo con mecánicas.
- 🆕 9 dic **Objetos clave** (`models/relics.py`, como mucho 3): lo único que llevas que pesa en el juego (único e importante en la historia, también los objetos de la tirada). Llevan aviso, salen en En escena y en tu ficha, el narrador los recibe para que la historia pueda pedirlos y se llevan también sin mecánicas; con mecánicas dan una carta más si encajan con una aptitud. Lo demás que consigues solo se apunta en «Lo que llevas», sin aviso.
- **Tu forma de ser:** una carta de los Arcanos Mayores, obligatoria, en «Tu personaje» (`models/persona.py`).

### 3.5 Las fichas del resto de personajes: aspecto y carácter
- ✅ **Separar el aspecto de la personalidad.** Ahora una sola frase mezcla las dos cosas («quién es: aspecto y carácter»), y los personajes que aparecen jugando solo tienen eso y lo que quieren.
- **Ficha de cualquier personaje:**

| Sección | Qué es | Ejemplo |
|---|---|---|
| **Aspecto** | Físico, ropa, un rasgo reconocible | «Alta, pelo canoso recogido, una quemadura en el dorso de la mano» |
| **Carácter** | Cómo es de verdad, cómo habla, una manía | «Paciente y rencorosa; habla poco y en voz baja; cuenta las monedas dos veces» |
| **Aparenta** | Su fachada ante los demás (✅ ya existe en los rostros) | «Una tendera amable y servicial» |
| Quiere, Oculta, Choca contigo, Contigo… | Sin cambios | |

- **Por qué:** coherencia física (nadie cambia de color de ojos a mitad de historia), una voz propia para cada personaje, y la diferencia entre la fachada y el carácter de verdad es lo que el narrador deja escapar en el subtexto. Además, el aspecto serviría para los retratos si algún día llegan las imágenes (ver 10).
- **Quién lo rellena:** los rostros nacen así al crear el mundo; a los que aparecen jugando, el analista les da las dos cosas por separado al crear su ficha. Se pueden editar a mano, como todo.
- **Coste:** al narrador le llegan el aspecto y el carácter de quien está en escena, unos 20-30 tokens por personaje.
- ✅ **Hecho** (rama `retratos`): sección `## Aspecto` en las fichas; la descripción es quién es y su carácter.

---

## 4. Las pruebas: arriesgarse con cartas

- ✅ Hay un **botón para arriesgarse** y **se ve el resultado**.
- ✅ **Con cartas en lugar de dados**, para que todo el azar de Fábula salga del tarot.

### 4.1 Cómo es una prueba
1. **Escribes lo que intentas** y pulsas **«Arriesgar»** (🆕 ahora se llama **«Tirar»**; ⚠️ **Obsoleto (9 dic):** vuelve a llamarse **«Arriesgar»**), o el árbitro te lo sugiere (ver 4.4).
2. **El árbitro** (una llamada corta a la IA, unos 3 segundos) decide:
   - el **palo de triunfo** según cómo lo intentas: abrirte paso a golpes es Espadas; convencerle con dulzura, Copas;
   - la **dificultad**: fácil, media o difícil. El mundo roba 1, 2 o 3 cartas;
   - si encaja algún **Definidor** o tu **As de tipo A**.
3. **Python reparte:** tú robas tantas cartas como tu aptitud en ese palo, más dos (y más si hay as). El mundo roba las suyas.
4. ✅ **Eliges qué carta juegas**, viendo tu mano en pantalla. El mundo juega la mejor de las suyas.
   - **Dónde va la mano:** sustituye a la caja de escribir mientras dura la prueba (no hace falta escribir y no tapa la narración ni el panel). Una fila de cartas pequeñas con su palo y valor, y al lado la del mundo. Al elegir, el resultado sale en el chat y vuelve la caja. En el móvil, la fila se desliza de lado.
5. **Resultado:**

| Cartas | Resultado |
|---|---|
| La tuya es de triunfo y la del mundo no, o las dos lo son y la tuya es más alta (🆕 7 dic: también cuando el mundo saca triunfo, si el tuyo es más alto) | **Éxito total:** lo consigues (y puedes contarlo tú, ver 4.3) |
| Ninguna es de triunfo y la tuya es más alta o igual (el As vale 11), o empate de triunfo | **Éxito con complicación:** lo consigues, pero hay un precio |
| Gana la del mundo | **Fallo:** no lo consigues y algo cambia (ver 4.2) |

6. **Lo que se ve en el chat:** tu carta, la del mundo y el resultado. Al narrador le llega una línea («Fallo. Consecuencia moderada, social: …»).

### 4.2 El fallo siempre cambia algo
Un fallo nunca es «no pasa nada», porque entonces volverías a intentarlo sin más.
- ✅ **Cada fallo deja siempre una consecuencia** (ver 5). Además, el narrador puede añadir otra complicación: te descubren, pierdes algo (quizá por un tiempo), algo fácil se vuelve difícil o una amenaza avanza.
- ✅ **«Conseguirlo a un precio»** también deja una consecuencia, leve. Así elegirlo tiene peso frente a «Retirarme sin daño».

### 4.3 Detalles
- ✅ **Éxito con complicación:** eliges tú con dos botones, «Conseguirlo a un precio» o «Retirarme sin daño».
- ✅ **Éxito total:** una caja opcional «Cuéntalo tú» para narrar cómo lo consigues. Si no escribes nada, lo narra Fábula.
- ⏸️ **Para más adelante** (no hacen falta por ahora; se pueden añadir sin cambiar lo demás):
  - 🆕 **Percepción: hecha el 7 dic, de otra forma.** Mirar, escuchar, buscar o recordar va directo a las cartas si hay algo oculto; el resultado dice cuánto descubres y fallar no tiene consecuencia (`trial.PERCEPTION`). ⚠️ **Obsoleto:** la versión de abajo. **Percepción:** fallar no hace daño, pero da una pista engañosa (la siguiente prueba con una carta menos). Un éxito total permite **dos preguntas** que el narrador responde con la verdad.
  - **Prepararse:** una acción que no resuelve nada, pero da una carta más en la siguiente prueba relacionada.

### 4.3 bis 🆕 El reto de cada misión (hecho, 7 dic)
Con mecánicas, cada misión pone un **reto** ligado a su objetivo; superarlo (éxito total o con precio) cumple la misión. El árbitro es más generoso: propone prueba si el resultado es dudoso y algo está en juego.

### 4.4 ✅ El árbitro
Además del botón «Arriesgar», el árbitro **te avisa** cuando detecta riesgo («Esto tiene riesgo: ¿quieres arriesgarte?»). Puedes aceptar o seguir sin prueba.

---

## 5. Consecuencias y muerte

- ✅ **6 casillas:** 1-2 leves, 3-4 moderadas y 5-6 graves. Pueden ser **físicas, mentales o sociales**.
- ✅ **Duración:** las leves, cinco turnos o hasta el siguiente paso, lo que llegue antes; las moderadas, hasta el final de la aventura; las graves, para siempre.
- ✅ **Gravedad según la prueba** (7 dic; antes salía de la resta de las cartas y el 95 % eran leves): según la dificultad y la intensidad. Suave: siempre leve. Media: fácil y media leve, difícil moderada. Intensa: fácil leve, media moderada, difícil grave. Si la casilla ya está ocupada, se usa la siguiente.
- ✅ **El tipo**, según la aptitud con que lo intentaste: Vigor → física; Empatía → social; Ingenio o Saber → mental. El narrador decide cuál es en concreto y el analista la anota en pocas palabras («costilla rota»).
- ⚠️ **Obsoleto (7 dic):** ~~Recuperar Influencia al recibir una consecuencia~~. Ahora se gana con éxitos totales y misiones cumplidas (ver 3.4).
- 🆕 Al pasar el ratón por tus consecuencias, el globo «Tu estado» dice nombre, tipo, gravedad y cuánto les queda.
- ✅ **Se ven** en el chat al recibirlas y al curarse, en el panel y en pequeño junto a tu Influencia.
- ✅ **El narrador las tiene en cuenta**, y una consecuencia puede costarte una carta en las pruebas donde pesa.
- ✅ **Muerte opcional:** una casilla en el formulario, «El protagonista puede morir».
  - **Marcada:** al llenar la sexta, la historia llega a un final dramático (muerte, captura, exilio…) y el narrador cuenta un epílogo. Ahí termina la partida.
  - **Sin marcar:** el personaje sufre, pero no muere. La sexta consecuencia es un golpe grave y la historia sigue.
- En el panel: tus consecuencias en la tarjeta de tu personaje.

---

## 6. El destino durante la partida

| Mecánica | 💡 Cómo funciona |
|---|---|
| **Carta de cada paso** | Se revela al llegar al paso (ver 2). |
| **Momentos de visión** | Como mucho dos por aventura: al despertar la amenaza al acecho y en el clímax. Se revelan 2-3 cartas de Visión como una «visión compartida». Unas marcan lo que va a pasar y otras el estado de ánimo de los presentes. |
| **Tu visión** | Al empezar recibes una carta de Visión como presagio, visible en tu ficha. Un botón «Usar mi visión» hace que el destino te dé un momento favorable relacionado con ella. Si no la usas, puede cumplirse más tarde a su manera. |
| **Preguntar al destino** | Un botón para preguntas de sí o no («¿Me ha seguido alguien?»). Eliges «probable», «a medias» o «improbable», Python saca dos cartas y responde «Sí», «Sí, pero…», «No», «No, y además…». El narrador lo respeta. |
| **Personajes nuevos con carta** | 🆕 **En parte (5 dic):** los secundarios toman carácter y voz de una de las 16 figuras del tarot (`models/cast.py`); falta lo de los sentimientos iniciales. Cuando aparece alguien que merece ficha, una carta de Visión inspira su trasfondo, lo que quiere y su carácter. Su **reacción contigo** fija los sentimientos iniciales: número par, favorable; impar, hostil; el valor marca la intensidad. Se une a los sentimientos de la v0.5. |
| **Cuando la historia se estanca** | 🆕 **Hecho de otra forma:** el director manda un suceso si la escena se atasca (`turn_prompt.one_order`) y cada misión tiene plazo. Si pasan varios turnos sin avanzar de paso, una carta según su palo: se anuncia un peligro, se revela un detalle, un personaje actúa, una amenaza avanza o pasa algo inesperado. |

---

## 7. Relojes y «el mundo cambia»

- 🆕 **Reloj de amenaza: hecho el 5 dic** (`models/offscreen.py`, state «amenaza»), aunque no adelanta el giro como se planeó. Plan original: la amenaza al acecho tiene un reloj de 6 casillas visible en el panel. Avanza con el tiempo (un paso de la aventura sin enfrentarla) y con tus fallos. Al llenarse, estalla: se adelanta el paso «La amenaza despierta».
- 🆕 9 dic **Cada trama con su ritmo y su carácter** (`plots.py`, `plots_more.py`), con las mismas piezas para todas: **dilema** (la decisión dura de cada misión), **plazos** propios (cuatro por trama), **escena** (qué charla la hace avanzar), **mueve** (en venganza, golpe, intriga y competición, el rostro de la trama se mueve fuera de escena una vez sí y otra no), **amenaza** rápida o lenta (`offscreen.pace`) y **eco** (cómo vuelven las decisiones). «Lo que sabes» en la ficha en todas las tramas.
- ⚠️ **Obsoleto (9 dic): Provisiones** (`supplies.py`, 7 dic), el contador propio de Supervivencia. Se quitó porque Miguel no quiere subsistemas de una sola trama; lo sustituye el dilema de cada trama, arriba.
- 🆕 10 dic **Misiones sin límite de tiempo** (partida de Dario): una misión se acaba al conseguirla o al dejarla atrás, nunca por número de turnos. Cuentan los turnos **atascados** (sin avance, también charlando): a los 3, el mundo echa una mano; a los 6, se pregunta al jugador si sigue o lo deja atrás. Lo que se deja atrás queda **pendiente** (hasta 3) y, si se consigue más tarde, se reconoce («Conseguido, aunque se había quedado pendiente»). Los sucesos y el clímax sin reloj sí tienen tope (6 turnos).
- 🆕 10 dic **Historia libre** (`libre.py`): casilla aparte de la duración. Sin misiones ni objetivos: la misma tirada (la de la duración) da sus elementos, que entran uno cada 4 turnos sin empujar al protagonista; cada 8 turnos, un capítulo (repaso, «Lo que es cierto», lo que acecha se acerca al ritmo de la trama y, al tope, estalla; un rostro mueve ficha); el dilema de la trama, una vez por capítulo; «Cerrar la historia» con el clímax de la trama y la carta del desenlace. ⚠️ **Obsoleto:** el modo libre de rumores y encargos (7 dic).
- ✅ **El clímax como reloj** (hecho en la B3): un reloj de 4 casillas; un éxito total marca 2, «conseguirlo a un precio» 1 (y deja una consecuencia) y un fallo 0.
- ✅ **Tras el clímax, eliges** (salvo que hayas muerto):
  - **«Otra aventura»:** una carta de Visión decide algo que **cambia en el mundo** como consecuencia de la aventura, y se hace una **nueva tirada** para la siguiente: misión, lugares y cartas de los pasos nuevos; las amenazas continúan, evolucionan o se sustituyen según lo que resolvió la aventura, y el secreto sigue mientras no se descubra, en el **mismo mundo y con los mismos personajes** (que recuerdan lo que pasó). Como temporadas de una serie.
  - **«Terminar aquí»:** el narrador cuenta el final de la historia tras el clímax, un epílogo, y la partida se cierra.
  - Las consecuencias moderadas se curan al acabar la aventura; las graves te acompañan a la siguiente.

---

## 8. Cómo se verá

- **Las cartas en el chat**, en el mismo estilo discreto que los pensamientos: nombre, orientación y sentido. Por ejemplo: «La Luna, invertida — un engaño que se disipa».
- 🆕 9 dic **Las cartas se juegan:** un aviso por escena («Entra en juego tu carta N», con el elemento que trae, a tu favor o en contra), en morado; tu tirada en «Tú y el mundo» (jugadas boca arriba, la actual destacada, las que faltan boca abajo) y «Tu carta, X, se ha cumplido» al cerrar la escena.
- **Pruebas:** tu mano de cartas para elegir, la carta del mundo y el resultado.
- **En el panel:**
  - una pestaña **«Tirada»** con todas las cartas de la partida (⚠️ **Obsoleto:** se quitó el 5 dic porque daba spoilers; 🆕 9 dic: tu tirada vuelve dentro de «Tú y el mundo», con las que faltan boca abajo);
  - en la tarjeta de tu personaje: aptitudes, Definidores, Ases, Influencia, Consecuencias y Visión;
  - el reloj de la amenaza.
- ✅ **Hechas:** las cartas de `views/static/cartas/`. Plan original: **Ilustraciones clásicas del tarot** (1909, dominio público), en una fase posterior. Al principio, solo texto con el símbolo del palo.

---

## 9. Orden de trabajo propuesto

| Fase | Qué incluye | Estado |
|---|---|---|
| **A. Baraja y adivinación** | Los dos mazos, la adivinación del mundo (sustituye a los ingredientes), la frase resumen, la carta de cada paso, cartas visibles y pestaña «Tirada» | ✅ Hecha (ver `NOTAS_DEV.md`) |
| **B. Ficha y pruebas** | **B1** ✅ aptitudes por palo (Ingenio, Vigor, Empatía, Saber), los tres Definidores y el aspecto (sustituyen a «¿Quién eres?»). **B2** ✅ el botón «Arriesgar» con mano de cartas y el árbitro. **B3** ✅ consecuencias, muerte opcional, clímax con reloj y otra aventura | ✅ Hecha |
| **C. Influencia y Ases** | Influencia (ventaja con un Definidor, añadir un hecho, recuperarla con complicaciones de «Lo que te pesa»; «salvar una prueba» ya está), Ases de tipo A y B. 🆕 Hecho: ganar Influencia jugando bien, punto por misión y objetos especiales (⚠️ **Obsoleto (9 dic):** ahora objetos clave, ver 3.4 bis). ⚠️ Recuperarla con complicaciones de «Lo que te pesa» ha quedado obsoleto (ya no se pone a prueba) | 🔨 En parte |
| **D. El destino responde** | Momentos de visión, tu visión, preguntar al destino, personajes nuevos con carta, cartas cuando la historia se estanca. 🆕 Hecho: secundarios con carta y la escena atascada (de otra forma) | 🔨 En parte |
| **E. Relojes y cambios** | Reloj de amenaza, clímax con reloj, «el mundo cambia». 🆕 Hecho: reloj de amenaza (sin adelantar el giro), clímax con reloj, otra aventura y plazo por misión | ✅ Hecha |
| **F. Ilustraciones** | Cartas clásicas de 1909 | ✅ Hecha |

Cada fase se puede jugar por sí sola, se prueba con Gemma y se publica como versión.

### Otras cosas pendientes (fuera de las mecánicas)
- **Longitud de la narración:** con el mundo rico, el narrador pasa de las 150 palabras. ⚠️ **Obsoleto (7 dic):** la longitud exacta no importa mucho; no es prioridad.
- **Lazos y tensión entre personajes** (no solo hacia el protagonista). 🆕 Hecho: el esqueleto de la aventura (`spine.py`) los escribe al empezar («## Lazos»).
- **Probar el modelo «Ligero»** (`gemma4:e4b`). 🆕 Probado el 6 dic: jugable (~16 s por turno), más abstracto que DeepSeek.
- 🆕 **Pendiente:** probar con Gemma los cambios del 7 dic (voz propia de los personajes, revisión de diálogos). 🆕 8 dic: **Hecho** en la tanda del 8 dic; con Gemma pensando antes de narrar la nota sube de 8,1 a 8,9.
- 🆕 9 dic **Clímax que se juega:** su objetivo es la meta final, el rival entra al tercer turno y el último turno narra un resultado que ya decide el juego (según los objetivos logrados o el reloj); «Conseguido» solo si el analista lo ve hecho.
- 🆕 9 dic **Pensamientos enteros:** ya no se cortan a 25 palabras con «…»; el tope es de 45 y, si se pasa, se corta en frase entera.
- 🆕 9 dic **La prosa va con el narrador** (noir directa, bardo elaborada, romántico contenida, el resto equilibrada). ⚠️ **Obsoleto:** la opción «Prosa» aparte.
- 🆕 9 dic **Pendiente:** jugar partidas enteras con Gemma sobre lo del 9 dic (tramas con dilema y plazos, objetos clave, tiradas anidadas, arranques) y ver si las historias llegan a acabar.
- 🆕 9 dic **Velocidad, hecho:** Gemma se carga al abrir Fábula, revisión y analista a la vez, árbitro adelantado mientras escribes, retratos en las pausas y jugada en cola mientras el analista trabaja.
- 🆕 9 dic 💡 **Aparcado:** ambientación *solarpunk* (conflicto por dilemas, escasez y comunidades enfrentadas; se gana con ingenio y acuerdos). No se hace hasta que Miguel lo pida.

---

## 10. Más adelante: imágenes y modo novela visual

💡 **Idea para el futuro**, fuera del orden de trabajo actual. Es viable y encaja con cómo está hecha Fábula, pero va después de las mecánicas.

### Qué sería
Imágenes de **personajes y lugares** generadas en local, y un **modo novela visual**: el lugar como fondo, el personaje que habla delante y la narración en una caja de texto.

### Cómo encaja con lo que ya hay
- **Un servidor de imágenes aparte, como Ollama**, al que Fábula habla por HTTP. Así el `.exe` no crece (meter el motor de imágenes dentro añadiría unos 3 GB). Candidatos:
  - *sd-server* (stable-diffusion.cpp): ligero, sin Python, el más parecido a Ollama;
  - *ComfyUI*: más potente (expresiones con IP-Adapter, estilos propios), pero más pesado;
  - Ollama, si su generación de imágenes llega bien a Windows (comprobar antes de apostar por ello).
- **Instalación como con Ollama:** Fábula ofrece descargar el servidor y el modelo (varios GB), **pidiendo permiso** y con barra de progreso. Una casilla **«Con imágenes»**, desactivada por defecto.
- **El analista ya devuelve quién está en escena y dónde.** Solo habría que añadir la **emoción** de cada personaje y **quién habla**, con muy pocos tokens. El narrador no tiene que hacer nada nuevo.

### Coherencia: que cada personaje tenga siempre la misma cara
- **Cada personaje y cada lugar se genera una sola vez**, al aparecer por primera vez, y la imagen se guarda en la carpeta de la partida (`imagenes/`), junto a las fichas.
- **El prompt de la imagen lo construye Python** a partir de la ficha (descripción, aspecto, fachada), con una **semilla fija** y un **estilo fijo por partida** elegido según el tipo de historia (por ejemplo, grabado antiguo para fantasía oscura, tinta y acuarela para un cuento). No lo improvisa la IA de texto.
- **Expresiones** (neutral, enfadada, triste, asustada…): 3-4 por personaje, a partir de su imagen base. Necesita IP-Adapter o similar, lo que probablemente obliga a usar ComfyUI.

### Lo que hay que tener en cuenta
- **Memoria de la tarjeta gráfica.** El modelo de texto y el de imagen compiten por ella. Con 12 GB, Gemma 4 12B (unos 8-9 GB) y SDXL-Turbo **no caben a la vez**: habría que descargar Gemma para pintar (`keep_alive: 0`) y volver a cargarla, unos 5-10 s cada vez. Para reducirlo:
  - **generar en tandas**: todos los rostros y lugares de golpe al crear el mundo, y los personajes nuevos al final del turno;
  - o un modelo de imagen más ligero que quepa junto a Gemma, con menos calidad.
  - Sin tarjeta gráfica, cada imagen tarda minutos: la opción debería ofrecerse solo si hay tarjeta suficiente (Fábula ya mide su memoria con `gpu_memory_gb()`).
- **Licencias de los modelos de imagen:** FLUX.1-schnell es libre (Apache 2.0). SD 1.5 y SDXL usan licencias OpenRAIL, que permiten redistribuirlos pero arrastran restricciones de uso. FLUX.1-dev es solo para uso no comercial. Revisarlas antes de elegir.
- **Contenido sensible:** con dark romance o terror, el modelo puede generar imágenes explícitas o desagradables. Hacen falta indicaciones negativas fijas, que el campo **«Evitar»** se aplique también a las imágenes, y el filtro de seguridad del modelo activado.

### Fases
| Fase | Qué incluye |
|---|---|
| **I1. Ilustraciones del tarot** | Las cartas clásicas de 1909 (dominio público). No necesita IA: es la fase F de las mecánicas. |
| **I2. Retratos y fondos** | Una imagen por personaje y por lugar, generada una vez y guardada; se ven en el panel de Fichas. Con esto ya se consigue la mayor parte del efecto. **✅ Retratos hechos** (sd-server + Z-Image Turbo, estilo de carta de tarot), con descarga del motor desde Fábula, pintados por Infomaniak o con imágenes propias. 🆕 8-9 dic: según el carácter (expresión, gesto, postura), con técnicas propias (óleo, acuarela, manga, cómic, fotorrealista, libro infantil y el nuevo tinta y grabado en blanco y negro) y pintados en las pausas. Faltan los fondos. |
| **I3. Modo novela visual** | Fondo del lugar, el personaje que habla delante y la narración en una caja. Es casi todo CSS, más la emoción y quién habla del analista. |
| **I4. Expresiones y acabado** | Expresiones por personaje, quitar el fondo de los retratos (*rembg*) y, quizá, un estilo propio entrenado. |

❓ **Por decidir cuando llegue el momento:** qué servidor y qué modelo (pensando en la licencia y en los 12 GB), y si las imágenes se generan en tandas o al momento.

---

## 11. Preguntas abiertas (resumen)

1. ~~¿**Cartas en lugar de dados**?~~ ✅ Sí, cartas.
2. ~~¿**Eliges tú** qué carta juegas?~~ ✅ Sí; la mano sustituye a la caja de escribir durante la prueba.
3. ~~¿**4 palos** o **6 aptitudes**?~~ ✅ 4 palos con nombres según la historia, que puedes cambiar al crear el mundo. ⚠️ **Obsoleto:** los nombres son fijos (Ingenio, Vigor, Empatía, Saber), ver 3.1.
4. ~~¿**Ases**?~~ ✅ Los dos desde el principio.
5. ~~**Éxito con complicación**~~ ✅ Eliges tú con dos botones.
6. ~~**Éxito total**~~ ✅ Con «Cuéntalo tú» opcional.
7. ~~**El árbitro**~~ ✅ Te avisa cuando hay riesgo.
10. ~~**Percepción** y **Prepararse**~~ ⏸️ Para más adelante, fuera de la fase B.
8. ~~¿**Carta aclaratoria**?~~ ❌ Descartada: basta con «Otro mundo».
9. ~~¿Empezamos por la **fase A**?~~ ✅ Hecha.
