"""Build Ember 1.046 UTF-8 layout, text conversion and companion lookup fixes."""
import argparse
import hashlib
import struct
import subprocess
import tempfile
from pathlib import Path

import pefile

ORIGINAL_SHA256 = '74eb26e6c3819e842f87f36fbfd031bb4fe780204337ad788e2ca59e0eb772ac'
CALL_RVA = 0x8FB16
ORIGINAL_CALL = bytes.fromhex('ff15f4116600')
TEXT_FALLBACK_RVA = 0x8A2A0
FALLBACK_PROLOGUE = bytes.fromhex('558bec6aff')
WRAP_HOOK_RVA = 0x8FACE
WRAP_HOOK_BYTES = bytes.fromhex('33ff33f6899d94f7ffff')
PARTY_CALL_RVA = 0x111F01
PARTY_CALL_BYTES = bytes.fromhex('ff1588136600')
PARTY_JUMPS = {
    'nearby_party_entry': (0x137E21, bytes.fromhex('837b14108bc8')),
    'coren_return_entry': (0x10D5F0, bytes.fromhex('8bc883791410')),
    'corra_return_entry': (0x10D6DC, bytes.fromhex('8bc883791410')),
    'zannon_return_entry': (0x10D771, bytes.fromhex('8bc8c74424701b000000')),
}


def assemble(name='utf8_width_prefix.s', definitions=()):
    with tempfile.TemporaryDirectory(prefix='ember-utf8-') as folder:
        obj = Path(folder) / 'copy.o'
        binary = obj.with_suffix('.bin')
        source = Path(__file__).with_name(name)
        subprocess.run(['as', '--32', *definitions, '-o', str(obj), str(source)], check=True)
        subprocess.run(['objcopy', '-O', 'binary', '-j', '.text', str(obj), str(binary)], check=True)
        return binary.read_bytes()


def build_wrap_code(rva):
    with tempfile.TemporaryDirectory(prefix='ember-wrap-') as folder:
        source_dir = Path(__file__).parent
        combined = Path(folder) / 'combined.s'
        obj = Path(folder) / 'wrap.o'
        binary = Path(folder) / 'wrap.bin'
        sources = Path(folder) / 'native.c'
        generated = sources.with_suffix('.s')
        sources.write_text('#include "cjk_wrap.c"\n#include "party_lookup.c"\n', 'ascii')
        subprocess.run(
            ['gcc', '-m32', '-Os', '-S', '-ffreestanding', '-fno-jump-tables',
             '-fno-asynchronous-unwind-tables', '-fno-stack-protector',
             '-mpreferred-stack-boundary=2', '-I', str(source_dir), '-o', str(generated), str(sources)],
            check=True,
        )
        combined.write_bytes((source_dir / 'cjk_wrap_entry.s').read_bytes() + b'\n.att_syntax\n' + generated.read_bytes())
        subprocess.run(['as', '--32', '--defsym', f'WRAP_RVA={rva}', '-o', str(obj), str(combined)], check=True)
        relocations = subprocess.check_output(['objdump', '-r', str(obj)], text=True)
        if 'RELOCATION RECORDS' in relocations:
            raise ValueError(f'Unresolved relocations in wrap code:\n{relocations}')
        symbols = subprocess.check_output(['nm', '--defined-only', str(obj)], text=True)
        expected = {'party_lookup_entry', *PARTY_JUMPS}
        offsets = {}
        for line in symbols.splitlines():
            fields = line.split()
            if len(fields) == 3 and fields[2] in expected:
                offsets[fields[2]] = int(fields[0], 16)
        if offsets.keys() != expected:
            raise ValueError('A party lookup entry is missing')
        subprocess.run(['objcopy', '-O', 'binary', '-j', '.text', str(obj), str(binary)], check=True)
        return binary.read_bytes(), offsets


def align(value, boundary):
    return ((value + boundary - 1) // boundary) * boundary


def add_wrap_section(pe, patched):
    opt = pe.OPTIONAL_HEADER
    rva = opt.SizeOfImage
    code, offsets = build_wrap_code(rva)
    section_offset = pe.sections[-1].get_file_offset() + 40
    raw_offset = len(patched)
    raw_size = align(len(code), opt.FileAlignment)
    if (section_offset + 40 > opt.SizeOfHeaders or any(patched[section_offset:section_offset + 40]) or
            pe.get_overlay_data_start_offset() is not None or raw_offset % opt.FileAlignment):
        raise ValueError('No space for a file-backed wrap section')
    struct.pack_into('<8s6I2HI', patched, section_offset, b'.cnwrap', len(code), rva,
                     raw_size, raw_offset, 0, 0, 0, 0, 0x60000020)
    struct.pack_into('<H', patched, pe.FILE_HEADER.get_field_absolute_offset('NumberOfSections'), len(pe.sections) + 1)
    struct.pack_into('<I', patched, opt.get_field_absolute_offset('SizeOfCode'), opt.SizeOfCode + raw_size)
    struct.pack_into('<I', patched, opt.get_field_absolute_offset('SizeOfImage'),
                     align(rva + len(code), opt.SectionAlignment))
    patched.extend(code.ljust(raw_size, b'\0'))
    return rva, {name: rva + offset for name, offset in offsets.items()}


def replace_indirect_call(pe, patched, rva, expected, target):
    offset = pe.get_offset_from_rva(rva)
    if patched[offset:offset + 6] != expected:
        raise ValueError(f'Unexpected indirect call at {rva:#x}')
    # The original absolute IAT operand is rebased. Its relative replacement is not.
    fixups = [entry for block in pe.DIRECTORY_ENTRY_BASERELOC for entry in block.entries
              if rva <= entry.rva < rva + 6 and entry.type != 0]
    if len(fixups) != 1 or fixups[0].rva != rva + 2 or fixups[0].type != 3:
        raise ValueError(f'Unexpected relocation at {rva:#x}')
    fixup_offset = fixups[0].struct.get_file_offset()
    old_fixup = struct.unpack_from('<H', patched, fixup_offset)[0]
    if (old_fixup >> 12) != 3:
        raise ValueError('Incorrect relocation offset')
    patched[offset:offset + 6] = b'\xe8' + struct.pack('<i', target - (rva + 5)) + b'\x90'
    struct.pack_into('<H', patched, fixup_offset, old_fixup & 0xfff)


def replace_with_jump(pe, patched, rva, expected, target):
    offset = pe.get_offset_from_rva(rva)
    if patched[offset:offset + len(expected)] != expected:
        raise ValueError(f'Unexpected code at {rva:#x}')
    if any(entry.type and rva <= entry.rva < rva + len(expected)
           for block in pe.DIRECTORY_ENTRY_BASERELOC for entry in block.entries):
        raise ValueError(f'Unexpected relocation in jump site {rva:#x}')
    patched[offset:offset + len(expected)] = (
        b'\xe9' + struct.pack('<i', target - (rva + 5)) + b'\x90' * (len(expected) - 5)
    )


def build(original, code):
    if hashlib.sha256(original).hexdigest() != ORIGINAL_SHA256:
        raise ValueError('Expected untouched Steam Build 2430629 Ember.exe')
    pe = pefile.PE(data=original)
    section = next(section for section in pe.sections if section.Name.rstrip(b'\0') == b'.text')
    size = section.Misc_VirtualSize
    cave_rva = section.VirtualAddress + size
    cave_offset = section.PointerToRawData + size
    call_offset = pe.get_offset_from_rva(CALL_RVA)
    fallback_offset = pe.get_offset_from_rva(TEXT_FALLBACK_RVA)
    fallback_rva = cave_rva + len(code)
    fallback = assemble('utf8_text_fallback.s', ('--defsym', f'FALLBACK_RVA={fallback_rva}'))
    payload = code + fallback
    if original[fallback_offset:fallback_offset + 5] != FALLBACK_PROLOGUE:
        raise ValueError('Expected the original fastcall text fallback prologue')
    if len(payload) > section.SizeOfRawData - size or any(original[cave_offset:cave_offset + len(payload)]):
        raise ValueError('The UTF-8 routines do not fit unused file-backed code padding')
    patched = bytearray(original)
    replace_indirect_call(pe, patched, CALL_RVA, ORIGINAL_CALL, cave_rva)
    patched[fallback_offset:fallback_offset + 5] = b'\xe9' + struct.pack('<i', fallback_rva - (TEXT_FALLBACK_RVA + 5))
    patched[cave_offset:cave_offset + len(payload)] = payload
    struct.pack_into('<I', patched, section.get_field_absolute_offset('Misc_VirtualSize'), size + len(payload))
    wrap_rva, party_entries = add_wrap_section(pe, patched)
    replace_indirect_call(pe, patched, PARTY_CALL_RVA, PARTY_CALL_BYTES, party_entries['party_lookup_entry'])
    replace_with_jump(pe, patched, WRAP_HOOK_RVA, WRAP_HOOK_BYTES, wrap_rva)
    for name, (rva, expected) in PARTY_JUMPS.items():
        replace_with_jump(pe, patched, rva, expected, party_entries[name])
    check = pefile.PE(data=bytes(patched))
    encoded_target = CALL_RVA + 5 + struct.unpack_from('<i', patched, call_offset + 1)[0]
    if encoded_target != cave_rva or check.get_offset_from_rva(cave_rva) != cave_offset:
        raise ValueError('Patched call target is not mapped as expected')
    if check.get_offset_from_rva(fallback_rva) != cave_offset + len(code):
        raise ValueError('Patched fallback is not mapped as expected')
    if fallback_rva != TEXT_FALLBACK_RVA + 5 + struct.unpack_from('<i', patched, fallback_offset + 1)[0]:
        raise ValueError('Patched fallback jump target differs from the assembled route')
    if check.get_offset_from_rva(wrap_rva) != len(original) or check.sections[-1].Name.rstrip(b'\0') != b'.cnwrap':
        raise ValueError('Patched caption wrap entry does not match the new executable section')
    if any(entry.type != 0 and (CALL_RVA <= entry.rva < CALL_RVA + 6 or
                               PARTY_CALL_RVA <= entry.rva < PARTY_CALL_RVA + 6)
           for block in check.DIRECTORY_ENTRY_BASERELOC for entry in block.entries):
        raise ValueError('Stale relocation still present')
    return bytes(patched)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('original', type=Path)
    cli.add_argument('output', type=Path)
    cli.add_argument('--test-code', type=Path, help='Write raw assembled body for a separate x86 test')
    args = cli.parse_args()
    code = assemble()
    data = build(args.original.read_bytes(), code)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as output:
        output.write(data)
    if args.test_code:
        with args.test_code.open('xb') as output:
            output.write(code)
    print(f'SHA-256 {hashlib.sha256(data).hexdigest()}')
