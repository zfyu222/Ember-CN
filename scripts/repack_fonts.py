import argparse
import re
from io import BytesIO
from itertools import groupby
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from extract import PROJECT
from workflow_resource_occurrences import column

FONT_DIR = PROJECT.parents[1] / 'Tools/Fonts/NotoSC'
FONTS = {
    'console.fontdef': ('Sans', 400),
    'emberpro-36.fontdef': ('Serif', 650),
    'emberpro-black-shadow-38.fontdef': ('Serif', 650),
    'gunny-rewritten-32.fontdef': ('Serif', 400),
    'liberation-28.fontdef': ('Sans', 400),
    'mytupi-black-shadow-28.fontdef': ('Sans', 500),
    'mytupi-black-shadow-32.fontdef': ('Sans', 500),
    'timber-28.fontdef': ('Serif', 500),
    'trajan-black-shadow-56.fontdef': ('Serif', 700),
}


def point_ranges(points):
    ranges = []
    for _, run in groupby(enumerate(sorted(points)), key=lambda item: item[1] - item[0]):
        values = [point for _, point in run]
        ranges.append(f'{values[0]}-{values[-1]}')
    # Ember's FontManager appends each code_points directive. Keep script lines short.
    return ''.join('    code_points ' + ' '.join(ranges[i:i + 60]) + '\r\n'
                   for i in range(0, len(ranges), 60))


def font_bytes(family, weight, points):
    with TTFont(FONT_DIR / f'Noto{family}SC-variable.ttf', recalcTimestamp=False) as font:
        missing = points.difference(font.getBestCmap())
        if missing:
            raise ValueError(f'Font {family} {weight} lacks characters: ' + ''.join(map(chr, sorted(missing))))
        options = subset.Options()
        options.hinting = True
        chars = subset.Subsetter(options=options)
        chars.populate(unicodes=points)
        chars.subset(font)
        instantiateVariableFont(font, {'wght': weight}, inplace=True)
        output = BytesIO()
        font.save(output)
        return output.getvalue()


def fontdef(data, source, points, name):
    text = data.decode('ascii')
    if re.search(r'^\s*type\s+truetype\b', text, re.M):
        body = re.sub(r'^([ \t]*source[ \t]+)\S+', lambda m: m[1] + source, text, flags=re.M)
        return re.sub(r'(?m)^[ \t]*}', lambda _: point_ranges(points) + ' }', body).encode('ascii')
    if not re.search(r'^\s*type\s+image\b', text, re.M):
        raise ValueError(f'Unexpected font definition {name}')
    size = int(re.search(r'-(\d+)\.fontdef$', name)[1])
    body = (
        f'{text.splitlines()[0]}\r\n{{\r\n'
        f'    type truetype\r\n    source {source}\r\n'
        f'    size {size}\r\n    resolution 72\r\n'
        f'{point_ranges(points)}}}\r\n'
    )
    return body.encode('ascii')


def build(archive, output, translation_files):
    text = ''.join(value for path in translation_files for value in column(path))
    points = set(range(33, 127)) | {ord(c) for c in text if c.isprintable() and not c.isspace()}
    if len(points) <= 94:
        raise ValueError('No translated glyphs found')
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as source:
        if not set(FONTS).issubset(source.namelist()):
            raise ValueError('Original font definitions missing')
        converted = {}
        for family, weight in sorted(set(FONTS.values())):
            converted[family, weight] = font_bytes(family, weight, points)
        with ZipFile(output, 'x', compression=ZIP_DEFLATED) as target:
            for member in source.infolist():
                old = source.read(member)
                if member.filename in FONTS:
                    family, weight = FONTS[member.filename]
                    old = fontdef(old, f'EmberCN-{family}-{weight}.ttf', points, member.filename)
                target.writestr(member, old)
            for (family, weight), data in converted.items():
                target.writestr(f'EmberCN-{family}-{weight}.ttf', data)
    with ZipFile(output) as written:
        if written.testzip() is not None:
            raise ValueError('Failed font ZIP integrity check')
    return len(points)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Build an Ember OGRE font archive for translated text')
    parser.add_argument('--game', type=Path, default=PROJECT / 'Game')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('translation', type=Path, nargs='+')
    args = parser.parse_args()
    print(f'Packed {build(args.game / "media/fonts.zip", args.output, args.translation)} glyphs')
