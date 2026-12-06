"""Tipos de cada trama (Miguel, 6 dic: «revisa los tipos de historia de cada trama»). Antes cada trama era una sola
plantilla (plots.PLOTS) y todos los misterios, por ejemplo, seguían el mismo arco. Ahora la trama principal de cada
mundo tiene un tipo, que cambia lo que ya pasa, lo que se avecina, el giro, la revelación, el clímax, la tensión y la
actitud de los demás. El romance tiene los suyos en romance.py.

- Sin botones: el tipo sale de lo que el jugador escribe en «¿De qué va tu historia?» y, si no se ve ninguno, se
  sortea. Se guarda en historia.md («Tipo de trama») y se ve en «Estructura de la historia». Cada mundo, uno nuevo.
- Todo es guía para la IA, no una jaula. Sin fiestas ni festivales (Miguel: salían demasiado).
- {acecho} y {adversario} se rellenan en los pasos (plots.fill); vigente, acecho, tension y actitud van sin huecos.
"""
import random

FIELDS = ("vigente", "acecho", "giro", "revelacion", "climax", "tension", "actitud")

TYPES = {
    "aventura": {
        "busqueda": {
            "nombre": "La búsqueda",
            "palabras": ("buscar", "busca", "tesoro", "reliquia", "encontrar", "objeto perdido", "mapa"),
            "vigente": "algo valioso se perdió o está escondido, y sin ello las cosas van a peor",
            "acecho": "otros también lo buscan y están más cerca",
            "giro": "Alguien se adelanta: {acecho} Lo que buscas cambia de manos o resulta no estar donde creías.",
            "revelacion": ("Lo que de verdad es", "Lo que buscas no es lo que creías: cuesta más, sirve para otra "
                                                  "cosa, o {adversario} lo quiere por una razón peor."),
            "climax": "Llegar a ello antes que nadie y decidir qué hacer con ello, con un precio.",
            "tension": "una pista falsa, un rival que se adelanta, un camino que se cierra",
            "actitud": "piden su parte, venden pistas o te siguen de lejos; pocos ayudan gratis",
        },
        "rescate": {
            "nombre": "El rescate",
            "palabras": ("rescat", "salvar a", "secuestr", "prisioner", "liberar", "cautiv"),
            "vigente": "alguien que importa está retenido, perdido o en peligro",
            "acecho": "el momento en que ya no se le pueda salvar",
            "giro": "Se acaba el tiempo: {acecho} Trasladan a quien buscas, o el plan de rescate se descubre.",
            "revelacion": ("Por qué se lo llevaron", "Sale a la luz por qué está ahí de verdad: quizá no quiere "
                                                     "volver, o {adversario} lo usa de cebo."),
            "climax": "Sacarle de allí, sabiendo que no todos salen, o que algo se queda atrás.",
            "tension": "el tiempo corre, una pista de su paradero, alguien que sabe y no habla",
            "actitud": "unos temen meterse, otros ayudan por quien está retenido; alguien lo vendería",
        },
        "expedicion": {
            "nombre": "La expedición",
            "palabras": ("expedici", "explorar", "desconocid", "viaje", "travesía", "más allá", "mapa en blanco"),
            "vigente": "hay un lugar al que nadie ha llegado (o del que nadie volvió) y algo obliga a ir",
            "acecho": "lo que espera allí, que no es lo que dicen las historias",
            "giro": "El lugar responde: {acecho} El camino de vuelta se cierra y el grupo se rompe.",
            "revelacion": ("Por qué nadie volvió", "Se descubre qué pasó con los que fueron antes, y qué papel tuvo "
                                                   "{adversario}."),
            "climax": "Llegar al corazón del lugar y elegir qué traerse (o qué dejar), con un precio.",
            "tension": "el terreno, las provisiones que menguan, el grupo que duda, algo que os sigue",
            "actitud": "admiran o temen el viaje; dan consejos, provisiones o razones para no ir",
        },
        "defensa": {
            "nombre": "La defensa",
            "palabras": ("defender", "proteger", "asedio", "resistir", "invasi", "aguantar"),
            "vigente": "un lugar o una gente que importa está en peligro y no puede huir",
            "acecho": "el ataque o la llegada que se espera, cada vez más cerca",
            "giro": "Llega antes de tiempo: {acecho} Las defensas fallan y hay que improvisar.",
            "revelacion": ("El enemigo dentro", "Alguien de dentro ayuda a los de fuera, o {adversario} quiere el "
                                                "lugar por algo que nadie sabía."),
            "climax": "Aguantar el golpe final, sabiendo que no todo se puede salvar.",
            "tension": "preparativos que fallan, ánimo que se rompe, señales del ataque que viene",
            "actitud": "unos quieren huir, otros luchar; todos te piden algo y te culpan si falla",
        },
        "huida": {
            "nombre": "La huida",
            "palabras": ("huir", "huida", "escapar", "perseguid", "fugitiv", "exilio"),
            "vigente": "tienes que irte de donde estás: te buscan, te expulsan o quedarte es morir",
            "acecho": "quien te persigue, que cada vez está más cerca",
            "giro": "Te alcanzan: {acecho} Pierdes el refugio y a alguien que te ayudaba.",
            "revelacion": ("Por qué te buscan", "Sale a la luz por qué te persiguen de verdad: llevas algo, sabes "
                                                "algo o eres algo que {adversario} necesita."),
            "climax": "Llegar a un lugar seguro o plantar cara a quien te persigue, con un precio.",
            "tension": "un rastro que dejas, alguien que te reconoce, un control, un refugio que no lo es",
            "actitud": "desconfían de quien huye; algunos esconden, otros cobran o delatan",
        },
    },
    "misterio": {
        "quien": {
            "nombre": "¿Quién lo hizo?",
            "palabras": ("asesin", "muert", "crimen", "quién lo hizo", "culpable", "cadáver"),
            "vigente": "alguien ha muerto o ha sido atacado, y el culpable sigue entre la gente",
            "acecho": "el culpable volverá a actuar o culpará a otro",
            "giro": "Otra víctima o un falso culpable: {acecho} El sospechoso evidente queda descartado.",
            "revelacion": ("Nada es lo que parecía", "Una pista clave era falsa o alguien de confianza mentía: se "
                                                     "intuye la verdadera cara de {adversario}."),
            "climax": "Exponer la verdad ante el culpable y aguantar su reacción, con un precio.",
            "tension": "una coartada que no cuadra, un testigo que miente, alguien que te vigila",
            "actitud": "todos tienen algo que ocultar; responden a medias y se acusan entre ellos",
        },
        "desaparicion": {
            "nombre": "La desaparición",
            "palabras": ("desapareci", "desaparec", "perdid", "no volvió", "paradero", "se esfumó"),
            "vigente": "alguien ha desaparecido sin dejar rastro y nadie sabe o dice adónde fue",
            "acecho": "si no se le encuentra pronto, será tarde o desaparecerá otro",
            "giro": "Una nueva ausencia: {acecho} El rastro cambia de sentido.",
            "revelacion": ("Quiso irse", "Se descubre que quien desapareció huía de algo, o de alguien: quizá de "
                                         "{adversario}."),
            "climax": "Encontrarle y entender por qué se fue, aunque no quiera volver.",
            "tension": "una pista de su paradero, alguien que le vio, un objeto suyo donde no debería estar",
            "actitud": "preocupados o aliviados por la ausencia; alguno sabe más y lo calla",
        },
        "robo": {
            "nombre": "El robo imposible",
            "palabras": ("robo", "robad", "ladrón", "sustra", "imposible", "cerrad", "bóveda"),
            "vigente": "algo ha desaparecido de un sitio del que no podía salir",
            "acecho": "lo robado se usará pronto, o saldrá de la ciudad para siempre",
            "giro": "Aparece otra pieza: {acecho} Lo robado no era lo importante, o hay un segundo robo.",
            "revelacion": ("Cómo se hizo", "Se descubre el truco: alguien de dentro, una entrada olvidada, o un "
                                           "plan de {adversario} más largo de lo que parecía."),
            "climax": "Desmontar el truco delante de quien lo hizo y recuperar lo robado, con un precio.",
            "tension": "una cerradura que no cuadra, un guardia que duda, alguien que gasta de más",
            "actitud": "se sienten acusados y se defienden; el dueño exige y no lo cuenta todo",
        },
        "caso_antiguo": {
            "nombre": "El caso que se reabre",
            "palabras": ("antiguo", "hace años", "reabr", "caso frío", "pasado", "nunca se resolvió"),
            "vigente": "un caso de hace años, cerrado en falso, vuelve a dar señales",
            "acecho": "quien lo cerró en falso no quiere que se reabra, y hará lo que sea",
            "giro": "El pasado se defiende: {acecho} Desaparece una prueba o calla un testigo para siempre.",
            "revelacion": ("Lo que se tapó", "Se descubre quién tapó la verdad entonces y por qué: {adversario} "
                                             "estaba más cerca de lo que parecía."),
            "climax": "Sacar a la luz lo que se tapó, sabiendo a quién arrastra.",
            "tension": "un archivo que falta, un testigo viejo que recuerda, alguien que te pide que lo dejes",
            "actitud": "no quieren remover el pasado; los mayores callan y algunos se asustan",
        },
        "inexplicable": {
            "nombre": "Lo inexplicable",
            "palabras": ("sobrenatural", "fantasma", "maldición", "inexplicable", "extraño", "embrujad"),
            "vigente": "pasan cosas que parecen imposibles y la gente ya habla de maldición",
            "acecho": "el miedo hará que alguien inocente pague, o lo imposible irá a más",
            "giro": "Lo imposible va a más: {acecho} Hasta quien no creía empieza a dudar.",
            "revelacion": ("La explicación", "Hay una explicación (o parte de ella), y {adversario} se beneficiaba "
                                             "de que pareciera imposible."),
            "climax": "Demostrar qué pasaba de verdad ante todos, aunque algo quede sin explicar.",
            "tension": "un suceso que no se explica, un rumor que crece, alguien que se aprovecha del miedo",
            "actitud": "supersticiosos o burlones; unos culpan a lo oculto, otros a ti",
        },
    },
    "terror": {
        "lugar": {
            "nombre": "El lugar maldito",
            "palabras": ("casa", "mansión", "lugar maldito", "encantad", "hospital", "hotel", "faro"),
            "vigente": "un lugar que no está bien: quien entra cambia, o no sale",
            "acecho": "lo que vive en el lugar, que despierta",
            "giro": "El lugar despierta: {acecho} Las salidas ya no llevan fuera.",
            "revelacion": ("Lo que pasó aquí", "Se descubre qué pasó en el lugar y qué papel tuvo {adversario}."),
            "climax": "Romper lo que ata al lugar o salir de él para siempre, con un precio.",
            "tension": "una puerta que estaba cerrada, un ruido arriba, algo que se ha movido",
            "actitud": "no se acercan al lugar y evitan hablar de él; alguno te pide que no vayas",
        },
        "caza": {
            "nombre": "Algo caza",
            "palabras": ("criatura", "bestia", "monstruo", "caza", "algo nos", "lobo", "depredador"),
            "vigente": "algo caza en la zona y cada noche falta alguien",
            "acecho": "la criatura, que ya conoce tu olor y tu rastro",
            "giro": "Ya te ha visto: {acecho} El refugio cae y alguien cercano es la presa.",
            "revelacion": ("Qué es", "Se descubre qué es de verdad y por qué caza aquí; {adversario} la trajo o la "
                                     "alimenta."),
            "climax": "Enfrentarte a ella en su terreno o atraerla al tuyo, con un precio.",
            "tension": "huellas, un silencio de golpe, un animal que huye, algo que se acerca",
            "actitud": "se encierran al caer la luz; desconfían de quien sale y de quien llega",
        },
        "comunidad": {
            "nombre": "La comunidad con un secreto",
            "palabras": ("pueblo", "comunidad", "secta", "ritual", "tradición", "vecinos", "aldea"),
            "vigente": "una comunidad amable con una costumbre que nadie explica",
            "acecho": "el día de la costumbre, en el que alguien será elegido",
            "giro": "Te eligen: {acecho} Los que sonreían cierran el paso.",
            "revelacion": ("La costumbre", "Se descubre de qué va de verdad la costumbre y quién la mantiene: "
                                           "{adversario}."),
            "climax": "Romper la costumbre o escapar de ella, sabiendo que el pueblo no perdona.",
            "tension": "una sonrisa de más, una puerta marcada, una conversación que se corta al verte",
            "actitud": "demasiado amables; te vigilan, te invitan y nunca contestan del todo",
        },
        "cambio": {
            "nombre": "Alguien ha cambiado",
            "palabras": ("poses", "cambiad", "no es él", "no es ella", "doble", "suplant", "dentro de"),
            "vigente": "alguien cercano ya no es quien era, aunque los demás no lo ven",
            "acecho": "lo que hay dentro de esa persona, que quiere a otros",
            "giro": "Se extiende: {acecho} Otro más cambia, y nadie te cree.",
            "revelacion": ("Qué hay dentro", "Se descubre qué ha ocupado a esa persona y cómo pasa de uno a otro; "
                                             "{adversario} lo sabía."),
            "climax": "Salvar a quien era o salvarte de él, con un precio.",
            "tension": "un gesto que no es suyo, una frase que no diría, alguien que te mira demasiado",
            "actitud": "no te creen y te miran raro; alguno empieza a ver lo mismo que tú",
        },
        "encierro": {
            "nombre": "El encierro",
            "palabras": ("encerrad", "atrapad", "aislad", "sin salida", "búnker", "barco", "nieve"),
            "vigente": "estáis encerrados con algo que no se ve, y no hay forma de salir",
            "acecho": "lo que hay dentro con vosotros, que se hace fuerte",
            "giro": "Ya no hay duda: {acecho} El grupo se rompe y alguien cae.",
            "revelacion": ("Quién lo trajo", "Se descubre que el encierro no fue casual: {adversario} sabía lo que "
                                             "había dentro."),
            "climax": "Salir o acabar con ello antes de que acabe con vosotros, con un precio.",
            "tension": "algo falta, alguien se aísla, una luz que se apaga, sospechas entre vosotros",
            "actitud": "nerviosos y desconfiados; el miedo los vuelve egoístas o heroicos",
        },
    },
    "thriller": {
        "falso_culpable": {
            "nombre": "El falso culpable",
            "palabras": ("acusad", "culpa", "inocente", "incriminad", "trampa", "me buscan"),
            "vigente": "te acusan de algo que no hiciste y todos te buscan",
            "acecho": "la prueba definitiva contra ti, que alguien está fabricando",
            "giro": "La trampa se cierra: {acecho} Tu último aliado cae o te da la espalda.",
            "revelacion": ("Por qué tú", "Se descubre por qué te eligieron a ti: viste algo, sabes algo, o "
                                         "{adversario} te debía una."),
            "climax": "Demostrar tu inocencia destapando al verdadero culpable, con un precio.",
            "tension": "tu cara en todas partes, alguien que te reconoce, una huida por poco",
            "actitud": "te miran como culpable; alguno duda y te esconde, otros te venden",
        },
        "topo": {
            "nombre": "El topo",
            "palabras": ("topo", "infiltr", "espía", "doble agente", "traidor", "encubiert"),
            "vigente": "alguien de dentro filtra secretos, y tú estás infiltrado o eres sospechoso",
            "acecho": "la próxima filtración, que costará vidas",
            "giro": "La traición: {acecho} Alguien de confianza cambia de bando o se revela.",
            "revelacion": ("Doble juego", "Se descubre el verdadero juego de {adversario}: el topo no trabajaba "
                                          "solo."),
            "climax": "Desenmascarar al topo sin que te tomen a ti por él, con un precio.",
            "tension": "una prueba de lealtad, una mentira que mantener, alguien que sospecha de ti",
            "actitud": "todos sospechan de todos; nadie habla claro y cualquiera puede delatarte",
        },
        "cuenta_atras": {
            "nombre": "La cuenta atrás",
            "palabras": ("cuenta atrás", "bomba", "plazo", "horas", "contrarreloj", "a tiempo", "atentado"),
            "vigente": "algo terrible tiene fecha y hora, y casi nadie lo sabe",
            "acecho": "el momento fijado, que se acerca sin parar",
            "giro": "El plan se adelanta: {acecho} El margen se acorta de golpe.",
            "revelacion": ("El objetivo real", "El golpe no iba contra quien creías: {adversario} apunta a algo más "
                                               "grande."),
            "climax": "Detenerlo en el último momento, con un precio.",
            "tension": "el reloj, una pista a medias, un control, alguien que llega tarde",
            "actitud": "no te creen o no quieren saberlo; cada minuto que les convences cuenta",
        },
        "chantaje": {
            "nombre": "El chantaje",
            "palabras": ("chantaj", "extorsi", "amenaz", "secreto mío", "me obligan", "deuda"),
            "vigente": "alguien te tiene cogido por un secreto o una deuda y te obliga a hacer cosas",
            "acecho": "el último encargo, el que no podrás deshacer",
            "giro": "Sube el precio: {acecho} El chantajista toca a alguien que quieres.",
            "revelacion": ("Quién mueve los hilos", "Se descubre quién está detrás del chantaje y para qué te quiere: "
                                                    "{adversario} no estaba solo."),
            "climax": "Librarte del chantaje sin que salga tu secreto, o dejar que salga, con un precio.",
            "tension": "un mensaje nuevo, una tarea sucia, alguien que casi descubre lo que haces",
            "actitud": "notan que ocultas algo; unos se preocupan, otros quieren saber qué",
        },
        "conspiracion": {
            "nombre": "La conspiración",
            "palabras": ("conspira", "poder", "gobierno", "corporaci", "élite", "complot"),
            "vigente": "una conspiración ya en marcha, que pocos conocen y llega muy arriba",
            "acecho": "el golpe que se prepara y estallará pronto si nadie lo para",
            "giro": "La traición: {acecho} Alguien de confianza cambia de bando y el plan se adelanta.",
            "revelacion": ("Hasta dónde llega", "Se descubre que la conspiración llega más arriba (o más cerca) de lo "
                                                "que creías, y el papel real de {adversario}."),
            "climax": "La carrera final contra el reloj para detener el golpe, con un precio.",
            "tension": "alguien vigila, un plan se complica, el tiempo aprieta",
            "actitud": "desconfían y miden cada palabra; cualquiera puede estar comprado",
        },
    },
    "cozy": {
        "salvar": {
            "nombre": "Salvar el lugar",
            "palabras": ("salvar", "cerrar", "negocio", "tienda", "café", "librería", "local", "biblioteca"),
            "vigente": "un sitio querido (una tienda, un café, un huerto) está a punto de cerrar",
            "acecho": "el día en que se decide si cierra",
            "giro": "Todo sale mal a la vez: {acecho} Un contratiempo detrás de otro, con humor.",
            "revelacion": ("Cambio de planes", "Quien quería cerrarlo tenía sus razones: {adversario} no era tan "
                                               "malo, o había otro plan."),
            "climax": "El día decisivo: todos arriman el hombro delante de quien decide.",
            "tension": "una cuenta que no sale, una visita inoportuna, algo que se estropea",
            "actitud": "cada cual ayuda a su manera y opina demasiado; quieren el sitio",
        },
        "recien_llegado": {
            "nombre": "Recién llegado",
            "palabras": ("llega", "nuevo en", "mudanza", "mudarse", "forastero", "empezar de cero", "recién"),
            "vigente": "acabas de llegar y no encajas: nadie te conoce y tú no conoces las costumbres",
            "acecho": "el momento de demostrar que este es tu sitio, o de irte",
            "giro": "Metes la pata delante de todos: {acecho} Parece que no vas a encajar nunca.",
            "revelacion": ("También fueron nuevos", "Resulta que {adversario} también llegó de fuera, y por eso te "
                                                    "ponía a prueba."),
            "climax": "Ganarte tu sitio con un gesto, delante de todos.",
            "tension": "una costumbre que no conoces, un malentendido, un vecino que te pone a prueba",
            "actitud": "curiosos y algo recelosos; te ponen a prueba antes de abrirte la puerta",
        },
        "concurso": {
            "nombre": "El concurso",
            "palabras": ("concurso", "competición", "premio", "reto", "torneo", "carrera", "ganar"),
            "vigente": "hay un concurso con algo que importa en juego, y tu equipo no es favorito",
            "acecho": "el día del concurso, cada vez más cerca",
            "giro": "Todo sale mal: {acecho} El ensayo es un desastre y alguien abandona.",
            "revelacion": ("El rival", "Tu rival tenía sus razones para querer ganar: {adversario} se juega más de lo "
                                       "que parecía."),
            "climax": "El concurso: se decide delante de todos, con tropiezos y mucho corazón.",
            "tension": "un ensayo que sale mal, un rival que presume, algo que falta en el último momento",
            "actitud": "apuestan, animan o pican; el pueblo entero tiene favorito",
        },
        "reforma": {
            "nombre": "Manos a la obra",
            "palabras": ("reforma", "arreglar", "casa vieja", "herencia", "restaurar", "obra", "jardín"),
            "vigente": "hay que arreglar algo viejo (una casa, un barco, un jardín) y está peor de lo que parecía",
            "acecho": "el plazo para tenerlo listo",
            "giro": "Todo se cae a la vez: {acecho} Literalmente.",
            "revelacion": ("Lo que había dentro", "Al arreglarlo aparece algo del pasado: una carta, un objeto, una "
                                                  "historia que tiene que ver con {adversario}."),
            "climax": "Terminarlo a tiempo con la ayuda de todos, aunque no quede perfecto.",
            "tension": "una gotera, una pieza que no llega, un vecino que critica cómo lo haces",
            "actitud": "dan consejos que nadie pide y prestan herramientas; alguno viene a mirar",
        },
        "reconciliar": {
            "nombre": "Hacer las paces",
            "palabras": ("pelead", "reconcil", "enfadad", "rencilla", "hacer las paces", "familia", "hermanos"),
            "vigente": "dos personas (o dos familias) llevan años sin hablarse y todo el mundo lo sufre",
            "acecho": "un día en que tendrán que estar juntos sí o sí",
            "giro": "Estalla la vieja pelea: {acecho} Delante de todos, y por una tontería.",
            "revelacion": ("Por qué empezó", "Se descubre por qué empezó la pelea de verdad, y no era lo que todos "
                                             "contaban: {adversario} lo sabía."),
            "climax": "Juntarlos y que hablen, delante de todos, con alguna lágrima.",
            "tension": "un comentario que escuece, dos que se evitan, alguien que toma partido",
            "actitud": "cada uno es de un bando; te cuentan su versión y te piden que no digas nada",
        },
    },
}


def detect(plot: str, text: str) -> str:
    """El tipo de la trama que delata lo que escribió el jugador; "" si no se ve ninguno."""
    low = f" {(text or '').lower()} "
    return next((k for k, t in TYPES.get(plot, {}).items() if any(w in low for w in t["palabras"])), "")


def choose(plot: str, setup: dict, rng=random, avoid: str = "") -> str:
    """El tipo de la trama principal de este mundo: el de «¿De qué va tu historia?» o uno al azar ("" sin tipos).
    `avoid`: el de la aventura anterior, que no se repite al azar."""
    kinds = [k for k in TYPES.get(plot, {}) if k != avoid] or list(TYPES.get(plot, {}))
    if not kinds:
        return ""
    return detect(plot, setup.get("concepto", "")) or kinds[rng.randrange(len(kinds))]


def overlay(plot: dict, plot_key: str, kind: str) -> dict:
    """La plantilla de la trama con lo de su tipo encima; igual si no hay tipo."""
    t = TYPES.get(plot_key, {}).get(kind)
    if not t:
        return plot
    return dict(plot, **{k: t[k] for k in FIELDS}, tipo=t["nombre"])


def name(plot_key: str, kind: str) -> str:
    return TYPES.get(plot_key, {}).get(kind, {}).get("nombre", "")
