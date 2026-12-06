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
              "un invento peligroso", "una profecía falsa que todos creen", "un asesinato en una familia poderosa",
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


OBJECTIVE_VERBS = ["seguir", "esconder", "intercambiar", "vigilar", "falsificar", "despertar", "sellar", "guiar",
                   "liberar", "romper", "devolver", "cruzar", "esperar", "distraer", "curar", "negociar", "espiar",
                   "reparar", "robar", "proteger", "convencer", "rescatar", "descifrar", "entregar", "encontrar"]


# Cómo se llaman los lugares: salían todos con la misma forma («El Muelle Mudo», «La Torre Quieta»…). Cada petición
# sortea unas cuantas formas, solo como ideas (Miguel: «nombres de sitios podemos alternar un poco más»)
PLACE_NAME_FORMS = [
    "un nombre propio de una o dos palabras, sin artículo", "por quien lo fundó o lo lleva («Casa Ordás», «lo de Mirela»)",
    "por lo que se hace allí («el Lavadero», «las Curtidurías»)", "un apodo de la gente («Donde Nadie Mira», «la Ratonera»)",
    "con número o dirección («Muelle 7», «calle de la Sal, 12»)", "un nombre antiguo, en otra lengua del mundo",
    "por algo que pasó allí («el Puente Quemado», «la Cuesta del Ahorcado»)", "corriente y sin adorno («el mercado viejo», «la escuela»)",
    "por un rasgo de la tierra («Tres Pozos», «Barranco Hondo»)", "un nombre oficial largo que todos acortan",
    "con nombre de santo, héroe o antepasado", "por su color o su material («la Casa Roja», «Piedras Negras»)",
]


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
               "nunca termina una comida", "se inventa refranes", "mira el cielo antes de decidir"]


SPEECH_SEEDS = ["frases cortas y secas", "refranes", "contesta con preguntas", "palabras de su oficio",
                "diminutivos para todo", "formalidad excesiva", "palabrotas ingeniosas", "silencios largos",
                "bromas a destiempo", "habla muy deprisa", "cita a su madre", "exagera todo", "susurra",
                "termina las frases de los demás", "habla de sí en tercera persona", "metáforas de cocina",
                "cuenta historias que no vienen a cuento", "promete mucho", "nunca dice que no"]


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


CLOSING_SEEDS = ["una pregunta directa al protagonista", "una confesión a medias", "algo que alguien no debería saber",
                 "un objeto que cambia de manos", "una decisión urgente", "una mirada que dice demasiado",
                 "una noticia a medias", "un silencio incómodo", "una oferta", "una amenaza velada",
                 "una pista que no encaja", "alguien que se marcha", "una herida que se nota ahora",
                 "un plazo que se acorta", "una broma que deja de serlo", "una promesa que alguien pide",
                 "un nombre que nadie esperaba oír", "un gesto amable que desarma"]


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
DEFINER_SEEDS = {
    "eres": [
        "remiendas lo que otros rompen", "llevas mensajes que no puedes leer", "cobras deudas ajenas",
        "curas sin título ni permiso", "sabes abrir lo que está cerrado", "cuentas historias por unas monedas",
        "falsificas sellos y firmas", "cuidas de los muertos antes del entierro", "guías a quien se pierde",
        "trabajas de noche cuando nadie mira", "recuerdas todo lo que oyes", "hablas cinco lenguas y ninguna bien",
        "vendes lo que otros tiran", "eres la mano derecha de alguien peor que tú", "arreglas máquinas o artefactos viejos",
        "cocinas para gente que no paga", "enseñas a niños que no quieren aprender", "encuentras cosas perdidas",
        "eres el último aprendiz de un oficio que muere", "vigilas una puerta que nadie cruza", "apuestas y casi siempre ganas",
        "negocias en nombre de otros", "notas cuando alguien miente", "tienes buena mano con los animales",
        "sobrevives a lo que mata a otros", "copias libros, archivos o datos", "pintas retratos por encargo",
        "haces de intermediario en lo turbio", "construyes con lo que encuentras", "trabajas para quien paga más",
        "duermes poco y oyes mucho", "eres bueno escondiéndote a plena vista", "cantas donde haga falta",
        "conoces los atajos de la ciudad o del bosque", "tienes un don que prefieres no usar", "llevas las cuentas de otros",
        "eres hijo o hija de alguien famoso", "te ganas la vida peleando", "inventas cosas que casi funcionan",
        "cuidas de alguien que no puede valerse",
    ],
    "pesa": [
        "dejaste a alguien atrás para salvarte", "una deuda que no puedes pagar", "una promesa rota a quien ya no está",
        "te echaron de tu casa o de tu gremio", "firmaste algo sin leerlo", "un error tuyo costó una vida",
        "mentiste una vez y la mentira creció", "no estabas cuando te necesitaron", "alguien cargó con tu culpa",
        "perdiste lo único que te dejaron", "traicionaste a tu mejor amigo", "huiste de una boda, de un juicio o de una guerra",
        "nunca supiste quiénes eran tus padres", "tu hermano o hermana te odia, con razón", "robaste algo que no debías",
        "tienes un nombre que no es el tuyo", "te creyeron muerto y no lo desmentiste", "sobreviviste cuando otros no",
        "hiciste un trato con quien no debías", "callaste algo que habría cambiado todo", "te persigue alguien de tu pasado",
        "fallaste a tu maestro o maestra", "una enfermedad o una marca que escondes", "vendiste a alguien por dinero",
        "te enamoraste de quien no debías", "rompiste una ley que creías justa", "dejaste un trabajo a medias que aún hace daño",
        "te avergüenzas de dónde vienes", "aún sueñas con lo que pasó aquella noche", "alguien murió creyendo en ti",
        "elegiste mal entre dos personas", "tu silencio protegió a un culpable", "perdiste la fe en lo que más querías",
        "te quitaron algo y no te defendiste", "le debes la vida a tu enemigo",
    ],
    "buscas": [
        "saldar una deuda antes de que te cobren", "encontrar a alguien que desapareció", "volver a casa con la cabeza alta",
        "un lugar donde nadie te conozca", "que alguien te perdone", "demostrar que no fuiste tú",
        "recuperar lo que te robaron", "aprender lo que te negaron", "proteger a alguien que no sabe que lo necesita",
        "dinero suficiente para empezar de cero", "la verdad sobre tu familia", "vengarte, aunque ya no estás seguro",
        "un nombre propio, no el de tu familia", "que tu trabajo importe", "cumplir la promesa que rompiste",
        "una cura para alguien querido", "salir de un trato que te ata", "ser libre de quien te manda",
        "terminar lo que empezó tu maestro", "que te dejen en paz", "un hogar, aunque sea pequeño",
        "ganarte el respeto de quien te despreció", "descubrir qué eres capaz de hacer", "deshacer tu mayor error",
        "encontrar a quien te salvó y no dijo su nombre", "llegar a un lugar del que solo has oído hablar",
        "una segunda oportunidad con alguien", "olvidar, o que te olviden", "entender por qué te eligieron a ti",
        "que la persona que quieres esté a salvo", "probar que tus ideas funcionan", "devolver lo que te llevaste",
        "una vida tranquila que nunca has tenido", "saber si aquello fue real",
    ],
}


# Ideas y estructuras propias de cada ambientación (Miguel: «ideas y estructuras narrativas limitadas a la
# ambientación»). Las de SEEDS van por tono y valen para cualquier mundo; estas solo salen en la suya, para que la
# historia se sienta de ese mundo. Como todas las bolsas: inspiración, la IA puede variarlas o inventar otras.
# Clave: palabra que se busca en la ambientación elegida (en minúsculas).
SETTING_SEEDS = {
    "fantas": {
        "ideas": ["un pacto antiguo que alguien quiere romper", "una magia que cobra un precio a quien la usa",
                  "un linaje que guarda un poder que no pidió", "una frontera con un reino vecino que cambia cada noche",
                  "una orden de guardianes que ya no recuerda qué guarda", "un objeto sagrado robado del templo",
                  "una criatura que pide algo a cambio de ayudar", "un hechizo que salió mal hace generaciones",
                  "una profecía que todos interpretan distinto", "un mapa de un lugar que no debería existir",
                  "un mago que ha perdido su nombre", "una ruina que despierta con la luna"],
        "estructuras": ["el viaje de ida y vuelta: salir de casa, cambiar fuera y volver distinto",
                        "la búsqueda de un objeto que, al final, no era lo que importaba",
                        "el aprendiz que debe ocupar el lugar del maestro caído",
                        "la alianza imposible entre enemigos ante algo peor"]},
    "ciencia ficci": {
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
