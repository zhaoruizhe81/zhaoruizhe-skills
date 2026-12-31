
========================================================================

** ELF Header Information

    File Name: .\var2\div\work\Master\MDK-ARM\Master\Master.axf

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

    Program header offset: 57056 (0x0000dee0)
    Section header offset: 57088 (0x0000df00)

    Section header string table index: 15

========================================================================

** Program header #0 (PT_LOAD) [PF_X + PF_W + PF_R + PF_ARM_ENTRY]
    Size : 9124 bytes (7956 bytes in file)
    Virtual address: 0x08000000 (Alignment 8)


========================================================================

** Section #1 'ER_FLASH' (SHT_PROGBITS) [SHF_ALLOC + SHF_EXECINSTR]
    Size   : 7796 bytes (alignment 4)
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
        0x0800003c:    08001961    a...    DCD    134224225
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
        0x0800009c:    08000f9d    ....    DCD    134221725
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
        0x080000d4:    080012b1    ....    DCD    134222513
        0x080000d8:    0800117d    }...    DCD    134222205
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
        0x08000110:    00001d44    D...    DCD    7492
        0x08000114:    00001d64    d...    DCD    7524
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
        0x08000162:    f001f8d7    ....    BL       main ; 0x8001314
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
        0x0800030c:    4800        .H      LDR      r0,[pc,#0] ; [0x8000310] = 0x200004d0
        0x0800030e:    4770        pG      BX       lr
    $d
        0x08000310:    200004d0    ...     DCD    536872144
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
    i.append
    append
    .text
    __semihosting_library_function
        0x08000322:    e002        ..      B        0x800032a ; append + 8
        0x08000324:    f8002b01    ...+    STRB     r2,[r0],#1
        0x08000328:    1c49        I.      ADDS     r1,r1,#1
        0x0800032a:    780a        .x      LDRB     r2,[r1,#0]
        0x0800032c:    2a00        .*      CMP      r2,#0
        0x0800032e:    d1f9        ..      BNE      0x8000324 ; append + 2
        0x08000330:    2100        .!      MOVS     r1,#0
        0x08000332:    7001        .p      STRB     r1,[r0,#0]
        0x08000334:    4770        pG      BX       lr
    i.bus_delay
    bus_delay
        0x08000336:    bf00        ..      NOP      
        0x08000338:    bf00        ..      NOP      
        0x0800033a:    bf00        ..      NOP      
        0x0800033c:    bf00        ..      NOP      
        0x0800033e:    bf00        ..      NOP      
        0x08000340:    bf00        ..      NOP      
        0x08000342:    bf00        ..      NOP      
        0x08000344:    bf00        ..      NOP      
        0x08000346:    bf00        ..      NOP      
        0x08000348:    bf00        ..      NOP      
        0x0800034a:    bf00        ..      NOP      
        0x0800034c:    bf00        ..      NOP      
        0x0800034e:    bf00        ..      NOP      
        0x08000350:    bf00        ..      NOP      
        0x08000352:    bf00        ..      NOP      
        0x08000354:    bf00        ..      NOP      
        0x08000356:    bf00        ..      NOP      
        0x08000358:    bf00        ..      NOP      
        0x0800035a:    bf00        ..      NOP      
        0x0800035c:    bf00        ..      NOP      
        0x0800035e:    bf00        ..      NOP      
        0x08000360:    bf00        ..      NOP      
        0x08000362:    bf00        ..      NOP      
        0x08000364:    bf00        ..      NOP      
        0x08000366:    bf00        ..      NOP      
        0x08000368:    bf00        ..      NOP      
        0x0800036a:    bf00        ..      NOP      
        0x0800036c:    bf00        ..      NOP      
        0x0800036e:    bf00        ..      NOP      
        0x08000370:    bf00        ..      NOP      
        0x08000372:    bf00        ..      NOP      
        0x08000374:    bf00        ..      NOP      
        0x08000376:    bf00        ..      NOP      
        0x08000378:    bf00        ..      NOP      
        0x0800037a:    bf00        ..      NOP      
        0x0800037c:    bf00        ..      NOP      
        0x0800037e:    bf00        ..      NOP      
        0x08000380:    bf00        ..      NOP      
        0x08000382:    bf00        ..      NOP      
        0x08000384:    bf00        ..      NOP      
        0x08000386:    bf00        ..      NOP      
        0x08000388:    bf00        ..      NOP      
        0x0800038a:    bf00        ..      NOP      
        0x0800038c:    bf00        ..      NOP      
        0x0800038e:    bf00        ..      NOP      
        0x08000390:    bf00        ..      NOP      
        0x08000392:    bf00        ..      NOP      
        0x08000394:    bf00        ..      NOP      
        0x08000396:    4770        pG      BX       lr
    i.control
    control
        0x08000398:    e92d5fff    -.._    PUSH     {r0-r12,lr}
        0x0800039c:    4604        .F      MOV      r4,r0
        0x0800039e:    f1000524    ..$.    ADD      r5,r0,#0x24
        0x080003a2:    48e2        .H      LDR      r0,[pc,#904] ; [0x800072c] = 0x20000148
        0x080003a4:    4617        .F      MOV      r7,r2
        0x080003a6:    460e        .F      MOV      r6,r1
        0x080003a8:    6941        Ai      LDR      r1,[r0,#0x14]
        0x080003aa:    6862        bh      LDR      r2,[r4,#4]
        0x080003ac:    4291        .B      CMP      r1,r2
        0x080003ae:    d001        ..      BEQ      0x80003b4 ; control + 28
        0x080003b0:    2101        .!      MOVS     r1,#1
        0x080003b2:    e000        ..      B        0x80003b6 ; control + 30
        0x080003b4:    2100        .!      MOVS     r1,#0
        0x080003b6:    9101        ..      STR      r1,[sp,#4]
        0x080003b8:    2100        .!      MOVS     r1,#0
        0x080003ba:    4688        .F      MOV      r8,r1
        0x080003bc:    9100        ..      STR      r1,[sp,#0]
        0x080003be:    6921        !i      LDR      r1,[r4,#0x10]
        0x080003c0:    b119        ..      CBZ      r1,0x80003ca ; control + 50
        0x080003c2:    6961        ai      LDR      r1,[r4,#0x14]
        0x080003c4:    b109        ..      CBZ      r1,0x80003ca ; control + 50
        0x080003c6:    2101        .!      MOVS     r1,#1
        0x080003c8:    e000        ..      B        0x80003cc ; control + 52
        0x080003ca:    2100        .!      MOVS     r1,#0
        0x080003cc:    9103        ..      STR      r1,[sp,#0xc]
        0x080003ce:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x080003d0:    291e        .)      CMP      r1,#0x1e
        0x080003d2:    db01        ..      BLT      0x80003d8 ; control + 64
        0x080003d4:    2101        .!      MOVS     r1,#1
        0x080003d6:    e000        ..      B        0x80003da ; control + 66
        0x080003d8:    2100        .!      MOVS     r1,#0
        0x080003da:    468b        .F      MOV      r11,r1
        0x080003dc:    6a21        !j      LDR      r1,[r4,#0x20]
        0x080003de:    b121        !.      CBZ      r1,0x80003ea ; control + 82
        0x080003e0:    692a        *i      LDR      r2,[r5,#0x10]
        0x080003e2:    b112        ..      CBZ      r2,0x80003ea ; control + 82
        0x080003e4:    f8d02080    ...     LDR      r2,[r0,#0x80]
        0x080003e8:    b3b2        ..      CBZ      r2,0x8000458 ; control + 192
        0x080003ea:    2200        ."      MOVS     r2,#0
        0x080003ec:    9202        ..      STR      r2,[sp,#8]
        0x080003ee:    b111        ..      CBZ      r1,0x80003f6 ; control + 94
        0x080003f0:    6929        )i      LDR      r1,[r5,#0x10]
        0x080003f2:    f8c01080    ....    STR      r1,[r0,#0x80]
        0x080003f6:    f04f0a00    O...    MOV      r10,#0
        0x080003fa:    f8c6a028    ..(.    STR      r10,[r6,#0x28]
        0x080003fe:    6a21        !j      LDR      r1,[r4,#0x20]
        0x08000400:    b109        ..      CBZ      r1,0x8000406 ; control + 110
        0x08000402:    2101        .!      MOVS     r1,#1
        0x08000404:    60c1        .`      STR      r1,[r0,#0xc]
        0x08000406:    f1bb0f00    ....    CMP      r11,#0
        0x0800040a:    d001        ..      BEQ      0x8000410 ; control + 120
        0x0800040c:    f8c0a00c    ....    STR      r10,[r0,#0xc]
        0x08000410:    6c82        .l      LDR      r2,[r0,#0x48]
        0x08000412:    4681        .F      MOV      r9,r0
        0x08000414:    eb000082    ....    ADD      r0,r0,r2,LSL #2
        0x08000418:    6861        ah      LDR      r1,[r4,#4]
        0x0800041a:    6a00        .j      LDR      r0,[r0,#0x20]
        0x0800041c:    1a08        ..      SUBS     r0,r1,r0
        0x0800041e:    f2401147    @.G.    MOV      r1,#0x147
        0x08000422:    f000f998    ....    BL       dc_bound ; 0x8000756
        0x08000426:    2164        d!      MOVS     r1,#0x64
        0x08000428:    4348        HC      MULS     r0,r1,r0
        0x0800042a:    f8c9004c    ..L.    STR      r0,[r9,#0x4c]
        0x0800042e:    6860        `h      LDR      r0,[r4,#4]
        0x08000430:    f8c90014    ....    STR      r0,[r9,#0x14]
        0x08000434:    f8d92048    ..H     LDR      r2,[r9,#0x48]
        0x08000438:    eb090182    ....    ADD      r1,r9,r2,LSL #2
        0x0800043c:    6208        .b      STR      r0,[r1,#0x20]
        0x0800043e:    f8d90048    ..H.    LDR      r0,[r9,#0x48]
        0x08000442:    210a        .!      MOVS     r1,#0xa
        0x08000444:    1c40        @.      ADDS     r0,r0,#1
        0x08000446:    fb90f2f1    ....    SDIV     r2,r0,r1
        0x0800044a:    fb010112    ....    MLS      r1,r1,r2,r0
        0x0800044e:    f8c91048    ..H.    STR      r1,[r9,#0x48]
        0x08000452:    9801        ..      LDR      r0,[sp,#4]
        0x08000454:    b938        8.      CBNZ     r0,0x8000466 ; control + 206
        0x08000456:    e002        ..      B        0x800045e ; control + 198
        0x08000458:    e7ff        ..      B        0x800045a ; control + 194
        0x0800045a:    2201        ."      MOVS     r2,#1
        0x0800045c:    e7c6        ..      B        0x80003ec ; control + 84
        0x0800045e:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x08000462:    4649        IF      MOV      r1,r9
        0x08000464:    b110        ..      CBZ      r0,0x800046c ; control + 212
        0x08000466:    f8c9a010    ....    STR      r10,[r9,#0x10]
        0x0800046a:    e005        ..      B        0x8000478 ; control + 224
        0x0800046c:    6908        .i      LDR      r0,[r1,#0x10]
        0x0800046e:    281e        .(      CMP      r0,#0x1e
        0x08000470:    da02        ..      BGE      0x8000478 ; control + 224
        0x08000472:    1c40        @.      ADDS     r0,r0,#1
        0x08000474:    f8c90010    ....    STR      r0,[r9,#0x10]
        0x08000478:    68e0        .h      LDR      r0,[r4,#0xc]
        0x0800047a:    b108        ..      CBZ      r0,0x8000480 ; control + 232
        0x0800047c:    2001        .       MOVS     r0,#1
        0x0800047e:    e071        q.      B        0x8000564 ; control + 460
        0x08000480:    f1bb0f00    ....    CMP      r11,#0
        0x08000484:    d001        ..      BEQ      0x800048a ; control + 242
        0x08000486:    2003        .       MOVS     r0,#3
        0x08000488:    e06c        l.      B        0x8000564 ; control + 460
        0x0800048a:    9803        ..      LDR      r0,[sp,#0xc]
        0x0800048c:    b108        ..      CBZ      r0,0x8000492 ; control + 250
        0x0800048e:    2005        .       MOVS     r0,#5
        0x08000490:    e068        h.      B        0x8000564 ; control + 460
        0x08000492:    b127        '.      CBZ      r7,0x800049e ; control + 262
        0x08000494:    7838        8x      LDRB     r0,[r7,#0]
        0x08000496:    2858        X(      CMP      r0,#0x58
        0x08000498:    d101        ..      BNE      0x800049e ; control + 262
        0x0800049a:    7878        xx      LDRB     r0,[r7,#1]
        0x0800049c:    b140        @.      CBZ      r0,0x80004b0 ; control + 280
        0x0800049e:    f8d90004    ....    LDR      r0,[r9,#4]
        0x080004a2:    2806        .(      CMP      r0,#6
        0x080004a4:    d006        ..      BEQ      0x80004b4 ; control + 284
        0x080004a6:    2807        .(      CMP      r0,#7
        0x080004a8:    d004        ..      BEQ      0x80004b4 ; control + 284
        0x080004aa:    69a1        .i      LDR      r1,[r4,#0x18]
        0x080004ac:    bbf1        ..      CBNZ     r1,0x800052c ; control + 404
        0x080004ae:    e04e        N.      B        0x800054e ; control + 438
        0x080004b0:    2009        .       MOVS     r0,#9
        0x080004b2:    e057        W.      B        0x8000564 ; control + 460
        0x080004b4:    68a0        .h      LDR      r0,[r4,#8]
        0x080004b6:    b970        p.      CBNZ     r0,0x80004d6 ; control + 318
        0x080004b8:    f000fcf4    ....    BL       dc_still ; 0x8000ea4
        0x080004bc:    b158        X.      CBZ      r0,0x80004d6 ; control + 318
        0x080004be:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x080004c2:    b141        A.      CBZ      r1,0x80004d6 ; control + 318
        0x080004c4:    f8d90050    ..P.    LDR      r0,[r9,#0x50]
        0x080004c8:    b108        ..      CBZ      r0,0x80004ce ; control + 310
        0x080004ca:    6920         i      LDR      r0,[r4,#0x10]
        0x080004cc:    e000        ..      B        0x80004d0 ; control + 312
        0x080004ce:    6960        `i      LDR      r0,[r4,#0x14]
        0x080004d0:    b108        ..      CBZ      r0,0x80004d6 ; control + 318
        0x080004d2:    2001        .       MOVS     r0,#1
        0x080004d4:    e000        ..      B        0x80004d8 ; control + 320
        0x080004d6:    2000        .       MOVS     r0,#0
        0x080004d8:    ea5f0800    _...    MOVS     r8,r0
        0x080004dc:    f04f0106    O...    MOV      r1,#6
        0x080004e0:    d008        ..      BEQ      0x80004f4 ; control + 348
        0x080004e2:    f8950020    .. .    LDRB     r0,[r5,#0x20]
        0x080004e6:    0600        ..      LSLS     r0,r0,#24
        0x080004e8:    d50d        ..      BPL      0x8000506 ; control + 366
        0x080004ea:    b17f        ..      CBZ      r7,0x800050c ; control + 372
        0x080004ec:    7838        8x      LDRB     r0,[r7,#0]
        0x080004ee:    2855        U(      CMP      r0,#0x55
        0x080004f0:    d003        ..      BEQ      0x80004fa ; control + 354
        0x080004f2:    e00b        ..      B        0x800050c ; control + 372
        0x080004f4:    f8c91004    ....    STR      r1,[r9,#4]
        0x080004f8:    e0b4        ..      B        0x8000664 ; control + 716
        0x080004fa:    7878        xx      LDRB     r0,[r7,#1]
        0x080004fc:    b930        0.      CBNZ     r0,0x800050c ; control + 372
        0x080004fe:    2107        .!      MOVS     r1,#7
        0x08000500:    f8c91004    ....    STR      r1,[r9,#4]
        0x08000504:    e006        ..      B        0x8000514 ; control + 380
        0x08000506:    68a8        .h      LDR      r0,[r5,#8]
        0x08000508:    2806        .(      CMP      r0,#6
        0x0800050a:    d0f3        ..      BEQ      0x80004f4 ; control + 348
        0x0800050c:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000510:    2807        .(      CMP      r0,#7
        0x08000512:    d14e        N.      BNE      0x80005b2 ; control + 538
        0x08000514:    68a8        .h      LDR      r0,[r5,#8]
        0x08000516:    2807        .(      CMP      r0,#7
        0x08000518:    d004        ..      BEQ      0x8000524 ; control + 396
        0x0800051a:    2800        .(      CMP      r0,#0
        0x0800051c:    d149        I.      BNE      0x80005b2 ; control + 538
        0x0800051e:    68e8        .h      LDR      r0,[r5,#0xc]
        0x08000520:    2800        .(      CMP      r0,#0
        0x08000522:    d146        F.      BNE      0x80005b2 ; control + 538
        0x08000524:    2001        .       MOVS     r0,#1
        0x08000526:    9000        ..      STR      r0,[sp,#0]
        0x08000528:    6a20         j      LDR      r0,[r4,#0x20]
        0x0800052a:    e000        ..      B        0x800052e ; control + 406
        0x0800052c:    e019        ..      B        0x8000562 ; control + 458
        0x0800052e:    2800        .(      CMP      r0,#0
        0x08000530:    d03f        ?.      BEQ      0x80005b2 ; control + 538
        0x08000532:    69a0        .i      LDR      r0,[r4,#0x18]
        0x08000534:    bbe8        ..      CBNZ     r0,0x80005b2 ; control + 538
        0x08000536:    f8c9a004    ....    STR      r10,[r9,#4]
        0x0800053a:    f8c9a05c    ..\.    STR      r10,[r9,#0x5c]
        0x0800053e:    2008        .       MOVS     r0,#8
        0x08000540:    f8c9a008    ....    STR      r10,[r9,#8]
        0x08000544:    f04f0800    O...    MOV      r8,#0
        0x08000548:    f8c90058    ..X.    STR      r0,[r9,#0x58]
        0x0800054c:    e08a        ..      B        0x8000664 ; control + 716
        0x0800054e:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x08000552:    b371        q.      CBZ      r1,0x80005b2 ; control + 538
        0x08000554:    68a9        .h      LDR      r1,[r5,#8]
        0x08000556:    2906        .)      CMP      r1,#6
        0x08000558:    d003        ..      BEQ      0x8000562 ; control + 458
        0x0800055a:    2907        .)      CMP      r1,#7
        0x0800055c:    d005        ..      BEQ      0x800056a ; control + 466
        0x0800055e:    68e8        .h      LDR      r0,[r5,#0xc]
        0x08000560:    b130        0.      CBZ      r0,0x8000570 ; control + 472
        0x08000562:    2002        .       MOVS     r0,#2
        0x08000564:    f000f9ec    ....    BL       dc_lock ; 0x8000940
        0x08000568:    e07c        |.      B        0x8000664 ; control + 716
        0x0800056a:    2800        .(      CMP      r0,#0
        0x0800056c:    d1f9        ..      BNE      0x8000562 ; control + 458
        0x0800056e:    e079        y.      B        0x8000664 ; control + 716
        0x08000570:    b12f        /.      CBZ      r7,0x800057e ; control + 486
        0x08000572:    7838        8x      LDRB     r0,[r7,#0]
        0x08000574:    b118        ..      CBZ      r0,0x800057e ; control + 486
        0x08000576:    4639        9F      MOV      r1,r7
        0x08000578:    4620         F      MOV      r0,r4
        0x0800057a:    f000f8f3    ....    BL       dc_command ; 0x8000764
        0x0800057e:    f8d90000    ....    LDR      r0,[r9,#0]
        0x08000582:    b9c8        ..      CBNZ     r0,0x80005b8 ; control + 544
        0x08000584:    9802        ..      LDR      r0,[sp,#8]
        0x08000586:    b1b8        ..      CBZ      r0,0x80005b8 ; control + 544
        0x08000588:    f8d90004    ....    LDR      r0,[r9,#4]
        0x0800058c:    2804        .(      CMP      r0,#4
        0x0800058e:    d113        ..      BNE      0x80005b8 ; control + 544
        0x08000590:    68a8        .h      LDR      r0,[r5,#8]
        0x08000592:    2804        .(      CMP      r0,#4
        0x08000594:    d110        ..      BNE      0x80005b8 ; control + 544
        0x08000596:    68e8        .h      LDR      r0,[r5,#0xc]
        0x08000598:    b970        p.      CBNZ     r0,0x80005b8 ; control + 544
        0x0800059a:    4620         F      MOV      r0,r4
        0x0800059c:    f000f8ce    ....    BL       dc_both_still ; 0x800073c
        0x080005a0:    b150        P.      CBZ      r0,0x80005b8 ; control + 544
        0x080005a2:    b127        '.      CBZ      r7,0x80005ae ; control + 534
        0x080005a4:    7838        8x      LDRB     r0,[r7,#0]
        0x080005a6:    284f        O(      CMP      r0,#0x4f
        0x080005a8:    d101        ..      BNE      0x80005ae ; control + 534
        0x080005aa:    7878        xx      LDRB     r0,[r7,#1]
        0x080005ac:    b120         .      CBZ      r0,0x80005b8 ; control + 544
        0x080005ae:    2001        .       MOVS     r0,#1
        0x080005b0:    e000        ..      B        0x80005b4 ; control + 540
        0x080005b2:    e057        W.      B        0x8000664 ; control + 716
        0x080005b4:    f000fb96    ....    BL       dc_request_grip ; 0x8000ce4
        0x080005b8:    f8d90078    ..x.    LDR      r0,[r9,#0x78]
        0x080005bc:    464f        OF      MOV      r7,r9
        0x080005be:    b188        ..      CBZ      r0,0x80005e4 ; control + 588
        0x080005c0:    6878        xh      LDR      r0,[r7,#4]
        0x080005c2:    b978        x.      CBNZ     r0,0x80005e4 ; control + 588
        0x080005c4:    68a8        .h      LDR      r0,[r5,#8]
        0x080005c6:    b968        h.      CBNZ     r0,0x80005e4 ; control + 588
        0x080005c8:    4620         F      MOV      r0,r4
        0x080005ca:    f000facd    ....    BL       dc_open ; 0x8000b68
        0x080005ce:    b148        H.      CBZ      r0,0x80005e4 ; control + 588
        0x080005d0:    4620         F      MOV      r0,r4
        0x080005d2:    f000f8b3    ....    BL       dc_both_still ; 0x800073c
        0x080005d6:    b128        (.      CBZ      r0,0x80005e4 ; control + 588
        0x080005d8:    f8c7a078    ..x.    STR      r10,[r7,#0x78]
        0x080005dc:    2102        .!      MOVS     r1,#2
        0x080005de:    f8c7a01c    ....    STR      r10,[r7,#0x1c]
        0x080005e2:    6079        y`      STR      r1,[r7,#4]
        0x080005e4:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x080005e6:    b338        8.      CBZ      r0,0x8000638 ; control + 672
        0x080005e8:    6878        xh      LDR      r0,[r7,#4]
        0x080005ea:    2804        .(      CMP      r0,#4
        0x080005ec:    d124        $.      BNE      0x8000638 ; control + 672
        0x080005ee:    68a8        .h      LDR      r0,[r5,#8]
        0x080005f0:    2804        .(      CMP      r0,#4
        0x080005f2:    d121        !.      BNE      0x8000638 ; control + 672
        0x080005f4:    4620         F      MOV      r0,r4
        0x080005f6:    f000f8a1    ....    BL       dc_both_still ; 0x800073c
        0x080005fa:    b1e8        ..      CBZ      r0,0x8000638 ; control + 672
        0x080005fc:    2001        .       MOVS     r0,#1
        0x080005fe:    f000fb71    ..q.    BL       dc_request_grip ; 0x8000ce4
        0x08000602:    4620         F      MOV      r0,r4
        0x08000604:    f000f988    ....    BL       dc_gripped ; 0x8000918
        0x08000608:    b1b0        ..      CBZ      r0,0x8000638 ; control + 672
        0x0800060a:    4949        II      LDR      r1,[pc,#292] ; [0x8000730] = 0x8001d40
        0x0800060c:    4847        GH      LDR      r0,[pc,#284] ; [0x800072c] = 0x20000148
        0x0800060e:    e9d12300    ...#    LDRD     r2,r3,[r1,#0]
        0x08000612:    3058        X0      ADDS     r0,r0,#0x58
        0x08000614:    e9c0230b    ...#    STRD     r2,r3,[r0,#0x2c]
        0x08000618:    e9d12302    ...#    LDRD     r2,r3,[r1,#8]
        0x0800061c:    e9c0230d    ...#    STRD     r2,r3,[r0,#0x34]
        0x08000620:    e9d12104    ...!    LDRD     r2,r1,[r1,#0x10]
        0x08000624:    e9c0210f    ...!    STRD     r2,r1,[r0,#0x3c]
        0x08000628:    6db8        .m      LDR      r0,[r7,#0x58]
        0x0800062a:    2103        .!      MOVS     r1,#3
        0x0800062c:    f0400018    @...    ORR      r0,r0,#0x18
        0x08000630:    65b8        .e      STR      r0,[r7,#0x58]
        0x08000632:    4620         F      MOV      r0,r4
        0x08000634:    f000fb62    ..b.    BL       dc_start_path ; 0x8000cfc
        0x08000638:    6d39        9m      LDR      r1,[r7,#0x50]
        0x0800063a:    b109        ..      CBZ      r1,0x8000640 ; control + 680
        0x0800063c:    6920         i      LDR      r0,[r4,#0x10]
        0x0800063e:    e000        ..      B        0x8000642 ; control + 682
        0x08000640:    6960        `i      LDR      r0,[r4,#0x14]
        0x08000642:    b110        ..      CBZ      r0,0x800064a ; control + 690
        0x08000644:    f8c7a054    ..T.    STR      r10,[r7,#0x54]
        0x08000648:    e008        ..      B        0x800065c ; control + 708
        0x0800064a:    6d78        xm      LDR      r0,[r7,#0x54]
        0x0800064c:    b118        ..      CBZ      r0,0x8000656 ; control + 702
        0x0800064e:    1e40        @.      SUBS     r0,r0,#1
        0x08000650:    6578        xe      STR      r0,[r7,#0x54]
        0x08000652:    f43faf1c    ?...    BEQ      0x800048e ; control + 246
        0x08000656:    b109        ..      CBZ      r1,0x800065c ; control + 708
        0x08000658:    2800        .(      CMP      r0,#0
        0x0800065a:    d0fa        ..      BEQ      0x8000652 ; control + 698
        0x0800065c:    4631        1F      MOV      r1,r6
        0x0800065e:    4620         F      MOV      r0,r4
        0x08000660:    f000fb5e    ..^.    BL       dc_step ; 0x8000d20
        0x08000664:    9801        ..      LDR      r0,[sp,#4]
        0x08000666:    b9e0        ..      CBNZ     r0,0x80006a2 ; control + 778
        0x08000668:    464d        MF      MOV      r5,r9
        0x0800066a:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x0800066e:    f000f861    ..a.    BL       dc_abs ; 0x8000734
        0x08000672:    2864        d(      CMP      r0,#0x64
        0x08000674:    db15        ..      BLT      0x80006a2 ; control + 778
        0x08000676:    6868        hh      LDR      r0,[r5,#4]
        0x08000678:    2802        .(      CMP      r0,#2
        0x0800067a:    d012        ..      BEQ      0x80006a2 ; control + 778
        0x0800067c:    6ee8        .n      LDR      r0,[r5,#0x6c]
        0x0800067e:    1c40        @.      ADDS     r0,r0,#1
        0x08000680:    66e8        .f      STR      r0,[r5,#0x6c]
        0x08000682:    286e        n(      CMP      r0,#0x6e
        0x08000684:    db02        ..      BLT      0x800068c ; control + 756
        0x08000686:    2006        .       MOVS     r0,#6
        0x08000688:    f000f95a    ..Z.    BL       dc_lock ; 0x8000940
        0x0800068c:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x08000690:    6270        pb      STR      r0,[r6,#0x24]
        0x08000692:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000696:    464d        MF      MOV      r5,r9
        0x08000698:    2806        .(      CMP      r0,#6
        0x0800069a:    d00d        ..      BEQ      0x80006b8 ; control + 800
        0x0800069c:    2807        .(      CMP      r0,#7
        0x0800069e:    d003        ..      BEQ      0x80006a8 ; control + 784
        0x080006a0:    e004        ..      B        0x80006ac ; control + 788
        0x080006a2:    f8c9a06c    ..l.    STR      r10,[r9,#0x6c]
        0x080006a6:    e7f1        ..      B        0x800068c ; control + 756
        0x080006a8:    9800        ..      LDR      r0,[sp,#0]
        0x080006aa:    b128        (.      CBZ      r0,0x80006b8 ; control + 800
        0x080006ac:    2000        .       MOVS     r0,#0
        0x080006ae:    62f0        .b      STR      r0,[r6,#0x2c]
        0x080006b0:    6ab0        .j      LDR      r0,[r6,#0x28]
        0x080006b2:    b118        ..      CBZ      r0,0x80006bc ; control + 804
        0x080006b4:    2000        .       MOVS     r0,#0
        0x080006b6:    e002        ..      B        0x80006be ; control + 806
        0x080006b8:    2001        .       MOVS     r0,#1
        0x080006ba:    e7f8        ..      B        0x80006ae ; control + 790
        0x080006bc:    6860        `h      LDR      r0,[r4,#4]
        0x080006be:    6030        0`      STR      r0,[r6,#0]
        0x080006c0:    6ce8        .l      LDR      r0,[r5,#0x4c]
        0x080006c2:    6070        p`      STR      r0,[r6,#4]
        0x080006c4:    6868        hh      LDR      r0,[r5,#4]
        0x080006c6:    60b0        .`      STR      r0,[r6,#8]
        0x080006c8:    68a8        .h      LDR      r0,[r5,#8]
        0x080006ca:    60f0        .`      STR      r0,[r6,#0xc]
        0x080006cc:    6e28        (n      LDR      r0,[r5,#0x60]
        0x080006ce:    61b0        .a      STR      r0,[r6,#0x18]
        0x080006d0:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x080006d2:    61f0        .a      STR      r0,[r6,#0x1c]
        0x080006d4:    6d28        (m      LDR      r0,[r5,#0x50]
        0x080006d6:    6130        0a      STR      r0,[r6,#0x10]
        0x080006d8:    6e68        hn      LDR      r0,[r5,#0x64]
        0x080006da:    6170        pa      STR      r0,[r6,#0x14]
        0x080006dc:    f000fbe2    ....    BL       dc_still ; 0x8000ea4
        0x080006e0:    b108        ..      CBZ      r0,0x80006e6 ; control + 846
        0x080006e2:    2120         !      MOVS     r1,#0x20
        0x080006e4:    e000        ..      B        0x80006e8 ; control + 848
        0x080006e6:    2100        .!      MOVS     r1,#0
        0x080006e8:    6960        `i      LDR      r0,[r4,#0x14]
        0x080006ea:    b100        ..      CBZ      r0,0x80006ee ; control + 854
        0x080006ec:    2004        .       MOVS     r0,#4
        0x080006ee:    4301        .C      ORRS     r1,r1,r0
        0x080006f0:    6daa        .m      LDR      r2,[r5,#0x58]
        0x080006f2:    6920         i      LDR      r0,[r4,#0x10]
        0x080006f4:    b100        ..      CBZ      r0,0x80006f8 ; control + 864
        0x080006f6:    2002        .       MOVS     r0,#2
        0x080006f8:    4302        .C      ORRS     r2,r2,r0
        0x080006fa:    6ea8        .n      LDR      r0,[r5,#0x68]
        0x080006fc:    4311        .C      ORRS     r1,r1,r2
        0x080006fe:    b100        ..      CBZ      r0,0x8000702 ; control + 874
        0x08000700:    2040        @       MOVS     r0,#0x40
        0x08000702:    4301        .C      ORRS     r1,r1,r0
        0x08000704:    ea5f0008    _...    MOVS     r0,r8
        0x08000708:    d000        ..      BEQ      0x800070c ; control + 884
        0x0800070a:    2080        .       MOVS     r0,#0x80
        0x0800070c:    4301        .C      ORRS     r1,r1,r0
        0x0800070e:    6868        hh      LDR      r0,[r5,#4]
        0x08000710:    2803        .(      CMP      r0,#3
        0x08000712:    d008        ..      BEQ      0x8000726 ; control + 910
        0x08000714:    2804        .(      CMP      r0,#4
        0x08000716:    d006        ..      BEQ      0x8000726 ; control + 910
        0x08000718:    2805        .(      CMP      r0,#5
        0x0800071a:    d004        ..      BEQ      0x8000726 ; control + 910
        0x0800071c:    2000        .       MOVS     r0,#0
        0x0800071e:    4301        .C      ORRS     r1,r1,r0
        0x08000720:    6231        1b      STR      r1,[r6,#0x20]
        0x08000722:    e8bd9fff    ....    POP      {r0-r12,pc}
        0x08000726:    2001        .       MOVS     r0,#1
        0x08000728:    e7f9        ..      B        0x800071e ; control + 902
    $d
        0x0800072a:    0000        ..      DCW    0
        0x0800072c:    20000148    H..     DCD    536871240
        0x08000730:    08001d40    @...    DCD    134225216
    $t
    i.dc_abs
    dc_abs
        0x08000734:    2800        .(      CMP      r0,#0
        0x08000736:    da00        ..      BGE      0x800073a ; dc_abs + 6
        0x08000738:    4240        @B      RSBS     r0,r0,#0
        0x0800073a:    4770        pG      BX       lr
    i.dc_both_still
    dc_both_still
        0x0800073c:    b510        ..      PUSH     {r4,lr}
        0x0800073e:    4604        .F      MOV      r4,r0
        0x08000740:    f000fbb0    ....    BL       dc_still ; 0x8000ea4
        0x08000744:    b128        (.      CBZ      r0,0x8000752 ; dc_both_still + 22
        0x08000746:    f8940044    ..D.    LDRB     r0,[r4,#0x44]
        0x0800074a:    0680        ..      LSLS     r0,r0,#26
        0x0800074c:    d501        ..      BPL      0x8000752 ; dc_both_still + 22
        0x0800074e:    2001        .       MOVS     r0,#1
        0x08000750:    bd10        ..      POP      {r4,pc}
        0x08000752:    2000        .       MOVS     r0,#0
        0x08000754:    bd10        ..      POP      {r4,pc}
    i.dc_bound
    dc_bound
        0x08000756:    4288        .B      CMP      r0,r1
        0x08000758:    dc02        ..      BGT      0x8000760 ; dc_bound + 10
        0x0800075a:    4249        IB      RSBS     r1,r1,#0
        0x0800075c:    4288        .B      CMP      r0,r1
        0x0800075e:    da00        ..      BGE      0x8000762 ; dc_bound + 12
        0x08000760:    4608        .F      MOV      r0,r1
        0x08000762:    4770        pG      BX       lr
    i.dc_command
    dc_command
        0x08000764:    e92d43f3    -..C    PUSH     {r0,r1,r4-r9,lr}
        0x08000768:    4d6a        jM      LDR      r5,[pc,#424] ; [0x8000914] = 0x20000148
        0x0800076a:    4606        .F      MOV      r6,r0
        0x0800076c:    b081        ..      SUB      sp,sp,#4
        0x0800076e:    6868        hh      LDR      r0,[r5,#4]
        0x08000770:    2804        .(      CMP      r0,#4
        0x08000772:    d102        ..      BNE      0x800077a ; dc_command + 22
        0x08000774:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x08000776:    2804        .(      CMP      r0,#4
        0x08000778:    d012        ..      BEQ      0x80007a0 ; dc_command + 60
        0x0800077a:    2700        .'      MOVS     r7,#0
        0x0800077c:    4630        0F      MOV      r0,r6
        0x0800077e:    f7ffffdd    ....    BL       dc_both_still ; 0x800073c
        0x08000782:    4680        .F      MOV      r8,r0
        0x08000784:    9802        ..      LDR      r0,[sp,#8]
        0x08000786:    f04f0900    O...    MOV      r9,#0
        0x0800078a:    f8104b01    ...K    LDRB     r4,[r0],#1
        0x0800078e:    9002        ..      STR      r0,[sp,#8]
        0x08000790:    2c4a        J,      CMP      r4,#0x4a
        0x08000792:    d007        ..      BEQ      0x80007a4 ; dc_command + 64
        0x08000794:    2101        .!      MOVS     r1,#1
        0x08000796:    2c48        H,      CMP      r4,#0x48
        0x08000798:    d02b        +.      BEQ      0x80007f2 ; dc_command + 142
        0x0800079a:    2c47        G,      CMP      r4,#0x47
        0x0800079c:    d031        1.      BEQ      0x8000802 ; dc_command + 158
        0x0800079e:    e046        F.      B        0x800082e ; dc_command + 202
        0x080007a0:    2701        .'      MOVS     r7,#1
        0x080007a2:    e7eb        ..      B        0x800077c ; dc_command + 24
        0x080007a4:    6828        (h      LDR      r0,[r5,#0]
        0x080007a6:    b3a8        ..      CBZ      r0,0x8000814 ; dc_command + 176
        0x080007a8:    6868        hh      LDR      r0,[r5,#4]
        0x080007aa:    b108        ..      CBZ      r0,0x80007b0 ; dc_command + 76
        0x080007ac:    2801        .(      CMP      r0,#1
        0x080007ae:    d13e        >.      BNE      0x800082e ; dc_command + 202
        0x080007b0:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x080007b2:    b108        ..      CBZ      r0,0x80007b8 ; dc_command + 84
        0x080007b4:    2801        .(      CMP      r0,#1
        0x080007b6:    d13a        :.      BNE      0x800082e ; dc_command + 202
        0x080007b8:    4630        0F      MOV      r0,r6
        0x080007ba:    f000f9d5    ....    BL       dc_open ; 0x8000b68
        0x080007be:    b348        H.      CBZ      r0,0x8000814 ; dc_command + 176
        0x080007c0:    4669        iF      MOV      r1,sp
        0x080007c2:    a802        ..      ADD      r0,sp,#8
        0x080007c4:    f000f9a8    ....    BL       dc_number ; 0x8000b18
        0x080007c8:    b320         .      CBZ      r0,0x8000814 ; dc_command + 176
        0x080007ca:    9802        ..      LDR      r0,[sp,#8]
        0x080007cc:    7800        .x      LDRB     r0,[r0,#0]
        0x080007ce:    bb08        ..      CBNZ     r0,0x8000814 ; dc_command + 176
        0x080007d0:    9800        ..      LDR      r0,[sp,#0]
        0x080007d2:    f7ffffaf    ....    BL       dc_abs ; 0x8000734
        0x080007d6:    f5b07f61    ..a.    CMP      r0,#0x384
        0x080007da:    dc28        (.      BGT      0x800082e ; dc_command + 202
        0x080007dc:    6868        hh      LDR      r0,[r5,#4]
        0x080007de:    b908        ..      CBNZ     r0,0x80007e4 ; dc_command + 128
        0x080007e0:    f8c5901c    ....    STR      r9,[r5,#0x1c]
        0x080007e4:    9800        ..      LDR      r0,[sp,#0]
        0x080007e6:    61a8        .a      STR      r0,[r5,#0x18]
        0x080007e8:    b100        ..      CBZ      r0,0x80007ec ; dc_command + 136
        0x080007ea:    2001        .       MOVS     r0,#1
        0x080007ec:    6068        h`      STR      r0,[r5,#4]
        0x080007ee:    e8bd83fe    ....    POP      {r1-r9,pc}
        0x080007f2:    7800        .x      LDRB     r0,[r0,#0]
        0x080007f4:    b970        p.      CBNZ     r0,0x8000814 ; dc_command + 176
        0x080007f6:    6828        (h      LDR      r0,[r5,#0]
        0x080007f8:    b160        `.      CBZ      r0,0x8000814 ; dc_command + 176
        0x080007fa:    6868        hh      LDR      r0,[r5,#4]
        0x080007fc:    b950        P.      CBNZ     r0,0x8000814 ; dc_command + 176
        0x080007fe:    67a9        .g      STR      r1,[r5,#0x78]
        0x08000800:    e7f5        ..      B        0x80007ee ; dc_command + 138
        0x08000802:    7800        .x      LDRB     r0,[r0,#0]
        0x08000804:    b930        0.      CBNZ     r0,0x8000814 ; dc_command + 176
        0x08000806:    6828        (h      LDR      r0,[r5,#0]
        0x08000808:    b120         .      CBZ      r0,0x8000814 ; dc_command + 176
        0x0800080a:    6fe8        .o      LDR      r0,[r5,#0x7c]
        0x0800080c:    b118        ..      CBZ      r0,0x8000816 ; dc_command + 178
        0x0800080e:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x08000812:    e7ec        ..      B        0x80007ee ; dc_command + 138
        0x08000814:    e00b        ..      B        0x800082e ; dc_command + 202
        0x08000816:    6868        hh      LDR      r0,[r5,#4]
        0x08000818:    b128        (.      CBZ      r0,0x8000826 ; dc_command + 194
        0x0800081a:    2802        .(      CMP      r0,#2
        0x0800081c:    d003        ..      BEQ      0x8000826 ; dc_command + 194
        0x0800081e:    2803        .(      CMP      r0,#3
        0x08000820:    d001        ..      BEQ      0x8000826 ; dc_command + 194
        0x08000822:    2804        .(      CMP      r0,#4
        0x08000824:    d1e3        ..      BNE      0x80007ee ; dc_command + 138
        0x08000826:    67e9        .g      STR      r1,[r5,#0x7c]
        0x08000828:    2800        .(      CMP      r0,#0
        0x0800082a:    d0e8        ..      BEQ      0x80007fe ; dc_command + 154
        0x0800082c:    e7df        ..      B        0x80007ee ; dc_command + 138
        0x0800082e:    f1b80f00    ....    CMP      r8,#0
        0x08000832:    d00e        ..      BEQ      0x8000852 ; dc_command + 238
        0x08000834:    9802        ..      LDR      r0,[sp,#8]
        0x08000836:    7800        .x      LDRB     r0,[r0,#0]
        0x08000838:    b958        X.      CBNZ     r0,0x8000852 ; dc_command + 238
        0x0800083a:    2c43        C,      CMP      r4,#0x43
        0x0800083c:    d002        ..      BEQ      0x8000844 ; dc_command + 224
        0x0800083e:    2c4f        O,      CMP      r4,#0x4f
        0x08000840:    d002        ..      BEQ      0x8000848 ; dc_command + 228
        0x08000842:    e006        ..      B        0x8000852 ; dc_command + 238
        0x08000844:    b9a7        ..      CBNZ     r7,0x8000870 ; dc_command + 268
        0x08000846:    e004        ..      B        0x8000852 ; dc_command + 238
        0x08000848:    b987        ..      CBNZ     r7,0x800086c ; dc_command + 264
        0x0800084a:    6868        hh      LDR      r0,[r5,#4]
        0x0800084c:    b908        ..      CBNZ     r0,0x8000852 ; dc_command + 238
        0x0800084e:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x08000850:    b160        `.      CBZ      r0,0x800086c ; dc_command + 264
        0x08000852:    6828        (h      LDR      r0,[r5,#0]
        0x08000854:    2800        .(      CMP      r0,#0
        0x08000856:    d0ca        ..      BEQ      0x80007ee ; dc_command + 138
        0x08000858:    6868        hh      LDR      r0,[r5,#4]
        0x0800085a:    2804        .(      CMP      r0,#4
        0x0800085c:    d001        ..      BEQ      0x8000862 ; dc_command + 254
        0x0800085e:    2800        .(      CMP      r0,#0
        0x08000860:    d1c5        ..      BNE      0x80007ee ; dc_command + 138
        0x08000862:    2c46        F,      CMP      r4,#0x46
        0x08000864:    d00c        ..      BEQ      0x8000880 ; dc_command + 284
        0x08000866:    2c4b        K,      CMP      r4,#0x4b
        0x08000868:    d00a        ..      BEQ      0x8000880 ; dc_command + 284
        0x0800086a:    e011        ..      B        0x8000890 ; dc_command + 300
        0x0800086c:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x08000870:    2c43        C,      CMP      r4,#0x43
        0x08000872:    d003        ..      BEQ      0x800087c ; dc_command + 280
        0x08000874:    2000        .       MOVS     r0,#0
        0x08000876:    f000fa35    ..5.    BL       dc_request_grip ; 0x8000ce4
        0x0800087a:    e7b8        ..      B        0x80007ee ; dc_command + 138
        0x0800087c:    2001        .       MOVS     r0,#1
        0x0800087e:    e7fa        ..      B        0x8000876 ; dc_command + 274
        0x08000880:    9902        ..      LDR      r1,[sp,#8]
        0x08000882:    7808        .x      LDRB     r0,[r1,#0]
        0x08000884:    2830        0(      CMP      r0,#0x30
        0x08000886:    d001        ..      BEQ      0x800088c ; dc_command + 296
        0x08000888:    2831        1(      CMP      r0,#0x31
        0x0800088a:    d101        ..      BNE      0x8000890 ; dc_command + 300
        0x0800088c:    7849        Ix      LDRB     r1,[r1,#1]
        0x0800088e:    b311        ..      CBZ      r1,0x80008d6 ; dc_command + 370
        0x08000890:    2c44        D,      CMP      r4,#0x44
        0x08000892:    d02d        -.      BEQ      0x80008f0 ; dc_command + 396
        0x08000894:    2c4d        M,      CMP      r4,#0x4d
        0x08000896:    d1aa        ..      BNE      0x80007ee ; dc_command + 138
        0x08000898:    2f00        ./      CMP      r7,#0
        0x0800089a:    d0a8        ..      BEQ      0x80007ee ; dc_command + 138
        0x0800089c:    f1b80f00    ....    CMP      r8,#0
        0x080008a0:    d0a5        ..      BEQ      0x80007ee ; dc_command + 138
        0x080008a2:    4630        0F      MOV      r0,r6
        0x080008a4:    f000f838    ..8.    BL       dc_gripped ; 0x8000918
        0x080008a8:    2800        .(      CMP      r0,#0
        0x080008aa:    d0a0        ..      BEQ      0x80007ee ; dc_command + 138
        0x080008ac:    6870        ph      LDR      r0,[r6,#4]
        0x080008ae:    6de9        .m      LDR      r1,[r5,#0x5c]
        0x080008b0:    4408        .D      ADD      r0,r0,r1
        0x080008b2:    f7ffff3f    ..?.    BL       dc_abs ; 0x8000734
        0x080008b6:    f5b06f87    ...o    CMP      r0,#0x438
        0x080008ba:    dc98        ..      BGT      0x80007ee ; dc_command + 138
        0x080008bc:    9802        ..      LDR      r0,[sp,#8]
        0x080008be:    f000f969    ..i.    BL       dc_path ; 0x8000b94
        0x080008c2:    9000        ..      STR      r0,[sp,#0]
        0x080008c4:    2800        .(      CMP      r0,#0
        0x080008c6:    d092        ..      BEQ      0x80007ee ; dc_command + 138
        0x080008c8:    4601        .F      MOV      r1,r0
        0x080008ca:    4630        0F      MOV      r0,r6
        0x080008cc:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x080008d0:    f000fa14    ....    BL       dc_start_path ; 0x8000cfc
        0x080008d4:    e78b        ..      B        0x80007ee ; dc_command + 138
        0x080008d6:    2c46        F,      CMP      r4,#0x46
        0x080008d8:    d006        ..      BEQ      0x80008e8 ; dc_command + 388
        0x080008da:    2110        .!      MOVS     r1,#0x10
        0x080008dc:    2831        1(      CMP      r0,#0x31
        0x080008de:    6da8        .m      LDR      r0,[r5,#0x58]
        0x080008e0:    d004        ..      BEQ      0x80008ec ; dc_command + 392
        0x080008e2:    4388        .C      BICS     r0,r0,r1
        0x080008e4:    65a8        .e      STR      r0,[r5,#0x58]
        0x080008e6:    e782        ..      B        0x80007ee ; dc_command + 138
        0x080008e8:    2108        .!      MOVS     r1,#8
        0x080008ea:    e7f7        ..      B        0x80008dc ; dc_command + 376
        0x080008ec:    4308        .C      ORRS     r0,r0,r1
        0x080008ee:    e7f9        ..      B        0x80008e4 ; dc_command + 384
        0x080008f0:    4669        iF      MOV      r1,sp
        0x080008f2:    a802        ..      ADD      r0,sp,#8
        0x080008f4:    f000f910    ....    BL       dc_number ; 0x8000b18
        0x080008f8:    2800        .(      CMP      r0,#0
        0x080008fa:    d08a        ..      BEQ      0x8000812 ; dc_command + 174
        0x080008fc:    9802        ..      LDR      r0,[sp,#8]
        0x080008fe:    7800        .x      LDRB     r0,[r0,#0]
        0x08000900:    2800        .(      CMP      r0,#0
        0x08000902:    d186        ..      BNE      0x8000812 ; dc_command + 174
        0x08000904:    9800        ..      LDR      r0,[sp,#0]
        0x08000906:    f7ffff15    ....    BL       dc_abs ; 0x8000734
        0x0800090a:    285a        Z(      CMP      r0,#0x5a
        0x0800090c:    dc8e        ..      BGT      0x800082c ; dc_command + 200
        0x0800090e:    9800        ..      LDR      r0,[sp,#0]
        0x08000910:    65e8        .e      STR      r0,[r5,#0x5c]
        0x08000912:    e76c        l.      B        0x80007ee ; dc_command + 138
    $d
        0x08000914:    20000148    H..     DCD    536871240
    $t
    i.dc_gripped
    dc_gripped
        0x08000918:    4908        .I      LDR      r1,[pc,#32] ; [0x800093c] = 0x20000148
        0x0800091a:    6d09        .m      LDR      r1,[r1,#0x50]
        0x0800091c:    b159        Y.      CBZ      r1,0x8000936 ; dc_gripped + 30
        0x0800091e:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000920:    b149        I.      CBZ      r1,0x8000936 ; dc_gripped + 30
        0x08000922:    6941        Ai      LDR      r1,[r0,#0x14]
        0x08000924:    b939        9.      CBNZ     r1,0x8000936 ; dc_gripped + 30
        0x08000926:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x08000928:    b129        ).      CBZ      r1,0x8000936 ; dc_gripped + 30
        0x0800092a:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x0800092e:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x08000932:    2801        .(      CMP      r0,#1
        0x08000934:    d000        ..      BEQ      0x8000938 ; dc_gripped + 32
        0x08000936:    2000        .       MOVS     r0,#0
        0x08000938:    4770        pG      BX       lr
    $d
        0x0800093a:    0000        ..      DCW    0
        0x0800093c:    20000148    H..     DCD    536871240
    $t
    i.dc_lock
    dc_lock
        0x08000940:    490b        .I      LDR      r1,[pc,#44] ; [0x8000970] = 0x20000148
        0x08000942:    684a        Jh      LDR      r2,[r1,#4]
        0x08000944:    2a06        .*      CMP      r2,#6
        0x08000946:    d000        ..      BEQ      0x800094a ; dc_lock + 10
        0x08000948:    6088        .`      STR      r0,[r1,#8]
        0x0800094a:    2006        .       MOVS     r0,#6
        0x0800094c:    6048        H`      STR      r0,[r1,#4]
        0x0800094e:    2000        .       MOVS     r0,#0
        0x08000950:    6548        He      STR      r0,[r1,#0x54]
        0x08000952:    6608        .f      STR      r0,[r1,#0x60]
        0x08000954:    f8c100a4    ....    STR      r0,[r1,#0xa4]
        0x08000958:    f8c100b0    ....    STR      r0,[r1,#0xb0]
        0x0800095c:    6188        .a      STR      r0,[r1,#0x18]
        0x0800095e:    6748        Hg      STR      r0,[r1,#0x74]
        0x08000960:    6708        .g      STR      r0,[r1,#0x70]
        0x08000962:    66c8        .f      STR      r0,[r1,#0x6c]
        0x08000964:    6688        .f      STR      r0,[r1,#0x68]
        0x08000966:    6648        Hf      STR      r0,[r1,#0x64]
        0x08000968:    67c8        .g      STR      r0,[r1,#0x7c]
        0x0800096a:    6788        .g      STR      r0,[r1,#0x78]
        0x0800096c:    4770        pG      BX       lr
    $d
        0x0800096e:    0000        ..      DCW    0
        0x08000970:    20000148    H..     DCD    536871240
    $t
    i.dc_motion
    dc_motion
        0x08000974:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x08000978:    4e66        fN      LDR      r6,[pc,#408] ; [0x8000b14] = 0x20000148
        0x0800097a:    4605        .F      MOV      r5,r0
        0x0800097c:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x08000980:    6a41        Aj      LDR      r1,[r0,#0x24]
        0x08000982:    6832        2h      LDR      r2,[r6,#0]
        0x08000984:    6840        @h      LDR      r0,[r0,#4]
        0x08000986:    b10a        ..      CBZ      r2,0x800098c ; dc_motion + 24
        0x08000988:    1a08        ..      SUBS     r0,r1,r0
        0x0800098a:    e000        ..      B        0x800098e ; dc_motion + 26
        0x0800098c:    1a40        @.      SUBS     r0,r0,r1
        0x0800098e:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x08000990:    1a40        @.      SUBS     r0,r0,r1
        0x08000992:    4681        .F      MOV      r9,r0
        0x08000994:    f7fffece    ....    BL       dc_abs ; 0x8000734
        0x08000998:    f04f0b00    O...    MOV      r11,#0
        0x0800099c:    2826        &(      CMP      r0,#0x26
        0x0800099e:    dd02        ..      BLE      0x80009a6 ; dc_motion + 50
        0x080009a0:    2001        .       MOVS     r0,#1
        0x080009a2:    6670        pf      STR      r0,[r6,#0x64]
        0x080009a4:    e00b        ..      B        0x80009be ; dc_motion + 74
        0x080009a6:    4648        HF      MOV      r0,r9
        0x080009a8:    f7fffec4    ....    BL       dc_abs ; 0x8000734
        0x080009ac:    2816        .(      CMP      r0,#0x16
        0x080009ae:    dc02        ..      BGT      0x80009b6 ; dc_motion + 66
        0x080009b0:    f8c6b064    ..d.    STR      r11,[r6,#0x64]
        0x080009b4:    e001        ..      B        0x80009ba ; dc_motion + 70
        0x080009b6:    6e70        pn      LDR      r0,[r6,#0x64]
        0x080009b8:    b908        ..      CBNZ     r0,0x80009be ; dc_motion + 74
        0x080009ba:    6960        `i      LDR      r0,[r4,#0x14]
        0x080009bc:    b100        ..      CBZ      r0,0x80009c0 ; dc_motion + 76
        0x080009be:    2001        .       MOVS     r0,#1
        0x080009c0:    66b0        .f      STR      r0,[r6,#0x68]
        0x080009c2:    4648        HF      MOV      r0,r9
        0x080009c4:    f7fffeb6    ....    BL       dc_abs ; 0x8000734
        0x080009c8:    2826        &(      CMP      r0,#0x26
        0x080009ca:    dd02        ..      BLE      0x80009d2 ; dc_motion + 94
        0x080009cc:    6f30        0o      LDR      r0,[r6,#0x70]
        0x080009ce:    1c40        @.      ADDS     r0,r0,#1
        0x080009d0:    e000        ..      B        0x80009d4 ; dc_motion + 96
        0x080009d2:    2000        .       MOVS     r0,#0
        0x080009d4:    6730        0g      STR      r0,[r6,#0x70]
        0x080009d6:    28dc        .(      CMP      r0,#0xdc
        0x080009d8:    db01        ..      BLT      0x80009de ; dc_motion + 106
        0x080009da:    2007        .       MOVS     r0,#7
        0x080009dc:    e01b        ..      B        0x8000a16 ; dc_motion + 162
        0x080009de:    6830        0h      LDR      r0,[r6,#0]
        0x080009e0:    b118        ..      CBZ      r0,0x80009ea ; dc_motion + 118
        0x080009e2:    f000f917    ....    BL       dc_plan ; 0x8000c14
        0x080009e6:    6e30        0n      LDR      r0,[r6,#0x60]
        0x080009e8:    e003        ..      B        0x80009f2 ; dc_motion + 126
        0x080009ea:    6820         h      LDR      r0,[r4,#0]
        0x080009ec:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x080009ee:    4408        .D      ADD      r0,r0,r1
        0x080009f0:    6630        0f      STR      r0,[r6,#0x60]
        0x080009f2:    6869        ih      LDR      r1,[r5,#4]
        0x080009f4:    eba00801    ....    SUB      r8,r0,r1
        0x080009f8:    6830        0h      LDR      r0,[r6,#0]
        0x080009fa:    b138        8.      CBZ      r0,0x8000a0c ; dc_motion + 152
        0x080009fc:    4640        @F      MOV      r0,r8
        0x080009fe:    f7fffe99    ....    BL       dc_abs ; 0x8000734
        0x08000a02:    282d        -(      CMP      r0,#0x2d
        0x08000a04:    dd02        ..      BLE      0x8000a0c ; dc_motion + 152
        0x08000a06:    6f70        po      LDR      r0,[r6,#0x74]
        0x08000a08:    1c40        @.      ADDS     r0,r0,#1
        0x08000a0a:    e000        ..      B        0x8000a0e ; dc_motion + 154
        0x08000a0c:    2000        .       MOVS     r0,#0
        0x08000a0e:    6770        pg      STR      r0,[r6,#0x74]
        0x08000a10:    28b4        .(      CMP      r0,#0xb4
        0x08000a12:    db04        ..      BLT      0x8000a1e ; dc_motion + 170
        0x08000a14:    2008        .       MOVS     r0,#8
        0x08000a16:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x08000a1a:    f7ffbf91    ....    B.W      dc_lock ; 0x8000940
        0x08000a1e:    6831        1h      LDR      r1,[r6,#0]
        0x08000a20:    b111        ..      CBZ      r1,0x8000a28 ; dc_motion + 180
        0x08000a22:    f8d600b0    ....    LDR      r0,[r6,#0xb0]
        0x08000a26:    e006        ..      B        0x8000a36 ; dc_motion + 194
        0x08000a28:    f8960058    ..X.    LDRB     r0,[r6,#0x58]
        0x08000a2c:    0700        ..      LSLS     r0,r0,#28
        0x08000a2e:    d501        ..      BPL      0x8000a34 ; dc_motion + 192
        0x08000a30:    6860        `h      LDR      r0,[r4,#4]
        0x08000a32:    e000        ..      B        0x8000a36 ; dc_motion + 194
        0x08000a34:    2000        .       MOVS     r0,#0
        0x08000a36:    f8962058    ..X     LDRB     r2,[r6,#0x58]
        0x08000a3a:    06d2        ..      LSLS     r2,r2,#27
        0x08000a3c:    d507        ..      BPL      0x8000a4e ; dc_motion + 218
        0x08000a3e:    b109        ..      CBZ      r1,0x8000a44 ; dc_motion + 208
        0x08000a40:    270a        .'      MOVS     r7,#0xa
        0x08000a42:    e001        ..      B        0x8000a48 ; dc_motion + 212
        0x08000a44:    f06f0709    o...    MVN      r7,#9
        0x08000a48:    fb07f709    ....    MUL      r7,r7,r9
        0x08000a4c:    e000        ..      B        0x8000a50 ; dc_motion + 220
        0x08000a4e:    2700        .'      MOVS     r7,#0
        0x08000a50:    6cf1        .l      LDR      r1,[r6,#0x4c]
        0x08000a52:    ebc002c0    ....    RSB      r2,r0,r0,LSL #3
        0x08000a56:    eba10181    ....    SUB      r1,r1,r1,LSL #2
        0x08000a5a:    eb010242    ..B.    ADD      r2,r1,r2,LSL #1
        0x08000a5e:    210a        .!      MOVS     r1,#0xa
        0x08000a60:    fb92f2f1    ....    SDIV     r2,r2,r1
        0x08000a64:    eb080148    ..H.    ADD      r1,r8,r8,LSL #1
        0x08000a68:    46b2        .F      MOV      r10,r6
        0x08000a6a:    eb0201c1    ....    ADD      r1,r2,r1,LSL #3
        0x08000a6e:    19ce        ..      ADDS     r6,r1,r7
        0x08000a70:    b950        P.      CBNZ     r0,0x8000a88 ; dc_motion + 276
        0x08000a72:    4640        @F      MOV      r0,r8
        0x08000a74:    f7fffe5e    ..^.    BL       dc_abs ; 0x8000734
        0x08000a78:    2801        .(      CMP      r0,#1
        0x08000a7a:    dc05        ..      BGT      0x8000a88 ; dc_motion + 276
        0x08000a7c:    4638        8F      MOV      r0,r7
        0x08000a7e:    f7fffe59    ..Y.    BL       dc_abs ; 0x8000734
        0x08000a82:    2814        .(      CMP      r0,#0x14
        0x08000a84:    dc00        ..      BGT      0x8000a88 ; dc_motion + 276
        0x08000a86:    2600        .&      MOVS     r6,#0
        0x08000a88:    f8da0068    ..h.    LDR      r0,[r10,#0x68]
        0x08000a8c:    4657        WF      MOV      r7,r10
        0x08000a8e:    b108        ..      CBZ      r0,0x8000a94 ; dc_motion + 288
        0x08000a90:    21e6        .!      MOVS     r1,#0xe6
        0x08000a92:    e001        ..      B        0x8000a98 ; dc_motion + 292
        0x08000a94:    f24031b6    @..1    MOV      r1,#0x3b6
        0x08000a98:    4630        0F      MOV      r0,r6
        0x08000a9a:    f7fffe5c    ..\.    BL       dc_bound ; 0x8000756
        0x08000a9e:    61b8        .a      STR      r0,[r7,#0x18]
        0x08000aa0:    6838        8h      LDR      r0,[r7,#0]
        0x08000aa2:    2800        .(      CMP      r0,#0
        0x08000aa4:    d031        1.      BEQ      0x8000b0a ; dc_motion + 406
        0x08000aa6:    e9d7012a    ..*.    LDRD     r0,r1,[r7,#0xa8]
        0x08000aaa:    eb0700c0    ....    ADD      r0,r7,r0,LSL #3
        0x08000aae:    f8d00084    ....    LDR      r0,[r0,#0x84]
        0x08000ab2:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x08000ab6:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x08000aba:    ebb10fc0    ....    CMP      r1,r0,LSL #3
        0x08000abe:    d124        $.      BNE      0x8000b0a ; dc_motion + 406
        0x08000ac0:    4640        @F      MOV      r0,r8
        0x08000ac2:    f7fffe37    ..7.    BL       dc_abs ; 0x8000734
        0x08000ac6:    2801        .(      CMP      r0,#1
        0x08000ac8:    dc1f        ..      BGT      0x8000b0a ; dc_motion + 406
        0x08000aca:    4648        HF      MOV      r0,r9
        0x08000acc:    f7fffe32    ..2.    BL       dc_abs ; 0x8000734
        0x08000ad0:    2801        .(      CMP      r0,#1
        0x08000ad2:    dc1a        ..      BGT      0x8000b0a ; dc_motion + 406
        0x08000ad4:    f000f9e6    ....    BL       dc_still ; 0x8000ea4
        0x08000ad8:    2800        .(      CMP      r0,#0
        0x08000ada:    d016        ..      BEQ      0x8000b0a ; dc_motion + 406
        0x08000adc:    6a28        (j      LDR      r0,[r5,#0x20]
        0x08000ade:    2800        .(      CMP      r0,#0
        0x08000ae0:    d013        ..      BEQ      0x8000b0a ; dc_motion + 406
        0x08000ae2:    68a0        .h      LDR      r0,[r4,#8]
        0x08000ae4:    2805        .(      CMP      r0,#5
        0x08000ae6:    d110        ..      BNE      0x8000b0a ; dc_motion + 406
        0x08000ae8:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000aec:    0680        ..      LSLS     r0,r0,#26
        0x08000aee:    d50c        ..      BPL      0x8000b0a ; dc_motion + 406
        0x08000af0:    f8d700a8    ....    LDR      r0,[r7,#0xa8]
        0x08000af4:    1c40        @.      ADDS     r0,r0,#1
        0x08000af6:    f8c700a8    ....    STR      r0,[r7,#0xa8]
        0x08000afa:    f8d710a4    ....    LDR      r1,[r7,#0xa4]
        0x08000afe:    4288        .B      CMP      r0,r1
        0x08000b00:    d103        ..      BNE      0x8000b0a ; dc_motion + 406
        0x08000b02:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x08000b04:    b118        ..      CBZ      r0,0x8000b0e ; dc_motion + 410
        0x08000b06:    f8c7b0a8    ....    STR      r11,[r7,#0xa8]
        0x08000b0a:    e8bd9ff0    ....    POP      {r4-r12,pc}
        0x08000b0e:    2004        .       MOVS     r0,#4
        0x08000b10:    6078        x`      STR      r0,[r7,#4]
        0x08000b12:    e7fa        ..      B        0x8000b0a ; dc_motion + 406
    $d
        0x08000b14:    20000148    H..     DCD    536871240
    $t
    i.dc_number
    dc_number
        0x08000b18:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08000b1a:    6802        .h      LDR      r2,[r0,#0]
        0x08000b1c:    2300        .#      MOVS     r3,#0
        0x08000b1e:    7814        .x      LDRB     r4,[r2,#0]
        0x08000b20:    2c2d        -,      CMP      r4,#0x2d
        0x08000b22:    d015        ..      BEQ      0x8000b50 ; dc_number + 56
        0x08000b24:    2600        .&      MOVS     r6,#0
        0x08000b26:    2400        .$      MOVS     r4,#0
        0x08000b28:    b106        ..      CBZ      r6,0x8000b2c ; dc_number + 20
        0x08000b2a:    1c52        R.      ADDS     r2,r2,#1
        0x08000b2c:    f06f072f    o./.    MVN      r7,#0x2f
        0x08000b30:    7815        .x      LDRB     r5,[r2,#0]
        0x08000b32:    f1a50c30    ..0.    SUB      r12,r5,#0x30
        0x08000b36:    f1bc0f09    ....    CMP      r12,#9
        0x08000b3a:    d80b        ..      BHI      0x8000b54 ; dc_number + 60
        0x08000b3c:    1c64        d.      ADDS     r4,r4,#1
        0x08000b3e:    2c04        .,      CMP      r4,#4
        0x08000b40:    dc0f        ..      BGT      0x8000b62 ; dc_number + 74
        0x08000b42:    eb030383    ....    ADD      r3,r3,r3,LSL #2
        0x08000b46:    eb070343    ..C.    ADD      r3,r7,r3,LSL #1
        0x08000b4a:    442b        +D      ADD      r3,r3,r5
        0x08000b4c:    1c52        R.      ADDS     r2,r2,#1
        0x08000b4e:    e7ef        ..      B        0x8000b30 ; dc_number + 24
        0x08000b50:    2601        .&      MOVS     r6,#1
        0x08000b52:    e7e8        ..      B        0x8000b26 ; dc_number + 14
        0x08000b54:    b12c        ,.      CBZ      r4,0x8000b62 ; dc_number + 74
        0x08000b56:    6002        .`      STR      r2,[r0,#0]
        0x08000b58:    b106        ..      CBZ      r6,0x8000b5c ; dc_number + 68
        0x08000b5a:    425b        [B      RSBS     r3,r3,#0
        0x08000b5c:    2001        .       MOVS     r0,#1
        0x08000b5e:    600b        .`      STR      r3,[r1,#0]
        0x08000b60:    bdf0        ..      POP      {r4-r7,pc}
        0x08000b62:    2000        .       MOVS     r0,#0
        0x08000b64:    bdf0        ..      POP      {r4-r7,pc}
        0x08000b66:    0000        ..      MOVS     r0,r0
    i.dc_open
    dc_open
        0x08000b68:    4909        .I      LDR      r1,[pc,#36] ; [0x8000b90] = 0x20000148
        0x08000b6a:    6d09        .m      LDR      r1,[r1,#0x50]
        0x08000b6c:    b959        Y.      CBNZ     r1,0x8000b86 ; dc_open + 30
        0x08000b6e:    6941        Ai      LDR      r1,[r0,#0x14]
        0x08000b70:    b149        I.      CBZ      r1,0x8000b86 ; dc_open + 30
        0x08000b72:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000b74:    b939        9.      CBNZ     r1,0x8000b86 ; dc_open + 30
        0x08000b76:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x08000b78:    b929        ).      CBNZ     r1,0x8000b86 ; dc_open + 30
        0x08000b7a:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x08000b7e:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x08000b82:    2802        .(      CMP      r0,#2
        0x08000b84:    d001        ..      BEQ      0x8000b8a ; dc_open + 34
        0x08000b86:    2000        .       MOVS     r0,#0
        0x08000b88:    4770        pG      BX       lr
        0x08000b8a:    2001        .       MOVS     r0,#1
        0x08000b8c:    4770        pG      BX       lr
    $d
        0x08000b8e:    0000        ..      DCW    0
        0x08000b90:    20000148    H..     DCD    536871240
    $t
    i.dc_path
    dc_path
        0x08000b94:    b571        q.      PUSH     {r0,r4-r6,lr}
        0x08000b96:    4d1e        .M      LDR      r5,[pc,#120] ; [0x8000c10] = 0x20000148
        0x08000b98:    b083        ..      SUB      sp,sp,#0xc
        0x08000b9a:    2400        .$      MOVS     r4,#0
        0x08000b9c:    f44f6687    O..f    MOV      r6,#0x438
        0x08000ba0:    4669        iF      MOV      r1,sp
        0x08000ba2:    a803        ..      ADD      r0,sp,#0xc
        0x08000ba4:    f7ffffb8    ....    BL       dc_number ; 0x8000b18
        0x08000ba8:    b378        x.      CBZ      r0,0x8000c0a ; dc_path + 118
        0x08000baa:    9800        ..      LDR      r0,[sp,#0]
        0x08000bac:    f7fffdc2    ....    BL       dc_abs ; 0x8000734
        0x08000bb0:    42b0        .B      CMP      r0,r6
        0x08000bb2:    dc2a        *.      BGT      0x8000c0a ; dc_path + 118
        0x08000bb4:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x08000bb6:    9900        ..      LDR      r1,[sp,#0]
        0x08000bb8:    4408        .D      ADD      r0,r0,r1
        0x08000bba:    f7fffdbb    ....    BL       dc_abs ; 0x8000734
        0x08000bbe:    42b0        .B      CMP      r0,r6
        0x08000bc0:    dc23        #.      BGT      0x8000c0a ; dc_path + 118
        0x08000bc2:    9803        ..      LDR      r0,[sp,#0xc]
        0x08000bc4:    f8101b01    ....    LDRB     r1,[r0],#1
        0x08000bc8:    9003        ..      STR      r0,[sp,#0xc]
        0x08000bca:    292c        ,)      CMP      r1,#0x2c
        0x08000bcc:    d11d        ..      BNE      0x8000c0a ; dc_path + 118
        0x08000bce:    a901        ..      ADD      r1,sp,#4
        0x08000bd0:    a803        ..      ADD      r0,sp,#0xc
        0x08000bd2:    f7ffffa1    ....    BL       dc_number ; 0x8000b18
        0x08000bd6:    b1c0        ..      CBZ      r0,0x8000c0a ; dc_path + 118
        0x08000bd8:    9801        ..      LDR      r0,[sp,#4]
        0x08000bda:    281e        .(      CMP      r0,#0x1e
        0x08000bdc:    db15        ..      BLT      0x8000c0a ; dc_path + 118
        0x08000bde:    f5b07f16    ....    CMP      r0,#0x258
        0x08000be2:    dc12        ..      BGT      0x8000c0a ; dc_path + 118
        0x08000be4:    eb0501c4    ....    ADD      r1,r5,r4,LSL #3
        0x08000be8:    9a00        ..      LDR      r2,[sp,#0]
        0x08000bea:    e9c12021    ..!     STRD     r2,r0,[r1,#0x84]
        0x08000bee:    9903        ..      LDR      r1,[sp,#0xc]
        0x08000bf0:    7808        .x      LDRB     r0,[r1,#0]
        0x08000bf2:    b120         .      CBZ      r0,0x8000bfe ; dc_path + 106
        0x08000bf4:    1c49        I.      ADDS     r1,r1,#1
        0x08000bf6:    9103        ..      STR      r1,[sp,#0xc]
        0x08000bf8:    283b        ;(      CMP      r0,#0x3b
        0x08000bfa:    d106        ..      BNE      0x8000c0a ; dc_path + 118
        0x08000bfc:    e002        ..      B        0x8000c04 ; dc_path + 112
        0x08000bfe:    1c60        `.      ADDS     r0,r4,#1
        0x08000c00:    b004        ..      ADD      sp,sp,#0x10
        0x08000c02:    bd70        p.      POP      {r4-r6,pc}
        0x08000c04:    1c64        d.      ADDS     r4,r4,#1
        0x08000c06:    2c04        .,      CMP      r4,#4
        0x08000c08:    dbca        ..      BLT      0x8000ba0 ; dc_path + 12
        0x08000c0a:    2000        .       MOVS     r0,#0
        0x08000c0c:    e7f8        ..      B        0x8000c00 ; dc_path + 108
    $d
        0x08000c0e:    0000        ..      DCW    0
        0x08000c10:    20000148    H..     DCD    536871240
    $t
    i.dc_plan
    dc_plan
        0x08000c14:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08000c18:    4d30        0M      LDR      r5,[pc,#192] ; [0x8000cdc] = 0x20000148
        0x08000c1a:    f8d500a8    ....    LDR      r0,[r5,#0xa8]
        0x08000c1e:    f8d510ac    ....    LDR      r1,[r5,#0xac]
        0x08000c22:    eb0506c0    ....    ADD      r6,r5,r0,LSL #3
        0x08000c26:    f8560f84    V...    LDR      r0,[r6,#0x84]!
        0x08000c2a:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x08000c2e:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x08000c32:    ebc108c0    ....    RSB      r8,r1,r0,LSL #3
        0x08000c36:    4628        (F      MOV      r0,r5
        0x08000c38:    6ea9        .n      LDR      r1,[r5,#0x68]
        0x08000c3a:    f8d020a8    ...     LDR      r2,[r0,#0xa8]
        0x08000c3e:    eb0000c2    ....    ADD      r0,r0,r2,LSL #3
        0x08000c42:    f8d07088    ...p    LDR      r7,[r0,#0x88]
        0x08000c46:    b111        ..      CBZ      r1,0x8000c4e ; dc_plan + 58
        0x08000c48:    2fa0        ./      CMP      r7,#0xa0
        0x08000c4a:    dd00        ..      BLE      0x8000c4e ; dc_plan + 58
        0x08000c4c:    27a0        .'      MOVS     r7,#0xa0
        0x08000c4e:    f8d500b0    ....    LDR      r0,[r5,#0xb0]
        0x08000c52:    f7fffd6f    ..o.    BL       dc_abs ; 0x8000734
        0x08000c56:    4604        .F      MOV      r4,r0
        0x08000c58:    4640        @F      MOV      r0,r8
        0x08000c5a:    f7fffd6b    ..k.    BL       dc_abs ; 0x8000734
        0x08000c5e:    eb000140    ..@.    ADD      r1,r0,r0,LSL #1
        0x08000c62:    fb04f004    ....    MUL      r0,r4,r4
        0x08000c66:    ebb00f41    ..A.    CMP      r0,r1,LSL #1
        0x08000c6a:    da01        ..      BGE      0x8000c70 ; dc_plan + 92
        0x08000c6c:    42bc        .B      CMP      r4,r7
        0x08000c6e:    dd05        ..      BLE      0x8000c7c ; dc_plan + 104
        0x08000c70:    2c03        .,      CMP      r4,#3
        0x08000c72:    dd01        ..      BLE      0x8000c78 ; dc_plan + 100
        0x08000c74:    1ee4        ..      SUBS     r4,r4,#3
        0x08000c76:    e006        ..      B        0x8000c86 ; dc_plan + 114
        0x08000c78:    2400        .$      MOVS     r4,#0
        0x08000c7a:    e004        ..      B        0x8000c86 ; dc_plan + 114
        0x08000c7c:    4639        9F      MOV      r1,r7
        0x08000c7e:    1ce0        ..      ADDS     r0,r4,#3
        0x08000c80:    f7fffd69    ..i.    BL       dc_bound ; 0x8000756
        0x08000c84:    4604        .F      MOV      r4,r0
        0x08000c86:    4640        @F      MOV      r0,r8
        0x08000c88:    f7fffd54    ..T.    BL       dc_abs ; 0x8000734
        0x08000c8c:    42a0        .B      CMP      r0,r4
        0x08000c8e:    dc0b        ..      BGT      0x8000ca8 ; dc_plan + 148
        0x08000c90:    6830        0h      LDR      r0,[r6,#0]
        0x08000c92:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000c96:    4348        HC      MULS     r0,r1,r0
        0x08000c98:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000c9c:    2000        .       MOVS     r0,#0
        0x08000c9e:    f8c500b0    ....    STR      r0,[r5,#0xb0]
        0x08000ca2:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000ca6:    e00a        ..      B        0x8000cbe ; dc_plan + 170
        0x08000ca8:    f1b80f00    ....    CMP      r8,#0
        0x08000cac:    da00        ..      BGE      0x8000cb0 ; dc_plan + 156
        0x08000cae:    4264        dB      RSBS     r4,r4,#0
        0x08000cb0:    f8c540b0    ...@    STR      r4,[r5,#0xb0]
        0x08000cb4:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000cb8:    4420         D      ADD      r0,r0,r4
        0x08000cba:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000cbe:    2800        .(      CMP      r0,#0
        0x08000cc0:    da01        ..      BGE      0x8000cc6 ; dc_plan + 178
        0x08000cc2:    4907        .I      LDR      r1,[pc,#28] ; [0x8000ce0] = 0xfffffe0c
        0x08000cc4:    e001        ..      B        0x8000cca ; dc_plan + 182
        0x08000cc6:    f44f71fa    O..q    MOV      r1,#0x1f4
        0x08000cca:    4408        .D      ADD      r0,r0,r1
        0x08000ccc:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000cd0:    fb90f0f1    ....    SDIV     r0,r0,r1
        0x08000cd4:    6628        (f      STR      r0,[r5,#0x60]
        0x08000cd6:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08000cda:    0000        ..      DCW    0
        0x08000cdc:    20000148    H..     DCD    536871240
        0x08000ce0:    fffffe0c    ....    DCD    4294966796
    $t
    i.dc_request_grip
    dc_request_grip
        0x08000ce4:    4904        .I      LDR      r1,[pc,#16] ; [0x8000cf8] = 0x20000148
        0x08000ce6:    6d0a        .m      LDR      r2,[r1,#0x50]
        0x08000ce8:    4282        .B      CMP      r2,r0
        0x08000cea:    d003        ..      BEQ      0x8000cf4 ; dc_request_grip + 16
        0x08000cec:    6508        .e      STR      r0,[r1,#0x50]
        0x08000cee:    f2475030    G.0P    MOV      r0,#0x7530
        0x08000cf2:    6548        He      STR      r0,[r1,#0x54]
        0x08000cf4:    4770        pG      BX       lr
    $d
        0x08000cf6:    0000        ..      DCW    0
        0x08000cf8:    20000148    H..     DCD    536871240
    $t
    i.dc_start_path
    dc_start_path
        0x08000cfc:    4a07        .J      LDR      r2,[pc,#28] ; [0x8000d1c] = 0x20000148
        0x08000cfe:    2305        .#      MOVS     r3,#5
        0x08000d00:    6053        S`      STR      r3,[r2,#4]
        0x08000d02:    6840        @h      LDR      r0,[r0,#4]
        0x08000d04:    f44f737a    O.zs    MOV      r3,#0x3e8
        0x08000d08:    4358        XC      MULS     r0,r3,r0
        0x08000d0a:    f8c200ac    ....    STR      r0,[r2,#0xac]
        0x08000d0e:    2000        .       MOVS     r0,#0
        0x08000d10:    f8c200b0    ....    STR      r0,[r2,#0xb0]
        0x08000d14:    e9c21029    ..).    STRD     r1,r0,[r2,#0xa4]
        0x08000d18:    4770        pG      BX       lr
    $d
        0x08000d1a:    0000        ..      DCW    0
        0x08000d1c:    20000148    H..     DCD    536871240
    $t
    i.dc_step
    dc_step
        0x08000d20:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08000d24:    4d5e        ^M      LDR      r5,[pc,#376] ; [0x8000ea0] = 0x20000148
        0x08000d26:    4607        .F      MOV      r7,r0
        0x08000d28:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x08000d2c:    4628        (F      MOV      r0,r5
        0x08000d2e:    4689        .F      MOV      r9,r1
        0x08000d30:    6829        )h      LDR      r1,[r5,#0]
        0x08000d32:    6840        @h      LDR      r0,[r0,#4]
        0x08000d34:    f04f0804    O...    MOV      r8,#4
        0x08000d38:    2600        .&      MOVS     r6,#0
        0x08000d3a:    b969        i.      CBNZ     r1,0x8000d58 ; dc_step + 56
        0x08000d3c:    6a39        9j      LDR      r1,[r7,#0x20]
        0x08000d3e:    b159        Y.      CBZ      r1,0x8000d58 ; dc_step + 56
        0x08000d40:    f8941020    .. .    LDRB     r1,[r4,#0x20]
        0x08000d44:    f0010118    ....    AND      r1,r1,#0x18
        0x08000d48:    65a9        .e      STR      r1,[r5,#0x58]
        0x08000d4a:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08000d4c:    65e9        .e      STR      r1,[r5,#0x5c]
        0x08000d4e:    b150        P.      CBZ      r0,0x8000d66 ; dc_step + 70
        0x08000d50:    2804        .(      CMP      r0,#4
        0x08000d52:    d02f        /.      BEQ      0x8000db4 ; dc_step + 148
        0x08000d54:    2805        .(      CMP      r0,#5
        0x08000d56:    d037        7.      BEQ      0x8000dc8 ; dc_step + 168
        0x08000d58:    2802        .(      CMP      r0,#2
        0x08000d5a:    d00e        ..      BEQ      0x8000d7a ; dc_step + 90
        0x08000d5c:    2803        .(      CMP      r0,#3
        0x08000d5e:    d00c        ..      BEQ      0x8000d7a ; dc_step + 90
        0x08000d60:    2801        .(      CMP      r0,#1
        0x08000d62:    d00a        ..      BEQ      0x8000d7a ; dc_step + 90
        0x08000d64:    e010        ..      B        0x8000d88 ; dc_step + 104
        0x08000d66:    68a0        .h      LDR      r0,[r4,#8]
        0x08000d68:    2803        .(      CMP      r0,#3
        0x08000d6a:    d140        @.      BNE      0x8000dee ; dc_step + 206
        0x08000d6c:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000d70:    07c0        ..      LSLS     r0,r0,#31
        0x08000d72:    d03c        <.      BEQ      0x8000dee ; dc_step + 206
        0x08000d74:    2002        .       MOVS     r0,#2
        0x08000d76:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000d78:    6068        h`      STR      r0,[r5,#4]
        0x08000d7a:    4638        8F      MOV      r0,r7
        0x08000d7c:    f7fffef4    ....    BL       dc_open ; 0x8000b68
        0x08000d80:    b360        `.      CBZ      r0,0x8000ddc ; dc_step + 188
        0x08000d82:    6868        hh      LDR      r0,[r5,#4]
        0x08000d84:    2801        .(      CMP      r0,#1
        0x08000d86:    d02b        +.      BEQ      0x8000de0 ; dc_step + 192
        0x08000d88:    6868        hh      LDR      r0,[r5,#4]
        0x08000d8a:    2802        .(      CMP      r0,#2
        0x08000d8c:    d031        1.      BEQ      0x8000df2 ; dc_step + 210
        0x08000d8e:    2803        .(      CMP      r0,#3
        0x08000d90:    d05e        ^.      BEQ      0x8000e50 ; dc_step + 304
        0x08000d92:    2804        .(      CMP      r0,#4
        0x08000d94:    d001        ..      BEQ      0x8000d9a ; dc_step + 122
        0x08000d96:    2805        .(      CMP      r0,#5
        0x08000d98:    d129        ).      BNE      0x8000dee ; dc_step + 206
        0x08000d9a:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000d9e:    07c0        ..      LSLS     r0,r0,#31
        0x08000da0:    d02c        ,.      BEQ      0x8000dfc ; dc_step + 220
        0x08000da2:    68a0        .h      LDR      r0,[r4,#8]
        0x08000da4:    2804        .(      CMP      r0,#4
        0x08000da6:    d06d        m.      BEQ      0x8000e84 ; dc_step + 356
        0x08000da8:    2805        .(      CMP      r0,#5
        0x08000daa:    d06b        k.      BEQ      0x8000e84 ; dc_step + 356
        0x08000dac:    6869        ih      LDR      r1,[r5,#4]
        0x08000dae:    2904        .)      CMP      r1,#4
        0x08000db0:    d124        $.      BNE      0x8000dfc ; dc_step + 220
        0x08000db2:    e061        a.      B        0x8000e78 ; dc_step + 344
        0x08000db4:    68a0        .h      LDR      r0,[r4,#8]
        0x08000db6:    2805        .(      CMP      r0,#5
        0x08000db8:    d1ef        ..      BNE      0x8000d9a ; dc_step + 122
        0x08000dba:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000dbe:    07c0        ..      LSLS     r0,r0,#31
        0x08000dc0:    d01c        ..      BEQ      0x8000dfc ; dc_step + 220
        0x08000dc2:    2005        .       MOVS     r0,#5
        0x08000dc4:    6068        h`      STR      r0,[r5,#4]
        0x08000dc6:    e7e8        ..      B        0x8000d9a ; dc_step + 122
        0x08000dc8:    68a0        .h      LDR      r0,[r4,#8]
        0x08000dca:    2804        .(      CMP      r0,#4
        0x08000dcc:    d1e5        ..      BNE      0x8000d9a ; dc_step + 122
        0x08000dce:    672e        .g      STR      r6,[r5,#0x70]
        0x08000dd0:    66ae        .f      STR      r6,[r5,#0x68]
        0x08000dd2:    666e        nf      STR      r6,[r5,#0x64]
        0x08000dd4:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000dd8:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000dda:    e7de        ..      B        0x8000d9a ; dc_step + 122
        0x08000ddc:    2005        .       MOVS     r0,#5
        0x08000dde:    e02f        /.      B        0x8000e40 ; dc_step + 288
        0x08000de0:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000de2:    1c40        @.      ADDS     r0,r0,#1
        0x08000de4:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000de6:    28c8        .(      CMP      r0,#0xc8
        0x08000de8:    dd01        ..      BLE      0x8000dee ; dc_step + 206
        0x08000dea:    606e        n`      STR      r6,[r5,#4]
        0x08000dec:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000dee:    e8bd87f0    ....    POP      {r4-r10,pc}
        0x08000df2:    6828        (h      LDR      r0,[r5,#0]
        0x08000df4:    b920         .      CBNZ     r0,0x8000e00 ; dc_step + 224
        0x08000df6:    68a0        .h      LDR      r0,[r4,#8]
        0x08000df8:    2803        .(      CMP      r0,#3
        0x08000dfa:    d001        ..      BEQ      0x8000e00 ; dc_step + 224
        0x08000dfc:    2002        .       MOVS     r0,#2
        0x08000dfe:    e01f        ..      B        0x8000e40 ; dc_step + 288
        0x08000e00:    68b8        .h      LDR      r0,[r7,#8]
        0x08000e02:    b1a8        ..      CBZ      r0,0x8000e30 ; dc_step + 272
        0x08000e04:    2101        .!      MOVS     r1,#1
        0x08000e06:    f8c91028    ..(.    STR      r1,[r9,#0x28]
        0x08000e0a:    6828        (h      LDR      r0,[r5,#0]
        0x08000e0c:    b108        ..      CBZ      r0,0x8000e12 ; dc_step + 242
        0x08000e0e:    2003        .       MOVS     r0,#3
        0x08000e10:    e000        ..      B        0x8000e14 ; dc_step + 244
        0x08000e12:    2004        .       MOVS     r0,#4
        0x08000e14:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000e16:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000e18:    612e        .a      STR      r6,[r5,#0x10]
        0x08000e1a:    64ee        .d      STR      r6,[r5,#0x4c]
        0x08000e1c:    616e        na      STR      r6,[r5,#0x14]
        0x08000e1e:    6068        h`      STR      r0,[r5,#4]
        0x08000e20:    2000        .       MOVS     r0,#0
        0x08000e22:    eb050180    ....    ADD      r1,r5,r0,LSL #2
        0x08000e26:    1c40        @.      ADDS     r0,r0,#1
        0x08000e28:    620e        .b      STR      r6,[r1,#0x20]
        0x08000e2a:    280a        .(      CMP      r0,#0xa
        0x08000e2c:    dbf9        ..      BLT      0x8000e22 ; dc_step + 258
        0x08000e2e:    e7de        ..      B        0x8000dee ; dc_step + 206
        0x08000e30:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000e32:    f64e2160    N.`!    MOV      r1,#0xea60
        0x08000e36:    1c40        @.      ADDS     r0,r0,#1
        0x08000e38:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000e3a:    4288        .B      CMP      r0,r1
        0x08000e3c:    dd04        ..      BLE      0x8000e48 ; dc_step + 296
        0x08000e3e:    2004        .       MOVS     r0,#4
        0x08000e40:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000e44:    f7ffbd7c    ..|.    B.W      dc_lock ; 0x8000940
        0x08000e48:    f06f0081    o...    MVN      r0,#0x81
        0x08000e4c:    61a8        .a      STR      r0,[r5,#0x18]
        0x08000e4e:    e7ce        ..      B        0x8000dee ; dc_step + 206
        0x08000e50:    6a38        8j      LDR      r0,[r7,#0x20]
        0x08000e52:    b148        H.      CBZ      r0,0x8000e68 ; dc_step + 328
        0x08000e54:    68a0        .h      LDR      r0,[r4,#8]
        0x08000e56:    2804        .(      CMP      r0,#4
        0x08000e58:    d106        ..      BNE      0x8000e68 ; dc_step + 328
        0x08000e5a:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000e5e:    07c0        ..      LSLS     r0,r0,#31
        0x08000e60:    d002        ..      BEQ      0x8000e68 ; dc_step + 328
        0x08000e62:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000e66:    e7c2        ..      B        0x8000dee ; dc_step + 206
        0x08000e68:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000e6a:    f64e217e    N.~!    MOV      r1,#0xea7e
        0x08000e6e:    1c40        @.      ADDS     r0,r0,#1
        0x08000e70:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000e72:    4288        .B      CMP      r0,r1
        0x08000e74:    dce3        ..      BGT      0x8000e3e ; dc_step + 286
        0x08000e76:    e7ba        ..      B        0x8000dee ; dc_step + 206
        0x08000e78:    6829        )h      LDR      r1,[r5,#0]
        0x08000e7a:    2900        .)      CMP      r1,#0
        0x08000e7c:    d1be        ..      BNE      0x8000dfc ; dc_step + 220
        0x08000e7e:    2803        .(      CMP      r0,#3
        0x08000e80:    d1bc        ..      BNE      0x8000dfc ; dc_step + 220
        0x08000e82:    e7b4        ..      B        0x8000dee ; dc_step + 206
        0x08000e84:    6868        hh      LDR      r0,[r5,#4]
        0x08000e86:    2805        .(      CMP      r0,#5
        0x08000e88:    d1b1        ..      BNE      0x8000dee ; dc_step + 206
        0x08000e8a:    4638        8F      MOV      r0,r7
        0x08000e8c:    f7fffd44    ..D.    BL       dc_gripped ; 0x8000918
        0x08000e90:    2800        .(      CMP      r0,#0
        0x08000e92:    d0a3        ..      BEQ      0x8000ddc ; dc_step + 188
        0x08000e94:    4638        8F      MOV      r0,r7
        0x08000e96:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000e9a:    f7ffbd6b    ..k.    B.W      dc_motion ; 0x8000974
    $d
        0x08000e9e:    0000        ..      DCW    0
        0x08000ea0:    20000148    H..     DCD    536871240
    $t
    i.dc_still
    dc_still
        0x08000ea4:    4804        .H      LDR      r0,[pc,#16] ; [0x8000eb8] = 0x20000148
        0x08000ea6:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000ea8:    291e        .)      CMP      r1,#0x1e
        0x08000eaa:    db01        ..      BLT      0x8000eb0 ; dc_still + 12
        0x08000eac:    6980        .i      LDR      r0,[r0,#0x18]
        0x08000eae:    b108        ..      CBZ      r0,0x8000eb4 ; dc_still + 16
        0x08000eb0:    2000        .       MOVS     r0,#0
        0x08000eb2:    4770        pG      BX       lr
        0x08000eb4:    2001        .       MOVS     r0,#1
        0x08000eb6:    4770        pG      BX       lr
    $d
        0x08000eb8:    20000148    H..     DCD    536871240
    $t
    i.debounce
    debounce
        0x08000ebc:    b510        ..      PUSH     {r4,lr}
        0x08000ebe:    6814        .h      LDR      r4,[r2,#0]
        0x08000ec0:    4284        .B      CMP      r4,r0
        0x08000ec2:    d003        ..      BEQ      0x8000ecc ; debounce + 16
        0x08000ec4:    6010        .`      STR      r0,[r2,#0]
        0x08000ec6:    2001        .       MOVS     r0,#1
        0x08000ec8:    6018        .`      STR      r0,[r3,#0]
        0x08000eca:    e007        ..      B        0x8000edc ; debounce + 32
        0x08000ecc:    681a        .h      LDR      r2,[r3,#0]
        0x08000ece:    2a0c        .*      CMP      r2,#0xc
        0x08000ed0:    d204        ..      BCS      0x8000edc ; debounce + 32
        0x08000ed2:    1c52        R.      ADDS     r2,r2,#1
        0x08000ed4:    601a        .`      STR      r2,[r3,#0]
        0x08000ed6:    2a0c        .*      CMP      r2,#0xc
        0x08000ed8:    d100        ..      BNE      0x8000edc ; debounce + 32
        0x08000eda:    6008        .`      STR      r0,[r1,#0]
        0x08000edc:    6808        .h      LDR      r0,[r1,#0]
        0x08000ede:    bd10        ..      POP      {r4,pc}
    i.draw_run
    draw_run
        0x08000ee0:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08000ee2:    4614        .F      MOV      r4,r2
        0x08000ee4:    b09d        ..      SUB      sp,sp,#0x74
        0x08000ee6:    22b0        ."      MOVS     r2,#0xb0
        0x08000ee8:    eb010141    ..A.    ADD      r1,r1,r1,LSL #1
        0x08000eec:    eb020040    ..@.    ADD      r0,r2,r0,LSL #1
        0x08000ef0:    0049        I.      LSLS     r1,r1,#1
        0x08000ef2:    f88d006c    ..l.    STRB     r0,[sp,#0x6c]
        0x08000ef6:    f001000f    ....    AND      r0,r1,#0xf
        0x08000efa:    f88d006d    ..m.    STRB     r0,[sp,#0x6d]
        0x08000efe:    2010        .       MOVS     r0,#0x10
        0x08000f00:    eb001011    ....    ADD      r0,r0,r1,LSR #4
        0x08000f04:    f88d006e    ..n.    STRB     r0,[sp,#0x6e]
        0x08000f08:    2200        ."      MOVS     r2,#0
        0x08000f0a:    4f23        #O      LDR      r7,[pc,#140] ; [0x8000f98] = 0x8001d7c
        0x08000f0c:    e02f        /.      B        0x8000f6e ; draw_run + 142
        0x08000f0e:    eb020142    ..B.    ADD      r1,r2,r2,LSL #1
        0x08000f12:    466d        mF      MOV      r5,sp
        0x08000f14:    5c98        .\      LDRB     r0,[r3,r2]
        0x08000f16:    eb050641    ..A.    ADD      r6,r5,r1,LSL #1
        0x08000f1a:    2100        .!      MOVS     r1,#0
        0x08000f1c:    f1a00530    ..0.    SUB      r5,r0,#0x30
        0x08000f20:    2d09        .-      CMP      r5,#9
        0x08000f22:    d804        ..      BHI      0x8000f2e ; draw_run + 78
        0x08000f24:    eb000080    ....    ADD      r0,r0,r0,LSL #2
        0x08000f28:    19c1        ..      ADDS     r1,r0,r7
        0x08000f2a:    39f0        .9      SUBS     r1,r1,#0xf0
        0x08000f2c:    e013        ..      B        0x8000f56 ; draw_run + 118
        0x08000f2e:    f1a00541    ..A.    SUB      r5,r0,#0x41
        0x08000f32:    2d19        .-      CMP      r5,#0x19
        0x08000f34:    d805        ..      BHI      0x8000f42 ; draw_run + 98
        0x08000f36:    eb000080    ....    ADD      r0,r0,r0,LSL #2
        0x08000f3a:    19c1        ..      ADDS     r1,r0,r7
        0x08000f3c:    f2a11113    ....    SUB      r1,r1,#0x113
        0x08000f40:    e009        ..      B        0x8000f56 ; draw_run + 118
        0x08000f42:    282b        +(      CMP      r0,#0x2b
        0x08000f44:    d002        ..      BEQ      0x8000f4c ; draw_run + 108
        0x08000f46:    282d        -(      CMP      r0,#0x2d
        0x08000f48:    d003        ..      BEQ      0x8000f52 ; draw_run + 114
        0x08000f4a:    e004        ..      B        0x8000f56 ; draw_run + 118
        0x08000f4c:    4912        .I      LDR      r1,[pc,#72] ; [0x8000f98] = 0x8001d7c
        0x08000f4e:    31b4        .1      ADDS     r1,r1,#0xb4
        0x08000f50:    e001        ..      B        0x8000f56 ; draw_run + 118
        0x08000f52:    4911        .I      LDR      r1,[pc,#68] ; [0x8000f98] = 0x8001d7c
        0x08000f54:    31b9        .1      ADDS     r1,r1,#0xb9
        0x08000f56:    2000        .       MOVS     r0,#0
        0x08000f58:    b109        ..      CBZ      r1,0x8000f5e ; draw_run + 126
        0x08000f5a:    5c0d        .\      LDRB     r5,[r1,r0]
        0x08000f5c:    e000        ..      B        0x8000f60 ; draw_run + 128
        0x08000f5e:    2500        .%      MOVS     r5,#0
        0x08000f60:    5435        5T      STRB     r5,[r6,r0]
        0x08000f62:    1c40        @.      ADDS     r0,r0,#1
        0x08000f64:    2805        .(      CMP      r0,#5
        0x08000f66:    d3f7        ..      BCC      0x8000f58 ; draw_run + 120
        0x08000f68:    2000        .       MOVS     r0,#0
        0x08000f6a:    7170        pq      STRB     r0,[r6,#5]
        0x08000f6c:    1c52        R.      ADDS     r2,r2,#1
        0x08000f6e:    42a2        .B      CMP      r2,r4
        0x08000f70:    d3cd        ..      BCC      0x8000f0e ; draw_run + 46
        0x08000f72:    2203        ."      MOVS     r2,#3
        0x08000f74:    a91b        ..      ADD      r1,sp,#0x6c
        0x08000f76:    2000        .       MOVS     r0,#0
        0x08000f78:    f000fdc4    ....    BL       transfer ; 0x8001b04
        0x08000f7c:    b150        P.      CBZ      r0,0x8000f94 ; draw_run + 180
        0x08000f7e:    eb040044    ..D.    ADD      r0,r4,r4,LSL #1
        0x08000f82:    0042        B.      LSLS     r2,r0,#1
        0x08000f84:    4669        iF      MOV      r1,sp
        0x08000f86:    2040        @       MOVS     r0,#0x40
        0x08000f88:    f000fdbc    ....    BL       transfer ; 0x8001b04
        0x08000f8c:    b110        ..      CBZ      r0,0x8000f94 ; draw_run + 180
        0x08000f8e:    2001        .       MOVS     r0,#1
        0x08000f90:    b01d        ..      ADD      sp,sp,#0x74
        0x08000f92:    bdf0        ..      POP      {r4-r7,pc}
        0x08000f94:    2000        .       MOVS     r0,#0
        0x08000f96:    e7fb        ..      B        0x8000f90 ; draw_run + 176
    $d
        0x08000f98:    08001d7c    |...    DCD    134225276
    $t
    i.encoder
    encoder
        0x08000f9c:    490d        .I      LDR      r1,[pc,#52] ; [0x8000fd4] = 0x40013c14
        0x08000f9e:    f44f7040    O.@p    MOV      r0,#0x300
        0x08000fa2:    6008        .`      STR      r0,[r1,#0]
        0x08000fa4:    4a0c        .J      LDR      r2,[pc,#48] ; [0x8000fd8] = 0x20000000
        0x08000fa6:    6e50        Pn      LDR      r0,[r2,#0x64]
        0x08000fa8:    2800        .(      CMP      r0,#0
        0x08000faa:    d012        ..      BEQ      0x8000fd2 ; encoder + 54
        0x08000fac:    480b        .H      LDR      r0,[pc,#44] ; [0x8000fdc] = 0x40020000
        0x08000fae:    6900        .i      LDR      r0,[r0,#0x10]
        0x08000fb0:    6c51        Ql      LDR      r1,[r2,#0x44]
        0x08000fb2:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x08000fb6:    ea810300    ....    EOR      r3,r1,r0
        0x08000fba:    2b03        .+      CMP      r3,#3
        0x08000fbc:    d101        ..      BNE      0x8000fc2 ; encoder + 38
        0x08000fbe:    2301        .#      MOVS     r3,#1
        0x08000fc0:    6493        .d      STR      r3,[r2,#0x48]
        0x08000fc2:    4b07        .K      LDR      r3,[pc,#28] ; [0x8000fe0] = 0x8001d58
        0x08000fc4:    eb000181    ....    ADD      r1,r0,r1,LSL #2
        0x08000fc8:    5659        YV      LDRSB    r1,[r3,r1]
        0x08000fca:    6c13        .l      LDR      r3,[r2,#0x40]
        0x08000fcc:    4419        .D      ADD      r1,r1,r3
        0x08000fce:    6411        .d      STR      r1,[r2,#0x40]
        0x08000fd0:    6450        Pd      STR      r0,[r2,#0x44]
        0x08000fd2:    4770        pG      BX       lr
    $d
        0x08000fd4:    40013c14    .<.@    DCD    1073822740
        0x08000fd8:    20000000    ...     DCD    536870912
        0x08000fdc:    40020000    ...@    DCD    1073872896
        0x08000fe0:    08001d58    X...    DCD    134225240
    $t
    i.grip_status
    grip_status
        0x08000fe4:    f0000006    ....    AND      r0,r0,#6
        0x08000fe8:    2802        .(      CMP      r0,#2
        0x08000fea:    d004        ..      BEQ      0x8000ff6 ; grip_status + 18
        0x08000fec:    2804        .(      CMP      r0,#4
        0x08000fee:    d004        ..      BEQ      0x8000ffa ; grip_status + 22
        0x08000ff0:    b128        (.      CBZ      r0,0x8000ffe ; grip_status + 26
        0x08000ff2:    2058        X       MOVS     r0,#0x58
        0x08000ff4:    4770        pG      BX       lr
        0x08000ff6:    2043        C       MOVS     r0,#0x43
        0x08000ff8:    4770        pG      BX       lr
        0x08000ffa:    204f        O       MOVS     r0,#0x4f
        0x08000ffc:    4770        pG      BX       lr
        0x08000ffe:    202d        -       MOVS     r0,#0x2d
        0x08001000:    4770        pG      BX       lr
        0x08001002:    0000        ..      MOVS     r0,r0
    i.guidance
    guidance
        0x08001004:    e9d01207    ....    LDRD     r1,r2,[r0,#0x1c]
        0x08001008:    4011        .@      ANDS     r1,r1,r2
        0x0800100a:    68c2        .h      LDR      r2,[r0,#0xc]
        0x0800100c:    2a1e        .*      CMP      r2,#0x1e
        0x0800100e:    db01        ..      BLT      0x8001014 ; guidance + 16
        0x08001010:    a027        '.      ADR      r0,{pc}+0xa0 ; 0x80010b0
        0x08001012:    4770        pG      BX       lr
        0x08001014:    6942        Bi      LDR      r2,[r0,#0x14]
        0x08001016:    b90a        ..      CBNZ     r2,0x800101c ; guidance + 24
        0x08001018:    6982        .i      LDR      r2,[r0,#0x18]
        0x0800101a:    b1ea        ..      CBZ      r2,0x8001058 ; guidance + 84
        0x0800101c:    6b42        Bk      LDR      r2,[r0,#0x34]
        0x0800101e:    06d3        ..      LSLS     r3,r2,#27
        0x08001020:    d401        ..      BMI      0x8001026 ; guidance + 34
        0x08001022:    a026        &.      ADR      r0,{pc}+0x9a ; 0x80010bc
        0x08001024:    4770        pG      BX       lr
        0x08001026:    0712        ..      LSLS     r2,r2,#28
        0x08001028:    d401        ..      BMI      0x800102e ; guidance + 42
        0x0800102a:    a027        '.      ADR      r0,{pc}+0x9e ; 0x80010c8
        0x0800102c:    4770        pG      BX       lr
        0x0800102e:    6980        .i      LDR      r0,[r0,#0x18]
        0x08001030:    2801        .(      CMP      r0,#1
        0x08001032:    d007        ..      BEQ      0x8001044 ; guidance + 64
        0x08001034:    2804        .(      CMP      r0,#4
        0x08001036:    ea4f6001    O..`    LSL      r0,r1,#24
        0x0800103a:    d007        ..      BEQ      0x800104c ; guidance + 72
        0x0800103c:    2800        .(      CMP      r0,#0
        0x0800103e:    da09        ..      BGE      0x8001054 ; guidance + 80
        0x08001040:    a024        $.      ADR      r0,{pc}+0x94 ; 0x80010d4
        0x08001042:    4770        pG      BX       lr
        0x08001044:    0608        ..      LSLS     r0,r1,#24
        0x08001046:    d4fb        ..      BMI      0x8001040 ; guidance + 60
        0x08001048:    a024        $.      ADR      r0,{pc}+0x94 ; 0x80010dc
        0x0800104a:    4770        pG      BX       lr
        0x0800104c:    2800        .(      CMP      r0,#0
        0x0800104e:    dbf7        ..      BLT      0x8001040 ; guidance + 60
        0x08001050:    a025        %.      ADR      r0,{pc}+0x98 ; 0x80010e8
        0x08001052:    4770        pG      BX       lr
        0x08001054:    a027        '.      ADR      r0,{pc}+0xa0 ; 0x80010f4
        0x08001056:    4770        pG      BX       lr
        0x08001058:    6902        .i      LDR      r2,[r0,#0x10]
        0x0800105a:    2a02        .*      CMP      r2,#2
        0x0800105c:    d008        ..      BEQ      0x8001070 ; guidance + 108
        0x0800105e:    2a03        .*      CMP      r2,#3
        0x08001060:    d008        ..      BEQ      0x8001074 ; guidance + 112
        0x08001062:    2a05        .*      CMP      r2,#5
        0x08001064:    d008        ..      BEQ      0x8001078 ; guidance + 116
        0x08001066:    b16a        j.      CBZ      r2,0x8001084 ; guidance + 128
        0x08001068:    2a04        .*      CMP      r2,#4
        0x0800106a:    d011        ..      BEQ      0x8001090 ; guidance + 140
        0x0800106c:    a024        $.      ADR      r0,{pc}+0x94 ; 0x8001100
        0x0800106e:    4770        pG      BX       lr
        0x08001070:    a025        %.      ADR      r0,{pc}+0x98 ; 0x8001108
        0x08001072:    4770        pG      BX       lr
        0x08001074:    a028        (.      ADR      r0,{pc}+0xa4 ; 0x8001118
        0x08001076:    4770        pG      BX       lr
        0x08001078:    6ac0        .j      LDR      r0,[r0,#0x2c]
        0x0800107a:    b108        ..      CBZ      r0,0x8001080 ; guidance + 124
        0x0800107c:    a02a        *.      ADR      r0,{pc}+0xac ; 0x8001128
        0x0800107e:    4770        pG      BX       lr
        0x08001080:    a02c        ,.      ADR      r0,{pc}+0xb4 ; 0x8001134
        0x08001082:    4770        pG      BX       lr
        0x08001084:    6b00        .k      LDR      r0,[r0,#0x30]
        0x08001086:    b108        ..      CBZ      r0,0x800108c ; guidance + 136
        0x08001088:    a02c        ,.      ADR      r0,{pc}+0xb4 ; 0x800113c
        0x0800108a:    4770        pG      BX       lr
        0x0800108c:    a02e        ..      ADR      r0,{pc}+0xbc ; 0x8001148
        0x0800108e:    4770        pG      BX       lr
        0x08001090:    6a40        @j      LDR      r0,[r0,#0x24]
        0x08001092:    b118        ..      CBZ      r0,0x800109c ; guidance + 152
        0x08001094:    078a        ..      LSLS     r2,r1,#30
        0x08001096:    d401        ..      BMI      0x800109c ; guidance + 152
        0x08001098:    a02e        ..      ADR      r0,{pc}+0xbc ; 0x8001154
        0x0800109a:    4770        pG      BX       lr
        0x0800109c:    f0010104    ....    AND      r1,r1,#4
        0x080010a0:    4301        .C      ORRS     r1,r1,r0
        0x080010a2:    d0f1        ..      BEQ      0x8001088 ; guidance + 132
        0x080010a4:    b108        ..      CBZ      r0,0x80010aa ; guidance + 166
        0x080010a6:    a02e        ..      ADR      r0,{pc}+0xba ; 0x8001160
        0x080010a8:    4770        pG      BX       lr
        0x080010aa:    a031        1.      ADR      r0,{pc}+0xc6 ; 0x8001170
        0x080010ac:    4770        pG      BX       lr
    $d
        0x080010ae:    0000        ..      DCW    0
        0x080010b0:    43454843    CHEC    DCD    1128613955
        0x080010b4:    494c204b    K LI    DCD    1229725771
        0x080010b8:    00004b4e    NK..    DCD    19278
        0x080010bc:    454c4552    RELE    DCD    1162626386
        0x080010c0:    20455341    ASE     DCD    541414209
        0x080010c4:    0000324b    K2..    DCD    12875
        0x080010c8:    454c4552    RELE    DCD    1162626386
        0x080010cc:    20455341    ASE     DCD    541414209
        0x080010d0:    0000314b    K1..    DCD    12619
        0x080010d4:    444e4553    SEND    DCD    1145980243
        0x080010d8:    00005520     U..    DCD    21792
        0x080010dc:    43454843    CHEC    DCD    1128613955
        0x080010e0:    364b204b    K K6    DCD    910893131
        0x080010e4:    00000000    ....    DCD    0
        0x080010e8:    43454843    CHEC    DCD    1128613955
        0x080010ec:    354b204b    K K5    DCD    894115915
        0x080010f0:    00000000    ....    DCD    0
        0x080010f4:    41454c43    CLEA    DCD    1095060547
        0x080010f8:    41462052    R FA    DCD    1095114834
        0x080010fc:    00544c55    ULT.    DCD    5524565
        0x08001100:    54494157    WAIT    DCD    1414086999
        0x08001104:    00000000    ....    DCD    0
        0x08001108:    53455250    PRES    DCD    1397051984
        0x0800110c:    314b2053    S K1    DCD    827007059
        0x08001110:    53414d20     MAS    DCD    1396788512
        0x08001114:    00524554    TER.    DCD    5391700
        0x08001118:    53455250    PRES    DCD    1397051984
        0x0800111c:    354b2053    S K5    DCD    894115923
        0x08001120:    414c5320     SLA    DCD    1095521056
        0x08001124:    00004556    VE..    DCD    17750
        0x08001128:    4e452047    G EN    DCD    1313153095
        0x0800112c:    4c205344    DS L    DCD    1277186884
        0x08001130:    00504f4f    OOP.    DCD    5263183
        0x08001134:    4e4e5552    RUNN    DCD    1313756498
        0x08001138:    00474e49    ING.    DCD    4673097
        0x0800113c:    4e45504f    OPEN    DCD    1313165391
        0x08001140:    544f4220     BOT    DCD    1414480416
        0x08001144:    00000048    H...    DCD    72
        0x08001148:    444e4553    SEND    DCD    1145980243
        0x0800114c:    4f204820     H O    DCD    1327515680
        0x08001150:    00472052    R G.    DCD    4661330
        0x08001154:    534f4c43    CLOS    DCD    1397705795
        0x08001158:    4f422045    E BO    DCD    1329733701
        0x0800115c:    00004854    TH..    DCD    18516
        0x08001160:    444e4553    SEND    DCD    1145980243
        0x08001164:    4d204720     G M    DCD    1293960992
        0x08001168:    20524f20     OR     DCD    542265120
        0x0800116c:    0000004f    O...    DCD    79
        0x08001170:    444e4553    SEND    DCD    1145980243
        0x08001174:    4f204720     G O    DCD    1327515424
        0x08001178:    00432052    R C.    DCD    4399186
    $t
    i.host_irq
    host_irq
        0x0800117c:    b570        p.      PUSH     {r4-r6,lr}
        0x0800117e:    4818        .H      LDR      r0,[pc,#96] ; [0x80011e0] = 0x40004400
        0x08001180:    6800        .h      LDR      r0,[r0,#0]
        0x08001182:    4c18        .L      LDR      r4,[pc,#96] ; [0x80011e4] = 0x40004404
        0x08001184:    4a18        .J      LDR      r2,[pc,#96] ; [0x80011e8] = 0x20000000
        0x08001186:    f0100f2f    ../.    TST      r0,#0x2f
        0x0800118a:    d012        ..      BEQ      0x80011b2 ; host_irq + 54
        0x0800118c:    6823        #h      LDR      r3,[r4,#0]
        0x0800118e:    6d91        .m      LDR      r1,[r2,#0x58]
        0x08001190:    1c49        I.      ADDS     r1,r1,#1
        0x08001192:    f001017f    ....    AND      r1,r1,#0x7f
        0x08001196:    0705        ..      LSLS     r5,r0,#28
        0x08001198:    d102        ..      BNE      0x80011a0 ; host_irq + 36
        0x0800119a:    6d55        Um      LDR      r5,[r2,#0x54]
        0x0800119c:    42a9        .B      CMP      r1,r5
        0x0800119e:    d102        ..      BNE      0x80011a6 ; host_irq + 42
        0x080011a0:    2101        .!      MOVS     r1,#1
        0x080011a2:    65d1        .e      STR      r1,[r2,#0x5c]
        0x080011a4:    e005        ..      B        0x80011b2 ; host_irq + 54
        0x080011a6:    0685        ..      LSLS     r5,r0,#26
        0x080011a8:    d503        ..      BPL      0x80011b2 ; host_irq + 54
        0x080011aa:    4d10        .M      LDR      r5,[pc,#64] ; [0x80011ec] = 0x2000027c
        0x080011ac:    6d96        .m      LDR      r6,[r2,#0x58]
        0x080011ae:    55ab        .U      STRB     r3,[r5,r6]
        0x080011b0:    6591        .e      STR      r1,[r2,#0x58]
        0x080011b2:    0600        ..      LSLS     r0,r0,#24
        0x080011b4:    d50b        ..      BPL      0x80011ce ; host_irq + 82
        0x080011b6:    6e90        .n      LDR      r0,[r2,#0x68]
        0x080011b8:    6ed1        .n      LDR      r1,[r2,#0x6c]
        0x080011ba:    4288        .B      CMP      r0,r1
        0x080011bc:    d008        ..      BEQ      0x80011d0 ; host_irq + 84
        0x080011be:    480c        .H      LDR      r0,[pc,#48] ; [0x80011f0] = 0x20000388
        0x080011c0:    6e91        .n      LDR      r1,[r2,#0x68]
        0x080011c2:    5c40        @\      LDRB     r0,[r0,r1]
        0x080011c4:    6020         `      STR      r0,[r4,#0]
        0x080011c6:    6e90        .n      LDR      r0,[r2,#0x68]
        0x080011c8:    1c40        @.      ADDS     r0,r0,#1
        0x080011ca:    b2c0        ..      UXTB     r0,r0
        0x080011cc:    6690        .f      STR      r0,[r2,#0x68]
        0x080011ce:    bd70        p.      POP      {r4-r6,pc}
        0x080011d0:    4804        .H      LDR      r0,[pc,#16] ; [0x80011e4] = 0x40004404
        0x080011d2:    3008        .0      ADDS     r0,r0,#8
        0x080011d4:    6801        .h      LDR      r1,[r0,#0]
        0x080011d6:    f0210180    !...    BIC      r1,r1,#0x80
        0x080011da:    6001        .`      STR      r1,[r0,#0]
        0x080011dc:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x080011de:    0000        ..      DCW    0
        0x080011e0:    40004400    .D.@    DCD    1073759232
        0x080011e4:    40004404    .D.@    DCD    1073759236
        0x080011e8:    20000000    ...     DCD    536870912
        0x080011ec:    2000027c    |..     DCD    536871548
        0x080011f0:    20000388    ...     DCD    536871816
    $t
    i.init_control
    init_control
        0x080011f4:    4a06        .J      LDR      r2,[pc,#24] ; [0x8001210] = 0x20000148
        0x080011f6:    2100        .!      MOVS     r1,#0
        0x080011f8:    460b        .F      MOV      r3,r1
        0x080011fa:    5453        ST      STRB     r3,[r2,r1]
        0x080011fc:    1c49        I.      ADDS     r1,r1,#1
        0x080011fe:    29b4        .)      CMP      r1,#0xb4
        0x08001200:    d3fb        ..      BCC      0x80011fa ; init_control + 6
        0x08001202:    4903        .I      LDR      r1,[pc,#12] ; [0x8001210] = 0x20000148
        0x08001204:    2208        ."      MOVS     r2,#8
        0x08001206:    6008        .`      STR      r0,[r1,#0]
        0x08001208:    658a        .e      STR      r2,[r1,#0x58]
        0x0800120a:    6788        .g      STR      r0,[r1,#0x78]
        0x0800120c:    4770        pG      BX       lr
    $d
        0x0800120e:    0000        ..      DCW    0
        0x08001210:    20000148    H..     DCD    536871240
    $t
    i.line
    line
        0x08001214:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08001216:    4923        #I      LDR      r1,[pc,#140] ; [0x80012a4] = 0x20000000
        0x08001218:    6dcb        .m      LDR      r3,[r1,#0x5c]
        0x0800121a:    2200        ."      MOVS     r2,#0
        0x0800121c:    2501        .%      MOVS     r5,#1
        0x0800121e:    b93b        ;.      CBNZ     r3,0x8001230 ; line + 28
        0x08001220:    688b        .h      LDR      r3,[r1,#8]
        0x08001222:    b13b        ;.      CBZ      r3,0x8001234 ; line + 32
        0x08001224:    690b        .i      LDR      r3,[r1,#0x10]
        0x08001226:    f2427410    B..t    MOV      r4,#0x2710
        0x0800122a:    1ac3        ..      SUBS     r3,r0,r3
        0x0800122c:    42a3        .B      CMP      r3,r4
        0x0800122e:    d901        ..      BLS      0x8001234 ; line + 32
        0x08001230:    60cd        .`      STR      r5,[r1,#0xc]
        0x08001232:    65ca        .e      STR      r2,[r1,#0x5c]
        0x08001234:    4b1c        .K      LDR      r3,[pc,#112] ; [0x80012a8] = 0x200000a0
        0x08001236:    6d4c        Lm      LDR      r4,[r1,#0x54]
        0x08001238:    6d8e        .m      LDR      r6,[r1,#0x58]
        0x0800123a:    42b4        .B      CMP      r4,r6
        0x0800123c:    d030        0.      BEQ      0x80012a0 ; line + 140
        0x0800123e:    4c1b        .L      LDR      r4,[pc,#108] ; [0x80012ac] = 0x2000027c
        0x08001240:    6d4e        Nm      LDR      r6,[r1,#0x54]
        0x08001242:    5da4        .]      LDRB     r4,[r4,r6]
        0x08001244:    6d4e        Nm      LDR      r6,[r1,#0x54]
        0x08001246:    1c76        v.      ADDS     r6,r6,#1
        0x08001248:    f006067f    ....    AND      r6,r6,#0x7f
        0x0800124c:    654e        Ne      STR      r6,[r1,#0x54]
        0x0800124e:    6108        .a      STR      r0,[r1,#0x10]
        0x08001250:    2c0d        .,      CMP      r4,#0xd
        0x08001252:    d00b        ..      BEQ      0x800126c ; line + 88
        0x08001254:    2c0a        .,      CMP      r4,#0xa
        0x08001256:    d009        ..      BEQ      0x800126c ; line + 88
        0x08001258:    f1a40620    .. .    SUB      r6,r4,#0x20
        0x0800125c:    4637        7F      MOV      r7,r6
        0x0800125e:    2e5f        _.      CMP      r6,#0x5f
        0x08001260:    d202        ..      BCS      0x8001268 ; line + 84
        0x08001262:    688e        .h      LDR      r6,[r1,#8]
        0x08001264:    2e47        G.      CMP      r6,#0x47
        0x08001266:    d311        ..      BCC      0x800128c ; line + 120
        0x08001268:    60cd        .`      STR      r5,[r1,#0xc]
        0x0800126a:    e7e4        ..      B        0x8001236 ; line + 34
        0x0800126c:    688c        .h      LDR      r4,[r1,#8]
        0x0800126e:    551a        .U      STRB     r2,[r3,r4]
        0x08001270:    608a        .`      STR      r2,[r1,#8]
        0x08001272:    68cc        .h      LDR      r4,[r1,#0xc]
        0x08001274:    b944        D.      CBNZ     r4,0x8001288 ; line + 116
        0x08001276:    781c        .x      LDRB     r4,[r3,#0]
        0x08001278:    b134        4.      CBZ      r4,0x8001288 ; line + 116
        0x0800127a:    6f08        .o      LDR      r0,[r1,#0x70]
        0x0800127c:    1c40        @.      ADDS     r0,r0,#1
        0x0800127e:    6708        .g      STR      r0,[r1,#0x70]
        0x08001280:    b2e0        ..      UXTB     r0,r4
        0x08001282:    6748        Hg      STR      r0,[r1,#0x74]
        0x08001284:    4808        .H      LDR      r0,[pc,#32] ; [0x80012a8] = 0x200000a0
        0x08001286:    bdf0        ..      POP      {r4-r7,pc}
        0x08001288:    60ca        .`      STR      r2,[r1,#0xc]
        0x0800128a:    e7d4        ..      B        0x8001236 ; line + 34
        0x0800128c:    f1a40c61    ..a.    SUB      r12,r4,#0x61
        0x08001290:    f1bc0f19    ....    CMP      r12,#0x19
        0x08001294:    d800        ..      BHI      0x8001298 ; line + 132
        0x08001296:    463c        <F      MOV      r4,r7
        0x08001298:    559c        .U      STRB     r4,[r3,r6]
        0x0800129a:    1c76        v.      ADDS     r6,r6,#1
        0x0800129c:    608e        .`      STR      r6,[r1,#8]
        0x0800129e:    e7ca        ..      B        0x8001236 ; line + 34
        0x080012a0:    2000        .       MOVS     r0,#0
        0x080012a2:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x080012a4:    20000000    ...     DCD    536870912
        0x080012a8:    200000a0    ...     DCD    536871072
        0x080012ac:    2000027c    |..     DCD    536871548
    $t
    i.link_irq
    link_irq
        0x080012b0:    b570        p.      PUSH     {r4-r6,lr}
        0x080012b2:    4b14        .K      LDR      r3,[pc,#80] ; [0x8001304] = 0x40011000
        0x080012b4:    6818        .h      LDR      r0,[r3,#0]
        0x080012b6:    4a14        .J      LDR      r2,[pc,#80] ; [0x8001308] = 0x20000000
        0x080012b8:    f0100f2f    ../.    TST      r0,#0x2f
        0x080012bc:    d00d        ..      BEQ      0x80012da ; link_irq + 42
        0x080012be:    685c        \h      LDR      r4,[r3,#4]
        0x080012c0:    6d11        .m      LDR      r1,[r2,#0x50]
        0x080012c2:    1c49        I.      ADDS     r1,r1,#1
        0x080012c4:    f001017f    ....    AND      r1,r1,#0x7f
        0x080012c8:    0705        ..      LSLS     r5,r0,#28
        0x080012ca:    d106        ..      BNE      0x80012da ; link_irq + 42
        0x080012cc:    6cd5        .l      LDR      r5,[r2,#0x4c]
        0x080012ce:    42a9        .B      CMP      r1,r5
        0x080012d0:    d003        ..      BEQ      0x80012da ; link_irq + 42
        0x080012d2:    4d0e        .M      LDR      r5,[pc,#56] ; [0x800130c] = 0x200001fc
        0x080012d4:    6d16        .m      LDR      r6,[r2,#0x50]
        0x080012d6:    55ac        .U      STRB     r4,[r5,r6]
        0x080012d8:    6511        .e      STR      r1,[r2,#0x50]
        0x080012da:    0600        ..      LSLS     r0,r0,#24
        0x080012dc:    d510        ..      BPL      0x8001300 ; link_irq + 80
        0x080012de:    6850        Ph      LDR      r0,[r2,#4]
        0x080012e0:    2814        .(      CMP      r0,#0x14
        0x080012e2:    d20d        ..      BCS      0x8001300 ; link_irq + 80
        0x080012e4:    6850        Ph      LDR      r0,[r2,#4]
        0x080012e6:    490a        .I      LDR      r1,[pc,#40] ; [0x8001310] = 0x200002fc
        0x080012e8:    4401        .D      ADD      r1,r1,r0
        0x080012ea:    1c40        @.      ADDS     r0,r0,#1
        0x080012ec:    6050        P`      STR      r0,[r2,#4]
        0x080012ee:    7808        .x      LDRB     r0,[r1,#0]
        0x080012f0:    6058        X`      STR      r0,[r3,#4]
        0x080012f2:    6850        Ph      LDR      r0,[r2,#4]
        0x080012f4:    2814        .(      CMP      r0,#0x14
        0x080012f6:    d103        ..      BNE      0x8001300 ; link_irq + 80
        0x080012f8:    68d8        .h      LDR      r0,[r3,#0xc]
        0x080012fa:    f0200080     ...    BIC      r0,r0,#0x80
        0x080012fe:    60d8        .`      STR      r0,[r3,#0xc]
        0x08001300:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x08001302:    0000        ..      DCW    0
        0x08001304:    40011000    ...@    DCD    1073811456
        0x08001308:    20000000    ...     DCD    536870912
        0x0800130c:    200001fc    ...     DCD    536871420
        0x08001310:    200002fc    ...     DCD    536871676
    $t
    i.main
    main
        0x08001314:    4c0c        .L      LDR      r4,[pc,#48] ; [0x8001348] = 0x20000080
        0x08001316:    68a2        .h      LDR      r2,[r4,#8]
        0x08001318:    68e3        .h      LDR      r3,[r4,#0xc]
        0x0800131a:    6820         h      LDR      r0,[r4,#0]
        0x0800131c:    6861        ah      LDR      r1,[r4,#4]
        0x0800131e:    f7feff4f    ..O.    BL       __aeabi_uldivmod ; 0x80001c0
        0x08001322:    6120         a      STR      r0,[r4,#0x10]
        0x08001324:    6161        aa      STR      r1,[r4,#0x14]
        0x08001326:    6921        !i      LDR      r1,[r4,#0x10]
        0x08001328:    6960        `i      LDR      r0,[r4,#0x14]
        0x0800132a:    f2406282    @..b    MOV      r2,#0x682
        0x0800132e:    4051        Q@      EORS     r1,r1,r2
        0x08001330:    4301        .C      ORRS     r1,r1,r0
        0x08001332:    d001        ..      BEQ      0x8001338 ; main + 36
        0x08001334:    bf30        0.      WFI      
        0x08001336:    e7fd        ..      B        0x8001334 ; main + 32
        0x08001338:    f000f88c    ....    BL       node_init ; 0x8001454
        0x0800133c:    f000f806    ....    BL       node_banner ; 0x800134c
        0x08001340:    f000f832    ..2.    BL       node_foreground ; 0x80013a8
        0x08001344:    e7fc        ..      B        0x8001340 ; main + 44
    $d
        0x08001346:    0000        ..      DCW    0
        0x08001348:    20000080    ...     DCD    536871040
    $t
    i.node_banner
    node_banner
        0x0800134c:    a001        ..      ADR      r0,{pc}+8 ; 0x8001354
        0x0800134e:    f000b80b    ....    B.W      node_console ; 0x8001368
    $d
        0x08001352:    0000        ..      DCW    0
        0x08001354:    5453414d    MAST    DCD    1414742349
        0x08001358:    52205245    ER R    DCD    1377849925
        0x0800135c:    59444145    EADY    DCD    1497645381
        0x08001360:    52415520     UAR    DCD    1380013344
        0x08001364:    000a0d54    T...    DCD    658772
    $t
    i.node_console
    node_console
        0x08001368:    b510        ..      PUSH     {r4,lr}
        0x0800136a:    4c0c        .L      LDR      r4,[pc,#48] ; [0x800139c] = 0x20000000
        0x0800136c:    6ee1        .n      LDR      r1,[r4,#0x6c]
        0x0800136e:    4b0c        .K      LDR      r3,[pc,#48] ; [0x80013a0] = 0x20000388
        0x08001370:    e008        ..      B        0x8001384 ; node_console + 28
        0x08001372:    545a        ZT      STRB     r2,[r3,r1]
        0x08001374:    1c49        I.      ADDS     r1,r1,#1
        0x08001376:    6ea2        .n      LDR      r2,[r4,#0x68]
        0x08001378:    b2c9        ..      UXTB     r1,r1
        0x0800137a:    1c40        @.      ADDS     r0,r0,#1
        0x0800137c:    4291        .B      CMP      r1,r2
        0x0800137e:    d101        ..      BNE      0x8001384 ; node_console + 28
        0x08001380:    2000        .       MOVS     r0,#0
        0x08001382:    bd10        ..      POP      {r4,pc}
        0x08001384:    7802        .x      LDRB     r2,[r0,#0]
        0x08001386:    2a00        .*      CMP      r2,#0
        0x08001388:    d1f3        ..      BNE      0x8001372 ; node_console + 10
        0x0800138a:    66e1        .f      STR      r1,[r4,#0x6c]
        0x0800138c:    4805        .H      LDR      r0,[pc,#20] ; [0x80013a4] = 0x4000440c
        0x0800138e:    6801        .h      LDR      r1,[r0,#0]
        0x08001390:    f0410180    A...    ORR      r1,r1,#0x80
        0x08001394:    6001        .`      STR      r1,[r0,#0]
        0x08001396:    2001        .       MOVS     r0,#1
        0x08001398:    bd10        ..      POP      {r4,pc}
    $d
        0x0800139a:    0000        ..      DCW    0
        0x0800139c:    20000000    ...     DCD    536870912
        0x080013a0:    20000388    ...     DCD    536871816
        0x080013a4:    4000440c    .D.@    DCD    1073759244
    $t
    i.node_foreground
    node_foreground
        0x080013a8:    b530        0.      PUSH     {r4,r5,lr}
        0x080013aa:    4c1f        .L      LDR      r4,[pc,#124] ; [0x8001428] = 0x20000000
        0x080013ac:    b093        ..      SUB      sp,sp,#0x4c
        0x080013ae:    6b60        `k      LDR      r0,[r4,#0x34]
        0x080013b0:    b9c0        ..      CBNZ     r0,0x80013e4 ; node_foreground + 60
        0x080013b2:    6fa0        .o      LDR      r0,[r4,#0x78]
        0x080013b4:    b1b0        ..      CBZ      r0,0x80013e4 ; node_foreground + 60
        0x080013b6:    a01d        ..      ADR      r0,{pc}+0x76 ; 0x800142c
        0x080013b8:    ad0f        ..      ADD      r5,sp,#0x3c
        0x080013ba:    c80f        ..      LDM      r0,{r0-r3}
        0x080013bc:    e885000f    ....    STM      r5,{r0-r3}
        0x080013c0:    6fa1        .o      LDR      r1,[r4,#0x78]
        0x080013c2:    2000        .       MOVS     r0,#0
        0x080013c4:    aa0f        ..      ADD      r2,sp,#0x3c
        0x080013c6:    f001030f    ....    AND      r3,r1,#0xf
        0x080013ca:    a51c        ..      ADR      r5,{pc}+0x72 ; 0x800143c
        0x080013cc:    0909        ..      LSRS     r1,r1,#4
        0x080013ce:    5ceb        .\      LDRB     r3,[r5,r3]
        0x080013d0:    f1c0050b    ....    RSB      r5,r0,#0xb
        0x080013d4:    1c40        @.      ADDS     r0,r0,#1
        0x080013d6:    5553        SU      STRB     r3,[r2,r5]
        0x080013d8:    2808        .(      CMP      r0,#8
        0x080013da:    d3f4        ..      BCC      0x80013c6 ; node_foreground + 30
        0x080013dc:    4610        .F      MOV      r0,r2
        0x080013de:    f7ffffc3    ....    BL       node_console ; 0x8001368
        0x080013e2:    6360        `c      STR      r0,[r4,#0x34]
        0x080013e4:    6e20         n      LDR      r0,[r4,#0x60]
        0x080013e6:    6ba1        .k      LDR      r1,[r4,#0x38]
        0x080013e8:    1a40        @.      SUBS     r0,r0,r1
        0x080013ea:    d413        ..      BMI      0x8001414 ; node_foreground + 108
        0x080013ec:    4668        hF      MOV      r0,sp
        0x080013ee:    f000fa83    ....    BL       snapshot ; 0x80018f8
        0x080013f2:    4917        .I      LDR      r1,[pc,#92] ; [0x8001450] = 0x200000fc
        0x080013f4:    4668        hF      MOV      r0,sp
        0x080013f6:    f000fa05    ....    BL       render ; 0x8001804
        0x080013fa:    980e        ..      LDR      r0,[sp,#0x38]
        0x080013fc:    30c8        .0      ADDS     r0,r0,#0xc8
        0x080013fe:    63a0        .c      STR      r0,[r4,#0x38]
        0x08001400:    980e        ..      LDR      r0,[sp,#0x38]
        0x08001402:    6be1        .k      LDR      r1,[r4,#0x3c]
        0x08001404:    1a40        @.      SUBS     r0,r0,r1
        0x08001406:    d405        ..      BMI      0x8001414 ; node_foreground + 108
        0x08001408:    4811        .H      LDR      r0,[pc,#68] ; [0x8001450] = 0x200000fc
        0x0800140a:    f000fc11    ....    BL       uart_status ; 0x8001c30
        0x0800140e:    980e        ..      LDR      r0,[sp,#0x38]
        0x08001410:    30c8        .0      ADDS     r0,r0,#0xc8
        0x08001412:    63e0        .c      STR      r0,[r4,#0x3c]
        0x08001414:    6e20         n      LDR      r0,[r4,#0x60]
        0x08001416:    2828        ((      CMP      r0,#0x28
        0x08001418:    d303        ..      BCC      0x8001422 ; node_foreground + 122
        0x0800141a:    490d        .I      LDR      r1,[pc,#52] ; [0x8001450] = 0x200000fc
        0x0800141c:    6e20         n      LDR      r0,[r4,#0x60]
        0x0800141e:    f000f8d1    ....    BL       oled_service ; 0x80015c4
        0x08001422:    bf30        0.      WFI      
        0x08001424:    b013        ..      ADD      sp,sp,#0x4c
        0x08001426:    bd30        0.      POP      {r4,r5,pc}
    $d
        0x08001428:    20000000    ...     DCD    536870912
        0x0800142c:    20435040    @PC     DCD    541282368
        0x08001430:    30303030    0000    DCD    808464432
        0x08001434:    30303030    0000    DCD    808464432
        0x08001438:    00000a0d    ....    DCD    2573
        0x0800143c:    33323130    0123    DCD    858927408
        0x08001440:    37363534    4567    DCD    926299444
        0x08001444:    42413938    89AB    DCD    1111570744
        0x08001448:    46454443    CDEF    DCD    1178944579
        0x0800144c:    00000000    ....    DCD    0
        0x08001450:    200000fc    ...     DCD    536871164
    $t
    i.node_init
    node_init
        0x08001454:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08001456:    483b        ;H      LDR      r0,[pc,#236] ; [0x8001544] = 0x40023830
        0x08001458:    6801        .h      LDR      r1,[r0,#0]
        0x0800145a:    f0410103    A...    ORR      r1,r1,#3
        0x0800145e:    6001        .`      STR      r1,[r0,#0]
        0x08001460:    4838        8H      LDR      r0,[pc,#224] ; [0x8001544] = 0x40023830
        0x08001462:    3010        .0      ADDS     r0,r0,#0x10
        0x08001464:    6801        .h      LDR      r1,[r0,#0]
        0x08001466:    f0411102    A...    ORR      r1,r1,#0x20002
        0x0800146a:    6001        .`      STR      r1,[r0,#0]
        0x0800146c:    1d00        ..      ADDS     r0,r0,#4
        0x0800146e:    6801        .h      LDR      r1,[r0,#0]
        0x08001470:    f2440210    D...    MOV      r2,#0x4010
        0x08001474:    4311        .C      ORRS     r1,r1,r2
        0x08001476:    6001        .`      STR      r1,[r0,#0]
        0x08001478:    6800        .h      LDR      r0,[r0,#0]
        0x0800147a:    4934        4I      LDR      r1,[pc,#208] ; [0x800154c] = 0x40020000
        0x0800147c:    4832        2H      LDR      r0,[pc,#200] ; [0x8001548] = 0x2007700
        0x0800147e:    6208        .b      STR      r0,[r1,#0x20]
        0x08001480:    4a33        3J      LDR      r2,[pc,#204] ; [0x8001550] = 0x40020420
        0x08001482:    0400        ..      LSLS     r0,r0,#16
        0x08001484:    6010        .`      STR      r0,[r2,#0]
        0x08001486:    2500        .%      MOVS     r5,#0
        0x08001488:    60cd        .`      STR      r5,[r1,#0xc]
        0x0800148a:    4831        1H      LDR      r0,[pc,#196] ; [0x8001550] = 0x40020420
        0x0800148c:    3814        .8      SUBS     r0,r0,#0x14
        0x0800148e:    6005        .`      STR      r5,[r0,#0]
        0x08001490:    4830        0H      LDR      r0,[pc,#192] ; [0x8001554] = 0x400020a1
        0x08001492:    6008        .`      STR      r0,[r1,#0]
        0x08001494:    4a2e        .J      LDR      r2,[pc,#184] ; [0x8001550] = 0x40020420
        0x08001496:    f44f40c0    O..@    MOV      r0,#0x6000
        0x0800149a:    3a08        .:      SUBS     r2,r2,#8
        0x0800149c:    6010        .`      STR      r0,[r2,#0]
        0x0800149e:    4a2c        ,J      LDR      r2,[pc,#176] ; [0x8001550] = 0x40020420
        0x080014a0:    3a1c        .:      SUBS     r2,r2,#0x1c
        0x080014a2:    6010        .`      STR      r0,[r2,#0]
        0x080014a4:    1f12        ..      SUBS     r2,r2,#4
        0x080014a6:    482c        ,H      LDR      r0,[pc,#176] ; [0x8001558] = 0x1414a005
        0x080014a8:    6010        .`      STR      r0,[r2,#0]
        0x080014aa:    4a2c        ,J      LDR      r2,[pc,#176] ; [0x800155c] = 0x40000428
        0x080014ac:    200f        .       MOVS     r0,#0xf
        0x080014ae:    6010        .`      STR      r0,[r2,#0]
        0x080014b0:    1d12        ..      ADDS     r2,r2,#4
        0x080014b2:    f24030e7    @..0    MOV      r0,#0x3e7
        0x080014b6:    6010        .`      STR      r0,[r2,#0]
        0x080014b8:    4a28        (J      LDR      r2,[pc,#160] ; [0x800155c] = 0x40000428
        0x080014ba:    1c40        @.      ADDS     r0,r0,#1
        0x080014bc:    320c        .2      ADDS     r2,r2,#0xc
        0x080014be:    6010        .`      STR      r0,[r2,#0]
        0x080014c0:    4a26        &J      LDR      r2,[pc,#152] ; [0x800155c] = 0x40000428
        0x080014c2:    2068        h       MOVS     r0,#0x68
        0x080014c4:    3a10        .:      SUBS     r2,r2,#0x10
        0x080014c6:    6010        .`      STR      r0,[r2,#0]
        0x080014c8:    2601        .&      MOVS     r6,#1
        0x080014ca:    1f10        ..      SUBS     r0,r2,#4
        0x080014cc:    6006        .`      STR      r6,[r0,#0]
        0x080014ce:    4823        #H      LDR      r0,[pc,#140] ; [0x800155c] = 0x40000428
        0x080014d0:    3808        .8      SUBS     r0,r0,#8
        0x080014d2:    6006        .`      STR      r6,[r0,#0]
        0x080014d4:    4a21        !J      LDR      r2,[pc,#132] ; [0x800155c] = 0x40000428
        0x080014d6:    2081        .       MOVS     r0,#0x81
        0x080014d8:    3a28        (:      SUBS     r2,r2,#0x28
        0x080014da:    6010        .`      STR      r0,[r2,#0]
        0x080014dc:    4a20         J      LDR      r2,[pc,#128] ; [0x8001560] = 0x40011000
        0x080014de:    208b        .       MOVS     r0,#0x8b
        0x080014e0:    6090        .`      STR      r0,[r2,#8]
        0x080014e2:    4b20         K      LDR      r3,[pc,#128] ; [0x8001564] = 0x40004408
        0x080014e4:    f2406083    @..`    MOV      r0,#0x683
        0x080014e8:    6018        .`      STR      r0,[r3,#0]
        0x080014ea:    1d1b        ..      ADDS     r3,r3,#4
        0x080014ec:    f242002c    B.,.    MOV      r0,#0x202c
        0x080014f0:    6018        .`      STR      r0,[r3,#0]
        0x080014f2:    60d0        .`      STR      r0,[r2,#0xc]
        0x080014f4:    6908        .i      LDR      r0,[r1,#0x10]
        0x080014f6:    4f1c        .O      LDR      r7,[pc,#112] ; [0x8001568] = 0x20000000
        0x080014f8:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x080014fc:    491b        .I      LDR      r1,[pc,#108] ; [0x800156c] = 0x40013c0c
        0x080014fe:    6478        xd      STR      r0,[r7,#0x44]
        0x08001500:    f44f7040    O.@p    MOV      r0,#0x300
        0x08001504:    6008        .`      STR      r0,[r1,#0]
        0x08001506:    1f09        ..      SUBS     r1,r1,#4
        0x08001508:    6008        .`      STR      r0,[r1,#0]
        0x0800150a:    4918        .I      LDR      r1,[pc,#96] ; [0x800156c] = 0x40013c0c
        0x0800150c:    3108        .1      ADDS     r1,r1,#8
        0x0800150e:    6008        .`      STR      r0,[r1,#0]
        0x08001510:    4916        .I      LDR      r1,[pc,#88] ; [0x800156c] = 0x40013c0c
        0x08001512:    390c        .9      SUBS     r1,r1,#0xc
        0x08001514:    6008        .`      STR      r0,[r1,#0]
        0x08001516:    f04f24e0    O..$    MOV      r4,#0xe000e000
        0x0800151a:    05f0        ..      LSLS     r0,r6,#23
        0x0800151c:    f8c40100    ....    STR      r0,[r4,#0x100]
        0x08001520:    2060        `       MOVS     r0,#0x60
        0x08001522:    f8c40104    ....    STR      r0,[r4,#0x104]
        0x08001526:    2001        .       MOVS     r0,#1
        0x08001528:    f7fffe64    ..d.    BL       init_control ; 0x80011f4
        0x0800152c:    667e        ~f      STR      r6,[r7,#0x64]
        0x0800152e:    4910        .I      LDR      r1,[pc,#64] ; [0x8001570] = 0xe000ed20
        0x08001530:    04a0        ..      LSLS     r0,r4,#18
        0x08001532:    6008        .`      STR      r0,[r1,#0]
        0x08001534:    f643607f    C..`    MOV      r0,#0x3e7f
        0x08001538:    6160        `a      STR      r0,[r4,#0x14]
        0x0800153a:    61a5        .a      STR      r5,[r4,#0x18]
        0x0800153c:    2007        .       MOVS     r0,#7
        0x0800153e:    6120         a      STR      r0,[r4,#0x10]
        0x08001540:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x08001542:    0000        ..      DCW    0
        0x08001544:    40023830    08.@    DCD    1073887280
        0x08001548:    02007700    .w..    DCD    33584896
        0x0800154c:    40020000    ...@    DCD    1073872896
        0x08001550:    40020420     ..@    DCD    1073873952
        0x08001554:    400020a1    . .@    DCD    1073750177
        0x08001558:    1414a005    ....    DCD    336896005
        0x0800155c:    40000428    (..@    DCD    1073742888
        0x08001560:    40011000    ...@    DCD    1073811456
        0x08001564:    40004408    .D.@    DCD    1073759240
        0x08001568:    20000000    ...     DCD    536870912
        0x0800156c:    40013c0c    .<.@    DCD    1073822732
        0x08001570:    e000ed20     ...    DCD    3758157088
    $t
    i.number
    number
        0x08001574:    b530        0.      PUSH     {r4,r5,lr}
        0x08001576:    2900        .)      CMP      r1,#0
        0x08001578:    da02        ..      BGE      0x8001580 ; number + 12
        0x0800157a:    f04f022d    O.-.    MOV      r2,#0x2d
        0x0800157e:    e001        ..      B        0x8001584 ; number + 16
        0x08001580:    f04f022b    O.+.    MOV      r2,#0x2b
        0x08001584:    f8002b01    ...+    STRB     r2,[r0],#1
        0x08001588:    da01        ..      BGE      0x800158e ; number + 26
        0x0800158a:    f1c10100    ....    RSB      r1,r1,#0
        0x0800158e:    4a0b        .J      LDR      r2,[pc,#44] ; [0x80015bc] = 0x1869f
        0x08001590:    4291        .B      CMP      r1,r2
        0x08001592:    d900        ..      BLS      0x8001596 ; number + 34
        0x08001594:    4611        .F      MOV      r1,r2
        0x08001596:    4d0a        .M      LDR      r5,[pc,#40] ; [0x80015c0] = 0x8001d68
        0x08001598:    2300        .#      MOVS     r3,#0
        0x0800159a:    2230        0"      MOVS     r2,#0x30
        0x0800159c:    f8554023    U.#@    LDR      r4,[r5,r3,LSL #2]
        0x080015a0:    e002        ..      B        0x80015a8 ; number + 52
        0x080015a2:    1b09        ..      SUBS     r1,r1,r4
        0x080015a4:    1c52        R.      ADDS     r2,r2,#1
        0x080015a6:    b2d2        ..      UXTB     r2,r2
        0x080015a8:    428c        .B      CMP      r4,r1
        0x080015aa:    d9fa        ..      BLS      0x80015a2 ; number + 46
        0x080015ac:    1c5b        [.      ADDS     r3,r3,#1
        0x080015ae:    f8002b01    ...+    STRB     r2,[r0],#1
        0x080015b2:    2b05        .+      CMP      r3,#5
        0x080015b4:    d3f1        ..      BCC      0x800159a ; number + 38
        0x080015b6:    2100        .!      MOVS     r1,#0
        0x080015b8:    7001        .p      STRB     r1,[r0,#0]
        0x080015ba:    bd30        0.      POP      {r4,r5,pc}
    $d
        0x080015bc:    0001869f    ....    DCD    99999
        0x080015c0:    08001d68    h...    DCD    134225256
    $t
    i.oled_service
    oled_service
        0x080015c4:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x080015c8:    4607        .F      MOV      r7,r0
        0x080015ca:    4841        AH      LDR      r0,[pc,#260] ; [0x80016d0] = 0x20000098
        0x080015cc:    460b        .F      MOV      r3,r1
        0x080015ce:    b086        ..      SUB      sp,sp,#0x18
        0x080015d0:    6841        Ah      LDR      r1,[r0,#4]
        0x080015d2:    1a79        y.      SUBS     r1,r7,r1
        0x080015d4:    d437        7.      BMI      0x8001646 ; oled_service + 130
        0x080015d6:    4680        .F      MOV      r8,r0
        0x080015d8:    6800        .h      LDR      r0,[r0,#0]
        0x080015da:    4e3e        >N      LDR      r6,[pc,#248] ; [0x80016d4] = 0x20000488
        0x080015dc:    f44f7afa    O..z    MOV      r10,#0x1f4
        0x080015e0:    b160        `.      CBZ      r0,0x80015fc ; oled_service + 56
        0x080015e2:    f04f0c00    O...    MOV      r12,#0
        0x080015e6:    466a        jF      MOV      r2,sp
        0x080015e8:    eb0c004c    ..L.    ADD      r0,r12,r12,LSL #1
        0x080015ec:    eb00100c    ....    ADD      r0,r0,r12,LSL #4
        0x080015f0:    18c1        ..      ADDS     r1,r0,r3
        0x080015f2:    2000        .       MOVS     r0,#0
        0x080015f4:    780c        .x      LDRB     r4,[r1,#0]
        0x080015f6:    b34c        L.      CBZ      r4,0x800164c ; oled_service + 136
        0x080015f8:    1c49        I.      ADDS     r1,r1,#1
        0x080015fa:    e028        (.      B        0x800164e ; oled_service + 138
        0x080015fc:    221a        ."      MOVS     r2,#0x1a
        0x080015fe:    4936        6I      LDR      r1,[pc,#216] ; [0x80016d8] = 0x8001e3a
        0x08001600:    2000        .       MOVS     r0,#0
        0x08001602:    f000fa7f    ....    BL       transfer ; 0x8001b04
        0x08001606:    f8c80000    ....    STR      r0,[r8,#0]
        0x0800160a:    2800        .(      CMP      r0,#0
        0x0800160c:    d002        ..      BEQ      0x8001614 ; oled_service + 80
        0x0800160e:    f04f0001    O...    MOV      r0,#1
        0x08001612:    e000        ..      B        0x8001616 ; oled_service + 82
        0x08001614:    4650        PF      MOV      r0,r10
        0x08001616:    4438        8D      ADD      r0,r0,r7
        0x08001618:    f8c80004    ....    STR      r0,[r8,#4]
        0x0800161c:    d013        ..      BEQ      0x8001646 ; oled_service + 130
        0x0800161e:    f04f0100    O...    MOV      r1,#0
        0x08001622:    f04f0301    O...    MOV      r3,#1
        0x08001626:    eb0102c1    ....    ADD      r2,r1,r1,LSL #3
        0x0800162a:    f04f0000    O...    MOV      r0,#0
        0x0800162e:    eb060242    ..B.    ADD      r2,r6,r2,LSL #1
        0x08001632:    5c14        .\      LDRB     r4,[r2,r0]
        0x08001634:    b104        ..      CBZ      r4,0x8001638 ; oled_service + 116
        0x08001636:    5413        .T      STRB     r3,[r2,r0]
        0x08001638:    f1000001    ....    ADD      r0,r0,#1
        0x0800163c:    2812        .(      CMP      r0,#0x12
        0x0800163e:    d3f8        ..      BCC      0x8001632 ; oled_service + 110
        0x08001640:    1c49        I.      ADDS     r1,r1,#1
        0x08001642:    2904        .)      CMP      r1,#4
        0x08001644:    d3ef        ..      BCC      0x8001626 ; oled_service + 98
        0x08001646:    b006        ..      ADD      sp,sp,#0x18
        0x08001648:    e8bd87f0    ....    POP      {r4-r10,pc}
        0x0800164c:    2420         $      MOVS     r4,#0x20
        0x0800164e:    5414        .T      STRB     r4,[r2,r0]
        0x08001650:    1c40        @.      ADDS     r0,r0,#1
        0x08001652:    2812        .(      CMP      r0,#0x12
        0x08001654:    d3ce        ..      BCC      0x80015f4 ; oled_service + 48
        0x08001656:    eb0c00cc    ....    ADD      r0,r12,r12,LSL #3
        0x0800165a:    2400        .$      MOVS     r4,#0
        0x0800165c:    eb060540    ..@.    ADD      r5,r6,r0,LSL #1
        0x08001660:    5d11        .]      LDRB     r1,[r2,r4]
        0x08001662:    5d28        (]      LDRB     r0,[r5,r4]
        0x08001664:    b900        ..      CBNZ     r0,0x8001668 ; oled_service + 164
        0x08001666:    2020                MOVS     r0,#0x20
        0x08001668:    4281        .B      CMP      r1,r0
        0x0800166a:    d102        ..      BNE      0x8001672 ; oled_service + 174
        0x0800166c:    1c64        d.      ADDS     r4,r4,#1
        0x0800166e:    2c12        .,      CMP      r4,#0x12
        0x08001670:    d3f6        ..      BCC      0x8001660 ; oled_service + 156
        0x08001672:    2c12        .,      CMP      r4,#0x12
        0x08001674:    d001        ..      BEQ      0x800167a ; oled_service + 182
        0x08001676:    1c66        f.      ADDS     r6,r4,#1
        0x08001678:    e00f        ..      B        0x800169a ; oled_service + 214
        0x0800167a:    f10c0c01    ....    ADD      r12,r12,#1
        0x0800167e:    f1bc0f04    ....    CMP      r12,#4
        0x08001682:    d3b1        ..      BCC      0x80015e8 ; oled_service + 36
        0x08001684:    3719        .7      ADDS     r7,r7,#0x19
        0x08001686:    f8c87004    ...p    STR      r7,[r8,#4]
        0x0800168a:    e7dc        ..      B        0x8001646 ; oled_service + 130
        0x0800168c:    5d91        .]      LDRB     r1,[r2,r6]
        0x0800168e:    5da8        .]      LDRB     r0,[r5,r6]
        0x08001690:    b900        ..      CBNZ     r0,0x8001694 ; oled_service + 208
        0x08001692:    2020                MOVS     r0,#0x20
        0x08001694:    4281        .B      CMP      r1,r0
        0x08001696:    d002        ..      BEQ      0x800169e ; oled_service + 218
        0x08001698:    1c76        v.      ADDS     r6,r6,#1
        0x0800169a:    2e12        ..      CMP      r6,#0x12
        0x0800169c:    d3f6        ..      BCC      0x800168c ; oled_service + 200
        0x0800169e:    4691        .F      MOV      r9,r2
        0x080016a0:    1913        ..      ADDS     r3,r2,r4
        0x080016a2:    1b32        2.      SUBS     r2,r6,r4
        0x080016a4:    4621        !F      MOV      r1,r4
        0x080016a6:    4660        `F      MOV      r0,r12
        0x080016a8:    f7fffc1a    ....    BL       draw_run ; 0x8000ee0
        0x080016ac:    f8c80000    ....    STR      r0,[r8,#0]
        0x080016b0:    b148        H.      CBZ      r0,0x80016c6 ; oled_service + 258
        0x080016b2:    4649        IF      MOV      r1,r9
        0x080016b4:    42b4        .B      CMP      r4,r6
        0x080016b6:    d203        ..      BCS      0x80016c0 ; oled_service + 252
        0x080016b8:    5d0b        .]      LDRB     r3,[r1,r4]
        0x080016ba:    552b        +U      STRB     r3,[r5,r4]
        0x080016bc:    1c64        d.      ADDS     r4,r4,#1
        0x080016be:    e7f9        ..      B        0x80016b4 ; oled_service + 240
        0x080016c0:    b108        ..      CBZ      r0,0x80016c6 ; oled_service + 258
        0x080016c2:    2001        .       MOVS     r0,#1
        0x080016c4:    e000        ..      B        0x80016c8 ; oled_service + 260
        0x080016c6:    4650        PF      MOV      r0,r10
        0x080016c8:    4438        8D      ADD      r0,r0,r7
        0x080016ca:    f8c80004    ....    STR      r0,[r8,#4]
        0x080016ce:    e7ba        ..      B        0x8001646 ; oled_service + 130
    $d
        0x080016d0:    20000098    ...     DCD    536871064
        0x080016d4:    20000488    ...     DCD    536872072
        0x080016d8:    08001e3a    :...    DCD    134225466
    $t
    i.put
    put
        0x080016dc:    4a02        .J      LDR      r2,[pc,#8] ; [0x80016e8] = 0x200002fc
        0x080016de:    5411        .T      STRB     r1,[r2,r0]
        0x080016e0:    4410        .D      ADD      r0,r0,r2
        0x080016e2:    0a09        ..      LSRS     r1,r1,#8
        0x080016e4:    7041        Ap      STRB     r1,[r0,#1]
        0x080016e6:    4770        pG      BX       lr
    $d
        0x080016e8:    200002fc    ...     DCD    536871676
    $t
    i.receive
    receive
        0x080016ec:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x080016f0:    4c40        @L      LDR      r4,[pc,#256] ; [0x80017f4] = 0x20000334
        0x080016f2:    2700        .'      MOVS     r7,#0
        0x080016f4:    f1a40624    ..$.    SUB      r6,r4,#0x24
        0x080016f8:    f64e2260    N.`"    MOV      r2,#0xea60
        0x080016fc:    6237        7b      STR      r7,[r6,#0x20]
        0x080016fe:    69f0        .i      LDR      r0,[r6,#0x1c]
        0x08001700:    493d        =I      LDR      r1,[pc,#244] ; [0x80017f8] = 0x20000000
        0x08001702:    f5a47513    ...u    SUB      r5,r4,#0x24c
        0x08001706:    4290        .B      CMP      r0,r2
        0x08001708:    da01        ..      BGE      0x800170e ; receive + 34
        0x0800170a:    1c40        @.      ADDS     r0,r0,#1
        0x0800170c:    61f0        .a      STR      r0,[r6,#0x1c]
        0x0800170e:    4688        .F      MOV      r8,r1
        0x08001710:    46c4        .F      MOV      r12,r8
        0x08001712:    f8d8004c    ..L.    LDR      r0,[r8,#0x4c]
        0x08001716:    f8d81050    ..P.    LDR      r1,[r8,#0x50]
        0x0800171a:    4288        .B      CMP      r0,r1
        0x0800171c:    d068        h.      BEQ      0x80017f0 ; receive + 260
        0x0800171e:    4837        7H      LDR      r0,[pc,#220] ; [0x80017fc] = 0x200001fc
        0x08001720:    f8dc104c    ..L.    LDR      r1,[r12,#0x4c]
        0x08001724:    5c41        A\      LDRB     r1,[r0,r1]
        0x08001726:    f8dc004c    ..L.    LDR      r0,[r12,#0x4c]
        0x0800172a:    1c40        @.      ADDS     r0,r0,#1
        0x0800172c:    f000007f    ....    AND      r0,r0,#0x7f
        0x08001730:    f8cc004c    ..L.    STR      r0,[r12,#0x4c]
        0x08001734:    f8dc0014    ....    LDR      r0,[r12,#0x14]
        0x08001738:    b110        ..      CBZ      r0,0x8001740 ; receive + 84
        0x0800173a:    2801        .(      CMP      r0,#1
        0x0800173c:    d003        ..      BEQ      0x8001746 ; receive + 90
        0x0800173e:    e00c        ..      B        0x800175a ; receive + 110
        0x08001740:    29a5        .)      CMP      r1,#0xa5
        0x08001742:    d1e5        ..      BNE      0x8001710 ; receive + 36
        0x08001744:    e009        ..      B        0x800175a ; receive + 110
        0x08001746:    295a        Z)      CMP      r1,#0x5a
        0x08001748:    d007        ..      BEQ      0x800175a ; receive + 110
        0x0800174a:    29a5        .)      CMP      r1,#0xa5
        0x0800174c:    d003        ..      BEQ      0x8001756 ; receive + 106
        0x0800174e:    2000        .       MOVS     r0,#0
        0x08001750:    f8c80014    ....    STR      r0,[r8,#0x14]
        0x08001754:    e7dc        ..      B        0x8001710 ; receive + 36
        0x08001756:    2001        .       MOVS     r0,#1
        0x08001758:    e7fa        ..      B        0x8001750 ; receive + 100
        0x0800175a:    5429        )T      STRB     r1,[r5,r0]
        0x0800175c:    1c40        @.      ADDS     r0,r0,#1
        0x0800175e:    f8cc0014    ....    STR      r0,[r12,#0x14]
        0x08001762:    2814        .(      CMP      r0,#0x14
        0x08001764:    d3d4        ..      BCC      0x8001710 ; receive + 36
        0x08001766:    2200        ."      MOVS     r2,#0
        0x08001768:    4610        .F      MOV      r0,r2
        0x0800176a:    f8cc7014    ...p    STR      r7,[r12,#0x14]
        0x0800176e:    5c2b        +\      LDRB     r3,[r5,r0]
        0x08001770:    1c40        @.      ADDS     r0,r0,#1
        0x08001772:    441a        .D      ADD      r2,r2,r3
        0x08001774:    2812        .(      CMP      r0,#0x12
        0x08001776:    d3fa        ..      BCC      0x800176e ; receive + 130
        0x08001778:    290a        .)      CMP      r1,#0xa
        0x0800177a:    d1c9        ..      BNE      0x8001710 ; receive + 36
        0x0800177c:    78a8        .x      LDRB     r0,[r5,#2]
        0x0800177e:    2802        .(      CMP      r0,#2
        0x08001780:    d1c6        ..      BNE      0x8001710 ; receive + 36
        0x08001782:    7ca9        .|      LDRB     r1,[r5,#0x12]
        0x08001784:    b2d0        ..      UXTB     r0,r2
        0x08001786:    4288        .B      CMP      r0,r1
        0x08001788:    d1c2        ..      BNE      0x8001710 ; receive + 36
        0x0800178a:    f8dc0018    ....    LDR      r0,[r12,#0x18]
        0x0800178e:    b158        X.      CBZ      r0,0x80017a8 ; receive + 188
        0x08001790:    78e8        .x      LDRB     r0,[r5,#3]
        0x08001792:    f89c1000    ....    LDRB     r1,[r12,#0]
        0x08001796:    4288        .B      CMP      r0,r1
        0x08001798:    d0ba        ..      BEQ      0x8001710 ; receive + 36
        0x0800179a:    69f2        .i      LDR      r2,[r6,#0x1c]
        0x0800179c:    2a1e        .*      CMP      r2,#0x1e
        0x0800179e:    da03        ..      BGE      0x80017a8 ; receive + 188
        0x080017a0:    1a40        @.      SUBS     r0,r0,r1
        0x080017a2:    b2c0        ..      UXTB     r0,r0
        0x080017a4:    287f        .(      CMP      r0,#0x7f
        0x080017a6:    d8b3        ..      BHI      0x8001710 ; receive + 36
        0x080017a8:    78e8        .x      LDRB     r0,[r5,#3]
        0x080017aa:    f88c0000    ....    STRB     r0,[r12,#0]
        0x080017ae:    2001        .       MOVS     r0,#1
        0x080017b0:    f8cc0018    ....    STR      r0,[r12,#0x18]
        0x080017b4:    e9c67007    ...p    STRD     r7,r0,[r6,#0x1c]
        0x080017b8:    1d28        (.      ADDS     r0,r5,#4
        0x080017ba:    f000fa8d    ....    BL       word ; 0x8001cd8
        0x080017be:    6020         `      STR      r0,[r4,#0]
        0x080017c0:    1da8        ..      ADDS     r0,r5,#6
        0x080017c2:    f000fa89    ....    BL       word ; 0x8001cd8
        0x080017c6:    6060        ``      STR      r0,[r4,#4]
        0x080017c8:    480d        .H      LDR      r0,[pc,#52] ; [0x8001800] = 0x200000f0
        0x080017ca:    f000fa85    ....    BL       word ; 0x8001cd8
        0x080017ce:    61a0        .a      STR      r0,[r4,#0x18]
        0x080017d0:    480b        .H      LDR      r0,[pc,#44] ; [0x8001800] = 0x200000f0
        0x080017d2:    1c80        ..      ADDS     r0,r0,#2
        0x080017d4:    f000fa80    ....    BL       word ; 0x8001cd8
        0x080017d8:    61e0        .a      STR      r0,[r4,#0x1c]
        0x080017da:    7b28        ({      LDRB     r0,[r5,#0xc]
        0x080017dc:    60a0        .`      STR      r0,[r4,#8]
        0x080017de:    7b68        h{      LDRB     r0,[r5,#0xd]
        0x080017e0:    60e0        .`      STR      r0,[r4,#0xc]
        0x080017e2:    7ba8        .{      LDRB     r0,[r5,#0xe]
        0x080017e4:    6120         a      STR      r0,[r4,#0x10]
        0x080017e6:    7be8        .{      LDRB     r0,[r5,#0xf]
        0x080017e8:    6160        `a      STR      r0,[r4,#0x14]
        0x080017ea:    7c28        (|      LDRB     r0,[r5,#0x10]
        0x080017ec:    6220         b      STR      r0,[r4,#0x20]
        0x080017ee:    e78f        ..      B        0x8001710 ; receive + 36
        0x080017f0:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x080017f4:    20000334    4..     DCD    536871732
        0x080017f8:    20000000    ...     DCD    536870912
        0x080017fc:    200001fc    ...     DCD    536871420
        0x08001800:    200000f0    ...     DCD    536871152
    $t
    i.render
    render
        0x08001804:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08001808:    4604        .F      MOV      r4,r0
        0x0800180a:    68c0        .h      LDR      r0,[r0,#0xc]
        0x0800180c:    460f        .F      MOV      r7,r1
        0x0800180e:    281e        .(      CMP      r0,#0x1e
        0x08001810:    da01        ..      BGE      0x8001816 ; render + 18
        0x08001812:    2501        .%      MOVS     r5,#1
        0x08001814:    e000        ..      B        0x8001818 ; render + 20
        0x08001816:    2500        .%      MOVS     r5,#0
        0x08001818:    68a6        .h      LDR      r6,[r4,#8]
        0x0800181a:    f106005a    ..Z.    ADD      r0,r6,#0x5a
        0x0800181e:    28b5        .(      CMP      r0,#0xb5
        0x08001820:    d300        ..      BCC      0x8001824 ; render + 32
        0x08001822:    2600        .&      MOVS     r6,#0
        0x08001824:    a12a        *.      ADR      r1,{pc}+0xac ; 0x80018d0
        0x08001826:    4638        8F      MOV      r0,r7
        0x08001828:    f7fefd7b    ..{.    BL       append ; 0x8000322
        0x0800182c:    6821        !h      LDR      r1,[r4,#0]
        0x0800182e:    f7fffea1    ....    BL       number ; 0x8001574
        0x08001832:    a128        (.      ADR      r1,{pc}+0xa2 ; 0x80018d4
        0x08001834:    f7fefd75    ..u.    BL       append ; 0x8000322
        0x08001838:    b11d        ..      CBZ      r5,0x8001842 ; render + 62
        0x0800183a:    6861        ah      LDR      r1,[r4,#4]
        0x0800183c:    f7fffe9a    ....    BL       number ; 0x8001574
        0x08001840:    e002        ..      B        0x8001848 ; render + 68
        0x08001842:    a125        %.      ADR      r1,{pc}+0x96 ; 0x80018d8
        0x08001844:    f7fefd6d    ..m.    BL       append ; 0x8000322
        0x08001848:    a125        %.      ADR      r1,{pc}+0x98 ; 0x80018e0
        0x0800184a:    f1070013    ....    ADD      r0,r7,#0x13
        0x0800184e:    f7fefd68    ..h.    BL       append ; 0x8000322
        0x08001852:    b135        5.      CBZ      r5,0x8001862 ; render + 94
        0x08001854:    e9d42100    ...!    LDRD     r2,r1,[r4,#0]
        0x08001858:    1a89        ..      SUBS     r1,r1,r2
        0x0800185a:    1b89        ..      SUBS     r1,r1,r6
        0x0800185c:    f7fffe8a    ....    BL       number ; 0x8001574
        0x08001860:    e002        ..      B        0x8001868 ; render + 100
        0x08001862:    a11d        ..      ADR      r1,{pc}+0x76 ; 0x80018d8
        0x08001864:    f7fefd5d    ..].    BL       append ; 0x8000322
        0x08001868:    6aa1        .j      LDR      r1,[r4,#0x28]
        0x0800186a:    b119        ..      CBZ      r1,0x8001874 ; render + 112
        0x0800186c:    b115        ..      CBZ      r5,0x8001874 ; render + 112
        0x0800186e:    a11d        ..      ADR      r1,{pc}+0x76 ; 0x80018e4
        0x08001870:    f7fefd57    ..W.    BL       append ; 0x8000322
        0x08001874:    a11d        ..      ADR      r1,{pc}+0x78 ; 0x80018ec
        0x08001876:    f1070026    ..&.    ADD      r0,r7,#0x26
        0x0800187a:    f7fefd52    ..R.    BL       append ; 0x8000322
        0x0800187e:    4606        .F      MOV      r6,r0
        0x08001880:    69e0        .i      LDR      r0,[r4,#0x1c]
        0x08001882:    f7fffbaf    ....    BL       grip_status ; 0x8000fe4
        0x08001886:    f8060b01    ....    STRB     r0,[r6],#1
        0x0800188a:    b11d        ..      CBZ      r5,0x8001894 ; render + 144
        0x0800188c:    6a20         j      LDR      r0,[r4,#0x20]
        0x0800188e:    f7fffba9    ....    BL       grip_status ; 0x8000fe4
        0x08001892:    e000        ..      B        0x8001896 ; render + 146
        0x08001894:    202d        -       MOVS     r0,#0x2d
        0x08001896:    7030        0p      STRB     r0,[r6,#0]
        0x08001898:    1c70        p.      ADDS     r0,r6,#1
        0x0800189a:    a116        ..      ADR      r1,{pc}+0x5a ; 0x80018f4
        0x0800189c:    f7fefd41    ..A.    BL       append ; 0x8000322
        0x080018a0:    7d21        !}      LDRB     r1,[r4,#0x14]
        0x080018a2:    3130        01      ADDS     r1,r1,#0x30
        0x080018a4:    f8001b01    ....    STRB     r1,[r0],#1
        0x080018a8:    b11d        ..      CBZ      r5,0x80018b2 ; render + 174
        0x080018aa:    7e21        !~      LDRB     r1,[r4,#0x18]
        0x080018ac:    3130        01      ADDS     r1,r1,#0x30
        0x080018ae:    b2c9        ..      UXTB     r1,r1
        0x080018b0:    e000        ..      B        0x80018b4 ; render + 176
        0x080018b2:    212d        -!      MOVS     r1,#0x2d
        0x080018b4:    7001        .p      STRB     r1,[r0,#0]
        0x080018b6:    2100        .!      MOVS     r1,#0
        0x080018b8:    7041        Ap      STRB     r1,[r0,#1]
        0x080018ba:    4620         F      MOV      r0,r4
        0x080018bc:    f7fffba2    ....    BL       guidance ; 0x8001004
        0x080018c0:    4601        .F      MOV      r1,r0
        0x080018c2:    f1070039    ..9.    ADD      r0,r7,#0x39
        0x080018c6:    e8bd41f0    ...A    POP      {r4-r8,lr}
        0x080018ca:    f7febd2a    ..*.    B        append ; 0x8000322
    $d
        0x080018ce:    0000        ..      DCW    0
        0x080018d0:    0000004d    M...    DCD    77
        0x080018d4:    00005320     S..    DCD    21280
        0x080018d8:    2d2d2d2d    ----    DCD    757935405
        0x080018dc:    00002d2d    --..    DCD    11565
        0x080018e0:    00000045    E...    DCD    69
        0x080018e4:    414c4120     ALA    DCD    1095516448
        0x080018e8:    00004d52    RM..    DCD    19794
        0x080018ec:    50495247    GRIP    DCD    1346982471
        0x080018f0:    00000020     ...    DCD    32
        0x080018f4:    00004620     F..    DCD    17952
    $t
    i.snapshot
    snapshot
        0x080018f8:    4916        .I      LDR      r1,[pc,#88] ; [0x8001954] = 0x20000358
        0x080018fa:    b510        ..      PUSH     {r4,lr}
        0x080018fc:    f1a10248    ..H.    SUB      r2,r1,#0x48
        0x08001900:    f5a17304    ...s    SUB      r3,r1,#0x210
        0x08001904:    b672        r.      CPSID    i
        0x08001906:    4c14        .L      LDR      r4,[pc,#80] ; [0x8001958] = 0x40020410
        0x08001908:    6824        $h      LDR      r4,[r4,#0]
        0x0800190a:    6344        Dc      STR      r4,[r0,#0x34]
        0x0800190c:    4c13        .L      LDR      r4,[pc,#76] ; [0x800195c] = 0x20000000
        0x0800190e:    6e24        $n      LDR      r4,[r4,#0x60]
        0x08001910:    6384        .c      STR      r4,[r0,#0x38]
        0x08001912:    680c        .h      LDR      r4,[r1,#0]
        0x08001914:    6004        .`      STR      r4,[r0,#0]
        0x08001916:    6a54        Tj      LDR      r4,[r2,#0x24]
        0x08001918:    6044        D`      STR      r4,[r0,#4]
        0x0800191a:    6ddc        .m      LDR      r4,[r3,#0x5c]
        0x0800191c:    6084        .`      STR      r4,[r0,#8]
        0x0800191e:    4c0d        .L      LDR      r4,[pc,#52] ; [0x8001954] = 0x20000358
        0x08001920:    3c48        H<      SUBS     r4,r4,#0x48
        0x08001922:    69e4        .i      LDR      r4,[r4,#0x1c]
        0x08001924:    60c4        .`      STR      r4,[r0,#0xc]
        0x08001926:    688c        .h      LDR      r4,[r1,#8]
        0x08001928:    6104        .a      STR      r4,[r0,#0x10]
        0x0800192a:    68cc        .h      LDR      r4,[r1,#0xc]
        0x0800192c:    6144        Da      STR      r4,[r0,#0x14]
        0x0800192e:    6b14        .k      LDR      r4,[r2,#0x30]
        0x08001930:    6184        .a      STR      r4,[r0,#0x18]
        0x08001932:    6a0c        .j      LDR      r4,[r1,#0x20]
        0x08001934:    61c4        .a      STR      r4,[r0,#0x1c]
        0x08001936:    6c54        Tl      LDR      r4,[r2,#0x44]
        0x08001938:    6204        .b      STR      r4,[r0,#0x20]
        0x0800193a:    690c        .i      LDR      r4,[r1,#0x10]
        0x0800193c:    6244        Db      STR      r4,[r0,#0x24]
        0x0800193e:    6949        Ii      LDR      r1,[r1,#0x14]
        0x08001940:    6b92        .k      LDR      r2,[r2,#0x38]
        0x08001942:    4311        .C      ORRS     r1,r1,r2
        0x08001944:    6281        .b      STR      r1,[r0,#0x28]
        0x08001946:    6fd9        .o      LDR      r1,[r3,#0x7c]
        0x08001948:    62c1        .b      STR      r1,[r0,#0x2c]
        0x0800194a:    6f99        .o      LDR      r1,[r3,#0x78]
        0x0800194c:    6301        .c      STR      r1,[r0,#0x30]
        0x0800194e:    b662        b.      CPSIE    i
        0x08001950:    bd10        ..      POP      {r4,pc}
    $d
        0x08001952:    0000        ..      DCW    0
        0x08001954:    20000358    X..     DCD    536871768
        0x08001958:    40020410    ...@    DCD    1073873936
        0x0800195c:    20000000    ...     DCD    536870912
    $t
    i.tick
    tick
        0x08001960:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x08001964:    4e5e        ^N      LDR      r6,[pc,#376] ; [0x8001ae0] = 0x20000000
        0x08001966:    6e70        pn      LDR      r0,[r6,#0x64]
        0x08001968:    2800        .(      CMP      r0,#0
        0x0800196a:    d06f        o.      BEQ      0x8001a4c ; tick + 236
        0x0800196c:    6e30        0n      LDR      r0,[r6,#0x60]
        0x0800196e:    07c0        ..      LSLS     r0,r0,#31
        0x08001970:    d002        ..      BEQ      0x8001978 ; tick + 24
        0x08001972:    f44f3080    O..0    MOV      r0,#0x10000
        0x08001976:    e000        ..      B        0x800197a ; tick + 26
        0x08001978:    2001        .       MOVS     r0,#1
        0x0800197a:    495a        ZI      LDR      r1,[pc,#360] ; [0x8001ae4] = 0x40020000
        0x0800197c:    6188        .a      STR      r0,[r1,#0x18]
        0x0800197e:    6e30        0n      LDR      r0,[r6,#0x60]
        0x08001980:    b908        ..      CBNZ     r0,0x8001986 ; tick + 38
        0x08001982:    4678        xF      MOV      r0,pc
        0x08001984:    67b0        .g      STR      r0,[r6,#0x78]
        0x08001986:    f8d19010    ....    LDR      r9,[r1,#0x10]
        0x0800198a:    468a        .F      MOV      r10,r1
        0x0800198c:    4856        VH      LDR      r0,[pc,#344] ; [0x8001ae8] = 0x40020410
        0x0800198e:    6805        .h      LDR      r5,[r0,#0]
        0x08001990:    6e30        0n      LDR      r0,[r6,#0x60]
        0x08001992:    43ec        .C      MVNS     r4,r5
        0x08001994:    1c40        @.      ADDS     r0,r0,#1
        0x08001996:    6630        0f      STR      r0,[r6,#0x60]
        0x08001998:    f7fffea8    ....    BL       receive ; 0x80016ec
        0x0800199c:    4b50        PK      LDR      r3,[pc,#320] ; [0x8001ae0] = 0x20000000
        0x0800199e:    f4047090    ...p    AND      r0,r4,#0x120
        0x080019a2:    3324        $3      ADDS     r3,r3,#0x24
        0x080019a4:    1f1a        ..      SUBS     r2,r3,#4
        0x080019a6:    1f11        ..      SUBS     r1,r2,#4
        0x080019a8:    f7fffa88    ....    BL       debounce ; 0x8000ebc
        0x080019ac:    4f4f        OO      LDR      r7,[pc,#316] ; [0x8001aec] = 0x20000310
        0x080019ae:    f04f0b01    O...    MOV      r11,#1
        0x080019b2:    4680        .F      MOV      r8,r0
        0x080019b4:    f8c7b000    ....    STR      r11,[r7,#0]
        0x080019b8:    6c30        0l      LDR      r0,[r6,#0x40]
        0x080019ba:    4b49        IK      LDR      r3,[pc,#292] ; [0x8001ae0] = 0x20000000
        0x080019bc:    6078        x`      STR      r0,[r7,#4]
        0x080019be:    3330        03      ADDS     r3,r3,#0x30
        0x080019c0:    1f1a        ..      SUBS     r2,r3,#4
        0x080019c2:    1f11        ..      SUBS     r1,r2,#4
        0x080019c4:    f3c400c0    ....    UBFX     r0,r4,#3,#1
        0x080019c8:    f7fffa78    ..x.    BL       debounce ; 0x8000ebc
        0x080019cc:    60b8        .`      STR      r0,[r7,#8]
        0x080019ce:    6cb2        .l      LDR      r2,[r6,#0x48]
        0x080019d0:    f3c41100    ....    UBFX     r1,r4,#4,#1
        0x080019d4:    4311        .C      ORRS     r1,r1,r2
        0x080019d6:    60f9        .`      STR      r1,[r7,#0xc]
        0x080019d8:    6e31        1n      LDR      r1,[r6,#0x60]
        0x080019da:    290c        .)      CMP      r1,#0xc
        0x080019dc:    d103        ..      BNE      0x80019e6 ; tick + 134
        0x080019de:    b110        ..      CBZ      r0,0x80019e6 ; tick + 134
        0x080019e0:    2004        .       MOVS     r0,#4
        0x080019e2:    f7feffad    ....    BL       dc_lock ; 0x8000940
        0x080019e6:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x080019ea:    6138        8a      STR      r0,[r7,#0x10]
        0x080019ec:    f3c82000    ...     UBFX     r0,r8,#8,#1
        0x080019f0:    6178        xa      STR      r0,[r7,#0x14]
        0x080019f2:    f3c530c0    ...0    UBFX     r0,r5,#15,#1
        0x080019f6:    61b8        .a      STR      r0,[r7,#0x18]
        0x080019f8:    6e30        0n      LDR      r0,[r6,#0x60]
        0x080019fa:    f7fffc0b    ....    BL       line ; 0x8001214
        0x080019fe:    493b        ;I      LDR      r1,[pc,#236] ; [0x8001aec] = 0x20000310
        0x08001a00:    4602        .F      MOV      r2,r0
        0x08001a02:    3148        H1      ADDS     r1,r1,#0x48
        0x08001a04:    4839        9H      LDR      r0,[pc,#228] ; [0x8001aec] = 0x20000310
        0x08001a06:    f7fefcc7    ....    BL       control ; 0x8000398
        0x08001a0a:    4b38        8K      LDR      r3,[pc,#224] ; [0x8001aec] = 0x20000310
        0x08001a0c:    3348        H3      ADDS     r3,r3,#0x48
        0x08001a0e:    6a98        .j      LDR      r0,[r3,#0x28]
        0x08001a10:    b138        8.      CBZ      r0,0x8001a22 ; tick + 194
        0x08001a12:    b672        r.      CPSID    i
        0x08001a14:    6878        xh      LDR      r0,[r7,#4]
        0x08001a16:    6c31        1l      LDR      r1,[r6,#0x40]
        0x08001a18:    1a08        ..      SUBS     r0,r1,r0
        0x08001a1a:    6430        0d      STR      r0,[r6,#0x40]
        0x08001a1c:    b662        b.      CPSIE    i
        0x08001a1e:    2000        .       MOVS     r0,#0
        0x08001a20:    6078        x`      STR      r0,[r7,#4]
        0x08001a22:    6ad9        .j      LDR      r1,[r3,#0x2c]
        0x08001a24:    b109        ..      CBZ      r1,0x8001a2a ; tick + 202
        0x08001a26:    2000        .       MOVS     r0,#0
        0x08001a28:    e000        ..      B        0x8001a2c ; tick + 204
        0x08001a2a:    6a58        Xj      LDR      r0,[r3,#0x24]
        0x08001a2c:    ea5f6209    _..b    LSLS     r2,r9,#24
        0x08001a30:    d502        ..      BPL      0x8001a38 ; tick + 216
        0x08001a32:    2203        ."      MOVS     r2,#3
        0x08001a34:    fb90f0f2    ....    SDIV     r0,r0,r2
        0x08001a38:    04ea        ..      LSLS     r2,r5,#19
        0x08001a3a:    f44f747a    O.zt    MOV      r4,#0x3e8
        0x08001a3e:    d501        ..      BPL      0x8001a44 ; tick + 228
        0x08001a40:    2000        .       MOVS     r0,#0
        0x08001a42:    e008        ..      B        0x8001a56 ; tick + 246
        0x08001a44:    42a0        .B      CMP      r0,r4
        0x08001a46:    dd02        ..      BLE      0x8001a4e ; tick + 238
        0x08001a48:    4620         F      MOV      r0,r4
        0x08001a4a:    e004        ..      B        0x8001a56 ; tick + 246
        0x08001a4c:    e045        E.      B        0x8001ada ; tick + 378
        0x08001a4e:    4a28        (J      LDR      r2,[pc,#160] ; [0x8001af0] = 0xfffffc18
        0x08001a50:    4290        .B      CMP      r0,r2
        0x08001a52:    da00        ..      BGE      0x8001a56 ; tick + 246
        0x08001a54:    4610        .F      MOV      r0,r2
        0x08001a56:    b111        ..      CBZ      r1,0x8001a5e ; tick + 254
        0x08001a58:    f44f4100    O..A    MOV      r1,#0x8000
        0x08001a5c:    e001        ..      B        0x8001a62 ; tick + 258
        0x08001a5e:    f04f4100    O..A    MOV      r1,#0x80000000
        0x08001a62:    f8ca1018    ....    STR      r1,[r10,#0x18]
        0x08001a66:    2800        .(      CMP      r0,#0
        0x08001a68:    dd01        ..      BLE      0x8001a6e ; tick + 270
        0x08001a6a:    4922        "I      LDR      r1,[pc,#136] ; [0x8001af4] = 0x20001
        0x08001a6c:    e004        ..      B        0x8001a78 ; tick + 280
        0x08001a6e:    da01        ..      BGE      0x8001a74 ; tick + 276
        0x08001a70:    4921        !I      LDR      r1,[pc,#132] ; [0x8001af8] = 0x10002
        0x08001a72:    e001        ..      B        0x8001a78 ; tick + 280
        0x08001a74:    f44f3140    O.@1    MOV      r1,#0x30000
        0x08001a78:    691a        .i      LDR      r2,[r3,#0x10]
        0x08001a7a:    b112        ..      CBZ      r2,0x8001a82 ; tick + 290
        0x08001a7c:    f04f0209    O...    MOV      r2,#9
        0x08001a80:    e001        ..      B        0x8001a86 ; tick + 294
        0x08001a82:    f04f0219    O...    MOV      r2,#0x19
        0x08001a86:    fa0bf202    ....    LSL      r2,r11,r2
        0x08001a8a:    ea410102    A...    ORR      r1,r1,r2
        0x08001a8e:    695a        Zi      LDR      r2,[r3,#0x14]
        0x08001a90:    b90a        ..      CBNZ     r2,0x8001a96 ; tick + 310
        0x08001a92:    68da        .h      LDR      r2,[r3,#0xc]
        0x08001a94:    b112        ..      CBZ      r2,0x8001a9c ; tick + 316
        0x08001a96:    f04f020a    O...    MOV      r2,#0xa
        0x08001a9a:    e001        ..      B        0x8001aa0 ; tick + 320
        0x08001a9c:    f04f021a    O...    MOV      r2,#0x1a
        0x08001aa0:    fa0bf502    ....    LSL      r5,r11,r2
        0x08001aa4:    4a15        .J      LDR      r2,[pc,#84] ; [0x8001afc] = 0x40020418
        0x08001aa6:    ea410105    A...    ORR      r1,r1,r5
        0x08001aaa:    6011        .`      STR      r1,[r2,#0]
        0x08001aac:    2800        .(      CMP      r0,#0
        0x08001aae:    d003        ..      BEQ      0x8001ab8 ; tick + 344
        0x08001ab0:    da03        ..      BGE      0x8001aba ; tick + 346
        0x08001ab2:    f1c00000    ....    RSB      r0,r0,#0
        0x08001ab6:    e000        ..      B        0x8001aba ; tick + 346
        0x08001ab8:    4620         F      MOV      r0,r4
        0x08001aba:    4911        .I      LDR      r1,[pc,#68] ; [0x8001b00] = 0x40000434
        0x08001abc:    6008        .`      STR      r0,[r1,#0]
        0x08001abe:    6e30        0n      LDR      r0,[r6,#0x60]
        0x08001ac0:    f04f0105    O...    MOV      r1,#5
        0x08001ac4:    fbb0f2f1    ....    UDIV     r2,r0,r1
        0x08001ac8:    fb010012    ....    MLS      r0,r1,r2,r0
        0x08001acc:    2801        .(      CMP      r0,#1
        0x08001ace:    d104        ..      BNE      0x8001ada ; tick + 378
        0x08001ad0:    4648        HF      MOV      r0,r9
        0x08001ad2:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x08001ad6:    f000b859    ..Y.    B.W      transmit ; 0x8001b8c
        0x08001ada:    e8bd9ff0    ....    POP      {r4-r12,pc}
    $d
        0x08001ade:    0000        ..      DCW    0
        0x08001ae0:    20000000    ...     DCD    536870912
        0x08001ae4:    40020000    ...@    DCD    1073872896
        0x08001ae8:    40020410    ...@    DCD    1073873936
        0x08001aec:    20000310    ...     DCD    536871696
        0x08001af0:    fffffc18    ....    DCD    4294966296
        0x08001af4:    00020001    ....    DCD    131073
        0x08001af8:    00010002    ....    DCD    65538
        0x08001afc:    40020418    ...@    DCD    1073873944
        0x08001b00:    40000434    4..@    DCD    1073742900
    $t
    i.transfer
    transfer
        0x08001b04:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08001b08:    4f1f        .O      LDR      r7,[pc,#124] ; [0x8001b88] = 0x40020418
        0x08001b0a:    4604        .F      MOV      r4,r0
        0x08001b0c:    f44f40c0    O..@    MOV      r0,#0x6000
        0x08001b10:    4616        .F      MOV      r6,r2
        0x08001b12:    460d        .F      MOV      r5,r1
        0x08001b14:    6038        8`      STR      r0,[r7,#0]
        0x08001b16:    f7fefc0e    ....    BL       bus_delay ; 0x8000336
        0x08001b1a:    481b        .H      LDR      r0,[pc,#108] ; [0x8001b88] = 0x40020418
        0x08001b1c:    3808        .8      SUBS     r0,r0,#8
        0x08001b1e:    6800        .h      LDR      r0,[r0,#0]
        0x08001b20:    f3c03041    ..A0    UBFX     r0,r0,#13,#2
        0x08001b24:    2803        .(      CMP      r0,#3
        0x08001b26:    d002        ..      BEQ      0x8001b2e ; transfer + 42
        0x08001b28:    2000        .       MOVS     r0,#0
        0x08001b2a:    e8bd81f0    ....    POP      {r4-r8,pc}
        0x08001b2e:    f04f4080    O..@    MOV      r0,#0x40000000
        0x08001b32:    6038        8`      STR      r0,[r7,#0]
        0x08001b34:    f7fefbff    ....    BL       bus_delay ; 0x8000336
        0x08001b38:    f04f5000    O..P    MOV      r0,#0x20000000
        0x08001b3c:    6038        8`      STR      r0,[r7,#0]
        0x08001b3e:    2078        x       MOVS     r0,#0x78
        0x08001b40:    f000f8d0    ....    BL       write_byte ; 0x8001ce4
        0x08001b44:    b128        (.      CBZ      r0,0x8001b52 ; transfer + 78
        0x08001b46:    4620         F      MOV      r0,r4
        0x08001b48:    f000f8cc    ....    BL       write_byte ; 0x8001ce4
        0x08001b4c:    b108        ..      CBZ      r0,0x8001b52 ; transfer + 78
        0x08001b4e:    2401        .$      MOVS     r4,#1
        0x08001b50:    e006        ..      B        0x8001b60 ; transfer + 92
        0x08001b52:    2400        .$      MOVS     r4,#0
        0x08001b54:    e004        ..      B        0x8001b60 ; transfer + 92
        0x08001b56:    f8150b01    ....    LDRB     r0,[r5],#1
        0x08001b5a:    f000f8c3    ....    BL       write_byte ; 0x8001ce4
        0x08001b5e:    4604        .F      MOV      r4,r0
        0x08001b60:    b10c        ..      CBZ      r4,0x8001b66 ; transfer + 98
        0x08001b62:    1e76        v.      SUBS     r6,r6,#1
        0x08001b64:    d2f7        ..      BCS      0x8001b56 ; transfer + 82
        0x08001b66:    f04f40c0    O..@    MOV      r0,#0x60000000
        0x08001b6a:    6038        8`      STR      r0,[r7,#0]
        0x08001b6c:    f7fefbe3    ....    BL       bus_delay ; 0x8000336
        0x08001b70:    f44f5000    O..P    MOV      r0,#0x2000
        0x08001b74:    6038        8`      STR      r0,[r7,#0]
        0x08001b76:    f7fefbde    ....    BL       bus_delay ; 0x8000336
        0x08001b7a:    f44f4080    O..@    MOV      r0,#0x4000
        0x08001b7e:    6038        8`      STR      r0,[r7,#0]
        0x08001b80:    f7fefbd9    ....    BL       bus_delay ; 0x8000336
        0x08001b84:    4620         F      MOV      r0,r4
        0x08001b86:    e7d0        ..      B        0x8001b2a ; transfer + 38
    $d
        0x08001b88:    40020418    ...@    DCD    1073873944
    $t
    i.transmit
    transmit
        0x08001b8c:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08001b90:    4f25        %O      LDR      r7,[pc,#148] ; [0x8001c28] = 0x20000000
        0x08001b92:    4680        .F      MOV      r8,r0
        0x08001b94:    4c23        #L      LDR      r4,[pc,#140] ; [0x8001c24] = 0x20000358
        0x08001b96:    6878        xh      LDR      r0,[r7,#4]
        0x08001b98:    2500        .%      MOVS     r5,#0
        0x08001b9a:    2814        .(      CMP      r0,#0x14
        0x08001b9c:    d340        @.      BCC      0x8001c20 ; transmit + 148
        0x08001b9e:    ea5f60c8    _..`    LSLS     r0,r8,#27
        0x08001ba2:    d43d        =.      BMI      0x8001c20 ; transmit + 148
        0x08001ba4:    f1a4065c    ..\.    SUB      r6,r4,#0x5c
        0x08001ba8:    20a5        .       MOVS     r0,#0xa5
        0x08001baa:    7030        0p      STRB     r0,[r6,#0]
        0x08001bac:    205a        Z       MOVS     r0,#0x5a
        0x08001bae:    7070        pp      STRB     r0,[r6,#1]
        0x08001bb0:    2001        .       MOVS     r0,#1
        0x08001bb2:    70b0        .p      STRB     r0,[r6,#2]
        0x08001bb4:    7878        xx      LDRB     r0,[r7,#1]
        0x08001bb6:    70f0        .p      STRB     r0,[r6,#3]
        0x08001bb8:    1c40        @.      ADDS     r0,r0,#1
        0x08001bba:    7078        xp      STRB     r0,[r7,#1]
        0x08001bbc:    f1a40048    ..H.    SUB      r0,r4,#0x48
        0x08001bc0:    6841        Ah      LDR      r1,[r0,#4]
        0x08001bc2:    2004        .       MOVS     r0,#4
        0x08001bc4:    f7fffd8a    ....    BL       put ; 0x80016dc
        0x08001bc8:    2006        .       MOVS     r0,#6
        0x08001bca:    6861        ah      LDR      r1,[r4,#4]
        0x08001bcc:    f7fffd86    ....    BL       put ; 0x80016dc
        0x08001bd0:    2008        .       MOVS     r0,#8
        0x08001bd2:    69a1        .i      LDR      r1,[r4,#0x18]
        0x08001bd4:    f7fffd82    ....    BL       put ; 0x80016dc
        0x08001bd8:    200a        .       MOVS     r0,#0xa
        0x08001bda:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08001bdc:    f7fffd7e    ..~.    BL       put ; 0x80016dc
        0x08001be0:    7a20         z      LDRB     r0,[r4,#8]
        0x08001be2:    7330        0s      STRB     r0,[r6,#0xc]
        0x08001be4:    7b20         {      LDRB     r0,[r4,#0xc]
        0x08001be6:    7370        ps      STRB     r0,[r6,#0xd]
        0x08001be8:    7c20         |      LDRB     r0,[r4,#0x10]
        0x08001bea:    73b0        .s      STRB     r0,[r6,#0xe]
        0x08001bec:    7d20         }      LDRB     r0,[r4,#0x14]
        0x08001bee:    73f0        .s      STRB     r0,[r6,#0xf]
        0x08001bf0:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08001bf4:    7430        0t      STRB     r0,[r6,#0x10]
        0x08001bf6:    7838        8x      LDRB     r0,[r7,#0]
        0x08001bf8:    7470        pt      STRB     r0,[r6,#0x11]
        0x08001bfa:    2000        .       MOVS     r0,#0
        0x08001bfc:    5c31        1\      LDRB     r1,[r6,r0]
        0x08001bfe:    1c40        @.      ADDS     r0,r0,#1
        0x08001c00:    440d        .D      ADD      r5,r5,r1
        0x08001c02:    2812        .(      CMP      r0,#0x12
        0x08001c04:    d3fa        ..      BCC      0x8001bfc ; transmit + 112
        0x08001c06:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x08001c0a:    4428        (D      ADD      r0,r0,r5
        0x08001c0c:    74b0        .t      STRB     r0,[r6,#0x12]
        0x08001c0e:    200a        .       MOVS     r0,#0xa
        0x08001c10:    74f0        .t      STRB     r0,[r6,#0x13]
        0x08001c12:    2000        .       MOVS     r0,#0
        0x08001c14:    6078        x`      STR      r0,[r7,#4]
        0x08001c16:    4805        .H      LDR      r0,[pc,#20] ; [0x8001c2c] = 0x40011000
        0x08001c18:    68c1        .h      LDR      r1,[r0,#0xc]
        0x08001c1a:    f0410180    A...    ORR      r1,r1,#0x80
        0x08001c1e:    60c1        .`      STR      r1,[r0,#0xc]
        0x08001c20:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08001c24:    20000358    X..     DCD    536871768
        0x08001c28:    20000000    ...     DCD    536870912
        0x08001c2c:    40011000    ...@    DCD    1073811456
    $t
    i.uart_status
    uart_status
        0x08001c30:    b5fe        ..      PUSH     {r1-r7,lr}
        0x08001c32:    4e25        %N      LDR      r6,[pc,#148] ; [0x8001cc8] = 0x20000000
        0x08001c34:    6ef4        .n      LDR      r4,[r6,#0x6c]
        0x08001c36:    6eb1        .n      LDR      r1,[r6,#0x68]
        0x08001c38:    1b09        ..      SUBS     r1,r1,r4
        0x08001c3a:    1e49        I.      SUBS     r1,r1,#1
        0x08001c3c:    b2c9        ..      UXTB     r1,r1
        0x08001c3e:    2958        X)      CMP      r1,#0x58
        0x08001c40:    d340        @.      BCC      0x8001cc4 ; uart_status + 148
        0x08001c42:    4d22        "M      LDR      r5,[pc,#136] ; [0x8001ccc] = 0x20000388
        0x08001c44:    2100        .!      MOVS     r1,#0
        0x08001c46:    eb010241    ..A.    ADD      r2,r1,r1,LSL #1
        0x08001c4a:    eb021201    ....    ADD      r2,r2,r1,LSL #4
        0x08001c4e:    4402        .D      ADD      r2,r2,r0
        0x08001c50:    e003        ..      B        0x8001c5a ; uart_status + 42
        0x08001c52:    552b        +U      STRB     r3,[r5,r4]
        0x08001c54:    1c64        d.      ADDS     r4,r4,#1
        0x08001c56:    b2e4        ..      UXTB     r4,r4
        0x08001c58:    1c52        R.      ADDS     r2,r2,#1
        0x08001c5a:    7813        .x      LDRB     r3,[r2,#0]
        0x08001c5c:    2b00        .+      CMP      r3,#0
        0x08001c5e:    d1f8        ..      BNE      0x8001c52 ; uart_status + 34
        0x08001c60:    2903        .)      CMP      r1,#3
        0x08001c62:    d101        ..      BNE      0x8001c68 ; uart_status + 56
        0x08001c64:    6f32        2o      LDR      r2,[r6,#0x70]
        0x08001c66:    b1b2        ..      CBZ      r2,0x8001c96 ; uart_status + 102
        0x08001c68:    227c        |"      MOVS     r2,#0x7c
        0x08001c6a:    552a        *U      STRB     r2,[r5,r4]
        0x08001c6c:    1c64        d.      ADDS     r4,r4,#1
        0x08001c6e:    1c49        I.      ADDS     r1,r1,#1
        0x08001c70:    b2e4        ..      UXTB     r4,r4
        0x08001c72:    2904        .)      CMP      r1,#4
        0x08001c74:    d3e7        ..      BCC      0x8001c46 ; uart_status + 22
        0x08001c76:    6f30        0o      LDR      r0,[r6,#0x70]
        0x08001c78:    b1d0        ..      CBZ      r0,0x8001cb0 ; uart_status + 128
        0x08001c7a:    a115        ..      ADR      r1,{pc}+0x56 ; 0x8001cd0
        0x08001c7c:    4668        hF      MOV      r0,sp
        0x08001c7e:    f7fefb50    ..P.    BL       append ; 0x8000322
        0x08001c82:    6f31        1o      LDR      r1,[r6,#0x70]
        0x08001c84:    f7fffc76    ..v.    BL       number ; 0x8001574
        0x08001c88:    6f70        po      LDR      r0,[r6,#0x74]
        0x08001c8a:    5528        (U      STRB     r0,[r5,r4]
        0x08001c8c:    1c64        d.      ADDS     r4,r4,#1
        0x08001c8e:    b2e0        ..      UXTB     r0,r4
        0x08001c90:    2100        .!      MOVS     r1,#0
        0x08001c92:    466b        kF      MOV      r3,sp
        0x08001c94:    e005        ..      B        0x8001ca2 ; uart_status + 114
        0x08001c96:    220d        ."      MOVS     r2,#0xd
        0x08001c98:    e7e7        ..      B        0x8001c6a ; uart_status + 58
        0x08001c9a:    542a        *T      STRB     r2,[r5,r0]
        0x08001c9c:    1c40        @.      ADDS     r0,r0,#1
        0x08001c9e:    b2c0        ..      UXTB     r0,r0
        0x08001ca0:    1c49        I.      ADDS     r1,r1,#1
        0x08001ca2:    5c5a        Z\      LDRB     r2,[r3,r1]
        0x08001ca4:    2a00        .*      CMP      r2,#0
        0x08001ca6:    d1f8        ..      BNE      0x8001c9a ; uart_status + 106
        0x08001ca8:    210d        .!      MOVS     r1,#0xd
        0x08001caa:    5429        )T      STRB     r1,[r5,r0]
        0x08001cac:    1c40        @.      ADDS     r0,r0,#1
        0x08001cae:    b2c4        ..      UXTB     r4,r0
        0x08001cb0:    200a        .       MOVS     r0,#0xa
        0x08001cb2:    5528        (U      STRB     r0,[r5,r4]
        0x08001cb4:    1c64        d.      ADDS     r4,r4,#1
        0x08001cb6:    b2e0        ..      UXTB     r0,r4
        0x08001cb8:    66f0        .f      STR      r0,[r6,#0x6c]
        0x08001cba:    4806        .H      LDR      r0,[pc,#24] ; [0x8001cd4] = 0x4000440c
        0x08001cbc:    6801        .h      LDR      r1,[r0,#0]
        0x08001cbe:    f0410180    A...    ORR      r1,r1,#0x80
        0x08001cc2:    6001        .`      STR      r1,[r0,#0]
        0x08001cc4:    bdfe        ..      POP      {r1-r7,pc}
    $d
        0x08001cc6:    0000        ..      DCW    0
        0x08001cc8:    20000000    ...     DCD    536870912
        0x08001ccc:    20000388    ...     DCD    536871816
        0x08001cd0:    00000023    #...    DCD    35
        0x08001cd4:    4000440c    .D.@    DCD    1073759244
    $t
    i.word
    word
        0x08001cd8:    7801        .x      LDRB     r1,[r0,#0]
        0x08001cda:    7840        @x      LDRB     r0,[r0,#1]
        0x08001cdc:    eb012000    ...     ADD      r0,r1,r0,LSL #8
        0x08001ce0:    b200        ..      SXTH     r0,r0
        0x08001ce2:    4770        pG      BX       lr
    i.write_byte
    write_byte
        0x08001ce4:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08001ce8:    2480        .$      MOVS     r4,#0x80
        0x08001cea:    01a6        ..      LSLS     r6,r4,#6
        0x08001cec:    4d13        .M      LDR      r5,[pc,#76] ; [0x8001d3c] = 0x40020418
        0x08001cee:    4681        .F      MOV      r9,r0
        0x08001cf0:    f44f4880    O..H    MOV      r8,#0x4000
        0x08001cf4:    f04f4a80    O..J    MOV      r10,#0x40000000
        0x08001cf8:    05a7        ..      LSLS     r7,r4,#22
        0x08001cfa:    ea190f04    ....    TST      r9,r4
        0x08001cfe:    d001        ..      BEQ      0x8001d04 ; write_byte + 32
        0x08001d00:    4640        @F      MOV      r0,r8
        0x08001d02:    e000        ..      B        0x8001d06 ; write_byte + 34
        0x08001d04:    4650        PF      MOV      r0,r10
        0x08001d06:    6028        (`      STR      r0,[r5,#0]
        0x08001d08:    f7fefb15    ....    BL       bus_delay ; 0x8000336
        0x08001d0c:    602e        .`      STR      r6,[r5,#0]
        0x08001d0e:    f7fefb12    ....    BL       bus_delay ; 0x8000336
        0x08001d12:    602f        /`      STR      r7,[r5,#0]
        0x08001d14:    0864        d.      LSRS     r4,r4,#1
        0x08001d16:    d1f0        ..      BNE      0x8001cfa ; write_byte + 22
        0x08001d18:    f8c58000    ....    STR      r8,[r5,#0]
        0x08001d1c:    f7fefb0b    ....    BL       bus_delay ; 0x8000336
        0x08001d20:    602e        .`      STR      r6,[r5,#0]
        0x08001d22:    f7fefb08    ....    BL       bus_delay ; 0x8000336
        0x08001d26:    4805        .H      LDR      r0,[pc,#20] ; [0x8001d3c] = 0x40020418
        0x08001d28:    3808        .8      SUBS     r0,r0,#8
        0x08001d2a:    6800        .h      LDR      r0,[r0,#0]
        0x08001d2c:    f3c03041    ..A0    UBFX     r0,r0,#13,#2
        0x08001d30:    2801        .(      CMP      r0,#1
        0x08001d32:    d000        ..      BEQ      0x8001d36 ; write_byte + 82
        0x08001d34:    2000        .       MOVS     r0,#0
        0x08001d36:    602f        /`      STR      r7,[r5,#0]
        0x08001d38:    e8bd87f0    ....    POP      {r4-r10,pc}
    $d
        0x08001d3c:    40020418    ...@    DCD    1073873944
    $d.realdata
    .constdata
        0x08001d40:    0000005a    Z...    DCD    90
        0x08001d44:    000000f0    ....    DCD    240
        0x08001d48:    ffffffc4    ....    DCD    4294967236
        0x08001d4c:    000000dc    ....    DCD    220
        0x08001d50:    00000000    ....    DCD    0
        0x08001d54:    000000b4    ....    DCD    180
    step
        0x08001d58:    00ff0100    ....    DCD    16711936
        0x08001d5c:    010000ff    ....    DCD    16777471
        0x08001d60:    ff000001    ....    DCD    4278190081
        0x08001d64:    0001ff00    ....    DCD    130816
    places
        0x08001d68:    00002710    .'..    DCD    10000
        0x08001d6c:    000003e8    ....    DCD    1000
        0x08001d70:    00000064    d...    DCD    100
        0x08001d74:    0000000a    ....    DCD    10
        0x08001d78:    00000001    ....    DCD    1
    .constdata
    font
        0x08001d7c:    4549513e    >QIE    DCD    1162432830
        0x08001d80:    7f42003e    >.B.    DCD    2135031870
        0x08001d84:    61420040    @.Ba    DCD    1631715392
        0x08001d88:    21464951    QIF!    DCD    558254417
        0x08001d8c:    314b4541    AEK1    DCD    827016513
        0x08001d90:    7f121418    ....    DCD    2131891224
        0x08001d94:    45452710    .'EE    DCD    1162159888
        0x08001d98:    4a3c3945    E9<J    DCD    1245460805
        0x08001d9c:    01304949    II0.    DCD    19941705
        0x08001da0:    03050971    q...    DCD    50661745
        0x08001da4:    49494936    6III    DCD    1229539638
        0x08001da8:    49490636    6.II    DCD    1229522486
        0x08001dac:    117e1e29    ).~.    DCD    293477929
        0x08001db0:    7f7e1111    ..~.    DCD    2138968337
        0x08001db4:    36494949    III6    DCD    910772553
        0x08001db8:    4141413e    >AAA    DCD    1094795582
        0x08001dbc:    41417f22    ".AA    DCD    1094811426
        0x08001dc0:    497f1c22    "..I    DCD    1233067042
        0x08001dc4:    7f414949    IIA.    DCD    2134985033
        0x08001dc8:    01090909    ....    DCD    17369353
        0x08001dcc:    4949413e    >AII    DCD    1229537598
        0x08001dd0:    08087f7a    z...    DCD    134774650
        0x08001dd4:    41007f08    ...A    DCD    1090551560
        0x08001dd8:    2000417f    .A.     DCD    536887679
        0x08001ddc:    013f4140    @A?.    DCD    20922688
        0x08001de0:    2214087f    ..."    DCD    571738239
        0x08001de4:    40407f41    A.@@    DCD    1077968705
        0x08001de8:    027f4040    @@..    DCD    41893952
        0x08001dec:    7f7f020c    ....    DCD    2139030028
        0x08001df0:    7f100804    ....    DCD    2131757060
        0x08001df4:    4141413e    >AAA    DCD    1094795582
        0x08001df8:    09097f3e    >...    DCD    151617342
        0x08001dfc:    413e0609    ..>A    DCD    1094583817
        0x08001e00:    7f5e2151    Q!^.    DCD    2136875345
        0x08001e04:    46291909    ..)F    DCD    1177098505
        0x08001e08:    49494946    FIII    DCD    1229539654
        0x08001e0c:    7f010131    1...    DCD    2130772273
        0x08001e10:    403f0101    ..?@    DCD    1077870849
        0x08001e14:    1f3f4040    @@?.    DCD    524238912
        0x08001e18:    1f204020     @ .    DCD    522207264
        0x08001e1c:    4038403f    ?@8@    DCD    1077428287
        0x08001e20:    0814633f    ?c..    DCD    135553855
        0x08001e24:    08076314    .c..    DCD    134701844
        0x08001e28:    61070870    p..a    DCD    1627850864
        0x08001e2c:    43454951    QIEC    DCD    1128614225
        0x08001e30:    083e0808    ..>.    DCD    138283016
        0x08001e34:    08080808    ....    DCD    134744072
        0x08001e38:    0808        ..      DCW    2056
    setup
        0x08001e3a:    d5ae        ..      DCW    54702
        0x08001e3c:    d33fa880    ..?.    DCD    3544164480
        0x08001e40:    148d4000    .@..    DCD    344801280
        0x08001e44:    c8a10220     ...    DCD    3365995040
        0x08001e48:    7f8112da    ....    DCD    2139165402
        0x08001e4c:    40dbf1d9    ...@    DCD    1088156121
        0x08001e50:    af2ea6a4    ....    DCD    2939070116
    Region$$Table$$Base
        0x08001e54:    08001e74    t...    DCD    134225524
        0x08001e58:    20000000    ...     DCD    536870912
        0x08001e5c:    000000a0    ....    DCD    160
        0x08001e60:    08000118    ....    DCD    134218008
        0x08001e64:    08001f14    ....    DCD    134225684
        0x08001e68:    200000a0    ...     DCD    536871072
        0x08001e6c:    00000490    ....    DCD    1168
        0x08001e70:    08000134    4...    DCD    134218036
    Region$$Table$$Limit

** Section #2 'RW_RAM' (SHT_PROGBITS) [SHF_ALLOC + SHF_WRITE]
    Size   : 160 bytes (alignment 8)
    Address: 0x20000000


** Section #3 'RW_RAM' (SHT_NOBITS) [SHF_ALLOC + SHF_WRITE]
    Size   : 1168 bytes (alignment 4)
    Address: 0x200000a0


** Section #4 '.debug_abbrev' (SHT_PROGBITS)
    Size   : 1476 bytes


** Section #5 '.debug_frame' (SHT_PROGBITS)
    Size   : 1832 bytes


** Section #6 '.debug_info' (SHT_PROGBITS)
    Size   : 17580 bytes


** Section #7 '.debug_line' (SHT_PROGBITS)
    Size   : 9524 bytes


** Section #8 '.debug_loc' (SHT_PROGBITS)
    Size   : 1972 bytes


** Section #9 '.debug_macinfo' (SHT_PROGBITS)
    Size   : 2728 bytes


** Section #10 '.debug_pubnames' (SHT_PROGBITS)
    Size   : 385 bytes


** Section #11 '.symtab' (SHT_SYMTAB)
    Size   : 6592 bytes (alignment 4)
    String table #12 '.strtab'
    Last local symbol no. 329


** Section #12 '.strtab' (SHT_STRTAB)
    Size   : 4644 bytes


** Section #13 '.note' (SHT_NOTE)
    Size   : 28 bytes (alignment 4)


** Section #14 '.comment' (SHT_PROGBITS)
    Size   : 2132 bytes


** Section #15 '.shstrtab' (SHT_STRTAB)
    Size   : 152 bytes


