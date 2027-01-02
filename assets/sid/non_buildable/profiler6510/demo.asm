        org     $c000
start:
        ldx     #$00
loop:
        lda     $3000,x
        eor     $2000,x
        sta     $2000,x
        inx
        bne     loop
        rts
