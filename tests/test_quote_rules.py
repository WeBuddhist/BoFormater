"""Rule-based quotation finder (src/boformater/quote_rules.py)."""
from boformater.quote_rules import find_quotes


def test_quotation_rules():
    prose = "ཆོས་ཀྱི་གཏམ་འདི་ནི་བཤད་པ་ཡིན་ནོ། "
    verse = "བྱང་ཆུབ་སེམས་ནི་རིན་ཆེན་མཆོག །འགྲོ་བ་ཀུན་གྱི་དོན་དུ་བསྒོམ། །"


    def one(text, **kw):
        hits = find_quotes(text, **kw)
        assert len(hits) == 1, hits
        return hits[0], text[hits[0]["start"]:hits[0]["end"]]


    # 1. a named sutra: the quote is exactly what lies between lead-in and closer, specific lead-in recorded
    h, q = one(prose + "དཀོན་མཆོག་སྤྲིན་གྱི་མདོ་ལས། " + verse + "ཞེས་གསུངས་སོ། །" + prose)
    assert q == verse.rstrip("། ").rstrip() or q.startswith("བྱང་ཆུབ") and q.endswith("བསྒོམ"), q
    assert h["lead_in"] == "མདོ་ལས།" and h["tier"] == "strict" and h["confidence"] == 1.0

    # 2. ཞེས་བྱ་ ("called …") inside the quote is skipped; the quote runs to the real closer
    inner = "བྱང་ཆུབ་སེམས་ཞེས་བྱ་བ་ནི་སེམས་ཀྱི་མཆོག་ཡིན་པས་བསྒོམ་པར་བྱའོ། །"
    h, q = one(prose + "སྤྱོད་འཇུག་ལས། " + inner + "ཞེས་གསུངས་སོ། །" + prose)
    assert "ཞེས་བྱ་བ" in q and q.endswith("བྱའོ"), q

    # 3. outline division ("of the two, the first") is not a quotation
    assert find_quotes(prose + "དེ་ལ་གཉིས་ལས། དང་པོ་ནི་སེམས་བསྐྱེད་པའི་ཚུལ་བཤད་པ་ཡིན་ཏེ། ཞེས་པའོ། །") == []

    # 4. a counting word right before ལས། is not a quotation lead-in
    assert find_quotes(prose + "རྣམ་པ་བརྒྱད་ལས། སེམས་ཅན་ཐམས་ཅད་ཀྱི་དོན་དུ་བསྒོམ་པ་ཡིན་པ། ཞེས་སོ། །") == []

    # 5. a speaker phrase ending in ཇི་སྐད་དུ། at the start of the inside is cut off
    h, q = one(prose + "ཞུས་པའི་མདོ་ལས། བཅོམ་ལྡན་འདས་ཀྱིས་ཇི་སྐད་དུ། " + verse + "ཞེས་གསུངས་སོ། །")
    assert q.startswith("བྱང་ཆུབ"), q

    # 6. the lead-in closest to the closer wins over an earlier ordinary ལས
    h, q = one(prose + "འདི་ནི་རྒྱ་གར་ལས། དར་བའི་ཚུལ་ཡིན་ཏེ། རྒྱུད་ལས། " + verse + "ཅེས་སོ། །")
    assert q.startswith("བྱང་ཆུབ") and h["lead_in"] == "རྒྱུད་ལས།", (q, h)

    # 7. tiers: strict-only drops the bare ལས།
    t7 = prose + "སློབ་དཔོན་གྱི་གསུང་ལས། " + verse + "ཞེས་སོ། །"
    assert find_quotes(t7, tiers=("strict",)) == [] and len(find_quotes(t7)) == 1

    # 8. too short to be a quotation
    assert find_quotes(prose + "མདོ་ལས། ཆོས། ཞེས་སོ། །") == []

    # 9. "also from <work>" (ལས་ཀྱང་།) opens a quotation, closed by ཞེས་དང་།
    ex = ("མདོ་མྱ་ངན་ལས་འདས་ཆུང་ལས་ཀྱང་། སེམས་ཅན་ཐམས་ཅད་ནི་དེ་བཞིན་གཤེགས་པའི་སྙིང་པོ་ཅན་ཡིན་ནོ། །ཞེས་དང་། ")
    h, q = one(prose + ex + prose, tiers=("strict",))
    assert h["lead_in"] == "ལས་ཀྱང་།" and q.startswith("སེམས་ཅན") and q.endswith("ཅན་ཡིན་ནོ"), (h, q)

    # 10. "likewise" (དེ་ལྟར་ཡང་།) opens a quotation only when verse follows
    v2 = "མི་ལུས་གཙང་མའི་རྟ་བཞོན་ནས། །འཁོར་བའི་སྡུག་བསྔལ་འཕྲང་ལས་བྲོས། །"
    h, q = one(prose + "།དེ་ལྟར་ཡང་། " + v2 + "ཞེས་གསུངས་སོ། །" + prose, tiers=("strict",))
    assert h["lead_in"] == "དེ་ལྟར་ཡང་།" and q.startswith("མི་ལུས") and q.endswith("ལས་བྲོས"), (h, q)
    assert find_quotes(prose + "།དེ་ལྟར་ཡང་། སེམས་ཅན་ཐམས་ཅད་ཀྱི་དོན་དུ་བྱང་ཆུབ་ཏུ་སེམས་བསྐྱེད་པར་བྱའོ་ཞེས་བཤད་དོ། །", tiers=("strict",)) == []
