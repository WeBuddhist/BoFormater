"""BoFormater: structural formatting for Tibetan text from detected layers.

The layers (title, chapter, sabche, tsawa, quotation) come from tibetan-layer-detection-pipeline. BoFormater adds
rule-found quotations and lays the text out: headings, outline entries, verse blocks, block or inline quotations.

    from boformater import format_result
    plain, html_doc, stats = format_result(result_json, text)
"""
from __future__ import annotations

from .formatter import break_positions, format_text, to_html, to_plain
from .punctuation import normalize_blocks
from .quote_rules import find_quotes
from .rules import add_rules

__version__ = "0.1.0"
__all__ = ["add_rules", "break_positions", "find_quotes", "format_result", "format_text", "to_html", "to_plain"]


def format_result(result: dict, text: str, rules: bool = True, title: str = "",
                  punctuation: bool = True) -> tuple[str, str, dict]:
    """Format one detection result (its "layers" index into `text`). Returns (plain text, HTML page, counts).

    punctuation: write the pages with Botok's normalised punctuation; False keeps the text's own."""
    flat = text.replace("\n", " ")  # same length, so the offsets stay valid
    layers = add_rules(flat, result["layers"]) if rules else result["layers"]
    blocks, stats = format_text(flat, layers)
    if punctuation:
        flat, blocks = normalize_blocks(flat, blocks)
    return to_plain(flat, blocks), to_html(flat, blocks, stats, title), stats
