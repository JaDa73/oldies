#!/usr/bin/env python3

# ------------------------------------------------------------
# CD-RLE Font Compiler
#
# Target: Commodore 64 / 6510
# Assembler: VASM (Motorola syntax)
#
# Control byte:
#
#   7  6  5  4  3  2  1  0
#  +--------+--------------+
#  | Repeat | Change mask  |
#  +--------+--------------+
#
# Bits 0-4: Changed bytes in the column
# Bits 5-7: Repeat count minus one
#
# Each column represents 40 vertical pixels (5 bytes).
#
# Example:
#
# python3 cd_rle_font.py font.png -o font.inc --spacing 2 --space-width 8 --preview font_preview.png
# python3 cd_rle_font_aligned.py "261227_2027_24x40_Font_Hires_more_characters.png" -o font.inc --spacing 1 --space-width 8 --text-file ../scrolltext/scrolltext.txt --text-output scroll_text.enc --preview font_preview.png
#
# ------------------------------------------------------------

import argparse
from pathlib import Path
from PIL import Image, ImageChops


GLYPH_HEIGHT = 40
COLUMN_SIZE = GLYPH_HEIGHT // 8
MAX_REPEAT = 8

FONT_CHARS = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz"
    "1234567890"
    "?.,!/():'+&-"
)

GLYPH_Y_OFFSETS = {
    char: -1 for char in "klmnopqrstuvwxyz"
}

SPECIAL_NAMES = {
    "?": "question",
    ".": "period",
    ",": "comma",
    "!": "exclamation",
    "/": "slash",
    "(": "left_parenthesis",
    ")": "right_parenthesis",
    ":": "colon",
    "'": "aapostrophe",
    "+": "pplus",
    "&": "aand",
    "-": "dash",
    " ": "space",
}


# ------------------------------------------------------------
# Generate assembly label
# ------------------------------------------------------------

def glyph_label(char):

    if char in SPECIAL_NAMES:
        return f"glyph_{SPECIAL_NAMES[char]}"

    if char.isupper():
        return f"glyph_upper_{char}"

    if char.islower():
        return f"glyph_lower_{char}"

    return f"glyph_{char}"


# ------------------------------------------------------------
# CD-RLE compression
# ------------------------------------------------------------

def compress(data: bytes) -> bytes:

    if len(data) % COLUMN_SIZE:
        raise ValueError("Invalid column data size")

    output = bytearray()
    previous = bytes(COLUMN_SIZE)

    columns = [
        data[i:i + COLUMN_SIZE]
        for i in range(0, len(data), COLUMN_SIZE)
    ]

    pos = 0

    while pos < len(columns):

        current = columns[pos]

        # Count identical consecutive columns.

        repeat = 1

        while (
            repeat < MAX_REPEAT
            and pos + repeat < len(columns)
            and columns[pos + repeat] == current
        ):
            repeat += 1

        # Generate change mask.

        change_mask = 0
        replacements = bytearray()

        for i in range(COLUMN_SIZE):

            if current[i] != previous[i]:

                change_mask |= 1 << i
                replacements.append(current[i])

        # Generate control byte.

        control = ((repeat - 1) << 5) | change_mask

        output.append(control)
        output.extend(replacements)

        previous = current
        pos += repeat

    return bytes(output)


# ------------------------------------------------------------
# CD-RLE decompression
# ------------------------------------------------------------

def decompress(data: bytes) -> bytes:

    output = bytearray()
    column = bytearray(COLUMN_SIZE)

    pos = 0

    while pos < len(data):

        control = data[pos]
        pos += 1

        repeat = (control >> 5) + 1
        change_mask = control & 0x1f

        for i in range(COLUMN_SIZE):

            if change_mask & (1 << i):

                if pos >= len(data):
                    raise ValueError("Truncated stream")

                column[i] = data[pos]
                pos += 1

        output.extend(column * repeat)

    return bytes(output)


# ------------------------------------------------------------
# Determine if a pixel column is empty
# ------------------------------------------------------------

def column_is_empty(image, x):

    for y in range(GLYPH_HEIGHT):

        if image.getpixel((x, y)):
            return False

    return True


# ------------------------------------------------------------
# Detect glyph boundaries
#
# Returns:
#   [(start_x, end_x), ...]
#
# end_x is exclusive.
# ------------------------------------------------------------

def find_glyph_regions(image):

    regions = []
    start = None

    for x in range(image.width):

        empty = column_is_empty(image, x)

        if not empty and start is None:

            start = x

        elif empty and start is not None:

            regions.append((start, x))
            start = None

    # Handle a glyph touching the right image edge.

    if start is not None:
        regions.append((start, image.width))

    return regions


# ------------------------------------------------------------
# Extract glyph as vertical pixel columns
#
# Byte 0: Y =  0-7
# Byte 1: Y =  8-15
# Byte 2: Y = 16-23
# Byte 3: Y = 24-31
# Byte 4: Y = 32-39
#
# Pixel order: MSB first
# ------------------------------------------------------------

def extract_glyph(image, start_x, end_x, y_offset=0):

    bbox = image.crop((start_x, 0, end_x, GLYPH_HEIGHT)).getbbox()
    if bbox and (bbox[1] + y_offset < 0 or bbox[3] + y_offset > GLYPH_HEIGHT):
        raise ValueError(f"Vertical offset clips glyph at x={start_x}")

    output = bytearray()

    for x in range(start_x, end_x):

        for block in range(COLUMN_SIZE):

            value = 0

            for bit in range(8):

                y = block * 8 + bit

                src_y = y - y_offset
                if 0 <= src_y < GLYPH_HEIGHT:
                    if image.getpixel((x, src_y)):
                        value |= 0x80 >> bit

            output.append(value)

    return bytes(output)


# ------------------------------------------------------------
# Create compressed glyph structure
# ------------------------------------------------------------

def create_glyph(char, raw, bitmap_width):

    width = len(raw) // COLUMN_SIZE

    if not 1 <= width <= 255:
        raise ValueError(
            f"Invalid width for glyph {char!r}: {width}"
        )

    packed = compress(raw)
    unpacked = decompress(packed)

    if unpacked != raw:
        raise RuntimeError(
            f"Verification failed for glyph {char!r}"
        )

    return {
        "char": char,
        "label": glyph_label(char),
        "bitmap_width": bitmap_width,
        "width": width,
        "raw": raw,
        "packed": packed,
    }


# ------------------------------------------------------------
# Extract and compress the complete font
# ------------------------------------------------------------

def compile_font(image, spacing, space_width):

    regions = find_glyph_regions(image)

    if len(regions) != len(FONT_CHARS):

        raise ValueError(
            f"Expected {len(FONT_CHARS)} glyphs, "
            f"found {len(regions)}.\n"
            f"Detected regions: {regions}"
        )

    glyphs = []

    for char, (start, end) in zip(
        FONT_CHARS,
        regions
    ):

        bitmap_width = end - start

        raw = extract_glyph(
            image,
            start,
            end,
            GLYPH_Y_OFFSETS.get(char, 0)
        )

        # Append inter-character spacing.

        raw += bytes(spacing * COLUMN_SIZE)

        glyph = create_glyph(
            char,
            raw,
            bitmap_width
        )

        glyphs.append(glyph)

    # Generate space.
    #
    # No additional spacing is appended to space.

    raw = bytes(space_width * COLUMN_SIZE)

    glyphs.append(
        create_glyph(" ", raw, 0)
    )

    return glyphs


# ------------------------------------------------------------
# Generate VASM byte table
# ------------------------------------------------------------

def emit_table(lines, label, values, per_line=16):

    lines.append(f"{label}:")

    for i in range(0, len(values), per_line):

        chunk = values[i:i + per_line]

        lines.append(
            "        dc.b " + ",".join(chunk)
        )

    lines.append("")


# ------------------------------------------------------------
# Generate ASCII-to-glyph conversion table
#
# Unsupported characters map to space.
# ------------------------------------------------------------

def generate_ascii_table(lines, glyphs):

    mapping = {
        glyph["char"]: index
        for index, glyph in enumerate(glyphs)
    }

    space = mapping[" "]

    values = [
        f"${mapping.get(chr(i), space):02x}"
        for i in range(128)
    ]

    emit_table(
        lines,
        "ascii_to_glyph",
        values
    )


# ------------------------------------------------------------
# Generate VASM assembly include
# ------------------------------------------------------------

def generate_asm(glyphs, ascii_table=False):

    lines = [
        "; ----------------------------------------",
        "; Automatically generated CD-RLE font",
        "; Do not edit manually",
        "; ----------------------------------------",
        "",
        f"FONT_HEIGHT = {GLYPH_HEIGHT}",
        f"FONT_COLUMN_SIZE = {COLUMN_SIZE}",
        f"FONT_GLYPH_COUNT = {len(glyphs)}",
        "",
    ]

    # Generate glyph index constants.

    for index, glyph in enumerate(glyphs):

        name = glyph["label"].upper()

        lines.append(
            f"{name}_INDEX = ${index:02x}"
        )

    lines.append("")
    lines.append("font_start:")
    lines.append("")

    # Pointer LSB table.

    emit_table(
        lines,
        "glyph_ptr_lo",
        [
            "<" + g["label"]
            for g in glyphs
        ],
        per_line=8
    )

    # Pointer MSB table.

    emit_table(
        lines,
        "glyph_ptr_hi",
        [
            ">" + g["label"]
            for g in glyphs
        ],
        per_line=8
    )

    # Glyph width table.
    #
    # Includes inter-character spacing.

    emit_table(
        lines,
        "glyph_width",
        [
            f"${g['width']:02x}"
            for g in glyphs
        ]
    )

    # Optional ASCII conversion table.

    if ascii_table:
        generate_ascii_table(lines, glyphs)

    # Compressed glyph data.

    lines.append("glyph_data:")
    lines.append("")

    for index, glyph in enumerate(glyphs):

        raw = glyph["raw"]
        packed = glyph["packed"]

        lines.extend([
            "; ----------------------------------------",
            f"; Character:    {glyph['char']!r}",
            f"; Index:        ${index:02x}",
            f"; Bitmap width: {glyph['bitmap_width']}",
            f"; Total width:  {glyph['width']}",
            f"; Original:     {len(raw)} bytes",
            f"; Compressed:   {len(packed)} bytes",
            f"; Ratio:        {len(raw) / len(packed):.2f}:1",
            "; ----------------------------------------",
        ])

        emit_table(
            lines,
            glyph["label"],
            [
                f"${value:02x}"
                for value in packed
            ]
        )

    lines.extend([
        "glyph_data_end:",
        "font_end:",
        "",
        "FONT_DATA_SIZE = glyph_data_end-glyph_data",
        "FONT_TOTAL_SIZE = font_end-font_start",
        "",
    ])

    return "\n".join(lines)


# ------------------------------------------------------------
# Convert scroll text into glyph indices
#
# $ff = end of text
# ------------------------------------------------------------

def encode_scroll_text(text, glyphs):

    mapping = {
        glyph["char"]: index
        for index, glyph in enumerate(glyphs)
    }

    output = bytearray()

    for char in text:

        if char not in mapping:

            raise ValueError(
                f"Unsupported scroll character: {char!r}"
            )

        output.append(mapping[char])

    output.append(0xff)

    return bytes(output)


# ------------------------------------------------------------
# Generate scroll text assembly
# ------------------------------------------------------------

def generate_scroll_asm(text, glyphs):

    encoded = encode_scroll_text(text, glyphs)

    lines = [
        "; Automatically encoded scroll text",
        "; $ff = end of text",
        "",
    ]

    emit_table(
        lines,
        "scroll_text",
        [
            f"${value:02x}"
            for value in encoded
        ]
    )

    lines.append("scroll_text_end:")
    lines.append("")

    return "\n".join(lines)


# ------------------------------------------------------------
# Generate decompressed font preview
# ------------------------------------------------------------

def generate_preview(glyphs, filename):

    width = sum(
        glyph["width"]
        for glyph in glyphs
    )

    image = Image.new(
        "1",
        (width, GLYPH_HEIGHT)
    )

    dst_x = 0

    for glyph in glyphs:

        raw = decompress(glyph["packed"])

        for x in range(glyph["width"]):

            for block in range(COLUMN_SIZE):

                value = raw[
                    x * COLUMN_SIZE + block
                ]

                for bit in range(8):

                    if value & (0x80 >> bit):

                        image.putpixel(
                            (
                                dst_x + x,
                                block * 8 + bit
                            ),
                            255
                        )

        dst_x += glyph["width"]

    image.save(filename)


# ------------------------------------------------------------
# Verify saved preview against the monochrome source image.
# Apply configured vertical offsets and check blank spacing.
# ------------------------------------------------------------

def verify_preview(source, glyphs, filename):
    regions = find_glyph_regions(source)
    if len(glyphs) != len(regions) + 1:
        raise RuntimeError("Unexpected glyph count")

    expected_width = sum(g["width"] for g in glyphs)
    with Image.open(filename) as saved:
        preview = saved.convert("1", dither=0)

    if preview.size != (expected_width, GLYPH_HEIGHT):
        raise RuntimeError(f"Invalid preview dimensions: {preview.size}")

    dst_x = 0
    for glyph, (start, end) in zip(glyphs, regions):
        width = end - start
        if glyph["bitmap_width"] != width:
            raise RuntimeError(f"Width mismatch for {glyph['char']!r}")

        expected = Image.new("1", (glyph["width"], GLYPH_HEIGHT))
        expected.paste(
            source.crop((start, 0, end, GLYPH_HEIGHT)),
            (0, GLYPH_Y_OFFSETS.get(glyph["char"], 0))
        )
        actual = preview.crop((dst_x, 0, dst_x + glyph["width"], GLYPH_HEIGHT))
        bbox = ImageChops.logical_xor(expected, actual).getbbox()
        if bbox is not None:
            raise RuntimeError(
                f"Pixel verification failed for glyph {glyph['char']!r}: "
                f"difference at {bbox} (glyph-local coordinates)"
            )
        dst_x += glyph["width"]

    space = glyphs[-1]
    if space["char"] != " " or preview.crop(
        (dst_x, 0, expected_width, GLYPH_HEIGHT)
    ).getbbox() is not None:
        raise RuntimeError("Invalid space glyph")

    print(f"Pixel verification passed: {len(regions)} source glyphs + space")


# ------------------------------------------------------------
# Print compression statistics
# ------------------------------------------------------------

def print_statistics(glyphs, ascii_table=False):

    total_raw = 0
    total_packed = 0

    print()

    print(
        f"{'Char':<6}"
        f"{'Index':>7}"
        f"{'Width':>7}"
        f"{'Raw':>8}"
        f"{'Packed':>8}"
        f"{'Ratio':>10}"
        f"{'Saved':>10}"
    )

    print("-" * 56)

    for index, glyph in enumerate(glyphs):

        raw = len(glyph["raw"])
        packed = len(glyph["packed"])

        ratio = raw / packed
        saved = 100 * (1 - packed / raw)

        total_raw += raw
        total_packed += packed

        print(
            f"{glyph['char']!r:<6}"
            f"${index:02x}    "
            f"{glyph['width']:>7}"
            f"{raw:>8}"
            f"{packed:>8}"
            f"{ratio:>9.2f}x"
            f"{saved:>9.1f}%"
        )

    metadata = len(glyphs) * 3

    if ascii_table:
        metadata += 128

    total_size = total_packed + metadata

    print("-" * 56)

    print(f"Glyphs:          {len(glyphs)}")
    print(f"Uncompressed:    {total_raw} bytes")
    print(f"Compressed:      {total_packed} bytes")
    print(f"Lookup tables:   {metadata} bytes")
    print(f"Total font size: {total_size} bytes")
    print(f"Memory pages:    {(total_size + 255) // 256}")
    print(f"Payload ratio:   {total_raw / total_packed:.2f}:1")

    print(
        f"Payload saved:   "
        f"{100 * (1 - total_packed / total_raw):.2f}%"
    )

    print(
        f"Overall saved:   "
        f"{100 * (1 - total_size / total_raw):.2f}%"
    )

    print()


# ------------------------------------------------------------
# Compression self-test
# ------------------------------------------------------------

def self_test():

    raw = (
        bytes([0x00, 0x18, 0xff, 0x18, 0x00]) * 6
        + bytes([0x00, 0x38, 0xff, 0x18, 0x00]) * 2
    )

    expected = bytes([
        0xae, 0x18, 0xff, 0x18,
        0x22, 0x38
    ])

    assert compress(raw) == expected
    assert decompress(expected) == raw

    # Test repeat counts exceeding eight columns.

    raw = bytes([0xff] * COLUMN_SIZE) * 24

    assert decompress(compress(raw)) == raw

    # Test empty columns.

    raw = bytes(COLUMN_SIZE * 40)

    assert decompress(compress(raw)) == raw

    # Test empty stream.

    assert compress(b"") == b""
    assert decompress(b"") == b""


# ------------------------------------------------------------
# Main
# ------------------------------------------------------------

def main():

    parser = argparse.ArgumentParser(
        description="CD-RLE C64 font compiler"
    )

    parser.add_argument(
        "input",
        help="Source font PNG"
    )

    parser.add_argument(
        "-o", "--output",
        default="font.inc",
        help="Assembly output file"
    )

    parser.add_argument(
        "--spacing",
        type=int,
        default=2,
        help="Inter-character spacing in pixels"
    )

    parser.add_argument(
        "--space-width",
        type=int,
        default=8,
        help="Width of the space character"
    )

    parser.add_argument(
        "--ascii-table",
        action="store_true",
        help="Generate ASCII conversion table"
    )

    parser.add_argument(
        "--preview",
        help="Generate decompressed PNG preview"
    )

    parser.add_argument(
        "--text",
        help="Scroll text to encode"
    )

    parser.add_argument(
        "--text-file",
        help="Read scroll text from file"
    )

    parser.add_argument(
        "--text-output",
        default="scroll_text.inc",
        help="Encoded scroll text output file"
    )

    args = parser.parse_args()

    if not 0 <= args.spacing <= 255:
        parser.error("Invalid character spacing")

    if not 1 <= args.space_width <= 255:
        parser.error("Invalid space width")

    if args.text is not None and args.text_file:
        parser.error(
            "Use either --text or --text-file"
        )

    self_test()

    # Load monochrome source image.

    with Image.open(args.input) as source:

        image = source.convert("1", dither=0)  # Image.NONE)

    if image.height != GLYPH_HEIGHT:

        raise ValueError(
            f"Expected image height {GLYPH_HEIGHT}, "
            f"got {image.height}"
        )

    # Extract and compress all glyphs.

    glyphs = compile_font(
        image,
        args.spacing,
        args.space_width
    )

    # Generate font assembly.

    asm = generate_asm(
        glyphs,
        args.ascii_table
    )

    Path(args.output).write_text(
        asm,
        encoding="ascii"
    )

    print_statistics(
        glyphs,
        args.ascii_table
    )

    print(f"Generated: {args.output}")

    # Generate decompressed preview.

    if args.preview:

        generate_preview(
            glyphs,
            args.preview
        )

        verify_preview(image, glyphs, args.preview)

        print(f"Generated: {args.preview}")

    # Load optional scroll text.

    text = args.text

    if args.text_file:

        text = Path(args.text_file).read_text(
            encoding="utf-8"
        )

        text = (
            text.replace("\r\n", " ")
                .replace("\n", " ")
                .replace("\r", " ")
        )

    # Generate encoded scroll text.

    if text is not None:

        asm = generate_scroll_asm(
            text,
            glyphs
        )

        Path(args.text_output).write_text(
            asm,
            encoding="ascii"
        )

        print(f"Generated: {args.text_output}")
        print(f"Scroll text: {len(text) + 1} bytes")


if __name__ == "__main__":
    main()
