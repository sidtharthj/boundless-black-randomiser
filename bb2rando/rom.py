"""
Editable in-memory NDS ROM image.

Most randomization edits are same-length and are written straight into the
buffer. When something has to grow (decompressed arm9/overlays, a rebuilt
NARC), the new data is placed in the ROM's free space (the 0xFF padding at the
end of the 512 MB cartridge image) and the FAT / header / overlay table are
re-pointed at it. This is the same technique the Boundless Black 2 hack itself
uses for its relocated arm9.
"""
import struct
import zlib

from . import lz
from .nds import NDS
from .narc import Narc, build_narc

FILE_ALIGN = 0x200
ARM9_ALIGN = 0x1000
NITROCODE = bytes.fromhex("2106C0DE")


class RomError(Exception):
    pass


def _align(x, a):
    return (x + a - 1) // a * a


def crc16(data) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc & 0xFFFF


class Rom:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            self.buf = bytearray(f.read())
        if len(self.buf) < 0x200:
            raise RomError("file is too small to be an NDS ROM")
        nds = NDS(data=self.buf)
        self.title = nds.title
        self.gamecode = nds.gamecode
        self.paths = nds.paths
        self.fat = [tuple(x) for x in nds.fat]
        self.fat_off = nds.fat_off
        self.input_crc32 = zlib.crc32(self.buf) & 0xFFFFFFFF
        self.free_ptr = self._find_free_start()
        self._arm9 = None
        self._arm9_dirty = False
        self._overlays = {}  # id -> bytearray (decompressed), all considered dirty

    # ---------- free space ----------
    def _find_free_start(self):
        """Offset just past the last non-0xFF byte (true end of data), aligned."""
        end = len(self.buf)
        step = 1 << 20
        mv = memoryview(self.buf)
        while end > 0:
            start = max(0, end - step)
            chunk = mv[start:end]
            if chunk == b"\xff" * (end - start):
                end = start
                continue
            end = start + len(bytes(chunk).rstrip(b"\xff"))
            break
        return _align(end, ARM9_ALIGN)

    def _alloc(self, size, align):
        start = _align(self.free_ptr, align)
        if start + size > len(self.buf):
            raise RomError("not enough free space left in the ROM image")
        self.free_ptr = start + size
        return start

    # ---------- files ----------
    def file_id(self, path):
        return self.paths[path]

    def read_file(self, fid) -> bytes:
        s, e = self.fat[fid]
        return bytes(self.buf[s:e])

    def narc(self, path) -> Narc:
        s, _ = self.fat[self.paths[path]]
        return Narc(self.buf, s)

    def replace_file(self, fid, data: bytes):
        """Replace a FAT file's contents; reuse its slot if it fits, else relocate."""
        s, e = self.fat[fid]
        n = len(data)
        if n <= e - s:
            ns = s
            self.buf[s:s + n] = data
            self.buf[s + n:e] = b"\xff" * (e - s - n)
        else:
            ns = self._alloc(n, FILE_ALIGN)
            self.buf[ns:ns + n] = data
        self.fat[fid] = (ns, ns + n)
        struct.pack_into("<II", self.buf, self.fat_off + fid * 8, ns, ns + n)

    def write_narc(self, path, files):
        old = self.narc(path)
        self.replace_file(self.paths[path],
                          build_narc(files, old.btnf_chunk, old.header_ver))

    # ---------- arm9 ----------
    def arm9(self) -> bytearray:
        """Decompressed arm9 (cached). Call mark_arm9_dirty() after editing."""
        if self._arm9 is None:
            off, _entry, ram, size = struct.unpack_from("<IIII", self.buf, 0x20)
            raw = bytes(self.buf[off:off + size])
            mp = raw.find(NITROCODE)
            if mp < 0:
                raise RomError("arm9 module params not found")
            mp -= 0x1C
            cse = struct.unpack_from("<I", raw, mp + 0x14)[0]
            if cse:
                end = cse - ram
                dec = bytearray(lz.blz_decompress(raw[:end]) + raw[end:])
                struct.pack_into("<I", dec, mp + 0x14, 0)  # now stored uncompressed
            else:
                dec = bytearray(raw)
            self._arm9 = dec
        return self._arm9

    def mark_arm9_dirty(self):
        self._arm9_dirty = True

    # ---------- overlays ----------
    def _overlay_entry(self, ovl_id):
        tbl, size = struct.unpack_from("<II", self.buf, 0x50)
        for i in range(size // 32):
            eo = tbl + i * 32
            if struct.unpack_from("<I", self.buf, eo)[0] == ovl_id:
                return eo
        raise RomError(f"overlay {ovl_id} not found")

    def overlay(self, ovl_id) -> bytearray:
        """Decompressed overlay (cached, written back on save)."""
        if ovl_id not in self._overlays:
            eo = self._overlay_entry(ovl_id)
            fid = struct.unpack_from("<I", self.buf, eo + 24)[0]
            flags = struct.unpack_from("<I", self.buf, eo + 28)[0]
            data = self.read_file(fid)
            if flags & 0x01000000:
                data = lz.blz_decompress(data)
            self._overlays[ovl_id] = bytearray(data)
        return self._overlays[ovl_id]

    # ---------- save ----------
    def _flush(self):
        if self._arm9_dirty:
            data = bytes(self._arm9)
            off = self._alloc(len(data), ARM9_ALIGN)
            self.buf[off:off + len(data)] = data
            struct.pack_into("<I", self.buf, 0x20, off)
            struct.pack_into("<I", self.buf, 0x2C, len(data))
            self._arm9_dirty = False
        for ovl_id, data in self._overlays.items():
            eo = self._overlay_entry(ovl_id)
            fid = struct.unpack_from("<I", self.buf, eo + 24)[0]
            self.replace_file(fid, bytes(data))
            flags = struct.unpack_from("<I", self.buf, eo + 28)[0]
            # clear "compressed" bit and compressed-size field
            struct.pack_into("<I", self.buf, eo + 28, flags & ~0x01FFFFFF)
        self._overlays = {}
        used = _align(self.free_ptr, 4)
        hdr_fields = (0x80, 0x210) if self.buf[0x12] & 0x02 else (0x80,)  # 0x210 = DSi total
        for hoff in hdr_fields:
            if struct.unpack_from("<I", self.buf, hoff)[0] < used:
                struct.pack_into("<I", self.buf, hoff, used)
        struct.pack_into("<H", self.buf, 0x15E, crc16(self.buf[:0x15E]))

    def save(self, path):
        self._flush()
        with open(path, "wb") as f:
            f.write(self.buf)
        return zlib.crc32(self.buf) & 0xFFFFFFFF
