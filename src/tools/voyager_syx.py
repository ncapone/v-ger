#!/usr/bin/env python3
"""
Moog Minimoog Voyager (OS 3.x) firmware-update SysEx codec.

File layout (one SysEx message per bank, 37459 bytes):
    F0 04 01 00 7b  <37453 packed bytes>  F7
      04          Moog manufacturer ID
      01 00       product / message type
      7b          0x7C | bank   (A=0x7C, B=0x7D, C=0x7E, D=0x7F)

Payload (before packing) is 3 + 32768 = 32771 bytes:
    [S2 S1 S0]  24-bit big-endian sum of the 32768 plaintext image bytes
    [image]     32 KB Z180 bank image, image[0] = bank address 0x0000

Every payload byte (checksum included) is XORed with a keystream:
    k0 = 0x71 ;  k(n+1) = rotate_left_8(k(n) - 1)
which has period 8:  71 E0 BF 7D F8 EF DD B9  (image byte 0 gets 0x7D)

The encrypted bytes are then packed as a continuous LSB-first bitstream,
7 bits per MIDI byte (bit 7 always 0). The final MIDI byte carries the last
4 data bits, zero-padded.  262168 bits -> 37453 MIDI bytes.

Usage:
    voyager_syx.py decode bank_A.syx [out.bin]
    voyager_syx.py encode in.bin A [out.syx]
"""
import sys

HEADER = bytes([0xF0, 0x04, 0x01, 0x00])
BANKS = "ABCD"
IMAGE_SIZE = 0x8000


def keystream(n, k=0x71):
    out = bytearray()
    for _ in range(n):
        out.append(k)
        k = (k - 1) & 0xFF
        k = ((k << 1) | (k >> 7)) & 0xFF
    return bytes(out)


def unpack7(data):
    acc = nbits = 0
    out = bytearray()
    for b in data:
        acc |= (b & 0x7F) << nbits
        nbits += 7
        while nbits >= 8:
            out.append(acc & 0xFF)
            acc >>= 8
            nbits -= 8
    return bytes(out)


def pack7(data):
    acc = nbits = 0
    out = bytearray()
    for b in data:
        acc |= b << nbits
        nbits += 8
        while nbits >= 7:
            out.append(acc & 0x7F)
            acc >>= 7
            nbits -= 7
    if nbits:
        out.append(acc & 0x7F)
    return bytes(out)


def decode(syx):
    if syx[:4] != HEADER or syx[-1] != 0xF7 or (syx[4] & 0x7C) != 0x7C:
        raise ValueError("not a Voyager update bank")
    bank = BANKS[syx[4] & 3]
    raw = unpack7(syx[5:-1])[: 3 + IMAGE_SIZE]
    plain = bytes(a ^ b for a, b in zip(raw, keystream(len(raw))))
    stored = int.from_bytes(plain[:3], "big")
    image = plain[3:]
    if len(image) != IMAGE_SIZE:
        raise ValueError(f"short image: {len(image)} bytes")
    return bank, image, stored, sum(image) & 0xFFFFFF


def encode(image, bank):
    if len(image) != IMAGE_SIZE:
        raise ValueError("image must be 32768 bytes")
    plain = (sum(image) & 0xFFFFFF).to_bytes(3, "big") + image
    enc = bytes(a ^ b for a, b in zip(plain, keystream(len(plain))))
    return HEADER + bytes([0x7C | BANKS.index(bank.upper())]) + pack7(enc) + b"\xF7"


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "decode":
        bank, image, stored, calc = decode(open(sys.argv[2], "rb").read())
        out = sys.argv[3] if len(sys.argv) > 3 else f"bank_{bank}.bin"
        open(out, "wb").write(image)
        ok = "OK" if stored == calc else "MISMATCH"
        print(f"bank {bank}: checksum stored {stored:06X} calc {calc:06X} {ok} -> {out}")
    elif len(sys.argv) >= 4 and sys.argv[1] == "encode":
        image = open(sys.argv[2], "rb").read()
        out = sys.argv[4] if len(sys.argv) > 4 else f"bank_{sys.argv[3].upper()}.syx"
        open(out, "wb").write(encode(image, sys.argv[3]))
        print(f"wrote {out}")
    else:
        print(__doc__)
