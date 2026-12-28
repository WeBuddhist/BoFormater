# Evaluation: score BoFormater on a printed book

A printed book shows where its lines break: verse lines, headings, the edges of verse blocks. These scripts
remove every line break, run the layer models and BoFormater on the flat text, and count how many of the book's
own breaks BoFormater puts back.

## Steps

```bash
# 1. the printed lines, without running headers and page numbers; and the flat text the models read
python3 evaluation/clean_ocr_pages.py BOOK.txt --first 20 \
    --header "RUNNING HEADER 1" --header "RUNNING HEADER 2" \
    --out BOOK.clean.txt --flat-out in_flat/BOOK.txt

# 2. the layer models on the flat text (tibetan-layer-detection-pipeline; the models are private on BDRC)
python3 -m tibetan_layer_detection.detect_layers --dir in_flat \
    --layers tsawa sabche chapter quotation title author --json --text-form flat --out RUN

# 3. the score
PYTHONPATH=src python3 evaluation/score_book_breaks.py --book BOOK.clean.txt --run RUN --name BOOK
```

`BOOK.txt` has one page per form feed, as OCR text extracts do. `--first` skips the front matter (pages counted
from 0). `--flat-out` needs Botok (`pip install git+https://github.com/WeBuddhist/Botok.git`).

## The answer key

- A printed line that does not end at a shad ran into the page edge: it is joined to the next line and never scored.
- Every other line break is a break the printer made on purpose, and is in the key.
- Each break gets a kind from the lines around it: heading (the title or chapter model marks the line, or it starts
  with ཀ༽ / ༡༽), verse line (both lines end as verse lines do, ། ། or ག །), verse block edge (one of them does), or
  prose paragraph.

`--key short` is stricter: a full-length line that happens to end at a shad may still be a wrap, so it is left out.

**Put back** is the share of the book's breaks that BoFormater makes; **right** is the share of BoFormater's breaks
that are in the key. The headline counts verse and headings only, since nothing detects prose paragraphs yet;
the line after it counts every break.

## Result

ལྟ་བའི་དཀའ་གནད་གསལ་སྒྲོན། (104 pages of a BDRC OCR text, from page 21), boformater 0.1.0:

| | verse and headings put back | right | every break put back |
|---|---|---|---|
| BoFormater | 290 / 323 (89.8%) | 92.7% | 55.7% |
| Shad rules only | 220 / 323 (68.1%) | 94.8% | 41.4% |

By kind (BoFormater): verse lines 112 / 119, verse block edges 162 / 187, headings 16 / 17, prose paragraphs 13 / 221.
