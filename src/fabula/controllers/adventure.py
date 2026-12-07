"""La aventura por partes: la pausa entre partes (tejer), preparar lo que viene, el progreso, terminar u otra
aventura.
ChatController hereda de esta clase: aquí solo se ordena el código, todo comparte el mismo estado."""

from fabula.models.characters import COMPASS, FOR_YOU, HIDES, JOB, MEMORIES, PRONOUNS, ROLE, SEEMS, THOUGHTS, WANTS, Character, CharacterBook
from fabula.models import feelings as feel
from fabula.models.story import Story
from fabula.models.tarot import draw_vision, label, new_decks
from fabula.models import consequences as conseq
from fabula.models import arcs, decisions, elements, memory, offscreen, omens, plots, threads
from fabula.models import plot_types, review, romance, rumors, starts, tidy
from fabula.controllers.turn_prompt import CLIMAX_CLOCK, LOG_SENT, SUMMARY_SENT
from fabula.models.world import (new_shape, generate_next, ROMANCE_ROLE, custom_feelings, wants_romance, DURATIONS)
from fabula.models.steps import mission_index, prepare_event, tidy_goal


class Adventure:
    """Parte de ChatController (ver la cabecera del archivo)."""

    def weave(self, conversation_id: int) -> dict | None:
        """La pausa al llegar a un gran momento («La historia se está tejiendo…»). Si empieza una parte nueva, la IA
        lee antes TODA la memoria (review.py) y escribe un repaso; con él se planea la parte (_prepare_missions).
        None si la partida no existe; sin mensajes si no había nada pendiente."""
        if self.store.get(conversation_id) is None:
            return None
        story = self.story(conversation_id)
        with self._analysis_lock, self._text_turn():
            return self._weave(conversation_id, story)

    def _weave(self, conversation_id: int, story: Story) -> dict:
        state = story.load_state()
        step = state.pop("tejer", None)
        setup = story.load_setup() or {}
        if step is not None and setup.get("mundo") and rumors.free(setup):  # modo libre: no hay partes, capítulos
            return self._chapter(conversation_id, story, setup, state)
        kinds = self._kinds(setup)
        if step is None or not setup.get("mundo") or step >= len(kinds):
            story.save_state(state)
            return {"mensajes": []}
        new_part = kinds[step] == "suceso"
        summary = ""
        if new_part:
            n = kinds[:step + 1].count("suceso") + 1
            try:
                with self._measure(story, "repaso"):
                    summary = review.review(self.client, self._memory_sections(story, setup, state), n - 1,
                                            setup.get("nombre", ""))
            except (OSError, ValueError):
                summary = ""  # sin repaso se planea como antes: con lo último que ha pasado
            if summary:
                state["repaso"] = summary
        setup = self._prepare_missions(story, setup, step, state, summary)
        messages = []
        if new_part:
            n, goal = self._part(setup, state)
            act = omens.act_start(setup, n)  # la carta del acto que empieza: lo que viene sale de ella
            messages.append(("tarot", f"**La historia se teje** · Parte {n}" + (f": {goal}" if goal else "")
                             + (f"\n\nEmpieza el {act}: lo que viene sale de esta carta." if act else "")))
        story.save_state(state)
        return self._announce(conversation_id, setup, state, messages)

    def _chapter(self, conversation_id: int, story: Story, setup: dict, state: dict) -> dict:
        """El cierre de capítulo del modo libre (rumors.py): la IA lee TODA la memoria, escribe el repaso (lo que
        persigue el protagonista, lo que pesa, las contradicciones y la versión que vale) y saca rumores nuevos de lo
        vivido y de las cartas que quedan de la tirada. Fuera de escena, un rostro mueve ficha. Si la IA falla, el
        capítulo se cierra igual, sin repaso ni rumores."""
        n, turn = state.get("capitulo", 0) + 1, state.get("turno", 0)
        hilos = threads.load(story.threads_path)
        count = max(0, min(rumors.PER_CHAPTER, rumors.MAX_ACTIVE - len(rumors.live(state))))
        if not state.get("mazos"):
            state["mazos"] = new_decks(self.rng)
        rest = state.get("cartas_rumor", [])
        cards = rest[:count] + [draw_vision(state["mazos"], self.rng) for _ in range(count - len(rest[:count]))]
        out = {}
        try:
            with self._measure(story, "capitulo"):
                text = review.fit(self.client, review.digest(self._memory_sections(story, setup, state)),
                                  setup.get("nombre", ""))
                out = rumors.chapter(self.client, text, n, [label(c["carta"], c["invertida"]) for c in cards],
                                     [r["texto"] for r in rumors.live(state)], setup.get("nombre", ""), count,
                                     state.get("cierto", []))
        except (OSError, ValueError):
            pass
        state |= {"capitulo": n, "capitulo_turno": turn}
        if out.get("repaso"):
            state["capitulo_repaso"] = out["repaso"]
        if out.get("cierto"):  # «Lo que es cierto»: lo que ya había se queda; si algo choca, vale lo más antiguo
            state["cierto"] = rumors.merge_canon(state.get("cierto", []), out["cierto"])
        if out.get("persigue"):
            state["objetivo"] = tidy_goal(out["persigue"])
        items = [r | {"carta": c["carta"], "invertida": c["invertida"]} for r, c in zip(out.get("rumores", []), cards)]
        state["cartas_rumor"] = rest[min(len(items), len(rest)):]
        heard = rumors.add(state, hilos, items, turn)
        threads.save(story.threads_path, hilos)
        messages = [("tarot", f"**Fin del capítulo {n}**"
                     + (f" · Lo que persigues: {state['objetivo'].rstrip('.')}." if out.get("persigue") else ""))]
        messages += [("tarot", m) for m in heard]
        # fuera de escena, un rostro mueve ficha (como al empezar cada mini-misión en la aventura)
        faces = [c.name for c in story.characters.all() if c.sections.get(ROLE)]
        if mover := offscreen.pick_mover(faces, state.get("presentes", []), state.get("movimientos", [])):
            entry = offscreen.move(mover, state.get("paso", 0), state["mazos"], self.rng)
            state.setdefault("movimientos", []).append(entry)
            del state["movimientos"][:-offscreen.KEPT_MOVES]
            messages.append(("tarot", offscreen.reveal_line(entry)))
        story.save_state(state)
        return self._announce(conversation_id, setup, state, messages)

    def _announce(self, conversation_id: int, setup: dict, state: dict, messages: list[tuple[str, str]]) -> dict:
        """Guarda los avisos de la pausa (parte nueva, fin de capítulo) y se los da a la página con el objetivo."""
        for role, content in messages:
            self.store.add_message(conversation_id, role, content)
        return {"mensajes": [{"role": role, "content": content} for role, content in messages],
                "objetivo": state.get("objetivo") or self._goal(setup, state)}

    def _memory_sections(self, story: Story, setup: dict, state: dict) -> list[tuple[str, list[str]]]:
        """Toda la memoria de la partida, por apartados, para el repaso entre partes. Lo archivado en el Diario no
        entra (el jugador lo ha apartado). De lo más antiguo a lo más reciente: si hay que condensar, se condensa
        antes lo antiguo."""
        world = setup.get("mundo") or {}
        diary = memory.load(story.diary_path)
        archived = {memory.without_turn(a) for a in diary[memory.ARCHIVE]}
        chronicle = [c for c in story.load_chronicle() if memory.without_turn(c) not in archived]
        n, goal = self._part(setup, state)
        hilos = threads.load(story.threads_path)
        faces = []
        for c in story.characters.all():
            if not c.sections.get(ROLE):
                continue
            bits = [f"papel: {c.sections[ROLE]}"]
            if c.sections.get(WANTS):
                bits.append(f"quiere: {c.sections[WANTS]}")
            if c.sections.get(arcs.LINKS):
                bits.append("lazos: " + " ".join(c.sections[arcs.LINKS].split()))
            last = state.get("ultimo_turno_visto", {}).get(c.name)
            bits.append(f"visto por última vez en el turno {last}" if last else "aún no ha salido en escena")
            bits += [memory.without_turn(m) for m in c.memories[-3:]]
            faces.append(f"{c.name}: " + "; ".join(" ".join(str(b).split()) for b in bits))
        moves = [f"{m['nombre']} movió ficha fuera de escena ({'le salió bien' if not m.get('invertida') else 'se le torció'})"
                 for m in state.get("movimientos", [])]
        situation = [f"Objetivo final: {world['objetivo_final']}" if world.get("objetivo_final") else "",
                     f"Objetivo de la parte {n}, que termina: {goal}" if goal else "",
                     f"Secreto del mundo (el protagonista ha visto {state.get('pistas', 0)} pistas): {world['secreto']}"
                     if world.get("secreto") else "",
                     offscreen.threat_line(state.get("amenaza", 0))]
        return [("Lo que pasó hace tiempo (resumen)", story.load_summary()),
                ("Los pasos de la aventura", story.load_log()),
                ("Crónica, turno a turno", chronicle),
                ("Lo que el jugador quiere tener siempre presente", diary[memory.ALWAYS]),
                ("Hilos abiertos", [threads.text_of(t) for t in hilos[threads.OPEN]]),
                ("Decisiones del protagonista", [d["texto"] for d in state.get("decisiones", [])]),
                ("Los rostros", faces),
                ("Fuera de escena", moves),
                ("Rumores que corren", [threads.text_of(r["hilo"]) + f" ({r['estado']}"
                                        + ("" if r.get("oido", True) else ", aún no ha salido en la historia") + ")"
                                        for r in rumors.live(state)]),
                ("Dónde estamos", situation),
                # lo último, para que el repaso no sitúe al protagonista donde estaba hace tres turnos (pruebas)
                ("Ahora mismo (lo que vale para saber dónde está y con quién)", [
                    f"Lugar: {state['lugar']}" if state.get("lugar") else "",
                    "En escena: " + ", ".join(state.get("presentes", [])) if state.get("presentes") else "",
                    f"Tema de la escena: {state['tema']}" if state.get("tema") else "",
                    *[f"Último turno: {memory.without_turn(c)}" for c in chronicle[-3:]]])]

    @staticmethod
    def _act(kinds: list[str], step: int) -> str:
        """«Acto II · » para las mini-misiones de las 9Qs (según los sucesos que van antes); "" en lo demás."""
        if step >= len(kinds) or kinds[step] != "mision" or "climax" not in kinds:
            return ""
        before = kinds[:step].count("suceso")
        if kinds.count("suceso") == 1 and kinds.count("mision") > 3:  # forma 3, media: dos actos separados por el giro
            return ("Acto I · ", "Acto II · ")[before]
        if kinds.count("suceso") < 3:  # la corta es un solo acto
            return ""
        return ("Acto I · ", "Acto II · ", "Acto II · ", "Acto III · ")[min(before, 3)]

    def _log_step(self, story: Story, state: dict, setup: dict, steps: list, kinds: list[str], step: int,
                  turn: int) -> None:
        """Apunta en aventura.md cómo terminó el paso: lo que la crónica recogió mientras duraba (sin llamar a la IA)."""
        since = state.get("inicio_paso", 0)
        facts = [line.partition(") ")[2] for line in story.load_chronicle()
                 if line.startswith("(Turno ") and since <= int(line[7:].partition(")")[0] or 0) <= turn]
        result = " ".join(facts[-3:]) or "pasó sin nada destacado."
        story.add_log(state.get("aventura", 1), f"{self._act(kinds, step)}{steps[step][0]}: {result}")

    def _prepare_missions(self, story: Story, setup: dict, step: int, state: dict | None = None,
                          summary: str = "") -> dict:
        """Al llegar a un gran momento (lo que mueve el mundo o el clímax), con lo que ya ha pasado: la IA concreta
        cómo ocurre ese momento en esta historia (se guarda en state["momentos"], si llega `state`) y prepara los
        lugares de las mini-misiones que vienen detrás (hasta el siguiente suceso o el clímax). Una sola llamada.
        Si la IA falla, el narrador sigue con la plantilla e improvisa los lugares."""
        kinds, world = self._kinds(setup), setup["mundo"]
        missing, first = 0, 0
        if setup.get("duracion") in DURATIONS:
            after = kinds[step + 1:]
            coming = next((i for i, k in enumerate(after) if k != "mision"), len(after))
            start = mission_index(kinds, step + 1)
            missing = max(0, start + coming - len(world.get("localizaciones", []))) if coming else 0
            first = start + coming - missing
        steps = self._steps(setup, state)
        event = steps[step] if state is not None and step < len(steps) else ()
        if not missing and not event:
            return setup
        moment = {0: "enlace", 1: "revelacion"}.get(kinds[:step].count("suceso"), "crisis")
        told = story.load_log()[-LOG_SENT:] + story.load_chronicle()[-6:]
        if summary:  # el repaso de toda la memoria (la pausa entre partes): va primero, es lo que más pesa
            told.insert(0, f"Repaso de toda la historia hasta aquí: {summary}")
        pending = threads.load(story.threads_path)[threads.OPEN]
        if pending:
            told.append("Hilos que siguen abiertos: " + " ".join(threads.text_of(t) for t in pending))
        if state is not None and (chosen := decisions.story_line(state.get("decisiones", []))):
            told.append(chosen)
        if state is not None:
            told.append(f"Pistas del secreto que ha visto el protagonista: {state.get('pistas', 0)}.")
        if fixed := memory.always_line(memory.load(story.diary_path)):
            told.append(fixed)
        part = {} if event and kinds[step] == "suceso" else None  # empieza una parte nueva
        try:
            act = omens.act_card(setup, kinds[:step + 1].count("suceso") + 1) if part is not None else ""
            with self._measure(story, "parte"):
                new, happens = prepare_event(self.client, setup, "\n".join(told), first, missing, moment,
                                             self.used_names.recent(), event, part, act)
        except (OSError, ValueError):
            return setup
        if happens:
            state.setdefault("momentos", {})[str(step)] = happens
        if part:
            n = kinds[:step + 1].count("suceso") + 1
            if part.get("cierre"):
                story.add_log(state.get("aventura", 1), f"Cierre de la parte {n - 1}: {part['cierre']}")
            if part.get("objetivo"):
                state.setdefault("partes", {})[str(n)] = tidy_goal(part["objetivo"])
        if not new:
            return setup
        # si faltaban lugares de antes (una llamada fallida), se rellenan en orden
        world = world | {"localizaciones": world.get("localizaciones", [])[:first] + new}
        setup = setup | {"mundo": world}
        story.save_setup(setup)
        self.used_names.add(*(p.partition(":")[0] for p in new))
        return setup

    def _progress_view(self, setup: dict, state: dict) -> dict | None:
        """Por dónde va la aventura, sin spoilers (solo números): {"aventura", "paso", "total"} o, tras el clímax,
        {"aventura", "terminada": True}. None si la partida no tiene pasos."""
        steps = self._steps(setup)
        if not steps or rumors.free(setup):  # el modo libre no tiene pasos que contar
            return None
        i, n = min(state.get("paso", 0), len(steps) - 1), state.get("aventura", 1)
        return {"aventura": n, "terminada": True} if i == len(steps) - 1 else {"aventura": n, "paso": i + 1,
                                                                             "total": len(steps) - 1}

    def _clock_view(self, setup: dict, state: dict) -> dict | None:
        clock = self._climax_clock(setup, state)
        return {"valor": clock, "total": CLIMAX_CLOCK} if clock is not None else None

    def close_story(self, conversation_id: int) -> bool:
        """«Cerrar la historia» (modo libre): dos turnos más, el desenlace con lo que más pesa y el clímax, y luego el
        epílogo; después la partida se cierra (como «Terminar aquí»). False si no es una partida libre en juego."""
        story = self.story(conversation_id)
        setup, state = story.load_setup() or {}, story.load_state()
        if (self.store.get(conversation_id) is None or not rumors.free(setup) or state.get("paso", 0) < 1
                or "cierre" in state or state.get("final") or state.get("terminada")):
            return False
        state["cierre"] = 0
        state.pop("tejer", None)  # ya no hace falta cerrar capítulo
        story.save_state(state)
        return True

    def end_story(self, conversation_id: int) -> bool:
        """«Terminar aquí»: el próximo turno, el narrador cuenta el epílogo y la partida se cierra."""
        story = self.story(conversation_id)
        state = story.load_state()
        if not state.pop("fin_aventura", False) or self.store.get(conversation_id) is None:
            return False
        state["final"] = "epilogo"
        story.save_state(state)
        return True

    def next_adventure(self, conversation_id: int) -> dict | None:
        """«Otra aventura»: una carta decide qué cambia en el mundo y una tirada nueva trae amenazas, misión,
        lugares y pasos nuevos, con el mismo mundo y los mismos personajes. Devuelve {"mensajes"} o {"error"}."""
        story = self.story(conversation_id)
        setup, state = story.load_setup(), story.load_state()
        if not setup or not setup.get("mundo") or not state.get("fin_aventura") or self.store.get(conversation_id) is None:
            return None
        tidied = self._tidy_memory(story, setup, state)  # antes de nada, la memoria en orden (tidy.py)
        decks = state.get("mazos") or new_decks(self.rng)
        change = draw_vision(decks, self.rng)
        # una tirada de la historia nueva: con las mismas cartas, la segunda aventura repetía el rumbo de la primera
        setup = {k: v for k, v in setup.items() if not k.startswith(omens.SETUP_KEY.format("acto"))}
        setup |= omens.draw_story({"duracion": setup.get("duracion", "")}, self.rng)
        spread = omens.world_spread(setup)  # una sola tirada: la nueva de la historia
        characters = story.characters.all()
        people = [f"{c.name} ({c.sections[ROLE]})" if c.sections.get(ROLE) else c.name for c in characters]
        told = story.load_summary()[-SUMMARY_SENT:] + story.load_log()[-LOG_SENT:] + story.load_chronicle()[-6:]
        if chosen := decisions.story_line(state.get("decisiones", [])):
            told.append(chosen)
        if fixed := memory.always_line(memory.load(story.diary_path)):
            told.append(fixed)
        # como en el primer mundo: elementos de esta aventura, papeles nuevos (los de personaje mandan) y giros sembrados
        chosen = elements.choose(setup, self.rng)
        main_key = plots.of(setup)[0]  # aventura nueva, tipo de trama nuevo (sin repetir el anterior al azar)
        setup["trama_tipo"] = plot_types.choose(main_key, setup, self.rng, avoid=setup.get("trama_tipo", ""),
                                                chosen_elements=chosen)
        if wants_romance(setup) and not setup.get("romance_tipo"):  # el romance sigue siendo del mismo tipo
            setup["romance_tipo"] = romance.choose(setup, self.rng)
        setup["papeles"] = plots.deal_roles(setup, chosen, self.rng)
        shape = new_shape(setup.get("duracion", ""), self.rng, setup)
        setup["rotacion"] = shape["rotacion"]
        setup["estructura_ambiente"] = shape.get("estructura_ambiente", "")
        # aventura nueva, arranque nuevo (starts.py): sorteado siempre, sin repetir el de la anterior
        setup["comienzo_tipo"] = starts.choose({k: v for k, v in setup.items() if k != "comienzo"}, main_key, self.rng,
                                               [setup["mundo"].get("comienzo", ""), *starts.recent(self.recent_starts)[-1:]])
        try:
            world, faces, changed = generate_next(self.client, setup, "\n".join(told), people, change, spread,
                                                  self.used_names.recent(), seeded=chosen, here=state.get("lugar", ""))
        except (OSError, ValueError) as e:
            return {"error": f"No se pudo preparar la siguiente aventura: {e}"}
        world |= shape | {"comienzo": setup.pop("comienzo_tipo", "")}
        setup.pop("rotacion", None)
        setup.pop("estructura_ambiente", None)
        starts.remember(self.recent_starts, world["comienzo"])
        self._cast_next(story, characters, faces, world, setup)
        steps, dealt = self._deal_steps(setup | {"mundo": world}, decks, chosen)
        healed = (conseq.heal(state.get("consecuencias") or [], "moderada")
                  + conseq.heal(state.get("consecuencias") or [], "leve"))
        if setup.get("intensidad") == "suave":  # en suave, ni las graves se quedan para siempre (Miguel)
            healed += conseq.heal(state.get("consecuencias") or [], "grave")
        for key in ("fin_aventura", "reloj", "climax_resuelto", "prueba", "turnos_en_paso", "momentos", "partes", "tema", "amenaza", "arcos", "probado",
                    "tejer", "repaso", "halladas", "plazo", "opuesto", "objetos", "reto", "pide_cierre", "objetivos_paso", "claves_paso", "desenlace"):
            state.pop(key, None)
        state |= {"mazos": decks, "tirada": spread, "cartas_pasos": steps, "paso": 0,
                  "elementos": dealt,
                  "inicio_paso": state.get("turno", 0) + 1,
                  "aventura": state.get("aventura", 1) + 1, "objetivo": world["objetivo"].rstrip(".")}
        story.save_setup(setup | {"mundo": world})
        story.save_state(state)
        self.used_names.add(*(f["nombre"] for f in faces), *(p.partition(":")[0] for p in world["localizaciones"]))
        messages = [*([tidied] if tidied else []),
                    f"**El mundo cambia** · {label(change['carta'], change['invertida'])}" + (f"\n\n{changed}" if changed else ""),
                    *(f"Se te cura: {conseq.label(h)}" for h in healed),
                    "**La tirada de esta aventura** · " + " · ".join(f"{c['titulo']}: {c['carta']}"
                                                                    for c in omens.spread_view(setup)),
                    f"**Nueva aventura** · {world['resumen']}" if world.get("resumen") else "**Nueva aventura**"]
        for m in messages:
            self.store.add_message(conversation_id, "tarot", m)
        return {"mensajes": messages, "objetivo": state["objetivo"], "consecuencias": self._consequences_view(state),
                "progreso": self._progress_view(setup | {"mundo": world}, state)}

    def _tidy_memory(self, story: Story, setup: dict, state: dict) -> str:
        """«Otra aventura»: la IA lee toda la memoria y la limpia (tidy.py): un resumen coherente de lo vivido en
        lugar de los trozos, hilos resueltos cerrados, momentos sin peso al Archivo y contradicciones corregidas.
        Lo fijado y lo tocado a mano no se toca. Cambia `state` (hilos y lo cierto) sin guardarlo; devuelve la línea
        para el jugador ("" si no se hizo nada o la IA falló: entonces la memoria se queda como estaba)."""
        diary = memory.load(story.diary_path)
        archived = {tidy.norm(a) for a in diary[memory.ARCHIVE]}
        chronicle = story.load_chronicle()
        shown = [i for i, c in enumerate(chronicle) if tidy.norm(c) not in archived][-tidy.CHRONICLE_SHOWN:]
        hilos = threads.load(story.threads_path)
        items = {"R": story.load_summary(), "C": [chronicle[i] for i in shown], "H": list(hilos[threads.OPEN]),
                 "V": list(state.get("cierto", []))}
        if not any(items.values()):
            return ""
        numbered_titles = {"Lo que pasó hace tiempo (resumen)", "Crónica, turno a turno",
                           "Lo que el jugador quiere tener siempre presente", "Hilos abiertos"}
        context = review.digest([s for s in self._memory_sections(story, setup, state) if s[0] not in numbered_titles])
        pinned = [memory.without_turn(p) for p in diary[memory.ALWAYS]]
        try:
            with self._text_turn(), self._measure(story, "limpieza"):
                answer = tidy.ask(self.client, items, pinned, context, setup.get("nombre", ""))
        except (OSError, ValueError):
            return ""
        hand = set(state.get("a_mano", [])) | {tidy.norm(p) for p in pinned}
        done = tidy.plan(answer, items, hand)
        with self._analysis_lock:
            for (kind, i), text in done["corregir"].items():
                if kind == "C":
                    chronicle[shown[i]] = tidy.with_turn(chronicle[shown[i]], text)
                elif kind == "H":
                    hilos[threads.OPEN][i] = tidy.with_turn(hilos[threads.OPEN][i], text)
                elif kind == "V":
                    state["cierto"][i] = text
                else:
                    items["R"][i] = text
            diary[memory.ARCHIVE] += [chronicle[shown[i]] for i in sorted(done["archivar"])]
            threads.update(hilos, [], [i + 1 for i in done["cerrar"]], state.get("turno", 0))
            if done["historia"]:  # el resumen nuevo sustituye a los trozos (lo corregido a mano se queda)
                old = story.load_summary()
                if old:
                    backup = story.summary_path.with_name("resumen-anterior.md")
                    with backup.open("a", encoding="utf-8") as f:
                        f.write(f"\n## Antes de la aventura {state.get('aventura', 1) + 1}\n\n"
                                + "".join(f"- {line}\n" for line in old))
                kept = [r for r in items["R"] if tidy.norm(r) in hand]
                items["R"] = kept + [f"(Aventuras 1-{state.get('aventura', 1)}) {done['historia']}"]
            story.save_summary(items["R"])
            story.save_chronicle(chronicle)
            threads.save(story.threads_path, hilos)
            memory.save(story.diary_path, diary)
        return tidy.message(done)

    @staticmethod
    def _cast_next(story: Story, characters: list[Character], faces: list[dict], world: dict, setup: dict) -> None:
        """Los rostros de la nueva aventura: los que ya existían cambian de papel (el interés romántico lo sigue
        siendo); los nuevos nacen con su ficha. Los que no tienen papel en esta aventura se quedan sin él."""
        romance = ROMANCE_ROLE[1]
        roles = {}
        for face in faces:
            known = CharacterBook.find(face["nombre"], characters)
            if known is None:
                known = Character(face["nombre"], face.get("quien", ""), {THOUGHTS: "", MEMORIES: ""}
                                  | ({PRONOUNS: face["pronombres"]} if face.get("pronombres") else {}))
                known.set_feelings(dict(feel.START) | {name: feel.CUSTOM_START for name, _ in custom_feelings(world)})
                characters.append(known)
            roles[known.name] = face
        for c in characters:
            was_romantic = c.sections.get(ROLE, "").endswith(romance)
            face = roles.get(c.name)
            role = face["papel"] if face else ""
            if was_romantic:
                role = f"{role} y {romance}" if role else romance
            c.sections[ROLE] = role
            if face:
                for section, key in ((SEEMS, "aparenta"), (WANTS, "quiere"), (HIDES, "oculta"), (COMPASS, "brujula"),
                                     (JOB, "oficio"), (FOR_YOU, "contigo")):
                    if face.get(key):
                        c.sections[section] = face[key]
            story.characters.save(c)
        world["rostros"] = [f"{c.name}: {c.sections[ROLE]}" for c in characters if c.sections.get(ROLE)]
