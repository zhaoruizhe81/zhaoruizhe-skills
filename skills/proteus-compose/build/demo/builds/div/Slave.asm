
========================================================================

** ELF Header Information

    File Name: .\var2\div\work\Slave\MDK-ARM\Slave\Slave.axf

    Machine class: ELFCLASS32 (32-bit)
    Data encoding: ELFDATA2LSB (Little endian)
    Header version: EV_CURRENT (Current version)
    Operating System ABI: none
    ABI Version: 0
    File Type: ET_EXEC (Executable) (2)
    Machine: EM_ARM (ARM)

    Image Entry point: 0x08000183
    Flags: EF_ARM_HASENTRY (0x05000002)

    ARM ELF revision: 5 (ABI version 2)

    Built with
    Component: ARM Compiler 5.05 update 1 (build 106) Tool: armasm [4d0efa]
    Component: ARM Compiler 5.05 update 1 (build 106) Tool: armlink [4d0efa]

    Header size: 52 bytes (0x34)
    Program header entry size: 32 bytes (0x20)
    Section header entry size: 40 bytes (0x28)

    Program header entries: 1
    Section header entries: 16

    Program header offset: 44268 (0x0000acec)
    Section header offset: 44300 (0x0000ad0c)

    Section header string table index: 15

========================================================================

** Program header #0 (PT_LOAD) [PF_X + PF_W + PF_R + PF_ARM_ENTRY]
    Size : 6828 bytes (5808 bytes in file)
    Virtual address: 0x08000000 (Alignment 8)


========================================================================

** Section #1 'ER_FLASH' (SHT_PROGBITS) [SHF_ALLOC + SHF_EXECINSTR]
    Size   : 5664 bytes (alignment 4)
    Address: 0x08000000

    $d.realdata
    RESET
    __Vectors
        0x08000000:    20010000    ...     DCD    536936448
        0x08000004:    08000183    ....    DCD    134218115
        0x08000008:    08000195    ....    DCD    134218133
        0x0800000c:    08000195    ....    DCD    134218133
        0x08000010:    08000195    ....    DCD    134218133
        0x08000014:    08000195    ....    DCD    134218133
        0x08000018:    08000195    ....    DCD    134218133
        0x0800001c:    00000000    ....    DCD    0
        0x08000020:    00000000    ....    DCD    0
        0x08000024:    00000000    ....    DCD    0
        0x08000028:    00000000    ....    DCD    0
        0x0800002c:    08000195    ....    DCD    134218133
        0x08000030:    08000195    ....    DCD    134218133
        0x08000034:    00000000    ....    DCD    0
        0x08000038:    08000195    ....    DCD    134218133
        0x0800003c:    08001381    ....    DCD    134222721
        0x08000040:    08000195    ....    DCD    134218133
        0x08000044:    08000195    ....    DCD    134218133
        0x08000048:    08000195    ....    DCD    134218133
        0x0800004c:    08000195    ....    DCD    134218133
        0x08000050:    08000195    ....    DCD    134218133
        0x08000054:    08000195    ....    DCD    134218133
        0x08000058:    08000195    ....    DCD    134218133
        0x0800005c:    08000195    ....    DCD    134218133
        0x08000060:    08000195    ....    DCD    134218133
        0x08000064:    08000195    ....    DCD    134218133
        0x08000068:    08000195    ....    DCD    134218133
        0x0800006c:    08000195    ....    DCD    134218133
        0x08000070:    08000195    ....    DCD    134218133
        0x08000074:    08000195    ....    DCD    134218133
        0x08000078:    08000195    ....    DCD    134218133
        0x0800007c:    08000195    ....    DCD    134218133
        0x08000080:    08000195    ....    DCD    134218133
        0x08000084:    08000195    ....    DCD    134218133
        0x08000088:    08000195    ....    DCD    134218133
        0x0800008c:    08000195    ....    DCD    134218133
        0x08000090:    08000195    ....    DCD    134218133
        0x08000094:    08000195    ....    DCD    134218133
        0x08000098:    08000195    ....    DCD    134218133
        0x0800009c:    08000e6d    m...    DCD    134221421
        0x080000a0:    08000195    ....    DCD    134218133
        0x080000a4:    08000195    ....    DCD    134218133
        0x080000a8:    08000195    ....    DCD    134218133
        0x080000ac:    08000195    ....    DCD    134218133
        0x080000b0:    08000195    ....    DCD    134218133
        0x080000b4:    08000195    ....    DCD    134218133
        0x080000b8:    08000195    ....    DCD    134218133
        0x080000bc:    08000195    ....    DCD    134218133
        0x080000c0:    08000195    ....    DCD    134218133
        0x080000c4:    08000195    ....    DCD    134218133
        0x080000c8:    08000195    ....    DCD    134218133
        0x080000cc:    08000195    ....    DCD    134218133
        0x080000d0:    08000195    ....    DCD    134218133
        0x080000d4:    08000fe9    ....    DCD    134221801
        0x080000d8:    08000eb5    ....    DCD    134221493
    $t
    !!!main
    __main
        0x080000dc:    f000f802    ....    BL       __scatterload ; 0x80000e4
        0x080000e0:    f000f83a    ..:.    BL       __rt_entry ; 0x8000158
    !!!scatter
    __scatterload
    __scatterload_rt2
    __scatterload_rt2_thumb_only
        0x080000e4:    a00a        ..      ADR      r0,{pc}+0x2c ; 0x8000110
        0x080000e6:    e8900c00    ....    LDM      r0,{r10,r11}
        0x080000ea:    4482        .D      ADD      r10,r10,r0
        0x080000ec:    4483        .D      ADD      r11,r11,r0
        0x080000ee:    f1aa0701    ....    SUB      r7,r10,#1
    __scatterload_null
        0x080000f2:    45da        .E      CMP      r10,r11
        0x080000f4:    d101        ..      BNE      0x80000fa ; __scatterload_null + 8
        0x080000f6:    f000f82f    ../.    BL       __rt_entry ; 0x8000158
        0x080000fa:    f2af0e09    ....    ADR      lr,{pc}-7 ; 0x80000f3
        0x080000fe:    e8ba000f    ....    LDM      r10!,{r0-r3}
        0x08000102:    f0130f01    ....    TST      r3,#1
        0x08000106:    bf18        ..      IT       NE
        0x08000108:    1afb        ..      SUBNE    r3,r7,r3
        0x0800010a:    f0430301    C...    ORR      r3,r3,#1
        0x0800010e:    4718        .G      BX       r3
    $d
        0x08000110:    000014f0    ....    DCD    5360
        0x08000114:    00001510    ....    DCD    5392
    $t
    !!handler_copy
    __scatterload_copy
        0x08000118:    3a10        .:      SUBS     r2,r2,#0x10
        0x0800011a:    bf24        $.      ITT      CS
        0x0800011c:    c878        x.      LDMCS    r0!,{r3-r6}
        0x0800011e:    c178        x.      STMCS    r1!,{r3-r6}
        0x08000120:    d8fa        ..      BHI      __scatterload_copy ; 0x8000118
        0x08000122:    0752        R.      LSLS     r2,r2,#29
        0x08000124:    bf24        $.      ITT      CS
        0x08000126:    c830        0.      LDMCS    r0!,{r4,r5}
        0x08000128:    c130        0.      STMCS    r1!,{r4,r5}
        0x0800012a:    bf44        D.      ITT      MI
        0x0800012c:    6804        .h      LDRMI    r4,[r0,#0]
        0x0800012e:    600c        .`      STRMI    r4,[r1,#0]
        0x08000130:    4770        pG      BX       lr
        0x08000132:    0000        ..      MOVS     r0,r0
    !!handler_zi
    __scatterload_zeroinit
        0x08000134:    2300        .#      MOVS     r3,#0
        0x08000136:    2400        .$      MOVS     r4,#0
        0x08000138:    2500        .%      MOVS     r5,#0
        0x0800013a:    2600        .&      MOVS     r6,#0
        0x0800013c:    3a10        .:      SUBS     r2,r2,#0x10
        0x0800013e:    bf28        (.      IT       CS
        0x08000140:    c178        x.      STMCS    r1!,{r3-r6}
        0x08000142:    d8fb        ..      BHI      0x800013c ; __scatterload_zeroinit + 8
        0x08000144:    0752        R.      LSLS     r2,r2,#29
        0x08000146:    bf28        (.      IT       CS
        0x08000148:    c130        0.      STMCS    r1!,{r4,r5}
        0x0800014a:    bf48        H.      IT       MI
        0x0800014c:    600b        .`      STRMI    r3,[r1,#0]
        0x0800014e:    4770        pG      BX       lr
    .ARM.Collect$$libinit$$00000000
    __rt_lib_init
        0x08000150:    b51f        ..      PUSH     {r0-r4,lr}
    .ARM.Collect$$libinit$$00000002
    .ARM.Collect$$libinit$$00000004
    .ARM.Collect$$libinit$$0000000A
    .ARM.Collect$$libinit$$0000000C
    .ARM.Collect$$libinit$$0000000E
    .ARM.Collect$$libinit$$00000011
    .ARM.Collect$$libinit$$00000013
    .ARM.Collect$$libinit$$00000015
    .ARM.Collect$$libinit$$00000017
    .ARM.Collect$$libinit$$00000019
    .ARM.Collect$$libinit$$0000001B
    .ARM.Collect$$libinit$$0000001D
    .ARM.Collect$$libinit$$0000001F
    .ARM.Collect$$libinit$$00000021
    .ARM.Collect$$libinit$$00000023
    .ARM.Collect$$libinit$$00000025
    .ARM.Collect$$libinit$$0000002C
    .ARM.Collect$$libinit$$0000002E
    .ARM.Collect$$libinit$$00000030
    .ARM.Collect$$libinit$$00000032
    .ARM.Collect$$libinit$$00000033
    __rt_lib_init_alloca_1
    __rt_lib_init_argv_1
    __rt_lib_init_atexit_1
    __rt_lib_init_clock_1
    __rt_lib_init_cpp_1
    __rt_lib_init_exceptions_1
    __rt_lib_init_fp_1
    __rt_lib_init_fp_trap_1
    __rt_lib_init_getenv_1
    __rt_lib_init_heap_1
    __rt_lib_init_lc_collate_1
    __rt_lib_init_lc_ctype_1
    __rt_lib_init_lc_monetary_1
    __rt_lib_init_lc_numeric_1
    __rt_lib_init_lc_time_1
    __rt_lib_init_preinit_1
    __rt_lib_init_rand_1
    __rt_lib_init_return
    __rt_lib_init_signal_1
    __rt_lib_init_stdio_1
    __rt_lib_init_user_alloc_1
        0x08000152:    bd1f        ..      POP      {r0-r4,pc}
    .ARM.Collect$$libshutdown$$00000000
    __rt_lib_shutdown
        0x08000154:    b510        ..      PUSH     {r4,lr}
    .ARM.Collect$$libshutdown$$00000003
    .ARM.Collect$$libshutdown$$00000006
    .ARM.Collect$$libshutdown$$00000009
    .ARM.Collect$$libshutdown$$0000000B
    .ARM.Collect$$libshutdown$$0000000E
    .ARM.Collect$$libshutdown$$0000000F
    __rt_lib_shutdown_fp_trap_1
    __rt_lib_shutdown_heap_1
    __rt_lib_shutdown_return
    __rt_lib_shutdown_signal_1
    __rt_lib_shutdown_stdio_1
    __rt_lib_shutdown_user_alloc_1
        0x08000156:    bd10        ..      POP      {r4,pc}
    .ARM.Collect$$rtentry$$00000000
    .ARM.Collect$$rtentry$$00000002
    .ARM.Collect$$rtentry$$00000004
    __rt_entry
    __rt_entry_presh_1
    __rt_entry_sh
        0x08000158:    f000f8ac    ....    BL       __user_setup_stackheap ; 0x80002b4
        0x0800015c:    4611        .F      MOV      r1,r2
    .ARM.Collect$$rtentry$$00000009
    .ARM.Collect$$rtentry$$0000000A
    __rt_entry_li
    __rt_entry_postsh_1
        0x0800015e:    f7fffff7    ....    BL       __rt_lib_init ; 0x8000150
    .ARM.Collect$$rtentry$$0000000C
    .ARM.Collect$$rtentry$$0000000D
    __rt_entry_main
    __rt_entry_postli_1
        0x08000162:    f000ff73    ..s.    BL       main ; 0x800104c
        0x08000166:    f000f8ca    ....    BL       exit ; 0x80002fe
    .ARM.Collect$$rtexit$$00000000
    __rt_exit
        0x0800016a:    b403        ..      PUSH     {r0,r1}
    .ARM.Collect$$rtexit$$00000002
    .ARM.Collect$$rtexit$$00000003
    __rt_exit_ls
    __rt_exit_prels_1
        0x0800016c:    f7fffff2    ....    BL       __rt_lib_shutdown ; 0x8000154
    .ARM.Collect$$rtexit$$00000004
    __rt_exit_exit
        0x08000170:    bc03        ..      POP      {r0,r1}
        0x08000172:    f000f8cf    ....    BL       _sys_exit ; 0x8000314
        0x08000176:    0000        ..      MOVS     r0,r0
    .text
    __user_initial_stackheap
        0x08000178:    480b        .H      LDR      r0,[pc,#44] ; [0x80001a8] = 0x2000f000
        0x0800017a:    490c        .I      LDR      r1,[pc,#48] ; [0x80001ac] = 0x20010000
        0x0800017c:    4602        .F      MOV      r2,r0
        0x0800017e:    4603        .F      MOV      r3,r0
        0x08000180:    4770        pG      BX       lr
    Reset_Handler
        0x08000182:    480b        .H      LDR      r0,[pc,#44] ; [0x80001b0] = 0xe000ed08
        0x08000184:    490b        .I      LDR      r1,[pc,#44] ; [0x80001b4] = 0x8000000
        0x08000186:    6001        .`      STR      r1,[r0,#0]
        0x08000188:    f3bf8f4f    ..O.    DSB      
        0x0800018c:    f3bf8f6f    ..o.    ISB      
        0x08000190:    f7ffbfa4    ....    B.W      __main ; 0x80000dc
    Trap
        0x08000194:    4808        .H      LDR      r0,[pc,#32] ; [0x80001b8] = 0x40020418
        0x08000196:    f44f3140    O.@1    MOV      r1,#0x30000
        0x0800019a:    6001        .`      STR      r1,[r0,#0]
        0x0800019c:    4807        .H      LDR      r0,[pc,#28] ; [0x80001bc] = 0x40020018
        0x0800019e:    f44f4100    O..A    MOV      r1,#0x8000
        0x080001a2:    6001        .`      STR      r1,[r0,#0]
        0x080001a4:    e7fe        ..      B        0x80001a4 ; Trap + 16
    $d
        0x080001a6:    0000        ..      DCW    0
        0x080001a8:    2000f000    ...     DCD    536932352
        0x080001ac:    20010000    ...     DCD    536936448
        0x080001b0:    e000ed08    ....    DCD    3758157064
        0x080001b4:    08000000    ....    DCD    134217728
        0x080001b8:    40020418    ...@    DCD    1073873944
        0x080001bc:    40020018    ...@    DCD    1073872920
    $t
    .text
    __aeabi_uldivmod
    _ll_udiv
        0x080001c0:    ea530c02    S...    ORRS     r12,r3,r2
        0x080001c4:    f0008069    ..i.    BEQ.W    0x800029a ; __aeabi_uldivmod + 218
        0x080001c8:    e92d4bf0    -..K    PUSH     {r4-r9,r11,lr}
        0x080001cc:    f04f0600    O...    MOV      r6,#0
        0x080001d0:    2b00        .+      CMP      r3,#0
        0x080001d2:    bf1f        ..      ITTTT    NE
        0x080001d4:    fab3f583    ....    CLZNE    r5,r3
        0x080001d8:    fa03f405    ....    LSLNE    r4,r3,r5
        0x080001dc:    fa24f605    $...    LSRNE    r6,r4,r5
        0x080001e0:    405e        ^@      EORNE    r6,r6,r3
        0x080001e2:    bf12        ..      ITEE     NE
        0x080001e4:    4316        .C      ORRNE    r6,r6,r2
        0x080001e6:    fab2f582    ....    CLZEQ    r5,r2
        0x080001ea:    fa02f405    ....    LSLEQ    r4,r2,r5
        0x080001ee:    f1c50520    .. .    RSB      r5,r5,#0x20
        0x080001f2:    bf1e        ..      ITTT     NE
        0x080001f4:    fa22fc05    "...    LSRNE    r12,r2,r5
        0x080001f8:    ea44040c    D...    ORRNE    r4,r4,r12
        0x080001fc:    3520         5      ADDNE    r5,r5,#0x20
        0x080001fe:    ea564c04    V..L    ORRS     r12,r6,r4,LSL #16
        0x08000202:    ea4f4414    O..D    LSR      r4,r4,#16
        0x08000206:    bf18        ..      IT       NE
        0x08000208:    1c64        d.      ADDNE    r4,r4,#1
        0x0800020a:    f04f0800    O...    MOV      r8,#0
        0x0800020e:    f04f0900    O...    MOV      r9,#0
        0x08000212:    4290        .B      CMP      r0,r2
        0x08000214:    eb710c03    q...    SBCS     r12,r1,r3
        0x08000218:    d339        9.      BCC      0x800028e ; __aeabi_uldivmod + 206
        0x0800021a:    2900        .)      CMP      r1,#0
        0x0800021c:    bf19        ..      ITTEE    NE
        0x0800021e:    fab1f781    ....    CLZNE    r7,r1
        0x08000222:    fa01f607    ....    LSLNE    r6,r1,r7
        0x08000226:    fab0f780    ....    CLZEQ    r7,r0
        0x0800022a:    fa00f607    ....    LSLEQ    r6,r0,r7
        0x0800022e:    f1c70720    .. .    RSB      r7,r7,#0x20
        0x08000232:    bf1e        ..      ITTT     NE
        0x08000234:    fa20fc07     ...    LSRNE    r12,r0,r7
        0x08000238:    ea46060c    F...    ORRNE    r6,r6,r12
        0x0800023c:    3720         7      ADDNE    r7,r7,#0x20
        0x0800023e:    fbb6fcf4    ....    UDIV     r12,r6,r4
        0x08000242:    eba70705    ....    SUB      r7,r7,r5
        0x08000246:    3f10        .?      SUBS     r7,r7,#0x10
        0x08000248:    f0070b1f    ....    AND      r11,r7,#0x1f
        0x0800024c:    f1cb0620    .. .    RSB      r6,r11,#0x20
        0x08000250:    fa0cfb0b    ....    LSL      r11,r12,r11
        0x08000254:    fa2cf606    ,...    LSR      r6,r12,r6
        0x08000258:    bf44        D.      ITT      MI
        0x0800025a:    46b3        .F      MOVMI    r11,r6
        0x0800025c:    2600        .&      MOVMI    r6,#0
        0x0800025e:    2f20         /      CMP      r7,#0x20
        0x08000260:    bfa4        ..      ITT      GE
        0x08000262:    465e        ^F      MOVGE    r6,r11
        0x08000264:    f04f0b00    O...    MOVGE    r11,#0
        0x08000268:    ea5b0c06    [...    ORRS     r12,r11,r6
        0x0800026c:    bf08        ..      IT       EQ
        0x0800026e:    f04f0b01    O...    MOVEQ    r11,#1
        0x08000272:    eb19090b    ....    ADDS     r9,r9,r11
        0x08000276:    fbab7c02    ...|    UMULL    r7,r12,r11,r2
        0x0800027a:    eb480806    H...    ADC      r8,r8,r6
        0x0800027e:    1bc0        ..      SUBS     r0,r0,r7
        0x08000280:    fb06cc02    ....    MLA      r12,r6,r2,r12
        0x08000284:    fb0bcc03    ....    MLA      r12,r11,r3,r12
        0x08000288:    eb71010c    q...    SBCS     r1,r1,r12
        0x0800028c:    e7c1        ..      B        0x8000212 ; __aeabi_uldivmod + 82
        0x0800028e:    460b        .F      MOV      r3,r1
        0x08000290:    4602        .F      MOV      r2,r0
        0x08000292:    4641        AF      MOV      r1,r8
        0x08000294:    4648        HF      MOV      r0,r9
        0x08000296:    e8bd8bf0    ....    POP      {r4-r9,r11,pc}
        0x0800029a:    b513        ..      PUSH     {r0,r1,r4,lr}
        0x0800029c:    f04f0000    O...    MOV      r0,#0
        0x080002a0:    f04f0100    O...    MOV      r1,#0
        0x080002a4:    f3af8000    ....    NOP.W    
        0x080002a8:    e8bd401c    ...@    POP      {r2-r4,lr}
        0x080002ac:    4770        pG      BX       lr
    .text
    __use_two_region_memory
        0x080002ae:    4770        pG      BX       lr
    __rt_heap_escrow$2region
        0x080002b0:    4770        pG      BX       lr
    __rt_heap_expand$2region
        0x080002b2:    4770        pG      BX       lr
    .text
    __user_setup_stackheap
        0x080002b4:    4675        uF      MOV      r5,lr
        0x080002b6:    f000f829    ..).    BL       __user_libspace ; 0x800030c
        0x080002ba:    46ae        .F      MOV      lr,r5
        0x080002bc:    0005        ..      MOVS     r5,r0
        0x080002be:    4669        iF      MOV      r1,sp
        0x080002c0:    4653        SF      MOV      r3,r10
        0x080002c2:    f0200007     ...    BIC      r0,r0,#7
        0x080002c6:    4685        .F      MOV      sp,r0
        0x080002c8:    b018        ..      ADD      sp,sp,#0x60
        0x080002ca:    b520         .      PUSH     {r5,lr}
        0x080002cc:    f7ffff54    ..T.    BL       __user_initial_stackheap ; 0x8000178
        0x080002d0:    e8bd4020    .. @    POP      {r5,lr}
        0x080002d4:    f04f0600    O...    MOV      r6,#0
        0x080002d8:    f04f0700    O...    MOV      r7,#0
        0x080002dc:    f04f0800    O...    MOV      r8,#0
        0x080002e0:    f04f0b00    O...    MOV      r11,#0
        0x080002e4:    f0210107    !...    BIC      r1,r1,#7
        0x080002e8:    46ac        .F      MOV      r12,r5
        0x080002ea:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x080002ee:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x080002f2:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x080002f6:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x080002fa:    468d        .F      MOV      sp,r1
        0x080002fc:    4770        pG      BX       lr
    .text
    exit
        0x080002fe:    4604        .F      MOV      r4,r0
        0x08000300:    f3af8000    ....    NOP.W    
        0x08000304:    4620         F      MOV      r0,r4
        0x08000306:    f7ffff30    ..0.    BL       __rt_exit ; 0x800016a
        0x0800030a:    0000        ..      MOVS     r0,r0
    .text
    __user_libspace
    __user_perproc_libspace
    __user_perthread_libspace
        0x0800030c:    4800        .H      LDR      r0,[pc,#0] ; [0x8000310] = 0x2000042c
        0x0800030e:    4770        pG      BX       lr
    $d
        0x08000310:    2000042c    ,..     DCD    536871980
    $t
    .text
    _sys_exit
        0x08000314:    4901        .I      LDR      r1,[pc,#4] ; [0x800031c] = 0x20026
        0x08000316:    2018        .       MOVS     r0,#0x18
        0x08000318:    beab        ..      BKPT     #0xab
        0x0800031a:    e7fe        ..      B        0x800031a ; _sys_exit + 6
    $d
        0x0800031c:    00020026    &...    DCD    131110
    $t
    .text
    __I$use$semihosting
    __use_no_semihosting_swi
        0x08000320:    4770        pG      BX       lr
    .text
    __semihosting_library_function
        0x08000322:    0000        ..      MOVS     r0,r0
    i.control
    control
        0x08000324:    e92d5fff    -.._    PUSH     {r0-r12,lr}
        0x08000328:    4604        .F      MOV      r4,r0
        0x0800032a:    f1000524    ..$.    ADD      r5,r0,#0x24
        0x0800032e:    48e2        .H      LDR      r0,[pc,#904] ; [0x80006b8] = 0x200000ec
        0x08000330:    4617        .F      MOV      r7,r2
        0x08000332:    460e        .F      MOV      r6,r1
        0x08000334:    6941        Ai      LDR      r1,[r0,#0x14]
        0x08000336:    6862        bh      LDR      r2,[r4,#4]
        0x08000338:    4291        .B      CMP      r1,r2
        0x0800033a:    d001        ..      BEQ      0x8000340 ; control + 28
        0x0800033c:    2101        .!      MOVS     r1,#1
        0x0800033e:    e000        ..      B        0x8000342 ; control + 30
        0x08000340:    2100        .!      MOVS     r1,#0
        0x08000342:    9101        ..      STR      r1,[sp,#4]
        0x08000344:    2100        .!      MOVS     r1,#0
        0x08000346:    4688        .F      MOV      r8,r1
        0x08000348:    9100        ..      STR      r1,[sp,#0]
        0x0800034a:    6921        !i      LDR      r1,[r4,#0x10]
        0x0800034c:    b119        ..      CBZ      r1,0x8000356 ; control + 50
        0x0800034e:    6961        ai      LDR      r1,[r4,#0x14]
        0x08000350:    b109        ..      CBZ      r1,0x8000356 ; control + 50
        0x08000352:    2101        .!      MOVS     r1,#1
        0x08000354:    e000        ..      B        0x8000358 ; control + 52
        0x08000356:    2100        .!      MOVS     r1,#0
        0x08000358:    9103        ..      STR      r1,[sp,#0xc]
        0x0800035a:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x0800035c:    291e        .)      CMP      r1,#0x1e
        0x0800035e:    db01        ..      BLT      0x8000364 ; control + 64
        0x08000360:    2101        .!      MOVS     r1,#1
        0x08000362:    e000        ..      B        0x8000366 ; control + 66
        0x08000364:    2100        .!      MOVS     r1,#0
        0x08000366:    468b        .F      MOV      r11,r1
        0x08000368:    6a21        !j      LDR      r1,[r4,#0x20]
        0x0800036a:    b121        !.      CBZ      r1,0x8000376 ; control + 82
        0x0800036c:    692a        *i      LDR      r2,[r5,#0x10]
        0x0800036e:    b112        ..      CBZ      r2,0x8000376 ; control + 82
        0x08000370:    f8d02080    ...     LDR      r2,[r0,#0x80]
        0x08000374:    b3b2        ..      CBZ      r2,0x80003e4 ; control + 192
        0x08000376:    2200        ."      MOVS     r2,#0
        0x08000378:    9202        ..      STR      r2,[sp,#8]
        0x0800037a:    b111        ..      CBZ      r1,0x8000382 ; control + 94
        0x0800037c:    6929        )i      LDR      r1,[r5,#0x10]
        0x0800037e:    f8c01080    ....    STR      r1,[r0,#0x80]
        0x08000382:    f04f0a00    O...    MOV      r10,#0
        0x08000386:    f8c6a028    ..(.    STR      r10,[r6,#0x28]
        0x0800038a:    6a21        !j      LDR      r1,[r4,#0x20]
        0x0800038c:    b109        ..      CBZ      r1,0x8000392 ; control + 110
        0x0800038e:    2101        .!      MOVS     r1,#1
        0x08000390:    60c1        .`      STR      r1,[r0,#0xc]
        0x08000392:    f1bb0f00    ....    CMP      r11,#0
        0x08000396:    d001        ..      BEQ      0x800039c ; control + 120
        0x08000398:    f8c0a00c    ....    STR      r10,[r0,#0xc]
        0x0800039c:    6c82        .l      LDR      r2,[r0,#0x48]
        0x0800039e:    4681        .F      MOV      r9,r0
        0x080003a0:    eb000082    ....    ADD      r0,r0,r2,LSL #2
        0x080003a4:    6861        ah      LDR      r1,[r4,#4]
        0x080003a6:    6a00        .j      LDR      r0,[r0,#0x20]
        0x080003a8:    1a08        ..      SUBS     r0,r1,r0
        0x080003aa:    f2401147    @.G.    MOV      r1,#0x147
        0x080003ae:    f000f998    ....    BL       dc_bound ; 0x80006e2
        0x080003b2:    2164        d!      MOVS     r1,#0x64
        0x080003b4:    4348        HC      MULS     r0,r1,r0
        0x080003b6:    f8c9004c    ..L.    STR      r0,[r9,#0x4c]
        0x080003ba:    6860        `h      LDR      r0,[r4,#4]
        0x080003bc:    f8c90014    ....    STR      r0,[r9,#0x14]
        0x080003c0:    f8d92048    ..H     LDR      r2,[r9,#0x48]
        0x080003c4:    eb090182    ....    ADD      r1,r9,r2,LSL #2
        0x080003c8:    6208        .b      STR      r0,[r1,#0x20]
        0x080003ca:    f8d90048    ..H.    LDR      r0,[r9,#0x48]
        0x080003ce:    210a        .!      MOVS     r1,#0xa
        0x080003d0:    1c40        @.      ADDS     r0,r0,#1
        0x080003d2:    fb90f2f1    ....    SDIV     r2,r0,r1
        0x080003d6:    fb010112    ....    MLS      r1,r1,r2,r0
        0x080003da:    f8c91048    ..H.    STR      r1,[r9,#0x48]
        0x080003de:    9801        ..      LDR      r0,[sp,#4]
        0x080003e0:    b938        8.      CBNZ     r0,0x80003f2 ; control + 206
        0x080003e2:    e002        ..      B        0x80003ea ; control + 198
        0x080003e4:    e7ff        ..      B        0x80003e6 ; control + 194
        0x080003e6:    2201        ."      MOVS     r2,#1
        0x080003e8:    e7c6        ..      B        0x8000378 ; control + 84
        0x080003ea:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x080003ee:    4649        IF      MOV      r1,r9
        0x080003f0:    b110        ..      CBZ      r0,0x80003f8 ; control + 212
        0x080003f2:    f8c9a010    ....    STR      r10,[r9,#0x10]
        0x080003f6:    e005        ..      B        0x8000404 ; control + 224
        0x080003f8:    6908        .i      LDR      r0,[r1,#0x10]
        0x080003fa:    281e        .(      CMP      r0,#0x1e
        0x080003fc:    da02        ..      BGE      0x8000404 ; control + 224
        0x080003fe:    1c40        @.      ADDS     r0,r0,#1
        0x08000400:    f8c90010    ....    STR      r0,[r9,#0x10]
        0x08000404:    68e0        .h      LDR      r0,[r4,#0xc]
        0x08000406:    b108        ..      CBZ      r0,0x800040c ; control + 232
        0x08000408:    2001        .       MOVS     r0,#1
        0x0800040a:    e071        q.      B        0x80004f0 ; control + 460
        0x0800040c:    f1bb0f00    ....    CMP      r11,#0
        0x08000410:    d001        ..      BEQ      0x8000416 ; control + 242
        0x08000412:    2003        .       MOVS     r0,#3
        0x08000414:    e06c        l.      B        0x80004f0 ; control + 460
        0x08000416:    9803        ..      LDR      r0,[sp,#0xc]
        0x08000418:    b108        ..      CBZ      r0,0x800041e ; control + 250
        0x0800041a:    2005        .       MOVS     r0,#5
        0x0800041c:    e068        h.      B        0x80004f0 ; control + 460
        0x0800041e:    b127        '.      CBZ      r7,0x800042a ; control + 262
        0x08000420:    7838        8x      LDRB     r0,[r7,#0]
        0x08000422:    2858        X(      CMP      r0,#0x58
        0x08000424:    d101        ..      BNE      0x800042a ; control + 262
        0x08000426:    7878        xx      LDRB     r0,[r7,#1]
        0x08000428:    b140        @.      CBZ      r0,0x800043c ; control + 280
        0x0800042a:    f8d90004    ....    LDR      r0,[r9,#4]
        0x0800042e:    2806        .(      CMP      r0,#6
        0x08000430:    d006        ..      BEQ      0x8000440 ; control + 284
        0x08000432:    2807        .(      CMP      r0,#7
        0x08000434:    d004        ..      BEQ      0x8000440 ; control + 284
        0x08000436:    69a1        .i      LDR      r1,[r4,#0x18]
        0x08000438:    bbf1        ..      CBNZ     r1,0x80004b8 ; control + 404
        0x0800043a:    e04e        N.      B        0x80004da ; control + 438
        0x0800043c:    2009        .       MOVS     r0,#9
        0x0800043e:    e057        W.      B        0x80004f0 ; control + 460
        0x08000440:    68a0        .h      LDR      r0,[r4,#8]
        0x08000442:    b970        p.      CBNZ     r0,0x8000462 ; control + 318
        0x08000444:    f000fcf4    ....    BL       dc_still ; 0x8000e30
        0x08000448:    b158        X.      CBZ      r0,0x8000462 ; control + 318
        0x0800044a:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x0800044e:    b141        A.      CBZ      r1,0x8000462 ; control + 318
        0x08000450:    f8d90050    ..P.    LDR      r0,[r9,#0x50]
        0x08000454:    b108        ..      CBZ      r0,0x800045a ; control + 310
        0x08000456:    6920         i      LDR      r0,[r4,#0x10]
        0x08000458:    e000        ..      B        0x800045c ; control + 312
        0x0800045a:    6960        `i      LDR      r0,[r4,#0x14]
        0x0800045c:    b108        ..      CBZ      r0,0x8000462 ; control + 318
        0x0800045e:    2001        .       MOVS     r0,#1
        0x08000460:    e000        ..      B        0x8000464 ; control + 320
        0x08000462:    2000        .       MOVS     r0,#0
        0x08000464:    ea5f0800    _...    MOVS     r8,r0
        0x08000468:    f04f0106    O...    MOV      r1,#6
        0x0800046c:    d008        ..      BEQ      0x8000480 ; control + 348
        0x0800046e:    f8950020    .. .    LDRB     r0,[r5,#0x20]
        0x08000472:    0600        ..      LSLS     r0,r0,#24
        0x08000474:    d50d        ..      BPL      0x8000492 ; control + 366
        0x08000476:    b17f        ..      CBZ      r7,0x8000498 ; control + 372
        0x08000478:    7838        8x      LDRB     r0,[r7,#0]
        0x0800047a:    2855        U(      CMP      r0,#0x55
        0x0800047c:    d003        ..      BEQ      0x8000486 ; control + 354
        0x0800047e:    e00b        ..      B        0x8000498 ; control + 372
        0x08000480:    f8c91004    ....    STR      r1,[r9,#4]
        0x08000484:    e0b4        ..      B        0x80005f0 ; control + 716
        0x08000486:    7878        xx      LDRB     r0,[r7,#1]
        0x08000488:    b930        0.      CBNZ     r0,0x8000498 ; control + 372
        0x0800048a:    2107        .!      MOVS     r1,#7
        0x0800048c:    f8c91004    ....    STR      r1,[r9,#4]
        0x08000490:    e006        ..      B        0x80004a0 ; control + 380
        0x08000492:    68a8        .h      LDR      r0,[r5,#8]
        0x08000494:    2806        .(      CMP      r0,#6
        0x08000496:    d0f3        ..      BEQ      0x8000480 ; control + 348
        0x08000498:    f8d90004    ....    LDR      r0,[r9,#4]
        0x0800049c:    2807        .(      CMP      r0,#7
        0x0800049e:    d14e        N.      BNE      0x800053e ; control + 538
        0x080004a0:    68a8        .h      LDR      r0,[r5,#8]
        0x080004a2:    2807        .(      CMP      r0,#7
        0x080004a4:    d004        ..      BEQ      0x80004b0 ; control + 396
        0x080004a6:    2800        .(      CMP      r0,#0
        0x080004a8:    d149        I.      BNE      0x800053e ; control + 538
        0x080004aa:    68e8        .h      LDR      r0,[r5,#0xc]
        0x080004ac:    2800        .(      CMP      r0,#0
        0x080004ae:    d146        F.      BNE      0x800053e ; control + 538
        0x080004b0:    2001        .       MOVS     r0,#1
        0x080004b2:    9000        ..      STR      r0,[sp,#0]
        0x080004b4:    6a20         j      LDR      r0,[r4,#0x20]
        0x080004b6:    e000        ..      B        0x80004ba ; control + 406
        0x080004b8:    e019        ..      B        0x80004ee ; control + 458
        0x080004ba:    2800        .(      CMP      r0,#0
        0x080004bc:    d03f        ?.      BEQ      0x800053e ; control + 538
        0x080004be:    69a0        .i      LDR      r0,[r4,#0x18]
        0x080004c0:    bbe8        ..      CBNZ     r0,0x800053e ; control + 538
        0x080004c2:    f8c9a004    ....    STR      r10,[r9,#4]
        0x080004c6:    f8c9a05c    ..\.    STR      r10,[r9,#0x5c]
        0x080004ca:    2008        .       MOVS     r0,#8
        0x080004cc:    f8c9a008    ....    STR      r10,[r9,#8]
        0x080004d0:    f04f0800    O...    MOV      r8,#0
        0x080004d4:    f8c90058    ..X.    STR      r0,[r9,#0x58]
        0x080004d8:    e08a        ..      B        0x80005f0 ; control + 716
        0x080004da:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x080004de:    b371        q.      CBZ      r1,0x800053e ; control + 538
        0x080004e0:    68a9        .h      LDR      r1,[r5,#8]
        0x080004e2:    2906        .)      CMP      r1,#6
        0x080004e4:    d003        ..      BEQ      0x80004ee ; control + 458
        0x080004e6:    2907        .)      CMP      r1,#7
        0x080004e8:    d005        ..      BEQ      0x80004f6 ; control + 466
        0x080004ea:    68e8        .h      LDR      r0,[r5,#0xc]
        0x080004ec:    b130        0.      CBZ      r0,0x80004fc ; control + 472
        0x080004ee:    2002        .       MOVS     r0,#2
        0x080004f0:    f000f9ec    ....    BL       dc_lock ; 0x80008cc
        0x080004f4:    e07c        |.      B        0x80005f0 ; control + 716
        0x080004f6:    2800        .(      CMP      r0,#0
        0x080004f8:    d1f9        ..      BNE      0x80004ee ; control + 458
        0x080004fa:    e079        y.      B        0x80005f0 ; control + 716
        0x080004fc:    b12f        /.      CBZ      r7,0x800050a ; control + 486
        0x080004fe:    7838        8x      LDRB     r0,[r7,#0]
        0x08000500:    b118        ..      CBZ      r0,0x800050a ; control + 486
        0x08000502:    4639        9F      MOV      r1,r7
        0x08000504:    4620         F      MOV      r0,r4
        0x08000506:    f000f8f3    ....    BL       dc_command ; 0x80006f0
        0x0800050a:    f8d90000    ....    LDR      r0,[r9,#0]
        0x0800050e:    b9c8        ..      CBNZ     r0,0x8000544 ; control + 544
        0x08000510:    9802        ..      LDR      r0,[sp,#8]
        0x08000512:    b1b8        ..      CBZ      r0,0x8000544 ; control + 544
        0x08000514:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000518:    2804        .(      CMP      r0,#4
        0x0800051a:    d113        ..      BNE      0x8000544 ; control + 544
        0x0800051c:    68a8        .h      LDR      r0,[r5,#8]
        0x0800051e:    2804        .(      CMP      r0,#4
        0x08000520:    d110        ..      BNE      0x8000544 ; control + 544
        0x08000522:    68e8        .h      LDR      r0,[r5,#0xc]
        0x08000524:    b970        p.      CBNZ     r0,0x8000544 ; control + 544
        0x08000526:    4620         F      MOV      r0,r4
        0x08000528:    f000f8ce    ....    BL       dc_both_still ; 0x80006c8
        0x0800052c:    b150        P.      CBZ      r0,0x8000544 ; control + 544
        0x0800052e:    b127        '.      CBZ      r7,0x800053a ; control + 534
        0x08000530:    7838        8x      LDRB     r0,[r7,#0]
        0x08000532:    284f        O(      CMP      r0,#0x4f
        0x08000534:    d101        ..      BNE      0x800053a ; control + 534
        0x08000536:    7878        xx      LDRB     r0,[r7,#1]
        0x08000538:    b120         .      CBZ      r0,0x8000544 ; control + 544
        0x0800053a:    2001        .       MOVS     r0,#1
        0x0800053c:    e000        ..      B        0x8000540 ; control + 540
        0x0800053e:    e057        W.      B        0x80005f0 ; control + 716
        0x08000540:    f000fb96    ....    BL       dc_request_grip ; 0x8000c70
        0x08000544:    f8d90078    ..x.    LDR      r0,[r9,#0x78]
        0x08000548:    464f        OF      MOV      r7,r9
        0x0800054a:    b188        ..      CBZ      r0,0x8000570 ; control + 588
        0x0800054c:    6878        xh      LDR      r0,[r7,#4]
        0x0800054e:    b978        x.      CBNZ     r0,0x8000570 ; control + 588
        0x08000550:    68a8        .h      LDR      r0,[r5,#8]
        0x08000552:    b968        h.      CBNZ     r0,0x8000570 ; control + 588
        0x08000554:    4620         F      MOV      r0,r4
        0x08000556:    f000facd    ....    BL       dc_open ; 0x8000af4
        0x0800055a:    b148        H.      CBZ      r0,0x8000570 ; control + 588
        0x0800055c:    4620         F      MOV      r0,r4
        0x0800055e:    f000f8b3    ....    BL       dc_both_still ; 0x80006c8
        0x08000562:    b128        (.      CBZ      r0,0x8000570 ; control + 588
        0x08000564:    f8c7a078    ..x.    STR      r10,[r7,#0x78]
        0x08000568:    2102        .!      MOVS     r1,#2
        0x0800056a:    f8c7a01c    ....    STR      r10,[r7,#0x1c]
        0x0800056e:    6079        y`      STR      r1,[r7,#4]
        0x08000570:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x08000572:    b338        8.      CBZ      r0,0x80005c4 ; control + 672
        0x08000574:    6878        xh      LDR      r0,[r7,#4]
        0x08000576:    2804        .(      CMP      r0,#4
        0x08000578:    d124        $.      BNE      0x80005c4 ; control + 672
        0x0800057a:    68a8        .h      LDR      r0,[r5,#8]
        0x0800057c:    2804        .(      CMP      r0,#4
        0x0800057e:    d121        !.      BNE      0x80005c4 ; control + 672
        0x08000580:    4620         F      MOV      r0,r4
        0x08000582:    f000f8a1    ....    BL       dc_both_still ; 0x80006c8
        0x08000586:    b1e8        ..      CBZ      r0,0x80005c4 ; control + 672
        0x08000588:    2001        .       MOVS     r0,#1
        0x0800058a:    f000fb71    ..q.    BL       dc_request_grip ; 0x8000c70
        0x0800058e:    4620         F      MOV      r0,r4
        0x08000590:    f000f988    ....    BL       dc_gripped ; 0x80008a4
        0x08000594:    b1b0        ..      CBZ      r0,0x80005c4 ; control + 672
        0x08000596:    4949        II      LDR      r1,[pc,#292] ; [0x80006bc] = 0x80015d8
        0x08000598:    4847        GH      LDR      r0,[pc,#284] ; [0x80006b8] = 0x200000ec
        0x0800059a:    e9d12300    ...#    LDRD     r2,r3,[r1,#0]
        0x0800059e:    3024        $0      ADDS     r0,r0,#0x24
        0x080005a0:    e9c02318    ...#    STRD     r2,r3,[r0,#0x60]
        0x080005a4:    e9d12302    ...#    LDRD     r2,r3,[r1,#8]
        0x080005a8:    e9c0231a    ...#    STRD     r2,r3,[r0,#0x68]
        0x080005ac:    e9d12104    ...!    LDRD     r2,r1,[r1,#0x10]
        0x080005b0:    e9c0211c    ...!    STRD     r2,r1,[r0,#0x70]
        0x080005b4:    6db8        .m      LDR      r0,[r7,#0x58]
        0x080005b6:    2103        .!      MOVS     r1,#3
        0x080005b8:    f0400018    @...    ORR      r0,r0,#0x18
        0x080005bc:    65b8        .e      STR      r0,[r7,#0x58]
        0x080005be:    4620         F      MOV      r0,r4
        0x080005c0:    f000fb62    ..b.    BL       dc_start_path ; 0x8000c88
        0x080005c4:    6d39        9m      LDR      r1,[r7,#0x50]
        0x080005c6:    b109        ..      CBZ      r1,0x80005cc ; control + 680
        0x080005c8:    6920         i      LDR      r0,[r4,#0x10]
        0x080005ca:    e000        ..      B        0x80005ce ; control + 682
        0x080005cc:    6960        `i      LDR      r0,[r4,#0x14]
        0x080005ce:    b110        ..      CBZ      r0,0x80005d6 ; control + 690
        0x080005d0:    f8c7a054    ..T.    STR      r10,[r7,#0x54]
        0x080005d4:    e008        ..      B        0x80005e8 ; control + 708
        0x080005d6:    6d78        xm      LDR      r0,[r7,#0x54]
        0x080005d8:    b118        ..      CBZ      r0,0x80005e2 ; control + 702
        0x080005da:    1e40        @.      SUBS     r0,r0,#1
        0x080005dc:    6578        xe      STR      r0,[r7,#0x54]
        0x080005de:    f43faf1c    ?...    BEQ      0x800041a ; control + 246
        0x080005e2:    b109        ..      CBZ      r1,0x80005e8 ; control + 708
        0x080005e4:    2800        .(      CMP      r0,#0
        0x080005e6:    d0fa        ..      BEQ      0x80005de ; control + 698
        0x080005e8:    4631        1F      MOV      r1,r6
        0x080005ea:    4620         F      MOV      r0,r4
        0x080005ec:    f000fb5e    ..^.    BL       dc_step ; 0x8000cac
        0x080005f0:    9801        ..      LDR      r0,[sp,#4]
        0x080005f2:    b9e0        ..      CBNZ     r0,0x800062e ; control + 778
        0x080005f4:    464d        MF      MOV      r5,r9
        0x080005f6:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x080005fa:    f000f861    ..a.    BL       dc_abs ; 0x80006c0
        0x080005fe:    2864        d(      CMP      r0,#0x64
        0x08000600:    db15        ..      BLT      0x800062e ; control + 778
        0x08000602:    6868        hh      LDR      r0,[r5,#4]
        0x08000604:    2802        .(      CMP      r0,#2
        0x08000606:    d012        ..      BEQ      0x800062e ; control + 778
        0x08000608:    6ee8        .n      LDR      r0,[r5,#0x6c]
        0x0800060a:    1c40        @.      ADDS     r0,r0,#1
        0x0800060c:    66e8        .f      STR      r0,[r5,#0x6c]
        0x0800060e:    286e        n(      CMP      r0,#0x6e
        0x08000610:    db02        ..      BLT      0x8000618 ; control + 756
        0x08000612:    2006        .       MOVS     r0,#6
        0x08000614:    f000f95a    ..Z.    BL       dc_lock ; 0x80008cc
        0x08000618:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x0800061c:    6270        pb      STR      r0,[r6,#0x24]
        0x0800061e:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000622:    464d        MF      MOV      r5,r9
        0x08000624:    2806        .(      CMP      r0,#6
        0x08000626:    d00d        ..      BEQ      0x8000644 ; control + 800
        0x08000628:    2807        .(      CMP      r0,#7
        0x0800062a:    d003        ..      BEQ      0x8000634 ; control + 784
        0x0800062c:    e004        ..      B        0x8000638 ; control + 788
        0x0800062e:    f8c9a06c    ..l.    STR      r10,[r9,#0x6c]
        0x08000632:    e7f1        ..      B        0x8000618 ; control + 756
        0x08000634:    9800        ..      LDR      r0,[sp,#0]
        0x08000636:    b128        (.      CBZ      r0,0x8000644 ; control + 800
        0x08000638:    2000        .       MOVS     r0,#0
        0x0800063a:    62f0        .b      STR      r0,[r6,#0x2c]
        0x0800063c:    6ab0        .j      LDR      r0,[r6,#0x28]
        0x0800063e:    b118        ..      CBZ      r0,0x8000648 ; control + 804
        0x08000640:    2000        .       MOVS     r0,#0
        0x08000642:    e002        ..      B        0x800064a ; control + 806
        0x08000644:    2001        .       MOVS     r0,#1
        0x08000646:    e7f8        ..      B        0x800063a ; control + 790
        0x08000648:    6860        `h      LDR      r0,[r4,#4]
        0x0800064a:    6030        0`      STR      r0,[r6,#0]
        0x0800064c:    6ce8        .l      LDR      r0,[r5,#0x4c]
        0x0800064e:    6070        p`      STR      r0,[r6,#4]
        0x08000650:    6868        hh      LDR      r0,[r5,#4]
        0x08000652:    60b0        .`      STR      r0,[r6,#8]
        0x08000654:    68a8        .h      LDR      r0,[r5,#8]
        0x08000656:    60f0        .`      STR      r0,[r6,#0xc]
        0x08000658:    6e28        (n      LDR      r0,[r5,#0x60]
        0x0800065a:    61b0        .a      STR      r0,[r6,#0x18]
        0x0800065c:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x0800065e:    61f0        .a      STR      r0,[r6,#0x1c]
        0x08000660:    6d28        (m      LDR      r0,[r5,#0x50]
        0x08000662:    6130        0a      STR      r0,[r6,#0x10]
        0x08000664:    6e68        hn      LDR      r0,[r5,#0x64]
        0x08000666:    6170        pa      STR      r0,[r6,#0x14]
        0x08000668:    f000fbe2    ....    BL       dc_still ; 0x8000e30
        0x0800066c:    b108        ..      CBZ      r0,0x8000672 ; control + 846
        0x0800066e:    2120         !      MOVS     r1,#0x20
        0x08000670:    e000        ..      B        0x8000674 ; control + 848
        0x08000672:    2100        .!      MOVS     r1,#0
        0x08000674:    6960        `i      LDR      r0,[r4,#0x14]
        0x08000676:    b100        ..      CBZ      r0,0x800067a ; control + 854
        0x08000678:    2004        .       MOVS     r0,#4
        0x0800067a:    4301        .C      ORRS     r1,r1,r0
        0x0800067c:    6daa        .m      LDR      r2,[r5,#0x58]
        0x0800067e:    6920         i      LDR      r0,[r4,#0x10]
        0x08000680:    b100        ..      CBZ      r0,0x8000684 ; control + 864
        0x08000682:    2002        .       MOVS     r0,#2
        0x08000684:    4302        .C      ORRS     r2,r2,r0
        0x08000686:    6ea8        .n      LDR      r0,[r5,#0x68]
        0x08000688:    4311        .C      ORRS     r1,r1,r2
        0x0800068a:    b100        ..      CBZ      r0,0x800068e ; control + 874
        0x0800068c:    2040        @       MOVS     r0,#0x40
        0x0800068e:    4301        .C      ORRS     r1,r1,r0
        0x08000690:    ea5f0008    _...    MOVS     r0,r8
        0x08000694:    d000        ..      BEQ      0x8000698 ; control + 884
        0x08000696:    2080        .       MOVS     r0,#0x80
        0x08000698:    4301        .C      ORRS     r1,r1,r0
        0x0800069a:    6868        hh      LDR      r0,[r5,#4]
        0x0800069c:    2803        .(      CMP      r0,#3
        0x0800069e:    d008        ..      BEQ      0x80006b2 ; control + 910
        0x080006a0:    2804        .(      CMP      r0,#4
        0x080006a2:    d006        ..      BEQ      0x80006b2 ; control + 910
        0x080006a4:    2805        .(      CMP      r0,#5
        0x080006a6:    d004        ..      BEQ      0x80006b2 ; control + 910
        0x080006a8:    2000        .       MOVS     r0,#0
        0x080006aa:    4301        .C      ORRS     r1,r1,r0
        0x080006ac:    6231        1b      STR      r1,[r6,#0x20]
        0x080006ae:    e8bd9fff    ....    POP      {r0-r12,pc}
        0x080006b2:    2001        .       MOVS     r0,#1
        0x080006b4:    e7f9        ..      B        0x80006aa ; control + 902
    $d
        0x080006b6:    0000        ..      DCW    0
        0x080006b8:    200000ec    ...     DCD    536871148
        0x080006bc:    080015d8    ....    DCD    134223320
    $t
    i.dc_abs
    dc_abs
        0x080006c0:    2800        .(      CMP      r0,#0
        0x080006c2:    da00        ..      BGE      0x80006c6 ; dc_abs + 6
        0x080006c4:    4240        @B      RSBS     r0,r0,#0
        0x080006c6:    4770        pG      BX       lr
    i.dc_both_still
    dc_both_still
        0x080006c8:    b510        ..      PUSH     {r4,lr}
        0x080006ca:    4604        .F      MOV      r4,r0
        0x080006cc:    f000fbb0    ....    BL       dc_still ; 0x8000e30
        0x080006d0:    b128        (.      CBZ      r0,0x80006de ; dc_both_still + 22
        0x080006d2:    f8940044    ..D.    LDRB     r0,[r4,#0x44]
        0x080006d6:    0680        ..      LSLS     r0,r0,#26
        0x080006d8:    d501        ..      BPL      0x80006de ; dc_both_still + 22
        0x080006da:    2001        .       MOVS     r0,#1
        0x080006dc:    bd10        ..      POP      {r4,pc}
        0x080006de:    2000        .       MOVS     r0,#0
        0x080006e0:    bd10        ..      POP      {r4,pc}
    i.dc_bound
    dc_bound
        0x080006e2:    4288        .B      CMP      r0,r1
        0x080006e4:    dc02        ..      BGT      0x80006ec ; dc_bound + 10
        0x080006e6:    4249        IB      RSBS     r1,r1,#0
        0x080006e8:    4288        .B      CMP      r0,r1
        0x080006ea:    da00        ..      BGE      0x80006ee ; dc_bound + 12
        0x080006ec:    4608        .F      MOV      r0,r1
        0x080006ee:    4770        pG      BX       lr
    i.dc_command
    dc_command
        0x080006f0:    e92d43f3    -..C    PUSH     {r0,r1,r4-r9,lr}
        0x080006f4:    4d6a        jM      LDR      r5,[pc,#424] ; [0x80008a0] = 0x200000ec
        0x080006f6:    4606        .F      MOV      r6,r0
        0x080006f8:    b081        ..      SUB      sp,sp,#4
        0x080006fa:    6868        hh      LDR      r0,[r5,#4]
        0x080006fc:    2804        .(      CMP      r0,#4
        0x080006fe:    d102        ..      BNE      0x8000706 ; dc_command + 22
        0x08000700:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x08000702:    2804        .(      CMP      r0,#4
        0x08000704:    d012        ..      BEQ      0x800072c ; dc_command + 60
        0x08000706:    2700        .'      MOVS     r7,#0
        0x08000708:    4630        0F      MOV      r0,r6
        0x0800070a:    f7ffffdd    ....    BL       dc_both_still ; 0x80006c8
        0x0800070e:    4680        .F      MOV      r8,r0
        0x08000710:    9802        ..      LDR      r0,[sp,#8]
        0x08000712:    f04f0900    O...    MOV      r9,#0
        0x08000716:    f8104b01    ...K    LDRB     r4,[r0],#1
        0x0800071a:    9002        ..      STR      r0,[sp,#8]
        0x0800071c:    2c4a        J,      CMP      r4,#0x4a
        0x0800071e:    d007        ..      BEQ      0x8000730 ; dc_command + 64
        0x08000720:    2101        .!      MOVS     r1,#1
        0x08000722:    2c48        H,      CMP      r4,#0x48
        0x08000724:    d02b        +.      BEQ      0x800077e ; dc_command + 142
        0x08000726:    2c47        G,      CMP      r4,#0x47
        0x08000728:    d031        1.      BEQ      0x800078e ; dc_command + 158
        0x0800072a:    e046        F.      B        0x80007ba ; dc_command + 202
        0x0800072c:    2701        .'      MOVS     r7,#1
        0x0800072e:    e7eb        ..      B        0x8000708 ; dc_command + 24
        0x08000730:    6828        (h      LDR      r0,[r5,#0]
        0x08000732:    b3a8        ..      CBZ      r0,0x80007a0 ; dc_command + 176
        0x08000734:    6868        hh      LDR      r0,[r5,#4]
        0x08000736:    b108        ..      CBZ      r0,0x800073c ; dc_command + 76
        0x08000738:    2801        .(      CMP      r0,#1
        0x0800073a:    d13e        >.      BNE      0x80007ba ; dc_command + 202
        0x0800073c:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x0800073e:    b108        ..      CBZ      r0,0x8000744 ; dc_command + 84
        0x08000740:    2801        .(      CMP      r0,#1
        0x08000742:    d13a        :.      BNE      0x80007ba ; dc_command + 202
        0x08000744:    4630        0F      MOV      r0,r6
        0x08000746:    f000f9d5    ....    BL       dc_open ; 0x8000af4
        0x0800074a:    b348        H.      CBZ      r0,0x80007a0 ; dc_command + 176
        0x0800074c:    4669        iF      MOV      r1,sp
        0x0800074e:    a802        ..      ADD      r0,sp,#8
        0x08000750:    f000f9a8    ....    BL       dc_number ; 0x8000aa4
        0x08000754:    b320         .      CBZ      r0,0x80007a0 ; dc_command + 176
        0x08000756:    9802        ..      LDR      r0,[sp,#8]
        0x08000758:    7800        .x      LDRB     r0,[r0,#0]
        0x0800075a:    bb08        ..      CBNZ     r0,0x80007a0 ; dc_command + 176
        0x0800075c:    9800        ..      LDR      r0,[sp,#0]
        0x0800075e:    f7ffffaf    ....    BL       dc_abs ; 0x80006c0
        0x08000762:    f5b07f61    ..a.    CMP      r0,#0x384
        0x08000766:    dc28        (.      BGT      0x80007ba ; dc_command + 202
        0x08000768:    6868        hh      LDR      r0,[r5,#4]
        0x0800076a:    b908        ..      CBNZ     r0,0x8000770 ; dc_command + 128
        0x0800076c:    f8c5901c    ....    STR      r9,[r5,#0x1c]
        0x08000770:    9800        ..      LDR      r0,[sp,#0]
        0x08000772:    61a8        .a      STR      r0,[r5,#0x18]
        0x08000774:    b100        ..      CBZ      r0,0x8000778 ; dc_command + 136
        0x08000776:    2001        .       MOVS     r0,#1
        0x08000778:    6068        h`      STR      r0,[r5,#4]
        0x0800077a:    e8bd83fe    ....    POP      {r1-r9,pc}
        0x0800077e:    7800        .x      LDRB     r0,[r0,#0]
        0x08000780:    b970        p.      CBNZ     r0,0x80007a0 ; dc_command + 176
        0x08000782:    6828        (h      LDR      r0,[r5,#0]
        0x08000784:    b160        `.      CBZ      r0,0x80007a0 ; dc_command + 176
        0x08000786:    6868        hh      LDR      r0,[r5,#4]
        0x08000788:    b950        P.      CBNZ     r0,0x80007a0 ; dc_command + 176
        0x0800078a:    67a9        .g      STR      r1,[r5,#0x78]
        0x0800078c:    e7f5        ..      B        0x800077a ; dc_command + 138
        0x0800078e:    7800        .x      LDRB     r0,[r0,#0]
        0x08000790:    b930        0.      CBNZ     r0,0x80007a0 ; dc_command + 176
        0x08000792:    6828        (h      LDR      r0,[r5,#0]
        0x08000794:    b120         .      CBZ      r0,0x80007a0 ; dc_command + 176
        0x08000796:    6fe8        .o      LDR      r0,[r5,#0x7c]
        0x08000798:    b118        ..      CBZ      r0,0x80007a2 ; dc_command + 178
        0x0800079a:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x0800079e:    e7ec        ..      B        0x800077a ; dc_command + 138
        0x080007a0:    e00b        ..      B        0x80007ba ; dc_command + 202
        0x080007a2:    6868        hh      LDR      r0,[r5,#4]
        0x080007a4:    b128        (.      CBZ      r0,0x80007b2 ; dc_command + 194
        0x080007a6:    2802        .(      CMP      r0,#2
        0x080007a8:    d003        ..      BEQ      0x80007b2 ; dc_command + 194
        0x080007aa:    2803        .(      CMP      r0,#3
        0x080007ac:    d001        ..      BEQ      0x80007b2 ; dc_command + 194
        0x080007ae:    2804        .(      CMP      r0,#4
        0x080007b0:    d1e3        ..      BNE      0x800077a ; dc_command + 138
        0x080007b2:    67e9        .g      STR      r1,[r5,#0x7c]
        0x080007b4:    2800        .(      CMP      r0,#0
        0x080007b6:    d0e8        ..      BEQ      0x800078a ; dc_command + 154
        0x080007b8:    e7df        ..      B        0x800077a ; dc_command + 138
        0x080007ba:    f1b80f00    ....    CMP      r8,#0
        0x080007be:    d00e        ..      BEQ      0x80007de ; dc_command + 238
        0x080007c0:    9802        ..      LDR      r0,[sp,#8]
        0x080007c2:    7800        .x      LDRB     r0,[r0,#0]
        0x080007c4:    b958        X.      CBNZ     r0,0x80007de ; dc_command + 238
        0x080007c6:    2c43        C,      CMP      r4,#0x43
        0x080007c8:    d002        ..      BEQ      0x80007d0 ; dc_command + 224
        0x080007ca:    2c4f        O,      CMP      r4,#0x4f
        0x080007cc:    d002        ..      BEQ      0x80007d4 ; dc_command + 228
        0x080007ce:    e006        ..      B        0x80007de ; dc_command + 238
        0x080007d0:    b9a7        ..      CBNZ     r7,0x80007fc ; dc_command + 268
        0x080007d2:    e004        ..      B        0x80007de ; dc_command + 238
        0x080007d4:    b987        ..      CBNZ     r7,0x80007f8 ; dc_command + 264
        0x080007d6:    6868        hh      LDR      r0,[r5,#4]
        0x080007d8:    b908        ..      CBNZ     r0,0x80007de ; dc_command + 238
        0x080007da:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x080007dc:    b160        `.      CBZ      r0,0x80007f8 ; dc_command + 264
        0x080007de:    6828        (h      LDR      r0,[r5,#0]
        0x080007e0:    2800        .(      CMP      r0,#0
        0x080007e2:    d0ca        ..      BEQ      0x800077a ; dc_command + 138
        0x080007e4:    6868        hh      LDR      r0,[r5,#4]
        0x080007e6:    2804        .(      CMP      r0,#4
        0x080007e8:    d001        ..      BEQ      0x80007ee ; dc_command + 254
        0x080007ea:    2800        .(      CMP      r0,#0
        0x080007ec:    d1c5        ..      BNE      0x800077a ; dc_command + 138
        0x080007ee:    2c46        F,      CMP      r4,#0x46
        0x080007f0:    d00c        ..      BEQ      0x800080c ; dc_command + 284
        0x080007f2:    2c4b        K,      CMP      r4,#0x4b
        0x080007f4:    d00a        ..      BEQ      0x800080c ; dc_command + 284
        0x080007f6:    e011        ..      B        0x800081c ; dc_command + 300
        0x080007f8:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x080007fc:    2c43        C,      CMP      r4,#0x43
        0x080007fe:    d003        ..      BEQ      0x8000808 ; dc_command + 280
        0x08000800:    2000        .       MOVS     r0,#0
        0x08000802:    f000fa35    ..5.    BL       dc_request_grip ; 0x8000c70
        0x08000806:    e7b8        ..      B        0x800077a ; dc_command + 138
        0x08000808:    2001        .       MOVS     r0,#1
        0x0800080a:    e7fa        ..      B        0x8000802 ; dc_command + 274
        0x0800080c:    9902        ..      LDR      r1,[sp,#8]
        0x0800080e:    7808        .x      LDRB     r0,[r1,#0]
        0x08000810:    2830        0(      CMP      r0,#0x30
        0x08000812:    d001        ..      BEQ      0x8000818 ; dc_command + 296
        0x08000814:    2831        1(      CMP      r0,#0x31
        0x08000816:    d101        ..      BNE      0x800081c ; dc_command + 300
        0x08000818:    7849        Ix      LDRB     r1,[r1,#1]
        0x0800081a:    b311        ..      CBZ      r1,0x8000862 ; dc_command + 370
        0x0800081c:    2c44        D,      CMP      r4,#0x44
        0x0800081e:    d02d        -.      BEQ      0x800087c ; dc_command + 396
        0x08000820:    2c4d        M,      CMP      r4,#0x4d
        0x08000822:    d1aa        ..      BNE      0x800077a ; dc_command + 138
        0x08000824:    2f00        ./      CMP      r7,#0
        0x08000826:    d0a8        ..      BEQ      0x800077a ; dc_command + 138
        0x08000828:    f1b80f00    ....    CMP      r8,#0
        0x0800082c:    d0a5        ..      BEQ      0x800077a ; dc_command + 138
        0x0800082e:    4630        0F      MOV      r0,r6
        0x08000830:    f000f838    ..8.    BL       dc_gripped ; 0x80008a4
        0x08000834:    2800        .(      CMP      r0,#0
        0x08000836:    d0a0        ..      BEQ      0x800077a ; dc_command + 138
        0x08000838:    6870        ph      LDR      r0,[r6,#4]
        0x0800083a:    6de9        .m      LDR      r1,[r5,#0x5c]
        0x0800083c:    4408        .D      ADD      r0,r0,r1
        0x0800083e:    f7ffff3f    ..?.    BL       dc_abs ; 0x80006c0
        0x08000842:    f5b06f87    ...o    CMP      r0,#0x438
        0x08000846:    dc98        ..      BGT      0x800077a ; dc_command + 138
        0x08000848:    9802        ..      LDR      r0,[sp,#8]
        0x0800084a:    f000f969    ..i.    BL       dc_path ; 0x8000b20
        0x0800084e:    9000        ..      STR      r0,[sp,#0]
        0x08000850:    2800        .(      CMP      r0,#0
        0x08000852:    d092        ..      BEQ      0x800077a ; dc_command + 138
        0x08000854:    4601        .F      MOV      r1,r0
        0x08000856:    4630        0F      MOV      r0,r6
        0x08000858:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x0800085c:    f000fa14    ....    BL       dc_start_path ; 0x8000c88
        0x08000860:    e78b        ..      B        0x800077a ; dc_command + 138
        0x08000862:    2c46        F,      CMP      r4,#0x46
        0x08000864:    d006        ..      BEQ      0x8000874 ; dc_command + 388
        0x08000866:    2110        .!      MOVS     r1,#0x10
        0x08000868:    2831        1(      CMP      r0,#0x31
        0x0800086a:    6da8        .m      LDR      r0,[r5,#0x58]
        0x0800086c:    d004        ..      BEQ      0x8000878 ; dc_command + 392
        0x0800086e:    4388        .C      BICS     r0,r0,r1
        0x08000870:    65a8        .e      STR      r0,[r5,#0x58]
        0x08000872:    e782        ..      B        0x800077a ; dc_command + 138
        0x08000874:    2108        .!      MOVS     r1,#8
        0x08000876:    e7f7        ..      B        0x8000868 ; dc_command + 376
        0x08000878:    4308        .C      ORRS     r0,r0,r1
        0x0800087a:    e7f9        ..      B        0x8000870 ; dc_command + 384
        0x0800087c:    4669        iF      MOV      r1,sp
        0x0800087e:    a802        ..      ADD      r0,sp,#8
        0x08000880:    f000f910    ....    BL       dc_number ; 0x8000aa4
        0x08000884:    2800        .(      CMP      r0,#0
        0x08000886:    d08a        ..      BEQ      0x800079e ; dc_command + 174
        0x08000888:    9802        ..      LDR      r0,[sp,#8]
        0x0800088a:    7800        .x      LDRB     r0,[r0,#0]
        0x0800088c:    2800        .(      CMP      r0,#0
        0x0800088e:    d186        ..      BNE      0x800079e ; dc_command + 174
        0x08000890:    9800        ..      LDR      r0,[sp,#0]
        0x08000892:    f7ffff15    ....    BL       dc_abs ; 0x80006c0
        0x08000896:    285a        Z(      CMP      r0,#0x5a
        0x08000898:    dc8e        ..      BGT      0x80007b8 ; dc_command + 200
        0x0800089a:    9800        ..      LDR      r0,[sp,#0]
        0x0800089c:    65e8        .e      STR      r0,[r5,#0x5c]
        0x0800089e:    e76c        l.      B        0x800077a ; dc_command + 138
    $d
        0x080008a0:    200000ec    ...     DCD    536871148
    $t
    i.dc_gripped
    dc_gripped
        0x080008a4:    4908        .I      LDR      r1,[pc,#32] ; [0x80008c8] = 0x200000ec
        0x080008a6:    6d09        .m      LDR      r1,[r1,#0x50]
        0x080008a8:    b159        Y.      CBZ      r1,0x80008c2 ; dc_gripped + 30
        0x080008aa:    6901        .i      LDR      r1,[r0,#0x10]
        0x080008ac:    b149        I.      CBZ      r1,0x80008c2 ; dc_gripped + 30
        0x080008ae:    6941        Ai      LDR      r1,[r0,#0x14]
        0x080008b0:    b939        9.      CBNZ     r1,0x80008c2 ; dc_gripped + 30
        0x080008b2:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x080008b4:    b129        ).      CBZ      r1,0x80008c2 ; dc_gripped + 30
        0x080008b6:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x080008ba:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x080008be:    2801        .(      CMP      r0,#1
        0x080008c0:    d000        ..      BEQ      0x80008c4 ; dc_gripped + 32
        0x080008c2:    2000        .       MOVS     r0,#0
        0x080008c4:    4770        pG      BX       lr
    $d
        0x080008c6:    0000        ..      DCW    0
        0x080008c8:    200000ec    ...     DCD    536871148
    $t
    i.dc_lock
    dc_lock
        0x080008cc:    490b        .I      LDR      r1,[pc,#44] ; [0x80008fc] = 0x200000ec
        0x080008ce:    684a        Jh      LDR      r2,[r1,#4]
        0x080008d0:    2a06        .*      CMP      r2,#6
        0x080008d2:    d000        ..      BEQ      0x80008d6 ; dc_lock + 10
        0x080008d4:    6088        .`      STR      r0,[r1,#8]
        0x080008d6:    2006        .       MOVS     r0,#6
        0x080008d8:    6048        H`      STR      r0,[r1,#4]
        0x080008da:    2000        .       MOVS     r0,#0
        0x080008dc:    6548        He      STR      r0,[r1,#0x54]
        0x080008de:    6608        .f      STR      r0,[r1,#0x60]
        0x080008e0:    f8c100a4    ....    STR      r0,[r1,#0xa4]
        0x080008e4:    f8c100b0    ....    STR      r0,[r1,#0xb0]
        0x080008e8:    6188        .a      STR      r0,[r1,#0x18]
        0x080008ea:    6748        Hg      STR      r0,[r1,#0x74]
        0x080008ec:    6708        .g      STR      r0,[r1,#0x70]
        0x080008ee:    66c8        .f      STR      r0,[r1,#0x6c]
        0x080008f0:    6688        .f      STR      r0,[r1,#0x68]
        0x080008f2:    6648        Hf      STR      r0,[r1,#0x64]
        0x080008f4:    67c8        .g      STR      r0,[r1,#0x7c]
        0x080008f6:    6788        .g      STR      r0,[r1,#0x78]
        0x080008f8:    4770        pG      BX       lr
    $d
        0x080008fa:    0000        ..      DCW    0
        0x080008fc:    200000ec    ...     DCD    536871148
    $t
    i.dc_motion
    dc_motion
        0x08000900:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x08000904:    4e66        fN      LDR      r6,[pc,#408] ; [0x8000aa0] = 0x200000ec
        0x08000906:    4605        .F      MOV      r5,r0
        0x08000908:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x0800090c:    6a41        Aj      LDR      r1,[r0,#0x24]
        0x0800090e:    6832        2h      LDR      r2,[r6,#0]
        0x08000910:    6840        @h      LDR      r0,[r0,#4]
        0x08000912:    b10a        ..      CBZ      r2,0x8000918 ; dc_motion + 24
        0x08000914:    1a08        ..      SUBS     r0,r1,r0
        0x08000916:    e000        ..      B        0x800091a ; dc_motion + 26
        0x08000918:    1a40        @.      SUBS     r0,r0,r1
        0x0800091a:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x0800091c:    1a40        @.      SUBS     r0,r0,r1
        0x0800091e:    4681        .F      MOV      r9,r0
        0x08000920:    f7fffece    ....    BL       dc_abs ; 0x80006c0
        0x08000924:    f04f0b00    O...    MOV      r11,#0
        0x08000928:    2826        &(      CMP      r0,#0x26
        0x0800092a:    dd02        ..      BLE      0x8000932 ; dc_motion + 50
        0x0800092c:    2001        .       MOVS     r0,#1
        0x0800092e:    6670        pf      STR      r0,[r6,#0x64]
        0x08000930:    e00b        ..      B        0x800094a ; dc_motion + 74
        0x08000932:    4648        HF      MOV      r0,r9
        0x08000934:    f7fffec4    ....    BL       dc_abs ; 0x80006c0
        0x08000938:    2816        .(      CMP      r0,#0x16
        0x0800093a:    dc02        ..      BGT      0x8000942 ; dc_motion + 66
        0x0800093c:    f8c6b064    ..d.    STR      r11,[r6,#0x64]
        0x08000940:    e001        ..      B        0x8000946 ; dc_motion + 70
        0x08000942:    6e70        pn      LDR      r0,[r6,#0x64]
        0x08000944:    b908        ..      CBNZ     r0,0x800094a ; dc_motion + 74
        0x08000946:    6960        `i      LDR      r0,[r4,#0x14]
        0x08000948:    b100        ..      CBZ      r0,0x800094c ; dc_motion + 76
        0x0800094a:    2001        .       MOVS     r0,#1
        0x0800094c:    66b0        .f      STR      r0,[r6,#0x68]
        0x0800094e:    4648        HF      MOV      r0,r9
        0x08000950:    f7fffeb6    ....    BL       dc_abs ; 0x80006c0
        0x08000954:    2826        &(      CMP      r0,#0x26
        0x08000956:    dd02        ..      BLE      0x800095e ; dc_motion + 94
        0x08000958:    6f30        0o      LDR      r0,[r6,#0x70]
        0x0800095a:    1c40        @.      ADDS     r0,r0,#1
        0x0800095c:    e000        ..      B        0x8000960 ; dc_motion + 96
        0x0800095e:    2000        .       MOVS     r0,#0
        0x08000960:    6730        0g      STR      r0,[r6,#0x70]
        0x08000962:    28dc        .(      CMP      r0,#0xdc
        0x08000964:    db01        ..      BLT      0x800096a ; dc_motion + 106
        0x08000966:    2007        .       MOVS     r0,#7
        0x08000968:    e01b        ..      B        0x80009a2 ; dc_motion + 162
        0x0800096a:    6830        0h      LDR      r0,[r6,#0]
        0x0800096c:    b118        ..      CBZ      r0,0x8000976 ; dc_motion + 118
        0x0800096e:    f000f917    ....    BL       dc_plan ; 0x8000ba0
        0x08000972:    6e30        0n      LDR      r0,[r6,#0x60]
        0x08000974:    e003        ..      B        0x800097e ; dc_motion + 126
        0x08000976:    6820         h      LDR      r0,[r4,#0]
        0x08000978:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x0800097a:    4408        .D      ADD      r0,r0,r1
        0x0800097c:    6630        0f      STR      r0,[r6,#0x60]
        0x0800097e:    6869        ih      LDR      r1,[r5,#4]
        0x08000980:    eba00801    ....    SUB      r8,r0,r1
        0x08000984:    6830        0h      LDR      r0,[r6,#0]
        0x08000986:    b138        8.      CBZ      r0,0x8000998 ; dc_motion + 152
        0x08000988:    4640        @F      MOV      r0,r8
        0x0800098a:    f7fffe99    ....    BL       dc_abs ; 0x80006c0
        0x0800098e:    282d        -(      CMP      r0,#0x2d
        0x08000990:    dd02        ..      BLE      0x8000998 ; dc_motion + 152
        0x08000992:    6f70        po      LDR      r0,[r6,#0x74]
        0x08000994:    1c40        @.      ADDS     r0,r0,#1
        0x08000996:    e000        ..      B        0x800099a ; dc_motion + 154
        0x08000998:    2000        .       MOVS     r0,#0
        0x0800099a:    6770        pg      STR      r0,[r6,#0x74]
        0x0800099c:    28b4        .(      CMP      r0,#0xb4
        0x0800099e:    db04        ..      BLT      0x80009aa ; dc_motion + 170
        0x080009a0:    2008        .       MOVS     r0,#8
        0x080009a2:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x080009a6:    f7ffbf91    ....    B.W      dc_lock ; 0x80008cc
        0x080009aa:    6831        1h      LDR      r1,[r6,#0]
        0x080009ac:    b111        ..      CBZ      r1,0x80009b4 ; dc_motion + 180
        0x080009ae:    f8d600b0    ....    LDR      r0,[r6,#0xb0]
        0x080009b2:    e006        ..      B        0x80009c2 ; dc_motion + 194
        0x080009b4:    f8960058    ..X.    LDRB     r0,[r6,#0x58]
        0x080009b8:    0700        ..      LSLS     r0,r0,#28
        0x080009ba:    d501        ..      BPL      0x80009c0 ; dc_motion + 192
        0x080009bc:    6860        `h      LDR      r0,[r4,#4]
        0x080009be:    e000        ..      B        0x80009c2 ; dc_motion + 194
        0x080009c0:    2000        .       MOVS     r0,#0
        0x080009c2:    f8962058    ..X     LDRB     r2,[r6,#0x58]
        0x080009c6:    06d2        ..      LSLS     r2,r2,#27
        0x080009c8:    d507        ..      BPL      0x80009da ; dc_motion + 218
        0x080009ca:    b109        ..      CBZ      r1,0x80009d0 ; dc_motion + 208
        0x080009cc:    270a        .'      MOVS     r7,#0xa
        0x080009ce:    e001        ..      B        0x80009d4 ; dc_motion + 212
        0x080009d0:    f06f0709    o...    MVN      r7,#9
        0x080009d4:    fb07f709    ....    MUL      r7,r7,r9
        0x080009d8:    e000        ..      B        0x80009dc ; dc_motion + 220
        0x080009da:    2700        .'      MOVS     r7,#0
        0x080009dc:    6cf1        .l      LDR      r1,[r6,#0x4c]
        0x080009de:    ebc002c0    ....    RSB      r2,r0,r0,LSL #3
        0x080009e2:    eba10181    ....    SUB      r1,r1,r1,LSL #2
        0x080009e6:    eb010242    ..B.    ADD      r2,r1,r2,LSL #1
        0x080009ea:    210a        .!      MOVS     r1,#0xa
        0x080009ec:    fb92f2f1    ....    SDIV     r2,r2,r1
        0x080009f0:    eb080148    ..H.    ADD      r1,r8,r8,LSL #1
        0x080009f4:    46b2        .F      MOV      r10,r6
        0x080009f6:    eb0201c1    ....    ADD      r1,r2,r1,LSL #3
        0x080009fa:    19ce        ..      ADDS     r6,r1,r7
        0x080009fc:    b950        P.      CBNZ     r0,0x8000a14 ; dc_motion + 276
        0x080009fe:    4640        @F      MOV      r0,r8
        0x08000a00:    f7fffe5e    ..^.    BL       dc_abs ; 0x80006c0
        0x08000a04:    2801        .(      CMP      r0,#1
        0x08000a06:    dc05        ..      BGT      0x8000a14 ; dc_motion + 276
        0x08000a08:    4638        8F      MOV      r0,r7
        0x08000a0a:    f7fffe59    ..Y.    BL       dc_abs ; 0x80006c0
        0x08000a0e:    2814        .(      CMP      r0,#0x14
        0x08000a10:    dc00        ..      BGT      0x8000a14 ; dc_motion + 276
        0x08000a12:    2600        .&      MOVS     r6,#0
        0x08000a14:    f8da0068    ..h.    LDR      r0,[r10,#0x68]
        0x08000a18:    4657        WF      MOV      r7,r10
        0x08000a1a:    b108        ..      CBZ      r0,0x8000a20 ; dc_motion + 288
        0x08000a1c:    21e6        .!      MOVS     r1,#0xe6
        0x08000a1e:    e001        ..      B        0x8000a24 ; dc_motion + 292
        0x08000a20:    f24031b6    @..1    MOV      r1,#0x3b6
        0x08000a24:    4630        0F      MOV      r0,r6
        0x08000a26:    f7fffe5c    ..\.    BL       dc_bound ; 0x80006e2
        0x08000a2a:    61b8        .a      STR      r0,[r7,#0x18]
        0x08000a2c:    6838        8h      LDR      r0,[r7,#0]
        0x08000a2e:    2800        .(      CMP      r0,#0
        0x08000a30:    d031        1.      BEQ      0x8000a96 ; dc_motion + 406
        0x08000a32:    e9d7012a    ..*.    LDRD     r0,r1,[r7,#0xa8]
        0x08000a36:    eb0700c0    ....    ADD      r0,r7,r0,LSL #3
        0x08000a3a:    f8d00084    ....    LDR      r0,[r0,#0x84]
        0x08000a3e:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x08000a42:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x08000a46:    ebb10fc0    ....    CMP      r1,r0,LSL #3
        0x08000a4a:    d124        $.      BNE      0x8000a96 ; dc_motion + 406
        0x08000a4c:    4640        @F      MOV      r0,r8
        0x08000a4e:    f7fffe37    ..7.    BL       dc_abs ; 0x80006c0
        0x08000a52:    2801        .(      CMP      r0,#1
        0x08000a54:    dc1f        ..      BGT      0x8000a96 ; dc_motion + 406
        0x08000a56:    4648        HF      MOV      r0,r9
        0x08000a58:    f7fffe32    ..2.    BL       dc_abs ; 0x80006c0
        0x08000a5c:    2801        .(      CMP      r0,#1
        0x08000a5e:    dc1a        ..      BGT      0x8000a96 ; dc_motion + 406
        0x08000a60:    f000f9e6    ....    BL       dc_still ; 0x8000e30
        0x08000a64:    2800        .(      CMP      r0,#0
        0x08000a66:    d016        ..      BEQ      0x8000a96 ; dc_motion + 406
        0x08000a68:    6a28        (j      LDR      r0,[r5,#0x20]
        0x08000a6a:    2800        .(      CMP      r0,#0
        0x08000a6c:    d013        ..      BEQ      0x8000a96 ; dc_motion + 406
        0x08000a6e:    68a0        .h      LDR      r0,[r4,#8]
        0x08000a70:    2805        .(      CMP      r0,#5
        0x08000a72:    d110        ..      BNE      0x8000a96 ; dc_motion + 406
        0x08000a74:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000a78:    0680        ..      LSLS     r0,r0,#26
        0x08000a7a:    d50c        ..      BPL      0x8000a96 ; dc_motion + 406
        0x08000a7c:    f8d700a8    ....    LDR      r0,[r7,#0xa8]
        0x08000a80:    1c40        @.      ADDS     r0,r0,#1
        0x08000a82:    f8c700a8    ....    STR      r0,[r7,#0xa8]
        0x08000a86:    f8d710a4    ....    LDR      r1,[r7,#0xa4]
        0x08000a8a:    4288        .B      CMP      r0,r1
        0x08000a8c:    d103        ..      BNE      0x8000a96 ; dc_motion + 406
        0x08000a8e:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x08000a90:    b118        ..      CBZ      r0,0x8000a9a ; dc_motion + 410
        0x08000a92:    f8c7b0a8    ....    STR      r11,[r7,#0xa8]
        0x08000a96:    e8bd9ff0    ....    POP      {r4-r12,pc}
        0x08000a9a:    2004        .       MOVS     r0,#4
        0x08000a9c:    6078        x`      STR      r0,[r7,#4]
        0x08000a9e:    e7fa        ..      B        0x8000a96 ; dc_motion + 406
    $d
        0x08000aa0:    200000ec    ...     DCD    536871148
    $t
    i.dc_number
    dc_number
        0x08000aa4:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08000aa6:    6802        .h      LDR      r2,[r0,#0]
        0x08000aa8:    2300        .#      MOVS     r3,#0
        0x08000aaa:    7814        .x      LDRB     r4,[r2,#0]
        0x08000aac:    2c2d        -,      CMP      r4,#0x2d
        0x08000aae:    d015        ..      BEQ      0x8000adc ; dc_number + 56
        0x08000ab0:    2600        .&      MOVS     r6,#0
        0x08000ab2:    2400        .$      MOVS     r4,#0
        0x08000ab4:    b106        ..      CBZ      r6,0x8000ab8 ; dc_number + 20
        0x08000ab6:    1c52        R.      ADDS     r2,r2,#1
        0x08000ab8:    f06f072f    o./.    MVN      r7,#0x2f
        0x08000abc:    7815        .x      LDRB     r5,[r2,#0]
        0x08000abe:    f1a50c30    ..0.    SUB      r12,r5,#0x30
        0x08000ac2:    f1bc0f09    ....    CMP      r12,#9
        0x08000ac6:    d80b        ..      BHI      0x8000ae0 ; dc_number + 60
        0x08000ac8:    1c64        d.      ADDS     r4,r4,#1
        0x08000aca:    2c04        .,      CMP      r4,#4
        0x08000acc:    dc0f        ..      BGT      0x8000aee ; dc_number + 74
        0x08000ace:    eb030383    ....    ADD      r3,r3,r3,LSL #2
        0x08000ad2:    eb070343    ..C.    ADD      r3,r7,r3,LSL #1
        0x08000ad6:    442b        +D      ADD      r3,r3,r5
        0x08000ad8:    1c52        R.      ADDS     r2,r2,#1
        0x08000ada:    e7ef        ..      B        0x8000abc ; dc_number + 24
        0x08000adc:    2601        .&      MOVS     r6,#1
        0x08000ade:    e7e8        ..      B        0x8000ab2 ; dc_number + 14
        0x08000ae0:    b12c        ,.      CBZ      r4,0x8000aee ; dc_number + 74
        0x08000ae2:    6002        .`      STR      r2,[r0,#0]
        0x08000ae4:    b106        ..      CBZ      r6,0x8000ae8 ; dc_number + 68
        0x08000ae6:    425b        [B      RSBS     r3,r3,#0
        0x08000ae8:    2001        .       MOVS     r0,#1
        0x08000aea:    600b        .`      STR      r3,[r1,#0]
        0x08000aec:    bdf0        ..      POP      {r4-r7,pc}
        0x08000aee:    2000        .       MOVS     r0,#0
        0x08000af0:    bdf0        ..      POP      {r4-r7,pc}
        0x08000af2:    0000        ..      MOVS     r0,r0
    i.dc_open
    dc_open
        0x08000af4:    4909        .I      LDR      r1,[pc,#36] ; [0x8000b1c] = 0x200000ec
        0x08000af6:    6d09        .m      LDR      r1,[r1,#0x50]
        0x08000af8:    b959        Y.      CBNZ     r1,0x8000b12 ; dc_open + 30
        0x08000afa:    6941        Ai      LDR      r1,[r0,#0x14]
        0x08000afc:    b149        I.      CBZ      r1,0x8000b12 ; dc_open + 30
        0x08000afe:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000b00:    b939        9.      CBNZ     r1,0x8000b12 ; dc_open + 30
        0x08000b02:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x08000b04:    b929        ).      CBNZ     r1,0x8000b12 ; dc_open + 30
        0x08000b06:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x08000b0a:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x08000b0e:    2802        .(      CMP      r0,#2
        0x08000b10:    d001        ..      BEQ      0x8000b16 ; dc_open + 34
        0x08000b12:    2000        .       MOVS     r0,#0
        0x08000b14:    4770        pG      BX       lr
        0x08000b16:    2001        .       MOVS     r0,#1
        0x08000b18:    4770        pG      BX       lr
    $d
        0x08000b1a:    0000        ..      DCW    0
        0x08000b1c:    200000ec    ...     DCD    536871148
    $t
    i.dc_path
    dc_path
        0x08000b20:    b571        q.      PUSH     {r0,r4-r6,lr}
        0x08000b22:    4d1e        .M      LDR      r5,[pc,#120] ; [0x8000b9c] = 0x200000ec
        0x08000b24:    b083        ..      SUB      sp,sp,#0xc
        0x08000b26:    2400        .$      MOVS     r4,#0
        0x08000b28:    f44f6687    O..f    MOV      r6,#0x438
        0x08000b2c:    4669        iF      MOV      r1,sp
        0x08000b2e:    a803        ..      ADD      r0,sp,#0xc
        0x08000b30:    f7ffffb8    ....    BL       dc_number ; 0x8000aa4
        0x08000b34:    b378        x.      CBZ      r0,0x8000b96 ; dc_path + 118
        0x08000b36:    9800        ..      LDR      r0,[sp,#0]
        0x08000b38:    f7fffdc2    ....    BL       dc_abs ; 0x80006c0
        0x08000b3c:    42b0        .B      CMP      r0,r6
        0x08000b3e:    dc2a        *.      BGT      0x8000b96 ; dc_path + 118
        0x08000b40:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x08000b42:    9900        ..      LDR      r1,[sp,#0]
        0x08000b44:    4408        .D      ADD      r0,r0,r1
        0x08000b46:    f7fffdbb    ....    BL       dc_abs ; 0x80006c0
        0x08000b4a:    42b0        .B      CMP      r0,r6
        0x08000b4c:    dc23        #.      BGT      0x8000b96 ; dc_path + 118
        0x08000b4e:    9803        ..      LDR      r0,[sp,#0xc]
        0x08000b50:    f8101b01    ....    LDRB     r1,[r0],#1
        0x08000b54:    9003        ..      STR      r0,[sp,#0xc]
        0x08000b56:    292c        ,)      CMP      r1,#0x2c
        0x08000b58:    d11d        ..      BNE      0x8000b96 ; dc_path + 118
        0x08000b5a:    a901        ..      ADD      r1,sp,#4
        0x08000b5c:    a803        ..      ADD      r0,sp,#0xc
        0x08000b5e:    f7ffffa1    ....    BL       dc_number ; 0x8000aa4
        0x08000b62:    b1c0        ..      CBZ      r0,0x8000b96 ; dc_path + 118
        0x08000b64:    9801        ..      LDR      r0,[sp,#4]
        0x08000b66:    281e        .(      CMP      r0,#0x1e
        0x08000b68:    db15        ..      BLT      0x8000b96 ; dc_path + 118
        0x08000b6a:    f5b07f16    ....    CMP      r0,#0x258
        0x08000b6e:    dc12        ..      BGT      0x8000b96 ; dc_path + 118
        0x08000b70:    eb0501c4    ....    ADD      r1,r5,r4,LSL #3
        0x08000b74:    9a00        ..      LDR      r2,[sp,#0]
        0x08000b76:    e9c12021    ..!     STRD     r2,r0,[r1,#0x84]
        0x08000b7a:    9903        ..      LDR      r1,[sp,#0xc]
        0x08000b7c:    7808        .x      LDRB     r0,[r1,#0]
        0x08000b7e:    b120         .      CBZ      r0,0x8000b8a ; dc_path + 106
        0x08000b80:    1c49        I.      ADDS     r1,r1,#1
        0x08000b82:    9103        ..      STR      r1,[sp,#0xc]
        0x08000b84:    283b        ;(      CMP      r0,#0x3b
        0x08000b86:    d106        ..      BNE      0x8000b96 ; dc_path + 118
        0x08000b88:    e002        ..      B        0x8000b90 ; dc_path + 112
        0x08000b8a:    1c60        `.      ADDS     r0,r4,#1
        0x08000b8c:    b004        ..      ADD      sp,sp,#0x10
        0x08000b8e:    bd70        p.      POP      {r4-r6,pc}
        0x08000b90:    1c64        d.      ADDS     r4,r4,#1
        0x08000b92:    2c04        .,      CMP      r4,#4
        0x08000b94:    dbca        ..      BLT      0x8000b2c ; dc_path + 12
        0x08000b96:    2000        .       MOVS     r0,#0
        0x08000b98:    e7f8        ..      B        0x8000b8c ; dc_path + 108
    $d
        0x08000b9a:    0000        ..      DCW    0
        0x08000b9c:    200000ec    ...     DCD    536871148
    $t
    i.dc_plan
    dc_plan
        0x08000ba0:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08000ba4:    4d30        0M      LDR      r5,[pc,#192] ; [0x8000c68] = 0x200000ec
        0x08000ba6:    f8d500a8    ....    LDR      r0,[r5,#0xa8]
        0x08000baa:    f8d510ac    ....    LDR      r1,[r5,#0xac]
        0x08000bae:    eb0506c0    ....    ADD      r6,r5,r0,LSL #3
        0x08000bb2:    f8560f84    V...    LDR      r0,[r6,#0x84]!
        0x08000bb6:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x08000bba:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x08000bbe:    ebc108c0    ....    RSB      r8,r1,r0,LSL #3
        0x08000bc2:    4628        (F      MOV      r0,r5
        0x08000bc4:    6ea9        .n      LDR      r1,[r5,#0x68]
        0x08000bc6:    f8d020a8    ...     LDR      r2,[r0,#0xa8]
        0x08000bca:    eb0000c2    ....    ADD      r0,r0,r2,LSL #3
        0x08000bce:    f8d07088    ...p    LDR      r7,[r0,#0x88]
        0x08000bd2:    b111        ..      CBZ      r1,0x8000bda ; dc_plan + 58
        0x08000bd4:    2fa0        ./      CMP      r7,#0xa0
        0x08000bd6:    dd00        ..      BLE      0x8000bda ; dc_plan + 58
        0x08000bd8:    27a0        .'      MOVS     r7,#0xa0
        0x08000bda:    f8d500b0    ....    LDR      r0,[r5,#0xb0]
        0x08000bde:    f7fffd6f    ..o.    BL       dc_abs ; 0x80006c0
        0x08000be2:    4604        .F      MOV      r4,r0
        0x08000be4:    4640        @F      MOV      r0,r8
        0x08000be6:    f7fffd6b    ..k.    BL       dc_abs ; 0x80006c0
        0x08000bea:    eb000140    ..@.    ADD      r1,r0,r0,LSL #1
        0x08000bee:    fb04f004    ....    MUL      r0,r4,r4
        0x08000bf2:    ebb00f41    ..A.    CMP      r0,r1,LSL #1
        0x08000bf6:    da01        ..      BGE      0x8000bfc ; dc_plan + 92
        0x08000bf8:    42bc        .B      CMP      r4,r7
        0x08000bfa:    dd05        ..      BLE      0x8000c08 ; dc_plan + 104
        0x08000bfc:    2c03        .,      CMP      r4,#3
        0x08000bfe:    dd01        ..      BLE      0x8000c04 ; dc_plan + 100
        0x08000c00:    1ee4        ..      SUBS     r4,r4,#3
        0x08000c02:    e006        ..      B        0x8000c12 ; dc_plan + 114
        0x08000c04:    2400        .$      MOVS     r4,#0
        0x08000c06:    e004        ..      B        0x8000c12 ; dc_plan + 114
        0x08000c08:    4639        9F      MOV      r1,r7
        0x08000c0a:    1ce0        ..      ADDS     r0,r4,#3
        0x08000c0c:    f7fffd69    ..i.    BL       dc_bound ; 0x80006e2
        0x08000c10:    4604        .F      MOV      r4,r0
        0x08000c12:    4640        @F      MOV      r0,r8
        0x08000c14:    f7fffd54    ..T.    BL       dc_abs ; 0x80006c0
        0x08000c18:    42a0        .B      CMP      r0,r4
        0x08000c1a:    dc0b        ..      BGT      0x8000c34 ; dc_plan + 148
        0x08000c1c:    6830        0h      LDR      r0,[r6,#0]
        0x08000c1e:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000c22:    4348        HC      MULS     r0,r1,r0
        0x08000c24:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000c28:    2000        .       MOVS     r0,#0
        0x08000c2a:    f8c500b0    ....    STR      r0,[r5,#0xb0]
        0x08000c2e:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000c32:    e00a        ..      B        0x8000c4a ; dc_plan + 170
        0x08000c34:    f1b80f00    ....    CMP      r8,#0
        0x08000c38:    da00        ..      BGE      0x8000c3c ; dc_plan + 156
        0x08000c3a:    4264        dB      RSBS     r4,r4,#0
        0x08000c3c:    f8c540b0    ...@    STR      r4,[r5,#0xb0]
        0x08000c40:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000c44:    4420         D      ADD      r0,r0,r4
        0x08000c46:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000c4a:    2800        .(      CMP      r0,#0
        0x08000c4c:    da01        ..      BGE      0x8000c52 ; dc_plan + 178
        0x08000c4e:    4907        .I      LDR      r1,[pc,#28] ; [0x8000c6c] = 0xfffffe0c
        0x08000c50:    e001        ..      B        0x8000c56 ; dc_plan + 182
        0x08000c52:    f44f71fa    O..q    MOV      r1,#0x1f4
        0x08000c56:    4408        .D      ADD      r0,r0,r1
        0x08000c58:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000c5c:    fb90f0f1    ....    SDIV     r0,r0,r1
        0x08000c60:    6628        (f      STR      r0,[r5,#0x60]
        0x08000c62:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08000c66:    0000        ..      DCW    0
        0x08000c68:    200000ec    ...     DCD    536871148
        0x08000c6c:    fffffe0c    ....    DCD    4294966796
    $t
    i.dc_request_grip
    dc_request_grip
        0x08000c70:    4904        .I      LDR      r1,[pc,#16] ; [0x8000c84] = 0x200000ec
        0x08000c72:    6d0a        .m      LDR      r2,[r1,#0x50]
        0x08000c74:    4282        .B      CMP      r2,r0
        0x08000c76:    d003        ..      BEQ      0x8000c80 ; dc_request_grip + 16
        0x08000c78:    6508        .e      STR      r0,[r1,#0x50]
        0x08000c7a:    f2475030    G.0P    MOV      r0,#0x7530
        0x08000c7e:    6548        He      STR      r0,[r1,#0x54]
        0x08000c80:    4770        pG      BX       lr
    $d
        0x08000c82:    0000        ..      DCW    0
        0x08000c84:    200000ec    ...     DCD    536871148
    $t
    i.dc_start_path
    dc_start_path
        0x08000c88:    4a07        .J      LDR      r2,[pc,#28] ; [0x8000ca8] = 0x200000ec
        0x08000c8a:    2305        .#      MOVS     r3,#5
        0x08000c8c:    6053        S`      STR      r3,[r2,#4]
        0x08000c8e:    6840        @h      LDR      r0,[r0,#4]
        0x08000c90:    f44f737a    O.zs    MOV      r3,#0x3e8
        0x08000c94:    4358        XC      MULS     r0,r3,r0
        0x08000c96:    f8c200ac    ....    STR      r0,[r2,#0xac]
        0x08000c9a:    2000        .       MOVS     r0,#0
        0x08000c9c:    f8c200b0    ....    STR      r0,[r2,#0xb0]
        0x08000ca0:    e9c21029    ..).    STRD     r1,r0,[r2,#0xa4]
        0x08000ca4:    4770        pG      BX       lr
    $d
        0x08000ca6:    0000        ..      DCW    0
        0x08000ca8:    200000ec    ...     DCD    536871148
    $t
    i.dc_step
    dc_step
        0x08000cac:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08000cb0:    4d5e        ^M      LDR      r5,[pc,#376] ; [0x8000e2c] = 0x200000ec
        0x08000cb2:    4607        .F      MOV      r7,r0
        0x08000cb4:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x08000cb8:    4628        (F      MOV      r0,r5
        0x08000cba:    4689        .F      MOV      r9,r1
        0x08000cbc:    6829        )h      LDR      r1,[r5,#0]
        0x08000cbe:    6840        @h      LDR      r0,[r0,#4]
        0x08000cc0:    f04f0804    O...    MOV      r8,#4
        0x08000cc4:    2600        .&      MOVS     r6,#0
        0x08000cc6:    b969        i.      CBNZ     r1,0x8000ce4 ; dc_step + 56
        0x08000cc8:    6a39        9j      LDR      r1,[r7,#0x20]
        0x08000cca:    b159        Y.      CBZ      r1,0x8000ce4 ; dc_step + 56
        0x08000ccc:    f8941020    .. .    LDRB     r1,[r4,#0x20]
        0x08000cd0:    f0010118    ....    AND      r1,r1,#0x18
        0x08000cd4:    65a9        .e      STR      r1,[r5,#0x58]
        0x08000cd6:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08000cd8:    65e9        .e      STR      r1,[r5,#0x5c]
        0x08000cda:    b150        P.      CBZ      r0,0x8000cf2 ; dc_step + 70
        0x08000cdc:    2804        .(      CMP      r0,#4
        0x08000cde:    d02f        /.      BEQ      0x8000d40 ; dc_step + 148
        0x08000ce0:    2805        .(      CMP      r0,#5
        0x08000ce2:    d037        7.      BEQ      0x8000d54 ; dc_step + 168
        0x08000ce4:    2802        .(      CMP      r0,#2
        0x08000ce6:    d00e        ..      BEQ      0x8000d06 ; dc_step + 90
        0x08000ce8:    2803        .(      CMP      r0,#3
        0x08000cea:    d00c        ..      BEQ      0x8000d06 ; dc_step + 90
        0x08000cec:    2801        .(      CMP      r0,#1
        0x08000cee:    d00a        ..      BEQ      0x8000d06 ; dc_step + 90
        0x08000cf0:    e010        ..      B        0x8000d14 ; dc_step + 104
        0x08000cf2:    68a0        .h      LDR      r0,[r4,#8]
        0x08000cf4:    2803        .(      CMP      r0,#3
        0x08000cf6:    d140        @.      BNE      0x8000d7a ; dc_step + 206
        0x08000cf8:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000cfc:    07c0        ..      LSLS     r0,r0,#31
        0x08000cfe:    d03c        <.      BEQ      0x8000d7a ; dc_step + 206
        0x08000d00:    2002        .       MOVS     r0,#2
        0x08000d02:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000d04:    6068        h`      STR      r0,[r5,#4]
        0x08000d06:    4638        8F      MOV      r0,r7
        0x08000d08:    f7fffef4    ....    BL       dc_open ; 0x8000af4
        0x08000d0c:    b360        `.      CBZ      r0,0x8000d68 ; dc_step + 188
        0x08000d0e:    6868        hh      LDR      r0,[r5,#4]
        0x08000d10:    2801        .(      CMP      r0,#1
        0x08000d12:    d02b        +.      BEQ      0x8000d6c ; dc_step + 192
        0x08000d14:    6868        hh      LDR      r0,[r5,#4]
        0x08000d16:    2802        .(      CMP      r0,#2
        0x08000d18:    d031        1.      BEQ      0x8000d7e ; dc_step + 210
        0x08000d1a:    2803        .(      CMP      r0,#3
        0x08000d1c:    d05e        ^.      BEQ      0x8000ddc ; dc_step + 304
        0x08000d1e:    2804        .(      CMP      r0,#4
        0x08000d20:    d001        ..      BEQ      0x8000d26 ; dc_step + 122
        0x08000d22:    2805        .(      CMP      r0,#5
        0x08000d24:    d129        ).      BNE      0x8000d7a ; dc_step + 206
        0x08000d26:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000d2a:    07c0        ..      LSLS     r0,r0,#31
        0x08000d2c:    d02c        ,.      BEQ      0x8000d88 ; dc_step + 220
        0x08000d2e:    68a0        .h      LDR      r0,[r4,#8]
        0x08000d30:    2804        .(      CMP      r0,#4
        0x08000d32:    d06d        m.      BEQ      0x8000e10 ; dc_step + 356
        0x08000d34:    2805        .(      CMP      r0,#5
        0x08000d36:    d06b        k.      BEQ      0x8000e10 ; dc_step + 356
        0x08000d38:    6869        ih      LDR      r1,[r5,#4]
        0x08000d3a:    2904        .)      CMP      r1,#4
        0x08000d3c:    d124        $.      BNE      0x8000d88 ; dc_step + 220
        0x08000d3e:    e061        a.      B        0x8000e04 ; dc_step + 344
        0x08000d40:    68a0        .h      LDR      r0,[r4,#8]
        0x08000d42:    2805        .(      CMP      r0,#5
        0x08000d44:    d1ef        ..      BNE      0x8000d26 ; dc_step + 122
        0x08000d46:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000d4a:    07c0        ..      LSLS     r0,r0,#31
        0x08000d4c:    d01c        ..      BEQ      0x8000d88 ; dc_step + 220
        0x08000d4e:    2005        .       MOVS     r0,#5
        0x08000d50:    6068        h`      STR      r0,[r5,#4]
        0x08000d52:    e7e8        ..      B        0x8000d26 ; dc_step + 122
        0x08000d54:    68a0        .h      LDR      r0,[r4,#8]
        0x08000d56:    2804        .(      CMP      r0,#4
        0x08000d58:    d1e5        ..      BNE      0x8000d26 ; dc_step + 122
        0x08000d5a:    672e        .g      STR      r6,[r5,#0x70]
        0x08000d5c:    66ae        .f      STR      r6,[r5,#0x68]
        0x08000d5e:    666e        nf      STR      r6,[r5,#0x64]
        0x08000d60:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000d64:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000d66:    e7de        ..      B        0x8000d26 ; dc_step + 122
        0x08000d68:    2005        .       MOVS     r0,#5
        0x08000d6a:    e02f        /.      B        0x8000dcc ; dc_step + 288
        0x08000d6c:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000d6e:    1c40        @.      ADDS     r0,r0,#1
        0x08000d70:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000d72:    28c8        .(      CMP      r0,#0xc8
        0x08000d74:    dd01        ..      BLE      0x8000d7a ; dc_step + 206
        0x08000d76:    606e        n`      STR      r6,[r5,#4]
        0x08000d78:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000d7a:    e8bd87f0    ....    POP      {r4-r10,pc}
        0x08000d7e:    6828        (h      LDR      r0,[r5,#0]
        0x08000d80:    b920         .      CBNZ     r0,0x8000d8c ; dc_step + 224
        0x08000d82:    68a0        .h      LDR      r0,[r4,#8]
        0x08000d84:    2803        .(      CMP      r0,#3
        0x08000d86:    d001        ..      BEQ      0x8000d8c ; dc_step + 224
        0x08000d88:    2002        .       MOVS     r0,#2
        0x08000d8a:    e01f        ..      B        0x8000dcc ; dc_step + 288
        0x08000d8c:    68b8        .h      LDR      r0,[r7,#8]
        0x08000d8e:    b1a8        ..      CBZ      r0,0x8000dbc ; dc_step + 272
        0x08000d90:    2101        .!      MOVS     r1,#1
        0x08000d92:    f8c91028    ..(.    STR      r1,[r9,#0x28]
        0x08000d96:    6828        (h      LDR      r0,[r5,#0]
        0x08000d98:    b108        ..      CBZ      r0,0x8000d9e ; dc_step + 242
        0x08000d9a:    2003        .       MOVS     r0,#3
        0x08000d9c:    e000        ..      B        0x8000da0 ; dc_step + 244
        0x08000d9e:    2004        .       MOVS     r0,#4
        0x08000da0:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000da2:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000da4:    612e        .a      STR      r6,[r5,#0x10]
        0x08000da6:    64ee        .d      STR      r6,[r5,#0x4c]
        0x08000da8:    616e        na      STR      r6,[r5,#0x14]
        0x08000daa:    6068        h`      STR      r0,[r5,#4]
        0x08000dac:    2000        .       MOVS     r0,#0
        0x08000dae:    eb050180    ....    ADD      r1,r5,r0,LSL #2
        0x08000db2:    1c40        @.      ADDS     r0,r0,#1
        0x08000db4:    620e        .b      STR      r6,[r1,#0x20]
        0x08000db6:    280a        .(      CMP      r0,#0xa
        0x08000db8:    dbf9        ..      BLT      0x8000dae ; dc_step + 258
        0x08000dba:    e7de        ..      B        0x8000d7a ; dc_step + 206
        0x08000dbc:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000dbe:    f64e2160    N.`!    MOV      r1,#0xea60
        0x08000dc2:    1c40        @.      ADDS     r0,r0,#1
        0x08000dc4:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000dc6:    4288        .B      CMP      r0,r1
        0x08000dc8:    dd04        ..      BLE      0x8000dd4 ; dc_step + 296
        0x08000dca:    2004        .       MOVS     r0,#4
        0x08000dcc:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000dd0:    f7ffbd7c    ..|.    B.W      dc_lock ; 0x80008cc
        0x08000dd4:    f06f0081    o...    MVN      r0,#0x81
        0x08000dd8:    61a8        .a      STR      r0,[r5,#0x18]
        0x08000dda:    e7ce        ..      B        0x8000d7a ; dc_step + 206
        0x08000ddc:    6a38        8j      LDR      r0,[r7,#0x20]
        0x08000dde:    b148        H.      CBZ      r0,0x8000df4 ; dc_step + 328
        0x08000de0:    68a0        .h      LDR      r0,[r4,#8]
        0x08000de2:    2804        .(      CMP      r0,#4
        0x08000de4:    d106        ..      BNE      0x8000df4 ; dc_step + 328
        0x08000de6:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000dea:    07c0        ..      LSLS     r0,r0,#31
        0x08000dec:    d002        ..      BEQ      0x8000df4 ; dc_step + 328
        0x08000dee:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000df2:    e7c2        ..      B        0x8000d7a ; dc_step + 206
        0x08000df4:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000df6:    f64e217e    N.~!    MOV      r1,#0xea7e
        0x08000dfa:    1c40        @.      ADDS     r0,r0,#1
        0x08000dfc:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000dfe:    4288        .B      CMP      r0,r1
        0x08000e00:    dce3        ..      BGT      0x8000dca ; dc_step + 286
        0x08000e02:    e7ba        ..      B        0x8000d7a ; dc_step + 206
        0x08000e04:    6829        )h      LDR      r1,[r5,#0]
        0x08000e06:    2900        .)      CMP      r1,#0
        0x08000e08:    d1be        ..      BNE      0x8000d88 ; dc_step + 220
        0x08000e0a:    2803        .(      CMP      r0,#3
        0x08000e0c:    d1bc        ..      BNE      0x8000d88 ; dc_step + 220
        0x08000e0e:    e7b4        ..      B        0x8000d7a ; dc_step + 206
        0x08000e10:    6868        hh      LDR      r0,[r5,#4]
        0x08000e12:    2805        .(      CMP      r0,#5
        0x08000e14:    d1b1        ..      BNE      0x8000d7a ; dc_step + 206
        0x08000e16:    4638        8F      MOV      r0,r7
        0x08000e18:    f7fffd44    ..D.    BL       dc_gripped ; 0x80008a4
        0x08000e1c:    2800        .(      CMP      r0,#0
        0x08000e1e:    d0a3        ..      BEQ      0x8000d68 ; dc_step + 188
        0x08000e20:    4638        8F      MOV      r0,r7
        0x08000e22:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000e26:    f7ffbd6b    ..k.    B.W      dc_motion ; 0x8000900
    $d
        0x08000e2a:    0000        ..      DCW    0
        0x08000e2c:    200000ec    ...     DCD    536871148
    $t
    i.dc_still
    dc_still
        0x08000e30:    4804        .H      LDR      r0,[pc,#16] ; [0x8000e44] = 0x200000ec
        0x08000e32:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000e34:    291e        .)      CMP      r1,#0x1e
        0x08000e36:    db01        ..      BLT      0x8000e3c ; dc_still + 12
        0x08000e38:    6980        .i      LDR      r0,[r0,#0x18]
        0x08000e3a:    b108        ..      CBZ      r0,0x8000e40 ; dc_still + 16
        0x08000e3c:    2000        .       MOVS     r0,#0
        0x08000e3e:    4770        pG      BX       lr
        0x08000e40:    2001        .       MOVS     r0,#1
        0x08000e42:    4770        pG      BX       lr
    $d
        0x08000e44:    200000ec    ...     DCD    536871148
    $t
    i.debounce
    debounce
        0x08000e48:    b510        ..      PUSH     {r4,lr}
        0x08000e4a:    6814        .h      LDR      r4,[r2,#0]
        0x08000e4c:    4284        .B      CMP      r4,r0
        0x08000e4e:    d003        ..      BEQ      0x8000e58 ; debounce + 16
        0x08000e50:    6010        .`      STR      r0,[r2,#0]
        0x08000e52:    2001        .       MOVS     r0,#1
        0x08000e54:    6018        .`      STR      r0,[r3,#0]
        0x08000e56:    e007        ..      B        0x8000e68 ; debounce + 32
        0x08000e58:    681a        .h      LDR      r2,[r3,#0]
        0x08000e5a:    2a0c        .*      CMP      r2,#0xc
        0x08000e5c:    d204        ..      BCS      0x8000e68 ; debounce + 32
        0x08000e5e:    1c52        R.      ADDS     r2,r2,#1
        0x08000e60:    601a        .`      STR      r2,[r3,#0]
        0x08000e62:    2a0c        .*      CMP      r2,#0xc
        0x08000e64:    d100        ..      BNE      0x8000e68 ; debounce + 32
        0x08000e66:    6008        .`      STR      r0,[r1,#0]
        0x08000e68:    6808        .h      LDR      r0,[r1,#0]
        0x08000e6a:    bd10        ..      POP      {r4,pc}
    i.encoder
    encoder
        0x08000e6c:    490d        .I      LDR      r1,[pc,#52] ; [0x8000ea4] = 0x40013c14
        0x08000e6e:    f44f7040    O.@p    MOV      r0,#0x300
        0x08000e72:    6008        .`      STR      r0,[r1,#0]
        0x08000e74:    4a0c        .J      LDR      r2,[pc,#48] ; [0x8000ea8] = 0x20000000
        0x08000e76:    6dd0        .m      LDR      r0,[r2,#0x5c]
        0x08000e78:    2800        .(      CMP      r0,#0
        0x08000e7a:    d012        ..      BEQ      0x8000ea2 ; encoder + 54
        0x08000e7c:    480b        .H      LDR      r0,[pc,#44] ; [0x8000eac] = 0x40020000
        0x08000e7e:    6900        .i      LDR      r0,[r0,#0x10]
        0x08000e80:    6bd1        .k      LDR      r1,[r2,#0x3c]
        0x08000e82:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x08000e86:    ea810300    ....    EOR      r3,r1,r0
        0x08000e8a:    2b03        .+      CMP      r3,#3
        0x08000e8c:    d101        ..      BNE      0x8000e92 ; encoder + 38
        0x08000e8e:    2301        .#      MOVS     r3,#1
        0x08000e90:    6413        .d      STR      r3,[r2,#0x40]
        0x08000e92:    4b07        .K      LDR      r3,[pc,#28] ; [0x8000eb0] = 0x80015f0
        0x08000e94:    eb000181    ....    ADD      r1,r0,r1,LSL #2
        0x08000e98:    5659        YV      LDRSB    r1,[r3,r1]
        0x08000e9a:    6b93        .k      LDR      r3,[r2,#0x38]
        0x08000e9c:    4419        .D      ADD      r1,r1,r3
        0x08000e9e:    6391        .c      STR      r1,[r2,#0x38]
        0x08000ea0:    63d0        .c      STR      r0,[r2,#0x3c]
        0x08000ea2:    4770        pG      BX       lr
    $d
        0x08000ea4:    40013c14    .<.@    DCD    1073822740
        0x08000ea8:    20000000    ...     DCD    536870912
        0x08000eac:    40020000    ...@    DCD    1073872896
        0x08000eb0:    080015f0    ....    DCD    134223344
    $t
    i.host_irq
    host_irq
        0x08000eb4:    b570        p.      PUSH     {r4-r6,lr}
        0x08000eb6:    4818        .H      LDR      r0,[pc,#96] ; [0x8000f18] = 0x40004400
        0x08000eb8:    6800        .h      LDR      r0,[r0,#0]
        0x08000eba:    4c18        .L      LDR      r4,[pc,#96] ; [0x8000f1c] = 0x40004404
        0x08000ebc:    4a18        .J      LDR      r2,[pc,#96] ; [0x8000f20] = 0x20000000
        0x08000ebe:    f0100f2f    ../.    TST      r0,#0x2f
        0x08000ec2:    d012        ..      BEQ      0x8000eea ; host_irq + 54
        0x08000ec4:    6823        #h      LDR      r3,[r4,#0]
        0x08000ec6:    6d11        .m      LDR      r1,[r2,#0x50]
        0x08000ec8:    1c49        I.      ADDS     r1,r1,#1
        0x08000eca:    f001017f    ....    AND      r1,r1,#0x7f
        0x08000ece:    0705        ..      LSLS     r5,r0,#28
        0x08000ed0:    d102        ..      BNE      0x8000ed8 ; host_irq + 36
        0x08000ed2:    6cd5        .l      LDR      r5,[r2,#0x4c]
        0x08000ed4:    42a9        .B      CMP      r1,r5
        0x08000ed6:    d102        ..      BNE      0x8000ede ; host_irq + 42
        0x08000ed8:    2101        .!      MOVS     r1,#1
        0x08000eda:    6551        Qe      STR      r1,[r2,#0x54]
        0x08000edc:    e005        ..      B        0x8000eea ; host_irq + 54
        0x08000ede:    0685        ..      LSLS     r5,r0,#26
        0x08000ee0:    d503        ..      BPL      0x8000eea ; host_irq + 54
        0x08000ee2:    4d10        .M      LDR      r5,[pc,#64] ; [0x8000f24] = 0x20000220
        0x08000ee4:    6d16        .m      LDR      r6,[r2,#0x50]
        0x08000ee6:    55ab        .U      STRB     r3,[r5,r6]
        0x08000ee8:    6511        .e      STR      r1,[r2,#0x50]
        0x08000eea:    0600        ..      LSLS     r0,r0,#24
        0x08000eec:    d50b        ..      BPL      0x8000f06 ; host_irq + 82
        0x08000eee:    6e10        .n      LDR      r0,[r2,#0x60]
        0x08000ef0:    6e51        Qn      LDR      r1,[r2,#0x64]
        0x08000ef2:    4288        .B      CMP      r0,r1
        0x08000ef4:    d008        ..      BEQ      0x8000f08 ; host_irq + 84
        0x08000ef6:    480c        .H      LDR      r0,[pc,#48] ; [0x8000f28] = 0x2000032c
        0x08000ef8:    6e11        .n      LDR      r1,[r2,#0x60]
        0x08000efa:    5c40        @\      LDRB     r0,[r0,r1]
        0x08000efc:    6020         `      STR      r0,[r4,#0]
        0x08000efe:    6e10        .n      LDR      r0,[r2,#0x60]
        0x08000f00:    1c40        @.      ADDS     r0,r0,#1
        0x08000f02:    b2c0        ..      UXTB     r0,r0
        0x08000f04:    6610        .f      STR      r0,[r2,#0x60]
        0x08000f06:    bd70        p.      POP      {r4-r6,pc}
        0x08000f08:    4804        .H      LDR      r0,[pc,#16] ; [0x8000f1c] = 0x40004404
        0x08000f0a:    3008        .0      ADDS     r0,r0,#8
        0x08000f0c:    6801        .h      LDR      r1,[r0,#0]
        0x08000f0e:    f0210180    !...    BIC      r1,r1,#0x80
        0x08000f12:    6001        .`      STR      r1,[r0,#0]
        0x08000f14:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x08000f16:    0000        ..      DCW    0
        0x08000f18:    40004400    .D.@    DCD    1073759232
        0x08000f1c:    40004404    .D.@    DCD    1073759236
        0x08000f20:    20000000    ...     DCD    536870912
        0x08000f24:    20000220     ..     DCD    536871456
        0x08000f28:    2000032c    ,..     DCD    536871724
    $t
    i.init_control
    init_control
        0x08000f2c:    4a06        .J      LDR      r2,[pc,#24] ; [0x8000f48] = 0x200000ec
        0x08000f2e:    2100        .!      MOVS     r1,#0
        0x08000f30:    460b        .F      MOV      r3,r1
        0x08000f32:    5453        ST      STRB     r3,[r2,r1]
        0x08000f34:    1c49        I.      ADDS     r1,r1,#1
        0x08000f36:    29b4        .)      CMP      r1,#0xb4
        0x08000f38:    d3fb        ..      BCC      0x8000f32 ; init_control + 6
        0x08000f3a:    4903        .I      LDR      r1,[pc,#12] ; [0x8000f48] = 0x200000ec
        0x08000f3c:    2208        ."      MOVS     r2,#8
        0x08000f3e:    6008        .`      STR      r0,[r1,#0]
        0x08000f40:    658a        .e      STR      r2,[r1,#0x58]
        0x08000f42:    6788        .g      STR      r0,[r1,#0x78]
        0x08000f44:    4770        pG      BX       lr
    $d
        0x08000f46:    0000        ..      DCW    0
        0x08000f48:    200000ec    ...     DCD    536871148
    $t
    i.line
    line
        0x08000f4c:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08000f4e:    4923        #I      LDR      r1,[pc,#140] ; [0x8000fdc] = 0x20000000
        0x08000f50:    6d4b        Km      LDR      r3,[r1,#0x54]
        0x08000f52:    2200        ."      MOVS     r2,#0
        0x08000f54:    2501        .%      MOVS     r5,#1
        0x08000f56:    b93b        ;.      CBNZ     r3,0x8000f68 ; line + 28
        0x08000f58:    688b        .h      LDR      r3,[r1,#8]
        0x08000f5a:    b13b        ;.      CBZ      r3,0x8000f6c ; line + 32
        0x08000f5c:    690b        .i      LDR      r3,[r1,#0x10]
        0x08000f5e:    f2427410    B..t    MOV      r4,#0x2710
        0x08000f62:    1ac3        ..      SUBS     r3,r0,r3
        0x08000f64:    42a3        .B      CMP      r3,r4
        0x08000f66:    d901        ..      BLS      0x8000f6c ; line + 32
        0x08000f68:    60cd        .`      STR      r5,[r1,#0xc]
        0x08000f6a:    654a        Je      STR      r2,[r1,#0x54]
        0x08000f6c:    4b1c        .K      LDR      r3,[pc,#112] ; [0x8000fe0] = 0x20000090
        0x08000f6e:    6ccc        .l      LDR      r4,[r1,#0x4c]
        0x08000f70:    6d0e        .m      LDR      r6,[r1,#0x50]
        0x08000f72:    42b4        .B      CMP      r4,r6
        0x08000f74:    d030        0.      BEQ      0x8000fd8 ; line + 140
        0x08000f76:    4c1b        .L      LDR      r4,[pc,#108] ; [0x8000fe4] = 0x20000220
        0x08000f78:    6cce        .l      LDR      r6,[r1,#0x4c]
        0x08000f7a:    5da4        .]      LDRB     r4,[r4,r6]
        0x08000f7c:    6cce        .l      LDR      r6,[r1,#0x4c]
        0x08000f7e:    1c76        v.      ADDS     r6,r6,#1
        0x08000f80:    f006067f    ....    AND      r6,r6,#0x7f
        0x08000f84:    64ce        .d      STR      r6,[r1,#0x4c]
        0x08000f86:    6108        .a      STR      r0,[r1,#0x10]
        0x08000f88:    2c0d        .,      CMP      r4,#0xd
        0x08000f8a:    d00b        ..      BEQ      0x8000fa4 ; line + 88
        0x08000f8c:    2c0a        .,      CMP      r4,#0xa
        0x08000f8e:    d009        ..      BEQ      0x8000fa4 ; line + 88
        0x08000f90:    f1a40620    .. .    SUB      r6,r4,#0x20
        0x08000f94:    4637        7F      MOV      r7,r6
        0x08000f96:    2e5f        _.      CMP      r6,#0x5f
        0x08000f98:    d202        ..      BCS      0x8000fa0 ; line + 84
        0x08000f9a:    688e        .h      LDR      r6,[r1,#8]
        0x08000f9c:    2e47        G.      CMP      r6,#0x47
        0x08000f9e:    d311        ..      BCC      0x8000fc4 ; line + 120
        0x08000fa0:    60cd        .`      STR      r5,[r1,#0xc]
        0x08000fa2:    e7e4        ..      B        0x8000f6e ; line + 34
        0x08000fa4:    688c        .h      LDR      r4,[r1,#8]
        0x08000fa6:    551a        .U      STRB     r2,[r3,r4]
        0x08000fa8:    608a        .`      STR      r2,[r1,#8]
        0x08000faa:    68cc        .h      LDR      r4,[r1,#0xc]
        0x08000fac:    b944        D.      CBNZ     r4,0x8000fc0 ; line + 116
        0x08000fae:    781c        .x      LDRB     r4,[r3,#0]
        0x08000fb0:    b134        4.      CBZ      r4,0x8000fc0 ; line + 116
        0x08000fb2:    6e88        .n      LDR      r0,[r1,#0x68]
        0x08000fb4:    1c40        @.      ADDS     r0,r0,#1
        0x08000fb6:    6688        .f      STR      r0,[r1,#0x68]
        0x08000fb8:    b2e0        ..      UXTB     r0,r4
        0x08000fba:    66c8        .f      STR      r0,[r1,#0x6c]
        0x08000fbc:    4808        .H      LDR      r0,[pc,#32] ; [0x8000fe0] = 0x20000090
        0x08000fbe:    bdf0        ..      POP      {r4-r7,pc}
        0x08000fc0:    60ca        .`      STR      r2,[r1,#0xc]
        0x08000fc2:    e7d4        ..      B        0x8000f6e ; line + 34
        0x08000fc4:    f1a40c61    ..a.    SUB      r12,r4,#0x61
        0x08000fc8:    f1bc0f19    ....    CMP      r12,#0x19
        0x08000fcc:    d800        ..      BHI      0x8000fd0 ; line + 132
        0x08000fce:    463c        <F      MOV      r4,r7
        0x08000fd0:    559c        .U      STRB     r4,[r3,r6]
        0x08000fd2:    1c76        v.      ADDS     r6,r6,#1
        0x08000fd4:    608e        .`      STR      r6,[r1,#8]
        0x08000fd6:    e7ca        ..      B        0x8000f6e ; line + 34
        0x08000fd8:    2000        .       MOVS     r0,#0
        0x08000fda:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x08000fdc:    20000000    ...     DCD    536870912
        0x08000fe0:    20000090    ...     DCD    536871056
        0x08000fe4:    20000220     ..     DCD    536871456
    $t
    i.link_irq
    link_irq
        0x08000fe8:    b570        p.      PUSH     {r4-r6,lr}
        0x08000fea:    4b14        .K      LDR      r3,[pc,#80] ; [0x800103c] = 0x40011000
        0x08000fec:    6818        .h      LDR      r0,[r3,#0]
        0x08000fee:    4a14        .J      LDR      r2,[pc,#80] ; [0x8001040] = 0x20000000
        0x08000ff0:    f0100f2f    ../.    TST      r0,#0x2f
        0x08000ff4:    d00d        ..      BEQ      0x8001012 ; link_irq + 42
        0x08000ff6:    685c        \h      LDR      r4,[r3,#4]
        0x08000ff8:    6c91        .l      LDR      r1,[r2,#0x48]
        0x08000ffa:    1c49        I.      ADDS     r1,r1,#1
        0x08000ffc:    f001017f    ....    AND      r1,r1,#0x7f
        0x08001000:    0705        ..      LSLS     r5,r0,#28
        0x08001002:    d106        ..      BNE      0x8001012 ; link_irq + 42
        0x08001004:    6c55        Ul      LDR      r5,[r2,#0x44]
        0x08001006:    42a9        .B      CMP      r1,r5
        0x08001008:    d003        ..      BEQ      0x8001012 ; link_irq + 42
        0x0800100a:    4d0e        .M      LDR      r5,[pc,#56] ; [0x8001044] = 0x200001a0
        0x0800100c:    6c96        .l      LDR      r6,[r2,#0x48]
        0x0800100e:    55ac        .U      STRB     r4,[r5,r6]
        0x08001010:    6491        .d      STR      r1,[r2,#0x48]
        0x08001012:    0600        ..      LSLS     r0,r0,#24
        0x08001014:    d510        ..      BPL      0x8001038 ; link_irq + 80
        0x08001016:    6850        Ph      LDR      r0,[r2,#4]
        0x08001018:    2814        .(      CMP      r0,#0x14
        0x0800101a:    d20d        ..      BCS      0x8001038 ; link_irq + 80
        0x0800101c:    6850        Ph      LDR      r0,[r2,#4]
        0x0800101e:    490a        .I      LDR      r1,[pc,#40] ; [0x8001048] = 0x200002a0
        0x08001020:    4401        .D      ADD      r1,r1,r0
        0x08001022:    1c40        @.      ADDS     r0,r0,#1
        0x08001024:    6050        P`      STR      r0,[r2,#4]
        0x08001026:    7808        .x      LDRB     r0,[r1,#0]
        0x08001028:    6058        X`      STR      r0,[r3,#4]
        0x0800102a:    6850        Ph      LDR      r0,[r2,#4]
        0x0800102c:    2814        .(      CMP      r0,#0x14
        0x0800102e:    d103        ..      BNE      0x8001038 ; link_irq + 80
        0x08001030:    68d8        .h      LDR      r0,[r3,#0xc]
        0x08001032:    f0200080     ...    BIC      r0,r0,#0x80
        0x08001036:    60d8        .`      STR      r0,[r3,#0xc]
        0x08001038:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x0800103a:    0000        ..      DCW    0
        0x0800103c:    40011000    ...@    DCD    1073811456
        0x08001040:    20000000    ...     DCD    536870912
        0x08001044:    200001a0    ...     DCD    536871328
        0x08001048:    200002a0    ...     DCD    536871584
    $t
    i.main
    main
        0x0800104c:    4c0d        .L      LDR      r4,[pc,#52] ; [0x8001084] = 0x20000080
        0x0800104e:    6822        "h      LDR      r2,[r4,#0]
        0x08001050:    6863        ch      LDR      r3,[r4,#4]
        0x08001052:    f1a40180    ....    SUB      r1,r4,#0x80
        0x08001056:    6f88        .o      LDR      r0,[r1,#0x78]
        0x08001058:    6fc9        .o      LDR      r1,[r1,#0x7c]
        0x0800105a:    f7fff8b1    ....    BL       __aeabi_uldivmod ; 0x80001c0
        0x0800105e:    60a0        .`      STR      r0,[r4,#8]
        0x08001060:    60e1        .`      STR      r1,[r4,#0xc]
        0x08001062:    68a1        .h      LDR      r1,[r4,#8]
        0x08001064:    68e0        .h      LDR      r0,[r4,#0xc]
        0x08001066:    f2406282    @..b    MOV      r2,#0x682
        0x0800106a:    4051        Q@      EORS     r1,r1,r2
        0x0800106c:    4301        .C      ORRS     r1,r1,r0
        0x0800106e:    d001        ..      BEQ      0x8001074 ; main + 40
        0x08001070:    bf30        0.      WFI      
        0x08001072:    e7fd        ..      B        0x8001070 ; main + 36
        0x08001074:    f000f868    ..h.    BL       node_init ; 0x8001148
        0x08001078:    f000f806    ....    BL       node_banner ; 0x8001088
        0x0800107c:    f000f832    ..2.    BL       node_foreground ; 0x80010e4
        0x08001080:    e7fc        ..      B        0x800107c ; main + 48
    $d
        0x08001082:    0000        ..      DCW    0
        0x08001084:    20000080    ...     DCD    536871040
    $t
    i.node_banner
    node_banner
        0x08001088:    a001        ..      ADR      r0,{pc}+8 ; 0x8001090
        0x0800108a:    f000b80b    ....    B.W      node_console ; 0x80010a4
    $d
        0x0800108e:    0000        ..      DCW    0
        0x08001090:    56414c53    SLAV    DCD    1447119955
        0x08001094:    45522045    E RE    DCD    1163010117
        0x08001098:    20594441    ADY     DCD    542721089
        0x0800109c:    54524155    UART    DCD    1414676821
        0x080010a0:    00000a0d    ....    DCD    2573
    $t
    i.node_console
    node_console
        0x080010a4:    b510        ..      PUSH     {r4,lr}
        0x080010a6:    4c0c        .L      LDR      r4,[pc,#48] ; [0x80010d8] = 0x20000000
        0x080010a8:    6e61        an      LDR      r1,[r4,#0x64]
        0x080010aa:    4b0c        .K      LDR      r3,[pc,#48] ; [0x80010dc] = 0x2000032c
        0x080010ac:    e008        ..      B        0x80010c0 ; node_console + 28
        0x080010ae:    545a        ZT      STRB     r2,[r3,r1]
        0x080010b0:    1c49        I.      ADDS     r1,r1,#1
        0x080010b2:    6e22        "n      LDR      r2,[r4,#0x60]
        0x080010b4:    b2c9        ..      UXTB     r1,r1
        0x080010b6:    1c40        @.      ADDS     r0,r0,#1
        0x080010b8:    4291        .B      CMP      r1,r2
        0x080010ba:    d101        ..      BNE      0x80010c0 ; node_console + 28
        0x080010bc:    2000        .       MOVS     r0,#0
        0x080010be:    bd10        ..      POP      {r4,pc}
        0x080010c0:    7802        .x      LDRB     r2,[r0,#0]
        0x080010c2:    2a00        .*      CMP      r2,#0
        0x080010c4:    d1f3        ..      BNE      0x80010ae ; node_console + 10
        0x080010c6:    6661        af      STR      r1,[r4,#0x64]
        0x080010c8:    4805        .H      LDR      r0,[pc,#20] ; [0x80010e0] = 0x4000440c
        0x080010ca:    6801        .h      LDR      r1,[r0,#0]
        0x080010cc:    f0410180    A...    ORR      r1,r1,#0x80
        0x080010d0:    6001        .`      STR      r1,[r0,#0]
        0x080010d2:    2001        .       MOVS     r0,#1
        0x080010d4:    bd10        ..      POP      {r4,pc}
    $d
        0x080010d6:    0000        ..      DCW    0
        0x080010d8:    20000000    ...     DCD    536870912
        0x080010dc:    2000032c    ,..     DCD    536871724
        0x080010e0:    4000440c    .D.@    DCD    1073759244
    $t
    i.node_foreground
    node_foreground
        0x080010e4:    b53f        ?.      PUSH     {r0-r5,lr}
        0x080010e6:    4c0e        .L      LDR      r4,[pc,#56] ; [0x8001120] = 0x20000000
        0x080010e8:    6b60        `k      LDR      r0,[r4,#0x34]
        0x080010ea:    b9b8        ..      CBNZ     r0,0x800111c ; node_foreground + 56
        0x080010ec:    6f20         o      LDR      r0,[r4,#0x70]
        0x080010ee:    b1a8        ..      CBZ      r0,0x800111c ; node_foreground + 56
        0x080010f0:    a00c        ..      ADR      r0,{pc}+0x34 ; 0x8001124
        0x080010f2:    c80f        ..      LDM      r0,{r0-r3}
        0x080010f4:    e88d000f    ....    STM      sp,{r0-r3}
        0x080010f8:    6f21        !o      LDR      r1,[r4,#0x70]
        0x080010fa:    2000        .       MOVS     r0,#0
        0x080010fc:    466a        jF      MOV      r2,sp
        0x080010fe:    f001030f    ....    AND      r3,r1,#0xf
        0x08001102:    a50c        ..      ADR      r5,{pc}+0x32 ; 0x8001134
        0x08001104:    0909        ..      LSRS     r1,r1,#4
        0x08001106:    5ceb        .\      LDRB     r3,[r5,r3]
        0x08001108:    f1c0050b    ....    RSB      r5,r0,#0xb
        0x0800110c:    1c40        @.      ADDS     r0,r0,#1
        0x0800110e:    5553        SU      STRB     r3,[r2,r5]
        0x08001110:    2808        .(      CMP      r0,#8
        0x08001112:    d3f4        ..      BCC      0x80010fe ; node_foreground + 26
        0x08001114:    4610        .F      MOV      r0,r2
        0x08001116:    f7ffffc5    ....    BL       node_console ; 0x80010a4
        0x0800111a:    6360        `c      STR      r0,[r4,#0x34]
        0x0800111c:    bf30        0.      WFI      
        0x0800111e:    bd3f        ?.      POP      {r0-r5,pc}
    $d
        0x08001120:    20000000    ...     DCD    536870912
        0x08001124:    20435040    @PC     DCD    541282368
        0x08001128:    30303030    0000    DCD    808464432
        0x0800112c:    30303030    0000    DCD    808464432
        0x08001130:    00000a0d    ....    DCD    2573
        0x08001134:    33323130    0123    DCD    858927408
        0x08001138:    37363534    4567    DCD    926299444
        0x0800113c:    42413938    89AB    DCD    1111570744
        0x08001140:    46454443    CDEF    DCD    1178944579
        0x08001144:    00000000    ....    DCD    0
    $t
    i.node_init
    node_init
        0x08001148:    b5f0        ..      PUSH     {r4-r7,lr}
        0x0800114a:    4837        7H      LDR      r0,[pc,#220] ; [0x8001228] = 0x40023830
        0x0800114c:    6801        .h      LDR      r1,[r0,#0]
        0x0800114e:    f0410103    A...    ORR      r1,r1,#3
        0x08001152:    6001        .`      STR      r1,[r0,#0]
        0x08001154:    4834        4H      LDR      r0,[pc,#208] ; [0x8001228] = 0x40023830
        0x08001156:    3010        .0      ADDS     r0,r0,#0x10
        0x08001158:    6801        .h      LDR      r1,[r0,#0]
        0x0800115a:    f0411102    A...    ORR      r1,r1,#0x20002
        0x0800115e:    6001        .`      STR      r1,[r0,#0]
        0x08001160:    1d00        ..      ADDS     r0,r0,#4
        0x08001162:    6801        .h      LDR      r1,[r0,#0]
        0x08001164:    f2440210    D...    MOV      r2,#0x4010
        0x08001168:    4311        .C      ORRS     r1,r1,r2
        0x0800116a:    6001        .`      STR      r1,[r0,#0]
        0x0800116c:    6800        .h      LDR      r0,[r0,#0]
        0x0800116e:    4930        0I      LDR      r1,[pc,#192] ; [0x8001230] = 0x40020000
        0x08001170:    482e        .H      LDR      r0,[pc,#184] ; [0x800122c] = 0x2007700
        0x08001172:    6208        .b      STR      r0,[r1,#0x20]
        0x08001174:    4a2f        /J      LDR      r2,[pc,#188] ; [0x8001234] = 0x40020420
        0x08001176:    0400        ..      LSLS     r0,r0,#16
        0x08001178:    6010        .`      STR      r0,[r2,#0]
        0x0800117a:    2500        .%      MOVS     r5,#0
        0x0800117c:    60cd        .`      STR      r5,[r1,#0xc]
        0x0800117e:    482d        -H      LDR      r0,[pc,#180] ; [0x8001234] = 0x40020420
        0x08001180:    3814        .8      SUBS     r0,r0,#0x14
        0x08001182:    6005        .`      STR      r5,[r0,#0]
        0x08001184:    482c        ,H      LDR      r0,[pc,#176] ; [0x8001238] = 0x400020a1
        0x08001186:    6008        .`      STR      r0,[r1,#0]
        0x08001188:    4a2a        *J      LDR      r2,[pc,#168] ; [0x8001234] = 0x40020420
        0x0800118a:    482c        ,H      LDR      r0,[pc,#176] ; [0x800123c] = 0x14a005
        0x0800118c:    3a20         :      SUBS     r2,r2,#0x20
        0x0800118e:    6010        .`      STR      r0,[r2,#0]
        0x08001190:    4a2b        +J      LDR      r2,[pc,#172] ; [0x8001240] = 0x40000428
        0x08001192:    200f        .       MOVS     r0,#0xf
        0x08001194:    6010        .`      STR      r0,[r2,#0]
        0x08001196:    1d12        ..      ADDS     r2,r2,#4
        0x08001198:    f24030e7    @..0    MOV      r0,#0x3e7
        0x0800119c:    6010        .`      STR      r0,[r2,#0]
        0x0800119e:    4a28        (J      LDR      r2,[pc,#160] ; [0x8001240] = 0x40000428
        0x080011a0:    1c40        @.      ADDS     r0,r0,#1
        0x080011a2:    320c        .2      ADDS     r2,r2,#0xc
        0x080011a4:    6010        .`      STR      r0,[r2,#0]
        0x080011a6:    4a26        &J      LDR      r2,[pc,#152] ; [0x8001240] = 0x40000428
        0x080011a8:    2068        h       MOVS     r0,#0x68
        0x080011aa:    3a10        .:      SUBS     r2,r2,#0x10
        0x080011ac:    6010        .`      STR      r0,[r2,#0]
        0x080011ae:    2601        .&      MOVS     r6,#1
        0x080011b0:    1f10        ..      SUBS     r0,r2,#4
        0x080011b2:    6006        .`      STR      r6,[r0,#0]
        0x080011b4:    4822        "H      LDR      r0,[pc,#136] ; [0x8001240] = 0x40000428
        0x080011b6:    3808        .8      SUBS     r0,r0,#8
        0x080011b8:    6006        .`      STR      r6,[r0,#0]
        0x080011ba:    4a21        !J      LDR      r2,[pc,#132] ; [0x8001240] = 0x40000428
        0x080011bc:    2081        .       MOVS     r0,#0x81
        0x080011be:    3a28        (:      SUBS     r2,r2,#0x28
        0x080011c0:    6010        .`      STR      r0,[r2,#0]
        0x080011c2:    4a20         J      LDR      r2,[pc,#128] ; [0x8001244] = 0x40011000
        0x080011c4:    208b        .       MOVS     r0,#0x8b
        0x080011c6:    6090        .`      STR      r0,[r2,#8]
        0x080011c8:    4b1f        .K      LDR      r3,[pc,#124] ; [0x8001248] = 0x40004408
        0x080011ca:    f2406083    @..`    MOV      r0,#0x683
        0x080011ce:    6018        .`      STR      r0,[r3,#0]
        0x080011d0:    1d1b        ..      ADDS     r3,r3,#4
        0x080011d2:    f242002c    B.,.    MOV      r0,#0x202c
        0x080011d6:    6018        .`      STR      r0,[r3,#0]
        0x080011d8:    60d0        .`      STR      r0,[r2,#0xc]
        0x080011da:    6908        .i      LDR      r0,[r1,#0x10]
        0x080011dc:    4f1b        .O      LDR      r7,[pc,#108] ; [0x800124c] = 0x20000000
        0x080011de:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x080011e2:    491b        .I      LDR      r1,[pc,#108] ; [0x8001250] = 0x40013c0c
        0x080011e4:    63f8        .c      STR      r0,[r7,#0x3c]
        0x080011e6:    f44f7040    O.@p    MOV      r0,#0x300
        0x080011ea:    6008        .`      STR      r0,[r1,#0]
        0x080011ec:    1f09        ..      SUBS     r1,r1,#4
        0x080011ee:    6008        .`      STR      r0,[r1,#0]
        0x080011f0:    4917        .I      LDR      r1,[pc,#92] ; [0x8001250] = 0x40013c0c
        0x080011f2:    3108        .1      ADDS     r1,r1,#8
        0x080011f4:    6008        .`      STR      r0,[r1,#0]
        0x080011f6:    4916        .I      LDR      r1,[pc,#88] ; [0x8001250] = 0x40013c0c
        0x080011f8:    390c        .9      SUBS     r1,r1,#0xc
        0x080011fa:    6008        .`      STR      r0,[r1,#0]
        0x080011fc:    f04f24e0    O..$    MOV      r4,#0xe000e000
        0x08001200:    05f0        ..      LSLS     r0,r6,#23
        0x08001202:    f8c40100    ....    STR      r0,[r4,#0x100]
        0x08001206:    2060        `       MOVS     r0,#0x60
        0x08001208:    f8c40104    ....    STR      r0,[r4,#0x104]
        0x0800120c:    2000        .       MOVS     r0,#0
        0x0800120e:    f7fffe8d    ....    BL       init_control ; 0x8000f2c
        0x08001212:    65fe        .e      STR      r6,[r7,#0x5c]
        0x08001214:    490f        .I      LDR      r1,[pc,#60] ; [0x8001254] = 0xe000ed20
        0x08001216:    04a0        ..      LSLS     r0,r4,#18
        0x08001218:    6008        .`      STR      r0,[r1,#0]
        0x0800121a:    f643607f    C..`    MOV      r0,#0x3e7f
        0x0800121e:    6160        `a      STR      r0,[r4,#0x14]
        0x08001220:    61a5        .a      STR      r5,[r4,#0x18]
        0x08001222:    2007        .       MOVS     r0,#7
        0x08001224:    6120         a      STR      r0,[r4,#0x10]
        0x08001226:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x08001228:    40023830    08.@    DCD    1073887280
        0x0800122c:    02007700    .w..    DCD    33584896
        0x08001230:    40020000    ...@    DCD    1073872896
        0x08001234:    40020420     ..@    DCD    1073873952
        0x08001238:    400020a1    . .@    DCD    1073750177
        0x0800123c:    0014a005    ....    DCD    1351685
        0x08001240:    40000428    (..@    DCD    1073742888
        0x08001244:    40011000    ...@    DCD    1073811456
        0x08001248:    40004408    .D.@    DCD    1073759240
        0x0800124c:    20000000    ...     DCD    536870912
        0x08001250:    40013c0c    .<.@    DCD    1073822732
        0x08001254:    e000ed20     ...    DCD    3758157088
    $t
    i.put
    put
        0x08001258:    4a02        .J      LDR      r2,[pc,#8] ; [0x8001264] = 0x200002a0
        0x0800125a:    5411        .T      STRB     r1,[r2,r0]
        0x0800125c:    4410        .D      ADD      r0,r0,r2
        0x0800125e:    0a09        ..      LSRS     r1,r1,#8
        0x08001260:    7041        Ap      STRB     r1,[r0,#1]
        0x08001262:    4770        pG      BX       lr
    $d
        0x08001264:    200002a0    ...     DCD    536871584
    $t
    i.receive
    receive
        0x08001268:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x0800126c:    4c41        AL      LDR      r4,[pc,#260] ; [0x8001374] = 0x200002d8
        0x0800126e:    2700        .'      MOVS     r7,#0
        0x08001270:    f1a40624    ..$.    SUB      r6,r4,#0x24
        0x08001274:    f64e2260    N.`"    MOV      r2,#0xea60
        0x08001278:    6237        7b      STR      r7,[r6,#0x20]
        0x0800127a:    69f0        .i      LDR      r0,[r6,#0x1c]
        0x0800127c:    493e        >I      LDR      r1,[pc,#248] ; [0x8001378] = 0x20000000
        0x0800127e:    f5a47500    ...u    SUB      r5,r4,#0x200
        0x08001282:    4290        .B      CMP      r0,r2
        0x08001284:    da01        ..      BGE      0x800128a ; receive + 34
        0x08001286:    1c40        @.      ADDS     r0,r0,#1
        0x08001288:    61f0        .a      STR      r0,[r6,#0x1c]
        0x0800128a:    4688        .F      MOV      r8,r1
        0x0800128c:    46c4        .F      MOV      r12,r8
        0x0800128e:    f8d80044    ..D.    LDR      r0,[r8,#0x44]
        0x08001292:    f8d81048    ..H.    LDR      r1,[r8,#0x48]
        0x08001296:    4288        .B      CMP      r0,r1
        0x08001298:    d069        i.      BEQ      0x800136e ; receive + 262
        0x0800129a:    4838        8H      LDR      r0,[pc,#224] ; [0x800137c] = 0x200001a0
        0x0800129c:    f8dc1044    ..D.    LDR      r1,[r12,#0x44]
        0x080012a0:    5c41        A\      LDRB     r1,[r0,r1]
        0x080012a2:    f8dc0044    ..D.    LDR      r0,[r12,#0x44]
        0x080012a6:    1c40        @.      ADDS     r0,r0,#1
        0x080012a8:    f000007f    ....    AND      r0,r0,#0x7f
        0x080012ac:    f8cc0044    ..D.    STR      r0,[r12,#0x44]
        0x080012b0:    f8dc0014    ....    LDR      r0,[r12,#0x14]
        0x080012b4:    b110        ..      CBZ      r0,0x80012bc ; receive + 84
        0x080012b6:    2801        .(      CMP      r0,#1
        0x080012b8:    d003        ..      BEQ      0x80012c2 ; receive + 90
        0x080012ba:    e00c        ..      B        0x80012d6 ; receive + 110
        0x080012bc:    29a5        .)      CMP      r1,#0xa5
        0x080012be:    d1e5        ..      BNE      0x800128c ; receive + 36
        0x080012c0:    e009        ..      B        0x80012d6 ; receive + 110
        0x080012c2:    295a        Z)      CMP      r1,#0x5a
        0x080012c4:    d007        ..      BEQ      0x80012d6 ; receive + 110
        0x080012c6:    29a5        .)      CMP      r1,#0xa5
        0x080012c8:    d003        ..      BEQ      0x80012d2 ; receive + 106
        0x080012ca:    2000        .       MOVS     r0,#0
        0x080012cc:    f8c80014    ....    STR      r0,[r8,#0x14]
        0x080012d0:    e7dc        ..      B        0x800128c ; receive + 36
        0x080012d2:    2001        .       MOVS     r0,#1
        0x080012d4:    e7fa        ..      B        0x80012cc ; receive + 100
        0x080012d6:    5429        )T      STRB     r1,[r5,r0]
        0x080012d8:    1c40        @.      ADDS     r0,r0,#1
        0x080012da:    f8cc0014    ....    STR      r0,[r12,#0x14]
        0x080012de:    2814        .(      CMP      r0,#0x14
        0x080012e0:    d3d4        ..      BCC      0x800128c ; receive + 36
        0x080012e2:    2200        ."      MOVS     r2,#0
        0x080012e4:    4610        .F      MOV      r0,r2
        0x080012e6:    f8cc7014    ...p    STR      r7,[r12,#0x14]
        0x080012ea:    5c2b        +\      LDRB     r3,[r5,r0]
        0x080012ec:    1c40        @.      ADDS     r0,r0,#1
        0x080012ee:    441a        .D      ADD      r2,r2,r3
        0x080012f0:    2812        .(      CMP      r0,#0x12
        0x080012f2:    d3fa        ..      BCC      0x80012ea ; receive + 130
        0x080012f4:    290a        .)      CMP      r1,#0xa
        0x080012f6:    d1c9        ..      BNE      0x800128c ; receive + 36
        0x080012f8:    78a8        .x      LDRB     r0,[r5,#2]
        0x080012fa:    2801        .(      CMP      r0,#1
        0x080012fc:    d1c6        ..      BNE      0x800128c ; receive + 36
        0x080012fe:    7ca9        .|      LDRB     r1,[r5,#0x12]
        0x08001300:    b2d0        ..      UXTB     r0,r2
        0x08001302:    4288        .B      CMP      r0,r1
        0x08001304:    d1c2        ..      BNE      0x800128c ; receive + 36
        0x08001306:    f8dc0018    ....    LDR      r0,[r12,#0x18]
        0x0800130a:    b158        X.      CBZ      r0,0x8001324 ; receive + 188
        0x0800130c:    78e8        .x      LDRB     r0,[r5,#3]
        0x0800130e:    f89c1000    ....    LDRB     r1,[r12,#0]
        0x08001312:    4288        .B      CMP      r0,r1
        0x08001314:    d0ba        ..      BEQ      0x800128c ; receive + 36
        0x08001316:    69f2        .i      LDR      r2,[r6,#0x1c]
        0x08001318:    2a1e        .*      CMP      r2,#0x1e
        0x0800131a:    da03        ..      BGE      0x8001324 ; receive + 188
        0x0800131c:    1a40        @.      SUBS     r0,r0,r1
        0x0800131e:    b2c0        ..      UXTB     r0,r0
        0x08001320:    287f        .(      CMP      r0,#0x7f
        0x08001322:    d8b3        ..      BHI      0x800128c ; receive + 36
        0x08001324:    78e8        .x      LDRB     r0,[r5,#3]
        0x08001326:    f88c0000    ....    STRB     r0,[r12,#0]
        0x0800132a:    2001        .       MOVS     r0,#1
        0x0800132c:    f8cc0018    ....    STR      r0,[r12,#0x18]
        0x08001330:    e9c67007    ...p    STRD     r7,r0,[r6,#0x1c]
        0x08001334:    1d28        (.      ADDS     r0,r5,#4
        0x08001336:    f000f949    ..I.    BL       word ; 0x80015cc
        0x0800133a:    6020         `      STR      r0,[r4,#0]
        0x0800133c:    1da8        ..      ADDS     r0,r5,#6
        0x0800133e:    f000f945    ..E.    BL       word ; 0x80015cc
        0x08001342:    6060        ``      STR      r0,[r4,#4]
        0x08001344:    480d        .H      LDR      r0,[pc,#52] ; [0x800137c] = 0x200001a0
        0x08001346:    38c0        .8      SUBS     r0,r0,#0xc0
        0x08001348:    f000f940    ..@.    BL       word ; 0x80015cc
        0x0800134c:    61a0        .a      STR      r0,[r4,#0x18]
        0x0800134e:    480b        .H      LDR      r0,[pc,#44] ; [0x800137c] = 0x200001a0
        0x08001350:    38be        .8      SUBS     r0,r0,#0xbe
        0x08001352:    f000f93b    ..;.    BL       word ; 0x80015cc
        0x08001356:    61e0        .a      STR      r0,[r4,#0x1c]
        0x08001358:    7b28        ({      LDRB     r0,[r5,#0xc]
        0x0800135a:    60a0        .`      STR      r0,[r4,#8]
        0x0800135c:    7b68        h{      LDRB     r0,[r5,#0xd]
        0x0800135e:    60e0        .`      STR      r0,[r4,#0xc]
        0x08001360:    7ba8        .{      LDRB     r0,[r5,#0xe]
        0x08001362:    6120         a      STR      r0,[r4,#0x10]
        0x08001364:    7be8        .{      LDRB     r0,[r5,#0xf]
        0x08001366:    6160        `a      STR      r0,[r4,#0x14]
        0x08001368:    7c28        (|      LDRB     r0,[r5,#0x10]
        0x0800136a:    6220         b      STR      r0,[r4,#0x20]
        0x0800136c:    e78e        ..      B        0x800128c ; receive + 36
        0x0800136e:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08001372:    0000        ..      DCW    0
        0x08001374:    200002d8    ...     DCD    536871640
        0x08001378:    20000000    ...     DCD    536870912
        0x0800137c:    200001a0    ...     DCD    536871328
    $t
    i.tick
    tick
        0x08001380:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x08001384:    4e5f        _N      LDR      r6,[pc,#380] ; [0x8001504] = 0x20000000
        0x08001386:    6df0        .m      LDR      r0,[r6,#0x5c]
        0x08001388:    2800        .(      CMP      r0,#0
        0x0800138a:    d06f        o.      BEQ      0x800146c ; tick + 236
        0x0800138c:    6db0        .m      LDR      r0,[r6,#0x58]
        0x0800138e:    07c0        ..      LSLS     r0,r0,#31
        0x08001390:    d002        ..      BEQ      0x8001398 ; tick + 24
        0x08001392:    f44f3080    O..0    MOV      r0,#0x10000
        0x08001396:    e000        ..      B        0x800139a ; tick + 26
        0x08001398:    2001        .       MOVS     r0,#1
        0x0800139a:    495b        [I      LDR      r1,[pc,#364] ; [0x8001508] = 0x40020000
        0x0800139c:    6188        .a      STR      r0,[r1,#0x18]
        0x0800139e:    6db0        .m      LDR      r0,[r6,#0x58]
        0x080013a0:    b908        ..      CBNZ     r0,0x80013a6 ; tick + 38
        0x080013a2:    4678        xF      MOV      r0,pc
        0x080013a4:    6730        0g      STR      r0,[r6,#0x70]
        0x080013a6:    f8d19010    ....    LDR      r9,[r1,#0x10]
        0x080013aa:    468a        .F      MOV      r10,r1
        0x080013ac:    4857        WH      LDR      r0,[pc,#348] ; [0x800150c] = 0x40020410
        0x080013ae:    6805        .h      LDR      r5,[r0,#0]
        0x080013b0:    6db0        .m      LDR      r0,[r6,#0x58]
        0x080013b2:    43ec        .C      MVNS     r4,r5
        0x080013b4:    1c40        @.      ADDS     r0,r0,#1
        0x080013b6:    65b0        .e      STR      r0,[r6,#0x58]
        0x080013b8:    f7ffff56    ..V.    BL       receive ; 0x8001268
        0x080013bc:    4b51        QK      LDR      r3,[pc,#324] ; [0x8001504] = 0x20000000
        0x080013be:    f4047090    ...p    AND      r0,r4,#0x120
        0x080013c2:    3324        $3      ADDS     r3,r3,#0x24
        0x080013c4:    1f1a        ..      SUBS     r2,r3,#4
        0x080013c6:    1f11        ..      SUBS     r1,r2,#4
        0x080013c8:    f7fffd3e    ..>.    BL       debounce ; 0x8000e48
        0x080013cc:    4f50        PO      LDR      r7,[pc,#320] ; [0x8001510] = 0x200002b4
        0x080013ce:    f04f0b00    O...    MOV      r11,#0
        0x080013d2:    4680        .F      MOV      r8,r0
        0x080013d4:    f8c7b000    ....    STR      r11,[r7,#0]
        0x080013d8:    6bb0        .k      LDR      r0,[r6,#0x38]
        0x080013da:    4b4a        JK      LDR      r3,[pc,#296] ; [0x8001504] = 0x20000000
        0x080013dc:    6078        x`      STR      r0,[r7,#4]
        0x080013de:    3330        03      ADDS     r3,r3,#0x30
        0x080013e0:    1f1a        ..      SUBS     r2,r3,#4
        0x080013e2:    1f11        ..      SUBS     r1,r2,#4
        0x080013e4:    f3c400c0    ....    UBFX     r0,r4,#3,#1
        0x080013e8:    f7fffd2e    ....    BL       debounce ; 0x8000e48
        0x080013ec:    60b8        .`      STR      r0,[r7,#8]
        0x080013ee:    6c32        2l      LDR      r2,[r6,#0x40]
        0x080013f0:    f3c41100    ....    UBFX     r1,r4,#4,#1
        0x080013f4:    4311        .C      ORRS     r1,r1,r2
        0x080013f6:    60f9        .`      STR      r1,[r7,#0xc]
        0x080013f8:    6db1        .m      LDR      r1,[r6,#0x58]
        0x080013fa:    290c        .)      CMP      r1,#0xc
        0x080013fc:    d103        ..      BNE      0x8001406 ; tick + 134
        0x080013fe:    b110        ..      CBZ      r0,0x8001406 ; tick + 134
        0x08001400:    2004        .       MOVS     r0,#4
        0x08001402:    f7fffa63    ..c.    BL       dc_lock ; 0x80008cc
        0x08001406:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x0800140a:    6138        8a      STR      r0,[r7,#0x10]
        0x0800140c:    f3c82000    ...     UBFX     r0,r8,#8,#1
        0x08001410:    6178        xa      STR      r0,[r7,#0x14]
        0x08001412:    f3c530c0    ...0    UBFX     r0,r5,#15,#1
        0x08001416:    61b8        .a      STR      r0,[r7,#0x18]
        0x08001418:    6db0        .m      LDR      r0,[r6,#0x58]
        0x0800141a:    f7fffd97    ....    BL       line ; 0x8000f4c
        0x0800141e:    493c        <I      LDR      r1,[pc,#240] ; [0x8001510] = 0x200002b4
        0x08001420:    4602        .F      MOV      r2,r0
        0x08001422:    3148        H1      ADDS     r1,r1,#0x48
        0x08001424:    483a        :H      LDR      r0,[pc,#232] ; [0x8001510] = 0x200002b4
        0x08001426:    f7feff7d    ..}.    BL       control ; 0x8000324
        0x0800142a:    4b39        9K      LDR      r3,[pc,#228] ; [0x8001510] = 0x200002b4
        0x0800142c:    3348        H3      ADDS     r3,r3,#0x48
        0x0800142e:    6a98        .j      LDR      r0,[r3,#0x28]
        0x08001430:    b138        8.      CBZ      r0,0x8001442 ; tick + 194
        0x08001432:    b672        r.      CPSID    i
        0x08001434:    6878        xh      LDR      r0,[r7,#4]
        0x08001436:    6bb1        .k      LDR      r1,[r6,#0x38]
        0x08001438:    1a08        ..      SUBS     r0,r1,r0
        0x0800143a:    63b0        .c      STR      r0,[r6,#0x38]
        0x0800143c:    b662        b.      CPSIE    i
        0x0800143e:    f8c7b004    ....    STR      r11,[r7,#4]
        0x08001442:    6ad9        .j      LDR      r1,[r3,#0x2c]
        0x08001444:    b109        ..      CBZ      r1,0x800144a ; tick + 202
        0x08001446:    2000        .       MOVS     r0,#0
        0x08001448:    e000        ..      B        0x800144c ; tick + 204
        0x0800144a:    6a58        Xj      LDR      r0,[r3,#0x24]
        0x0800144c:    ea5f6209    _..b    LSLS     r2,r9,#24
        0x08001450:    d502        ..      BPL      0x8001458 ; tick + 216
        0x08001452:    2203        ."      MOVS     r2,#3
        0x08001454:    fb90f0f2    ....    SDIV     r0,r0,r2
        0x08001458:    04ea        ..      LSLS     r2,r5,#19
        0x0800145a:    f44f747a    O.zt    MOV      r4,#0x3e8
        0x0800145e:    d501        ..      BPL      0x8001464 ; tick + 228
        0x08001460:    2000        .       MOVS     r0,#0
        0x08001462:    e008        ..      B        0x8001476 ; tick + 246
        0x08001464:    42a0        .B      CMP      r0,r4
        0x08001466:    dd02        ..      BLE      0x800146e ; tick + 238
        0x08001468:    4620         F      MOV      r0,r4
        0x0800146a:    e004        ..      B        0x8001476 ; tick + 246
        0x0800146c:    e047        G.      B        0x80014fe ; tick + 382
        0x0800146e:    4a29        )J      LDR      r2,[pc,#164] ; [0x8001514] = 0xfffffc18
        0x08001470:    4290        .B      CMP      r0,r2
        0x08001472:    da00        ..      BGE      0x8001476 ; tick + 246
        0x08001474:    4610        .F      MOV      r0,r2
        0x08001476:    b111        ..      CBZ      r1,0x800147e ; tick + 254
        0x08001478:    f44f4100    O..A    MOV      r1,#0x8000
        0x0800147c:    e001        ..      B        0x8001482 ; tick + 258
        0x0800147e:    f04f4100    O..A    MOV      r1,#0x80000000
        0x08001482:    f8ca1018    ....    STR      r1,[r10,#0x18]
        0x08001486:    2800        .(      CMP      r0,#0
        0x08001488:    dd01        ..      BLE      0x800148e ; tick + 270
        0x0800148a:    4923        #I      LDR      r1,[pc,#140] ; [0x8001518] = 0x20001
        0x0800148c:    e004        ..      B        0x8001498 ; tick + 280
        0x0800148e:    da01        ..      BGE      0x8001494 ; tick + 276
        0x08001490:    4922        "I      LDR      r1,[pc,#136] ; [0x800151c] = 0x10002
        0x08001492:    e001        ..      B        0x8001498 ; tick + 280
        0x08001494:    f44f3140    O.@1    MOV      r1,#0x30000
        0x08001498:    691a        .i      LDR      r2,[r3,#0x10]
        0x0800149a:    b112        ..      CBZ      r2,0x80014a2 ; tick + 290
        0x0800149c:    f04f0209    O...    MOV      r2,#9
        0x080014a0:    e001        ..      B        0x80014a6 ; tick + 294
        0x080014a2:    f04f0219    O...    MOV      r2,#0x19
        0x080014a6:    f04f0501    O...    MOV      r5,#1
        0x080014aa:    fa05f202    ....    LSL      r2,r5,r2
        0x080014ae:    ea410102    A...    ORR      r1,r1,r2
        0x080014b2:    695a        Zi      LDR      r2,[r3,#0x14]
        0x080014b4:    b90a        ..      CBNZ     r2,0x80014ba ; tick + 314
        0x080014b6:    68da        .h      LDR      r2,[r3,#0xc]
        0x080014b8:    b112        ..      CBZ      r2,0x80014c0 ; tick + 320
        0x080014ba:    f04f020a    O...    MOV      r2,#0xa
        0x080014be:    e001        ..      B        0x80014c4 ; tick + 324
        0x080014c0:    f04f021a    O...    MOV      r2,#0x1a
        0x080014c4:    fa05f502    ....    LSL      r5,r5,r2
        0x080014c8:    4a15        .J      LDR      r2,[pc,#84] ; [0x8001520] = 0x40020418
        0x080014ca:    ea410105    A...    ORR      r1,r1,r5
        0x080014ce:    6011        .`      STR      r1,[r2,#0]
        0x080014d0:    2800        .(      CMP      r0,#0
        0x080014d2:    d003        ..      BEQ      0x80014dc ; tick + 348
        0x080014d4:    da03        ..      BGE      0x80014de ; tick + 350
        0x080014d6:    f1c00000    ....    RSB      r0,r0,#0
        0x080014da:    e000        ..      B        0x80014de ; tick + 350
        0x080014dc:    4620         F      MOV      r0,r4
        0x080014de:    4911        .I      LDR      r1,[pc,#68] ; [0x8001524] = 0x40000434
        0x080014e0:    6008        .`      STR      r0,[r1,#0]
        0x080014e2:    6db0        .m      LDR      r0,[r6,#0x58]
        0x080014e4:    f04f0105    O...    MOV      r1,#5
        0x080014e8:    fbb0f2f1    ....    UDIV     r2,r0,r1
        0x080014ec:    fb010012    ....    MLS      r0,r1,r2,r0
        0x080014f0:    2801        .(      CMP      r0,#1
        0x080014f2:    d104        ..      BNE      0x80014fe ; tick + 382
        0x080014f4:    4648        HF      MOV      r0,r9
        0x080014f6:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x080014fa:    f000b815    ....    B.W      transmit ; 0x8001528
        0x080014fe:    e8bd9ff0    ....    POP      {r4-r12,pc}
    $d
        0x08001502:    0000        ..      DCW    0
        0x08001504:    20000000    ...     DCD    536870912
        0x08001508:    40020000    ...@    DCD    1073872896
        0x0800150c:    40020410    ...@    DCD    1073873936
        0x08001510:    200002b4    ...     DCD    536871604
        0x08001514:    fffffc18    ....    DCD    4294966296
        0x08001518:    00020001    ....    DCD    131073
        0x0800151c:    00010002    ....    DCD    65538
        0x08001520:    40020418    ...@    DCD    1073873944
        0x08001524:    40000434    4..@    DCD    1073742900
    $t
    i.transmit
    transmit
        0x08001528:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x0800152c:    4f25        %O      LDR      r7,[pc,#148] ; [0x80015c4] = 0x20000000
        0x0800152e:    4680        .F      MOV      r8,r0
        0x08001530:    4c23        #L      LDR      r4,[pc,#140] ; [0x80015c0] = 0x200002fc
        0x08001532:    6878        xh      LDR      r0,[r7,#4]
        0x08001534:    2500        .%      MOVS     r5,#0
        0x08001536:    2814        .(      CMP      r0,#0x14
        0x08001538:    d340        @.      BCC      0x80015bc ; transmit + 148
        0x0800153a:    ea5f60c8    _..`    LSLS     r0,r8,#27
        0x0800153e:    d43d        =.      BMI      0x80015bc ; transmit + 148
        0x08001540:    f1a4065c    ..\.    SUB      r6,r4,#0x5c
        0x08001544:    20a5        .       MOVS     r0,#0xa5
        0x08001546:    7030        0p      STRB     r0,[r6,#0]
        0x08001548:    205a        Z       MOVS     r0,#0x5a
        0x0800154a:    7070        pp      STRB     r0,[r6,#1]
        0x0800154c:    2002        .       MOVS     r0,#2
        0x0800154e:    70b0        .p      STRB     r0,[r6,#2]
        0x08001550:    7878        xx      LDRB     r0,[r7,#1]
        0x08001552:    70f0        .p      STRB     r0,[r6,#3]
        0x08001554:    1c40        @.      ADDS     r0,r0,#1
        0x08001556:    7078        xp      STRB     r0,[r7,#1]
        0x08001558:    f1a40048    ..H.    SUB      r0,r4,#0x48
        0x0800155c:    6841        Ah      LDR      r1,[r0,#4]
        0x0800155e:    2004        .       MOVS     r0,#4
        0x08001560:    f7fffe7a    ..z.    BL       put ; 0x8001258
        0x08001564:    2006        .       MOVS     r0,#6
        0x08001566:    6861        ah      LDR      r1,[r4,#4]
        0x08001568:    f7fffe76    ..v.    BL       put ; 0x8001258
        0x0800156c:    2008        .       MOVS     r0,#8
        0x0800156e:    69a1        .i      LDR      r1,[r4,#0x18]
        0x08001570:    f7fffe72    ..r.    BL       put ; 0x8001258
        0x08001574:    200a        .       MOVS     r0,#0xa
        0x08001576:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08001578:    f7fffe6e    ..n.    BL       put ; 0x8001258
        0x0800157c:    7a20         z      LDRB     r0,[r4,#8]
        0x0800157e:    7330        0s      STRB     r0,[r6,#0xc]
        0x08001580:    7b20         {      LDRB     r0,[r4,#0xc]
        0x08001582:    7370        ps      STRB     r0,[r6,#0xd]
        0x08001584:    7c20         |      LDRB     r0,[r4,#0x10]
        0x08001586:    73b0        .s      STRB     r0,[r6,#0xe]
        0x08001588:    7d20         }      LDRB     r0,[r4,#0x14]
        0x0800158a:    73f0        .s      STRB     r0,[r6,#0xf]
        0x0800158c:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08001590:    7430        0t      STRB     r0,[r6,#0x10]
        0x08001592:    7838        8x      LDRB     r0,[r7,#0]
        0x08001594:    7470        pt      STRB     r0,[r6,#0x11]
        0x08001596:    2000        .       MOVS     r0,#0
        0x08001598:    5c31        1\      LDRB     r1,[r6,r0]
        0x0800159a:    1c40        @.      ADDS     r0,r0,#1
        0x0800159c:    440d        .D      ADD      r5,r5,r1
        0x0800159e:    2812        .(      CMP      r0,#0x12
        0x080015a0:    d3fa        ..      BCC      0x8001598 ; transmit + 112
        0x080015a2:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x080015a6:    4428        (D      ADD      r0,r0,r5
        0x080015a8:    74b0        .t      STRB     r0,[r6,#0x12]
        0x080015aa:    200a        .       MOVS     r0,#0xa
        0x080015ac:    74f0        .t      STRB     r0,[r6,#0x13]
        0x080015ae:    2000        .       MOVS     r0,#0
        0x080015b0:    6078        x`      STR      r0,[r7,#4]
        0x080015b2:    4805        .H      LDR      r0,[pc,#20] ; [0x80015c8] = 0x40011000
        0x080015b4:    68c1        .h      LDR      r1,[r0,#0xc]
        0x080015b6:    f0410180    A...    ORR      r1,r1,#0x80
        0x080015ba:    60c1        .`      STR      r1,[r0,#0xc]
        0x080015bc:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x080015c0:    200002fc    ...     DCD    536871676
        0x080015c4:    20000000    ...     DCD    536870912
        0x080015c8:    40011000    ...@    DCD    1073811456
    $t
    i.word
    word
        0x080015cc:    7801        .x      LDRB     r1,[r0,#0]
        0x080015ce:    7840        @x      LDRB     r0,[r0,#1]
        0x080015d0:    eb012000    ...     ADD      r0,r1,r0,LSL #8
        0x080015d4:    b200        ..      SXTH     r0,r0
        0x080015d6:    4770        pG      BX       lr
    $d.realdata
    .constdata
        0x080015d8:    0000005a    Z...    DCD    90
        0x080015dc:    000000f0    ....    DCD    240
        0x080015e0:    ffffffc4    ....    DCD    4294967236
        0x080015e4:    000000dc    ....    DCD    220
        0x080015e8:    00000000    ....    DCD    0
        0x080015ec:    000000b4    ....    DCD    180
    step
        0x080015f0:    00ff0100    ....    DCD    16711936
        0x080015f4:    010000ff    ....    DCD    16777471
        0x080015f8:    ff000001    ....    DCD    4278190081
        0x080015fc:    0001ff00    ....    DCD    130816
    Region$$Table$$Base
        0x08001600:    08001620     ...    DCD    134223392
        0x08001604:    20000000    ...     DCD    536870912
        0x08001608:    00000090    ....    DCD    144
        0x0800160c:    08000118    ....    DCD    134218008
        0x08001610:    080016b0    ....    DCD    134223536
        0x08001614:    20000090    ...     DCD    536871056
        0x08001618:    000003fc    ....    DCD    1020
        0x0800161c:    08000134    4...    DCD    134218036
    Region$$Table$$Limit

** Section #2 'RW_RAM' (SHT_PROGBITS) [SHF_ALLOC + SHF_WRITE]
    Size   : 144 bytes (alignment 8)
    Address: 0x20000000


** Section #3 'RW_RAM' (SHT_NOBITS) [SHF_ALLOC + SHF_WRITE]
    Size   : 1020 bytes (alignment 4)
    Address: 0x20000090


** Section #4 '.debug_abbrev' (SHT_PROGBITS)
    Size   : 1476 bytes


** Section #5 '.debug_frame' (SHT_PROGBITS)
    Size   : 1484 bytes


** Section #6 '.debug_info' (SHT_PROGBITS)
    Size   : 12752 bytes


** Section #7 '.debug_line' (SHT_PROGBITS)
    Size   : 6900 bytes


** Section #8 '.debug_loc' (SHT_PROGBITS)
    Size   : 1212 bytes


** Section #9 '.debug_macinfo' (SHT_PROGBITS)
    Size   : 2488 bytes


** Section #10 '.debug_pubnames' (SHT_PROGBITS)
    Size   : 350 bytes


** Section #11 '.symtab' (SHT_SYMTAB)
    Size   : 5728 bytes (alignment 4)
    String table #12 '.strtab'
    Last local symbol no. 276


** Section #12 '.strtab' (SHT_STRTAB)
    Size   : 4304 bytes


** Section #13 '.note' (SHT_NOTE)
    Size   : 28 bytes (alignment 4)


** Section #14 '.comment' (SHT_PROGBITS)
    Size   : 1532 bytes


** Section #15 '.shstrtab' (SHT_STRTAB)
    Size   : 152 bytes


