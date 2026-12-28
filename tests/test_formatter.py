"""Formatter rules (src/boformater/formatter.py): one check per numbered rule."""
from boformater import formatter as format_rfc
from boformater.formatter import break_positions, format_text, segments, to_html, to_plain


def test_formatter_rules():
    def sp(s, e, c=0.9):
        return {"start": s, "end": e, "confidence": c}

    def kinds(text, layers):
        return [k for k, _, _ in format_text(text, layers)[0]]

    prose = "ཆོས་ཀྱི་གཏམ་འདི་ནི་བཤད་པ་ཡིན་ནོ། "
    quote_prose = "སངས་རྒྱས་ཀྱིས་གསུངས་པ་ལྟར་སེམས་ཅན་ཐམས་ཅད་བདེ་བར་གྱུར་ཅིག "
    text = prose + quote_prose + prose
    qs, qe = len(prose), len(prose) + len(quote_prose)

    # 1. prose quotation -> its own line, styled as a quotation; with INLINE_QUOTE_OWN_LINE off, inside the paragraph
    k = kinds(text, {"quotation": [sp(qs, qe)]})
    assert k == ["plain", "quotation_inline", "plain"], k
    assert [k for _, k in break_positions(text, {"quotation": [sp(qs, qe)]})] == ["quote_edge", "quote_edge"]
    assert to_plain(text, format_text(text, {"quotation": [sp(qs, qe)]})[0]).strip().count("\n") == 2
    format_rfc.INLINE_QUOTE_OWN_LINE = False
    assert break_positions(text, {"quotation": [sp(qs, qe)]}) == []
    assert "\n" not in to_plain(text, format_text(text, {"quotation": [sp(qs, qe)]})[0]).strip()
    format_rfc.INLINE_QUOTE_OWN_LINE = True
    assert 'class="quotation-inline"' in to_html(text, format_text(text, {"quotation": [sp(qs, qe)]})[0], {}, "t")

    # 2. verse quotation -> verse lines
    line = "བྱང་ཆུབ་སེམས་ནི་རིན་ཆེན་མཆོག "
    verse = "། །".join([line.strip()] * 4) + "། །"
    t2 = prose + verse + " " + prose
    vs, ve = len(prose), len(prose) + len(verse)
    fb, _ = format_text(t2, {"quotation": [sp(vs, ve)]})
    assert fb[1][0] == "quotation_verse" and len(fb[1][1]) >= 2, fb[1]

    # 3. non-verse tsawa is still its own block, never inline
    assert kinds(text, {"tsawa": [sp(qs, qe)]}) == ["plain", "tsawa_block", "plain"]
    bp = break_positions(text, {"tsawa": [sp(qs, qe)]})
    assert [k for _, k in bp] == ["block_edge", "block_edge"], bp

    # 4. exact clash: quotation beats tsawa even with lower confidence
    k = kinds(text, {"tsawa": [sp(qs, qe, 0.99)], "quotation": [sp(qs, qe, 0.85)]})
    assert k[1] == "quotation_inline", k

    # 4b. a two-line verse: the shad rules lay it out, as a quotation verse inside a quotation and as plain verse
    # outside any span; with SHAD_TWO_LINE off, a two-line verse quotation stays inline. As tsawa it is always a verse block
    two = "། །".join([line.strip()] * 2) + "། །"
    t2b = prose + two + " " + prose
    s2, e2 = len(prose), len(prose) + len(two)
    assert kinds(t2b, {"quotation": [sp(s2, e2)]}) == ["plain", "quotation_verse", "plain"], kinds(t2b, {"quotation": [sp(s2, e2)]})
    assert [k for _, k in break_positions(t2b, {"quotation": [sp(s2, e2)]})] == ["block_edge", "block_edge", "verse_internal"]
    assert kinds(t2b, {}) == ["plain", "plain_verse", "plain"], kinds(t2b, {})
    assert 'class="verse plain"' in to_html(t2b, format_text(t2b, {})[0], {}, "t")
    assert to_plain(t2b, format_text(t2b, {})[0]).count("\n") >= 3
    assert kinds(t2b, {"tsawa": [sp(s2, e2)]})[1] == "tsawa_verse"
    assert kinds(text, {}) == ["plain"]  # prose with no verse is left alone
    format_rfc.SHAD_TWO_LINE = False
    assert kinds(t2b, {"quotation": [sp(s2, e2)]})[1] == "quotation_inline"
    assert [k for _, k in break_positions(t2b, {"quotation": [sp(s2, e2)]})] == ["quote_edge", "quote_edge"]
    format_rfc.SHAD_TWO_LINE = True

    # 5. different layers overlapping: only the higher-confidence span survives, nothing nested
    inner = (qs + 5, qs + 20)
    blocks, stats = format_text(text, {"tsawa": [sp(qs, qe, 0.6)], "quotation": [sp(*inner, 0.95)]})
    assert [b[0] for b in blocks] == ["plain", "quotation_inline", "plain"], blocks
    assert stats["nested"] == 0 and blocks[1][2].children == []
    # quotation beats tsawa even when the tsawa is more confident, and a rule tsawa (1.0) too
    blocks, stats = format_text(text, {"tsawa": [sp(qs, qe, 0.95)], "quotation": [sp(*inner, 0.85)]})
    assert [b[0] for b in blocks] == ["plain", "quotation_inline", "plain"] and stats["nested"] == 0, blocks
    rt = {"start": qs, "end": qe, "confidence": 1.0, "source": "rule"}
    blocks, _ = format_text(text, {"tsawa": [rt], "quotation": [sp(*inner, 0.85)]})
    assert not any(b[0].startswith("tsawa") for b in blocks), blocks
    # other pairs still go by confidence: a confident sabche beats a weak title
    blocks, _ = format_text(text, {"sabche": [sp(qs, qe, 0.95)], "title": [sp(*inner, 0.6)]})
    assert not any(b[0].startswith("title") for b in blocks), blocks

    # 6. a crossing span of another layer is dropped too; on a tie quotation beats tsawa
    blocks, _ = format_text(text, {"tsawa": [sp(qs, qe, 0.9)], "quotation": [sp(qs + 5, qe + 10, 0.9)]})
    assert [b[0] for b in blocks][1] == "quotation_inline" and not any(b[0] == "tsawa_block" for b in blocks), blocks

    # 6b. the same layer still nests: a model piece inside a rule quotation stays inside it
    rq = {"start": qs, "end": qe, "confidence": 1.0, "source": "rule"}
    blocks, stats = format_text(text, {"quotation": [rq, sp(qs + 5, qs + 20, 0.9)]})
    assert [b[0] for b in blocks] == ["plain", "quotation_inline", "plain"] and stats["nested"] == 1, (blocks, stats)

    # 7. sabche: on its own line, break before and after
    sab = "གཉིས་པ་ལ་གསུམ་སྟེ"
    t3 = prose + sab + "། " + prose
    ss = len(prose)
    bp = break_positions(t3, {"sabche": [sp(ss, ss + len(sab))]})
    assert [k for _, k in bp] == ["sabche", "sabche"] and bp[0][0] == ss and bp[1][0] > ss, bp
    assert '<div class="sabche">' in to_html(t3, format_text(t3, {"sabche": [sp(ss, ss + len(sab))]})[0], {}, "t")
    # inline connector (no closing shad) -> no break
    t4 = prose + sab + " " + prose
    assert break_positions(t4, {"sabche": [sp(ss, ss + len(sab))]}) == []

    # 8. title -> heading with breaks
    assert kinds(text, {"title": [sp(qs, qe)]})[1] == "title"
    assert "\n\n# " in to_plain(text, format_text(text, {"title": [sp(qs, qe)]})[0])

    # 9. chapter beats sabche on exact clash
    assert kinds(t3, {"chapter": [sp(ss, ss + len(sab), 0.1)], "sabche": [sp(ss, ss + len(sab), 0.99)]})[1] == "chapter"

    # 10. title followed by a quotative ("called") stays inline, no breaks
    ttl = "ཐར་པ་རིན་པོ་ཆེའི་རྒྱན་"
    t5 = prose + ttl + "ཞེས་བྱ་བ། " + prose
    ts = len(prose)
    lay = {"title": [sp(ts, ts + len(ttl))]}
    assert kinds(t5, lay)[1] == "title_inline", kinds(t5, lay)
    assert break_positions(t5, lay) == []
    assert 'class="title-inline"' in to_html(t5, format_text(t5, lay)[0], {}, "t")
    t6 = prose + ttl + " " + prose  # standalone -> heading
    assert kinds(t6, {"title": [sp(ts, ts + len(ttl))]})[1] == "title"

    from boformater.formatter import is_stanza, split_lines

    # 11. two verse lines joined by a single shad are split back apart
    joined = ("རྒྱུ་དང་རྟེན་དང་རྐྱེན་དང་ནི། །ཐབས་དང་འབྲས་བུ་ཕྲིན་ལས་ཏེ། །"
              "བླ་མེད་བྱང་ཆུབ་སྤྱི་སྡོམ་དྲུག།བློ་ལྡན་རྣམས་ཀྱིས་ཤེས་པར་བྱ། །")
    ok, lines = is_stanza(joined)
    assert ok and len(lines) == 4, lines

    # 12. a span cut off mid-line (stub last line) still counts as verse; the stub stays its own line
    cut = "གཤིན་རྗེའི་ཕོ་ཉས་ཟིན་པ་ལ། །གཉེན་གྱིས་ཅི་ཕན་བཤེས་ཅི་ཕན། །བསོད"
    ok, lines = is_stanza(cut)
    assert ok and len(lines) == 3 and lines[-1] == "བསོད", lines

    # 13. prose with single shads (no double shad) is never split or called verse
    prose_q = "ཆོས་ཀྱི་གཏམ་འདི་ནི་བཤད་པ་ཡིན། དེ་ལྟར་སེམས་ཅན་ཐམས་ཅད་ལ་ཕན་པ་ཡིན། དེ་ནས་རྒྱས་པར་བཤད་པར་བྱའོ།"
    ok, lines = is_stanza(prose_q)
    assert not ok and len(lines) == 1, lines

    # 14. a prose quote merged with a verse quote: prose head stays unbroken prose, verse lines indented
    from boformater.formatter import prose_edges
    head = "དད་པ་གང་ཞེ་ན། ལས་དང་། འབྲས་བུ་དང་། བདེན་པ་དང་། དཀོན་མཆོག་ལ་མངོན་པར་ཡིད་ཆེས་པ་དང་། འདོད་པ་དང་། སེམས་དང་བའོ་ཞེས་གསུངས་སོ། །"
    mixed = head + "ཡང་རིན་ཆེན་ཕྲེང་བ་ལས། འདུན་དང་ཞེ་སྡང་འཇིགས་པ་དང་། །རྨོངས་པས་གང་ཞིག་ཆོས་མི་འདའ། །དེ་ནི་དད་པ་ཅན་ཞེས་བྱ། །ངེས་པར་ལེགས་པའི་སྣོད་མཆོག་ཡིན། །"
    t7 = prose + mixed + " " + prose
    ms = len(prose)
    lay = {"quotation": [sp(ms, ms + len(mixed))]}
    blocks, _ = format_text(t7, lay)
    kind, ranges, _n = blocks[1]
    assert kind == "quotation_verse", kind
    assert prose_edges(t7, ranges) == {0}, [t7[a:b] for a, b in ranges]
    h = to_html(t7, blocks, {}, "t")
    assert 'class="verse quotation mixed"' in h and h.count('class="vprose"') == 1
    plain = to_plain(t7, blocks)
    assert ("\n" + head) in plain and "\n  འདུན་དང་ཞེ་སྡང" in plain, plain
    # a normal stanza has no prose edges
    assert prose_edges(joined, [(a, b) for a, b in format_rfc._verse_ranges(joined)]) == set()

    # 15. chapter-end rule: closing line found by pattern (incl. ordinal 1 "པོའོ" and a shad inside), break after
    closer2 = "རྒྱན་ལས། རྒྱུའི་ལེའུ་སྟེ་དང་པོའོ།། །།"
    closer21 = "བསྟན་པའི་ལེའུ་སྟེ། ཉི་ཤུ་རྩ་གཅིག་པའོ།། །།"
    t8 = prose + closer2 + "༈ " + prose + closer21 + " " + prose
    blocks, stats = format_text(t8, {})
    assert stats["chapter_end"] == 2, stats
    bp = break_positions(t8, {})
    assert [k for _, k in bp] == ["chapter_end", "chapter_end"], bp
    assert t8[bp[0][0]] == "༈", repr(t8[bp[0][0]:bp[0][0] + 5])
    assert to_html(t8, blocks, stats, "t").count('<hr class="chapter-sep">') == 2
    # a passing mention of a chapter in running prose is not a chapter end
    t9 = prose + "ལེའུ་དང་པོ་ལས་བཤད་པ་ལྟར་རོ། " + prose
    assert format_text(t9, {})[1]["chapter_end"] == 0

    # 16. a span starting inside a stacked letter (the ླ of བླ) is widened to the whole syllable
    lead = "སེམས་དཔའ་ཆེན་པོ་ནི་མྱུར་དུ་"
    q = "བླ་ན་མེད་པ་ཡང་དག་པར་རྫོགས་པར་འཚང་རྒྱའོ། །"
    t10 = lead + q + "ཞེས་གསུངས་སོ། །" + prose
    cut_at = len(lead) + 1  # model span starts at ླ, leaving བ behind
    blocks, _ = format_text(t10, {"quotation": [sp(cut_at, len(lead) + len(q))]})
    qb = [r for k, r, _ in blocks if k.startswith("quotation")][0]
    assert t10[qb[0][0]:].startswith("བླ་"), repr(t10[qb[0][0]:qb[0][0] + 6])
    assert not t10[:qb[0][0]].endswith("བ"), "the བ was left behind"

    # 17. no space is added between inline pieces that touch in the source
    t11 = prose + "བསྟེན་པའི་" + "ལེའུ་སྟེ་གསུམ་པའོ།། །།" + "༈ " + prose
    h = to_html(t11, format_text(t11, {})[0], {}, "t")
    assert "བསྟེན་པའི་<span" in h, h[h.find("བསྟེན"):h.find("བསྟེན") + 60]
    assert "བསྟེན་པའི་ལེའུ" in to_plain(t11, format_text(t11, {})[0])

    # 18. a quotation that swallowed its closer is cut just before it
    from boformater.formatter import clean_quotations
    qt = "སྦྱིན་པས་བསྡུས་ཀྱང་རྟེན་མ་ཡིན། །འགྲོ་བ་ཀུན་གྱི་དོན་དུ་བསྒོམ། །"
    t12 = prose + "མདོ་ལས། " + qt + "ཅེས་གསུངས་སོ། །" + prose
    qs12 = len(prose) + len("མདོ་ལས། ")
    q_end = t12.find("གསུངས་སོ") + len("གསུངས་སོ།")
    [c] = clean_quotations(t12, [sp(qs12, q_end, 1.0)])
    assert t12[c["start"]:c["end"]].rstrip("། ").endswith("བསྒོམ") and t12[c["end"]:].lstrip("། ").startswith("ཅེས་"), \
        t12[c["start"]:c["end"]]
    # a naming ཞེས་བྱ་ near the end is not a closer
    nm = "སེམས་ཀྱི་ངོ་བོ་ནི་འོད་གསལ་བ་ཞེས་བྱ་བ"
    t13 = prose + "མདོ་ལས། " + nm + "ཡིན། ཞེས་སོ། །"
    [c] = clean_quotations(t13, [sp(len(prose) + 9, len(prose) + 9 + len(nm) + 4, 1.0)])
    assert "ཞེས་བྱ་བ" in t13[c["start"]:c["end"]]

    # a quotation that already ends at its closer keeps a ཞེས inside its own last line
    inner_q = "དམྱལ་བར་གནས་པར་འགྱུར་ཞེས་ཐུབ་པས་གསུངས།"
    t14 = prose + "མདོ་ལས། " + inner_q + " །ཞེས་གསུངས་སོ། །"
    s14 = len(prose) + len("མདོ་ལས། ")
    [c] = clean_quotations(t14, [sp(s14, s14 + len(inner_q), 1.0)])
    assert c["end"] == s14 + len(inner_q), t14[c["start"]:c["end"]]

    # 19. a low-confidence span with no closer after it is dropped; a confident one, or one a closer follows, is kept
    frag = prose + "དེས་ན་ལྷ་དང་ཀླུ་ལ་སོགས་པ་འགྲོ་བ་གཞན། " + prose
    fs = len(prose)
    assert clean_quotations(frag, [sp(fs, fs + 20, 0.49)]) == []
    assert len(clean_quotations(frag, [sp(fs, fs + 20, 0.95)])) == 1
    assert len(clean_quotations(t12, [sp(qs12, t12.find("ཅེས་"), 0.5)])) == 1

    # 20. spans made by a rule (source "rule", or a chapter-end line) are marked as such in the HTML; model spans are not
    rq = {"start": qs, "end": qe, "confidence": 1.0, "source": "rule"}
    assert 'class="rule"' in to_html(text, format_text(text, {"quotation": [rq]})[0], {}, "t")
    assert 'class="rule"' not in to_html(text, format_text(text, {"quotation": [sp(qs, qe)]})[0], {}, "t")

    # 22. a rule-made verse block is underlined line by line
    rv = {"start": vs, "end": ve, "confidence": 1.0, "source": "rule"}
    assert to_html(t2, format_text(t2, {"tsawa": [rv]})[0], {}, "t").count('class="rule"') >= 2

    # 23. shad edges: a heading that ran past its shad is cut back; a title takes བཞུགས་སོ།; a verse that stopped
    #     mid-clause runs on to its shad, and through a refrain line that ends right before ཞེས་
    from boformater.formatter import shad_edge
    h = prose + "ག༽ལྷ་དྲན་པ།སྐྱིད་དུ་ཚོར་བ་བདེ་ཆེན་གྱི་གཞལ་ཡས་ན། །" + prose
    hs = len(prose); he = h.find("སྐྱིད་") + len("སྐྱིད་")
    assert h[hs:shad_edge(h, "chapter", hs, he)] == "ག༽ལྷ་དྲན་པ།"
    assert shad_edge(h, "chapter", hs, h.find("།", hs) + 1) == h.find("།", hs) + 1   # already at its shad: unchanged
    ti = "༄༅། །དབུ་མའི་ལྟ་ཁྲིད་མགུར་དབྱངས་བཞུགས་སོ། །ཀ༽བླ་མ་དྲན་པ།"
    ts, te = ti.find("དབུ"), ti.find("བཞུགས")
    assert ti[ts:shad_edge(ti, "title", ts, te)] == "དབུ་མའི་ལྟ་ཁྲིད་མགུར་དབྱངས་བཞུགས་སོ། །"
    st = ("སྣང་ཞིང་སྲིད་པ་ཤེས་བྱ་ཡི་དཀྱིལ་འཁོར་ན། །ཆོས་ཉིད་དོན་དམ་འོད་གསལ་གྱི་ནམ་མཁས་ཁྱབ། །"
          "རང་སེམས་རྒྱ་ཡན་དུ་མ་འཇོག་ཆོས་ཉིད་ཀྱི་ངང་དུ་ཞོག །དྲན་པ་བརྗེད་མེད་དུ་བྱས་ནས་ཆོས་ཉིད་ཀྱི་ངང་དུ་ཟུངས། །")
    v = prose + st + "ཞེས་གསུངས་པ་ནི། " + prose
    vs = len(prose)
    for cut in ("རྒྱ་ཡན", "དྲན་པ་བརྗེད"):  # the model stopped in the first or in the second refrain line
        ve = v.find(cut) + len(cut.split("་")[0]) + 1
        assert v[vs:shad_edge(v, "tsawa", vs, ve)] == st, v[vs:shad_edge(v, "tsawa", vs, ve)][-30:]
    qe = v.find("ཞེས་")
    assert shad_edge(v, "quotation", vs, qe) == qe   # ends right before its closer: left alone
    pq = prose + quote_prose + prose   # a prose quotation that ends without a shad is not extended
    assert shad_edge(pq, "quotation", len(prose), len(prose) + len(quote_prose.rstrip())) == len(prose) + len(quote_prose.rstrip())
    ve = v.find("རྒྱ་ཡན") + len("རྒྱ་")
    assert v[vs:shad_edge(v, "quotation", vs, ve)] == st   # a verse quotation is extended like tsawa
    ve = v.find("རྒྱ་ཡན") + len("རྒྱ་")
    format_rfc.SHAD_EDGES = False   # off switch: the model's edge stays
    assert any(r[-1][1] == ve for _, r, _ in format_text(v, {"tsawa": [sp(vs, ve)]})[0])
    format_rfc.SHAD_EDGES = True
    assert not any(r[-1][1] == ve for _, r, _ in format_text(v, {"tsawa": [sp(vs, ve)]})[0])

    # 24. a refrain in a longer metre is split where ག takes its single shad (ཞོག །), when its two halves match
    from boformater.formatter import split_lines
    ref = ("ཐབས་ཤེས་ཟུང་འཇུག་འགྱུར་མེད་ཀྱི་གདན་སྟེང་ན། །སྐྱབས་ཀུན་ངོ་བོ་དྲིན་ཅན་གྱི་བླ་མ་བཞུགས། །"
           "སྤངས་རྟོགས་རྫོགས་པའི་སངས་རྒྱས་ཤིག་དེ་ན་གདའ། །སྐྱོན་རྟོག་སྤངས་ནས་དག་སྣང་གིས་གསོལ་བ་ཐོབ། །"
           "རང་སེམས་རྒྱ་ཡན་དུ་མ་འཇོག་མོས་གུས་ཀྱི་ངང་དུ་ཞོག །དྲན་པ་བརྗེད་མེད་དུ་བྱས་ནས་མོས་གུས་ཀྱི་ངང་དུ་ཟུངས། །")
    ls = split_lines(ref)
    assert len(ls) == 6 and ls[4].endswith("ཞོག །") and ls[5].startswith("དྲན་པ"), ls
    uneven = ref.replace("དྲན་པ་བརྗེད་མེད་དུ་བྱས་ནས་མོས་གུས་ཀྱི་ངང་དུ་ཟུངས", "དྲན་པ་བརྗེད་མེད་དུ་ཟུངས")
    assert len(split_lines(uneven)) == 5   # halves of unequal length: not split (the line was not too long anyway)

    # 25. the two refrain lines are verse lines (shown indented), not a prose edge, though longer than the stanza
    from boformater.formatter import _verse_ranges
    assert prose_edges(ref, _verse_ranges(ref)) == set(), [ref[a:b] for a, b in _verse_ranges(ref)]

    format_rfc.REFRAIN_LINES = False   # off switch: the refrain stays one line, shown as a prose edge
    assert len(split_lines(ref)) == 5 and prose_edges(ref, _verse_ranges(ref)) == {4}
    format_rfc.REFRAIN_LINES = True

    # 27. a quotation or verse keeps the whole ། ། it ends with: the next line never starts with a stray shad
    q1 = "འཁོར་བ་མཐའ་མེད་སྡུག་བསྔལ་གྱི་བཙོན་ར་ན། །"
    ks = prose + "དེ་ནི། " + q1 + "ཞེས་པ་དེས་སྡུག་བསྔལ་དེ་ངོ་སྤྲོད་གནང་གི་ཡོད། " + prose
    qs = ks.find(q1); qe = qs + q1.find("།") + 1          # the model stops after the first shad
    plain_out = to_plain(ks, format_text(ks, {"quotation": [sp(qs, qe)]})[0])
    assert not any(l.lstrip().startswith("།") for l in plain_out.splitlines()), plain_out
    assert any(l.strip() == q1.strip() for l in plain_out.splitlines()), plain_out
    format_rfc.KEEP_SHADS = False   # off switch: the second shad starts the next line
    assert any(l.lstrip().startswith("།") for l in to_plain(ks, format_text(ks, {"quotation": [sp(qs, qe)]})[0]).splitlines())
    format_rfc.KEEP_SHADS = True

    # 29. a longer verse the models missed is laid out from the shad rules (SHAD_LONG_VERSE); switched off, only the
    #     shad rules' two-line verses are used and it stays prose
    root = ("འཁོར་བ་མཐའ་མེད་སྡུག་བསྔལ་གྱི་བཙོན་ར་ན། །བདེ་བས་ཕོངས་པའི་རིགས་དྲུག་གི་སེམས་ཅན་འཁྱམས། །"
            "དྲིན་ཅན་ཕ་མ་ཡིན་པ་ཤེས་ནས་ཀྱང་། །བདག་གིས་བསྒྲལ་བའི་སྙིང་རྗེ་ཆེན་པོ་སྐྱེད། །")
    lv = prose + "དེ་ནི། " + root + prose
    lk = [(k, len(r)) for k, r, _ in format_text(lv, {})[0]]
    assert ("plain_verse", 4) in lk, lk
    format_rfc.SHAD_LONG_VERSE = False
    assert all(k == "plain" for k, _, _ in format_text(lv, {})[0]), format_text(lv, {})[0]
    format_rfc.SHAD_LONG_VERSE = True
