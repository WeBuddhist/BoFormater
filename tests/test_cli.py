"""The boformater command and format_result."""
import json

from boformater import format_result
from boformater.cli import main

PROSE = "ཆོས་ཀྱི་གཏམ་འདི་ནི་བཤད་པ་ཡིན་ནོ། "
LINES = ["བྱང་ཆུབ་སེམས་ནི་རིན་ཆེན་མཆོག", "འགྲོ་བ་ཀུན་གྱི་དོན་དུ་བསྒོམ", "སེམས་ཅན་ཐམས་ཅད་བདེ་བར་ཤོག", "སྡུག་བསྔལ་ཀུན་ལས་གྲོལ་བར་ཤོག"]
VERSE = "། །".join(LINES) + "། །"
TEXT = PROSE + "སྤྱོད་འཇུག་ལས། " + VERSE + "ཞེས་གསུངས་སོ། །" + PROSE


def _run(tmp_path, layers):
    run = tmp_path / "run"
    (run / "output").mkdir(parents=True)
    (run / "preprocessed").mkdir()
    (run / "output" / "book.json").write_text(json.dumps({"text_length": len(TEXT), "layers": layers}), encoding="utf-8")
    (run / "preprocessed" / "book.json").write_text(json.dumps({"text": TEXT}), encoding="utf-8")
    return run


def test_format_result_finds_the_quotation_by_rule():
    plain, page, stats = format_result({"layers": {}}, TEXT)
    assert stats["quotation_verse"] == 1  # the rule found it; no model span was given
    assert "བྱང་ཆུབ་སེམས་ནི" in plain and 'class="rule"' in page
    _, _, stats = format_result({"layers": {}}, TEXT, rules=False)
    assert stats["quotation_verse"] == 0


def test_cli_formats_every_book_in_a_run(tmp_path):
    run = _run(tmp_path, {})
    assert main([str(run), "--out", str(tmp_path / "out")]) == 0
    assert (tmp_path / "out" / "book.formatted.txt").read_text(encoding="utf-8").count("\n") > 2
    assert (tmp_path / "out" / "book.formatted.html").exists()


def test_cli_single_book(tmp_path):
    run = _run(tmp_path, {})
    assert main(["--result", str(run / "output" / "book.json"), "--preprocessed", str(run / "preprocessed" / "book.json"),
                 "--out", str(tmp_path / "one"), "--name", "jewel"]) == 0
    assert (tmp_path / "one" / "jewel.formatted.html").exists()
