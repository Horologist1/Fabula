"""Compartir (Miguel, 7 dic): un trozo de la partida (un turno, una escena o toda) en una página HTML que se abre
en cualquier navegador o móvil, con los retratos de quien sale, para mandarla por mensaje. Todo va dentro del
fichero (retratos en base64, estilos en línea): no depende de Fábula ni de internet."""
import base64
import html
import re
from pathlib import Path

ROLES = ("user", "assistant", "note", "tarot", "thought")
MAX_PORTRAITS = 8  # cada retrato pesa ~1 MB: con más, la página ya no cabe bien en un mensaje
STYLE = """
body { margin: 0; background: #faf6f8; color: #2a1f26; font: 1.0625rem/1.7 Georgia, "Times New Roman", serif; }
main { max-width: 42em; margin: 0 auto; padding: 32px 20px 64px; }
h1 { font-size: 1.9rem; margin: 0 0 4px; color: #b03a78; text-align: center; }
.sub { text-align: center; color: #6e5e68; margin: 0 0 24px; font-style: italic; }
.cast { display: flex; flex-wrap: wrap; justify-content: center; gap: 14px; margin: 0 0 28px; }
.cast figure { margin: 0; width: 96px; text-align: center; font: 600 .8125rem system-ui, sans-serif; color: #6e5e68; }
.cast img { width: 96px; height: 128px; object-fit: cover; object-position: top; border-radius: 10px;
  box-shadow: 0 2px 10px #0002; display: block; margin-bottom: 4px; }
.assistant p { margin: 0 0 .9em; }
.user { margin: 0 0 1.2em 18%; padding: 10px 16px; background: #fbe4ef; border-radius: 14px 14px 4px 14px;
  font: .9375rem/1.55 system-ui, sans-serif; white-space: pre-wrap; }
.user b { display: block; font-size: .75rem; color: #b03a78; text-transform: uppercase; letter-spacing: .04em; }
.note, .tarot, .thought { margin: 0 0 1em; text-align: center; color: #6e5e68; font: .875rem/1.5 system-ui, sans-serif; }
.thought { font-style: italic; text-align: left; }
footer { margin-top: 40px; text-align: center; color: #6e5e68; font: .75rem system-ui, sans-serif; }
@media (prefers-color-scheme: dark) {
  body { background: #0f1228; color: #e7e5f6; } h1 { color: #f2a9cf; } .user { background: #2c2452; }
  .user b { color: #f2a9cf; } .sub, .note, .tarot, .thought, .cast figure, footer { color: #a4a3c8; } }
"""


def _paragraphs(text: str) -> str:
    """El texto, escapado, en párrafos; **negrita** y *cursiva* como en el chat."""
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        block = html.escape(block.strip()).replace("\n", "<br>")
        block = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", block)
        block = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])", r"<i>\1</i>", block)
        if block:
            out.append(f"<p>{block}</p>")
    return "".join(out)


def cast(texts: list[str], portraits: list[tuple[str, Path]]) -> list[tuple[str, Path]]:
    """Los retratos de quien sale en lo que se comparte (por su nombre), en el orden en que aparecen."""
    joined = " ".join(texts)
    found = []
    for name, path in portraits:
        first = name.split()[0] if name else ""
        m = re.search(rf"\b{re.escape(first)}\b", joined) if first else None
        if m and path.is_file():
            found.append((m.start(), name, path))
    return [(name, path) for _, name, path in sorted(found)][:MAX_PORTRAITS]


def _img(path: Path) -> str:
    data = path.read_bytes()
    kind = "jpeg" if data.startswith(b"\xff\xd8") else "webp" if data[8:12] == b"WEBP" else "png"
    return f"data:image/{kind};base64,{base64.b64encode(data).decode()}"


def page(title: str, subtitle: str, messages: list[dict], portraits: list[tuple[str, Path]], hero: str = "") -> str:
    """La página: título, quién sale (con retrato) y los mensajes elegidos. messages: [{"rol", "texto"}]."""
    body = []
    for m in messages:
        role, text = m.get("rol"), str(m.get("texto") or "")
        if role not in ROLES or not text.strip():
            continue
        if role == "user":
            who = html.escape(hero or "Tú")
            body.append(f'<div class="user"><b>{who}</b>{html.escape(text.strip())}</div>')
        else:
            body.append(f'<div class="{role}">{_paragraphs(text)}</div>')
    shown = cast([hero] + [str(m.get("texto") or "") for m in messages], portraits)  # tú, el primero
    figures = "".join(f'<figure><img src="{_img(p)}" alt="">{html.escape(n)}</figure>' for n, p in shown)
    return (f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(title)}</title>'
            f"<style>{STYLE}</style></head><body><main><h1>{html.escape(title)}</h1>"
            + (f'<p class="sub">{html.escape(subtitle)}</p>' if subtitle else "")
            + (f'<div class="cast">{figures}</div>' if figures else "")
            + "".join(body) + "<footer>Una historia jugada en Fábula</footer></main></body></html>")


def plain(messages: list[dict], hero: str = "") -> str:
    """El mismo trozo en texto, para pegarlo en un mensaje."""
    lines = []
    for m in messages:
        role, text = m.get("rol"), str(m.get("texto") or "").strip()
        if role not in ROLES or not text:
            continue
        lines.append(f"▶ {hero or 'Tú'}: {text}" if role == "user" else text)
    return "\n\n".join(lines)


def free_name(folder: Path, stem: str, suffix: str) -> Path:
    """Un nombre que no pise otro fichero: «X.html», «X (2).html»…"""
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", stem).strip(" .")[:80] or "Fábula"
    path, n = folder / f"{stem}{suffix}", 2
    while path.exists():
        path, n = folder / f"{stem} ({n}){suffix}", n + 1
    return path
