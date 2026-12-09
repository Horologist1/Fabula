// Markdown → HTML con marked; DOMPurify quita cualquier <script> u HTML peligroso que pudiera escribir el modelo
const render = (md) => DOMPurify.sanitize(marked.parse(md));
const $ = (id) => document.getElementById(id);
const log = $("log"), list = $("list"), form = $("form"), text = $("text"), send = $("send");

// Si algo falla en la página, se avisa en el chat en vez de quedarse en blanco
function showPageError(message) {
  const div = document.createElement("div");
  div.className = "msg note";
  div.textContent = "Algo ha fallado en la página (" + message + "). Pulsa «+ Nueva partida» o vuelve a abrir la partida.";
  log.append(div);
}
window.addEventListener("error", (e) => showPageError(e.message));
window.addEventListener("unhandledrejection", (e) => showPageError(e.reason?.message || String(e.reason)));
const OPENING_SHOWN = "(Sigue la historia)";  // el turno que abre el narrador al empezar una parte (chat.OPENING_SHOWN)
let currentId = null;  // null = partida nueva que aún no existe en el servidor

async function api(method, url, body) {
  const resp = await fetch(url, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body && JSON.stringify(body) });
  if (!resp.ok) throw new Error("HTTP " + resp.status);
  return resp;
}

// Avisos de cartas y objetos (Miguel, 9 dic): lo que consigues se distingue, y cada carta dice para qué sale
// las cartas que entran en juego ya dicen lo que traen (Miguel, 9 dic: «no se sacan, se juegan»); solo la prueba se explica
const TAROT_WHY = [
  [/^\*\*Elemento: [^*]+\*\* · [^—]*, invertida —/, "Entra en la historia y juega en tu contra (la carta ha salido invertida)."],
  [/^\*\*Elemento: /, "Entra en la historia y juega a tu favor (la carta ha salido del derecho)."],
  [/^\*\*Prueba de /, "Tu carta contra la del mundo: la del palo de la prueba gana a las demás; si no, cuenta el número."],
];
function tarotKind(div, content) {
  if (/^\*\*(Consigues|Has conseguido)/.test(content)) return div.classList.add("item");
  if (/^Ya no tienes/.test(content)) return div.classList.add("item", "gone");
  const played = /^\*\*(Entra en juego|El mundo (juega|saca))/.test(content) && content.match(/\*([^*]+)\* —/);
  if (played) {  // la carta que se juega, pequeña al lado: se ve que es una carta de verdad
    div.classList.add("played-card");
    div.prepend(tarotImg(...cardOf(played[1])));
    return;
  }
  const why = TAROT_WHY.find(([re]) => re.test(content));
  if (why) div.append(el("small", "why", why[1]));
}
function bubble(role, content) {
  const div = document.createElement("div");
  div.className = "msg " + role;
  if (role === "user") div.textContent = content;  // textContent, nunca innerHTML: evita inyectar HTML
  else if (role === "thought") thoughtBubble(div, content);
  else div.innerHTML = render(content);
  if (role === "assistant" || role === "thought") markNames(div);  // nombres conocidos, con su globo (y su ficha al pulsar)
  if (role === "tarot") tarotKind(div, content);
  log.append(div);
  log.scrollTop = log.scrollHeight;
  return div;
}

async function refreshList() {
  const items = await (await api("GET", "/conversations")).json();
  list.replaceChildren(...items.map((c) => {
    const li = document.createElement("li");
    li.classList.toggle("active", c.id === currentId);
    const open = document.createElement("button");
    open.className = "open"; open.textContent = c.title; open.title = c.title;
    open.onclick = () => openConversation(c.id);
    const del = document.createElement("button");
    del.className = "del"; del.textContent = "×"; del.setAttribute("aria-label", "Borrar «" + c.title + "»");
    del.onclick = () => removeConversation(c.id, c.title);
    li.append(open, del);
    return li;
  }));
  if (!items.length) list.innerHTML = '<li class="empty">Aún no hay partidas guardadas.</li>';
  $("deleteAll").hidden = !items.length;
  $("clear").hidden = $("folder").hidden = $("shareBtn").hidden = !items.some((c) => c.id === currentId);
}

// --- nueva historia: tipo, tono, protagonista → mundo (vista previa) → primer turno ---
// tramas: las seis primeras tienen plantilla (plots.py); las demás, y la que se escriba, las inventa la IA
const GENRES = ["Aventura", "Romance", "Misterio", "Terror", "Thriller", "Cozy / slice of life",
                "Venganza", "Golpe o atraco", "Secretos de familia", "Intriga política", "Supervivencia", "Competición"];
const MAX_GENRES = 2;  // la principal y, como mucho, un hilo (Miguel, 7 dic)
const SETTINGS = ["Fantasía", "Ciencia ficción", "Cuento de hadas", "Postapocalíptica", "Cyberpunk", "Histórica",
                  "Contemporánea urbana", "Pueblo o vida rural", "Instituto o universidad", "Guerra"];
const MAX_SETTINGS = 2;
// el tono (world.REGISTERS): marca la escala de los conflictos
const REGISTERS = {
  // en lenguaje de jugador: qué clase de cosas pasan, cómo te trata la gente y cuánto duele (Miguel, 9 dic)
  neutro: "Equilibrado. Hay peligro de verdad, pero también humor y momentos de calma. Unos te echan una mano y otros te la juegan, y casi todo tiene arreglo si te esfuerzas.",
  amable: "Problemas pequeños y cercanos: un favor, un malentendido, algo que se ha perdido. La gente tiene sus manías, pero nadie es cruel y nadie muere; hasta los rivales tienen sus razones. Mucho humor y pequeñas maravillas.",
  drama: "Peligro y tensión de verdad, movidos por pasiones: poder, amor, culpa, venganza. Hay quien te quiere mal y lo que decides tiene consecuencias. La historia aprieta y te deja respirar antes del golpe.",
  melancolico: "Una historia de pérdida y recuerdos: lo que importa ya se perdió o se está perdiendo. Hay peligro, pero pesa más la nostalgia que el miedo. Ritmo pausado, silencios y pequeños consuelos.",
  oscuro: "Peligro y crueldad de verdad: hay gente cruel, las pérdidas duelen y algunas decisiones tienen un precio terrible. En un cuento, un cuento oscuro de los de antes. Lo explícito que se cuente lo marca la intensidad.",
};
// un ejemplo de cómo suena cada narrador (models/narrator_prompt.py: NARRATOR_STYLES)
const NARRATORS = {
  // la misma escena en cada voz (como narrator_prompt.STYLE_EXAMPLES): vale para cualquier época y lugar
  "clásico": "«Llueve. Junto a tu puerta te espera alguien con una mano escondida a la espalda. Cuando te ve, tarda un momento en sonreír.»",
  noir: "«Llueve, como siempre que alguien viene a pedir algo. En tu puerta hay una figura con una mano a la espalda. Nadie esconde así las buenas noticias.»",
  bardo: "«Llovía aquella tarde como llueve cuando algo va a empezar, y en tu misma puerta te esperaba alguien con una mano escondida a la espalda. Tardó en sonreír, y bien que hizo: lo que traía no era para recibirlo con prisas.»",
  acogedor: "«Llueve con ganas, y en tu puerta te espera alguien con el pelo pegado a la frente y algo escondido a la espalda. —¡Por fin! Te traigo una cosa —dice, y se le escapa la risa—. Pero entra, que te calas, que hay algo caliente esperando y esto se abre mejor sentados.»",
  "romántico": "«Te espera en tu puerta, empapada y sin prisa. Cuando te acercas no da un paso atrás, y no sabes si tiembla por el frío o por lo que esconde a la espalda.»",
};
const storyForm = $("story"), worldCard = $("worldCard");
// Coloca la explicación de un «?» encima (o debajo, si arriba no cabe por el índice fijo), siempre dentro de la ventana
function placeTip(help) {
  const tip = help.querySelector(".tip"), r = help.getBoundingClientRect();
  const w = tip.offsetWidth, h = tip.offsetHeight, top = ($("storyNav")?.getBoundingClientRect().bottom || 0) + 8;
  tip.style.left = Math.max(8, Math.min(r.left + r.width / 2 - w / 2, innerWidth - w - 8)) + "px";
  tip.style.top = (r.top - h - 8 >= top ? r.top - h - 8 : r.bottom + 8) + "px";
}
// Las explicaciones entre paréntesis del creador pasan a un «?»; «obligatoria» y «opcional» se quedan a la vista
storyForm.querySelectorAll("legend > small, label.check span > small").forEach((small) => {
  let text = small.textContent.trim().replace(/^\(|\)$/g, "");
  const tag = text.match(/^(obligatoria|opcional)(: |$)/);
  const parent = small.parentNode;
  if (tag) { parent.insertBefore(el("span", "tag", tag[1]), small); text = text.slice(tag[0].length); }
  if (text) {
    const help = el("span", "help", "?");
    help.tabIndex = 0;
    help.setAttribute("aria-label", text);
    // cada «·» es una línea: la idea arriba y, debajo, una tabla con cada opción a la izquierda y lo que hace a la
    // derecha (Miguel, 7 dic: antes cada línea saltaba donde caía y costaba leerlo)
    const tip = el("span", "tip");
    const lines = text.split(" · "), up = (t) => t.charAt(0).toUpperCase() + t.slice(1);
    lines.forEach((line, n) => {
      const [name, rest] = line.split(/: (.*)/s);
      if (n && rest && name.length <= 24) tip.append(el("b", "tip-name", up(name)), el("span", "tip-text", up(rest)));
      else tip.append(el(n || lines.length === 1 ? "span" : "b", "tip-line", up(line)));
    });
    help.append(tip);
    help.addEventListener("mouseenter", () => placeTip(help));
    help.addEventListener("focus", () => placeTip(help));
    parent.insertBefore(help, small);
  }
  small.remove();
});
// Los pasos para crear la partida, numerados, con el actual señalado y los anteriores hechos.
// `go(n)`: qué pasa al pulsar el paso n (null: ese paso no se puede pulsar desde aquí)
const CREATE_STEPS = ["Tu historia", "Tu mundo", "Tu personaje", "Antes de empezar"];  // nombres de Miguel, 7 dic
function showSteps(nav, current, go) {
  const ol = el("ol");
  CREATE_STEPS.forEach((name, n) => {
    const li = el("li", n < current ? "done" : n === current ? "on" : "");
    li.append(el("span", "num", n < current ? "✓" : String(n + 1)), el("span", null, name));
    if (n === current) li.setAttribute("aria-current", "step");
    if (go(n)) { li.classList.add("go"); li.onclick = go(n); }
    ol.append(li);
  });
  nav.replaceChildren(ol);
}
const storySteps = [...storyForm.querySelectorAll(".step-box")];
let formStep = -1;
function markStep() {
  if (!storyForm.isConnected) return;  // el formulario no está en la página (ya se creó el mundo)
  const top = $("storyNav").getBoundingClientRect().bottom + 20;
  let current = 0;
  storySteps.forEach((box, n) => { if (box.getBoundingClientRect().top <= top) current = n; });
  if (current === formStep) return;
  formStep = current;
  showSteps($("storyNav"), 0, () => null);
}
$("log").addEventListener("scroll", markStep, { passive: true });
window.addEventListener("scroll", markStep, { passive: true });
// lo de la tarjeta del mundo se busca dentro de ella: así funciona aunque no esté en la página en ese momento
const inWorld = (id) => worldCard.querySelector("#" + id);

// chips: casillas (varias) para géneros, radios (una) para la intensidad
function chips(container, type, name, values, checked) {
  container.replaceChildren(...values.map((v) => {
    const label = document.createElement("label"), input = document.createElement("input");
    input.type = type; input.name = name; input.value = v;
    input.defaultChecked = checked.includes(v);  // "default": así reset() vuelve a marcarlo
    label.append(input, v);
    return label;
  }));
}
chips($("genres"), "checkbox", "genre", GENRES, []);
// retratos de la IA o imágenes propias: una cosa u otra (las propias se pueden poner siempre desde las fichas)
$("portraits").addEventListener("change", () => { if ($("portraits").checked) $("ownPortraits").checked = false; });
$("ownPortraits").addEventListener("change", () => { if ($("ownPortraits").checked) $("portraits").checked = false; });
// el estilo de los retratos, solo si los pinta la IA; «Otro…» abre un campo para escribirlo
const showPortraitStyle = () => {
  $("portraitStyleRow").hidden = !$("portraits").checked;
  $("portraitStyleOtherBox").hidden = $("portraitStyle").value !== "otro";
};
for (const id of ["portraits", "ownPortraits", "portraitStyle"]) $(id).addEventListener("change", showPortraitStyle);
const pickedPortraitStyle = () => $("portraitStyle").value === "otro" ? $("portraitStyleOther").value.trim()
                                                                       : $("portraitStyle").value;
chips($("intensity"), "radio", "intensity", ["suave", "media", "intensa"], ["media"]);
// intensa: aviso de contenido adulto; suave: el protagonista no puede morir (como world.can_die)
const INTENSE_NOTE = "Contenido adulto explícito: violencia y sexo con detalle. Solo para mayores de 18.";
function showIntensity() {
  const level = picked("intensity", "media");
  $("intenseNote").hidden = level !== "intensa";
  $("softNote").hidden = level !== "suave";
  if (level === "suave") $("death").checked = false;
  $("deathRow").hidden = level === "suave";  // en suave sobra: ya se sabe que no puede morir
}
$("intensity").addEventListener("change", showIntensity);
chips($("fantasy"), "radio", "fantasy", ["ninguna", "contenida", "equilibrada", "desbordante"], ["contenida"]);
chips($("settings"), "checkbox", "setting", SETTINGS, []);
chips($("register"), "radio", "register", Object.keys(REGISTERS), ["neutro"]);
$("register").querySelectorAll("label").forEach((l) => {  // «melancolico» es la clave; se lee con tilde
  if (l.lastChild.textContent === "melancolico") l.lastChild.textContent = "melancólico";
});
// el valor marcado de un grupo de opciones del formulario (radio), o el de por defecto
const picked = (name, fallback) => storyForm.querySelector('input[name="' + name + '"]:checked')?.value || fallback;
const pickedRegister = () => picked("register", "neutro");
// Protagonista de 14 a 17 años (como world.is_minor): fuera la obsesión, los otros pretendientes, lo oscuro y lo
// intenso; el romance se queda, inocente y solo con alguien de su edad (Miguel, 9 dic)
const isMinor = (age) => /^1[0-7]\b/.test(age || "");
function showAges() {
  const minor = isMinor($("age").value);
  $("minorNote").hidden = !minor;
  $("minorRomance").hidden = !minor;
  $("suitorsOption").hidden = minor;
  if (minor && $("suitors").checked) { $("suitors").checked = false; $("suitors").dispatchEvent(new Event("change")); }
  $("obsessionOption").hidden = minor;  // con un menor, tampoco (está en «Romance»)
  const block = (name, values) => storyForm.querySelectorAll('input[name="' + name + '"]').forEach((i) => {
    const off = minor && values.includes(i.value);
    if (off && i.checked) {
      i.checked = false;
      if (i.type === "radio") storyForm.querySelector('input[name="' + name + '"][value="' + (name === "register" ? "neutro" : "media") + '"]').checked = true;
    }
    i.disabled = off;
  });
  block("register", ["oscuro"]);
  block("intensity", ["intensa"]);
  showIntensity();
  limitGenres();
  // en «Tu personaje» la edad se cambia sin otro mundo entre edades adultas (Miguel, 9 dic): ver showPcAge
}
$("age").addEventListener("change", showAges);
// La tirada de tu historia, al final del formulario, justo antes de «Crear mundo»: 3, 5 o 10 cartas según la duración,
// una por misión (Miguel). Las cartas viajan con lo demás que elijas y el mundo sale de ellas (models/omens.py)
let formStory = {}, formSpread = [], formSlots = [], lastStory = null;
$("storyAgain").onclick = () => drawStory();
$("duration").addEventListener("change", () => { formStory = {}; formSpread = []; drawStory(false); });  // otra tirada, vacía
// Modo libre (Miguel, como Old Greg's): sin misión ni final; la tirada (tres cartas) son rumores (rumors.py).
// Es la cuarta opción de la duración (Miguel: no es una regla, es la forma de la partida); se juega con tres cartas
const isFree = () => picked("duration", "media") === "libre";
const pickedDuration = () => (isFree() ? "corta" : picked("duration", "media"));
const DRAW_HELP = {
  false: "Haz tu tirada para continuar. Cada carta se convertirá en una pieza de tu historia (una persona, un lugar, un objeto, un suceso o un dilema) que descubrirás jugando. Si sale del derecho, juega a tu favor; si sale invertida, en tu contra.",
  true: "Haz tu tirada para continuar. En el modo libre, cada carta es un rumor que correrá por tu mundo: lo sigues si quieres.",
};
function showFree() {
  const free = isFree();
  $("elementsFold").hidden = free;
  storyForm.classList.toggle("free", free);
  $("storyDrawHelp").textContent = DRAW_HELP[free];
}
$("duration").addEventListener("change", showFree);
$("elements").addEventListener("change", () => { if (formSpread.length) drawStory(false); });  // el marcado ocupa un hueco
let freeGame = false;  // partida en modo libre: no hay objetivo fijo, sino lo que persigues (lo deduce la IA)
// (Miguel, 9 dic) los actos y las misiones son estructura interna: la tirada ya no los nombra
const actOf = () => "";
const freeSpread = () => ($("duration")?.isConnected && isFree()) || freeGame;
const spreadCard = (c) => ({ ...c, puesto: c.titulo, significado: c.lectura, titulo: c.n + " · " + c.titulo + actOf(c.acto),
                             lectura: c.sentido + ". " + c.lectura + (c.elemento ? " Trae: " + c.elemento.toLowerCase()
                             + (/invertida/i.test(c.carta) ? ", en tu contra." : ", a tu favor.") : "") });
const pickedMarked = () => [...storyForm.querySelectorAll('input[name="element"]:checked')].map((i) => i.value);
const ownElement = () => (isFree() ? "" : $("ownElement").value.trim());  // el elemento escrito: ocupa un hueco (elements.OWN)
async function drawStory(draw = true) {  // draw=false: no saca cartas (huecos vacíos, o pone al día los elementos)
  try {
    // al tirar, como en una mesa de verdad (Miguel, 9 dic): se recogen las cartas de antes, se reparten una a una
    // boca abajo, se les da la vuelta y luego sale la lectura. Sin animaciones si el sistema las pide reducidas
    const motion = draw && !matchMedia("(prefers-reduced-motion: reduce)").matches;
    const gathered = motion && formSpread.length ? gatherSpread() : null;
    const body = { duracion: pickedDuration(), intensidad: picked("intensity", "media"), elementos: isFree() ? [] : pickedMarked(), elemento_propio: ownElement(), tirar: draw, ...(draw ? {} : formStory) };
    const result = await (await api("POST", "/tirada", body)).json();
    await gathered;
    formStory = result.cartas;
    formSpread = result.tirada.map(spreadCard);
    formSlots = result.huecos;
    showStorySpread(result.nombre);
    if (motion) dealSpread();
  } catch (err) {
    storyForm.querySelector("#storyCards").replaceChildren(el("p", null, "No se pudo hacer la tirada (" + err.message + ")."));
  }
}
// La tirada sobre la mesa, colocada como en el tarot (CSS .story-spread.corta/.media/.larga): huecos vacíos hasta
// «Hacer tirada»; bajo cada carta, su posición y el elemento de la historia que trae
function spreadTable(cards, slots, duration) {
  const table = el("div", "story-spread " + duration);
  const byN = Object.fromEntries(cards.map((c) => [c.n, c]));
  for (const h of slots) {
    const c = byN[h.n], slot = el("div", "story-slot s" + h.n);
    // sin elemento, nada debajo: el rótulo de la carta ya dice su posición (antes salía repetido)
    if (c) slot.append(tcard(c), ...(c.elemento ? [el("b", "slot-element" + (c.elegido ? " mine" : ""), c.elemento + (c.elegido ? " (tuyo)" : ""))] : []));
    else {
      const empty = el("div", "slot-empty", String(h.n));
      empty.title = h.sentido;
      slot.append(empty, el("small", null, h.n + " · " + h.titulo + actOf(h.acto)));
    }
    table.append(slot);
  }
  const crossed = duration === "larga" && byN[2];  // la cruzada va tumbada, sin rótulo: aquí
  const caption = crossed && el("p", "spread-caption", "2 · " + slots[1].titulo + " (la carta cruzada)"
                                + (crossed.elemento ? ": " + crossed.elemento + (crossed.elegido ? " (tuyo)" : "") : ""));
  return [table, caption].filter(Boolean);
}
function showStorySpread(name) {
  $("storyName").textContent = name ? " · " + name : "";
  $("storyAgain").textContent = formSpread.length ? "Otra tirada" : "Hacer tirada";
  $("drawState").textContent = formSpread.length ? "" : "(sin hacer)";
  // mientras falta la tirada, el botón que destaca es «Hacer tirada»; «Crear mundo», apagado (sigue pulsable: avisa)
  $("storyAgain").classList.toggle("primary", !formSpread.length);
  $("storyGo").classList.toggle("waiting", !formSpread.length);
  storyForm.querySelector("#storyCards").replaceChildren(...spreadTable(formSpread, formSlots, pickedDuration()));
  $("storyReading").replaceChildren(...spreadReading(formSpread));
  linkReading($("storyCards"), $("storyReading"));
}
// Tu mundo y Antes de empezar (Miguel, 7 dic: no repetir la lectura): solo la mesa; cada carta da su lectura en el globo
// La animación de la tirada (CSS .dealing/.gathering): las cartas salen apiladas del centro de la mesa, cada una
// vuela a su hueco (--deal), y cuando están todas se voltean por orden (--flip); al final, la lectura fila a fila
function spreadSlots() {
  const table = $("storyCards").querySelector(".story-spread");
  const slots = table ? [...table.querySelectorAll(".story-slot")].filter((s) => s.querySelector(".tcard")) : [];
  const n = (s) => Number((s.className.match(/\bs(\d+)\b/) || [])[1]);
  return [table, slots.sort((a, b) => n(a) - n(b))];
}
function toCenter(table, slots) {  // cuánto hay de cada carta al centro de la mesa (--dx, --dy)
  const box = table.getBoundingClientRect(), cx = box.left + box.width / 2, cy = box.top + box.height / 2;
  for (const slot of slots) {
    const r = slot.querySelector(".tarot-img").getBoundingClientRect();
    slot.style.setProperty("--dx", cx - (r.left + r.width / 2) + "px");
    slot.style.setProperty("--dy", cy - (r.top + r.height / 2) + "px");
  }
}
function gatherSpread() {  // «Otra tirada»: las cartas de antes vuelven al mazo
  const [table, slots] = spreadSlots();
  if (!table) return null;
  if (table.getBoundingClientRect().top < 0) table.scrollIntoView({ block: "nearest", behavior: "smooth" });  // que se vea
  toCenter(table, slots);
  table.classList.add("gathering");
  $("storyReading").classList.add("gathering");
  return new Promise((done) => setTimeout(done, 300));
}
function dealSpread() {
  const [table, slots] = spreadSlots(), reading = $("storyReading");
  reading.classList.remove("gathering");
  if (!table || !slots.length) return;
  toCenter(table, slots);
  const count = slots.length, step = Math.min(120, 600 / count), flipStep = Math.min(90, 450 / count);
  const flipAt = (count - 1) * step + 450, end = flipAt + (count - 1) * flipStep + 320;
  slots.forEach((slot, i) => {
    slot.style.setProperty("--deal", i * step + "ms");
    slot.style.setProperty("--flip", flipAt + i * flipStep + "ms");
    slot.querySelector(".tarot-img").loading = "eager";
    slot.querySelector(".tcard").prepend(el("div", "card-back deal-back"));
  });
  reading.style.setProperty("--reveal", end + "ms");
  reading.querySelectorAll(".reading-row").forEach((row, i) => row.style.setProperty("--i", i));
  table.classList.add("dealing");
  reading.classList.add("revealing");
  setTimeout(() => {
    table.classList.remove("dealing");
    table.querySelectorAll(".deal-back").forEach((b) => b.remove());
    reading.classList.remove("revealing");
  }, end + 50 * count + 400);
}
// Tu tirada en la partida (Miguel, 9 dic): jugadas boca arriba, la de ahora destacada, las que faltan boca abajo
function playedSpread(t) {
  const parts = spreadTable(t.cartas.map(spreadCard), t.huecos, t.duracion);
  parts[0].classList.add("in-play");
  for (const slot of parts[0].querySelectorAll(".story-slot")) {
    const n = Number((slot.className.match(/\bs(\d+)\b/) || [])[1]);
    slot.classList.toggle("now", n === t.ahora);
    slot.classList.toggle("played", t.jugadas.includes(n));
    slot.querySelector(".slot-empty")?.classList.add("face-down");
  }
  return parts;
}
function spreadOnly(cards, slots, duration) {
  const box = el("div", "draw-layout");
  box.append(...spreadTable(cards, slots, duration), el("small", "wv-hint", "Pasa el ratón por una carta para leerla."));
  return box;
}
// Al pasar el ratón por una carta se ilumina su lectura, y al revés: así se lee de un vistazo qué es cada una
function linkReading(table, list) {
  const pair = (n) => [table.querySelector(".story-slot.s" + n), list.querySelector('[data-n="' + n + '"]')].filter(Boolean);
  const on = (n, yes) => pair(n).forEach((e) => e.classList.toggle("lit", yes));
  table.querySelectorAll(".story-slot").forEach((slot) => {
    const n = (slot.className.match(/\bs(\d+)\b/) || [])[1];
    slot.addEventListener("mouseenter", () => on(n, true));
    slot.addEventListener("mouseleave", () => on(n, false));
  });
  list.querySelectorAll("[data-n]").forEach((row) => {
    row.addEventListener("mouseenter", () => on(row.dataset.n, true));
    row.addEventListener("mouseleave", () => on(row.dataset.n, false));
  });
}
// Junto a la mesa, carta a carta (Miguel, 7 dic): qué posición es, qué carta ha caído, qué significa y qué hará
function spreadReading(cards) {
  const last = Math.max(...cards.map((c) => c.n));
  return [...cards].sort((a, b) => a.n - b.n).map((c) => {
    const reversed = /invertida/i.test(c.carta);
    const row = el("div", "reading-row");
    row.dataset.n = c.n;
    const head = el("div", "reading-head");
    head.append(el("span", "reading-num", String(c.n)), el("b", null, c.puesto), el("span", "reading-card", c.carta));
    const meaning = el("p", "reading-meaning", c.significado ? c.significado.charAt(0).toUpperCase() + c.significado.slice(1) + "." : "");
    const what = [];
    if (freeSpread()) what.push("Un rumor que corre por el mundo: " + c.sentido + ".");
    else {
      // (Miguel, 9 dic) sin «Misión N» ni actos: cada carta será una pieza de tu historia (elements.py)
      what.push(c.sentido.charAt(0).toUpperCase() + c.sentido.slice(1) + (c.n === last ? "; marca cómo acaba tu aventura." : "."));
      what.push((c.elemento ? "Será «" + c.elemento + "»" + (c.elegido ? " (el que elegiste)" : "") : "Será una pieza de tu historia")
                + (reversed ? ", en tu contra porque sale invertida." : ", a tu favor porque sale del derecho."));
    }
    row.append(head, meaning, el("p", "reading-effect", what.join(" ")));
    return row;
  });
}
const showRegister = () => { $("registerHelp").textContent = REGISTERS[pickedRegister()]; };
$("register").addEventListener("change", showRegister);
// Lo escrito en «¿Otra?» (Miguel, 9 dic): ocupa un hueco si queda; con el máximo ya marcado no se pierde, va como
// matiz de lo marcado (trama_matiz / ambientacion_matiz, world.kinds). Lo marcado da la forma; si chocan, manda lo escrito
const markedSettings = () => [...storyForm.querySelectorAll('input[name="setting"]:checked')].map((i) => i.value);
const pickedSettings = () => {
  const other = $("settingOther").value.trim(), marked = markedSettings();
  return marked.concat(other && marked.length < MAX_SETTINGS ? [other] : []);
};
const settingNuance = () => (markedSettings().length >= MAX_SETTINGS ? $("settingOther").value.trim() : "");
// el aviso bajo «¿Otra?»: qué hueco ocupa lo escrito o, si ya no cabe, que va de matiz y con qué se puede cambiar
function showOtherNote(note, other, marked, max, room, swap) {
  note.replaceChildren();
  note.hidden = !other;
  if (!other) return;
  if (marked.length < max) return note.append(room);
  const names = marked.map((m) => "«" + m + "»");
  note.append(`Ya tienes ${names.join(" y ")}: «${other}» irá como matiz de ${marked.length > 1 ? "las dos" : "esa"} `
              + "(si algo choca, manda lo que escribes). ¿Prefieres que ocupe el sitio de una? ");
  marked.forEach((m, n) => {
    const b = el("button", "link", "En lugar de " + m);
    b.type = "button";
    b.addEventListener("click", () => swap(m));
    note.append(...(n ? [" · ", b] : [b]));
  });
}
function limitSettings() {  // como los géneros, pero sin orden: al llegar a MAX_SETTINGS, bloquea los demás
  const marked = markedSettings(), full = marked.length >= MAX_SETTINGS;  // lo escrito no bloquea: si no cabe, es matiz
  storyForm.querySelectorAll('input[name="setting"]').forEach((i) => { i.disabled = full && !i.checked; });
  showOtherNote($("settingOtherNote"), $("settingOther").value.trim(), marked, MAX_SETTINGS,
                marked.length ? `Se mezcla a partes iguales con «${marked[0]}».` : "Es tu ambientación.",
                (m) => { storyForm.querySelector(`input[name="setting"][value="${CSS.escape(m)}"]`).checked = false; limitSettings(); });
}
$("settings").addEventListener("change", limitSettings);
$("settingOther").addEventListener("input", limitSettings);
chips($("rhythm"), "radio", "rhythm", ["tranquilo", "equilibrado", "trepidante"], ["equilibrado"]);
// cómo empieza la partida (starts.py): no se elige, se sortea siempre (Miguel, 7 dic)
chips($("narrator"), "radio", "narrator", Object.keys(NARRATORS), ["clásico"]);
const showNarrator = () => {
  $("narratorHelp").textContent = NARRATORS[picked("narrator", "clásico")];
};
$("narrator").addEventListener("change", showNarrator);
// Los botones «Sugerir…»: piden a la IA una lista (ideas, nombres) y la muestran como botones; pinchar uno lo usa
function suggestButton(button, box, { what, again, ask, pick }) {
  button.addEventListener("click", async () => {
    button.disabled = true;
    button.textContent = "Pensando…";
    try {
      const options = await ask();
      box.replaceChildren(...options.map((text) => {
        const b = el("button", "ghost", text);
        b.type = "button";
        b.addEventListener("click", () => pick(text));
        return b;
      }));
      if (!options.length) box.textContent = "No han salido " + what + "; prueba otra vez.";
    } catch (err) {
      box.textContent = "No se pudieron pedir " + what + " a la IA (" + err.message + ").";
    } finally {
      button.disabled = false;
      button.textContent = again;
    }
  });
}
// «Sugerir nombres»: nombres que encajan con lo elegido; cada pulsación, otros
suggestButton(inWorld("nameRoll"), inWorld("nameOptions"), {
  what: "nombres", again: "Otros nombres",
  ask: async () => (await (await api("POST", "/nombres", {
    generos: lastSetup.generos || [], ambientacion: lastSetup.ambientacion || [],  // el formulario ya no está en la página
    tono: lastSetup.tono || "", pronombres: inWorld("pcPron").value, partida: currentId,
  })).json()).nombres,
  pick: (name) => { inWorld("pcName").value = name; },
});
// al cambiar los pronombres, fuera los nombres sugeridos: eran del otro género
inWorld("pcPron").addEventListener("change", () => {
  inWorld("nameOptions").replaceChildren();
  inWorld("nameRoll").textContent = "Sugerir nombres";
});
// «Tu carta»: la personalidad de partida sale de un arcano mayor (persona.py). Obligatoria; el carrusel empieza
// en una al azar (del derecho, idea de Miguel), y se pasan con las flechas o se saca otra al azar (que puede salir invertida)
const PERSONA_TEXT = Object.fromEntries(PERSONAS.map((p) => [p.carta, p]));
let pcPersona = "", personaPicked = false;
const personaMeaning = (v) => { const [name, rev] = cardOf(v); return PERSONA_TEXT[name] ? PERSONA_TEXT[name][rev ? "invertida" : "derecho"] : ""; };
function showPersona(v) {
  pcPersona = v || "";
  const [name, rev] = cardOf(pcPersona);
  const box = inWorld("pcPersona"), text = el("div");
  box.classList.remove("missing");
  const at = PERSONAS.findIndex((p) => p.carta === name);
  inWorld("personaCount").textContent = at >= 0 ? (at + 1) + " de " + PERSONAS.length : "";
  if (!pcPersona) {
    text.append(el("b", null, "Elige tu carta"), el("p", null, "Pasa las cartas con las flechas o sácala al azar."));
    return box.replaceChildren(el("div", "card-back"), text);
  }
  text.append(el("b", null, pcPersona), el("p", null, personaMeaning(pcPersona)));
  box.replaceChildren(tarotImg(name, rev), text);
}
const stepPersona = (d) => {
  const at = PERSONAS.findIndex((p) => p.carta === cardOf(pcPersona)[0]);
  const next = at < 0 ? (d > 0 ? 0 : PERSONAS.length - 1) : (at + d + PERSONAS.length) % PERSONAS.length;
  showPersona(PERSONAS[next].carta);
};
inWorld("pcPortraitTurnOn").onclick = () => {  // vuelve al formulario con «Imágenes» a la vista; retratos no cambia el mundo
  worldCard.remove(); showStorySetup(true);
  $("portraits").closest("section").scrollIntoView({ block: "center" });
};
inWorld("personaPrev").onclick = () => { personaPicked = true; stepPersona(-1); };
inWorld("personaNext").onclick = () => { personaPicked = true; stepPersona(1); };
inWorld("personaRoll").onclick = () => {
  personaPicked = true;
  const card = PERSONAS[Math.floor(Math.random() * PERSONAS.length)].carta;
  showPersona(card + (Math.random() < 0.5 ? ", invertida" : ""));
};
const randomPersona = () => PERSONAS[Math.floor(Math.random() * PERSONAS.length)]?.carta || "";
showPersona(randomPersona());

const showRomance = () => {  // «Sin romance» apaga el interés romántico
  const off = $("noRomance").checked;
  $("interest").disabled = $("interestPron").disabled = off;
  $("interestRow").style.opacity = off ? 0.5 : "";
  $("suitors").disabled = off;  // «Más de un pretendiente» (suitors.py): sin romance, tampoco
  $("suitorsOption").style.opacity = off ? 0.5 : "";
  $("suitorsRow").hidden = off || !$("suitors").checked;
  $("obsession").disabled = off;  // sin romance, tampoco obsesión
  $("obsessionOption").style.opacity = off ? 0.5 : "";
};
$("noRomance").addEventListener("change", showRomance);
$("suitors").addEventListener("change", showRomance);
chips($("prose"), "radio", "prose", ["directa", "equilibrada", "elaborada"], ["equilibrada"]);
chips($("duration"), "radio", "duration", ["corta", "media", "larga", "libre"], ["media"]);
// elementos de la historia: la clave va al servidor; el nombre, en la casilla. La lista la pone el servidor al
// servir la página (elements.NAMES), así solo se escribe en un sitio
chips($("elementsPeople"), "checkbox", "element", Object.keys(ELEMENTS).filter((k) => ELEMENT_PEOPLE.includes(k)), []);
chips($("elementsTwists"), "checkbox", "element", Object.keys(ELEMENTS).filter((k) => !ELEMENT_PEOPLE.includes(k)), []);
chips($("creatures"), "checkbox", "creature", Object.keys(CREATURES), []);
$("elements").querySelectorAll("label").forEach((l) => { l.lastChild.textContent = ELEMENTS[l.firstChild.value] || CREATURES[l.firstChild.value]; });
const pickedCreatures = () => [...storyForm.querySelectorAll('input[name="creature"]:checked')].map((i) => i.value);
// «Criaturas sobrenaturales» en las reglas (Miguel, 9 dic): la casilla (desmarcada por defecto) y cuáles, todas al marcarla. Lo desmarcado
// no se puede pedir «sí o sí» ni ser en «Tu personaje»; con la fantasía en «ninguna», no hay ninguna (creatures.py)
chips($("supernaturalKinds"), "checkbox", "supernaturalKind", Object.keys(SUPERNATURAL), Object.keys(SUPERNATURAL));
$("supernaturalKinds").querySelectorAll("label").forEach((l) => { l.lastChild.textContent = SUPERNATURAL[l.firstChild.value]; });
{  // «Todas» delante, con otro color: marca o quita todas de una vez
  const label = el("label", "all-chip"), input = document.createElement("input");
  input.type = "checkbox"; input.id = "supernaturalAll"; input.defaultChecked = true;
  label.append(input, "Todas");
  $("supernaturalKinds").prepend(label);
}
const kindBoxes = () => [...storyForm.querySelectorAll('input[name="supernaturalKind"]')];
const allowedKinds = () => (picked("fantasy", "contenida") === "ninguna" || !$("supernatural").checked) ? []
  : kindBoxes().filter((i) => i.checked).map((i) => i.value);
function showSupernatural() {
  const none = picked("fantasy", "contenida") === "ninguna";
  $("supernatural").disabled = none;
  $("supernaturalNote").hidden = !none;
  $("supernaturalKinds").hidden = none || !$("supernatural").checked;
  $("supernaturalAll").checked = kindBoxes().every((i) => i.checked);
  const ok = allowedKinds();
  storyForm.querySelectorAll('input[name="creature"]').forEach((i) => {
    i.disabled = !ok.includes(i.value);
    if (i.disabled) i.checked = false;
  });
}
$("supernatural").addEventListener("change", () => {  // al volver a marcarla sin ninguna, todas otra vez
  if ($("supernatural").checked && !kindBoxes().some((i) => i.checked)) kindBoxes().forEach((i) => { i.checked = true; });
  showSupernatural();
});
$("supernaturalKinds").addEventListener("change", (e) => {  // sin ninguna marcada, es lo mismo que desmarcar la casilla
  if (e.target.id === "supernaturalAll") kindBoxes().forEach((i) => { i.checked = e.target.checked; });
  if (!kindBoxes().some((i) => i.checked)) $("supernatural").checked = false;
  showSupernatural();
});
$("fantasy").addEventListener("change", showSupernatural);
// «Qué eres» en «Tu personaje» (Miguel, 9 dic): humano o una criatura; primero las que marcaste en el formulario
const supernaturalLabel = (s) => {  // para el resumen: «Todas», «No» o cuáles
  const ok = supernaturalOf(s);
  return !ok.length ? "No" : ok.length === Object.keys(SUPERNATURAL).length ? "Todas" : ok.map((k) => SUPERNATURAL[k]).join(", ");
};
// como creatures.allowed: las partidas de antes de la casilla, todas
const supernaturalOf = (setup) => setup?.fantasia === "ninguna" || setup?.sobrenatural === "no" ? []
  : setup?.sobrenatural === "sí" ? setup.sobrenatural_tipos || [] : Object.keys(SUPERNATURAL);
function showPcCreatures() {
  const box = inWorld("pcCreature"), now = pcCreatureValue(), marked = lastSetup?.criaturas || [];
  const ok = supernaturalOf(lastSetup);  // solo las que permiten las reglas, y las que pidió «sí o sí»
  // sin criaturas sobrenaturales (Miguel, 9 dic), ni se ofrece: eres humano
  inWorld("pcCreatureBox").hidden = !ok.length && !marked.length;
  const keys = [...marked, ...Object.keys(CREATURES).filter((k) => !marked.includes(k) && ok.includes(k))];
  const option = (value, text) => { const o = el("option", null, text); o.value = value; return o; };
  box.replaceChildren(option("", "Humano"), ...keys.map((k) => option(k, CREATURES[k])), option("otra", "Otra (escríbela)"));
  setPcCreature(CREATURES[now] && !keys.includes(now) ? "" : now);  // una que ya no está permitida: humano
}
// lo que eres: una de la lista o lo escrito en «Otra»; humano ("") si no se ofrece
function pcCreatureValue() {
  if (inWorld("pcCreatureBox").hidden) return "";
  const v = inWorld("pcCreature").value;
  return v === "otra" ? inWorld("pcCreatureOther").value.trim() : v;
}
function setPcCreature(value) {
  const box = inWorld("pcCreature"), listed = [...box.options].some((o) => o.value === value && value !== "otra");
  box.value = listed ? value : value ? "otra" : "";
  inWorld("pcCreatureOther").value = listed ? "" : value;
  showPcCreatureOther();
  if (value) box.closest("details").open = true;  // si ya eres otra cosa, que se vea
}
function showPcCreatureOther() { inWorld("pcCreatureOtherRow").hidden = inWorld("pcCreature").value !== "otra"; }
inWorld("pcCreature").addEventListener("change", showPcCreatureOther);

// en el orden en que se marcan: el primero de trama (Romance, Misterio…) da la estructura; el resto, hilos (plots.py)
let genreOrder = [];
const pickedGenres = () => {
  const other = $("genreOther").value.trim();
  return genreOrder.concat(other && genreOrder.length < MAX_GENRES ? [other] : []);
};
const genreNuance = () => (genreOrder.length >= MAX_GENRES ? $("genreOther").value.trim() : "");
function limitGenres() {  // pone al día el orden y, al llegar a MAX_GENRES, bloquea los demás
  const checked = [...storyForm.querySelectorAll('input[name="genre"]:checked')].map((i) => i.value);
  genreOrder = genreOrder.filter((g) => checked.includes(g)).concat(checked.filter((g) => !genreOrder.includes(g)));
  const full = genreOrder.length >= MAX_GENRES;  // lo escrito no bloquea: si no cabe, va como matiz
  showOtherNote($("genreOtherNote"), $("genreOther").value.trim(), genreOrder, MAX_GENRES,
                genreOrder.length ? "Cuenta como tu segunda trama: le da un toque a la primera." : "Es tu trama principal.",
                (m) => { storyForm.querySelector(`input[name="genre"][value="${CSS.escape(m)}"]`).checked = false; limitGenres(); });
  storyForm.querySelectorAll('input[name="genre"]').forEach((i) => {
    i.disabled = full && !i.checked;
    const n = genreOrder.indexOf(i.value);
    if (n < 0) delete i.parentElement.dataset.n;
    else i.parentElement.dataset.n = n + 1;
  });
}
$("genres").addEventListener("change", limitGenres);
// elementos marcados: como mucho 1 (corta), 2 (media) o 3 (larga), elements.MARKED_MAX; los demás los traen las cartas
const MARKED_MAX = { corta: 1, media: 2, larga: 3 };
function limitElements() {
  const max = (MARKED_MAX[picked("duration", "media")] || 2) - ($("ownElement").value.trim() ? 1 : 0);  // el tuyo ocupa uno
  const boxes = [...storyForm.querySelectorAll('input[name="element"]')];
  boxes.filter((i) => i.checked).slice(max).forEach((i) => { i.checked = false; });
  const full = boxes.filter((i) => i.checked).length >= max;
  boxes.forEach((i) => { i.disabled = full && !i.checked; });
}
$("elements").addEventListener("change", limitElements, true);  // antes de poner al día la tirada
$("duration").addEventListener("change", limitElements);
$("genreOther").addEventListener("input", limitGenres);

function showStorySetup(keepAnswers = false) {
  // primero vuelve a la página: fuera de ella, $("…") no encuentra sus campos y todo lo demás fallaría
  log.replaceChildren(storyForm);  // el formulario va dentro del chat, como el primer mensaje del narrador
  document.body.classList.add("creating");  // mientras se crea, nada de fichas ni retratos de otras partidas
  // con el mundo ya creado, avanzar es seguir (si cambias algo que le toca, se pregunta antes de rehacerlo)
  $("storyGo").textContent = keepAnswers && lastWorld ? "Continuar" : "Crear mundo";
  if (!keepAnswers) {
    storyForm.reset();
    genreOrder = [];
    formStory = {}; formSpread = []; formSlots = [];
    storyForm.querySelectorAll("details").forEach((d) => { d.open = false; });
  }
  limitGenres();
  limitElements();
  limitSettings();
  showFree();
  showCounts();
  showAges();
  showPortraitStyle();
  showSupernatural();
  if (!formStory.carta_1) drawStory(false);  // los huecos, vacíos: la tirada la hace el jugador
  formStep = -1;
  markStep();
  showRegister();
  showNarrator();
  showRomance();
  storyForm.hidden = false;
  form.hidden = true;  // no se escribe hasta que empieza la historia
  storyPresets.refresh(storyPresets.querySelector("select").value);
  if (!$("presetPanel").hidden) showPresetPanel();
  if (keepAnswers) snapshotForm();  // vuelves del mundo: si cambias algo y luego cancelas, se vuelve a esto
}
// Lo elegido en el formulario al volver del mundo, para deshacer los cambios si cancelas «se va a regenerar el mundo»
let formSnapshot = null;
function snapshotForm() {
  formSnapshot = { fields: [...storyForm.elements].filter((e) => e.type !== "file").map((e) => [e, e.value, e.checked]),
                   genreOrder: [...genreOrder], formStory: { ...formStory }, formSpread: [...formSpread], cards: [...$("storyCards").children] };
}
function restoreForm() {
  if (!formSnapshot) return;
  for (const [e, value, checked] of formSnapshot.fields) { e.value = value; e.checked = checked; }
  genreOrder = [...formSnapshot.genreOrder];
  formStory = { ...formSnapshot.formStory };
  formSpread = [...formSnapshot.formSpread];
  $("storyCards").replaceChildren(...formSnapshot.cards);
  limitGenres(); limitElements(); limitSettings(); showFree(); showAges(); showPortraitStyle(); showRegister(); showNarrator(); showRomance();
}

storyForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const setup = {
    generos: pickedGenres().slice(0, MAX_GENRES), ambientacion: pickedSettings().slice(0, MAX_SETTINGS),
    trama_matiz: genreNuance(), ambientacion_matiz: settingNuance(),
    registro: pickedRegister(), tono: $("tone").value.trim(),
    intensidad: picked("intensity", "media"),
    fantasia: picked("fantasy", "contenida"),
    sobrenatural: allowedKinds().length ? "sí" : "no",
    sobrenatural_tipos: allowedKinds(),
    ritmo: picked("rhythm", "equilibrado"),
    comienzo: "sorpresa",
    narrador: picked("narrator", "clásico"),
    prosa: picked("prose", "equilibrada"),
    duracion: pickedDuration(),
    libre: isFree() ? "sí" : "no",
    elementos_modo: "tirada",
    elementos: isFree() ? [] : [...storyForm.querySelectorAll('input[name="element"]:checked')].map((i) => i.value),
    elemento_propio: ownElement(),
    criaturas: pickedCreatures(),
    concepto: $("concept").value.trim(),
    ideas: $("ownIdeas").value.trim(),
    ...formStory,
    edad: $("age").value,
    evitar: $("avoid").value.trim(),
    interes: $("noRomance").checked ? "" : $("interest").value.trim(),
    interes_pronombres: $("noRomance").checked ? "" : $("interestPron").value,
    romance: $("noRomance").checked ? "no" : "sí",
    pretendientes: !$("noRomance").checked && $("suitors").checked ? "sí" : "no",
    pretendientes_quien: !$("noRomance").checked && $("suitors").checked ? $("suitorsWho").value.trim() : "",
    situacion: $("wSituation").value.trim(), amenaza_vigente: $("wThreat").value.trim(),
    amenaza_acecho: "",  // ya no se pregunta (Miguel, 7 dic): lo que acecha es la sorpresa y lo pone Fábula
    mecanicas: $("mechanics").checked ? "sí" : "no",
    obsesion: $("obsession").checked && !$("noRomance").checked ? "siempre" : "nunca",
    muerte: $("death").checked ? "sí" : "no",
    imagenes: imagesReady && $("portraits").checked ? "sí" : $("ownPortraits").checked ? "propias" : "no",
    estilo_retratos: pickedPortraitStyle(),
  };
  if (!setup.generos.length) {  // la trama, elegida a propósito: sin ella saldría siempre Aventura
    $("genres").scrollIntoView({ block: "center" });
    return alert("Elige al menos una trama (o escribe la tuya) antes de continuar.");
  }
  if (!setup.ambientacion.length) {  // sin ambientación el mundo sale genérico: es obligatoria
    $("settings").scrollIntoView({ block: "center" });
    return alert("Elige al menos una ambientación (o escribe la tuya) antes de continuar.");
  }
  if (!formStory.carta_1) {  // la tirada es obligatoria (Miguel): la historia sale de ella
    $("storyAgain").scrollIntoView({ block: "center" });
    return alert("Haz tu tirada antes de continuar.");
  }
  // Vuelves del mundo: lo que no le toca (narrador, prosa, retratos…) se guarda sin crear otro; lo que sí le toca
  // (trama, ambientación, tono, tirada…) pide un mundo nuevo, y se pregunta antes de perder el actual
  if (lastWorld && currentId !== null) {
    const changed = Object.keys(setup).filter((k) => JSON.stringify(setup[k]) !== JSON.stringify(lastSetup[k]));
    // la edad, sin otro mundo (Miguel, 9 dic): lo que cambia solo por tener 14 a 17 años (romance, intensa…) tampoco
    const before = minorSafe({ ...lastSetup, edad: setup.edad });
    const worldChanges = changed.filter((k) => !SOFT_SETTINGS.includes(k) && k !== "edad"
      && !(ROMANCE_KEYS.concat(["generos", "registro", "intensidad"]).includes(k)
           && JSON.stringify(setup[k]) === JSON.stringify(before[k])));
    if (!worldChanges.length) {
      if (changed.length) {
        try { await api("PUT", "/conversations/" + currentId + "/ajustes", setup); }
        catch (err) { return alert("No se pudieron guardar los cambios (" + err.message + ")."); }
        lastSetup = setup;
        if (changed.includes("edad")) inWorld("pcAge").value = setup.edad;
        portraitsOn = $("portraits").checked && imagesReady;
        if (changed.includes("imagenes")) {
          paintPortraits();
          if ($("ownPortraits").checked) showWorldFaces();
        }
      }
      storyForm.remove();
      log.replaceChildren(worldCard);
      return showPhase("mundo");
    }
    if (!confirm("Has realizado cambios: se va a regenerar el mundo.")) return restoreForm();  // cancelar: como estaba
  }
  $("storyGo").disabled = true;
  try {
    if (currentId === null) currentId = (await (await api("POST", "/conversations")).json()).id;
    // con cambios, el mundo se vuelve a crear, pero lo que ya escribiste de tu personaje se conserva
    await api("PUT", "/conversations/" + currentId + "/story", { ...setup, ...playerSoFar() });
    lastSetup = setup; freeGame = lastSetup.libre === "sí";
    inWorld("pcAge").value = setup.edad;  // en «Tu personaje» ya sale rellena
    refreshList();
  } catch (err) {
    alert("No se pudo guardar la historia (" + err.message + ").");
    return;
  } finally {
    $("storyGo").disabled = false;
  }
  storyForm.remove();
  log.replaceChildren(worldCard);
  worldCard.hidden = false;
  showPhase("mundo");
  await createWorld();
});

// lo que se puede cambiar sin otro mundo (como ChatController.SOFT_SETTINGS)
const SOFT_SETTINGS = ["narrador", "prosa", "intensidad", "ritmo", "mecanicas", "muerte", "imagenes", "estilo_retratos"];

// El mundo se genera una sola vez (unos segundos) y se guarda en historia.md; «Regenerar mundo» lo repite
// Frases de ambiente mientras se crea el mundo: la IA lo genera de una vez, así que no hay progreso real que medir
const WORLD_PHRASES = ["Imaginando cómo está el mundo…", "Dando forma a la amenaza vigente…",
  "Algo se mueve al acecho…", "Despertando a los rostros…", "Trazando la misión…", "Escondiendo un secreto…"];

function showWorldProgress() {  // barra animada + segundos: así se ve que no se ha bloqueado
  const box = document.createElement("div"), text = document.createElement("p"), bar = document.createElement("progress");
  const hint = document.createElement("small"), started = Date.now();
  box.className = "world-progress";
  // que se sepa que esta espera es solo una vez (Miguel, 9 dic)
  // sin cifras (Miguel, 9 dic: con Gemma tardó 30 s y la cifra se quedaba larga): depende del ordenador y del modelo
  hint.textContent = "Crear el mundo lleva un rato, según tu ordenador y el modelo elegido. "
    + "Solo pasa esta vez: después, cada turno va mucho más rápido.";
  box.append(text, bar, hint);  // <progress> sin valor: el navegador lo anima solo
  inWorld("worldText").replaceChildren(box);
  let percent = null, plot = null, plotHint = false;
  const tick = () => {
    const secs = Math.floor((Date.now() - started) / 1000);
    text.textContent = (plot ? "Inventando la trama «" + plot + "»…"
      : percent === null ? WORLD_PHRASES[Math.floor(secs / 6) % WORLD_PHRASES.length]
      : "Escribiendo el mundo… " + percent + " %") + " (" + secs + " s)";
    if (secs % 2 === 0 && currentId !== null) {  // con la IA local, cuánto lleva escrito (la de internet va de golpe)
      api("GET", "/conversations/" + currentId + "/world/progress").then((r) => r.json()).then((p) => {
        plot = p.trama;
        if (plot && !plotHint) {  // una trama sin plantilla: la IA la inventa antes del mundo, y eso alarga la espera
          plotHint = true;
          hint.textContent = "Tu trama no tiene plantilla: Fábula la inventa primero y después crea el mundo, así que tardará un poco más.";
        }
        if (!p.caracteres) return;
        percent = Math.min(99, Math.round(p.caracteres / p.esperados * 100));
        bar.max = 100;
        bar.value = percent;
      }).catch(() => {});
    }
  };
  tick();
  return setInterval(tick, 1000);
}

// La tirada del mundo puesta sobre la mesa como una tirada de verdad: el mundo en el centro, cruzado por la amenaza
// vigente; encima, lo que acecha; a los lados, los rostros; y a la derecha, en columna, la misión y el primer paso.
// Al pasar el ratón (o tocar) una carta, sale su posición, la carta y cómo se ha leído en esta historia.
const SPREAD_SLOTS = { amenaza_acecho: "acecho", rostro_aprovecha: "aprovecha", situacion: "centro", rostro_cambia: "cambia",
                       rostro_acecho: "beneficia", interes_romantico: "romance", arranque: "arranque", mision: "mision" };
const STORY_POSITIONS = ["acto1", "acto2", "acto3"];
// lo que acecha y quien se beneficiaría: su lectura cuenta lo que el paso Mundo tapa, así que también va tapada
const SPOILER_POSITIONS = ["amenaza_acecho", "rostro_acecho"];
function tcard(c, extra = "") {  // una carta sobre la mesa, con su mensaje al pasar el ratón
  const [name, reversed] = cardOf(c.carta);
  const box = el("div", "tcard" + extra), tip = el("div", "ttip");
  box.tabIndex = 0;
  const reading = !c.lectura ? "" : SPOILER_POSITIONS.includes(c.posicion)
    ? el("span", null, "🔒 Se descubre jugando.") : el("span", null, c.lectura);
  tip.append(el("b", null, c.titulo), el("em", null, c.carta.split(" — ")[0]), reading);
  box.append(tarotImg(name, reversed), el("small", null, c.titulo), tip);
  return box;
}
function cardRow(cards) {  // una tirada pequeña, en fila (la de tu personaje)
  const row = el("div", "tarot-table tarot-row");
  cards.forEach((c) => row.append(tcard(c)));
  return row;
}
function tarotTable(cards) {
  const table = el("div", "tarot-table");
  const byPos = Object.fromEntries(cards.map((c) => [c.posicion, c]));
  for (const [pos, area] of Object.entries(SPREAD_SLOTS)) {
    let c = byPos[pos];
    if (pos === "situacion" && !c && byPos.amenaza_vigente) c = byPos.amenaza_vigente;  // sin mundo dado, la vigente en el centro
    if (!c) continue;
    const slot = tcard(c);
    slot.style.gridArea = area;
    if (pos === "situacion" && c !== byPos.amenaza_vigente && byPos.amenaza_vigente)
      slot.append(tcard(byPos.amenaza_vigente, " cross"));  // la que cruza: lo que se interpone
    table.append(slot);
  }
  return table;
}


// La ficha del protagonista: nombre y puntos de cada palo, y los tres Definidores, que se pueden cambiar antes de empezar
// Los palos del tarot y la baraja española, dibujados para Fábula: de línea y del color del texto (así sirven en
// los dos temas). Son SVG nuestros y fijos, por eso pueden ir como HTML.
const SUIT_SVG = {
  Espadas: '<path d="M12 2l2 3v11h-4V5z"/><path d="M7 16h10"/><path d="M12 16v5"/><circle cx="12" cy="22" r="1"/>',
  Bastos: '<path d="M5.8 20.8l1.2.9L18.7 8.5a3.7 3.7 0 1 0-5.9-4.2z"/><path d="M10 14.6l-2.2-.3M14.4 10.2l2.2.6M13.6 4.6l-1-1.8"/>',
  Copas: '<path d="M6 3h12v3a6 6 0 0 1-12 0z"/><path d="M12 12v6"/><path d="M8 21c0-2 1.8-3 4-3s4 1 4 3z"/>',
  Oros: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="6.5"/><path d="M12 8.5v7M8.5 12h7"/><circle cx="12" cy="12" r="1.6"/>',
};
function lineIcon(paths) {  // un <span> con un icono de línea (SVG nuestro y fijo), del color del texto
  const span = el("span", "suit");
  span.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
    + 'stroke-linejoin="round" aria-hidden="true">' + paths + "</svg>";
  return span;
}
function suitIcon(suit) {  // el icono del palo, para poner junto a un texto
  const span = lineIcon(SUIT_SVG[suit] || "");
  span.title = suit;
  return span;
}
// los bocadillos de lo que sienten, en el mismo estilo: sentimiento → [sube, baja]; los demás, una flecha con su nombre
const HEART = '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>';
const FACE = '<circle cx="12" cy="12" r="9"/>';
const SHIELD = '<path d="M12 3l7 3v5c0 4.6-3 8.3-7 10-4-1.7-7-5.4-7-10V6z"/>';
const ARROWS = ['<path d="M12 19V5M6 11l6-6 6 6"/>', '<path d="M12 5v14M6 13l6 6 6-6"/>'];
const FEEL_SVG = {
  "atracción": [HEART, HEART + '<path d="M12 7.4l-1.6 3.4 3 2.2-1.4 3.4"/>'],
  "afinidad": [FACE + '<path d="M8.5 14c1 1.4 2.2 2 3.5 2s2.5-.6 3.5-2M9 9.5h.01M15 9.5h.01"/>',
               FACE + '<path d="M8.5 16.5c1-1.3 2.2-2 3.5-2s2.5.7 3.5 2M8 8.5l2.2 1.2M16 8.5l-2.2 1.2"/>'],
  "confianza": [SHIELD + '<path d="M9 12l2 2 4-4"/>', SHIELD + '<path d="M12.5 3.2L11 8l2.2 3-1.6 4.5"/>'],
};
function withSuit(className, suit, text) {  // «[icono] texto»
  const node = el("span", className);
  node.append(suitIcon(suit), " " + text);
  return node;
}
const DEFINERS = { eres: "Quién eres", pesa: "Tu pasado", buscas: "Qué quieres" };
const PLAYER_HINTS = {  // ejemplos para los campos de «Tu personaje»
  eres: "A qué te dedicas: soy pescadora en el puerto",
  pesa: "De dónde vienes, cómo ha sido tu vida: crecí en una granja con mis abuelos",
  buscas: "Qué quieres en la vida: tener una barca propia algún día",
  aspecto: "Edad, cara, pelo, ropa y un detalle que te distinga (o pulsa «Proponer descripción»). Es la referencia del narrador y de tu retrato",
};
const APTITUDE_HINTS = {  // qué abarca cada aptitud; la descripción la escribe el jugador
  Ingenio: "Resolución, inteligencia… ¿tu especialidad? (opcional)",
  Vigor: "Fuerza, agilidad, manos… ¿tu especialidad? (opcional)",
  Empatía: "Carisma, persuasión… ¿tu especialidad? (opcional)",
  Saber: "Conocimientos prácticos, oficio… ¿tu especialidad? (opcional)",
};
// La carta de personalidad vive en «Tu forma de ser» cuando hay ficha; si no, vuelve a su sitio (antes de la ficha)
const personaPick = inWorld("personaPick");
const personaHome = () => inWorld("playerSheet").before(personaPick);
function showPlayerSheet(sheet) {
  const box = inWorld("playerSheet");
  box.hidden = inWorld("pcLooks").hidden = !sheet?.aptitudes?.length;
  if (box.hidden) { inWorld("pcLooks").replaceChildren(); return personaHome(); }
  const grid = el("div", "aptitudes"), left = el("small", "points-left");
  const points = [];
  for (const a of sheet.aptitudes) {
    const note = el("input"), pts = el("input");
    note.type = "text"; note.maxLength = 100; note.value = a.descripcion || ""; note.dataset.note = a.nombre;
    note.placeholder = APTITUDE_HINTS[a.nombre] || "Tu especialidad (opcional)";
    note.setAttribute("aria-label", "Especialidad en " + a.nombre + " (opcional)");
    pts.type = "number"; pts.min = 0; pts.max = 3; pts.value = a.puntos;
    pts.setAttribute("aria-label", "Puntos de " + a.palo);
    points.push(pts);
    const title = withSuit("label", a.palo, a.nombre);
    title.title = a.palo;
    grid.append(title, note, pts);
  }
  const count = () => {
    const total = points.reduce((sum, p) => sum + (Number(p.value) || 0), 0);
    const ok = total === 4 && points.every((p) => p.value !== "" && p.value >= 0 && p.value <= 3);
    left.textContent = ok ? "4 puntos repartidos (de 0 a 3 en cada palo)."
                          : "Reparte 4 puntos, de 0 a 3 en cada palo (ahora suman " + total + ").";
    left.classList.toggle("wrong", !ok);
    inWorld("worldGo").disabled = !ok;
  };
  points.forEach((p) => { p.oninput = count; });
  // tus tres frases empiezan vacías (Miguel, 9 dic): la propuesta de la IA sale en gris y un clic la usa
  const values = { ...(sheet.escritos || sheet.definidores), aspecto: sheet.aspecto };
  const proposed = sheet.propuestas || {};
  const defs = Object.entries({ ...DEFINERS, aspecto: "Descripción (lo que Fábula recordará de tu aspecto)" }).map(([key, title]) => {
    const label = el("label"), input = el(key === "aspecto" ? "textarea" : "input");
    if (key === "aspecto") { input.rows = 3; input.maxLength = 400; } else { input.type = "text"; input.maxLength = 200; }
    input.value = values[key] || ""; input.dataset.definer = key;
    input.placeholder = proposed[key] ? "Propuesta: " + proposed[key] : PLAYER_HINTS[key];
    if (proposed[key]) {
      input.title = "Haz clic para usar la propuesta, escribe la tuya o déjalo vacío";
      input.addEventListener("click", () => {  // la primera vez, la propuesta entra seleccionada: escribir la sustituye
        if (input.value || input.dataset.offered) return;
        input.dataset.offered = "1";
        input.value = proposed[key];
        input.select();
      });
    }
    if (key === "aspecto") { label.append(el("span", "label", title), input); return label; }
    const die = el("button", "ghost die", "⚄");  // borra esta frase y la vuelve a sortear con una carta nueva
    die.type = "button";
    die.title = "Borrar y volver a sortear «" + title + "» con una carta nueva";
    die.setAttribute("aria-label", die.title);
    die.onclick = (e) => { e.preventDefault(); rollDefiner(key, die); };
    const line = el("div", "die-row");
    line.append(input, die);
    label.append(el("span", "label", title), line);
    return label;
  });
  const pcSpread = el("div");
  pcSpread.id = "pcSpread";
  if (lastPcSpread.length) pcSpread.append(cardRow(lastPcSpread));
  const describe = el("button", "ghost describe-btn", "Proponer descripción");
  describe.type = "button";
  describe.onclick = () => proposeLooks(describe);
  // dos cajas separadas (Miguel): tu forma de ser (carta y las tres frases) y tu ficha de juego (puntos y aspecto)
  const being = el("section", "sheet-box"), stats = el("section", "sheet-box");
  being.append(el("h4", null, "Tu forma de ser"), personaPick, ...defs.slice(0, 3), pcSpread);
  stats.append(el("h4", null, "Tu ficha"), grid, left);
  box.replaceChildren(being, stats);
  // tu descripción, arriba en «Lo básico» con «Proponer descripción» (Miguel, 7 dic), lejos del retrato
  inWorld("pcLooks").replaceChildren(...defs.slice(3), describe);
  count();
}

async function savePlayerSheet() {
  const box = inWorld("playerSheet");
  if (box.hidden) return;
  const body = { puntos: [], descripciones: [] };
  box.querySelectorAll("input[data-note]").forEach((i) => body.descripciones.push(i.value.trim()));
  box.querySelectorAll('input[type="number"]').forEach((i) => body.puntos.push(Number(i.value)));
  box.querySelectorAll("input[data-definer]").forEach((i) => { body[i.dataset.definer] = i.value.trim(); });
  await api("PUT", "/conversations/" + currentId + "/player", body);
}

// Configuraciones guardadas (Miguel, 7 dic): una barra para el formulario y otra para «Tu personaje», en el panel
// que abre el botón «Configuraciones» de arriba, con
// «Cargar», «Borrar» y «Guardar como…». Se guardan con un nombre en la carpeta de datos (models/presets.py)
function presetBar(kind, { what, collect, apply }) {
  const bar = el("div", "preset-bar"), pick = el("select"), name = el("input");
  const load = el("button", "ghost", "Cargar"), remove = el("button", "link", "Borrar"), save = el("button", "ghost", "Guardar como…");
  for (const b of [load, remove, save]) b.type = "button";
  name.type = "text"; name.maxLength = 60; name.placeholder = "Nombre para guardar " + what;
  name.setAttribute("aria-label", name.placeholder);
  pick.setAttribute("aria-label", "Configuraciones guardadas");
  const url = (n) => "/configuraciones/" + kind + "/" + encodeURIComponent(n);
  const refresh = async (selected = "") => {
    let names = [];
    try { names = (await (await api("GET", "/configuraciones/" + kind)).json()).nombres; } catch { /* sin lista: barra vacía */ }
    const first = el("option", null, names.length ? "Elige una guardada…" : "Aún no hay ninguna guardada");
    first.value = "";
    pick.replaceChildren(first, ...names.map((n) => { const o = el("option", null, n); o.value = n; return o; }));
    pick.value = names.includes(selected) ? selected : "";
    load.disabled = remove.disabled = !pick.value;
  };
  pick.onchange = () => { load.disabled = remove.disabled = !pick.value; if (pick.value) name.value = pick.value; };
  load.onclick = async () => {
    try { apply(await (await api("GET", url(pick.value))).json()); }
    catch (err) { alert("No se pudo cargar «" + pick.value + "» (" + err.message + ")."); }
  };
  remove.onclick = async () => {
    if (!confirm("¿Borrar la configuración «" + pick.value + "»?")) return;
    try { await api("DELETE", url(pick.value)); } catch (err) { alert("No se pudo borrar (" + err.message + ")."); }
    refresh();
  };
  save.onclick = async () => {
    const n = name.value.trim();
    if (!n) return name.focus();
    if ([...pick.options].some((o) => o.value === n) && !confirm("Ya hay una que se llama «" + n + "». ¿Cambiarla por esta?")) return;
    try { await api("PUT", url(n), collect()); }
    catch (err) { return alert("No se pudo guardar (" + err.message + ")."); }
    await refresh(n);
    save.textContent = "Guardada ✓";
    setTimeout(() => { save.textContent = "Guardar como…"; }, 1500);
  };
  name.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); save.click(); } });
  bar.append(pick, load, remove, name, save);
  bar.refresh = refresh;
  refresh();
  return bar;
}

// Mundo: todo lo del formulario menos la tirada (se hace nueva cada vez) y el motor de imágenes (es del ordenador)
const PRESET_SKIP = ["imagesEngine"];
function collectStoryForm() {
  const fields = {}, groups = {};
  for (const e of storyForm.elements) {
    if (e.closest(".preset-bar") || e.type === "file" || e.type === "button" || e.type === "submit") continue;
    if (e.id) { if (!PRESET_SKIP.includes(e.id)) fields[e.id] = e.type === "checkbox" ? e.checked : e.value; }
    else if (e.name && (e.type === "checkbox" || e.type === "radio")) {
      groups[e.name] ||= [];
      if (e.checked) groups[e.name].push(e.value);
    }
  }
  return { campos: fields, opciones: groups, orden_tramas: [...genreOrder] };
}
function applyStoryForm(data) {
  // configuraciones guardadas antes de la casilla: entonces cabían todas (como creatures.allowed con las partidas)
  if (data.campos && !("supernatural" in data.campos)) {
    $("supernatural").checked = true;
    kindBoxes().forEach((i) => { i.checked = true; });
  }
  for (const [id, value] of Object.entries(data.campos || {})) {
    const e = storyForm.querySelector("#" + CSS.escape(id));
    if (!e || e.type === "file" || PRESET_SKIP.includes(id)) continue;
    if (e.type === "checkbox") e.checked = !!value; else e.value = value;
  }
  for (const [name, values] of Object.entries(data.opciones || {})) {
    storyForm.querySelectorAll('input[name="' + CSS.escape(name) + '"]').forEach((i) => {
      i.checked = values.includes(i.value);
      i.disabled = false;  // los límites (tramas, ambientaciones, elementos, menores) se vuelven a poner abajo
    });
  }
  genreOrder = (data.orden_tramas || []).slice();
  // abre los plegables que traen algo escrito o marcado, para que se vea lo cargado
  storyForm.querySelectorAll("details").forEach((d) => {
    if ([...d.querySelectorAll("input, textarea")].some((i) => (i.type === "checkbox" ? i.checked  // las de opción siempre traen una
                                                                : i.type !== "radio" && i.value.trim()))) d.open = true;
  });
  showSupernatural();  // la casilla y sus tipos, y qué criaturas «sí o sí» se pueden marcar
  formStory = { ...(data.tirada || {}) }; formSpread = [];  // la tirada solo viene en la de una partida empezada; si no, huecos vacíos
  showAges(); limitGenres(); limitElements(); limitSettings(); showFree(); showPortraitStyle(); showRegister(); showNarrator(); showRomance(); showCounts();
  drawStory(false);
}
// Textos largos (Miguel, 9 dic: por si alguien pega una idea hecha en otro sitio): hasta 1500 caracteres, con contador
// cerca del tope corto; lo que pase de él lo resume Fábula al crear el mundo sin perder lo pedido (condense.py)
function countText(area) {
  let count = area.nextElementSibling;
  if (!count?.classList.contains("char-count")) {
    count = el("small", "char-count");
    area.after(count);
    area.addEventListener("input", () => countText(area));
  }
  const n = area.value.length, short = +area.dataset.short, max = +area.maxLength;
  count.hidden = n < short * 0.8;
  count.textContent = n.toLocaleString("es") + " / " + max.toLocaleString("es")
    + (n >= max ? " · Has llegado al máximo." : n > short ? " · Es largo: Fábula lo resumirá sin perder nada de lo que pides." : "");
  count.classList.toggle("over", n >= max);
}
function showCounts() { storyForm.querySelectorAll("textarea[data-short]").forEach(countText); }
showCounts();
const storyPresets = presetBar("mundo", { what: "esta configuración", collect: collectStoryForm, apply: applyStoryForm });


// Personaje: nombre, pronombres, cómo es, la carta, las tres frases, el aspecto y los puntos (la edad va con el mundo)
function collectPlayer() {
  const sheet = inWorld("playerSheet"), pc = {
    nombre: inWorld("pcName").value.trim(), pronombres: inWorld("pcPron").value, quien: inWorld("pcWho").value.trim(),
    personalidad: pcPersona, criatura: pcCreatureValue(),
  };
  inWorld("pcStep").querySelectorAll("[data-definer]").forEach((i) => { pc[i.dataset.definer] = i.value.trim(); });
  if (!sheet.hidden) {
    pc.puntos = [...sheet.querySelectorAll('input[type="number"]')].map((i) => Number(i.value));
    pc.descripciones = [...sheet.querySelectorAll("input[data-note]")].map((i) => i.value.trim());
  }
  return pc;
}
function applyPlayer(pc) {
  const sheet = inWorld("playerSheet");
  if (pc.nombre) inWorld("pcName").value = pc.nombre;
  if (pc.pronombres) inWorld("pcPron").value = pc.pronombres;
  showPcCreatures();
  setPcCreature(pc.criatura || "");
  inWorld("pcWho").value = pc.quien || "";
  if (pc.personalidad) { personaPicked = true; showPersona(pc.personalidad); }
  inWorld("pcStep").querySelectorAll("[data-definer]").forEach((i) => { if (pc[i.dataset.definer] !== undefined) i.value = pc[i.dataset.definer]; });
  const points = [...sheet.querySelectorAll('input[type="number"]')];
  if (pc.puntos?.length === points.length) {
    points.forEach((p, n) => { p.value = pc.puntos[n]; });
    points[0]?.dispatchEvent(new Event("input"));  // vuelve a contar los 4 puntos
  }
  const notes = [...sheet.querySelectorAll("input[data-note]")];
  if (pc.descripciones?.length === notes.length) notes.forEach((i, n) => { i.value = pc.descripciones[n]; });
}
const playerPresets = presetBar("personaje", { what: "este personaje", collect: collectPlayer, apply: applyPlayer });
// las dos barras viven en el panel de arriba («Configuraciones», Miguel 7 dic): se ve la del paso en el que estás
$("presetBars").append(storyPresets, playerPresets);

// «Exportar» e «Importar» en la barra de arriba (Miguel, 7 dic): la configuración en un fichero, para llevarla a
// otro ordenador. Exporta lo que tengas delante: el formulario (mundo) o «Tu personaje»
const PRESET_KINDS = { mundo: { bar: () => storyPresets, apply: applyStoryForm, collect: collectStoryForm, where: "el formulario" },
                       personaje: { bar: () => playerPresets, apply: applyPlayer, collect: collectPlayer, where: "«Tu personaje»" } };
const presetOnScreen = () => (storyForm.isConnected && !storyForm.hidden ? "mundo"
                              : worldCard.isConnected && phase === "personaje" ? "personaje"
                              : document.body.classList.contains("in-game") && currentId !== null ? "partida" : null);
const PRESET_NONE = $("presetNone").textContent;
function showPresetPanel() {  // el panel enseña la barra de lo que tienes delante; en Mundo y Resumen, un aviso
  const kind = presetOnScreen();
  storyPresets.hidden = kind !== "mundo";
  playerPresets.hidden = kind !== "personaje";
  $("presetGame").hidden = kind !== "partida";
  $("presetNone").hidden = !!kind && kind !== "partida";
  $("presetNone").textContent = kind !== "partida" ? PRESET_NONE : "Guarda tu historia (con su tirada) y tu personaje para crear otra partida igual. El mundo se vuelve a escribir con las mismas cartas.";
  $("exportBtn").disabled = !kind;
  $("presetTitle").textContent = { mundo: "Configuraciones de tu historia", personaje: "Configuraciones de tu personaje",
                                   partida: "Configuración de esta partida" }[kind] || "Configuraciones";
}
function togglePresets(open = $("presetPanel").hidden) {
  if (open && !$("viewPanel").hidden) toggleView(false);  // un panel arriba cada vez
  $("presetPanel").hidden = !open;
  $("presetsBtn").setAttribute("aria-expanded", String(open));
  $("presetsBtn").classList.toggle("on", open);
  if (open) showPresetPanel();
}
$("presetsBtn").onclick = () => togglePresets();
$("presetClose").onclick = () => togglePresets(false);
$("exportBtn").onclick = async () => {
  const kind = presetOnScreen();
  if (kind === "partida") return exportGame();
  if (!kind) return alert("Abre el formulario de una partida nueva o «Tu personaje» para exportar su configuración.");
  const bar = PRESET_KINDS[kind].bar(), name = bar.querySelector("input").value.trim() || bar.querySelector("select").value;
  try {
    const { ruta } = await (await api("POST", "/configuraciones/exportar", { tipo: kind, nombre: name, datos: PRESET_KINDS[kind].collect() })).json();
    alert("Exportada en:\n" + ruta);
  } catch (err) { alert("No se pudo exportar (" + err.message + ")."); }
};
$("importFile").onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = "";  // así se puede importar el mismo fichero otra vez
  if (!file) return;
  let saved;
  try { saved = JSON.parse(await file.text()); } catch { saved = null; }
  const kind = saved?.fabula, info = PRESET_KINDS[kind];
  const name = (saved?.nombre || file.name.replace(/\.json$/i, "")).slice(0, 60);
  if (kind === "partida" && typeof saved.datos === "object") {  // las dos, a sus listas
    try { await saveGamePresets(name, saved.datos); } catch (err) { return alert("No se pudo importar (" + err.message + ")."); }
    const now = presetOnScreen();
    if (now === "mundo" || now === "personaje") PRESET_KINDS[now].apply(saved.datos[now]);
    return alert("Importada «" + name + "»: la historia está en las configuraciones del formulario y el personaje en las de «Tu personaje».");
  }
  if (!info || typeof saved.datos !== "object") return alert("Ese fichero no es una configuración de Fábula.");
  try { await api("PUT", "/configuraciones/" + kind + "/" + encodeURIComponent(name), saved.datos); }  // queda en tu lista
  catch (err) { return alert("No se pudo importar (" + err.message + ")."); }
  await info.bar().refresh(name);
  if (presetOnScreen() === kind) info.apply(saved.datos);
  else alert("Importada «" + name + "». Está en la lista de configuraciones de " + info.where + ": cárgala desde allí.");
};

// La configuración de una partida ya empezada (Miguel, 8 dic: «para poder recrearlas»): lo guardado al crearla
// (historia.md) pasado a lo que entiende el formulario, con su tirada, y el personaje tal como empezó
const yes = (v) => v === "sí";
function setupToStoryPreset(h) {
  const style = h.estilo_retratos || "", styleOption = [...storyForm.querySelector("#portraitStyle").options].some((o) => o.value === style);
  const genres = h.generos || [], places = h.ambientacion || [];
  const known = genres.filter((g) => GENRES.includes(g));
  const campos = {
    concept: h.concepto || "", tone: h.tono || "", age: h.edad || "25 a 30 años", avoid: h.evitar || "",
    genreOther: genres.find((g) => !GENRES.includes(g)) || h.trama_matiz || "",
    settingOther: places.find((g) => !SETTINGS.includes(g)) || h.ambientacion_matiz || "",
    wSituation: h.situacion || "", wThreat: h.amenaza_vigente || "", ownIdeas: h.ideas || "", ownElement: h.elemento_propio || "",
    mechanics: yes(h.mecanicas), death: yes(h.muerte), noRomance: h.romance === "no",
    supernatural: h.sobrenatural !== "no",  // las partidas de antes de la casilla (vacío): todas
    interest: h.interes || "", interestPron: h.interes_pronombres || "",
    suitors: yes(h.pretendientes), suitorsWho: h.pretendientes_quien || "",
    obsession: (h.obsesion || "nunca") !== "nunca",  // las de antes con «a veces», marcada
    portraits: yes(h.imagenes), ownPortraits: h.imagenes === "propias",
    portraitStyle: styleOption ? style : "otro", portraitStyleOther: styleOption ? "" : style,
  };
  const opciones = {
    narrator: [h.narrador || "clásico"], register: [h.registro || "neutro"], prose: [h.prosa || "equilibrada"],
    intensity: [h.intensidad || "media"], fantasy: [h.fantasia || "contenida"], rhythm: [h.ritmo || "equilibrado"],
    duration: [yes(h.libre) ? "libre" : h.duracion || "media"], 
    supernaturalKind: h.sobrenatural === "sí" ? h.sobrenatural_tipos || [] : Object.keys(SUPERNATURAL),
    genre: known, setting: places.filter((g) => SETTINGS.includes(g)), element: h.elementos || [],
  };
  const tirada = Object.fromEntries(Object.entries(h).filter(([k, v]) => /^carta_\d+$/.test(k) && v));
  return { campos, opciones, orden_tramas: known, tirada };
}
async function gamePresets() {
  const data = await (await api("GET", "/conversations/" + currentId + "/configuracion")).json();
  return { titulo: data.titulo, datos: { mundo: setupToStoryPreset(data.historia), personaje: data.personaje } };
}
async function saveGamePresets(name, datos) {  // la historia y el personaje, cada uno en su lista, con el mismo nombre
  for (const kind of ["mundo", "personaje"]) {
    if (datos[kind]) await api("PUT", "/configuraciones/" + kind + "/" + encodeURIComponent(name), datos[kind]);
  }
  await Promise.all([storyPresets.refresh(), playerPresets.refresh()]);
}
$("presetGameSave").onclick = async () => {
  try {
    const game = await gamePresets(), name = $("presetGameName").value.trim() || game.titulo || "Partida";
    await saveGamePresets(name.slice(0, 60), game.datos);
    alert("Guardada «" + name + "»: la historia está en las configuraciones del formulario y el personaje en las de «Tu personaje».");
  } catch (err) { alert("No se pudo guardar (" + err.message + ")."); }
};
async function exportGame() {
  try {
    const game = await gamePresets(), name = $("presetGameName").value.trim() || game.titulo || "Partida";
    const { ruta } = await (await api("POST", "/configuraciones/exportar", { tipo: "partida", nombre: name.slice(0, 60), datos: game.datos })).json();
    alert("Exportada en:\n" + ruta);
  } catch (err) { alert("No se pudo exportar (" + err.message + ")."); }
}

// El mundo, ordenado y en palabras de quien acaba de llegar (Miguel: «la parte de mundo no está nada clara»):
// qué es esta pantalla, dónde estás, qué pasa, quién importa, cómo empiezas y adónde vas. Sin el secreto
// Qué ha hecho cada carta de los actos (Miguel: «enséñame qué ha hecho»): cómo la leyó la IA y para qué se usa.
// La del acto I ya ha dado forma al mundo; las de los actos II y III son de lo que vendrá, tapadas como spoiler
const ACT_USES = {
  acto1: "Ha dado forma a este mundo y a tu primera misión.",
  acto2: "Se volverá a leer al empezar el acto II, para escribir el nudo.",
  acto3: "Ha inspirado la meta final, y se volverá a leer al empezar el acto III.",
};
// cómo va la historia según la duración (world.ACTS, forma 3)
const STORY_SHAPES = {
  corta: ["Un acto", "2 misiones → un giro → 1 misión → el final."],
  media: ["Dos actos", "2 misiones → un giro → 3 misiones → el final."],
  larga: ["Tres actos", "3 misiones → algo cambia → 5 misiones (con una revelación) → un giro → 2 misiones → el final."],
};
function actsView(cards) {
  const list = el("div", "wv-acts");
  for (const c of cards) {
    const row = el("div", "wv-act"), reading = el("div");
    reading.append(c.posicion === "acto1" ? el("span", null, c.lectura) : spoiler(c.lectura));
    row.append(el("b", null, c.titulo), el("span", "wv-act-card", c.carta), reading,
               el("small", "wv-hint", ACT_USES[c.posicion] || ""));
    list.append(row);
  }
  return list;
}

function worldView(m, acts = [], story = null) {
  const box = el("div", "world-view");
  // tres paneles numerados (Miguel): 1 el mundo, 2 quién importa, 3 tu aventura
  let panels = 0;
  const section = (title, hint, ...children) => {
    const s = el("section", "wv-block wv-panel-" + ++panels), head = el("h4");
    head.append(el("span", "wv-num", String(panels)), title);
    s.append(head, hint && el("small", "wv-hint", hint), ...children.filter(Boolean));
    return s;
  };
  box.append(el("p", "wv-intro", "Este es el mundo de tu historia, creado a partir de tu tirada y de lo que elegiste. "
    + "Léelo con calma: si te gusta, acéptalo y crearás a tu personaje; si no, pide otro."));
  box.append(el("h3", "wv-name", m.nombre));
  const threats = el("div", "wv-threats");
  m.amenazas.slice(0, 1).forEach((a) => {
    const t = el("div", "wv-threat");
    t.append(el("b", null, "⚠ " + a.titulo), el("small", "wv-hint", "Ya está pasando."), el("span", null, a.texto));
    threats.append(t);
  });
  // lo que acecha, ni su nombre (Miguel, 7 dic): solo que hay algo más, sin pistas
  const later = el("div", "wv-threat later");
  later.append(el("b", null, "⏳ Algo más acecha"), el("small", "wv-hint", "Aún no ha estallado: lo descubrirás jugando."));
  threats.append(later);
  // primero el mundo; tu historia (el resumen), en «Tu aventura», cuando ya sabes quién es cada uno (Miguel)
  // qué llevó al mundo a esta situación (supervivencia y postapocalíptico, Miguel)
  // de qué va, sin secretos (Miguel, 8 dic: el mundo no parecía tener que ver con la trama)
  const hook = m.gancho && el("p", "wv-hook");
  if (hook) hook.append(el("b", null, "De qué va tu historia"), el("span", null, m.gancho));
  box.append(section("El mundo", "", hook, el("p", null, m.situacion), m.causa ? el("p", null, "Qué pasó: " + m.causa) : "", threats));
  const faces = el("div", "wv-faces");
  for (const f of m.rostros) {
    const card = el("div", "wv-face" + (f.romance ? " romance" : ""));
    // quién es, como en su ficha: su papel, sus motivos y lo que oculta se descubren jugando
    card.append(el("b", null, f.nombre + (f.romance ? " ♥" : "") + (f.edad ? " · " + f.edad + " años" : "")),
                f.quien ? el("span", null, f.quien) : "",
                f.contigo ? el("small", "wv-with", "Contigo: " + f.contigo) : "");  // qué pinta en tu vida, sin secretos
    faces.append(card);
  }
  const loved = m.rostros.some((f) => f.romance);
  box.append(section("Quién importa", "Las personas clave de tu historia. Lo que quieren y lo que ocultan lo irás "
    + "descubriendo jugando." + (loved ? " ♥: tu interés romántico." : ""), faces));
  const [where, ...firstGoal] = (m.inicio || "").split(": ");
  const up = (t) => (t || "").replace(/^./, (c) => c.toUpperCase());
  const list = el("dl", "wv-adventure");
  for (const [k, v] of [["Tu historia", m.tipo], ["Tu meta final", up(m.objetivo_final)], ["Cómo empiezas", startLine(m)], ["Empiezas en", m.donde || where], ["Lo primero", up(m.primero || firstGoal.join(": "))],
                        ["Por qué", up(m.motivo)],
                        ["Luego, la misión", up(m.mision) + (m.quien_propone ? " (te la traerá " + m.quien_propone + ")" : "")]])
    if (v) list.append(el("dt", null, k), el("dd", null, v));  // la meta final, a la vista y la primera: todo va hacia ella (Miguel)
  // cómo va la historia (forma 3, Miguel): los actos según la duración, y qué son los elementos
  const shape = m.forma === "3" && !m.rumores && STORY_SHAPES[lastSetup.duracion];
  const how = shape && el("div", "wv-shape");
  if (how) how.append(el("b", null, shape[0]), el("span", null, shape[1]),
                      el("small", "wv-hint", "Cada misión es un paso hacia tu meta final. Los elementos de la historia "
                        + "(un mentor, un rival, un aliado…) son personas o cosas que puedes usar, o que se te "
                        + "interponen, no historias aparte. Los que tengas los verás en «Lo que tienes»."));
  // modo libre: en vez de misión y meta, los rumores que corren (cada uno, de una carta de tu tirada)
  const heard = m.rumores && el("ul", "wv-rumors");
  for (const r of m.rumores || []) heard.append(el("li", null, r.texto + (r.quien ? " (sabe más: " + r.quien + ")" : "")));
  // sin «Lugares que visitarás» (Miguel: le sobraba); el resumen va aquí, cuando ya sabes quién es cada uno
  box.append(section("Tu aventura", m.rumores ? "Así arranca. No hay misión ni final: la historia va donde la lleves."
                                              : "Así arranca y hacia dónde va.", m.resumen && el("p", "wv-lead", m.resumen), list, how,
                     heard && el("b", "wv-rumors-title", "Rumores que corren"), heard));
  // tu tirada y lo que hace cada carta, juntas (Miguel): las cartas con su elemento y, debajo, las que abren los actos
  if (story?.tirada?.length || acts.length) {
    const table = story?.tirada?.length
      ? [spreadOnly(story.tirada.map(spreadCard), story.huecos, lastSetup.duracion || "media")] : [];
    box.append(section("Tu tirada" + (story?.nombre ? " · " + story.nombre : ""),
                       m.rumores ? "Cada carta se ha convertido en un rumor." : "Cada carta se ha convertido en una pieza de tu historia: las descubrirás jugando.", ...table,
                       acts.length && actsView(acts)));
  }
  box.append(el("p", "wv-secret", "🔒 El narrador guarda un secreto sobre este mundo: lo descubrirás jugando."));
  return box;
}

// Un texto tapado hasta que lo pidas: lo que se descubre jugando (Miguel)
function spoiler(text) {
  const hidden = el("button", "link wv-spoiler", "Ver (spoiler)");
  hidden.type = "button";
  hidden.onclick = () => hidden.replaceWith(el("span", null, text));
  return hidden;
}

async function createWorld() {
  const buttons = [inWorld("worldBack"), inWorld("worldAgain"), inWorld("worldGo")];
  buttons.forEach((b) => { b.disabled = true; });
  inWorld("worldSpread").hidden = true;
  inWorld("playerSheet").hidden = inWorld("pcLooks").hidden = inWorld("worldFaces").hidden = true;
  const timer = showWorldProgress(), id = currentId, setupNow = lastSetup;
  try {
    const request = api("POST", "/conversations/" + id + "/world").then((r) => r.json());
    pending[id] = { kind: "mundo", promise: request };
    const result = await request.finally(() => { delete pending[id]; });
    creatorCache[id] = { setup: setupNow, result };  // si te vas a otra partida, al volver el mundo te espera
    if (currentId !== id) return;
    applyWorld(result);
  } catch (err) {
    if (currentId !== id) return;
    lastWorld = "";
    inWorld("worldText").innerHTML = render("*No se pudo crear el mundo (" + err.message + ").*");
    inWorld("worldGo").textContent = "Seguir sin mundo";
  } finally {
    clearInterval(timer);
    if (currentId === id) buttons.forEach((b) => { b.disabled = false; });
  }
}

const up1 = (t) => (t || "").replace(/^./, (c) => c.toUpperCase());
// «Cómo empiezas» con el punto de partida (Miguel, 9 dic): «Forastero. Llegaste anoche a… para…»
const startLine = (m) => m.partida ? (m.comienzo ? m.comienzo + ". " : "") + up1(m.partida) : m.comienzo;

// Lo que se genera sigue aunque cambies de partida: el servidor lo termina y lo guarda, y la página lo enseña al volver
const pending = {}, creatorCache = {};
function applyWorld(result) {
    lastWorld = result.world || "";
    lastStart = result.mundo?.comienzo || "";
    lastPartida = up1(result.mundo?.partida || "");
    inWorld("pcStart").textContent = lastPartida && "De dónde partes: " + lastPartida;
    inWorld("pcStart").hidden = !lastPartida;
    if (result.mundo) inWorld("worldText").replaceChildren(worldView(result.mundo,  // libre: sin actos
      result.mundo.rumores ? [] : (result.tirada || []).filter((c) => STORY_POSITIONS.includes(c.posicion)), result.historia));
    else inWorld("worldText").innerHTML = render(result.world || ("*" + result.error + "*"));
    pcAgeShown();  // la edad del formulario manda en «Tu personaje»
    showPcCreatures();
    if (result.world) {
      lastSpread = result.tirada || [];
      lastStory = result.historia || null;
      lastPcSpread = [];
      showPlayerSheet(result.ficha);
      portraitsOn = storyForm.querySelector("#portraits").checked && imagesReady;  // se pintan en el resumen
      if (storyForm.querySelector("#ownPortraits").checked) showWorldFaces();
    }
    inWorld("worldGo").textContent = result.world ? "Aceptar mundo" : "Seguir sin mundo";
}
function showCreatedWorld(id) {  // vuelves a una partida cuyo mundo se creó mientras estabas en otra
  const cached = creatorCache[id];
  lastSetup = cached.setup; freeGame = lastSetup.libre === "sí";
  portraitsOn = cached.setup.imagenes === "sí" && imagesReady;  // los de esta partida, no los de la anterior
  storyForm.remove();
  log.replaceChildren(worldCard);
  worldCard.hidden = false;
  document.body.classList.add("creating");
  form.hidden = true;
  showPhase("mundo");
  applyWorld(cached.result);
}

inWorld("worldAgain").onclick = async () => {
  try { await savePlayerSheet(); } catch { /* sin guardar, el mundo nuevo propone tu personaje de cero */ }
  createWorld();
};
// Crear partida en cuatro pasos: el formulario (narrador e historia) → el mundo → tu personaje → el resumen
let phase = "mundo", lastSetup = {}, lastWorld = "", lastStart = "", lastPartida = "";
function showPhase(next) {
  phase = next;
  inWorld("worldStep").hidden = next !== "mundo";
  inWorld("pcStep").hidden = next !== "personaje";
  if (next === "personaje") playerPresets.refresh(playerPresets.querySelector("select").value);
  if (!$("presetPanel").hidden) showPresetPanel();
  inWorld("recapStep").hidden = next !== "resumen";
  inWorld("worldAgain").hidden = next !== "mundo";
  inWorld("worldBack").textContent = { mundo: "Cambiar mundo", personaje: "Volver al mundo", resumen: "Cambiar personaje" }[next];
  inWorld("worldBack").title = next === "mundo" ? "Vuelve a tus opciones (narrador, historia…) para cambiarlas" : "";
  inWorld("worldAgain").title = "Otro mundo distinto, con las mismas opciones";
  inWorld("worldGo").title = next === "mundo" ? "Te quedas con este mundo y pasas a crear tu personaje" : "";
  inWorld("worldGo").textContent = { mundo: lastWorld ? "Aceptar mundo" : "Seguir sin mundo", personaje: "Ver resumen",
                                     resumen: "Empezar historia" }[next];
  inWorld("worldGo").disabled = false;
  const at = { mundo: 1, personaje: 2, resumen: 3 }[next];
  showSteps(inWorld("worldNav"), at, (n) => n === 0 ? () => { worldCard.remove(); showStorySetup(true); }
                                      : n === 1 && at > 1 ? () => showPhase("mundo")
                                      : n === 2 && at > 2 ? () => showPhase("personaje") : null);
  if (next === "personaje") {
    // pintar tu retrato, solo si marcaste «Con retratos» al principio (Miguel); poner una imagen tuya, siempre
    const paints = lastSetup.imagenes === "sí";
    inWorld("pcPaint").hidden = !paints;
    // sin «Con retratos», avisa de por qué no hay «Pintar mi retrato» (Miguel, 7 dic); sin motor de imágenes, no hay enlace
    inWorld("pcPortraitOff").hidden = paints;
    inWorld("pcPortraitTurnOn").hidden = !imagesReady;
    pcAgeShown();
    inWorld("pcName").focus();
  }
  if (next === "resumen") paintBeforeStart();
  worldCard.scrollIntoView({ block: "start" });
}

const pickedLabel = (name) => storyForm.querySelector('input[name="' + name + '"]:checked')?.parentElement.textContent.trim() || "";
// «Misterio, Romance (matiz: una venganza)»: lo escrito con el máximo ya marcado
const withNuance = (names, nuance) => (names || []).join(", ") + (nuance ? ((names || []).length ? " (matiz: " + nuance + ")" : nuance) : "");
function showRecap() {  // todo lo elegido, en una sola vista, antes de empezar
  const s = lastSetup, sheet = inWorld("playerSheet");
  const val = (key) => sheet.querySelector('input[data-definer="' + key + '"]')?.value.trim() || "";
  const points = [...sheet.querySelectorAll(".aptitudes > .label")].map((t, n) =>
    t.textContent.trim() + " " + (sheet.querySelectorAll('input[type="number"]')[n]?.value || 0));
  const [worldTitle, worldSummary] = lastWorld.split("\n").filter((l) => l.trim());
  // cuatro paneles (Narrador, Historia, Mundo, Tu personaje) con etiqueta arriba y valor debajo; los vacíos no salen
  const panel = (title, rows, wide = false) => {
    const box = el("section", "recap-box" + (wide ? " wide" : "")), list = el("dl");
    for (const [label, value] of rows) {
      if (!value) continue;
      list.append(el("dt", null, label), el("dd", null, value));
    }
    box.append(el("h4", null, title), list);
    return box;
  };
  const cap = (v) => v ? v[0].toUpperCase() + v.slice(1) : "";
  const grid = el("div", "recap-grid");
  // primero lo importante, el mundo y tu personaje (más abajo); luego tus elecciones, como los apartados del formulario
  const yesNo = (v) => v === "sí" ? "Sí" : "No";
  const marked = [...storyForm.querySelectorAll('input[name="element"]:checked')].map((i) => i.parentElement.textContent.trim());
  if (s.elemento_propio) marked.push(s.elemento_propio + " (el tuyo)");
  grid.append(
    panel("Narrador y tono", [["Estilo", cap(s.narrador)], ["Tono", cap(pickedLabel("register"))], ["Prosa", cap(s.prosa)],
                              ["Intensidad", cap(s.intensidad)], ["Detalles", s.tono]]),
    panel("Historia", [["Concepto", s.concepto], ["Trama", withNuance(s.generos, s.trama_matiz)],
                       ["Ambientación", withNuance(s.ambientacion, s.ambientacion_matiz)], ["Fantasía", cap(s.fantasia)],
                       ["Ritmo", cap(s.ritmo)], ["Duración", s.libre === "sí" ? "Libre" : cap(s.duracion)],
                       ["Cómo empiezas", lastStart || "Sorpresa"], ["Evitar", s.evitar]]),
    panel("Reglas y elementos", [["Mecánicas", yesNo(s.mecanicas)], ["Puede morir", s.mecanicas === "sí" ? yesNo(s.muerte) : ""],
                                 ["Elementos", s.libre === "sí" ? "" : marked.join(", ") || "Sorpresa (de tu tirada)"],
                                 ["Criaturas sobrenaturales", supernaturalLabel(s)],
                                 ["Criaturas", (s.criaturas || []).map((k) => CREATURES[k] || k).join(", ")],
                                 ["Obsesión secreta", s.romance === "no" ? "" : yesNo(s.obsesion && s.obsesion !== "nunca" ? "sí" : "no")]]),
    panel("Romance", [["Romance", s.romance === "no" ? "Sin romance" : s.interes || "Sí, según la historia"],
                      ["Sus pronombres", s.romance === "no" ? "" : s.interes_pronombres],
                      ["Otros intereses", s.pretendientes === "sí" ? s.pretendientes_quien || "Sí" : ""]]));
  const world = panel("Mundo", [], true);
  if (lastWorld) {
    world.append(el("p", "recap-world-name", (worldTitle || "").replace(/^#+\s*/, "")));
    if (worldSummary) world.append(el("p", "recap-world-sum", worldSummary.replace(/^\*|\*$/g, "")));
  } else world.append(el("p", null, "Sin mundo."));
  const me = panel("Tu personaje", [
    ["Nombre", inWorld("pcName").value.trim() + " (" + inWorld("pcPron").value + ")"], ["Edad", inWorld("pcAge").value],
    ["De dónde partes", lastPartida],
    ["Personalidad", pcPersona ? pcPersona + ": " + personaMeaning(pcPersona) : ""], ["Cómo es", inWorld("pcWho").value.trim()],
    [DEFINERS.eres, val("eres")], [DEFINERS.pesa, val("pesa")], [DEFINERS.buscas, val("buscas")],
    ["Descripción", val("aspecto")], ["Aptitudes", points.join(" · ")]], true);
  grid.prepend(world, me);
  inWorld("recap").replaceChildren(grid);
  // en el resumen, como cartas solo lo que salió de una tirada: el mundo y, si la hiciste, la de tu personaje
  // tus cartas en un solo panel: tu personalidad al lado de la tirada de tu historia (antes, dos tapetes grandes)
  const cards = el("section", "recap-box wide recap-cards");
  const table = el("div", "recap-table");
  const mine = [...(pcPersona ? [{ carta: pcPersona, titulo: "Personalidad", lectura: personaMeaning(pcPersona) }] : []), ...lastPcSpread];
  const column = (title, ...parts) => { const col = el("div", "recap-col"); col.append(el("small", null, title), ...parts); return col; };
  if (mine.length) {  // tu carta con su lectura al lado, en el mismo estilo que la tirada
    const line = el("div", "persona-line");
    line.append(cardRow(mine));
    if (pcPersona) {
      const row = el("div", "reading-row"), head = el("div", "reading-head");
      head.append(el("b", null, "Tu forma de ser"), el("span", "reading-card", pcPersona));
      const meaning = personaMeaning(pcPersona);
      row.append(head, el("p", "reading-meaning", meaning.charAt(0).toUpperCase() + meaning.slice(1) + "."),
                 el("p", "reading-effect", "Así eres al empezar; irá cambiando con lo que hagas."));
      line.append(row);
    }
    table.append(column("Tu personalidad", line));
  }
  if (lastStory?.tirada?.length) table.append(column("Tu tirada" + (lastStory.nombre ? " · " + lastStory.nombre : ""),
                                                     spreadOnly(lastStory.tirada.map(spreadCard), lastStory.huecos,
                                                                       lastSetup.duracion || "media")));
  if (table.children.length) { cards.append(el("h4", null, "Tus cartas"), table); grid.append(cards); }
  if (pcPainting) me.querySelector("h4").after(el("p", "recap-painting paint-status busy", "Retrato generándose…"));
  if (!inWorld("pcPortrait").hidden) {  // tu retrato, junto a tu personaje
    const img = el("img", "recap-portrait");
    img.src = inWorld("pcPortrait").src;
    img.alt = "Tu retrato";
    me.querySelector("h4").after(img);
  }
}

// El dado de cada frase de «Tu ficha»: la borra y la vuelve a sortear con una carta (las demás se quedan)
let lastPcSpread = [], lastSpread = [];
async function rollDefiner(key, button) {
  const box = inWorld("playerSheet");
  const input = (k) => box.querySelector('input[data-definer="' + k + '"]');
  const written = Object.fromEntries(Object.keys(DEFINERS).map((k) => [k, k === key ? "" : input(k).value.trim()]));
  button.disabled = true;
  button.classList.add("rolling");
  try {
    const result = await (await api("POST", "/conversations/" + currentId + "/definidores", written)).json();
    input(key).value = result.definidores[key] || "";
    lastPcSpread = result.tirada;
    inWorld("pcSpread").replaceChildren(cardRow(lastPcSpread));
  } catch (err) {
    alert("No se pudo hacer la tirada (" + err.message + ").");
  } finally {
    button.disabled = false;
    button.classList.remove("rolling");
  }
}

async function proposeLooks(button) {  // la IA escribe tu aspecto según el mundo y tu ficha; queda como referencia
  if (!inWorld("pcName").value.trim()) return inWorld("pcName").focus();
  button.disabled = true;
  button.textContent = "Escribiendo…";
  try {
    await savePlayer();
    const { descripcion } = await (await api("POST", "/conversations/" + currentId + "/descripcion")).json();
    if (descripcion) inWorld("pcLooks").querySelector('[data-definer="aspecto"]').value = descripcion;
  } catch (err) {
    alert("No se pudo proponer la descripción (" + err.message + ").");
  } finally {
    button.disabled = false;
    button.textContent = "Otra descripción";
  }
}

// En el resumen, con retratos activados, se pintan tu retrato y los que falten: al empezar ya están. Si no acaban a
// tiempo, la partida empieza igual (el servidor espera a que termine la tanda antes de narrar)
let pcPainting = false;
async function paintBeforeStart() {  // una sola tanda: tu retrato y los de los rostros
  if (!portraitsOn || currentId === null || painting) return;
  pcPainting = inWorld("pcPortrait").hidden;
  if (pcPainting) showPcPortrait("", true);
  if (phase === "resumen") showRecap();
  await paintPortraits();
  if (pcPainting && !inWorld("pcPortrait").hidden) showPcPortrait(inWorld("pcPortrait").src);
  else if (pcPainting) showPcPortrait("");
  pcPainting = false;
  if (phase === "resumen") showRecap();
}

// Miguel, 9 dic: sin hueco; mientras se pinta, el botón en gris y al lado «Retrato generándose…», luego «Retrato generado»
function showPcPortrait(url, busy = false) {
  const img = inWorld("pcPortrait"), status = inWorld("pcPaintStatus");
  img.hidden = !url;
  if (url) img.src = url;
  inWorld("pcPaint").disabled = busy;
  status.textContent = busy ? "Retrato generándose…" : url && status.textContent ? "Retrato generado" : "";
  status.classList.toggle("busy", busy);
}
inWorld("pcPaint").onclick = async () => {  // pinta tu retrato con lo que diga ahora tu ficha (sobre todo la descripción)
  if (!inWorld("pcName").value.trim()) return inWorld("pcName").focus();
  const button = inWorld("pcPaint"), started = Date.now();
  button.disabled = true;
  const before = inWorld("pcPortrait").hidden ? "" : inWorld("pcPortrait").src;
  showPcPortrait(before, true);
  const timer = setInterval(() => { inWorld("pcPaintStatus").textContent = "Retrato generándose… (" + Math.floor((Date.now() - started) / 1000) + " s)"; }, 1000);
  try {
    await savePlayer();
    const r = await (await api("POST", "/conversations/" + currentId + "/retratos/repintar", { nombre: inWorld("pcName").value.trim() })).json();
    if (r.error) { inWorld("pcPaintStatus").textContent = ""; alert(r.error); showPcPortrait(before); } else showPcPortrait(r.retrato);
  } catch (err) {
    inWorld("pcPaintStatus").textContent = "";
    showPcPortrait(before);
    alert("No se pudo pintar el retrato (" + err.message + "). Para pintarlo hace falta el motor de imágenes (apartado Imágenes).");
  } finally {
    clearInterval(timer);
    button.disabled = false;
    button.textContent = "Pintar otro retrato";
  }
};
inWorld("pcOwn").onchange = async (e) => {  // o pones tú la imagen
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  if (!inWorld("pcName").value.trim()) return inWorld("pcName").focus();
  try {
    await savePlayer();
    const imagen = await new Promise((ok, fail) => {
      const reader = new FileReader();
      reader.onload = () => ok(reader.result);
      reader.onerror = () => fail(reader.error);
      reader.readAsDataURL(file);
    });
    const r = await (await api("POST", "/conversations/" + currentId + "/retratos/propio", { nombre: inWorld("pcName").value.trim(), imagen })).json();
    if (r.error) alert(r.error); else showPcPortrait(r.retrato);
  } catch (err) {
    alert("No se pudo poner la imagen (" + err.message + ").");
  }
};

// Lo que ya has escrito de tu personaje (nombre, ficha, descripción), para no perderlo al volver a un paso anterior
function playerSoFar() {
  const pc = {}, name = inWorld("pcName").value.trim();
  if (name) Object.assign(pc, { nombre: name, pronombres: inWorld("pcPron").value });  // la edad, la del formulario
  if (inWorld("pcWho").value.trim()) pc.quien = inWorld("pcWho").value.trim();
  if (pcPersona && personaPicked) pc.personalidad = pcPersona;  // la del azar inicial aún no la has elegido tú
  if (pcCreatureValue()) pc.criatura = pcCreatureValue();
  inWorld("pcStep").querySelectorAll("[data-definer]").forEach((i) => { if (i.value.trim()) pc[i.dataset.definer] = i.value.trim(); });
  return pc;
}

// La edad en «Tu personaje» (Miguel, 9 dic): de adulto, se cambia aquí y el mundo se queda (solo se mueven las edades
// de los rostros); pasar a menor o dejar de serlo pide otro mundo, y eso se dice junto a la opción
// (Miguel, 9 dic: también a menor y vuelta, sin otro mundo: con 14 a 17 años se quitan el romance y la muerte)
const MINOR_AGE = "14 a 17 años";
const ROMANCE_KEYS = ["romance", "interes", "interes_pronombres", "obsesion", "pretendientes", "pretendientes_quien"];
function minorSafe(s) {  // como world.minor_safe: lo que cambia solo al tener 14 a 17 años (el romance se queda)
  if (s.edad !== MINOR_AGE) return s;
  return { ...s, obsesion: "nunca", pretendientes: "no", pretendientes_quien: "",
           generos: (s.generos || []).filter((g) => !/dark|erótic|sensual|sexo|sexual|gore/i.test(g)),
           trama_matiz: /dark|erótic|sensual|sexo|sexual|gore/i.test(s.trama_matiz || "") ? "" : s.trama_matiz,
           registro: s.registro === "oscuro" ? "drama" : s.registro, intensidad: s.intensidad === "intensa" ? "media" : s.intensidad };
}
// como ChatController._set_age: tu interés romántico y quien era de tu edad pasan contigo a tu franja nueva
// (Miguel, 9 dic). pcAgeBase: lo guardado al entrar en «Tu personaje»
let pcAgeBase = {};
function ageSwitch(base, edad) {
  const crossed = isMinor(base.edad) !== isMinor(edad);
  return minorSafe({ ...base, edad, ...(crossed ? { pretendientes: "no", pretendientes_quien: "" } : {}) });
}
function pcAgeShown() {  // al entrar en «Tu personaje»: la edad de la partida
  if (lastSetup.edad) inWorld("pcAge").value = lastSetup.edad;
  pcAgeBase = { ...lastSetup };
  showPcAge();
}
function showPcAge() {
  const note = inWorld("pcAgeNote"), age = inWorld("pcAge").value;
  const moved = pcAgeBase.edad && age !== pcAgeBase.edad;
  const loved = pcAgeBase.romance && pcAgeBase.romance !== "no";
  note.hidden = age !== MINOR_AGE && !moved;
  note.textContent = (age === MINOR_AGE ? "Con 14 a 17 años, la historia es para todos los públicos: sin contenido "
    + "intenso y tu personaje no puede morir; el romance, inocente y solo con alguien de tu edad. " : "")
    + (moved ? (loved ? "Tu interés romántico y quien era de tu edad pasan a tu edad nueva. "
                      : "Quien era de tu edad pasa a tu edad nueva. ") : "")
    + "El mundo se queda.";
}
inWorld("pcAge").addEventListener("change", () => {
  lastSetup = ageSwitch(pcAgeBase, inWorld("pcAge").value);  // que no vuelva la del formulario
  if ($("age")) { $("age").value = lastSetup.edad; showAges(); }
  showPcAge();
});

async function savePlayer() {  // nombre, pronombres y cómo es; y la ficha si hay mundo
  const pc = { nombre: inWorld("pcName").value.trim(), pronombres: inWorld("pcPron").value, quien: inWorld("pcWho").value.trim(),
               edad: inWorld("pcAge").value, personalidad: pcPersona, criatura: pcCreatureValue() };
  if (lastWorld) {
    await api("PUT", "/conversations/" + currentId + "/protagonist", pc);
    await savePlayerSheet();
  } else {  // sin mundo no hay ficha: se guarda junto a lo elegido en el formulario
    await api("PUT", "/conversations/" + currentId + "/story", { ...lastSetup, ...pc });
  }
  refreshList();
}

inWorld("worldBack").onclick = () => {
  if (phase === "mundo") { worldCard.remove(); showStorySetup(true); }  // el formulario, tal como lo dejaste
  else showPhase({ personaje: "mundo", resumen: "personaje" }[phase]);
};
inWorld("worldGo").onclick = async () => {
  if (phase === "mundo") return showPhase("personaje");
  if (phase === "personaje") {
    if (!inWorld("pcName").value.trim()) return inWorld("pcName").focus();
    if (!pcPersona) {  // la carta de personalidad es obligatoria
      inWorld("pcPersona").classList.add("missing");
      return inWorld("pcPersona").scrollIntoView({ block: "center" });
    }
    try { await savePlayer(); }
    catch (err) { return alert("No se pudo guardar tu personaje (" + err.message + ")."); }
    showRecap();
    return showPhase("resumen");
  }
  const withSheet = !inWorld("playerSheet").hidden;
  worldCard.remove();
  document.body.classList.remove("creating");
  document.body.classList.add("in-game");  // «Configuraciones» arriba: la de esta partida
  form.hidden = false;
  setMechanics(storyForm.querySelector("#mechanics").checked && withSheet);
  refreshInfluence();
  await playTurn("Empieza la historia.");
};

// El creador, limpio: ni el mundo, ni el personaje, ni los retratos de otra partida
function resetCreator() {
  lastWorld = ""; lastSetup = {}; lastSpread = []; lastPcSpread = []; lastStory = null;
  personaHome();  // antes de vaciar la ficha: la carta de personalidad no se puede perder con ella
  // nada del mundo, la ficha ni el resumen de la creación anterior
  for (const id of ["worldText", "worldSpread", "worldFaces", "playerSheet", "recap"]) inWorld(id).replaceChildren();
  for (const id of ["worldSpread", "worldFaces", "playerSheet"]) inWorld(id).hidden = true;
  inWorld("pcAge").value = "25 a 30 años";
  $("stage").hidden = $("stageToggle").hidden = true;
  $("stageCards").replaceChildren();
  stageChoice = null;  // otra partida: el panel de escena vuelve a decidir solo
  inWorld("pcName").value = inWorld("pcWho").value = "";
  inWorld("pcAge").value = "25 a 30 años";
  showPersona(randomPersona());  // cada partida nueva empieza en una carta distinta
  personaPicked = false;
  showPcPortrait("");
  // los retratos, siempre desmarcados al empezar otra partida: el formulario conservaba la marca de la anterior
  // y se pintaban sin pedirlo (Miguel: «si no clico generar imágenes, que no se generen»)
  storyForm.querySelector("#portraits").checked = storyForm.querySelector("#ownPortraits").checked = false;
  portraitsOn = false;
  inWorld("pcPaint").textContent = "Pintar mi retrato";
  inWorld("nameOptions").replaceChildren();
  inWorld("nameRoll").textContent = "Sugerir nombres";
}

function newConversation() {
  currentId = null;
  document.body.classList.remove("in-game");
  portraitsOn = false;  // una partida nueva no pinta nada hasta que marques «Retratos»
  resetCreator();
  hideTrial();
  setMechanics(false);
  goal = "";
  hintReady = false;
  mission = "";
  hurts = [];
  clock = null;
  progress = null;
  ended = false;
  newFaces = 0;
  showInfluence([]);
  $("sheets").hidden = true;
  showStorySetup();
  refreshList();
  document.body.classList.remove("menu");
}

async function openConversation(id, restarted = false) {  // restarted: reiniciada, vuelve a empezar sin el creador
  if (sharing) stopSharing();  // lo elegido era de la otra partida
  const conv = await (await api("GET", "/conversations/" + id)).json();
  currentId = id;
  $("sheets").hidden = true;  // las fichas, cerradas al entrar: se abren con «Fichas», arriba (Miguel)
  log.replaceChildren();
  hideTrial();
  document.body.classList.remove("creating");
  document.body.classList.toggle("in-game", !!(conv.messages.length || restarted));
  if (!$("presetPanel").hidden) showPresetPanel();  // el panel abierto pasa a ser el de esta partida
  resetCreator();
  if (conv.messages.length || restarted) form.hidden = false; else showStorySetup();  // partida sin empezar
  setMechanics(conv.mecanicas);
  goal = conv.objetivo || "";
  goalPending = !!conv.objetivo_pendiente;
  freeGame = !!conv.libre;
  hintReady = !!conv.pista;
  mission = conv.mision || "";
  hurts = (conv.consecuencias || []);
  clock = conv.reloj || null;
  progress = conv.progreso || null;
  ended = false;
  newFaces = 0;
  showInfluence(conv.influencia);
  portraitsOn = !!conv.imagenes;
  if (conv.terminada) endStory();
  else if (conv.mejora) showImprovement(conv.mejora, conv.fin_aventura);
  else if (conv.fin_aventura) showAdventureEnd();
  try { ratings = { id, ...(await (await api("GET", "/conversations/" + id + "/valoraciones")).json()) }; }
  catch { ratings = { id, turnos: {}, final: null }; }
  if (currentId !== id) return;  // mientras tanto se abrió otra partida
  conv.messages.forEach((m) => m.role === "user" && m.content === OPENING_SHOWN  // la escena la abrió el narrador
    ? bubble("note", "La historia sigue…") : bubble(m.role, m.content));
  log.querySelectorAll(".msg.assistant").forEach(rateBar);
  moreOpen = false;
  showInfluence(influence);  // otra vez, ya con los turnos en la página (las ayudas del modo libre los cuentan)
  renderSheets();
  refreshList();
  document.body.classList.remove("menu");
  const busy = pending[id];
  if (!conv.messages.length && (busy?.kind === "mundo" || creatorCache[id]?.result?.world)) {
    if (!busy) return showCreatedWorld(id);
    storyForm.remove();
    log.replaceChildren(worldCard);
    worldCard.hidden = false;
    document.body.classList.add("creating");
    form.hidden = true;
    showPhase("mundo");
    const timer = showWorldProgress();
    busy.promise.finally(() => { clearInterval(timer); if (currentId === id && creatorCache[id]) showCreatedWorld(id); });
  } else if (busy?.kind === "turno") {
    const note = bubble("note", "La narración de esta partida se sigue escribiendo…");
    send.disabled = true;
    busy.promise.finally(() => { if (currentId === id) openConversation(id); else note.remove(); });
  }
}

async function removeConversation(id, title) {
  if (!confirm("¿Borrar la partida «" + title + "»? No se puede deshacer.")) return;
  await api("DELETE", "/conversations/" + id);
  if (id === currentId) newConversation(); else refreshList();
}

async function clearConversation() {  // vuelve al prólogo con el mismo mundo, personaje y configuración (Miguel)
  if (!confirm("¿Reiniciar esta partida? La historia volverá a empezar desde el prólogo, con el mismo mundo y el mismo personaje.")) return;
  const id = currentId;
  const r = await (await api("DELETE", "/conversations/" + id + "/messages")).json();
  await openConversation(id, r.mundo);
  if (r.mundo && currentId === id) await playTurn("Empieza la historia.");
}

async function deleteAll() {
  if (!confirm("¿Borrar TODAS las partidas? No se puede deshacer.")) return;
  await api("DELETE", "/conversations");
  newConversation();
}

// --- modelo de IA: se elige la primera vez y se puede cambiar ---
let modelState = null;

async function loadModel() {
  modelState = await (await api("GET", "/model")).json();
  const current = modelState.options.find((o) => o.id === modelState.model);
  $("modelName").textContent = modelState.usar_api ? modelState.api.model + " (internet)"
    : current ? current.name : (modelState.model || "sin elegir");
  $("changeModel").hidden = modelState.fixed;
  if (!modelState.ready && !modelState.fixed) openSetup(false);  // primera vez (o modelo borrado): hay que elegir
  loadImages();  // con Infomaniak, los retratos se pintan allí: cambia con la IA elegida
}

function openSetup(cancellable) {
  const s = modelState;
  $("setupHint").textContent = !s.ollama ? "Ollama no responde. Ábrelo y vuelve a intentarlo."
    : "Se descarga una sola vez y después funciona sin internet." +
      (s.gpu_memory_gb ? " Tu tarjeta gráfica tiene " + s.gpu_memory_gb + " GB." : "");
  // sin tarjeta gráfica suficiente (o con poca RAM), la IA local va con el procesador: avisar antes de descargar
  const lowRam = s.ram_gb && s.ram_gb < 12;
  $("slowWarning").hidden = !s.ollama || !(s.lento || lowRam);
  $("slowText").textContent = (s.gpu_memory_gb ? "Tu tarjeta gráfica tiene poca memoria"
    : "No hemos encontrado una tarjeta gráfica NVIDIA") + (s.ram_gb ? " y tu ordenador tiene " + s.ram_gb + " GB de RAM" : "")
    + ". La IA irá con el procesador: crear el mundo puede tardar varios minutos y cada turno, uno o dos, "
    + (lowRam ? "y el ordenador puede quedarse congelado. " : "y con el modelo Potente el ordenador puede ir muy justo. ")
    + "Te recomendamos una IA de internet (con Infomaniak, céntimos por partida).";
  // además de los de la lista, los que ya hay en Ollama y uno escrito a mano («Otro modelo»)
  const others = (s.others || []).map((id) => ({ id, name: id, installed: true, size_gb: null,
    description: "Ya estaba en Ollama. No se ha probado con Fábula: puede narrar peor o fallar al crear el mundo." }));
  const listed = [...s.options, ...others];
  const chosen = s.model && listed.some((o) => o.id === s.model) ? s.model : s.recommended;
  $("options").replaceChildren(...listed.map((o) => {
    const label = document.createElement("label"), radio = document.createElement("input");
    const title = document.createElement("strong"), info = document.createElement("small");
    label.className = "option";
    radio.type = "radio"; radio.name = "model"; radio.value = o.id; radio.checked = o.id === chosen;
    radio.onchange = () => {
      $("setupGo").textContent = o.installed ? "Usar este modelo" : "Descargar y usar";
      // al cambiar de modelo, ofrecer borrar el anterior (se borra después de que el nuevo esté listo)
      const old = s.ready && s.model !== o.id && s.options.find((p) => p.id === s.model);
      $("removeOld").hidden = !old;
      if (old) $("removeOldText").textContent = "Borrar «" + old.name + "» al terminar" + (old.size_gb ? " (libera " + old.size_gb + " GB)" : "");
    };
    if (radio.checked) radio.onchange();
    title.textContent = o.name + " ";
    for (const [show, text] of [[o.id === s.recommended, "Recomendado para tu ordenador"], [o.installed, "Ya descargado"]]) {
      if (show) { const b = document.createElement("span"); b.className = "badge"; b.textContent = text; title.append(b); }
    }
    info.textContent = [o.description, o.size_gb && o.size_gb + " GB", o.id !== o.name && o.id].filter(Boolean).join(" · ");
    label.append(radio, title, info);
    return label;
  }), customModelOption());
  // IA en internet: lo guardado (la clave no vuelve: se deja vacía y el servidor usa la guardada)
  $("apiProvider").replaceChildren(...s.providers.map((p) => new Option(p.name, p.id)));
  $("apiProvider").value = s.api?.provider || "infomaniak";
  $("apiUrl").value = s.api?.provider === "otro" ? s.api.url : "";
  $("apiKey").value = "";
  $("apiKey").placeholder = s.api?.key_hint ? "Guardada (" + s.api.key_hint + "); escribe otra para cambiarla" : "";
  $("apiModel").value = s.api?.model || "";
  $("apiModels").replaceChildren();
  showProvider();
  setMode(s.usar_api || !s.ollama ? "api" : "local");
  $("pullStatus").hidden = true;
  $("setupCancel").hidden = !cancellable;
  $("setup").hidden = false;
  if (!s.ollama) waitForOllama(cancellable);
}

// Ollama no respondía (cerrado, arrancando o actualizándose): mientras la ventana siga abierta, se vuelve a
// preguntar cada 3 s y, en cuanto responde, se pone al día sin cambiar la pestaña elegida (antes había que cerrarla
// y volver a abrirla)
function waitForOllama(cancellable) {
  setTimeout(async () => {
    if ($("setup").hidden) return;
    try {
      const fresh = await (await api("GET", "/model")).json();
      if (fresh.ollama) {
        const mode = document.querySelector('input[name="aiMode"]:checked')?.value;
        modelState = fresh;
        openSetup(cancellable);
        if (mode) setMode(mode);
        return;
      }
    } catch {}
    waitForOllama(cancellable);
  }, 3000);
}

function aiMode() { return document.querySelector('input[name="aiMode"]:checked').value; }

function setMode(mode) {
  document.querySelector('input[name="aiMode"][value="' + mode + '"]').checked = true;
  $("localBox").hidden = mode !== "local";
  $("apiBox").hidden = mode !== "api";
  $("pullStatus").hidden = true;
  $("setupGo").disabled = mode === "local" && !modelState.ollama;
  if (mode === "api") $("setupGo").textContent = "Probar y usar";
  else document.querySelector('input[name="model"]:checked')?.onchange();  // pone su texto al botón
}
document.querySelectorAll('input[name="aiMode"]').forEach((r) => { r.onchange = () => setMode(r.value); });
$("slowToApi").onclick = () => setMode("api");

function showProvider() {
  const p = modelState.providers.find((x) => x.id === $("apiProvider").value);
  $("apiUrlRow").hidden = p.id !== "otro";
  $("apiKeysLink").hidden = !p.keys;
  if (p.keys) $("apiKeysLink").href = p.keys;
  $("apiModels").replaceChildren();
}
$("apiProvider").onchange = () => {
  showProvider();
  const same = $("apiProvider").value === modelState.api?.provider;
  $("apiModel").value = same ? modelState.api.model : "";
  $("apiKey").placeholder = same && modelState.api?.key_hint ? "Guardada (" + modelState.api.key_hint + ")" : "";
};

function apiChoice() {
  return { provider: $("apiProvider").value, url: $("apiUrl").value, key: $("apiKey").value, model: $("apiModel").value };
}

function setupMessage(text) {
  $("pullStatus").hidden = false;
  $("pullBar").hidden = true;
  $("pullText").textContent = text;
}

$("apiList").onclick = async () => {
  $("apiList").disabled = true;
  setupMessage("Consultando los modelos…");
  try {
    const result = await (await api("POST", "/model/api/models", apiChoice())).json();
    if (result.error) return setupMessage(result.error);
    $("apiModels").replaceChildren(...result.models.map((m) => new Option(m, m)));
    setupMessage(result.models.length + " modelos disponibles: despliega la casilla «Modelo» para elegir uno.");
    $("apiModel").focus();
  } catch (err) {
    setupMessage(err.message);
  } finally {
    $("apiList").disabled = false;
  }
};

async function useApi() {
  $("setupGo").disabled = $("setupCancel").disabled = true;
  setupMessage("Probando la conexión…");
  try {
    const result = await (await api("POST", "/model/api", apiChoice())).json();
    if (result.error) return setupMessage(result.error);
    $("setup").hidden = true;
    await loadModel();
  } catch (err) {
    setupMessage(err.message);
  } finally {
    $("setupGo").disabled = $("setupCancel").disabled = false;
  }
}

const CUSTOM_MODEL = "__otro__";
// «Otro modelo»: cualquiera de ollama.com escrito a mano, con aviso de que no está probado
function customModelOption() {
  const label = document.createElement("label"), radio = document.createElement("input");
  const title = document.createElement("strong"), info = document.createElement("small");
  const input = document.createElement("input");
  label.className = "option";
  radio.type = "radio"; radio.name = "model"; radio.value = CUSTOM_MODEL;
  radio.onchange = () => {
    $("setupGo").textContent = "Descargar y usar";
    $("removeOld").hidden = true;  // un modelo sin probar: mejor conservar el anterior por si no va bien
    input.focus();
  };
  title.textContent = "Otro modelo de Ollama";
  input.id = "customModel"; input.type = "text"; input.maxLength = 100; input.spellcheck = false;
  input.autocomplete = "off"; input.placeholder = "Su nombre en ollama.com, por ejemplo qwen3:8b";
  input.onfocus = () => { if (!radio.checked) { radio.checked = true; radio.onchange(); } };
  info.append("No se ha probado con Fábula: puede narrar peor, mezclar idiomas o fallar al crear el mundo. "
    + "Mira cuánto ocupa antes de descargarlo. ", input);
  label.append(radio, title, info);
  return label;
}

async function chooseModel() {
  if (aiMode() === "api") return useApi();
  $("pullBar").hidden = false;
  let id = document.querySelector('input[name="model"]:checked')?.value;
  const custom = id === CUSTOM_MODEL;
  if (custom) id = $("customModel").value.trim();
  if (!id) return;
  $("setupGo").disabled = $("setupCancel").disabled = true;
  $("pullStatus").hidden = false;
  $("pullBar").removeAttribute("value");  // barra "en espera" hasta que haya porcentaje
  $("pullText").textContent = "Preparando…";
  try {
    const removePrevious = !$("removeOld").hidden && $("removeOldBox").checked;
    const resp = await api("POST", "/model", { id, remove_previous: removePrevious, custom });
    const reader = resp.body.getReader(), decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop();  // la última puede estar a medias
      for (const line of lines.filter(Boolean)) {
        const event = JSON.parse(line);
        if (event.error) throw new Error(event.error);
        if (event.percent != null) { $("pullBar").value = event.percent; $("pullText").textContent = "Descargando… " + event.percent + " %"; }
        else if (event.status) $("pullText").textContent = event.status;
        if (event.done) { $("setup").hidden = true; await loadModel(); }
      }
    }
  } catch (err) {
    $("pullText").textContent = err.message;
  } finally {
    $("setupGo").disabled = $("setupCancel").disabled = false;
  }
}

// Mientras el analista repasa el turno se puede escribir la jugada siguiente (auditoría, 9 dic): «Enviar» la deja en
// cola y sale sola en cuanto acaba. Mientras el narrador escribe o el árbitro mira, Intro no manda nada.
let analysing = false, queued = false;
function queueSend(on) {
  queued = on;
  send.textContent = on ? "En cola…" : "Enviar";
  send.title = on ? "Se enviará en cuanto el analista acabe de repasar el turno" : "";
}
form.addEventListener("submit", (e) => {
  e.preventDefault();
  const question = text.value.trim();
  if (!question) return;
  if (analysing) return queueSend(true);
  if (send.disabled) return;
  text.value = "";
  if (mechanics && currentId !== null) judgeAndPlay(question, false); else playTurn(question);
});
// «Nota al narrador»: lo escrito en el cuadro no es una acción, sino una corrección (models/revise.py, ChatController.note)
$("noteBtn").onclick = async () => {
  const note = text.value.trim(), id = currentId;
  if (!note) { text.placeholder = "Escribe aquí la corrección (por ejemplo: «Iván sigue en la sala») y pulsa «Corregir»"; text.focus(); return; }
  if (id === null) return;
  $("noteBtn").disabled = send.disabled = true;
  const wait = bubble("note", "Corrección: " + note + " (corrigiendo…)");
  try {
    const result = await (await api("POST", "/conversations/" + id + "/nota", { texto: note })).json();
    text.value = "";
    wait.innerHTML = render("**Corrección:** " + result.nota + (result.corregido ? " · último turno corregido" : "") + " · fijada en el Diario");
    const turns = log.querySelectorAll(".msg.assistant");
    if (result.corregido && turns.length && currentId === id) {
      turns[turns.length - 1].innerHTML = render(result.corregido);
      markNames(turns[turns.length - 1]);
    }
  } catch (err) {
    wait.textContent = "No se pudo enviar la nota (" + err.message + ").";
  } finally {
    $("noteBtn").disabled = send.disabled = false;
    text.focus();
  }
};

$("risk").onclick = () => {
  const question = text.value.trim();
  if (!question) return text.focus();
  text.value = "";
  judgeAndPlay(question, true);
};

// --- pruebas: el árbitro, tu mano de cartas y el resultado (ver models/trial.py) ---
const trialBox = $("trial");
let mechanics = false;
let influence = [];
function setMechanics(on) { mechanics = !!on; $("risk").hidden = !mechanics; showInfluence(influence); }
let mission = "";  // la misión de la aventura: el objetivo de ahora es un paso de ella
let hintReady = false;  // «Pedir pista»: tras varios turnos sin avanzar en la misión (sin contar la charla)
const FREE_HELP_AFTER = 5, FREE_CLOSE_AFTER = 20;  // modo libre: turnos narrados antes de «Más…» y de «Cerrar la historia»
let moreOpen = false;  // «Más…» desplegado
let goal = "", hurts = [], clock = null, progress = null, ended = false;  // hurts: las seis casillas (null si libre)
// el objetivo nuevo aún no lo ha planteado la historia (partida de Sanae: la barra lo contaba antes que el relato)
let goalPending = false;
function showGoal(text, pending) { goal = text || ""; goalPending = !!pending && !goal; showInfluence(influence); }
// encima de la caja de escribir: tu objetivo ahora y tus cartas de Influencia (con su nombre al pasar por encima)
function showInfluence(cards) {
  influence = cards || [];
  const box = $("influence"), withCards = mechanics && influence.length;
  // siempre a la vista mientras se juega (también durante una prueba); no al crear la historia ni al acabarla
  // (el formulario y la tarjeta del mundo están en la página desde el principio, ocultos: cuenta si se ven)
  const creating = [storyForm, worldCard].some((n) => n.isConnected && !n.hidden);
  const pending = goalPending && !goal && !freeGame;
  box.hidden = (!goal && !pending && !withCards && !hurts.some(Boolean) && !progress) || ended || creating;
  let goalLine = null;  // sin emojis: etiquetas de texto, como «Tu Influencia:»
  if (goal || pending || (freeGame && hintReady)) {  // modo libre: aunque aún no persigas nada, sus botones
    goalLine = el("span", "goal");
    // corto, sin el «porque…» (Miguel, 8 dic: la frase entera, repetida, confundía); el porqué, en el globo
    const [short, ...why] = goal.split(/,?\s+porque\s+/i);
    goalLine.dataset.why = why.length ? "Porque " + why.join(" porque ").replace(/\.$/, "") + "." : "";
    if (goal) goalLine.append(el("b", null, freeGame ? "Lo que persigues: " : "Objetivo actual: "), short.replace(/[.,\s]+$/, ""));
    else if (pending) goalLine.append(el("b", null, "Objetivo actual: "), el("em", null, "por descubrir"));
  }
  if (goalLine) goalLine.title = pending ? "La historia te planteará qué toca ahora"
                                         : goalLine.dataset.why || "Lo que intentas conseguir ahora";
  // la misión de la que es un paso, solo en el globo (Miguel, 9 dic: en la barra, cargaba demasiado)
  if (goalLine && mission && goal && !ended && goal.toLowerCase().replace(/\.$/, "") !== mission.toLowerCase()) {
    goalLine.title += "\nEs un paso de tu misión: " + mission.charAt(0).toLowerCase() + mission.slice(1);
  }
  if (goalLine && hintReady && !ended && !pending) {  // la pista, de un objetivo que ya conoces
    const ask = el("button", "hint-btn", freeGame ? "¿Qué podría hacer?" : "Pedir pista");
    ask.type = "button";
    ask.title = freeGame ? "Tres ideas: seguir un rumor, una travesura o algo de tu pasado (eliges y la cambias si quieres)"
                         : "Llevas un rato sin avanzar: te propone una acción en la caja de escribir (la mandas o la cambias)";
    ask.onclick = askHint;
    // modo libre: las ayudas van plegadas tras «Más…» y tardan unos turnos en salir (Miguel: que no se pulsen por
    // defecto); «Cerrar la historia», más tarde aún: desenlace y clímax con lo que más pesa, y el epílogo
    const turns = log.querySelectorAll(".msg.assistant").length;
    if (!freeGame) goalLine.append(" ", ask);
    else if (turns >= FREE_HELP_AFTER) {
      const more = el("button", "link", moreOpen ? "Menos" : "Más…");
      more.type = "button";
      more.title = "Ayudas: ideas de qué podrías hacer y, más adelante, cerrar la historia";
      more.setAttribute("aria-expanded", String(moreOpen));
      more.onclick = () => { moreOpen = !moreOpen; showInfluence(influence); };
      goalLine.append(" ", more);
      if (moreOpen) {
        goalLine.append(" ", ask);
        if (turns >= FREE_CLOSE_AFTER) {
          const close = el("button", "hint-btn", "Cerrar la historia");
          close.type = "button";
          close.title = "Dos turnos más (desenlace y clímax con lo que más pesa) y el epílogo";
          close.onclick = closeStory;
          goalLine.append(" ", close);
        }
      }
    }
  }
  if (goalLine && freeIdeas.length && !ended) {  // las tres ideas de «¿Qué podría hacer?»: una pulsación la escribe
    const box = el("span", "free-ideas");
    for (const idea of freeIdeas) {
      const b = el("button", "link", idea);
      b.type = "button";
      b.onclick = () => { text.value = idea; text.focus(); freeIdeas = []; showInfluence(influence); };
      box.append(b);
    }
    goalLine.append(box);
  }
  const chips = withCards ? [el("span", null, "Tu Influencia:"), ...influence.map((name) => {
    const [rank, , suit] = name.split(" ");
    const chip = el("span", "mini", (RANK_SHORT[rank] || rank) + " ");
    chip.append(suitIcon(suit));
    chip.dataset.card = name;  // qué carta es, al pasar el ratón (cardTip)
    chip.classList.add("influence");
    chip.querySelectorAll("[title]").forEach((n) => n.removeAttribute("title"));
    return chip;
  })] : [];
  // las consecuencias: seis círculos (amarillo leve, naranja moderada, rojo grave); al pasar por encima, el globo
  // «Tu estado» con todas (Miguel: minimalista, el detalle solo al pasar el ratón; fillHurtTip)
  let marks = [];
  if (hurts.length && (mechanics || hurts.some(Boolean))) {
    const wrap = el("span", "hurts"), dots = el("span", "dots");
    wrap.tabIndex = 0;
    hurts.forEach((h) => dots.append(el("span", "dot" + (h ? " " + h.gravedad : ""))));
    wrap.append(el("span", null, "Consecuencias:"), dots);
    marks = [wrap];
  }
  let stage = null;  // por dónde va la aventura; en el clímax, su reloj
  if (clock) {
    stage = el("span", "stage climax", "Clímax " + "●".repeat(clock.valor) + "○".repeat(clock.total - clock.valor));
    stage.title = "Reloj del clímax: un éxito total llena 2 casillas y conseguirlo a un precio, 1. Al llenarse, lo has conseguido.";
  } else if (progress) {
    stage = el("span", "stage", "Aventura " + progress.aventura + " · "
                                + (progress.terminada ? "terminada" : "paso " + progress.paso + " de " + progress.total));
    stage.title = "Por dónde va la aventura";
  }
  box.replaceChildren(...[stage, goalLine, ...marks, ...chips].filter(Boolean));
}
async function askHint(event) {
  const button = event.currentTarget, id = currentId;
  button.disabled = true;
  button.textContent = "Pensando…";
  try {
    const r = await (await api("POST", "/conversations/" + id + "/pista")).json();
    if (currentId !== id) return;
    if (r.error) bubble("note", r.error);
    if (r.ideas) { freeIdeas = r.ideas; showInfluence(influence); }  // modo libre: tres ideas para elegir
    if (r.accion) {  // la acción propuesta, en tu caja de escribir: la mandas tal cual o la cambias
      text.value = r.accion;
      text.focus();
      text.setSelectionRange(text.value.length, text.value.length);
      hintReady = false;
      showInfluence(influence);
    }
  } catch (err) {
    bubble("note", "No se pudo pedir la pista (" + err.message + ").");
  } finally {
    button.disabled = false;
    button.textContent = freeGame ? "¿Qué podría hacer?" : "Pedir pista";
  }
}
let freeIdeas = [];
async function closeStory() {  // modo libre: «Cerrar la historia»
  if (!confirm("¿Cerrar la historia? Serán dos turnos más (desenlace y clímax) y el epílogo.")) return;
  try {
    await api("POST", "/conversations/" + currentId + "/cerrar");
    hintReady = false; freeIdeas = []; moreOpen = false;
    showInfluence(influence);
    bubble("note", "La historia va hacia su final: escribe qué haces y llegarán el desenlace, el clímax y el epílogo.");
  } catch (err) {
    bubble("note", "No se pudo cerrar la historia (" + err.message + ").");
  }
}
async function refreshInfluence(announce = false) {  // announce: avisar en el chat de la carta ganada
  if (currentId === null) return;
  try {
    const data = await (await api("GET", "/conversations/" + currentId + "/sheets")).json();
    const cards = data.protagonista?.influencia || [];
    const gained = cards.filter((c) => !influence.includes(c));
    if (announce && gained.length) bubble("tarot", "Ganas una carta de Influencia: *" + gained[0] + "*");
    showInfluence(cards);
  } catch { /* la fila se queda como estaba */ }
}
function showTrial(...children) {  // la prueba ocupa el sitio de la caja de escribir (la fila de encima, no)
  form.hidden = true;
  trialBox.hidden = false;
  trialBox.classList.remove("resolving");
  trialBox.replaceChildren(...children.filter(Boolean));
  log.scrollTop = log.scrollHeight;
}
function hideTrial() {
  if (trialBox.hidden) return;
  trialBox.hidden = true;
  trialBox.replaceChildren();
  trialBox.classList.remove("resolving");
  form.hidden = false;
  showInfluence(influence);
  text.focus();
}
function actionButton(label, onclick, ghost) {
  const b = el("button", ghost ? "ghost" : null, label);
  b.type = "button";
  b.onclick = onclick;
  return b;
}
function actions(...buttons) {
  const box = el("div", "choices");  // no «actions»: es la clase de los botones de la cabecera
  box.append(...buttons);
  return box;
}
const RANK_SHORT = { As: "A", Dos: "2", Tres: "3", Cuatro: "4", Cinco: "5", Seis: "6", Siete: "7", Ocho: "8", Nueve: "9", Diez: "10" };
function playingCard(name, trump, extraClass) {  // «Siete de Copas» → «7» y el icono del palo; las de triunfo, resaltadas
  const [rank, , suit] = name.split(" ");
  const c = el("button", "playing-card" + (suit === trump ? " trump" : "") + (extraClass ? " " + extraClass : ""));
  c.type = "button";
  c.dataset.card = name;  // al pasar el ratón: qué carta es y qué significa (cardTip)
  c.dataset.trump = trump || "";
  c.setAttribute("aria-label", name + (suit === trump ? " (triunfo)" : ""));
  const pip = el("span", "pip", (RANK_SHORT[rank] || rank) + " ");
  pip.append(suitIcon(suit));
  c.append(tarotImg(name), pip, el("small", null, name));
  c.querySelectorAll("[title]").forEach((n) => n.removeAttribute("title"));  // sin el globo del navegador encima
  return c;
}
// lo mismo que trial.resolve (models/trial.py): qué sale si juegas `mine` contra la del mundo
const CARD_WORTH = { As: 11, Dos: 2, Tres: 3, Cuatro: 4, Cinco: 5, Seis: 6, Siete: 7, Ocho: 8, Nueve: 9, Diez: 10 };
function cardOutcome(mine, world, trump) {
  const [rm, sm] = mine.split(" de "), [rw, sw] = world.split(" de ");
  if (sm === trump && (sw !== trump || CARD_WORTH[rm] > CARD_WORTH[rw])) return "total";  // igual que trial.resolve
  if ((sm === trump) === (sw === trump) && CARD_WORTH[rm] >= CARD_WORTH[rw]) return "complicacion";
  return "fallo";
}
const OUTCOME_WORDS = { total: "Éxito", complicacion: "Con precio", fallo: "Fallo" };
const OUTCOME_TIPS = { total: "Si la juegas: éxito total.", complicacion: "Si la juegas: lo consigues, pero con complicación.",
                       fallo: "Si la juegas: fallo." };
function markOutcome(card, name, world, trump, i) {  // color y palabra de lo que saldría; --i, para repartirlas una a una
  const result = cardOutcome(name, world, trump);
  card.classList.add("out-" + result);
  card.dataset.outcome = result;
  card.style.setProperty("--i", i);
  card.append(el("span", "outcome", OUTCOME_WORDS[result]));
  return card;
}
function handGroup(label, cards) {  // «Tu mano» encima de sus cartas: así la fila cabe y las cartas se encogen
  const group = el("div", "hand-group"), row = el("div", "hand-cards");
  group.style.setProperty("--n", cards.length);
  row.append(...cards);
  group.append(el("span", "label", label), row);
  return group;
}

// El árbitro mira si hay riesgo (forced: el jugador pulsó «Tirar» y la prueba va sí o sí)
async function judgeAndPlay(question, forced) {
  send.disabled = $("risk").disabled = true;
  const wait = bubble("note", forced ? "El árbitro prepara la prueba…" : "El árbitro mira si hay riesgo…");
  let verdict;
  try {
    verdict = await (await api("POST", "/conversations/" + currentId + "/judge", { text: question, forzado: forced })).json();
  } catch (err) {
    verdict = { riesgo: false, error: "El árbitro no ha respondido (" + err.message + ")." };
  } finally {
    wait.remove();
    send.disabled = $("risk").disabled = false;
  }
  if (verdict.error) bubble("note", verdict.error);
  if (forced) {
    if (verdict.palo) return startTrial(question, verdict);
    text.value = question;  // no se pudo: lo escrito vuelve a la caja
    return;
  }
  if (!verdict.riesgo) return playTurn(question);
  if (verdict.percepcion) return startTrial(question, verdict);  // escuchar, buscar, recordar: tirada directa
  showTrial(el("p", null, "Esto tiene riesgo: " + verdict.motivo + ". Sería una prueba de " + verdict.aptitud
                           + " (" + verdict.dificultad + "). ¿Te arriesgas?"),
    actions(actionButton("Cambiar lo que hago", () => { hideTrial(); text.value = question; }, true),
            actionButton("Seguir sin prueba", () => { hideTrial(); playTurn(question); }, true),
            actionButton("Arriesgarme", () => startTrial(question, verdict))));
}

async function startTrial(question, verdict) {
  let t;
  try {
    t = await (await api("POST", "/conversations/" + currentId + "/trial",
                         { palo: verdict.palo, dificultad: verdict.dificultad, estorba: !!verdict.estorba,
                           percepcion: !!verdict.percepcion })).json();
  } catch (err) {
    bubble("note", "No se pudo repartir la prueba (" + err.message + ").");
    hideTrial();
    text.value = question;
    return;
  }
  const world = playingCard(t.mundo, t.palo, "world");
  world.disabled = true;
  world.style.setProperty("--i", 0);
  const mine = t.mano.map((name, i) => {
    const c = markOutcome(playingCard(name, t.palo), name, t.mundo, t.palo, i + 1);
    c.onclick = () => playCard(question, name, c);
    return c;
  });
  const spare = (t.influencia || []).map((name, i) => {
    const c = markOutcome(playingCard(name, t.palo, "influence"), name, t.mundo, t.palo, t.mano.length + i + 1);
    c.onclick = () => playCard(question, name, c);
    return c;
  });
  const row = el("div", "hand");
  row.append(handGroup("El mundo juega", [world]), handGroup("Tu mano", mine));
  if (spare.length) row.append(handGroup("Tu Influencia ganada (se gasta)", spare));
  const header = el("p", null, (t.percepcion ? "Tirada de percepción · " + (verdict.motivo || t.aptitud)
                                            : "Prueba de " + t.aptitud) + " (" + t.dificultad + "). Triunfo: ");
  header.append(withSuit(null, t.palo, t.palo + ". Elige qué carta juegas:"));
  showTrial(header,
            t.estorba ? el("small", null, "Una de tus consecuencias te estorba: robas una carta menos.") : null,
            t.objeto ? el("small", null, "Usas " + t.objeto + ": robas una carta más.") : null, row);
}

// «Conseguirlo a un precio» deja una consecuencia leve (y devuelve Influencia); después se narra
async function chooseAndPlay(question, choice) {
  trialBox.querySelectorAll("button").forEach((b) => { b.disabled = true; });
  let r = { mensajes: [], final: false };
  try {
    r = await (await api("POST", "/conversations/" + currentId + "/trial/choice", { eleccion: choice })).json();
    r.mensajes.forEach((m) => bubble("tarot", m));
    influence = r.influencia;
    hurts = (r.consecuencias || []);
  } catch (err) {
    bubble("note", "No se pudo guardar tu elección (" + err.message + ").");
  }
  hideTrial();
  playTurn(question, { eleccion: choice, final: r.final });
}

// tras el clímax: terminar la historia aquí (epílogo) u otra aventura en el mismo mundo
// Misión cumplida: un punto de ficha. Botones con cada aptitud que aún puede subir; la sugerida (la que más usaste), primero.
function showImprovement(m, thenEnd) {
  const list = [...m.aptitudes].sort((x, y) => (y.palo === m.sugerida) - (x.palo === m.sugerida));
  const buttons = list.map((a) => {
    const b = actionButton("", () => improve(a.palo, thenEnd), a.palo !== m.sugerida);
    b.append(withSuit("name", a.palo, a.nombre + " " + a.puntos + " → " + (a.puntos + 1)));
    if (a.palo === m.sugerida) b.title = "La que más has usado en esta misión";
    return b;
  });
  showTrial(el("p", null, "Misión cumplida: ganas 1 punto. ¿Qué aptitud mejora?"),
    el("small", null, "Cada punto es una carta más en tu mano cuando haces una prueba con esa aptitud (máximo " + m.tope + ")."),
    actions(...buttons));
}

async function improve(suit, thenEnd) {
  trialBox.querySelectorAll("button").forEach((b) => { b.disabled = true; });
  try {
    const r = await (await api("POST", "/conversations/" + currentId + "/mejora", { palo: suit })).json();
    bubble("tarot", r.mensaje);
  } catch (err) {
    bubble("note", "No se pudo mejorar la aptitud (" + err.message + ").");
  }
  hideTrial();
  if (thenEnd) showAdventureEnd();
  renderSheets();
  if (openNext && !thenEnd) showContinue();  // la mejora ya está: aviso de fin de escena y «Continuar»
}

function showAdventureEnd() {
  showTrial(el("p", null, "La aventura ha terminado. ¿Qué quieres hacer?"),
    el("small", null, "Con «Otra aventura», el mundo cambia por lo que ha pasado y empieza una nueva, con los mismos "
                      + "personajes (que lo recuerdan todo). Con «Terminar aquí», Fábula narra el final de tu historia."),
    actions(actionButton("Terminar aquí", finishHere, true), actionButton("Otra aventura", nextAdventure)));
}

async function finishHere() {
  trialBox.querySelectorAll("button").forEach((b) => { b.disabled = true; });
  try { await api("POST", "/conversations/" + currentId + "/ending"); }
  catch (err) { bubble("note", "No se pudo terminar la historia (" + err.message + ")."); hideTrial(); return; }
  hideTrial();
  playTurn("Termina la historia.", { final: true });
}

async function nextAdventure() {
  trialBox.querySelectorAll("button").forEach((b) => { b.disabled = true; });
  const wait = bubble("note", "Preparando la siguiente aventura… (lleva un rato, según tu ordenador)");
  const started = Date.now();
  const timer = setInterval(() => {
    wait.textContent = "Preparando la siguiente aventura… (" + Math.floor((Date.now() - started) / 1000) + " s)";
  }, 1000);
  let r;
  try {
    r = await (await api("POST", "/conversations/" + currentId + "/next")).json();
  } catch (err) {
    r = { error: "No se pudo preparar la siguiente aventura (" + err.message + ")." };
  } finally {
    clearInterval(timer);
    wait.remove();
  }
  if (r.error) {
    bubble("note", r.error);
    showAdventureEnd();  // se puede volver a intentar
    return;
  }
  r.mensajes.forEach((m) => bubble("tarot", m));
  goal = r.objetivo || "";
  goalPending = !!r.objetivo_pendiente && !goal;
  hurts = (r.consecuencias || []);
  clock = null;
  progress = r.progreso || null;
  hideTrial();
  renderSheets();
  paintPortraits();
  playTurn("Empieza la nueva aventura.");
}

// Retratos: se pintan en una tanda los que falten. No bloquea la página: si se manda un turno mientras tanto,
// el servidor espera a que acaben (la tarjeta gráfica no da para las dos cosas a la vez)
let portraitsOn = false, painting = false;
// Durante la partida, los personajes nuevos no se pintan en cuanto salen (auditoría, 9 dic): cada tanda saca a Gemma de
// la tarjeta y alarga la jugada siguiente. Se apuntan y se pintan juntos en una pausa: al cerrar escena, al acabar una
// parte o una aventura, o cuando ya esperan PAINT_BATCH. Tu retrato y los rostros, antes de empezar, como siempre.
const PAINT_BATCH = 2;
let newFaces = 0;
async function paintPortraits() {
  if (!portraitsOn || painting || currentId === null) return;
  painting = true;
  $("paintNotice").hidden = false;
  const busy = "Pintando retratos… Aparecerán en «En escena» y en las fichas cuando estén listos; mientras, puedes seguir.";
  const note = bubble("note", busy);
  const started = Date.now();
  const timer = setInterval(() => {
    note.textContent = busy + " (" + Math.floor((Date.now() - started) / 1000) + " s)";
  }, 1000);
  try {
    const r = await (await api("POST", "/conversations/" + currentId + "/retratos")).json();
    if (r.protagonista) showPcPortrait(r.protagonista);
    newFaces = r.faltan || 0;  // el narrador cortó la tanda: el resto, en la próxima pausa
    if (r.error) note.textContent = r.error;
    else if (r.pintados.length) note.textContent = "Retratos nuevos: " + r.pintados.join(", ") + " (míralos en Fichas).";
    else note.remove();
    renderSheets();
  } catch (err) {
    note.textContent = "No se pudieron pintar los retratos (" + err.message + ").";
  } finally {
    clearInterval(timer);
    painting = false;
    $("paintNotice").hidden = true;
  }
}

// la partida ha terminado (final dramático o epílogo): ya no se escribe
function endStory() {
  form.hidden = true;
  ended = true;
  $("influence").hidden = true;
  trialBox.hidden = true;
  bubble("note", "La historia ha terminado. Puedes releerla, consultar las fichas o empezar una nueva partida.");
  // la valoración de la partida ya no se ofrece en la vista (Miguel, 7 dic: solo la usan las pruebas, por la API)
}

// --- valoraciones (models/feedback.py): 👍/👎 con nota en cada turno y estrellas al final de la partida ---
let ratings = { id: null, turnos: {}, final: null };
// las de la partida abierta (una partida nueva aún no tiene ninguna)
const ratingsOf = (id) => (ratings.id === id ? ratings : (ratings = { id, turnos: {}, final: null }));

function rateBar(div) {
  if (currentId === null || div.querySelector(".rate")) return;
  const turn = [...log.querySelectorAll(".msg.assistant")].indexOf(div) + 1, id = currentId;
  const saved = ratingsOf(id).turnos[turn] || { voto: "", nota: "" };
  let vote = saved.voto;
  const bar = el("div", "rate");
  const up = el("button", null, "👍"), down = el("button", null, "👎");
  up.type = down.type = "button";
  up.title = "Este turno me gusta";
  down.title = "Este turno no me gusta";
  up.setAttribute("aria-label", up.title);
  down.setAttribute("aria-label", down.title);
  const note = el("input");
  note.maxLength = 500;
  note.placeholder = "¿Por qué? (opcional; Intro para guardar)";
  note.setAttribute("aria-label", "Nota sobre este turno");
  note.value = saved.nota || "";
  note.hidden = !vote && !note.value;
  const paint = () => { up.classList.toggle("on", vote === "+"); down.classList.toggle("on", vote === "-"); };
  const save = async () => {
    const nota = note.value.trim();
    try {
      await api("POST", "/conversations/" + id + "/valoracion", { turno: turn, voto: vote, nota });
      ratingsOf(id).turnos[turn] = { voto: vote, nota };
      note.title = "";
      bar.classList.remove("failed");
    } catch (err) {
      note.title = "No se pudo guardar (" + err.message + ")";
      bar.classList.add("failed");
    }
  };
  const pick = (v) => {
    vote = vote === v ? "" : v;
    paint();
    note.hidden = !vote && !note.value;
    if (vote) note.focus();
    save();
  };
  up.onclick = () => pick("+");
  down.onclick = () => pick("-");
  note.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); note.blur(); } });
  note.addEventListener("change", save);
  paint();
  bar.append(up, down, note);
  div.append(bar);
}

const calm = matchMedia("(prefers-reduced-motion: reduce)");
async function playCard(question, name, chosen) {
  trialBox.querySelectorAll("button").forEach((b) => { b.disabled = true; });
  // tu carta sale al encuentro de la del mundo; las demás se apagan (mientras, se resuelve la prueba)
  const world = trialBox.querySelector(".playing-card.world");
  if (chosen && world) {
    const from = chosen.getBoundingClientRect(), to = world.getBoundingClientRect();
    chosen.style.setProperty("--dx", (to.right + 10 - from.left) + "px");
    chosen.style.setProperty("--dy", (to.top - from.top) + "px");
    trialBox.classList.add("resolving");
    chosen.classList.add("chosen");
  }
  const pause = new Promise((ok) => setTimeout(ok, chosen && !calm.matches ? 900 : 0));
  let r;
  try {
    [r] = await Promise.all([(await api("POST", "/conversations/" + currentId + "/trial/play", { carta: name })).json(), pause]);
  } catch (err) {
    trialBox.classList.remove("resolving");
    bubble("note", "No se pudo jugar la carta (" + err.message + ").");
    hideTrial();
    text.value = question;
    return;
  }
  r.mensajes.forEach((m) => bubble("tarot", m));
  influence = r.influencia;
  hurts = (r.consecuencias || []);
  if (r.percepcion) {  // cuánto descubres lo cuenta el narrador: sin elegir precio ni contarlo tú
    hideTrial();
    playTurn(question);
  } else if (r.resultado === "complicacion") {
    showTrial(el("p", null, "Lo consigues, pero tiene un precio. ¿Qué haces?"),
      actions(actionButton("Retirarme sin daño", () => chooseAndPlay(question, "retirarse"), true),
              actionButton("Conseguirlo a un precio", () => chooseAndPlay(question, "precio"))));
  } else if (r.resultado === "total") {
    // sin caja de «Cuéntalo tú» (Miguel, 7 dic: confundía): Fábula lo narra; un botón claro para seguir
    const go = actionButton("Seguir la historia ›", () => { hideTrial(); playTurn(question); });
    go.classList.add("go");
    showTrial(el("p", "win", "¡Éxito total!"), el("small", null, "Lo consigues. Fábula cuenta cómo."), actions(go));
    go.focus();
  } else {
    hideTrial();
    playTurn(question, { final: r.final });
  }
}

// Un turno completo: el narrador cuenta (paso 1) y después se actualizan los personajes (paso 2)
// Al acabar una escena (Miguel, 8 dic): un aviso de lo cumplido y «Continuar la historia ›»; al pulsarlo, el narrador
// abre la siguiente con un «Hasta ahora…», sin que tengas que escribir. Tras la mejora de aptitud, si la hay
let openNext = false, closedScene = null;  // closedScene: {texto, logrado} de la escena que acaba de cerrarse
function showContinue() {
  const c = closedScene || {};
  const go = actionButton("Continuar la historia ›", () => { hideTrial(); openScene(); });
  go.classList.add("go");
  const what = (c.texto || "").replace(/^(Conseguido|Se queda sin hacer):\s*/, "").replace(/\.$/, "");
  showTrial(el("p", c.logrado ? "win" : null, c.logrado ? "¡Misión cumplida!" : "Termina esta parte de la historia"),
    what ? el("small", null, (c.logrado ? "Has conseguido " : "Se queda sin hacer: ") + what.charAt(0).toLowerCase() + what.slice(1) + ".") : null,
    c.carta ? el("small", "closed-card", "Tu carta, " + c.carta + (c.logrado ? ", se ha cumplido." : ", queda atrás.")) : null,
    el("small", null, "Al continuar, Fábula recuerda lo que ha pasado y te presenta la escena siguiente."),
    actions(go));
  go.focus();
}
function openScene() {
  openNext = false;
  if (currentId !== null && !ended) playTurn(OPENING_SHOWN, { apertura: true });
}
// Mientras llega la primera palabra, en vez de «…», qué pasa (Miguel, 9 dic): si se está pintando un retrato, se
// dice que se espera a que acabe (la tarjeta no da para las dos cosas: es lo que más alarga un turno); si no, lo que
// hace el narrador, que va cambiando. Con los segundos, para que se vea que no se ha parado.
const WAIT_LINES = ["El narrador lee lo que has hecho…", "El narrador piensa qué pasa ahora…",
                    "El narrador mira las cartas sobre la mesa…", "El narrador busca las palabras…"];
const OPEN_LINES = ["El narrador repasa lo que ha pasado…", "El narrador prepara la escena siguiente…",
                    "El narrador busca las palabras…"];
function waitLines(node, lines) {  // devuelve con qué pararlo
  const started = Date.now();
  node.classList.add("waiting");
  const show = () => {
    const secs = Math.floor((Date.now() - started) / 1000);
    node.textContent = (painting ? "Esperando a que acabe el retrato que se está pintando; después, el narrador escribe…"
      : lines[Math.min(Math.floor(secs / 5), lines.length - 1)]) + (secs >= 3 ? " (" + secs + " s)" : "");
  };
  show();
  const timer = setInterval(show, 1000);
  return () => { clearInterval(timer); node.classList.remove("waiting"); };
}
async function playTurn(question, extra = {}) {  // extra: lo elegido tras una prueba (eleccion, relato), apertura
  send.disabled = true;
  if (extra.apertura) bubble("note", "La historia sigue…");
  else bubble("user", question);
  const out = bubble("assistant", "");
  const stopWait = waitLines(out, extra.apertura ? OPEN_LINES : WAIT_LINES);
  let done = () => {};
  try {
    if (currentId === null) {  // la partida se crea al enviar el primer mensaje: así no quedan partidas vacías
      currentId = (await (await api("POST", "/conversations")).json()).id;
    }
    const id = currentId;
    pending[id] = { kind: "turno", promise: new Promise((ok) => { done = () => { delete pending[id]; ok(); }; }) };
    const resp = await api("POST", "/conversations/" + id + "/chat", { text: question, eleccion: extra.eleccion || "", relato: extra.relato || "",
                                                                    apertura: !!extra.apertura });
    const reader = resp.body.getReader(), decoder = new TextDecoder();
    let md = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      md += decoder.decode(value, { stream: true });
      if (!md.trim()) continue;
      stopWait();
      // solo se sigue el texto si estabas abajo del todo: si subes a leer, no te vuelve a bajar en cada trozo
      const following = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
      out.innerHTML = render(md);  // se vuelve a convertir entero en cada trozo: simple y suficiente para un chat
      markNames(out);  // los nombres ya conocidos, según se escribe (no al final)
      if (following) log.scrollTop = log.scrollHeight;
    }
    stopWait();
    markNames(out);
    if (currentId === id) rateBar(out);
    refreshList();  // el título sale del primer mensaje y la partida sube arriba
    if (currentId !== id) {  // te has ido a otra partida: el análisis se hace igual, sin tocar la que tienes abierta
      await api("POST", "/conversations/" + id + "/analyze").catch(() => {});
      return;
    }
    if (extra.final) endStory();
    analysing = true;
    send.disabled = false;  // ya se puede escribir y dejar en cola la jugada siguiente
    await updateCharacters(out);
  } catch (err) {
    stopWait();
    out.textContent = "No se pudo contactar con el servidor (" + err.message + ").";
  } finally {
    done();
    analysing = false;
    send.disabled = false;
    text.focus();
  }
  if (openNext && trialBox.hidden) showContinue();  // fin de escena: aviso y «Continuar» (si hay mejora, tras ella)
  if (queued) {  // la jugada que se escribió mientras tanto; si ahora toca una prueba o «Continuar», se queda en la caja
    queueSend(false);
    if (trialBox.hidden && !ended && text.value.trim()) form.requestSubmit();
  }
}

// Paso 2 del turno: el analista lee lo narrado y se actualizan las fichas (personajes nuevos, pensamientos, recuerdos).
// No se puede escribir hasta que termina: así el siguiente turno ya cuenta con las fichas al día.
async function updateCharacters(turn) {  // turn: la burbuja del turno, por si la revisión lo corrige
  const wait = bubble("note", "El analista repasa la escena: quién está, qué siente cada uno y qué ha cambiado…"), id = currentId;
  try {
    const result = await (await api("POST", "/conversations/" + id + "/analyze")).json();
    wait.remove();
    if (currentId !== id) return;  // te has ido a otra partida: lo de esta ya está guardado
    if (result.corregido && turn) {  // la revisión rápida arregló alguna frase (revise.py)
      turn.innerHTML = render(result.corregido);
      markNames(turn);
    }
    result.messages.forEach((m) => bubble(m.role, m.content));
    newFaces += result.messages.filter((m) => m.role === "note" && m.content.startsWith("Nueva ficha")).length;
    if (result.error) bubble("note", result.error);
    if (result.consecuencias) hurts = result.consecuencias;  // ya con su nombre, o curadas
    clock = result.reloj || null;
    progress = result.progreso || null;
    if (result.mejora) showImprovement(result.mejora, result.fin_aventura);
    else if (result.fin_aventura) showAdventureEnd();
    hintReady = !!result.pista;
    if (result.mision !== undefined) mission = result.mision;  // lleva rato sin avanzar: «Pedir pista» junto al objetivo
    if (result.influencia) influence = result.influencia;  // una misión cumplida da Influencia
    if (result.objetivo !== undefined) showGoal(result.objetivo, result.objetivo_pendiente);
    if (result.tejer) await weaveStory(id);  // fin de una parte: la IA repasa todo antes de seguir
    const pause = result.abrir || result.tejer || result.fin_aventura;  // la escena se cierra: buen momento para pintar
    // si no falta ninguno, el servidor no hace nada; con una jugada en cola, se espera a la próxima pausa (la cortaría)
    if (pause || (newFaces >= PAINT_BATCH && !queued)) paintPortraits();
    openNext = !!result.abrir;
    closedScene = result.abrir ? { texto: result.cerrado || "", logrado: !!result.logrado, carta: result.carta_cerrada || "" } : null;
    await renderSheets();  // quién está en escena (izquierda) y, si el panel está abierto, sus fichas al día
    showEmotions(result.emociones);
  } catch (err) {
    wait.textContent = "No se pudieron actualizar los personajes (" + err.message + ").";
  }
}

// La pausa entre partes: la IA lee toda la memoria (Diario, crónica, hilos, decisiones, fichas) y planea lo que viene.
// Si falla o te vas a otra partida, no pasa nada: se hace sola antes del siguiente turno.
async function weaveStory(id) {
  const wait = bubble("note", "La historia se está tejiendo… (la IA repasa todo lo que ha pasado para preparar lo que viene)");
  wait.classList.add("weaving");
  try {
    const result = await (await api("POST", "/conversations/" + id + "/tejer")).json();
    wait.remove();
    if (currentId !== id) return;
    (result.mensajes || []).forEach((m) => bubble(m.role, m.content));
    if (result.objetivo !== undefined) showGoal(result.objetivo, result.objetivo_pendiente);
  } catch (err) {
    wait.remove();
    console.warn("La pausa entre partes falló; se hará antes del siguiente turno.", err);
  }
}


// --- panel de fichas: lo mismo que hay en la carpeta, pero bonito y sin salir de Fábula ---
let sheetsTab = "personajes";
const TONES = { "+": "le agradas", "-": "le desagradas", "=": "neutral" };

// crea un elemento con texto (textContent: nunca HTML, así nada de lo que escriba el modelo se ejecuta)
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}
function field(label, value, extraClass) {  // «ETIQUETA» + texto, si hay texto
  if (!value) return null;
  const p = el("p", extraClass);
  p.append(el("span", "label", label), value);
  return p;
}
// un texto largo de la ficha (el aspecto, Miguel 8 dic: «una versión reducida, o hacerla plegable»): su primera frase
// y «más» para ver el resto
function shortField(label, value, max = 90) {
  if (!value) return null;
  const cut = /^(.+?[.;!?])\s+(.+)$/s.exec(value);
  if (!cut || value.length <= max) return field(label, value);
  const p = el("p", "short-field");
  const rest = el("span", "rest", " " + cut[2]);
  rest.hidden = true;
  const more = el("button", "link more", "más");
  more.type = "button";
  more.onclick = () => { rest.hidden = !rest.hidden; more.textContent = rest.hidden ? "más" : "menos"; };
  p.append(el("span", "label", label), cut[1], rest, " ", more);
  return p;
}
function bulletList(items) {
  const ul = el("ul");
  items.forEach((item) => ul.append(el("li", null, item)));
  return ul;
}
function fold(title, items) {  // lista plegable
  if (!items.length) return null;
  const d = el("details");
  d.append(el("summary", null, title + " (" + items.length + ")"), bulletList(items));
  return d;
}
function card(...children) {
  const c = el("div", "card");
  c.append(...children.filter(Boolean));
  return c;
}
// «**Nombre** (+) «texto»»: el tono no se escribe, se ve en el borde (rosa le agradas, morado le desagradas)
function thoughtBubble(div, content) {
  const m = /^(\*\*.+?\*\*)\s*\((.)\)\s*(.*)$/s.exec(content);
  div.innerHTML = render(m ? m[1] + " " + m[3] : content);
  if (!m) return;
  if (m[2] === "+") div.classList.add("tone-up");
  if (m[2] === "-") div.classList.add("tone-down");
  if (TONES[m[2]]) div.title = TONES[m[2]][0].toUpperCase() + TONES[m[2]].slice(1);
}
function thoughtText(raw) {  // «(+) «texto»» → «texto» · le agradas
  const m = /^\((.)\)\s*(.*)$/.exec(raw);
  return m ? m[2] + (TONES[m[1]] ? " · " + TONES[m[1]] : "") : raw;
}

// una fila por sentimiento: nombre · barra (0-10) · palabra («recela de ti»). Los secretos, rayados
function feelingBars(list) {
  if (!list.length) return null;
  const box = el("div", "feelings");
  box.setAttribute("aria-label", "Lo que siente por ti");
  for (const f of list) {
    const bar = el("div", "bar" + (f.oculto ? " secret-bar" : "")), fill = el("span");
    fill.style.width = Math.max(0, Math.min(100, f.valor * 10)) + "%";
    bar.append(fill);
    bar.title = f.nombre + ": " + f.valor + " de 10" + (f.oculto ? " (secreto)" : "");
    box.append(el("span", "name", f.nombre), bar, el("span", "word", f.palabra));
  }
  return box;
}

function characterCard(c) {
  const h = el("h3", null, c.nombre);
  if (c.papel) h.append(el("span", "badge", c.papel));
  if (c.pronombres) h.append(el("span", "badge", c.pronombres));
  if (c.en_escena) h.append(el("span", "badge scene", "En escena"));
  const [last, ...older] = c.pensamientos;
  const own = el("button", "ghost repaint", c.retrato ? "Cambiar imagen" : "Poner imagen");
  own.type = "button";
  own.title = "Usar una imagen tuya como retrato: dibujada por ti o de internet (se queda solo en tu partida)";
  own.onclick = () => pickPortrait(c.nombre, own);
  let portrait = el("div", "portrait");
  if (!sheetImages) {  // ninguna imagen en la partida: sin hueco de retrato, solo el botón, abajo
    portrait = null;
    own.className = "link";
  } else if (c.retrato) {
    const img = el("img");
    img.src = c.retrato;
    img.alt = "Retrato de " + c.nombre;
    img.loading = "lazy";
    portrait.append(img, el("div", "card-name", c.nombre));
    if (portraitsOn) {
      const again = el("button", "ghost repaint", "Repintar");
      again.type = "button";
      again.title = "Pintar otro retrato (otra cara y otra composición) con lo que diga ahora su ficha";
      again.onclick = () => repaint(c.nombre, again);
      portrait.append(again);
    }
    portrait.append(own);
  } else {
    portrait = el("div", "own-portrait");
    if (portraitsOn) {  // sin retrato (la tanda falló, o es nuevo): que se pueda pintar con la IA
      const paint = el("button", "ghost repaint", "Pintar con IA");
      paint.type = "button";
      paint.title = "Pintar su retrato con la IA, con lo que diga su ficha";
      paint.onclick = () => repaint(c.nombre, paint);
      portrait.append(paint);
    }
    portrait.append(own);
  }
  // el orden de la ficha (Miguel): quién es, qué tiene que ver contigo, cómo es, y luego lo de dentro
  return card(portrait, h,
    ...section("Quién es", field("Oficio", c.oficio), c.descripcion && el("p", null, c.descripcion)),
    ...section("Contigo", field("Para ti", c.para_ti), field("Vuestro vínculo", c.vinculo && c.vinculo[0].toUpperCase() + c.vinculo.slice(1)), feelingBars(c.sentimientos || []), field("Choca contigo", c.choque),
      last && field("Piensa", thoughtText(last), "quote")),
    ...section("Cómo es", shortField("Aspecto", c.aspecto), field("Aparenta", c.aparenta)),
    // lo de dentro (lo que quiere, su brújula, sus lazos, lo que oculta y su carta), solo con «Ver secretos» (Miguel)
    ...(!$("spoilers").checked ? [] : section("Por dentro", field("Quiere", c.quiere), field("Brújula", c.brujula), field("Lazos", (c.lazos || []).join(" · ")),
      field("Oculta", c.oculta, "secret"), profileFlip(c))),
    fold("Recuerdos", c.recuerdos), fold("Pensamientos anteriores", older.map(thoughtText)),
    !portrait && (() => { const row = el("div", "no-portrait"); row.append(own); return row; })());
}
function section(title, ...parts) {  // un apartado de la ficha con su titulillo, solo si tiene algo
  parts = parts.filter(Boolean);
  return parts.length ? [el("h4", "sheet-sec", title), ...parts] : [];
}

// La figura del tarot de un secundario (cast.py): boca abajo hasta que la gires; se recuerda cuáles has girado
const PROFILES_SEEN = "fabula-perfiles-vistos";
function profileFlip(c) {
  if (!c.perfil) return null;
  const key = currentId + ":" + c.nombre;
  const seen = () => JSON.parse(localStorage.getItem(PROFILES_SEEN) || "[]");
  const box = el("div", "profile-flip");
  const show = () => {
    const text = el("div");
    text.append(el("b", null, "Su carta: " + c.perfil.carta), el("p", null, c.perfil.lectura));
    box.replaceChildren(tarotImg(...cardOf(c.perfil.carta)), text);
  };
  if (seen().includes(key)) { show(); return box; }
  const turn = el("button", "ghost", "Ver su carta");
  turn.type = "button";
  turn.title = "Su perfil oculto: cómo es por dentro";
  turn.onclick = () => { localStorage.setItem(PROFILES_SEEN, JSON.stringify([...seen(), key])); show(); };
  const text = el("div");
  text.append(el("b", null, "Su carta"), el("p", null, "Boca abajo: descubre cómo es por dentro."), turn);
  box.replaceChildren(el("div", "card-back"), text);
  return box;
}

// «Poner imagen»: se recorta a carta (2:3, desde arriba, donde suele estar la cara) y se reduce antes de enviarla
function pickPortrait(name, button, after = null) {
  const input = el("input");
  input.type = "file";
  input.accept = "image/png,image/jpeg,image/webp,image/gif";
  input.onchange = () => {
    const file = input.files[0];
    if (!file) return;
    const img = new Image(), url = URL.createObjectURL(file);
    img.onload = async () => {
      URL.revokeObjectURL(url);
      const w = Math.min(img.naturalWidth, img.naturalHeight * 2 / 3), h = w * 3 / 2;
      const canvas = el("canvas");
      canvas.width = Math.min(640, Math.round(w));
      canvas.height = Math.round(canvas.width * 3 / 2);
      canvas.getContext("2d").drawImage(img, (img.naturalWidth - w) / 2, 0, w, h, 0, 0, canvas.width, canvas.height);
      button.disabled = true;
      button.textContent = "Poniendo…";
      try {
        const r = await (await api("POST", "/conversations/" + currentId + "/retratos/propio",
          { nombre: name, imagen: canvas.toDataURL("image/jpeg", 0.88) })).json();
        if (r.error || r.detail) bubble("note", r.error || "No se pudo poner la imagen.");
      } catch (err) {
        bubble("note", "No se pudo poner la imagen (" + err.message + ").");
      }
      renderSheets();
      if (after) after();
    };
    img.onerror = () => { URL.revokeObjectURL(url); bubble("note", "Esa imagen no se puede abrir."); };
    img.src = url;
  };
  input.click();
}

async function repaint(name, button) {  // otro retrato para ese personaje (tarda unos segundos)
  button.disabled = true;
  button.textContent = "Repintando…";
  try {
    const r = await (await api("POST", "/conversations/" + currentId + "/retratos/repintar", { nombre: name })).json();
    if (r.error) bubble("note", r.error);
  } catch (err) {
    bubble("note", "No se pudo repintar el retrato (" + err.message + ").");
  }
  renderSheets();
}

function consequenceSlots(slots) {  // las seis casillas: 1-2 leves, 3-4 moderadas, 5-6 graves
  if (!slots || !slots.length) return null;
  const names = ["leve", "leve", "moderada", "moderada", "grave", "grave"];
  const box = el("div", "slots");
  slots.forEach((c, i) => {
    const cell = el("span", c ? "on" : null, c ? c.etiqueta : names[i]);
    box.append(cell);
  });
  const wrap = el("div");
  wrap.append(el("span", "label", "Consecuencias"), box);
  return wrap;
}

function worldCards(data) {
  const p = data.protagonista, w = data.mundo, cards = [];
  if (p) {
    const h = el("h3", null, p.nombre);
    if (p.pronombres) h.append(el("span", "badge", p.pronombres));
    if (p.edad) h.append(el("span", "badge", p.edad));  // la edad junto al pronombre, como en las fichas (Miguel, 9 dic)
    const apt = (p.aptitudes || []).length ? el("div", "feelings") : null;
    for (const a of p.aptitudes || []) {
      const bar = el("div", "bar"), fill = el("span");
      fill.style.width = (a.puntos / 5 * 100) + "%";  // world.APTITUDE_TOP: jugando se sube hasta 5
      bar.append(fill);
      bar.title = a.puntos + " de 5";
      apt.append(withSuit("name", a.palo, a.nombre), bar,
        el("span", "word", a.puntos + (a.descripcion ? " · " + a.descripcion : "")));
    }
    const defs = p.definidores || {};
    const mine = p.personalidad ? el("div", "profile-flip") : null;  // tu carta de personalidad y cómo has cambiado
    if (mine) {
      const text = el("div");
      text.append(el("b", null, "Tu carta: " + p.personalidad.carta), el("p", null, p.personalidad.lectura));
      if ((p.personalidad.cambios || []).length) text.append(el("p", null, "Has cambiado: " + p.personalidad.cambios.join("; ") + "."));
      mine.append(tarotImg(...cardOf(p.personalidad.carta)), text);
    }
    // quién eres arriba del todo (Miguel: la ficha tiene que decir quién es, no solo su aspecto): tus tres frases,
    // por qué estás en esta historia y lo que llevas; luego tus datos de juego. La carta de personalidad, aparte
    // lo que llevas: los objetos clave, con su carta de más (Miguel, 9 dic); lo demás, en el Diario
    const carried = (p.especiales || []).map((o) => o.objeto + (o.aptitud ? " (+1 carta en " + o.aptitud + ")" : "")).join("; ");
    cards.push(card(playerPortrait(p), el("span", "label", "Tu personaje"), h,
      p.quien && el("p", null, p.quien),
      ...Object.entries(DEFINERS).map(([key, title]) => field(title, defs[key])),
      field("De dónde partes", up1(w?.partida || "")), field("Por qué estás aquí", w?.motivo), field("Objetos clave", carried),
      shortField("Aspecto", p.aspecto), apt,
      field("Tu Influencia", (p.influencia || []).join(" · ")), consequenceSlots(p.consecuencias),
      field("Historia", [[...(p.generos || []), ...(p.ambientacion || [])].join(", "),
        p.registro && "tono " + p.registro.replace("melancolico", "melancólico"), p.tono, p.intensidad && "intensidad " + p.intensidad].filter(Boolean).join(" · "))));
    if (mine) cards.push(card(el("h3", null, "Tu forma de ser"), mine));
    // en un misterio, las pistas que has encontrado (Miguel, 7 dic: «cada trama con su peso»)
    if ((p.pistas || []).length) {
      const clues = el("ul");
      clues.append(...p.pistas.map((t) => el("li", null, t)));
      cards.push(card(el("h3", null, "Lo que sabes"), clues));
    }
  }
  if (data.tu_tirada) cards.push(card(el("h3", null, "Tu tirada"),
    el("p", "empty-sheet", "Boca arriba, las cartas ya jugadas; destacada, la de ahora; boca abajo, las que faltan."),
    ...playedSpread(data.tu_tirada)));
  if (!w) {
    cards.push(el("p", "empty-sheet", "Esta partida no tiene mundo creado."));
    return cards;
  }
  cards.push(card(el("h3", null, w.nombre), w.situacion && el("p", null, w.situacion), field("Qué pasó", w.causa),
    field((data.etiquetas || {}).amenaza_vigente || "Amenaza vigente", w.amenaza_vigente),
    field((data.etiquetas || {}).amenaza_acecho || "Amenaza al acecho", w.amenaza_acecho, "secret"),
    field("Lo que acecha", data.amenaza, "secret"),
    field("Empezaste en", [(w.ubicacion || "").replace(/[.\s]+$/, ""), w.objetivo].filter(Boolean).join(": ")), field("Misión", w.mision), field("Objetivo final", w.objetivo_final, "secret"),
    field("Objetivo de esta parte", data.objetivo_parte, "secret"), field(data.libre ? "Lo que persigues" : "Tu objetivo ahora", data.objetivo), field("Ahora estás en", data.lugar), field("Secreto", w.secreto, "secret"),
    field("Paso de la aventura", data.paso, "secret")));
  return cards;
}

// «Poner yo las imágenes»: al crear el mundo, los personajes con su botón para poner una imagen propia
async function showWorldFaces() {
  const box = inWorld("worldFaces");
  let data;
  try {
    // al crear la partida se ven todos los rostros (aún no hay nada que descubrir jugando)
    data = await (await api("GET", "/conversations/" + currentId + "/sheets?spoilers=true")).json();
  } catch {
    return;
  }
  box.hidden = !data.personajes.length;
  const grid = el("div", "world-faces");
  grid.append(...data.personajes.map((c) => {
    const face = el("div", "face"), cardBox = el("div", "stage-card");
    if (c.retrato) {
      box.onclick = () => openNameSheet(box.dataset.kw);  // con retrato, pulsar abre su ficha
      const img = el("img");
      img.src = c.retrato;
      img.alt = "Retrato de " + c.nombre;
      cardBox.append(img);
    } else {
      cardBox.append(el("div", "initial", (c.nombre || "?")[0]));
    }
    cardBox.append(el("div", "card-name", c.nombre));
    const button = el("button", "ghost repaint", c.retrato ? "Cambiar imagen" : "Poner imagen");
    button.type = "button";
    button.onclick = () => pickPortrait(c.nombre, button, showWorldFaces);
    face.append(cardBox, button);
    return face;
  }));
  box.replaceChildren(el("h4", null, "Imágenes de los personajes"), grid);
}

// El retrato de la protagonista: una imagen tuya o, si hay con qué pintar, uno de la IA con su aspecto
function playerPortrait(p) {
  const box = el("div", p.retrato ? "portrait" : sheetImages ? "own-portrait" : "no-portrait");
  if (p.retrato) {
    const img = el("img");
    img.src = p.retrato;
    img.alt = "Retrato de " + p.nombre;
    box.append(img, el("div", "card-name", p.nombre));
  }
  const plain = !sheetImages ? "link" : "ghost repaint";  // sin imágenes en la partida: botones discretos, sin hueco
  const own = el("button", plain, p.retrato ? "Cambiar imagen" : "Poner imagen");
  own.type = "button";
  own.title = "Usar una imagen tuya como retrato: dibujada por ti o de internet (se queda solo en tu partida)";
  own.onclick = () => pickPortrait(p.nombre, own);
  box.append(own);
  if (p.pintor) {
    const paint = el("button", plain, p.retrato ? "Repintar con IA" : "Pintar con IA");
    paint.type = "button";
    paint.title = "La IA te pinta con el aspecto de tu ficha (tarda unos segundos)";
    paint.onclick = () => repaint(p.nombre, paint);
    box.append(paint);
  }
  return box;
}

function placeCard(p) {
  const h = el("h3", null, p.nombre);
  if (p.aqui) h.append(el("span", "badge scene", "Estás aquí"));
  else if (p.visitado) h.append(el("span", "badge", "Visitado"));
  if (!p.mision) h.append(el("span", "badge", "Descubierto"));
  return card(h, p.descripcion && el("p", null, p.descripcion), field("Objetivo de la misión", p.objetivo),
              p.por_descubrir && el("p", "hint", "Aquí hay una misión por descubrir."));
}

// El Diario: lo que la partida recuerda, por prioridades (siempre presente / cuando venga al caso / archivo).
// Cada entrada tiene sus botones: fijar, corregir, archivar o recuperar (POST /diario).
const DIARY_LABELS = { "fijar": "Fijar", "corregir": "Corregir", "archivar": "Archivar", "quitar": "Quitar", "recuperar": "Recuperar" };
async function diaryDo(section, index, action, text) {
  try {
    await api("POST", "/conversations/" + currentId + "/diario", { seccion: section, indice: index, accion: action, texto: text || "" });
  } catch (err) {
    console.warn("No se pudo cambiar el Diario", err);
  }
  renderSheets();
}
function diaryEditor(li, section, entry) {  // «Corregir»: el texto pasa a una caja editable
  const input = el("input");
  input.value = entry.texto;
  const save = el("button", "link", "Guardar"), cancel = el("button", "link", "Cancelar");
  save.onclick = () => diaryDo(section, entry.i, "corregir", input.value);
  cancel.onclick = () => renderSheets();
  input.onkeydown = (e) => { if (e.key === "Enter") save.onclick(); if (e.key === "Escape") cancel.onclick(); };
  const acts = el("div", "acts");
  acts.append(save, cancel);
  li.replaceChildren(input, acts);
  input.focus();
}
function diaryList(section, entries, actions) {
  const ul = el("ul");
  entries.forEach((entry) => {
    const li = el("li"), acts = el("div", "acts");
    actions.forEach((action) => {
      const b = el("button", "link", DIARY_LABELS[action]);
      b.onclick = () => action === "corregir" ? diaryEditor(li, section, entry) : diaryDo(section, entry.i, action);
      acts.append(b);
    });
    li.append(el("span", null, entry.texto), acts);
    ul.append(li);
  });
  return ul;
}
function diaryCard(title, hint, section, entries, actions, folded) {
  if (!entries.length) return null;
  const box = card(el("h3", null, title), hint && el("p", "hint", hint));
  if (folded) {
    const d = el("details");
    d.append(el("summary", null, "Ver (" + entries.length + ")"), diaryList(section, entries, actions));
    box.append(d);
  } else box.append(diaryList(section, entries, actions));
  return box;
}
function carriedCard(entries) {  // lo que llevas (los hechos): el narrador lo tiene en cuenta y el juez lo comprueba
  const box = card(el("h3", null, "Lo que llevas"),
    el("p", "hint", "Lo que has conseguido y conservas. El narrador lo tiene en cuenta en cada turno."));
  if (entries.length) box.append(diaryList("llevas", entries, ["corregir", "quitar"]));
  const add = el("input");
  add.placeholder = "Añadir algo que llevas…";
  add.onkeydown = (e) => { if (e.key === "Enter" && add.value.trim()) diaryDo("llevas", -1, "añadir", add.value); };
  box.append(add);
  return box;
}
// modo libre: los rumores que te han llegado (rumor → encargo → resuelto); los que aún no has oído, solo con «Ver secretos»
function rumorsCard(rumores) {
  if (!rumores.length) return null;
  const STATES = { rumor: "Rumor", encargo: "Encargo", cerrado: "Resuelto" };
  const list = el("ul", "rumors");
  for (const r of rumores) {
    const li = el("li", "rumor-" + r.estado + (r.oido === false ? " secret" : ""));
    li.append(el("span", "label", r.oido === false ? "Aún no lo has oído" : STATES[r.estado] || r.estado),
              r.texto + (r.quien ? " (sabe más: " + r.quien + ")" : ""));
    list.append(li);
  }
  return card(el("h3", null, "Rumores"), el("p", "hint", "Lo que se oye por ahí. Síguelos si quieres: nada te obliga."), list);
}
function historyCards(data) {
  const d = data.diario || {};
  const pinned = card(el("h3", null, "Siempre presente"),
    el("p", "hint", "El narrador lo tiene en cuenta en cada turno. Fija aquí lo que no debe olvidar nunca."));
  if ((d.siempre || []).length) pinned.append(diaryList("siempre", d.siempre, ["corregir", "quitar"]));
  const add = el("input");
  add.placeholder = "Añadir algo que no debe olvidar…";
  add.onkeydown = (e) => { if (e.key === "Enter" && add.value.trim()) diaryDo("siempre", -1, "añadir", add.value); };
  pinned.append(add);
  pinned.classList.add("diary");
  let canon = null;  // modo libre: lo que ya no puede contradecirse (se escribe al cerrar cada capítulo)
  if (data.libre) {
    canon = card(el("h3", null, "Lo que es cierto"),
      el("p", "hint", "Lo que ya ha quedado fijado en tu historia: el narrador no puede contradecirlo. Se completa al cerrar cada capítulo; corrige o quita lo que no sea así."));
    if ((d.cierto || []).length) canon.append(diaryList("cierto", d.cierto, ["corregir", "quitar"]));
    const addCanon = el("input");
    addCanon.placeholder = "Añadir algo que ya es cierto…";
    addCanon.onkeydown = (e) => { if (e.key === "Enter" && addCanon.value.trim()) diaryDo("cierto", -1, "añadir", addCanon.value); };
    canon.append(addCanon);
  }
  // primero tu historia (lo pendiente, lo que llevas, lo vivido); luego lo que controla la memoria del narrador
  const story = [rumorsCard(data.rumores || []),
    diaryCard("Pendiente", "Promesas, preguntas y asuntos abiertos. Llegan al narrador cuando vienen al caso.", "hilos", d.hilos || [], ["fijar", "corregir", "archivar"]),
    carriedCard(d.llevas || []),
    diaryCard("Momentos clave", "Lo que ha pasado, lo último arriba.", "momentos", d.momentos || [], ["fijar", "corregir", "archivar"]),
    diaryCard("Tus decisiones", "Vuelven más adelante, a favor o en contra.", "decisiones", d.decisiones || [], ["corregir"]),
    diaryCard("Dónde están", "Dónde viste por última vez a cada uno. Quita lo que no sea así.", "paradero", d.paradero || [], ["quitar"], true)];
  const memory = [pinned, canon,
    diaryCard("Resumen por tramos", "Lo que el narrador sabe de los turnos antiguos.", "resumen", d.resumen || [], ["corregir"], true),
    diaryCard("Hilos resueltos", null, "resueltos", d.resueltos || [], ["recuperar"], true),
    diaryCard("Archivo", "No se envía al narrador. Recupéralo si vuelve a importar.", "archivo", d.archivo || [], ["recuperar"], true)];
  const cards = [el("h4", "diary-sec", "Tu historia"), ...story.filter(Boolean),
                 el("h4", "diary-sec", "La memoria del narrador"), ...memory.filter(Boolean)];
  cards.forEach((c) => c.classList.contains("card") && c.classList.add("diary"));
  return cards;
}

function spreadCards(data) {
  if (!data.tirada.length) return [el("p", "empty-sheet", "Esta partida no tiene tirada: se creó antes de las cartas.")];
  const row = (c) => {
    const line = el("div", "spread-row");
    line.append(c.carta ? tarotImg(...cardOf(c.carta)) : el("div", "card-back"),
                field(c.titulo, c.carta ? c.carta + (c.lectura ? " — " + c.lectura : "")
                                        : "Boca abajo: se revelará al llegar a este paso."));
    return line;
  };
  return [card(el("h3", null, "El mundo"), tarotTable(data.tirada)),
          data.cartas_pasos.length && card(el("h3", null, "Los pasos de la aventura"), ...data.cartas_pasos.map(row)),
          data.recursos?.length && card(el("h3", null, "Lo que tienes"),
                                        ...data.recursos.map((r) => field(r.titulo, r.uso))),
          data.elementos?.length && card(el("h3", null, "Elementos de la historia"), ...data.elementos.map(row))]
    .filter(Boolean);
}

async function renderSheets() {
  if (currentId === null) {
    $("stage").hidden = $("stageToggle").hidden = true;
    return;
  }
  const open = !$("sheets").hidden;
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === sheetsTab));
  try {
    const data = await (await api("GET", "/conversations/" + currentId + "/sheets?spoilers=" + $("spoilers").checked)).json();
    sheetImages = hasImages(data);
    renderStage(data);
    // los nombres resaltados del relato, siempre SIN spoilers aunque esté marcado «Ver secretos»
    learnNames($("spoilers").checked ? await (await api("GET", "/conversations/" + currentId + "/sheets")).json() : data);
    if (!open) return;
    const body = sheetsTab === "personajes"
      ? [...(data.personajes.length ? data.personajes.map(characterCard)
                                    : [el("p", "empty-sheet", "Aún no hay personajes: irán apareciendo en la historia.")]),
         ...(data.por_conocer ? [el("p", "empty-sheet", "Aún no conoces a " + (data.por_conocer === 1 ? "una persona importante"
             : data.por_conocer + " personas importantes") + " de esta historia: irán apareciendo al jugar.")] : [])]
      : sheetsTab === "lugares" ? (data.lugares.length ? data.lugares.map(placeCard)
                                                       : [el("p", "empty-sheet", "Esta partida no tiene lugares todavía.")])
      : sheetsTab === "mundo" ? worldCards(data) : sheetsTab === "tirada" ? spreadCards(data)
      : sheetsTab === "narrador" ? [...voiceCards(data.ajustes || {}), ...usageCards(data.consumo || [])] : historyCards(data);
    $("sheetsBody").replaceChildren(...body);
  } catch (err) {
    if (open) $("sheetsBody").replaceChildren(el("p", "empty-sheet", "No se pudieron cargar las fichas (" + err.message + ")."));
  }
}

// ¿Hay alguna imagen en la partida (retrato pintado o puesto)? Si no, ni el panel de escena se abre solo
// ni las fichas dejan hueco para el retrato
let sheetImages = false;
const hasImages = (data) => (data.personajes || []).some((c) => c.retrato) || !!data.protagonista?.retrato;
// Pestaña «Narrador»: cambiar cómo se cuenta en mitad de la partida (narrador, prosa, intensidad, ritmo).
// Se guarda al pulsar (PUT /ajustes, solo lo que cambia) y vale desde el siguiente turno; el mundo no se toca.
const VOICE_OPTIONS = {
  narrador: ["Narrador", Object.keys(NARRATORS)],
  prosa: ["Prosa", ["directa", "equilibrada", "elaborada"]],
  intensidad: ["Intensidad", ["suave", "media", "intensa"]],
  ritmo: ["Ritmo", ["tranquilo", "equilibrado", "trepidante"]],
};
function voiceCards(now) {
  const status = el("p", "empty-sheet", "Los cambios valen desde el próximo turno. El mundo, el tono y los personajes no cambian.");
  const example = el("p", "quote", NARRATORS[now.narrador] || "");
  const groups = Object.entries(VOICE_OPTIONS).map(([key, [title, values]]) => {
    const box = el("div", "genres");
    chips(box, "radio", "voz-" + key, values, [now[key]]);
    box.querySelectorAll("input").forEach((input) => {
      input.checked = input.value === now[key];
      if (key === "intensidad" && now.menor && input.value === "intensa") input.disabled = true;  // menor: hasta media
      input.onchange = async () => {
        status.textContent = "Guardando…";
        try {
          const r = await (await api("PUT", "/conversations/" + currentId + "/ajustes", { [key]: input.value })).json();
          Object.assign(now, r.ajustes || {});
          if (key === "narrador") example.textContent = NARRATORS[now.narrador] || "";
          status.textContent = title + ": " + input.value + ". Se nota desde el próximo turno."
            + (key === "intensidad" && input.value === "intensa" ? " " + INTENSE_NOTE : "")
            + (key === "intensidad" && input.value === "suave" ? " En suave, el protagonista no puede morir." : "");
        } catch (err) {
          status.textContent = "No se pudo guardar (" + err.message + ").";
        }
      };
    });
    return [el("span", "label", title), box, key === "narrador" && example];
  });
  // resaltar nombres se cambia ahora en «Visualización», arriba (Miguel, 9 dic)
  return [card(el("h3", null, "Cómo se cuenta"), ...groups.flat(), status)];
}

// Lo que tarda y gasta cada llamada a la IA en esta partida (media de las últimas), para saber qué recortar
function usageCards(rows) {
  if (!rows.length) return [];
  const table = el("table", "wv-steps");
  const head = el("tr");
  ["Llamada", "Veces", "Segundos", "Lee (tokens)", "Escribe (tokens)"].forEach((h) => head.append(el("th", null, h)));
  table.append(head);
  for (const r of rows) {
    const tr = el("tr");
    [r.nombre, r.veces, r.segundos, r.contexto, r.respuesta].forEach((v) => tr.append(el("td", null, v == null ? "—" : String(v))));
    table.append(tr);
  }
  const scroll = el("div", "wv-steps-wrap");
  scroll.append(table);
  return [card(el("h3", null, "Llamadas a la IA"), el("p", "empty-sheet", "Media de las últimas veces en esta partida."), scroll)];
}

// Los personajes en escena, a la derecha (junto a las fichas): sus cartas (retrato o inicial) con el nombre bien claro.
// Se esconde con × o con el botón «En escena»; si no lo has tocado, se abre solo cuando hay imágenes
let stageChoice = null;  // null: decide la partida; true/false: lo que elegiste
function showStage(open) {
  $("stage").hidden = !open || $("stageToggle").hidden;
  $("stageToggle").setAttribute("aria-pressed", String(!$("stage").hidden));
}
$("stageToggle").onclick = () => showStage(stageChoice = $("stage").hidden);
$("stageClose").onclick = () => showStage(stageChoice = false);
function renderStage(data) {
  // tú, siempre la primera (idea de Miguel), y luego quien está en escena
  const me = data.protagonista?.nombre ? [{ ...data.protagonista, tu: true }] : [];
  const present = (data.personajes || []).filter((c) => c.en_escena);
  const here = (data.lugares || []).find((p) => p.aqui);  // dónde estáis ahora (Miguel); su ficha, al pulsarlo
  // lo que llevas: solo los objetos clave (Miguel, 9 dic); lo demás, en el Diario
  const keyItems = data.protagonista?.especiales || [];
  const carried = keyItems.map((s) => s.objeto);
  $("stagePlace").hidden = !here && !data.plazo && !carried.length;
  $("stagePlace").replaceChildren();
  if (here) {
    const name = el("span", "kw l", here.nombre);
    name.dataset.kw = "l:" + here.nombre;
    name.tabIndex = 0;
    $("stagePlace").append(el("span", "pin", "Estáis en"), name);
  }
  if (data.plazo) $("stagePlace").append(el("span", "pin deadline", "Plazo"), el("span", "deadline-text", data.plazo));
  if (carried.length) {
    const list = el("ul", "carried");
    for (const s of keyItems) {
      const li = el("li", null, s.objeto);
      li.title = s.aptitud ? "Objeto clave: una carta más en las pruebas de " + s.aptitud : "Objeto clave";
      list.append(li);
    }
    $("stagePlace").append(el("span", "pin carried-pin", "Llevas"), list);
  }
  $("stageToggle").hidden = !present.length && !here && !data.plazo && !carried.length;
  $("stageToggle").textContent = "En escena (" + present.length + ")";
  showStage(stageChoice ?? hasImages(data));
  $("stageCards").replaceChildren(...[...me, ...present].map((c) => {
    const box = el("div", c.tu ? "stage-card me" : "stage-card");
    box.dataset.name = c.nombre;
    box.dataset.kw = c.tu ? "pc" : "p:" + c.nombre;  // al pasar el ratón, el mismo globo que su nombre en el relato
    if (c.retrato) {
      box.onclick = () => openNameSheet(box.dataset.kw);  // con retrato, pulsar abre su ficha
      const img = el("img");
      img.src = c.retrato;
      img.alt = "Retrato de " + c.nombre;
      box.append(img);
    } else {  // sin retrato: pulsar la carta para poner una imagen propia
      box.append(el("div", "initial", (c.nombre || "?")[0]));
      box.classList.add("pick");
      box.onclick = () => pickPortrait(c.nombre, el("button"));
    }
    box.append(el("div", "card-name", c.tu ? "Tú · " + c.nombre : c.nombre), el("div", "bubbles"));
    return box;
  }));
}
// Un bocadillo junto a la carta de quien ha cambiado lo que siente por ti (de tramo: no por cada pasito).
// Lo oculto (la obsesión, los sentimientos secretos de la historia), solo con «Ver secretos»
function showEmotions(emotions) {
  for (const [name, changes] of Object.entries(emotions || {})) {
    const box = [...document.querySelectorAll(".stage-card")].find((c) => c.dataset.name === name);
    if (!box) continue;
    for (const e of changes) {
      if (e.oculto && !$("spoilers").checked) continue;
      const icons = FEEL_SVG[e.sentimiento];
      const b = el("span", "feel-bubble " + (e.sube ? "up" : "down"));
      b.append(lineIcon(icons ? icons[e.sube ? 0 : 1] : ARROWS[e.sube ? 0 : 1]));
      if (!icons) b.append(e.sentimiento);
      b.title = name + ": " + e.sentimiento + (e.sube ? ", a más" : ", a menos");
      b.addEventListener("animationend", () => b.remove());
      box.querySelector(".bubbles").append(b);
    }
  }
}
// Las cartas del tarot con su imagen: «La Torre, invertida — …» → ("La Torre", true)
function cardOf(text) {
  const name = (text || "").split(" — ")[0].trim();
  return [name.replace(/, invertida$/, ""), name.endsWith(", invertida")];
}
function tarotImg(name, reversed = false) {
  const img = el("img", "tarot-img" + (reversed ? " reversed" : ""));
  const file = name.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim().split(/\s+/).join("-");
  img.src = "/static/cartas/" + file + ".jpg";
  img.alt = name + (reversed ? ", invertida" : "");
  img.loading = "lazy";
  return img;
}
// Qué es cada carta, al pasar el ratón (o al llegar con el teclado): su palo o que es un arcano mayor, qué significa y,
// en una prueba, cuánto vale y si es de triunfo. Un solo globo para toda la página, fijo a la ventana y siempre dentro
// de ella. Las cartas de la tirada (.tcard) ya traen el suyo, con su lectura
const cardTip = el("div", "card-tip");
cardTip.setAttribute("role", "tooltip");
document.body.append(cardTip);
const SUIT_WORD = { Bastos: "Bastos", Copas: "Copas", Espadas: "Espadas", Oros: "Oros" };
function cardTipFor(node) {
  if (!node || node.closest(".tcard")) return null;
  const host = node.closest(".playing-card, .mini[data-card]") || node.closest("img.tarot-img");
  return host && (host.dataset.card || host.alt) ? host : null;
}
function fillCardTip(host) {
  const name = host.dataset.card || host.alt.replace(/, invertida$/, "");
  const reversed = !!host.querySelector?.(".tarot-img.reversed") || host.classList.contains("reversed");
  const senses = TAROT.cartas?.[name];
  if (!senses) return false;
  const [rank, suit] = name.split(" de ");
  const lines = [el("b", null, name + (reversed ? ", invertida" : ""))];
  if (SUIT_WORD[suit]) {
    lines.push(withSuit("kind", suit, "Palo de " + suit + ": " + TAROT.palos[suit]));
  } else {
    lines.push(el("span", "kind", "Arcano mayor"));
  }
  lines.push(el("span", null, "Significa: " + senses[reversed ? 1 : 0]));
  const trump = host.dataset.trump;
  if (trump !== undefined && SUIT_WORD[suit]) {  // en una prueba
    const worth = rank === "As" ? 11 : ({ Dos: 2, Tres: 3, Cuatro: 4, Cinco: 5, Seis: 6, Siete: 7, Ocho: 8, Nueve: 9, Diez: 10 })[rank];
    const game = el("span", "game");
    if (host.classList.contains("world")) {
      game.textContent = "La juega el mundo. Vale " + worth + (suit === trump
        ? ", y es de triunfo: una de triunfo más alta le gana del todo; una igual, con complicación."
        : ", y no es de triunfo: una de triunfo le gana del todo; otra igual o más alta, con complicación.");
    } else {
      game.textContent = "Vale " + worth + (suit === trump ? ". Es de triunfo (" + trump + ")." : ". No es de triunfo.")
        + (host.classList.contains("influence") ? " Influencia: si la juegas, la gastas." : "")
        + (host.dataset.outcome ? " " + OUTCOME_TIPS[host.dataset.outcome] : "");
    }
    lines.push(game);
  } else if (host.classList.contains("influence")) {
    lines.push(el("span", "game", "Influencia ganada (con un éxito total o una misión cumplida): en una prueba puedes jugarla en lugar de las de tu mano, y se gasta."));
  }
  cardTip.replaceChildren(...lines);
  return true;
}
function hideCardTip() { cardTip.classList.remove("on"); }
function fillHurtTip() {  // «Tu estado»: las consecuencias, con su nombre, gravedad y cuánto les queda
  const taken = hurts.filter(Boolean), free = hurts.length - taken.length;
  const lines = [el("b", null, "Tu estado")];
  if (!taken.length) lines.push(el("span", null, "Sin consecuencias."));
  for (const h of taken) {
    const line = el("span", "hurt-line");
    line.append(el("span", "dot " + h.gravedad), " " + (h.texto || "Aún sin nombre") + " · " + h.tipo + ", " + h.gravedad
                + (h.dura ? " · " + h.dura : ""));
    lines.push(line);
  }
  lines.push(el("span", "game", free + " de " + hurts.length + " casillas libres. Fallar una prueba deja una consecuencia; "
                + "si te estorba en lo que intentas, robas una carta menos."));
  cardTip.replaceChildren(...lines);
  return true;
}
function tipFor(target) {  // una carta, un nombre resaltado del relato o tus consecuencias
  const hurt = target?.closest?.(".hurts");
  if (hurt && fillHurtTip()) return hurt;
  const name = target?.closest?.(".kw, .stage-card[data-kw]");
  if (name && fillNameTip(name)) return name;
  const host = cardTipFor(target);
  return host && fillCardTip(host) ? host : null;
}
function showTip(target) {
  const host = tipFor(target);
  if (!host) return hideCardTip();
  cardTip.classList.add("on");
  const r = host.getBoundingClientRect(), w = cardTip.offsetWidth, h = cardTip.offsetHeight;
  cardTip.style.left = Math.max(8, Math.min(r.left + r.width / 2 - w / 2, innerWidth - w - 8)) + "px";
  cardTip.style.top = (r.top - h - 8 >= 8 ? r.top - h - 8 : Math.min(r.bottom + 8, innerHeight - h - 8)) + "px";
}
document.addEventListener("mouseover", (e) => showTip(e.target));
document.addEventListener("focusin", (e) => showTip(e.target));
document.addEventListener("focusout", hideCardTip);
document.addEventListener("scroll", hideCardTip, true);
function toggleSheets(open = $("sheets").hidden) {
  $("sheets").hidden = !open || currentId === null;
  renderSheets();
}
document.querySelectorAll(".tab").forEach((t) => { t.onclick = () => { sheetsTab = t.dataset.tab; renderSheets(); }; });
$("sheetsClose").onclick = () => toggleSheets(false);
$("spoilers").onchange = renderSheets;

async function openFolder() {
  try { await api("POST", "/conversations/" + currentId + "/folder"); }
  catch { alert("Solo se puede abrir la carpeta desde la aplicación de Windows."); }
}

text.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
});
// El árbitro adelantado (auditoría de velocidad, 9 dic): con mecánicas, cuando dejas de escribir un momento, el
// árbitro ya mira tu jugada; al enviarla igual, su respuesta está lista (ChatController.prejudge). Si cambias el texto,
// al enviar se le vuelve a preguntar. No se pide mientras el narrador escribe, el analista repasa o hay una prueba.
const PREJUDGE_PAUSE = 1500;
let prejudgeTimer = null;
text.addEventListener("input", () => {
  clearTimeout(prejudgeTimer);
  prejudgeTimer = setTimeout(() => {
    const question = text.value.trim();
    if (!mechanics || currentId === null || question.length < 8 || send.disabled || analysing || !trialBox.hidden) return;
    api("POST", "/conversations/" + currentId + "/prejudge", { text: question }).catch(() => {});
  }, PREJUDGE_PAUSE);
});
$("new").onclick = newConversation;
$("clear").onclick = clearConversation;
$("folder").onclick = () => toggleSheets();

// --- Compartir (Miguel, 7 dic): un turno, una escena o toda la partida, como texto o como página con retratos ---
// Se eligen los mensajes pulsándolos (Mayús+clic: todo el tramo). Por defecto, uno solo (Miguel, 7 dic): desde un
// mensaje del narrador, ese; desde la barra de arriba, el último mensaje del narrador.
const SHARE_ROLES = ["user", "assistant", "note", "tarot", "thought"];
let sharing = false, lastPicked = null;
const shareables = () => [...log.children].filter((m) => m.classList.contains("msg") && SHARE_ROLES.some((r) => m.classList.contains(r)));
const roleOf = (m) => SHARE_ROLES.find((r) => m.classList.contains(r));
function shareText(m) {  // lo que se ve, sin el botón de compartir
  const copy = m.cloneNode(true);
  copy.querySelectorAll(".share-one").forEach((b) => b.remove());
  return roleOf(m) === "user" ? copy.textContent : copy.innerText.replace(/\n{3,}/g, "\n\n");
}
function pickedMessages() { return shareables().filter((m) => m.classList.contains("picked")).map((m) => ({ rol: roleOf(m), texto: shareText(m).trim() })).filter((m) => m.texto); }
function shareCount() {
  const n = log.querySelectorAll(".msg.picked").length;
  $("shareCount").textContent = n ? n + (n === 1 ? " mensaje elegido" : " mensajes elegidos") : "Ningún mensaje elegido";
  $("shareCopy").disabled = $("shareSave").disabled = !n;
}
function startSharing(picked) {
  sharing = true;
  document.body.classList.add("sharing");
  shareables().forEach((m) => m.classList.toggle("picked", picked.includes(m)));
  lastPicked = picked[picked.length - 1] || null;
  $("shareBar").hidden = false;
  shareCount();
}
function stopSharing() {
  sharing = false;
  document.body.classList.remove("sharing");
  log.querySelectorAll(".msg.picked").forEach((m) => m.classList.remove("picked"));
  $("shareBar").hidden = true;
}
$("shareBtn").onclick = () => {
  if (sharing) return stopSharing();
  const all = shareables(), last = all.filter((m) => m.classList.contains("assistant")).pop() || all.pop();
  startSharing(last ? [last] : []);
};
$("shareCancel").onclick = stopSharing;
$("shareAll").onclick = () => { shareables().forEach((m) => m.classList.add("picked")); shareCount(); };
$("shareNone").onclick = () => { log.querySelectorAll(".msg.picked").forEach((m) => m.classList.remove("picked")); shareCount(); };
log.addEventListener("click", (e) => {
  const one = e.target.closest(".share-one");
  if (one) {  // «Compartir» de un mensaje del narrador: solo ese (se añaden más pulsándolos)
    startSharing([one.closest(".msg")]);
    return;
  }
  if (!sharing) return;
  const m = e.target.closest(".msg");
  if (!m || !shareables().includes(m) || e.target.closest("a, button")) return;
  e.preventDefault();
  if (e.shiftKey && lastPicked) {  // el tramo entero, de la última elegida a esta
    const all = shareables(), [a, b] = [all.indexOf(lastPicked), all.indexOf(m)].sort((x, y) => x - y);
    all.slice(a, b + 1).forEach((x) => x.classList.add("picked"));
  } else m.classList.toggle("picked");
  lastPicked = m;
  shareCount();
});
// (sin botón «Compartir» en cada mensaje, Miguel 9 dic: se comparte desde el de arriba)
async function copyText(textToCopy) {
  try { await navigator.clipboard.writeText(textToCopy); return true; }
  catch {  // la ventana de la app a veces no deja usar el portapapeles moderno
    const area = el("textarea");
    area.value = textToCopy;
    document.body.append(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
  }
}
$("shareCopy").onclick = async () => {
  let ok = false;
  try {
    const r = await (await api("POST", "/conversations/" + currentId + "/compartir", { mensajes: pickedMessages(), guardar: false })).json();
    ok = await copyText(r.texto);
  } catch { /* sin copiar */ }
  $("shareCount").textContent = ok ? "Copiado: pégalo donde quieras" : "No se pudo copiar";
};
$("shareSave").onclick = async () => {
  $("shareSave").disabled = true;
  try {
    const r = await (await api("POST", "/conversations/" + currentId + "/compartir", { mensajes: pickedMessages() })).json();
    stopSharing();
    bubble("note", "Guardada para compartir: " + r.ruta + " (se abre en cualquier navegador o móvil).");
  } catch (err) {
    $("shareCount").textContent = "No se pudo guardar (" + err.message + ")";
    $("shareSave").disabled = false;
  }
};
$("openFolder").onclick = openFolder;
$("deleteAll").onclick = deleteAll;
$("menu").onclick = () => {
  if (matchMedia("(max-width: 700px)").matches) return document.body.classList.toggle("menu");  // se abre encima
  const hide = document.documentElement.dataset.side !== "hidden";
  if (hide) document.documentElement.dataset.side = "hidden"; else delete document.documentElement.dataset.side;
  api("PUT", "/preferences", { lateral: hide ? "oculta" : "visible" }).catch(() => {});  // si falla, solo no se recuerda
};

$("changeModel").onclick = () => openSetup(true);
$("setupCancel").onclick = () => { $("setup").hidden = true; };
$("setupGo").onclick = chooseModel;

// --- Visualización (Miguel, 9 dic): letra, tamaño, espacio entre líneas, tema y nombres, en un panel bajo la
// cabecera. Fábula lo recuerda (PUT /preferences) y lo pone ya en la página que sirve, sin parpadeo. ---
const root = document.documentElement;
const isDark = () => (root.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
const VIEW_SAVE = {  // lo que se guarda de cada grupo, con el nombre que usa Fábula
  viewFont: (v) => ({ letra: v }), viewLeading: (v) => ({ interlineado: v }),
  viewTheme: (v) => ({ tema: v === "dark" ? "oscuro" : "claro" }),
};
function showView() {
  const now = { viewFont: root.dataset.font || "sencilla", viewLeading: root.dataset.leading || "normal",
                viewTheme: isDark() ? "dark" : "light" };
  for (const [name, value] of Object.entries(now))
    document.querySelectorAll(`input[name="${name}"]`).forEach((i) => { i.checked = i.value === value; });
  $("viewNames").checked = localStorage.getItem("fabula-nombres") !== "0";
  showSizeButtons();
}
for (const name of Object.keys(VIEW_SAVE)) {
  $(name).addEventListener("change", (e) => {
    const v = e.target.value;
    if (name === "viewFont") root.dataset.font = v;
    if (name === "viewLeading") root.dataset.leading = v;
    if (name === "viewTheme") root.dataset.theme = v;
    api("PUT", "/preferences", VIEW_SAVE[name](v)).catch(() => {});  // si falla, solo no se recuerda
  });
}
$("viewNames").onchange = () => setNamesOn($("viewNames").checked);
function toggleView(open = $("viewPanel").hidden) {
  if (open && !$("presetPanel").hidden) togglePresets(false);  // un panel arriba cada vez
  $("viewPanel").hidden = !open;
  $("viewBtn").setAttribute("aria-expanded", String(open));
  $("viewBtn").classList.toggle("on", open);
  if (open) showView();
}
$("viewBtn").onclick = () => toggleView();
$("viewClose").onclick = () => toggleView(false);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("viewPanel").hidden) toggleView(false); });

// --- tamaño del texto: del 85 % al triple; Fábula lo recuerda como el tema ---
const SIZES = [0.85, 1, 1.15, 1.3, 1.5, 1.75, 2, 2.5, 3];
const textSize = () => parseFloat(document.documentElement.style.getPropertyValue("--fs")) || 1;
function setTextSize(step) {
  const now = SIZES.reduce((best, v) => Math.abs(v - textSize()) < Math.abs(best - textSize()) ? v : best);
  const next = SIZES[Math.min(SIZES.length - 1, Math.max(0, SIZES.indexOf(now) + step))];
  document.documentElement.style.setProperty("--fs", next);
  showSizeButtons();
  api("PUT", "/preferences", { texto: next }).catch(() => {});  // si falla, solo no se recuerda
}
function showSizeButtons() {
  const percent = Math.round(textSize() * 100) + " %";
  $("sizeNow").textContent = percent;
  $("smaller").title = "Texto más pequeño (ahora " + percent + ")";
  $("bigger").title = "Texto más grande (ahora " + percent + ")";
  $("smaller").disabled = textSize() <= SIZES[0];
  $("bigger").disabled = textSize() >= SIZES[SIZES.length - 1];
}
$("smaller").onclick = () => setTextSize(-1);
$("bigger").onclick = () => setTextSize(+1);
showSizeButtons();

newConversation();
// Los retratos necesitan el motor de imágenes, que va aparte (como Ollama): si no está, se ofrece descargarlo
let imagesReady = false, imagesGb = 0;
function showImages(ready, note = "", cloud = false) {
  imagesReady = ready;
  $("portraits").disabled = !ready;
  if (!ready) $("portraits").checked = false;
  showPortraitStyle();
  $("imagesGet").hidden = ready;
  $("imagesGet").textContent = "Descargar el motor de imágenes (" + imagesGb.toLocaleString("es-ES") + " GB)";
  $("imagesRemove").hidden = !ready || cloud;
  $("imagesRemove").textContent = "Borrar el motor de imágenes (libera " + imagesGb.toLocaleString("es-ES") + " GB)";
  $("imagesText").textContent = note || (cloud ? "Los retratos se pintan con Infomaniak: cada uno gasta créditos "
    + "y la descripción del personaje se envía a internet."
    : ready ? "" : "Para los retratos hace falta el motor de imágenes. "
    + "Se descarga una sola vez y funciona sin internet; mejor con una tarjeta gráfica de 8 GB o más.");
}
function imagesStatus(r) {
  imagesGb = r.tamano_gb;
  $("imagesEngineRow").hidden = !r.infomaniak;  // con una clave de Infomaniak guardada se puede elegir
  $("imagesEngine").value = r.nube ? "infomaniak" : "local";
  showImages(r.disponible, "", r.nube);
}
function loadImages() {
  api("GET", "/imagenes").then((r) => r.json()).then(imagesStatus).catch(() => {});
}
$("imagesEngine").onchange = async () => {
  $("imagesEngine").disabled = true;
  try {
    imagesStatus(await (await api("POST", "/imagenes/motor", { motor: $("imagesEngine").value })).json());
  } catch (err) {
    $("imagesText").textContent = err.message;
  } finally {
    $("imagesEngine").disabled = false;
  }
};
async function getImages() {
  $("imagesGet").disabled = true;
  $("imagesBar").hidden = false;
  $("imagesBar").removeAttribute("value");
  $("imagesText").textContent = "Preparando…";
  try {
    const resp = await api("POST", "/imagenes");
    const reader = resp.body.getReader(), decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines.filter(Boolean)) {
        const event = JSON.parse(line);
        if (event.error) throw new Error(event.error);
        if (event.percent != null) $("imagesBar").value = event.percent;
        if (event.status) $("imagesText").textContent = event.status + (event.percent != null ? " " + event.percent + " %" : "");
        if (event.done) {
          showImages(true, "Listo: marca «Retratos» si quieres que se pinten.");  // sin marcarlo tú, no se pinta nada
          showPortraitStyle();
        }
      }
    }
  } catch (err) {
    $("imagesText").textContent = err.message;
  } finally {
    $("imagesGet").disabled = false;
    $("imagesBar").hidden = true;
  }
}
$("imagesGet").onclick = getImages;
$("imagesRemove").onclick = async () => {
  if (!confirm("¿Borrar el motor de imágenes? Los retratos ya pintados se quedan; para pintar más, habría que volver a descargarlo.")) return;
  const resp = await fetch("/imagenes", { method: "DELETE" });  // no api(): si falla, se enseña el motivo
  if (resp.ok) showImages(false, "Motor de imágenes borrado.");
  else $("imagesText").textContent = (await resp.json().catch(() => ({}))).detail || "No se pudo borrar.";
};
loadModel().catch(() => {});  // también mira los retratos (loadImages)

// Nombres resaltados en el relato: personajes que ya conoces y lugares, solo la primera vez que salen en cada turno.
// Al pasar el ratón, un globo con lo que ya pone en tus fichas (nunca secretos: se leen siempre las fichas sin
// «Ver secretos»). Sin IA: sale de las fichas de la partida, y se vuelve a marcar el relato cuando cambian.
// Se apaga en «Visualización», arriba (localStorage fabula-nombres).
let names = { exact: null, info: {} };
let namesOn = localStorage.getItem("fabula-nombres") !== "0";
function setNamesOn(on) {
  namesOn = on;
  localStorage.setItem("fabula-nombres", on ? "1" : "0");
  log.querySelectorAll(".msg.assistant, .msg.thought").forEach(markNames);
}
const ARTICLE = /^(el|la|los|las|un|una|unos|unas|lo|tu|tus|su|sus|mi|mis)\s+/i;
// nombres que también son órdenes («Mira», «Toma»): solo el nombre de pila, a principio de frase, no se marca
const VERB_NAMES = new Set(["Mira", "Toma", "Anda", "Para", "Ven", "Oye", "Espera", "Calla", "Corre", "Sal", "Cuidado", "Vale"]);
const escapeRe = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
function wordsRe(terms, flags) {  // palabras enteras, también con tildes y eñes
  const list = [...new Set(terms)].filter((t) => t.length >= 3).sort((a, b) => b.length - a.length);
  return list.length ? new RegExp("(?<![\\p{L}\\p{N}])(" + list.map(escapeRe).join("|") + ")(?![\\p{L}\\p{N}])", flags) : null;
}
function learnNames(data) {
  const info = {}, exact = {};
  const add = (map, term, key) => { term = (term || "").trim(); if (term.length >= 3 && !(term in map)) map[term] = key; };
  const pc = data.protagonista;
  if (pc?.nombre) {
    info["pc"] = { titulo: pc.nombre, tipo: "Tú", lineas: [pc.quien] };
    add(exact, pc.nombre, "pc");
  }
  const where = {};
  for (const row of data.diario?.paradero || []) {
    const [who, ...rest] = row.texto.split(": ");
    where[who.trim()] = rest.join(": ");
  }
  const firsts = {}, lasts = {};
  const lastOf = (n) => n.split(/\s+/).length > 1 ? n.split(/\s+/).pop() : "";
  for (const c of data.personajes || []) {
    firsts[c.nombre.split(/\s+/)[0]] = (firsts[c.nombre.split(/\s+/)[0]] || 0) + 1;
    lasts[lastOf(c.nombre)] = (lasts[lastOf(c.nombre)] || 0) + 1;
  }
  for (const c of data.personajes || []) {
    const key = "p:" + c.nombre;
    // quién es, para tener contexto (Miguel): su oficio y qué es para ti; sus manías y lo que quiere, en su ficha
    const who = c.oficio || (c.descripcion || "").split(/(?<=[.;])\s/)[0];
    info[key] = { titulo: c.nombre, tipo: c.papel ? "Personaje · " + c.papel : "Personaje",
                  // quién es y dónde está; sin su aspecto ni lo de «Contigo» (Miguel, 8 dic): eso, en su ficha
                  lineas: [who,
                           c.en_escena ? "Está aquí, contigo." : where[c.nombre] && "Dónde está: " + where[c.nombre]],
                  retrato: c.retrato };
    add(exact, c.nombre, key);
    const first = c.nombre.split(/\s+/)[0];
    if (first !== c.nombre && firsts[first] === 1 && !ARTICLE.test(first + " ")) add(exact, first, key);  // «Mira» por «Mira Valdés»
    const last = lastOf(c.nombre);  // «Valdés» (o «la señora Valdés») por «Mira Valdés»
    if (last.length >= 4 && lasts[last] === 1 && /^\p{Lu}/u.test(last)) add(exact, last, key);
  }
  for (const m of data.mencionados || []) {  // solo nombrados de pasada: aún sin ficha
    const key = "m:" + m.nombre;
    if (exact[m.nombre]) continue;
    info[key] = { titulo: m.nombre, tipo: "Solo le han nombrado", lineas: [m.dicho] };
    add(exact, m.nombre, key);
  }
  for (const p of data.lugares || []) {
    const key = "l:" + p.nombre;
    info[key] = { titulo: p.nombre, tipo: "Lugar", lineas: [p.descripcion,
                  p.aqui ? "Estás aquí." : p.visitado ? "Ya has estado aquí." : "",
                  p.objetivo ? "Misión: " + p.objetivo : p.por_descubrir ? "Misión por descubrir aquí." : ""] };
    add(exact, p.nombre, key);
    add(exact, p.nombre.replace(ARTICLE, ""), key);  // «el Faro Roto» también sin el artículo
  }
  names = { exact: Object.keys(exact).length ? { re: wordsRe(Object.keys(exact), "gu"), keys: exact } : null, info };
  log.querySelectorAll(".msg.assistant, .msg.thought").forEach(markNames);
}
function markNames(root) {
  root.querySelectorAll("span.kw").forEach((s) => s.replaceWith(s.textContent));  // desmarcar lo de antes
  root.normalize();
  // todas las veces; en rosa solo la primera de toda la partida (Miguel): lo que ya salió en un turno anterior, subrayado
  const set = names.exact, marked = new Set(
    [...log.querySelectorAll(".msg.assistant .kw")]
      .filter((k) => !root.contains(k) && (k.compareDocumentPosition(root) & Node.DOCUMENT_POSITION_FOLLOWING))
      .map((k) => k.dataset.kw));
  if (namesOn && set?.re) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => n.parentElement.closest(".kw, a, code") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      const text = node.textContent, parts = [];
      let at = 0;
      for (const m of text.matchAll(set.re)) {
        const key = set.keys[m[1]];
        if (!key) continue;
        const before = text.slice(0, m.index).trim() || node.previousSibling?.textContent?.trim() || "";
        if (VERB_NAMES.has(m[1]) && names.info[key].titulo !== m[1] && (!before || /[.!?¡¿«»—:]$/.test(before))) continue;
        parts.push(text.slice(at, m.index));
        const span = el("span", "kw " + key[0] + (marked.has(key) ? " again" : ""), m[1]);
        marked.add(key);
        span.dataset.kw = key;
        span.tabIndex = 0;
        parts.push(span);
        at = m.index + m[1].length;
      }
      if (!parts.length) continue;
      parts.push(text.slice(at));
      node.replaceWith(...parts.filter((p) => p !== ""));
    }
  }
}
// clic en un nombre: se abre su ficha en el panel (personajes, lugares o la tuya en Mundo)
async function openNameSheet(key) {
  const n = names.info[key];
  if (!n || currentId === null || key[0] === "m") return;  // sin ficha todavía
  sheetsTab = key === "pc" ? "mundo" : key[0] === "l" ? "lugares" : "personajes";
  $("sheets").hidden = false;
  hideCardTip();
  await renderSheets();
  const target = key === "pc" ? $("sheetsBody").querySelector(".card")
    : [...$("sheetsBody").querySelectorAll(".card")].find((c) => c.querySelector("h3")?.firstChild?.textContent === n.titulo);
  if (!target) return;
  target.scrollIntoView({ behavior: "smooth", block: "start" });
  target.classList.remove("flash");
  void target.offsetWidth;  // reinicia la animación
  target.classList.add("flash");
}
log.addEventListener("click", (e) => { const k = e.target.closest?.(".kw"); if (k) openNameSheet(k.dataset.kw); });
log.addEventListener("keydown", (e) => { const k = e.target.closest?.(".kw"); if (k && e.key === "Enter") openNameSheet(k.dataset.kw); });
$("stagePlace").addEventListener("click", (e) => { const k = e.target.closest?.(".kw"); if (k) openNameSheet(k.dataset.kw); });
$("stagePlace").addEventListener("keydown", (e) => { const k = e.target.closest?.(".kw"); if (k && e.key === "Enter") openNameSheet(k.dataset.kw); });
function fillNameTip(span) {
  const n = names.info[span.dataset.kw];
  if (!n) return false;
  const lines = [];
  if (n.retrato && sheetImages && !span.classList.contains("stage-card")) {  // en «En escena» ya se ve su retrato
    const img = el("img", "tip-portrait");
    img.src = n.retrato;
    img.alt = "";
    lines.push(img);
  }
  lines.push(el("b", null, n.titulo), el("span", "kind", n.tipo), ...n.lineas.filter(Boolean).map((t) => el("span", null, t)));
  if (span.classList.contains("pick")) lines.push(el("span", "game", "Pulsa para poner su imagen."));
  cardTip.replaceChildren(...lines);
  return true;
}
