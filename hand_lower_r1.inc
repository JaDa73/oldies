; C64 multicolour sprites. Each visible row occupies three bytes.
; RGB transparency key = #000000
; Per-sprite colour ($D027 + sprite number) = $08
; Shared colour $D025 = $06
; Shared colour $D026 = $01
; Place this block on a 64-byte boundary in the active VIC-II bank.

hand_lower_r_count = 4
hand_lower_r_stride = 64

hand_lower_r:
hand_lower_r_000:  ; source x=336, y=224
        dc.b $85,$15,$55
        dc.b $55,$55,$55
        dc.b $91,$41,$55
        dc.b $90,$55,$55
        dc.b $A4,$50,$55
        dc.b $94,$11,$55
        dc.b $A5,$00,$05
        dc.b $55,$40,$55
        dc.b $69,$00,$10
        dc.b $15,$50,$15
        dc.b $18,$40,$05
        dc.b $15,$54,$41
        dc.b $05,$10,$00
        dc.b $05,$55,$15
        dc.b $01,$40,$01
        dc.b $01,$55,$01
        dc.b $01,$50,$00
        dc.b $00,$54,$44
        dc.b $00,$50,$00
        dc.b $00,$15,$11
        dc.b $00,$14,$00
        dc.b $00  ; padding

hand_lower_r_001:  ; source x=360, y=224
        dc.b $55,$55,$55
        dc.b $55,$55,$55
        dc.b $55,$55,$55
        dc.b $55,$55,$55
        dc.b $55,$55,$55
        dc.b $55,$55,$55
        dc.b $55,$55,$55
        dc.b $55,$55,$55
        dc.b $55,$15,$55
        dc.b $55,$55,$55
        dc.b $45,$44,$55
        dc.b $55,$55,$55
        dc.b $51,$11,$11
        dc.b $45,$55,$55
        dc.b $50,$00,$44
        dc.b $55,$55,$55
        dc.b $05,$00,$10
        dc.b $55,$55,$54
        dc.b $00,$00,$00
        dc.b $11,$55,$55
        dc.b $00,$00,$00
        dc.b $00  ; padding

hand_lower_r_002:  ; source x=336, y=245
        dc.b $00,$05,$44
        dc.b $00,$05,$00
        dc.b $00,$05,$41
        dc.b $00,$01,$00
        dc.b $00,$01,$50
        dc.b $00,$00,$40
        dc.b $00,$00,$50
        dc.b $00,$00,$50
        dc.b $00,$00,$14
        dc.b $00,$00,$14
        dc.b $00,$00,$05
        dc.b $00,$00,$04
        dc.b $00,$00,$01
        dc.b $00,$00,$00
        dc.b $00,$00,$01
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00  ; padding

hand_lower_r_003:  ; source x=360, y=245
        dc.b $40,$45,$54
        dc.b $00,$00,$00
        dc.b $10,$01,$51
        dc.b $00,$00,$00
        dc.b $04,$04,$04
        dc.b $00,$00,$00
        dc.b $00,$01,$10
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $40,$00,$00
        dc.b $00,$00,$00
        dc.b $40,$00,$00
        dc.b $00,$00,$00
        dc.b $10,$00,$00
        dc.b $00,$00,$00
        dc.b $04,$00,$00
        dc.b $00  ; padding
