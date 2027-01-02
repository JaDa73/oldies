#!/usr/bin/env python3
"""Flat-memory NMOS 6510 instruction emulator and memory-access profiler.

Requires only Python 3.9+ (Tkinter for the GUI). No C64 ROMs are required.
"""
from __future__ import annotations

import argparse
import csv
import math
import queue
import sys
import struct
import zlib
import threading
import time
from dataclasses import dataclass
from pathlib import Path

SIZE = 0x10000
C, Z, I, D, B, U, V, N = (1 << bit for bit in range(8))

# NMOS opcode matrix, including undocumented instructions. Unstable silicon-
# dependent opcodes (marked *) are deliberately rejected rather than guessed.
_MATRIX = """
BRK:i ORA:ix KIL:i SLO:ix NOP:z ORA:z ASL:z SLO:z PHP:i ORA:# ASL:a ANC:# NOP:w ORA:w ASL:w SLO:w
BPL:r ORA:iy KIL:i SLO:iy NOP:zx ORA:zx ASL:zx SLO:zx CLC:i ORA:wy NOP:i SLO:wy NOP:wx ORA:wx ASL:wx SLO:wx
JSR:w AND:ix KIL:i RLA:ix BIT:z AND:z ROL:z RLA:z PLP:i AND:# ROL:a ANC:# BIT:w AND:w ROL:w RLA:w
BMI:r AND:iy KIL:i RLA:iy NOP:zx AND:zx ROL:zx RLA:zx SEC:i AND:wy NOP:i RLA:wy NOP:wx AND:wx ROL:wx RLA:wx
RTI:i EOR:ix KIL:i SRE:ix NOP:z EOR:z LSR:z SRE:z PHA:i EOR:# LSR:a ALR:# JMP:w EOR:w LSR:w SRE:w
BVC:r EOR:iy KIL:i SRE:iy NOP:zx EOR:zx LSR:zx SRE:zx CLI:i EOR:wy NOP:i SRE:wy NOP:wx EOR:wx LSR:wx SRE:wx
RTS:i ADC:ix KIL:i RRA:ix NOP:z ADC:z ROR:z RRA:z PLA:i ADC:# ROR:a ARR:# JMP:ind ADC:w ROR:w RRA:w
BVS:r ADC:iy KIL:i RRA:iy NOP:zx ADC:zx ROR:zx RRA:zx SEI:i ADC:wy NOP:i RRA:wy NOP:wx ADC:wx ROR:wx RRA:wx
NOP:# STA:ix NOP:# SAX:ix STY:z STA:z STX:z SAX:z DEY:i NOP:# TXA:i XAA*:# STY:w STA:w STX:w SAX:w
BCC:r STA:iy KIL:i AHX*:iy STY:zx STA:zx STX:zy SAX:zy TYA:i STA:wy TXS:i TAS*:wy SHY*:wx STA:wx SHX*:wy AHX*:wy
LDY:# LDA:ix LDX:# LAX:ix LDY:z LDA:z LDX:z LAX:z TAY:i LDA:# TAX:i LAX*:# LDY:w LDA:w LDX:w LAX:w
BCS:r LDA:iy KIL:i LAX:iy LDY:zx LDA:zx LDX:zy LAX:zy CLV:i LDA:wy TSX:i LAS:wy LDY:wx LDA:wx LDX:wy LAX:wy
CPY:# CMP:ix NOP:# DCP:ix CPY:z CMP:z DEC:z DCP:z INY:i CMP:# DEX:i AXS:# CPY:w CMP:w DEC:w DCP:w
BNE:r CMP:iy KIL:i DCP:iy NOP:zx CMP:zx DEC:zx DCP:zx CLD:i CMP:wy NOP:i DCP:wy NOP:wx CMP:wx DEC:wx DCP:wx
CPX:# SBC:ix NOP:# ISC:ix CPX:z SBC:z INC:z ISC:z INX:i SBC:# NOP:i SBC:# CPX:w SBC:w INC:w ISC:w
BEQ:r SBC:iy KIL:i ISC:iy NOP:zx SBC:zx INC:zx ISC:zx SED:i SBC:wy NOP:i ISC:wy NOP:wx SBC:wx INC:wx ISC:wx
"""
OPCODES = tuple(tuple(item.split(":")) for item in _MATRIX.split())
assert len(OPCODES) == 256

_BRANCHES = {
    "BPL": (N, False), "BMI": (N, True),
    "BVC": (V, False), "BVS": (V, True),
    "BCC": (C, False), "BCS": (C, True),
    "BNE": (Z, False), "BEQ": (Z, True),
}
_STORES = {"STA", "STX", "STY", "SAX"}
_RMW = {"ASL", "LSR", "ROL", "ROR", "INC", "DEC",
        "SLO", "SRE", "RLA", "RRA", "DCP", "ISC"}
_FLAGS = {"CLC": (C, False), "SEC": (C, True),
          "CLI": (I, False), "SEI": (I, True),
          "CLD": (D, False), "SED": (D, True), "CLV": (V, False)}
_TRANSFERS = {"TAX": ("a", "x"), "TAY": ("a", "y"), "TXA": ("x", "a"),
              "TYA": ("y", "a"), "TSX": ("sp", "x"), "TXS": ("x", "sp")}
_INC_REGS = {"INX": ("x", 1), "INY": ("y", 1),
             "DEX": ("x", -1), "DEY": ("y", -1)}
_COMPOUND = {"SLO": "ASL", "SRE": "LSR", "RLA": "ROL", "RRA": "ROR",
             "DCP": "DEC", "ISC": "INC"}


class Memory:
    """64 KiB flat RAM. Only architectural accesses are counted."""

    def __init__(self):
        self.data = bytearray(SIZE)
        self.initial = bytes(SIZE)
        self.clear_counts()

    def clear_counts(self):
        self.reads = [0] * SIZE
        self.writes = [0] * SIZE
        self.fetches = [0] * SIZE
        self.execs = [0] * SIZE

    def load(self, payload: bytes, address: int):
        if not 0 <= address < SIZE or address + len(payload) > SIZE:
            raise ValueError("Binary does not fit in the 64 KiB address space.")
        self.data[address:address + len(payload)] = payload

    def snapshot(self):
        self.initial = bytes(self.data)

    def reset(self):
        self.data[:] = self.initial
        self.clear_counts()

    def read(self, address: int) -> int:
        self.reads[address] += 1
        return self.data[address]

    def write(self, address: int, value: int):
        self.writes[address] += 1
        self.data[address] = value & 0xFF

    def fetch(self, address: int, opcode: bool = False) -> int:
        self.fetches[address] += 1
        if opcode:
            self.execs[address] += 1
        return self.data[address]

    def counts(self, address: int) -> tuple[int, int, int]:
        return self.reads[address], self.writes[address], self.fetches[address]


class CPU:
    """NMOS 6502/6510 instruction-level core; no external devices or bus timing."""

    def __init__(self, mem: Memory):
        self.mem = mem
        self.reset()

    def reset(self, pc=0, a=0, x=0, y=0, sp=0xFF, p=U | I):
        self.pc, self.a, self.x, self.y, self.sp = pc, a, x, y, sp
        self.p = (p | U) & ~B
        self.last_pc, self.last_opcode = pc, None

    def flag(self, mask, on):
        if on:
            self.p |= mask
        else:
            self.p &= ~mask

    def nz(self, value):
        value &= 0xFF
        self.p = (self.p & ~(N | Z)) | (value & N) | (Z if value == 0 else 0)
        return value

    def fetch(self, opcode=False):
        result = self.mem.fetch(self.pc, opcode)
        self.pc = (self.pc + 1) & 0xFFFF
        return result

    def word(self):
        lo = self.fetch()
        return lo | (self.fetch() << 8)

    def push(self, value):
        self.mem.write(0x100 | self.sp, value)
        self.sp = (self.sp - 1) & 0xFF

    def pop(self):
        self.sp = (self.sp + 1) & 0xFF
        return self.mem.read(0x100 | self.sp)

    def addr(self, mode):
        if mode == "z":
            return self.fetch()
        if mode == "zx":
            return (self.fetch() + self.x) & 0xFF
        if mode == "zy":
            return (self.fetch() + self.y) & 0xFF
        if mode == "w":
            return self.word()
        if mode == "wx":
            return (self.word() + self.x) & 0xFFFF
        if mode == "wy":
            return (self.word() + self.y) & 0xFFFF
        if mode in ("ix", "iy"):
            zp = self.fetch()
            if mode == "ix":
                zp = (zp + self.x) & 0xFF
            rd = self.mem.read
            addr = rd(zp) | (rd((zp + 1) & 0xFF) << 8)
            return (addr + (self.y if mode == "iy" else 0)) & 0xFFFF
        raise ValueError(f"Invalid address mode {mode}")

    def operand(self, mode):
        if mode == "#":
            return self.fetch()
        return self.mem.read(self.addr(mode))

    def adc(self, value):
        a = self.a
        carry = self.p & C
        binary = a + value + carry
        if self.p & D:
            # NMOS flags are derived before the final decimal correction.
            lo = (a & 15) + (value & 15) + carry
            if lo >= 10:
                lo = ((lo + 6) & 15) + 16
            temp = (a & 0xF0) + (value & 0xF0) + lo
            self.flag(Z, (binary & 0xFF) == 0)
            self.flag(N, temp & N)
            self.flag(V, (~(a ^ value) & (a ^ temp) & N))
            if temp >= 0xA0:
                temp += 0x60
            self.flag(C, temp >= 0x100)
            self.a = temp & 0xFF
        else:
            self.flag(V, (~(a ^ value) & (a ^ binary) & N))
            self.flag(C, binary >= 0x100)
            self.a = self.nz(binary)

    def sbc(self, value):
        a = self.a
        borrow = 0 if self.p & C else 1
        binary = a - value - borrow
        self.flag(C, binary >= 0)
        self.flag(V, ((a ^ value) & (a ^ binary) & N))
        result = self.nz(binary)
        if self.p & D:
            lo = (a & 15) - (value & 15) - borrow
            hi = (a >> 4) - (value >> 4)
            if lo < 0:
                lo -= 6
                hi -= 1
            if hi < 0:
                hi -= 6
            result = ((hi << 4) | (lo & 15)) & 0xFF
        self.a = result

    def compare(self, reg, value):
        self.flag(C, reg >= value)
        self.nz(reg - value)

    def shift(self, mnemonic, value):
        if mnemonic == "ASL":
            self.flag(C, value & 0x80)
            value <<= 1
        elif mnemonic == "LSR":
            self.flag(C, value & 1)
            value >>= 1
        elif mnemonic == "ROL":
            carry = self.p & C
            self.flag(C, value & 0x80)
            value = (value << 1) | carry
        elif mnemonic == "ROR":
            carry = self.p & C
            self.flag(C, value & 1)
            value = (value >> 1) | (carry << 7)
        elif mnemonic == "INC":
            value += 1
        elif mnemonic == "DEC":
            value -= 1
        return self.nz(value)

    def step(self, stop_on_brk=True):
        """Execute one instruction. Return a halt reason or None."""
        self.last_pc = self.pc
        opcode = self.fetch(True)
        self.last_opcode = opcode
        m, mode = OPCODES[opcode]

        if m.endswith("*"):
            return f"Unstable undocumented opcode {m[:-1]} (${opcode:02X}) at ${self.last_pc:04X}"
        if m == "KIL":
            return f"CPU jam (KIL ${opcode:02X}) at ${self.last_pc:04X}"
        if m == "BRK":
            if stop_on_brk:
                return f"BRK at ${self.last_pc:04X}"
            self.fetch()  # BRK's padding byte
            self.push(self.pc >> 8)
            self.push(self.pc)
            self.push(self.p | B | U)
            self.p |= I
            self.pc = self.mem.read(0xFFFE) | (self.mem.read(0xFFFF) << 8)
        elif m in _BRANCHES:
            offset = self.fetch()
            mask, sense = _BRANCHES[m]
            if bool(self.p & mask) == sense:
                self.pc = (self.pc + offset - (256 if offset & 128 else 0)) & 0xFFFF
        elif m == "JSR":
            target = self.word()
            ret = (self.pc - 1) & 0xFFFF
            self.push(ret >> 8)
            self.push(ret)
            self.pc = target
        elif m == "RTS":
            self.pc = ((self.pop() | (self.pop() << 8)) + 1) & 0xFFFF
        elif m == "RTI":
            self.p = (self.pop() | U) & ~B
            self.pc = self.pop() | (self.pop() << 8)
        elif m == "JMP":
            target = self.word()
            if mode == "ind":
                # NMOS JMP ($xxFF) wraps within that page.
                self.pc = (self.mem.read(target) |
                           (self.mem.read((target & 0xFF00) | ((target + 1) & 0xFF)) << 8))
            else:
                self.pc = target
        elif m in _FLAGS:
            self.flag(*_FLAGS[m])
        elif m in _TRANSFERS:
            src, dst = _TRANSFERS[m]
            val = getattr(self, src)
            setattr(self, dst, val if m == "TXS" else self.nz(val))
        elif m in _INC_REGS:
            reg, delta = _INC_REGS[m]
            setattr(self, reg, self.nz(getattr(self, reg) + delta))
        elif m == "PHA":
            self.push(self.a)
        elif m == "PHP":
            self.push(self.p | B | U)
        elif m == "PLA":
            self.a = self.nz(self.pop())
        elif m == "PLP":
            self.p = (self.pop() | U) & ~B
        elif m in _STORES:
            addr = self.addr(mode)
            val = (self.a if m == "STA" else self.x if m == "STX" else
                   self.y if m == "STY" else self.a & self.x)
            self.mem.write(addr, val)
        elif m in _RMW:
            if mode == "a":
                self.a = self.shift(m, self.a)
            else:
                addr = self.addr(mode)
                val = self.mem.read(addr)
                val = self.shift(_COMPOUND.get(m, m), val)
                self.mem.write(addr, val)
                if m == "SLO":
                    self.a = self.nz(self.a | val)
                elif m == "SRE":
                    self.a = self.nz(self.a ^ val)
                elif m == "RLA":
                    self.a = self.nz(self.a & val)
                elif m == "RRA":
                    self.adc(val)
                elif m == "DCP":
                    self.compare(self.a, val)
                elif m == "ISC":
                    self.sbc(val)
        elif m == "NOP":
            if mode != "i":
                self.operand(mode)
        else:
            val = self.operand(mode)
            if m == "LDA":
                self.a = self.nz(val)
            elif m == "LDX":
                self.x = self.nz(val)
            elif m == "LDY":
                self.y = self.nz(val)
            elif m == "LAX":
                self.a = self.x = self.nz(val)
            elif m == "LAS":
                self.a = self.x = self.sp = self.nz(val & self.sp)
            elif m == "ORA":
                self.a = self.nz(self.a | val)
            elif m == "AND":
                self.a = self.nz(self.a & val)
            elif m == "EOR":
                self.a = self.nz(self.a ^ val)
            elif m == "ADC":
                self.adc(val)
            elif m == "SBC":
                self.sbc(val)
            elif m == "CMP":
                self.compare(self.a, val)
            elif m == "CPX":
                self.compare(self.x, val)
            elif m == "CPY":
                self.compare(self.y, val)
            elif m == "BIT":
                self.p = ((self.p & ~(N | V | Z)) | (val & (N | V)) |
                          (Z if (self.a & val) == 0 else 0))
            elif m == "ANC":
                self.a = self.nz(self.a & val)
                self.flag(C, self.a & N)
            elif m == "ALR":
                self.a = self.shift("LSR", self.a & val)
            elif m == "ARR":
                tmp = self.a & val
                self.a = self.nz((tmp >> 1) | ((self.p & C) << 7))
                self.flag(V, ((self.a >> 6) ^ (self.a >> 5)) & 1)
                if self.p & D:
                    if ((tmp & 15) + (tmp & 1)) > 5:
                        self.a = (self.a & 0xF0) | ((self.a + 6) & 15)
                    decimal_carry = ((tmp & 0xF0) + (tmp & 0x10)) > 0x50
                    if decimal_carry:
                        self.a = (self.a + 0x60) & 0xFF
                    self.flag(C, decimal_carry)
                else:
                    self.flag(C, self.a & 0x40)
            elif m == "AXS":
                result = (self.a & self.x) - val
                self.flag(C, result >= 0)
                self.x = self.nz(result)
            else:
                raise RuntimeError(f"Unhandled opcode ${opcode:02X}: {m}")
        return None


@dataclass
class RunResult:
    instructions: int
    calls: int
    elapsed: float
    reason: str


def run_batch(cpu, mode, count, entry, max_per_call=1_000_000,
              stop_on_brk=True, cancel=None):
    """Run a batch without GUI work. In call mode, synthesize a caller frame.

    The synthetic return address is written directly (not counted). The actual
    RTS stack reads are counted. The register/RAM state carries across calls.
    """
    if count <= 0 or max_per_call <= 0:
        raise ValueError("Run count and call limit must be positive.")
    if mode not in ("instructions", "calls"):
        raise ValueError("Invalid run mode.")
    start = time.perf_counter()
    iterations = calls = 0
    reason = "Instruction limit reached" if mode == "instructions" else "Call count reached"
    step = cpu.step
    cancelled = cancel.is_set if cancel is not None else lambda: False
    if mode == "instructions":
        while iterations < count:
            if (iterations & 0x3FF) == 0 and cancelled():
                reason = "Stopped by user"
                break
            halt = step(stop_on_brk)
            iterations += 1
            if halt:
                reason = halt
                break
    else:
        for index in range(count):
            if cancelled():
                reason = "Stopped by user"
                break
            base_sp = cpu.sp
            cpu.pc = entry
            # Return PC = FFFF, but completion requires an RTS and the original SP.
            data = cpu.mem.data
            data[0x100 | base_sp] = 0xFF
            data[0x100 | ((base_sp - 1) & 0xFF)] = 0xFE
            cpu.sp = (base_sp - 2) & 0xFF
            for i in range(max_per_call):
                if (i & 0x3FF) == 0 and cancelled():
                    reason = "Stopped by user"
                    break
                halt = step(stop_on_brk)
                iterations += 1
                if halt:
                    reason = halt
                    break
                if cpu.last_opcode == 0x60 and cpu.pc == 0xFFFF and cpu.sp == base_sp:
                    calls += 1
                    break
            else:
                reason = f"Safety limit reached in call {calls + 1:,}"
                break
            if calls != index + 1:
                break
    return RunResult(iterations, calls, time.perf_counter() - start, reason)


def parse_hex(text, limit=0xFFFF):
    text = text.strip().lower()
    if text.startswith("$"):
        text = text[1:]
    value = int(text, 16)
    if not 0 <= value <= limit:
        raise ValueError(f"Hex value out of range (0–${limit:X}).")
    return value


def load_binary(mem, filename, raw_address=None):
    content = Path(filename).read_bytes()
    if raw_address is None:
        if len(content) < 3:
            raise ValueError("PRG needs a two-byte load address and at least one data byte.")
        address = int.from_bytes(content[:2], "little")
        content = content[2:]
    else:
        address = raw_address
        if not content:
            raise ValueError("Empty binary.")
    mem.load(content, address)
    mem.snapshot()
    return address, len(content)


def demo(mem):
    # LDX #0 / loop: LDA $3000,X / EOR $2000,X / STA $2000,X
    # INX / BNE loop / RTS. The second page holds a deterministic pattern.
    code = bytes.fromhex("A2 00 BD 00 30 5D 00 20 9D 00 20 E8 D0 F4 60")
    mem.load(code, 0xC000)
    mem.load(bytes(range(256)), 0x3000)
    mem.snapshot()
    return 0xC000, len(code)


def usage(mem):
    r, w, f = mem.reads, mem.writes, mem.fetches
    return {
        "reads": sum(r), "writes": sum(w), "fetches": sum(f),
        "read_addresses": sum(v > 0 for v in r),
        "written_addresses": sum(v > 0 for v in w),
        "fetched_addresses": sum(v > 0 for v in f),
        "touched": sum(bool(a or b or c) for a, b, c in zip(r, w, f)),
        "changed": sum(a != b for a, b in zip(mem.initial, mem.data)),
        "opcodes": sum(mem.execs),
    }


def untouched_ranges(mem):
    """Return observed untouched contiguous ranges, not proven free memory."""
    ranges = []
    start = None
    for i, (r, w, f) in enumerate(zip(mem.reads, mem.writes, mem.fetches)):
        if not (r or w or f):
            if start is None:
                start = i
        elif start is not None:
            ranges.append((start, i-1))
            start = None
    if start is not None:
        ranges.append((start, SIZE-1))
    return sorted(ranges, key=lambda span: (-(span[1]-span[0]), span[0]))


def export_csv(mem, filename):
    with open(filename, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["address_hex", "address_decimal", "initial_hex", "value_hex",
                         "data_reads", "data_writes", "instruction_fetches", "opcode_fetches"])
        for addr in range(SIZE):
            writer.writerow([f"${addr:04X}", addr, f"{mem.initial[addr]:02X}", f"{mem.data[addr]:02X}",
                             mem.reads[addr], mem.writes[addr], mem.fetches[addr], mem.execs[addr]])


def heatmap(mem, mode="All", heat=True):
    """Return one RGB pixel per address, row=high byte, column=low byte."""
    r, w, f = mem.reads, mem.writes, mem.fetches
    enabled = (mode in ("All", "Reads"), mode in ("All", "Writes"),
               mode in ("All", "Fetches"))
    maxima = [max(values) if on else 0 for values, on in zip((r, w, f), enabled)]
    # Shared scale across channels so a hot code byte does not look as weak
    # as a single data read. Minimum intensity makes rare touches visible.
    denom = math.log1p(max(maxima)) if any(maxima) else 1.0

    def level(n, on):
        if not on or not n:
            return 0
        return 95 + int(160 * math.log1p(n) / denom) if heat else 255

    pixels = bytearray(SIZE * 3)
    for i, (rd, wr, fe) in enumerate(zip(r, w, f)):
        b = level(rd, enabled[0])
        a = level(wr, enabled[1])
        g = level(fe, enabled[2])
        if a or g or b:
            # Red = writes, green = fetches, blue = reads. Additive mixtures.
            pixels[3*i:3*i+3] = bytes((max(15, a), max(19, g), max(25, b)))
        else:
            pixels[3*i:3*i+3] = b"\x10\x16\x20"
    return bytes(pixels)


def export_png(mem, filename, mode="All", heat=True):
    """Write the same one-pixel-per-address heatmap as a lossless RGB PNG."""
    rgb = heatmap(mem, mode, heat)
    scanlines = b"".join(b"\x00" + rgb[i:i+768] for i in range(0, len(rgb), 768))
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    Path(filename).write_bytes(
        b"\x89PNG\r\n\x1a\n" +
        chunk(b"IHDR", struct.pack(">IIBBBBB", 256, 256, 8, 2, 0, 0, 0)) +
        chunk(b"IDAT", zlib.compress(scanlines)) + chunk(b"IEND", b""))


def launch_gui(filename=None, raw=None, entry_override=None):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, simpledialog

    class App:
        BG = "#111822"
        PANEL = "#1a2431"
        TEXT = "#e3eaf3"
        MUTED = "#a0b2c8"
        ACCENT = "#7ec9ff"
        PIXEL = 2
        LEFT = 43
        TOP = 25

        def __init__(self, root):
            self.root = root
            root.title("6510 Memory Profiler")
            root.configure(bg=self.BG)
            self.PIXEL = 2 if root.winfo_screenheight() >= 880 else 1
            root.geometry(f"{min(1160, root.winfo_screenwidth()-30)}x{min(850, root.winfo_screenheight()-55)}")
            root.minsize(950, 680)
            style = ttk.Style(root)
            style.theme_use("clam")
            style.configure(".", background=self.BG, foreground=self.TEXT,
                            fieldbackground=self.PANEL, font=("TkDefaultFont", 10))
            style.configure("TButton", background=self.PANEL, foreground=self.TEXT,
                            padding=(9, 5), borderwidth=1)
            style.map("TButton", background=[("active", "#294155"), ("disabled", self.BG)])
            style.configure("Run.TButton", background="#27576d", foreground="#fff", padding=(14, 6))
            style.map("Run.TButton", background=[("active", "#326b85"), ("disabled", self.BG)])
            style.configure("TEntry", fieldbackground=self.PANEL, foreground=self.TEXT, insertcolor=self.TEXT)
            style.configure("TCombobox", fieldbackground=self.PANEL, foreground=self.TEXT,
                            selectbackground=self.PANEL, selectforeground=self.TEXT,
                            arrowcolor=self.TEXT)
            style.map("TCombobox", fieldbackground=[("readonly", self.PANEL)],
                      foreground=[("readonly", self.TEXT)], selectbackground=[("readonly", self.PANEL)])
            root.option_add("*TCombobox*Listbox.background", self.PANEL)
            root.option_add("*TCombobox*Listbox.foreground", self.TEXT)
            style.configure("Treeview", background=self.PANEL, fieldbackground=self.PANEL,
                            foreground=self.TEXT, rowheight=23, borderwidth=0)
            style.configure("Treeview.Heading", background="#26384a", foreground=self.TEXT)
            style.map("Treeview", background=[("selected", "#38546e")])
            style.configure("TNotebook", background=self.BG, borderwidth=0)
            style.configure("TNotebook.Tab", background=self.PANEL, foreground=self.TEXT, padding=(9, 5))
            style.map("TNotebook.Tab", background=[("selected", "#294155")])
            style.configure("Muted.TLabel", foreground=self.MUTED)
            style.configure("Title.TLabel", font=("TkDefaultFont", 19, "bold"), foreground=self.TEXT)
            style.configure("Head.TLabel", font=("TkDefaultFont", 11, "bold"), foreground=self.ACCENT)
            style.configure("Mono.TLabel", font=("TkFixedFont", 10))
            self.mem = Memory()
            self.cpu = CPU(self.mem)
            self.busy = False
            self.cancel = threading.Event()
            self.results = queue.Queue()
            self.lockables = []
            self.selected = None
            self.last_run = None
            self.total_calls = 0
            self.total_seconds = 0.0
            self.source = tk.StringVar(value="")
            self.entry = tk.StringVar(value="C000")
            self.mode = tk.StringVar(value="Routine calls")
            self.count = tk.StringVar(value="100")
            self.call_limit = tk.StringVar(value="1000000")
            self.fresh = tk.BooleanVar(value=True)
            self.brk = tk.BooleanVar(value=True)
            self.heat = tk.BooleanVar(value=True)
            self.view = tk.StringVar(value="All")
            self.hot_sort = tk.StringVar(value="Total")
            self.regs = {reg: tk.StringVar(value=val) for reg, val in
                         zip(("A", "X", "Y", "SP", "P"), ("00", "00", "00", "FF", "24"))}
            self.status = tk.StringVar()
            self.summary = tk.StringVar()
            self.reg_summary = tk.StringVar()
            self.inspect = tk.StringVar(value="Hover over an address to inspect it; click to select.")
            self.selection = tk.StringVar(value="No address selected")
            self.make_layout()
            if filename:
                self.load_file(filename, raw)
            else:
                self.load_demo()
            if entry_override is not None:
                self.entry.set(f"{entry_override:04X}")
                self.cpu.pc = entry_override
                self.refresh()
            self.root.protocol("WM_DELETE_WINDOW", self.close)

        def label(self, parent, text=None, **kw):
            return ttk.Label(parent, text=text, **kw)

        def btn(self, parent, text, cmd, lock=True, **kw):
            b = ttk.Button(parent, text=text, command=cmd, **kw)
            if lock:
                self.lockables.append((b, "normal"))
            return b

        def field(self, parent, label, var, width):
            self.label(parent, label, style="Muted.TLabel").pack(side="left", padx=(8, 3))
            widget = ttk.Entry(parent, textvariable=var, width=width)
            widget.pack(side="left", padx=(0, 2))
            self.lockables.append((widget, "normal"))
            return widget

        def choice(self, parent, variable, values, width, command):
            widget = ttk.Combobox(parent, textvariable=variable, values=values,
                                  state="readonly", width=width)
            widget.pack(side="left", padx=3)
            widget.bind("<<ComboboxSelected>>", lambda _: command())
            self.lockables.append((widget, "readonly"))
            return widget

        def check(self, parent, text, var, command=None):
            widget = ttk.Checkbutton(parent, text=text, variable=var, command=command)
            widget.pack(side="left", padx=7)
            self.lockables.append((widget, "normal"))
            return widget

        def make_layout(self):
            outer = ttk.Frame(self.root, padding=(14, 10))
            outer.pack(fill="both", expand=True)
            header = ttk.Frame(outer)
            header.pack(fill="x")
            self.label(header, "6510  /  Memory Profiler", style="Title.TLabel").pack(side="left")
            self.label(header, textvariable=self.source, style="Muted.TLabel").pack(side="right")
            files = ttk.Frame(outer)
            files.pack(fill="x", pady=(10, 4))
            self.btn(files, "Open PRG", self.open_prg).pack(side="left", padx=(0, 4))
            self.btn(files, "Open raw", self.open_raw).pack(side="left", padx=4)
            self.btn(files, "Overlay data", self.overlay).pack(side="left", padx=4)
            self.btn(files, "Demo", self.load_demo).pack(side="left", padx=4)
            self.btn(files, "Export CSV", self.export).pack(side="right", padx=(4, 0))
            self.btn(files, "Export PNG", self.export_image).pack(side="right", padx=4)
            self.btn(files, "Clear counters", self.clear_counts).pack(side="right", padx=4)
            self.btn(files, "Restore RAM", self.restore).pack(side="right", padx=4)

            controls = ttk.Frame(outer)
            controls.pack(fill="x", pady=(4, 3))
            self.btn(controls, "Run batch", self.run, style="Run.TButton").pack(side="left", padx=(0, 4))
            self.stop_btn = self.btn(controls, "Stop", self.stop, lock=False)
            self.stop_btn.pack(side="left")
            self.stop_btn.configure(state="disabled")
            self.field(controls, "Entry (hex)", self.entry, 6)
            self.choice(controls, self.mode, ["Instructions", "Routine calls"], 14, self.mode_changed)
            self.field(controls, "Count", self.count, 10)
            self.limit_widget = self.field(controls, "Max insns/call", self.call_limit, 10)
            self.check(controls, "Stop at BRK", self.brk)
            self.check(controls, "Fresh run", self.fresh)

            register_bar = ttk.Frame(outer)
            register_bar.pack(fill="x", pady=(1, 8))
            self.label(register_bar, "Initial registers (hex)", style="Muted.TLabel").pack(side="left")
            for reg, var in self.regs.items():
                self.field(register_bar, reg, var, 3)
            self.label(register_bar, "Fresh run restores the loaded image and clears counters.",
                       style="Muted.TLabel").pack(side="left", padx=14)

            main = ttk.Frame(outer)
            main.pack(fill="both", expand=True)
            left = ttk.Frame(main)
            left.pack(side="left", fill="y")
            tools = ttk.Frame(left)
            tools.pack(fill="x", pady=(0, 2))
            self.label(tools, "64 KiB address map", style="Head.TLabel").pack(side="left")
            self.check(tools, "Heat", self.heat, self.paint)
            self.choice(tools, self.view, ["All", "Reads", "Writes", "Fetches"], 10, self.paint)
            map_side = 256 * self.PIXEL
            self.canvas = tk.Canvas(left, width=self.LEFT + map_side + 4, height=self.TOP + map_side + 4,
                                    bg=self.BG, highlightthickness=0)
            self.canvas.pack()
            self.canvas.create_rectangle(self.LEFT-1, self.TOP-1, self.LEFT+map_side, self.TOP+map_side,
                                         outline="#3c5269")
            for val in range(0, 256, 32):
                self.canvas.create_text(self.LEFT + val*self.PIXEL + 1, self.TOP-10,
                                        text=f"{val:02X}", anchor="w", fill=self.MUTED,
                                        font=("TkFixedFont", 9))
            for val in range(0, 256, 16 if self.PIXEL == 2 else 32):
                self.canvas.create_text(self.LEFT-5, self.TOP+val*self.PIXEL,
                                        text=f"{val:02X}xx", anchor="e", fill=self.MUTED,
                                        font=("TkFixedFont", 9))
            self.image_id = self.canvas.create_image(self.LEFT, self.TOP, anchor="nw")
            self.cursor_id = self.canvas.create_rectangle(0, 0, 0, 0, state="hidden",
                                                          outline="#ffffff", width=1)
            self.canvas.bind("<Motion>", self.hover)
            self.canvas.bind("<Leave>", lambda _: self.inspect.set("Hover over an address to inspect it; click to select."))
            self.canvas.bind("<Button-1>", self.click)
            legend = ttk.Frame(left)
            legend.pack(fill="x")
            for color, name in (("#0000ff", "Data read"), ("#ff0000", "Data write"),
                                ("#00ff00", "Code fetch"), ("#ff00ff", "Read + write")):
                tk.Label(legend, bg=color, width=2, height=1).pack(side="left", padx=(5, 2))
                self.label(legend, name, style="Muted.TLabel").pack(side="left", padx=(0, 5))
            self.label(left, textvariable=self.inspect, style="Mono.TLabel", wraplength=560).pack(anchor="w", pady=4)
            self.label(left, textvariable=self.selection, style="Mono.TLabel", wraplength=560).pack(anchor="w")

            right = ttk.Frame(main, padding=(16, 0, 0, 0))
            right.pack(side="left", fill="both", expand=True)
            self.label(right, "Profile summary", style="Head.TLabel").pack(anchor="w", pady=(0, 7))
            self.label(right, textvariable=self.summary, style="Mono.TLabel", justify="left").pack(anchor="w")
            self.label(right, textvariable=self.reg_summary, style="Mono.TLabel", justify="left").pack(anchor="w", pady=8)
            selectrow = ttk.Frame(right)
            selectrow.pack(fill="x", pady=(7, 3))
            self.label(selectrow, "Rank addresses by", style="Muted.TLabel").pack(side="left")
            self.choice(selectrow, self.hot_sort, ["Total", "Reads", "Writes", "Fetches", "Opcodes"],
                        10, self.fill_tables)
            notebook = ttk.Notebook(right)
            notebook.pack(fill="both", expand=True)
            self.hot = self.tree(notebook, "Hot addresses", ("addr", "r", "w", "f", "value"),
                                 ("Address", "Reads", "Writes", "Fetches", "Value"))
            self.pages = self.tree(notebook, "Pages", ("addr", "r", "w", "f", "value"),
                                   ("Page", "Reads", "Writes", "Fetches", "Bytes"))
            self.gaps = self.tree(notebook, "Untouched", ("addr", "end", "value"),
                                  ("Start", "End", "Bytes"))
            self.gaps.bind("<<TreeviewSelect>>", lambda _: self.table_select(self.gaps))
            self.hot.bind("<<TreeviewSelect>>", lambda _: self.table_select(self.hot))
            self.pages.bind("<<TreeviewSelect>>", lambda _: self.table_select(self.pages))
            self.label(outer, textvariable=self.status, style="Muted.TLabel").pack(anchor="w", fill="x", pady=(6, 0))

        def tree(self, notebook, name, cols, headings):
            frame = ttk.Frame(notebook)
            notebook.add(frame, text=name)
            tree = ttk.Treeview(frame, columns=cols, show="headings", selectmode="browse", height=11)
            for col, heading in zip(cols, headings):
                tree.heading(col, text=heading)
                tree.column(col, width=65 if col in ("addr", "value") else 82,
                            minwidth=40, stretch=True, anchor="e" if col not in ("addr", "value") else "center")
            scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            tree.pack(side="left", fill="both", expand=True)
            return tree

        def mode_changed(self):
            if self.mode.get() == "Instructions":
                self.count.set("100000")
                self.limit_widget.configure(state="disabled")
            else:
                self.count.set("100")
                self.limit_widget.configure(state="normal")

        def load_file(self, path, raw_address=None, overlay=False):
            try:
                new = Memory()
                if overlay:
                    new.data[:] = self.mem.initial
                addr, length = load_binary(new, path, raw_address)
            except (OSError, ValueError) as error:
                messagebox.showerror("Could not load", str(error))
                return
            if overlay:
                try:
                    parse_hex(self.entry.get())
                except ValueError as error:
                    messagebox.showerror("Invalid entry address", str(error))
                    return
            self.mem = new
            self.cpu = CPU(new)
            if not overlay:
                self.entry.set(f"{addr:04X}")
                self.source.set(f"{Path(path).name}  ·  ${addr:04X}–${addr+length-1:04X}")
            else:
                self.source.set(f"Image + {Path(path).name} @ ${addr:04X}")
            self.cpu.pc = parse_hex(self.entry.get())
            self.reset_stats()
            self.status.set(f"Loaded {length:,} bytes at ${addr:04X}.")
            self.refresh()

        def open_prg(self):
            path = filedialog.askopenfilename(filetypes=[("C64 PRG files", "*.prg *.PRG"), ("All files", "*")])
            if path:
                self.load_file(path)

        def get_raw_address(self):
            address = simpledialog.askstring("Load address", "Hexadecimal address:", initialvalue="C000")
            if address is None:
                return None
            try:
                return parse_hex(address)
            except ValueError as error:
                messagebox.showerror("Invalid address", str(error))
                return None

        def open_raw(self):
            path = filedialog.askopenfilename(filetypes=[("Binary files", "*.bin *.raw"), ("All files", "*")])
            if path:
                addr = self.get_raw_address()
                if addr is not None:
                    self.load_file(path, addr)

        def overlay(self):
            path = filedialog.askopenfilename(title="Overlay data on the original image",
                                              filetypes=[("All files", "*")])
            if path:
                if Path(path).suffix.lower() == ".prg":
                    self.load_file(path, overlay=True)
                else:
                    addr = self.get_raw_address()
                    if addr is not None:
                        self.load_file(path, addr, overlay=True)

        def load_demo(self):
            self.mem = Memory()
            addr, _ = demo(self.mem)
            self.cpu = CPU(self.mem)
            self.cpu.pc = addr
            self.entry.set(f"{addr:04X}")
            self.source.set("Built-in sample  ·  $C000")
            self.mode.set("Routine calls")
            self.mode_changed()
            self.reset_stats()
            self.status.set("Demo: repeatedly XOR $3000–$30FF into $2000–$20FF; click Run batch.")
            self.refresh()

        def reset_stats(self):
            self.last_run = None
            self.total_calls = 0
            self.total_seconds = 0.0

        def clear_counts(self):
            self.mem.clear_counts()
            self.reset_stats()
            self.status.set("Counters cleared; current memory and registers preserved.")
            self.refresh()

        def restore(self):
            try:
                self.init_cpu()
            except ValueError as err:
                messagebox.showerror("Invalid settings", str(err))
                return
            self.mem.reset()
            self.reset_stats()
            self.status.set("Restored original RAM and initial CPU registers.")
            self.refresh()

        def init_cpu(self):
            entry = parse_hex(self.entry.get())
            regs = {k.lower(): parse_hex(v.get(), 0xFF) for k, v in self.regs.items()}
            self.cpu.reset(entry, **regs)

        def run(self):
            try:
                entry = parse_hex(self.entry.get())
                count = int(self.count.get().replace(",", ""))
                mode = "instructions" if self.mode.get() == "Instructions" else "calls"
                limit = int(self.call_limit.get().replace(",", "")) if mode == "calls" else 1
                if count <= 0 or limit <= 0:
                    raise ValueError("Counts must be positive integers.")
                if self.fresh.get():
                    self.init_cpu()
                    self.mem.reset()
                    self.reset_stats()
            except ValueError as error:
                messagebox.showerror("Invalid run settings", str(error))
                return
            stop_brk = self.brk.get()
            self.busy = True
            self.cancel.clear()
            for widget, _ in self.lockables:
                widget.configure(state="disabled")
            self.stop_btn.configure(state="normal")
            self.status.set(f"Running {count:,} {mode} at full speed…")
            def worker():
                try:
                    result = run_batch(self.cpu, mode, count, entry, limit, stop_brk, self.cancel)
                    self.results.put(result)
                except Exception as error:
                    self.results.put(error)
            threading.Thread(target=worker, daemon=True).start()
            self.root.after(70, self.poll)

        def stop(self):
            self.cancel.set()
            self.stop_btn.configure(state="disabled")
            self.status.set("Stopping…")

        def poll(self):
            try:
                result = self.results.get_nowait()
            except queue.Empty:
                self.root.after(70, self.poll)
                return
            self.busy = False
            for widget, state in self.lockables:
                widget.configure(state=state)
            if self.mode.get() == "Instructions":
                self.limit_widget.configure(state="disabled")
            self.stop_btn.configure(state="disabled")
            if isinstance(result, Exception):
                self.status.set(f"Emulator error: {result}")
                messagebox.showerror("Emulator error", str(result))
            else:
                self.last_run = result
                self.total_calls += result.calls
                self.total_seconds += result.elapsed
                self.status.set(result.reason)
            self.refresh()

        def paint(self):
            if self.busy:
                return
            rgb = heatmap(self.mem, self.view.get(), self.heat.get())
            photo = tk.PhotoImage(data=b"P6\n256 256\n255\n" + rgb, format="PPM")
            self.photo = photo.zoom(self.PIXEL, self.PIXEL)
            self.canvas.itemconfigure(self.image_id, image=self.photo)
            if self.selected is not None:
                self.highlight(self.selected)

        def address_at(self, x, y):
            x = (x - self.LEFT) // self.PIXEL
            y = (y - self.TOP) // self.PIXEL
            return ((y << 8) | x) if 0 <= x < 256 and 0 <= y < 256 else None

        def detail(self, addr):
            r, w, f = self.mem.counts(addr)
            return (f"${addr:04X}  ${self.mem.initial[addr]:02X} → ${self.mem.data[addr]:02X}"
                    f"  R {r:,}  W {w:,}  F {f:,}  OP {self.mem.execs[addr]:,}")

        def hover(self, event):
            if self.busy:
                return
            addr = self.address_at(event.x, event.y)
            if addr is not None:
                self.inspect.set(self.detail(addr))

        def click(self, event):
            if self.busy:
                return
            addr = self.address_at(event.x, event.y)
            if addr is not None:
                self.highlight(addr)

        def highlight(self, addr):
            self.selected = addr
            x = self.LEFT + (addr & 255)*self.PIXEL
            y = self.TOP + (addr >> 8)*self.PIXEL
            self.canvas.coords(self.cursor_id, x-2, y-2, x+4, y+4)
            self.canvas.itemconfigure(self.cursor_id, state="normal")
            self.selection.set("Selected: " + self.detail(addr))

        def table_select(self, tree):
            if self.busy:
                return
            items = tree.selection()
            if items:
                addr = int(items[0], 16)
                self.highlight(addr)

        def fill_tables(self):
            if self.busy:
                return
            r, w, f, e = self.mem.reads, self.mem.writes, self.mem.fetches, self.mem.execs
            for tree in (self.hot, self.pages, self.gaps):
                tree.delete(*tree.get_children())
            sort = self.hot_sort.get()
            counts = {"Reads": r, "Writes": w, "Fetches": f, "Opcodes": e}.get(sort)
            ranking = counts if counts is not None else [a+b+c for a,b,c in zip(r,w,f)]
            candidates = sorted((i for i in range(SIZE) if ranking[i]), key=lambda i: (-ranking[i], i))
            for i in candidates[:500]:
                self.hot.insert("", "end", iid=f"{i:04X}", values=(
                    f"${i:04X}", f"{r[i]:,}", f"{w[i]:,}", f"{f[i]:,}", f"${self.mem.data[i]:02X}"))
            for start, end in untouched_ranges(self.mem)[:500]:
                self.gaps.insert("", "end", iid=f"{start:04X}", values=(
                    f"${start:04X}", f"${end:04X}", f"{end-start+1:,}"))
            for base in range(0, SIZE, 256):
                end = base+256
                page = (sum(r[base:end]), sum(w[base:end]), sum(f[base:end]))
                if any(page):
                    touched = sum(bool(a or b or c) for a,b,c in zip(r[base:end],w[base:end],f[base:end]))
                    self.pages.insert("", "end", iid=f"{base:04X}", values=(
                        f"${base:04X}", *(f"{value:,}" for value in page), touched))

        def refresh(self):
            u = usage(self.mem)
            self.summary.set(
                f"Instructions        {u['opcodes']:>12,}\n"
                f"Completed calls     {self.total_calls:>12,}\n"
                f"Run time (s)        {self.total_seconds:>12.3f}\n"
                f"\n"
                f"Data reads          {u['reads']:>12,}\n"
                f"Data writes         {u['writes']:>12,}\n"
                f"Instruction bytes   {u['fetches']:>12,}\n"
                f"\n"
                f"Unique read bytes   {u['read_addresses']:>12,}\n"
                f"Unique write bytes  {u['written_addresses']:>12,}\n"
                f"Unique code bytes   {u['fetched_addresses']:>12,}\n"
                f"Total touched       {u['touched']:>12,}  ({100*u['touched']/SIZE:.2f}%)\n"
                f"Changed from image  {u['changed']:>12,}"
            )
            c = self.cpu
            speed = (self.last_run.instructions / self.last_run.elapsed
                     if self.last_run and self.last_run.elapsed else 0)
            flags = "".join(name if c.p & mask else "." for name, mask in
                            zip("NV--DIZC", (N,V,0,0,D,I,Z,C)))
            self.reg_summary.set(f"PC ${c.pc:04X}  A {c.a:02X}  X {c.x:02X}  Y {c.y:02X}\n"
                                 f"SP {c.sp:02X}  P {c.p:02X} [{flags}]\n"
                                 f"Last batch: {speed:,.0f} instructions/s")
            self.paint()
            self.fill_tables()

        def export(self):
            filename = filedialog.asksaveasfilename(defaultextension=".csv",
                                                    initialfile="memory-profile.csv",
                                                    filetypes=[("CSV", "*.csv")])
            if filename:
                try:
                    export_csv(self.mem, filename)
                    self.status.set(f"Exported all 65,536 addresses to {Path(filename).name}.")
                except OSError as error:
                    messagebox.showerror("Export failed", str(error))

        def export_image(self):
            filename = filedialog.asksaveasfilename(defaultextension=".png",
                                                    initialfile="memory-profile.png",
                                                    filetypes=[("PNG", "*.png")])
            if filename:
                try:
                    export_png(self.mem, filename, self.view.get(), self.heat.get())
                    self.status.set(f"Saved heatmap to {Path(filename).name}.")
                except OSError as error:
                    messagebox.showerror("Export failed", str(error))

        def close(self):
            self.cancel.set()
            self.root.destroy()

    root = tk.Tk()
    App(root)
    root.mainloop()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", nargs="?", help="PRG file (or raw binary with --raw). Omit for demo.")
    parser.add_argument("--raw", metavar="HEX", type=parse_hex, help="Raw binary load address")
    parser.add_argument("--entry", metavar="HEX", type=parse_hex, help="First instruction address")
    parser.add_argument("--headless", action="store_true", help="Run without Tkinter")
    limits = parser.add_mutually_exclusive_group()
    limits.add_argument("--instructions", type=int, help="Number of instructions")
    limits.add_argument("--calls", type=int, help="Number of RTS-terminated routine invocations")
    parser.add_argument("--max-per-call", type=int, default=1_000_000, help="Safety instruction limit per call")
    parser.add_argument("--execute-brk", action="store_true", help="Execute BRK instead of using it as a stop")
    parser.add_argument("--csv", metavar="FILE", help="Export all address counters (headless)")
    parser.add_argument("--png", metavar="FILE", help="Export 256x256 heatmap (headless)")
    for reg, default in (("a", "00"), ("x", "00"), ("y", "00"), ("sp", "FF"), ("p", "24")):
        parser.add_argument(f"--{reg}", default=default, type=lambda s: parse_hex(s, 255),
                            metavar="HEX", help=f"Initial {reg.upper()} (headless)")
    parser.add_argument("--overlay", metavar="HEX:FILE", action="append", default=[],
                        help="Load extra raw data (headless); repeatable")
    parser.add_argument("--top", type=int, default=20, help="Number of hottest addresses printed")
    args = parser.parse_args(argv)
    if not args.headless:
        try:
            launch_gui(args.binary, args.raw, args.entry)
        except ImportError as error:
            parser.error(f"GUI is unavailable ({error}). Install python3-tk or use --headless.")
        return 0
    try:
        mem = Memory()
        address, size = load_binary(mem, args.binary, args.raw) if args.binary else demo(mem)
        for overlay in args.overlay:
            hex_address, filename = overlay.split(":", 1)
            load_binary(mem, filename, parse_hex(hex_address))
        entry = address if args.entry is None else args.entry
        cpu = CPU(mem)
        cpu.reset(entry, args.a, args.x, args.y, args.sp, args.p)
        mode = "instructions" if args.instructions is not None else "calls"
        count = args.instructions if mode == "instructions" else (args.calls if args.calls is not None else 100)
        result = run_batch(cpu, mode, count, entry, args.max_per_call, not args.execute_brk)
        print(f"Entry ${entry:04X} | {size:,} loaded bytes")
        print(result.reason)
        print(f"{result.instructions:,} instructions, {result.calls:,} completed calls, "
              f"{result.elapsed:.4f} s ({result.instructions/max(result.elapsed, 1e-12):,.0f} instructions/s)")
        for key, value in usage(mem).items():
            print(f"{key:20s} {value:>12,}")
        print(f"\nPC=${cpu.pc:04X} A={cpu.a:02X} X={cpu.x:02X} Y={cpu.y:02X} SP={cpu.sp:02X} P={cpu.p:02X}")
        if args.top > 0:
            print("\nAddress       Reads       Writes      Fetches   Value")
            scores = [sum(t) for t in zip(mem.reads, mem.writes, mem.fetches)]
            for i in sorted((i for i in range(SIZE) if scores[i]), key=lambda i: (-scores[i], i))[:args.top]:
                print(f"${i:04X}  {mem.reads[i]:12,} {mem.writes[i]:12,} {mem.fetches[i]:12,}     ${mem.data[i]:02X}")
        print("\nLargest observed untouched ranges:")
        for first, last in untouched_ranges(mem)[:5]:
            print(f"${first:04X}–${last:04X}: {last-first+1:,} bytes")
        if args.csv:
            export_csv(mem, args.csv)
            print(f"\nCSV: {args.csv}")
        if args.png:
            export_png(mem, args.png)
            print(f"PNG: {args.png}")
        return 0
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
