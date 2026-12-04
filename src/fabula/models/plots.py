"""Las tramas: qué mueve la historia según su género. El esqueleto de la aventura es siempre el mismo (lo que ya
está, lo que se avecina, tres rostros, el objetivo, tres escenas, el giro y el clímax); cada trama lo rellena con
su vocabulario. Las claves del JSON del mundo no cambian (amenaza_vigente, rostro_aprovecha…): solo los textos.

- Solo los géneros de trama tienen plantilla (Romance, Misterio…); los de ambientación (Fantasía, Ciencia ficción,
  Histórica…) ya los cubren la escala y la fantasía (world.py). Si no se marca ninguno de trama: Aventura.
- El orden lo da el jugador al marcarlos: la primera trama es el esqueleto; la segunda pone un hilo en cada escena;
  la tercera, solo en el giro y el clímax.
- Entre escena y escena, la carta del paso decide qué pasa por el camino: su palo, el tipo de suceso; del derecho,
  a favor; invertida, en contra. En las pruebas, el palo de la aptitud elige cómo es el fallo.
- La trama se calcula una vez, al crear el mundo, y se guarda en historia.md («Trama: romance, misterio»): así una
  partida no cambia de estructura a mitad. Las partidas de antes, sin esa línea, siguen como Aventura.

En los textos, {romance} es el nombre del interés romántico y {acecho}, la amenaza al acecho.
"""
from fabula.models.tarot import MAJORS

DEFAULT = "aventura"
MAX_PLOTS = 3

# camino: palo → (del derecho, invertida). fallo: palo de la aptitud → cómo sale mal
PLOTS = {
    "aventura": {
        "palabras": ("aventura",),
        "motor": "una misión con peligros, lugares por descubrir y alguien que se aprovecha de la situación",
        "regla": "",
        "titulos": {},  # los de world.POSITIONS
        "vigente": "el problema que ya está aquí y marca la vida diaria",
        "acecho": "un problema mayor que se acerca y todavía no ha estallado",
        "roles": {"rostro_aprovecha": "se aprovecha de la amenaza vigente",
                  "rostro_acecho": "se beneficiaría de la amenaza al acecho",
                  "rostro_cambia": "intenta cambiar las cosas frente a la amenaza vigente"},
        "mision": "una misión ligada a uno de los rostros",
        "objetivos": "recoger, destruir, entregar, sabotear, descubrir, rescatar, convencer...",
        "resumen": "«Te enfrentas a [rostro_aprovecha], cuyos planes provocarán [lo que está en juego]. Debes ir a "
                   "[el primer lugar o la ubicación inicial] para descubrir cómo [el objetivo de la misión].»",
        "pasos": ("La misión", "La amenaza despierta", "Clímax"),
        "giro": "Estalla la amenaza al acecho: {acecho} Todo empeora de golpe y algún rostro aprovecha el caos.",
        "climax": "El enfrentamiento final con lo que está en juego, con un precio.",
        "camino": {"Copas": ("un aliado inesperado o un rato de calma con alguien", "un aliado duda o un vínculo se resiente"),
                   "Espadas": ("una pista o una idea que abre camino", "un dilema con un precio, o un engaño"),
                   "Bastos": ("un atajo o una hazaña que sale bien", "un peligro físico"),
                   "Oros": ("un recurso, un objeto útil o un buen trato", "algo se pierde o el camino cobra un precio")},
        "fallo": {"Espadas": "le engañan o elige mal y lo paga", "Bastos": "un percance físico, o le alcanzan",
                  "Copas": "alguien se enfada, se aleja o le delata",
                  "Oros": "pierde algo (quizá por un tiempo) o la amenaza avanza"},
        "cierre": "alguien espera respuesta, un peligro que asoma, una puerta",
        "hilo": "un peligro o un hallazgo",
        "extraño": "algo extraño que no parece tener que ver con la misión: una desaparición, una señal, alguien que no debería estar ahí",
        "enlace": ("Todo está conectado", "Lo extraño de antes resulta estar ligado a la amenaza vigente, y asoma la que acecha: {acecho} Aún no estalla, pero se adivina."),
        "revelacion": ("La verdadera cara", "Lo que el protagonista ha ganado se tambalea: se descubre la verdadera cara o el verdadero plan de {adversario} (una traición o una revelación)."),
        "tension": "una complicación o un conflicto (alguien se opone, algo se tuerce, un peligro asoma)",
    },
    "romance": {
        "palabras": ("romance", "romántic"),
        "motor": "el vínculo entre el protagonista y el interés romántico: lo que les une, lo que les separa y lo "
                 "que están dispuestos a arriesgar",
        "regla": "El interés romántico está en el centro: lo que os separa y lo que se avecina le afectan de lleno. "
                 "La misión y los lugares, a la escala del vínculo: el peligro físico es secundario o no existe, y "
                 "las otras tramas dan color, no amenazas constantes.",
        "titulos": {"amenaza_vigente": "Lo que os separa", "amenaza_acecho": "Lo que os obligará a elegir",
                    "rostro_aprovecha": "Quien se interpone", "rostro_acecho": "Tu rival",
                    "rostro_cambia": "Quien os acerca", "mision": "Lo que os obliga a estar juntos"},
        "vigente": "lo que separa al protagonista del interés romántico y marca su día a día (un deber, bandos "
                   "enfrentados, un secreto, la clase, el pasado)",
        "acecho": "lo que se acerca y les obligará a elegir entre el vínculo y otra cosa que les importa",
        "roles": {"rostro_aprovecha": "se interpone entre el interés romántico y tú",
                  "rostro_acecho": "tu rival: quiere lo mismo que tú, o a la misma persona",
                  "rostro_cambia": "os acerca, o conoce al interés romántico mejor que nadie"},
        "mision": "algo que el protagonista y el interés romántico tienen que hacer juntos (un encargo, un viaje, "
                  "una tarea, un compromiso; no un golpe, una infiltración ni un combate) y les obliga a convivir, ligado a "
                  "uno de los rostros",
        "objetivos": "compartir, convencer, proteger, descubrir algo del otro, reconciliar, confesar...",
        "resumen": "«[El interés romántico] y tú [lo que os une], pero [lo que os separa]. Debéis ir a [el primer "
                   "lugar] para [el objetivo], y [rostro_aprovecha] no os lo pondrá fácil.»",
        "pasos": ("El encuentro", "La crisis", "La elección"),
        "giro": "La crisis: {acecho} Sale a la luz lo que {romance} ocultaba o algo os separa; el vínculo se pone a prueba.",
        "climax": "El gran gesto o la elección: arriesgarlo todo por {romance} o elegir otra cosa, con un precio.",
        "camino": {"Copas": ("un momento a solas con {romance}: una confidencia, un roce", "un malentendido con {romance}"),
                   "Espadas": ("una conversación sincera que aclara algo", "celos, una discusión o una verdad a medias"),
                   "Bastos": ("un peligro o una interrupción que os obliga a estar cerca",
                              "algo os separa a la fuerza durante un tiempo"),
                   "Oros": ("un regalo, una carta o un detalle que dice mucho", "un deber u obligación que se interpone")},
        "fallo": {"Espadas": "dice lo que no debía o malinterpreta lo que pasa",
                  "Bastos": "un percance torpe que le deja en evidencia",
                  "Copas": "el interés romántico se enfría, se aleja o siente celos",
                  "Oros": "alguien os ve juntos, o se pierde algo que importaba"},
        "cierre": "una mirada que espera respuesta, una confesión a medias, alguien que os interrumpe",
        "hilo": "un momento con {romance} que acerque o tense el vínculo",
        "extraño": "algo de {romance} que no cuadra: una ausencia, una carta, alguien de su pasado",
        "enlace": ("Lo que no sabías", "Lo que no cuadraba y lo que os separa resultan estar unidos; asoma lo que os obligará a elegir: {acecho} Aún no estalla."),
        "revelacion": ("La verdad", "Sale a la luz lo que {romance} ocultaba, o el verdadero juego de {adversario}; lo que habíais ganado juntos se tambalea."),
        "tension": "tensión en el vínculo: celos, un malentendido, el rival, una verdad a medias o algo que os separa un momento; nada de peligro físico",
    },
    "misterio": {
        "palabras": ("misterio", "detectiv", "policiac", "policíac", "enigma", "investigac"),
        "motor": "un enigma que resolver: pistas, sospechosos que mienten y una verdad que alguien quiere enterrar",
        "regla": "El culpable real está entre los rostros, pero solo lo dicen su «oculta» y el secreto; su papel no lo delata.",
        "titulos": {"amenaza_vigente": "El enigma", "amenaza_acecho": "Si no se resuelve",
                    "rostro_aprovecha": "El sospechoso", "rostro_acecho": "Quien saldría ganando",
                    "rostro_cambia": "Quien busca la verdad", "mision": "Lo que hay que averiguar"},
        "vigente": "el crimen o el enigma que ya ha ocurrido y nadie ha resuelto",
        "acecho": "lo que pasará si no se resuelve pronto (otro golpe, el culpable huye, paga un inocente)",
        "roles": {"rostro_aprovecha": "sospechoso: tenía motivos y miente sobre algo",
                  "rostro_acecho": "saldría ganando si el enigma no se resuelve",
                  "rostro_cambia": "busca la verdad contigo, a su manera"},
        "mision": "resolver el enigma o una parte de él, ligado a uno de los rostros",
        "objetivos": "encontrar una pista, interrogar, comprobar una coartada, seguir a alguien, registrar, desenmascarar...",
        "resumen": "«[Lo que ha ocurrido], y [rostro_aprovecha] sabe más de lo que dice. Debes ir a [el primer lugar] "
                   "para averiguar [la primera pregunta].»",
        "pasos": ("El caso", "El giro", "La revelación"),
        "giro": "El giro: {acecho} Aparece algo que reordena las pistas: el sospechoso evidente no lo es, o hay otra víctima.",
        "climax": "La revelación cara a cara: expones la verdad ante el culpable y este reacciona, con un precio.",
        "camino": {"Copas": ("un testigo que se abre y cuenta algo", "un testigo que se cierra o miente"),
                   "Espadas": ("una deducción que encaja", "una pista contradictoria"),
                   "Bastos": ("una persecución o un registro que da fruto", "alguien te sigue o te amenaza"),
                   "Oros": ("una prueba física: un objeto, un papel, una mancha", "una prueba que desaparece o resulta falsa")},
        "fallo": {"Espadas": "saca una conclusión equivocada que le cuesta cara",
                  "Bastos": "le pillan husmeando o le hacen daño",
                  "Copas": "el testigo calla, miente o avisa a quien no debe",
                  "Oros": "la pista se pierde, se destruye o era falsa"},
        "cierre": "un dato que no encaja, alguien que miente, una puerta que no debería estar abierta",
        "hilo": "una pista sobre el secreto o alguien que miente",
        "extraño": "un hecho raro que no parece tener que ver con el caso: un objeto fuera de sitio, un testigo que desaparece, un rumor",
        "enlace": ("Las piezas encajan", "Lo raro de antes resulta ser parte del caso; asoma lo que pasará si no se resuelve: {acecho}"),
        "revelacion": ("Nada es lo que parecía", "Una pista clave resulta falsa o alguien de confianza mentía: se intuye la verdadera cara de {adversario}, y lo averiguado se tambalea."),
        "tension": "una complicación en la investigación: alguien miente, una pista se tuerce, alguien te vigila",
    },
    "terror": {
        "palabras": ("terror", "horror"),
        "motor": "algo va mal y crece: el miedo, lo que acecha y lo que la gente calla",
        "regla": "",
        "titulos": {"amenaza_vigente": "Lo que va mal", "amenaza_acecho": "Lo que acecha",
                    "rostro_aprovecha": "Quien sabe y calla", "rostro_acecho": "Quien lo desea",
                    "rostro_cambia": "Quien intenta resistir", "mision": "Lo que debes hacer"},
        "vigente": "algo que va mal y nadie quiere admitir (desapariciones, ruidos, una regla que no se rompe)",
        "acecho": "lo que acecha y aún no se ha mostrado del todo",
        "roles": {"rostro_aprovecha": "sabe lo que pasa y lo calla por su propio interés",
                  "rostro_acecho": "saldría ganando si lo que acecha despierta",
                  "rostro_cambia": "intenta protegerse y proteger a otros, aunque nadie le cree"},
        "mision": "entender qué pasa y sobrevivir a ello, ligado a uno de los rostros",
        "objetivos": "encontrar, esconder, huir, sellar, rescatar, comprobar, aguantar la noche...",
        "resumen": "«Algo va mal en [la ubicación]: [lo que va mal]. [rostro_aprovecha] sabe más de lo que dice. "
                   "Debes ir a [el primer lugar] para [el objetivo] antes de que [lo que acecha].»",
        "pasos": ("La señal", "Ya no hay duda", "La última noche"),
        "giro": "Ya no hay duda: {acecho} Lo que acechaba se muestra; nadie está a salvo y alguien cae.",
        "climax": "Enfrentarlo o huir de ello, con un precio que deja huella.",
        "camino": {"Copas": ("alguien en quien apoyarse, un momento de calor humano", "alguien cercano actúa de forma extraña"),
                   "Espadas": ("entiendes una regla de lo que pasa", "algo que no cuadra y da más miedo"),
                   "Bastos": ("un escondite o una huida a tiempo", "lo que acecha se acerca: un ruido, una sombra, un rastro"),
                   "Oros": ("un objeto que protege, o una luz", "la luz se apaga o se pierde algo necesario")},
        "fallo": {"Espadas": "comete un error que lo empeora todo", "Bastos": "se hiere, o lo que acecha le alcanza",
                  "Copas": "alguien le abandona, no le cree o le traiciona", "Oros": "pierde algo que le protegía"},
        "cierre": "un ruido, un silencio que no debería haber, algo que se mueve en el borde de la vista",
        "hilo": "un detalle inquietante que no encaja",
        "extraño": "algo inquietante sin explicación: un sonido, una ausencia, una regla que se rompe",
        "enlace": ("Hay un patrón", "Lo inquietante de antes y lo que va mal son la misma cosa; lo que acecha se deja intuir: {acecho}"),
        "revelacion": ("Lo que de verdad es", "Se descubre qué es de verdad lo que pasa, o qué esconde {adversario}; lo que parecía un refugio deja de serlo."),
        "tension": "algo inquietante: un ruido, una sombra, alguien que actúa raro, una regla que se rompe",
    },
    "thriller": {
        "palabras": ("thriller", "suspense", "espionaje", "espía", "conspira", "intriga"),
        "motor": "una conspiración en marcha: secretos, traiciones y una carrera contra el tiempo",
        "regla": "",
        "titulos": {"amenaza_vigente": "La conspiración", "amenaza_acecho": "El golpe que se prepara",
                    "rostro_aprovecha": "Quien mueve los hilos", "rostro_acecho": "Quien saldría ganando",
                    "rostro_cambia": "Tu aliado dudoso", "mision": "Tu encargo"},
        "vigente": "una conspiración que ya está en marcha y pocos conocen",
        "acecho": "el golpe que se prepara y estallará pronto si nadie lo para",
        "roles": {"rostro_aprovecha": "mueve los hilos de la conspiración, aunque no lo parezca",
                  "rostro_acecho": "saldría ganando si el golpe sale bien",
                  "rostro_cambia": "quiere destaparla, pero no se sabe si es de fiar"},
        "mision": "destapar o detener la conspiración, o una parte de ella, ligado a uno de los rostros",
        "objetivos": "infiltrarse, robar información, vigilar, sabotear, proteger a un testigo, escapar...",
        "resumen": "«[rostro_aprovecha] prepara [el golpe]. Debes ir a [el primer lugar] para [el objetivo] antes de "
                   "que sea tarde, sin saber de quién fiarte.»",
        "pasos": ("El encargo", "La traición", "La carrera final"),
        "giro": "La traición: {acecho} Alguien de confianza cambia de bando o se revela, y el plan se adelanta.",
        "climax": "La carrera final contra el reloj para detener el golpe, con un precio.",
        "camino": {"Copas": ("un aliado que demuestra su lealtad", "alguien de confianza te miente"),
                   "Espadas": ("una información valiosa", "te tienden una trampa"),
                   "Bastos": ("una huida limpia o una infiltración que sale bien", "te siguen o te persiguen"),
                   "Oros": ("un recurso: dinero, una llave, unos documentos", "un rastro que te deja al descubierto")},
        "fallo": {"Espadas": "cae en una trampa o le engañan", "Bastos": "le descubren y tiene que huir, herido",
                  "Copas": "alguien le delata o le retira su apoyo", "Oros": "pierde la información o deja un rastro"},
        "cierre": "un mensaje inesperado, un reloj que corre, alguien que mira demasiado",
        "hilo": "alguien que vigila o una información que cambia de manos",
        "extraño": "un suceso raro que no encaja: un mensaje anónimo, una muerte, un archivo que desaparece",
        "enlace": ("Los hilos se cruzan", "Lo raro de antes forma parte de la conspiración; se intuye el golpe que se prepara: {acecho}"),
        "revelacion": ("Doble juego", "Lo conseguido se vuelve en contra: se descubre el verdadero plan de {adversario} o una traición."),
        "tension": "presión: alguien vigila, un plan se complica, el tiempo aprieta",
    },
    "cozy": {
        "palabras": ("cozy", "slice of life", "acogedor", "costumbrista", "comedia", "humor"),
        "motor": "la vida de una comunidad pequeña: problemas cercanos, vecinos con sus manías y gestos que lo arreglan",
        "regla": "",
        "titulos": {"amenaza_vigente": "El problema", "amenaza_acecho": "El día señalado",
                    "rostro_aprovecha": "Tu rival amable", "rostro_acecho": "Quien saldría ganando",
                    "rostro_cambia": "Quien echa una mano", "mision": "Lo que hay que arreglar"},
        "vigente": "un problema pequeño y cercano que preocupa a la comunidad",
        "acecho": "el plazo o el día señalado que se acerca",
        "roles": {"rostro_aprovecha": "rival amable: sale ganando con el problema, aunque tiene sus razones",
                  "rostro_acecho": "saldría ganando si llega el día sin arreglarlo",
                  "rostro_cambia": "echa una mano a su manera, con sus manías"},
        "mision": "arreglar el problema a tiempo, ligado a uno de los rostros",
        "objetivos": "conseguir, preparar, convencer, reparar, encontrar, organizar...",
        "resumen": "«[El problema], y [el día señalado] se acerca. Debes ir a [el primer lugar] para [el objetivo], "
                   "aunque [rostro_aprovecha] tiene sus propios planes.»",
        "pasos": ("El encargo", "Todo sale mal", "El gran día"),
        "giro": "Todo sale mal a la vez: {acecho} Un contratiempo detrás de otro, con humor.",
        "climax": "El gran día: todo se decide delante de todos, con algún tropiezo y mucho corazón.",
        "camino": {"Copas": ("un vecino que ayuda o un momento entrañable", "un malentendido o alguien que se ofende"),
                   "Espadas": ("una idea brillante", "un plan que se complica de forma absurda"),
                   "Bastos": ("una tarea que sale redonda", "un contratiempo gracioso: algo se cae, se escapa o se moja"),
                   "Oros": ("un regalo, un ingrediente o la herramienta justa", "algo se rompe o falta justo lo necesario")},
        "fallo": {"Espadas": "la idea sale al revés, con gracia", "Bastos": "un tropiezo cómico que lo complica",
                  "Copas": "alguien se enfada o se siente dolido", "Oros": "algo se rompe, se pierde o se retrasa"},
        "cierre": "una invitación, una sorpresa, alguien que llama a la puerta",
        "hilo": "un gesto amable o un momento de humor",
        "extraño": "algo curioso que no parece tener que ver: un paquete sin remitente, un vecino que actúa raro, un ruido en el desván",
        "enlace": ("Ah, era eso", "Lo curioso de antes tiene que ver con el problema, y el día señalado se complica: {acecho}"),
        "revelacion": ("Cambio de planes", "Lo que se había conseguido se tuerce: {adversario} tenía sus razones, o un plan distinto del que parecía."),
        "tension": "un contratiempo pequeño y con gracia, o un roce entre vecinos",
    },
}
# un arcano mayor en un paso: un giro, sea cual sea la trama
MAJOR_ROAD = ("un giro a favor: alguien de la historia hace un movimiento inesperado o asoma parte del secreto",
              "un giro en contra: alguien de la historia hace su jugada a tus espaldas")


def detect(genres: list[str], romance: bool = False) -> list[str]:
    """Las tramas de los géneros, en el orden en que se marcaron (sin repetir y como mucho MAX_PLOTS).
    `romance`: la historia lleva interés romántico aunque ningún género lo diga (por el tono o el formulario):
    entonces el romance va de hilo. Sin ninguna, Aventura."""
    found = []
    for genre in genres:
        g = genre.lower()
        key = next((k for k, p in PLOTS.items() if any(w in g for w in p["palabras"])), None)
        if key and key not in found:
            found.append(key)
    if romance and "romance" not in found:
        found = (found or [DEFAULT]) + ["romance"]
    return found[:MAX_PLOTS] or [DEFAULT]


def of(setup: dict) -> list[str]:
    """Las tramas guardadas de una partida; las de antes de las tramas, Aventura."""
    return [k for k in setup.get("trama") or [] if k in PLOTS] or [DEFAULT]


def main(setup: dict) -> dict:
    return PLOTS[of(setup)[0]]


def fill(text: str, romance: str = "", threat: str = "", adversary: str = "") -> str:
    return (text.replace("{romance}", romance or "el interés romántico").replace("{acecho}", threat)
            .replace("{adversario}", adversary or "tu adversario"))


def road(plot: dict, card: dict | None) -> str:
    """Lo que pasa por el camino según la carta del paso: su palo elige el tipo; la orientación, a favor o en contra."""
    if not card:
        return plot["camino"]["Bastos"][1]
    name, against = card["carta"], card.get("invertida", False)
    if name in MAJORS:
        return MAJOR_ROAD[against]
    return plot["camino"].get(name.rpartition(" de ")[2], plot["camino"]["Bastos"])[against]


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.plots
    assert detect(["Fantasía oscura", "Dark romance"]) == ["romance"]
    assert detect(["Misterio", "Fantasía", "Romance"]) == ["misterio", "romance"]
    assert detect(["Romance", "Dark romance", "Misterio", "Terror", "Thriller"]) == ["romance", "misterio", "terror"]
    assert detect(["Fantasía", "Histórica"]) == ["aventura"] and detect([]) == ["aventura"]
    assert detect(["Fantasía"], romance=True) == ["aventura", "romance"]
    assert detect(["Misterio"], romance=True) == ["misterio", "romance"]
    assert of({}) == ["aventura"] and of({"trama": ["romance", "inventada"]}) == ["romance"]
    for p in PLOTS.values():  # todas las tramas tienen todos los huecos y los cuatro palos
        assert p.keys() == PLOTS["aventura"].keys() and len(p["pasos"]) == 3
        # el papel del interés romántico se reconoce porque la ficha termina así: ningún rostro puede terminar igual
        assert not any(r.endswith("interés romántico") for r in p["roles"].values())
        assert set(p["camino"]) == set(p["fallo"]) == {"Copas", "Espadas", "Bastos", "Oros"}
    rom = PLOTS["romance"]
    assert road(rom, {"carta": "Dos de Copas", "invertida": False}).startswith("un momento a solas")
    assert road(rom, {"carta": "Rey de Espadas", "invertida": True}).startswith("celos")
    assert road(rom, {"carta": "La Rueda de la Fortuna", "invertida": True}) == MAJOR_ROAD[1]
    assert fill(road(rom, {"carta": "As de Copas", "invertida": True}), "Nela") == "un malentendido con Nela"
    print("ok")
