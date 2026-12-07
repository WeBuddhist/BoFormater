# BoFormater

Structural formatting for Tibetan text. BoFormater takes the layers that
[tibetan-layer-detection-pipeline](https://github.com/WeBuddhist) detects (book title, chapter, sabche, tsawa,
quotation), adds quotations found by rules, and lays the text out: headings, outline entries, verse blocks,
and quotations set apart or kept inline as the book would print them. The design is in
[RFC #1](https://github.com/WeBuddhist/BoFormater/issues/1).

```
raw text → normalise (Botok) → detect layers (tibetan-layer-detection-pipeline) → format (BoFormater)
```

## Install

```bash
pip install .
```

Python 3.9 or newer. BoFormater itself has no dependencies.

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
model's quotations.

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
- **Quotation:** a verse of 3 or more lines is a block; prose and two-line verse stay inside the paragraph.
- **Overlaps:** where two layers overlap, one span is kept. Quotation beats tsawa and chapter beats sabche;
  otherwise the higher confidence wins.

**Rule-found quotations** (`src/boformater/quote_rules.py`) run from a lead-in to the next ཞེས་ / ཅེས་. The
lead-ins are a named source (`named_sources.json`, 222 works and teachers), ཇི་སྐད་དུ།, ལས་ཀྱང་།, or
དེ་ལྟར་ཡང་། before verse. A rule quotation is added where the model found none, or found only pieces of it.

## Tests

```bash
pip install ".[dev]"
PYTHONPATH=src pytest
```
