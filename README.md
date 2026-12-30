# BoFormater

Structural formatting for Tibetan text. BoFormater takes the layers that
[tibetan-layer-detection-pipeline](https://github.com/tenzinyonten/tibetan-layer-detection-pipeline) detects (book title, chapter, sabche, tsawa,
quotation), adds quotations found by rules, and lays the text out: headings, outline entries, verse blocks,
and quotations set apart or kept inline as the book would print them. The design is in
[RFC #1](https://github.com/WeBuddhist/BoFormater/issues/1).

```
raw text → normalise (Botok) → detect layers (tibetan-layer-detection-pipeline) → format (BoFormater)
```

## Install

```bash
pip install git+https://github.com/WeBuddhist/BoFormater.git
```

or `pip install .` from a clone.

Python 3.9 or newer. This also installs [Botok](https://github.com/WeBuddhist/Botok), which
normalises the punctuation of the formatted pages.

## Use

Format every book in a detection run (a folder with `output/` and `preprocessed/`):

```bash
boformater path/to/detect_run --out formatted/
```

Format one book:

```bash
boformater --result run/output/book.json --preprocessed run/preprocessed/book.json --out formatted/
```

Each book gives `<book>.formatted.txt` and `<book>.formatted.html`. Add `--no-rules` to use only the
model's quotations, or `--keep-punctuation` to write the text's own punctuation instead of Botok's.

From Python:

```python
from boformater import format_result

plain, html_page, counts = format_result(result_json, text)
```

## What the formatter does

The rules are written out at the top of `src/boformater/formatter.py`. In short:

- **Title and chapter:** a heading. A title followed by ཞེས/ཅེས ("called") stays inline.
- **Chapter end:** a closing line (…ལེའུ་སྟེ་གཉིས་པའོ།།) gets a divider after it.
- **Sabche:** its own line, unless it runs on inside a sentence.
- **Tsawa:** always a block, broken into verse lines when it is verse.
- **Quotation:** a verse of 3 or more lines is a block; a prose quotation gets its own line.
- **Shad edges:** a heading or verse ends at a shad, not inside a clause, and keeps the whole ། ། it ends
  with, so no line starts with a stray shad.
- **Refrains:** a refrain in a longer metre than its stanza stays verse, split into its lines.
- **Overlaps:** where two layers overlap, one span is kept. Quotation beats tsawa and chapter beats sabche;
  otherwise the higher confidence wins.

**Shad rules** (`src/boformater/shad_verse.py`) find verse from shads and syllable counts alone. Where no
model marked a verse, the verses they find are laid out too, so a verse the models missed is not shown as prose.

**Rule-found quotations** (`src/boformater/quote_rules.py`) run from a lead-in to the next ཞེས་ / ཅེས་. The
lead-ins are a named source (`named_sources.json`, 222 works and teachers), ཇི་སྐད་དུ།, ལས་ཀྱང་།, or
དེ་ལྟར་ཡང་། before verse. A rule quotation is added where the model found none, or found only pieces of it.

## Evaluation

`evaluation/` scores BoFormater against a printed book's own line breaks: on a 104-page OCR book it puts
back 89.8% of the verse and heading breaks, and 92.7% of its breaks are right. See `evaluation/README.md`.

## Tests

```bash
pip install ".[dev]"
PYTHONPATH=src pytest
```
