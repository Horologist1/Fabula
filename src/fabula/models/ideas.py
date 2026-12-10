"""Bolsas de ideas: listas que se sortean como inspiración para la IA (mundos, lugares, misiones, rostros, cierres,
finales y las frases del protagonista). Solo datos: quien las usa (world.py, turn_prompt.py) saca unas pocas cada vez
con ideas() o _sample(), así que agrandarlas no alarga ningún prompt.

Regla: nada que el narrador tenga prohibido (un ruido, alguien que interrumpe o llama a la puerta): lo vigila
tests/test_coherencia.py."""
import random


# Semillas: ideas que se sortean en cada mundo, solo como inspiración. Antes iban fijas en las instrucciones y el
# modelo cogía casi siempre la primera (salían festivales en todas las partidas amables, «poder» en todos los dramas)
SEEDS = {
    # amable: problemas pequeños y cercanos, sin villanos de verdad
    "cozy": ["una obra que no se termina", "una tienda que no remonta", "un vecino que se marcha", "un hechizo travieso",
             "una rivalidad entre oficios", "un malentendido que crece", "una receta perdida", "una carta sin abrir",
             "un animal que se escapa", "una apuesta tonta", "una casa que hay que salvar", "un invitado inesperado",
             "un puente que nadie arregla", "una promesa de infancia", "un barco que no zarpa",
             "un jardín que se muere", "un taller heredado", "un compromiso que nadie quiere",
             "un secreto de familia pequeño", "un mapa a medias", "orgullo", "celos", "timidez", "miedo al cambio",
             "un reloj que adelanta", "una biblioteca que pierde libros", "un faro que se apaga a ratos",
             "una lavandería con un espíritu tímido", "un huerto compartido", "un tren que siempre llega tarde",
             "una amistad que se enfría", "un perro que elige dueño", "un buzón que recibe cartas de otro tiempo",
             "un gato que nadie reconoce como suyo", "una posada sin clientes", "un aprendiz torpe",
             "un objeto prestado que no vuelve", "una canción que nadie recuerda entera", "unos vecinos enfrentados por una valla",
             "un abuelo que vuelve a casa", "un oficio que alguien quiere aprender tarde", "una nevada que deja a todos encerrados",
             "un rumor sobre un tesoro en el desván", "un mercader con objetos que hablan", "una tetera que predice el tiempo",
             "un club de lectura con un misterio", "una mudanza a un lugar extraño", "una carta de amor mal entregada",
             "un rival que necesita ayuda", "un nido en el peor sitio posible", "un fantasma que no sabe que lo es",
             "una herencia rara", "una carrera de barcas", "el mayor mentiroso del lugar", "una visita de la familia política"],
    "drama": ["poder", "miedo", "amor", "deseo", "culpa", "venganza", "supervivencia", "lealtad rota", "ambición",
              "un secreto de familia", "un crimen sin resolver", "una pasión prohibida", "una traición",
              "algo sobrenatural", "un misterio", "una deuda de honor", "una herencia disputada", "un rescate",
              "una mentira que crece", "una promesa imposible", "un exilio", "una identidad falsa",
              "un hijo que no es quien creen", "un testigo que calla", "una carta robada", "un duelo pendiente",
              "un regreso que nadie esperaba", "una alianza contra natura", "un juramento roto", "un rehén",
              "una elección que divide la ciudad", "un mentor que esconde algo", "dos hermanos en bandos opuestos",
              "un amor que es también un enemigo", "una ley injusta", "un impostor en el poder", "un pasado de soldado",
              "una fuga de prisión", "un chantaje", "un matrimonio de conveniencia", "una expedición que salió mal",
              "un invento peligroso", "una mentira antigua que todos creen", "un asesinato en una familia poderosa",
              "un barco con un pasajero de más", "un ascenso a cualquier precio", "un viejo amigo convertido en rival",
              "un nombre manchado que limpiar", "una frontera que se cierra", "un pacto de silencio",
              "una huida con lo puesto", "una rebelión que empieza en voz baja", "una apuesta que se paga con sangre"],
    "cuento oscuro": ["lobos que muerden", "una bruja que cobra", "un pacto con un precio terrible",
                      "niños perdidos en el bosque", "hadas que engañan", "un bosque vivo", "una maldición",
                      "una criatura bajo el puente", "un rey cruel", "una madrastra", "un deseo concedido con trampa",
                      "un espejo que miente", "una torre sin puerta", "un nombre robado", "una canción que encanta",
                      "un molino que muele huesos", "una novia que no es la novia", "una casa de dulce",
                      "un hermano convertido en cuervo", "un zapato que solo calza a una", "un ogro con buenos modales",
                      "un flautista que cobra su deuda", "una muñeca que crece", "una niña sin sombra",
                      "un sastre que cose almas", "un pozo que concede favores", "un castillo que duerme",
                      "una abuela que no es la abuela", "una manzana envenenada", "un príncipe con cola",
                      "un trato con la Muerte", "un río que se lleva recuerdos", "un pájaro que dice verdades",
                      "unos zapatos que no dejan de bailar", "un hijo prometido antes de nacer", "un gigante dormido",
                      "un bosque donde los caminos cambian", "una princesa que muerde", "un ratón que fue rey",
                      "una rueca prohibida", "una sopa de piedras con trampa", "un caballo que habla y miente"],
    "melancolico": ["una casa que se vende", "un amor que no volvió", "un pueblo que se vacía", "un oficio que muere",
                    "una carta tardía", "una enfermedad lenta de alguien querido", "un viaje sin retorno",
                    "una amistad rota", "un recuerdo que se borra", "una estación que cierra", "un barco varado",
                    "un último verano", "un hermano que se fue a la guerra", "una fotografía sin nombres",
                    "un jardín que ya nadie cuida", "una canción de la madre", "un faro automatizado",
                    "un pueblo bajo el agua de un pantano", "un cine que cierra", "un abuelo que olvida tu nombre",
                    "una promesa que llega tarde", "un hijo que no llama", "un músico que ya no toca",
                    "una tienda de recuerdos ajenos", "un amor de juventud que reaparece", "una isla que se hunde",
                    "un teatro abandonado", "un diario encontrado", "un barrio que derriban", "una despedida pendiente",
                    "unas cartas que nunca se enviaron", "un tren nocturno", "una casa con la mesa puesta para alguien",
                    "una lengua que ya casi nadie habla", "un perro que espera", "un regreso al lugar de la infancia",
                    "un retrato inacabado", "un oficio enseñado al último aprendiz", "una estrella que ya no existe",
                    "un invierno largo", "una herida que nadie nombra", "un regalo que llega tarde"],
    "oscuro": ["secretos", "crímenes", "pasiones", "traiciones", "obsesiones", "un culto", "una desaparición",
               "una venganza antigua", "un monstruo con razones", "una familia podrida", "un pacto", "una caza",
               "una ciudad que calla", "un juicio injusto", "una locura que se contagia",
               "un asesino que deja regalos", "un sanatorio cerrado", "un pueblo que elige un sacrificio",
               "un niño que ve demasiado", "una casa que recuerda", "un médico con métodos propios",
               "una mina que no devuelve a los suyos", "una cárcel sin guardias", "un experimento",
               "un juez comprado", "un hermano gemelo muerto", "un cadáver que vuelve a aparecer",
               "una cofradía de enmascarados", "un confesor que lo cuenta todo", "un sueño que todos comparten",
               "un barco fantasma", "un heredero que no debería existir", "una mentira de todo un pueblo",
               "un pozo sellado", "un retrato que envejece", "una nana que hace dormir para siempre",
               "un vigilante que no duerme", "una cena de familia con un muerto", "un pueblo que no envejece",
               "una herida que no cicatriza", "una carta del muerto", "un trato con algo bajo el hielo"],
}


# Lugares y misiones: los inventa la IA, pero sin ideas tira siempre de lo mismo (tabernas, mercados, ruinas).
# Se sortean unas pocas en cada petición, solo como inspiración, y los verbos de objetivo se barajan
PLACE_SEEDS = ["un faro", "unos baños públicos", "un archivo", "una mina inundada", "un monasterio", "una barcaza",
               "un invernadero", "una cárcel", "un teatro", "un observatorio", "una fábrica cerrada", "un cementerio",
               "una isla de juncos", "un puente habitado", "una biblioteca", "un hospital", "una lavandería",
               "un molino", "unas cuevas con pinturas", "un acueducto", "una estación", "un mercado flotante",
               "un palacio a medio derribar", "una granja de abejas", "un astillero", "un tejado de la ciudad",
               "un pozo seco", "una escuela", "un campamento de nómadas", "un salinar", "un bosque de pinos quemados",
               "una casa de empeños", "un convento convertido en hotel", "un barco varado", "una cantera",
               "un jardín botánico", "una torre de vigía", "unas termas", "un taller de relojes", "un vertedero",
               "una sala de baile vacía", "una embajada", "un laberinto de setos", "un glaciar", "una aduana",
               "un tren detenido", "un manicomio", "un hangar", "una iglesia sumergida", "una imprenta clandestina"]


MISSION_SEEDS = {
    "suave": ["encontrar a alguien que se ha ido sin despedirse", "llevar un encargo delicado a tiempo",
              "recuperar algo que se prestó", "convencer a alguien testarudo", "reconstruir algo que se rompió",
              "averiguar quién deja regalos", "acompañar a alguien en un viaje", "devolver algo a su dueño",
              "reunir a dos que no se hablan", "salvar un lugar querido", "aprender un oficio en pocos días",
              "descifrar una receta o un mapa", "cuidar de alguien o de algo una temporada", "deshacer un malentendido"],
    "tensa": ["escoltar a alguien que muchos quieren muerto", "recuperar algo robado", "negociar una tregua",
              "encontrar a un desaparecido", "llevar un mensaje que no debe interceptarse", "proteger un lugar una noche",
              "desenmascarar a un impostor", "cruzar un territorio hostil", "conseguir una invitación imposible",
              "liberar a un preso", "robar una prueba", "romper un pacto entre familias", "sacar a alguien de la ciudad",
              "encontrar un arma o una cura antes que otros", "ganarse a un bando", "sobrevivir a un juicio",
              "infiltrarse en un grupo", "destruir algo peligroso", "averiguar qué pasó una noche concreta",
              "pagar o cobrar una deuda antigua"],
}


# solo resultados (Miguel, 8 dic): fuera seguir, vigilar, esperar, distraer, negociar, espiar y convencer
OBJECTIVE_VERBS = ["esconder", "intercambiar", "falsificar", "despertar", "sellar", "guiar", "llegar a", "sacar",
                   "liberar", "romper", "devolver", "cruzar", "recuperar", "salir de", "curar", "abrir", "averiguar quién",
                   "reparar", "robar", "proteger", "hacerte con", "rescatar", "descifrar", "entregar", "encontrar"]


# Cómo se llaman los lugares: salían todos con la misma forma («El Muelle Mudo», «La Torre Quieta»…). Cada lugar
# lleva una forma sorteada (world.place_names_rule), solo como idea (Miguel: «nombres de sitios podemos alternar un poco
# más»). Sin ejemplos entre comillas: Gemma los copiaba tal cual («Calle de la Sal, 12», «Casa Ordás», «Barranco
# Hondo» salieron idénticos en partidas de Miguel, 9 dic)
PLACE_NAME_FORMS = [
    "un nombre propio de una o dos palabras, sin artículo", "por quien lo fundó o lo lleva (su apellido o su nombre de pila)",
    "por lo que se hace allí", "un apodo que le pone la gente", "con un número o una dirección",
    "un nombre antiguo, en otra lengua del mundo", "por algo que pasó allí", "corriente y sin adorno, como lo diría un vecino",
    "por un rasgo del terreno", "un nombre oficial largo que todos acortan", "con el nombre de un santo, un héroe o un antepasado",
    "por su material o por lo que lo rodea",
]

# Formas propias de cada ambientación (Miguel, 9 dic: los lugares sonaban todos igual). Clave como en SETTING_SEEDS
SETTING_PLACE_FORMS = {
    "fantas": ["un nombre propio inventado, al estilo de los nombres de su gente", "por el linaje o la orden que lo guarda",
               "por una leyenda o un milagro que ocurrió allí", "por la criatura que vive o vivió allí",
               "en la lengua antigua del mundo, que ya casi nadie entiende"],
    "ciencia ficci": ["una designación técnica con siglas o números que la gente acorta", "por la empresa o la colonia que lo construyó",
                      "por el primer colono o la primera tripulación", "un apodo de la tripulación", "por su función en la nave o la estación"],
    "cuento": ["por lo que tiene de raro o de mágico, como lo diría un niño", "por el animal o el personaje que vive allí",
               "por un número de cosas que hay allí", "una frase corta que suena a cuento"],
    "postapocal": ["el nombre de antes, roto o medio borrado", "por lo que había antes allí (una marca, una tienda, un servicio)",
                   "un apodo de supervivientes por su peligro", "por lo que se consigue allí", "por el grupo que lo controla"],
    "cyberpunk": ["el nombre comercial de una marca o de un local", "un código de sector, nivel o bloque",
                  "un apodo de la calle, corto y duro", "por la corporación dueña", "por la red o el servicio que pasa por allí"],
    "histór": ["con el santo, el patrón o la advocación de la época", "por el gremio o el oficio de la calle",
               "por la familia o el señor dueño", "como se escribía en los documentos de la época", "por un suceso que todos recuerdan"],
    "urbana": ["el nombre comercial de un local o una tienda", "una calle o una plaza creíble de esa ciudad",
               "un apodo de los vecinos", "por el dueño del local", "por su función en la ciudad, sin adorno"],
    "rural": ["un paraje por la familia que lo trabaja", "por un accidente del terreno o un árbol", "por un cultivo o un animal",
              "un pueblo o una aldea con nombre de allí", "un apodo de los del pueblo"],
    "instituto": ["un aula, un curso o un departamento", "un apodo de los alumnos", "por quien da nombre al centro",
                  "un local del barrio donde va la gente joven", "por lo que pasa allí en los recreos"],
    "guerra": ["una designación militar (cota, sector, número)", "un apodo de los soldados", "el pueblo o la granja que había antes",
               "por lo que pasó allí en la guerra", "por el bando que lo ocupa"],
}

# Cómo suenan los nombres de un mundo inventado: se sortea uno por mundo (Miguel, 10 dic: en fantasía + pueblo los
# nombres salían «demasiado de pueblo»: Fresneda, Tejarcillo, Acebuchal, Junquera… porque la IA tomaba lo rural como
# estilo y usaba plantas y terreno como nombres de persona). Sin nombres de ejemplo: Gemma los copiaba tal cual
NAME_SOUNDS = [
    "con aire mediterráneo antiguo (italiano, occitano o catalán de otra época), suaves y cantarines",
    "con aire celta o galés, cortos y redondos", "con aire nórdico, suaves y de pocas sílabas",
    "con aire eslavo, cálidos, con diminutivos cariñosos", "con aire griego antiguo, claros y sonoros",
    "con aire provenzal o francés antiguo", "con aire persa o del Mediterráneo oriental, musicales",
    "con aire vasco o de montaña", "con aire latino clásico, breves", "con aire gallego o portugués antiguo, dulces",
    "con aire germánico antiguo, suavizados", "inventados, de dos o tres sílabas, con vocales abiertas y fáciles de decir",
]
NAME_SOUND_MIX = 0.3  # a veces dos sonidos mezclados, como un pueblo con gente de dos orígenes

# Lo mismo para cada ambientación (Miguel, 10 dic: «lo adaptamos a las demás»). Clave como en SETTING_SEEDS. En las
# realistas es de dónde y de cuándo es la gente, solo si la idea del jugador no fija otro sitio o época
SETTING_NAME_SOUNDS = {
    "fantas": NAME_SOUNDS,
    "ciencia ficci": ["de una colonia donde se mezclan orígenes de toda la Tierra (nombre de un sitio, apellido de otro)",
                      "cortos y prácticos, como se dicen por radio", "con aire japonés o coreano de un futuro lejano",
                      "con aire ruso o eslavo de tripulación espacial", "con aire indio o del sur de Asia, de un futuro lejano",
                      "con aire africano (yoruba, swahili) de un futuro lejano", "nombres de la Tierra desgastados por siglos de colonia",
                      "inventados, limpios y de dos sílabas"],
    "cuento": ["de cuento clásico europeo, cortos y con diminutivo", "de cuento nórdico, de bosque y nieve",
               "de cuento eslavo, con diminutivos cariñosos", "de cuento oriental, musicales", "de cuento italiano, cantarines",
               "inventados, que suenan a canción infantil"],
    "postapocal": ["nombres de antes, acortados", "un nombre de pila corriente y un apodo por lo que hace cada uno",
                   "de varios países mezclados, como en un campamento de refugiados",
                   "nombres corrientes y alguno sacado de cosas de antes (una marca, un cartel)",
                   "con aire del norte de México o del sur de Estados Unidos", "con aire de Europa del este"],
    "cyberpunk": ["un nombre de pila corriente y un alias de la red", "con aire japonés y coreano mezclado con apellidos ingleses",
                  "con aire chino de Hong Kong o Shanghái, con un nombre occidental adoptado",
                  "con aire latinoamericano de una megaciudad", "con aire indio de Bombay o Bangalore",
                  "con aire ruso o de Europa del este", "con aire africano de Lagos o Nairobi"],
    "histór": ["de la Castilla del Siglo de Oro", "de la Italia del Renacimiento", "del Japón de la era Edo",
               "de la Inglaterra victoriana", "de la Francia del siglo XVIII", "de al-Ándalus", "de la Roma imperial",
               "del Imperio otomano", "de Flandes en el siglo XVII", "de la Rusia de los zares"],
    "urbana": ["de una ciudad de España de hoy, de varias generaciones", "de una ciudad de Italia de hoy",
               "de Buenos Aires o Ciudad de México de hoy", "de una ciudad de Francia de hoy", "de Lisboa o Río de Janeiro de hoy",
               "de Londres o Dublín de hoy", "de Nueva York de hoy, de barrios distintos", "de Berlín o Viena de hoy",
               "de una ciudad de Japón de hoy", "de Seúl de hoy"],
    "rural": ["de un pueblo de Galicia o Asturias", "de un pueblo de Andalucía", "de un pueblo de Italia",
              "de la campiña francesa", "de un pueblo de Irlanda o Escocia", "de una aldea de Portugal",
              "de un pueblo de Noruega o Suecia", "de un pueblo de los Andes", "de un pueblo de México", "de un pueblo de Japón"],
    "instituto": ["de un instituto de España de hoy, nombres de su generación", "de un instituto de Estados Unidos",
                  "de un instituto de Japón", "de un instituto de Francia", "de un instituto de Italia",
                  "de una universidad con gente de muchos países", "de un instituto de México o Argentina",
                  "de un instituto del Reino Unido"],
    "guerra": ["de la Guerra Civil española", "de la Primera Guerra Mundial en Francia", "de la Segunda Guerra Mundial en Italia",
               "de la Segunda Guerra Mundial en Polonia", "de la guerra de los Balcanes", "de la guerra de Vietnam",
               "de las guerras napoleónicas", "de la guerra de Secesión estadounidense"],
}


# Palabras de lugar que Gemma repite en casi todos los mundos (nombres_usados.json de Miguel, 9 dic: Viejo/Vieja/Antigua
# x9, Gris x3, «de los Suspiros» x2…). Se suman a las que más se repiten en las últimas partidas (world.worn_words)
PLACE_WORN = ["Viejo", "Vieja", "Antiguo", "Antigua", "Gris", "Silencio", "Silenciosa", "Silencioso", "Suspiros",
              "Ciego", "Ciega", "Taberna", "Posada", "Rincón"]


def _sample(items: list[str], n: int, rng=random) -> str:
    return ", ".join(rng.sample(items, min(n, len(items))))


SEEDS["neutro"] = SEEDS["drama"] + SEEDS["cozy"][:25] + SEEDS["melancolico"][:15]  # un poco de todo


# Bolsas de ideas (Miguel): siempre solo inspiración, la IA puede variarlas, mezclarlas o inventar otras
QUIRK_SEEDS = ["nunca se sienta de espaldas a una puerta", "tararea cuando miente", "cuenta las cosas en voz baja",
               "colecciona botones", "corrige cómo hablan los demás", "come siempre de pie", "duerme con la luz encendida",
               "lleva una lista de agravios", "da regalos raros", "se ríe en los peores momentos", "huele todo antes de tocarlo",
               "no soporta el silencio", "lleva un amuleto que dice no creer", "dibuja en cualquier papel",
               "pide perdón por todo", "nunca dice su edad", "apuesta por cualquier cosa", "se aprende los nombres de todos",
               "habla con los animales", "colecciona secretos ajenos en un cuaderno", "se muerde las uñas cuando piensa",
               "siempre llega antes que nadie", "cambia de tema si le preguntan por su familia", "regala consejos que nadie pide",
               "va descalzo siempre que puede", "guarda las cartas sin abrir", "repara cosas que no están rotas",
               "nunca termina una comida", "colecciona palabras raras", "mira el cielo antes de decidir"]


# cómo habla: registro y ritmo, claros (sin tics ni metáforas: daban diálogos sin sentido, partida de Nora, 7 dic)
SPEECH_SEEDS = ["frases cortas y secas", "habla mucho y deprisa", "formal y educado", "llano y directo", "tacos sueltos",
                "bromista", "habla poco", "pregunta mucho", "cariñoso", "seco con los extraños", "habla despacio",
                "manda más que pide", "se disculpa a menudo", "va al grano", "le cuesta decir lo que siente",
                "tono de calle", "ceremonioso", "nervioso, se atropella"]


SECRET_SEEDS = ["lo que todos creen un accidente fue planeado", "dos bandos enfrentados comparten un origen",
                "el lugar se levantó sobre algo que no debía despertarse", "alguien respetado no es quien dice ser",
                "lo que protege a todos es también lo que los amenaza", "un desaparecido nunca se fue",
                "un pacto antiguo que nadie recuerda sigue vigente", "quien intenta arreglar la amenaza la provocó",
                "la cura es peor que el mal", "lo que se busca nunca existió", "un testigo lo vio todo y nadie le pregunta",
                "la historia oficial se escribió al revés", "un muerto sigue moviendo los hilos",
                "el enemigo intenta evitar algo peor", "alguien cercano al protagonista ya estaba metido en esto",
                "la ley que todos cumplen se hizo para tapar un crimen", "dos personas son en realidad la misma",
                "el lugar está cambiando y solo los niños lo notan", "el tesoro es una persona"]


THREAT_SEEDS = ["una tormenta", "una visita importante", "una ley nueva", "un regreso", "una elección", "una inspección",
                "el deshielo", "un aniversario", "un juicio", "el fin de una tregua", "un eclipse", "la llegada de un ejército",
                "un rumor que crece", "un incendio que avanza", "la marea más alta en cien años", "una expedición que vuelve",
                "un nombramiento", "un secreto a punto de publicarse", "una rebelión", "una puerta sellada que se abre",
                "un heredero que llega", "una cacería", "un invierno adelantado", "una carta que alguien va a leer en público"]


ODD_SEEDS = ["un objeto que aparece donde no estaba", "alguien que te saluda por un nombre que no es el tuyo",
             "un animal que te sigue", "una carta con tu letra", "un lugar que recuerdas sin haber estado",
             "una luz encendida en una casa vacía", "una canción que solo oyes tú", "relojes parados a la misma hora",
             "huellas que acaban de golpe", "un desconocido que sabe algo de tu pasado", "un mensaje escrito al revés",
             "alguien que lleva tu misma prenda", "una puerta que antes no estaba"]


CLOSING_SEEDS = ["una pregunta directa al protagonista", "una confesión a medias", "un objeto que cambia de manos",
                 "una decisión urgente", "una mirada que dice demasiado", "una noticia a medias", "un silencio incómodo",
                 "una oferta", "una amenaza velada", "alguien que se marcha", "una herida que se nota ahora",
                 "una broma que deja de serlo", "una promesa que alguien pide", "un gesto amable que desarma"]


ENDING_SEEDS = ["agridulce: se gana, pero algo se pierde", "a un precio que se pagará después",
                "una victoria que cambia a quien la logra", "una derrota que abre otra puerta",
                "un final abierto con una decisión tomada", "la paz, pero no para todos", "un reencuentro",
                "una despedida", "el secreto sale a la luz y lo reordena todo", "cálido y merecido"]


def ideas(pool: list[str], n: int, rng=random) -> str:
    """Unas pocas de la bolsa, como inspiración: «a, b o c (o lo que quieras)»."""
    return _sample(pool, n, rng) + " (solo ideas: varíalas, mézclalas o inventa otras)"


FEELING_SEEDS = ["miedo", "rencor", "lealtad", "deuda", "envidia", "admiración", "culpa", "gratitud", "sospecha",
                 "orgullo", "lástima", "respeto", "celos", "esperanza", "ternura", "desprecio"]


# Ideas para las tres frases del protagonista (el dado ⚄ de «Tu personaje»): salían siempre las mismas (Miguel
# pidió agrandarlas). Sirven para cualquier ambientación y son SOLO inspiración: la IA las adapta al mundo y a la carta
DEFINER_SEEDS = {  # contexto general del protagonista, no ganchos de trama (Miguel, 6 dic)
    "eres": [
        "pescador o pescadora", "trabajas en una posada", "eres herrero o herrera", "curas a la gente del barrio",
        "llevas el correo o los recados", "estudias para un oficio", "trabajas en el campo", "eres cocinero o cocinera",
        "vendes en el mercado", "eres soldado o guardia", "enseñas a niños", "arreglas máquinas o herramientas",
        "eres marinero o marinera", "trabajas en una biblioteca o un archivo", "cuidas animales", "eres artesano o artesana",
        "llevas un pequeño negocio familiar", "eres músico o música", "trabajas en el puerto", "eres carpintero o carpintera",
        "haces de guía por la zona", "trabajas de lo que salga", "eres aprendiz de alguien con oficio",
        "eres comerciante de viaje", "trabajas en una mina o una fábrica", "eres escribano o escribana",
    ],
    # «Lo que te pesa» sale de una bolsa universal, sin atarse al mundo (Miguel, 7 dic): lo que te pesa vale en cualquier
    # historia; solo «Lo que eres» se adapta a la ambientación
    "pesa": [
        "dejaste una deuda sin pagar", "perdiste a alguien y nunca supiste qué le pasó", "rompiste una promesa importante",
        "te fuiste de casa tras una pelea", "te criaron tus abuelos", "llegaste de lejos hace años", "creciste en la calle",
        "tu familia lo perdió todo hace tiempo", "te casaste joven y enviudaste", "cuidaste de un familiar enfermo",
        "fallaste a alguien que confiaba en ti", "te echaron de tu primer trabajo", "un hermano o hermana se marchó sin despedirse",
        "alguien te salvó la vida y no pudiste agradecérselo", "dejaste atrás a un amor", "siempre has sido la sombra de alguien",
        "te acusaron de algo que no hiciste", "abandonaste un sueño para sacar adelante a los tuyos",
        "vienes de una familia con mala fama", "perdiste a tu mejor amigo por una tontería", "has vivido siempre con poco",
        "aprendiste el oficio de tu madre o tu padre", "volviste hace poco a tu tierra", "trabajas desde muy joven",
        "nadie esperaba nada de ti", "le debes un favor grande a alguien", "tu padre o tu madre se fue cuando eras pequeño",
    ],
    # «Lo que buscas» (Paloma, PLAN 3.2: tu deseo; el narrador lo pone a prueba con tentaciones): algo concreto que
    # se puede conseguir o perder, para cualquier historia
    "busca": [
        "pagar la deuda de tu familia", "encontrar a tu hermano", "que tu taller sea el mejor del pueblo",
        "volver a casa", "limpiar tu nombre", "ganarte un sitio en el gremio", "comprar tu libertad",
        "saber qué le pasó a tu padre", "que te perdone alguien", "salir de este lugar", "proteger a los tuyos",
        "ver el mar por primera vez", "recuperar lo que te quitaron", "casarte con quien quieres", "ser respetado",
        "abrir tu propio negocio", "cumplir la promesa que hiciste", "olvidar a alguien", "tener una casa propia",
        "ganar el concurso del pueblo", "aprender el oficio de tu maestra",
    ],
}

# «Lo que eres» no es solo el oficio (Miguel, 7 dic; el pasado ya va en «Lo que te pesa»): el dado sortea un tipo y da ideas de él.
# Como siempre, inspiración: la IA lo adapta al mundo y al género, puede variarlo o mezclarlo con el oficio
EGO_KINDS = {"oficio": "tu oficio", "familia": "tu lugar en la familia o en el pueblo", "fama": "tu fama",
             "vinculo": "un vínculo", "rasgo": "un rasgo que te define"}  # el pasado va en «Lo que te pesa»

# Cada tono trae SUS ideas (Miguel, 7 dic: «creen que eres gafe» encaja en acogedor, no en drama; el pasado
# tampoco es el mismo): para cada tipo de «Lo que eres» (salvo el oficio, que es universal y solo suma alguno del
# tono) y para «Lo que te pesa». «neutro» es un poco de todo. Siempre inspiración
DEFINER_TONES = {
    "neutro": {
        "regla": "",
        "oficio": [],
        "familia": ["la hija del alcalde", "el hermano pequeño de una familia numerosa", "la forastera recién llegada",
                    "el heredero de la casa más vieja del lugar", "la nieta de la curandera", "el vecino de toda la vida",
                    "la mayor de cinco hermanos", "el sobrino del dueño de la posada"],
        "fama": ["la que sabe guardar un secreto", "el que arregla cualquier cosa", "la que siempre dice lo que piensa",
                 "el que se mete en todos los líos", "la que todos buscan cuando hay un problema", "el más rápido del barrio",
                 "la que tiene mano con los animales", "el que nadie se toma en serio"],
        "vinculo": ["la prometida de alguien importante", "el aprendiz de un maestro desaparecido", "la mejor amiga de quien manda",
                    "el hermano gemelo de alguien famoso", "la socia de un negocio a medias", "el criado de una familia rica",
                    "la ahijada de una vieja leyenda", "el confidente de medio pueblo"],
        "rasgo": ["el que no sabe mentir", "la que oye cosas que nadie oye", "el que nunca olvida una cara",
                  "la que lee a la gente con mirarla", "el que habla con todo el mundo", "la que nunca pide ayuda",
                  "la que no soporta una injusticia", "la que siempre tiene un plan"],
        "pesa": [],
    },
    "amable": {
        "regla": "tono amable: frases cálidas y cercanas, con cariño o humor; lo que pesa, sin tragedia",
        "oficio": ["la que hace el mejor pan del pueblo", "el que cuida el jardín de todos", "el que enseña a leer a los niños"],
        "familia": ["la tía favorita de todos los sobrinos", "el nieto que siempre visita a la abuela", "la recién llegada que ya conoce a todo el mundo",
                    "el benjamín mimado de la familia", "la vecina que riega las plantas de medio barrio", "el hijo del panadero"],
        "fama": ["el que todos creen gafe", "la que nunca pierde una apuesta", "el peor cocinero del pueblo y el más entusiasta",
                 "la que cuenta las mejores historias", "el que siempre llega tarde", "la que se sabe todos los cotilleos"],
        "vinculo": ["la inseparable de una perra vieja y gruñona", "el ahijado del dueño de la posada", "la mejor amiga de la maestra",
                    "el que cuida del jardín de una anciana", "la hermana de un aventurero famoso", "el compañero de juegos de la hija del molinero"],
        "rasgo": ["el que siempre tiene hambre", "la que se pierde en cualquier sitio", "el que cuenta mal todos los chistes",
                  "la que habla con los animales", "el que no sabe decir que no", "la que colecciona cosas inútiles"],
        "pesa": ["se te murió el gato que te acompañó media vida", "te mudaste y aún echas de menos tu casa",
                 "no has vuelto a hablar con tu mejor amiga", "suspendiste el examen de tu oficio", "le debes un favor al tendero",
                 "rompiste el jarrón favorito de tu abuela", "perdiste la carrera del pueblo por un tropiezo", "tu primer amor se casó con otro",
                 "nunca terminaste aquella carta", "tu hermano mayor siempre fue el listo"],
    },
    "drama": {
        "regla": "tono de drama: algo real en juego, emociones claras, sin truculencia",
        "oficio": ["el que carga con el negocio de su padre enfermo", "la que trabaja dos turnos para pagar la casa"],
        "familia": ["la hija mayor que sostiene a la familia", "el hijo que nunca estuvo a la altura del padre",
                    "la forastera a la que el pueblo no acaba de aceptar", "el heredero de una familia en apuros",
                    "la hermana de alguien que se fue a la guerra", "el hijo adoptivo de quien manda"],
        "fama": ["la que dio la cara por todos y lo pagó", "el que todos creen culpable de algo", "la que nunca se rinde",
                 "el que traicionó a los suyos, según dicen", "la mejor en lo suyo, y lo sabe", "el que siempre cumple su palabra"],
        "vinculo": ["la prometida de alguien que no ama", "el aprendiz de un maestro desaparecido", "la que cuida de un hermano enfermo",
                    "el mejor amigo de quien le traicionó", "la socia de un negocio que se hunde", "el testigo de algo que nadie cree"],
        "rasgo": ["el que no sabe mentir", "la que no soporta una injusticia", "el que nunca pide ayuda",
                  "la que siempre carga con la culpa", "el que no perdona", "la que se mete en medio para proteger a otros"],
        "pesa": ["tu decisión costó un empleo a alguien", "elegiste entre dos personas y perdiste a una", "te marchaste cuando más te necesitaban",
                 "un error tuyo hirió a quien querías", "dejaste una deuda sin pagar", "te acusaron de algo que no hiciste",
                 "rompiste una promesa importante", "te fuiste de casa tras una pelea", "fallaste a alguien que confiaba en ti",
                 "tu familia lo perdió todo"],
    },
    "melancolico": {
        "regla": "tono melancólico: nostalgia, lo que se fue y lo que pudo ser, con ternura",
        "oficio": ["el último farero de la costa", "la que repara relojes que ya nadie usa"],
        "familia": ["el último que recuerda cómo era el pueblo", "la única que se quedó cuando todos se fueron",
                    "el hijo que volvió demasiado tarde", "la viuda joven del barrio", "el que heredó una casa vacía", "la hermana que nadie visita"],
        "fama": ["la que todos recuerdan de niña", "el que antes cantaba en las fiestas", "la que nunca habla de sí misma",
                 "el que siempre está mirando el mar", "la que guarda lo que otros tiran", "el que fue alguien hace años"],
        "vinculo": ["la que guarda las cartas de alguien que ya no está", "el amigo de la infancia de alguien que se fue",
                    "la que cuida de un anciano que lo olvida todo", "el que espera un barco que no vuelve",
                    "la hija de un padre que nunca conoció", "el que comparte casa con los recuerdos de su madre"],
        "rasgo": ["el que nunca olvida una cara", "la que colecciona fotos de desconocidos", "el que tararea canciones viejas",
                  "la que siempre llega a despedirse", "el que guarda silencio cuando más importa", "la que escribe un diario"],
        "pesa": ["un amor que dejaste ir", "la casa de tu infancia ya no existe", "no llegaste a despedirte de tu madre",
                 "los amigos de antes se fueron yendo", "perdiste a alguien y nunca supiste qué le pasó", "dejaste atrás a un amor",
                 "abandonaste un sueño por los tuyos", "un hermano se marchó sin despedirse", "nunca dijiste lo que sentías", "te quedaste cuando todos se fueron"],
    },
    "oscuro": {
        "regla": "tono oscuro: lo duro se nombra sin rodeos, culpas y heridas reales, sin regodearse",
        "oficio": ["el que hace los trabajos que nadie quiere", "la que entierra a los muertos del barrio"],
        "familia": ["la superviviente de una familia que ya no existe", "el hijo del verdugo", "la que vendieron de niña",
                    "el bastardo de alguien poderoso", "la última de un linaje maldito", "el hermano que sobrevivió"],
        "fama": ["la que no se detiene ante nada", "el que todos temen", "la que sabe dónde están enterrados los cuerpos",
                 "el que nunca falla un encargo", "la que sobrevivió a lo que mató a otros", "el que ya no siente nada, dicen"],
        "vinculo": ["la mano derecha de alguien peligroso", "el que debe la vida a quien no debería",
                    "la que protege a un niño que no es suyo", "el último amigo de un condenado", "la prometida de un muerto",
                    "el que sabe lo que hizo su padre"],
        "rasgo": ["el que no duerme", "la que nunca se sienta de espaldas a una puerta", "el que no tiene miedo a morir",
                  "la que no perdona nunca", "el que miente por costumbre", "la que no llora"],
        "pesa": ["sobreviviste cuando otros no", "hiciste algo de lo que no puedes hablar", "te vendieron de niño",
                 "dejaste morir a alguien por miedo", "le debes la vida a quien no debes", "creciste en la calle",
                 "te traicionó quien más querías", "mataste a alguien", "perdiste a toda tu familia", "huiste y dejaste a otros atrás"],
    },
}


# Ideas y estructuras propias de cada ambientación (Miguel: «ideas y estructuras narrativas limitadas a la
# ambientación»). Las de SEEDS van por tono y valen para cualquier mundo; estas solo salen en la suya, para que la
# historia se sienta de ese mundo. Como todas las bolsas: inspiración, la IA puede variarlas o inventar otras.
# Clave: palabra que se busca en la ambientación elegida (en minúsculas).
SETTING_SEEDS = {
    "fantas": {
        "momentos": ["un pacto o una magia antigua se rompe y cobra su precio", "el reino vecino o una criatura poderosa toma partido"],
        "ideas": ["un pacto antiguo que alguien quiere romper", "una magia que cobra un precio a quien la usa",
                  "un linaje que guarda un poder que no pidió", "una frontera con un reino vecino que cambia cada noche",
                  "una orden de guardianes que ya no recuerda qué guarda", "un objeto sagrado robado del templo",
                  "una criatura que pide algo a cambio de ayudar", "un hechizo que salió mal hace generaciones",
                  "un juramento antiguo que todos interpretan distinto", "un mapa de un lugar que no debería existir",
                  "un mago que ha perdido su nombre", "una ruina que despierta con la luna"],
        "estructuras": ["el viaje de ida y vuelta: salir de casa, cambiar fuera y volver distinto",
                        "la búsqueda de un objeto que, al final, no era lo que importaba",
                        "el aprendiz que debe ocupar el lugar del maestro caído",
                        "la alianza imposible entre enemigos ante algo peor"]},
    "ciencia ficci": {
        "momentos": ["la tecnología en la que todos confían falla o se vuelve en contra", "llega un mensaje o una señal que cambia lo que se sabía"],
        "ideas": ["una nave que lleva siglos viajando y nadie recuerda el destino", "una colonia que pierde el contacto",
                  "una inteligencia artificial que pide derechos", "un experimento que se ha escapado del laboratorio",
                  "una señal de origen desconocido", "clones que descubren lo que son",
                  "un planeta que no es lo que dicen los informes", "una tecnología que permite borrar recuerdos",
                  "una estación al borde de un agujero negro", "un primer contacto que sale mal",
                  "una corporación dueña de un mundo entero", "un tripulante que no aparece en ningún registro"],
        "estructuras": ["el misterio a bordo: algo va mal y nadie puede salir",
                        "el primer contacto: entender al otro antes de que sea tarde",
                        "la verdad oculta del sistema: descubrir qué es real",
                        "la carrera contra un reloj físico (oxígeno, órbita, energía)"]},
    "cuento": {
        "momentos": ["se rompe una prohibición y llega su castigo", "un deseo concedido muestra su cara oculta"],
        "ideas": ["una promesa hecha a un ser del bosque", "tres pruebas que el héroe no entiende",
                  "una casa que cambia de sitio cada noche", "un animal que habla y miente",
                  "una maldición que solo un beso, un nombre o una lágrima rompe", "una madrastra o un rey con razones propias",
                  "un regalo que trae desgracia", "un camino que no se debe abandonar",
                  "una puerta que no se debe abrir", "un ser que roba voces, sombras o nombres",
                  "un deseo concedido al pie de la letra", "un pueblo dormido desde hace cien años"],
        "estructuras": ["la regla de tres: tres intentos, tres hermanos, tres noches",
                        "la prohibición rota y su precio",
                        "el humilde que vence por astucia o bondad, no por fuerza",
                        "el viaje al otro mundo y la vuelta con algo (o sin algo)"]},
    "postapocal": {
        "momentos": ["el refugio cae o deja de ser seguro", "aparece algo del mundo de antes que lo cambia todo"],
        "ideas": ["un refugio que acepta a todos… con condiciones", "agua limpia en un lugar que nadie controla",
                  "una radio que emite desde una ciudad muerta", "un grupo que reconstruye las viejas leyes",
                  "una semilla, una medicina o un libro que vale más que el oro", "un mapa hacia un lugar sin la plaga",
                  "una tormenta que borra caminos", "una caravana que comercia con todo",
                  "alguien que recuerda cómo era el mundo antes", "un búnker que nadie ha abierto",
                  "una tribu que adora restos de la vieja tecnología", "un niño nacido después del fin"],
        "estructuras": ["la travesía por tierra hostil hasta un lugar prometido",
                        "defender un refugio de quienes lo quieren",
                        "la comunidad que debe decidir qué clase de mundo reconstruye",
                        "descubrir qué causó el fin y si puede repetirse"]},
    "cyberpunk": {
        "momentos": ["el golpe o el encargo sale mal y te conviertes en el objetivo", "la corporación mueve ficha y compra, borra o silencia a alguien"],
        "ideas": ["un implante que guarda un recuerdo que no es tuyo", "una megacorporación que compra un barrio entero",
                  "un dato que vale una vida", "una IA que se esconde en la red de la ciudad",
                  "un trabajo fácil que no lo es", "una identidad digital robada",
                  "una clínica ilegal de implantes", "una red de mensajeros que nadie rastrea",
                  "un policía corrupto con deudas", "un virus que apaga a los mejorados",
                  "un edificio con plantas que no salen en los planos", "una estrella de la pantalla que quiere desaparecer"],
        "estructuras": ["el golpe: reunir al equipo, entrar, que todo se tuerza, salir",
                        "el encargo que te convierte en el objetivo",
                        "seguir el rastro de un dato hasta quien lo creó",
                        "elegir entre la corporación que te paga y la gente que te importa"]},
    "histór": {
        "momentos": ["un acontecimiento de la época (una guerra, una muerte real, un edicto) lo trastoca todo", "un documento o una carta cambia quién manda"],
        "ideas": ["una carta que podría cambiar una sucesión", "un juicio público con el pueblo dividido",
                  "una expedición que vuelve con uno menos", "un secreto de familia en tiempos de guerra",
                  "un oficio prohibido que se ejerce a escondidas", "una epidemia que llega por el puerto",
                  "un noble arruinado que lo apuesta todo", "una conspiración en la corte",
                  "un barco que llega con noticias de lejos", "un pueblo que cambia de bando",
                  "un retrato que esconde algo", "una costumbre del lugar que se rompe por primera vez"],
        "estructuras": ["la intriga: saber quién está con quién antes de que estalle",
                        "el gran acontecimiento histórico visto desde abajo",
                        "el ascenso (o la caída) de una familia",
                        "el viaje con un mensaje que debe llegar a tiempo"]},
    "urbana": {
        "momentos": ["algo se hace público (un vídeo, una noticia, un rumor) y ya no hay vuelta atrás", "alguien del barrio desaparece o cae"],
        "ideas": ["un piso heredado con una habitación cerrada", "un mensaje equivocado en el móvil",
                  "un vecino que desaparece sin llevarse nada", "un trabajo nocturno en un sitio raro",
                  "una grabación que alguien quiere borrar", "un local de barrio que van a cerrar",
                  "una app que sabe demasiado", "un antiguo amigo que vuelve con problemas",
                  "un accidente que nadie denuncia", "un edificio en obras con algo dentro",
                  "una familia con una tradición que nadie explica", "una noche en la que todo cierra antes"],
        "estructuras": ["un día (o una noche) que lo cambia todo",
                        "la investigación de barrio: preguntar, molestar, descubrir",
                        "el pasado que vuelve y obliga a elegir",
                        "varias vidas que se cruzan por un mismo suceso"]},
    "rural": {
        "momentos": ["la verdad que todo el pueblo calla sale a la luz", "el pueblo se queda aislado (nieve, riada, incendio) con el problema dentro"],
        "ideas": ["una tierra que dos familias reclaman", "un forastero que se queda más de la cuenta",
                  "una cosecha que se pierde por algo que no es el tiempo", "una fiesta del santo que se suspende",
                  "un pozo, un molino o una ermita con historia", "alguien que vuelve al pueblo tras años fuera",
                  "un camino cortado por la nieve o la riada", "una herencia que divide a los hermanos",
                  "un animal que aparece muerto cada luna", "el último maestro, médico o cura del pueblo",
                  "una mina o una presa que lo cambiaría todo", "un secreto que todo el pueblo calla"],
        "estructuras": ["el que llega de fuera y remueve lo que estaba quieto",
                        "el pueblo aislado unos días con un problema dentro",
                        "la vieja rencilla entre familias que estalla",
                        "irse o quedarse: el pueblo contra la ciudad"]},
    "instituto": {
        "momentos": ["un secreto del grupo se hace público delante de todos", "una expulsión, una pelea o una votación lo cambia todo"],
        "ideas": ["un examen robado", "un club con una regla secreta", "un profesor que sabe algo de tu familia",
                  "una fiesta de la que nadie habla después", "un rumor que se hace viral",
                  "una plaza en un viaje, un equipo o una beca", "un diario encontrado en una taquilla",
                  "una amistad rota por una mentira", "un alumno nuevo que no encaja en ninguna historia",
                  "una apuesta que se va de las manos", "un aula que nadie usa", "una elección de delegados sucia"],
        "estructuras": ["un curso en tres trimestres: llegar, complicarse, decidir",
                        "el secreto del grupo que amenaza con salir",
                        "la competición (deporte, concurso, beca) con todo en juego",
                        "encontrar tu sitio entre grupos que no te aceptan"]},
    "guerra": {
        "momentos": ["llega una orden imposible de cumplir sin traicionar a alguien", "el frente se mueve y el lugar seguro deja de serlo"],
        "ideas": ["una línea del frente que se mueve cada noche", "un prisionero que sabe algo",
                  "una orden que no se puede cumplir sin traicionar a alguien", "un pueblo entre dos ejércitos",
                  "un desertor que pide refugio", "una carta que llega tarde",
                  "un médico de campaña sin medicinas", "un puente que hay que volar… o salvar",
                  "una tregua de una sola noche", "un oficial que juega a dos bandos",
                  "unos civiles que esconden a alguien", "un mensaje que debe cruzar las líneas"],
        "estructuras": ["la misión tras las líneas enemigas",
                        "el asedio: resistir mientras dentro todo se rompe",
                        "la unidad pequeña donde cada pérdida pesa",
                        "la guerra vista por quien no la eligió"]},
}


# El plazo de cada misión, puesto por Python al empezarla (si se esperaba a que lo dijera la narración, en las pruebas
# no llegaba ninguno). El narrador lo cuenta: quién lo pone o cómo se sabe
DEADLINE_SEEDS = ["antes de que anochezca", "antes del amanecer", "antes de que acabe el día", "antes de mañana a mediodía",
                  "antes de que vuelva quien se fue", "antes de que se corra la voz", "antes de que cierren las puertas",
                  "antes de la reunión de esta tarde", "antes de que cambie el tiempo", "en dos días como mucho"]
