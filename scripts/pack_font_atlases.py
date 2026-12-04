"""Pack the shipped OGRE rasterizer's glyphs into small, prebuilt DXT5 textures."""
import argparse
import json
import os
import struct
import subprocess
import tempfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from PIL import Image, ImageChops, ImageStat

from repack_fonts import FONTS, PROJECT


@dataclass
class Glyph:
    code_point: int
    bearing_x: int
    bearing_y: int
    advance: int
    alpha: Image.Image


def read_definition(data):
    lines = [line.split() for line in data.decode('ascii').splitlines() if line.strip()]
    props = {line[0]: line[1] for line in lines if len(line) == 2 and line[0] != 'code_points'}
    if props['type'] != 'truetype' or props.get('antialias_colour', 'false').lower() not in ('no', 'false'):
        raise ValueError('Expected a TrueType definition with white glyphs')
    points = []
    for line in lines:
        if line[0] == 'code_points':
            for entry in line[1:]:
                first, last = map(int, entry.split('-'))
                points.extend(range(first, last + 1))
    if not points or len(points) != len(set(points)):
        raise ValueError('Missing or repeated font code points')
    return ' '.join(lines[0]), props, points


def read_glyphs(path, points):
    glyphs = []
    with path.open('rb') as stream:
        for point in points:
            x, y, advance, width, height = struct.unpack('<5i', stream.read(20))
            pixels = stream.read(width * height)
            if advance <= 0 or not width or not height or len(pixels) != width * height:
                raise ValueError(f'Invalid rasterized glyph U+{point:04X}')
            glyphs.append(Glyph(point, x, y, advance, Image.frombytes('L', (width, height), pixels)))
        if stream.read(1):
            raise ValueError('Trailing raster data')
    return glyphs


def square_layout(glyphs, height, top, side):
    x = y = row_height = 0
    layout = []
    # Keep two transparent pixels around both ink and the sampled rectangle.
    for glyph in glyphs:
        left = min(0, glyph.bearing_x)
        right = max(glyph.advance, glyph.bearing_x + glyph.alpha.width)
        ink_y = top - glyph.bearing_y
        width = right - left + 4
        cell_height = max(height, ink_y + glyph.alpha.height) + 4
        if width > side:
            return None
        if x + width > side:
            x = 0
            y += row_height
            row_height = 0
        if y + cell_height > side:
            return None
        layout.append((glyph, x + 2 - left, y + 2))
        x += width
        row_height = max(row_height, cell_height)
    return layout


def atlas(name, texture_name, glyphs):
    # OGRE samples a rectangle of the original advance and common glyph height.
    height = max(2 * g.alpha.height - g.bearing_y for g in glyphs)
    top = max(g.bearing_y for g in glyphs)
    for side in (512, 1024, 2048, 4096):
        layout = square_layout(glyphs, height, top, side)
        if layout:
            break
    else:
        raise ValueError(f'{name} does not fit in a 4096×4096 font atlas')

    alpha = Image.new('L', (side, side))
    lines = [name, '{', '    type image', f'    source {texture_name}']
    for glyph, x, y in layout:
        alpha.paste(glyph.alpha, (x + glyph.bearing_x, y + top - glyph.bearing_y))
        coords = (x, y, x + glyph.advance, y + height)
        # Powers of two make these coordinates exactly representable in float32.
        lines.append(f'    glyph u{glyph.code_point} ' + ' '.join(f'{v / side:.12f}' for v in coords))
    definition = ('\r\n'.join([*lines, '}', ''])).encode('ascii')
    rgba = Image.new('RGBA', (side, side), (255, 255, 255, 0))
    rgba.putalpha(alpha)
    output = BytesIO()
    rgba.save(output, format='DDS', pixel_format='DXT5')
    data = output.getvalue()
    if data[84:88] != b'DXT5' or len(data) != 128 + side * side:
        raise ValueError(f'Unexpected DDS memory footprint: {name}')
    with Image.open(BytesIO(data)) as decoded:
        compressed = decoded.getchannel('A')
    for glyph, x, y in layout:
        rect = (x, y, x + glyph.advance, y + height)
        if alpha.crop(rect).getbbox() and not compressed.crop(rect).getbbox():
            raise ValueError(f'{name}: compression erased U+{glyph.code_point:04X}')
    error = ImageStat.Stat(ImageChops.difference(alpha, compressed)).mean[0]
    print(f'{name}: {len(glyphs)} glyphs, {side}x{side} DXT5, {side * side // 1048576:g} MiB, alpha MAE {error:.2f}')
    return definition, data


def build(game, output, source_archive=None):
    game = game.resolve(strict=True)
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    shell = Path(os.environ['WINDIR']) / 'SysWOW64/WindowsPowerShell/v1.0/powershell.exe'
    helper = Path(__file__).with_name('rasterize_ogre_font.ps1')
    with ZipFile(source_archive or game / 'media/fonts.zip') as source, tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        jobs = []
        for index, member in enumerate(FONTS):
            name, props, points = read_definition(source.read(member))
            font = root / f'{index}.ttf'
            font.write_bytes(source.read(props['source']))
            jobs.append({'font': str(font), 'size': int(float(props['size']) * 64),
                         'dpi': int(props['resolution']), 'points': points,
                         'output': str(root / f'{index}.bin'), 'name': name, 'member': member})
        job_path = root / 'jobs.json'
        job_path.write_text(json.dumps(jobs), encoding='ascii')
        subprocess.run([str(shell), '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                        '-File', str(helper), '-Game', str(game), '-Jobs', str(job_path)],
                       creationflags=subprocess.CREATE_NO_WINDOW, check=True)
        assets = {}
        for job in jobs:
            member = job['member']
            texture = f'EmberCN-{Path(member).stem}.dds'
            glyphs = read_glyphs(Path(job['output']), job['points'])
            assets[member], assets[texture] = atlas(job['name'], texture, glyphs)
        if set(assets) & (set(source.namelist()) - set(FONTS)):
            raise ValueError('New font texture path conflicts with a source asset')
        with ZipFile(output, 'x', compression=ZIP_DEFLATED) as target:
            for member in source.infolist():
                data = assets.pop(member.filename) if member.filename in assets else source.read(member)
                target.writestr(member, data)
            for key, data in assets.items():
                target.writestr(ZipInfo(key), data, compress_type=ZIP_DEFLATED)
    with ZipFile(output) as written:
        if written.testzip() is not None:
            raise ValueError('Failed font ZIP integrity check')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--game', type=Path, default=PROJECT / 'Game', help='Game containing the original OGRE DLLs')
    cli.add_argument('--source', type=Path, help='TrueType Chinese fonts.zip, defaults to GAME/media/fonts.zip')
    cli.add_argument('--output', type=Path, required=True)
    args = cli.parse_args()
    build(args.game, args.output, args.source)
