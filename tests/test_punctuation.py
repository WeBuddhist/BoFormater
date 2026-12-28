"""Botok's punctuation on the formatted pages."""
import json
import re

import pytest

from boformater import format_result
from boformater.cli import main

pytest.importorskip("botok")
UNIT = re.compile("[\u0f20-\u0f33\u0f40-\u0fbc]+")
LINES = ["བྱང་ཆུབ་སེམས་ནི་རིན་ཆེན་མཆོག", "འགྲོ་བ་ཀུན་གྱི་དོན་དུ་བསྒོམ་", "སེམས་ཅན་ཐམས་ཅད་བདེ་བར་ཤོག", "སྡུག་བསྔལ་ཀུན་ལས་གྲོལ་བར་ཤོག"]
JOINED = "དཔེ་ཆར་བལྟ་རྒྱུ་གལ་ཆེན་པོ་རེད།དེ་རིང་འདིར་བླ་མ་ཕེབས་འདུག་པས།ཁྱེད་རང་ཚོས་གསན་དགོས། "
TEXT = JOINED + "སྤྱོད་འཇུག་ལས།" + "། །".join(LINES) + "། །ཞེས་གསུངས་སོ།། །།" + JOINED


def test_a_shad_from_a_joined_line_gets_its_space():
    plain, page, _ = format_result({"layers": {}}, TEXT)
    for out in (plain, re.sub("<[^>]+>", "", page)):
        assert "རེད། དེ་རིང་" in out and "འདུག་པས། ཁྱེད་" in out
        assert not re.search(r"(?<=[^\s།])།(?=[ཀ-ྼ])", out)


def test_layout_and_syllables_stay_the_same():
    old, _, before = format_result({"layers": {}}, TEXT, punctuation=False)
    new, _, after = format_result({"layers": {}}, TEXT)
    assert before == after and before["quotation_verse"] == 1
    assert [UNIT.findall(x) for x in old.split("\n")] == [UNIT.findall(x) for x in new.split("\n")]


def test_nested_spans_move_with_the_text():
    s = TEXT.index("བླ་མ")
    layers = {"sabche": [{"start": 0, "end": TEXT.index("ཁྱེད་"), "confidence": 0.9},
                         {"start": s, "end": s + len("བླ་མ"), "confidence": 0.9}]}
    _, page, _ = format_result({"layers": layers}, TEXT, rules=False)
    assert '<span class="m-sabche">བླ་མ</span>' in page


def test_keep_punctuation(tmp_path):
    (tmp_path / "r.json").write_text(json.dumps({"layers": {}}), encoding="utf-8")
    (tmp_path / "p.json").write_text(json.dumps({"text": TEXT}), encoding="utf-8")
    args = ["--result", str(tmp_path / "r.json"), "--preprocessed", str(tmp_path / "p.json"), "--out", str(tmp_path)]
    main(args + ["--name", "a"])
    main(args + ["--name", "b", "--keep-punctuation"])
    assert "རེད། དེ་རིང་" in (tmp_path / "a.formatted.txt").read_text(encoding="utf-8")
    assert "རེད།དེ་རིང་" in (tmp_path / "b.formatted.txt").read_text(encoding="utf-8")
