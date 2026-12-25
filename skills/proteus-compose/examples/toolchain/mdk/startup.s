        PRESERVE8
        THUMB
        AREA RESET, DATA, READONLY
        DCD 0x20010000
        DCD Reset_Handler

        AREA |.text|, CODE, READONLY
        ENTRY
        EXPORT Reset_Handler
Reset_Handler
        LDR r0, =identity
        IF :DEF:FREERTOS_FIXTURE
        LDR r1, =0x40023830
        ELSE
        LDR r1, =0xE000E010
        ENDIF
loop
        B loop
        LTORG
identity
        IF :DEF:FREERTOS_FIXTURE
        DCB "PROTEUS_VARIANT=freertos-fixture", 0
        ELSE
        DCB "PROTEUS_VARIANT=systick-fixture", 0
        ENDIF
        ALIGN
        END
