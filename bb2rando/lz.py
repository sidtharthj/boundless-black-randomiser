"""
Nintendo DS compression codecs (decode only, plus BLZ footer inspection).

- LZ10 / LZ11: forward LZ77 used for sprites and many data files
  (header byte 0x10 / 0x11 + 24-bit decompressed size).
- BLZ ("backward LZ"): used for the arm9 binary and overlays. The compressed
  data is decoded from the END of the buffer backwards; a footer at the end
  holds the lengths. Ported from CUE's blz.c (BLZ_Decode).
"""
import struct


def lz_decompress(data: bytes) -> bytes:
    """Decode LZ10 (0x10) or LZ11 (0x11) compressed data."""
    kind = data[0]
    size = data[1] | (data[2] << 8) | (data[3] << 16)
    pos = 4
    if size == 0:  # extended size header
        size = struct.unpack_from("<I", data, 4)[0]
        pos = 8
    out = bytearray()
    if kind == 0x10:
        while len(out) < size:
            flags = data[pos]; pos += 1
            for bit in range(8):
                if len(out) >= size:
                    break
                if flags & (0x80 >> bit):
                    b1, b2 = data[pos], data[pos + 1]; pos += 2
                    length = (b1 >> 4) + 3
                    disp = (((b1 & 0xF) << 8) | b2) + 1
                    for _ in range(length):
                        out.append(out[-disp])
                else:
                    out.append(data[pos]); pos += 1
    elif kind == 0x11:
        while len(out) < size:
            flags = data[pos]; pos += 1
            for bit in range(8):
                if len(out) >= size:
                    break
                if flags & (0x80 >> bit):
                    b1 = data[pos]
                    ind = b1 >> 4
                    if ind == 0:
                        b2, b3 = data[pos + 1], data[pos + 2]; pos += 3
                        length = (((b1 & 0xF) << 4) | (b2 >> 4)) + 0x11
                        disp = (((b2 & 0xF) << 8) | b3) + 1
                    elif ind == 1:
                        b2, b3, b4 = data[pos + 1], data[pos + 2], data[pos + 3]; pos += 4
                        length = (((b1 & 0xF) << 12) | (b2 << 4) | (b3 >> 4)) + 0x111
                        disp = (((b3 & 0xF) << 8) | b4) + 1
                    else:
                        b2 = data[pos + 1]; pos += 2
                        length = ind + 1
                        disp = (((b1 & 0xF) << 8) | b2) + 1
                    for _ in range(length):
                        out.append(out[-disp])
                else:
                    out.append(data[pos]); pos += 1
    else:
        raise ValueError(f"not LZ10/LZ11 data (type byte {kind:#x})")
    return bytes(out[:size])


def blz_is_compressed(data: bytes) -> bool:
    return len(data) >= 8 and struct.unpack_from("<I", data, len(data) - 4)[0] != 0


def blz_decompress(data: bytes) -> bytes:
    """Decode a BLZ-compressed buffer (footer at the end). Returns the full
    decompressed buffer (uncompressed prefix + decoded region)."""
    pak_len = len(data)
    inc_len = struct.unpack_from("<I", data, pak_len - 4)[0]
    if inc_len == 0:
        return bytes(data)  # not compressed
    hdr_len = data[pak_len - 5]
    enc_len = struct.unpack_from("<I", data, pak_len - 8)[0] & 0x00FFFFFF
    dec_len = pak_len - enc_len
    pak_len = enc_len - hdr_len
    raw_len = dec_len + enc_len + inc_len

    raw = bytearray(raw_len)
    raw[:dec_len] = data[:dec_len]
    # the packed region is stored reversed
    pak = bytearray(data[dec_len:dec_len + pak_len])
    pak.reverse()

    p = 0
    r = dec_len
    pak_end = len(pak)
    mask = 0
    flags = 0
    while r < raw_len:
        mask >>= 1
        if mask == 0:
            if p == pak_end:
                break
            flags = pak[p]; p += 1
            mask = 0x80
        if not (flags & mask):
            if p == pak_end:
                break
            raw[r] = pak[p]; r += 1; p += 1
        else:
            if p + 1 >= pak_end:
                break
            pos = (pak[p] << 8) | pak[p + 1]; p += 2
            length = (pos >> 12) + 3
            if r + length > raw_len:
                length = raw_len - r
            pos = (pos & 0xFFF) + 3
            for _ in range(length):
                raw[r] = raw[r - pos]; r += 1
    # decoded region comes out reversed too
    tail = raw[dec_len:]
    tail.reverse()
    raw[dec_len:] = tail
    return bytes(raw)
