"""Add the rule-made quotations to a model run's layers, the one way every script does it.

Rule quotations are the strict-tier hits of quote_rules.py. One is added where the model's quotations (after the
formatter's cleaning) cover less than half of it, or where every model quotation it touches lies inside it: the
model found only pieces of a quotation the rule bounds from its lead-in to the first closer. The model's pieces
stay and nest inside. Rule spans carry source "rule" and confidence 1.0.
Tsawa comes from the model only.
"""
from __future__ import annotations

from .formatter import clean_quotations
from .quote_rules import find_quotes

COVER = 0.5


def _covered(h: dict, spans: list[tuple[int, int]]) -> float:
    return sum(max(0, min(h["end"], e) - max(h["start"], s)) for s, e in spans) / (h["end"] - h["start"])


def _pieces_inside(h: dict, spans: list[tuple[int, int]]) -> bool:
    touch = [(s, e) for s, e in spans if min(h["end"], e) > max(h["start"], s)]
    return bool(touch) and all(h["start"] <= s and e <= h["end"] + 2 for s, e in touch) \
        and sum(e - s for s, e in touch) < h["end"] - h["start"] - 3


def rule_quotations(flat: str, quotes: list[dict]) -> list[dict]:
    model = [(q["start"], q["end"]) for q in clean_quotations(flat, quotes)]
    return [{"start": h["start"], "end": h["end"], "confidence": 1.0, "source": "rule"}
            for h in find_quotes(flat, tiers=("strict",)) if _covered(h, model) < COVER or _pieces_inside(h, model)]


def add_rules(text: str, layers: dict) -> dict:
    flat = text.replace("\n", " ")
    return {**layers, "quotation": list(layers.get("quotation", [])) + rule_quotations(flat, layers.get("quotation", []))}
