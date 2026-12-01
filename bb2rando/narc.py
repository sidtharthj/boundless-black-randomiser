"""
NARC archive parser + builder (Nitro archive format).

  header : 'NARC', BOM+version (4), filesize u32, headersize u16, nchunks u16
  BTAF   : 'BTAF', size u32, nFiles u16 + pad u16, nFiles * (start u32, end u32)
           (offsets relative to the start of the GMIF image data)
  BTNF   : 'BTNF', size u32, filename table (usually just an empty root)
  GMIF   : 'GMIF', size u32, concatenated sub-file data

`Narc` resolves sub-files to ABSOLUTE offsets in a larger buffer (the whole
ROM), so callers can edit sub-file bytes in place. It does not copy the buffer.
`build_narc` produces a fresh archive when a sub-file changes size.
"""
import struct


class Narc:
    def __init__(self, buf, base: int):
        self.buf = buf
        self.base = base
        if bytes(buf[base:base + 4]) != b"NARC":
            raise ValueError(f"not a NARC at {base:#x}")
        btaf = base + 0x10
        if bytes(buf[btaf:btaf + 4]) != b"BTAF":
            raise ValueError("NARC missing BTAF")
        btaf_size = struct.unpack_from("<I", buf, btaf + 4)[0]
        self.nfiles = struct.unpack_from("<H", buf, btaf + 8)[0]
        self.entries = [struct.unpack_from("<II", buf, btaf + 12 + i * 8)
                        for i in range(self.nfiles)]
        btnf = btaf + btaf_size
        if bytes(buf[btnf:btnf + 4]) != b"BTNF":
            raise ValueError("NARC missing BTNF")
        btnf_size = struct.unpack_from("<I", buf, btnf + 4)[0]
        self.btnf_chunk = bytes(buf[btnf:btnf + btnf_size])
        gmif = btnf + btnf_size
        if bytes(buf[gmif:gmif + 4]) != b"GMIF":
            raise ValueError("NARC missing GMIF")
        self.img_data = gmif + 8
        self.header_ver = bytes(buf[base + 4:base + 8])

    def count(self):
        return self.nfiles

    def abs_range(self, i):
        s, e = self.entries[i]
        return self.img_data + s, self.img_data + e

    def read(self, i) -> bytes:
        s, e = self.abs_range(i)
        return bytes(self.buf[s:e])

    def size(self, i):
        s, e = self.entries[i]
        return e - s

    def files(self):
        return [self.read(i) for i in range(self.nfiles)]


def build_narc(files, btnf_chunk=None, header_ver=b"\xfe\xff\x00\x01") -> bytes:
    """Build a NARC from a list of sub-file byte strings (4-byte aligned, 0xFF padded)."""
    if btnf_chunk is None:
        # empty filename table: root dir entry {offset=4, first file=0, ndirs=1}
        btnf_chunk = b"BTNF" + struct.pack("<I", 16) + struct.pack("<IHH", 4, 0, 1)
    data = bytearray()
    table = bytearray()
    for f in files:
        start = len(data)
        data += f
        end = len(data)
        table += struct.pack("<II", start, end)
        while len(data) % 4:
            data.append(0xFF)
    btaf = b"BTAF" + struct.pack("<IHH", 12 + len(table), len(files), 0) + bytes(table)
    gmif = b"GMIF" + struct.pack("<I", 8 + len(data)) + bytes(data)
    total = 16 + len(btaf) + len(btnf_chunk) + len(gmif)
    header = b"NARC" + header_ver + struct.pack("<IHH", total, 16, 3)
    return header + btaf + btnf_chunk + gmif
