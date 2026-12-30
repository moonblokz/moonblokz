#!/usr/bin/env python3
"""Append 0xFF blocks over the node's storage region to a firmware UF2, so one
copy programs the firmware and erases the stored chain (no flash_nuke)."""
import struct, sys
src, dst = sys.argv[1], sys.argv[2]
STORAGE, LENGTH = 0x10000000 + 728 * 1024, 64 * 1024
M0, M1, MEND, FAMILY = 0x0A324655, 0x9E5D5157, 0x0AB16F30, 0xE48BFF56
data = open(src, 'rb').read()
assert len(data) % 512 == 0
blocks = []
for i in range(0, len(data), 512):
    b = data[i:i + 512]
    m0, m1, flags, addr, size, no, num, fam = struct.unpack('<8I', b[:32])
    assert (m0, m1) == (M0, M1) and struct.unpack('<I', b[508:])[0] == MEND
    assert not (STORAGE <= addr < STORAGE + LENGTH), 'firmware overlaps storage'
    blocks.append((flags, addr, size, fam, b[32:32 + 476]))
fam = blocks[0][3]
for addr in range(STORAGE, STORAGE + LENGTH, 256):
    blocks.append((0x2000, addr, 256, fam, b'\xff' * 256 + b'\x00' * 220))
out = bytearray()
for no, (flags, addr, size, fam, payload) in enumerate(blocks):
    out += struct.pack('<8I', M0, M1, flags, addr, size, no, len(blocks), fam) + payload + struct.pack('<I', MEND)
open(dst, 'wb').write(out)
print(f'{dst}: {len(blocks)} blocks, family {fam:#x}')
