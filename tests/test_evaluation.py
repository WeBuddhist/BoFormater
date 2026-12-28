"""The evaluation scripts (evaluation/): page cleaning and the book-break score."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluation"))
from clean_ocr_pages import clean_pages  # noqa: E402
from score_book_breaks import align, score_book  # noqa: E402

HEAD = "ཆོས་ཀྱི་དེབ།"


def test_clean_pages_drops_headers_and_page_numbers():
    book = (f"front matter\f{HEAD}\nལྡན་པའི་ཚིག་འདི།\nབཤད་པ་ཡིན།\n༡༢\n"
            f"\f{HEAD}\nགཞན་ཡང་།\n\n༡༣\n")
    assert clean_pages(book, [HEAD], first=1) == "ལྡན་པའི་ཚིག་འདི།\nབཤད་པ་ཡིན།\nགཞན་ཡང་།\n"


def test_align_maps_line_breaks_to_spaces():
    orig, new = "ཀ་ཁ།\nག་ང།\n", "ཀ་ཁ། ག་ང།"
    cum = align(orig, new)
    assert new[cum[orig.index("ག")]] == "ག" and cum[len(orig)] == len(new)


def test_score_book_counts_the_verse_breaks_put_back():
    prose_a = "ཆོས་ཀྱི་གཏམ་འདི་ནི་བཤད་པ་ཡིན་ཏེ་"  # a line that runs into the page edge (no shad): a wrap
    prose_b = "ད་ནི་ཚིགས་བཅད་འདི་ལྟར་གསུངས་སོ།"
    verse = ["ཆོས་ཀྱི་རྒྱལ་པོ་བཞུགས་སུ་གསོལ། །"] * 4
    after = "དེ་ལྟར་བཤད་ཟིན་ཏོ།"
    orig = "\n".join([prose_a, prose_b] + verse + [after]) + "\n"
    flat = " ".join([prose_a, prose_b] + verse + [after])
    vs = flat.index(verse[0]); ve = vs + len(" ".join(verse))
    r = score_book(orig, flat, {"tsawa": [{"start": vs, "end": ve, "confidence": 0.9}]})
    assert r["wraps"] == 1 and r["breaks_by_kind"] == {"verse block edge": 2, "verse line": 3}, r
    assert r["boformater"]["put_back"] == [5, 5] and r["boformater"]["right"] == [5, 5], r["boformater"]
