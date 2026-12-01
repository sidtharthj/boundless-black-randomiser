"""
Gen 5 (BW/BW2) text decoder — read path only.

Ported from PPTxtHandler.readTexts (Universal Pokemon Randomizer ZX). Gen5
stores text in NARC "banks"; each string is a run of 16-bit chars XOR-encrypted
with a rolling key derived from the final char, optionally LZ-style compressed
when the first char is 0xF100. We only need to read (e.g. Pokemon names) so the
compress/encrypt write path is omitted.
"""
import struct

def _w(ds, o):   # u16 LE
    return struct.unpack_from("<H", ds, o)[0]

def _l(ds, o):   # u32 LE
    return struct.unpack_from("<I", ds, o)[0]

def _decompress(chars):
    uncomp = []
    j = 1
    shift1 = 0
    trans = 0
    while True:
        tmp = chars[j] >> shift1
        if shift1 >= 0x10:
            shift1 -= 0x10
            if shift1 > 0:
                tmp1 = (trans | ((chars[j] << (9 - shift1)) & 0x1FF))
                if (tmp1 & 0xFF) == 0xFF:
                    break
                if tmp1 not in (0x0, 0x1):
                    uncomp.append(tmp1)
        else:
            tmp1 = ((chars[j] >> shift1) & 0x1FF)
            if (tmp1 & 0xFF) == 0xFF:
                break
            if tmp1 not in (0x0, 0x1):
                uncomp.append(tmp1)
            shift1 += 9
            if shift1 < 0x10:
                trans = ((chars[j] >> shift1) & 0x1FF)
                shift1 += 9
            j += 1
    return uncomp

def read_texts(ds):
    """Decode one NARC text bank (bytes) -> list[str]. Stops each string at the
    0xFFFF terminator; non-printable control codes become ''."""
    num_sections = _w(ds, 0)
    num_entries = _w(ds, 2)
    pos = 12
    if num_sections <= 0:
        return []
    section_offset = []
    for _ in range(num_sections):
        section_offset.append(_l(ds, pos)); pos += 4
    i = 0
    pos = section_offset[i]
    pos += 4  # section size
    table_offsets, char_counts = [], []
    for _ in range(num_entries):
        table_offsets.append(_l(ds, pos)); pos += 4
        char_counts.append(_w(ds, pos)); pos += 2
        pos += 2  # unknown
    out = []
    for j in range(num_entries):
        cc = char_counts[j]
        pos = section_offset[i] + table_offsets[j]
        enc = [_w(ds, pos + 2 * k) for k in range(cc)]
        if cc == 0:
            out.append(""); continue
        key = enc[cc - 1] ^ 0xFFFF
        for k in range(cc - 1, -1, -1):
            enc[k] ^= key
            key = ((key >> 3) | (key << 13)) & 0xFFFF
        if enc and enc[0] == 0xF100:
            enc = _decompress(enc)
        sb = []
        for c in enc:
            if c == 0xFFFF:
                break
            if 20 < c <= 0xFFF0:
                try:
                    sb.append(chr(c))
                except ValueError:
                    pass
        out.append("".join(sb))
    return out
