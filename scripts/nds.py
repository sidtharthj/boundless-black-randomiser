"""
Minimal NDS ROM filesystem reader for Pokemon Gen5 (BW2) ROMs.
Parses the header -> FNT (filename table) -> FAT (file allocation table),
builds a path -> (fileId, offset, size) map, and can extract files.

Usage:
  python nds.py tree <rom.nds>          # print full path tree with sizes
  python nds.py list <rom.nds> <prefix> # list files under a path prefix
  python nds.py extract <rom.nds> <path> <out>  # extract one file by path
  python nds.py dump <rom.nds> <outdir> # extract the entire filesystem
"""
import sys, struct, os

class NDS:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            self.data = f.read()
        d = self.data
        self.title = d[0:12].split(b"\x00")[0].decode("latin1")
        self.gamecode = d[12:16].decode("latin1")
        self.fnt_off = struct.unpack_from("<I", d, 0x40)[0]
        self.fnt_size = struct.unpack_from("<I", d, 0x44)[0]
        self.fat_off = struct.unpack_from("<I", d, 0x48)[0]
        self.fat_size = struct.unpack_from("<I", d, 0x4C)[0]
        self._parse_fat()
        self._parse_fnt()

    def _parse_fat(self):
        self.fat = []  # list of (start, end)
        n = self.fat_size // 8
        for i in range(n):
            s, e = struct.unpack_from("<II", self.data, self.fat_off + i * 8)
            self.fat.append((s, e))

    def _parse_fnt(self):
        # Build path -> fileId. Directories identified by id with high bit (0xF000+).
        d = self.data
        base = self.fnt_off
        # main table entry 0 describes root
        def dir_entry(dir_id):
            off = base + (dir_id & 0xFFF) * 8
            sub_off = struct.unpack_from("<I", d, off)[0]
            first_file = struct.unpack_from("<H", d, off + 4)[0]
            parent_or_total = struct.unpack_from("<H", d, off + 6)[0]
            return sub_off, first_file, parent_or_total

        self.paths = {}  # path -> fileId
        self.dirs = {}   # path -> dir_id

        def walk(dir_id, prefix):
            sub_off, first_file, _ = dir_entry(dir_id)
            p = base + sub_off
            file_id = first_file
            while True:
                typelen = d[p]; p += 1
                if typelen == 0:
                    break
                is_dir = bool(typelen & 0x80)
                nlen = typelen & 0x7F
                name = d[p:p+nlen].decode("latin1"); p += nlen
                if is_dir:
                    child_id = struct.unpack_from("<H", d, p)[0]; p += 2
                    cpath = prefix + "/" + name
                    self.dirs[cpath] = child_id
                    walk(child_id, cpath)
                else:
                    fpath = prefix + "/" + name
                    self.paths[fpath] = file_id
                    file_id += 1

        self.dirs[""] = 0xF000
        walk(0xF000, "")

    def file_size(self, path):
        fid = self.paths[path]
        s, e = self.fat[fid]
        return e - s

    def file_bytes(self, path):
        fid = self.paths[path]
        s, e = self.fat[fid]
        return self.data[s:e]

def narc_filecount(blob):
    # NARC: 'NARC' magic; FATB chunk after 0x10 header. FATB at 0x10: 'BTAF', then
    # u32 size, u16? Actually standard: header 16 bytes, then FATB: magic 'BTAF'(4),
    # size(4), nFiles(4). Return nFiles.
    if blob[:4] != b"NARC":
        return None
    # FATB chunk starts at 0x10
    if blob[0x10:0x14] != b"BTAF":
        return None
    nfiles = struct.unpack_from("<I", blob, 0x18)[0]
    return nfiles

def main():
    cmd = sys.argv[1]
    rom = NDS(sys.argv[2])
    if cmd == "tree":
        print(f"# {rom.path}")
        print(f"# title={rom.title!r} gamecode={rom.gamecode!r} nfiles={len(rom.paths)}")
        for path in sorted(rom.paths):
            print(f"{rom.file_size(path):>10}  {path}")
    elif cmd == "list":
        prefix = sys.argv[3]
        for path in sorted(rom.paths):
            if path.startswith(prefix):
                blob = rom.file_bytes(path)
                nf = narc_filecount(blob)
                tag = f"  NARC files={nf}" if nf is not None else ""
                print(f"{rom.file_size(path):>10}  {path}{tag}")
    elif cmd == "extract":
        path, out = sys.argv[3], sys.argv[4]
        with open(out, "wb") as f:
            f.write(rom.file_bytes(path))
        print(f"wrote {out} ({rom.file_size(path)} bytes)")
    elif cmd == "dump":
        outdir = sys.argv[3]
        for path in sorted(rom.paths):
            dst = os.path.join(outdir, path.lstrip("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(rom.file_bytes(path))
        print(f"dumped {len(rom.paths)} files to {outdir}")

if __name__ == "__main__":
    main()
