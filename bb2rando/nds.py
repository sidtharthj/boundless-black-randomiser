"""
Minimal NDS ROM filesystem reader.

Parses the header -> FNT (filename table) -> FAT (file allocation table) and
builds a path -> file-id map. Works directly on a bytes/bytearray buffer (no
copy), so the Rom editor can share one in-memory image.
"""
import struct


class NDS:
    def __init__(self, path=None, data=None):
        if data is None:
            with open(path, "rb") as f:
                data = f.read()
        self.path = path
        self.data = data
        d = data
        self.title = bytes(d[0:12]).split(b"\x00")[0].decode("latin1")
        self.gamecode = bytes(d[12:16]).decode("latin1")
        self.fnt_off, self.fnt_size, self.fat_off, self.fat_size = struct.unpack_from("<IIII", d, 0x40)
        self.fat = [struct.unpack_from("<II", d, self.fat_off + i * 8)
                    for i in range(self.fat_size // 8)]
        self.paths = {}
        self._walk(0xF000, "")

    def _walk(self, dir_id, prefix):
        d, base = self.data, self.fnt_off
        off = base + (dir_id & 0xFFF) * 8
        sub_off = struct.unpack_from("<I", d, off)[0]
        file_id = struct.unpack_from("<H", d, off + 4)[0]
        p = base + sub_off
        while True:
            typelen = d[p]; p += 1
            if typelen == 0:
                break
            nlen = typelen & 0x7F
            name = bytes(d[p:p + nlen]).decode("latin1"); p += nlen
            if typelen & 0x80:
                child = struct.unpack_from("<H", d, p)[0]; p += 2
                self._walk(child, prefix + "/" + name)
            else:
                self.paths[prefix + "/" + name] = file_id
                file_id += 1

    def file_size(self, path):
        s, e = self.fat[self.paths[path]]
        return e - s

    def file_bytes(self, path):
        s, e = self.fat[self.paths[path]]
        return bytes(self.data[s:e])
