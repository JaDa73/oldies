; C64 multicolour sprites. Each visible row occupies three bytes.
; RGB transparency key = #000000
; Per-sprite colour ($D027 + sprite number) = $06
; Shared colour $D025 = $08
; Shared colour $D026 = $07
; Place this block on a 64-byte boundary in the active VIC-II bank.

m_sprite_count = 3
m_sprite_stride = 64

m_sprite:
m_sprite_000:  ; source x=0, y=154
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$02
        dc.b $00,$00,$0A
        dc.b $00,$00,$2A
        dc.b $00,$00,$2A
        dc.b $00,$00,$AA
        dc.b $00,$02,$AA
        dc.b $00,$0A,$AA
        dc.b $00,$2A,$AA
        dc.b $00,$AA,$AA
        dc.b $00,$AA,$AA
        dc.b $02,$AA,$AA
        dc.b $0A,$AA,$AA
        dc.b $2A,$AA,$AA
        dc.b $AA,$AA,$AA
        dc.b $00  ; padding

m_sprite_001:  ; source x=24, y=154
        dc.b $00,$00,$00
        dc.b $02,$00,$00
        dc.b $02,$00,$00
        dc.b $0A,$00,$00
        dc.b $2A,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$00,$00
        dc.b $00  ; padding

m_sprite_002:  ; source x=352, y=154
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $80,$00,$00
        dc.b $80,$00,$00
        dc.b $A0,$00,$00
        dc.b $A8,$00,$00
        dc.b $A8,$00,$00
        dc.b $AA,$00,$00
        dc.b $AA,$80,$00
        dc.b $AA,$80,$00
        dc.b $AA,$A0,$00
        dc.b $AA,$A8,$00
        dc.b $AA,$A8,$00
        dc.b $AA,$AA,$00
        dc.b $00  ; padding
