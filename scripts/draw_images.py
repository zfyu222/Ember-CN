"""Use the Ember texture's line lengths during the common matched rendering passes."""
import csv
import math
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT.parents[1] / 'Tools' / 'image_text'))
import image_style
import image_workflow
import staged_patch

with (PROJECT / 'ember_images_text_translated.csv').open(encoding='utf-8-sig', newline='') as stream:
    rows = [line[0] for line in csv.reader(stream)]
columns = {3: 15, 4: 22, 5: 24, 6: 24, 7: 17, 8: 23, 9: 21, 10: 22, 13: 48}
widths = {rows[row - 1]: width for row, width in columns.items()}
default_wraps = image_style._wraps


def balanced_lines(paragraph, width):
    count = max(1, math.ceil(len(paragraph) / width))
    cuts = [0]
    for index in range(1, count):
        end = round(len(paragraph) * index / count)
        while end < len(paragraph) and paragraph[end] in image_style.NO_LINE_START:
            end += 1
        while end > cuts[-1] and paragraph[end - 1] in image_style.BREAK_BEFORE:
            end -= 1
        if cuts[-1] < end < len(paragraph):
            cuts.append(end)
    cuts.append(len(paragraph))
    return [paragraph[start:end] for start, end in zip(cuts, cuts[1:])]


def wrap_ember_paragraphs(text, max_lines=4):
    width = widths.get(text)
    if width is None:
        yield from default_wraps(text, max_lines)
        return
    for offset in (0, 2, -2, 4, -4):
        yield [
            line
            for paragraph in text.splitlines()
            for line in balanced_lines(paragraph, width + offset)
        ]


if __name__ == '__main__':
    image_style._wraps = wrap_ember_paragraphs
    if sys.argv[1:2] == ['draw']:
        staged_patch.main()
    else:
        image_workflow.main()
