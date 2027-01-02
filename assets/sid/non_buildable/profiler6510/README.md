# 6510 Memory Profiler

An instruction-level NMOS 6502/6510 virtual CPU and 64 KiB memory-access profiler
for standalone machine-code routines, such as a C64 scroller, depacker, sprite
routine, graphics effect or numerical kernel.

## Requirements

Python 3.9 or newer. No pip dependencies, external emulator, C64 ROM images or
assembler are necessary. On Linux Mint, if Tkinter is missing:

    sudo apt install python3-tk

## GUI

    python3 profiler6510.py

The initial demo is already loaded. Click **Run batch** to execute it 100 times.

For your own code:

1. Press **Open PRG** for a Commodore PRG (its first two bytes are the
   little-endian load address). Use **Open raw** if the file lacks the header.
2. Enter the actual machine-code entry address in hex. For example, C000.
   The entry defaults to the load address; override it for multi-routine
   programs or programs that contain BASIC SYS stubs. BASIC is not interpreted.
3. Set initial A, X, Y, SP and P if necessary. Hexadecimal inputs accept C000,
   $C000 or 0xC000 notation. Counts are decimal.
4. Choose **Instructions** to execute N instructions from the current PC,
   or **Routine calls** to invoke the entry address N times, each ending in
   an RTS that returns to the virtual caller.
5. Press **Run batch**. No display updates happen inside the CPU loop. The
   worker thread is unthrottled, and the GUI renders the profile afterwards.

In Routine calls mode, each routine gets a synthetic JSR return frame. Registers,
flags, RAM and access counters carry across the N calls. This supports routines
that update persistent state, including self-modifying routines. Max insns/call
prevents a routine without a matching RTS from running indefinitely. Stop
interrupts either kind of run. Stop at BRK is enabled by default; turn it off to
execute real BRK/RTI semantics (including the IRQ vector).

**Fresh run** restores the original memory image, initializes the registers and
PC, and clears all counts before the next batch. With it unchecked, registers,
memory and counters persist; Instructions mode continues from the current PC,
while Routine calls begins each new call at Entry. An interrupted or timed-out
routine can leave a synthetic caller frame and partial side effects; use Restore
RAM or Fresh run before profiling it again.

Use **Overlay data** to load additional PRG or raw data, e.g. lookup tables,
depacker input or a zero-page pointer block. The overlay is applied to the
original image, not the current modified RAM, and resets the profile. Restore
RAM reinitializes RAM/CPU and clears counters; Clear counters preserves current
RAM/CPU.

### Memory map

256 x 256 pixels, one per address. The vertical coordinate is the high byte,
the horizontal coordinate is the low byte. $0000 is the top left and $FFFF
the bottom right. Each horizontal row is a 256-byte memory page.

| Color | Meaning |
|---|---|
| Blue | Data reads |
| Red | Data writes |
| Green | Instruction fetches (opcode and operand bytes) |
| Magenta | Both read and written |
| Cyan | Both read and fetched |
| Yellow | Both written and fetched |
| White | All three access types |
| Dark slate | Untouched |

With Heat enabled, intensity increases logarithmically with access frequency and
mixes additively. Disable Heat for binary access flags. Use the view menu to
isolate Reads, Writes or Fetches. Hover or click on an address for exact counts,
the original byte and current byte. The OP count is opcode fetches (instruction
starts), as distinct from all instruction bytes.

The statistics panel reports total accesses, distinct bytes accessed, overall
coverage, RAM changes, completed calls, elapsed batch time, final registers and
last batch execution speed. The tables rank up to 500 hottest addresses, list
individual pages, and list the 500 largest contiguous untouched ranges.
Untouched means **not observed during this run**, not necessarily safe to re-use.
Click a row to select its starting address on the map.

Export CSV writes all 65,536 addresses, including unused addresses. An address
written with the same value still increments its write counter. Export PNG
writes the selected 256 x 256 heatmap, including the Heat toggle, without axes.

## Headless usage

On a server, or inside a Makefile, the same core works without Tk:

    python3 profiler6510.py --headless routine.prg --entry C000 --calls 1000
    python3 profiler6510.py --headless routine.prg --entry C000 --instructions 1000000
    python3 profiler6510.py --headless routine.bin --raw C000 --entry C010 --calls 20
    python3 profiler6510.py --headless routine.prg --entry C000 --calls 100 \
        --overlay 3000:table.bin --a 01 --x 10 --y 20 \
        --csv profile.csv --png profile.png

Other options: --max-per-call, --sp, --p, --execute-brk, --top.
Use --help for the full list. Without a file, GUI/headless mode uses the demo.
Headless defaults to 100 routine calls if no explicit limit is supplied.

### Included example

The bundled demo.asm corresponds to demo.prg loaded at $C000. In GUI mode either
click Demo, or Open PRG and then Overlay data with demo-data.bin at $3000.

    python3 profiler6510.py --headless demo.prg --calls 100 \
        --overlay 3000:demo-data.bin --png demo-profile.png

The routine XORs all 256 bytes of $3000 into $2000. It returns with RTS each
time. For 100 calls the expected counts are:

- 128,200 instructions (including each RTS)
- 100 complete calls
- 51,400 data reads, including 200 stack reads
- 25,600 writes
- 307,500 instruction-byte fetches
- 529 distinct addresses touched

## Model and limitations

This is a **flat-RAM instruction-level CPU profiler**, not a cycle-accurate
Commodore 64 emulator. It is intentionally useful for profiling isolated
machine-code routines:

- All documented NMOS 6502/6510 instructions are implemented, including
  decimal ADC/SBC, the indirect-JMP page-wrap quirk, stack operations and BRK.
- The 256-byte opcode map also implements widely used undocumented instructions
  such as LAX, SAX, SLO, SRE, RLA, RRA, DCP, ISC, ANC, ALR, ARR, AXS and LAS,
  unofficial NOPs and the $EB SBC. CPU-jamming opcodes halt; unstable
  silicon-dependent XAA, immediate LAX, AHX, TAS, SHY and SHX halt with a
  diagnostic instead of silently simulating one chip's behavior.
- All addresses, including $0000/$0001, $D000–$DFFF and ROM areas, behave as
  RAM. No 6510 memory banking/port behavior, VIC-II, SID, CIA, ROM,
  interrupts from devices, cycle stealing or raster timing are simulated.
- Access counts are architectural: instruction fetches (including operand
  bytes), data reads/writes, pointer reads and stack accesses. Dummy bus
  accesses, speculative/addressing cycles, and the extra NMOS RMW write of the
  old value are not modeled. An RMW instruction records one read and one write.
  Stop-on-BRK/JAM/unsupported instructions count the fetched opcode, even
  though no normal instruction completes.
- Routine calls use an uncounted synthetic stack write of return address $FFFE.
  Its bytes remain in RAM, so the global changed-byte statistic can include
  these caller-frame bytes. The actual routine's RTS reads are counted.
  Completion is detected by RTS returning to $FFFF with the original SP.
- This is not a hardware-verified emulator. Unusual decimal values, undocumented
  instructions and corner cases would benefit from an external functional test
  suite before using it as a reference CPU. No real-time cycle counts are
  reported.

## Code structure

The Memory class is the profiling boundary. CPU.fetch counts instruction
fetches, Memory.read counts data reads (including address-indirection and pop),
and Memory.write counts data writes. CPU.step executes one instruction;
run_batch handles tight execution and call accounting. No UI logic is present
in the emulator core, making it straightforward to import and modify.

Run the included tests:

    python3 -m unittest -v

The 20 tests include all 256 dispatch entries, exhaustively checked binary
ADC/SBC values and flags, all valid BCD ADC/SBC input combinations, page wrapping,
zero-page indirection, branch behavior, stack/interrupt behavior, common
undocumented instructions, self-modifying code, exact access counts, loading,
reset, cancellation, CSV and PNG. They are focused regression tests rather
than an independent complete CPU conformance suite.
