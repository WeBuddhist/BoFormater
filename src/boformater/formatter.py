"""Turn detected layer spans into a structurally formatted Tibetan text (BoFormater RFC #1, stage 3).

Input: a tibetan-detect result (<book>.json) and the text its offsets refer to
(preprocessed/<book>.json -> "text"). Existing line breaks are replaced by spaces
first (same length, so offsets stay valid): the layout comes only from the rules below.

Rules (from the RFC):
  title      top-level heading, break before and after, except a title followed by a quotative
             (ཞེས/ཅེས/ཤེས, "called"): it is named inside a sentence (e.g. a closing colophon), so it
             stays inline, styled as a title. Only if a "title" layer is in the result.
  chapter    section heading, break before and after
  chapter end  a text rule, not a model: a closing line (…ལེའུ་སྟེ་གཉིས་པའོ།།, "…the second chapter")
             is styled, followed by a break and a chapter divider, so the next chapter starts fresh.
             For books that mark chapters by closing lines rather than opening headings.
  sabche     outline entry on its own line (break before and after, as in the source), except an
             inline connector phrase (the span is not closed by a shad, so the sentence goes on)
  tsawa      always its own block; the stanza check only decides verse lines vs one unbroken block
  quotation  a verse of 3 or more lines is its own block, as tsawa. A prose quotation gets its own line
             (INLINE_QUOTE_OWN_LINE), styled as a quotation. A two-line verse the model marks is too short for the stanza
             check to trust, so the shad rules decide it (below). Before layout, a quotation span that swallowed its own closer (…ཅེས་
             གསུངས་སོ།) is cut just before the closer, and a span with confidence under 0.8 that no
             closer (ཞེས་ / ཅེས་) follows is dropped as a fragment.
  shad edges  a heading, title or verse ends at a shad, not inside a clause (SHAD_EDGES, shad_edge): a heading
             that ran a syllable or two past its shad is cut back, a title takes a following བཞུགས་སོ།, and a verse
             that stopped mid-clause runs on to its shad (and to a refrain line that ends right before ཞེས་ / ཅེས་).
  closing shads  a quotation or verse keeps the whole ། ། it ends with, so the next line never starts with a
             stray shad (KEEP_SHADS).
  rest       plain text
  two-line verse  the shad rules (shad_verse.py) find two-line verses from shads and syllable count.
             One that lies in plain text or inside an inline quotation becomes its own verse block (plain_verse,
             quotation_verse), so a couplet the book prints inside a paragraph is laid out as verse. SHAD_TWO_LINE.
             Their longer verses are used the same way (SHAD_LONG_VERSE): a verse the models missed is still laid out.
Overlaps between DIFFERENT layers: only one span survives. Quotation always beats tsawa and chapter always beats
sabche, whether model- or rule-made; for any other pair the higher confidence wins (a rule-made span counts as
1.0), then the PRIORITY order. Exact same-span clashes:
quotation > tsawa, chapter > sabche, otherwise higher confidence. Overlaps within the SAME layer nest (e.g. the
model's pieces inside a rule quotation): the outer span decides the layout, and a span crossing the edge of the
span it starts in is cut at that edge. Sabche nesting depth
is not modelled (no level model exists), so the outline is flat.

Stanza check: split the span into lines after each double shad. A line about twice the usual
length is split again at its single shads when every piece comes out the usual length (two verse
lines joined by a single shad). A stub line at either end (the model cut the span mid-line) is
left out of the check but still shown. Then: at least 2 lines, median line length 4..15
syllables, and at least 70% of lines within 1 syllable of the median. A span of 3 or more lines where
at least 60% end in a sentence-final particle (…པའོ། ། …བྱེད་དོ། །) is prose set off by double shads,
not verse, and fails the check. In a block that passes,
long irregular lines at its start or end (prose merged into the span) stay unbroken prose, and
the verse lines are indented under them.

Command line: `boformater --help`.
"""
from __future__ import annotations

import html
import re
import statistics
from dataclasses import dataclass, field

from .shad_verse import verse_blocks

PRIORITY = ("title", "chapter", "chapter_end", "sabche", "quotation", "tsawa")  # fallback when confidence ties
RANK = {name: i for i, name in enumerate(PRIORITY)}
CLASH = {frozenset(("quotation", "tsawa")): "quotation", frozenset(("chapter", "sabche")): "chapter"}
LINE_END = re.compile(r"(།\s*།+|།།+)\s*")  # double shad, with or without space
SINGLE_SHAD = re.compile(r"།(?!\s*།)\s*")
REFRAIN_LINES = True  # a refrain in a longer metre splits at ག + single shad and stays verse (not a prose edge)
VERSE_LINE_END = re.compile(r"(?:།\s*།+|ག\s*།)\s*$")  # a line that ends as a verse line does (། ། or ག །)
GA_SHAD = re.compile(r"(?<=ག)\s*།(?!\s*།)\s*")  # ག takes one shad where other letters take ། །: a verse line end
SHAD_RUN = re.compile(r"\s*།+")
QUOTATIVE = re.compile(r"\s*(?:ཞེས|ཅེས|ཤེས)་?")
CHAPTER_END = re.compile(r"ལེའུ་(?:སྟེ)?[་།\s]*[^།༈]{0,40}?(?:པ|བ|མ|པོ)འོ\s*།[།\s]*")
QUOTE_CLOSER = re.compile(r"(?:ཞེས|ཅེས)་(?!བྱ)")  # ཞེས་བྱ་ ("called …") names a term inside the quote
CLOSER_TAIL = 30          # how far before a quotation's end a swallowed closer may sit
MIN_QUOTE_CONFIDENCE = 0.8  # below this, a quotation with no closer after it is a fragment
SHAD = "།"
MIN_QUOTE_BLOCK_LINES = 3  # a quotation verse shorter than this stays inline (unless the shad rules find it)
INLINE_QUOTE_OWN_LINE = True  # a prose (inline) quotation starts and ends a line
SHAD_TWO_LINE = True  # lay out the two-line verses the shad rules find in plain text and inline quotations
SHAD_LONG_VERSE = True  # ... and their longer verses too, where no model marked a verse (fills in what the models miss)
SHAD_OPTS = {"min_block_lines": 2, "min_run_double": 2, "source_lead_is_prose": True, "single_runs": False,
             "all_final_is_prose": True}  # the shad rule settings scored on Jewel (score_all_breaks.SHAD_PAGE)
PROSE_ENDING_SHARE = 0.6  # 3+ lines with this share ending a sentence (…པའོ། ། …སོ། །) are prose, not verse
TSHEG_SYLLABLE = re.compile(r"[^་\s།༎]+")
SYLLABLE_EDGE = set("་༌།༎༏༐༑༔༴༄༅༆༇༈")
SNAP_LIMIT = 12  # how far an edge may move to reach a syllable boundary
SHAD_EDGES = True  # a heading or verse ends at a shad, not inside a clause (shad_edge)
HEADING_TAIL = re.compile(r"[།༎]([^།༎]{1,15})$")  # a few letters a heading took past its last shad
TITLE_TAIL = re.compile(r"\s*བཞུགས་(?:སོ|པ)[་\s]*[།༎][།༎\s]*")  # "…is contained here", the end of a title line
KEEP_SHADS = True  # a quotation or verse keeps the whole ། ། it ends with (no stray shad on the next line)
VERSE_REACH = 80  # how far a verse end may move forward to reach its shad
BLOCK_KINDS = ("title", "chapter", "quotation_block", "tsawa_block", "tsawa_verse", "quotation_verse", "plain_verse")


@dataclass
class Span:
    label: str
    start: int
    end: int
    conf: float | None
    children: list = field(default_factory=list)
    rule: bool = False  # made by a text rule (chapter end, rule-found quotation), not a model


def syllables(line: str) -> int:
    return len([s for s in re.split(r"[་\s།༎]+", line) if s])


def _strip(t: str, a: int, b: int) -> tuple[int, int]:
    while a < b and t[a].isspace():
        a += 1
    while b > a and t[b - 1].isspace():
        b -= 1
    return a, b


def _skip_space(text: str, i: int) -> int:
    while i < len(text) and text[i].isspace():
        i += 1
    return i


def _line_ranges(seg: str) -> list[tuple[int, int]]:
    cuts, pos = [], 0
    for m in LINE_END.finditer(seg):
        cuts.append((pos, m.end()))
        pos = m.end()
    cuts.append((pos, len(seg)))
    return [(a, b) for a, b in (_strip(seg, a, b) for a, b in cuts) if b > a]


def _verse_ranges(seg: str) -> list[tuple[int, int]]:
    ranges = _line_ranges(seg)
    if len(ranges) < 2:
        return ranges
    counts = [syllables(seg[a:b]) for a, b in ranges]
    med = statistics.median(counts)
    out = []
    for (a, b), c in zip(ranges, counts):
        if med >= 4 and c >= 2 * med - 1:
            cuts = [a] + [m.end() for m in SINGLE_SHAD.finditer(seg, a, b) if m.end() < b] + [b]
            parts = [(x, y) for x, y in (_strip(seg, x, y) for x, y in zip(cuts, cuts[1:])) if y > x]
            if len(parts) > 1 and all(abs(syllables(seg[x:y]) - med) <= 1 for x, y in parts):
                out += parts
                continue
            # a refrain in a longer metre than the stanza (two 13-syllable lines under 9-syllable verse): split
            # where ག takes its single shad, if the pieces are as long as each other
            cuts = [a] + ([m.end() for m in GA_SHAD.finditer(seg, a, b) if m.end() < b] if REFRAIN_LINES else []) + [b]
            parts = [(x, y) for x, y in (_strip(seg, x, y) for x, y in zip(cuts, cuts[1:])) if y > x]
            n = [syllables(seg[x:y]) for x, y in parts]
            if len(parts) > 1 and min(n) >= 4 and max(n) - min(n) <= 1:
                out += parts
                continue
        out.append((a, b))
    return out


def split_lines(span_text: str) -> list[str]:
    return [span_text[a:b] for a, b in _verse_ranges(span_text)]


def is_stanza(span_text: str) -> tuple[bool, list[str]]:
    lines = split_lines(span_text)
    if len(lines) < 2:
        return False, lines
    core = [syllables(x) for x in lines]
    med = statistics.median(core)
    if len(core) >= 3 and core[-1] < med - 1:
        core = core[:-1]
    if len(core) >= 3 and core[0] < med - 1:
        core = core[1:]
    med = statistics.median(core)
    while len(core) >= 3 and core[0] > med + 1:  # prose merged in front of the verse (shown as prose)
        core = core[1:]
    while len(core) >= 3 and core[-1] > med + 1:  # ... or after it
        core = core[:-1]
    med = statistics.median(core)
    close = sum(1 for c in core if abs(c - med) <= 1) / len(core)
    if len(lines) >= 3 and sum(map(ends_sentence, lines)) / len(lines) >= PROSE_ENDING_SHARE:
        return False, lines  # prose sentences that happen to be set off by ། ། (…པའོ། ། …སོ། །)
    return (4 <= med <= 15 and close >= 0.7), lines


def ends_sentence(line: str) -> bool:
    """True when the line's last syllable is a sentence-final particle: …པའོ, or a doubled consonant
    plus o (བྱེད་དོ, ཡིན་ནོ, ཤེས་རབ་བོ, ཁྲིམས་སོ). Prose ends this way; verse lines rarely do."""
    syl = TSHEG_SYLLABLE.findall(line)
    if not syl:
        return False
    last = syl[-1]
    if len(last) > 2 and last.endswith("འོ"):
        return True
    return len(syl) >= 2 and len(last) == 2 and last[1] == "ོ" and syl[-2][-1] == last[0]


def _clash_winner(a: Span, b: Span) -> Span:
    w = CLASH.get(frozenset((a.label, b.label)))
    if w:
        return a if a.label == w else b
    if a.conf is not None and b.conf is not None and a.conf != b.conf:
        return a if a.conf > b.conf else b
    return a if RANK[a.label] <= RANK[b.label] else b


def _edge(c: str) -> bool:
    return c in SYLLABLE_EDGE or c.isspace()


def _overlap_winner(a: Span, b: Span) -> Span:
    """Two overlapping spans of different layers: CLASH pairs (quotation > tsawa, chapter > sabche) always, else the
    higher confidence (rule-made = 1.0), ties by _clash_winner."""
    w = CLASH.get(frozenset((a.label, b.label)))
    if w:
        return a if a.label == w else b
    ca = 1.0 if a.conf is None or a.rule else a.conf
    cb = 1.0 if b.conf is None or b.rule else b.conf
    if ca != cb:
        return a if ca > cb else b
    return _clash_winner(a, b)


def drop_overlaps(spans: list[Span]) -> list[Span]:
    """Keep one span wherever spans of different layers overlap (see _overlap_winner)."""
    order = sorted(spans, key=lambda x: (x.start, -x.end))
    dead: set[int] = set()
    for i, a in enumerate(order):
        if id(a) in dead:
            continue
        for b in order[i + 1:]:
            if b.start >= a.end:
                break
            if id(b) in dead or b.label == a.label:
                continue
            loser = b if _overlap_winner(a, b) is a else a
            dead.add(id(loser))
            if loser is a:
                break
    return [x for x in spans if id(x) not in dead]


def snap_to_syllables(text: str, s: int, e: int) -> tuple[int, int]:
    """Widen [s, e) so it never cuts a syllable (e.g. a span starting at the ླ of བླ)."""
    for _ in range(SNAP_LIMIT):
        if s <= 0 or _edge(text[s - 1]) or _edge(text[s]):
            break
        s -= 1
    for _ in range(SNAP_LIMIT):
        if e >= len(text) or _edge(text[e]) or _edge(text[e - 1]):
            break
        e += 1
    return s, e


def _shad_run_end(text: str, j: int) -> int:
    """End of the shads (and spaces between them) that start at j, without trailing space."""
    m = re.compile(r"[།༎](?:\s*[།༎])*").match(text, j)
    return m.end() if m else j


def _keep_shads(text: str, e: int) -> int:
    """A span that ends inside or right before a run of shads (། །) ends after the whole run, so the next line
    does not start with a stray shad (KEEP_SHADS)."""
    j = e
    while j < len(text) and text[j].isspace():
        j += 1
    if j < len(text) and text[j] in "།༎":
        return _shad_run_end(text, j)
    if e > 0 and text[e - 1] in "།༎":  # ends on a shad: take the rest of its run
        return _shad_run_end(text, e - 1)
    return e


def shad_edge(text: str, label: str, s: int, e: int) -> int:
    """Move a span's end to a shad when the model stopped inside a clause (SHAD_EDGES).

    chapter, title: a heading that runs one or two syllables past its last shad (Botok removes the space after
        the shad, so the model reads on into the next sentence) is cut back to the shad. A title that stops just
        before བཞུགས་སོ། ("is contained here") takes it, as the title line does.
    tsawa, quotation, when already verse (2+ verse-line ends inside: prose tsawa or a prose quotation may end
        without a shad): a verse that ends inside a clause runs on to the next shad, and to one more clause if that
        clause is the last one before ཞེས་ / ཅེས་ (a refrain of two lines). A quotation that ends right before its
        closer is left alone: it ends at the closer, not at a shad.
    """
    seg = text[s:e]
    if label in ("chapter", "title"):
        m = HEADING_TAIL.search(seg)
        if m and m.start() > 0 and syllables(m.group(1)) <= 2:
            e = s + m.start() + 1
        if label == "title":
            t = TITLE_TAIL.match(text, e)
            if t:
                e = _strip(text, e, t.end())[1]
        return e
    is_verse = label in ("tsawa", "quotation") and len(LINE_END.findall(seg)) >= 2  # prose may end without a shad
    if is_verse and not re.search(r"[།༎]\s*$", seg) and not _closer_follows(text, e):
        j = text.find("།", e, e + VERSE_REACH)
        if j < 0:
            return e
        e2 = _shad_run_end(text, j)
        if not _closer_follows(text, e2):
            k = text.find("།", e2, e2 + VERSE_REACH)
            if k >= 0 and _closer_follows(text, _shad_run_end(text, k)):
                e2 = _shad_run_end(text, k)
        return e2
    return e


def chapter_end_spans(text: str) -> list[dict]:
    return [dict(zip(("start", "end"), _strip(text, m.start(), m.end())), confidence=1.0)
            for m in CHAPTER_END.finditer(text)]


def _closer_follows(text: str, e: int) -> bool:
    j = e
    while j < len(text) and (text[j] in "།༎" or text[j].isspace()):
        j += 1
    return bool(QUOTE_CLOSER.match(text, j))


def clean_quotations(text: str, spans: list[dict]) -> list[dict]:
    """Cut a quotation that swallowed its closer just before it; drop low-confidence fragments."""
    out = []
    for sp in spans:
        s, e = max(0, sp["start"]), min(len(text), sp["end"])
        last = None
        if not _closer_follows(text, e):  # a span that already ends at a closer keeps any ཞེས inside its last line
            for m in QUOTE_CLOSER.finditer(text, max(s, e - CLOSER_TAIL), e):
                if m.start() == 0 or _edge(text[m.start() - 1]):
                    last = m
        if last and last.start() - s >= 10 and not re.search(r"།\s*།", text[last.start():e]):
            e = last.start()
        if (sp.get("confidence") if sp.get("confidence") is not None else 1.0) < MIN_QUOTE_CONFIDENCE \
                and not _closer_follows(text, e):
            continue
        out.append({**sp, "start": s, "end": e})
    return out


def _roots(text: str, layers: dict) -> list[Span]:
    layers = {**layers, "chapter_end": chapter_end_spans(text)}
    if layers.get("quotation"):
        layers["quotation"] = clean_quotations(text, layers["quotation"])
    best: dict[tuple[int, int], Span] = {}
    for name in PRIORITY:
        for sp in layers.get(name, []):
            s, e = max(0, sp["start"]), min(len(text), sp["end"])
            if e <= s:
                continue
            s, e = snap_to_syllables(text, s, e)
            if SHAD_EDGES:
                e = shad_edge(text, name, s, e)
            new = Span(name, s, e, sp.get("confidence"), rule=name == "chapter_end" or sp.get("source") == "rule")
            best[(s, e)] = _clash_winner(best[(s, e)], new) if (s, e) in best else new
    for sp in best.values():
        if sp.label == "sabche":  # the model stops before the closing shad; keep the shad with the entry
            m = SHAD_RUN.match(text, sp.end)
            if m:
                sp.end = m.end()
        elif KEEP_SHADS and sp.label in ("quotation", "tsawa"):  # …ན། ། : the model stops after the first shad
            sp.end = _keep_shads(text, sp.end)
    roots: list[Span] = []
    stack: list[Span] = []
    for sp in sorted(drop_overlaps(list(best.values())), key=lambda x: (x.start, -x.end, RANK[x.label])):
        while stack and sp.start >= stack[-1].end:
            stack.pop()
        if stack and sp.end > stack[-1].end:
            sp.end = stack[-1].end
        (stack[-1].children if stack else roots).append(sp)
        stack.append(sp)
    return roots


def _top(text: str, layers: dict) -> list[tuple[str | None, int, int, Span | None]]:
    out, pos = [], 0
    for r in _roots(text, layers):
        if r.start > pos:
            out.append((None, pos, r.start, None))
        out.append((r.label, r.start, r.end, r))
        pos = r.end
    if pos < len(text):
        out.append((None, pos, len(text), None))
    return out


def segments(text: str, layers: dict) -> list[tuple[str | None, int, int]]:
    """Top-level spans and the plain text between them; nested spans stay inside their parent."""
    return [(lab, s, e) for lab, s, e, _ in _top(text, layers)]


def _count_nested(node: Span) -> int:
    return sum(1 + _count_nested(c) for c in node.children)


def format_text(text: str, layers: dict):
    """Return blocks (kind, [(start, end) per output line], node) and counters."""
    stats = {k: 0 for k in ("title", "title_inline", "chapter", "chapter_end", "sabche", "sabche_inline", "tsawa_verse",
                            "tsawa_block", "quotation_verse", "quotation_block", "quotation_inline", "plain_verse",
                            "nested")}
    blocks = []
    for lab, s, e, node in _top(text, layers):
        a, b = _strip(text, s, e)
        if b <= a:
            continue
        ranges = [(a, b)]
        if lab is None:
            kind = "plain"
        elif lab == "title":
            kind = "title_inline" if QUOTATIVE.match(text, b) else "title"
        elif lab in ("chapter", "chapter_end"):
            kind = lab
        elif lab == "sabche":
            kind = "sabche" if text[a:b].endswith(SHAD) else "sabche_inline"
        elif is_stanza(text[a:b])[0] and (lab != "quotation" or len(_verse_ranges(text[a:b])) >= MIN_QUOTE_BLOCK_LINES):
            kind = lab + "_verse"
            ranges = [(a + x, a + y) for x, y in _verse_ranges(text[a:b])]
        elif lab == "quotation":
            kind = "quotation_inline"
        else:
            kind = lab + "_block"
        if node:
            stats[kind] += 1
            stats["nested"] += _count_nested(node)
        blocks.append((kind, ranges, node))
    if SHAD_TWO_LINE:
        blocks = _two_line_verse(text, blocks, stats)
    return blocks, stats


def _shad_two_line(text: str) -> list[list[tuple[int, int]]]:
    """The two-line verses the shad rules find: each a pair of (start, end) line ranges."""
    return [lines for lines in verse_blocks(text, **SHAD_OPTS) if len(lines) == 2 or SHAD_LONG_VERSE]


def _two_line_verse(text: str, blocks, stats):
    """Cut each shad-rule two-line verse out of the plain text or inline quotation it lies in, as a verse block.

    A quotation span stops before its closing shads, while the verse line ends after them, so a verse may run on
    into the next plain or inline block by shads and spaces only: it then takes them from that block.
    """
    verses = [[_strip(text, s, e) for s, e in v] for v in _shad_two_line(text)]  # line ends past the shad, no space
    soft = lambda a, b: not text[a:b].strip("།༎ ")
    inline = ("plain", "quotation_inline")
    blocks, out = list(blocks), []
    for i, (kind, ranges, node) in enumerate(blocks):
        if kind not in inline:
            out.append((kind, ranges, node))
            continue
        a, b = ranges[0][0], ranges[-1][1]
        nxt = blocks[i + 1] if i + 1 < len(blocks) and blocks[i + 1][0] in inline else None
        limit = nxt[1][-1][1] if nxt else b
        inside = [v for v in verses if a <= v[0][0] < b and (v[-1][1] <= b or (v[-1][1] <= limit and soft(b, v[-1][1])))]
        if not inside:
            out.append((kind, ranges, node))
            continue
        pos = a
        for v in inside:
            x, y = _strip(text, pos, v[0][0])
            if y > x:
                out.append((kind, [(x, y)], node))
            vkind = "quotation_verse" if kind == "quotation_inline" else "plain_verse"
            out.append((vkind, v, node))
            stats[vkind] += 1
            pos = v[-1][1]
        if pos > b:  # the verse took the next block's leading shads
            x, y = _strip(text, pos, limit)
            blocks[i + 1] = (nxt[0], [(x, y)], nxt[2]) if y > x else (nxt[0], [(limit, limit)], nxt[2])
        else:
            x, y = _strip(text, pos, b)
            if y > x:
                out.append((kind, [(x, y)], node))
    return [blk for blk in out if blk[1][-1][1] > blk[1][0][0]]


def prose_edges(text: str, ranges: list[tuple[int, int]]) -> set[int]:
    """Indices of the long irregular lines at the start or end of a verse block (e.g. a prose quote
    the model merged with a verse quote): shown as unbroken prose, not as verse lines."""
    counts = [syllables(text[a:b]) for a, b in ranges]
    med = statistics.median(counts)
    prose, i, j = set(), 0, len(counts) - 1
    while i < j - 1 and counts[i] > med + 1:
        prose.add(i)
        i += 1
    while j > i + 1 and counts[j] > med + 1:
        prose.add(j)
        j -= 1
    # a refrain is verse in a longer metre, not prose: 2+ long lines of the same length that each end a verse line
    for run in (sorted(x for x in prose if x < i), sorted(x for x in prose if x > j)) if REFRAIN_LINES else ():
        n = [counts[x] for x in run]
        if len(run) >= 2 and max(n) - min(n) <= 1 and all(VERSE_LINE_END.search(text[ranges[x][0]:ranges[x][1]])
                                                          for x in run):
            prose -= set(run)
    return prose


def break_positions(text: str, layers: dict) -> list[tuple[int, str]]:
    """Where format_text starts a new line: (index of the first character of the new line, kind).

    kinds: title, chapter, sabche, block_edge (before/after a verse or quotation block),
    verse_internal (between the lines of a verse block).
    """
    out = []
    blocks, _ = format_text(text, layers)
    for kind, ranges, _node in blocks:
        after = _skip_space(text, ranges[-1][1])
        if kind in ("title", "chapter", "sabche"):
            out += [(ranges[0][0], kind), (after, kind)]
        elif kind == "chapter_end":
            out.append((after, kind))
        elif kind == "quotation_inline" and INLINE_QUOTE_OWN_LINE:
            out += [(ranges[0][0], "quote_edge"), (after, "quote_edge")]
        elif kind in BLOCK_KINDS:
            out += [(ranges[0][0], "block_edge"), (after, "block_edge")]
            out += [(a, "verse_internal") for a, _ in ranges[1:]]
    return [(p, k) for p, k in out if 0 < p < len(text)]


def to_plain(text: str, blocks) -> str:
    out, prev_end = [], None
    for kind, ranges, _node in blocks:
        first = text[ranges[0][0]:ranges[0][1]]
        # a space between two inline pieces only where the source had whitespace
        sep = " " if out and not out[-1].endswith("\n") and prev_end < ranges[0][0] else ""
        prev_end = ranges[-1][1]
        if kind == "title":
            out.append("\n\n# " + first + "\n\n")
        elif kind == "chapter":
            out.append("\n\n## " + first + "\n\n")
        elif kind == "sabche":
            out.append("\n" + first + "\n")
        elif kind == "chapter_end":
            out.append(sep + first + "\n\n")
        elif kind.endswith("_verse"):
            prose = prose_edges(text, ranges)
            out.append("\n\n" + "\n".join(("" if i in prose else "  ") + text[a:b]
                                          for i, (a, b) in enumerate(ranges)) + "\n\n")
        elif kind == "quotation_block":
            out.append("\n\n> " + first + "\n\n")
        elif kind == "tsawa_block":
            out.append("\n\n  " + first + "\n\n")
        elif kind == "quotation_inline" and INLINE_QUOTE_OWN_LINE:
            out.append("\n" + first + "\n")
        else:
            out.append(sep + first)
    joined = re.sub(r"[ \t]+\n", "\n", "".join(out))
    return re.sub(r"\n{3,}", "\n\n", joined).strip() + "\n"


CSS = """
:root{--bg:#fbf8f1;--fg:#1d1b17;--mut:#7a7366;--tsawa:#1f5fbf;--quo:#7a3fb0;--sab:#a05a00;--line:#e3dccd}
@media (prefers-color-scheme:dark){:root{--bg:#171512;--fg:#ece6d8;--mut:#9a927f;--tsawa:#7fb0ff;--quo:#c79bff;--sab:#e9a64a;--line:#2f2b24}}
body{background:var(--bg);color:var(--fg);font:20px/2 "Noto Serif Tibetan","Jomolhari",serif;max-width:46rem;margin:0 auto;padding:1.5rem 16px 4rem}
.meta{font:14px/1.5 system-ui,sans-serif;color:var(--mut)}
h1{font-size:1.9em;text-align:center;margin:1.5em 0 1em}
h2{font-size:1.5em;border-bottom:1px solid var(--line);margin:2.2em 0 .8em}
.sabche,.m-sabche{color:var(--sab);font-weight:600}
.sabche-inline{color:var(--sab)}
.verse,.qblock{margin:1.2em 0;padding-left:1em;border-left:4px solid var(--tsawa)}
.verse.quotation,.qblock{border-left-color:var(--quo)}
.verse.plain{border-left-color:var(--line)}
.qblock{margin-left:0;margin-right:0}
.verse.mixed>.vline{padding-left:1.5em}
.chapter-end{font-weight:600}
hr.chapter-sep{border:0;border-top:1px dashed var(--line);margin:1.6em 0}
.vprose{margin:.15em 0 .45em}
.m-tsawa{color:var(--tsawa)}
.m-quotation,.quotation-inline{color:var(--quo)}
.rule{text-decoration:underline dashed;text-decoration-thickness:2px;text-underline-offset:.35em}
.m-chapter,.m-title,.title-inline{font-weight:600}
.legend span{margin-right:1em}
"""


def _marked(text: str, a: int, b: int, node: Span | None) -> str:
    """Escape text[a:b], wrapping spans nested inside node in their own colour."""
    esc = html.escape
    if node is None or not node.children:
        return esc(text[a:b])
    lab: list[str | None] = [None] * (b - a)

    def paint(n: Span):
        for i in range(max(a, n.start), min(b, n.end)):
            lab[i - a] = n.label + (" rule" if n.rule else "")
        for c in n.children:
            paint(c)

    for c in node.children:
        paint(c)
    out, i = [], 0
    while i < len(lab):
        j = i
        while j < len(lab) and lab[j] == lab[i]:
            j += 1
        piece = esc(text[a + i:a + j])
        out.append(f'<span class="m-{lab[i]}">{piece}</span>' if lab[i] else piece)
        i = j
    return "".join(out)


def to_html(text: str, blocks, stats, title) -> str:
    esc = html.escape
    body, para = [], []

    def flush():
        if para:
            parts = [para[0][2]]  # (start, end, html): a space only where the source had whitespace
            parts += [(" " if pe < s else "") + h for (_, pe, _), (s, _, h) in zip(para, para[1:])]
            body.append("<p>" + "".join(parts) + "</p>")
            para.clear()

    for kind, ranges, node in blocks:
        a, b = ranges[0]
        inner = _marked(text, a, b, node)
        if node is not None and node.rule:
            inner = f'<span class="rule">{inner}</span>'

        def inline(h: str):
            para.append((a, b, h))
        if kind == "title":
            flush(); body.append(f"<h1>{inner}</h1>")
        elif kind == "chapter":
            flush(); body.append(f"<h2>{inner}</h2>")
        elif kind == "sabche":
            flush(); body.append(f'<div class="sabche">{inner}</div>')
        elif kind == "chapter_end":
            inline(f'<span class="chapter-end">{inner}</span>'); flush()
            body.append('<hr class="chapter-sep">')
        elif kind.endswith("_verse"):
            flush()
            cls = "quotation" if kind.startswith("quotation") else "plain" if kind == "plain_verse" else "tsawa"
            prose = prose_edges(text, ranges)
            mark = (lambda h: f'<span class="rule">{h}</span>') if node is not None and node.rule else (lambda h: h)
            lines = "".join(f'<div class="{"vprose" if i in prose else "vline"}">{mark(_marked(text, x, y, node))}</div>'
                            for i, (x, y) in enumerate(ranges))
            mixed = " mixed" if prose else ""
            body.append(f'<div class="verse {cls}{mixed}">{lines}</div>')
        elif kind == "quotation_block":
            flush(); body.append(f'<blockquote class="qblock">{inner}</blockquote>')
        elif kind == "sabche_inline":
            inline(f'<span class="sabche-inline">{inner}</span>')
        elif kind == "title_inline":
            inline(f'<span class="title-inline">{inner}</span>')
        elif kind == "quotation_inline" and INLINE_QUOTE_OWN_LINE:
            flush(); body.append(f'<p class="quotation-inline">{inner}</p>')
        elif kind == "quotation_inline":
            inline(f'<span class="quotation-inline">{inner}</span>')
        elif kind == "tsawa_block":
            flush(); body.append(f'<div class="verse tsawa"><div>{inner}</div></div>')
        else:
            inline(inner)
    flush()
    meta = " · ".join(f"{k.replace('_', ' ')} {v}" for k, v in stats.items())
    legend = ('<p class="legend meta"><span style="color:var(--tsawa)">tsawa</span>'
              '<span style="color:var(--quo)">quotation</span>'
              '<span style="color:var(--sab)">sabche</span></p>')
    return (f'<!doctype html><html lang="bo"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{esc(title)}</title><style>{CSS}</style></head><body>'
            f'<p class="meta"><b>{esc(title)}</b></p><p class="meta">{esc(meta)}</p>{legend}'
            + "\n".join(body) + "</body></html>")
