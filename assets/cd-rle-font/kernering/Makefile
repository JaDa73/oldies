FONT_PNG        := ../font.png
FONT_LAYOUT     := font_layout.json
FONT_PACKER     := cd_rle_kerning_packer.py
FONT_INC        := font.inc
FONT_PREVIEW    := font_preview.png

GLYPH_MAP       := glyph_map.tsv
GLYPH_MAP_JSON  := glyph_map.json

SCROLLTEXT_SRC  := ../../scrolltext/scrolltext.txt
SCROLLTEXT_BIN  := scrolltext.bin
SCROLLTEXT_INC  := scrolltext.inc
SCROLLTEXT_REF  := scrolltext_ref.bin

KERN_SPACING    := 1
KERN_CLEARANCE  := 1
KERN_OVERLAP    := 8
KERN_MAX_PAIRS  := 16
KERN_MIN_FREQ   := 2
KERN_BUDGET     := 1024


FONT_OUTPUTS := $(FONT_INC)       \
                $(FONT_PREVIEW)   \
                $(GLYPH_MAP)      \
                $(GLYPH_MAP_JSON) \
                $(SCROLLTEXT_INC) \
                $(SCROLLTEXT_REF)


$(FONT_OUTPUTS) &: $(FONT_PNG)     \
                   $(FONT_LAYOUT)  \
                   $(FONT_PACKER)  \
                   $(SCROLLTEXT_SRC)

	@echo "Compressing font..."
	@python3 $(FONT_PACKER) \
	    $(FONT_PNG) \
	    $(FONT_LAYOUT) \
	    $(SCROLLTEXT_SRC) \
	    --spacing $(KERN_SPACING) \
	    --clearance $(KERN_CLEARANCE) \
	    --max-overlap $(KERN_OVERLAP) \
	    --max-pairs $(KERN_MAX_PAIRS) \
	    --min-frequency $(KERN_MIN_FREQ) \
	    --budget $(KERN_BUDGET) \
	    --font-out $(FONT_INC) \
	    --text-out $(SCROLLTEXT_INC) \
	    --map-out $(GLYPH_MAP_JSON) \
	    --awk-map-out $(GLYPH_MAP) \
	    --preview-out $(FONT_PREVIEW) \
	    --binary-out $(SCROLLTEXT_REF)


$(SCROLLTEXT_BIN): $(SCROLLTEXT_SRC) $(GLYPH_MAP)
	@echo "Generating scrolltext..."
	@LC_ALL=C awk \
	    -v glyph_map="$(GLYPH_MAP)" \
	    '$(SCROLLTEXT_PARSER)' \
	    $< > $@


.PHONY: verify-scrolltext

verify-scrolltext: $(SCROLLTEXT_BIN) $(SCROLLTEXT_REF)
	@cmp $(SCROLLTEXT_BIN) $(SCROLLTEXT_REF)
	@echo "Scrolltext verification OK"