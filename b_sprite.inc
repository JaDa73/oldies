; C64 multicolour sprites. Each visible row occupies three bytes.
; RGB transparency key = #000000
; Per-sprite colour ($D027 + sprite number) = $06
; Shared colour $D025 = $08
; Shared colour $D026 = $07
; Place this block on a 64-byte boundary in the active VIC-II bank.

b_sprite_count = 7
b_sprite_stride = 64

b_sprite:
b_sprite_000:  ; source x=120, y=236
        dc.b $00,$05,$00
        dc.b $00,$26,$22
        dc.b $00,$26,$00
        dc.b $00,$2A,$0A
        dc.b $00,$14,$00
        dc.b $00,$2A,$22
        dc.b $00,$98,$00
        dc.b $00,$2A,$8A
        dc.b $00,$90,$02
        dc.b $00,$AA,$2A
        dc.b $00,$A0,$00
        dc.b $00,$68,$0A
        dc.b $00,$A0,$02
        dc.b $02,$68,$0A
        dc.b $00,$80,$00
        dc.b $02,$A0,$0A
        dc.b $02,$80,$02
        dc.b $02,$A0,$2A
        dc.b $02,$00,$00
        dc.b $02,$80,$2A
        dc.b $08,$00,$02
        dc.b $00  ; padding

b_sprite_001:  ; source x=144, y=236
        dc.b $55,$56,$6A
        dc.b $A6,$A6,$AA
        dc.b $95,$55,$9A
        dc.b $AA,$6A,$AA
        dc.b $65,$56,$6A
        dc.b $AA,$AA,$AA
        dc.b $99,$99,$AA
        dc.b $AA,$AA,$AA
        dc.b $A6,$66,$AA
        dc.b $AA,$AA,$A8
        dc.b $99,$AA,$A8
        dc.b $AA,$AA,$AA
        dc.b $A6,$AA,$A2
        dc.b $AA,$AA,$AA
        dc.b $AA,$AA,$80
        dc.b $AA,$AA,$AA
        dc.b $2A,$AA,$20
        dc.b $AA,$AA,$A8
        dc.b $88,$88,$80
        dc.b $AA,$AA,$A2
        dc.b $22,$22,$00
        dc.b $00  ; padding

b_sprite_002:  ; source x=168, y=236
        dc.b $A2,$00,$00
        dc.b $AA,$00,$00
        dc.b $88,$00,$00
        dc.b $A8,$20,$00
        dc.b $20,$00,$00
        dc.b $A2,$80,$00
        dc.b $80,$00,$00
        dc.b $0A,$20,$00
        dc.b $00,$00,$00
        dc.b $A8,$80,$00
        dc.b $80,$00,$00
        dc.b $A0,$00,$00
        dc.b $00,$00,$00
        dc.b $88,$00,$02
        dc.b $00,$00,$00
        dc.b $20,$00,$02
        dc.b $00,$00,$00
        dc.b $80,$00,$02
        dc.b $00,$00,$02
        dc.b $00,$00,$0A
        dc.b $00,$00,$02
        dc.b $00  ; padding

b_sprite_003:  ; source x=336, y=224
        dc.b $00,$00,$AA
        dc.b $00,$00,$AA
        dc.b $00,$00,$AA
        dc.b $00,$00,$AA
        dc.b $00,$00,$AA
        dc.b $00,$00,$AA
        dc.b $00,$00,$0A
        dc.b $00,$00,$AA
        dc.b $00,$00,$20
        dc.b $00,$00,$2A
        dc.b $00,$00,$0A
        dc.b $00,$00,$82
        dc.b $0A,$20,$00
        dc.b $0A,$AA,$2A
        dc.b $02,$80,$02
        dc.b $02,$AA,$02
        dc.b $02,$A0,$00
        dc.b $00,$A8,$88
        dc.b $00,$A0,$00
        dc.b $00,$2A,$22
        dc.b $00,$28,$00
        dc.b $00  ; padding

b_sprite_004:  ; source x=360, y=224
        dc.b $AA,$AA,$AA
        dc.b $AA,$AA,$AA
        dc.b $AA,$AA,$AA
        dc.b $AA,$AA,$AA
        dc.b $AA,$AA,$AA
        dc.b $AA,$AA,$AA
        dc.b $AA,$AA,$AA
        dc.b $AA,$AA,$AA
        dc.b $AA,$2A,$AA
        dc.b $AA,$AA,$AA
        dc.b $8A,$88,$AA
        dc.b $AA,$AA,$AA
        dc.b $A2,$22,$22
        dc.b $8A,$AA,$AA
        dc.b $A0,$00,$88
        dc.b $AA,$AA,$AA
        dc.b $0A,$00,$20
        dc.b $AA,$AA,$A8
        dc.b $00,$00,$00
        dc.b $22,$AA,$AA
        dc.b $00,$00,$00
        dc.b $00  ; padding

b_sprite_005:  ; source x=336, y=245
        dc.b $00,$0A,$88
        dc.b $00,$0A,$00
        dc.b $00,$0A,$82
        dc.b $00,$02,$00
        dc.b $00,$02,$A0
        dc.b $00,$00,$80
        dc.b $00,$00,$A0
        dc.b $00,$00,$A0
        dc.b $00,$00,$28
        dc.b $00,$00,$28
        dc.b $00,$00,$0A
        dc.b $00,$00,$08
        dc.b $00,$00,$02
        dc.b $00,$00,$00
        dc.b $00,$00,$02
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00  ; padding

b_sprite_006:  ; source x=360, y=245
        dc.b $80,$8A,$A8
        dc.b $00,$00,$00
        dc.b $20,$02,$A2
        dc.b $00,$00,$00
        dc.b $08,$08,$08
        dc.b $00,$00,$00
        dc.b $00,$02,$20
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $80,$00,$00
        dc.b $00,$00,$00
        dc.b $80,$00,$00
        dc.b $00,$00,$00
        dc.b $20,$00,$00
        dc.b $00,$00,$00
        dc.b $08,$00,$00
        dc.b $00  ; padding
