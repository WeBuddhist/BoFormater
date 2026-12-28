"""Score BoFormater's line breaks against a printed book's own line breaks.

  python3 score_book_breaks.py --book BOOK.clean.txt --run RUN_DIR --name NAME [--key dewrap|short] [--json OUT]

BOOK.clean.txt is the book's printed lines (clean_ocr_pages.py). RUN_DIR is a tibetan-layer-detection-pipeline run
on the flattened book (RUN_DIR/output/NAME.json, RUN_DIR/preprocessed/NAME.json). BoFormater lays the flat text
out with the boformater package, rule quotations included, as the boformater command does.

The answer key comes from the printed lines:
  wrap      a line that does not end at a shad ran into the page edge: joined to the next line, never scored.
  break     every other line break: the printer broke the line on purpose (verse line, heading, paragraph end).
--key dewrap (the default) scores every break. --key short is stricter: a full-length line (at least SHORT x the
median line length) that happens to end at a shad may still be a wrap, so it is left unscored either way.

Each break gets a kind from the two lines around it: heading (one of them is marked by the title or chapter model,
or starts with a printed outline number ཀ༽ / ༡༽),
verse line (both end as verse lines do, ། ། or ག །), verse block edge (one of them does), prose paragraph (else).
A predicted break counts where it lands on a book break, ignoring spaces and shads. "Put back" is the share of the
book's breaks BoFormater makes; "right" is the share of BoFormater's breaks that are book breaks. The headline
leaves prose paragraphs out: nothing detects them yet.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import Counter
from pathlib import Path

from boformater.formatter import SHAD_OPTS, break_positions
from boformater.rules import add_rules
from boformater.shad_verse import verse_blocks

SHORT = 0.8
VERSE_END = re.compile(r"(?:།\s*།+|ག\s*།)\s*$")
SHAD_END = re.compile(r"[།༎]\s*$")
NUMBERED = re.compile(r"^\s*(?:[ཀ-ཨ]|[༠-༩]{1,2})༽")  # a printed outline number: ཀ༽ … / ༡༽ …
KINDS = ("verse line", "verse block edge", "heading", "prose paragraph")
LAYERS = ("title", "author", "chapter", "sabche", "quotation", "tsawa")
_DELETABLE = set("\n\r\x0b\x0c\t \u200b\u2060\ufeff\u180e\u034f\u0085\u2028\u2029\u00a0")


def align(orig: str, new: str) -> list[int]:
    """cum[i] = how many characters of `new` come before orig[i] (cum[len(orig)] = len(new)).

    Walks both texts together: equal characters advance both; a removed character (line break, space, invisible)
    advances only orig; an inserted space advances only new; anything else is a replacement, found where the next
    three characters agree again. Raises if the texts drift apart, so a bad alignment never goes unnoticed.
    """
    n, m = len(orig), len(new)
    cum = [0] * (n + 1)
    i = j = bad = 0
    while i < n:
        if j < m and orig[i] == new[j]:
            cum[i] = j; i += 1; j += 1
        elif j < m and orig[i] == "\u0f0c" and new[j] == "\u0f0b":  # Botok: no-break tsheg -> tsheg
            cum[i] = j; i += 1; j += 1
        elif orig[i] in _DELETABLE or ord(orig[i]) < 32:
            cum[i] = j; i += 1
        elif orig[i] in "\u0f0b\u0f0c" and j > 0 and new[j - 1] == "\u0f0b":  # a run of tshegs folded to one
            cum[i] = j; i += 1
        elif j + 1 < m and new[j] == " " and orig[i] == new[j + 1]:
            j += 1
        else:
            hit = None
            for tot in range(1, 13):
                for di in range(0, tot + 1):
                    dj = tot - di
                    a, b = orig[i + di:i + di + 3], new[j + dj:j + dj + 3]
                    if (a == b and a and (len(a) == 3 or i + di + len(a) >= n)) or (i + di >= n and j + dj >= m):
                        hit = (di, dj)
                        break
                if hit:
                    break
            if hit is None:
                bad += 1
                hit = (1, 2 if orig[i] == "\u0f0e" else 1)
            else:
                bad += hit[0]
            di, dj = hit
            for t in range(di):
                cum[i + t] = j
            i += di
            j += dj
            if j > m:
                raise ValueError("alignment ran past the end of the new text")
    cum[n] = j
    if j < m and not new[j:].strip():  # a space merge_lines added after the last letter
        j = m
    if j != m:
        raise ValueError(f"alignment ended with {m - j} unmatched characters in the new text")
    if bad > 0.01 * n + 5:
        raise ValueError(f"alignment needed {bad} replacements in {n} characters; texts differ too much")
    return cum


def score_book(orig: str, flat: str, layers: dict, key: str = "dewrap") -> dict:
    """Compare BoFormater's breaks (and the shad rules' alone) with the printed book's breaks."""
    def canon(p: int) -> int:  # a break position, past any spaces and shads
        while p < len(flat) and (flat[p].isspace() or flat[p] in "།༎"):
            p += 1
        return p

    cum = align(orig, flat)
    lines, pos = [], 0
    for raw in orig.split("\n"):
        lines.append((raw, pos))
        pos += len(raw) + 1
    lines = [(line, p) for line, p in lines if line.strip()]
    med = statistics.median(len(line.rstrip()) for line, _ in lines)
    # the key does not depend on the formatter being scored: a heading is a line the title or chapter model
    # marks, or a line that starts with a printed outline number
    headings = {re.sub(r"\s", "", flat[sp["start"]:sp["end"]]) for k in ("title", "chapter") for sp in layers.get(k, [])}

    def is_heading(line: str) -> bool:
        t = re.sub(r"\s", "", line)
        return bool(t) and (bool(NUMBERED.match(line)) or any(t in h or h in t for h in headings if len(h) >= 6))

    gold, unknown, wraps = {}, set(), 0
    for (l0, _), (l1, p1) in zip(lines, lines[1:]):
        b, s0 = canon(cum[p1]), l0.rstrip()
        if not SHAD_END.search(s0):
            wraps += 1
        elif key == "short" and len(s0) >= SHORT * med:
            unknown.add(b)
        else:
            v0 = bool(VERSE_END.search(s0))
            v1 = bool(VERSE_END.search(l1.rstrip())) and (key == "dewrap" or len(l1.rstrip()) < SHORT * med)
            gold[b] = ("heading" if is_heading(l0) or is_heading(l1) else "verse line" if v0 and v1
                       else "verse block edge" if v0 or v1 else "prose paragraph")

    structural = {b for b in gold if gold[b] != "prose paragraph"}

    def score(pred: set) -> dict:
        hit, scored = {b for b in gold if b in pred}, pred - unknown
        return {"put_back": [len(hit & structural), len(structural)],
                "right": [len(scored & structural), len(scored - (set(gold) - structural))],
                "put_back_all": [len(hit), len(gold)], "right_all": [len(scored & set(gold)), len(scored)],
                "by_kind": {k: [sum(gold[b] == k for b in hit), sum(gold[b] == k for b in gold)] for k in KINDS}}

    shad = set()
    for blk in verse_blocks(flat, **SHAD_OPTS):
        shad |= {canon(a) for a, _ in blk} | {canon(blk[-1][1])}
    return {"key": key, "lines": len(lines), "median_line": med, "wraps": wraps, "unscored": len(unknown),
            "breaks": len(gold), "breaks_by_kind": dict(Counter(gold.values())),
            "boformater": score({canon(p) for p, _ in break_positions(flat, layers)}),
            "shad_rules_only": score({p for p in shad if 0 < p < len(flat)})}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--book", required=True, help="the printed lines, from clean_ocr_pages.py")
    ap.add_argument("--run", required=True, help="the layer-detection run folder")
    ap.add_argument("--name", required=True, help="the book's name in the run")
    ap.add_argument("--key", choices=("dewrap", "short"), default="dewrap")
    ap.add_argument("--json", help="also write the full result here")
    a = ap.parse_args(argv)
    run = Path(a.run)
    res = json.loads((run / "output" / f"{a.name}.json").read_text(encoding="utf-8"))
    text = json.loads((run / "preprocessed" / f"{a.name}.json").read_text(encoding="utf-8"))["text"]
    layers = add_rules(text, {k: res["layers"].get(k, []) for k in LAYERS})
    r = score_book(Path(a.book).read_text(encoding="utf-8"), text.replace("\n", " "), layers, a.key)
    pc = lambda x, y: f"{100 * x / y:.1f}%" if y else "-"
    print(f"{r['lines']} printed lines, {r['wraps']} wraps joined, {r['breaks']} breaks in the key"
          f" ({', '.join(f'{k} {v}' for k, v in r['breaks_by_kind'].items())}), {r['unscored']} unscored")
    for who in ("boformater", "shad_rules_only"):
        s = r[who]
        print(f"{who:16s} verse and headings: put back {s['put_back'][0]}/{s['put_back'][1]} ({pc(*s['put_back'])}),"
              f" right {pc(*s['right'])} | every break: put back {pc(*s['put_back_all'])}, right {pc(*s['right_all'])}"
              f" | " + ", ".join(f"{k} {x}/{y}" for k, (x, y) in s["by_kind"].items()))
    if a.json:
        Path(a.json).write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
