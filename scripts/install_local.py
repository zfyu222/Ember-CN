import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from extract import PROJECT

EMBER_EXE = '74eb26e6c3819e842f87f36fbfd031bb4fe780204337ad788e2ca59e0eb772ac'
EMBER_UTF8_EXE = '81190ac8401be75fd672683295f289099f069b35bb53df858401ba6f4eb60f0a'
EMBER_UTF8_UI_EXE = '291d9b7f88da0bb9e7b20ca887a9a7feda40bc4bea01744b2301cc6e1048e7aa'
EMBER_CJK_WRAP_EXE = '14f2e159522843ceecba4cff8ab43b88d7e8d85be18e846339c38abe603acc79'
EMBER_PARTY_LOOKUP_EXE = '1616b922404dadcac59d0de6c92033ceb4be439d9ee1bfe98c4d9b9f75806f26'
EMBER_PARTY_WORLD_EXE = '7b1c522e874053770747021a880143742d90c2d99668f8c452de5f5320df6a94'
EXE_UPGRADES = {
    EMBER_EXE: {EMBER_UTF8_EXE, EMBER_UTF8_UI_EXE, EMBER_CJK_WRAP_EXE, EMBER_PARTY_LOOKUP_EXE, EMBER_PARTY_WORLD_EXE},
    EMBER_UTF8_EXE: {EMBER_UTF8_UI_EXE, EMBER_CJK_WRAP_EXE, EMBER_PARTY_LOOKUP_EXE, EMBER_PARTY_WORLD_EXE},
    EMBER_UTF8_UI_EXE: {EMBER_CJK_WRAP_EXE, EMBER_PARTY_LOOKUP_EXE, EMBER_PARTY_WORLD_EXE},
    EMBER_CJK_WRAP_EXE: {EMBER_PARTY_LOOKUP_EXE, EMBER_PARTY_WORLD_EXE},
    EMBER_PARTY_LOOKUP_EXE: {EMBER_PARTY_WORLD_EXE},
    EMBER_PARTY_WORLD_EXE: set(),
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def atomic_copy(source, target):
    fd, temp = tempfile.mkstemp(prefix=target.name + '.', suffix='.tmp', dir=target.parent)
    os.close(fd)
    try:
        shutil.copy2(source, temp)
        os.replace(temp, target)
    finally:
        Path(temp).unlink(missing_ok=True)


def local_path(root, relative):
    target = root / relative
    if target.resolve() != target or not target.is_relative_to(root):
        raise ValueError(f'Unexpected linked or external payload target: {target}')
    return target


def install(game, patch, backup):
    game = game.resolve(strict=True)
    patch = patch.resolve(strict=True)
    if game == patch or game.is_relative_to(patch) or patch.is_relative_to(game):
        raise ValueError('Staged patch and game must be separate directories')
    game_exe_hash = digest(game / 'Ember.exe')
    if game_exe_hash not in EXE_UPGRADES:
        raise ValueError('Ember executable differs from Steam Build 2430629')
    if backup.exists():
        raise FileExistsError(backup)
    rows = []
    for src in sorted(patch.rglob('*')):
        if not src.is_file():
            continue
        relative = src.relative_to(patch)
        executable = relative == Path('Ember.exe')
        if not executable and relative.parts[0] not in ('media', 'strings', 'world', 'credits.xml'):
            raise ValueError(f'Unexpected patch member: {relative}')
        if src.resolve() != src:
            raise ValueError(f'Unexpected linked payload source: {src}')
        target = local_path(game, relative)
        if not target.is_file():
            raise FileNotFoundError(target)
        old, new = digest(target), digest(src)
        if executable and (old != game_exe_hash or (new != old and new not in EXE_UPGRADES[old])):
            raise ValueError('Executable payload must match a verified Ember UTF-8 upgrade')
        if old != new:
            rows.append((relative, src, target, old, new))
    if not rows:
        return {'changed_files': 0, 'status': 'already_installed'}

    backup.mkdir(parents=True, exist_ok=False)
    payload = backup / 'originals'
    for relative, _, target, old, _ in rows:
        dst = payload / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, dst)
        if digest(dst) != old:
            raise ValueError(f'Original changed during backup: {relative}')

    manifest = {'game': str(game), 'exe_sha256': game_exe_hash, 'files': [
        {'path': rel.as_posix(), 'before_sha256': old, 'installed_sha256': new}
        for rel, _, _, old, new in rows
    ]}
    manifest_file = backup / 'manifest.json'
    manifest_file.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', 'utf-8')

    written = []
    try:
        for relative, src, target, old, new in rows:
            if digest(target) != old or digest(src) != new:
                raise ValueError(f'Game or patch changed after verification: {relative}')
            atomic_copy(src, target)
            written.append((relative, target))
            if digest(target) != new:
                raise ValueError(f'Failed installed-file hash check: {relative}')
    except (OSError, ValueError):
        for relative, target in reversed(written):
            atomic_copy(payload / relative, target)
        raise
    return {'changed_files': len(rows), 'status': 'installed', 'backup': str(backup)}


def restore(game, backup):
    game = game.resolve(strict=True)
    manifest = json.loads((backup / 'manifest.json').read_text('utf-8'))
    allowed_exe = {manifest['exe_sha256']}
    for item in manifest['files']:
        before, after = item['before_sha256'], item['installed_sha256']
        if item['path'] == 'Ember.exe' and before == manifest['exe_sha256'] and after in EXE_UPGRADES.get(before, ()):
            allowed_exe.add(after)
    if Path(manifest['game']) != game or digest(game / 'Ember.exe') not in allowed_exe:
        raise ValueError('Backup is for another game directory or executable')
    rows = []
    for item in manifest['files']:
        relative = Path(item['path'])
        target = local_path(game, relative)
        original = local_path((backup / 'originals').resolve(), relative)
        current = digest(target)
        if digest(original) != item['before_sha256']:
            raise ValueError(f'Backup content changed: {relative}')
        if current == item['before_sha256']:
            continue
        if current != item['installed_sha256']:
            raise ValueError(f'File was modified after installation: {relative}')
        rows.append((original, target, item['before_sha256']))
    for src, target, expected in rows:
        atomic_copy(src, target)
        if digest(target) != expected:
            raise ValueError(f'Failed restored-file hash check: {target}')
    return {'changed_files': len(rows), 'status': 'restored'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Install or restore a staged Ember patch while the game is closed')
    parser.add_argument('--game', type=Path, default=PROJECT / 'Game')
    parser.add_argument('--backup', type=Path, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--patch', type=Path)
    action.add_argument('--restore', action='store_true')
    args = parser.parse_args()
    print(json.dumps(restore(args.game, args.backup) if args.restore else
                     install(args.game, args.patch, args.backup), ensure_ascii=False))
