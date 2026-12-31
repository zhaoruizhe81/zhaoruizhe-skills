
========================================================================

** ELF Header Information

    File Name: .\var4\startup\work\Slave\MDK-ARM\Slave\Slave.axf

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

    Program header offset: 43608 (0x0000aa58)
    Section header offset: 43640 (0x0000aa78)

    Section header string table index: 15

========================================================================

** Program header #0 (PT_LOAD) [PF_X + PF_W + PF_R + PF_ARM_ENTRY]
    Size : 6492 bytes (5472 bytes in file)
    Virtual address: 0x08000000 (Alignment 4)


========================================================================

** Section #1 'ER_FLASH' (SHT_PROGBITS) [SHF_ALLOC + SHF_EXECINSTR]
    Size   : 5356 bytes (alignment 4)
    Address: 0x08000000

    $d.realdata
    RESET
    __Vectors
        0x08000000:    20010000    ...     DCD    536936448
        0x08000004:    08000183    ....    DCD    134218115
        0x08000008:    08000187    ....    DCD    134218119
        0x0800000c:    08000187    ....    DCD    134218119
        0x08000010:    08000187    ....    DCD    134218119
        0x08000014:    08000187    ....    DCD    134218119
        0x08000018:    08000187    ....    DCD    134218119
        0x0800001c:    00000000    ....    DCD    0
        0x08000020:    00000000    ....    DCD    0
        0x08000024:    00000000    ....    DCD    0
        0x08000028:    00000000    ....    DCD    0
        0x0800002c:    08000187    ....    DCD    134218119
        0x08000030:    08000187    ....    DCD    134218119
        0x08000034:    00000000    ....    DCD    0
        0x08000038:    08000187    ....    DCD    134218119
        0x0800003c:    0800124d    M...    DCD    134222413
        0x08000040:    08000187    ....    DCD    134218119
        0x08000044:    08000187    ....    DCD    134218119
        0x08000048:    08000187    ....    DCD    134218119
        0x0800004c:    08000187    ....    DCD    134218119
        0x08000050:    08000187    ....    DCD    134218119
        0x08000054:    08000187    ....    DCD    134218119
        0x08000058:    08000187    ....    DCD    134218119
        0x0800005c:    08000187    ....    DCD    134218119
        0x08000060:    08000187    ....    DCD    134218119
        0x08000064:    08000187    ....    DCD    134218119
        0x08000068:    08000187    ....    DCD    134218119
        0x0800006c:    08000187    ....    DCD    134218119
        0x08000070:    08000187    ....    DCD    134218119
        0x08000074:    08000187    ....    DCD    134218119
        0x08000078:    08000187    ....    DCD    134218119
        0x0800007c:    08000187    ....    DCD    134218119
        0x08000080:    08000187    ....    DCD    134218119
        0x08000084:    08000187    ....    DCD    134218119
        0x08000088:    08000187    ....    DCD    134218119
        0x0800008c:    08000187    ....    DCD    134218119
        0x08000090:    08000187    ....    DCD    134218119
        0x08000094:    08000187    ....    DCD    134218119
        0x08000098:    08000187    ....    DCD    134218119
        0x0800009c:    08000d65    e...    DCD    134221157
        0x080000a0:    08000187    ....    DCD    134218119
        0x080000a4:    08000187    ....    DCD    134218119
        0x080000a8:    08000187    ....    DCD    134218119
        0x080000ac:    08000187    ....    DCD    134218119
        0x080000b0:    08000187    ....    DCD    134218119
        0x080000b4:    08000187    ....    DCD    134218119
        0x080000b8:    08000187    ....    DCD    134218119
        0x080000bc:    08000187    ....    DCD    134218119
        0x080000c0:    08000187    ....    DCD    134218119
        0x080000c4:    08000187    ....    DCD    134218119
        0x080000c8:    08000187    ....    DCD    134218119
        0x080000cc:    08000187    ....    DCD    134218119
        0x080000d0:    08000187    ....    DCD    134218119
        0x080000d4:    08000ee1    ....    DCD    134221537
        0x080000d8:    08000dad    ....    DCD    134221229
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
        0x08000110:    000013bc    ....    DCD    5052
        0x08000114:    000013dc    ....    DCD    5084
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
        0x08000158:    f000f829    ..).    BL       __user_setup_stackheap ; 0x80001ae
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
        0x08000162:    f000feef    ....    BL       main ; 0x8000f44
        0x08000166:    f000f847    ..G.    BL       exit ; 0x80001f8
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
        0x08000172:    f000f84b    ..K.    BL       _sys_exit ; 0x800020c
        0x08000176:    0000        ..      MOVS     r0,r0
    .text
    __user_initial_stackheap
        0x08000178:    4807        .H      LDR      r0,[pc,#28] ; [0x8000198] = 0x2000f000
        0x0800017a:    4908        .I      LDR      r1,[pc,#32] ; [0x800019c] = 0x20010000
        0x0800017c:    4602        .F      MOV      r2,r0
        0x0800017e:    4603        .F      MOV      r3,r0
        0x08000180:    4770        pG      BX       lr
    Reset_Handler
        0x08000182:    f7ffbfab    ....    B.W      __main ; 0x80000dc
    Trap
        0x08000186:    4806        .H      LDR      r0,[pc,#24] ; [0x80001a0] = 0x40020418
        0x08000188:    f44f3140    O.@1    MOV      r1,#0x30000
        0x0800018c:    6001        .`      STR      r1,[r0,#0]
        0x0800018e:    4805        .H      LDR      r0,[pc,#20] ; [0x80001a4] = 0x40020018
        0x08000190:    f44f4100    O..A    MOV      r1,#0x8000
        0x08000194:    6001        .`      STR      r1,[r0,#0]
        0x08000196:    e7fe        ..      B        0x8000196 ; Trap + 16
    $d
        0x08000198:    2000f000    ...     DCD    536932352
        0x0800019c:    20010000    ...     DCD    536936448
        0x080001a0:    40020418    ...@    DCD    1073873944
        0x080001a4:    40020018    ...@    DCD    1073872920
    $t
    .text
    __use_two_region_memory
        0x080001a8:    4770        pG      BX       lr
    __rt_heap_escrow$2region
        0x080001aa:    4770        pG      BX       lr
    __rt_heap_expand$2region
        0x080001ac:    4770        pG      BX       lr
    .text
    __user_setup_stackheap
        0x080001ae:    4675        uF      MOV      r5,lr
        0x080001b0:    f000f828    ..(.    BL       __user_libspace ; 0x8000204
        0x080001b4:    46ae        .F      MOV      lr,r5
        0x080001b6:    0005        ..      MOVS     r5,r0
        0x080001b8:    4669        iF      MOV      r1,sp
        0x080001ba:    4653        SF      MOV      r3,r10
        0x080001bc:    f0200007     ...    BIC      r0,r0,#7
        0x080001c0:    4685        .F      MOV      sp,r0
        0x080001c2:    b018        ..      ADD      sp,sp,#0x60
        0x080001c4:    b520         .      PUSH     {r5,lr}
        0x080001c6:    f7ffffd7    ....    BL       __user_initial_stackheap ; 0x8000178
        0x080001ca:    e8bd4020    .. @    POP      {r5,lr}
        0x080001ce:    f04f0600    O...    MOV      r6,#0
        0x080001d2:    f04f0700    O...    MOV      r7,#0
        0x080001d6:    f04f0800    O...    MOV      r8,#0
        0x080001da:    f04f0b00    O...    MOV      r11,#0
        0x080001de:    f0210107    !...    BIC      r1,r1,#7
        0x080001e2:    46ac        .F      MOV      r12,r5
        0x080001e4:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x080001e8:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x080001ec:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x080001f0:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x080001f4:    468d        .F      MOV      sp,r1
        0x080001f6:    4770        pG      BX       lr
    .text
    exit
        0x080001f8:    4604        .F      MOV      r4,r0
        0x080001fa:    f3af8000    ....    NOP.W    
        0x080001fe:    4620         F      MOV      r0,r4
        0x08000200:    f7ffffb3    ....    BL       __rt_exit ; 0x800016a
    .text
    __user_libspace
    __user_perproc_libspace
    __user_perthread_libspace
        0x08000204:    4800        .H      LDR      r0,[pc,#0] ; [0x8000208] = 0x20000410
        0x08000206:    4770        pG      BX       lr
    $d
        0x08000208:    20000410    ...     DCD    536871952
    $t
    .text
    _sys_exit
        0x0800020c:    4901        .I      LDR      r1,[pc,#4] ; [0x8000214] = 0x20026
        0x0800020e:    2018        .       MOVS     r0,#0x18
        0x08000210:    beab        ..      BKPT     #0xab
        0x08000212:    e7fe        ..      B        0x8000212 ; _sys_exit + 6
    $d
        0x08000214:    00020026    &...    DCD    131110
    $t
    .text
    __I$use$semihosting
    __use_no_semihosting_swi
        0x08000218:    4770        pG      BX       lr
    .text
    __semihosting_library_function
        0x0800021a:    0000        ..      MOVS     r0,r0
    i.control
    control
        0x0800021c:    e92d5fff    -.._    PUSH     {r0-r12,lr}
        0x08000220:    4604        .F      MOV      r4,r0
        0x08000222:    f1000524    ..$.    ADD      r5,r0,#0x24
        0x08000226:    48e2        .H      LDR      r0,[pc,#904] ; [0x80005b0] = 0x200000d0
        0x08000228:    4617        .F      MOV      r7,r2
        0x0800022a:    460e        .F      MOV      r6,r1
        0x0800022c:    6941        Ai      LDR      r1,[r0,#0x14]
        0x0800022e:    6862        bh      LDR      r2,[r4,#4]
        0x08000230:    4291        .B      CMP      r1,r2
        0x08000232:    d001        ..      BEQ      0x8000238 ; control + 28
        0x08000234:    2101        .!      MOVS     r1,#1
        0x08000236:    e000        ..      B        0x800023a ; control + 30
        0x08000238:    2100        .!      MOVS     r1,#0
        0x0800023a:    9101        ..      STR      r1,[sp,#4]
        0x0800023c:    2100        .!      MOVS     r1,#0
        0x0800023e:    4688        .F      MOV      r8,r1
        0x08000240:    9100        ..      STR      r1,[sp,#0]
        0x08000242:    6921        !i      LDR      r1,[r4,#0x10]
        0x08000244:    b119        ..      CBZ      r1,0x800024e ; control + 50
        0x08000246:    6961        ai      LDR      r1,[r4,#0x14]
        0x08000248:    b109        ..      CBZ      r1,0x800024e ; control + 50
        0x0800024a:    2101        .!      MOVS     r1,#1
        0x0800024c:    e000        ..      B        0x8000250 ; control + 52
        0x0800024e:    2100        .!      MOVS     r1,#0
        0x08000250:    9103        ..      STR      r1,[sp,#0xc]
        0x08000252:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08000254:    291e        .)      CMP      r1,#0x1e
        0x08000256:    db01        ..      BLT      0x800025c ; control + 64
        0x08000258:    2101        .!      MOVS     r1,#1
        0x0800025a:    e000        ..      B        0x800025e ; control + 66
        0x0800025c:    2100        .!      MOVS     r1,#0
        0x0800025e:    468b        .F      MOV      r11,r1
        0x08000260:    6a21        !j      LDR      r1,[r4,#0x20]
        0x08000262:    b121        !.      CBZ      r1,0x800026e ; control + 82
        0x08000264:    692a        *i      LDR      r2,[r5,#0x10]
        0x08000266:    b112        ..      CBZ      r2,0x800026e ; control + 82
        0x08000268:    f8d02080    ...     LDR      r2,[r0,#0x80]
        0x0800026c:    b3b2        ..      CBZ      r2,0x80002dc ; control + 192
        0x0800026e:    2200        ."      MOVS     r2,#0
        0x08000270:    9202        ..      STR      r2,[sp,#8]
        0x08000272:    b111        ..      CBZ      r1,0x800027a ; control + 94
        0x08000274:    6929        )i      LDR      r1,[r5,#0x10]
        0x08000276:    f8c01080    ....    STR      r1,[r0,#0x80]
        0x0800027a:    f04f0a00    O...    MOV      r10,#0
        0x0800027e:    f8c6a028    ..(.    STR      r10,[r6,#0x28]
        0x08000282:    6a21        !j      LDR      r1,[r4,#0x20]
        0x08000284:    b109        ..      CBZ      r1,0x800028a ; control + 110
        0x08000286:    2101        .!      MOVS     r1,#1
        0x08000288:    60c1        .`      STR      r1,[r0,#0xc]
        0x0800028a:    f1bb0f00    ....    CMP      r11,#0
        0x0800028e:    d001        ..      BEQ      0x8000294 ; control + 120
        0x08000290:    f8c0a00c    ....    STR      r10,[r0,#0xc]
        0x08000294:    6c82        .l      LDR      r2,[r0,#0x48]
        0x08000296:    4681        .F      MOV      r9,r0
        0x08000298:    eb000082    ....    ADD      r0,r0,r2,LSL #2
        0x0800029c:    6861        ah      LDR      r1,[r4,#4]
        0x0800029e:    6a00        .j      LDR      r0,[r0,#0x20]
        0x080002a0:    1a08        ..      SUBS     r0,r1,r0
        0x080002a2:    f2401147    @.G.    MOV      r1,#0x147
        0x080002a6:    f000f998    ....    BL       dc_bound ; 0x80005da
        0x080002aa:    2164        d!      MOVS     r1,#0x64
        0x080002ac:    4348        HC      MULS     r0,r1,r0
        0x080002ae:    f8c9004c    ..L.    STR      r0,[r9,#0x4c]
        0x080002b2:    6860        `h      LDR      r0,[r4,#4]
        0x080002b4:    f8c90014    ....    STR      r0,[r9,#0x14]
        0x080002b8:    f8d92048    ..H     LDR      r2,[r9,#0x48]
        0x080002bc:    eb090182    ....    ADD      r1,r9,r2,LSL #2
        0x080002c0:    6208        .b      STR      r0,[r1,#0x20]
        0x080002c2:    f8d90048    ..H.    LDR      r0,[r9,#0x48]
        0x080002c6:    210a        .!      MOVS     r1,#0xa
        0x080002c8:    1c40        @.      ADDS     r0,r0,#1
        0x080002ca:    fb90f2f1    ....    SDIV     r2,r0,r1
        0x080002ce:    fb010112    ....    MLS      r1,r1,r2,r0
        0x080002d2:    f8c91048    ..H.    STR      r1,[r9,#0x48]
        0x080002d6:    9801        ..      LDR      r0,[sp,#4]
        0x080002d8:    b938        8.      CBNZ     r0,0x80002ea ; control + 206
        0x080002da:    e002        ..      B        0x80002e2 ; control + 198
        0x080002dc:    e7ff        ..      B        0x80002de ; control + 194
        0x080002de:    2201        ."      MOVS     r2,#1
        0x080002e0:    e7c6        ..      B        0x8000270 ; control + 84
        0x080002e2:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x080002e6:    4649        IF      MOV      r1,r9
        0x080002e8:    b110        ..      CBZ      r0,0x80002f0 ; control + 212
        0x080002ea:    f8c9a010    ....    STR      r10,[r9,#0x10]
        0x080002ee:    e005        ..      B        0x80002fc ; control + 224
        0x080002f0:    6908        .i      LDR      r0,[r1,#0x10]
        0x080002f2:    281e        .(      CMP      r0,#0x1e
        0x080002f4:    da02        ..      BGE      0x80002fc ; control + 224
        0x080002f6:    1c40        @.      ADDS     r0,r0,#1
        0x080002f8:    f8c90010    ....    STR      r0,[r9,#0x10]
        0x080002fc:    68e0        .h      LDR      r0,[r4,#0xc]
        0x080002fe:    b108        ..      CBZ      r0,0x8000304 ; control + 232
        0x08000300:    2001        .       MOVS     r0,#1
        0x08000302:    e071        q.      B        0x80003e8 ; control + 460
        0x08000304:    f1bb0f00    ....    CMP      r11,#0
        0x08000308:    d001        ..      BEQ      0x800030e ; control + 242
        0x0800030a:    2003        .       MOVS     r0,#3
        0x0800030c:    e06c        l.      B        0x80003e8 ; control + 460
        0x0800030e:    9803        ..      LDR      r0,[sp,#0xc]
        0x08000310:    b108        ..      CBZ      r0,0x8000316 ; control + 250
        0x08000312:    2005        .       MOVS     r0,#5
        0x08000314:    e068        h.      B        0x80003e8 ; control + 460
        0x08000316:    b127        '.      CBZ      r7,0x8000322 ; control + 262
        0x08000318:    7838        8x      LDRB     r0,[r7,#0]
        0x0800031a:    2858        X(      CMP      r0,#0x58
        0x0800031c:    d101        ..      BNE      0x8000322 ; control + 262
        0x0800031e:    7878        xx      LDRB     r0,[r7,#1]
        0x08000320:    b140        @.      CBZ      r0,0x8000334 ; control + 280
        0x08000322:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000326:    2806        .(      CMP      r0,#6
        0x08000328:    d006        ..      BEQ      0x8000338 ; control + 284
        0x0800032a:    2807        .(      CMP      r0,#7
        0x0800032c:    d004        ..      BEQ      0x8000338 ; control + 284
        0x0800032e:    69a1        .i      LDR      r1,[r4,#0x18]
        0x08000330:    bbf1        ..      CBNZ     r1,0x80003b0 ; control + 404
        0x08000332:    e04e        N.      B        0x80003d2 ; control + 438
        0x08000334:    2009        .       MOVS     r0,#9
        0x08000336:    e057        W.      B        0x80003e8 ; control + 460
        0x08000338:    68a0        .h      LDR      r0,[r4,#8]
        0x0800033a:    b970        p.      CBNZ     r0,0x800035a ; control + 318
        0x0800033c:    f000fcf4    ....    BL       dc_still ; 0x8000d28
        0x08000340:    b158        X.      CBZ      r0,0x800035a ; control + 318
        0x08000342:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x08000346:    b141        A.      CBZ      r1,0x800035a ; control + 318
        0x08000348:    f8d90050    ..P.    LDR      r0,[r9,#0x50]
        0x0800034c:    b108        ..      CBZ      r0,0x8000352 ; control + 310
        0x0800034e:    6920         i      LDR      r0,[r4,#0x10]
        0x08000350:    e000        ..      B        0x8000354 ; control + 312
        0x08000352:    6960        `i      LDR      r0,[r4,#0x14]
        0x08000354:    b108        ..      CBZ      r0,0x800035a ; control + 318
        0x08000356:    2001        .       MOVS     r0,#1
        0x08000358:    e000        ..      B        0x800035c ; control + 320
        0x0800035a:    2000        .       MOVS     r0,#0
        0x0800035c:    ea5f0800    _...    MOVS     r8,r0
        0x08000360:    f04f0106    O...    MOV      r1,#6
        0x08000364:    d008        ..      BEQ      0x8000378 ; control + 348
        0x08000366:    f8950020    .. .    LDRB     r0,[r5,#0x20]
        0x0800036a:    0600        ..      LSLS     r0,r0,#24
        0x0800036c:    d50d        ..      BPL      0x800038a ; control + 366
        0x0800036e:    b17f        ..      CBZ      r7,0x8000390 ; control + 372
        0x08000370:    7838        8x      LDRB     r0,[r7,#0]
        0x08000372:    2855        U(      CMP      r0,#0x55
        0x08000374:    d003        ..      BEQ      0x800037e ; control + 354
        0x08000376:    e00b        ..      B        0x8000390 ; control + 372
        0x08000378:    f8c91004    ....    STR      r1,[r9,#4]
        0x0800037c:    e0b4        ..      B        0x80004e8 ; control + 716
        0x0800037e:    7878        xx      LDRB     r0,[r7,#1]
        0x08000380:    b930        0.      CBNZ     r0,0x8000390 ; control + 372
        0x08000382:    2107        .!      MOVS     r1,#7
        0x08000384:    f8c91004    ....    STR      r1,[r9,#4]
        0x08000388:    e006        ..      B        0x8000398 ; control + 380
        0x0800038a:    68a8        .h      LDR      r0,[r5,#8]
        0x0800038c:    2806        .(      CMP      r0,#6
        0x0800038e:    d0f3        ..      BEQ      0x8000378 ; control + 348
        0x08000390:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000394:    2807        .(      CMP      r0,#7
        0x08000396:    d14e        N.      BNE      0x8000436 ; control + 538
        0x08000398:    68a8        .h      LDR      r0,[r5,#8]
        0x0800039a:    2807        .(      CMP      r0,#7
        0x0800039c:    d004        ..      BEQ      0x80003a8 ; control + 396
        0x0800039e:    2800        .(      CMP      r0,#0
        0x080003a0:    d149        I.      BNE      0x8000436 ; control + 538
        0x080003a2:    68e8        .h      LDR      r0,[r5,#0xc]
        0x080003a4:    2800        .(      CMP      r0,#0
        0x080003a6:    d146        F.      BNE      0x8000436 ; control + 538
        0x080003a8:    2001        .       MOVS     r0,#1
        0x080003aa:    9000        ..      STR      r0,[sp,#0]
        0x080003ac:    6a20         j      LDR      r0,[r4,#0x20]
        0x080003ae:    e000        ..      B        0x80003b2 ; control + 406
        0x080003b0:    e019        ..      B        0x80003e6 ; control + 458
        0x080003b2:    2800        .(      CMP      r0,#0
        0x080003b4:    d03f        ?.      BEQ      0x8000436 ; control + 538
        0x080003b6:    69a0        .i      LDR      r0,[r4,#0x18]
        0x080003b8:    bbe8        ..      CBNZ     r0,0x8000436 ; control + 538
        0x080003ba:    f8c9a004    ....    STR      r10,[r9,#4]
        0x080003be:    f8c9a05c    ..\.    STR      r10,[r9,#0x5c]
        0x080003c2:    2008        .       MOVS     r0,#8
        0x080003c4:    f8c9a008    ....    STR      r10,[r9,#8]
        0x080003c8:    f04f0800    O...    MOV      r8,#0
        0x080003cc:    f8c90058    ..X.    STR      r0,[r9,#0x58]
        0x080003d0:    e08a        ..      B        0x80004e8 ; control + 716
        0x080003d2:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x080003d6:    b371        q.      CBZ      r1,0x8000436 ; control + 538
        0x080003d8:    68a9        .h      LDR      r1,[r5,#8]
        0x080003da:    2906        .)      CMP      r1,#6
        0x080003dc:    d003        ..      BEQ      0x80003e6 ; control + 458
        0x080003de:    2907        .)      CMP      r1,#7
        0x080003e0:    d005        ..      BEQ      0x80003ee ; control + 466
        0x080003e2:    68e8        .h      LDR      r0,[r5,#0xc]
        0x080003e4:    b130        0.      CBZ      r0,0x80003f4 ; control + 472
        0x080003e6:    2002        .       MOVS     r0,#2
        0x080003e8:    f000f9ec    ....    BL       dc_lock ; 0x80007c4
        0x080003ec:    e07c        |.      B        0x80004e8 ; control + 716
        0x080003ee:    2800        .(      CMP      r0,#0
        0x080003f0:    d1f9        ..      BNE      0x80003e6 ; control + 458
        0x080003f2:    e079        y.      B        0x80004e8 ; control + 716
        0x080003f4:    b12f        /.      CBZ      r7,0x8000402 ; control + 486
        0x080003f6:    7838        8x      LDRB     r0,[r7,#0]
        0x080003f8:    b118        ..      CBZ      r0,0x8000402 ; control + 486
        0x080003fa:    4639        9F      MOV      r1,r7
        0x080003fc:    4620         F      MOV      r0,r4
        0x080003fe:    f000f8f3    ....    BL       dc_command ; 0x80005e8
        0x08000402:    f8d90000    ....    LDR      r0,[r9,#0]
        0x08000406:    b9c8        ..      CBNZ     r0,0x800043c ; control + 544
        0x08000408:    9802        ..      LDR      r0,[sp,#8]
        0x0800040a:    b1b8        ..      CBZ      r0,0x800043c ; control + 544
        0x0800040c:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000410:    2804        .(      CMP      r0,#4
        0x08000412:    d113        ..      BNE      0x800043c ; control + 544
        0x08000414:    68a8        .h      LDR      r0,[r5,#8]
        0x08000416:    2804        .(      CMP      r0,#4
        0x08000418:    d110        ..      BNE      0x800043c ; control + 544
        0x0800041a:    68e8        .h      LDR      r0,[r5,#0xc]
        0x0800041c:    b970        p.      CBNZ     r0,0x800043c ; control + 544
        0x0800041e:    4620         F      MOV      r0,r4
        0x08000420:    f000f8ce    ....    BL       dc_both_still ; 0x80005c0
        0x08000424:    b150        P.      CBZ      r0,0x800043c ; control + 544
        0x08000426:    b127        '.      CBZ      r7,0x8000432 ; control + 534
        0x08000428:    7838        8x      LDRB     r0,[r7,#0]
        0x0800042a:    284f        O(      CMP      r0,#0x4f
        0x0800042c:    d101        ..      BNE      0x8000432 ; control + 534
        0x0800042e:    7878        xx      LDRB     r0,[r7,#1]
        0x08000430:    b120         .      CBZ      r0,0x800043c ; control + 544
        0x08000432:    2001        .       MOVS     r0,#1
        0x08000434:    e000        ..      B        0x8000438 ; control + 540
        0x08000436:    e057        W.      B        0x80004e8 ; control + 716
        0x08000438:    f000fb96    ....    BL       dc_request_grip ; 0x8000b68
        0x0800043c:    f8d90078    ..x.    LDR      r0,[r9,#0x78]
        0x08000440:    464f        OF      MOV      r7,r9
        0x08000442:    b188        ..      CBZ      r0,0x8000468 ; control + 588
        0x08000444:    6878        xh      LDR      r0,[r7,#4]
        0x08000446:    b978        x.      CBNZ     r0,0x8000468 ; control + 588
        0x08000448:    68a8        .h      LDR      r0,[r5,#8]
        0x0800044a:    b968        h.      CBNZ     r0,0x8000468 ; control + 588
        0x0800044c:    4620         F      MOV      r0,r4
        0x0800044e:    f000facd    ....    BL       dc_open ; 0x80009ec
        0x08000452:    b148        H.      CBZ      r0,0x8000468 ; control + 588
        0x08000454:    4620         F      MOV      r0,r4
        0x08000456:    f000f8b3    ....    BL       dc_both_still ; 0x80005c0
        0x0800045a:    b128        (.      CBZ      r0,0x8000468 ; control + 588
        0x0800045c:    f8c7a078    ..x.    STR      r10,[r7,#0x78]
        0x08000460:    2102        .!      MOVS     r1,#2
        0x08000462:    f8c7a01c    ....    STR      r10,[r7,#0x1c]
        0x08000466:    6079        y`      STR      r1,[r7,#4]
        0x08000468:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x0800046a:    b338        8.      CBZ      r0,0x80004bc ; control + 672
        0x0800046c:    6878        xh      LDR      r0,[r7,#4]
        0x0800046e:    2804        .(      CMP      r0,#4
        0x08000470:    d124        $.      BNE      0x80004bc ; control + 672
        0x08000472:    68a8        .h      LDR      r0,[r5,#8]
        0x08000474:    2804        .(      CMP      r0,#4
        0x08000476:    d121        !.      BNE      0x80004bc ; control + 672
        0x08000478:    4620         F      MOV      r0,r4
        0x0800047a:    f000f8a1    ....    BL       dc_both_still ; 0x80005c0
        0x0800047e:    b1e8        ..      CBZ      r0,0x80004bc ; control + 672
        0x08000480:    2001        .       MOVS     r0,#1
        0x08000482:    f000fb71    ..q.    BL       dc_request_grip ; 0x8000b68
        0x08000486:    4620         F      MOV      r0,r4
        0x08000488:    f000f988    ....    BL       dc_gripped ; 0x800079c
        0x0800048c:    b1b0        ..      CBZ      r0,0x80004bc ; control + 672
        0x0800048e:    4949        II      LDR      r1,[pc,#292] ; [0x80005b4] = 0x80014a4
        0x08000490:    4847        GH      LDR      r0,[pc,#284] ; [0x80005b0] = 0x200000d0
        0x08000492:    e9d12300    ...#    LDRD     r2,r3,[r1,#0]
        0x08000496:    3024        $0      ADDS     r0,r0,#0x24
        0x08000498:    e9c02318    ...#    STRD     r2,r3,[r0,#0x60]
        0x0800049c:    e9d12302    ...#    LDRD     r2,r3,[r1,#8]
        0x080004a0:    e9c0231a    ...#    STRD     r2,r3,[r0,#0x68]
        0x080004a4:    e9d12104    ...!    LDRD     r2,r1,[r1,#0x10]
        0x080004a8:    e9c0211c    ...!    STRD     r2,r1,[r0,#0x70]
        0x080004ac:    6db8        .m      LDR      r0,[r7,#0x58]
        0x080004ae:    2103        .!      MOVS     r1,#3
        0x080004b0:    f0400018    @...    ORR      r0,r0,#0x18
        0x080004b4:    65b8        .e      STR      r0,[r7,#0x58]
        0x080004b6:    4620         F      MOV      r0,r4
        0x080004b8:    f000fb62    ..b.    BL       dc_start_path ; 0x8000b80
        0x080004bc:    6d39        9m      LDR      r1,[r7,#0x50]
        0x080004be:    b109        ..      CBZ      r1,0x80004c4 ; control + 680
        0x080004c0:    6920         i      LDR      r0,[r4,#0x10]
        0x080004c2:    e000        ..      B        0x80004c6 ; control + 682
        0x080004c4:    6960        `i      LDR      r0,[r4,#0x14]
        0x080004c6:    b110        ..      CBZ      r0,0x80004ce ; control + 690
        0x080004c8:    f8c7a054    ..T.    STR      r10,[r7,#0x54]
        0x080004cc:    e008        ..      B        0x80004e0 ; control + 708
        0x080004ce:    6d78        xm      LDR      r0,[r7,#0x54]
        0x080004d0:    b118        ..      CBZ      r0,0x80004da ; control + 702
        0x080004d2:    1e40        @.      SUBS     r0,r0,#1
        0x080004d4:    6578        xe      STR      r0,[r7,#0x54]
        0x080004d6:    f43faf1c    ?...    BEQ      0x8000312 ; control + 246
        0x080004da:    b109        ..      CBZ      r1,0x80004e0 ; control + 708
        0x080004dc:    2800        .(      CMP      r0,#0
        0x080004de:    d0fa        ..      BEQ      0x80004d6 ; control + 698
        0x080004e0:    4631        1F      MOV      r1,r6
        0x080004e2:    4620         F      MOV      r0,r4
        0x080004e4:    f000fb5e    ..^.    BL       dc_step ; 0x8000ba4
        0x080004e8:    9801        ..      LDR      r0,[sp,#4]
        0x080004ea:    b9e0        ..      CBNZ     r0,0x8000526 ; control + 778
        0x080004ec:    464d        MF      MOV      r5,r9
        0x080004ee:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x080004f2:    f000f861    ..a.    BL       dc_abs ; 0x80005b8
        0x080004f6:    2864        d(      CMP      r0,#0x64
        0x080004f8:    db15        ..      BLT      0x8000526 ; control + 778
        0x080004fa:    6868        hh      LDR      r0,[r5,#4]
        0x080004fc:    2802        .(      CMP      r0,#2
        0x080004fe:    d012        ..      BEQ      0x8000526 ; control + 778
        0x08000500:    6ee8        .n      LDR      r0,[r5,#0x6c]
        0x08000502:    1c40        @.      ADDS     r0,r0,#1
        0x08000504:    66e8        .f      STR      r0,[r5,#0x6c]
        0x08000506:    286e        n(      CMP      r0,#0x6e
        0x08000508:    db02        ..      BLT      0x8000510 ; control + 756
        0x0800050a:    2006        .       MOVS     r0,#6
        0x0800050c:    f000f95a    ..Z.    BL       dc_lock ; 0x80007c4
        0x08000510:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x08000514:    6270        pb      STR      r0,[r6,#0x24]
        0x08000516:    f8d90004    ....    LDR      r0,[r9,#4]
        0x0800051a:    464d        MF      MOV      r5,r9
        0x0800051c:    2806        .(      CMP      r0,#6
        0x0800051e:    d00d        ..      BEQ      0x800053c ; control + 800
        0x08000520:    2807        .(      CMP      r0,#7
        0x08000522:    d003        ..      BEQ      0x800052c ; control + 784
        0x08000524:    e004        ..      B        0x8000530 ; control + 788
        0x08000526:    f8c9a06c    ..l.    STR      r10,[r9,#0x6c]
        0x0800052a:    e7f1        ..      B        0x8000510 ; control + 756
        0x0800052c:    9800        ..      LDR      r0,[sp,#0]
        0x0800052e:    b128        (.      CBZ      r0,0x800053c ; control + 800
        0x08000530:    2000        .       MOVS     r0,#0
        0x08000532:    62f0        .b      STR      r0,[r6,#0x2c]
        0x08000534:    6ab0        .j      LDR      r0,[r6,#0x28]
        0x08000536:    b118        ..      CBZ      r0,0x8000540 ; control + 804
        0x08000538:    2000        .       MOVS     r0,#0
        0x0800053a:    e002        ..      B        0x8000542 ; control + 806
        0x0800053c:    2001        .       MOVS     r0,#1
        0x0800053e:    e7f8        ..      B        0x8000532 ; control + 790
        0x08000540:    6860        `h      LDR      r0,[r4,#4]
        0x08000542:    6030        0`      STR      r0,[r6,#0]
        0x08000544:    6ce8        .l      LDR      r0,[r5,#0x4c]
        0x08000546:    6070        p`      STR      r0,[r6,#4]
        0x08000548:    6868        hh      LDR      r0,[r5,#4]
        0x0800054a:    60b0        .`      STR      r0,[r6,#8]
        0x0800054c:    68a8        .h      LDR      r0,[r5,#8]
        0x0800054e:    60f0        .`      STR      r0,[r6,#0xc]
        0x08000550:    6e28        (n      LDR      r0,[r5,#0x60]
        0x08000552:    61b0        .a      STR      r0,[r6,#0x18]
        0x08000554:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x08000556:    61f0        .a      STR      r0,[r6,#0x1c]
        0x08000558:    6d28        (m      LDR      r0,[r5,#0x50]
        0x0800055a:    6130        0a      STR      r0,[r6,#0x10]
        0x0800055c:    6e68        hn      LDR      r0,[r5,#0x64]
        0x0800055e:    6170        pa      STR      r0,[r6,#0x14]
        0x08000560:    f000fbe2    ....    BL       dc_still ; 0x8000d28
        0x08000564:    b108        ..      CBZ      r0,0x800056a ; control + 846
        0x08000566:    2120         !      MOVS     r1,#0x20
        0x08000568:    e000        ..      B        0x800056c ; control + 848
        0x0800056a:    2100        .!      MOVS     r1,#0
        0x0800056c:    6960        `i      LDR      r0,[r4,#0x14]
        0x0800056e:    b100        ..      CBZ      r0,0x8000572 ; control + 854
        0x08000570:    2004        .       MOVS     r0,#4
        0x08000572:    4301        .C      ORRS     r1,r1,r0
        0x08000574:    6daa        .m      LDR      r2,[r5,#0x58]
        0x08000576:    6920         i      LDR      r0,[r4,#0x10]
        0x08000578:    b100        ..      CBZ      r0,0x800057c ; control + 864
        0x0800057a:    2002        .       MOVS     r0,#2
        0x0800057c:    4302        .C      ORRS     r2,r2,r0
        0x0800057e:    6ea8        .n      LDR      r0,[r5,#0x68]
        0x08000580:    4311        .C      ORRS     r1,r1,r2
        0x08000582:    b100        ..      CBZ      r0,0x8000586 ; control + 874
        0x08000584:    2040        @       MOVS     r0,#0x40
        0x08000586:    4301        .C      ORRS     r1,r1,r0
        0x08000588:    ea5f0008    _...    MOVS     r0,r8
        0x0800058c:    d000        ..      BEQ      0x8000590 ; control + 884
        0x0800058e:    2080        .       MOVS     r0,#0x80
        0x08000590:    4301        .C      ORRS     r1,r1,r0
        0x08000592:    6868        hh      LDR      r0,[r5,#4]
        0x08000594:    2803        .(      CMP      r0,#3
        0x08000596:    d008        ..      BEQ      0x80005aa ; control + 910
        0x08000598:    2804        .(      CMP      r0,#4
        0x0800059a:    d006        ..      BEQ      0x80005aa ; control + 910
        0x0800059c:    2805        .(      CMP      r0,#5
        0x0800059e:    d004        ..      BEQ      0x80005aa ; control + 910
        0x080005a0:    2000        .       MOVS     r0,#0
        0x080005a2:    4301        .C      ORRS     r1,r1,r0
        0x080005a4:    6231        1b      STR      r1,[r6,#0x20]
        0x080005a6:    e8bd9fff    ....    POP      {r0-r12,pc}
        0x080005aa:    2001        .       MOVS     r0,#1
        0x080005ac:    e7f9        ..      B        0x80005a2 ; control + 902
    $d
        0x080005ae:    0000        ..      DCW    0
        0x080005b0:    200000d0    ...     DCD    536871120
        0x080005b4:    080014a4    ....    DCD    134223012
    $t
    i.dc_abs
    dc_abs
        0x080005b8:    2800        .(      CMP      r0,#0
        0x080005ba:    da00        ..      BGE      0x80005be ; dc_abs + 6
        0x080005bc:    4240        @B      RSBS     r0,r0,#0
        0x080005be:    4770        pG      BX       lr
    i.dc_both_still
    dc_both_still
        0x080005c0:    b510        ..      PUSH     {r4,lr}
        0x080005c2:    4604        .F      MOV      r4,r0
        0x080005c4:    f000fbb0    ....    BL       dc_still ; 0x8000d28
        0x080005c8:    b128        (.      CBZ      r0,0x80005d6 ; dc_both_still + 22
        0x080005ca:    f8940044    ..D.    LDRB     r0,[r4,#0x44]
        0x080005ce:    0680        ..      LSLS     r0,r0,#26
        0x080005d0:    d501        ..      BPL      0x80005d6 ; dc_both_still + 22
        0x080005d2:    2001        .       MOVS     r0,#1
        0x080005d4:    bd10        ..      POP      {r4,pc}
        0x080005d6:    2000        .       MOVS     r0,#0
        0x080005d8:    bd10        ..      POP      {r4,pc}
    i.dc_bound
    dc_bound
        0x080005da:    4288        .B      CMP      r0,r1
        0x080005dc:    dc02        ..      BGT      0x80005e4 ; dc_bound + 10
        0x080005de:    4249        IB      RSBS     r1,r1,#0
        0x080005e0:    4288        .B      CMP      r0,r1
        0x080005e2:    da00        ..      BGE      0x80005e6 ; dc_bound + 12
        0x080005e4:    4608        .F      MOV      r0,r1
        0x080005e6:    4770        pG      BX       lr
    i.dc_command
    dc_command
        0x080005e8:    e92d43f3    -..C    PUSH     {r0,r1,r4-r9,lr}
        0x080005ec:    4d6a        jM      LDR      r5,[pc,#424] ; [0x8000798] = 0x200000d0
        0x080005ee:    4606        .F      MOV      r6,r0
        0x080005f0:    b081        ..      SUB      sp,sp,#4
        0x080005f2:    6868        hh      LDR      r0,[r5,#4]
        0x080005f4:    2804        .(      CMP      r0,#4
        0x080005f6:    d102        ..      BNE      0x80005fe ; dc_command + 22
        0x080005f8:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x080005fa:    2804        .(      CMP      r0,#4
        0x080005fc:    d012        ..      BEQ      0x8000624 ; dc_command + 60
        0x080005fe:    2700        .'      MOVS     r7,#0
        0x08000600:    4630        0F      MOV      r0,r6
        0x08000602:    f7ffffdd    ....    BL       dc_both_still ; 0x80005c0
        0x08000606:    4680        .F      MOV      r8,r0
        0x08000608:    9802        ..      LDR      r0,[sp,#8]
        0x0800060a:    f04f0900    O...    MOV      r9,#0
        0x0800060e:    f8104b01    ...K    LDRB     r4,[r0],#1
        0x08000612:    9002        ..      STR      r0,[sp,#8]
        0x08000614:    2c4a        J,      CMP      r4,#0x4a
        0x08000616:    d007        ..      BEQ      0x8000628 ; dc_command + 64
        0x08000618:    2101        .!      MOVS     r1,#1
        0x0800061a:    2c48        H,      CMP      r4,#0x48
        0x0800061c:    d02b        +.      BEQ      0x8000676 ; dc_command + 142
        0x0800061e:    2c47        G,      CMP      r4,#0x47
        0x08000620:    d031        1.      BEQ      0x8000686 ; dc_command + 158
        0x08000622:    e046        F.      B        0x80006b2 ; dc_command + 202
        0x08000624:    2701        .'      MOVS     r7,#1
        0x08000626:    e7eb        ..      B        0x8000600 ; dc_command + 24
        0x08000628:    6828        (h      LDR      r0,[r5,#0]
        0x0800062a:    b3a8        ..      CBZ      r0,0x8000698 ; dc_command + 176
        0x0800062c:    6868        hh      LDR      r0,[r5,#4]
        0x0800062e:    b108        ..      CBZ      r0,0x8000634 ; dc_command + 76
        0x08000630:    2801        .(      CMP      r0,#1
        0x08000632:    d13e        >.      BNE      0x80006b2 ; dc_command + 202
        0x08000634:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x08000636:    b108        ..      CBZ      r0,0x800063c ; dc_command + 84
        0x08000638:    2801        .(      CMP      r0,#1
        0x0800063a:    d13a        :.      BNE      0x80006b2 ; dc_command + 202
        0x0800063c:    4630        0F      MOV      r0,r6
        0x0800063e:    f000f9d5    ....    BL       dc_open ; 0x80009ec
        0x08000642:    b348        H.      CBZ      r0,0x8000698 ; dc_command + 176
        0x08000644:    4669        iF      MOV      r1,sp
        0x08000646:    a802        ..      ADD      r0,sp,#8
        0x08000648:    f000f9a8    ....    BL       dc_number ; 0x800099c
        0x0800064c:    b320         .      CBZ      r0,0x8000698 ; dc_command + 176
        0x0800064e:    9802        ..      LDR      r0,[sp,#8]
        0x08000650:    7800        .x      LDRB     r0,[r0,#0]
        0x08000652:    bb08        ..      CBNZ     r0,0x8000698 ; dc_command + 176
        0x08000654:    9800        ..      LDR      r0,[sp,#0]
        0x08000656:    f7ffffaf    ....    BL       dc_abs ; 0x80005b8
        0x0800065a:    f5b07f61    ..a.    CMP      r0,#0x384
        0x0800065e:    dc28        (.      BGT      0x80006b2 ; dc_command + 202
        0x08000660:    6868        hh      LDR      r0,[r5,#4]
        0x08000662:    b908        ..      CBNZ     r0,0x8000668 ; dc_command + 128
        0x08000664:    f8c5901c    ....    STR      r9,[r5,#0x1c]
        0x08000668:    9800        ..      LDR      r0,[sp,#0]
        0x0800066a:    61a8        .a      STR      r0,[r5,#0x18]
        0x0800066c:    b100        ..      CBZ      r0,0x8000670 ; dc_command + 136
        0x0800066e:    2001        .       MOVS     r0,#1
        0x08000670:    6068        h`      STR      r0,[r5,#4]
        0x08000672:    e8bd83fe    ....    POP      {r1-r9,pc}
        0x08000676:    7800        .x      LDRB     r0,[r0,#0]
        0x08000678:    b970        p.      CBNZ     r0,0x8000698 ; dc_command + 176
        0x0800067a:    6828        (h      LDR      r0,[r5,#0]
        0x0800067c:    b160        `.      CBZ      r0,0x8000698 ; dc_command + 176
        0x0800067e:    6868        hh      LDR      r0,[r5,#4]
        0x08000680:    b950        P.      CBNZ     r0,0x8000698 ; dc_command + 176
        0x08000682:    67a9        .g      STR      r1,[r5,#0x78]
        0x08000684:    e7f5        ..      B        0x8000672 ; dc_command + 138
        0x08000686:    7800        .x      LDRB     r0,[r0,#0]
        0x08000688:    b930        0.      CBNZ     r0,0x8000698 ; dc_command + 176
        0x0800068a:    6828        (h      LDR      r0,[r5,#0]
        0x0800068c:    b120         .      CBZ      r0,0x8000698 ; dc_command + 176
        0x0800068e:    6fe8        .o      LDR      r0,[r5,#0x7c]
        0x08000690:    b118        ..      CBZ      r0,0x800069a ; dc_command + 178
        0x08000692:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x08000696:    e7ec        ..      B        0x8000672 ; dc_command + 138
        0x08000698:    e00b        ..      B        0x80006b2 ; dc_command + 202
        0x0800069a:    6868        hh      LDR      r0,[r5,#4]
        0x0800069c:    b128        (.      CBZ      r0,0x80006aa ; dc_command + 194
        0x0800069e:    2802        .(      CMP      r0,#2
        0x080006a0:    d003        ..      BEQ      0x80006aa ; dc_command + 194
        0x080006a2:    2803        .(      CMP      r0,#3
        0x080006a4:    d001        ..      BEQ      0x80006aa ; dc_command + 194
        0x080006a6:    2804        .(      CMP      r0,#4
        0x080006a8:    d1e3        ..      BNE      0x8000672 ; dc_command + 138
        0x080006aa:    67e9        .g      STR      r1,[r5,#0x7c]
        0x080006ac:    2800        .(      CMP      r0,#0
        0x080006ae:    d0e8        ..      BEQ      0x8000682 ; dc_command + 154
        0x080006b0:    e7df        ..      B        0x8000672 ; dc_command + 138
        0x080006b2:    f1b80f00    ....    CMP      r8,#0
        0x080006b6:    d00e        ..      BEQ      0x80006d6 ; dc_command + 238
        0x080006b8:    9802        ..      LDR      r0,[sp,#8]
        0x080006ba:    7800        .x      LDRB     r0,[r0,#0]
        0x080006bc:    b958        X.      CBNZ     r0,0x80006d6 ; dc_command + 238
        0x080006be:    2c43        C,      CMP      r4,#0x43
        0x080006c0:    d002        ..      BEQ      0x80006c8 ; dc_command + 224
        0x080006c2:    2c4f        O,      CMP      r4,#0x4f
        0x080006c4:    d002        ..      BEQ      0x80006cc ; dc_command + 228
        0x080006c6:    e006        ..      B        0x80006d6 ; dc_command + 238
        0x080006c8:    b9a7        ..      CBNZ     r7,0x80006f4 ; dc_command + 268
        0x080006ca:    e004        ..      B        0x80006d6 ; dc_command + 238
        0x080006cc:    b987        ..      CBNZ     r7,0x80006f0 ; dc_command + 264
        0x080006ce:    6868        hh      LDR      r0,[r5,#4]
        0x080006d0:    b908        ..      CBNZ     r0,0x80006d6 ; dc_command + 238
        0x080006d2:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x080006d4:    b160        `.      CBZ      r0,0x80006f0 ; dc_command + 264
        0x080006d6:    6828        (h      LDR      r0,[r5,#0]
        0x080006d8:    2800        .(      CMP      r0,#0
        0x080006da:    d0ca        ..      BEQ      0x8000672 ; dc_command + 138
        0x080006dc:    6868        hh      LDR      r0,[r5,#4]
        0x080006de:    2804        .(      CMP      r0,#4
        0x080006e0:    d001        ..      BEQ      0x80006e6 ; dc_command + 254
        0x080006e2:    2800        .(      CMP      r0,#0
        0x080006e4:    d1c5        ..      BNE      0x8000672 ; dc_command + 138
        0x080006e6:    2c46        F,      CMP      r4,#0x46
        0x080006e8:    d00c        ..      BEQ      0x8000704 ; dc_command + 284
        0x080006ea:    2c4b        K,      CMP      r4,#0x4b
        0x080006ec:    d00a        ..      BEQ      0x8000704 ; dc_command + 284
        0x080006ee:    e011        ..      B        0x8000714 ; dc_command + 300
        0x080006f0:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x080006f4:    2c43        C,      CMP      r4,#0x43
        0x080006f6:    d003        ..      BEQ      0x8000700 ; dc_command + 280
        0x080006f8:    2000        .       MOVS     r0,#0
        0x080006fa:    f000fa35    ..5.    BL       dc_request_grip ; 0x8000b68
        0x080006fe:    e7b8        ..      B        0x8000672 ; dc_command + 138
        0x08000700:    2001        .       MOVS     r0,#1
        0x08000702:    e7fa        ..      B        0x80006fa ; dc_command + 274
        0x08000704:    9902        ..      LDR      r1,[sp,#8]
        0x08000706:    7808        .x      LDRB     r0,[r1,#0]
        0x08000708:    2830        0(      CMP      r0,#0x30
        0x0800070a:    d001        ..      BEQ      0x8000710 ; dc_command + 296
        0x0800070c:    2831        1(      CMP      r0,#0x31
        0x0800070e:    d101        ..      BNE      0x8000714 ; dc_command + 300
        0x08000710:    7849        Ix      LDRB     r1,[r1,#1]
        0x08000712:    b311        ..      CBZ      r1,0x800075a ; dc_command + 370
        0x08000714:    2c44        D,      CMP      r4,#0x44
        0x08000716:    d02d        -.      BEQ      0x8000774 ; dc_command + 396
        0x08000718:    2c4d        M,      CMP      r4,#0x4d
        0x0800071a:    d1aa        ..      BNE      0x8000672 ; dc_command + 138
        0x0800071c:    2f00        ./      CMP      r7,#0
        0x0800071e:    d0a8        ..      BEQ      0x8000672 ; dc_command + 138
        0x08000720:    f1b80f00    ....    CMP      r8,#0
        0x08000724:    d0a5        ..      BEQ      0x8000672 ; dc_command + 138
        0x08000726:    4630        0F      MOV      r0,r6
        0x08000728:    f000f838    ..8.    BL       dc_gripped ; 0x800079c
        0x0800072c:    2800        .(      CMP      r0,#0
        0x0800072e:    d0a0        ..      BEQ      0x8000672 ; dc_command + 138
        0x08000730:    6870        ph      LDR      r0,[r6,#4]
        0x08000732:    6de9        .m      LDR      r1,[r5,#0x5c]
        0x08000734:    4408        .D      ADD      r0,r0,r1
        0x08000736:    f7ffff3f    ..?.    BL       dc_abs ; 0x80005b8
        0x0800073a:    f5b06f87    ...o    CMP      r0,#0x438
        0x0800073e:    dc98        ..      BGT      0x8000672 ; dc_command + 138
        0x08000740:    9802        ..      LDR      r0,[sp,#8]
        0x08000742:    f000f969    ..i.    BL       dc_path ; 0x8000a18
        0x08000746:    9000        ..      STR      r0,[sp,#0]
        0x08000748:    2800        .(      CMP      r0,#0
        0x0800074a:    d092        ..      BEQ      0x8000672 ; dc_command + 138
        0x0800074c:    4601        .F      MOV      r1,r0
        0x0800074e:    4630        0F      MOV      r0,r6
        0x08000750:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x08000754:    f000fa14    ....    BL       dc_start_path ; 0x8000b80
        0x08000758:    e78b        ..      B        0x8000672 ; dc_command + 138
        0x0800075a:    2c46        F,      CMP      r4,#0x46
        0x0800075c:    d006        ..      BEQ      0x800076c ; dc_command + 388
        0x0800075e:    2110        .!      MOVS     r1,#0x10
        0x08000760:    2831        1(      CMP      r0,#0x31
        0x08000762:    6da8        .m      LDR      r0,[r5,#0x58]
        0x08000764:    d004        ..      BEQ      0x8000770 ; dc_command + 392
        0x08000766:    4388        .C      BICS     r0,r0,r1
        0x08000768:    65a8        .e      STR      r0,[r5,#0x58]
        0x0800076a:    e782        ..      B        0x8000672 ; dc_command + 138
        0x0800076c:    2108        .!      MOVS     r1,#8
        0x0800076e:    e7f7        ..      B        0x8000760 ; dc_command + 376
        0x08000770:    4308        .C      ORRS     r0,r0,r1
        0x08000772:    e7f9        ..      B        0x8000768 ; dc_command + 384
        0x08000774:    4669        iF      MOV      r1,sp
        0x08000776:    a802        ..      ADD      r0,sp,#8
        0x08000778:    f000f910    ....    BL       dc_number ; 0x800099c
        0x0800077c:    2800        .(      CMP      r0,#0
        0x0800077e:    d08a        ..      BEQ      0x8000696 ; dc_command + 174
        0x08000780:    9802        ..      LDR      r0,[sp,#8]
        0x08000782:    7800        .x      LDRB     r0,[r0,#0]
        0x08000784:    2800        .(      CMP      r0,#0
        0x08000786:    d186        ..      BNE      0x8000696 ; dc_command + 174
        0x08000788:    9800        ..      LDR      r0,[sp,#0]
        0x0800078a:    f7ffff15    ....    BL       dc_abs ; 0x80005b8
        0x0800078e:    285a        Z(      CMP      r0,#0x5a
        0x08000790:    dc8e        ..      BGT      0x80006b0 ; dc_command + 200
        0x08000792:    9800        ..      LDR      r0,[sp,#0]
        0x08000794:    65e8        .e      STR      r0,[r5,#0x5c]
        0x08000796:    e76c        l.      B        0x8000672 ; dc_command + 138
    $d
        0x08000798:    200000d0    ...     DCD    536871120
    $t
    i.dc_gripped
    dc_gripped
        0x0800079c:    4908        .I      LDR      r1,[pc,#32] ; [0x80007c0] = 0x200000d0
        0x0800079e:    6d09        .m      LDR      r1,[r1,#0x50]
        0x080007a0:    b159        Y.      CBZ      r1,0x80007ba ; dc_gripped + 30
        0x080007a2:    6901        .i      LDR      r1,[r0,#0x10]
        0x080007a4:    b149        I.      CBZ      r1,0x80007ba ; dc_gripped + 30
        0x080007a6:    6941        Ai      LDR      r1,[r0,#0x14]
        0x080007a8:    b939        9.      CBNZ     r1,0x80007ba ; dc_gripped + 30
        0x080007aa:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x080007ac:    b129        ).      CBZ      r1,0x80007ba ; dc_gripped + 30
        0x080007ae:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x080007b2:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x080007b6:    2801        .(      CMP      r0,#1
        0x080007b8:    d000        ..      BEQ      0x80007bc ; dc_gripped + 32
        0x080007ba:    2000        .       MOVS     r0,#0
        0x080007bc:    4770        pG      BX       lr
    $d
        0x080007be:    0000        ..      DCW    0
        0x080007c0:    200000d0    ...     DCD    536871120
    $t
    i.dc_lock
    dc_lock
        0x080007c4:    490b        .I      LDR      r1,[pc,#44] ; [0x80007f4] = 0x200000d0
        0x080007c6:    684a        Jh      LDR      r2,[r1,#4]
        0x080007c8:    2a06        .*      CMP      r2,#6
        0x080007ca:    d000        ..      BEQ      0x80007ce ; dc_lock + 10
        0x080007cc:    6088        .`      STR      r0,[r1,#8]
        0x080007ce:    2006        .       MOVS     r0,#6
        0x080007d0:    6048        H`      STR      r0,[r1,#4]
        0x080007d2:    2000        .       MOVS     r0,#0
        0x080007d4:    6548        He      STR      r0,[r1,#0x54]
        0x080007d6:    6608        .f      STR      r0,[r1,#0x60]
        0x080007d8:    f8c100a4    ....    STR      r0,[r1,#0xa4]
        0x080007dc:    f8c100b0    ....    STR      r0,[r1,#0xb0]
        0x080007e0:    6188        .a      STR      r0,[r1,#0x18]
        0x080007e2:    6748        Hg      STR      r0,[r1,#0x74]
        0x080007e4:    6708        .g      STR      r0,[r1,#0x70]
        0x080007e6:    66c8        .f      STR      r0,[r1,#0x6c]
        0x080007e8:    6688        .f      STR      r0,[r1,#0x68]
        0x080007ea:    6648        Hf      STR      r0,[r1,#0x64]
        0x080007ec:    67c8        .g      STR      r0,[r1,#0x7c]
        0x080007ee:    6788        .g      STR      r0,[r1,#0x78]
        0x080007f0:    4770        pG      BX       lr
    $d
        0x080007f2:    0000        ..      DCW    0
        0x080007f4:    200000d0    ...     DCD    536871120
    $t
    i.dc_motion
    dc_motion
        0x080007f8:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x080007fc:    4e66        fN      LDR      r6,[pc,#408] ; [0x8000998] = 0x200000d0
        0x080007fe:    4605        .F      MOV      r5,r0
        0x08000800:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x08000804:    6a41        Aj      LDR      r1,[r0,#0x24]
        0x08000806:    6832        2h      LDR      r2,[r6,#0]
        0x08000808:    6840        @h      LDR      r0,[r0,#4]
        0x0800080a:    b10a        ..      CBZ      r2,0x8000810 ; dc_motion + 24
        0x0800080c:    1a08        ..      SUBS     r0,r1,r0
        0x0800080e:    e000        ..      B        0x8000812 ; dc_motion + 26
        0x08000810:    1a40        @.      SUBS     r0,r0,r1
        0x08000812:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x08000814:    1a40        @.      SUBS     r0,r0,r1
        0x08000816:    4681        .F      MOV      r9,r0
        0x08000818:    f7fffece    ....    BL       dc_abs ; 0x80005b8
        0x0800081c:    f04f0b00    O...    MOV      r11,#0
        0x08000820:    2826        &(      CMP      r0,#0x26
        0x08000822:    dd02        ..      BLE      0x800082a ; dc_motion + 50
        0x08000824:    2001        .       MOVS     r0,#1
        0x08000826:    6670        pf      STR      r0,[r6,#0x64]
        0x08000828:    e00b        ..      B        0x8000842 ; dc_motion + 74
        0x0800082a:    4648        HF      MOV      r0,r9
        0x0800082c:    f7fffec4    ....    BL       dc_abs ; 0x80005b8
        0x08000830:    2816        .(      CMP      r0,#0x16
        0x08000832:    dc02        ..      BGT      0x800083a ; dc_motion + 66
        0x08000834:    f8c6b064    ..d.    STR      r11,[r6,#0x64]
        0x08000838:    e001        ..      B        0x800083e ; dc_motion + 70
        0x0800083a:    6e70        pn      LDR      r0,[r6,#0x64]
        0x0800083c:    b908        ..      CBNZ     r0,0x8000842 ; dc_motion + 74
        0x0800083e:    6960        `i      LDR      r0,[r4,#0x14]
        0x08000840:    b100        ..      CBZ      r0,0x8000844 ; dc_motion + 76
        0x08000842:    2001        .       MOVS     r0,#1
        0x08000844:    66b0        .f      STR      r0,[r6,#0x68]
        0x08000846:    4648        HF      MOV      r0,r9
        0x08000848:    f7fffeb6    ....    BL       dc_abs ; 0x80005b8
        0x0800084c:    2826        &(      CMP      r0,#0x26
        0x0800084e:    dd02        ..      BLE      0x8000856 ; dc_motion + 94
        0x08000850:    6f30        0o      LDR      r0,[r6,#0x70]
        0x08000852:    1c40        @.      ADDS     r0,r0,#1
        0x08000854:    e000        ..      B        0x8000858 ; dc_motion + 96
        0x08000856:    2000        .       MOVS     r0,#0
        0x08000858:    6730        0g      STR      r0,[r6,#0x70]
        0x0800085a:    28dc        .(      CMP      r0,#0xdc
        0x0800085c:    db01        ..      BLT      0x8000862 ; dc_motion + 106
        0x0800085e:    2007        .       MOVS     r0,#7
        0x08000860:    e01b        ..      B        0x800089a ; dc_motion + 162
        0x08000862:    6830        0h      LDR      r0,[r6,#0]
        0x08000864:    b118        ..      CBZ      r0,0x800086e ; dc_motion + 118
        0x08000866:    f000f917    ....    BL       dc_plan ; 0x8000a98
        0x0800086a:    6e30        0n      LDR      r0,[r6,#0x60]
        0x0800086c:    e003        ..      B        0x8000876 ; dc_motion + 126
        0x0800086e:    6820         h      LDR      r0,[r4,#0]
        0x08000870:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x08000872:    4408        .D      ADD      r0,r0,r1
        0x08000874:    6630        0f      STR      r0,[r6,#0x60]
        0x08000876:    6869        ih      LDR      r1,[r5,#4]
        0x08000878:    eba00801    ....    SUB      r8,r0,r1
        0x0800087c:    6830        0h      LDR      r0,[r6,#0]
        0x0800087e:    b138        8.      CBZ      r0,0x8000890 ; dc_motion + 152
        0x08000880:    4640        @F      MOV      r0,r8
        0x08000882:    f7fffe99    ....    BL       dc_abs ; 0x80005b8
        0x08000886:    282d        -(      CMP      r0,#0x2d
        0x08000888:    dd02        ..      BLE      0x8000890 ; dc_motion + 152
        0x0800088a:    6f70        po      LDR      r0,[r6,#0x74]
        0x0800088c:    1c40        @.      ADDS     r0,r0,#1
        0x0800088e:    e000        ..      B        0x8000892 ; dc_motion + 154
        0x08000890:    2000        .       MOVS     r0,#0
        0x08000892:    6770        pg      STR      r0,[r6,#0x74]
        0x08000894:    28b4        .(      CMP      r0,#0xb4
        0x08000896:    db04        ..      BLT      0x80008a2 ; dc_motion + 170
        0x08000898:    2008        .       MOVS     r0,#8
        0x0800089a:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x0800089e:    f7ffbf91    ....    B.W      dc_lock ; 0x80007c4
        0x080008a2:    6831        1h      LDR      r1,[r6,#0]
        0x080008a4:    b111        ..      CBZ      r1,0x80008ac ; dc_motion + 180
        0x080008a6:    f8d600b0    ....    LDR      r0,[r6,#0xb0]
        0x080008aa:    e006        ..      B        0x80008ba ; dc_motion + 194
        0x080008ac:    f8960058    ..X.    LDRB     r0,[r6,#0x58]
        0x080008b0:    0700        ..      LSLS     r0,r0,#28
        0x080008b2:    d501        ..      BPL      0x80008b8 ; dc_motion + 192
        0x080008b4:    6860        `h      LDR      r0,[r4,#4]
        0x080008b6:    e000        ..      B        0x80008ba ; dc_motion + 194
        0x080008b8:    2000        .       MOVS     r0,#0
        0x080008ba:    f8962058    ..X     LDRB     r2,[r6,#0x58]
        0x080008be:    06d2        ..      LSLS     r2,r2,#27
        0x080008c0:    d507        ..      BPL      0x80008d2 ; dc_motion + 218
        0x080008c2:    b109        ..      CBZ      r1,0x80008c8 ; dc_motion + 208
        0x080008c4:    270a        .'      MOVS     r7,#0xa
        0x080008c6:    e001        ..      B        0x80008cc ; dc_motion + 212
        0x080008c8:    f06f0709    o...    MVN      r7,#9
        0x080008cc:    fb07f709    ....    MUL      r7,r7,r9
        0x080008d0:    e000        ..      B        0x80008d4 ; dc_motion + 220
        0x080008d2:    2700        .'      MOVS     r7,#0
        0x080008d4:    6cf1        .l      LDR      r1,[r6,#0x4c]
        0x080008d6:    ebc002c0    ....    RSB      r2,r0,r0,LSL #3
        0x080008da:    eba10181    ....    SUB      r1,r1,r1,LSL #2
        0x080008de:    eb010242    ..B.    ADD      r2,r1,r2,LSL #1
        0x080008e2:    210a        .!      MOVS     r1,#0xa
        0x080008e4:    fb92f2f1    ....    SDIV     r2,r2,r1
        0x080008e8:    eb080148    ..H.    ADD      r1,r8,r8,LSL #1
        0x080008ec:    46b2        .F      MOV      r10,r6
        0x080008ee:    eb0201c1    ....    ADD      r1,r2,r1,LSL #3
        0x080008f2:    19ce        ..      ADDS     r6,r1,r7
        0x080008f4:    b950        P.      CBNZ     r0,0x800090c ; dc_motion + 276
        0x080008f6:    4640        @F      MOV      r0,r8
        0x080008f8:    f7fffe5e    ..^.    BL       dc_abs ; 0x80005b8
        0x080008fc:    2801        .(      CMP      r0,#1
        0x080008fe:    dc05        ..      BGT      0x800090c ; dc_motion + 276
        0x08000900:    4638        8F      MOV      r0,r7
        0x08000902:    f7fffe59    ..Y.    BL       dc_abs ; 0x80005b8
        0x08000906:    2814        .(      CMP      r0,#0x14
        0x08000908:    dc00        ..      BGT      0x800090c ; dc_motion + 276
        0x0800090a:    2600        .&      MOVS     r6,#0
        0x0800090c:    f8da0068    ..h.    LDR      r0,[r10,#0x68]
        0x08000910:    4657        WF      MOV      r7,r10
        0x08000912:    b108        ..      CBZ      r0,0x8000918 ; dc_motion + 288
        0x08000914:    21e6        .!      MOVS     r1,#0xe6
        0x08000916:    e001        ..      B        0x800091c ; dc_motion + 292
        0x08000918:    f24031b6    @..1    MOV      r1,#0x3b6
        0x0800091c:    4630        0F      MOV      r0,r6
        0x0800091e:    f7fffe5c    ..\.    BL       dc_bound ; 0x80005da
        0x08000922:    61b8        .a      STR      r0,[r7,#0x18]
        0x08000924:    6838        8h      LDR      r0,[r7,#0]
        0x08000926:    2800        .(      CMP      r0,#0
        0x08000928:    d031        1.      BEQ      0x800098e ; dc_motion + 406
        0x0800092a:    e9d7012a    ..*.    LDRD     r0,r1,[r7,#0xa8]
        0x0800092e:    eb0700c0    ....    ADD      r0,r7,r0,LSL #3
        0x08000932:    f8d00084    ....    LDR      r0,[r0,#0x84]
        0x08000936:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x0800093a:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x0800093e:    ebb10fc0    ....    CMP      r1,r0,LSL #3
        0x08000942:    d124        $.      BNE      0x800098e ; dc_motion + 406
        0x08000944:    4640        @F      MOV      r0,r8
        0x08000946:    f7fffe37    ..7.    BL       dc_abs ; 0x80005b8
        0x0800094a:    2801        .(      CMP      r0,#1
        0x0800094c:    dc1f        ..      BGT      0x800098e ; dc_motion + 406
        0x0800094e:    4648        HF      MOV      r0,r9
        0x08000950:    f7fffe32    ..2.    BL       dc_abs ; 0x80005b8
        0x08000954:    2801        .(      CMP      r0,#1
        0x08000956:    dc1a        ..      BGT      0x800098e ; dc_motion + 406
        0x08000958:    f000f9e6    ....    BL       dc_still ; 0x8000d28
        0x0800095c:    2800        .(      CMP      r0,#0
        0x0800095e:    d016        ..      BEQ      0x800098e ; dc_motion + 406
        0x08000960:    6a28        (j      LDR      r0,[r5,#0x20]
        0x08000962:    2800        .(      CMP      r0,#0
        0x08000964:    d013        ..      BEQ      0x800098e ; dc_motion + 406
        0x08000966:    68a0        .h      LDR      r0,[r4,#8]
        0x08000968:    2805        .(      CMP      r0,#5
        0x0800096a:    d110        ..      BNE      0x800098e ; dc_motion + 406
        0x0800096c:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000970:    0680        ..      LSLS     r0,r0,#26
        0x08000972:    d50c        ..      BPL      0x800098e ; dc_motion + 406
        0x08000974:    f8d700a8    ....    LDR      r0,[r7,#0xa8]
        0x08000978:    1c40        @.      ADDS     r0,r0,#1
        0x0800097a:    f8c700a8    ....    STR      r0,[r7,#0xa8]
        0x0800097e:    f8d710a4    ....    LDR      r1,[r7,#0xa4]
        0x08000982:    4288        .B      CMP      r0,r1
        0x08000984:    d103        ..      BNE      0x800098e ; dc_motion + 406
        0x08000986:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x08000988:    b118        ..      CBZ      r0,0x8000992 ; dc_motion + 410
        0x0800098a:    f8c7b0a8    ....    STR      r11,[r7,#0xa8]
        0x0800098e:    e8bd9ff0    ....    POP      {r4-r12,pc}
        0x08000992:    2004        .       MOVS     r0,#4
        0x08000994:    6078        x`      STR      r0,[r7,#4]
        0x08000996:    e7fa        ..      B        0x800098e ; dc_motion + 406
    $d
        0x08000998:    200000d0    ...     DCD    536871120
    $t
    i.dc_number
    dc_number
        0x0800099c:    b5f0        ..      PUSH     {r4-r7,lr}
        0x0800099e:    6802        .h      LDR      r2,[r0,#0]
        0x080009a0:    2300        .#      MOVS     r3,#0
        0x080009a2:    7814        .x      LDRB     r4,[r2,#0]
        0x080009a4:    2c2d        -,      CMP      r4,#0x2d
        0x080009a6:    d015        ..      BEQ      0x80009d4 ; dc_number + 56
        0x080009a8:    2600        .&      MOVS     r6,#0
        0x080009aa:    2400        .$      MOVS     r4,#0
        0x080009ac:    b106        ..      CBZ      r6,0x80009b0 ; dc_number + 20
        0x080009ae:    1c52        R.      ADDS     r2,r2,#1
        0x080009b0:    f06f072f    o./.    MVN      r7,#0x2f
        0x080009b4:    7815        .x      LDRB     r5,[r2,#0]
        0x080009b6:    f1a50c30    ..0.    SUB      r12,r5,#0x30
        0x080009ba:    f1bc0f09    ....    CMP      r12,#9
        0x080009be:    d80b        ..      BHI      0x80009d8 ; dc_number + 60
        0x080009c0:    1c64        d.      ADDS     r4,r4,#1
        0x080009c2:    2c04        .,      CMP      r4,#4
        0x080009c4:    dc0f        ..      BGT      0x80009e6 ; dc_number + 74
        0x080009c6:    eb030383    ....    ADD      r3,r3,r3,LSL #2
        0x080009ca:    eb070343    ..C.    ADD      r3,r7,r3,LSL #1
        0x080009ce:    442b        +D      ADD      r3,r3,r5
        0x080009d0:    1c52        R.      ADDS     r2,r2,#1
        0x080009d2:    e7ef        ..      B        0x80009b4 ; dc_number + 24
        0x080009d4:    2601        .&      MOVS     r6,#1
        0x080009d6:    e7e8        ..      B        0x80009aa ; dc_number + 14
        0x080009d8:    b12c        ,.      CBZ      r4,0x80009e6 ; dc_number + 74
        0x080009da:    6002        .`      STR      r2,[r0,#0]
        0x080009dc:    b106        ..      CBZ      r6,0x80009e0 ; dc_number + 68
        0x080009de:    425b        [B      RSBS     r3,r3,#0
        0x080009e0:    2001        .       MOVS     r0,#1
        0x080009e2:    600b        .`      STR      r3,[r1,#0]
        0x080009e4:    bdf0        ..      POP      {r4-r7,pc}
        0x080009e6:    2000        .       MOVS     r0,#0
        0x080009e8:    bdf0        ..      POP      {r4-r7,pc}
        0x080009ea:    0000        ..      MOVS     r0,r0
    i.dc_open
    dc_open
        0x080009ec:    4909        .I      LDR      r1,[pc,#36] ; [0x8000a14] = 0x200000d0
        0x080009ee:    6d09        .m      LDR      r1,[r1,#0x50]
        0x080009f0:    b959        Y.      CBNZ     r1,0x8000a0a ; dc_open + 30
        0x080009f2:    6941        Ai      LDR      r1,[r0,#0x14]
        0x080009f4:    b149        I.      CBZ      r1,0x8000a0a ; dc_open + 30
        0x080009f6:    6901        .i      LDR      r1,[r0,#0x10]
        0x080009f8:    b939        9.      CBNZ     r1,0x8000a0a ; dc_open + 30
        0x080009fa:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x080009fc:    b929        ).      CBNZ     r1,0x8000a0a ; dc_open + 30
        0x080009fe:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x08000a02:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x08000a06:    2802        .(      CMP      r0,#2
        0x08000a08:    d001        ..      BEQ      0x8000a0e ; dc_open + 34
        0x08000a0a:    2000        .       MOVS     r0,#0
        0x08000a0c:    4770        pG      BX       lr
        0x08000a0e:    2001        .       MOVS     r0,#1
        0x08000a10:    4770        pG      BX       lr
    $d
        0x08000a12:    0000        ..      DCW    0
        0x08000a14:    200000d0    ...     DCD    536871120
    $t
    i.dc_path
    dc_path
        0x08000a18:    b571        q.      PUSH     {r0,r4-r6,lr}
        0x08000a1a:    4d1e        .M      LDR      r5,[pc,#120] ; [0x8000a94] = 0x200000d0
        0x08000a1c:    b083        ..      SUB      sp,sp,#0xc
        0x08000a1e:    2400        .$      MOVS     r4,#0
        0x08000a20:    f44f6687    O..f    MOV      r6,#0x438
        0x08000a24:    4669        iF      MOV      r1,sp
        0x08000a26:    a803        ..      ADD      r0,sp,#0xc
        0x08000a28:    f7ffffb8    ....    BL       dc_number ; 0x800099c
        0x08000a2c:    b378        x.      CBZ      r0,0x8000a8e ; dc_path + 118
        0x08000a2e:    9800        ..      LDR      r0,[sp,#0]
        0x08000a30:    f7fffdc2    ....    BL       dc_abs ; 0x80005b8
        0x08000a34:    42b0        .B      CMP      r0,r6
        0x08000a36:    dc2a        *.      BGT      0x8000a8e ; dc_path + 118
        0x08000a38:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x08000a3a:    9900        ..      LDR      r1,[sp,#0]
        0x08000a3c:    4408        .D      ADD      r0,r0,r1
        0x08000a3e:    f7fffdbb    ....    BL       dc_abs ; 0x80005b8
        0x08000a42:    42b0        .B      CMP      r0,r6
        0x08000a44:    dc23        #.      BGT      0x8000a8e ; dc_path + 118
        0x08000a46:    9803        ..      LDR      r0,[sp,#0xc]
        0x08000a48:    f8101b01    ....    LDRB     r1,[r0],#1
        0x08000a4c:    9003        ..      STR      r0,[sp,#0xc]
        0x08000a4e:    292c        ,)      CMP      r1,#0x2c
        0x08000a50:    d11d        ..      BNE      0x8000a8e ; dc_path + 118
        0x08000a52:    a901        ..      ADD      r1,sp,#4
        0x08000a54:    a803        ..      ADD      r0,sp,#0xc
        0x08000a56:    f7ffffa1    ....    BL       dc_number ; 0x800099c
        0x08000a5a:    b1c0        ..      CBZ      r0,0x8000a8e ; dc_path + 118
        0x08000a5c:    9801        ..      LDR      r0,[sp,#4]
        0x08000a5e:    281e        .(      CMP      r0,#0x1e
        0x08000a60:    db15        ..      BLT      0x8000a8e ; dc_path + 118
        0x08000a62:    f5b07f16    ....    CMP      r0,#0x258
        0x08000a66:    dc12        ..      BGT      0x8000a8e ; dc_path + 118
        0x08000a68:    eb0501c4    ....    ADD      r1,r5,r4,LSL #3
        0x08000a6c:    9a00        ..      LDR      r2,[sp,#0]
        0x08000a6e:    e9c12021    ..!     STRD     r2,r0,[r1,#0x84]
        0x08000a72:    9903        ..      LDR      r1,[sp,#0xc]
        0x08000a74:    7808        .x      LDRB     r0,[r1,#0]
        0x08000a76:    b120         .      CBZ      r0,0x8000a82 ; dc_path + 106
        0x08000a78:    1c49        I.      ADDS     r1,r1,#1
        0x08000a7a:    9103        ..      STR      r1,[sp,#0xc]
        0x08000a7c:    283b        ;(      CMP      r0,#0x3b
        0x08000a7e:    d106        ..      BNE      0x8000a8e ; dc_path + 118
        0x08000a80:    e002        ..      B        0x8000a88 ; dc_path + 112
        0x08000a82:    1c60        `.      ADDS     r0,r4,#1
        0x08000a84:    b004        ..      ADD      sp,sp,#0x10
        0x08000a86:    bd70        p.      POP      {r4-r6,pc}
        0x08000a88:    1c64        d.      ADDS     r4,r4,#1
        0x08000a8a:    2c04        .,      CMP      r4,#4
        0x08000a8c:    dbca        ..      BLT      0x8000a24 ; dc_path + 12
        0x08000a8e:    2000        .       MOVS     r0,#0
        0x08000a90:    e7f8        ..      B        0x8000a84 ; dc_path + 108
    $d
        0x08000a92:    0000        ..      DCW    0
        0x08000a94:    200000d0    ...     DCD    536871120
    $t
    i.dc_plan
    dc_plan
        0x08000a98:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08000a9c:    4d30        0M      LDR      r5,[pc,#192] ; [0x8000b60] = 0x200000d0
        0x08000a9e:    f8d500a8    ....    LDR      r0,[r5,#0xa8]
        0x08000aa2:    f8d510ac    ....    LDR      r1,[r5,#0xac]
        0x08000aa6:    eb0506c0    ....    ADD      r6,r5,r0,LSL #3
        0x08000aaa:    f8560f84    V...    LDR      r0,[r6,#0x84]!
        0x08000aae:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x08000ab2:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x08000ab6:    ebc108c0    ....    RSB      r8,r1,r0,LSL #3
        0x08000aba:    4628        (F      MOV      r0,r5
        0x08000abc:    6ea9        .n      LDR      r1,[r5,#0x68]
        0x08000abe:    f8d020a8    ...     LDR      r2,[r0,#0xa8]
        0x08000ac2:    eb0000c2    ....    ADD      r0,r0,r2,LSL #3
        0x08000ac6:    f8d07088    ...p    LDR      r7,[r0,#0x88]
        0x08000aca:    b111        ..      CBZ      r1,0x8000ad2 ; dc_plan + 58
        0x08000acc:    2fa0        ./      CMP      r7,#0xa0
        0x08000ace:    dd00        ..      BLE      0x8000ad2 ; dc_plan + 58
        0x08000ad0:    27a0        .'      MOVS     r7,#0xa0
        0x08000ad2:    f8d500b0    ....    LDR      r0,[r5,#0xb0]
        0x08000ad6:    f7fffd6f    ..o.    BL       dc_abs ; 0x80005b8
        0x08000ada:    4604        .F      MOV      r4,r0
        0x08000adc:    4640        @F      MOV      r0,r8
        0x08000ade:    f7fffd6b    ..k.    BL       dc_abs ; 0x80005b8
        0x08000ae2:    eb000140    ..@.    ADD      r1,r0,r0,LSL #1
        0x08000ae6:    fb04f004    ....    MUL      r0,r4,r4
        0x08000aea:    ebb00f41    ..A.    CMP      r0,r1,LSL #1
        0x08000aee:    da01        ..      BGE      0x8000af4 ; dc_plan + 92
        0x08000af0:    42bc        .B      CMP      r4,r7
        0x08000af2:    dd05        ..      BLE      0x8000b00 ; dc_plan + 104
        0x08000af4:    2c03        .,      CMP      r4,#3
        0x08000af6:    dd01        ..      BLE      0x8000afc ; dc_plan + 100
        0x08000af8:    1ee4        ..      SUBS     r4,r4,#3
        0x08000afa:    e006        ..      B        0x8000b0a ; dc_plan + 114
        0x08000afc:    2400        .$      MOVS     r4,#0
        0x08000afe:    e004        ..      B        0x8000b0a ; dc_plan + 114
        0x08000b00:    4639        9F      MOV      r1,r7
        0x08000b02:    1ce0        ..      ADDS     r0,r4,#3
        0x08000b04:    f7fffd69    ..i.    BL       dc_bound ; 0x80005da
        0x08000b08:    4604        .F      MOV      r4,r0
        0x08000b0a:    4640        @F      MOV      r0,r8
        0x08000b0c:    f7fffd54    ..T.    BL       dc_abs ; 0x80005b8
        0x08000b10:    42a0        .B      CMP      r0,r4
        0x08000b12:    dc0b        ..      BGT      0x8000b2c ; dc_plan + 148
        0x08000b14:    6830        0h      LDR      r0,[r6,#0]
        0x08000b16:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000b1a:    4348        HC      MULS     r0,r1,r0
        0x08000b1c:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000b20:    2000        .       MOVS     r0,#0
        0x08000b22:    f8c500b0    ....    STR      r0,[r5,#0xb0]
        0x08000b26:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000b2a:    e00a        ..      B        0x8000b42 ; dc_plan + 170
        0x08000b2c:    f1b80f00    ....    CMP      r8,#0
        0x08000b30:    da00        ..      BGE      0x8000b34 ; dc_plan + 156
        0x08000b32:    4264        dB      RSBS     r4,r4,#0
        0x08000b34:    f8c540b0    ...@    STR      r4,[r5,#0xb0]
        0x08000b38:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000b3c:    4420         D      ADD      r0,r0,r4
        0x08000b3e:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000b42:    2800        .(      CMP      r0,#0
        0x08000b44:    da01        ..      BGE      0x8000b4a ; dc_plan + 178
        0x08000b46:    4907        .I      LDR      r1,[pc,#28] ; [0x8000b64] = 0xfffffe0c
        0x08000b48:    e001        ..      B        0x8000b4e ; dc_plan + 182
        0x08000b4a:    f44f71fa    O..q    MOV      r1,#0x1f4
        0x08000b4e:    4408        .D      ADD      r0,r0,r1
        0x08000b50:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000b54:    fb90f0f1    ....    SDIV     r0,r0,r1
        0x08000b58:    6628        (f      STR      r0,[r5,#0x60]
        0x08000b5a:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08000b5e:    0000        ..      DCW    0
        0x08000b60:    200000d0    ...     DCD    536871120
        0x08000b64:    fffffe0c    ....    DCD    4294966796
    $t
    i.dc_request_grip
    dc_request_grip
        0x08000b68:    4904        .I      LDR      r1,[pc,#16] ; [0x8000b7c] = 0x200000d0
        0x08000b6a:    6d0a        .m      LDR      r2,[r1,#0x50]
        0x08000b6c:    4282        .B      CMP      r2,r0
        0x08000b6e:    d003        ..      BEQ      0x8000b78 ; dc_request_grip + 16
        0x08000b70:    6508        .e      STR      r0,[r1,#0x50]
        0x08000b72:    f2475030    G.0P    MOV      r0,#0x7530
        0x08000b76:    6548        He      STR      r0,[r1,#0x54]
        0x08000b78:    4770        pG      BX       lr
    $d
        0x08000b7a:    0000        ..      DCW    0
        0x08000b7c:    200000d0    ...     DCD    536871120
    $t
    i.dc_start_path
    dc_start_path
        0x08000b80:    4a07        .J      LDR      r2,[pc,#28] ; [0x8000ba0] = 0x200000d0
        0x08000b82:    2305        .#      MOVS     r3,#5
        0x08000b84:    6053        S`      STR      r3,[r2,#4]
        0x08000b86:    6840        @h      LDR      r0,[r0,#4]
        0x08000b88:    f44f737a    O.zs    MOV      r3,#0x3e8
        0x08000b8c:    4358        XC      MULS     r0,r3,r0
        0x08000b8e:    f8c200ac    ....    STR      r0,[r2,#0xac]
        0x08000b92:    2000        .       MOVS     r0,#0
        0x08000b94:    f8c200b0    ....    STR      r0,[r2,#0xb0]
        0x08000b98:    e9c21029    ..).    STRD     r1,r0,[r2,#0xa4]
        0x08000b9c:    4770        pG      BX       lr
    $d
        0x08000b9e:    0000        ..      DCW    0
        0x08000ba0:    200000d0    ...     DCD    536871120
    $t
    i.dc_step
    dc_step
        0x08000ba4:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08000ba8:    4d5e        ^M      LDR      r5,[pc,#376] ; [0x8000d24] = 0x200000d0
        0x08000baa:    4607        .F      MOV      r7,r0
        0x08000bac:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x08000bb0:    4628        (F      MOV      r0,r5
        0x08000bb2:    4689        .F      MOV      r9,r1
        0x08000bb4:    6829        )h      LDR      r1,[r5,#0]
        0x08000bb6:    6840        @h      LDR      r0,[r0,#4]
        0x08000bb8:    f04f0804    O...    MOV      r8,#4
        0x08000bbc:    2600        .&      MOVS     r6,#0
        0x08000bbe:    b969        i.      CBNZ     r1,0x8000bdc ; dc_step + 56
        0x08000bc0:    6a39        9j      LDR      r1,[r7,#0x20]
        0x08000bc2:    b159        Y.      CBZ      r1,0x8000bdc ; dc_step + 56
        0x08000bc4:    f8941020    .. .    LDRB     r1,[r4,#0x20]
        0x08000bc8:    f0010118    ....    AND      r1,r1,#0x18
        0x08000bcc:    65a9        .e      STR      r1,[r5,#0x58]
        0x08000bce:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08000bd0:    65e9        .e      STR      r1,[r5,#0x5c]
        0x08000bd2:    b150        P.      CBZ      r0,0x8000bea ; dc_step + 70
        0x08000bd4:    2804        .(      CMP      r0,#4
        0x08000bd6:    d02f        /.      BEQ      0x8000c38 ; dc_step + 148
        0x08000bd8:    2805        .(      CMP      r0,#5
        0x08000bda:    d037        7.      BEQ      0x8000c4c ; dc_step + 168
        0x08000bdc:    2802        .(      CMP      r0,#2
        0x08000bde:    d00e        ..      BEQ      0x8000bfe ; dc_step + 90
        0x08000be0:    2803        .(      CMP      r0,#3
        0x08000be2:    d00c        ..      BEQ      0x8000bfe ; dc_step + 90
        0x08000be4:    2801        .(      CMP      r0,#1
        0x08000be6:    d00a        ..      BEQ      0x8000bfe ; dc_step + 90
        0x08000be8:    e010        ..      B        0x8000c0c ; dc_step + 104
        0x08000bea:    68a0        .h      LDR      r0,[r4,#8]
        0x08000bec:    2803        .(      CMP      r0,#3
        0x08000bee:    d140        @.      BNE      0x8000c72 ; dc_step + 206
        0x08000bf0:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000bf4:    07c0        ..      LSLS     r0,r0,#31
        0x08000bf6:    d03c        <.      BEQ      0x8000c72 ; dc_step + 206
        0x08000bf8:    2002        .       MOVS     r0,#2
        0x08000bfa:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000bfc:    6068        h`      STR      r0,[r5,#4]
        0x08000bfe:    4638        8F      MOV      r0,r7
        0x08000c00:    f7fffef4    ....    BL       dc_open ; 0x80009ec
        0x08000c04:    b360        `.      CBZ      r0,0x8000c60 ; dc_step + 188
        0x08000c06:    6868        hh      LDR      r0,[r5,#4]
        0x08000c08:    2801        .(      CMP      r0,#1
        0x08000c0a:    d02b        +.      BEQ      0x8000c64 ; dc_step + 192
        0x08000c0c:    6868        hh      LDR      r0,[r5,#4]
        0x08000c0e:    2802        .(      CMP      r0,#2
        0x08000c10:    d031        1.      BEQ      0x8000c76 ; dc_step + 210
        0x08000c12:    2803        .(      CMP      r0,#3
        0x08000c14:    d05e        ^.      BEQ      0x8000cd4 ; dc_step + 304
        0x08000c16:    2804        .(      CMP      r0,#4
        0x08000c18:    d001        ..      BEQ      0x8000c1e ; dc_step + 122
        0x08000c1a:    2805        .(      CMP      r0,#5
        0x08000c1c:    d129        ).      BNE      0x8000c72 ; dc_step + 206
        0x08000c1e:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000c22:    07c0        ..      LSLS     r0,r0,#31
        0x08000c24:    d02c        ,.      BEQ      0x8000c80 ; dc_step + 220
        0x08000c26:    68a0        .h      LDR      r0,[r4,#8]
        0x08000c28:    2804        .(      CMP      r0,#4
        0x08000c2a:    d06d        m.      BEQ      0x8000d08 ; dc_step + 356
        0x08000c2c:    2805        .(      CMP      r0,#5
        0x08000c2e:    d06b        k.      BEQ      0x8000d08 ; dc_step + 356
        0x08000c30:    6869        ih      LDR      r1,[r5,#4]
        0x08000c32:    2904        .)      CMP      r1,#4
        0x08000c34:    d124        $.      BNE      0x8000c80 ; dc_step + 220
        0x08000c36:    e061        a.      B        0x8000cfc ; dc_step + 344
        0x08000c38:    68a0        .h      LDR      r0,[r4,#8]
        0x08000c3a:    2805        .(      CMP      r0,#5
        0x08000c3c:    d1ef        ..      BNE      0x8000c1e ; dc_step + 122
        0x08000c3e:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000c42:    07c0        ..      LSLS     r0,r0,#31
        0x08000c44:    d01c        ..      BEQ      0x8000c80 ; dc_step + 220
        0x08000c46:    2005        .       MOVS     r0,#5
        0x08000c48:    6068        h`      STR      r0,[r5,#4]
        0x08000c4a:    e7e8        ..      B        0x8000c1e ; dc_step + 122
        0x08000c4c:    68a0        .h      LDR      r0,[r4,#8]
        0x08000c4e:    2804        .(      CMP      r0,#4
        0x08000c50:    d1e5        ..      BNE      0x8000c1e ; dc_step + 122
        0x08000c52:    672e        .g      STR      r6,[r5,#0x70]
        0x08000c54:    66ae        .f      STR      r6,[r5,#0x68]
        0x08000c56:    666e        nf      STR      r6,[r5,#0x64]
        0x08000c58:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000c5c:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000c5e:    e7de        ..      B        0x8000c1e ; dc_step + 122
        0x08000c60:    2005        .       MOVS     r0,#5
        0x08000c62:    e02f        /.      B        0x8000cc4 ; dc_step + 288
        0x08000c64:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000c66:    1c40        @.      ADDS     r0,r0,#1
        0x08000c68:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000c6a:    28c8        .(      CMP      r0,#0xc8
        0x08000c6c:    dd01        ..      BLE      0x8000c72 ; dc_step + 206
        0x08000c6e:    606e        n`      STR      r6,[r5,#4]
        0x08000c70:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000c72:    e8bd87f0    ....    POP      {r4-r10,pc}
        0x08000c76:    6828        (h      LDR      r0,[r5,#0]
        0x08000c78:    b920         .      CBNZ     r0,0x8000c84 ; dc_step + 224
        0x08000c7a:    68a0        .h      LDR      r0,[r4,#8]
        0x08000c7c:    2803        .(      CMP      r0,#3
        0x08000c7e:    d001        ..      BEQ      0x8000c84 ; dc_step + 224
        0x08000c80:    2002        .       MOVS     r0,#2
        0x08000c82:    e01f        ..      B        0x8000cc4 ; dc_step + 288
        0x08000c84:    68b8        .h      LDR      r0,[r7,#8]
        0x08000c86:    b1a8        ..      CBZ      r0,0x8000cb4 ; dc_step + 272
        0x08000c88:    2101        .!      MOVS     r1,#1
        0x08000c8a:    f8c91028    ..(.    STR      r1,[r9,#0x28]
        0x08000c8e:    6828        (h      LDR      r0,[r5,#0]
        0x08000c90:    b108        ..      CBZ      r0,0x8000c96 ; dc_step + 242
        0x08000c92:    2003        .       MOVS     r0,#3
        0x08000c94:    e000        ..      B        0x8000c98 ; dc_step + 244
        0x08000c96:    2004        .       MOVS     r0,#4
        0x08000c98:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000c9a:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000c9c:    612e        .a      STR      r6,[r5,#0x10]
        0x08000c9e:    64ee        .d      STR      r6,[r5,#0x4c]
        0x08000ca0:    616e        na      STR      r6,[r5,#0x14]
        0x08000ca2:    6068        h`      STR      r0,[r5,#4]
        0x08000ca4:    2000        .       MOVS     r0,#0
        0x08000ca6:    eb050180    ....    ADD      r1,r5,r0,LSL #2
        0x08000caa:    1c40        @.      ADDS     r0,r0,#1
        0x08000cac:    620e        .b      STR      r6,[r1,#0x20]
        0x08000cae:    280a        .(      CMP      r0,#0xa
        0x08000cb0:    dbf9        ..      BLT      0x8000ca6 ; dc_step + 258
        0x08000cb2:    e7de        ..      B        0x8000c72 ; dc_step + 206
        0x08000cb4:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000cb6:    f64e2160    N.`!    MOV      r1,#0xea60
        0x08000cba:    1c40        @.      ADDS     r0,r0,#1
        0x08000cbc:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000cbe:    4288        .B      CMP      r0,r1
        0x08000cc0:    dd04        ..      BLE      0x8000ccc ; dc_step + 296
        0x08000cc2:    2004        .       MOVS     r0,#4
        0x08000cc4:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000cc8:    f7ffbd7c    ..|.    B.W      dc_lock ; 0x80007c4
        0x08000ccc:    f06f0081    o...    MVN      r0,#0x81
        0x08000cd0:    61a8        .a      STR      r0,[r5,#0x18]
        0x08000cd2:    e7ce        ..      B        0x8000c72 ; dc_step + 206
        0x08000cd4:    6a38        8j      LDR      r0,[r7,#0x20]
        0x08000cd6:    b148        H.      CBZ      r0,0x8000cec ; dc_step + 328
        0x08000cd8:    68a0        .h      LDR      r0,[r4,#8]
        0x08000cda:    2804        .(      CMP      r0,#4
        0x08000cdc:    d106        ..      BNE      0x8000cec ; dc_step + 328
        0x08000cde:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000ce2:    07c0        ..      LSLS     r0,r0,#31
        0x08000ce4:    d002        ..      BEQ      0x8000cec ; dc_step + 328
        0x08000ce6:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000cea:    e7c2        ..      B        0x8000c72 ; dc_step + 206
        0x08000cec:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000cee:    f64e217e    N.~!    MOV      r1,#0xea7e
        0x08000cf2:    1c40        @.      ADDS     r0,r0,#1
        0x08000cf4:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000cf6:    4288        .B      CMP      r0,r1
        0x08000cf8:    dce3        ..      BGT      0x8000cc2 ; dc_step + 286
        0x08000cfa:    e7ba        ..      B        0x8000c72 ; dc_step + 206
        0x08000cfc:    6829        )h      LDR      r1,[r5,#0]
        0x08000cfe:    2900        .)      CMP      r1,#0
        0x08000d00:    d1be        ..      BNE      0x8000c80 ; dc_step + 220
        0x08000d02:    2803        .(      CMP      r0,#3
        0x08000d04:    d1bc        ..      BNE      0x8000c80 ; dc_step + 220
        0x08000d06:    e7b4        ..      B        0x8000c72 ; dc_step + 206
        0x08000d08:    6868        hh      LDR      r0,[r5,#4]
        0x08000d0a:    2805        .(      CMP      r0,#5
        0x08000d0c:    d1b1        ..      BNE      0x8000c72 ; dc_step + 206
        0x08000d0e:    4638        8F      MOV      r0,r7
        0x08000d10:    f7fffd44    ..D.    BL       dc_gripped ; 0x800079c
        0x08000d14:    2800        .(      CMP      r0,#0
        0x08000d16:    d0a3        ..      BEQ      0x8000c60 ; dc_step + 188
        0x08000d18:    4638        8F      MOV      r0,r7
        0x08000d1a:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000d1e:    f7ffbd6b    ..k.    B.W      dc_motion ; 0x80007f8
    $d
        0x08000d22:    0000        ..      DCW    0
        0x08000d24:    200000d0    ...     DCD    536871120
    $t
    i.dc_still
    dc_still
        0x08000d28:    4804        .H      LDR      r0,[pc,#16] ; [0x8000d3c] = 0x200000d0
        0x08000d2a:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000d2c:    291e        .)      CMP      r1,#0x1e
        0x08000d2e:    db01        ..      BLT      0x8000d34 ; dc_still + 12
        0x08000d30:    6980        .i      LDR      r0,[r0,#0x18]
        0x08000d32:    b108        ..      CBZ      r0,0x8000d38 ; dc_still + 16
        0x08000d34:    2000        .       MOVS     r0,#0
        0x08000d36:    4770        pG      BX       lr
        0x08000d38:    2001        .       MOVS     r0,#1
        0x08000d3a:    4770        pG      BX       lr
    $d
        0x08000d3c:    200000d0    ...     DCD    536871120
    $t
    i.debounce
    debounce
        0x08000d40:    b510        ..      PUSH     {r4,lr}
        0x08000d42:    6814        .h      LDR      r4,[r2,#0]
        0x08000d44:    4284        .B      CMP      r4,r0
        0x08000d46:    d003        ..      BEQ      0x8000d50 ; debounce + 16
        0x08000d48:    6010        .`      STR      r0,[r2,#0]
        0x08000d4a:    2001        .       MOVS     r0,#1
        0x08000d4c:    6018        .`      STR      r0,[r3,#0]
        0x08000d4e:    e007        ..      B        0x8000d60 ; debounce + 32
        0x08000d50:    681a        .h      LDR      r2,[r3,#0]
        0x08000d52:    2a0c        .*      CMP      r2,#0xc
        0x08000d54:    d204        ..      BCS      0x8000d60 ; debounce + 32
        0x08000d56:    1c52        R.      ADDS     r2,r2,#1
        0x08000d58:    601a        .`      STR      r2,[r3,#0]
        0x08000d5a:    2a0c        .*      CMP      r2,#0xc
        0x08000d5c:    d100        ..      BNE      0x8000d60 ; debounce + 32
        0x08000d5e:    6008        .`      STR      r0,[r1,#0]
        0x08000d60:    6808        .h      LDR      r0,[r1,#0]
        0x08000d62:    bd10        ..      POP      {r4,pc}
    i.encoder
    encoder
        0x08000d64:    490d        .I      LDR      r1,[pc,#52] ; [0x8000d9c] = 0x40013c14
        0x08000d66:    f44f7040    O.@p    MOV      r0,#0x300
        0x08000d6a:    6008        .`      STR      r0,[r1,#0]
        0x08000d6c:    4a0c        .J      LDR      r2,[pc,#48] ; [0x8000da0] = 0x20000000
        0x08000d6e:    6dd0        .m      LDR      r0,[r2,#0x5c]
        0x08000d70:    2800        .(      CMP      r0,#0
        0x08000d72:    d012        ..      BEQ      0x8000d9a ; encoder + 54
        0x08000d74:    480b        .H      LDR      r0,[pc,#44] ; [0x8000da4] = 0x40020000
        0x08000d76:    6900        .i      LDR      r0,[r0,#0x10]
        0x08000d78:    6bd1        .k      LDR      r1,[r2,#0x3c]
        0x08000d7a:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x08000d7e:    ea810300    ....    EOR      r3,r1,r0
        0x08000d82:    2b03        .+      CMP      r3,#3
        0x08000d84:    d101        ..      BNE      0x8000d8a ; encoder + 38
        0x08000d86:    2301        .#      MOVS     r3,#1
        0x08000d88:    6413        .d      STR      r3,[r2,#0x40]
        0x08000d8a:    4b07        .K      LDR      r3,[pc,#28] ; [0x8000da8] = 0x80014bc
        0x08000d8c:    eb000181    ....    ADD      r1,r0,r1,LSL #2
        0x08000d90:    5659        YV      LDRSB    r1,[r3,r1]
        0x08000d92:    6b93        .k      LDR      r3,[r2,#0x38]
        0x08000d94:    4419        .D      ADD      r1,r1,r3
        0x08000d96:    6391        .c      STR      r1,[r2,#0x38]
        0x08000d98:    63d0        .c      STR      r0,[r2,#0x3c]
        0x08000d9a:    4770        pG      BX       lr
    $d
        0x08000d9c:    40013c14    .<.@    DCD    1073822740
        0x08000da0:    20000000    ...     DCD    536870912
        0x08000da4:    40020000    ...@    DCD    1073872896
        0x08000da8:    080014bc    ....    DCD    134223036
    $t
    i.host_irq
    host_irq
        0x08000dac:    b570        p.      PUSH     {r4-r6,lr}
        0x08000dae:    4818        .H      LDR      r0,[pc,#96] ; [0x8000e10] = 0x40004400
        0x08000db0:    6800        .h      LDR      r0,[r0,#0]
        0x08000db2:    4c18        .L      LDR      r4,[pc,#96] ; [0x8000e14] = 0x40004404
        0x08000db4:    4a18        .J      LDR      r2,[pc,#96] ; [0x8000e18] = 0x20000000
        0x08000db6:    f0100f2f    ../.    TST      r0,#0x2f
        0x08000dba:    d012        ..      BEQ      0x8000de2 ; host_irq + 54
        0x08000dbc:    6823        #h      LDR      r3,[r4,#0]
        0x08000dbe:    6d11        .m      LDR      r1,[r2,#0x50]
        0x08000dc0:    1c49        I.      ADDS     r1,r1,#1
        0x08000dc2:    f001017f    ....    AND      r1,r1,#0x7f
        0x08000dc6:    0705        ..      LSLS     r5,r0,#28
        0x08000dc8:    d102        ..      BNE      0x8000dd0 ; host_irq + 36
        0x08000dca:    6cd5        .l      LDR      r5,[r2,#0x4c]
        0x08000dcc:    42a9        .B      CMP      r1,r5
        0x08000dce:    d102        ..      BNE      0x8000dd6 ; host_irq + 42
        0x08000dd0:    2101        .!      MOVS     r1,#1
        0x08000dd2:    6551        Qe      STR      r1,[r2,#0x54]
        0x08000dd4:    e005        ..      B        0x8000de2 ; host_irq + 54
        0x08000dd6:    0685        ..      LSLS     r5,r0,#26
        0x08000dd8:    d503        ..      BPL      0x8000de2 ; host_irq + 54
        0x08000dda:    4d10        .M      LDR      r5,[pc,#64] ; [0x8000e1c] = 0x20000204
        0x08000ddc:    6d16        .m      LDR      r6,[r2,#0x50]
        0x08000dde:    55ab        .U      STRB     r3,[r5,r6]
        0x08000de0:    6511        .e      STR      r1,[r2,#0x50]
        0x08000de2:    0600        ..      LSLS     r0,r0,#24
        0x08000de4:    d50b        ..      BPL      0x8000dfe ; host_irq + 82
        0x08000de6:    6e10        .n      LDR      r0,[r2,#0x60]
        0x08000de8:    6e51        Qn      LDR      r1,[r2,#0x64]
        0x08000dea:    4288        .B      CMP      r0,r1
        0x08000dec:    d008        ..      BEQ      0x8000e00 ; host_irq + 84
        0x08000dee:    480c        .H      LDR      r0,[pc,#48] ; [0x8000e20] = 0x20000310
        0x08000df0:    6e11        .n      LDR      r1,[r2,#0x60]
        0x08000df2:    5c40        @\      LDRB     r0,[r0,r1]
        0x08000df4:    6020         `      STR      r0,[r4,#0]
        0x08000df6:    6e10        .n      LDR      r0,[r2,#0x60]
        0x08000df8:    1c40        @.      ADDS     r0,r0,#1
        0x08000dfa:    b2c0        ..      UXTB     r0,r0
        0x08000dfc:    6610        .f      STR      r0,[r2,#0x60]
        0x08000dfe:    bd70        p.      POP      {r4-r6,pc}
        0x08000e00:    4804        .H      LDR      r0,[pc,#16] ; [0x8000e14] = 0x40004404
        0x08000e02:    3008        .0      ADDS     r0,r0,#8
        0x08000e04:    6801        .h      LDR      r1,[r0,#0]
        0x08000e06:    f0210180    !...    BIC      r1,r1,#0x80
        0x08000e0a:    6001        .`      STR      r1,[r0,#0]
        0x08000e0c:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x08000e0e:    0000        ..      DCW    0
        0x08000e10:    40004400    .D.@    DCD    1073759232
        0x08000e14:    40004404    .D.@    DCD    1073759236
        0x08000e18:    20000000    ...     DCD    536870912
        0x08000e1c:    20000204    ...     DCD    536871428
        0x08000e20:    20000310    ...     DCD    536871696
    $t
    i.init_control
    init_control
        0x08000e24:    4a06        .J      LDR      r2,[pc,#24] ; [0x8000e40] = 0x200000d0
        0x08000e26:    2100        .!      MOVS     r1,#0
        0x08000e28:    460b        .F      MOV      r3,r1
        0x08000e2a:    5453        ST      STRB     r3,[r2,r1]
        0x08000e2c:    1c49        I.      ADDS     r1,r1,#1
        0x08000e2e:    29b4        .)      CMP      r1,#0xb4
        0x08000e30:    d3fb        ..      BCC      0x8000e2a ; init_control + 6
        0x08000e32:    4903        .I      LDR      r1,[pc,#12] ; [0x8000e40] = 0x200000d0
        0x08000e34:    2208        ."      MOVS     r2,#8
        0x08000e36:    6008        .`      STR      r0,[r1,#0]
        0x08000e38:    658a        .e      STR      r2,[r1,#0x58]
        0x08000e3a:    6788        .g      STR      r0,[r1,#0x78]
        0x08000e3c:    4770        pG      BX       lr
    $d
        0x08000e3e:    0000        ..      DCW    0
        0x08000e40:    200000d0    ...     DCD    536871120
    $t
    i.line
    line
        0x08000e44:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08000e46:    4923        #I      LDR      r1,[pc,#140] ; [0x8000ed4] = 0x20000000
        0x08000e48:    6d4b        Km      LDR      r3,[r1,#0x54]
        0x08000e4a:    2200        ."      MOVS     r2,#0
        0x08000e4c:    2501        .%      MOVS     r5,#1
        0x08000e4e:    b93b        ;.      CBNZ     r3,0x8000e60 ; line + 28
        0x08000e50:    688b        .h      LDR      r3,[r1,#8]
        0x08000e52:    b13b        ;.      CBZ      r3,0x8000e64 ; line + 32
        0x08000e54:    690b        .i      LDR      r3,[r1,#0x10]
        0x08000e56:    f2427410    B..t    MOV      r4,#0x2710
        0x08000e5a:    1ac3        ..      SUBS     r3,r0,r3
        0x08000e5c:    42a3        .B      CMP      r3,r4
        0x08000e5e:    d901        ..      BLS      0x8000e64 ; line + 32
        0x08000e60:    60cd        .`      STR      r5,[r1,#0xc]
        0x08000e62:    654a        Je      STR      r2,[r1,#0x54]
        0x08000e64:    4b1c        .K      LDR      r3,[pc,#112] ; [0x8000ed8] = 0x20000074
        0x08000e66:    6ccc        .l      LDR      r4,[r1,#0x4c]
        0x08000e68:    6d0e        .m      LDR      r6,[r1,#0x50]
        0x08000e6a:    42b4        .B      CMP      r4,r6
        0x08000e6c:    d030        0.      BEQ      0x8000ed0 ; line + 140
        0x08000e6e:    4c1b        .L      LDR      r4,[pc,#108] ; [0x8000edc] = 0x20000204
        0x08000e70:    6cce        .l      LDR      r6,[r1,#0x4c]
        0x08000e72:    5da4        .]      LDRB     r4,[r4,r6]
        0x08000e74:    6cce        .l      LDR      r6,[r1,#0x4c]
        0x08000e76:    1c76        v.      ADDS     r6,r6,#1
        0x08000e78:    f006067f    ....    AND      r6,r6,#0x7f
        0x08000e7c:    64ce        .d      STR      r6,[r1,#0x4c]
        0x08000e7e:    6108        .a      STR      r0,[r1,#0x10]
        0x08000e80:    2c0d        .,      CMP      r4,#0xd
        0x08000e82:    d00b        ..      BEQ      0x8000e9c ; line + 88
        0x08000e84:    2c0a        .,      CMP      r4,#0xa
        0x08000e86:    d009        ..      BEQ      0x8000e9c ; line + 88
        0x08000e88:    f1a40620    .. .    SUB      r6,r4,#0x20
        0x08000e8c:    4637        7F      MOV      r7,r6
        0x08000e8e:    2e5f        _.      CMP      r6,#0x5f
        0x08000e90:    d202        ..      BCS      0x8000e98 ; line + 84
        0x08000e92:    688e        .h      LDR      r6,[r1,#8]
        0x08000e94:    2e47        G.      CMP      r6,#0x47
        0x08000e96:    d311        ..      BCC      0x8000ebc ; line + 120
        0x08000e98:    60cd        .`      STR      r5,[r1,#0xc]
        0x08000e9a:    e7e4        ..      B        0x8000e66 ; line + 34
        0x08000e9c:    688c        .h      LDR      r4,[r1,#8]
        0x08000e9e:    551a        .U      STRB     r2,[r3,r4]
        0x08000ea0:    608a        .`      STR      r2,[r1,#8]
        0x08000ea2:    68cc        .h      LDR      r4,[r1,#0xc]
        0x08000ea4:    b944        D.      CBNZ     r4,0x8000eb8 ; line + 116
        0x08000ea6:    781c        .x      LDRB     r4,[r3,#0]
        0x08000ea8:    b134        4.      CBZ      r4,0x8000eb8 ; line + 116
        0x08000eaa:    6e88        .n      LDR      r0,[r1,#0x68]
        0x08000eac:    1c40        @.      ADDS     r0,r0,#1
        0x08000eae:    6688        .f      STR      r0,[r1,#0x68]
        0x08000eb0:    b2e0        ..      UXTB     r0,r4
        0x08000eb2:    66c8        .f      STR      r0,[r1,#0x6c]
        0x08000eb4:    4808        .H      LDR      r0,[pc,#32] ; [0x8000ed8] = 0x20000074
        0x08000eb6:    bdf0        ..      POP      {r4-r7,pc}
        0x08000eb8:    60ca        .`      STR      r2,[r1,#0xc]
        0x08000eba:    e7d4        ..      B        0x8000e66 ; line + 34
        0x08000ebc:    f1a40c61    ..a.    SUB      r12,r4,#0x61
        0x08000ec0:    f1bc0f19    ....    CMP      r12,#0x19
        0x08000ec4:    d800        ..      BHI      0x8000ec8 ; line + 132
        0x08000ec6:    463c        <F      MOV      r4,r7
        0x08000ec8:    559c        .U      STRB     r4,[r3,r6]
        0x08000eca:    1c76        v.      ADDS     r6,r6,#1
        0x08000ecc:    608e        .`      STR      r6,[r1,#8]
        0x08000ece:    e7ca        ..      B        0x8000e66 ; line + 34
        0x08000ed0:    2000        .       MOVS     r0,#0
        0x08000ed2:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x08000ed4:    20000000    ...     DCD    536870912
        0x08000ed8:    20000074    t..     DCD    536871028
        0x08000edc:    20000204    ...     DCD    536871428
    $t
    i.link_irq
    link_irq
        0x08000ee0:    b570        p.      PUSH     {r4-r6,lr}
        0x08000ee2:    4b14        .K      LDR      r3,[pc,#80] ; [0x8000f34] = 0x40011000
        0x08000ee4:    6818        .h      LDR      r0,[r3,#0]
        0x08000ee6:    4a14        .J      LDR      r2,[pc,#80] ; [0x8000f38] = 0x20000000
        0x08000ee8:    f0100f2f    ../.    TST      r0,#0x2f
        0x08000eec:    d00d        ..      BEQ      0x8000f0a ; link_irq + 42
        0x08000eee:    685c        \h      LDR      r4,[r3,#4]
        0x08000ef0:    6c91        .l      LDR      r1,[r2,#0x48]
        0x08000ef2:    1c49        I.      ADDS     r1,r1,#1
        0x08000ef4:    f001017f    ....    AND      r1,r1,#0x7f
        0x08000ef8:    0705        ..      LSLS     r5,r0,#28
        0x08000efa:    d106        ..      BNE      0x8000f0a ; link_irq + 42
        0x08000efc:    6c55        Ul      LDR      r5,[r2,#0x44]
        0x08000efe:    42a9        .B      CMP      r1,r5
        0x08000f00:    d003        ..      BEQ      0x8000f0a ; link_irq + 42
        0x08000f02:    4d0e        .M      LDR      r5,[pc,#56] ; [0x8000f3c] = 0x20000184
        0x08000f04:    6c96        .l      LDR      r6,[r2,#0x48]
        0x08000f06:    55ac        .U      STRB     r4,[r5,r6]
        0x08000f08:    6491        .d      STR      r1,[r2,#0x48]
        0x08000f0a:    0600        ..      LSLS     r0,r0,#24
        0x08000f0c:    d510        ..      BPL      0x8000f30 ; link_irq + 80
        0x08000f0e:    6850        Ph      LDR      r0,[r2,#4]
        0x08000f10:    2814        .(      CMP      r0,#0x14
        0x08000f12:    d20d        ..      BCS      0x8000f30 ; link_irq + 80
        0x08000f14:    6850        Ph      LDR      r0,[r2,#4]
        0x08000f16:    490a        .I      LDR      r1,[pc,#40] ; [0x8000f40] = 0x20000284
        0x08000f18:    4401        .D      ADD      r1,r1,r0
        0x08000f1a:    1c40        @.      ADDS     r0,r0,#1
        0x08000f1c:    6050        P`      STR      r0,[r2,#4]
        0x08000f1e:    7808        .x      LDRB     r0,[r1,#0]
        0x08000f20:    6058        X`      STR      r0,[r3,#4]
        0x08000f22:    6850        Ph      LDR      r0,[r2,#4]
        0x08000f24:    2814        .(      CMP      r0,#0x14
        0x08000f26:    d103        ..      BNE      0x8000f30 ; link_irq + 80
        0x08000f28:    68d8        .h      LDR      r0,[r3,#0xc]
        0x08000f2a:    f0200080     ...    BIC      r0,r0,#0x80
        0x08000f2e:    60d8        .`      STR      r0,[r3,#0xc]
        0x08000f30:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x08000f32:    0000        ..      DCW    0
        0x08000f34:    40011000    ...@    DCD    1073811456
        0x08000f38:    20000000    ...     DCD    536870912
        0x08000f3c:    20000184    ...     DCD    536871300
        0x08000f40:    20000284    ...     DCD    536871556
    $t
    i.main
    main
        0x08000f44:    f000f866    ..f.    BL       node_init ; 0x8001014
        0x08000f48:    f000f804    ....    BL       node_banner ; 0x8000f54
        0x08000f4c:    f000f830    ..0.    BL       node_foreground ; 0x8000fb0
        0x08000f50:    e7fc        ..      B        0x8000f4c ; main + 8
        0x08000f52:    0000        ..      MOVS     r0,r0
    i.node_banner
    node_banner
        0x08000f54:    a001        ..      ADR      r0,{pc}+8 ; 0x8000f5c
        0x08000f56:    f000b80b    ....    B.W      node_console ; 0x8000f70
    $d
        0x08000f5a:    0000        ..      DCW    0
        0x08000f5c:    56414c53    SLAV    DCD    1447119955
        0x08000f60:    45522045    E RE    DCD    1163010117
        0x08000f64:    20594441    ADY     DCD    542721089
        0x08000f68:    54524155    UART    DCD    1414676821
        0x08000f6c:    00000a0d    ....    DCD    2573
    $t
    i.node_console
    node_console
        0x08000f70:    b510        ..      PUSH     {r4,lr}
        0x08000f72:    4c0c        .L      LDR      r4,[pc,#48] ; [0x8000fa4] = 0x20000000
        0x08000f74:    6e61        an      LDR      r1,[r4,#0x64]
        0x08000f76:    4b0c        .K      LDR      r3,[pc,#48] ; [0x8000fa8] = 0x20000310
        0x08000f78:    e008        ..      B        0x8000f8c ; node_console + 28
        0x08000f7a:    545a        ZT      STRB     r2,[r3,r1]
        0x08000f7c:    1c49        I.      ADDS     r1,r1,#1
        0x08000f7e:    6e22        "n      LDR      r2,[r4,#0x60]
        0x08000f80:    b2c9        ..      UXTB     r1,r1
        0x08000f82:    1c40        @.      ADDS     r0,r0,#1
        0x08000f84:    4291        .B      CMP      r1,r2
        0x08000f86:    d101        ..      BNE      0x8000f8c ; node_console + 28
        0x08000f88:    2000        .       MOVS     r0,#0
        0x08000f8a:    bd10        ..      POP      {r4,pc}
        0x08000f8c:    7802        .x      LDRB     r2,[r0,#0]
        0x08000f8e:    2a00        .*      CMP      r2,#0
        0x08000f90:    d1f3        ..      BNE      0x8000f7a ; node_console + 10
        0x08000f92:    6661        af      STR      r1,[r4,#0x64]
        0x08000f94:    4805        .H      LDR      r0,[pc,#20] ; [0x8000fac] = 0x4000440c
        0x08000f96:    6801        .h      LDR      r1,[r0,#0]
        0x08000f98:    f0410180    A...    ORR      r1,r1,#0x80
        0x08000f9c:    6001        .`      STR      r1,[r0,#0]
        0x08000f9e:    2001        .       MOVS     r0,#1
        0x08000fa0:    bd10        ..      POP      {r4,pc}
    $d
        0x08000fa2:    0000        ..      DCW    0
        0x08000fa4:    20000000    ...     DCD    536870912
        0x08000fa8:    20000310    ...     DCD    536871696
        0x08000fac:    4000440c    .D.@    DCD    1073759244
    $t
    i.node_foreground
    node_foreground
        0x08000fb0:    b53f        ?.      PUSH     {r0-r5,lr}
        0x08000fb2:    4c0e        .L      LDR      r4,[pc,#56] ; [0x8000fec] = 0x20000000
        0x08000fb4:    6b60        `k      LDR      r0,[r4,#0x34]
        0x08000fb6:    b9b8        ..      CBNZ     r0,0x8000fe8 ; node_foreground + 56
        0x08000fb8:    6f20         o      LDR      r0,[r4,#0x70]
        0x08000fba:    b1a8        ..      CBZ      r0,0x8000fe8 ; node_foreground + 56
        0x08000fbc:    a00c        ..      ADR      r0,{pc}+0x34 ; 0x8000ff0
        0x08000fbe:    c80f        ..      LDM      r0,{r0-r3}
        0x08000fc0:    e88d000f    ....    STM      sp,{r0-r3}
        0x08000fc4:    6f21        !o      LDR      r1,[r4,#0x70]
        0x08000fc6:    2000        .       MOVS     r0,#0
        0x08000fc8:    466a        jF      MOV      r2,sp
        0x08000fca:    f001030f    ....    AND      r3,r1,#0xf
        0x08000fce:    a50c        ..      ADR      r5,{pc}+0x32 ; 0x8001000
        0x08000fd0:    0909        ..      LSRS     r1,r1,#4
        0x08000fd2:    5ceb        .\      LDRB     r3,[r5,r3]
        0x08000fd4:    f1c0050b    ....    RSB      r5,r0,#0xb
        0x08000fd8:    1c40        @.      ADDS     r0,r0,#1
        0x08000fda:    5553        SU      STRB     r3,[r2,r5]
        0x08000fdc:    2808        .(      CMP      r0,#8
        0x08000fde:    d3f4        ..      BCC      0x8000fca ; node_foreground + 26
        0x08000fe0:    4610        .F      MOV      r0,r2
        0x08000fe2:    f7ffffc5    ....    BL       node_console ; 0x8000f70
        0x08000fe6:    6360        `c      STR      r0,[r4,#0x34]
        0x08000fe8:    bf30        0.      WFI      
        0x08000fea:    bd3f        ?.      POP      {r0-r5,pc}
    $d
        0x08000fec:    20000000    ...     DCD    536870912
        0x08000ff0:    20435040    @PC     DCD    541282368
        0x08000ff4:    30303030    0000    DCD    808464432
        0x08000ff8:    30303030    0000    DCD    808464432
        0x08000ffc:    00000a0d    ....    DCD    2573
        0x08001000:    33323130    0123    DCD    858927408
        0x08001004:    37363534    4567    DCD    926299444
        0x08001008:    42413938    89AB    DCD    1111570744
        0x0800100c:    46454443    CDEF    DCD    1178944579
        0x08001010:    00000000    ....    DCD    0
    $t
    i.node_init
    node_init
        0x08001014:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08001016:    4837        7H      LDR      r0,[pc,#220] ; [0x80010f4] = 0x40023830
        0x08001018:    6801        .h      LDR      r1,[r0,#0]
        0x0800101a:    f0410103    A...    ORR      r1,r1,#3
        0x0800101e:    6001        .`      STR      r1,[r0,#0]
        0x08001020:    4834        4H      LDR      r0,[pc,#208] ; [0x80010f4] = 0x40023830
        0x08001022:    3010        .0      ADDS     r0,r0,#0x10
        0x08001024:    6801        .h      LDR      r1,[r0,#0]
        0x08001026:    f0411102    A...    ORR      r1,r1,#0x20002
        0x0800102a:    6001        .`      STR      r1,[r0,#0]
        0x0800102c:    1d00        ..      ADDS     r0,r0,#4
        0x0800102e:    6801        .h      LDR      r1,[r0,#0]
        0x08001030:    f2440210    D...    MOV      r2,#0x4010
        0x08001034:    4311        .C      ORRS     r1,r1,r2
        0x08001036:    6001        .`      STR      r1,[r0,#0]
        0x08001038:    6800        .h      LDR      r0,[r0,#0]
        0x0800103a:    4930        0I      LDR      r1,[pc,#192] ; [0x80010fc] = 0x40020000
        0x0800103c:    482e        .H      LDR      r0,[pc,#184] ; [0x80010f8] = 0x2007700
        0x0800103e:    6208        .b      STR      r0,[r1,#0x20]
        0x08001040:    4a2f        /J      LDR      r2,[pc,#188] ; [0x8001100] = 0x40020420
        0x08001042:    0400        ..      LSLS     r0,r0,#16
        0x08001044:    6010        .`      STR      r0,[r2,#0]
        0x08001046:    2500        .%      MOVS     r5,#0
        0x08001048:    60cd        .`      STR      r5,[r1,#0xc]
        0x0800104a:    482d        -H      LDR      r0,[pc,#180] ; [0x8001100] = 0x40020420
        0x0800104c:    3814        .8      SUBS     r0,r0,#0x14
        0x0800104e:    6005        .`      STR      r5,[r0,#0]
        0x08001050:    482c        ,H      LDR      r0,[pc,#176] ; [0x8001104] = 0x400020a1
        0x08001052:    6008        .`      STR      r0,[r1,#0]
        0x08001054:    4a2a        *J      LDR      r2,[pc,#168] ; [0x8001100] = 0x40020420
        0x08001056:    482c        ,H      LDR      r0,[pc,#176] ; [0x8001108] = 0x14a005
        0x08001058:    3a20         :      SUBS     r2,r2,#0x20
        0x0800105a:    6010        .`      STR      r0,[r2,#0]
        0x0800105c:    4a2b        +J      LDR      r2,[pc,#172] ; [0x800110c] = 0x40000428
        0x0800105e:    200f        .       MOVS     r0,#0xf
        0x08001060:    6010        .`      STR      r0,[r2,#0]
        0x08001062:    1d12        ..      ADDS     r2,r2,#4
        0x08001064:    f24030e7    @..0    MOV      r0,#0x3e7
        0x08001068:    6010        .`      STR      r0,[r2,#0]
        0x0800106a:    4a28        (J      LDR      r2,[pc,#160] ; [0x800110c] = 0x40000428
        0x0800106c:    1c40        @.      ADDS     r0,r0,#1
        0x0800106e:    320c        .2      ADDS     r2,r2,#0xc
        0x08001070:    6010        .`      STR      r0,[r2,#0]
        0x08001072:    4a26        &J      LDR      r2,[pc,#152] ; [0x800110c] = 0x40000428
        0x08001074:    2068        h       MOVS     r0,#0x68
        0x08001076:    3a10        .:      SUBS     r2,r2,#0x10
        0x08001078:    6010        .`      STR      r0,[r2,#0]
        0x0800107a:    2601        .&      MOVS     r6,#1
        0x0800107c:    1f10        ..      SUBS     r0,r2,#4
        0x0800107e:    6006        .`      STR      r6,[r0,#0]
        0x08001080:    4822        "H      LDR      r0,[pc,#136] ; [0x800110c] = 0x40000428
        0x08001082:    3808        .8      SUBS     r0,r0,#8
        0x08001084:    6006        .`      STR      r6,[r0,#0]
        0x08001086:    4a21        !J      LDR      r2,[pc,#132] ; [0x800110c] = 0x40000428
        0x08001088:    2081        .       MOVS     r0,#0x81
        0x0800108a:    3a28        (:      SUBS     r2,r2,#0x28
        0x0800108c:    6010        .`      STR      r0,[r2,#0]
        0x0800108e:    4a20         J      LDR      r2,[pc,#128] ; [0x8001110] = 0x40011000
        0x08001090:    208b        .       MOVS     r0,#0x8b
        0x08001092:    6090        .`      STR      r0,[r2,#8]
        0x08001094:    4b1f        .K      LDR      r3,[pc,#124] ; [0x8001114] = 0x40004408
        0x08001096:    f2406083    @..`    MOV      r0,#0x683
        0x0800109a:    6018        .`      STR      r0,[r3,#0]
        0x0800109c:    1d1b        ..      ADDS     r3,r3,#4
        0x0800109e:    f242002c    B.,.    MOV      r0,#0x202c
        0x080010a2:    6018        .`      STR      r0,[r3,#0]
        0x080010a4:    60d0        .`      STR      r0,[r2,#0xc]
        0x080010a6:    6908        .i      LDR      r0,[r1,#0x10]
        0x080010a8:    4f1b        .O      LDR      r7,[pc,#108] ; [0x8001118] = 0x20000000
        0x080010aa:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x080010ae:    491b        .I      LDR      r1,[pc,#108] ; [0x800111c] = 0x40013c0c
        0x080010b0:    63f8        .c      STR      r0,[r7,#0x3c]
        0x080010b2:    f44f7040    O.@p    MOV      r0,#0x300
        0x080010b6:    6008        .`      STR      r0,[r1,#0]
        0x080010b8:    1f09        ..      SUBS     r1,r1,#4
        0x080010ba:    6008        .`      STR      r0,[r1,#0]
        0x080010bc:    4917        .I      LDR      r1,[pc,#92] ; [0x800111c] = 0x40013c0c
        0x080010be:    3108        .1      ADDS     r1,r1,#8
        0x080010c0:    6008        .`      STR      r0,[r1,#0]
        0x080010c2:    4916        .I      LDR      r1,[pc,#88] ; [0x800111c] = 0x40013c0c
        0x080010c4:    390c        .9      SUBS     r1,r1,#0xc
        0x080010c6:    6008        .`      STR      r0,[r1,#0]
        0x080010c8:    f04f24e0    O..$    MOV      r4,#0xe000e000
        0x080010cc:    05f0        ..      LSLS     r0,r6,#23
        0x080010ce:    f8c40100    ....    STR      r0,[r4,#0x100]
        0x080010d2:    2060        `       MOVS     r0,#0x60
        0x080010d4:    f8c40104    ....    STR      r0,[r4,#0x104]
        0x080010d8:    2000        .       MOVS     r0,#0
        0x080010da:    f7fffea3    ....    BL       init_control ; 0x8000e24
        0x080010de:    65fe        .e      STR      r6,[r7,#0x5c]
        0x080010e0:    490f        .I      LDR      r1,[pc,#60] ; [0x8001120] = 0xe000ed20
        0x080010e2:    04a0        ..      LSLS     r0,r4,#18
        0x080010e4:    6008        .`      STR      r0,[r1,#0]
        0x080010e6:    f643607f    C..`    MOV      r0,#0x3e7f
        0x080010ea:    6160        `a      STR      r0,[r4,#0x14]
        0x080010ec:    61a5        .a      STR      r5,[r4,#0x18]
        0x080010ee:    2007        .       MOVS     r0,#7
        0x080010f0:    6120         a      STR      r0,[r4,#0x10]
        0x080010f2:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x080010f4:    40023830    08.@    DCD    1073887280
        0x080010f8:    02007700    .w..    DCD    33584896
        0x080010fc:    40020000    ...@    DCD    1073872896
        0x08001100:    40020420     ..@    DCD    1073873952
        0x08001104:    400020a1    . .@    DCD    1073750177
        0x08001108:    0014a005    ....    DCD    1351685
        0x0800110c:    40000428    (..@    DCD    1073742888
        0x08001110:    40011000    ...@    DCD    1073811456
        0x08001114:    40004408    .D.@    DCD    1073759240
        0x08001118:    20000000    ...     DCD    536870912
        0x0800111c:    40013c0c    .<.@    DCD    1073822732
        0x08001120:    e000ed20     ...    DCD    3758157088
    $t
    i.put
    put
        0x08001124:    4a02        .J      LDR      r2,[pc,#8] ; [0x8001130] = 0x20000284
        0x08001126:    5411        .T      STRB     r1,[r2,r0]
        0x08001128:    4410        .D      ADD      r0,r0,r2
        0x0800112a:    0a09        ..      LSRS     r1,r1,#8
        0x0800112c:    7041        Ap      STRB     r1,[r0,#1]
        0x0800112e:    4770        pG      BX       lr
    $d
        0x08001130:    20000284    ...     DCD    536871556
    $t
    i.receive
    receive
        0x08001134:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08001138:    4c41        AL      LDR      r4,[pc,#260] ; [0x8001240] = 0x200002bc
        0x0800113a:    2700        .'      MOVS     r7,#0
        0x0800113c:    f1a40624    ..$.    SUB      r6,r4,#0x24
        0x08001140:    f64e2260    N.`"    MOV      r2,#0xea60
        0x08001144:    6237        7b      STR      r7,[r6,#0x20]
        0x08001146:    69f0        .i      LDR      r0,[r6,#0x1c]
        0x08001148:    493e        >I      LDR      r1,[pc,#248] ; [0x8001244] = 0x20000000
        0x0800114a:    f5a47500    ...u    SUB      r5,r4,#0x200
        0x0800114e:    4290        .B      CMP      r0,r2
        0x08001150:    da01        ..      BGE      0x8001156 ; receive + 34
        0x08001152:    1c40        @.      ADDS     r0,r0,#1
        0x08001154:    61f0        .a      STR      r0,[r6,#0x1c]
        0x08001156:    4688        .F      MOV      r8,r1
        0x08001158:    46c4        .F      MOV      r12,r8
        0x0800115a:    f8d80044    ..D.    LDR      r0,[r8,#0x44]
        0x0800115e:    f8d81048    ..H.    LDR      r1,[r8,#0x48]
        0x08001162:    4288        .B      CMP      r0,r1
        0x08001164:    d069        i.      BEQ      0x800123a ; receive + 262
        0x08001166:    4838        8H      LDR      r0,[pc,#224] ; [0x8001248] = 0x20000184
        0x08001168:    f8dc1044    ..D.    LDR      r1,[r12,#0x44]
        0x0800116c:    5c41        A\      LDRB     r1,[r0,r1]
        0x0800116e:    f8dc0044    ..D.    LDR      r0,[r12,#0x44]
        0x08001172:    1c40        @.      ADDS     r0,r0,#1
        0x08001174:    f000007f    ....    AND      r0,r0,#0x7f
        0x08001178:    f8cc0044    ..D.    STR      r0,[r12,#0x44]
        0x0800117c:    f8dc0014    ....    LDR      r0,[r12,#0x14]
        0x08001180:    b110        ..      CBZ      r0,0x8001188 ; receive + 84
        0x08001182:    2801        .(      CMP      r0,#1
        0x08001184:    d003        ..      BEQ      0x800118e ; receive + 90
        0x08001186:    e00c        ..      B        0x80011a2 ; receive + 110
        0x08001188:    29a5        .)      CMP      r1,#0xa5
        0x0800118a:    d1e5        ..      BNE      0x8001158 ; receive + 36
        0x0800118c:    e009        ..      B        0x80011a2 ; receive + 110
        0x0800118e:    295a        Z)      CMP      r1,#0x5a
        0x08001190:    d007        ..      BEQ      0x80011a2 ; receive + 110
        0x08001192:    29a5        .)      CMP      r1,#0xa5
        0x08001194:    d003        ..      BEQ      0x800119e ; receive + 106
        0x08001196:    2000        .       MOVS     r0,#0
        0x08001198:    f8c80014    ....    STR      r0,[r8,#0x14]
        0x0800119c:    e7dc        ..      B        0x8001158 ; receive + 36
        0x0800119e:    2001        .       MOVS     r0,#1
        0x080011a0:    e7fa        ..      B        0x8001198 ; receive + 100
        0x080011a2:    5429        )T      STRB     r1,[r5,r0]
        0x080011a4:    1c40        @.      ADDS     r0,r0,#1
        0x080011a6:    f8cc0014    ....    STR      r0,[r12,#0x14]
        0x080011aa:    2814        .(      CMP      r0,#0x14
        0x080011ac:    d3d4        ..      BCC      0x8001158 ; receive + 36
        0x080011ae:    2200        ."      MOVS     r2,#0
        0x080011b0:    4610        .F      MOV      r0,r2
        0x080011b2:    f8cc7014    ...p    STR      r7,[r12,#0x14]
        0x080011b6:    5c2b        +\      LDRB     r3,[r5,r0]
        0x080011b8:    1c40        @.      ADDS     r0,r0,#1
        0x080011ba:    441a        .D      ADD      r2,r2,r3
        0x080011bc:    2812        .(      CMP      r0,#0x12
        0x080011be:    d3fa        ..      BCC      0x80011b6 ; receive + 130
        0x080011c0:    290a        .)      CMP      r1,#0xa
        0x080011c2:    d1c9        ..      BNE      0x8001158 ; receive + 36
        0x080011c4:    78a8        .x      LDRB     r0,[r5,#2]
        0x080011c6:    2801        .(      CMP      r0,#1
        0x080011c8:    d1c6        ..      BNE      0x8001158 ; receive + 36
        0x080011ca:    7ca9        .|      LDRB     r1,[r5,#0x12]
        0x080011cc:    b2d0        ..      UXTB     r0,r2
        0x080011ce:    4288        .B      CMP      r0,r1
        0x080011d0:    d1c2        ..      BNE      0x8001158 ; receive + 36
        0x080011d2:    f8dc0018    ....    LDR      r0,[r12,#0x18]
        0x080011d6:    b158        X.      CBZ      r0,0x80011f0 ; receive + 188
        0x080011d8:    78e8        .x      LDRB     r0,[r5,#3]
        0x080011da:    f89c1000    ....    LDRB     r1,[r12,#0]
        0x080011de:    4288        .B      CMP      r0,r1
        0x080011e0:    d0ba        ..      BEQ      0x8001158 ; receive + 36
        0x080011e2:    69f2        .i      LDR      r2,[r6,#0x1c]
        0x080011e4:    2a1e        .*      CMP      r2,#0x1e
        0x080011e6:    da03        ..      BGE      0x80011f0 ; receive + 188
        0x080011e8:    1a40        @.      SUBS     r0,r0,r1
        0x080011ea:    b2c0        ..      UXTB     r0,r0
        0x080011ec:    287f        .(      CMP      r0,#0x7f
        0x080011ee:    d8b3        ..      BHI      0x8001158 ; receive + 36
        0x080011f0:    78e8        .x      LDRB     r0,[r5,#3]
        0x080011f2:    f88c0000    ....    STRB     r0,[r12,#0]
        0x080011f6:    2001        .       MOVS     r0,#1
        0x080011f8:    f8cc0018    ....    STR      r0,[r12,#0x18]
        0x080011fc:    e9c67007    ...p    STRD     r7,r0,[r6,#0x1c]
        0x08001200:    1d28        (.      ADDS     r0,r5,#4
        0x08001202:    f000f949    ..I.    BL       word ; 0x8001498
        0x08001206:    6020         `      STR      r0,[r4,#0]
        0x08001208:    1da8        ..      ADDS     r0,r5,#6
        0x0800120a:    f000f945    ..E.    BL       word ; 0x8001498
        0x0800120e:    6060        ``      STR      r0,[r4,#4]
        0x08001210:    480d        .H      LDR      r0,[pc,#52] ; [0x8001248] = 0x20000184
        0x08001212:    38c0        .8      SUBS     r0,r0,#0xc0
        0x08001214:    f000f940    ..@.    BL       word ; 0x8001498
        0x08001218:    61a0        .a      STR      r0,[r4,#0x18]
        0x0800121a:    480b        .H      LDR      r0,[pc,#44] ; [0x8001248] = 0x20000184
        0x0800121c:    38be        .8      SUBS     r0,r0,#0xbe
        0x0800121e:    f000f93b    ..;.    BL       word ; 0x8001498
        0x08001222:    61e0        .a      STR      r0,[r4,#0x1c]
        0x08001224:    7b28        ({      LDRB     r0,[r5,#0xc]
        0x08001226:    60a0        .`      STR      r0,[r4,#8]
        0x08001228:    7b68        h{      LDRB     r0,[r5,#0xd]
        0x0800122a:    60e0        .`      STR      r0,[r4,#0xc]
        0x0800122c:    7ba8        .{      LDRB     r0,[r5,#0xe]
        0x0800122e:    6120         a      STR      r0,[r4,#0x10]
        0x08001230:    7be8        .{      LDRB     r0,[r5,#0xf]
        0x08001232:    6160        `a      STR      r0,[r4,#0x14]
        0x08001234:    7c28        (|      LDRB     r0,[r5,#0x10]
        0x08001236:    6220         b      STR      r0,[r4,#0x20]
        0x08001238:    e78e        ..      B        0x8001158 ; receive + 36
        0x0800123a:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x0800123e:    0000        ..      DCW    0
        0x08001240:    200002bc    ...     DCD    536871612
        0x08001244:    20000000    ...     DCD    536870912
        0x08001248:    20000184    ...     DCD    536871300
    $t
    i.tick
    tick
        0x0800124c:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x08001250:    4e5f        _N      LDR      r6,[pc,#380] ; [0x80013d0] = 0x20000000
        0x08001252:    6df0        .m      LDR      r0,[r6,#0x5c]
        0x08001254:    2800        .(      CMP      r0,#0
        0x08001256:    d06f        o.      BEQ      0x8001338 ; tick + 236
        0x08001258:    6db0        .m      LDR      r0,[r6,#0x58]
        0x0800125a:    07c0        ..      LSLS     r0,r0,#31
        0x0800125c:    d002        ..      BEQ      0x8001264 ; tick + 24
        0x0800125e:    f44f3080    O..0    MOV      r0,#0x10000
        0x08001262:    e000        ..      B        0x8001266 ; tick + 26
        0x08001264:    2001        .       MOVS     r0,#1
        0x08001266:    495b        [I      LDR      r1,[pc,#364] ; [0x80013d4] = 0x40020000
        0x08001268:    6188        .a      STR      r0,[r1,#0x18]
        0x0800126a:    6db0        .m      LDR      r0,[r6,#0x58]
        0x0800126c:    b908        ..      CBNZ     r0,0x8001272 ; tick + 38
        0x0800126e:    4678        xF      MOV      r0,pc
        0x08001270:    6730        0g      STR      r0,[r6,#0x70]
        0x08001272:    f8d19010    ....    LDR      r9,[r1,#0x10]
        0x08001276:    468a        .F      MOV      r10,r1
        0x08001278:    4857        WH      LDR      r0,[pc,#348] ; [0x80013d8] = 0x40020410
        0x0800127a:    6805        .h      LDR      r5,[r0,#0]
        0x0800127c:    6db0        .m      LDR      r0,[r6,#0x58]
        0x0800127e:    43ec        .C      MVNS     r4,r5
        0x08001280:    1c40        @.      ADDS     r0,r0,#1
        0x08001282:    65b0        .e      STR      r0,[r6,#0x58]
        0x08001284:    f7ffff56    ..V.    BL       receive ; 0x8001134
        0x08001288:    4b51        QK      LDR      r3,[pc,#324] ; [0x80013d0] = 0x20000000
        0x0800128a:    f4047090    ...p    AND      r0,r4,#0x120
        0x0800128e:    3324        $3      ADDS     r3,r3,#0x24
        0x08001290:    1f1a        ..      SUBS     r2,r3,#4
        0x08001292:    1f11        ..      SUBS     r1,r2,#4
        0x08001294:    f7fffd54    ..T.    BL       debounce ; 0x8000d40
        0x08001298:    4f50        PO      LDR      r7,[pc,#320] ; [0x80013dc] = 0x20000298
        0x0800129a:    f04f0b00    O...    MOV      r11,#0
        0x0800129e:    4680        .F      MOV      r8,r0
        0x080012a0:    f8c7b000    ....    STR      r11,[r7,#0]
        0x080012a4:    6bb0        .k      LDR      r0,[r6,#0x38]
        0x080012a6:    4b4a        JK      LDR      r3,[pc,#296] ; [0x80013d0] = 0x20000000
        0x080012a8:    6078        x`      STR      r0,[r7,#4]
        0x080012aa:    3330        03      ADDS     r3,r3,#0x30
        0x080012ac:    1f1a        ..      SUBS     r2,r3,#4
        0x080012ae:    1f11        ..      SUBS     r1,r2,#4
        0x080012b0:    f3c400c0    ....    UBFX     r0,r4,#3,#1
        0x080012b4:    f7fffd44    ..D.    BL       debounce ; 0x8000d40
        0x080012b8:    60b8        .`      STR      r0,[r7,#8]
        0x080012ba:    6c32        2l      LDR      r2,[r6,#0x40]
        0x080012bc:    f3c41100    ....    UBFX     r1,r4,#4,#1
        0x080012c0:    4311        .C      ORRS     r1,r1,r2
        0x080012c2:    60f9        .`      STR      r1,[r7,#0xc]
        0x080012c4:    6db1        .m      LDR      r1,[r6,#0x58]
        0x080012c6:    290c        .)      CMP      r1,#0xc
        0x080012c8:    d103        ..      BNE      0x80012d2 ; tick + 134
        0x080012ca:    b110        ..      CBZ      r0,0x80012d2 ; tick + 134
        0x080012cc:    2004        .       MOVS     r0,#4
        0x080012ce:    f7fffa79    ..y.    BL       dc_lock ; 0x80007c4
        0x080012d2:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x080012d6:    6138        8a      STR      r0,[r7,#0x10]
        0x080012d8:    f3c82000    ...     UBFX     r0,r8,#8,#1
        0x080012dc:    6178        xa      STR      r0,[r7,#0x14]
        0x080012de:    f3c530c0    ...0    UBFX     r0,r5,#15,#1
        0x080012e2:    61b8        .a      STR      r0,[r7,#0x18]
        0x080012e4:    6db0        .m      LDR      r0,[r6,#0x58]
        0x080012e6:    f7fffdad    ....    BL       line ; 0x8000e44
        0x080012ea:    493c        <I      LDR      r1,[pc,#240] ; [0x80013dc] = 0x20000298
        0x080012ec:    4602        .F      MOV      r2,r0
        0x080012ee:    3148        H1      ADDS     r1,r1,#0x48
        0x080012f0:    483a        :H      LDR      r0,[pc,#232] ; [0x80013dc] = 0x20000298
        0x080012f2:    f7feff93    ....    BL       control ; 0x800021c
        0x080012f6:    4b39        9K      LDR      r3,[pc,#228] ; [0x80013dc] = 0x20000298
        0x080012f8:    3348        H3      ADDS     r3,r3,#0x48
        0x080012fa:    6a98        .j      LDR      r0,[r3,#0x28]
        0x080012fc:    b138        8.      CBZ      r0,0x800130e ; tick + 194
        0x080012fe:    b672        r.      CPSID    i
        0x08001300:    6878        xh      LDR      r0,[r7,#4]
        0x08001302:    6bb1        .k      LDR      r1,[r6,#0x38]
        0x08001304:    1a08        ..      SUBS     r0,r1,r0
        0x08001306:    63b0        .c      STR      r0,[r6,#0x38]
        0x08001308:    b662        b.      CPSIE    i
        0x0800130a:    f8c7b004    ....    STR      r11,[r7,#4]
        0x0800130e:    6ad9        .j      LDR      r1,[r3,#0x2c]
        0x08001310:    b109        ..      CBZ      r1,0x8001316 ; tick + 202
        0x08001312:    2000        .       MOVS     r0,#0
        0x08001314:    e000        ..      B        0x8001318 ; tick + 204
        0x08001316:    6a58        Xj      LDR      r0,[r3,#0x24]
        0x08001318:    ea5f6209    _..b    LSLS     r2,r9,#24
        0x0800131c:    d502        ..      BPL      0x8001324 ; tick + 216
        0x0800131e:    2203        ."      MOVS     r2,#3
        0x08001320:    fb90f0f2    ....    SDIV     r0,r0,r2
        0x08001324:    04ea        ..      LSLS     r2,r5,#19
        0x08001326:    f44f747a    O.zt    MOV      r4,#0x3e8
        0x0800132a:    d501        ..      BPL      0x8001330 ; tick + 228
        0x0800132c:    2000        .       MOVS     r0,#0
        0x0800132e:    e008        ..      B        0x8001342 ; tick + 246
        0x08001330:    42a0        .B      CMP      r0,r4
        0x08001332:    dd02        ..      BLE      0x800133a ; tick + 238
        0x08001334:    4620         F      MOV      r0,r4
        0x08001336:    e004        ..      B        0x8001342 ; tick + 246
        0x08001338:    e047        G.      B        0x80013ca ; tick + 382
        0x0800133a:    4a29        )J      LDR      r2,[pc,#164] ; [0x80013e0] = 0xfffffc18
        0x0800133c:    4290        .B      CMP      r0,r2
        0x0800133e:    da00        ..      BGE      0x8001342 ; tick + 246
        0x08001340:    4610        .F      MOV      r0,r2
        0x08001342:    b111        ..      CBZ      r1,0x800134a ; tick + 254
        0x08001344:    f44f4100    O..A    MOV      r1,#0x8000
        0x08001348:    e001        ..      B        0x800134e ; tick + 258
        0x0800134a:    f04f4100    O..A    MOV      r1,#0x80000000
        0x0800134e:    f8ca1018    ....    STR      r1,[r10,#0x18]
        0x08001352:    2800        .(      CMP      r0,#0
        0x08001354:    dd01        ..      BLE      0x800135a ; tick + 270
        0x08001356:    4923        #I      LDR      r1,[pc,#140] ; [0x80013e4] = 0x20001
        0x08001358:    e004        ..      B        0x8001364 ; tick + 280
        0x0800135a:    da01        ..      BGE      0x8001360 ; tick + 276
        0x0800135c:    4922        "I      LDR      r1,[pc,#136] ; [0x80013e8] = 0x10002
        0x0800135e:    e001        ..      B        0x8001364 ; tick + 280
        0x08001360:    f44f3140    O.@1    MOV      r1,#0x30000
        0x08001364:    691a        .i      LDR      r2,[r3,#0x10]
        0x08001366:    b112        ..      CBZ      r2,0x800136e ; tick + 290
        0x08001368:    f04f0209    O...    MOV      r2,#9
        0x0800136c:    e001        ..      B        0x8001372 ; tick + 294
        0x0800136e:    f04f0219    O...    MOV      r2,#0x19
        0x08001372:    f04f0501    O...    MOV      r5,#1
        0x08001376:    fa05f202    ....    LSL      r2,r5,r2
        0x0800137a:    ea410102    A...    ORR      r1,r1,r2
        0x0800137e:    695a        Zi      LDR      r2,[r3,#0x14]
        0x08001380:    b90a        ..      CBNZ     r2,0x8001386 ; tick + 314
        0x08001382:    68da        .h      LDR      r2,[r3,#0xc]
        0x08001384:    b112        ..      CBZ      r2,0x800138c ; tick + 320
        0x08001386:    f04f020a    O...    MOV      r2,#0xa
        0x0800138a:    e001        ..      B        0x8001390 ; tick + 324
        0x0800138c:    f04f021a    O...    MOV      r2,#0x1a
        0x08001390:    fa05f502    ....    LSL      r5,r5,r2
        0x08001394:    4a15        .J      LDR      r2,[pc,#84] ; [0x80013ec] = 0x40020418
        0x08001396:    ea410105    A...    ORR      r1,r1,r5
        0x0800139a:    6011        .`      STR      r1,[r2,#0]
        0x0800139c:    2800        .(      CMP      r0,#0
        0x0800139e:    d003        ..      BEQ      0x80013a8 ; tick + 348
        0x080013a0:    da03        ..      BGE      0x80013aa ; tick + 350
        0x080013a2:    f1c00000    ....    RSB      r0,r0,#0
        0x080013a6:    e000        ..      B        0x80013aa ; tick + 350
        0x080013a8:    4620         F      MOV      r0,r4
        0x080013aa:    4911        .I      LDR      r1,[pc,#68] ; [0x80013f0] = 0x40000434
        0x080013ac:    6008        .`      STR      r0,[r1,#0]
        0x080013ae:    6db0        .m      LDR      r0,[r6,#0x58]
        0x080013b0:    f04f0105    O...    MOV      r1,#5
        0x080013b4:    fbb0f2f1    ....    UDIV     r2,r0,r1
        0x080013b8:    fb010012    ....    MLS      r0,r1,r2,r0
        0x080013bc:    2801        .(      CMP      r0,#1
        0x080013be:    d104        ..      BNE      0x80013ca ; tick + 382
        0x080013c0:    4648        HF      MOV      r0,r9
        0x080013c2:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x080013c6:    f000b815    ....    B.W      transmit ; 0x80013f4
        0x080013ca:    e8bd9ff0    ....    POP      {r4-r12,pc}
    $d
        0x080013ce:    0000        ..      DCW    0
        0x080013d0:    20000000    ...     DCD    536870912
        0x080013d4:    40020000    ...@    DCD    1073872896
        0x080013d8:    40020410    ...@    DCD    1073873936
        0x080013dc:    20000298    ...     DCD    536871576
        0x080013e0:    fffffc18    ....    DCD    4294966296
        0x080013e4:    00020001    ....    DCD    131073
        0x080013e8:    00010002    ....    DCD    65538
        0x080013ec:    40020418    ...@    DCD    1073873944
        0x080013f0:    40000434    4..@    DCD    1073742900
    $t
    i.transmit
    transmit
        0x080013f4:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x080013f8:    4f25        %O      LDR      r7,[pc,#148] ; [0x8001490] = 0x20000000
        0x080013fa:    4680        .F      MOV      r8,r0
        0x080013fc:    4c23        #L      LDR      r4,[pc,#140] ; [0x800148c] = 0x200002e0
        0x080013fe:    6878        xh      LDR      r0,[r7,#4]
        0x08001400:    2500        .%      MOVS     r5,#0
        0x08001402:    2814        .(      CMP      r0,#0x14
        0x08001404:    d340        @.      BCC      0x8001488 ; transmit + 148
        0x08001406:    ea5f60c8    _..`    LSLS     r0,r8,#27
        0x0800140a:    d43d        =.      BMI      0x8001488 ; transmit + 148
        0x0800140c:    f1a4065c    ..\.    SUB      r6,r4,#0x5c
        0x08001410:    20a5        .       MOVS     r0,#0xa5
        0x08001412:    7030        0p      STRB     r0,[r6,#0]
        0x08001414:    205a        Z       MOVS     r0,#0x5a
        0x08001416:    7070        pp      STRB     r0,[r6,#1]
        0x08001418:    2002        .       MOVS     r0,#2
        0x0800141a:    70b0        .p      STRB     r0,[r6,#2]
        0x0800141c:    7878        xx      LDRB     r0,[r7,#1]
        0x0800141e:    70f0        .p      STRB     r0,[r6,#3]
        0x08001420:    1c40        @.      ADDS     r0,r0,#1
        0x08001422:    7078        xp      STRB     r0,[r7,#1]
        0x08001424:    f1a40048    ..H.    SUB      r0,r4,#0x48
        0x08001428:    6841        Ah      LDR      r1,[r0,#4]
        0x0800142a:    2004        .       MOVS     r0,#4
        0x0800142c:    f7fffe7a    ..z.    BL       put ; 0x8001124
        0x08001430:    2006        .       MOVS     r0,#6
        0x08001432:    6861        ah      LDR      r1,[r4,#4]
        0x08001434:    f7fffe76    ..v.    BL       put ; 0x8001124
        0x08001438:    2008        .       MOVS     r0,#8
        0x0800143a:    69a1        .i      LDR      r1,[r4,#0x18]
        0x0800143c:    f7fffe72    ..r.    BL       put ; 0x8001124
        0x08001440:    200a        .       MOVS     r0,#0xa
        0x08001442:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08001444:    f7fffe6e    ..n.    BL       put ; 0x8001124
        0x08001448:    7a20         z      LDRB     r0,[r4,#8]
        0x0800144a:    7330        0s      STRB     r0,[r6,#0xc]
        0x0800144c:    7b20         {      LDRB     r0,[r4,#0xc]
        0x0800144e:    7370        ps      STRB     r0,[r6,#0xd]
        0x08001450:    7c20         |      LDRB     r0,[r4,#0x10]
        0x08001452:    73b0        .s      STRB     r0,[r6,#0xe]
        0x08001454:    7d20         }      LDRB     r0,[r4,#0x14]
        0x08001456:    73f0        .s      STRB     r0,[r6,#0xf]
        0x08001458:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x0800145c:    7430        0t      STRB     r0,[r6,#0x10]
        0x0800145e:    7838        8x      LDRB     r0,[r7,#0]
        0x08001460:    7470        pt      STRB     r0,[r6,#0x11]
        0x08001462:    2000        .       MOVS     r0,#0
        0x08001464:    5c31        1\      LDRB     r1,[r6,r0]
        0x08001466:    1c40        @.      ADDS     r0,r0,#1
        0x08001468:    440d        .D      ADD      r5,r5,r1
        0x0800146a:    2812        .(      CMP      r0,#0x12
        0x0800146c:    d3fa        ..      BCC      0x8001464 ; transmit + 112
        0x0800146e:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x08001472:    4428        (D      ADD      r0,r0,r5
        0x08001474:    74b0        .t      STRB     r0,[r6,#0x12]
        0x08001476:    200a        .       MOVS     r0,#0xa
        0x08001478:    74f0        .t      STRB     r0,[r6,#0x13]
        0x0800147a:    2000        .       MOVS     r0,#0
        0x0800147c:    6078        x`      STR      r0,[r7,#4]
        0x0800147e:    4805        .H      LDR      r0,[pc,#20] ; [0x8001494] = 0x40011000
        0x08001480:    68c1        .h      LDR      r1,[r0,#0xc]
        0x08001482:    f0410180    A...    ORR      r1,r1,#0x80
        0x08001486:    60c1        .`      STR      r1,[r0,#0xc]
        0x08001488:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x0800148c:    200002e0    ...     DCD    536871648
        0x08001490:    20000000    ...     DCD    536870912
        0x08001494:    40011000    ...@    DCD    1073811456
    $t
    i.word
    word
        0x08001498:    7801        .x      LDRB     r1,[r0,#0]
        0x0800149a:    7840        @x      LDRB     r0,[r0,#1]
        0x0800149c:    eb012000    ...     ADD      r0,r1,r0,LSL #8
        0x080014a0:    b200        ..      SXTH     r0,r0
        0x080014a2:    4770        pG      BX       lr
    $d.realdata
    .constdata
        0x080014a4:    0000005a    Z...    DCD    90
        0x080014a8:    000000f0    ....    DCD    240
        0x080014ac:    ffffffc4    ....    DCD    4294967236
        0x080014b0:    000000dc    ....    DCD    220
        0x080014b4:    00000000    ....    DCD    0
        0x080014b8:    000000b4    ....    DCD    180
    step
        0x080014bc:    00ff0100    ....    DCD    16711936
        0x080014c0:    010000ff    ....    DCD    16777471
        0x080014c4:    ff000001    ....    DCD    4278190081
        0x080014c8:    0001ff00    ....    DCD    130816
    Region$$Table$$Base
        0x080014cc:    080014ec    ....    DCD    134223084
        0x080014d0:    20000000    ...     DCD    536870912
        0x080014d4:    00000074    t...    DCD    116
        0x080014d8:    08000118    ....    DCD    134218008
        0x080014dc:    08001560    `...    DCD    134223200
        0x080014e0:    20000074    t..     DCD    536871028
        0x080014e4:    000003fc    ....    DCD    1020
        0x080014e8:    08000134    4...    DCD    134218036
    Region$$Table$$Limit

** Section #2 'RW_RAM' (SHT_PROGBITS) [SHF_ALLOC + SHF_WRITE]
    Size   : 116 bytes (alignment 4)
    Address: 0x20000000


** Section #3 'RW_RAM' (SHT_NOBITS) [SHF_ALLOC + SHF_WRITE]
    Size   : 1020 bytes (alignment 4)
    Address: 0x20000074


** Section #4 '.debug_abbrev' (SHT_PROGBITS)
    Size   : 1476 bytes


** Section #5 '.debug_frame' (SHT_PROGBITS)
    Size   : 1436 bytes


** Section #6 '.debug_info' (SHT_PROGBITS)
    Size   : 12792 bytes


** Section #7 '.debug_line' (SHT_PROGBITS)
    Size   : 6880 bytes


** Section #8 '.debug_loc' (SHT_PROGBITS)
    Size   : 1212 bytes


** Section #9 '.debug_macinfo' (SHT_PROGBITS)
    Size   : 2488 bytes


** Section #10 '.debug_pubnames' (SHT_PROGBITS)
    Size   : 350 bytes


** Section #11 '.symtab' (SHT_SYMTAB)
    Size   : 5504 bytes (alignment 4)
    String table #12 '.strtab'
    Last local symbol no. 264


** Section #12 '.strtab' (SHT_STRTAB)
    Size   : 4240 bytes


** Section #13 '.note' (SHT_NOTE)
    Size   : 28 bytes (alignment 4)


** Section #14 '.comment' (SHT_PROGBITS)
    Size   : 1524 bytes


** Section #15 '.shstrtab' (SHT_STRTAB)
    Size   : 152 bytes


