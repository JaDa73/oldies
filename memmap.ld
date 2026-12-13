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
    .code           0x1000              :   {   *(code)         } > RAM
    .gfxmap         0x2000              :   {   *(gfxmap)       } > RAM
}
ENTRY(start)