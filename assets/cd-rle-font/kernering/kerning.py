
#!/usr/bin/env python3

import argparse
import json

from collections import Counter
from pathlib import Path
from PIL import Image


# ------------------------------------------------------------
# Font configuration
# ------------------------------------------------------------

FONT_HEIGHT = 40
COLUMN_BYTES = FONT_HEIGHT // 8

END_OF_TEXT = 0xff
MAX_GLYPHS = 255

BASE_GLYPHS = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz"
    "1234567890"
    "?.,!/() "
)

UNDEFINED_GLYPH = "?"


# ------------------------------------------------------------
# Extract glyphs from PNG
# ------------------------------------------------------------

def extract_glyphs(filename, layout_filename, threshold=128):

    image = Image.open(filename).convert("RGBA")

    with open(layout_filename) as f:
        layout = json.load(f)

    glyphs = {}

    # Preserve the original glyph indices regardless
    # of the ordering in the JSON layout file.

    for char in BASE_GLYPHS:

        if char not in layout:
            raise ValueError(f"Missing glyph: {char!r}")

        x, y, width, height = layout[char]

        if height != FONT_HEIGHT:
            raise ValueError(
                f"Invalid height for glyph {char!r}: {height}"
            )

        if not 1 <= width <= 255:
            raise ValueError(
                f"Invalid width for glyph {char!r}: {width}"
            )

        if (
            x < 0 or y < 0
            or x + width > image.width
            or y + height > image.height
        ):
            raise ValueError(
                f"Glyph outside image: {char!r}"
            )

        columns = []

        for col in range(width):

            bits = 0

            for row in range(height):

                r, g, b, a = image.getpixel(
                    (x + col, y + row)
                )

                luminance = (
                    r * 299
                    + g * 587
                    + b * 114
                ) // 1000

                if a >= 128 and luminance >= threshold:

                    bits |= 1 << (FONT_HEIGHT - 1 - row)

            columns.append(bits)

        glyphs[char] = columns

    return glyphs


# ------------------------------------------------------------
# Remove empty leading and trailing columns
# ------------------------------------------------------------

def trim_glyph(columns):

    start = 0
    end = len(columns)

    while start < end and columns[start] == 0:
        start += 1

    while end > start and columns[end - 1] == 0:
        end -= 1

    return columns[start:end]


# ------------------------------------------------------------
# Normalise glyph spacing
# ------------------------------------------------------------

def normalise_glyphs(glyphs, spacing):

    for char, columns in glyphs.items():

        trimmed = trim_glyph(columns)

        # Preserve the original width of blank glyphs,
        # such as the space character.

        if trimmed:

            glyphs[char] = trimmed + [0] * spacing

        if len(glyphs[char]) > 255:

            raise ValueError(
                f"Glyph too wide: {char!r}"
            )

    return glyphs


# ------------------------------------------------------------
# Read scrolltext
#
# Match the AWK parser:
#
#   Remove CR
#   Replace line boundaries with spaces
#   Preserve case
# ------------------------------------------------------------

def read_scrolltext(filename):

    text = Path(filename).read_text(
        encoding="utf-8"
    )

    text = text.replace("\r", "")

    lines = text.split("\n")

    # AWK does not treat the final newline as
    # an additional empty input record.

    if lines and lines[-1] == "":
        lines.pop()

    return " ".join(lines)


# ------------------------------------------------------------
# Collision detection
#
# clearance = 0:
#     Pixels may touch but must not overlap.
#
# clearance = 1:
#     Maintain one empty pixel around the glyph.
# ------------------------------------------------------------

def glyphs_collide(left, right, offset, clearance=1):

    for bx, b in enumerate(right):

        if b == 0:
            continue

        x = offset + bx

        for dx in range(-clearance, clearance + 1):

            ax = x + dx

            if not 0 <= ax < len(left):
                continue

            a = left[ax]

            if a == 0:
                continue

            for dy in range(-clearance, clearance + 1):

                if dy >= 0:
                    shifted = b << dy
                else:
                    shifted = b >> -dy

                if a & shifted:
                    return True

    return False


# ------------------------------------------------------------
# Merge two glyphs
# ------------------------------------------------------------

def merge_glyphs(left, right, offset):

    width = max(
        len(left),
        offset + len(right)
    )

    result = [0] * width

    for x, column in enumerate(left):

        result[x] |= column

    for x, column in enumerate(right):

        result[offset + x] |= column

    return result


# ------------------------------------------------------------
# Generate a kerned composite glyph
# ------------------------------------------------------------

def kern_pair(
    left,
    right,
    spacing=1,
    clearance=1,
    max_overlap=8
):

    left = trim_glyph(left)
    right = trim_glyph(right)

    if not left or not right:
        return None

    normal_offset = len(left) + spacing

    min_offset = max(
        1,
        len(left) - max_overlap
    )

    best_offset = normal_offset

    # Move the right-hand glyph towards the
    # left-hand glyph until a collision occurs.

    for offset in range(
        normal_offset,
        min_offset - 1,
        -1
    ):

        if glyphs_collide(
            left,
            right,
            offset,
            clearance
        ):
            break

        best_offset = offset

    composite = merge_glyphs(
        left,
        right,
        best_offset
    )

    # Add normal trailing glyph spacing.

    composite += [0] * spacing

    normal_width = (
        len(left)
        + spacing
        + len(right)
        + spacing
    )

    saved_columns = normal_width - len(composite)

    if saved_columns <= 0:
        return None

    # Width is stored in an 8-bit lookup table.

    if len(composite) > 255:
        return None

    return composite, saved_columns


# ------------------------------------------------------------
# Convert a 40-bit column into five bytes
# ------------------------------------------------------------

def column_to_bytes(column):

    return column.to_bytes(
        COLUMN_BYTES,
        byteorder="big"
    )


# ------------------------------------------------------------
# Column Delta-RLE compression
#
# Control byte:
#
#     7 6 5 | 4 3 2 1 0
#     repeat| delta mask
#
# Repeat field:
#     Number of columns - 1
#
# Delta mask:
#     Bit n indicates that byte n has changed.
#
# Changed bytes are stored in ascending byte order.
# ------------------------------------------------------------

def cd_rle_compress(columns):

    output = bytearray()

    previous = bytes(COLUMN_BYTES)

    pos = 0

    while pos < len(columns):

        current = column_to_bytes(columns[pos])

        mask = 0
        delta = bytearray()

        for i in range(COLUMN_BYTES):

            if current[i] != previous[i]:

                mask |= 1 << i

                delta.append(current[i])

        repeat = 1

        while (
            repeat < 8
            and pos + repeat < len(columns)
            and columns[pos + repeat] == columns[pos]
        ):

            repeat += 1

        control = (
            ((repeat - 1) << 5)
            | mask
        )

        output.append(control)
        output.extend(delta)

        previous = current

        pos += repeat

    return bytes(output)


# ------------------------------------------------------------
# Reference CD-RLE decompressor
# ------------------------------------------------------------

def cd_rle_decompress(data, width):

    previous = bytearray(COLUMN_BYTES)

    output = []

    pos = 0

    while len(output) < width:

        control = data[pos]
        pos += 1

        mask = control & 0x1f
        repeat = (control >> 5) + 1

        for i in range(COLUMN_BYTES):

            if mask & (1 << i):

                previous[i] = data[pos]
                pos += 1

        column = int.from_bytes(
            previous,
            byteorder="big"
        )

        output.extend(
            [column] * repeat
        )

    if len(output) != width:

        raise ValueError(
            "Invalid decompressed width"
        )

    if pos != len(data):

        raise ValueError(
            "Unexpected trailing compressed data"
        )

    return output


# ------------------------------------------------------------
# Analyse character-pair frequencies
# ------------------------------------------------------------

def analyse_pairs(text):

    return Counter(

        text[i:i + 2]

        for i in range(len(text) - 1)

        if not any(
            c.isspace()
            for c in text[i:i + 2]
        )
    )


# ------------------------------------------------------------
# Generate composite glyph candidates
# ------------------------------------------------------------

def generate_candidates(
    glyphs,
    text,
    spacing,
    clearance,
    max_overlap,
    min_frequency
):

    frequencies = analyse_pairs(text)

    candidates = []

    for pair, frequency in frequencies.items():

        if frequency < min_frequency:
            continue

        a, b = pair

        if a not in glyphs or b not in glyphs:
            continue

        result = kern_pair(
            glyphs[a],
            glyphs[b],
            spacing,
            clearance,
            max_overlap
        )

        if result is None:
            continue

        columns, saved_columns = result

        compressed = cd_rle_compress(columns)

        # Pointer low, pointer high and glyph width.

        cost = len(compressed) + 3

        # Visual benefit relative to memory cost.

        score = (
            frequency * saved_columns
        ) / cost

        candidates.append({

            "pair": pair,
            "columns": columns,
            "compressed": compressed,
            "frequency": frequency,
            "saved_columns": saved_columns,
            "cost": cost,
            "score": score

        })

    candidates.sort(
        key=lambda c: c["score"],
        reverse=True
    )

    return candidates


# ------------------------------------------------------------
# Select composite glyphs
# ------------------------------------------------------------

def select_composites(
    candidates,
    max_pairs,
    memory_budget,
    available_indices
):

    selected = []

    used_memory = 0

    limit = min(
        max_pairs,
        available_indices
    )

    for candidate in candidates:

        if len(selected) >= limit:
            break

        cost = candidate["cost"]

        if used_memory + cost > memory_budget:
            continue

        selected.append(candidate)

        used_memory += cost

    return selected


# ------------------------------------------------------------
# Build glyph index lookup table
# ------------------------------------------------------------

def build_glyph_indices(glyphs):

    if len(glyphs) > MAX_GLYPHS:

        raise ValueError(
            "Too many glyphs"
        )

    return {

        name: i

        for i, name in enumerate(glyphs)
    }


# ------------------------------------------------------------
# Encode scrolltext
#
# Same matching strategy as the AWK parser:
#
#   1. Attempt composite glyph.
#   2. Attempt single glyph.
#   3. Use undefined glyph.
# ------------------------------------------------------------

def encode_text(text, glyph_indices):

    output = bytearray()

    usage = Counter()

    undef = glyph_indices[UNDEFINED_GLYPH]

    pos = 0

    while pos < len(text):

        pair = text[pos:pos + 2]

        if len(pair) == 2 and pair in glyph_indices:

            output.append(
                glyph_indices[pair]
            )

            usage[pair] += 1

            pos += 2

        else:

            char = text[pos]

            output.append(
                glyph_indices.get(char, undef)
            )

            if char in glyph_indices:

                usage[char] += 1

            else:

                usage[UNDEFINED_GLYPH] += 1

            pos += 1

    # Reserve $ff exclusively for termination.

    output.append(END_OF_TEXT)

    return output, usage


# ------------------------------------------------------------
# Remove unused composite glyphs
# ------------------------------------------------------------

def remove_unused_composites(glyphs, usage):

    unused = [

        name

        for name in glyphs

        if len(name) == 2 and usage[name] == 0
    ]

    for name in unused:

        del glyphs[name]

    return glyphs


# ------------------------------------------------------------
# VASM byte output
# ------------------------------------------------------------

def write_bytes(f, data, columns=16):

    for pos in range(0, len(data), columns):

        chunk = data[pos:pos + columns]

        values = ",".join(

            f"${value:02x}"

            for value in chunk
        )

        f.write(
            f"    dc.b {values}\n"
        )


# ------------------------------------------------------------
# Generate font.inc
# ------------------------------------------------------------

def write_font(filename, glyphs):

    names = list(glyphs)

    with open(filename, "w") as f:

        f.write(
            "; Automatically generated font\n"
        )

        f.write(
            "; Column Delta-RLE with kerning\n\n"
        )

        f.write(
            f"glyph_count = {len(names)}\n\n"
        )

        # ----------------------------------------------------
        # Pointer low-byte table
        # ----------------------------------------------------

        f.write("glyph_ptr_lo:\n")

        for i, name in enumerate(names):

            f.write(
                f"    dc.b <glyph_{i:03d}"
                f"    ; ${i:02x} {name!r}\n"
            )

        # ----------------------------------------------------
        # Pointer high-byte table
        # ----------------------------------------------------

        f.write("\nglyph_ptr_hi:\n")

        for i, name in enumerate(names):

            f.write(
                f"    dc.b >glyph_{i:03d}"
                f"    ; ${i:02x} {name!r}\n"
            )

        # ----------------------------------------------------
        # Glyph width table
        # ----------------------------------------------------

        f.write("\nglyph_width:\n")

        for i, name in enumerate(names):

            f.write(
                f"    dc.b {len(glyphs[name])}"
                f"    ; ${i:02x} {name!r}\n"
            )

        # ----------------------------------------------------
        # Compressed glyph data
        # ----------------------------------------------------

        for i, name in enumerate(names):

            columns = glyphs[name]

            compressed = cd_rle_compress(columns)

            decompressed = cd_rle_decompress(
                compressed,
                len(columns)
            )

            if decompressed != columns:

                raise RuntimeError(
                    f"Verification failed: {name!r}"
                )

            f.write(
                f"\nglyph_{i:03d}:"
                f"    ; {name!r}, "
                f"{len(columns)} columns, "
                f"{len(compressed)} bytes\n"
            )

            write_bytes(f, compressed)


# ------------------------------------------------------------
# Generate scrolltext.inc
# ------------------------------------------------------------

def write_scrolltext(filename, data):

    with open(filename, "w") as f:

        f.write(
            "; Automatically generated scrolltext\n"
        )

        f.write(
            "; Includes $ff termination marker\n\n"
        )

        f.write(
            f"scrolltext_length = {len(data)}\n\n"
        )

        f.write("scrolltext:\n")

        write_bytes(f, data)

        f.write("\nscrolltext_end:\n")


# ------------------------------------------------------------
# Generate JSON glyph mapping
# ------------------------------------------------------------

def write_json_map(filename, glyph_indices):

    Path(filename).write_text(

        json.dumps(
            glyph_indices,
            indent=4
        ) + "\n"

    )


# ------------------------------------------------------------
# Generate AWK-compatible composite glyph mapping
#
# Format:
#
#     AV<TAB>70
#     VA<TAB>71
#     AT<TAB>72
#
# The original single-character glyphs are already
# defined in the AWK scrolltext parser.
# ------------------------------------------------------------

def write_awk_map(filename, glyph_indices):

    with open(filename, "w") as f:

        for glyph, index in glyph_indices.items():

            if len(glyph) != 2:
                continue

            f.write(
                f"{glyph}\t{index}\n"
            )


# ------------------------------------------------------------
# Calculate total compressed font size
# ------------------------------------------------------------

def font_size(glyphs):

    return sum(

        len(cd_rle_compress(columns)) + 3

        for columns in glyphs.values()
    )


# ------------------------------------------------------------
# Generate preview PNG
#
# Display all glyphs, including composite glyphs,
# using their actual decompressed pixel data.
# ------------------------------------------------------------

def write_preview(filename, glyphs):

    padding = 4
    glyphs_per_row = 8

    cell_width = (
        max(len(g) for g in glyphs.values())
        + padding * 2
    )

    cell_height = (
        FONT_HEIGHT + padding * 2
    )

    rows = (
        len(glyphs) + glyphs_per_row - 1
    ) // glyphs_per_row

    image = Image.new(

        "RGB",

        (
            cell_width * glyphs_per_row,
            cell_height * rows
        ),

        (0, 0, 0)
    )

    for i, columns in enumerate(glyphs.values()):

        compressed = cd_rle_compress(columns)

        decoded = cd_rle_decompress(
            compressed,
            len(columns)
        )

        x_offset = (
            (i % glyphs_per_row) * cell_width
            + padding
        )

        y_offset = (
            (i // glyphs_per_row) * cell_height
            + padding
        )

        for x, column in enumerate(decoded):

            for y in range(FONT_HEIGHT):

                bit = FONT_HEIGHT - 1 - y

                if column & (1 << bit):

                    image.putpixel(

                        (
                            x_offset + x,
                            y_offset + y
                        ),

                        (255, 255, 255)
                    )

    image.save(filename)


# ------------------------------------------------------------
# Display compression statistics
# ------------------------------------------------------------

def print_statistics(
    glyphs,
    glyph_indices,
    selected,
    usage,
    original_count,
    original_size,
    original_text_size,
    encoded
):

    print()
    print("Composite glyphs")
    print("-" * 72)

    print(
        f"{'Pair':<8}"
        f"{'Index':>8}"
        f"{'Width':>8}"
        f"{'Saved':>8}"
        f"{'Used':>8}"
        f"{'Bytes':>8}"
        f"{'Net':>8}"
    )

    total_saved_columns = 0

    for candidate in selected:

        pair = candidate["pair"]

        if pair not in glyphs:
            continue

        cost = candidate["cost"]

        count = usage[pair]

        saved = candidate["saved_columns"]

        net = cost - count

        total_saved_columns += saved * count

        print(
            f"{pair:<8}"
            f'{("$%02x" % glyph_indices[pair]):>8}'
            f"{len(glyphs[pair]):>8}"
            f"{saved:>8}"
            f"{count:>8}"
            f"{cost:>8}"
            f"{net:>8}"
        )

    new_size = font_size(glyphs)

    font_overhead = new_size - original_size

    text_saved = original_text_size - len(encoded)

    net_overhead = font_overhead - text_saved

    print()
    print("Memory statistics")
    print("-" * 44)

    print(
        f"Original glyphs:       {original_count:6d}"
    )

    print(
        f"Composite glyphs:      "
        f"{len(glyphs) - original_count:6d}"
    )

    print(
        f"Total glyphs:          {len(glyphs):6d}"
    )

    print()

    print(
        f"Original font:         "
        f"{original_size:6d} bytes"
    )

    print(
        f"Extended font:         "
        f"{new_size:6d} bytes"
    )

    print(
        f"Font overhead:         "
        f"{font_overhead:6d} bytes"
    )

    print()

    print(
        f"Original scrolltext:   "
        f"{original_text_size:6d} bytes"
    )

    print(
        f"Encoded scrolltext:    "
        f"{len(encoded):6d} bytes"
    )

    print(
        f"Scrolltext savings:    "
        f"{text_saved:6d} bytes"
    )

    print()

    print(
        f"Net memory overhead:   "
        f"{net_overhead:6d} bytes"
    )

    print(
        f"Pixel columns saved:   "
        f"{total_saved_columns:6d}"
    )

    print()

    if original_size:

        overhead_percent = (
            font_overhead / original_size
        ) * 100

        print(
            f"Font size increase:    "
            f"{overhead_percent:6.2f}%"
        )

    if original_text_size:

        savings_percent = (
            text_saved / original_text_size
        ) * 100

        print(
            f"Scrolltext reduction:  "
            f"{savings_percent:6.2f}%"
        )


# ------------------------------------------------------------
# Main
# ------------------------------------------------------------

def main():

    parser = argparse.ArgumentParser(

        description=(
            "C64 CD-RLE font compressor "
            "with composite glyph kerning"
        )
    )

    parser.add_argument("font")
    parser.add_argument("layout")
    parser.add_argument("text")

    parser.add_argument(
        "--spacing",
        type=int,
        default=1
    )

    parser.add_argument(
        "--clearance",
        type=int,
        default=1
    )

    parser.add_argument(
        "--max-overlap",
        type=int,
        default=8
    )

    parser.add_argument(
        "--max-pairs",
        type=int,
        default=16
    )

    parser.add_argument(
        "--min-frequency",
        type=int,
        default=1
    )

    parser.add_argument(
        "--budget",
        type=int,
        default=1024
    )

    parser.add_argument(
        "--threshold",
        type=int,
        default=128
    )

    parser.add_argument(
        "--font-out",
        default="font.inc"
    )

    parser.add_argument(
        "--text-out",
        default="scrolltext.inc"
    )

    parser.add_argument(
        "--map-out",
        default="glyph_map.json"
    )

    parser.add_argument(
        "--awk-map-out",
        default="glyph_map.tsv"
    )

    parser.add_argument(
        "--preview-out",
        default="font_preview.png"
    )

    parser.add_argument(
        "--binary-out",
        default=None
    )

    args = parser.parse_args()

    if min(

        args.spacing,
        args.clearance,
        args.max_overlap,
        args.max_pairs,
        args.budget

    ) < 0:

        parser.error(
            "Numeric parameters must be non-negative"
        )

    if args.min_frequency < 1:

        parser.error(
            "Minimum frequency must be at least 1"
        )

    if not 0 <= args.threshold <= 255:

        parser.error(
            "Threshold must be between 0 and 255"
        )

    # --------------------------------------------------------
    # Extract original glyphs
    # --------------------------------------------------------

    glyphs = extract_glyphs(

        args.font,
        args.layout,
        args.threshold
    )

    glyphs = normalise_glyphs(
        glyphs,
        args.spacing
    )

    original_count = len(glyphs)

    original_size = font_size(glyphs)

    # --------------------------------------------------------
    # Read scrolltext
    # --------------------------------------------------------

    text = read_scrolltext(args.text)

    # Include the $ff termination marker.

    original_text_size = len(text) + 1

    # --------------------------------------------------------
    # Generate composite glyph candidates
    # --------------------------------------------------------

    candidates = generate_candidates(

        glyphs,
        text,
        args.spacing,
        args.clearance,
        args.max_overlap,
        args.min_frequency
    )

    # --------------------------------------------------------
    # Select composite glyphs within memory budget
    # --------------------------------------------------------

    selected = select_composites(

        candidates,
        args.max_pairs,
        args.budget,
        MAX_GLYPHS - original_count
    )

    # --------------------------------------------------------
    # Append composite glyphs
    # --------------------------------------------------------

    for candidate in selected:

        glyphs[candidate["pair"]] = (
            candidate["columns"]
        )

    # --------------------------------------------------------
    # Build glyph index lookup table
    # --------------------------------------------------------

    glyph_indices = build_glyph_indices(glyphs)

    # --------------------------------------------------------
    # Encode scrolltext
    # --------------------------------------------------------

    encoded, usage = encode_text(
        text,
        glyph_indices
    )

    # --------------------------------------------------------
    # Remove unused composite glyphs
    # --------------------------------------------------------

    glyphs = remove_unused_composites(
        glyphs,
        usage
    )

    # --------------------------------------------------------
    # Rebuild indices after removing unused composites
    # --------------------------------------------------------

    glyph_indices = build_glyph_indices(glyphs)

    encoded, usage = encode_text(
        text,
        glyph_indices
    )

    # --------------------------------------------------------
    # Generate output files
    # --------------------------------------------------------

    write_font(
        args.font_out,
        glyphs
    )

    write_scrolltext(
        args.text_out,
        encoded
    )

    write_json_map(
        args.map_out,
        glyph_indices
    )

    write_awk_map(
        args.awk_map_out,
        glyph_indices
    )

    write_preview(
        args.preview_out,
        glyphs
    )

    # Optional reference binary for comparing
    # against the output of the AWK parser.

    if args.binary_out:

        Path(args.binary_out).write_bytes(
            encoded
        )

    # --------------------------------------------------------
    # Display statistics
    # --------------------------------------------------------

    print_statistics(

        glyphs,
        glyph_indices,
        selected,
        usage,
        original_count,
        original_size,
        original_text_size,
        encoded
    )


if __name__ == "__main__":

    main()
