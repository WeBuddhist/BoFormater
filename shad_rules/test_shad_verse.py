"""Unit tests for shad_verse.py."""
import shad_verse as V

VERSE = "བྱང་ཆུབ་སེམས་ནི་རིན་ཆེན་མཆོག །འགྲོ་བ་ཀུན་གྱི་དོན་དུ་བསྒོམ། །སེམས་ཅན་ཐམས་ཅད་བདེ་བར་ཤོག །" \
        "སྡུག་བསྔལ་ཀུན་ལས་གྲོལ་བར་ཤོག །"
PROSE = "ཆོས་ཀྱི་གཏམ་འདི་ནི་བཤད་པ་ཡིན་ནོ། །དེ་ནས་ཡང་གཞན་གྱི་དོན་དུ་བྱས་སོ། །"


def test_syllables():
    assert V.syllable_count("བྱང་ཆུབ་སེམས་ནི་རིན་ཆེན་མཆོག") == 7
    assert V.syllable_count("ལེའུ་དང་པོ") == 4  # འུ counts 2
    assert V.syllable_count("དེའི་དོན") == 2     # merged particle counts 1


def test_kagasha_single_shad_is_a_line_end():
    kinds = [u.kind for u in V.units(VERSE)]
    assert kinds == ["double"] * 4  # མཆོག ། and ཤོག ། count as double
    assert V.units("ཐུགས་ཀ །")[0].kind == "double" and V.units("གི །")[0].kind == "double"
    assert V.units("རྐ །")[0].kind == "single" and V.units("གྱ །")[0].kind == "single"  # stacked: no reduction


def test_verse_found_prose_not():
    text = PROSE + "ཇི་སྐད་དུ། " + VERSE + "ཞེས་གསུངས་སོ། །" + PROSE
    blocks = V.verse_blocks(text, min_block_lines=3)
    assert len(blocks) == 1 and len(blocks[0]) == 4
    assert text[blocks[0][0][0]:].startswith("བྱང་ཆུབ")  # the ཇི་སྐད་དུ wrapper stays prose
    assert V.verse_blocks(PROSE) == []                   # terminated prose pair is not verse


def test_quad_shad_ends_a_block():
    text = VERSE.replace("ཤོག །སྡུག", "ཤོག །། །།སྡུག")
    assert all(len(b) <= 3 for b in V.verse_blocks(text))


def test_quad_shad_is_a_section_break_in_prose():
    text = "ཆོས་ཀྱི་གཏམ་འདི་ནི་བཤད་པ་ཡིན་ནོ།། །།དེ་ནས་ཡང་གཞན་གྱི་དོན་དུ་བྱས་སོ། །"
    after = text.index("།། །།") + len("།། །།")
    assert (after, "section") in V.break_positions(text)
    assert (after, "section") not in V.break_positions(text, quad_section_break=False)


def test_stanza_final_line_ending_in_merged_ao_fills_the_beat():
    lines = ["རྒྱལ་དང་རྒྱལ་བའི་ཆོས་ལ་དད་འགྱུར་ཞིང་", "སངས་རྒྱས་སྲས་ཀྱི་སྤྱོད་ལ་དད་བྱེད་པ",
             "བྱང་ཆུབ་བླ་ན་མེད་ལ་དད་འགྱུར་ན", "སྐྱེས་བུ་ཆེན་པོ་རྣམས་ཀྱི་སེམས་སྐྱེའོ"]  # 9, 9, 9, 8 + འོ
    text = "། །".join(lines) + "། །ཞེས་གསུངས་སོ། །"
    assert [len(b) for b in V.verse_blocks(text)] == [4]
    assert [len(b) for b in V.verse_blocks(text, final_ao_flex=False)] == [3]
