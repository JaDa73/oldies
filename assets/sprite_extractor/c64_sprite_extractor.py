#!/usr/bin/env python3
"""Select 24×21 crops from a PNG and export Commodore 64 sprite data.

Linux Mint / Ubuntu: sudo apt install python3-tk python3-pil.imagetk
Run: python3 c64_sprite_extractor.py [sheet.png]
"""

import argparse
import os
import re
import sys
import tempfile
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

try:
    from PIL import Image, ImageDraw, ImageTk
except ImportError as exc:
    raise SystemExit(
        "Pillow with ImageTk is required. On Linux Mint / Ubuntu, run "
        "'sudo apt install python3-pil.imagetk'."
    ) from exc


WIDTH, HEIGHT = 24, 21
SCREEN_WIDTH, SCREEN_HEIGHT = 320, 200
NEAREST = getattr(Image, "Resampling", Image).NEAREST
ZOOMS = (1, 2, 3, 4, 6, 8, 12, 16, 24, 32)
# Pepto RGB values for preview and source colour matching.
PALETTE = (
    ("Black", 0x000000), ("White", 0xFFFFFF), ("Red", 0x68372B),
    ("Cyan", 0x70A4B2), ("Purple", 0x6F3D86), ("Green", 0x588D43),
    ("Blue", 0x352879), ("Yellow", 0xB8C76F), ("Orange", 0x6F4F25),
    ("Brown", 0x433900), ("Light red", 0x9A6759), ("Dark grey", 0x444444),
    ("Grey", 0x6C6C6C), ("Light green", 0x9AD284), ("Light blue", 0x6C5EB5),
    ("Light grey", 0x959595),
)
PALETTE_LABELS = tuple(f"{i:02}  {name}" for i, (name, _) in enumerate(PALETTE))
PREVIEW_BACKGROUNDS = ("RGB key / black", "Checkerboard", *PALETTE_LABELS)

HELP = """Open a PNG and click a crop origin to add it. Click the same origin again
to remove it. Exports follow the order shown in the Sprites list.

Grid mode snaps to the configured step and offset. Free mode treats the
clicked pixel as the top-left corner. Each crop is always 24 × 21 pixels.
The crop can overlap any sheet edge. Areas outside the PNG are transparent,
and multicolour conversion clears any pair that straddles the sheet edge.
Use the X/Y fields or focus the canvas and press the arrow keys to nudge the
active crop. Toggle crop adds or removes it. Move selected applies the
active coordinates to the highlighted sprite in the list. Drag a selected
crop on the sheet to move it in Grid or Free mode. Escape cancels the drag.

Zoom with the mouse wheel or toolbar. Fit picks the largest integer zoom
that fits (1× minimum). Drag with the middle button to pan.
The 320×200 frame marks the centered C64 screen area on sheets large
enough to contain it. Toggle the frame in the toolbar. Scroll over the
right panel to reach additional controls in a short window.
Use Pick background and click a blank pixel on the sheet to set the exact
RGB transparency key. Right-clicking the sheet also samples the key.
Every source pixel with that RGB value becomes eligible for transparency.

Hires encodes visible pixels as 1. Multicolour encodes horizontal pairs.
A pair is transparent if both pixels are transparent. Otherwise the closest
of the three sprite colours is picked using the visible pixels in that pair.
Alpha below the threshold and pixels matching the RGB key are transparent.
The preview shows the packed data using the selected VIC-II colour indices.
The preview background is the sampled RGB key, or black when the key is
off. You can also choose a C64 colour or a checkerboard. This display
setting is separate from the RGB key used for conversion. The preview
reports the transparent pixel count from the packed sprite.
Conversion settings apply to the entire selection.

Select a crop and click Edit mask to erase bitmap pixels from that sprite.
Paint with the left button and restore with the right. Hires edits single
pixels and multicolour edits pairs. Apply mask to keep the edit while the
sheet is open. The mask is used for all exports.

PNG export can save original crops or converted crops with transparency.
Binary and VASM exports use the selected stride. For data used directly by
VIC-II sprite pointers, choose 64 bytes and place the first sprite on a
64-byte boundary in the active VIC-II bank."""


def palette_rgb(index):
    value = PALETTE[index][1]
    return (value >> 16, (value >> 8) & 255, value & 255)


@dataclass
class CropGesture:
    pointer: tuple[int, int]
    origin: tuple[int, int] | None
    moving: bool = False


@dataclass(frozen=True)
class Conversion:
    multicolour: bool = False
    sprite: int = 1
    shared_0: int = 2
    shared_1: int = 3
    threshold: int = 128
    key: tuple[int, int, int] | None = None

    @property
    def colours(self):
        if self.multicolour:
            return (None, palette_rgb(self.shared_0), palette_rgb(self.sprite),
                    palette_rgb(self.shared_1))
        return (None, palette_rgb(self.sprite))

    def visible(self, pixel):
        return pixel[3] >= self.threshold and pixel[:3] != self.key


def crop_at(image, point, *, whole_pairs=False):
    x, y = point
    # Pillow fills the portion outside an RGBA image with transparent pixels.
    crop = image.crop((x, y, x + WIDTH, y + HEIGHT))
    if whole_pairs:
        left = max(0, -x)
        right = min(WIDTH, image.width - x)
        for edge in (left, right):
            if edge % 2:
                crop.paste((0, 0, 0, 0), (edge - 1, 0, edge + 1, HEIGHT))
    return crop


def encode(crop, settings):
    """Pack a sprite MSB-first in 21 rows of three bytes."""
    if crop.size != (WIDTH, HEIGHT):
        raise ValueError(f"Expected a {WIDTH} × {HEIGHT} crop")
    pixels = crop.convert("RGBA").load()
    step = 2 if settings.multicolour else 1
    colours = settings.colours
    data = bytearray()

    for y in range(HEIGHT):
        row = 0
        for x in range(0, WIDTH, step):
            visible = [pixels[x + dx, y][:3] for dx in range(step)
                       if settings.visible(pixels[x + dx, y])]
            code = int(bool(visible))
            if visible and settings.multicolour:
                code = min(
                    range(1, 4),
                    key=lambda index: sum(
                        (source - target) ** 2
                        for pixel in visible
                        for source, target in zip(pixel, colours[index])
                    ),
                )
            row = (row << step) | code
        data.extend(row.to_bytes(3, "big"))
    return bytes(data)


def decode(data, settings):
    """Render the packed bits as displayed by the VIC-II."""
    if len(data) != 63:
        raise ValueError("Expected 63 bytes of sprite data")
    step = 2 if settings.multicolour else 1
    colours = settings.colours
    preview = Image.new("RGBA", (WIDTH, HEIGHT))
    pixels = preview.load()
    for y in range(HEIGHT):
        row = int.from_bytes(data[y * 3:y * 3 + 3], "big")
        for x in range(0, WIDTH, step):
            code = (row >> (WIDTH - step - x)) & ((1 << step) - 1)
            if code:
                colour = (*colours[code], 255)
                for dx in range(step):
                    pixels[x + dx, y] = colour
    return preview


def binary_data(sprites, stride):
    return b"".join(data.ljust(stride, b"\0") for _, data in sprites)


def vasm_source(sprites, stride, prefix, settings):
    mode = "multicolour" if settings.multicolour else "hires"
    key = "off" if settings.key is None else "#%02X%02X%02X" % settings.key
    lines = [
        f"; C64 {mode} sprites. Each visible row occupies three bytes.",
        f"; RGB transparency key = {key}",
        f"; Per-sprite colour ($D027 + sprite number) = ${settings.sprite:02X}",
    ]
    if settings.multicolour:
        lines.extend([f"; Shared colour $D025 = ${settings.shared_0:02X}",
                      f"; Shared colour $D026 = ${settings.shared_1:02X}"])
    if stride == 64:
        lines.append("; Place this block on a 64-byte boundary in the active VIC-II bank.")
    lines.extend(["", f"{prefix}_count = {len(sprites)}",
                  f"{prefix}_stride = {stride}", "", f"{prefix}:"])
    for index, ((x, y), data) in enumerate(sprites):
        lines.append(f"{prefix}_{index:03d}:  ; source x={x}, y={y}")
        for offset in range(0, len(data), 3):
            values = ",".join(f"${byte:02X}" for byte in data[offset:offset + 3])
            lines.append(f"        dc.b {values}")
        if stride == 64:
            lines.append("        dc.b $00  ; padding")
        lines.append("")
    return "\n".join(lines)


def stage_write(destination, writer):
    """Prepare a complete file next to its destination for atomic replacement."""
    fd, filename = tempfile.mkstemp(prefix=".sprite-", dir=destination.parent)
    os.close(fd)
    temporary = Path(filename)
    try:
        writer(temporary)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return temporary


def checkerboard(size, tile, origin=(0, 0), colours=("#252a33", "#303743")):
    image = Image.new("RGB", size, colours[0])
    draw = ImageDraw.Draw(image)
    ox, oy = origin
    for y in range(-(oy % tile), size[1], tile):
        parity = ((y + oy) // tile + ox // tile) % 2
        for x in range(-(ox % tile) + (1 - parity) * tile, size[0], 2 * tile):
            draw.rectangle((x, y, x + tile - 1, y + tile - 1), fill=colours[1])
    return image


def mask_units(mask, step):
    return {(x // step, y) for x, y in mask}


def apply_mask(crop, mask, step):
    if not mask:
        return crop
    masked = crop.copy()
    alpha = masked.getchannel("A")
    for x, y in mask_units(mask, step):
        for dx in range(step):
            alpha.putpixel((x * step + dx, y), 0)
    masked.putalpha(alpha)
    return masked


@dataclass
class MaskStroke:
    button: int
    first: tuple[int, int]
    last: tuple[int, int]
    before: set[tuple[int, int]]
    rectangle: bool


class MaskEditor:
    SCALE = 12

    def __init__(self, parent, source, settings, mask, on_apply):
        self.source = source
        self.settings = settings
        self.on_apply = on_apply
        self.step = 2 if settings.multicolour else 1
        self.mask = set(mask)
        self.undo_stack = []
        self.redo_stack = []
        self.stroke = None
        self.window = tk.Toplevel(parent)
        self.window.title("Edit sprite mask")
        self.window.transient(parent)
        self.window.resizable(False, False)
        self.mode = tk.StringVar(master=self.window, value="Brush")
        panel = ttk.Frame(self.window, padding=12)
        panel.pack(fill="both", expand=True)
        toolbar = ttk.Frame(panel)
        toolbar.pack(fill="x", pady=(0, 8))
        for mode in ("Brush", "Rectangle"):
            ttk.Radiobutton(toolbar, text=mode, variable=self.mode, value=mode).pack(
                side="left", padx=(0, 10))
        self.undo_button = ttk.Button(toolbar, text="Undo", command=self.undo)
        self.undo_button.pack(side="left")
        self.redo_button = ttk.Button(toolbar, text="Redo", command=self.redo)
        self.redo_button.pack(side="left", padx=4)
        ttk.Button(toolbar, text="Reset mask", command=self.reset).pack(side="left")
        ttk.Label(panel, text="Left-drag to mask. Right-drag to restore.",
                  style="Quiet.TLabel").pack(anchor="w", pady=(0, 8))
        previews = ttk.Frame(panel)
        previews.pack()
        self.size = (WIDTH * self.SCALE, HEIGHT * self.SCALE)
        left = ttk.Frame(previews)
        left.pack(side="left", padx=(0, 12))
        ttk.Label(left, text="Source and mask").pack(anchor="w")
        self.canvas = tk.Canvas(left, width=self.size[0], height=self.size[1],
                                highlightthickness=0, borderwidth=0, cursor="crosshair")
        self.canvas.pack()
        right = ttk.Frame(previews)
        right.pack(side="left")
        ttk.Label(right, text="Converted sprite").pack(anchor="w")
        self.result = ttk.Label(right)
        self.result.pack()
        for button in (1, 3):
            self.canvas.bind(f"<ButtonPress-{button}>", self.begin)
            self.canvas.bind(f"<B{button}-Motion>", self.motion)
            self.canvas.bind(f"<ButtonRelease-{button}>", self.end)
        footer = ttk.Frame(panel)
        footer.pack(fill="x", pady=(10, 0))
        ttk.Button(footer, text="Apply mask", command=self.apply,
                   style="Accent.TButton").pack(side="right")
        ttk.Button(footer, text="Cancel", command=self.window.destroy).pack(
            side="right", padx=(0, 6))
        self.window.bind("<Escape>", lambda _: self.window.destroy())
        self.window.bind("<Control-z>", self.undo)
        self.window.bind("<Control-y>", self.redo)
        self.draw()
        self.window.grab_set()
        self.canvas.focus_set()

    def cell(self, event):
        return (max(0, min(event.x // (self.SCALE * self.step), WIDTH // self.step - 1)),
                max(0, min(event.y // self.SCALE, HEIGHT - 1)))

    def begin(self, event):
        if self.stroke is not None:
            return
        point = self.cell(event)
        self.stroke = MaskStroke(event.num, point, point, self.mask.copy(),
                                 self.mode.get() == "Rectangle")
        self.paint(point)

    def motion(self, event):
        if self.stroke is not None:
            self.paint(self.cell(event))

    def paint(self, point):
        stroke = self.stroke
        cells = Image.new("1", (WIDTH // self.step, HEIGHT))
        draw = ImageDraw.Draw(cells)
        if stroke.rectangle:
            x0, y0 = stroke.first
            x1, y1 = point
            draw.rectangle((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)), fill=1)
            self.mask = stroke.before.copy()
        else:
            draw.line((stroke.last, point), fill=1)
        pixels = cells.load()
        affected = {(x * self.step + dx, y) for y in range(HEIGHT)
                    for x in range(WIDTH // self.step) if pixels[x, y]
                    for dx in range(self.step)}
        if stroke.button == 1:
            self.mask.update(affected)
        else:
            self.mask.difference_update(affected)
        stroke.last = point
        self.draw()

    def end(self, event):
        if self.stroke is None or self.stroke.button != event.num:
            return
        point = self.cell(event)
        if point != self.stroke.last:
            self.paint(point)
        self.remember(self.stroke.before)
        self.stroke = None
        self.update_history_buttons()

    def remember(self, before):
        if before != self.mask:
            self.undo_stack.append(before)
            self.redo_stack.clear()

    def reset(self):
        if self.stroke is None and self.mask:
            before, self.mask = self.mask, set()
            self.remember(before)
            self.draw()

    def undo(self, _=None):
        if self.stroke is None and self.undo_stack:
            self.redo_stack.append(self.mask)
            self.mask = self.undo_stack.pop()
            self.draw()
        return "break"

    def redo(self, _=None):
        if self.stroke is None and self.redo_stack:
            self.undo_stack.append(self.mask)
            self.mask = self.redo_stack.pop()
            self.draw()
        return "break"

    def update_history_buttons(self):
        self.undo_button.configure(state="normal" if self.undo_stack else "disabled")
        self.redo_button.configure(state="normal" if self.redo_stack else "disabled")

    def draw(self):
        source = checkerboard(self.size, 2 * self.SCALE)
        enlarged = self.source.resize(self.size, NEAREST)
        source.paste(enlarged, mask=enlarged.getchannel("A"))
        self.source_photo = ImageTk.PhotoImage(source, master=self.window)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.source_photo, anchor="nw")
        dx = self.step * self.SCALE
        for x, y in mask_units(self.mask, self.step):
            left, top = x * dx, y * self.SCALE
            self.canvas.create_rectangle(left, top, left + dx, top + self.SCALE,
                                         fill="#ef796f", stipple="gray50", width=0)
        for x in range(0, self.size[0], dx):
            self.canvas.create_line(x, 0, x, self.size[1], fill="#8292a8", dash=(1, 2))
        for y in range(0, self.size[1], self.SCALE):
            self.canvas.create_line(0, y, self.size[0], y, fill="#8292a8", dash=(1, 2))

        data = encode(apply_mask(self.source, self.mask, self.step), self.settings)
        converted = decode(data, self.settings).resize(self.size, NEAREST)
        surface = checkerboard(self.size, 2 * self.SCALE)
        surface.paste(converted, mask=converted.getchannel("A"))
        self.result_photo = ImageTk.PhotoImage(surface, master=self.window)
        self.result.configure(image=self.result_photo)
        self.update_history_buttons()

    def apply(self):
        self.on_apply(frozenset(self.mask))
        self.window.destroy()


class Extractor:
    def __init__(self, root):
        self.root = root
        self.image = None
        self.sheet = None
        self.points = []
        self.masks = {}
        self.active_index = None
        self.crop_gesture = None
        self.sheet_photo = None
        self.preview_photos = ()
        self.paint_job = None
        self.key = None
        self.picking_key = False
        self.view_zoom = 2
        self.zoom = tk.StringVar(value="2×")
        self.grid_mode = tk.BooleanVar(value=True)
        self.show_grid = tk.BooleanVar(value=True)
        self.show_screen_frame = tk.BooleanVar(value=True)
        self.grid_values = [tk.StringVar(value=n) for n in ("24", "21", "0", "0")]
        self.coords = [tk.StringVar(value="0") for _ in range(2)]
        self.mode = tk.StringVar(value="Hires")
        self.preview_background = tk.StringVar(value=PREVIEW_BACKGROUNDS[0])
        self.preview_transparency = tk.StringVar()
        self.palette_vars = [tk.StringVar(value=PALETTE_LABELS[n]) for n in (1, 2, 3)]
        self.threshold = tk.StringVar(value="128")
        self.stride = tk.StringVar(value="64")
        self.prefix = tk.StringVar(value="sprite")
        self.png_type = tk.StringVar(value="Original crops")
        self.filename = tk.StringVar(value="Open a PNG sprite sheet")
        self.pointer = tk.StringVar()
        self.status = tk.StringVar(value="Ready")
        self.count = tk.StringVar()
        self.crop_status = tk.StringVar()
        self.setup()
        for value in (self.mode, self.preview_background, *self.palette_vars,
                      self.threshold, *self.coords):
            value.trace_add("write", self.settings_changed)
        for value in self.grid_values:
            value.trace_add("write", self.grid_changed)
        self.stride.trace_add("write", lambda *_: self.update_count())
        self.refresh_selection()

    def setup(self):
        self.root.title("C64 Sprite Extractor")
        self.root.geometry("1100x780")
        self.root.minsize(800, 540)
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background="#f1f3f6")
        style.configure("TLabel", background="#f1f3f6", foreground="#172133")
        style.configure("TCheckbutton", background="#f1f3f6", foreground="#172133")
        style.configure("TRadiobutton", background="#f1f3f6", foreground="#172133")
        style.configure("Section.TLabel", font=("TkDefaultFont", 11, "bold"))
        style.configure("Quiet.TLabel", foreground="#475870")
        style.configure("Accent.TButton", background="#215c54", foreground="white")
        style.map("Accent.TButton", background=[("active", "#174941"),
                                                ("disabled", "#d9dfe5")],
                  foreground=[("disabled", "#596675")])
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        toolbar = ttk.Frame(self.root, padding=(12, 9))
        toolbar.grid(row=0, column=0, sticky="ew")
        toolbar.columnconfigure(1, weight=1)
        ttk.Button(toolbar, text="Open PNG...", command=self.open_dialog,
                   style="Accent.TButton").grid(row=0, column=0)
        ttk.Label(toolbar, textvariable=self.filename).grid(row=0, column=1, padx=12,
                                                            sticky="w")
        ttk.Label(toolbar, text="Zoom").grid(row=0, column=2, padx=(8, 3))
        ttk.Button(toolbar, text="-", width=3, command=lambda: self.step_zoom(-1)).grid(
            row=0, column=3)
        zoom_box = ttk.Combobox(toolbar, textvariable=self.zoom, state="readonly",
                                values=[f"{level}×" for level in ZOOMS], width=5)
        zoom_box.grid(row=0, column=4, padx=4)
        zoom_box.bind("<<ComboboxSelected>>", self.zoom_selected)
        ttk.Button(toolbar, text="+", width=3, command=lambda: self.step_zoom(1)).grid(
            row=0, column=5)
        ttk.Button(toolbar, text="Fit", command=self.fit_zoom).grid(row=0, column=6,
                                                                    padx=(8, 0))
        ttk.Checkbutton(toolbar, text="320×200 frame", variable=self.show_screen_frame,
                        command=self.schedule_paint).grid(row=0, column=7, padx=(10, 0))
        ttk.Button(toolbar, text="Help", command=self.show_help).grid(row=0, column=8,
                                                                      padx=(10, 0))

        body = ttk.Frame(self.root, padding=(12, 0, 12, 0))
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        sheet_panel = ttk.Frame(body)
        sheet_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        sheet_panel.columnconfigure(0, weight=1)
        sheet_panel.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(sheet_panel, background="#1a202b", highlightthickness=1,
                                highlightcolor="#54aa98", highlightbackground="#303a4a",
                                borderwidth=0, confine=True, takefocus=True)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        xbar = ttk.Scrollbar(sheet_panel, orient="horizontal", command=self.canvas.xview)
        ybar = ttk.Scrollbar(sheet_panel, orient="vertical", command=self.canvas.yview)
        xbar.grid(row=1, column=0, sticky="ew")
        ybar.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(xscrollcommand=lambda *args: self.did_scroll(xbar, *args),
                              yscrollcommand=lambda *args: self.did_scroll(ybar, *args))
        self.canvas.bind("<Configure>", lambda _: self.schedule_paint())
        self.canvas.bind("<ButtonPress-1>", self.begin_crop_gesture)
        self.canvas.bind("<B1-Motion>", self.drag_crop)
        self.canvas.bind("<ButtonRelease-1>", self.finish_crop_gesture)
        self.canvas.bind("<Escape>", self.cancel_crop_gesture)
        self.canvas.bind("<Button-3>", self.sample_key)
        self.canvas.bind("<Motion>", self.sheet_motion)
        self.canvas.bind("<Leave>", lambda _: self.pointer.set(""))
        self.canvas.bind("<Button-2>", lambda e: self.canvas.scan_mark(e.x, e.y))
        self.canvas.bind("<B2-Motion>", lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1))
        for event in ("<Button-4>", "<Button-5>", "<MouseWheel>"):
            self.canvas.bind(event, self.wheel_zoom)
        for key, dx, dy in (("Left", -1, 0), ("Right", 1, 0),
                            ("Up", 0, -1), ("Down", 0, 1)):
            self.canvas.bind(f"<{key}>", lambda _, x=dx, y=dy: self.nudge(x, y))
        self.canvas.bind("<space>", lambda _: self.toggle_crop())

        sidebar = tk.Canvas(body, width=344, highlightthickness=0, background="#f1f3f6")
        sidebar.grid(row=0, column=1, sticky="ns")
        controls = ttk.Frame(sidebar, padding=(2, 0, 4, 4))
        window = sidebar.create_window(0, 0, anchor="nw", window=controls)
        controls.bind("<Configure>", lambda _: sidebar.configure(scrollregion=sidebar.bbox("all")))
        sidebar.bind("<Configure>", lambda e: sidebar.itemconfigure(window, width=e.width))
        controls.columnconfigure(0, weight=1)
        self.setup_controls(controls)

        def scroll_controls(event):
            direction = -1 if event.num == 4 or event.delta > 0 else 1
            sidebar.yview_scroll(direction, "units")
            return "break"

        def reveal_focused_control(event):
            widget = event.widget
            top = widget.winfo_rooty() - controls.winfo_rooty()
            bottom = top + widget.winfo_height()
            view_top = sidebar.canvasy(0)
            height = sidebar.winfo_height()
            if top < view_top:
                sidebar.yview_moveto(top / controls.winfo_height())
            elif bottom > view_top + height:
                sidebar.yview_moveto((bottom - height) / controls.winfo_height())

        def bind_sidebar(widget):
            if not isinstance(widget, tk.Listbox):
                for event in ("<Button-4>", "<Button-5>", "<MouseWheel>"):
                    widget.bind(event, scroll_controls)
            if widget is not sidebar:
                widget.bind("<FocusIn>", reveal_focused_control, add="+")
            for child in widget.winfo_children():
                bind_sidebar(child)

        bind_sidebar(sidebar)

        footer = ttk.Frame(self.root, padding=(12, 8))
        footer.grid(row=2, column=0, sticky="ew")
        ttk.Label(footer, textvariable=self.status).pack(side="left")
        ttk.Label(footer, textvariable=self.pointer, style="Quiet.TLabel").pack(side="right")
        self.root.bind("<Control-o>", lambda _: self.open_dialog())
        self.root.bind("<F1>", lambda _: self.show_help())

    def setup_controls(self, controls):
        def section(title, row):
            frame = ttk.Frame(controls)
            frame.grid(row=row, column=0, sticky="ew", pady=(1 if row == 0 else 9, 0))
            ttk.Label(frame, text=title, style="Section.TLabel").pack(anchor="w", pady=(0, 4))
            return frame

        framing = section("Crop  ·  24 × 21 px", 0)
        row = ttk.Frame(framing)
        row.pack(fill="x")
        ttk.Radiobutton(row, text="Grid", variable=self.grid_mode, value=True).pack(side="left")
        ttk.Radiobutton(row, text="Free", variable=self.grid_mode, value=False).pack(side="left",
                                                                                    padx=10)
        ttk.Checkbutton(row, text="Show grid", variable=self.show_grid,
                        command=self.schedule_paint).pack(side="right")
        row = ttk.Frame(framing)
        row.pack(fill="x", pady=3)
        for label, variable in zip(("Step X", "Step Y", "Off X", "Off Y"), self.grid_values):
            field = ttk.Frame(row)
            field.pack(side="left", expand=True, fill="x")
            ttk.Label(field, text=label).pack(anchor="w")
            ttk.Entry(field, textvariable=variable, width=6).pack(anchor="w")
        row = ttk.Frame(framing)
        row.pack(fill="x", pady=(3, 0))
        for label, variable in zip(("X", "Y"), self.coords):
            ttk.Label(row, text=label).pack(side="left", padx=(0, 3))
            field = ttk.Entry(row, textvariable=variable, width=6)
            field.pack(side="left", padx=(0, 9))
            field.bind("<Return>", lambda _: self.toggle_crop())
        ttk.Button(row, text="Toggle crop", command=self.toggle_crop).pack(side="right")
        ttk.Label(framing, textvariable=self.crop_status, style="Quiet.TLabel").pack(anchor="w")

        selection = section("Sprites", 1)
        row = ttk.Frame(selection)
        row.pack(fill="x")
        self.sprite_list = tk.Listbox(row, height=4, exportselection=False,
                                      background="#ffffff", foreground="#172133",
                                      selectbackground="#215c54", selectforeground="#ffffff",
                                      highlightthickness=0, activestyle="none", relief="solid",
                                      borderwidth=1)
        self.sprite_list.pack(side="left", expand=True, fill="x")
        list_bar = ttk.Scrollbar(row, orient="vertical", command=self.sprite_list.yview)
        list_bar.pack(side="right", fill="y")
        self.sprite_list.configure(yscrollcommand=list_bar.set)
        self.sprite_list.bind("<<ListboxSelect>>", self.choose_sprite)
        self.sprite_list.bind("<Delete>", lambda _: self.remove_sprite())
        row = ttk.Frame(selection)
        row.pack(fill="x", pady=3)
        ttk.Button(row, text="Move selected", command=self.move_sprite).pack(side="left")
        ttk.Button(row, text="Remove", command=self.remove_sprite).pack(side="left", padx=4)
        ttk.Button(row, text="Up", width=3, command=lambda: self.reorder(-1)).pack(side="left")
        ttk.Button(row, text="Down", width=5, command=lambda: self.reorder(1)).pack(side="left")
        ttk.Label(selection, textvariable=self.count, style="Quiet.TLabel").pack(anchor="w")

        conversion = section("VIC-II preview", 2)
        row = ttk.Frame(conversion)
        row.pack(fill="x")
        self.preview_labels = []
        for label in ("Source", "Converted"):
            tile = ttk.Frame(row)
            tile.pack(side="left", padx=(0, 12))
            ttk.Label(tile, text=label, style="Quiet.TLabel").pack(anchor="w")
            preview = ttk.Label(tile)
            preview.pack()
            self.preview_labels.append(preview)
        background = ttk.Frame(row)
        background.pack(side="left", anchor="n")
        ttk.Label(background, text="Preview background", style="Quiet.TLabel").pack(anchor="w")
        ttk.Combobox(background, textvariable=self.preview_background, state="readonly",
                     values=PREVIEW_BACKGROUNDS, width=15).pack(anchor="w")
        ttk.Label(background, textvariable=self.preview_transparency,
                  style="Quiet.TLabel").pack(anchor="w")
        self.mask_button = ttk.Button(background, text="Edit mask...", command=self.edit_mask)
        self.mask_button.pack(anchor="w")
        self.conversion_controls(conversion)

        export = section("Export selected sprites", 3)
        row = ttk.Frame(export)
        row.pack(fill="x", pady=(0, 4))
        ttk.Label(row, text="Label prefix").pack(side="left")
        ttk.Entry(row, textvariable=self.prefix, width=12).pack(side="left", padx=5)
        for value in ("63", "64"):
            ttk.Radiobutton(row, text=f"{value} B", variable=self.stride, value=value).pack(
                side="left", padx=2)
        row = ttk.Frame(export)
        row.pack(fill="x", pady=(0, 4))
        ttk.Combobox(row, textvariable=self.png_type, state="readonly", width=17,
                     values=("Original crops", "Converted crops")).pack(side="left")
        self.png_button = ttk.Button(row, text="Export PNG...", command=self.export_png)
        self.png_button.pack(side="right")
        row = ttk.Frame(export)
        row.pack(fill="x")
        self.bin_button = ttk.Button(row, text="Export BIN...", command=lambda: self.export_data(False))
        self.asm_button = ttk.Button(row, text="Export VASM...", command=lambda: self.export_data(True),
                                     style="Accent.TButton")
        self.bin_button.pack(side="left", expand=True, fill="x", padx=(0, 4))
        self.asm_button.pack(side="left", expand=True, fill="x")

    def conversion_controls(self, frame):
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=2)
        ttk.Combobox(row, textvariable=self.mode, state="readonly", width=12,
                     values=("Hires", "Multicolour")).pack(side="left")
        ttk.Label(row, text="Min alpha").pack(side="left", padx=(8, 3))
        ttk.Spinbox(row, from_=1, to=255, textvariable=self.threshold, width=4).pack(side="left")
        self.swatches = []
        self.colour_boxes = []
        for label, variable in zip(
            ("Sprite ($D027+n)", "Shared 0 ($D025)", "Shared 1 ($D026)"), self.palette_vars
        ):
            row = ttk.Frame(frame)
            row.pack(fill="x", pady=1)
            ttk.Label(row, text=label).pack(side="left")
            box = ttk.Combobox(row, textvariable=variable, values=PALETTE_LABELS,
                               state="readonly", width=15)
            box.pack(side="right")
            chip = tk.Label(row, width=2, relief="solid", borderwidth=1)
            chip.pack(side="right", padx=4)
            self.colour_boxes.append(box)
            self.swatches.append(chip)
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(2, 0))
        self.key_button = ttk.Button(row, text="RGB key off", command=self.choose_key)
        self.key_button.pack(side="left")
        ttk.Button(row, text="Pick background", command=self.begin_key_pick).pack(
            side="left", padx=(4, 0))
        ttk.Button(row, text="Clear key", command=lambda: self.set_key(None)).pack(
            side="left", padx=4)

    def show_help(self):
        messagebox.showinfo("C64 Sprite Extractor controls", HELP, parent=self.root)

    def open_dialog(self):
        filename = filedialog.askopenfilename(parent=self.root, title="Open a sprite sheet",
                                              filetypes=[("PNG images", "*.png *.PNG"),
                                                         ("All files", "*")])
        if filename:
            self.open_sheet(Path(filename))

    def open_sheet(self, filename):
        try:
            with Image.open(filename, formats=["PNG"]) as source:
                image = source.convert("RGBA")
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            messagebox.showerror("Could not open PNG", str(exc), parent=self.root)
            return
        self.image = image
        self.sheet = filename
        self.crop_gesture = None
        self.points.clear()
        self.masks.clear()
        self.set_key(None)
        self.set_coords((0, 0))
        self.refresh_selection()
        self.filename.set(f"{filename.name}  ·  {image.width} × {image.height} px")
        self.root.update_idletasks()
        self.configure_region()
        self.fit_zoom(maximum=2)
        self.status.set("Click to toggle a crop. Drag a selected crop to move it.")
        self.schedule_paint()

    def did_scroll(self, bar, *args):
        bar.set(*args)
        self.schedule_paint()

    def configure_region(self):
        zoom = self.view_zoom
        bounds = ((1 - WIDTH) * zoom, (1 - HEIGHT) * zoom,
                  (self.image.width + WIDTH - 1) * zoom,
                  (self.image.height + HEIGHT - 1) * zoom)
        self.canvas.configure(scrollregion=bounds)
        return bounds

    def fit_zoom(self, maximum=ZOOMS[-1]):
        if self.image is None:
            return
        padded_width = self.image.width + 2 * (WIDTH - 1)
        padded_height = self.image.height + 2 * (HEIGHT - 1)
        limit = min(maximum, (self.canvas.winfo_width() - 2) // padded_width,
                    (self.canvas.winfo_height() - 2) // padded_height)
        self.change_zoom(max((level for level in ZOOMS if level <= limit), default=1))
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)

    def zoom_selected(self, _):
        self.change_zoom(int(self.zoom.get()[:-1]))

    def step_zoom(self, direction, x=None, y=None):
        next_index = max(0, min(len(ZOOMS) - 1, ZOOMS.index(self.view_zoom) + direction))
        self.change_zoom(ZOOMS[next_index], x, y)

    def wheel_zoom(self, event):
        direction = 1 if event.num == 4 or event.delta > 0 else -1
        self.step_zoom(direction, event.x, event.y)
        return "break"

    def change_zoom(self, level, x=None, y=None):
        if level == self.view_zoom:
            return
        x = self.canvas.winfo_width() // 2 if x is None else x
        y = self.canvas.winfo_height() // 2 if y is None else y
        source_x = self.canvas.canvasx(x) / self.view_zoom
        source_y = self.canvas.canvasy(y) / self.view_zoom
        self.view_zoom = level
        self.zoom.set(f"{level}×")
        if self.image:
            left, top, right, bottom = self.configure_region()
            inset = self.canvas.winfo_pixels(self.canvas.cget("highlightthickness"))
            self.canvas.xview_moveto((source_x * level - x - left + inset) / (right - left))
            self.canvas.yview_moveto((source_y * level - y - top + inset) / (bottom - top))
        self.schedule_paint()

    def schedule_paint(self):
        if self.paint_job is None:
            self.paint_job = self.root.after_idle(self.paint_sheet)

    def grid_spec(self):
        try:
            step_x, step_y, off_x, off_y = (int(value.get()) for value in self.grid_values)
            if min(step_x, step_y) > 0:
                return step_x, step_y, off_x, off_y
        except ValueError:
            pass
        return None

    def grid_changed(self, *_):
        self.update_crop_status()
        self.schedule_paint()

    def paint_sheet(self):
        self.paint_job = None
        canvas = self.canvas
        canvas.delete("sheet")
        if self.image is None:
            canvas.create_text(canvas.canvasx(canvas.winfo_width() / 2),
                               canvas.canvasy(canvas.winfo_height() / 2),
                               text="Open a PNG sprite sheet to begin", fill="#c6d3e2",
                               tags="sheet")
            return

        zoom = self.view_zoom
        left = int(canvas.canvasx(0)) // zoom
        top = int(canvas.canvasy(0)) // zoom
        right = int(canvas.canvasx(canvas.winfo_width())) // zoom + 1
        bottom = int(canvas.canvasy(canvas.winfo_height())) // zoom + 1
        self.paint_visible_image(max(0, left), max(0, top),
                                 min(self.image.width, right), min(self.image.height, bottom))

        if (self.show_screen_frame.get()
                and self.image.width >= SCREEN_WIDTH and self.image.height >= SCREEN_HEIGHT):
            x = (self.image.width - SCREEN_WIDTH) // 2
            y = (self.image.height - SCREEN_HEIGHT) // 2
            bounds = (x * zoom, y * zoom, (x + SCREEN_WIDTH) * zoom, (y + SCREEN_HEIGHT) * zoom)
            canvas.create_rectangle(*bounds, outline="#18202c", width=4, tags="sheet")
            canvas.create_rectangle(*bounds, outline="#69ccff", width=2,
                                    tags=("sheet", "screen-frame"))

        gesture = self.crop_gesture
        moving_origin = gesture.origin if gesture and gesture.moving else None
        for index, (x, y) in enumerate(self.points):
            if (x, y) == moving_origin:
                continue
            if x + WIDTH <= left or y + HEIGHT <= top or x >= right or y >= bottom:
                continue
            canvas.create_rectangle(x * zoom, y * zoom, (x + WIDTH) * zoom, (y + HEIGHT) * zoom,
                                    outline="#52e2b2", width=2, tags="sheet")
            if zoom >= 2:
                canvas.create_text(x * zoom + 4, y * zoom + 2, anchor="nw",
                                   fill="#9dffdb", text=str(index), tags="sheet")

        point = self.active_point()
        if self.valid_point(point):
            x, y = point
            canvas.create_rectangle(x * zoom, y * zoom, (x + WIDTH) * zoom, (y + HEIGHT) * zoom,
                                    outline="#ffd270", width=2, dash=(5, 3), tags="sheet")

    def paint_visible_image(self, left, top, right, bottom):
        canvas = self.canvas
        zoom = self.view_zoom
        if left >= right or top >= bottom:
            return
        visible = self.image.crop((left, top, right, bottom)).resize(
            ((right - left) * zoom, (bottom - top) * zoom), NEAREST
        )
        surface = checkerboard(visible.size, 12, (left * zoom, top * zoom))
        surface.paste(visible, mask=visible.getchannel("A"))
        self.sheet_photo = ImageTk.PhotoImage(surface, master=self.root)
        canvas.create_image(left * zoom, top * zoom, anchor="nw", image=self.sheet_photo,
                            tags="sheet")

        grid = self.grid_spec()
        if self.show_grid.get() and grid:
            step_x, step_y, off_x, off_y = grid
            first_x = left + (off_x - left) % step_x
            first_y = top + (off_y - top) % step_y
            for x in range(first_x, right, step_x):
                canvas.create_line(x * zoom, top * zoom, x * zoom, bottom * zoom,
                                   fill="#7d94ae", dash=(2, 3), tags="sheet")
            for y in range(first_y, bottom, step_y):
                canvas.create_line(left * zoom, y * zoom, right * zoom, y * zoom,
                                   fill="#7d94ae", dash=(2, 3), tags="sheet")

    def pixel_at(self, event):
        return (int(self.canvas.canvasx(event.x) // self.view_zoom),
                int(self.canvas.canvasy(event.y) // self.view_zoom))

    def sheet_motion(self, event):
        x, y = self.pixel_at(event)
        if self.image and 0 <= x < self.image.width and 0 <= y < self.image.height:
            self.pointer.set(f"Sheet pixel  {x}, {y}")
        else:
            self.pointer.set("")

    def begin_crop_gesture(self, event):
        self.canvas.focus_set()
        if self.image is None:
            return
        point = self.pixel_at(event)
        x, y = point
        if self.picking_key:
            self.sample_key(event)
            return
        if point in self.points:
            origin = point
        else:
            hits = [p for p in self.points if p[0] <= x < p[0] + WIDTH
                    and p[1] <= y < p[1] + HEIGHT]
            active = self.points[self.active_index] if self.active_index is not None else None
            origin = active if active in hits else (hits[-1] if hits else None)
        if origin is not None or self.valid_point(point):
            self.crop_gesture = CropGesture(point, origin)

    def fitted_drag_point(self, point, *, snap=True):
        min_x, min_y = 1 - WIDTH, 1 - HEIGHT
        max_x, max_y = self.image.width - 1, self.image.height - 1
        x, y = point
        if not snap or not self.grid_mode.get():
            return max(min_x, min(x, max_x)), max(min_y, min(y, max_y))
        grid = self.grid_spec()
        if grid is None:
            return None
        step_x, step_y, off_x, off_y = grid

        def aligned(value, minimum, maximum, step, offset):
            low = minimum + (offset - minimum) % step
            high = maximum - (maximum - offset) % step
            nearest = value + step // 2
            nearest -= (nearest - offset) % step
            return max(low, min(nearest, high))

        origin = (aligned(x, min_x, max_x, step_x, off_x),
                  aligned(y, min_y, max_y, step_y, off_y))
        return origin if self.valid_point(origin) else None

    def drag_crop(self, event):
        gesture = self.crop_gesture
        if gesture is None or gesture.origin not in self.points:
            return
        x, y = self.pixel_at(event)
        start_x, start_y = gesture.pointer
        if not gesture.moving and (x, y) == gesture.pointer:
            return
        ox, oy = gesture.origin
        point = self.fitted_drag_point((ox + x - start_x, oy + y - start_y))
        if not gesture.moving:
            gesture.moving = True
            self.refresh_selection(self.points.index(gesture.origin))
            self.set_coords(gesture.origin)
            self.status.set("Drag to move the crop. Press Escape to cancel.")
        if point is None:
            self.status.set("No crop on the current grid overlaps the sheet.")
        elif self.active_point() != point:
            self.set_coords(point)

    def finish_crop_gesture(self, event):
        gesture = self.crop_gesture
        if gesture is None:
            return
        if gesture.moving:
            self.drag_crop(event)
        self.crop_gesture = None
        if not gesture.moving:
            self.click_sheet(gesture.pointer)
        elif gesture.origin in self.points:
            self.active_index = self.points.index(gesture.origin)
            if self.active_point() != gesture.origin:
                self.move_sprite()
            else:
                self.status.set("Crop position is unchanged.")
            self.set_coords(self.points[self.active_index])
            self.schedule_paint()

    def cancel_crop_gesture(self, _):
        if self.picking_key:
            self.picking_key = False
            self.canvas.configure(cursor="")
            self.status.set("Background selection cancelled.")
            return "break"
        gesture = self.crop_gesture
        self.crop_gesture = None
        if gesture and gesture.moving:
            self.set_coords(gesture.origin)
            self.status.set("Crop move cancelled.")
            self.schedule_paint()
        return "break"

    def click_sheet(self, point):
        x, y = point
        if self.grid_mode.get():
            grid = self.grid_spec()
            if grid is None:
                self.status.set("Enter positive grid steps and integer offsets.")
                return
            step_x, step_y, off_x, off_y = grid
            x -= (x - off_x) % step_x
            y -= (y - off_y) % step_y
        self.set_coords((x, y))
        self.toggle_crop()

    def begin_key_pick(self):
        if self.image is None:
            self.status.set("Open a PNG before picking a background.")
            return
        self.crop_gesture = None
        self.picking_key = True
        self.canvas.configure(cursor="crosshair")
        self.canvas.focus_set()
        self.status.set("Click a background pixel on the sheet. Esc cancels.")

    def sample_key(self, event):
        x, y = self.pixel_at(event)
        if self.image and 0 <= x < self.image.width and 0 <= y < self.image.height:
            rgb = self.image.getpixel((x, y))[:3]
            self.set_key(rgb)
            self.status.set("Using #%02X%02X%02X as the transparency key." % rgb)

    def choose_key(self):
        initial = "#000000" if self.key is None else "#%02x%02x%02x" % self.key
        _, rgb = colorchooser.askcolor(initialcolor=initial, parent=self.root,
                                        title="Choose an exact RGB transparency key")
        if rgb:
            self.set_key(tuple(bytes.fromhex(rgb[1:])))

    def set_key(self, rgb):
        self.picking_key = False
        self.canvas.configure(cursor="")
        self.key = rgb
        self.key_button.configure(text="RGB key off" if rgb is None else "RGB key #%02X%02X%02X" % rgb)
        self.settings_changed()

    def active_point(self):
        try:
            return tuple(int(value.get()) for value in self.coords)
        except ValueError:
            return None

    def valid_point(self, point):
        if self.image is None or point is None:
            return False
        x, y = point
        return 1 - WIDTH <= x < self.image.width and 1 - HEIGHT <= y < self.image.height

    def set_coords(self, point):
        for variable, value in zip(self.coords, point):
            variable.set(str(value))

    def nudge(self, dx, dy):
        point = self.active_point()
        if point is not None and self.image is not None:
            x, y = point
            self.set_coords(self.fitted_drag_point((x + dx, y + dy), snap=False))
        return "break"

    def toggle_crop(self):
        point = self.active_point()
        if not self.valid_point(point):
            self.status.set("The crop must overlap the sheet.")
        elif point in self.points:
            index = self.points.index(point)
            del self.points[index]
            self.refresh_selection(min(index, len(self.points) - 1) if self.points else None)
            self.status.set(f"Removed crop at {point[0]}, {point[1]}.")
        else:
            self.points.append(point)
            self.refresh_selection(len(self.points) - 1)
            self.status.set(f"Added crop at {point[0]}, {point[1]}.")
        return "break"

    def move_sprite(self):
        if self.active_index is None:
            self.status.set("Select a sprite in the list first.")
            return
        point = self.active_point()
        if not self.valid_point(point):
            self.status.set("The crop must overlap the sheet.")
            return
        original = self.points[self.active_index]
        if point != original and point in self.points:
            self.status.set("A sprite already uses those coordinates.")
            return
        if point != original:
            mask = self.masks.pop(original, None)
            self.masks.pop(point, None)
            if mask:
                self.masks[point] = mask
        self.points[self.active_index] = point
        self.refresh_selection(self.active_index)
        self.status.set(f"Moved sprite {self.active_index:03d} to {point[0]}, {point[1]}.")

    def remove_sprite(self):
        if self.active_index is not None:
            index = self.active_index
            del self.points[index]
            next_index = min(index, len(self.points) - 1) if self.points else None
            self.refresh_selection(next_index)
            if next_index is not None:
                self.set_coords(self.points[next_index])
            self.status.set("Removed the selected sprite.")
        return "break"

    def reorder(self, direction):
        if self.active_index is None:
            return
        index = self.active_index
        target = index + direction
        if 0 <= target < len(self.points):
            self.points[index], self.points[target] = self.points[target], self.points[index]
            self.refresh_selection(target)

    def choose_sprite(self, _):
        selected = self.sprite_list.curselection()
        if selected:
            self.active_index = selected[0]
            self.set_coords(self.points[self.active_index])
            self.update_crop_status()

    def refresh_selection(self, index=None):
        self.active_index = index
        self.sprite_list.delete(0, "end")
        for number, (x, y) in enumerate(self.points):
            self.sprite_list.insert("end", f"{number:03d}     X {x}     Y {y}")
        if index is not None:
            self.sprite_list.selection_set(index)
            self.sprite_list.see(index)
        state = "normal" if self.points else "disabled"
        for button in (self.png_button, self.bin_button, self.asm_button):
            button.configure(state=state)
        self.update_count()
        self.settings_changed()

    def update_count(self):
        count = len(self.points)
        self.count.set(f"{count} selected  ·  {count * int(self.stride.get())} bytes")

    def update_crop_status(self):
        if self.grid_spec() is None:
            status = "Grid requires positive steps and integer offsets."
        elif self.image is None:
            status = "Click a grid cell or enter a crop origin."
        elif not self.valid_point(self.active_point()):
            status = "Crop is outside the sheet or coordinates are invalid."
        elif self.active_point() in self.points:
            status = "Active crop is in the export list."
        else:
            status = "Active crop is ready to add or apply."
        self.crop_status.set(status)

    def conversion_settings(self):
        try:
            alpha = int(self.threshold.get())
        except ValueError:
            return None
        if not 1 <= alpha <= 255:
            return None
        sprite, shared_0, shared_1 = (PALETTE_LABELS.index(v.get()) for v in self.palette_vars)
        return Conversion(self.mode.get() == "Multicolour", sprite, shared_0, shared_1,
                          alpha, self.key)

    def edit_mask(self):
        point = self.active_point()
        if point not in self.points:
            return
        settings = self.get_settings()
        if settings is None:
            return

        def save(mask):
            if mask:
                self.masks[point] = mask
            else:
                self.masks.pop(point, None)
            self.settings_changed()

        MaskEditor(self.root, crop_at(self.image, point, whole_pairs=settings.multicolour), settings,
                   self.masks.get(point, ()), save)

    def masked_crop(self, point, *, whole_pairs=False):
        source = crop_at(self.image, point, whole_pairs=whole_pairs)
        step = 2 if self.mode.get() == "Multicolour" else 1
        return apply_mask(source, self.masks.get(point), step)

    def settings_changed(self, *_):
        self.update_crop_status()
        self.schedule_paint()
        multicolour = self.mode.get() == "Multicolour"
        for index, (value, swatch, box) in enumerate(
            zip(self.palette_vars, self.swatches, self.colour_boxes)
        ):
            colour = PALETTE[PALETTE_LABELS.index(value.get())][1]
            enabled = index == 0 or multicolour
            swatch.configure(background=f"#{colour:06x}" if enabled else "#c6cbd2")
            box.configure(state="readonly" if enabled else "disabled")

        point = self.active_point()
        settings = self.conversion_settings()
        source = crop_at(self.image, point) if self.valid_point(point) else None
        self.mask_button.configure(state="normal" if point in self.points else "disabled")
        converted = None
        if source is not None and settings is not None:
            masked = self.masked_crop(point, whole_pairs=multicolour)
            converted = decode(encode(masked, settings), settings)
        transparency = ""
        if converted is not None:
            count = converted.getchannel("A").histogram()[0]
            transparency = f"{count} transparent pixels" if count else "Opaque crop"
        self.preview_transparency.set(transparency)

        size = (WIDTH * 3, HEIGHT * 3)
        background = self.preview_background.get()
        if background == "Checkerboard":
            converted_surface = checkerboard(size, 9)
        else:
            rgb = ((self.key or palette_rgb(0)) if background == PREVIEW_BACKGROUNDS[0]
                   else palette_rgb(PALETTE_LABELS.index(background)))
            converted_surface = Image.new("RGB", size, rgb)

        photos = []
        for label, sprite, surface in zip(self.preview_labels, (source, converted),
                                          (checkerboard(size, 9), converted_surface)):
            if sprite is not None:
                pixels = sprite.resize(surface.size, NEAREST)
                surface.paste(pixels, mask=pixels.getchannel("A"))
            photo = ImageTk.PhotoImage(surface, master=self.root)
            label.configure(image=photo)
            photos.append(photo)
        self.preview_photos = tuple(photos)

    def get_prefix(self):
        prefix = self.prefix.get().strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", prefix):
            messagebox.showerror("Invalid prefix", "Use an assembly identifier, such as player_sprite.",
                                 parent=self.root)
            return None
        return prefix

    def get_settings(self):
        settings = self.conversion_settings()
        if settings is None:
            messagebox.showerror("Invalid alpha threshold", "Enter an integer from 1 to 255.",
                                 parent=self.root)
        return settings

    def export_data(self, assembly):
        if not self.points:
            return
        settings = self.get_settings()
        if settings is None:
            return
        prefix = self.get_prefix() if assembly else "sprites"
        if assembly and prefix is None:
            return
        suffix = ".inc" if assembly else ".bin"
        path = filedialog.asksaveasfilename(
            parent=self.root, initialfile=f"{prefix}{suffix}",
            defaultextension=suffix,
            filetypes=[("VASM assembly", "*.inc *.asm") if assembly else ("Raw binary", "*.bin"),
                       ("All files", "*")],
        )
        if not path:
            return
        sprites = [
            (point, encode(self.masked_crop(point, whole_pairs=settings.multicolour), settings))
            for point in self.points
        ]
        stride = int(self.stride.get())
        if assembly:
            contents = vasm_source(sprites, stride, prefix, settings).encode("ascii")
        else:
            contents = binary_data(sprites, stride)
        self.write_exports([(Path(path), lambda file: file.write_bytes(contents))])

    def export_png(self):
        if not self.points:
            return
        prefix = self.get_prefix()
        if prefix is None:
            return
        converted = self.png_type.get() == "Converted crops"
        settings = self.get_settings() if converted else None
        if converted and settings is None:
            return
        directory = filedialog.askdirectory(parent=self.root, title="Export PNG crops to a folder",
                                             mustexist=True)
        if not directory:
            return
        paths = [Path(directory) / f"{prefix}_{index:03d}.png" for index in range(len(self.points))]
        if any(path.resolve() == self.sheet.resolve() for path in paths):
            messagebox.showerror("Source PNG is in the export list",
                                 "Choose a different folder or prefix.", parent=self.root)
            return
        existing = sum(path.exists() or path.is_symlink() for path in paths)
        if existing and not messagebox.askyesno(
            "Replace PNGs?", f"{existing} PNG file(s) already exist. Replace them?",
            parent=self.root,
        ):
            return
        outputs = []
        for path, point in zip(paths, self.points):
            sprite = self.masked_crop(point, whole_pairs=converted and settings.multicolour)
            if converted:
                sprite = decode(encode(sprite, settings), settings)
            outputs.append((path, lambda file, crop=sprite: crop.save(file, format="PNG")))
        self.write_exports(outputs)

    def write_exports(self, outputs):
        staged = []
        written = 0
        try:
            for path, writer in outputs:
                if path.resolve() == self.sheet.resolve():
                    raise OSError("Choose a destination other than the source PNG.")
                if path.is_dir():
                    raise IsADirectoryError(f"Export destination is a directory: {path}")
                staged.append((stage_write(path, writer), path))
            for temporary, path in staged:
                os.replace(temporary, path)
                written += 1
        except OSError as exc:
            self.status.set(f"Export stopped after writing {written} of {len(outputs)} file(s).")
            messagebox.showerror("Export failed", f"{self.status.get()}\n\n{exc}", parent=self.root)
            return
        finally:
            for temporary, _ in staged:
                temporary.unlink(missing_ok=True)
        destination = outputs[0][0]
        if len(outputs) > 1:
            self.status.set(f"Exported {written} PNGs to {destination.parent}.")
        else:
            self.status.set(f"Exported {destination.name}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sheet", type=Path, nargs="?", help="PNG sprite sheet to open")
    args = parser.parse_args()
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"Could not start Tk: {exc}", file=sys.stderr)
        return 1
    app = Extractor(root)
    if args.sheet:
        root.after_idle(lambda: app.open_sheet(args.sheet))
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
