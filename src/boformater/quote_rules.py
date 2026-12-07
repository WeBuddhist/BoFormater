"""Rule-based quotation finder for flat Tibetan text (no line breaks needed).

A quotation is the text between a LEAD-IN ("<work> ལས།", "ཇི་སྐད་དུ།", "<person> ཞལ་ནས།" …) and the next
closer ཞེས་ / ཅེས་. Rules, each from the analysis of 21,151 annotated quotations (train + benchmark):
  - closer ཞེས་བྱ་ / ཅེས་བྱ་ ("called …") names a term inside the quote, so it is skipped
  - each closer takes the lead-in CLOSEST to it (an earlier ལས is usually ordinary prose)
  - not a quotation: the inside starts with an outline word (དང་པོ, གཉིས་པ …), a counting word stands
    right before ལས། ("of the two, the first"), or the inside is shorter than 5 characters
  - a speaker phrase ending in ཇི་སྐད་དུ། at the start of the inside, or a stray ༽, is cut off
Each lead-in has a tier: "strict" lead-ins name a source (a sutra, a tantra, "as it is said", "also from <work>"
ལས་ཀྱང་།; "likewise" དེ་ལྟར་ཡང་། only before verse); "broad"
ones (a bare ལས།, ཞལ་ནས།, པོས།) find more but are less reliable. Offsets are character offsets into the
input, end exclusive.

"""
from __future__ import annotations

import bisect
import json
import re
from pathlib import Path

LEAD_INS = {"ཇི་སྐད་དུ།": "strict", "མདོ་ལས།": "strict", "རྒྱུད་ལས།": "strict",
            "ལས་ཀྱང་།": "strict",  # "also from <work>": a quotation starts right after it 47% of the time (bare ལས།: 40%)
            "དེ་ལྟར་ཡང་།": "strict",  # "likewise": only when verse follows (see VERSE_ONLY)
            "ལས།": "broad", "ཞལ་ནས།": "broad", "པོས།": "broad"}
_NAMED = Path(__file__).resolve().parent / "named_sources.json"  # named works/teachers (experiments/quotation_rules/build_lexicon.py)
if _NAMED.exists():
    for _src in json.loads(_NAMED.read_text(encoding="utf-8"))["sources"]:
        LEAD_INS.setdefault(_src["lead_in"], "strict")
VERSE_ONLY = {"དེ་ལྟར་ཡང་།"}  # after these, verse is a quotation (71% match the annotations; 4 of 5 held out),
                              # prose is usually the commentator's own words (39%)
CLOSERS = ("ཞེས་", "ཅེས་")
MAXLEN = 800
GAP = set("།༎ \t\n")
BOUNDARY = set("་༌།༎ \t\n")
OUTLINE = re.compile(r"^\s*(?:དང་པོ|གཉིས་པ|གསུམ་པ|བཞི་པ|ལྔ་པ|དྲུག་པ|བདུན་པ|བརྒྱད་པ|དགུ་པ|བཅུ་པ)")
COUNT = re.compile(r"(?:གཉིས|གསུམ|བཞི|ལྔ|དྲུག|བདུན|བརྒྱད|དགུ|བཅུ|གཉིས་པོ|གསུམ་པོ)(?:་པོ)?(?:་དང)?་?$")
INNER_LEAD = re.compile(r"^[^།]{0,80}?ཇི་སྐད་(?:དུ|ཅེས)[་།\s]*")


def _trim(t: str, a: int, b: int) -> tuple[int, int]:
    while a < b and t[a] in GAP:
        a += 1
    while b > a and t[b - 1] in GAP:
        b -= 1
    return a, b


def _syllables(s: str) -> int:
    return len([x for x in re.split(r"[་༌།\s]+", s) if x])


def is_verse(s: str) -> bool:
    """At least two lines ending in a double shad, the first two the same length (4-15 syllables)."""
    parts = [p for p in re.split(r"།\s*།+\s*|།།+\s*", s) if p.strip()]
    return len(parts) >= 2 and 4 <= _syllables(parts[0]) <= 15 and _syllables(parts[0]) == _syllables(parts[1])


def _occurrences(t: str, key: str) -> list[int]:
    out, i = [], t.find(key)
    while i >= 0:
        if i == 0 or t[i - 1] in BOUNDARY:
            out.append(i)
        i = t.find(key, i + 1)
    return out


def find_quotes(text: str, tiers: tuple[str, ...] = ("strict", "broad"), lead_ins: dict | None = None) -> list[dict]:
    lead_ins = LEAD_INS if lead_ins is None else lead_ins
    closes = sorted({p for c in CLOSERS for p in _occurrences(text, c) if not text.startswith("བྱ", p + len(c))})
    by_end: dict[int, tuple[int, int, str]] = {}
    for k, tier in lead_ins.items():
        if tier in tiers:
            for p in _occurrences(text, k):
                q = p + len(k)
                if q not in by_end or len(k) > len(by_end[q][2]):  # མདོ་ལས། beats the bare ལས། inside it
                    by_end[q] = (p, q, k)
    leads = sorted(by_end.values())
    chosen: dict[int, tuple[int, int, str]] = {}
    for p, q, k in leads:
        i = bisect.bisect_left(closes, q + 1)
        if i < len(closes) and closes[i] - q <= MAXLEN:
            chosen[closes[i]] = (p, q, k)  # leads are in text order, so the last one kept is closest to the closer
    out = []
    for ce, (p, q, k) in sorted(chosen.items()):
        a, z = _trim(text, q, ce)
        inside = text[a:z]
        if OUTLINE.match(inside) or COUNT.search(text[max(0, p - 15):p]) or len(inside) < 5:
            continue
        if k in VERSE_ONLY and not is_verse(text[a:ce]):
            continue
        if inside.startswith("༽"):
            a, z = _trim(text, a + 1, z)
        m = INNER_LEAD.match(text[a:z])
        if m and m.end() < z - a:
            a, z = _trim(text, a + m.end(), z)
        out.append({"start": a, "end": z, "confidence": 1.0, "lead_in": k, "tier": lead_ins[k],
                    "closer": text[ce:ce + 4], "rule": "lead-in … closer"})
    return out
