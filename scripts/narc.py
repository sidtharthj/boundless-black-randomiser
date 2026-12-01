"""
NARC archive parser for NDS Pokemon games.

A NARC is Nitro's archive format:
  header    : 'NARC' (4), BOM+ver (4), filesize (4), headersize u16, nchunks u16
  BTAF      : 'BTAF' (4), chunksize (4), nFiles u32, then nFiles * (start u32, end u32)
              offsets are relative to the start of the GMIF image-data block
  BTNF      : 'BTNF' (4), chunksize (4), [filename table, usually empty]
  GMIF      : 'GMIF' (4), chunksize (4), <image data = concatenated sub-files>

This class resolves each sub-file to an ABSOLUTE offset inside the whole ROM,
given the NARC's own base offset in the ROM. That lets us edit sub-file bytes
in place without rebuilding anything.
"""
import struct

class Narc:
    def __init__(self, rom: bytes, base: int):
        """rom = full ROM bytes; base = absolute offset of this NARC in the ROM."""
        self.rom = rom
        self.base = base
        if rom[base:base+4] != b"NARC":
            raise ValueError(f"not a NARC at {base:#x}: {rom[base:base+4]!r}")
        # BTAF chunk at base+0x10
        btaf = base + 0x10
        assert rom[btaf:btaf+4] == b"BTAF", rom[btaf:btaf+4]
        self.nfiles = struct.unpack_from("<I", rom, btaf + 8)[0]
        fat_entries = btaf + 12
        self.entries = []  # (rel_start, rel_end)
        for i in range(self.nfiles):
            s, e = struct.unpack_from("<II", rom, fat_entries + i * 8)
            self.entries.append((s, e))
        btaf_size = struct.unpack_from("<I", rom, btaf + 4)[0]
        # BTNF chunk follows BTAF
        btnf = btaf + btaf_size
        assert rom[btnf:btnf+4] == b"BTNF", rom[btnf:btnf+4]
        btnf_size = struct.unpack_from("<I", rom, btnf + 4)[0]
        # GMIF chunk follows BTNF
        gmif = btnf + btnf_size
        assert rom[gmif:gmif+4] == b"GMIF", rom[gmif:gmif+4]
        self.img_data = gmif + 8  # absolute offset where sub-file data begins

    def count(self):
        return self.nfiles

    def abs_range(self, i):
        """Absolute (start, end) byte offset of sub-file i inside the ROM."""
        s, e = self.entries[i]
        return self.img_data + s, self.img_data + e

    def read(self, i) -> bytes:
        s, e = self.abs_range(i)
        return self.rom[s:e]

    def size(self, i):
        s, e = self.entries[i]
        return e - s
