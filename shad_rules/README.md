# Shad rules: verse vs. prose with no model

A second way to find verse in flat Tibetan text, next to BoFormater's model-based layout (`src/boformater`). It
uses only shads, meter and a few prose guards, so it needs no model and finds verse of any kind, including
prayers and an author's own verse that no layer model labels.

```python
import shad_verse

blocks = shad_verse.verse_blocks(text, **shad_verse.RECOMMENDED)   # [[(start, end) per line], ...]
breaks = shad_verse.break_positions(text, **shad_verse.RECOMMENDED)  # [(index, kind)]
```

`text` is normalised text with no line breaks. Break kinds: `block_edge` and `verse_internal` (as BoFormater
reports them) and `section` (after a `།། །།`).

## Rules

1. **Shads.** A single `།` is a clause break in prose, or a verse line in a metrical run. A double `། །` ends a
   verse line, or a prose sentence ending in a final particle (`གོ ངོ དོ ནོ བོ མོ འོ རོ ལོ སོ ཏོ`). A quadruple
   `།། །།` ends a major topic or chapter.
2. **ཀ་ག་ཤ་གསུམ.** After an unstacked `ཀ`, `ག` or `ཤ` (with or without a vowel), a single `།` stands for a verse line
   end. Stacked letters (`རྐ`, `གྱ`) take the normal count.
3. **Syllables.** One per `་` unit, but `འུ` (`ལེའུ`) counts 2 and merged particles (`དེའི`, `པའོ`) count 1. A
   stanza's last line ending in a merged `…འོ` may count one more, since there it fills the last beat.
4. **Verse.** A run of consecutive lines with the same syllable count. Head marks (`༄༅`, `༈`), chapter closers
   and quotative wrappers at the edges (`ཇི་སྐད་དུ།` before, `ཞེས་གསུངས་སོ། །` after) are not verse. Short
   terminated prose (`… ཡིན་ནོ། །`) is not verse on its own.
5. **Sections.** `།། །།` is always a hard section break, in prose too. A `། །` in prose is not a paragraph break:
   it ends most paragraphs, but most of them do not end a paragraph.

## Settings

| Setting | Default | Recommended | Meaning |
|---|---|---|---|
| `min_run_double` | 2 | 2 | double-shad lines a run needs |
| `min_block_lines` | 2 | 2 | a shorter verse stays inline (3 keeps couplets inline) |
| `source_lead_is_prose` | False | True | a single-shad `… ལས།` / `… ནས།` line is a source lead-in, not verse |
| `single_runs` | True | False | accept lines 1-3 with `།` and line 4 with `། །` (catches prose lists) |
| `all_final_is_prose` | False | True | a run whose every line ends in a final particle is prose |
| `final_pair_is_prose` | True | True | a two-line run, both ending in a final particle, is prose |
| `final_ao_flex` | True | True | the stanza-final `…འོ` rule in 3 |
| `quad_section_break` | True | True | a section break after every `།། །།` |
| `tolerance` | 0 | 0 | syllable difference allowed inside a run |

On our flattened test book, the recommended settings found 97.7% of the verse line breaks (2-line verses
included), with 97.6% of their breaks real. The model-based layout scored 94.9% F1 on the same test. The guards
were chosen on that book, so a second book is needed to confirm them.

## Tests

```bash
cd shad_rules && python3 -m pytest
```
