"""Prepare and build the mouse-specific versions of Ember's tutorial books."""
import argparse
import json
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from extract import PROJECT, WORLD_FIELDS
from repack_text import write_xml
from workflow_resource_occurrences import ResourceResolver, export_occurrences

WORK = PROJECT / 'TranslateFiles/mouse-books'
SOURCE_NAME = 'ember_mouse_books_text.csv'
REUSED_PAGES = {
    "A Guide to a Good Night's Rest.bck",
    'A Guide to Cooking.bck',
}


def fields(path):
    book = ET.parse(path).getroot()
    for index, node in enumerate(book.iter(), 1):
        for field in WORLD_FIELDS['books'].get(node.tag, ()):
            source = node.get(field)
            if node.tag == 'Page':
                source = '\r\n'.join(line.replace('\n', ' ') for line in source.split('\r\n'))
            yield node.tag, index, field, source


def rows(game):
    books = sorted((game / 'world/books/mouse_input').glob('*.bck'))
    if len(books) != 7:
        raise ValueError(f'Expected seven mouse tutorial books, got {len(books)}')
    for path in books:
        relative = path.relative_to(game).as_posix()
        for tag, index, field, source in fields(path):
            resource = f'{relative}#element={index}/{field}'
            yield path, tag, index, field, source, resource


def prepare(game, work):
    work.mkdir(parents=True, exist_ok=True)
    source = work / SOURCE_NAME
    selected = [
        {'resource': resource, 'source': value}
        for path, tag, _, _, value, resource in rows(game)
        if tag == 'Page' and path.name not in REUSED_PAGES
    ]
    export_occurrences(selected, source, source.with_suffix('.mapping.json'))
    context = {
        str(n): {'scene': Path(row['resource'].split('#', 1)[0]).stem,
                 'text_type': 'PC 鼠标操作教程书正文', 'resource': row['resource']}
        for n, row in enumerate(selected, 1)
    }
    source.with_suffix('.context.json').write_text(json.dumps(context, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    return len(selected)


def build(game, base, output, source, translation):
    main_source = PROJECT / 'ember_text.csv'
    existing = ResourceResolver(main_source, PROJECT / 'ember_text_translated.csv',
                                mapping_path=main_source.with_suffix('.mapping.json'))
    supplement = ResourceResolver(source, translation, mapping_path=source.with_suffix('.mapping.json'))
    edits = defaultdict(lambda: defaultdict(dict))
    for path, tag, index, field, original, resource in rows(game):
        if tag == 'Page' and path.name not in REUSED_PAGES:
            target = supplement.resolve(resource, original)
        else:
            base_path = base / 'world/books' / path.name
            counterparts = {(i, attr): value for _, i, attr, value in fields(base_path)}
            base_original = counterparts[index, field]
            if tag != 'Page' and original != base_original:
                raise ValueError(f'Mouse book metadata differs from its counterpart: {resource}')
            target = existing.resolve(f'world/books/{path.name}#element={index}/{field}', base_original)
        edits[path.relative_to(game).as_posix()][index][field] = target
    supplement.finish()
    output.mkdir(parents=True, exist_ok=False)
    for relative, entries in edits.items():
        write_xml(game, output, relative, entries)
    return len(edits)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--game', type=Path, default=PROJECT / 'Game')
    cli.add_argument('--work', type=Path, default=WORK)
    sub = cli.add_subparsers(dest='command', required=True)
    sub.add_parser('prepare')
    repack = sub.add_parser('build')
    repack.add_argument('--base', type=Path, required=True, help='Original installation or backup for the base books')
    repack.add_argument('--output', type=Path, required=True)
    repack.add_argument('--source', type=Path, default=PROJECT / SOURCE_NAME)
    repack.add_argument('--translation', type=Path, default=PROJECT / 'ember_mouse_books_text_translated.csv')
    args = cli.parse_args()
    if args.command == 'prepare':
        print(f'Prepared {prepare(args.game, args.work)} mouse tutorial pages')
    else:
        print(f'Built {build(args.game, args.base, args.output, args.source, args.translation)} mouse tutorial books')
