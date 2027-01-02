#!/usr/bin/env python3

import json
import struct
import argparse
from pathlib import Path


CLOCK = {
    "UNKNOWN": 0,
    "PAL":     1,
    "NTSC":    2,
    "BOTH":    3
}

SID_MODEL = {
    "UNKNOWN": 0,
    "6581":    1,
    "8580":    2,
    "BOTH":    3
}


def number(value):

    if isinstance(value, int):
        return value

    value = value.strip()

    if value.startswith("$"):
        return int(value[1:], 16)

    if value.startswith("%"):
        return int(value[1:], 2)

    if value.lower().startswith(("0x", "0b", "0o")):
        return int(value, 0)

    return int(value, 10)


def text_field(value):

    data = value.encode("cp1252")

    if len(data) > 32:
        raise ValueError(
            f"Metadata exceeds 32 bytes: {value}"
        )

    return data.ljust(32, b"\x00")


def encode_flags(config, magic):

    flags = 0

    if config.get("mus", False):
        flags |= 1 << 0

    if magic == "PSID":
        if config.get("psid_specific", False):
            flags |= 1 << 1

    elif magic == "RSID":
        if config.get("basic", False):
            flags |= 1 << 1

    flags |= CLOCK[
        config.get("clock", "UNKNOWN").upper()
    ] << 2

    flags |= SID_MODEL[
        config.get("sid_model", "UNKNOWN").upper()
    ] << 4

    flags |= SID_MODEL[
        config.get("second_sid_model", "UNKNOWN").upper()
    ] << 6

    flags |= SID_MODEL[
        config.get("third_sid_model", "UNKNOWN").upper()
    ] << 8

    return flags


def encode_sid_address(address):

    address = number(address)

    if address == 0:
        return 0

    if address & 0x1f:
        raise ValueError(
            f"Unaligned SID address: ${address:04X}"
        )

    if not (
        0xd420 <= address <= 0xd7e0 or
        0xde00 <= address <= 0xdfe0
    ):
        raise ValueError(
            f"Invalid SID address: ${address:04X}"
        )

    return (address >> 4) & 0xff


def create_sid(config_path):

    config_path = Path(config_path)
    base_path = config_path.parent

    config = json.loads(
        config_path.read_text(encoding="utf-8")
    )

    magic = config.get("format", "PSID").upper()
    version = number(config.get("version", 2))

    if magic not in ("PSID", "RSID"):
        raise ValueError("Invalid SID format")

    if version not in (1, 2, 3, 4):
        raise ValueError("Unsupported SID version")

    if magic == "RSID" and version < 2:
        raise ValueError("RSID requires version >= 2")

    input_path = base_path / config["input"]
    output_path = base_path / config["output"]

    payload = input_path.read_bytes()

    input_format = config.get(
        "input_format", "prg"
    ).lower()

    load_address = number(
        config.get("load_address", 0)
    )

    init_address = number(
        config.get("init_address", 0)
    )

    play_address = number(
        config.get("play_address", 0)
    )

    songs = number(config.get("songs", 1))
    start_song = number(config.get("start_song", 1))
    speed = number(config.get("speed", 0))

    flags = encode_flags(
        config.get("flags", {}), magic
    )

    relocation = config.get("relocation", {})

    start_page = number(
        relocation.get("start_page", 0)
    )

    page_length = number(
        relocation.get("page_length", 0)
    )

    second_sid = encode_sid_address(
        config.get("second_sid_address", 0)
    )

    third_sid = encode_sid_address(
        config.get("third_sid_address", 0)
    )

    if not 1 <= songs <= 256:
        raise ValueError("Invalid number of songs")

    if not 1 <= start_song <= songs:
        raise ValueError("Invalid start song")

    if second_sid and version < 3:
        raise ValueError("Second SID requires version 3+")

    if third_sid and version < 4:
        raise ValueError("Third SID requires version 4")

    if third_sid and not second_sid:
        raise ValueError("Third SID requires a second SID")

    if second_sid and second_sid == third_sid:
        raise ValueError("Duplicate SID addresses")

    if flags & 0x00c0 and not second_sid:
        raise ValueError("Second SID model without address")

    if flags & 0x0300 and not third_sid:
        raise ValueError("Third SID model without address")

    if version == 1 and (flags or start_page or page_length):
        raise ValueError("Extended fields require version 2+")

    if magic == "RSID":

        if load_address or play_address or speed:
            raise ValueError(
                "RSID requires load, play and speed = 0"
            )

        if flags & 1:
            raise ValueError("RSID cannot use MUS flag")

        if flags & 2 and init_address:
            raise ValueError("RSID BASIC requires init = 0")

    if flags & 1:
        raise ValueError("MUS payloads are not supported")

    if input_format == "prg":

        if len(payload) < 3:
            raise ValueError("Invalid PRG file")

        prg_address = struct.unpack_from(
            "<H", payload, 0
        )[0]

        if load_address != 0:

            if load_address != prg_address:
                raise ValueError(
                    "Header and PRG load addresses differ"
                )

            payload = payload[2:]

        effective_address = prg_address

    elif input_format == "raw":

        if load_address == 0:
            raise ValueError(
                "Raw binary requires explicit load address"
            )

        effective_address = load_address

    else:
        raise ValueError("Unknown input format")

    payload_size = len(payload)

    if load_address == 0:
        payload_size -= 2

    if payload_size <= 0:
        raise ValueError("Empty payload")

    if effective_address + payload_size > 65536:
        raise ValueError("Payload exceeds C64 memory")

    if magic == "RSID" and effective_address < 0x07e8:
        raise ValueError("Invalid RSID load address")

    data_offset = 0x76 if version == 1 else 0x7c

    header = bytearray()

    header += magic.encode("ascii")

    header += struct.pack(
        ">7HI",
        version,
        data_offset,
        load_address,
        init_address,
        play_address,
        songs,
        start_song,
        speed
    )

    header += text_field(config.get("name", ""))
    header += text_field(config.get("author", ""))
    header += text_field(config.get("released", ""))

    if version >= 2:

        header += struct.pack(
            ">HBBBB",
            flags,
            start_page,
            page_length,
            second_sid,
            third_sid
        )

    assert len(header) == data_offset

    output_path.write_bytes(header + payload)

    print(f"Output:     {output_path}")
    print(f"Format:     {magic} v{version}")
    print(f"Header:     {len(header)} bytes")
    print(f"Payload:    {payload_size} bytes")
    print(f"Load:       ${effective_address:04X}")
    print(f"End:        ${effective_address + payload_size - 1:04X}")
    print(f"Init:       ${init_address:04X}")
    print(f"Play:       ${play_address:04X}")
    print(f"Songs:      {songs}")
    print(f"Start song: {start_song}")
    print(f"Speed:      ${speed:08X}")
    print(f"Flags:      ${flags:04X}")
    print(f"File size:  {len(header) + len(payload)} bytes")


def main():

    parser = argparse.ArgumentParser(
        description="Commodore 64 SID file generator"
    )

    parser.add_argument(
        "config",
        help="JSON configuration file"
    )

    args = parser.parse_args()

    try:
        create_sid(args.config)

    except (OSError, ValueError, KeyError, struct.error) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
