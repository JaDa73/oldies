OUT	+= $(PRG)

SID_NAME 		= $(shell printf '%s\n' "$(notdir $(1))" | sed -E 's/^[0-9]+-//')

KLA				:= $(BUILDDIR)/320x200.prg
PNG				:= $(PWD)/assets/png/og2-320x200.png
AWK             := awk
SCROLLTEXT_SRC  := $(PWD)/assets/scrolltext/scrolltext.txt
SCROLLTEXT_AWK  := $(PWD)/text-glyph.awk
SCROLLTEXT_BIN  := build/scrolltext.bin
SCROLLTEXT_ENC	:= $(PWD)/assets/scrolltext/scrolltext.enc
SPRITES			:= $(PWD)/m_sprite.dasm $(PWD)/sprite_new_rl.dasm
SPR_M			= $(BUILDDIR)/spr_m.bin
SPRITES_LOW		= $(PWD)/sprite_new_lower_all.dasm
SPR_L			= $(BUILDDIR)/spr_lower.bin
SIN_INC			= $(INCDIR)/sinlut.inc
SIN_RADIUS  	:= 16
SIN_OFFSET  	:= 0
SIN_RADIANS 	:= 64
SIN_COUNT		:= 64
SIN_INC2		= $(INCDIR)/sinlut2.inc
SIN_RADIUS2 	:= 8
SIN_OFFSET2 	:= 0
SIN_RADIANS2	:= 32
SIN_COUNT2		:= 32
SID_SID			:= $(PWD)/assets/sid/00-Old_Molly_V100.sid \
					$(PWD)/assets/sid/01-Deuntje.sid \
					$(PWD)/assets/sid/02-Crusade.sid \
					$(PWD)/assets/sid/03-Trap_IPC.sid
SID_BIN 		:= $(foreach sid,$(SID_SID),$(BUILDDIR)/$(call SID_NAME,$(sid:.sid=.bin)))
SID_INC 		:= $(foreach sid,$(SID_SID),$(INCDIR)/$(call SID_NAME,$(sid:.sid=.inc)))

.PHONY: all

all: $(PRG)

$(eval $(call COMPILE_SPRITES,$(SPR_M),$(SPRITES)))
$(eval $(call COMPILE_SPRITES,$(SPR_L),$(SPRITES_LOW)))
$(eval $(call SIN_LUT,$(SIN_INC),$(SIN_RADIUS),$(SIN_OFFSET),$(SIN_RADIANS),$(SIN_COUNT)))
$(eval $(call SIN_LUT,$(SIN_INC2),$(SIN_RADIUS2),$(SIN_OFFSET2),$(SIN_RADIANS2),$(SIN_COUNT2)))

$(foreach sid,$(SID_SID),\
    $(eval $(call SID_EXTRACT,$(INCDIR)/$(call SID_NAME,$(sid:.sid=.inc)),$(BUILDDIR)/$(call SID_NAME,$(sid:.sid=.bin)),$(sid))))

$(SCROLLTEXT_BIN): $(SCROLLTEXT_ENC)
	@cp $< $@

$(KLA): $(PNG) | $(BUILDDIR)
	$(TOOLS)/png2prg -o $@ $<

$(BIN): $(PWD)/main.vasm $(KLA) $(SCROLLTEXT_BIN) $(SPR_M) $(SPR_L) $(SIN_INC) $(SIN_INC2) $(SID_BIN) $(SID_INC) | $(BUILDDIR) $(INCDIR)
	$(OBJ)

$(LNK): $(BIN) $(PWD)/memmap.ld
	$(VLINK)

$(PRG): $(LNK)
	$(EXO) sfx 0x4400 -o $@ -- $<
