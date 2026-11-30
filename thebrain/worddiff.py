"""Wortgenaue Hervorhebung (Stufe 7, K4): in geänderten Zeilenpaaren die geänderten Wörter markieren.

Eingabe und Ausgabe wie bei den Gegenüberstellungen: [[op, text]] mit op ' ', '-', '+' oder '@'. Zu gepaarten
Zeilen ('-' gefolgt von '+' im selben Block) kommt ein drittes Element dazu: [[von, bis], …] als Zeichenbereiche
der geänderten Wörter in dieser Zeile.
"""
import difflib
import re

_TOKEN = re.compile(r"\s+|\w+|[^\w\s]")
LINE_MAX = 2000      # längere Zeilen ohne Wortvergleich
PAIRS_MAX = 400      # höchstens so viele Paare je Gegenüberstellung


def _spans(tokens: list) -> list:
    out, pos = [], 0
    for t in tokens:
        out.append((pos, pos + len(t)))
        pos += len(t)
    return out


def word_ranges(old: str, new: str):
    """([[von, bis], …] in old, [[von, bis], …] in new) der geänderten Wörter. Leerraum allein zählt nicht."""
    a, b = _TOKEN.findall(old), _TOKEN.findall(new)
    sa, sb = _spans(a), _spans(b)
    ra, rb = [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        if i2 > i1 and "".join(a[i1:i2]).strip():
            ra.append([sa[i1][0], sa[i2 - 1][1]])
        if j2 > j1 and "".join(b[j1:j2]).strip():
            rb.append([sb[j1][0], sb[j2 - 1][1]])
    return ra, rb


def add_word_ranges(lines: list) -> list:
    """Ergänzt gepaarte '-'/'+'-Zeilen um Wortbereiche (nur wenn sich die Zeilen ähneln)."""
    out = [list(x) for x in lines]
    i, pairs = 0, 0
    while i < len(out):
        if out[i][0] != "-":
            i += 1
            continue
        j = i
        while j < len(out) and out[j][0] == "-":
            j += 1
        k = j
        while k < len(out) and out[k][0] == "+":
            k += 1
        for m in range(min(j - i, k - j)):
            old, new = out[i + m], out[j + m]
            if pairs >= PAIRS_MAX or len(old[1]) > LINE_MAX or len(new[1]) > LINE_MAX:
                continue
            if difflib.SequenceMatcher(None, old[1], new[1], autojunk=False).ratio() < 0.3:
                continue  # ganz andere Zeile: keine Wortmarken
            ra, rb = word_ranges(old[1], new[1])
            if ra:
                old.append(ra)
            if rb:
                new.append(rb)
            pairs += 1
        i = k
    return out
