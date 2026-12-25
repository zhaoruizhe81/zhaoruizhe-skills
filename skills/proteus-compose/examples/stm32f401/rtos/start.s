        PRESERVE8
        THUMB
        AREA RESET, DATA, READONLY
        EXPORT __Vectors
        IMPORT __main
        IMPORT SVC_Handler
        IMPORT PendSV_Handler
        IMPORT SysTick_Handler
        IMPORT Trap
__Vectors
        DCD 0x20010000, Reset_Handler, Trap, Trap, Trap, Trap, Trap
        DCD 0,0,0,0, SVC_Entry, Trap, 0, Pend_Entry, SysTick_Handler
        AREA |.text|, CODE, READONLY
        EXPORT Reset_Handler
        IMPORT __use_two_region_memory
        EXPORT __user_initial_stackheap
__user_initial_stackheap
        LDR R0, =0x2000F000
        LDR R1, =0x20010000
        MOV R2, R0
        MOV R3, R0
        BX LR
Reset_Handler
        LDR R0, =0xE000ED08
        LDR R1, =__Vectors
        STR R1, [R0]
        IF :DEF:EARLY_CPACR
        ; ARMCC's hard-float runtime may write FPSCR before C main.
        LDR R0, =0xE000ED88
        LDR R1, [R0]
        ORR R1, R1, #0x00F00000
        STR R1, [R0]
        ENDIF
        DSB
        ISB
        B __main
        ; Exception entry already stacked R0 and R1. Preserve EXC_RETURN.
SVC_Entry
        LDR R0, =0x40020418
        MOV R1, #32
        STR R1, [R0]
        B SVC_Handler
Pend_Entry
        LDR R0, =0x40020418
        MOV R1, #64
        STR R1, [R0]
        B PendSV_Handler
        END
