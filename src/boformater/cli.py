"""Command line: format the output of tibetan-layer-detection-pipeline.

  boformater RUN_DIR --out OUT_DIR             every book in a detection run (RUN_DIR/output + RUN_DIR/preprocessed)
  boformater --result B.json --preprocessed P.json --out OUT_DIR    one book

Writes <book>.formatted.txt and <book>.formatted.html. Rule-found quotations are added unless --no-rules.
The pages get Botok's normalised punctuation (a space after each shad) unless --keep-punctuation.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, format_result


def _format_one(result_path: Path, pre_path: Path, out: Path, rules: bool, name: str | None = None,
                punctuation: bool = True) -> dict:
    result = json.loads(result_path.read_text(encoding="utf-8"))
    text = json.loads(pre_path.read_text(encoding="utf-8"))["text"]
    if "text_length" in result and len(text) != result["text_length"]:
        raise SystemExit(f"{pre_path}: text is {len(text)} characters, the result expects {result['text_length']}")
    name = name or result_path.stem
    plain, page, stats = format_result(result, text, rules=rules, title=name, punctuation=punctuation)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.formatted.txt").write_text(plain, encoding="utf-8")
    (out / f"{name}.formatted.html").write_text(page, encoding="utf-8")
    return stats


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="boformater", description="Format Tibetan text from detected layers.")
    ap.add_argument("run", nargs="?", type=Path, help="a tibetan-detect output folder (output/ + preprocessed/)")
    ap.add_argument("--result", type=Path, help="one book's detection result (.json)")
    ap.add_argument("--preprocessed", type=Path, help="that book's preprocessed text (.json with a 'text' field)")
    ap.add_argument("--out", type=Path, required=True, help="folder for the formatted files")
    ap.add_argument("--name", help="output name for a single book (default: the result file's name)")
    ap.add_argument("--no-rules", action="store_true", help="use the model's quotations only")
    ap.add_argument("--keep-punctuation", action="store_true", help="write the text's own punctuation, not Botok's")
    ap.add_argument("--version", action="version", version=f"boformater {__version__}")
    a = ap.parse_args(argv)
    if a.run:
        books = sorted(p for p in (a.run / "output").glob("*.json") if not p.name.startswith(("_", "run_")))
        if not books:
            ap.error(f"no results in {a.run / 'output'}")
        for b in books:
            stats = _format_one(b, a.run / "preprocessed" / b.name, a.out, not a.no_rules,
                                punctuation=not a.keep_punctuation)
            print(b.stem, {k: v for k, v in stats.items() if v})
    elif a.result and a.preprocessed:
        stats = _format_one(a.result, a.preprocessed, a.out, not a.no_rules, a.name,
                            punctuation=not a.keep_punctuation)
        print(a.name or a.result.stem, {k: v for k, v in stats.items() if v})
    else:
        ap.error("give a run folder, or --result and --preprocessed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
