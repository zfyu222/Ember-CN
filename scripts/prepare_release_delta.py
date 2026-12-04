"""Prepare an Ember patch that reconstructs resources from the player's Steam copy."""
import argparse
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import struct
from zipfile import ZipFile


def hash_file(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def central(stream, archive):
    stream.seek(archive.start_dir)
    records = {}
    for entry in archive.infolist():
        header = stream.read(46)
        if header[:4] != b'PK\x01\x02' or entry.filename in records:
            raise ValueError('Unsupported or ambiguous central directory')
        lengths = struct.unpack_from('<HHH', header, 28)
        records[entry.filename] = header + stream.read(sum(lengths))
    end = stream.read()
    if end[:4] != b'PK\x05\x06' or len(end) != 22 + len(archive.comment):
        raise ValueError('Expected single-volume classic ZIP')
    return records, end


def local_lengths(archive):
    entries = sorted(archive.infolist(), key=lambda item: item.header_offset)
    stops = [item.header_offset for item in entries[1:]] + [archive.start_dir]
    return {item.filename: stop - item.header_offset for item, stop in zip(entries, stops)}


def zip_plan(before, after):
    with before.open('rb') as source, after.open('rb') as target, ZipFile(source) as orig, ZipFile(target) as edited:
        old_central, _ = central(source, orig)
        new_central, end = central(target, edited)
        old_lengths = local_lengths(orig)
        new_lengths = local_lengths(edited)
        old_entries = {entry.filename: entry for entry in orig.infolist()}
        font_textures = {
            f'EmberCN-{Path(name).stem}.dds'
            for name in old_entries
            if name.endswith('.fontdef') and name in edited.namelist()
            and f'    source EmberCN-{Path(name).stem}.dds'.encode('ascii') in edited.read(name).splitlines()
        } if before.name == 'fonts.zip' else set()
        position = 0
        index = bytearray()
        for entry in edited.infolist():
            old = old_entries.get(entry.filename)
            if old and (old.CRC, old.file_size) == (entry.CRC, entry.file_size):
                length = old_lengths[entry.filename]
                yield old.header_offset, length, None
                template = old_central[entry.filename]
            else:
                new_image = not old and entry.filename.lower().endswith(('.png', '.tga', '.dds'))
                if new_image and entry.filename not in font_textures:
                    raise ValueError('Unexpected image resource addition')
                length = new_lengths[entry.filename]
                target.seek(entry.header_offset)
                yield None, length, target.read(length)
                template = new_central[entry.filename]
            index.extend(template[:42] + struct.pack('<I', position) + template[46:])
            position += length
        ending = end[:12] + struct.pack('<II', len(index), position) + end[20:]
        data = index + ending
        yield None, len(data), data


def byte_plan(before, after, executable):
    original, updated = before.read_bytes(), after.read_bytes()
    if executable:
        if len(updated) < len(original):
            raise ValueError('Unexpected truncated executable')
        start = 0
        while start < len(original):
            same = original[start] == updated[start]
            end = start + 1
            while end < len(original) and (original[end] == updated[end]) == same:
                end += 1
            yield (start if same else None), end - start, (None if same else updated[start:end])
            start = end
        if len(updated) > len(original):
            yield None, len(updated) - len(original), updated[len(original):]
        return
    old_lines, new_lines = original.splitlines(keepends=True), updated.splitlines(keepends=True)
    offsets = [0]
    for line in old_lines:
        offsets.append(offsets[-1] + len(line))
    matches = SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for op, a, b, c, d in matches.get_opcodes():
        if op == 'equal':
            yield offsets[a], offsets[b] - offsets[a], None
        elif op != 'delete':
            data = b''.join(new_lines[c:d])
            yield None, len(data), data


def copy_bytes(stream, dest, check, length):
    while length:
        data = stream.read(min(length, 1024 * 1024))
        if not data:
            raise ValueError('Source copy exceeds file range')
        dest.write(data)
        check.update(data)
        length -= len(data)


def build(project, output, replay):
    entries = {}
    for backup, staging in (
        ('steam-build2430629-original', 'ember-steam-test'),
        ('steam-utf8-wrap-original', 'utf8-wrap-fix'),
        ('steam-quest-journal-before-wrap', 'quest-journal-wrap'),
        ('steam-display-fixes-original', 'ember-display-fixes'),
        ('steam-before-cjk-auto-wrap', 'cjk-auto-wrap'),
        ('steam-before-party-dialog-lookup', 'party-dialog-lookup'),
        ('steam-before-party-world-lookup', 'party-world-lookup'),
        ('steam-before-book-page-layout', 'book-page-layout'),
        ('steam-before-book-atlas-memory', 'book-atlas-memory'),
        ('steam-before-font-atlas-prepacked', 'font-atlas-prepacked'),
    ):
        folder = project / 'LocalBackup' / backup
        manifest = json.loads((folder / 'manifest.json').read_text('utf-8'))
        for row in manifest['files']:
            path = row['path']
            before = folder / 'originals' / path
            after = project / 'LocalPatch' / staging / path
            if hash_file(before) != row['before_sha256'] or hash_file(after) != row['installed_sha256']:
                raise ValueError(f'Original or installed file changed: {path}')
            if path in entries:
                previous, original, _ = entries[path]
                if previous['installed_sha256'] != row['before_sha256']:
                    raise ValueError(f'Broken update chain for {path}')
                before = original
                row = {**row, 'before_sha256': previous['before_sha256']}
            entries[path] = (row, before, after)
    output.mkdir(parents=True)
    replay.mkdir(parents=True)
    files = []
    with (output/'payload.bin').open('xb') as payload:
        for name, (row, before, after) in sorted(entries.items()):
            dest = replay/name
            dest.parent.mkdir(parents=True, exist_ok=True)
            operations = []
            plan = zip_plan(before, after) if name.endswith('.zip') else byte_plan(before, after, name=='Ember.exe')
            with dest.open('xb') as out, before.open('rb') as base:
                check = hashlib.sha256()
                for offset, length, data in plan:
                    if data is None:
                        operations.append(['base',offset,length])
                        base.seek(offset)
                        copy_bytes(base, out, check, length)
                    else:
                        if len(data) != length:
                            raise ValueError('Unexpected truncated patch literal')
                        operations.append(['patch',payload.tell(),length])
                        payload.write(data)
                        out.write(data)
                        check.update(data)
            if name.endswith('.zip'):
                with ZipFile(dest) as rebuilt, ZipFile(after) as tested:
                    summary = lambda archive: [(x.filename, x.file_size, x.CRC) for x in archive.infolist()]
                    if summary(rebuilt) != summary(tested) or rebuilt.testzip():
                        raise ValueError(f'ZIP members differ from tested resources: {name}')
            elif check.hexdigest() != row['installed_sha256']:
                raise ValueError(f'Reconstructed file differs: {name}')
            files.append({'path':name,'original_sha256':row['before_sha256'],
                          'sha256':check.hexdigest(),'size':dest.stat().st_size,'operations':operations,
                          'test_install_sha256':row['installed_sha256']})
    record = {'schema':1,'steam_build':'2430629','payload_sha256':hash_file(output/'payload.bin'),'files':files}
    (output/'delta.json').write_text(json.dumps(record,ensure_ascii=False,separators=(',',':'))+'\n','utf-8')
    print(f'{len(files)} reconstructed targets; {output.joinpath("payload.bin").stat().st_size} literal bytes')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--replay',type=Path,required=True)
    args=parser.parse_args()
    build(args.project,args.output,args.replay)
