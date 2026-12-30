#!/usr/bin/env python3
"""Patch official lk2nd-msm8974.img QCDT v2 table & samsung.dtb to cover ALL
Samsung Galaxy Note 3 (SM-N9005 / hlte) board revisions (r00..r15) and chip IDs
(0x7E01FF01, 0xB801FF01, 0xB901FF01, 0xBA01FF01) so Samsung aboot accepts it on
rev09/rev06/rev05/etc. units instead of dropping to 'Could not do normal boot.'
"""
import hashlib
import os
import re
import struct
import subprocess
import sys
import tempfile

SRC = sys.argv[1] if len(sys.argv) > 1 else "prebuilt/lk2nd-msm8974.img"
DST = sys.argv[2] if len(sys.argv) > 2 else "prebuilt/lk2nd-msm8974-hlte-allrev.img"

CHIPS = [0x7E01FF01, 0xB801FF01, 0xB901FF01, 0xBA01FF01]
REVS = list(range(0, 16))  # hw_rev 0..15 (covers r02..r09..r15)


def align(n: int, p: int) -> int:
    return ((n + p - 1) // p) * p


def pad(b: bytes, p: int) -> bytes:
    rem = len(b) % p
    return b if rem == 0 else b + b"\x00" * (p - rem)


def main() -> int:
    data = open(SRC, "rb").read()
    magic, ksize, kaddr, rsize, raddr, ssize, saddr, tags, pagesz, dt_size = struct.unpack("<8s9I", data[:44])
    assert magic == b"ANDROID!", f"Unexpected magic: {magic}"

    k_off = pagesz
    r_off = k_off + align(ksize, pagesz)
    s_off = r_off + align(rsize, pagesz)
    dt_off = s_off + align(ssize, pagesz)

    kernel = data[k_off : k_off + ksize]
    ramdisk = data[r_off : r_off + rsize]
    second = data[s_off : s_off + ssize]
    old_qcdt = data[dt_off : dt_off + dt_size]

    ver, cnt = struct.unpack("<2I", old_qcdt[4:12])
    assert old_qcdt[:4] == b"QCDT" and ver == 2, f"Unexpected QCDT v{ver}"

    # Extract embedded samsung.dtb (the one tagged with 0x7e01ff01)
    samsung_dtb = None
    for i in range(cnt):
        chip, plat, sub, rev, off_dtb, sz_dtb = struct.unpack("<6I", old_qcdt[12 + i * 24 : 12 + (i + 1) * 24])
        if chip == 0x7E01FF01:
            samsung_dtb = old_qcdt[off_dtb : off_dtb + sz_dtb]
            break
    assert samsung_dtb is not None, "Could not locate samsung.dtb in lk2nd-msm8974.img"

    with tempfile.TemporaryDirectory() as td:
        in_dtb = os.path.join(td, "in.dtb")
        dts_path = os.path.join(td, "patched.dts")
        out_dtb = os.path.join(td, "out.dtb")
        open(in_dtb, "wb").write(samsung_dtb)

        dts = subprocess.check_output(["dtc", "-I", "dtb", "-O", "dts", in_dtb], stderr=subprocess.DEVNULL).decode()

        # Build complete qcom,msm-id array for root node (all SM-N9005 chips & hw_revs)
        cells = []
        for chip in CHIPS:
            for hw_rev in REVS:
                cells.append(f"0x{chip:08x} 0x{hw_rev:02x} 0x00")
        root_msmid = "qcom,msm-id = <" + " ".join(cells) + ">;"

        # Replace root qcom,msm-id (first occurrence)
        dts, n1 = re.subn(r"qcom,msm-id\s*=\s*<[^>]+>;", root_msmid, dts, count=1)
        assert n1 == 1, "Failed to patch root qcom,msm-id"

        # Remove rev-07-only qcom,msm-id restriction inside lk2nd/hlte & hltetmo so
        # lk2nd matches purely by lk2nd,match-bootloader = "N9005*" on every revision
        dts = re.sub(r"\n\s*qcom,msm-id\s*=\s*<0x7e01ff01 0x07 0x00>;", "", dts)

        open(dts_path, "w").write(dts)
        subprocess.check_call(["dtc", "-I", "dts", "-O", "dtb", "-o", out_dtb, dts_path], stderr=subprocess.DEVNULL)
        new_dtb_raw = open(out_dtb, "rb").read()

    new_dtb_padded = pad(new_dtb_raw, pagesz)
    entries = []
    for chip in CHIPS:
        for hw_rev in REVS:
            entries.append((chip, hw_rev, 0, 0))

    table_size = align(12 + len(entries) * 24, pagesz)
    qcdt = bytearray()
    qcdt += struct.pack("<4s2I", b"QCDT", 2, len(entries))
    for chip, plat, sub, rev in entries:
        qcdt += struct.pack("<6I", chip, plat, sub, rev, table_size, len(new_dtb_padded))
    qcdt = bytearray(pad(bytes(qcdt), pagesz))
    assert len(qcdt) == table_size
    qcdt += new_dtb_padded
    new_qcdt = bytes(qcdt)

    # Rebuild boot header (preserving original header fields except dt_size and sha1 id)
    hdr = bytearray(data[:pagesz])
    struct.pack_into("<I", hdr, 40, len(new_qcdt))

    # Recompute Android boot.img SHA1 id (bytes 576..608)
    sha = hashlib.sha1()
    sha.update(kernel)
    sha.update(struct.pack("<I", len(kernel)))
    sha.update(ramdisk)
    sha.update(struct.pack("<I", len(ramdisk)))
    sha.update(second)
    sha.update(struct.pack("<I", len(second)))
    sha.update(new_qcdt)
    sha.update(struct.pack("<I", len(new_qcdt)))
    hdr[576:608] = sha.digest().ljust(32, b"\x00")

    out = bytearray()
    out += hdr
    out += pad(kernel, pagesz)
    out += pad(ramdisk, pagesz)
    if second:
        out += pad(second, pagesz)
    out += new_qcdt
    out += b"SEANDROIDENFORCE"

    open(DST, "wb").write(out)
    print(
        f"Patched {DST}: {len(out)} bytes | QCDT v2 entries={len(entries)} "
        f"(chips={[hex(c) for c in CHIPS]}, revs=0..15) | dtb={len(new_dtb_raw)}B (padded {len(new_dtb_padded)}B)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
