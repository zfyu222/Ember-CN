import argparse
import hashlib
import json
import struct
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageChops

from extract import PROJECT


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text('utf-8-sig'))


def local(root, name):
    path = root / name
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError(f'Invalid image asset path: {name}')
    return path


def encode_dds(original, native, translated, name):
    # The game uses legacy block-compressed texture atlases with a full mip chain.
    block_bytes = {b'DXT1': 8, b'DXT3': 16, b'DXT5': 16}
    fourcc = original[84:88]
    caps2 = struct.unpack_from('<I', original, 112)[0]
    mip_count = struct.unpack_from('<I', original, 28)[0] or 1
    if original[:4] != b'DDS ' or struct.unpack_from('<I', original, 4)[0] != 124 or fourcc not in block_bytes or caps2:
        raise ValueError(f'Unsupported Ember DDS layout: {name}')
    if mip_count > max(native.size).bit_length():
        raise ValueError(f'Impossible DDS mip count: {name}')

    source = native.convert('RGBA')
    target = translated.convert('RGBA')
    patched = bytearray(original)
    stride = block_bytes[fourcc]
    offset = 128
    width, height = source.size
    for _ in range(mip_count):
        blocks_x, blocks_y = (width + 3) // 4, (height + 3) // 4
        length = blocks_x * blocks_y * stride
        if offset + length > len(original):
            raise ValueError(f'Truncated DDS mip chain: {name}')
        size = (width, height)
        base = source if size == source.size else source.resize(size, Image.Resampling.LANCZOS)
        changed = target if size == target.size else target.resize(size, Image.Resampling.LANCZOS)
        difference = ImageChops.difference(base, changed)
        bbox = difference.getbbox(alpha_only=False)
        if bbox:
            encoded = BytesIO()
            changed.save(encoded, format='DDS', pixel_format=fourcc.decode('ascii'))
            blocks = encoded.getvalue()[128:]
            if len(blocks) != length:
                raise ValueError(f'Unexpected compressed mip size: {name}')
            for by in range(bbox[1] // 4, (bbox[3] + 3) // 4):
                for bx in range(bbox[0] // 4, (bbox[2] + 3) // 4):
                    rect = bx * 4, by * 4, min(bx * 4 + 4, width), min(by * 4 + 4, height)
                    if difference.crop(rect).getbbox(alpha_only=False):
                        block = (by * blocks_x + bx) * stride
                        patched[offset + block:offset + block + stride] = blocks[block:block + stride]
        offset += length
        width, height = max(width // 2, 1), max(height // 2, 1)
    if offset != len(original):
        raise ValueError(f'Unexpected DDS bytes after declared mip chain: {name}')
    with Image.open(BytesIO(patched)) as replay:
        replay.load()
        if replay.size != source.size:
            raise ValueError(f'DDS replay dimensions changed: {name}')
    return bytes(patched)


def encode_texture(original, image, name):
    suffix = Path(name).suffix.lower()
    formats = {'.png': 'PNG', '.tga': 'TGA'}
    if suffix not in formats and suffix != '.dds':
        raise ValueError(f'No Ember encoder configured for {name}')
    with Image.open(BytesIO(original)) as native, Image.open(image) as translated:
        if translated.size != native.size or translated.format != 'PNG':
            raise ValueError(f'Image size or staged format changed: {name}')
        if suffix == '.dds':
            return encode_dds(original, native, translated, name)
        if native.mode not in ('RGB', 'RGBA'):
            raise ValueError(f'Unsupported original pixel format for {name}: {native.mode}')
        if native.mode == 'RGB' and translated.convert('RGBA').getchannel('A').getextrema() != (255, 255):
            raise ValueError(f'Cannot drop alpha in {name}')
        output = BytesIO()
        translated.convert(native.mode).save(output, format=formats[suffix])
        encoded = output.getvalue()
        with Image.open(BytesIO(encoded)) as replay:
            if replay.convert('RGBA').tobytes() != translated.convert('RGBA').tobytes():
                raise ValueError(f'Encoded pixels differ from the approved PNG: {name}')
        return encoded


def build(game, inventory, selected, output):
    game, selected, output = game.resolve(), selected.resolve(), output.resolve()
    manifest = read_json(selected / 'IMAGE_PATCH_MANIFEST.json')
    if (manifest.get('status') != 'ready_for_engine_adapter' or manifest.get('mode') != 'texture'
            or manifest.get('visual_review', {}).get('status') != 'static_pass'):
        raise ValueError('Select a collected, visually approved texture manifest')
    sources = {item['image_id']: item['sources'] for item in read_json(inventory)['images']}
    archives = defaultdict(dict)
    loose = {}
    for entry in manifest['files']:
        source_png = local(selected, entry['path'])
        if sha(source_png.read_bytes()) != entry['sha256']:
            raise ValueError(f'Approved image changed: {source_png}')
        for source in sources[entry['image_id']]:
            link = source['provenance']
            if 'archive' in link:
                archive, member = link['archive'], link['member']
                if member in archives[archive]:
                    raise ValueError(f'Repeated approved image destination: {archive}/{member}')
                archives[archive][member] = source_png, source['file_sha256']
            else:
                name = link['asset']
                if name in loose:
                    raise ValueError(f'Repeated approved image destination: {name}')
                loose[name] = source_png, source['file_sha256']

    for name, (png, old_sha) in loose.items():
        original = local(game, name).read_bytes()
        if sha(original) != old_sha:
            raise ValueError(f'Original texture changed: {name}')
        target = local(output, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(encode_texture(original, png, name))

    for name, entries in archives.items():
        target = local(output, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(local(game, name)) as original:
            if not entries.keys() <= set(original.namelist()) or len(original.namelist()) != len(set(original.namelist())):
                raise ValueError(f'Missing or ambiguous ZIP member: {name}')
            with ZipFile(target, 'x') as translated:
                translated.comment = original.comment
                for native in original.infolist():
                    data = original.read(native)
                    patch = entries.get(native.filename)
                    if patch:
                        png, old_sha = patch
                        if sha(data) != old_sha:
                            raise ValueError(f'Original ZIP member changed: {name}/{native.filename}')
                        data = encode_texture(data, png, native.filename)
                    translated.writestr(native, data)
        with ZipFile(target) as verified:
            if verified.testzip() is not None:
                raise ValueError(f'Patched ZIP failed integrity check: {name}')
    return {'archives': len(archives), 'loose': len(loose), 'textures': len(loose) + sum(map(len, archives.values()))}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Import approved PNG textures into Ember resource files')
    parser.add_argument('--game', type=Path, default=PROJECT / 'Game')
    parser.add_argument('--inventory', type=Path, required=True)
    parser.add_argument('--approved', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(build(args.game, args.inventory, args.approved, args.output))
