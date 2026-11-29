"""Markdown-Umwandler: macht aus Notiztext sicheres HTML für die Leseansicht.

Arbeitet zeilenweise ohne verschachtelte reguläre Ausdrücke, damit auch riesige oder
kaputte Notizen in linearer Zeit fertig werden. Rohes HTML wird nie durchgereicht.
"""
import html
import re
import unicodedata
from dataclasses import dataclass, field

from .graph import LinkIndex

MAX_DEPTH = 30


@dataclass
class RenderContext:
    source_id: str
    links: LinkIndex
    file_base: str
    allow_remote_images: bool = False


@dataclass
class RenderResult:
    html: str
    headings: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def heading_slug(text: str) -> str:
    s = unicodedata.normalize("NFC", text).lower().strip()
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"[^\w-]", "", s)
    return re.sub(r"-{2,}", "-", s).strip("-")


_FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
_HR = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_LIST = re.compile(r"^( {0,3})([-*+]|\d{1,9}[.)])(?:([ \t]+)(.*))?$")
_TASK = re.compile(r"^\[([ xX])\][ \t]+")
_CALLOUT = re.compile(r"^\[!([A-Za-z0-9][\w-]*)\]([+-]?)[ \t]*(.*)$")
_DELIM_CELL = re.compile(r"^[ \t]*:?-+:?[ \t]*$")
_TAGS = re.compile(r"<[^>]*>")


def _strip_comments(lines: list) -> list:
    """Entfernt Obsidian-Kommentare %% … %% (auch über mehrere Zeilen), nicht in Code-Blöcken."""
    out, in_comment, fence = [], False, None
    for line in lines:
        if not in_comment:
            m = _FENCE.match(line)
            if fence is None and m:
                fence = m.group(2)
                out.append(line)
                continue
            if fence is not None:
                if m and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence) and not m.group(3).strip():
                    fence = None
                out.append(line)
                continue
        if "%%" not in line:
            if not in_comment:
                out.append(line)
            continue
        parts = line.split("%%")
        kept = []
        for idx, part in enumerate(parts):
            if idx > 0:
                in_comment = not in_comment
            if not in_comment:
                kept.append(part)
        joined = "".join(kept)
        if joined.strip() or not line.strip().startswith("%%"):
            out.append(joined)
    return out


def _split_row(line: str) -> list:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    cells, cur, i = [], [], 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur.append("|")
            i += 2
            continue
        if ch == "|":
            cells.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    if cur and "".join(cur).strip():
        cells.append("".join(cur))
    return [c.strip() for c in cells]


def _is_delim_row(line: str) -> bool:
    if "-" not in line:
        return False
    cells = _split_row(line)
    return bool(cells) and all(_DELIM_CELL.match(c) for c in cells)


def _atx(line: str):
    """(Ebene, Text) für eine ATX-Überschrift oder None."""
    s = line.lstrip(" ")
    if len(line) - len(s) > 3 or not s.startswith("#"):
        return None
    level = len(s) - len(s.lstrip("#"))
    if level > 6:
        return None
    rest = s[level:]
    if rest and rest[0] not in " \t":
        return None
    content = rest.strip()
    trimmed = content.rstrip("#")
    if trimmed != content and (trimmed == "" or trimmed[-1] in " \t"):
        content = trimmed.rstrip()
    return level, content


class _Renderer:
    def __init__(self, ctx: RenderContext):
        self.ctx = ctx
        self.headings = []
        self.warnings = []
        self._slugs = {}

    # --- Inline (Task 5 ergänzt) -------------------------------------------------
    def inline(self, text: str) -> str:
        return esc(text)

    # --- Hilfen ----------------------------------------------------------------
    def _heading(self, level: int, raw: str) -> str:
        inner = self.inline(raw)
        plain = html.unescape(_TAGS.sub("", inner)).strip()
        base = heading_slug(plain) or "abschnitt"
        n = self._slugs.get(base, 0) + 1
        self._slugs[base] = n
        slug = base if n == 1 else f"{base}-{n}"
        self.headings.append((level, plain, slug))
        return f'<h{level} id="{esc(slug)}">{inner}</h{level}>'

    def _paragraph(self, para: list, tight: bool) -> str:
        text = "\n".join(line.strip() for line in para)
        h = self.inline(text).replace("\n", "<br>\n")
        return h if tight else f"<p>{h}</p>"

    # --- Blöcke ----------------------------------------------------------------
    def blocks(self, lines: list, depth: int = 0, tight: bool = False, indented_code: bool = True) -> str:
        if depth > MAX_DEPTH:
            if "Verschachtelung zu tief, Rest als Text" not in self.warnings:
                self.warnings.append("Verschachtelung zu tief, Rest als Text")
            return "<p>" + esc("\n".join(lines)).replace("\n", "<br>\n") + "</p>"
        out, para = [], []
        i, n = 0, len(lines)

        def flush():
            if para:
                out.append(self._paragraph(para, tight))
                para.clear()

        while i < n:
            line = lines[i]
            stripped = line.strip()
            if not stripped:
                flush()
                i += 1
                continue
            indent = len(line) - len(line.lstrip(" "))

            if indent >= 4:
                if para:
                    para.append(line)
                    i += 1
                    continue
                if indented_code:
                    code = []
                    while i < n and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip(" ")) >= 4):
                        code.append(lines[i][4:])
                        i += 1
                    while code and not code[-1].strip():
                        code.pop()
                    out.append("<pre><code>" + esc("\n".join(code)) + "\n</code></pre>")
                    continue

            m = _FENCE.match(line)
            if m and not (m.group(2)[0] == "`" and "`" in m.group(3)):
                flush()
                fence, pad = m.group(2), len(m.group(1))
                lang = re.sub(r"[^\w+#.-]", "", m.group(3).strip().split(" ")[0]) if m.group(3).strip() else ""
                i += 1
                code = []
                closed = False
                while i < n:
                    cm = _FENCE.match(lines[i])
                    if cm and cm.group(2)[0] == fence[0] and len(cm.group(2)) >= len(fence) and not cm.group(3).strip():
                        closed = True
                        i += 1
                        break
                    ln = lines[i]
                    k = 0
                    while k < pad and k < len(ln) and ln[k] == " ":
                        k += 1
                    code.append(ln[k:])
                    i += 1
                if not closed:
                    self.warnings.append("Code-Block nicht geschlossen")
                cls = f' class="lang-{esc(lang)}"' if lang else ""
                body = esc("\n".join(code)) + ("\n" if code else "")
                out.append(f"<pre><code{cls}>{body}</code></pre>")
                continue

            atx = _atx(line)
            if atx:
                flush()
                out.append(self._heading(*atx))
                i += 1
                continue

            if para and _SETEXT.match(line):
                level = 1 if stripped[0] == "=" else 2
                raw = " ".join(p.strip() for p in para)
                para.clear()
                out.append(self._heading(level, raw))
                i += 1
                continue

            if _HR.match(line):
                flush()
                out.append("<hr>")
                i += 1
                continue

            if stripped.startswith(">"):
                flush()
                inner = []
                while i < n and lines[i].lstrip(" ").startswith(">") and len(lines[i]) - len(lines[i].lstrip(" ")) < 4:
                    s = lines[i].lstrip(" ")[1:]
                    if s.startswith(" "):
                        s = s[1:]
                    inner.append(s)
                    i += 1
                out.append(self._quote(inner, depth))
                continue

            lm = _LIST.match(line)
            if lm:
                flush()
                html_list, i = self._list(lines, i, depth)
                out.append(html_list)
                continue

            if "|" in line and i + 1 < n and _is_delim_row(lines[i + 1]):
                flush()
                html_table, i = self._table(lines, i)
                out.append(html_table)
                continue

            para.append(line)
            i += 1
        flush()
        return "\n".join(out)

    def _quote(self, inner: list, depth: int) -> str:
        first = inner[0].strip() if inner else ""
        cm = _CALLOUT.match(first)
        if not cm:
            return "<blockquote>\n" + self.blocks(inner, depth + 1) + "\n</blockquote>"
        kind = cm.group(1).lower()
        title_raw = cm.group(3).strip() or kind.capitalize()
        title = self.inline(title_raw)
        body = self.blocks(inner[1:], depth + 1)
        cls = f"callout callout-{esc(kind)}"
        if cm.group(2):
            opened = " open" if cm.group(2) == "+" else ""
            return (f'<details class="{cls}"{opened}><summary class="callout-title">{title}</summary>'
                    f'<div class="callout-body">{body}</div></details>')
        return f'<div class="{cls}"><div class="callout-title">{title}</div><div class="callout-body">{body}</div></div>'

    def _list(self, lines: list, i: int, depth: int):
        n = len(lines)
        first = _LIST.match(lines[i])
        kind = first.group(2)[-1]
        ordered = kind in ".)"

        def same(ln):
            mm = _LIST.match(ln)
            return mm if mm and mm.group(2)[-1] == kind and not _HR.match(ln) else None

        items, loose = [], False
        while i < n:
            m = same(lines[i])
            if not m:
                break
            marker_end = len(m.group(1)) + len(m.group(2))
            spaces = len(m.group(3) or "")
            if spaces > 4 or not m.group(4):
                width = marker_end + 1
            else:
                width = marker_end + spaces
            content = [m.group(4) or ""]
            start_num = int(m.group(2)[:-1]) if ordered else None
            i += 1
            blank_seen = False
            while i < n:
                ln = lines[i]
                if not ln.strip():
                    blank_seen = True
                    content.append("")
                    i += 1
                    continue
                ind = len(ln) - len(ln.lstrip(" "))
                if ind >= width:
                    if blank_seen:
                        loose = True
                    content.append(ln[width:])
                    blank_seen = False
                    i += 1
                    continue
                if (not blank_seen and not _LIST.match(ln) and not ln.lstrip().startswith((">", "#", "```", "~~~"))
                        and not _HR.match(ln)):
                    content.append(ln.strip())
                    i += 1
                    continue
                break
            while content and not content[-1].strip():
                content.pop()
            items.append((start_num, content))
            # Leerzeilen zwischen Punkten machen die Liste locker
            if i < n and not lines[i - 1].strip() and same(lines[i]):
                loose = True
        parts = []
        for _, content in items:
            task = _TASK.match(content[0]) if content else None
            cls, prefix = "", ""
            if task:
                content = [content[0][task.end():]] + content[1:]
                checked = " checked" if task.group(1) in "xX" else ""
                cls = ' class="task"'
                prefix = f'<input type="checkbox" disabled{checked}> '
            body = self.blocks(content, depth + 1, tight=not loose, indented_code=False)
            parts.append(f"<li{cls}>{prefix}{body}</li>")
        if ordered:
            start = items[0][0]
            tag_open = "<ol>" if start == 1 else f'<ol start="{start}">'
            return tag_open + "\n" + "\n".join(parts) + "\n</ol>", i
        return "<ul>\n" + "\n".join(parts) + "\n</ul>", i

    def _table(self, lines: list, i: int):
        header = _split_row(lines[i])
        aligns = []
        for c in _split_row(lines[i + 1]):
            c = c.strip()
            if c.startswith(":") and c.endswith(":"):
                aligns.append(' class="al-c"')
            elif c.endswith(":"):
                aligns.append(' class="al-r"')
            elif c.startswith(":"):
                aligns.append(' class="al-l"')
            else:
                aligns.append("")
        cols = len(header)
        aligns = (aligns + [""] * cols)[:cols]
        out = ['<div class="table-wrap"><table>', "<thead><tr>"]
        out += [f"<th{aligns[k]}>{self.inline(header[k])}</th>" for k in range(cols)]
        out.append("</tr></thead><tbody>")
        i += 2
        while i < len(lines) and lines[i].strip() and "|" in lines[i]:
            cells = (_split_row(lines[i]) + [""] * cols)[:cols]
            out.append("<tr>" + "".join(f"<td{aligns[k]}>{self.inline(cells[k])}</td>" for k in range(cols)) + "</tr>")
            i += 1
        out.append("</tbody></table></div>")
        return "".join(out[:2]) + "".join(out[2:]), i


def render_markdown(body: str, ctx: RenderContext) -> RenderResult:
    text = unicodedata.normalize("NFC", body).replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "�")
    lines = [ln.expandtabs(4).rstrip() for ln in text.split("\n")]
    lines = _strip_comments(lines)
    r = _Renderer(ctx)
    out = r.blocks(lines)
    return RenderResult(html=out, headings=r.headings, warnings=r.warnings)
