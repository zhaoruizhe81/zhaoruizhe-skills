        PRESERVE8
        THUMB
        AREA RESET, DATA, READONLY
        EXPORT __Vectors
        IMPORT __main
        IMPORT SVC_Handler
        IMPORT PendSV_Handler
        IMPORT SysTick_Handler
        IMPORT encoder
        IMPORT link_irq
        IMPORT host_irq
__Vectors
        DCD 0x20010000, Reset_Handler, Trap, Trap, Trap, Trap, Trap
        DCD 0,0,0,0, SVC_Handler, Trap, 0, PendSV_Handler, SysTick_Handler
        DCD Trap, Trap, Trap, Trap, Trap, Trap, Trap, Trap
        DCD Trap, Trap, Trap, Trap, Trap, Trap, Trap, Trap
        DCD Trap, Trap, Trap, Trap, Trap, Trap, Trap, encoder
        DCD Trap, Trap, Trap, Trap, Trap, Trap, Trap, Trap
        DCD Trap, Trap, Trap, Trap, Trap
        DCD link_irq, host_irq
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
        DSB
        ISB
        B __main
        EXPORT Trap
Trap
        CPSID I
        LDR R0, =0x40020418
        LDR R1, =0x30000
        STR R1, [R0]
        LDR R0, =0x40020018
        MOV R1, #0x8000
        STR R1, [R0]
        B .
        ALIGN
        LTORG
        END
