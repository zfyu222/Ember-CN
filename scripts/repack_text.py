import argparse
import re
from collections import defaultdict
from unicodedata import east_asian_width
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from extract import PROJECT, TABLE_LABELS, gather, table_entries
from workflow_resource_occurrences import ResourceResolver


QUEST_BODY_FIELDS = {'Quest_Text', 'Completed_Text'}
QUEST_LINE_UNITS = 36


def escape_xml(text):
    return escape(text, {'"': '&quot;', "'": '&apos;', '\r': '&#xD;', '\n': '&#xA;', '\t': '&#x9;'})


def wrap_book_page(text, width):
    columns = {350: 37, 375: 38, 600: 57}[width]
    max_units = columns
    opening = '（《〈「『【〔［｛'
    closing = '，。！？；：、）》〉」』】〕］｝…,.!?;:'
    paragraphs = []
    for paragraph in text.split('\r\n'):
        tokens = re.findall(r'[A-Za-z0-9]+(?:[\x27’-][A-Za-z0-9]+)*|.', paragraph)
        lines, line, units = [], [], 0
        for token in tokens:
            weight = sum(2 if east_asian_width(c) in ('W', 'F') else 1 for c in token)
            if line and units + weight > max_units and token not in closing:
                carry = line.pop() if line[-1] in opening else ''
                lines.append(''.join(line).rstrip())
                line = [carry] if carry else []
                units = 2 if carry else 0
            if token.strip() or line:
                line.append(token)
                units += weight
        lines.append(''.join(line).rstrip())
        paragraphs.append('\n'.join(lines))
    return '\r\n'.join(paragraphs)


def wrap_quest_body(text):
    """Add hard line breaks for the quest journal's right-hand text column."""
    opening = '（《〈「『【〔［｛('
    closing = '，。！？；：、）》〉」』】〕］｝…,.!?;:)'
    lines = []
    for paragraph in text.split('\n'):
        if not re.search(r'[\u3400-\u9fff]', paragraph):
            lines.append(paragraph)
            continue
        start = units = 0
        for end, char in enumerate(paragraph):
            weight = 2 if east_asian_width(char) in ('W', 'F') else 1
            if units + weight > QUEST_LINE_UNITS:
                cut = end
                while cut > max(start + 1, end - 3) and (
                    paragraph[cut] in closing or paragraph[cut - 1] in opening
                ):
                    cut -= 1
                lines.append(paragraph[start:cut])
                start = cut
                units = sum(2 if east_asian_width(c) in ('W', 'F') else 1 for c in paragraph[cut:end])
            units += weight
        lines.append(paragraph[start:])
    return '\n'.join(lines)


def quest_body_string_ids(game):
    path = game / 'world/quests.xml'
    uses = defaultdict(set)
    for node in ET.parse(path).iter():
        for field, value in node.attrib.items():
            match = re.fullmatch(r'<stringid:(\d+),(\d+)>', value)
            if match and field.endswith('_stringid'):
                uses[tuple(map(int, match.groups()))].add((node.tag, field.removesuffix('_stringid')))
    body_fields = {('quest', field) for field in QUEST_BODY_FIELDS}
    return {key for key, fields in uses.items() if fields <= body_fields}


def write_tables(game, output, replacements):
    quest_bodies = quest_body_string_ids(game)
    for number in range(1, len(TABLE_LABELS) + 1):
        relative = f'strings/stringtable{number:02}.txt'
        path = game / relative
        original = path.read_bytes()
        chunks = []
        position = 0
        for index, (start, end, _, quoted) in enumerate(table_entries(path), 1):
            text = replacements.pop(f'{relative}#stringid={number},{index}', None)
            if text is None:
                continue
            if (number, index) in quest_bodies:
                text = wrap_quest_body(text)
                if '\n' in text:
                    quoted = True
            if not text.strip() or any(char in text for char in '\0\t|') or text.startswith(('\n', '\r')):
                raise ValueError(f'Invalid Ember record {number},{index}')
            if text.startswith('"') and not quoted:
                quoted = True
            if quoted:
                text = f'"{text}"'
            encoded = text.encode('utf-8')
            if len(encoded) + 1 >= 8192:
                raise ValueError(f'Ember string-table buffer exceeded for {number},{index}')
            chunks.extend((original[position:start], encoded))
            position = end
        chunks.append(original[position:])
        staged = b''.join(chunks)
        if staged != original:
            target = output / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(staged)


def write_xml(game, output, relative, fields):
    # Use Expat offsets to change only verified display fields and preserve XML layout.
    from xml.parsers import expat

    content = (game / relative).read_bytes()
    parser = expat.ParserCreate()
    index = 0
    changes = []
    book_width = None
    attrs = re.compile(rb'''([a-zA-Z_:][\w.:-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')''')

    def start_element(tag, values):
        nonlocal index, book_width
        index += 1
        if tag == 'Info' and relative.startswith('world/books/'):
            book_width = int(values['page_width'])
        base = parser.CurrentByteIndex
        selection = fields.pop(index, None)
        if not selection:
            return
        if 'text()' in selection:
            start = content.index(b'>', base) + 1
            end = content.index(b'<', start)
            changes.append((start, end, escape(selection.pop('text()')).encode('utf-8')))
        if selection:
            # Literal > can occur in attribute values. Match the complete start tag.
            match = re.match(rb'''<[^ \t\r\n>/]+(?:[^>"']|"[^"]*"|'[^']*')*>''', content[base:])
            if not match or not set(selection).issubset(values):
                raise ValueError(f'Missing or malformed XML attributes at {relative}:{index}')
            for item in attrs.finditer(match.group()):
                field = item[1].decode('ascii')
                if field in selection:
                    a, b = item.span(2 if item[2] is not None else 3)
                    translated = selection.pop(field)
                    if book_width is not None and tag == 'Page' and field == 'text':
                        translated = wrap_book_page(translated, book_width)
                    elif relative == 'world/quests.xml' and tag == 'quest' and field in QUEST_BODY_FIELDS:
                        translated = wrap_quest_body(translated)
                    changes.append((base + a, base + b, escape_xml(translated).encode('utf-8')))
            if selection:
                raise ValueError(f'Unmatched XML fields at {relative}:{index}: {selection.keys()}')

    parser.StartElementHandler = start_element
    parser.Parse(content, True)
    if fields:
        raise ValueError(f'Unmatched XML elements in {relative}')
    chunks = []
    position = 0
    for start, end, data in sorted(changes):
        if start < position:
            raise ValueError(f'Overlapping text edits in {relative}')
        chunks.extend((content[position:start], data))
        position = end
    chunks.append(content[position:])
    result = b''.join(chunks)
    ET.fromstring(result)
    target = output / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(result)


def build(game, output, target_csv):
    source = PROJECT / 'ember_text.csv'
    resolver = ResourceResolver(source, target_csv, mapping_path=source.with_suffix('.mapping.json'))
    if not resolver.mapping:
        raise ValueError('Ember extraction mapping is required')
    replacements = {}
    for original, meta in gather(game):
        resource = meta['resource']
        translated = resolver.resolve(resource, original)
        if translated != original:
            replacements[resource] = translated
    resolver.finish()
    output.mkdir(parents=True, exist_ok=False)
    write_tables(game, output, replacements)
    fields = defaultdict(lambda: defaultdict(dict))
    tips = defaultdict(dict)
    for key, value in replacements.items():
        relative, field = key.split('#', 1)
        if field.startswith('line='):
            tips[relative][int(field.removeprefix('line='))] = value
        else:
            index, attribute = field.removeprefix('element=').split('/', 1)
            fields[relative][int(index)][attribute] = value
    for relative, entries in fields.items():
        write_xml(game, output, relative, entries)
    for relative, entries in tips.items():
        original = (game / relative).read_text('utf-8-sig')
        out = []
        endings = re.findall(rb'\r?\n', (game / relative).read_bytes())
        for index, line in enumerate(original.splitlines(), 1):
            value = entries.pop(index, line)
            if '\n' in value or '\r' in value:
                raise ValueError(f'Tip must remain on one physical line: {index}')
            out.append(value.encode('utf-8'))
            if index <= len(endings):
                out.append(endings[index - 1])
        if entries:
            raise ValueError(f'Unmatched tips: {list(entries)}')
        staged = output / relative
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(b''.join(out))
    return len(resolver.seen)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Build staged Ember text resources')
    parser.add_argument('--game', type=Path, default=PROJECT / 'Game')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--translation', type=Path, default=PROJECT / 'ember_text_translated.csv')
    args = parser.parse_args()
    print(f'Wrote {build(args.game, args.output, args.translation)} mapped records')
