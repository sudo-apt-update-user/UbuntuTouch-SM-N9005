#!/usr/bin/env python3
"""Minimal zero-dependency Android boot.img (header v0) packer with optional SEANDROIDENFORCE."""
import argparse
import os
import struct
import sys


def pad_to_page(data: bytes, page_size: int) -> bytes:
    rem = len(data) % page_size
    return data if rem == 0 else data + b"\x00" * (page_size - rem)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--kernel", required=True)
    p.add_argument("--ramdisk", required=True)
    p.add_argument("--second", default=None)
    p.add_argument("--base", type=lambda x: int(x, 0), default=0x00000000)
    p.add_argument("--kernel_offset", type=lambda x: int(x, 0), default=0x00008000)
    p.add_argument("--ramdisk_offset", type=lambda x: int(x, 0), default=0x02000000)
    p.add_argument("--second_offset", type=lambda x: int(x, 0), default=0x00F00000)
    p.add_argument("--tags_offset", type=lambda x: int(x, 0), default=0x01E00000)
    p.add_argument("--pagesize", type=int, default=2048)
    p.add_argument("--cmdline", default="")
    p.add_argument("--board", default="")
    p.add_argument("--seandroid", action="store_true", help="Append Samsung SEANDROIDENFORCE trailer")
    p.add_argument("-o", "--output", required=True)
    args = p.parse_args()

    kernel = open(args.kernel, "rb").read()
    ramdisk = open(args.ramdisk, "rb").read()
    second = open(args.second, "rb").read() if args.second else b""

    cmdline_bytes = args.cmdline.encode("ascii")
    if len(cmdline_bytes) > 512:
        raise ValueError("cmdline exceeds 512 bytes")
    board_bytes = args.board.encode("ascii")
    if len(board_bytes) > 16:
        raise ValueError("board name exceeds 16 bytes")

    header = struct.pack(
        "<8s10I16s512s32s1024s",
        b"ANDROID!",
        len(kernel),
        args.base + args.kernel_offset,
        len(ramdisk),
        args.base + args.ramdisk_offset,
        len(second),
        args.base + args.second_offset,
        args.base + args.tags_offset,
        args.pagesize,
        0,  # header_version = 0
        0,  # os_version
        board_bytes.ljust(16, b"\x00"),
        cmdline_bytes.ljust(512, b"\x00"),
        b"\x00" * 32,  # id
        b"\x00" * 1024,  # extra_cmdline
    )

    out = bytearray()
    out += pad_to_page(header, args.pagesize)
    out += pad_to_page(kernel, args.pagesize)
    out += pad_to_page(ramdisk, args.pagesize)
    if second:
        out += pad_to_page(second, args.pagesize)
    if args.seandroid:
        out += b"SEANDROIDENFORCE"

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "wb") as f:
        f.write(out)

    print(
        f"Packed {args.output}: {len(out)} bytes "
        f"(kernel={len(kernel)}, ramdisk={len(ramdisk)}, pagesize={args.pagesize}, seandroid={args.seandroid})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
