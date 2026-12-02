"""
Boundless Black 2 save ability-cleaner (temporary workaround).

The hack stores expanded-dex Pokemon (Paradox etc.) abilities in a 2-byte
"extended ability" field at decrypted PK5 offset 0x46. For some of those mons
the hack left an unnamed placeholder there, which the game shows as "--" and
which the randomiser cannot rewrite. When 0x46 is 0 the game falls back to the
normal 1-byte ability at 0x15 (which the randomiser DID randomise to a real,
named ability).

This tool scans every party Pokemon in a .sav, and for any whose 0x46 points to
an unnamed ability, zeroes 0x46 so the game uses the valid 1-byte ability. It
fixes both save copies and recomputes the Gen5 block checksums. Re-run it
whenever you add a newly-caught expanded-dex mon to your party.

Usage:
    python savefix.py "your.sav" "your randomized rom.nds"           # dry run
    python savefix.py "your.sav" "your randomized rom.nds" --apply   # write (backs up first)
"""
import sys, os, struct, time

MULT, ADD = 0x41C64E6D, 0x6073
BLOCKPOS = [
0,1,2,3, 0,1,3,2, 0,2,1,3, 0,3,1,2, 0,2,3,1, 0,3,2,1,
1,0,2,3, 1,0,3,2, 2,0,1,3, 3,0,1,2, 2,0,3,1, 3,0,2,1,
1,2,0,3, 1,3,0,2, 2,1,0,3, 3,1,0,2, 2,3,0,1, 3,2,0,1,
1,2,3,0, 1,3,2,0, 2,1,3,0, 3,1,2,0, 2,3,1,0, 3,2,1,0]
SIZE_PARTY = 220
OFF_PARTY = 0x18E00
PART_ALIGN = 0x1000
# (block start, length, where its u16 CRC16-CCITT is stored) -- Gen5 BW2 general block
BLOCK_PARTY = (OFF_PARTY, 0x534, 0x19336)
BLOCK_TRAINER = (0x19400, 0xB0, 0x194B2)
EXT_ABILITY_OFF = 0x46   # 2-byte extended ability in the decrypted PK5
ABILITY_OFF = 0x15       # vanilla 1-byte ability

def _xor(out, start, end, seed):
    for i in range(start, end, 2):
        seed = (seed*MULT + ADD) & 0xFFFFFFFF
        w = (out[i] | (out[i+1]<<8)) ^ ((seed>>16)&0xFFFF)
        out[i] = w & 0xFF; out[i+1] = (w>>8)&0xFF

def decrypt(data):
    out = bytearray(data)
    pid = struct.unpack_from('<I',out,0)[0]; chk = out[6]|(out[7]<<8)
    _xor(out, 8, 0x88, chk)
    sv = ((pid>>13)&0x1F) % 24
    blocks = [bytes(out[8+32*j:8+32*(j+1)]) for j in range(4)]
    res = bytearray(out)
    for j in range(4):
        res[8+32*BLOCKPOS[sv*4+j]:8+32*(BLOCKPOS[sv*4+j]+1)] = blocks[j]
    if len(data) >= 220:
        _xor(res, 0x88, 0xDC, pid)
    return res

def encrypt(dec):
    out = bytearray(dec)
    pid = struct.unpack_from('<I',out,0)[0]
    s = 0
    for i in range(8, 0x88, 2): s = (s + (out[i]|(out[i+1]<<8))) & 0xFFFF
    out[6] = s & 0xFF; out[7] = (s>>8)&0xFF
    if len(dec) >= 220:
        _xor(out, 0x88, 0xDC, pid)
    sv = ((pid>>13)&0x1F) % 24
    ob = [bytes(out[8+32*k:8+32*(k+1)]) for k in range(4)]
    sh = bytearray(out)
    for j in range(4):
        sh[8+32*j:8+32*(j+1)] = ob[BLOCKPOS[sv*4+j]]
    _xor(sh, 8, 0x88, s)
    return bytes(sh)

def crc16_ccitt(b):
    c = 0xFFFF
    for x in b:
        c ^= x << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c

def ability_names(rom_path):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from bb2rando.rom import Rom
    from bb2rando.randomizer import Randomizer, Settings
    return Randomizer(Rom(rom_path), Settings()).ability_names()

def is_blank(abil, v):
    return v >= len(abil) or abil[v].strip() in ('', '-', '--')

def find_slots(data):
    out = []
    for b in range(0, len(data)-0x21200+1, PART_ALIGN):
        try:
            ok = (crc16_ccitt(data[b+BLOCK_PARTY[0]:b+BLOCK_PARTY[0]+BLOCK_PARTY[1]]) ==
                  struct.unpack_from('<H', data, b+BLOCK_PARTY[2])[0] and
                  crc16_ccitt(data[b+BLOCK_TRAINER[0]:b+BLOCK_TRAINER[0]+BLOCK_TRAINER[1]]) ==
                  struct.unpack_from('<H', data, b+BLOCK_TRAINER[2])[0])
        except Exception:
            ok = False
        if ok: out.append(b)
    return out

def process(path, rom_path, apply):
    data = bytearray(open(path, 'rb').read())
    abil = ability_names(rom_path)
    slots = find_slots(data)
    if not slots:
        print("No valid save slots found. Save in-game once, then try again."); return
    print("Save slots found at:", [hex(s) for s in slots])
    fixed_total = 0
    for base in slots:
        count = data[base+OFF_PARTY+4]
        slot_fixed = 0
        for i in range(count):
            o = base+OFF_PARTY+8+i*SIZE_PARTY
            raw = data[o:o+SIZE_PARTY]
            if not any(raw[:8]): continue
            dec = decrypt(raw)
            sp = struct.unpack_from('<H', dec, 0x08)[0]
            if not (1 <= sp <= 1600): continue
            ext = struct.unpack_from('<H', dec, EXT_ABILITY_OFF)[0]
            if ext and is_blank(abil, ext):
                a1 = dec[ABILITY_OFF]
                print("  slot 0x%X party%d: species %d had 0x46=%d (--); -> falls back to 1-byte ability %d (%s)"
                      % (base, i, sp, ext, a1, abil[a1] if a1 < len(abil) else '?'))
                struct.pack_into('<H', dec, EXT_ABILITY_OFF, 0)
                data[o:o+SIZE_PARTY] = encrypt(dec)
                slot_fixed += 1
        if slot_fixed:
            # recompute the party block checksum for this slot
            off, length, crc_at = BLOCK_PARTY
            struct.pack_into('<H', data, base+crc_at,
                             crc16_ccitt(data[base+off:base+off+length]))
        fixed_total += slot_fixed
    print("\nTotal mons fixed:", fixed_total)
    if not fixed_total:
        print("Nothing to fix - no party mon has a broken (unnamed) ability."); return
    if not apply:
        print("\nDry run. Re-run with --apply to write the changes."); return
    bak = path + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
    os.replace(path, bak) if False else open(bak, 'wb').write(open(path,'rb').read())
    with open(path, 'wb') as f:
        f.write(data)
    print("\nApplied. Backup saved to:", bak)
    print("Load this save in melonDS (close it first if open).")

if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) < 2:
        print(__doc__); sys.exit(1)
    process(args[0], args[1], apply='--apply' in sys.argv)
