OUT	+= $(PRG)

KLA				:= $(BUILDDIR)/320x200.prg
PNG				:= $(PWD)/assets/png/og2-320x200.png
AWK             := awk
SCROLLTEXT_SRC  := $(PWD)/assets/scrolltext/scrolltext.txt
SCROLLTEXT_AWK  := $(PWD)/text-glyph.awk
SCROLLTEXT_BIN  := build/scrolltext.bin
SCROLLTEXT_ENC	:= $(PWD)/assets/scrolltext/scrolltext.enc
SID_INC 		= $(INCDIR)/sid.inc
SID_BIN 		= $(BUILDDIR)/sid.bin
SID_SID 		= $(PWD)/assets/sng/Old_Molly_V100.sid
SPRITES			:= $(PWD)/m_sprite.dasm $(PWD)/sprite_new_rl.dasm
SPR_M			= $(BUILDDIR)/spr_m.bin
SPRITES_LOW		= $(PWD)/sprite_new_lower_all.dasm
SPR_L			= $(BUILDDIR)/spr_lower.bin

.PHONY: all
all: $(PRG)

$(eval $(call SID_EXTRACT,$(SID_INC),$(SID_BIN),$(SID_SID)))

$(eval $(call COMPILE_SPRITES,$(SPR_M),$(SPRITES)))

$(eval $(call COMPILE_SPRITES,$(SPR_L),$(SPRITES_LOW)))


$(SCROLLTEXT_BIN): $(SCROLLTEXT_ENC)
	@cp $< $@

$(KLA): $(PNG) | $(BUILDDIR)
	$(TOOLS)/png2prg -o $@ $<

$(BIN): $(PWD)/main.vasm $(KLA) $(SCROLLTEXT_BIN) $(SID_INC) $(SPR_M) $(SPR_L) | $(BUILDDIR) $(INCDIR)
	$(OBJ)

$(LNK): $(BIN) $(PWD)/memmap.ld
	$(VLINK)

$(PRG): $(LNK)
	$(EXO) sfx 0x5000 -o $@ -- $<
