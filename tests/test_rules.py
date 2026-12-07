"""Adding rule quotations to a model run (src/boformater/rules.py)."""
from boformater.rules import add_rules


def test_rule_quotations_join_the_model():
    prose = "ཆོས་ཀྱི་གཏམ་འདི་ནི་བཤད་པ་ཡིན་ནོ། །དེ་ལ་གཉིས་ཏེ་དང་པོ་ནི་ཤིན་ཏུ་རིང་བའི་ཚིག་ཡིན་ནོ། །"
    v2 = "མི་ལུས་གཙང་མའི་རྟ་བཞོན་ནས། །འཁོར་བའི་སྡུག་བསྔལ་འཕྲང་ལས་བྲོས། །"
    t = prose + "།དེ་ལྟར་ཡང་། " + v2 + "ཞེས་གསུངས་སོ། །" + prose
    a = t.index("འཁོར་བའི"); z = t.index("ལས་བྲོས") + len("ལས་བྲོས")

    # 1. the model found only line 2: the rule quotation (lead-in to closer) is added around it
    out = add_rules(t, {"quotation": [{"start": a, "end": z, "confidence": 0.95}], "tsawa": []})
    r = [q for q in out["quotation"] if q.get("source") == "rule"]
    assert len(r) == 1 and t[r[0]["start"]:].startswith("མི་ལུས"), out

    # 2. the model found the whole quotation: no rule span is added
    s0 = t.index("མི་ལུས")
    out = add_rules(t, {"quotation": [{"start": s0, "end": z, "confidence": 0.95}], "tsawa": []})
    assert not any(q.get("source") == "rule" for q in out["quotation"]), out

    # 3. tsawa is left to the model
    out = add_rules(t, {"quotation": [], "tsawa": []})
    assert out["tsawa"] == []
