OUT	+= $(PRG)

KLA				= $(BUILDDIR)/320x200.prg
PNG				= $(PWD)/assets/png/og2-320x200.png
AWK             := awk
SCROLLTEXT_SRC  := $(PWD)/assets/scrolltext/scrolltext.txt
SCROLLTEXT_AWK  := $(PWD)/text-glyph.awk
SCROLLTEXT_BIN  := build/scrolltext.bin

.PHONY: all
all: $(PRG)


$(SCROLLTEXT_BIN): $(SCROLLTEXT_SRC) $(SCROLLTEXT_AWK)
	@mkdir -p $(@D)
	@LC_ALL=C $(AWK) -f $(SCROLLTEXT_AWK) $< > $@

$(KLA): $(PNG) | $(BUILDDIR)
	$(TOOLS)/png2prg -o $@ $<

$(BIN): $(PWD)/scroller.vasm $(KLA) $(SCROLLTEXT_BIN) | $(BUILDDIR) $(INCDIR)
	$(OBJ)

$(LNK): $(BIN) $(PWD)/sc_memmap.ld
	$(VLINK)

$(PRG): $(LNK)
	$(EXO) sfx 0x1000 -o $@ -- $<
