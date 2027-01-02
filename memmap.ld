MEMORY
{
    ZP:     org = 0x0000, len = 0x0100
    SP:     org = 0x0100, len = 0x0100
    RAM:    org = 0x0200, len = 0xfe00
}

SECTIONS
{
    .zp             0x0000 (NOLOAD)     :   {   *(zero)
                                                *(.zero)        } > ZP
    .gfxscr         0x0800              :   {   *(gfxscr)       } > RAM
    .gfxcol         0x0c00              :   {   *(gfxcol)       } > RAM
    .sid            0x1000              :   {   *(sid)          } > RAM
    .spr_hand       0x1c00              :   {   *(spr_hand)     } > RAM
    .spr_logo       0x1e00              :   {   *(spr_logo)     } > RAM
    .gfxmap         0x2000              :   {   *(gfxmap)       } > RAM
    .gfxmap_low     0x3cc0              :   {   *(gfxmap_low)   } > RAM
    .spr_low        0x4000              :   {   *(spr_low)      } > RAM
    .main           0x4400              :   {   *(code)
                                                *(sinlut)
                                                *(sinlut2)
                                                *(font)
                                                *(scr_text)     } > RAM
}
ENTRY(start)