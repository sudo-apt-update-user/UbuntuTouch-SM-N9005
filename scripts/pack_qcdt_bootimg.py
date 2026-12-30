#!/usr/bin/env python3
"""Pack a direct-boot Samsung SM-N9005 (MSM8974 / hlte) Android boot/recovery image
with a 64-entry QCDT v2 device-tree table (all SM-N9005 chip IDs & hw_revs r00..r15)
and Samsung SEANDROIDENFORCE trailer so stock Samsung aboot boots Mainline Linux
directly without needing lk2nd.
"""
import argparse
import hashlib
import os
import re
import struct
import subprocess
import sys
import tempfile

CHIPS = [0x7E01FF01, 0xB801FF01, 0xB901FF01, 0xBA01FF01]
REVS = list(range(0, 16))


def align(n: int, p: int) -> int:
    return ((n + p - 1) // p) * p


def pad(b: bytes, p: int) -> bytes:
    rem = len(b) % p
    return b if rem == 0 else b + b"\x00" * (p - rem)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kernel", required=True, help="Plain ARM zImage (without appended DTB)")
    ap.add_argument("--ramdisk", required=True, help="initramfs.cpio.gz")
    ap.add_argument("--dtb", required=True, help="Compiled qcom-msm8974-samsung-hlte.dtb")
    ap.add_argument("--cmdline", default="console=tty0 fbcon=font:TER16x32 clk_ignore_unused pd_ignore_unused")
    ap.add_argument("--base", type=lambda x: int(x, 0), default=0x00000000)
    ap.add_argument("--kernel_offset", type=lambda x: int(x, 0), default=0x00008000)
    ap.add_argument("--ramdisk_offset", type=lambda x: int(x, 0), default=0x02000000)
    ap.add_argument("--second_offset", type=lambda x: int(x, 0), default=0x00F00000)
    ap.add_argument("--tags_offset", type=lambda x: int(x, 0), default=0x01E00000)
    ap.add_argument("--pagesize", type=int, default=2048)
    ap.add_argument("-o", "--output", required=True)
    args = ap.parse_args()

    kernel = open(args.kernel, "rb").read()
    ramdisk = open(args.ramdisk, "rb").read()

    # Inject qcom,msm-id into root of hlte DTB and compile with +4096B padding
    # so Samsung aboot can safely add /memory and /chosen/bootargs in RAM.
    with tempfile.TemporaryDirectory() as td:
        dts_path = os.path.join(td, "hlte_qcdt.dts")
        out_dtb = os.path.join(td, "hlte_qcdt.dtb")
        dts = subprocess.check_output(
            ["dtc", "-I", "dtb", "-O", "dts", args.dtb], stderr=subprocess.DEVNULL
        ).decode()

        cells = [f"0x{chip:08x} 0x{hw_rev:02x} 0x00" for chip in CHIPS for hw_rev in REVS]
        msmid_prop = "\tqcom,msm-id = <" + " ".join(cells) + ">;\n"
        dts, n = re.subn(r"(\n/\s*\{\n)", r"\1" + msmid_prop, dts, count=1)
        assert n == 1, "Failed to insert qcom,msm-id into DTB root node"

        open(dts_path, "w").write(dts)
        subprocess.check_call(
            ["dtc", "-I", "dts", "-O", "dtb", "-p", "4096", "-o", out_dtb, dts_path],
            stderr=subprocess.DEVNULL,
        )
        dtb_raw = open(out_dtb, "rb").read()

    dtb_padded = pad(dtb_raw, args.pagesize)
    entries = [(chip, hw_rev, 0, 0) for chip in CHIPS for hw_rev in REVS]
    table_size = align(12 + len(entries) * 24, args.pagesize)

    qcdt = bytearray()
    qcdt += struct.pack("<4s2I", b"QCDT", 2, len(entries))
    for chip, plat, sub, rev in entries:
        qcdt += struct.pack("<6I", chip, plat, sub, rev, table_size, len(dtb_padded))
    qcdt = bytearray(pad(bytes(qcdt), args.pagesize))
    assert len(qcdt) == table_size
    qcdt += dtb_padded
    qcdt_bytes = bytes(qcdt)

    sha = hashlib.sha1()
    sha.update(kernel)
    sha.update(struct.pack("<I", len(kernel)))
    sha.update(ramdisk)
    sha.update(struct.pack("<I", len(ramdisk)))
    sha.update(b"")
    sha.update(struct.pack("<I", 0))
    sha.update(qcdt_bytes)
    sha.update(struct.pack("<I", len(qcdt_bytes)))
    id_bytes = sha.digest().ljust(32, b"\x00")

    cmdline_bytes = args.cmdline.encode("ascii")
    assert len(cmdline_bytes) <= 512

    header = struct.pack(
        "<8s10I16s512s32s1024s",
        b"ANDROID!",
        len(kernel),
        args.base + args.kernel_offset,
        len(ramdisk),
        args.base + args.ramdisk_offset,
        0,
        args.base + args.second_offset,
        args.base + args.tags_offset,
        args.pagesize,
        len(qcdt_bytes),  # dt_size in v0 header!
        0,  # os_version
        b"".ljust(16, b"\x00"),
        cmdline_bytes.ljust(512, b"\x00"),
        id_bytes,
        b"\x00" * 1024,
    )

    out = bytearray()
    out += pad(header, args.pagesize)
    out += pad(kernel, args.pagesize)
    out += pad(ramdisk, args.pagesize)
    out += qcdt_bytes
    out += b"SEANDROIDENFORCE"

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    open(args.output, "wb").write(out)
    print(
        f"Packed direct-boot QCDT image {args.output}: {len(out)} bytes "
        f"(zImage={len(kernel)}, ramdisk={len(ramdisk)}, qcdt={len(qcdt_bytes)}, dtb={len(dtb_raw)})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
