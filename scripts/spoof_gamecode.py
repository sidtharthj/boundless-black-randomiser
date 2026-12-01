"""
Make a copy of the Boundless Black 2 ROM with its internal gamecode changed
from IMWE -> IREO so the Universal Pokemon Randomizer loads it as Black 2 (USA).
Also recomputes the NDS header CRC16 (offset 0x15E) so the header stays valid.

Usage: python spoof_gamecode.py <input.nds> <output.nds>
"""
import sys, shutil, struct, os

def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc & 0xFFFF

def main():
    src, dst = sys.argv[1], sys.argv[2]
    print(f"Copying {os.path.basename(src)} -> {os.path.basename(dst)} ...")
    shutil.copyfile(src, dst)
    with open(dst, "r+b") as f:
        f.seek(0x0C); old = f.read(4)
        print(f"  current gamecode: {old.decode('latin1')!r}")
        f.seek(0x0C); f.write(b"IREO")
        # recompute header CRC16 over 0x00..0x15D
        f.seek(0); header = f.read(0x15E)
        crc = crc16_modbus(header)
        f.seek(0x15E); f.write(struct.pack("<H", crc))
        print(f"  new gamecode:     'IREO'")
        print(f"  header CRC16 set to {crc:#06x}")
    print("Done.")

if __name__ == "__main__":
    main()
