"""Botok's punctuation normalisation, applied to the pages BoFormater writes.

The layer models read flat text, and Botok's merge_lines joins its lines with no space after a line-end shad
(…རེད།དེ་རིང་…). The models were trained on that text, so the layout is still decided on it; only the text shown is
normalised. The blocks are moved to the normalised text with the positions Botok returns.
"""
from __future__ import annotations

from dataclasses import replace


def normalize_blocks(text: str, blocks):
    """Return (normalised text, the same blocks with their offsets in it)."""
    try:
        from botok.utils.lenient_normalization import normalize_punctuation, remap_offsets
    except ImportError as e:
        raise ImportError("BoFormater needs Botok from GitHub (pip install git+https://github.com/WeBuddhist/Botok.git), "
                          "or use --keep-punctuation / punctuation=False") from e

    norm, pos, _ = normalize_punctuation(text, return_positions=True)

    def move(a: int, b: int) -> tuple[int, int]:
        a, b = remap_offsets([a, b], pos)
        while a < b and norm[a].isspace():
            a += 1
        while b > a and norm[b - 1].isspace():
            b -= 1
        return a, b

    def move_node(n):
        a, b = move(n.start, n.end)
        return replace(n, start=a, end=b, children=[move_node(c) for c in n.children])

    out = []
    for kind, ranges, node in blocks:
        moved = [(a, b) for a, b in (move(a, b) for a, b in ranges) if b > a]
        if moved:
            out.append((kind, moved, move_node(node) if node is not None else None))
    return norm, out
