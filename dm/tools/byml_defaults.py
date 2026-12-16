"""Apply guarded integer edits to a BYML file in the RomFS (Nintendo's binary YAML, version 2-7, little-endian), zstd-compressed when its name ends in .zs.
byml_defaults.tsv: the file's RomFS path on the first data row, then one row per edit: the node path (dictionary keys and array indices joined by /), its original
integer and its new integer. Only inline integers (int32, uint32) are edited, in place, so every other byte of the file stays as the game shipped it."""
from pathlib import PurePosixPath
import struct
import subprocess

ZSTD_MAGIC = b'\x28\xb5\x2f\xfd'
INT, UINT, DICT, ARRAY, STRING_TABLE = 0xD1, 0xD3, 0xC1, 0xC0, 0xC2


def config_path(settings):
    if len(settings) < 2 or len(settings[0]) != 1:
        raise ValueError('expected a BYML path followed by node path, original and new value rows')
    name, = settings[0]
    path = PurePosixPath(name)
    if not path.parts or path.is_absolute() or '..' in path.parts:
        raise ValueError(f'expected a relative BYML path, got {name!r}')
    return path.as_posix()


def _u24(d, o):
    return int.from_bytes(d[o:o + 3], 'little')


def _keys(d, off):
    if not off: return []
    if d[off] != STRING_TABLE: raise ValueError('BYML key table is not a string table')
    n = _u24(d, off + 1)
    offs = struct.unpack_from(f'<{n + 1}I', d, off + 4)
    return [d[off + o:d.index(b'\0', off + o)].decode() for o in offs[:n]]


def slots(d):
    """{node path: (type, offset of its 4-byte value)} of every inline integer of a BYML document"""
    if d[:2] != b'YB' or not 2 <= struct.unpack_from('<H', d, 2)[0] <= 7:
        raise ValueError('not a little-endian BYML document of version 2-7')
    key_off, _, root = struct.unpack_from('<III', d, 4)
    keys, out, todo = _keys(d, key_off), {}, [(root, d[root], '')] if root else []
    while todo:
        off, kind, path = todo.pop()
        n = _u24(d, off + 1)
        if kind == DICT:
            items = [(path + keys[_u24(d, off + 4 + 8 * i)], d[off + 7 + 8 * i], off + 8 + 8 * i) for i in range(n)]
        elif kind == ARRAY:
            base = off + 4 + ((n + 3) & ~3)
            items = [(path + str(i), d[off + 4 + i], base + 4 * i) for i in range(n)]
        else:
            continue   # hash dictionaries of version 7 are left alone: no edit has needed one
        for p, t, v in items:
            if t in (DICT, ARRAY): todo.append((struct.unpack_from('<I', d, v)[0], t, p + '/'))
            elif t in (INT, UINT): out[p] = (t, v)
    return out


def apply(data, settings):
    packed = data.startswith(ZSTD_MAGIC)
    doc = bytearray(subprocess.run(['zstd', '-d', '-c', '-q'], input=data, capture_output=True, check=True).stdout if packed else data)
    found, seen = slots(doc), set()
    for path, original, updated in settings[1:]:
        if path in seen or path not in found:
            raise ValueError(f'BYML rule for {path!r}: duplicate, or no integer node there')
        seen.add(path)
        kind, at = found[path]
        fmt = '<i' if kind == INT else '<I'
        before, after = int(original), int(updated)
        struct.pack(fmt, after)   # in range for the node's type
        now = struct.unpack_from(fmt, doc, at)[0]
        if now not in (before, after):
            raise ValueError(f'unrecognized BYML value for {path}: {now}')
        struct.pack_into(fmt, doc, at, after)
    doc = bytes(doc)
    if not packed: return doc
    if doc == subprocess.run(['zstd', '-d', '-c', '-q'], input=data, capture_output=True, check=True).stdout: return data   # nothing changed: the game's own bytes
    # Keep the frame's content size (Ocarina of Time sizes its buffer from it and crashed at start without it) and the game's checksum choice
    check = '--check' if data[4] & 4 else '--no-check'
    return subprocess.run(['zstd', '-19', '-c', '-q', check, f'--stream-size={len(doc)}'], input=doc, capture_output=True, check=True).stdout
