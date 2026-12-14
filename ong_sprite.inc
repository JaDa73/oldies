; C64 multicolour sprites. Each visible row occupies three bytes.
; RGB transparency key = #000000
; Per-sprite colour ($D027 + sprite number) = $06
; Shared colour $D025 = $07
; Shared colour $D026 = $01
; Place this block on a 64-byte boundary in the active VIC-II bank.

ong_sprite_count = 7
ong_sprite_stride = 64

ong_sprite:
ong_sprite_000:  ; source x=0, y=0
        dc.b $00,$00,$F0
        dc.b $00,$00,$F0
        dc.b $05,$40,$F0
        dc.b $1F,$F0,$F0
        dc.b $7F,$F4,$F0
        dc.b $7D,$F4,$F0
        dc.b $F4,$7C,$F0
        dc.b $F0,$3C,$F1
        dc.b $F0,$3C,$F1
        dc.b $F0,$3C,$F3
        dc.b $F0,$3C,$F3
        dc.b $F0,$3C,$F3
        dc.b $50,$14,$51
        dc.b $F4,$7C,$F3
        dc.b $55,$54,$51
        dc.b $7F,$F4,$F1
        dc.b $15,$50,$51
        dc.b $05,$40,$50
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00  ; padding

ong_sprite_001:  ; source x=24, y=0
        dc.b $03,$CF,$00
        dc.b $03,$CF,$00
        dc.b $03,$CF,$00
        dc.b $03,$C5,$00
        dc.b $03,$C0,$00
        dc.b $03,$C0,$00
        dc.b $77,$CF,$07
        dc.b $FF,$CF,$1F
        dc.b $FF,$CF,$1F
        dc.b $D3,$CF,$3C
        dc.b $C3,$CF,$3C
        dc.b $C3,$CF,$3F
        dc.b $41,$45,$15
        dc.b $C3,$CF,$3C
        dc.b $51,$45,$14
        dc.b $FF,$CF,$3F
        dc.b $55,$45,$15
        dc.b $54,$45,$05
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00  ; padding

ong_sprite_002:  ; source x=48, y=0
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $D0,$1F,$40
        dc.b $F4,$7F,$D0
        dc.b $F4,$FF,$F0
        dc.b $3C,$F0,$70
        dc.b $3C,$F4,$00
        dc.b $FC,$7F,$C0
        dc.b $54,$15,$50
        dc.b $00,$01,$F0
        dc.b $14,$50,$50
        dc.b $FC,$7F,$D0
        dc.b $54,$55,$50
        dc.b $50,$15,$40
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00  ; padding

ong_sprite_003:  ; source x=72, y=0
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$15
        dc.b $00,$00,$7F
        dc.b $00,$00,$FF
        dc.b $00,$01,$F7
        dc.b $00,$01,$D1
        dc.b $04,$03,$C0
        dc.b $1D,$03,$C0
        dc.b $33,$03,$CF
        dc.b $15,$03,$CF
        dc.b $0F,$C3,$C0
        dc.b $11,$01,$40
        dc.b $33,$03,$D1
        dc.b $15,$01,$55
        dc.b $05,$40,$FF
        dc.b $00,$00,$55
        dc.b $00,$00,$15
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00  ; padding

ong_sprite_004:  ; source x=96, y=0
        dc.b $00,$00,$0F
        dc.b $00,$00,$0F
        dc.b $00,$00,$0F
        dc.b $40,$00,$0F
        dc.b $C0,$00,$0F
        dc.b $D0,$00,$0F
        dc.b $D0,$7D,$0F
        dc.b $01,$FF,$4F
        dc.b $01,$FF,$4F
        dc.b $F3,$C3,$CF
        dc.b $F3,$C3,$CF
        dc.b $F3,$C3,$CF
        dc.b $51,$41,$45
        dc.b $F3,$C3,$CF
        dc.b $51,$41,$45
        dc.b $C3,$FF,$CF
        dc.b $41,$55,$45
        dc.b $00,$55,$05
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00  ; padding

ong_sprite_005:  ; source x=120, y=0
        dc.b $00,$3C,$F0
        dc.b $00,$3C,$F0
        dc.b $00,$3C,$F0
        dc.b $00,$3C,$50
        dc.b $00,$3C,$00
        dc.b $00,$3C,$00
        dc.b $07,$7C,$F0
        dc.b $1F,$FC,$F1
        dc.b $1F,$FC,$F1
        dc.b $3D,$3C,$F3
        dc.b $3C,$3C,$F3
        dc.b $3C,$3C,$F3
        dc.b $14,$14,$51
        dc.b $3C,$3C,$F3
        dc.b $15,$14,$51
        dc.b $1F,$FC,$F1
        dc.b $15,$54,$51
        dc.b $05,$44,$50
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00  ; padding

ong_sprite_006:  ; source x=144, y=0
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $7D,$01,$F4
        dc.b $FF,$47,$FD
        dc.b $FF,$4F,$FF
        dc.b $C3,$CF,$07
        dc.b $C3,$CF,$40
        dc.b $FF,$C7,$FC
        dc.b $55,$41,$55
        dc.b $C0,$00,$1F
        dc.b $41,$45,$05
        dc.b $FF,$C7,$FD
        dc.b $55,$45,$55
        dc.b $55,$01,$54
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00,$00,$00
        dc.b $00  ; padding
