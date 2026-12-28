"""Clean OCR pages for BoFormater: drop each page's running header and page number, keep the printed lines.

  python3 clean_ocr_pages.py BOOK.txt --out BOOK.clean.txt [--first N] [--header "…" ...] [--flat-out BOOK.flat.txt]

BOOK.txt has one page per form feed (\\f), as OCR text extracts do. From page N on (counted from 0), a page's first
line is dropped when it is one of the --header lines, and its last line when it is only a page number (Tibetan or
Arabic digits). The kept lines are written one per line: the printed book's own line breaks, which
score_book_breaks.py uses as its answer key.

--flat-out also writes the text the layer models run on: Botok's normalize_corpus, then merge_lines, which removes
every line break (needs Botok: pip install git+https://github.com/WeBuddhist/Botok.git).
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

PAGE_NUMBER = re.compile(r"\s*[༠-༩0-9]+\s*")


def clean_pages(book: str, headers: list[str], first: int = 0) -> str:
    """The book's printed lines, without running headers and page numbers, one per line."""
    heads = {re.sub(r"\s+", " ", h).strip() for h in headers}
    out = []
    for page in book.split("\f")[first:]:
        lines = [line for line in page.split("\n") if line.strip()]
        if lines and re.sub(r"\s+", " ", lines[0]).strip() in heads:
            lines = lines[1:]
        if lines and PAGE_NUMBER.fullmatch(lines[-1]):
            lines = lines[:-1]
        out += lines
    return "\n".join(out) + "\n"


def flatten(text: str) -> str:
    """Botok's stage-1 normalisation: the text with no line breaks, as the flat models were trained on."""
    from botok.utils.corpus_normalization import merge_lines, normalize_corpus
    return merge_lines(normalize_corpus(text))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("book")
    ap.add_argument("--out", required=True)
    ap.add_argument("--first", type=int, default=0, help="first page to keep, counted from 0 (default 0)")
    ap.add_argument("--header", action="append", default=[], help="a running header line (repeat for each)")
    ap.add_argument("--flat-out", help="also write the Botok-normalised text with no line breaks")
    a = ap.parse_args(argv)
    clean = clean_pages(Path(a.book).read_text(encoding="utf-8"), a.header, a.first)
    Path(a.out).write_text(clean, encoding="utf-8")
    print(f"{a.out}: {clean.count(chr(10))} lines")
    if a.flat_out:
        flat = flatten(clean)
        Path(a.flat_out).write_text(flat, encoding="utf-8")
        print(f"{a.flat_out}: {len(flat)} characters, {flat.count(chr(10))} line breaks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
