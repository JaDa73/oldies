    zero
reserved:   ds.w    1
var1:       ds.b    1
var2:       ds.b    1

            include "depack.vasm"

            section packed,data
            incbin "dankoverse-v2.lzss"

            section code,code
start::
            jsr $e544
            sei
            lda #$00
            sta depkg_src_l
            lda #$60
            sta depkg_src_h
            lda #$00
            sta depkg_dst_l
            lda #$20
            sta depkg_dst_h
            lda #$3b
            sta $d011
            lda #$18
            sta $d018
            jsr unpack
            ldx #0
loop:
            rept 4
                lda $3f40+REPTN*$100,x
                sta $0400+REPTN*$100,x
                lda $4328+REPTN*$100,x
                sta $d800+REPTN*$100,x
            endr
            inx
            bne loop
            lda #$d8
            sta $d016
            lda #$00
            sta $d020
            sta $d021
            jmp *
