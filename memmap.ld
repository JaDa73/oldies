MEMORY
{
    ZP:     org = 0x0000, len = 0x0100
    SP:     org = 0x0100, len = 0x0100
    RAM:    org = 0x0200, len = 0xfe00
}

SECTIONS
{   
    .zp             0x0000 (NOLOAD)     :   {   *(zero) 
                                                *(.zero)        
                                                *(lzss_vars)    } > ZP
    .code           0x0810              :   {   *(code)     
                                                *(lzss)         } > RAM
    .packed         0x6000              :   {   *(packed)       } > RAM
}
ENTRY(start)