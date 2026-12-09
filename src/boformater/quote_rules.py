"""Rule-based quotation finder for flat Tibetan text (no line breaks needed).

A quotation is the text between a LEAD-IN ("<work> ལས།", "ཇི་སྐད་དུ།", "<person> ཞལ་ནས།" …) and the next
closer ཞེས་ / ཅེས་, or a bare གསུངས right after a shad (… ། །གསུངས, "he said"; not གསུངས་པའི་ or གསུངས་རབ). Rules, each from the analysis of 21,151 annotated quotations (train + benchmark):
  - closer ཞེས་བྱ་ / ཅེས་བྱ་ ("called …") names a term inside the quote, so it is skipped
  - each closer takes the lead-in CLOSEST to it (an earlier ལས is usually ordinary prose)
  - not a quotation: the inside starts with an outline word (དང་པོ, གཉིས་པ …), a counting word stands
    right before ལས། ("of the two, the first"), or the inside is shorter than 5 characters
  - a speaker phrase ending in ཇི་སྐད་དུ། at the start of the inside, or a stray ༽, is cut off
Each lead-in has a tier: "strict" lead-ins name a source (a sutra, a tantra, "as it is said", "also from <work>"
ལས་ཀྱང་།; "likewise" དེ་ལྟར་ཡང་། only before verse); "guarded" ones are common openers that are right only with
a guard (see GUARDS, from reading quote / non-quote examples in the train books): a bare <work> ལས།, a chained
ཞེས་དང་།, an ergative <person> ཀྱིས།, <teacher> ཞལ་ནས།; "broad" (པོས།) finds more but is less reliable. Offsets are character offsets into the
input, end exclusive. The non-breaking tsheg ༌ is read as ་, so ལས་ཀྱང༌། matches ལས་ཀྱང་།, and the terma mark ༔ and ༑ are read as ། (རྒྱུད་ལས༔ matches རྒྱུད་ལས།).

Scoring and rule building live in model_and_rules/quotation_rules/ (quote_rules.py dev | validation).
"""
from __future__ import annotations

import bisect
import json
import re
from collections import defaultdict
from pathlib import Path

LEAD_INS = {"ཇི་སྐད་དུ།": "strict", "ཇི་སྐད་དུ་ཡང་།": "strict", "མདོ་ལས།": "strict", "རྒྱུད་ལས།": "strict",
            "ལས་ཀྱང་།": "strict",  # "also from <work>": a quotation starts right after it 47% of the time (bare ལས།: 40%)
            "དེ་ལྟར་ཡང་།": "strict",  # "likewise": only when verse follows (see VERSE_ONLY)
            "ལས།": "guarded", "ཞལ་ནས།": "guarded", "ཀྱིས།": "guarded", "གྱིས།": "guarded", "གིས།": "guarded",
            "ཞེས་དང་།": "guarded", "ཅེས་དང་།": "guarded", "ཤེས་དང་།": "guarded",
            "ཞལ་ནས་ཀྱང་།": "guarded", "ཞལ་སྔ་ནས།": "guarded",
            "པོས།": "broad"}
_NAMED = Path(__file__).resolve().parent / "named_sources.json"  # named works/teachers/speakers, from model_and_rules/quotation_rules
if _NAMED.exists():
    for _src in json.loads(_NAMED.read_text(encoding="utf-8"))["sources"]:
        LEAD_INS.setdefault(_src["lead_in"], "strict")
VERSE_ONLY = {"དེ་ལྟར་ཡང་།"}  # after these, verse is a quotation (71% match the annotations; 4 of 5 held out),
                              # prose is usually the commentator's own words (39%)
CLOSERS = ("ཞེས་", "ཅེས་")
BARE_CLOSER = re.compile(r"(?<=[།༎])\s*[།༎]?\s*(གསུངས)(?!་(?:པའི|རབ))")  # "… ། །གསུངས" with no ཞེས་: 75% on a train quotation
MAXLEN = 800
GAP = set("།༎ \t\n")
BOUNDARY = set("་༌།༎ \t\n")
OUTLINE = re.compile(r"^\s*(?:དང་པོ|གཉིས་པ|གསུམ་པ|བཞི་པ|ལྔ་པ|དྲུག་པ|བདུན་པ|བརྒྱད་པ|དགུ་པ|བཅུ་པ)")
COUNT = re.compile(r"(?:གཉིས|གསུམ|བཞི|ལྔ|དྲུག|བདུན|བརྒྱད|དགུ|བཅུ|གཉིས་པོ|གསུམ་པོ)(?:་པོ)?(?:་དང)?་?$")
INNER_LEAD = re.compile(r"^[^།]{0,80}?ཇི་སྐད་(?:དུ|ཅེས)[་།\s]*")

# Guards for the "guarded" lead-ins. Reading their unmarked hits in the train books showed most are real quotations
# the annotators missed; the wrong ones are a verb or pronoun before ལས (ཡོད་པ་ལས་ "among", དེ་ལས།), an opener that
# ends a verse line (ཀྱིས། །: the middle of a verse), or a closer that introduces commentary (ཞེས་པའི་, ཞེས་པ་ལ།).
GUARDS = {"ལས།": "work", "ཞལ་ནས།": "teacher", "ཀྱིས།": "ergative", "གྱིས།": "ergative", "གིས།": "ergative",
          "ཞེས་དང་།": "chained", "ཅེས་དང་།": "chained", "ཤེས་དང་།": "chained",
          "ཞལ་ནས་ཀྱང་།": "ergative", "ཞལ་སྔ་ནས།": "ergative"}  # teacher phrases that are right before verse (91%, 79%)
NOT_A_WORK = {"དེ", "འདི", "དེ་ཉིད", "རྩ་བ", "འདྲ་བ", "དེ་དག", "འདི་དག", "གཞན", "ཕྱི་མ", "སྔ་མ", "དེ་རྣམས", "གོང་མ", "རྒྱུ",
              "ཚོགས", "ཕྱོགས", "འདྲ", "མཚུངས", "ཡོད་པ", "མེད་པ", "ཡིན་པ", "མིན་པ", "འགྱུར་བ", "བྱུང་བ", "གསལ་བ",
              "མཚུངས་པ", "ལྡན་པ", "ཆེ་བ", "བྱས་པ", "བྱེད་པ", "སྐྱེས་པ", "འབྱུང་བ", "གནས་པ"}
THAT_SAME = {"དེ", "དེ་ཉིད"}  # "from that (same) text": a quotation 76-84% of the time when verse follows
GOOD_CLOSER = re.compile(r"[།༎\s]*(?:(?:ཞེས|ཅེས|ཤེས)་(?:སོ|དང|གསུངས|བཀའ་སྩལ|བཤད|སྨྲས)|གསུངས(?!་(?:པའི|རབ)))")
BAD_CLOSER = re.compile(r"[།༎\s]*(?:ཞེས|ཅེས|ཤེས)་(?:པ་ལ|པའི|པ་ནི|པ་འདི|འབྱུང་བ་ལ|ཟེར|བརྗོད་པ|སྨྲ|འདོད)")
LINE_END = re.compile(r"\s*[།༎]\s*[།༎]")
OPENS_ITSELF = re.compile(r"^.{0,60}?(?:ལས|སུ|དུ|ར|ཀྱང|ནས|ཀྱིས|གྱིས|གིས)\s*[།༎]")


def _guard_ok(text: str, p: int, k: str, a: int, z: int) -> bool:
    kind, inside, right = GUARDS[k], text[a:z], text[z:z + 30]
    if BAD_CLOSER.match(right) or len(inside) > 400:
        return False
    if kind == "chained":  # a verse quotation chained after the last one, not one that opens with its own lead-in
        return is_verse(inside) and len(inside) >= 30 and not OPENS_ITSELF.match(inside)
    if LINE_END.match(text, p + len(k) - 1):  # the opener ends a verse line: the middle of a verse
        return False
    if kind == "work":  # before verse any closer but a commentary one will do; before prose a speech closer is needed
        syl = re.split(r"[་\s།༎]+", re.sub(r"[\s་]+$", "", text[max(0, p - 30):p]))
        verse = is_verse(inside)
        blocked = lambda w: w in NOT_A_WORK and not (verse and w in THAT_SAME)
        return not blocked(syl[-1]) and not blocked("་".join(syl[-2:])) and (verse or bool(GOOD_CLOSER.match(right)))
    if kind == "ergative":
        return is_verse(inside) and bool(GOOD_CLOSER.match(right))
    return bool(GOOD_CLOSER.match(right))  # teacher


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


def find_quotes(text: str, tiers: tuple[str, ...] = ("strict", "guarded", "broad"), lead_ins: dict | None = None) -> list[dict]:
    lead_ins = LEAD_INS if lead_ins is None else lead_ins
    text = text.replace("༌", "་")  # many books write the tsheg before a shad as ༌ (ཀྱང༌།); same length, offsets unchanged
    text = text.replace("༔", "།").replace("༑", "།")  # terma ༔ and ༑ end a phrase like a shad (རྒྱུད་ལས༔); same length
    closes = sorted({p for c in CLOSERS for p in _occurrences(text, c) if not text.startswith("བྱ", p + len(c))}
                    | {m.start(1) for m in BARE_CLOSER.finditer(text)})
    by_end: dict[int, tuple[int, int, str]] = {}
    for k, tier in lead_ins.items():
        if tier in tiers:
            for p in _occurrences(text, k):
                q = p + len(k)
                if q not in by_end or len(k) > len(by_end[q][2]):  # མདོ་ལས། beats the bare ལས། inside it
                    by_end[q] = (p, q, k)
    leads = sorted(by_end.values())
    chosen: dict[int, list[tuple[int, int, str]]] = defaultdict(list)
    for p, q, k in leads:
        i = bisect.bisect_left(closes, q + 1)
        if i < len(closes) and closes[i] - q <= MAXLEN:
            chosen[closes[i]].append((p, q, k))  # in text order: the last one is closest to the closer
    out = []
    for ce, cands in sorted(chosen.items()):
        for p, q, k in reversed(cands):  # the closest lead-in; a guarded one that fails its guard hands over to the next
            hit = _stretch(text, ce, p, q, k, lead_ins)
            if hit != "guard":
                if hit:
                    out.append(hit)
                break
    return out


def _stretch(text: str, ce: int, p: int, q: int, k: str, lead_ins: dict) -> dict | str | None:
    a, z = _trim(text, q, ce)
    inside = text[a:z]
    if OUTLINE.match(inside) or COUNT.search(text[max(0, p - 15):p]) or len(inside) < 5:
        return None
    if k in VERSE_ONLY and not is_verse(text[a:ce]):
        return None
    if inside.startswith("༽"):
        a, z = _trim(text, a + 1, z)
    m = INNER_LEAD.match(text[a:z])
    if m and m.end() < z - a:
        a, z = _trim(text, a + m.end(), z)
    if lead_ins[k] == "guarded" and not _guard_ok(text, p, k, a, z):
        return "guard"
    return {"start": a, "end": z, "confidence": 1.0, "lead_in": k, "tier": lead_ins[k],
            "closer": text[ce:ce + 4], "rule": "lead-in … closer"}
    return out
