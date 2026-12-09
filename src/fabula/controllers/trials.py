"""Las pruebas con cartas: el árbitro, el juez de hechos, repartir, jugar, consecuencias e Influencia
(ver models/trial.py).
ChatController hereda de esta clase: aquí solo se ordena el código, todo comparte el mismo estado."""

import threading
from concurrent.futures import Future

from fabula.models.conversation import Conversation
from fabula.models.story import Story
from fabula.models.tarot import discard, draw, new_decks
from fabula.models import trial
from fabula.models import facts
from fabula.models import consequences as conseq
from fabula.models.consequences import LASTS
from fabula.models import offscreen
from fabula.models import relics
from fabula.controllers.turn_prompt import just_talk, is_roleplay, CLIMAX_CLOCK, ROMANCE_FREE
from fabula.models.world import APTITUDES, APTITUDE_TOP, aptitudes, can_die, definers, raise_aptitude

PREJUDGE_WAIT = 120      # segundos que se espera, al enviar, al árbitro adelantado antes de preguntarle de nuevo
INFLUENCE_MAX = 3        # cartas de Influencia: se empieza sin ninguna y se ganan jugando bien, sin pasar de aquí


class Trials:
    """Parte de ChatController (ver la cabecera del archivo)."""

    def judge(self, conversation_id: int, text: str, forced: bool = False) -> dict | None:
        """El árbitro mira si lo que intenta el jugador tiene riesgo. None si la partida no existe.
        Sin mecánicas de juego o sin aptitudes (partidas antiguas), nunca hay riesgo.
        Si el árbitro ya miró esta misma jugada mientras el jugador escribía (prejudge), se usa su respuesta."""
        asked = self._arbiter_args(conversation_id, text, forced)
        if not isinstance(asked, tuple):
            return asked
        story, args = asked
        verdict = self._take_prejudged(conversation_id, args)
        if verdict is None:
            try:
                with self._text_turn(), self._measure(story, "arbitro"):
                    verdict = trial.judge(self.client, *args)
            except (OSError, ValueError) as e:  # sin árbitro se sigue jugando: el jugador aún puede pulsar «Tirar»
                return {"riesgo": False, "error": f"El árbitro no ha respondido: {e}"}
        # lo que no cuadra con los hechos lo recibe el narrador de este turno (_mismatch), si la acción es la misma
        state = story.load_state()
        state["no_cuadra"] = {"texto": text, "motivo": verdict.pop("no_cuadra", "")}
        state["contra_reto"] = verdict.pop("reto", False)  # si sale la prueba, es contra el obstáculo de la misión
        state["con_objeto"] = verdict.pop("objeto", "")  # un objeto clave que usa (relics.py): una carta más
        state["con_oficio"] = verdict.get("oficio", False)  # se apoya en «Lo que eres» (world.DEFINERS): otra más
        story.save_state(state)
        return verdict

    def _arbiter_args(self, conversation_id: int, text: str, forced: bool = False):
        """(story, argumentos de trial.judge) si hay que preguntar al árbitro; si no, su respuesta ya hecha (o None
        si la partida no existe)."""
        conversation, setup = self.store.get(conversation_id), self.story(conversation_id).load_setup()
        if conversation is None or setup is None:
            return None
        apt = aptitudes(setup.get("mundo"))
        if setup.get("mecanicas") == "no" or not apt:
            return {"riesgo": False}
        if not forced and just_talk(text):  # charla sin acción ni engaño: sin riesgo y sin gastar una llamada
            return {"riesgo": False}  # lo que no cuadre lo mira _mismatch, como sin mecánicas
        if not forced and is_roleplay(text) and self._romance(self.story(conversation_id), setup,
                                                              self.story(conversation_id).load_state(), text)[1] >= ROMANCE_FREE:
            return {"riesgo": False}  # a quien le atraes mucho no hay que ganárselo con cartas: se rolea (Miguel)
        turns = conversation.turns()
        scene = turns[-1].content[-600:] if turns and turns[-1].role == "assistant" else ""
        story = self.story(conversation_id)
        now = story.load_state()
        burdens = [conseq.label(e) for e in conseq.active(now.get("consecuencias"))]
        reto = now.get("reto") or {}
        challenge = reto.get("texto", "") if reto.get("paso") == now.get("paso", 0) and not reto.get("superado") else ""
        return story, (text, scene, apt, burdens, self._climax_clock(setup, now) is not None,
                       self._facts_text(story, now), now.get("objetivo", ""), challenge,
                       [s["objeto"] for s in now.get("especiales", []) if s.get("palo")], definers(setup).get("eres", ""))

    # --- el árbitro adelantado: mira la jugada mientras el jugador deja de escribir (auditoría de velocidad, 9 dic) ---

    def prejudge(self, conversation_id: int, text: str) -> bool:
        """Pregunta al árbitro por lo que hay escrito en la caja, en segundo plano, para que al enviar ya esté.
        Solo la llamada a la IA: el estado se toca al enviar (judge), y solo si la jugada y todo lo que lee el
        árbitro siguen iguales. No hace nada si ya hay una en marcha o la partida está a medio analizar.
        Devuelve True si hay (o ya había) una respuesta en camino para este texto."""
        text = text.strip()
        if not text or self._analysis_lock.locked():
            return False
        asked = self._arbiter_args(conversation_id, text)
        if not isinstance(asked, tuple):
            return False  # no hace falta árbitro (charla, sin mecánicas…): judge contesta al momento
        story, args = asked
        with self._prejudge_lock:
            old = self._prejudged.get(conversation_id)
            if old and old[0] == args:
                return True
            if old and not old[1].done():
                return False  # una cada vez: la siguiente, cuando el jugador vuelva a parar
            future = Future()
            self._prejudged[conversation_id] = (args, future)

        def ask():
            try:
                with self._text_turn(), self._measure(story, "arbitro"):
                    future.set_result(trial.judge(self.client, *args))
            except Exception as e:  # OSError, ValueError…: al enviar se vuelve a preguntar
                future.set_exception(e)
        threading.Thread(target=ask, daemon=True).start()
        return True

    def _take_prejudged(self, conversation_id: int, args: tuple) -> dict | None:
        """La respuesta adelantada si era para esta misma jugada con los mismos datos (esperándola si aún no ha
        llegado), o None."""
        with self._prejudge_lock:
            entry = self._prejudged.pop(conversation_id, None)
        if not entry or entry[0] != args:
            return None
        try:
            return dict(entry[1].result(timeout=PREJUDGE_WAIT))
        except Exception:
            return None

    def _facts_text(self, story: Story, state: dict) -> str:
        """Los hechos para el juez (facts.py): lo que llevas, quién está en escena, dónde están los demás, los muertos."""
        return facts.summary(facts.load(state), state.get("presentes", []))

    def _mismatch(self, conversation: Conversation, story: Story, state: dict, text: str) -> str:
        """Lo que la acción da por hecho y no es así, o «». Con mecánicas lo dice el árbitro en su misma llamada;
        sin ellas, el juez solo se llama si la acción nombra a alguien que no está o usa algo (facts.worth_checking)."""
        judged = state.pop("no_cuadra", None)
        turns = conversation.turns()
        scene = turns[-1].content[-600:] if turns and turns[-1].role == "assistant" else ""
        if pulled := facts.pulled_from_nowhere(text, facts.load(state)["llevas"], scene):  # sin IA (tanda 5)
            return pulled
        if isinstance(judged, dict) and judged.get("texto") == text:
            return judged.get("motivo", "")
        if self.has_mechanics(conversation.id) and not just_talk(text):  # el árbitro no llegó a mirarla
            return ""  # (falló, o se forzó la prueba); si era charla, no se le preguntó: se sigue como sin mecánicas
        known = facts.load(state)
        absent = [c.name for c in story.characters.all() if c.name not in state.get("presentes", [])]
        if not facts.worth_checking(text, known, absent):
            return ""
        try:
            with self._text_turn(), self._measure(story, "juez"):
                return facts.check(self.client, text, self._facts_text(story, state), scene)
        except (OSError, ValueError):  # sin juez se narra igual
            return ""

    def has_mechanics(self, conversation_id: int) -> bool:
        """Si la partida juega con pruebas: con mecánicas elegidas y con aptitudes (las antiguas no las tienen)."""
        setup = self.story(conversation_id).load_setup() or {}
        return setup.get("mecanicas") != "no" and bool(aptitudes(setup.get("mundo")))

    def start_trial(self, conversation_id: int, suit: str, difficulty: str, burdened: bool = False,
                    perception: bool = False) -> dict | None:
        """Reparte una prueba: tu mano (puntos en la aptitud + 2; una menos si te estorba una consecuencia)
        y la carta que juega el mundo."""
        story = self.story(conversation_id)
        setup = story.load_setup()
        if setup is None or self.store.get(conversation_id) is None:
            return None
        state = story.load_state()
        decks = state.get("mazos") or new_decks(self.rng)
        old = state.get("prueba")
        if old and "resultado" not in old:  # una prueba abandonada (p. ej. al recargar): sus cartas vuelven al descarte
            discard(decks, "numeros", old["mano"] + old["robadas_mundo"])
        points = next((a["puntos"] for a in aptitudes(setup.get("mundo")) if a["palo"] == suit), 0)
        item = relics.used(state.get("especiales", []), state.pop("con_objeto", ""), suit)
        who = state.pop("con_oficio", False) and not perception  # «Lo que eres»: una carta más
        state["prueba"] = trial.deal(decks, self.rng, suit, points - (1 if burdened else 0) + (1 if item else 0)
                                     + (1 if who else 0), difficulty)
        if item:
            state["prueba"]["objeto"] = item
        if who:
            state["prueba"]["oficio"] = True
        if state.pop("contra_reto", False) and not perception:
            state["prueba"]["reto"] = True
        if perception:  # percibir, buscar o recordar: sin consecuencias ni elección, solo cuánto descubres
            state["prueba"]["percepcion"] = True
        state["mazos"] = decks
        story.save_state(state)
        t = state["prueba"]
        return {"mano": t["mano"], "mundo": t["mundo"], "palo": suit, "aptitud": APTITUDES[suit],
                "dificultad": difficulty, "influencia": state.get("influencia", []), "estorba": burdened,
                "percepcion": perception, "objeto": t.get("objeto", ""), "oficio": t.get("oficio", False)}

    def play_card(self, conversation_id: int, card: str) -> dict | None:
        """Juega una carta de la mano o de la Influencia (esta se gasta). Devuelve {"resultado", "mensajes",
        "influencia", "consecuencias"}, o None si no hay prueba o la carta no es tuya.
        Un fallo deja una consecuencia, más grave cuanto más pierdas."""
        story = self.story(conversation_id)
        state = story.load_state()
        t = state.get("prueba")
        influence = state.get("influencia", [])
        if not t or "resultado" in t or self.store.get(conversation_id) is None:
            return None
        if card in t["mano"]:
            t["resultado"] = trial.play(state["mazos"], t, card)
            spent = ""
        elif card in influence:
            t["resultado"] = trial.resolve(card, t["mundo"], t["palo"])
            influence.remove(card)
            discard(state["mazos"], "numeros", t["mano"] + t["robadas_mundo"] + [card])
            spent = " (de tu Influencia)"
        else:
            return None
        t["jugada"] = card
        used = state.setdefault("usadas", {})  # qué aptitudes usas en esta misión: la mejora sugiere la que más
        used[t["palo"]] = used.get(t["palo"], 0) + 1
        kind = f"percepción ({APTITUDES[t['palo']]})" if t.get("percepcion") else APTITUDES[t['palo']]
        with_item = (f" con *{t['objeto']}*" if t.get("objeto") else "") + (" con lo que eres" if t.get("oficio") else "")
        message = (f"**Prueba de {kind}**{with_item} ({t['dificultad']}) · juegas *{card}*{spent} "
                   f"contra *{t['mundo']}* → **{trial.RESULTS[t['resultado']]}**")
        self.store.add_message(conversation_id, "tarot", message)
        messages = [message]
        if t.get("percepcion"):
            pass  # fallar al percibir no deja consecuencias ni acerca la amenaza; acertar no llena el reloj
        elif t["resultado"] == "fallo":
            state["amenaza"] = offscreen.advance(state.get("amenaza", 0))  # cada fallo acerca lo que acecha
            gravity = conseq.severity(t["dificultad"], (story.load_setup() or {}).get("intensidad", "media"))
            messages += self._add_consequence(conversation_id, state, t, gravity)
        elif t["resultado"] == "total":
            messages += self._advance_clock(conversation_id, state, t, 2)
            messages += self._beat_challenge(conversation_id, state, t)
        if t["resultado"] == "total" and not t.get("percepcion") and (gained := self._gain_influence(state)):
            self.store.add_message(conversation_id, "tarot", gained)  # un éxito total te da Influencia (Miguel)
            messages.append(gained)
        story.save_state(state)
        return self._trial_update(t, messages, state)

    def choose(self, conversation_id: int, choice: str) -> dict | None:
        """Tras un éxito con complicación: «precio» (lo consigues, con una consecuencia leve) o «retirarse»."""
        story = self.story(conversation_id)
        state = story.load_state()
        t = state.get("prueba")
        if not t or t.get("resultado") != "complicacion" or "eleccion" in t or choice not in ("precio", "retirarse"):
            return None
        t["eleccion"] = choice
        messages = (self._add_consequence(conversation_id, state, t, "leve") + self._advance_clock(
            conversation_id, state, t, 1) + self._beat_challenge(conversation_id, state, t)) if choice == "precio" else []
        story.save_state(state)
        return self._trial_update(t, messages, state)

    def _beat_challenge(self, conversation_id: int, state: dict, t: dict) -> list[str]:
        """Superar el obstáculo de la misión la da por conseguida (el paso avanza tras narrarlo)."""
        if not t.get("reto") or not state.get("reto"):
            return []
        state["reto"]["superado"] = True
        message = "**Superas el obstáculo** · lo que pedía esta misión está a tu alcance"
        self.store.add_message(conversation_id, "tarot", message)
        return [message]

    def _offer_improvement(self, setup: dict, state: dict) -> str:
        """Misión cumplida: ganas un punto de ficha y eliges dónde ponerlo (state "mejora"). Se sugiere la aptitud
        que más usaste en las pruebas de la misión (a igualdad, la más baja): así la mejora sale de lo vivido.
        Devuelve el aviso del chat, o "" sin mecánicas o con todo al tope."""
        used, state["usadas"] = state.get("usadas") or {}, {}
        if setup.get("mecanicas") == "no":
            return ""
        open_ = [a for a in aptitudes(setup.get("mundo")) if a["puntos"] < APTITUDE_TOP]
        if not open_:
            return ""
        tried = [a for a in open_ if used.get(a["palo"])]
        best = max(tried, key=lambda a: (used[a["palo"]], -a["puntos"]), default=None)
        state["mejora"] = {"sugerida": best["palo"] if best else ""}
        why = f" Te sugerimos {best['nombre']}, la que más has usado." if best else ""
        return f"**Misión cumplida** · ganas 1 punto de ficha: elige qué aptitud mejora.{why}"

    def improvement(self, conversation_id: int) -> dict | None:
        """La mejora pendiente para la página: {"sugerida", "aptitudes"}, o None si no hay."""
        story = self.story(conversation_id)
        pending, setup = story.load_state().get("mejora"), story.load_setup() or {}
        if not pending:
            return None
        return {"sugerida": pending.get("sugerida", ""), "tope": APTITUDE_TOP,
                "aptitudes": [a for a in aptitudes(setup.get("mundo")) if a["puntos"] < APTITUDE_TOP]}

    def improve(self, conversation_id: int, suit: str) -> dict | None:
        """Pone el punto ganado en la aptitud del palo `suit`. Devuelve {"mensaje", "aptitudes"} o None si no hay
        mejora pendiente o esa aptitud no puede subir."""
        story = self.story(conversation_id)
        state, setup = story.load_state(), story.load_setup()
        if not state.get("mejora") or not setup or not setup.get("mundo"):
            return None
        lines = raise_aptitude(setup["mundo"].get("aptitudes", []), suit)
        if lines is None:
            return None
        setup["mundo"]["aptitudes"] = lines
        story.save_setup(setup)
        state.pop("mejora")
        story.save_state(state)
        now = next(a for a in aptitudes(setup["mundo"]) if a["palo"] == suit)
        message = f"**Mejoras** · {now['nombre']} sube a {now['puntos']}: una carta más en sus pruebas"
        self.store.add_message(conversation_id, "tarot", message)
        return {"mensaje": message, "aptitudes": aptitudes(setup["mundo"])}

    def _trial_update(self, t: dict, messages: list[str], state: dict) -> dict:
        return {"resultado": t["resultado"], "percepcion": bool(t.get("percepcion")), "mensajes": [m for m in messages if m],
                "influencia": state.get("influencia", []), "consecuencias": self._consequences_view(state),
                "final": bool(state.get("final"))}

    def _add_consequence(self, conversation_id: int, state: dict, t: dict, gravity: str) -> list[str]:
        """Apunta la consecuencia de la prueba (su tipo sale de la aptitud) y devuelve los avisos del chat.
        Con la muerte activada, puede ser el final."""
        setup = self.story(conversation_id).load_setup() or {}
        slots = state.setdefault("consecuencias", conseq.empty())
        slot, dead = conseq.add(slots, gravity, conseq.KIND[t["palo"]], can_die(setup),
                                state.get("turno", 0) + 1)  # el turno que se va a narrar
        if dead:
            state["final"] = "muerte"
        if slot is None:
            t["consecuencia"] = {"final": True}
            message = "**Es demasiado.** No te quedan fuerzas: la historia llega a su final."
        else:
            entry = slots[slot]
            t["consecuencia"] = {"gravedad": entry["gravedad"], "tipo": entry["tipo"], "final": dead}
            state["consecuencia_pendiente"] = slot  # el analista le pondrá nombre al leer la narración
            message = f"**Consecuencia {entry['gravedad']}** ({entry['tipo']}) · {LASTS[entry['gravedad']]}" + (
                " · **es la última: la historia llega a su final**" if dead else "")
        self.store.add_message(conversation_id, "tarot", message)
        return [message]

    def _advance_clock(self, conversation_id: int, state: dict, t: dict, amount: int) -> list[str]:
        """En el clímax, un éxito llena casillas del reloj; al llenarse, el clímax se resuelve."""
        clock = self._climax_clock(self.story(conversation_id).load_setup() or {}, state)
        if clock is None or state.get("climax_resuelto"):
            return []
        state["reloj"] = min(CLIMAX_CLOCK, clock + amount)
        dots = "●" * state["reloj"] + "○" * (CLIMAX_CLOCK - state["reloj"])
        message = f"**Reloj del clímax** {dots}"
        if state["reloj"] >= CLIMAX_CLOCK:
            state["climax_resuelto"] = t["climax_resuelto"] = True
            message += " · **¡lo consigues!**"
        self.store.add_message(conversation_id, "tarot", message)
        return [message]

    @staticmethod
    def _consequences_view(state: dict) -> list[dict | None]:
        """Las seis casillas para la página; cada consecuencia con su etiqueta y cuánto le queda ("dura")."""
        return [dict(e, etiqueta=conseq.label(e), dura=conseq.lasts(e, state.get("turno", 0))) if e else None
                for e in state.get("consecuencias") or conseq.empty()]

    def _gain_influence(self, state: dict) -> str:
        """Ganas una carta de Influencia (con un éxito total o al cumplir una misión), sin pasar de INFLUENCE_MAX.
        Devuelve el aviso del chat (quien llama lo guarda), o "" si ya tienes todas."""
        influence = state.setdefault("influencia", [])
        if len(influence) >= INFLUENCE_MAX or "mazos" not in state:
            return ""
        influence.append(draw(state["mazos"], "numeros", self.rng, keep=True))
        return f"Ganas una carta de Influencia: *{influence[-1]}*"
