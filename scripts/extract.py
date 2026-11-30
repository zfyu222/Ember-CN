import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT.parents[1] / 'Tools/localization'))
from workflow_resource_occurrences import export_occurrences

TERMINATOR = re.compile(rb'\t\|(?:\r\n|\Z)')
TABLE_LABELS = ('界面', '物品与技能', '角色名', '对话', '任务日志', '环境台词')
WORLD_FIELDS = {
    'achievements.xml': {'Achievement': ('title', 'text')},
    'fast_travel.xml': {'FastTravelLocation': ('name', 'banner_text')},
    'world_areas.xml': {'WorldArea': ('display_name',)},
    'quests.xml': {'quest': ('Quest_Title', 'Quest_Text', 'Completed_Text'),
                   'requirement': ('Description', 'Destination_Name')},
    'characters': {'character': ('In_Game_Name', 'Aggro_String'), 'dialog': ('text',),
                   'response': ('text',), 'action': ('Talk_Text', 'Message')},
    'items': {'item': ('In_Game_Name', 'Description'), 'action': ('Talk_Text', 'Message')},
    'books': {'Info': ('title', 'author'), 'Page': ('text',)},
}


def table_entries(path):
    data = path.read_bytes()
    start = 0
    for match in TERMINATOR.finditer(data):
        raw = data[start:match.start()].decode('ascii')
        if not raw.strip() or '\t' in raw or '\r' in raw:
            raise ValueError(f'Malformed string record at {path}:{start}')
        quoted = raw.startswith('"') and raw.endswith('"')
        yield start, match.start(), raw[1:-1] if quoted else raw, quoted
        start = match.end()
    if start != len(data):
        raise ValueError(f'Unterminated string table: {path}')


def gather(game):
    refs = defaultdict(list)
    extras = []
    for family, rules in WORLD_FIELDS.items():
        root = game / 'world' / family
        files = sorted(root.glob('*.bck' if family == 'books' else '*.xml')) if root.is_dir() else [root]
        for path in files:
            nodes = ET.parse(path).getroot()
            relative = path.relative_to(game).as_posix()
            speaker = nodes.get('In_Game_Name') or nodes.get('Name') if family == 'characters' else None
            book = nodes.find('Info') if family == 'books' else None
            scene = book.get('title') if book is not None else None
            for index, node in enumerate(nodes.iter(), 1):
                for field in rules.get(node.tag, ()):
                    resource = f'{relative}#element={index}/{field}'
                    meta = {'resource': resource, 'group': family, 'text_type': f'{node.tag}.{field}'}
                    if speaker:
                        meta['speaker'] = speaker
                    if scene:
                        meta['scene'] = scene
                    ref = re.fullmatch(r'<stringid:(\d+),(\d+)>', node.get(field + '_stringid', ''))
                    if ref:
                        refs[tuple(map(int, ref.groups()))].append(meta)
                        continue
                    source = node.get(field, '')
                    if not source.strip() or not re.search(r'[A-Za-z]', source):
                        continue
                    if node.tag == 'dialog' and source.lstrip().startswith('SCRIPT '):
                        continue
                    if family == 'books' and node.tag == 'Page':
                        # LF in a book page is the English column wrap. CRLF denotes a paragraph break.
                        source = '\r\n'.join(segment.replace('\n', ' ') for segment in source.split('\r\n'))
                    extras.append((source, meta))

    for table, label in enumerate(TABLE_LABELS, 1):
        relative = f'strings/stringtable{table:02}.txt'
        for number, (_, _, source, _) in enumerate(table_entries(game / relative), 1):
            references = refs.pop((table, number), [])
            meta = {'resource': f'{relative}#stringid={table},{number}', 'group': label, 'text_type': label}
            if references:
                types = sorted({ref['text_type'] for ref in references})
                meta['text_type'] = ', '.join(types)
                speakers = {ref.get('speaker') for ref in references}
                if len(speakers) == 1 and None not in speakers and types == ['dialog.text']:
                    meta['speaker'] = speakers.pop()
            yield source, meta
    if refs:
        raise ValueError(f'Out-of-range string IDs: {list(refs)[:20]}')
    yield from extras

    for number, source in enumerate((game / 'world/tips.txt').read_text('utf-8-sig').splitlines(), 1):
        if source.strip():
            yield source, {'resource': f'world/tips.txt#line={number}', 'group': '载入提示'}
    for index, node in enumerate(ET.parse(game / 'credits.xml').getroot().iter(), 1):
        if node.tag == 'Text' and node.get('style') == 'Group' and node.text and node.text.strip():
            yield node.text, {'resource': f'credits.xml#element={index}/text()', 'group': '制作人员职务'}


def main():
    parser = argparse.ArgumentParser(description='Extract Ember display text and resource identities')
    parser.add_argument('--game', type=Path, default=PROJECT / 'Game')
    parser.add_argument('--output', type=Path, default=PROJECT / 'ember_text.csv')
    args = parser.parse_args()
    source = args.output
    context = source.with_suffix('.context.json')
    if context.exists():
        raise FileExistsError(context)
    rows = list(gather(args.game))
    export_occurrences(
        ({'resource': meta['resource'], 'source': value} for value, meta in rows),
        source, source.with_suffix('.mapping.json'),
    )
    with context.open('x', encoding='utf-8') as stream:
        json.dump({str(i): meta for i, (_, meta) in enumerate(rows, 1)}, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(len(rows), Counter(meta['group'] for _, meta in rows))


if __name__ == '__main__':
    main()
