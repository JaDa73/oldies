OUT += $(PRG)

.PHONY: all
all: $(PRG)

$(BIN): $(PWD)/main.asm | $(BUILDDIR) $(INCDIR)
	$(OBJ)

$(LNK): $(BIN) $(PWD)/memmap.ld 
	$(VLINK)

$(PRG): $(LNK)
	$(EXO) sfx 0x0810 -o $@ -- $<
