#!/usr/bin/env python3
"""Focused regression tests. Run with: python3 -m unittest -v"""
import csv
import tempfile
import threading
import unittest
from pathlib import Path
import profiler6510 as emu


class CoreTest(unittest.TestCase):
    def make(self, code, pc=0xC000, **regs):
        m = emu.Memory()
        m.load(bytes.fromhex(code), pc)
        m.snapshot()
        c = emu.CPU(m)
        c.reset(pc, **regs)
        return m, c

    def execute(self, code, steps, **regs):
        m, c = self.make(code, **regs)
        for _ in range(steps):
            self.assertIsNone(c.step())
        return m, c

    def test_fetch_read_write_and_self_modifying_code(self):
        # LDA #$EA / STA $C006 / LDA #0 initially (overwritten with NOP)
        m, c = self.execute("A9 EA 8D 06 C0 EA A9 00", 4)
        self.assertEqual(m.data[0xC006], 0xEA)
        self.assertEqual(c.a, 0xEA)
        self.assertEqual(m.writes[0xC006], 1)
        self.assertEqual(m.fetches[0xC006], 1)
        self.assertEqual(m.execs[0xC006], 1)
        self.assertEqual(sum(m.reads), 0)
        self.assertEqual(sum(m.fetches), 7)

    def test_zp_and_absolute_wrap(self):
        m, c = self.make("B5 FF BD FF FF", x=1)
        m.data[0] = 0xAA
        c.step()
        c.step()
        self.assertEqual(c.a, 0xAA)
        self.assertEqual(m.reads[0], 2)

    def test_indexed_indirect_wrap(self):
        m, c = self.make("A1 FE", x=1)
        m.data[0xFF] = 0x34
        m.data[0x00] = 0x12
        m.data[0x1234] = 0xAB
        c.step()
        self.assertEqual(c.a, 0xAB)
        self.assertEqual((m.reads[0xFF], m.reads[0], m.reads[0x1234]), (1, 1, 1))

    def test_indirect_indexed_wrap(self):
        m, c = self.make("B1 FF", y=2)
        m.data[0xFF] = 0xFF
        m.data[0] = 0xFF
        m.data[1] = 0x77
        c.step()
        self.assertEqual(c.a, 0x77)
        self.assertEqual(m.reads[1], 1)

    def test_pc_wrap(self):
        m = emu.Memory()
        m.data[0xFFFF] = 0xA9
        m.data[0] = 0x42
        c = emu.CPU(m)
        c.pc = 0xFFFF
        c.step()
        self.assertEqual((c.pc, c.a, m.fetches[0]), (1, 0x42, 1))

    def test_indirect_jmp_nmos(self):
        m, c = self.make("6C FF 12")
        m.data[0x12FF], m.data[0x1200], m.data[0x1300] = 0x78, 0x56, 0x99
        c.step()
        self.assertEqual(c.pc, 0x5678)
        self.assertEqual(m.reads[0x1200], 1)
        self.assertEqual(m.reads[0x1300], 0)

    def test_nested_jsr_rts(self):
        m, c = self.make("20 04 C0 60 E8 60")
        result = emu.run_batch(c, "calls", 3, 0xC000)
        self.assertEqual((result.calls, result.instructions, c.x, c.sp), (3, 12, 3, 255))
        self.assertEqual(sum(m.writes), 6)  # real JSR only
        self.assertEqual(sum(m.reads), 12)  # both RTS instructions

    def test_rmw_and_illegals(self):
        m, c = self.make("E6 10 07 10 A7 10 C7 10 E7 10", a=1, p=emu.U | emu.C)
        m.data[0x10] = 0x7F
        for _ in range(5):
            c.step()
        self.assertEqual(m.reads[0x10], 5)
        self.assertEqual(m.writes[0x10], 4)
        self.assertEqual(c.x, 0)
        self.assertEqual(m.data[0x10], 0)
        self.assertEqual(c.a, 0xFF)
        self.assertFalse(c.p & emu.C)

    def test_branch_taken_and_not_taken(self):
        m, c = self.execute("A2 02 CA D0 FD", 5)
        self.assertEqual((c.x, c.pc), (0, 0xC005))
        self.assertEqual(m.execs[0xC002], 2)
        self.assertEqual(m.fetches[0xC004], 2)

    def test_brk_rti(self):
        m, c = self.make("00 EA A9 5A", p=emu.U | emu.C)
        m.data[0xFFFE:0x10000] = bytes.fromhex("00 D0")
        m.data[0xD000] = 0x40
        self.assertIsNone(c.step(False))
        self.assertEqual(c.pc, 0xD000)
        self.assertEqual(m.data[0x01FD], emu.U | emu.B | emu.C)
        self.assertTrue(c.p & emu.I)
        self.assertIsNone(c.step())
        self.assertEqual((c.pc, c.p, c.sp), (0xC002, emu.U | emu.C, 0xFF))
        c.step()
        self.assertEqual(c.a, 0x5A)
        self.assertEqual(sum(m.writes), 3)
        self.assertEqual(sum(m.reads), 5)

    def test_stop_brk(self):
        m, c = self.make("00")
        result = emu.run_batch(c, "instructions", 100, c.pc)
        self.assertEqual(result.instructions, 1)
        self.assertIn("BRK", result.reason)
        self.assertEqual(sum(m.writes), 0)

    def test_jam_and_unstable(self):
        for op, word in (("02", "jam"), ("8B", "Unstable")):
            m, c = self.make(op)
            self.assertIn(word, c.step())

    def test_all_opcode_dispatch(self):
        # Exercises each decode entry, including every addressing mode.
        # This is a dispatch smoke test, not an external instruction oracle.
        for opcode, (name, _) in enumerate(emu.OPCODES):
            m = emu.Memory()
            m.data[0xC000:0xC003] = bytes([opcode, 0x10, 0x20])
            c = emu.CPU(m)
            c.pc = 0xC000
            halt = c.step(False)
            self.assertEqual(bool(halt), name.endswith("*") or name == "KIL", hex(opcode))
            self.assertEqual(m.execs[0xC000], 1)

    def test_binary_adc_sbc_all_operands(self):
        c = emu.CPU(emu.Memory())
        for a in range(256):
            for b in range(256):
                for carry in (0, 1):
                    for op, result, overflow in (
                        (c.adc, a+b+carry, (~(a ^ b) & (a ^ (a+b+carry)) & 128)),
                        (c.sbc, a-b-(1-carry), ((a ^ b) & (a ^ (a-b-(1-carry))) & 128)),
                    ):
                        c.a, c.p = a, emu.U | carry
                        op(b)
                        want = result & 255
                        want_c = result >= 256 if op == c.adc else result >= 0
                        flags = ((emu.C if want_c else 0) | (emu.N if want & 128 else 0) |
                                 (emu.Z if want == 0 else 0) | (emu.V if overflow else 0))
                        if (c.a, c.p & (emu.C|emu.N|emu.Z|emu.V)) != (want, flags):
                            self.fail(f"ALU mismatch: {op.__name__} {a:02X} {b:02X} C={carry}")

    def test_decimal_valid_values(self):
        c = emu.CPU(emu.Memory())
        def bcd(n):
            return ((n // 10) << 4) | n % 10
        for a in range(100):
            for b in range(100):
                for carry in (0, 1):
                    c.a, c.p = bcd(a), emu.U | emu.D | carry
                    c.adc(bcd(b))
                    s = a + b + carry
                    self.assertEqual((c.a, bool(c.p & emu.C)), (bcd(s % 100), s >= 100))
                    c.a, c.p = bcd(a), emu.U | emu.D | carry
                    c.sbc(bcd(b))
                    s = a - b - (1-carry)
                    self.assertEqual((c.a, bool(c.p & emu.C)), (bcd(s % 100), s >= 0))


class ProfileTest(unittest.TestCase):
    def test_demo_counts(self):
        m = emu.Memory()
        entry, _ = emu.demo(m)
        c = emu.CPU(m)
        result = emu.run_batch(c, "calls", 3, entry)
        self.assertEqual((result.calls, result.instructions), (3, 3846))
        self.assertEqual(m.data[0x2000:0x2100], bytes(range(256)))
        self.assertEqual(m.reads[0x3001], 3)
        self.assertEqual(m.reads[0x2001], 3)
        self.assertEqual(m.writes[0x2001], 3)
        self.assertEqual(m.execs[0xC002], 768)
        self.assertEqual(emu.usage(m)["touched"], 529)

    def test_limits_and_cancellation(self):
        m = emu.Memory()
        m.load(bytes.fromhex("4C 00 C0"), 0xC000)
        c = emu.CPU(m)
        c.pc = 0xC000
        r = emu.run_batch(c, "instructions", 123, c.pc)
        self.assertEqual(r.instructions, 123)
        r = emu.run_batch(c, "calls", 1, 0xC000, 10)
        self.assertEqual(r.instructions, 10)
        self.assertEqual(r.calls, 0)
        self.assertIn("Safety", r.reason)
        cancel = threading.Event()
        cancel.set()
        r = emu.run_batch(c, "instructions", 100, c.pc, cancel=cancel)
        self.assertEqual(r.instructions, 0)

    def test_heatmap_and_ranges(self):
        m = emu.Memory()
        m.read(0x10)
        m.write(0x10, 1)
        m.fetch(0x20, True)
        rgb = emu.heatmap(m, heat=False)
        self.assertEqual(len(rgb), 256*256*3)
        self.assertEqual(tuple(rgb[0x10*3:0x10*3+3]), (255,19,255))
        self.assertEqual(tuple(rgb[0x20*3:0x20*3+3]), (15,255,25))
        self.assertEqual(emu.untouched_ranges(m)[0], (0x21, 0xFFFF))

    def test_load_reset_csv_png(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            prg = p / "test.prg"
            prg.write_bytes(bytes.fromhex("00 C0 A9 01 60"))
            m = emu.Memory()
            self.assertEqual(emu.load_binary(m, prg), (0xC000, 3))
            self.assertEqual(m.data[0xC000], 0xA9)
            m.write(0xC000, 0)
            emu.export_csv(m, p/"out.csv")
            with (p/"out.csv").open(newline="") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows), 65536)
            self.assertEqual(rows[0xC000]["data_writes"], "1")
            self.assertEqual(rows[0xC000]["initial_hex"], "A9")
            emu.export_png(m, p/"out.png")
            self.assertEqual((p/"out.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            m.reset()
            self.assertEqual(m.data[0xC000], 0xA9)
            self.assertEqual(sum(m.writes), 0)

    def test_bad_load(self):
        m = emu.Memory()
        with self.assertRaises(ValueError):
            m.load(b"\x00\x01", 0xFFFF)


if __name__ == "__main__":
    unittest.main()
