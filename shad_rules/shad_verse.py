"""Verse vs. prose separation from shads and meter alone: no model.

Implements the shad rules proposal (README.md in this folder) on normalised text with no line breaks:

1. Split the text into units, each ending in a shad group:
     single  །        clause break in prose, or a verse line in a metrical run
     double  ། །  །།  end of a verse line, or of a prose sentence with a final particle
     quad    །། །།    end of a major topic or chapter: a hard block terminator
   ཀ་ག་ཤ་གསུམ: a single shad after an unstacked ཀ, ག or ཤ (with or without a vowel) counts as a double shad.
2. Count syllables for meter: one per tsheg unit, but འུ (ལེའུ, བེའུ) counts 2; merged particles
   (དེའི, པའོ, …) count 1.
3. A verse block is a run of consecutive units with the same syllable count (4..21), with at least
   MIN_RUN_DOUBLE units ending in a double (or quad) shad, or at least 4 lines with the last ending in a
   double/quad. A quad shad ends the block.
4. Guards: a unit starting with a head mark (༄༅ ༈) or ending a chapter (ལེའུ … སྟེ། །) is never verse; a unit
   starting with ཞེས / ཅེས is a trailing quotative wrapper (prose); a leading wrapper (ཇི་སྐད་དུ) at the start
   of the first unit is not counted and stays prose. A two-line run whose lines both end in a final particle
   (རྫོགས་ཚིག) is terminated prose, not verse (FINAL_PAIR_IS_PROSE).

5. Sections: a quadruple shad (།། །།) is always a hard section break, in prose as well as verse.

verse_blocks(text) -> list of blocks, each a list of (start, end) line ranges.
break_positions(text) -> [(index, kind)] with kind block_edge or verse_internal (as the formatter reports them),
or section (after a །། །།).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SHAD_GROUP = re.compile(r"[།༎](?:\s*[།༎])*")
TSHEG_SPLIT = re.compile(r"[་༌\s]+")
VOWELS = "ིེོུ"
KAGASHA = "ཀགཤ"
FINAL_PARTICLES = ("གོ", "ངོ", "དོ", "ནོ", "བོ", "མོ", "འོ", "རོ", "ལོ", "སོ", "ཏོ")
HEAD_MARKS = ("༄", "༅", "༈")
CHAPTER_CLOSE = re.compile(r"ལེའུ་.{0,40}?སྟེ\s*$")
TRAILING_WRAPPER = re.compile(r"^(?:ཞེས|ཅེས|ཤེས)་")
LEADING_WRAPPER = re.compile(r"ཇི་སྐད་དུ་?\s*")
SOURCE_LEAD = re.compile(r"(?:ལས|ནས)་?$")

SETTINGS = {
    "min_syl": 4, "max_syl": 21,
    "min_run_double": 2,         # double-shad lines a run needs
    "tolerance": 0,              # syllable difference allowed between the lines of one run
    "final_pair_is_prose": True,
    "source_lead_is_prose": False,  # a single-shad unit ending in ལས (…ལས།: "from <source>") is a lead-in, not verse
    "single_runs": True,         # accept runs of single-shad lines closed by one double shad (lines 1-3 ། , line 4 ། །)
    "all_final_is_prose": False,  # a run whose every line ends in a final particle is terminated prose
    "final_ao_flex": True,       # a line ending in a merged …འོ (སྐྱེའོ) may count one more syllable: at a line end it
                                 # fills a beat of the meter
    "quad_section_break": True,  # every །། །། is a hard section break, in prose too (in our test book, all are chapter ends)
    "min_block_lines": 2,        # layout: a verse with fewer lines stays inside the paragraph (the book and
                                 # BoFormater run 2-line verse inline: set 3 to match them)
}

# SETTINGS follow the proposal as written; RECOMMENDED adds the three prose guards, which scored best in our tests
RECOMMENDED = {"source_lead_is_prose": True, "single_runs": False, "all_final_is_prose": True}


@dataclass
class Unit:
    start: int   # first character of the unit's text
    end: int     # end of the unit's text (before the shad group)
    after: int   # past the shad group and the spaces after it: where the next line starts
    kind: str    # "single", "double", "quad"
    text: str


def syllable_count(s: str) -> int:
    n = 0
    for syl in TSHEG_SPLIT.split(s.strip()):
        if syl:
            n += 2 if len(syl) > 2 and "འུ" in syl[1:] else 1
    return n


def _kagasha(s: str) -> bool:
    s = s.rstrip().rstrip("་")
    while s and s[-1] in VOWELS:
        s = s[:-1]
    return bool(s) and s[-1] in KAGASHA


def ends_final_particle(s: str) -> bool:
    syl = [x for x in TSHEG_SPLIT.split(s.strip()) if x]
    if not syl:
        return False
    last = syl[-1]
    if len(last) > 2 and last.endswith("འོ"):
        return True
    return len(syl) >= 2 and last in FINAL_PARTICLES


def units(text: str) -> list[Unit]:
    out, pos = [], 0
    for m in SHAD_GROUP.finditer(text):
        a = pos
        while a < m.start() and text[a].isspace():
            a += 1
        body = text[a:m.start()]
        shads = m.group().count("།") + m.group().count("༎")
        kind = "quad" if shads >= 4 else "double" if shads >= 2 else "single"
        if kind == "single" and _kagasha(body):
            kind = "double"  # ཀ་ག་ཤ་གསུམ: the letter's stroke stands for the first shad
        after = m.end()
        while after < len(text) and text[after].isspace():
            after += 1
        if body.strip():
            out.append(Unit(a, m.start(), after, kind, body))
        pos = m.end()
    return out


def _barred(u: Unit, o: dict) -> bool:
    t = u.text.strip()
    if o["source_lead_is_prose"] and u.kind == "single" and SOURCE_LEAD.search(t):
        return True
    return t.startswith(HEAD_MARKS) or bool(CHAPTER_CLOSE.search(t)) or bool(TRAILING_WRAPPER.match(t))


def _lead(u: Unit) -> int:
    """Where the verse line starts inside the unit: after a leading quotative wrapper, if any."""
    m = LEADING_WRAPPER.match(u.text)
    return m.end() if m else 0


def _count(u: Unit, first: bool) -> int:
    return syllable_count(u.text[_lead(u):] if first else u.text)


def _merged_ao(u: Unit) -> bool:
    syl = [x for x in TSHEG_SPLIT.split(u.text.strip()) if x]
    return bool(syl) and len(syl[-1]) > 2 and syl[-1].endswith("འོ")


def _fits(u: Unit, n: int, o: dict) -> bool:
    return abs(_count(u, False) - n) <= o["tolerance"]


def _ao_closes(u: Unit, n: int, run: list[Unit], o: dict) -> bool:
    """The stanza's last line, ending in a merged …འོ that fills the last beat: one syllable short, closed by a
    double shad, after at least two double-shad lines of the run."""
    return (o["final_ao_flex"] and u.kind != "single" and _merged_ao(u)
            and abs(_count(u, False) + 1 - n) <= o["tolerance"] and sum(x.kind != "single" for x in run) >= 2)


def verse_blocks(text: str, **opts) -> list[list[tuple[int, int]]]:
    o = {**SETTINGS, **opts}
    us = units(text)
    runs: list[tuple[int, int]] = []  # [i, j) unit index ranges
    i = 0
    while i < len(us):
        n = _count(us[i], True)
        if _barred(us[i], o) or not o["min_syl"] <= n <= o["max_syl"]:
            i += 1
            continue
        j = i + 1
        while j < len(us) and us[j - 1].kind != "quad" and not _barred(us[j], o) and _fits(us[j], n, o):
            j += 1
        if j < len(us) and us[j - 1].kind != "quad" and not _barred(us[j], o) and _ao_closes(us[j], n, us[i:j], o):
            j += 1  # the run ends on this line
        while j - i > 2 and us[j - 1].kind == "single":  # a run ends on a verse-line end
            j -= 1
        run = us[i:j]
        doubles = sum(u.kind != "single" for u in run)
        ok = len(run) >= 2 and (doubles >= o["min_run_double"]
                                or (o["single_runs"] and len(run) >= 4 and run[-1].kind != "single"))
        if ok and o["final_pair_is_prose"] and len(run) == 2 and all(ends_final_particle(u.text) for u in run):
            ok = False
        if ok and o["all_final_is_prose"] and all(ends_final_particle(u.text) for u in run):
            ok = False
        if ok:
            runs.append((i, j))
            i = j
        else:
            i += 1
    blocks: list[list[tuple[int, int]]] = []
    last_end = -1
    for i, j in runs:  # adjacent runs (the meter changes inside a block) form one block
        lines = [(us[k].start + (_lead(us[k]) if k == i else 0), us[k].after) for k in range(i, j)]
        if blocks and i == last_end:
            blocks[-1] += lines
        else:
            blocks.append(lines)
        last_end = j
    return [b for b in blocks if len(b) >= o["min_block_lines"]]


def break_positions(text: str, **opts) -> list[tuple[int, str]]:
    out = []
    for lines in verse_blocks(text, **opts):
        out.append((lines[0][0], "block_edge"))
        out += [(a, "verse_internal") for a, _ in lines[1:]]
        out.append((lines[-1][1], "block_edge"))
    if {**SETTINGS, **opts}["quad_section_break"]:
        have = {p for p, _ in out}
        out += [(u.after, "section") for u in units(text) if u.kind == "quad" and u.after not in have]
    return sorted((p, k) for p, k in out if 0 < p < len(text))
