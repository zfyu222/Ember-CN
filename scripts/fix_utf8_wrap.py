"""Patch the Ember 1.046 text-width helper to copy complete UTF-8 prefixes."""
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


def assemble():
    with tempfile.TemporaryDirectory(prefix='ember-utf8-') as folder:
        obj = Path(folder) / 'copy.o'
        binary = obj.with_suffix('.bin')
        source = Path(__file__).with_name('utf8_width_prefix.s')
        subprocess.run(['as', '--32', '-o', str(obj), str(source)], check=True)
        subprocess.run(['objcopy', '-O', 'binary', '-j', '.text', str(obj), str(binary)], check=True)
        return binary.read_bytes()


def build(original, code):
    if hashlib.sha256(original).hexdigest() != ORIGINAL_SHA256:
        raise ValueError('Expected untouched Steam Build 2430629 Ember.exe')
    pe = pefile.PE(data=original)
    section = next(section for section in pe.sections if section.Name.rstrip(b'\0') == b'.text')
    size = section.Misc_VirtualSize
    cave_rva = section.VirtualAddress + size
    cave_offset = section.PointerToRawData + size
    call_offset = pe.get_offset_from_rva(CALL_RVA)
    if original[call_offset:call_offset + 6] != ORIGINAL_CALL:
        raise ValueError('Expected the original cdecl strncpy call at the wrap site')
    if len(code) > section.SizeOfRawData - size or any(original[cave_offset:cave_offset + len(code)]):
        raise ValueError('The UTF-8 routine does not fit unused file-backed code padding')
    # The old indirect call's absolute IAT operand has a HIGHLOW fixup.
    # The new relative call must not be adjusted when the EXE is rebased.
    fixups = [entry for block in pe.DIRECTORY_ENTRY_BASERELOC for entry in block.entries
              if CALL_RVA <= entry.rva < CALL_RVA + 6 and entry.type != 0]
    if len(fixups) != 1 or fixups[0].rva != CALL_RVA + 2 or fixups[0].type != 3:
        raise ValueError('Unexpected relocation at the call site')
    fixup = fixups[0]
    offset = fixup.struct.get_file_offset()
    old_fixup = struct.unpack_from('<H', original, offset)[0]
    if (old_fixup >> 12) != 3:
        raise ValueError('Incorrect relocation offset')
    patched = bytearray(original)
    patched[call_offset:call_offset + 6] = b'\xe8' + struct.pack('<i', cave_rva - (CALL_RVA + 5)) + b'\x90'
    patched[cave_offset:cave_offset + len(code)] = code
    struct.pack_into('<I', patched, section.get_field_absolute_offset('Misc_VirtualSize'), size + len(code))
    struct.pack_into('<H', patched, offset, old_fixup & 0xfff)
    check = pefile.PE(data=bytes(patched))
    encoded_target = CALL_RVA + 5 + struct.unpack_from('<i', patched, call_offset + 1)[0]
    if encoded_target != cave_rva or check.get_offset_from_rva(cave_rva) != cave_offset:
        raise ValueError('Patched call target is not mapped as expected')
    if any(entry.type != 0 and CALL_RVA <= entry.rva < CALL_RVA + 6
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
    print(f'{len(code)} code bytes; SHA-256 {hashlib.sha256(data).hexdigest()}')
