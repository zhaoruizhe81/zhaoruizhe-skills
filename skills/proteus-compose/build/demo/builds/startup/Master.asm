
========================================================================

** ELF Header Information

    File Name: .\var4\startup\work\Master\MDK-ARM\Master\Master.axf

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

    Program header offset: 56448 (0x0000dc80)
    Section header offset: 56480 (0x0000dca0)

    Section header string table index: 15

========================================================================

** Program header #0 (PT_LOAD) [PF_X + PF_W + PF_R + PF_ARM_ENTRY]
    Size : 8792 bytes (7624 bytes in file)
    Virtual address: 0x08000000 (Alignment 4)


========================================================================

** Section #1 'ER_FLASH' (SHT_PROGBITS) [SHF_ALLOC + SHF_EXECINSTR]
    Size   : 7492 bytes (alignment 4)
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
        0x0800003c:    08001831    1...    DCD    134223921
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
        0x0800009c:    08000e95    ....    DCD    134221461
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
        0x080000d4:    080011a9    ....    DCD    134222249
        0x080000d8:    08001075    u...    DCD    134221941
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
        0x08000110:    00001c14    ....    DCD    7188
        0x08000114:    00001c34    4...    DCD    7220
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
        0x08000162:    f001f853    ..S.    BL       main ; 0x800120c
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
        0x08000204:    4800        .H      LDR      r0,[pc,#0] ; [0x8000208] = 0x200004b4
        0x08000206:    4770        pG      BX       lr
    $d
        0x08000208:    200004b4    ...     DCD    536872116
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
    i.append
    append
    .text
    __semihosting_library_function
        0x0800021a:    e002        ..      B        0x8000222 ; append + 8
        0x0800021c:    f8002b01    ...+    STRB     r2,[r0],#1
        0x08000220:    1c49        I.      ADDS     r1,r1,#1
        0x08000222:    780a        .x      LDRB     r2,[r1,#0]
        0x08000224:    2a00        .*      CMP      r2,#0
        0x08000226:    d1f9        ..      BNE      0x800021c ; append + 2
        0x08000228:    2100        .!      MOVS     r1,#0
        0x0800022a:    7001        .p      STRB     r1,[r0,#0]
        0x0800022c:    4770        pG      BX       lr
    i.bus_delay
    bus_delay
        0x0800022e:    bf00        ..      NOP      
        0x08000230:    bf00        ..      NOP      
        0x08000232:    bf00        ..      NOP      
        0x08000234:    bf00        ..      NOP      
        0x08000236:    bf00        ..      NOP      
        0x08000238:    bf00        ..      NOP      
        0x0800023a:    bf00        ..      NOP      
        0x0800023c:    bf00        ..      NOP      
        0x0800023e:    bf00        ..      NOP      
        0x08000240:    bf00        ..      NOP      
        0x08000242:    bf00        ..      NOP      
        0x08000244:    bf00        ..      NOP      
        0x08000246:    bf00        ..      NOP      
        0x08000248:    bf00        ..      NOP      
        0x0800024a:    bf00        ..      NOP      
        0x0800024c:    bf00        ..      NOP      
        0x0800024e:    bf00        ..      NOP      
        0x08000250:    bf00        ..      NOP      
        0x08000252:    bf00        ..      NOP      
        0x08000254:    bf00        ..      NOP      
        0x08000256:    bf00        ..      NOP      
        0x08000258:    bf00        ..      NOP      
        0x0800025a:    bf00        ..      NOP      
        0x0800025c:    bf00        ..      NOP      
        0x0800025e:    bf00        ..      NOP      
        0x08000260:    bf00        ..      NOP      
        0x08000262:    bf00        ..      NOP      
        0x08000264:    bf00        ..      NOP      
        0x08000266:    bf00        ..      NOP      
        0x08000268:    bf00        ..      NOP      
        0x0800026a:    bf00        ..      NOP      
        0x0800026c:    bf00        ..      NOP      
        0x0800026e:    bf00        ..      NOP      
        0x08000270:    bf00        ..      NOP      
        0x08000272:    bf00        ..      NOP      
        0x08000274:    bf00        ..      NOP      
        0x08000276:    bf00        ..      NOP      
        0x08000278:    bf00        ..      NOP      
        0x0800027a:    bf00        ..      NOP      
        0x0800027c:    bf00        ..      NOP      
        0x0800027e:    bf00        ..      NOP      
        0x08000280:    bf00        ..      NOP      
        0x08000282:    bf00        ..      NOP      
        0x08000284:    bf00        ..      NOP      
        0x08000286:    bf00        ..      NOP      
        0x08000288:    bf00        ..      NOP      
        0x0800028a:    bf00        ..      NOP      
        0x0800028c:    bf00        ..      NOP      
        0x0800028e:    4770        pG      BX       lr
    i.control
    control
        0x08000290:    e92d5fff    -.._    PUSH     {r0-r12,lr}
        0x08000294:    4604        .F      MOV      r4,r0
        0x08000296:    f1000524    ..$.    ADD      r5,r0,#0x24
        0x0800029a:    48e2        .H      LDR      r0,[pc,#904] ; [0x8000624] = 0x2000012c
        0x0800029c:    4617        .F      MOV      r7,r2
        0x0800029e:    460e        .F      MOV      r6,r1
        0x080002a0:    6941        Ai      LDR      r1,[r0,#0x14]
        0x080002a2:    6862        bh      LDR      r2,[r4,#4]
        0x080002a4:    4291        .B      CMP      r1,r2
        0x080002a6:    d001        ..      BEQ      0x80002ac ; control + 28
        0x080002a8:    2101        .!      MOVS     r1,#1
        0x080002aa:    e000        ..      B        0x80002ae ; control + 30
        0x080002ac:    2100        .!      MOVS     r1,#0
        0x080002ae:    9101        ..      STR      r1,[sp,#4]
        0x080002b0:    2100        .!      MOVS     r1,#0
        0x080002b2:    4688        .F      MOV      r8,r1
        0x080002b4:    9100        ..      STR      r1,[sp,#0]
        0x080002b6:    6921        !i      LDR      r1,[r4,#0x10]
        0x080002b8:    b119        ..      CBZ      r1,0x80002c2 ; control + 50
        0x080002ba:    6961        ai      LDR      r1,[r4,#0x14]
        0x080002bc:    b109        ..      CBZ      r1,0x80002c2 ; control + 50
        0x080002be:    2101        .!      MOVS     r1,#1
        0x080002c0:    e000        ..      B        0x80002c4 ; control + 52
        0x080002c2:    2100        .!      MOVS     r1,#0
        0x080002c4:    9103        ..      STR      r1,[sp,#0xc]
        0x080002c6:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x080002c8:    291e        .)      CMP      r1,#0x1e
        0x080002ca:    db01        ..      BLT      0x80002d0 ; control + 64
        0x080002cc:    2101        .!      MOVS     r1,#1
        0x080002ce:    e000        ..      B        0x80002d2 ; control + 66
        0x080002d0:    2100        .!      MOVS     r1,#0
        0x080002d2:    468b        .F      MOV      r11,r1
        0x080002d4:    6a21        !j      LDR      r1,[r4,#0x20]
        0x080002d6:    b121        !.      CBZ      r1,0x80002e2 ; control + 82
        0x080002d8:    692a        *i      LDR      r2,[r5,#0x10]
        0x080002da:    b112        ..      CBZ      r2,0x80002e2 ; control + 82
        0x080002dc:    f8d02080    ...     LDR      r2,[r0,#0x80]
        0x080002e0:    b3b2        ..      CBZ      r2,0x8000350 ; control + 192
        0x080002e2:    2200        ."      MOVS     r2,#0
        0x080002e4:    9202        ..      STR      r2,[sp,#8]
        0x080002e6:    b111        ..      CBZ      r1,0x80002ee ; control + 94
        0x080002e8:    6929        )i      LDR      r1,[r5,#0x10]
        0x080002ea:    f8c01080    ....    STR      r1,[r0,#0x80]
        0x080002ee:    f04f0a00    O...    MOV      r10,#0
        0x080002f2:    f8c6a028    ..(.    STR      r10,[r6,#0x28]
        0x080002f6:    6a21        !j      LDR      r1,[r4,#0x20]
        0x080002f8:    b109        ..      CBZ      r1,0x80002fe ; control + 110
        0x080002fa:    2101        .!      MOVS     r1,#1
        0x080002fc:    60c1        .`      STR      r1,[r0,#0xc]
        0x080002fe:    f1bb0f00    ....    CMP      r11,#0
        0x08000302:    d001        ..      BEQ      0x8000308 ; control + 120
        0x08000304:    f8c0a00c    ....    STR      r10,[r0,#0xc]
        0x08000308:    6c82        .l      LDR      r2,[r0,#0x48]
        0x0800030a:    4681        .F      MOV      r9,r0
        0x0800030c:    eb000082    ....    ADD      r0,r0,r2,LSL #2
        0x08000310:    6861        ah      LDR      r1,[r4,#4]
        0x08000312:    6a00        .j      LDR      r0,[r0,#0x20]
        0x08000314:    1a08        ..      SUBS     r0,r1,r0
        0x08000316:    f2401147    @.G.    MOV      r1,#0x147
        0x0800031a:    f000f998    ....    BL       dc_bound ; 0x800064e
        0x0800031e:    2164        d!      MOVS     r1,#0x64
        0x08000320:    4348        HC      MULS     r0,r1,r0
        0x08000322:    f8c9004c    ..L.    STR      r0,[r9,#0x4c]
        0x08000326:    6860        `h      LDR      r0,[r4,#4]
        0x08000328:    f8c90014    ....    STR      r0,[r9,#0x14]
        0x0800032c:    f8d92048    ..H     LDR      r2,[r9,#0x48]
        0x08000330:    eb090182    ....    ADD      r1,r9,r2,LSL #2
        0x08000334:    6208        .b      STR      r0,[r1,#0x20]
        0x08000336:    f8d90048    ..H.    LDR      r0,[r9,#0x48]
        0x0800033a:    210a        .!      MOVS     r1,#0xa
        0x0800033c:    1c40        @.      ADDS     r0,r0,#1
        0x0800033e:    fb90f2f1    ....    SDIV     r2,r0,r1
        0x08000342:    fb010112    ....    MLS      r1,r1,r2,r0
        0x08000346:    f8c91048    ..H.    STR      r1,[r9,#0x48]
        0x0800034a:    9801        ..      LDR      r0,[sp,#4]
        0x0800034c:    b938        8.      CBNZ     r0,0x800035e ; control + 206
        0x0800034e:    e002        ..      B        0x8000356 ; control + 198
        0x08000350:    e7ff        ..      B        0x8000352 ; control + 194
        0x08000352:    2201        ."      MOVS     r2,#1
        0x08000354:    e7c6        ..      B        0x80002e4 ; control + 84
        0x08000356:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x0800035a:    4649        IF      MOV      r1,r9
        0x0800035c:    b110        ..      CBZ      r0,0x8000364 ; control + 212
        0x0800035e:    f8c9a010    ....    STR      r10,[r9,#0x10]
        0x08000362:    e005        ..      B        0x8000370 ; control + 224
        0x08000364:    6908        .i      LDR      r0,[r1,#0x10]
        0x08000366:    281e        .(      CMP      r0,#0x1e
        0x08000368:    da02        ..      BGE      0x8000370 ; control + 224
        0x0800036a:    1c40        @.      ADDS     r0,r0,#1
        0x0800036c:    f8c90010    ....    STR      r0,[r9,#0x10]
        0x08000370:    68e0        .h      LDR      r0,[r4,#0xc]
        0x08000372:    b108        ..      CBZ      r0,0x8000378 ; control + 232
        0x08000374:    2001        .       MOVS     r0,#1
        0x08000376:    e071        q.      B        0x800045c ; control + 460
        0x08000378:    f1bb0f00    ....    CMP      r11,#0
        0x0800037c:    d001        ..      BEQ      0x8000382 ; control + 242
        0x0800037e:    2003        .       MOVS     r0,#3
        0x08000380:    e06c        l.      B        0x800045c ; control + 460
        0x08000382:    9803        ..      LDR      r0,[sp,#0xc]
        0x08000384:    b108        ..      CBZ      r0,0x800038a ; control + 250
        0x08000386:    2005        .       MOVS     r0,#5
        0x08000388:    e068        h.      B        0x800045c ; control + 460
        0x0800038a:    b127        '.      CBZ      r7,0x8000396 ; control + 262
        0x0800038c:    7838        8x      LDRB     r0,[r7,#0]
        0x0800038e:    2858        X(      CMP      r0,#0x58
        0x08000390:    d101        ..      BNE      0x8000396 ; control + 262
        0x08000392:    7878        xx      LDRB     r0,[r7,#1]
        0x08000394:    b140        @.      CBZ      r0,0x80003a8 ; control + 280
        0x08000396:    f8d90004    ....    LDR      r0,[r9,#4]
        0x0800039a:    2806        .(      CMP      r0,#6
        0x0800039c:    d006        ..      BEQ      0x80003ac ; control + 284
        0x0800039e:    2807        .(      CMP      r0,#7
        0x080003a0:    d004        ..      BEQ      0x80003ac ; control + 284
        0x080003a2:    69a1        .i      LDR      r1,[r4,#0x18]
        0x080003a4:    bbf1        ..      CBNZ     r1,0x8000424 ; control + 404
        0x080003a6:    e04e        N.      B        0x8000446 ; control + 438
        0x080003a8:    2009        .       MOVS     r0,#9
        0x080003aa:    e057        W.      B        0x800045c ; control + 460
        0x080003ac:    68a0        .h      LDR      r0,[r4,#8]
        0x080003ae:    b970        p.      CBNZ     r0,0x80003ce ; control + 318
        0x080003b0:    f000fcf4    ....    BL       dc_still ; 0x8000d9c
        0x080003b4:    b158        X.      CBZ      r0,0x80003ce ; control + 318
        0x080003b6:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x080003ba:    b141        A.      CBZ      r1,0x80003ce ; control + 318
        0x080003bc:    f8d90050    ..P.    LDR      r0,[r9,#0x50]
        0x080003c0:    b108        ..      CBZ      r0,0x80003c6 ; control + 310
        0x080003c2:    6920         i      LDR      r0,[r4,#0x10]
        0x080003c4:    e000        ..      B        0x80003c8 ; control + 312
        0x080003c6:    6960        `i      LDR      r0,[r4,#0x14]
        0x080003c8:    b108        ..      CBZ      r0,0x80003ce ; control + 318
        0x080003ca:    2001        .       MOVS     r0,#1
        0x080003cc:    e000        ..      B        0x80003d0 ; control + 320
        0x080003ce:    2000        .       MOVS     r0,#0
        0x080003d0:    ea5f0800    _...    MOVS     r8,r0
        0x080003d4:    f04f0106    O...    MOV      r1,#6
        0x080003d8:    d008        ..      BEQ      0x80003ec ; control + 348
        0x080003da:    f8950020    .. .    LDRB     r0,[r5,#0x20]
        0x080003de:    0600        ..      LSLS     r0,r0,#24
        0x080003e0:    d50d        ..      BPL      0x80003fe ; control + 366
        0x080003e2:    b17f        ..      CBZ      r7,0x8000404 ; control + 372
        0x080003e4:    7838        8x      LDRB     r0,[r7,#0]
        0x080003e6:    2855        U(      CMP      r0,#0x55
        0x080003e8:    d003        ..      BEQ      0x80003f2 ; control + 354
        0x080003ea:    e00b        ..      B        0x8000404 ; control + 372
        0x080003ec:    f8c91004    ....    STR      r1,[r9,#4]
        0x080003f0:    e0b4        ..      B        0x800055c ; control + 716
        0x080003f2:    7878        xx      LDRB     r0,[r7,#1]
        0x080003f4:    b930        0.      CBNZ     r0,0x8000404 ; control + 372
        0x080003f6:    2107        .!      MOVS     r1,#7
        0x080003f8:    f8c91004    ....    STR      r1,[r9,#4]
        0x080003fc:    e006        ..      B        0x800040c ; control + 380
        0x080003fe:    68a8        .h      LDR      r0,[r5,#8]
        0x08000400:    2806        .(      CMP      r0,#6
        0x08000402:    d0f3        ..      BEQ      0x80003ec ; control + 348
        0x08000404:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000408:    2807        .(      CMP      r0,#7
        0x0800040a:    d14e        N.      BNE      0x80004aa ; control + 538
        0x0800040c:    68a8        .h      LDR      r0,[r5,#8]
        0x0800040e:    2807        .(      CMP      r0,#7
        0x08000410:    d004        ..      BEQ      0x800041c ; control + 396
        0x08000412:    2800        .(      CMP      r0,#0
        0x08000414:    d149        I.      BNE      0x80004aa ; control + 538
        0x08000416:    68e8        .h      LDR      r0,[r5,#0xc]
        0x08000418:    2800        .(      CMP      r0,#0
        0x0800041a:    d146        F.      BNE      0x80004aa ; control + 538
        0x0800041c:    2001        .       MOVS     r0,#1
        0x0800041e:    9000        ..      STR      r0,[sp,#0]
        0x08000420:    6a20         j      LDR      r0,[r4,#0x20]
        0x08000422:    e000        ..      B        0x8000426 ; control + 406
        0x08000424:    e019        ..      B        0x800045a ; control + 458
        0x08000426:    2800        .(      CMP      r0,#0
        0x08000428:    d03f        ?.      BEQ      0x80004aa ; control + 538
        0x0800042a:    69a0        .i      LDR      r0,[r4,#0x18]
        0x0800042c:    bbe8        ..      CBNZ     r0,0x80004aa ; control + 538
        0x0800042e:    f8c9a004    ....    STR      r10,[r9,#4]
        0x08000432:    f8c9a05c    ..\.    STR      r10,[r9,#0x5c]
        0x08000436:    2008        .       MOVS     r0,#8
        0x08000438:    f8c9a008    ....    STR      r10,[r9,#8]
        0x0800043c:    f04f0800    O...    MOV      r8,#0
        0x08000440:    f8c90058    ..X.    STR      r0,[r9,#0x58]
        0x08000444:    e08a        ..      B        0x800055c ; control + 716
        0x08000446:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x0800044a:    b371        q.      CBZ      r1,0x80004aa ; control + 538
        0x0800044c:    68a9        .h      LDR      r1,[r5,#8]
        0x0800044e:    2906        .)      CMP      r1,#6
        0x08000450:    d003        ..      BEQ      0x800045a ; control + 458
        0x08000452:    2907        .)      CMP      r1,#7
        0x08000454:    d005        ..      BEQ      0x8000462 ; control + 466
        0x08000456:    68e8        .h      LDR      r0,[r5,#0xc]
        0x08000458:    b130        0.      CBZ      r0,0x8000468 ; control + 472
        0x0800045a:    2002        .       MOVS     r0,#2
        0x0800045c:    f000f9ec    ....    BL       dc_lock ; 0x8000838
        0x08000460:    e07c        |.      B        0x800055c ; control + 716
        0x08000462:    2800        .(      CMP      r0,#0
        0x08000464:    d1f9        ..      BNE      0x800045a ; control + 458
        0x08000466:    e079        y.      B        0x800055c ; control + 716
        0x08000468:    b12f        /.      CBZ      r7,0x8000476 ; control + 486
        0x0800046a:    7838        8x      LDRB     r0,[r7,#0]
        0x0800046c:    b118        ..      CBZ      r0,0x8000476 ; control + 486
        0x0800046e:    4639        9F      MOV      r1,r7
        0x08000470:    4620         F      MOV      r0,r4
        0x08000472:    f000f8f3    ....    BL       dc_command ; 0x800065c
        0x08000476:    f8d90000    ....    LDR      r0,[r9,#0]
        0x0800047a:    b9c8        ..      CBNZ     r0,0x80004b0 ; control + 544
        0x0800047c:    9802        ..      LDR      r0,[sp,#8]
        0x0800047e:    b1b8        ..      CBZ      r0,0x80004b0 ; control + 544
        0x08000480:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000484:    2804        .(      CMP      r0,#4
        0x08000486:    d113        ..      BNE      0x80004b0 ; control + 544
        0x08000488:    68a8        .h      LDR      r0,[r5,#8]
        0x0800048a:    2804        .(      CMP      r0,#4
        0x0800048c:    d110        ..      BNE      0x80004b0 ; control + 544
        0x0800048e:    68e8        .h      LDR      r0,[r5,#0xc]
        0x08000490:    b970        p.      CBNZ     r0,0x80004b0 ; control + 544
        0x08000492:    4620         F      MOV      r0,r4
        0x08000494:    f000f8ce    ....    BL       dc_both_still ; 0x8000634
        0x08000498:    b150        P.      CBZ      r0,0x80004b0 ; control + 544
        0x0800049a:    b127        '.      CBZ      r7,0x80004a6 ; control + 534
        0x0800049c:    7838        8x      LDRB     r0,[r7,#0]
        0x0800049e:    284f        O(      CMP      r0,#0x4f
        0x080004a0:    d101        ..      BNE      0x80004a6 ; control + 534
        0x080004a2:    7878        xx      LDRB     r0,[r7,#1]
        0x080004a4:    b120         .      CBZ      r0,0x80004b0 ; control + 544
        0x080004a6:    2001        .       MOVS     r0,#1
        0x080004a8:    e000        ..      B        0x80004ac ; control + 540
        0x080004aa:    e057        W.      B        0x800055c ; control + 716
        0x080004ac:    f000fb96    ....    BL       dc_request_grip ; 0x8000bdc
        0x080004b0:    f8d90078    ..x.    LDR      r0,[r9,#0x78]
        0x080004b4:    464f        OF      MOV      r7,r9
        0x080004b6:    b188        ..      CBZ      r0,0x80004dc ; control + 588
        0x080004b8:    6878        xh      LDR      r0,[r7,#4]
        0x080004ba:    b978        x.      CBNZ     r0,0x80004dc ; control + 588
        0x080004bc:    68a8        .h      LDR      r0,[r5,#8]
        0x080004be:    b968        h.      CBNZ     r0,0x80004dc ; control + 588
        0x080004c0:    4620         F      MOV      r0,r4
        0x080004c2:    f000facd    ....    BL       dc_open ; 0x8000a60
        0x080004c6:    b148        H.      CBZ      r0,0x80004dc ; control + 588
        0x080004c8:    4620         F      MOV      r0,r4
        0x080004ca:    f000f8b3    ....    BL       dc_both_still ; 0x8000634
        0x080004ce:    b128        (.      CBZ      r0,0x80004dc ; control + 588
        0x080004d0:    f8c7a078    ..x.    STR      r10,[r7,#0x78]
        0x080004d4:    2102        .!      MOVS     r1,#2
        0x080004d6:    f8c7a01c    ....    STR      r10,[r7,#0x1c]
        0x080004da:    6079        y`      STR      r1,[r7,#4]
        0x080004dc:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x080004de:    b338        8.      CBZ      r0,0x8000530 ; control + 672
        0x080004e0:    6878        xh      LDR      r0,[r7,#4]
        0x080004e2:    2804        .(      CMP      r0,#4
        0x080004e4:    d124        $.      BNE      0x8000530 ; control + 672
        0x080004e6:    68a8        .h      LDR      r0,[r5,#8]
        0x080004e8:    2804        .(      CMP      r0,#4
        0x080004ea:    d121        !.      BNE      0x8000530 ; control + 672
        0x080004ec:    4620         F      MOV      r0,r4
        0x080004ee:    f000f8a1    ....    BL       dc_both_still ; 0x8000634
        0x080004f2:    b1e8        ..      CBZ      r0,0x8000530 ; control + 672
        0x080004f4:    2001        .       MOVS     r0,#1
        0x080004f6:    f000fb71    ..q.    BL       dc_request_grip ; 0x8000bdc
        0x080004fa:    4620         F      MOV      r0,r4
        0x080004fc:    f000f988    ....    BL       dc_gripped ; 0x8000810
        0x08000500:    b1b0        ..      CBZ      r0,0x8000530 ; control + 672
        0x08000502:    4949        II      LDR      r1,[pc,#292] ; [0x8000628] = 0x8001c10
        0x08000504:    4847        GH      LDR      r0,[pc,#284] ; [0x8000624] = 0x2000012c
        0x08000506:    e9d12300    ...#    LDRD     r2,r3,[r1,#0]
        0x0800050a:    3058        X0      ADDS     r0,r0,#0x58
        0x0800050c:    e9c0230b    ...#    STRD     r2,r3,[r0,#0x2c]
        0x08000510:    e9d12302    ...#    LDRD     r2,r3,[r1,#8]
        0x08000514:    e9c0230d    ...#    STRD     r2,r3,[r0,#0x34]
        0x08000518:    e9d12104    ...!    LDRD     r2,r1,[r1,#0x10]
        0x0800051c:    e9c0210f    ...!    STRD     r2,r1,[r0,#0x3c]
        0x08000520:    6db8        .m      LDR      r0,[r7,#0x58]
        0x08000522:    2103        .!      MOVS     r1,#3
        0x08000524:    f0400018    @...    ORR      r0,r0,#0x18
        0x08000528:    65b8        .e      STR      r0,[r7,#0x58]
        0x0800052a:    4620         F      MOV      r0,r4
        0x0800052c:    f000fb62    ..b.    BL       dc_start_path ; 0x8000bf4
        0x08000530:    6d39        9m      LDR      r1,[r7,#0x50]
        0x08000532:    b109        ..      CBZ      r1,0x8000538 ; control + 680
        0x08000534:    6920         i      LDR      r0,[r4,#0x10]
        0x08000536:    e000        ..      B        0x800053a ; control + 682
        0x08000538:    6960        `i      LDR      r0,[r4,#0x14]
        0x0800053a:    b110        ..      CBZ      r0,0x8000542 ; control + 690
        0x0800053c:    f8c7a054    ..T.    STR      r10,[r7,#0x54]
        0x08000540:    e008        ..      B        0x8000554 ; control + 708
        0x08000542:    6d78        xm      LDR      r0,[r7,#0x54]
        0x08000544:    b118        ..      CBZ      r0,0x800054e ; control + 702
        0x08000546:    1e40        @.      SUBS     r0,r0,#1
        0x08000548:    6578        xe      STR      r0,[r7,#0x54]
        0x0800054a:    f43faf1c    ?...    BEQ      0x8000386 ; control + 246
        0x0800054e:    b109        ..      CBZ      r1,0x8000554 ; control + 708
        0x08000550:    2800        .(      CMP      r0,#0
        0x08000552:    d0fa        ..      BEQ      0x800054a ; control + 698
        0x08000554:    4631        1F      MOV      r1,r6
        0x08000556:    4620         F      MOV      r0,r4
        0x08000558:    f000fb5e    ..^.    BL       dc_step ; 0x8000c18
        0x0800055c:    9801        ..      LDR      r0,[sp,#4]
        0x0800055e:    b9e0        ..      CBNZ     r0,0x800059a ; control + 778
        0x08000560:    464d        MF      MOV      r5,r9
        0x08000562:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x08000566:    f000f861    ..a.    BL       dc_abs ; 0x800062c
        0x0800056a:    2864        d(      CMP      r0,#0x64
        0x0800056c:    db15        ..      BLT      0x800059a ; control + 778
        0x0800056e:    6868        hh      LDR      r0,[r5,#4]
        0x08000570:    2802        .(      CMP      r0,#2
        0x08000572:    d012        ..      BEQ      0x800059a ; control + 778
        0x08000574:    6ee8        .n      LDR      r0,[r5,#0x6c]
        0x08000576:    1c40        @.      ADDS     r0,r0,#1
        0x08000578:    66e8        .f      STR      r0,[r5,#0x6c]
        0x0800057a:    286e        n(      CMP      r0,#0x6e
        0x0800057c:    db02        ..      BLT      0x8000584 ; control + 756
        0x0800057e:    2006        .       MOVS     r0,#6
        0x08000580:    f000f95a    ..Z.    BL       dc_lock ; 0x8000838
        0x08000584:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x08000588:    6270        pb      STR      r0,[r6,#0x24]
        0x0800058a:    f8d90004    ....    LDR      r0,[r9,#4]
        0x0800058e:    464d        MF      MOV      r5,r9
        0x08000590:    2806        .(      CMP      r0,#6
        0x08000592:    d00d        ..      BEQ      0x80005b0 ; control + 800
        0x08000594:    2807        .(      CMP      r0,#7
        0x08000596:    d003        ..      BEQ      0x80005a0 ; control + 784
        0x08000598:    e004        ..      B        0x80005a4 ; control + 788
        0x0800059a:    f8c9a06c    ..l.    STR      r10,[r9,#0x6c]
        0x0800059e:    e7f1        ..      B        0x8000584 ; control + 756
        0x080005a0:    9800        ..      LDR      r0,[sp,#0]
        0x080005a2:    b128        (.      CBZ      r0,0x80005b0 ; control + 800
        0x080005a4:    2000        .       MOVS     r0,#0
        0x080005a6:    62f0        .b      STR      r0,[r6,#0x2c]
        0x080005a8:    6ab0        .j      LDR      r0,[r6,#0x28]
        0x080005aa:    b118        ..      CBZ      r0,0x80005b4 ; control + 804
        0x080005ac:    2000        .       MOVS     r0,#0
        0x080005ae:    e002        ..      B        0x80005b6 ; control + 806
        0x080005b0:    2001        .       MOVS     r0,#1
        0x080005b2:    e7f8        ..      B        0x80005a6 ; control + 790
        0x080005b4:    6860        `h      LDR      r0,[r4,#4]
        0x080005b6:    6030        0`      STR      r0,[r6,#0]
        0x080005b8:    6ce8        .l      LDR      r0,[r5,#0x4c]
        0x080005ba:    6070        p`      STR      r0,[r6,#4]
        0x080005bc:    6868        hh      LDR      r0,[r5,#4]
        0x080005be:    60b0        .`      STR      r0,[r6,#8]
        0x080005c0:    68a8        .h      LDR      r0,[r5,#8]
        0x080005c2:    60f0        .`      STR      r0,[r6,#0xc]
        0x080005c4:    6e28        (n      LDR      r0,[r5,#0x60]
        0x080005c6:    61b0        .a      STR      r0,[r6,#0x18]
        0x080005c8:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x080005ca:    61f0        .a      STR      r0,[r6,#0x1c]
        0x080005cc:    6d28        (m      LDR      r0,[r5,#0x50]
        0x080005ce:    6130        0a      STR      r0,[r6,#0x10]
        0x080005d0:    6e68        hn      LDR      r0,[r5,#0x64]
        0x080005d2:    6170        pa      STR      r0,[r6,#0x14]
        0x080005d4:    f000fbe2    ....    BL       dc_still ; 0x8000d9c
        0x080005d8:    b108        ..      CBZ      r0,0x80005de ; control + 846
        0x080005da:    2120         !      MOVS     r1,#0x20
        0x080005dc:    e000        ..      B        0x80005e0 ; control + 848
        0x080005de:    2100        .!      MOVS     r1,#0
        0x080005e0:    6960        `i      LDR      r0,[r4,#0x14]
        0x080005e2:    b100        ..      CBZ      r0,0x80005e6 ; control + 854
        0x080005e4:    2004        .       MOVS     r0,#4
        0x080005e6:    4301        .C      ORRS     r1,r1,r0
        0x080005e8:    6daa        .m      LDR      r2,[r5,#0x58]
        0x080005ea:    6920         i      LDR      r0,[r4,#0x10]
        0x080005ec:    b100        ..      CBZ      r0,0x80005f0 ; control + 864
        0x080005ee:    2002        .       MOVS     r0,#2
        0x080005f0:    4302        .C      ORRS     r2,r2,r0
        0x080005f2:    6ea8        .n      LDR      r0,[r5,#0x68]
        0x080005f4:    4311        .C      ORRS     r1,r1,r2
        0x080005f6:    b100        ..      CBZ      r0,0x80005fa ; control + 874
        0x080005f8:    2040        @       MOVS     r0,#0x40
        0x080005fa:    4301        .C      ORRS     r1,r1,r0
        0x080005fc:    ea5f0008    _...    MOVS     r0,r8
        0x08000600:    d000        ..      BEQ      0x8000604 ; control + 884
        0x08000602:    2080        .       MOVS     r0,#0x80
        0x08000604:    4301        .C      ORRS     r1,r1,r0
        0x08000606:    6868        hh      LDR      r0,[r5,#4]
        0x08000608:    2803        .(      CMP      r0,#3
        0x0800060a:    d008        ..      BEQ      0x800061e ; control + 910
        0x0800060c:    2804        .(      CMP      r0,#4
        0x0800060e:    d006        ..      BEQ      0x800061e ; control + 910
        0x08000610:    2805        .(      CMP      r0,#5
        0x08000612:    d004        ..      BEQ      0x800061e ; control + 910
        0x08000614:    2000        .       MOVS     r0,#0
        0x08000616:    4301        .C      ORRS     r1,r1,r0
        0x08000618:    6231        1b      STR      r1,[r6,#0x20]
        0x0800061a:    e8bd9fff    ....    POP      {r0-r12,pc}
        0x0800061e:    2001        .       MOVS     r0,#1
        0x08000620:    e7f9        ..      B        0x8000616 ; control + 902
    $d
        0x08000622:    0000        ..      DCW    0
        0x08000624:    2000012c    ,..     DCD    536871212
        0x08000628:    08001c10    ....    DCD    134224912
    $t
    i.dc_abs
    dc_abs
        0x0800062c:    2800        .(      CMP      r0,#0
        0x0800062e:    da00        ..      BGE      0x8000632 ; dc_abs + 6
        0x08000630:    4240        @B      RSBS     r0,r0,#0
        0x08000632:    4770        pG      BX       lr
    i.dc_both_still
    dc_both_still
        0x08000634:    b510        ..      PUSH     {r4,lr}
        0x08000636:    4604        .F      MOV      r4,r0
        0x08000638:    f000fbb0    ....    BL       dc_still ; 0x8000d9c
        0x0800063c:    b128        (.      CBZ      r0,0x800064a ; dc_both_still + 22
        0x0800063e:    f8940044    ..D.    LDRB     r0,[r4,#0x44]
        0x08000642:    0680        ..      LSLS     r0,r0,#26
        0x08000644:    d501        ..      BPL      0x800064a ; dc_both_still + 22
        0x08000646:    2001        .       MOVS     r0,#1
        0x08000648:    bd10        ..      POP      {r4,pc}
        0x0800064a:    2000        .       MOVS     r0,#0
        0x0800064c:    bd10        ..      POP      {r4,pc}
    i.dc_bound
    dc_bound
        0x0800064e:    4288        .B      CMP      r0,r1
        0x08000650:    dc02        ..      BGT      0x8000658 ; dc_bound + 10
        0x08000652:    4249        IB      RSBS     r1,r1,#0
        0x08000654:    4288        .B      CMP      r0,r1
        0x08000656:    da00        ..      BGE      0x800065a ; dc_bound + 12
        0x08000658:    4608        .F      MOV      r0,r1
        0x0800065a:    4770        pG      BX       lr
    i.dc_command
    dc_command
        0x0800065c:    e92d43f3    -..C    PUSH     {r0,r1,r4-r9,lr}
        0x08000660:    4d6a        jM      LDR      r5,[pc,#424] ; [0x800080c] = 0x2000012c
        0x08000662:    4606        .F      MOV      r6,r0
        0x08000664:    b081        ..      SUB      sp,sp,#4
        0x08000666:    6868        hh      LDR      r0,[r5,#4]
        0x08000668:    2804        .(      CMP      r0,#4
        0x0800066a:    d102        ..      BNE      0x8000672 ; dc_command + 22
        0x0800066c:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x0800066e:    2804        .(      CMP      r0,#4
        0x08000670:    d012        ..      BEQ      0x8000698 ; dc_command + 60
        0x08000672:    2700        .'      MOVS     r7,#0
        0x08000674:    4630        0F      MOV      r0,r6
        0x08000676:    f7ffffdd    ....    BL       dc_both_still ; 0x8000634
        0x0800067a:    4680        .F      MOV      r8,r0
        0x0800067c:    9802        ..      LDR      r0,[sp,#8]
        0x0800067e:    f04f0900    O...    MOV      r9,#0
        0x08000682:    f8104b01    ...K    LDRB     r4,[r0],#1
        0x08000686:    9002        ..      STR      r0,[sp,#8]
        0x08000688:    2c4a        J,      CMP      r4,#0x4a
        0x0800068a:    d007        ..      BEQ      0x800069c ; dc_command + 64
        0x0800068c:    2101        .!      MOVS     r1,#1
        0x0800068e:    2c48        H,      CMP      r4,#0x48
        0x08000690:    d02b        +.      BEQ      0x80006ea ; dc_command + 142
        0x08000692:    2c47        G,      CMP      r4,#0x47
        0x08000694:    d031        1.      BEQ      0x80006fa ; dc_command + 158
        0x08000696:    e046        F.      B        0x8000726 ; dc_command + 202
        0x08000698:    2701        .'      MOVS     r7,#1
        0x0800069a:    e7eb        ..      B        0x8000674 ; dc_command + 24
        0x0800069c:    6828        (h      LDR      r0,[r5,#0]
        0x0800069e:    b3a8        ..      CBZ      r0,0x800070c ; dc_command + 176
        0x080006a0:    6868        hh      LDR      r0,[r5,#4]
        0x080006a2:    b108        ..      CBZ      r0,0x80006a8 ; dc_command + 76
        0x080006a4:    2801        .(      CMP      r0,#1
        0x080006a6:    d13e        >.      BNE      0x8000726 ; dc_command + 202
        0x080006a8:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x080006aa:    b108        ..      CBZ      r0,0x80006b0 ; dc_command + 84
        0x080006ac:    2801        .(      CMP      r0,#1
        0x080006ae:    d13a        :.      BNE      0x8000726 ; dc_command + 202
        0x080006b0:    4630        0F      MOV      r0,r6
        0x080006b2:    f000f9d5    ....    BL       dc_open ; 0x8000a60
        0x080006b6:    b348        H.      CBZ      r0,0x800070c ; dc_command + 176
        0x080006b8:    4669        iF      MOV      r1,sp
        0x080006ba:    a802        ..      ADD      r0,sp,#8
        0x080006bc:    f000f9a8    ....    BL       dc_number ; 0x8000a10
        0x080006c0:    b320         .      CBZ      r0,0x800070c ; dc_command + 176
        0x080006c2:    9802        ..      LDR      r0,[sp,#8]
        0x080006c4:    7800        .x      LDRB     r0,[r0,#0]
        0x080006c6:    bb08        ..      CBNZ     r0,0x800070c ; dc_command + 176
        0x080006c8:    9800        ..      LDR      r0,[sp,#0]
        0x080006ca:    f7ffffaf    ....    BL       dc_abs ; 0x800062c
        0x080006ce:    f5b07f61    ..a.    CMP      r0,#0x384
        0x080006d2:    dc28        (.      BGT      0x8000726 ; dc_command + 202
        0x080006d4:    6868        hh      LDR      r0,[r5,#4]
        0x080006d6:    b908        ..      CBNZ     r0,0x80006dc ; dc_command + 128
        0x080006d8:    f8c5901c    ....    STR      r9,[r5,#0x1c]
        0x080006dc:    9800        ..      LDR      r0,[sp,#0]
        0x080006de:    61a8        .a      STR      r0,[r5,#0x18]
        0x080006e0:    b100        ..      CBZ      r0,0x80006e4 ; dc_command + 136
        0x080006e2:    2001        .       MOVS     r0,#1
        0x080006e4:    6068        h`      STR      r0,[r5,#4]
        0x080006e6:    e8bd83fe    ....    POP      {r1-r9,pc}
        0x080006ea:    7800        .x      LDRB     r0,[r0,#0]
        0x080006ec:    b970        p.      CBNZ     r0,0x800070c ; dc_command + 176
        0x080006ee:    6828        (h      LDR      r0,[r5,#0]
        0x080006f0:    b160        `.      CBZ      r0,0x800070c ; dc_command + 176
        0x080006f2:    6868        hh      LDR      r0,[r5,#4]
        0x080006f4:    b950        P.      CBNZ     r0,0x800070c ; dc_command + 176
        0x080006f6:    67a9        .g      STR      r1,[r5,#0x78]
        0x080006f8:    e7f5        ..      B        0x80006e6 ; dc_command + 138
        0x080006fa:    7800        .x      LDRB     r0,[r0,#0]
        0x080006fc:    b930        0.      CBNZ     r0,0x800070c ; dc_command + 176
        0x080006fe:    6828        (h      LDR      r0,[r5,#0]
        0x08000700:    b120         .      CBZ      r0,0x800070c ; dc_command + 176
        0x08000702:    6fe8        .o      LDR      r0,[r5,#0x7c]
        0x08000704:    b118        ..      CBZ      r0,0x800070e ; dc_command + 178
        0x08000706:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x0800070a:    e7ec        ..      B        0x80006e6 ; dc_command + 138
        0x0800070c:    e00b        ..      B        0x8000726 ; dc_command + 202
        0x0800070e:    6868        hh      LDR      r0,[r5,#4]
        0x08000710:    b128        (.      CBZ      r0,0x800071e ; dc_command + 194
        0x08000712:    2802        .(      CMP      r0,#2
        0x08000714:    d003        ..      BEQ      0x800071e ; dc_command + 194
        0x08000716:    2803        .(      CMP      r0,#3
        0x08000718:    d001        ..      BEQ      0x800071e ; dc_command + 194
        0x0800071a:    2804        .(      CMP      r0,#4
        0x0800071c:    d1e3        ..      BNE      0x80006e6 ; dc_command + 138
        0x0800071e:    67e9        .g      STR      r1,[r5,#0x7c]
        0x08000720:    2800        .(      CMP      r0,#0
        0x08000722:    d0e8        ..      BEQ      0x80006f6 ; dc_command + 154
        0x08000724:    e7df        ..      B        0x80006e6 ; dc_command + 138
        0x08000726:    f1b80f00    ....    CMP      r8,#0
        0x0800072a:    d00e        ..      BEQ      0x800074a ; dc_command + 238
        0x0800072c:    9802        ..      LDR      r0,[sp,#8]
        0x0800072e:    7800        .x      LDRB     r0,[r0,#0]
        0x08000730:    b958        X.      CBNZ     r0,0x800074a ; dc_command + 238
        0x08000732:    2c43        C,      CMP      r4,#0x43
        0x08000734:    d002        ..      BEQ      0x800073c ; dc_command + 224
        0x08000736:    2c4f        O,      CMP      r4,#0x4f
        0x08000738:    d002        ..      BEQ      0x8000740 ; dc_command + 228
        0x0800073a:    e006        ..      B        0x800074a ; dc_command + 238
        0x0800073c:    b9a7        ..      CBNZ     r7,0x8000768 ; dc_command + 268
        0x0800073e:    e004        ..      B        0x800074a ; dc_command + 238
        0x08000740:    b987        ..      CBNZ     r7,0x8000764 ; dc_command + 264
        0x08000742:    6868        hh      LDR      r0,[r5,#4]
        0x08000744:    b908        ..      CBNZ     r0,0x800074a ; dc_command + 238
        0x08000746:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x08000748:    b160        `.      CBZ      r0,0x8000764 ; dc_command + 264
        0x0800074a:    6828        (h      LDR      r0,[r5,#0]
        0x0800074c:    2800        .(      CMP      r0,#0
        0x0800074e:    d0ca        ..      BEQ      0x80006e6 ; dc_command + 138
        0x08000750:    6868        hh      LDR      r0,[r5,#4]
        0x08000752:    2804        .(      CMP      r0,#4
        0x08000754:    d001        ..      BEQ      0x800075a ; dc_command + 254
        0x08000756:    2800        .(      CMP      r0,#0
        0x08000758:    d1c5        ..      BNE      0x80006e6 ; dc_command + 138
        0x0800075a:    2c46        F,      CMP      r4,#0x46
        0x0800075c:    d00c        ..      BEQ      0x8000778 ; dc_command + 284
        0x0800075e:    2c4b        K,      CMP      r4,#0x4b
        0x08000760:    d00a        ..      BEQ      0x8000778 ; dc_command + 284
        0x08000762:    e011        ..      B        0x8000788 ; dc_command + 300
        0x08000764:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x08000768:    2c43        C,      CMP      r4,#0x43
        0x0800076a:    d003        ..      BEQ      0x8000774 ; dc_command + 280
        0x0800076c:    2000        .       MOVS     r0,#0
        0x0800076e:    f000fa35    ..5.    BL       dc_request_grip ; 0x8000bdc
        0x08000772:    e7b8        ..      B        0x80006e6 ; dc_command + 138
        0x08000774:    2001        .       MOVS     r0,#1
        0x08000776:    e7fa        ..      B        0x800076e ; dc_command + 274
        0x08000778:    9902        ..      LDR      r1,[sp,#8]
        0x0800077a:    7808        .x      LDRB     r0,[r1,#0]
        0x0800077c:    2830        0(      CMP      r0,#0x30
        0x0800077e:    d001        ..      BEQ      0x8000784 ; dc_command + 296
        0x08000780:    2831        1(      CMP      r0,#0x31
        0x08000782:    d101        ..      BNE      0x8000788 ; dc_command + 300
        0x08000784:    7849        Ix      LDRB     r1,[r1,#1]
        0x08000786:    b311        ..      CBZ      r1,0x80007ce ; dc_command + 370
        0x08000788:    2c44        D,      CMP      r4,#0x44
        0x0800078a:    d02d        -.      BEQ      0x80007e8 ; dc_command + 396
        0x0800078c:    2c4d        M,      CMP      r4,#0x4d
        0x0800078e:    d1aa        ..      BNE      0x80006e6 ; dc_command + 138
        0x08000790:    2f00        ./      CMP      r7,#0
        0x08000792:    d0a8        ..      BEQ      0x80006e6 ; dc_command + 138
        0x08000794:    f1b80f00    ....    CMP      r8,#0
        0x08000798:    d0a5        ..      BEQ      0x80006e6 ; dc_command + 138
        0x0800079a:    4630        0F      MOV      r0,r6
        0x0800079c:    f000f838    ..8.    BL       dc_gripped ; 0x8000810
        0x080007a0:    2800        .(      CMP      r0,#0
        0x080007a2:    d0a0        ..      BEQ      0x80006e6 ; dc_command + 138
        0x080007a4:    6870        ph      LDR      r0,[r6,#4]
        0x080007a6:    6de9        .m      LDR      r1,[r5,#0x5c]
        0x080007a8:    4408        .D      ADD      r0,r0,r1
        0x080007aa:    f7ffff3f    ..?.    BL       dc_abs ; 0x800062c
        0x080007ae:    f5b06f87    ...o    CMP      r0,#0x438
        0x080007b2:    dc98        ..      BGT      0x80006e6 ; dc_command + 138
        0x080007b4:    9802        ..      LDR      r0,[sp,#8]
        0x080007b6:    f000f969    ..i.    BL       dc_path ; 0x8000a8c
        0x080007ba:    9000        ..      STR      r0,[sp,#0]
        0x080007bc:    2800        .(      CMP      r0,#0
        0x080007be:    d092        ..      BEQ      0x80006e6 ; dc_command + 138
        0x080007c0:    4601        .F      MOV      r1,r0
        0x080007c2:    4630        0F      MOV      r0,r6
        0x080007c4:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x080007c8:    f000fa14    ....    BL       dc_start_path ; 0x8000bf4
        0x080007cc:    e78b        ..      B        0x80006e6 ; dc_command + 138
        0x080007ce:    2c46        F,      CMP      r4,#0x46
        0x080007d0:    d006        ..      BEQ      0x80007e0 ; dc_command + 388
        0x080007d2:    2110        .!      MOVS     r1,#0x10
        0x080007d4:    2831        1(      CMP      r0,#0x31
        0x080007d6:    6da8        .m      LDR      r0,[r5,#0x58]
        0x080007d8:    d004        ..      BEQ      0x80007e4 ; dc_command + 392
        0x080007da:    4388        .C      BICS     r0,r0,r1
        0x080007dc:    65a8        .e      STR      r0,[r5,#0x58]
        0x080007de:    e782        ..      B        0x80006e6 ; dc_command + 138
        0x080007e0:    2108        .!      MOVS     r1,#8
        0x080007e2:    e7f7        ..      B        0x80007d4 ; dc_command + 376
        0x080007e4:    4308        .C      ORRS     r0,r0,r1
        0x080007e6:    e7f9        ..      B        0x80007dc ; dc_command + 384
        0x080007e8:    4669        iF      MOV      r1,sp
        0x080007ea:    a802        ..      ADD      r0,sp,#8
        0x080007ec:    f000f910    ....    BL       dc_number ; 0x8000a10
        0x080007f0:    2800        .(      CMP      r0,#0
        0x080007f2:    d08a        ..      BEQ      0x800070a ; dc_command + 174
        0x080007f4:    9802        ..      LDR      r0,[sp,#8]
        0x080007f6:    7800        .x      LDRB     r0,[r0,#0]
        0x080007f8:    2800        .(      CMP      r0,#0
        0x080007fa:    d186        ..      BNE      0x800070a ; dc_command + 174
        0x080007fc:    9800        ..      LDR      r0,[sp,#0]
        0x080007fe:    f7ffff15    ....    BL       dc_abs ; 0x800062c
        0x08000802:    285a        Z(      CMP      r0,#0x5a
        0x08000804:    dc8e        ..      BGT      0x8000724 ; dc_command + 200
        0x08000806:    9800        ..      LDR      r0,[sp,#0]
        0x08000808:    65e8        .e      STR      r0,[r5,#0x5c]
        0x0800080a:    e76c        l.      B        0x80006e6 ; dc_command + 138
    $d
        0x0800080c:    2000012c    ,..     DCD    536871212
    $t
    i.dc_gripped
    dc_gripped
        0x08000810:    4908        .I      LDR      r1,[pc,#32] ; [0x8000834] = 0x2000012c
        0x08000812:    6d09        .m      LDR      r1,[r1,#0x50]
        0x08000814:    b159        Y.      CBZ      r1,0x800082e ; dc_gripped + 30
        0x08000816:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000818:    b149        I.      CBZ      r1,0x800082e ; dc_gripped + 30
        0x0800081a:    6941        Ai      LDR      r1,[r0,#0x14]
        0x0800081c:    b939        9.      CBNZ     r1,0x800082e ; dc_gripped + 30
        0x0800081e:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x08000820:    b129        ).      CBZ      r1,0x800082e ; dc_gripped + 30
        0x08000822:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x08000826:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x0800082a:    2801        .(      CMP      r0,#1
        0x0800082c:    d000        ..      BEQ      0x8000830 ; dc_gripped + 32
        0x0800082e:    2000        .       MOVS     r0,#0
        0x08000830:    4770        pG      BX       lr
    $d
        0x08000832:    0000        ..      DCW    0
        0x08000834:    2000012c    ,..     DCD    536871212
    $t
    i.dc_lock
    dc_lock
        0x08000838:    490b        .I      LDR      r1,[pc,#44] ; [0x8000868] = 0x2000012c
        0x0800083a:    684a        Jh      LDR      r2,[r1,#4]
        0x0800083c:    2a06        .*      CMP      r2,#6
        0x0800083e:    d000        ..      BEQ      0x8000842 ; dc_lock + 10
        0x08000840:    6088        .`      STR      r0,[r1,#8]
        0x08000842:    2006        .       MOVS     r0,#6
        0x08000844:    6048        H`      STR      r0,[r1,#4]
        0x08000846:    2000        .       MOVS     r0,#0
        0x08000848:    6548        He      STR      r0,[r1,#0x54]
        0x0800084a:    6608        .f      STR      r0,[r1,#0x60]
        0x0800084c:    f8c100a4    ....    STR      r0,[r1,#0xa4]
        0x08000850:    f8c100b0    ....    STR      r0,[r1,#0xb0]
        0x08000854:    6188        .a      STR      r0,[r1,#0x18]
        0x08000856:    6748        Hg      STR      r0,[r1,#0x74]
        0x08000858:    6708        .g      STR      r0,[r1,#0x70]
        0x0800085a:    66c8        .f      STR      r0,[r1,#0x6c]
        0x0800085c:    6688        .f      STR      r0,[r1,#0x68]
        0x0800085e:    6648        Hf      STR      r0,[r1,#0x64]
        0x08000860:    67c8        .g      STR      r0,[r1,#0x7c]
        0x08000862:    6788        .g      STR      r0,[r1,#0x78]
        0x08000864:    4770        pG      BX       lr
    $d
        0x08000866:    0000        ..      DCW    0
        0x08000868:    2000012c    ,..     DCD    536871212
    $t
    i.dc_motion
    dc_motion
        0x0800086c:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x08000870:    4e66        fN      LDR      r6,[pc,#408] ; [0x8000a0c] = 0x2000012c
        0x08000872:    4605        .F      MOV      r5,r0
        0x08000874:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x08000878:    6a41        Aj      LDR      r1,[r0,#0x24]
        0x0800087a:    6832        2h      LDR      r2,[r6,#0]
        0x0800087c:    6840        @h      LDR      r0,[r0,#4]
        0x0800087e:    b10a        ..      CBZ      r2,0x8000884 ; dc_motion + 24
        0x08000880:    1a08        ..      SUBS     r0,r1,r0
        0x08000882:    e000        ..      B        0x8000886 ; dc_motion + 26
        0x08000884:    1a40        @.      SUBS     r0,r0,r1
        0x08000886:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x08000888:    1a40        @.      SUBS     r0,r0,r1
        0x0800088a:    4681        .F      MOV      r9,r0
        0x0800088c:    f7fffece    ....    BL       dc_abs ; 0x800062c
        0x08000890:    f04f0b00    O...    MOV      r11,#0
        0x08000894:    2826        &(      CMP      r0,#0x26
        0x08000896:    dd02        ..      BLE      0x800089e ; dc_motion + 50
        0x08000898:    2001        .       MOVS     r0,#1
        0x0800089a:    6670        pf      STR      r0,[r6,#0x64]
        0x0800089c:    e00b        ..      B        0x80008b6 ; dc_motion + 74
        0x0800089e:    4648        HF      MOV      r0,r9
        0x080008a0:    f7fffec4    ....    BL       dc_abs ; 0x800062c
        0x080008a4:    2816        .(      CMP      r0,#0x16
        0x080008a6:    dc02        ..      BGT      0x80008ae ; dc_motion + 66
        0x080008a8:    f8c6b064    ..d.    STR      r11,[r6,#0x64]
        0x080008ac:    e001        ..      B        0x80008b2 ; dc_motion + 70
        0x080008ae:    6e70        pn      LDR      r0,[r6,#0x64]
        0x080008b0:    b908        ..      CBNZ     r0,0x80008b6 ; dc_motion + 74
        0x080008b2:    6960        `i      LDR      r0,[r4,#0x14]
        0x080008b4:    b100        ..      CBZ      r0,0x80008b8 ; dc_motion + 76
        0x080008b6:    2001        .       MOVS     r0,#1
        0x080008b8:    66b0        .f      STR      r0,[r6,#0x68]
        0x080008ba:    4648        HF      MOV      r0,r9
        0x080008bc:    f7fffeb6    ....    BL       dc_abs ; 0x800062c
        0x080008c0:    2826        &(      CMP      r0,#0x26
        0x080008c2:    dd02        ..      BLE      0x80008ca ; dc_motion + 94
        0x080008c4:    6f30        0o      LDR      r0,[r6,#0x70]
        0x080008c6:    1c40        @.      ADDS     r0,r0,#1
        0x080008c8:    e000        ..      B        0x80008cc ; dc_motion + 96
        0x080008ca:    2000        .       MOVS     r0,#0
        0x080008cc:    6730        0g      STR      r0,[r6,#0x70]
        0x080008ce:    28dc        .(      CMP      r0,#0xdc
        0x080008d0:    db01        ..      BLT      0x80008d6 ; dc_motion + 106
        0x080008d2:    2007        .       MOVS     r0,#7
        0x080008d4:    e01b        ..      B        0x800090e ; dc_motion + 162
        0x080008d6:    6830        0h      LDR      r0,[r6,#0]
        0x080008d8:    b118        ..      CBZ      r0,0x80008e2 ; dc_motion + 118
        0x080008da:    f000f917    ....    BL       dc_plan ; 0x8000b0c
        0x080008de:    6e30        0n      LDR      r0,[r6,#0x60]
        0x080008e0:    e003        ..      B        0x80008ea ; dc_motion + 126
        0x080008e2:    6820         h      LDR      r0,[r4,#0]
        0x080008e4:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x080008e6:    4408        .D      ADD      r0,r0,r1
        0x080008e8:    6630        0f      STR      r0,[r6,#0x60]
        0x080008ea:    6869        ih      LDR      r1,[r5,#4]
        0x080008ec:    eba00801    ....    SUB      r8,r0,r1
        0x080008f0:    6830        0h      LDR      r0,[r6,#0]
        0x080008f2:    b138        8.      CBZ      r0,0x8000904 ; dc_motion + 152
        0x080008f4:    4640        @F      MOV      r0,r8
        0x080008f6:    f7fffe99    ....    BL       dc_abs ; 0x800062c
        0x080008fa:    282d        -(      CMP      r0,#0x2d
        0x080008fc:    dd02        ..      BLE      0x8000904 ; dc_motion + 152
        0x080008fe:    6f70        po      LDR      r0,[r6,#0x74]
        0x08000900:    1c40        @.      ADDS     r0,r0,#1
        0x08000902:    e000        ..      B        0x8000906 ; dc_motion + 154
        0x08000904:    2000        .       MOVS     r0,#0
        0x08000906:    6770        pg      STR      r0,[r6,#0x74]
        0x08000908:    28b4        .(      CMP      r0,#0xb4
        0x0800090a:    db04        ..      BLT      0x8000916 ; dc_motion + 170
        0x0800090c:    2008        .       MOVS     r0,#8
        0x0800090e:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x08000912:    f7ffbf91    ....    B.W      dc_lock ; 0x8000838
        0x08000916:    6831        1h      LDR      r1,[r6,#0]
        0x08000918:    b111        ..      CBZ      r1,0x8000920 ; dc_motion + 180
        0x0800091a:    f8d600b0    ....    LDR      r0,[r6,#0xb0]
        0x0800091e:    e006        ..      B        0x800092e ; dc_motion + 194
        0x08000920:    f8960058    ..X.    LDRB     r0,[r6,#0x58]
        0x08000924:    0700        ..      LSLS     r0,r0,#28
        0x08000926:    d501        ..      BPL      0x800092c ; dc_motion + 192
        0x08000928:    6860        `h      LDR      r0,[r4,#4]
        0x0800092a:    e000        ..      B        0x800092e ; dc_motion + 194
        0x0800092c:    2000        .       MOVS     r0,#0
        0x0800092e:    f8962058    ..X     LDRB     r2,[r6,#0x58]
        0x08000932:    06d2        ..      LSLS     r2,r2,#27
        0x08000934:    d507        ..      BPL      0x8000946 ; dc_motion + 218
        0x08000936:    b109        ..      CBZ      r1,0x800093c ; dc_motion + 208
        0x08000938:    270a        .'      MOVS     r7,#0xa
        0x0800093a:    e001        ..      B        0x8000940 ; dc_motion + 212
        0x0800093c:    f06f0709    o...    MVN      r7,#9
        0x08000940:    fb07f709    ....    MUL      r7,r7,r9
        0x08000944:    e000        ..      B        0x8000948 ; dc_motion + 220
        0x08000946:    2700        .'      MOVS     r7,#0
        0x08000948:    6cf1        .l      LDR      r1,[r6,#0x4c]
        0x0800094a:    ebc002c0    ....    RSB      r2,r0,r0,LSL #3
        0x0800094e:    eba10181    ....    SUB      r1,r1,r1,LSL #2
        0x08000952:    eb010242    ..B.    ADD      r2,r1,r2,LSL #1
        0x08000956:    210a        .!      MOVS     r1,#0xa
        0x08000958:    fb92f2f1    ....    SDIV     r2,r2,r1
        0x0800095c:    eb080148    ..H.    ADD      r1,r8,r8,LSL #1
        0x08000960:    46b2        .F      MOV      r10,r6
        0x08000962:    eb0201c1    ....    ADD      r1,r2,r1,LSL #3
        0x08000966:    19ce        ..      ADDS     r6,r1,r7
        0x08000968:    b950        P.      CBNZ     r0,0x8000980 ; dc_motion + 276
        0x0800096a:    4640        @F      MOV      r0,r8
        0x0800096c:    f7fffe5e    ..^.    BL       dc_abs ; 0x800062c
        0x08000970:    2801        .(      CMP      r0,#1
        0x08000972:    dc05        ..      BGT      0x8000980 ; dc_motion + 276
        0x08000974:    4638        8F      MOV      r0,r7
        0x08000976:    f7fffe59    ..Y.    BL       dc_abs ; 0x800062c
        0x0800097a:    2814        .(      CMP      r0,#0x14
        0x0800097c:    dc00        ..      BGT      0x8000980 ; dc_motion + 276
        0x0800097e:    2600        .&      MOVS     r6,#0
        0x08000980:    f8da0068    ..h.    LDR      r0,[r10,#0x68]
        0x08000984:    4657        WF      MOV      r7,r10
        0x08000986:    b108        ..      CBZ      r0,0x800098c ; dc_motion + 288
        0x08000988:    21e6        .!      MOVS     r1,#0xe6
        0x0800098a:    e001        ..      B        0x8000990 ; dc_motion + 292
        0x0800098c:    f24031b6    @..1    MOV      r1,#0x3b6
        0x08000990:    4630        0F      MOV      r0,r6
        0x08000992:    f7fffe5c    ..\.    BL       dc_bound ; 0x800064e
        0x08000996:    61b8        .a      STR      r0,[r7,#0x18]
        0x08000998:    6838        8h      LDR      r0,[r7,#0]
        0x0800099a:    2800        .(      CMP      r0,#0
        0x0800099c:    d031        1.      BEQ      0x8000a02 ; dc_motion + 406
        0x0800099e:    e9d7012a    ..*.    LDRD     r0,r1,[r7,#0xa8]
        0x080009a2:    eb0700c0    ....    ADD      r0,r7,r0,LSL #3
        0x080009a6:    f8d00084    ....    LDR      r0,[r0,#0x84]
        0x080009aa:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x080009ae:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x080009b2:    ebb10fc0    ....    CMP      r1,r0,LSL #3
        0x080009b6:    d124        $.      BNE      0x8000a02 ; dc_motion + 406
        0x080009b8:    4640        @F      MOV      r0,r8
        0x080009ba:    f7fffe37    ..7.    BL       dc_abs ; 0x800062c
        0x080009be:    2801        .(      CMP      r0,#1
        0x080009c0:    dc1f        ..      BGT      0x8000a02 ; dc_motion + 406
        0x080009c2:    4648        HF      MOV      r0,r9
        0x080009c4:    f7fffe32    ..2.    BL       dc_abs ; 0x800062c
        0x080009c8:    2801        .(      CMP      r0,#1
        0x080009ca:    dc1a        ..      BGT      0x8000a02 ; dc_motion + 406
        0x080009cc:    f000f9e6    ....    BL       dc_still ; 0x8000d9c
        0x080009d0:    2800        .(      CMP      r0,#0
        0x080009d2:    d016        ..      BEQ      0x8000a02 ; dc_motion + 406
        0x080009d4:    6a28        (j      LDR      r0,[r5,#0x20]
        0x080009d6:    2800        .(      CMP      r0,#0
        0x080009d8:    d013        ..      BEQ      0x8000a02 ; dc_motion + 406
        0x080009da:    68a0        .h      LDR      r0,[r4,#8]
        0x080009dc:    2805        .(      CMP      r0,#5
        0x080009de:    d110        ..      BNE      0x8000a02 ; dc_motion + 406
        0x080009e0:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x080009e4:    0680        ..      LSLS     r0,r0,#26
        0x080009e6:    d50c        ..      BPL      0x8000a02 ; dc_motion + 406
        0x080009e8:    f8d700a8    ....    LDR      r0,[r7,#0xa8]
        0x080009ec:    1c40        @.      ADDS     r0,r0,#1
        0x080009ee:    f8c700a8    ....    STR      r0,[r7,#0xa8]
        0x080009f2:    f8d710a4    ....    LDR      r1,[r7,#0xa4]
        0x080009f6:    4288        .B      CMP      r0,r1
        0x080009f8:    d103        ..      BNE      0x8000a02 ; dc_motion + 406
        0x080009fa:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x080009fc:    b118        ..      CBZ      r0,0x8000a06 ; dc_motion + 410
        0x080009fe:    f8c7b0a8    ....    STR      r11,[r7,#0xa8]
        0x08000a02:    e8bd9ff0    ....    POP      {r4-r12,pc}
        0x08000a06:    2004        .       MOVS     r0,#4
        0x08000a08:    6078        x`      STR      r0,[r7,#4]
        0x08000a0a:    e7fa        ..      B        0x8000a02 ; dc_motion + 406
    $d
        0x08000a0c:    2000012c    ,..     DCD    536871212
    $t
    i.dc_number
    dc_number
        0x08000a10:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08000a12:    6802        .h      LDR      r2,[r0,#0]
        0x08000a14:    2300        .#      MOVS     r3,#0
        0x08000a16:    7814        .x      LDRB     r4,[r2,#0]
        0x08000a18:    2c2d        -,      CMP      r4,#0x2d
        0x08000a1a:    d015        ..      BEQ      0x8000a48 ; dc_number + 56
        0x08000a1c:    2600        .&      MOVS     r6,#0
        0x08000a1e:    2400        .$      MOVS     r4,#0
        0x08000a20:    b106        ..      CBZ      r6,0x8000a24 ; dc_number + 20
        0x08000a22:    1c52        R.      ADDS     r2,r2,#1
        0x08000a24:    f06f072f    o./.    MVN      r7,#0x2f
        0x08000a28:    7815        .x      LDRB     r5,[r2,#0]
        0x08000a2a:    f1a50c30    ..0.    SUB      r12,r5,#0x30
        0x08000a2e:    f1bc0f09    ....    CMP      r12,#9
        0x08000a32:    d80b        ..      BHI      0x8000a4c ; dc_number + 60
        0x08000a34:    1c64        d.      ADDS     r4,r4,#1
        0x08000a36:    2c04        .,      CMP      r4,#4
        0x08000a38:    dc0f        ..      BGT      0x8000a5a ; dc_number + 74
        0x08000a3a:    eb030383    ....    ADD      r3,r3,r3,LSL #2
        0x08000a3e:    eb070343    ..C.    ADD      r3,r7,r3,LSL #1
        0x08000a42:    442b        +D      ADD      r3,r3,r5
        0x08000a44:    1c52        R.      ADDS     r2,r2,#1
        0x08000a46:    e7ef        ..      B        0x8000a28 ; dc_number + 24
        0x08000a48:    2601        .&      MOVS     r6,#1
        0x08000a4a:    e7e8        ..      B        0x8000a1e ; dc_number + 14
        0x08000a4c:    b12c        ,.      CBZ      r4,0x8000a5a ; dc_number + 74
        0x08000a4e:    6002        .`      STR      r2,[r0,#0]
        0x08000a50:    b106        ..      CBZ      r6,0x8000a54 ; dc_number + 68
        0x08000a52:    425b        [B      RSBS     r3,r3,#0
        0x08000a54:    2001        .       MOVS     r0,#1
        0x08000a56:    600b        .`      STR      r3,[r1,#0]
        0x08000a58:    bdf0        ..      POP      {r4-r7,pc}
        0x08000a5a:    2000        .       MOVS     r0,#0
        0x08000a5c:    bdf0        ..      POP      {r4-r7,pc}
        0x08000a5e:    0000        ..      MOVS     r0,r0
    i.dc_open
    dc_open
        0x08000a60:    4909        .I      LDR      r1,[pc,#36] ; [0x8000a88] = 0x2000012c
        0x08000a62:    6d09        .m      LDR      r1,[r1,#0x50]
        0x08000a64:    b959        Y.      CBNZ     r1,0x8000a7e ; dc_open + 30
        0x08000a66:    6941        Ai      LDR      r1,[r0,#0x14]
        0x08000a68:    b149        I.      CBZ      r1,0x8000a7e ; dc_open + 30
        0x08000a6a:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000a6c:    b939        9.      CBNZ     r1,0x8000a7e ; dc_open + 30
        0x08000a6e:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x08000a70:    b929        ).      CBNZ     r1,0x8000a7e ; dc_open + 30
        0x08000a72:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x08000a76:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x08000a7a:    2802        .(      CMP      r0,#2
        0x08000a7c:    d001        ..      BEQ      0x8000a82 ; dc_open + 34
        0x08000a7e:    2000        .       MOVS     r0,#0
        0x08000a80:    4770        pG      BX       lr
        0x08000a82:    2001        .       MOVS     r0,#1
        0x08000a84:    4770        pG      BX       lr
    $d
        0x08000a86:    0000        ..      DCW    0
        0x08000a88:    2000012c    ,..     DCD    536871212
    $t
    i.dc_path
    dc_path
        0x08000a8c:    b571        q.      PUSH     {r0,r4-r6,lr}
        0x08000a8e:    4d1e        .M      LDR      r5,[pc,#120] ; [0x8000b08] = 0x2000012c
        0x08000a90:    b083        ..      SUB      sp,sp,#0xc
        0x08000a92:    2400        .$      MOVS     r4,#0
        0x08000a94:    f44f6687    O..f    MOV      r6,#0x438
        0x08000a98:    4669        iF      MOV      r1,sp
        0x08000a9a:    a803        ..      ADD      r0,sp,#0xc
        0x08000a9c:    f7ffffb8    ....    BL       dc_number ; 0x8000a10
        0x08000aa0:    b378        x.      CBZ      r0,0x8000b02 ; dc_path + 118
        0x08000aa2:    9800        ..      LDR      r0,[sp,#0]
        0x08000aa4:    f7fffdc2    ....    BL       dc_abs ; 0x800062c
        0x08000aa8:    42b0        .B      CMP      r0,r6
        0x08000aaa:    dc2a        *.      BGT      0x8000b02 ; dc_path + 118
        0x08000aac:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x08000aae:    9900        ..      LDR      r1,[sp,#0]
        0x08000ab0:    4408        .D      ADD      r0,r0,r1
        0x08000ab2:    f7fffdbb    ....    BL       dc_abs ; 0x800062c
        0x08000ab6:    42b0        .B      CMP      r0,r6
        0x08000ab8:    dc23        #.      BGT      0x8000b02 ; dc_path + 118
        0x08000aba:    9803        ..      LDR      r0,[sp,#0xc]
        0x08000abc:    f8101b01    ....    LDRB     r1,[r0],#1
        0x08000ac0:    9003        ..      STR      r0,[sp,#0xc]
        0x08000ac2:    292c        ,)      CMP      r1,#0x2c
        0x08000ac4:    d11d        ..      BNE      0x8000b02 ; dc_path + 118
        0x08000ac6:    a901        ..      ADD      r1,sp,#4
        0x08000ac8:    a803        ..      ADD      r0,sp,#0xc
        0x08000aca:    f7ffffa1    ....    BL       dc_number ; 0x8000a10
        0x08000ace:    b1c0        ..      CBZ      r0,0x8000b02 ; dc_path + 118
        0x08000ad0:    9801        ..      LDR      r0,[sp,#4]
        0x08000ad2:    281e        .(      CMP      r0,#0x1e
        0x08000ad4:    db15        ..      BLT      0x8000b02 ; dc_path + 118
        0x08000ad6:    f5b07f16    ....    CMP      r0,#0x258
        0x08000ada:    dc12        ..      BGT      0x8000b02 ; dc_path + 118
        0x08000adc:    eb0501c4    ....    ADD      r1,r5,r4,LSL #3
        0x08000ae0:    9a00        ..      LDR      r2,[sp,#0]
        0x08000ae2:    e9c12021    ..!     STRD     r2,r0,[r1,#0x84]
        0x08000ae6:    9903        ..      LDR      r1,[sp,#0xc]
        0x08000ae8:    7808        .x      LDRB     r0,[r1,#0]
        0x08000aea:    b120         .      CBZ      r0,0x8000af6 ; dc_path + 106
        0x08000aec:    1c49        I.      ADDS     r1,r1,#1
        0x08000aee:    9103        ..      STR      r1,[sp,#0xc]
        0x08000af0:    283b        ;(      CMP      r0,#0x3b
        0x08000af2:    d106        ..      BNE      0x8000b02 ; dc_path + 118
        0x08000af4:    e002        ..      B        0x8000afc ; dc_path + 112
        0x08000af6:    1c60        `.      ADDS     r0,r4,#1
        0x08000af8:    b004        ..      ADD      sp,sp,#0x10
        0x08000afa:    bd70        p.      POP      {r4-r6,pc}
        0x08000afc:    1c64        d.      ADDS     r4,r4,#1
        0x08000afe:    2c04        .,      CMP      r4,#4
        0x08000b00:    dbca        ..      BLT      0x8000a98 ; dc_path + 12
        0x08000b02:    2000        .       MOVS     r0,#0
        0x08000b04:    e7f8        ..      B        0x8000af8 ; dc_path + 108
    $d
        0x08000b06:    0000        ..      DCW    0
        0x08000b08:    2000012c    ,..     DCD    536871212
    $t
    i.dc_plan
    dc_plan
        0x08000b0c:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08000b10:    4d30        0M      LDR      r5,[pc,#192] ; [0x8000bd4] = 0x2000012c
        0x08000b12:    f8d500a8    ....    LDR      r0,[r5,#0xa8]
        0x08000b16:    f8d510ac    ....    LDR      r1,[r5,#0xac]
        0x08000b1a:    eb0506c0    ....    ADD      r6,r5,r0,LSL #3
        0x08000b1e:    f8560f84    V...    LDR      r0,[r6,#0x84]!
        0x08000b22:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x08000b26:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x08000b2a:    ebc108c0    ....    RSB      r8,r1,r0,LSL #3
        0x08000b2e:    4628        (F      MOV      r0,r5
        0x08000b30:    6ea9        .n      LDR      r1,[r5,#0x68]
        0x08000b32:    f8d020a8    ...     LDR      r2,[r0,#0xa8]
        0x08000b36:    eb0000c2    ....    ADD      r0,r0,r2,LSL #3
        0x08000b3a:    f8d07088    ...p    LDR      r7,[r0,#0x88]
        0x08000b3e:    b111        ..      CBZ      r1,0x8000b46 ; dc_plan + 58
        0x08000b40:    2fa0        ./      CMP      r7,#0xa0
        0x08000b42:    dd00        ..      BLE      0x8000b46 ; dc_plan + 58
        0x08000b44:    27a0        .'      MOVS     r7,#0xa0
        0x08000b46:    f8d500b0    ....    LDR      r0,[r5,#0xb0]
        0x08000b4a:    f7fffd6f    ..o.    BL       dc_abs ; 0x800062c
        0x08000b4e:    4604        .F      MOV      r4,r0
        0x08000b50:    4640        @F      MOV      r0,r8
        0x08000b52:    f7fffd6b    ..k.    BL       dc_abs ; 0x800062c
        0x08000b56:    eb000140    ..@.    ADD      r1,r0,r0,LSL #1
        0x08000b5a:    fb04f004    ....    MUL      r0,r4,r4
        0x08000b5e:    ebb00f41    ..A.    CMP      r0,r1,LSL #1
        0x08000b62:    da01        ..      BGE      0x8000b68 ; dc_plan + 92
        0x08000b64:    42bc        .B      CMP      r4,r7
        0x08000b66:    dd05        ..      BLE      0x8000b74 ; dc_plan + 104
        0x08000b68:    2c03        .,      CMP      r4,#3
        0x08000b6a:    dd01        ..      BLE      0x8000b70 ; dc_plan + 100
        0x08000b6c:    1ee4        ..      SUBS     r4,r4,#3
        0x08000b6e:    e006        ..      B        0x8000b7e ; dc_plan + 114
        0x08000b70:    2400        .$      MOVS     r4,#0
        0x08000b72:    e004        ..      B        0x8000b7e ; dc_plan + 114
        0x08000b74:    4639        9F      MOV      r1,r7
        0x08000b76:    1ce0        ..      ADDS     r0,r4,#3
        0x08000b78:    f7fffd69    ..i.    BL       dc_bound ; 0x800064e
        0x08000b7c:    4604        .F      MOV      r4,r0
        0x08000b7e:    4640        @F      MOV      r0,r8
        0x08000b80:    f7fffd54    ..T.    BL       dc_abs ; 0x800062c
        0x08000b84:    42a0        .B      CMP      r0,r4
        0x08000b86:    dc0b        ..      BGT      0x8000ba0 ; dc_plan + 148
        0x08000b88:    6830        0h      LDR      r0,[r6,#0]
        0x08000b8a:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000b8e:    4348        HC      MULS     r0,r1,r0
        0x08000b90:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000b94:    2000        .       MOVS     r0,#0
        0x08000b96:    f8c500b0    ....    STR      r0,[r5,#0xb0]
        0x08000b9a:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000b9e:    e00a        ..      B        0x8000bb6 ; dc_plan + 170
        0x08000ba0:    f1b80f00    ....    CMP      r8,#0
        0x08000ba4:    da00        ..      BGE      0x8000ba8 ; dc_plan + 156
        0x08000ba6:    4264        dB      RSBS     r4,r4,#0
        0x08000ba8:    f8c540b0    ...@    STR      r4,[r5,#0xb0]
        0x08000bac:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000bb0:    4420         D      ADD      r0,r0,r4
        0x08000bb2:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000bb6:    2800        .(      CMP      r0,#0
        0x08000bb8:    da01        ..      BGE      0x8000bbe ; dc_plan + 178
        0x08000bba:    4907        .I      LDR      r1,[pc,#28] ; [0x8000bd8] = 0xfffffe0c
        0x08000bbc:    e001        ..      B        0x8000bc2 ; dc_plan + 182
        0x08000bbe:    f44f71fa    O..q    MOV      r1,#0x1f4
        0x08000bc2:    4408        .D      ADD      r0,r0,r1
        0x08000bc4:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000bc8:    fb90f0f1    ....    SDIV     r0,r0,r1
        0x08000bcc:    6628        (f      STR      r0,[r5,#0x60]
        0x08000bce:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08000bd2:    0000        ..      DCW    0
        0x08000bd4:    2000012c    ,..     DCD    536871212
        0x08000bd8:    fffffe0c    ....    DCD    4294966796
    $t
    i.dc_request_grip
    dc_request_grip
        0x08000bdc:    4904        .I      LDR      r1,[pc,#16] ; [0x8000bf0] = 0x2000012c
        0x08000bde:    6d0a        .m      LDR      r2,[r1,#0x50]
        0x08000be0:    4282        .B      CMP      r2,r0
        0x08000be2:    d003        ..      BEQ      0x8000bec ; dc_request_grip + 16
        0x08000be4:    6508        .e      STR      r0,[r1,#0x50]
        0x08000be6:    f2475030    G.0P    MOV      r0,#0x7530
        0x08000bea:    6548        He      STR      r0,[r1,#0x54]
        0x08000bec:    4770        pG      BX       lr
    $d
        0x08000bee:    0000        ..      DCW    0
        0x08000bf0:    2000012c    ,..     DCD    536871212
    $t
    i.dc_start_path
    dc_start_path
        0x08000bf4:    4a07        .J      LDR      r2,[pc,#28] ; [0x8000c14] = 0x2000012c
        0x08000bf6:    2305        .#      MOVS     r3,#5
        0x08000bf8:    6053        S`      STR      r3,[r2,#4]
        0x08000bfa:    6840        @h      LDR      r0,[r0,#4]
        0x08000bfc:    f44f737a    O.zs    MOV      r3,#0x3e8
        0x08000c00:    4358        XC      MULS     r0,r3,r0
        0x08000c02:    f8c200ac    ....    STR      r0,[r2,#0xac]
        0x08000c06:    2000        .       MOVS     r0,#0
        0x08000c08:    f8c200b0    ....    STR      r0,[r2,#0xb0]
        0x08000c0c:    e9c21029    ..).    STRD     r1,r0,[r2,#0xa4]
        0x08000c10:    4770        pG      BX       lr
    $d
        0x08000c12:    0000        ..      DCW    0
        0x08000c14:    2000012c    ,..     DCD    536871212
    $t
    i.dc_step
    dc_step
        0x08000c18:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08000c1c:    4d5e        ^M      LDR      r5,[pc,#376] ; [0x8000d98] = 0x2000012c
        0x08000c1e:    4607        .F      MOV      r7,r0
        0x08000c20:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x08000c24:    4628        (F      MOV      r0,r5
        0x08000c26:    4689        .F      MOV      r9,r1
        0x08000c28:    6829        )h      LDR      r1,[r5,#0]
        0x08000c2a:    6840        @h      LDR      r0,[r0,#4]
        0x08000c2c:    f04f0804    O...    MOV      r8,#4
        0x08000c30:    2600        .&      MOVS     r6,#0
        0x08000c32:    b969        i.      CBNZ     r1,0x8000c50 ; dc_step + 56
        0x08000c34:    6a39        9j      LDR      r1,[r7,#0x20]
        0x08000c36:    b159        Y.      CBZ      r1,0x8000c50 ; dc_step + 56
        0x08000c38:    f8941020    .. .    LDRB     r1,[r4,#0x20]
        0x08000c3c:    f0010118    ....    AND      r1,r1,#0x18
        0x08000c40:    65a9        .e      STR      r1,[r5,#0x58]
        0x08000c42:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08000c44:    65e9        .e      STR      r1,[r5,#0x5c]
        0x08000c46:    b150        P.      CBZ      r0,0x8000c5e ; dc_step + 70
        0x08000c48:    2804        .(      CMP      r0,#4
        0x08000c4a:    d02f        /.      BEQ      0x8000cac ; dc_step + 148
        0x08000c4c:    2805        .(      CMP      r0,#5
        0x08000c4e:    d037        7.      BEQ      0x8000cc0 ; dc_step + 168
        0x08000c50:    2802        .(      CMP      r0,#2
        0x08000c52:    d00e        ..      BEQ      0x8000c72 ; dc_step + 90
        0x08000c54:    2803        .(      CMP      r0,#3
        0x08000c56:    d00c        ..      BEQ      0x8000c72 ; dc_step + 90
        0x08000c58:    2801        .(      CMP      r0,#1
        0x08000c5a:    d00a        ..      BEQ      0x8000c72 ; dc_step + 90
        0x08000c5c:    e010        ..      B        0x8000c80 ; dc_step + 104
        0x08000c5e:    68a0        .h      LDR      r0,[r4,#8]
        0x08000c60:    2803        .(      CMP      r0,#3
        0x08000c62:    d140        @.      BNE      0x8000ce6 ; dc_step + 206
        0x08000c64:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000c68:    07c0        ..      LSLS     r0,r0,#31
        0x08000c6a:    d03c        <.      BEQ      0x8000ce6 ; dc_step + 206
        0x08000c6c:    2002        .       MOVS     r0,#2
        0x08000c6e:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000c70:    6068        h`      STR      r0,[r5,#4]
        0x08000c72:    4638        8F      MOV      r0,r7
        0x08000c74:    f7fffef4    ....    BL       dc_open ; 0x8000a60
        0x08000c78:    b360        `.      CBZ      r0,0x8000cd4 ; dc_step + 188
        0x08000c7a:    6868        hh      LDR      r0,[r5,#4]
        0x08000c7c:    2801        .(      CMP      r0,#1
        0x08000c7e:    d02b        +.      BEQ      0x8000cd8 ; dc_step + 192
        0x08000c80:    6868        hh      LDR      r0,[r5,#4]
        0x08000c82:    2802        .(      CMP      r0,#2
        0x08000c84:    d031        1.      BEQ      0x8000cea ; dc_step + 210
        0x08000c86:    2803        .(      CMP      r0,#3
        0x08000c88:    d05e        ^.      BEQ      0x8000d48 ; dc_step + 304
        0x08000c8a:    2804        .(      CMP      r0,#4
        0x08000c8c:    d001        ..      BEQ      0x8000c92 ; dc_step + 122
        0x08000c8e:    2805        .(      CMP      r0,#5
        0x08000c90:    d129        ).      BNE      0x8000ce6 ; dc_step + 206
        0x08000c92:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000c96:    07c0        ..      LSLS     r0,r0,#31
        0x08000c98:    d02c        ,.      BEQ      0x8000cf4 ; dc_step + 220
        0x08000c9a:    68a0        .h      LDR      r0,[r4,#8]
        0x08000c9c:    2804        .(      CMP      r0,#4
        0x08000c9e:    d06d        m.      BEQ      0x8000d7c ; dc_step + 356
        0x08000ca0:    2805        .(      CMP      r0,#5
        0x08000ca2:    d06b        k.      BEQ      0x8000d7c ; dc_step + 356
        0x08000ca4:    6869        ih      LDR      r1,[r5,#4]
        0x08000ca6:    2904        .)      CMP      r1,#4
        0x08000ca8:    d124        $.      BNE      0x8000cf4 ; dc_step + 220
        0x08000caa:    e061        a.      B        0x8000d70 ; dc_step + 344
        0x08000cac:    68a0        .h      LDR      r0,[r4,#8]
        0x08000cae:    2805        .(      CMP      r0,#5
        0x08000cb0:    d1ef        ..      BNE      0x8000c92 ; dc_step + 122
        0x08000cb2:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000cb6:    07c0        ..      LSLS     r0,r0,#31
        0x08000cb8:    d01c        ..      BEQ      0x8000cf4 ; dc_step + 220
        0x08000cba:    2005        .       MOVS     r0,#5
        0x08000cbc:    6068        h`      STR      r0,[r5,#4]
        0x08000cbe:    e7e8        ..      B        0x8000c92 ; dc_step + 122
        0x08000cc0:    68a0        .h      LDR      r0,[r4,#8]
        0x08000cc2:    2804        .(      CMP      r0,#4
        0x08000cc4:    d1e5        ..      BNE      0x8000c92 ; dc_step + 122
        0x08000cc6:    672e        .g      STR      r6,[r5,#0x70]
        0x08000cc8:    66ae        .f      STR      r6,[r5,#0x68]
        0x08000cca:    666e        nf      STR      r6,[r5,#0x64]
        0x08000ccc:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000cd0:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000cd2:    e7de        ..      B        0x8000c92 ; dc_step + 122
        0x08000cd4:    2005        .       MOVS     r0,#5
        0x08000cd6:    e02f        /.      B        0x8000d38 ; dc_step + 288
        0x08000cd8:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000cda:    1c40        @.      ADDS     r0,r0,#1
        0x08000cdc:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000cde:    28c8        .(      CMP      r0,#0xc8
        0x08000ce0:    dd01        ..      BLE      0x8000ce6 ; dc_step + 206
        0x08000ce2:    606e        n`      STR      r6,[r5,#4]
        0x08000ce4:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000ce6:    e8bd87f0    ....    POP      {r4-r10,pc}
        0x08000cea:    6828        (h      LDR      r0,[r5,#0]
        0x08000cec:    b920         .      CBNZ     r0,0x8000cf8 ; dc_step + 224
        0x08000cee:    68a0        .h      LDR      r0,[r4,#8]
        0x08000cf0:    2803        .(      CMP      r0,#3
        0x08000cf2:    d001        ..      BEQ      0x8000cf8 ; dc_step + 224
        0x08000cf4:    2002        .       MOVS     r0,#2
        0x08000cf6:    e01f        ..      B        0x8000d38 ; dc_step + 288
        0x08000cf8:    68b8        .h      LDR      r0,[r7,#8]
        0x08000cfa:    b1a8        ..      CBZ      r0,0x8000d28 ; dc_step + 272
        0x08000cfc:    2101        .!      MOVS     r1,#1
        0x08000cfe:    f8c91028    ..(.    STR      r1,[r9,#0x28]
        0x08000d02:    6828        (h      LDR      r0,[r5,#0]
        0x08000d04:    b108        ..      CBZ      r0,0x8000d0a ; dc_step + 242
        0x08000d06:    2003        .       MOVS     r0,#3
        0x08000d08:    e000        ..      B        0x8000d0c ; dc_step + 244
        0x08000d0a:    2004        .       MOVS     r0,#4
        0x08000d0c:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000d0e:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000d10:    612e        .a      STR      r6,[r5,#0x10]
        0x08000d12:    64ee        .d      STR      r6,[r5,#0x4c]
        0x08000d14:    616e        na      STR      r6,[r5,#0x14]
        0x08000d16:    6068        h`      STR      r0,[r5,#4]
        0x08000d18:    2000        .       MOVS     r0,#0
        0x08000d1a:    eb050180    ....    ADD      r1,r5,r0,LSL #2
        0x08000d1e:    1c40        @.      ADDS     r0,r0,#1
        0x08000d20:    620e        .b      STR      r6,[r1,#0x20]
        0x08000d22:    280a        .(      CMP      r0,#0xa
        0x08000d24:    dbf9        ..      BLT      0x8000d1a ; dc_step + 258
        0x08000d26:    e7de        ..      B        0x8000ce6 ; dc_step + 206
        0x08000d28:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000d2a:    f64e2160    N.`!    MOV      r1,#0xea60
        0x08000d2e:    1c40        @.      ADDS     r0,r0,#1
        0x08000d30:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000d32:    4288        .B      CMP      r0,r1
        0x08000d34:    dd04        ..      BLE      0x8000d40 ; dc_step + 296
        0x08000d36:    2004        .       MOVS     r0,#4
        0x08000d38:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000d3c:    f7ffbd7c    ..|.    B.W      dc_lock ; 0x8000838
        0x08000d40:    f06f0081    o...    MVN      r0,#0x81
        0x08000d44:    61a8        .a      STR      r0,[r5,#0x18]
        0x08000d46:    e7ce        ..      B        0x8000ce6 ; dc_step + 206
        0x08000d48:    6a38        8j      LDR      r0,[r7,#0x20]
        0x08000d4a:    b148        H.      CBZ      r0,0x8000d60 ; dc_step + 328
        0x08000d4c:    68a0        .h      LDR      r0,[r4,#8]
        0x08000d4e:    2804        .(      CMP      r0,#4
        0x08000d50:    d106        ..      BNE      0x8000d60 ; dc_step + 328
        0x08000d52:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000d56:    07c0        ..      LSLS     r0,r0,#31
        0x08000d58:    d002        ..      BEQ      0x8000d60 ; dc_step + 328
        0x08000d5a:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000d5e:    e7c2        ..      B        0x8000ce6 ; dc_step + 206
        0x08000d60:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000d62:    f64e217e    N.~!    MOV      r1,#0xea7e
        0x08000d66:    1c40        @.      ADDS     r0,r0,#1
        0x08000d68:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000d6a:    4288        .B      CMP      r0,r1
        0x08000d6c:    dce3        ..      BGT      0x8000d36 ; dc_step + 286
        0x08000d6e:    e7ba        ..      B        0x8000ce6 ; dc_step + 206
        0x08000d70:    6829        )h      LDR      r1,[r5,#0]
        0x08000d72:    2900        .)      CMP      r1,#0
        0x08000d74:    d1be        ..      BNE      0x8000cf4 ; dc_step + 220
        0x08000d76:    2803        .(      CMP      r0,#3
        0x08000d78:    d1bc        ..      BNE      0x8000cf4 ; dc_step + 220
        0x08000d7a:    e7b4        ..      B        0x8000ce6 ; dc_step + 206
        0x08000d7c:    6868        hh      LDR      r0,[r5,#4]
        0x08000d7e:    2805        .(      CMP      r0,#5
        0x08000d80:    d1b1        ..      BNE      0x8000ce6 ; dc_step + 206
        0x08000d82:    4638        8F      MOV      r0,r7
        0x08000d84:    f7fffd44    ..D.    BL       dc_gripped ; 0x8000810
        0x08000d88:    2800        .(      CMP      r0,#0
        0x08000d8a:    d0a3        ..      BEQ      0x8000cd4 ; dc_step + 188
        0x08000d8c:    4638        8F      MOV      r0,r7
        0x08000d8e:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000d92:    f7ffbd6b    ..k.    B.W      dc_motion ; 0x800086c
    $d
        0x08000d96:    0000        ..      DCW    0
        0x08000d98:    2000012c    ,..     DCD    536871212
    $t
    i.dc_still
    dc_still
        0x08000d9c:    4804        .H      LDR      r0,[pc,#16] ; [0x8000db0] = 0x2000012c
        0x08000d9e:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000da0:    291e        .)      CMP      r1,#0x1e
        0x08000da2:    db01        ..      BLT      0x8000da8 ; dc_still + 12
        0x08000da4:    6980        .i      LDR      r0,[r0,#0x18]
        0x08000da6:    b108        ..      CBZ      r0,0x8000dac ; dc_still + 16
        0x08000da8:    2000        .       MOVS     r0,#0
        0x08000daa:    4770        pG      BX       lr
        0x08000dac:    2001        .       MOVS     r0,#1
        0x08000dae:    4770        pG      BX       lr
    $d
        0x08000db0:    2000012c    ,..     DCD    536871212
    $t
    i.debounce
    debounce
        0x08000db4:    b510        ..      PUSH     {r4,lr}
        0x08000db6:    6814        .h      LDR      r4,[r2,#0]
        0x08000db8:    4284        .B      CMP      r4,r0
        0x08000dba:    d003        ..      BEQ      0x8000dc4 ; debounce + 16
        0x08000dbc:    6010        .`      STR      r0,[r2,#0]
        0x08000dbe:    2001        .       MOVS     r0,#1
        0x08000dc0:    6018        .`      STR      r0,[r3,#0]
        0x08000dc2:    e007        ..      B        0x8000dd4 ; debounce + 32
        0x08000dc4:    681a        .h      LDR      r2,[r3,#0]
        0x08000dc6:    2a0c        .*      CMP      r2,#0xc
        0x08000dc8:    d204        ..      BCS      0x8000dd4 ; debounce + 32
        0x08000dca:    1c52        R.      ADDS     r2,r2,#1
        0x08000dcc:    601a        .`      STR      r2,[r3,#0]
        0x08000dce:    2a0c        .*      CMP      r2,#0xc
        0x08000dd0:    d100        ..      BNE      0x8000dd4 ; debounce + 32
        0x08000dd2:    6008        .`      STR      r0,[r1,#0]
        0x08000dd4:    6808        .h      LDR      r0,[r1,#0]
        0x08000dd6:    bd10        ..      POP      {r4,pc}
    i.draw_run
    draw_run
        0x08000dd8:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08000dda:    4614        .F      MOV      r4,r2
        0x08000ddc:    b09d        ..      SUB      sp,sp,#0x74
        0x08000dde:    22b0        ."      MOVS     r2,#0xb0
        0x08000de0:    eb010141    ..A.    ADD      r1,r1,r1,LSL #1
        0x08000de4:    eb020040    ..@.    ADD      r0,r2,r0,LSL #1
        0x08000de8:    0049        I.      LSLS     r1,r1,#1
        0x08000dea:    f88d006c    ..l.    STRB     r0,[sp,#0x6c]
        0x08000dee:    f001000f    ....    AND      r0,r1,#0xf
        0x08000df2:    f88d006d    ..m.    STRB     r0,[sp,#0x6d]
        0x08000df6:    2010        .       MOVS     r0,#0x10
        0x08000df8:    eb001011    ....    ADD      r0,r0,r1,LSR #4
        0x08000dfc:    f88d006e    ..n.    STRB     r0,[sp,#0x6e]
        0x08000e00:    2200        ."      MOVS     r2,#0
        0x08000e02:    4f23        #O      LDR      r7,[pc,#140] ; [0x8000e90] = 0x8001c4c
        0x08000e04:    e02f        /.      B        0x8000e66 ; draw_run + 142
        0x08000e06:    eb020142    ..B.    ADD      r1,r2,r2,LSL #1
        0x08000e0a:    466d        mF      MOV      r5,sp
        0x08000e0c:    5c98        .\      LDRB     r0,[r3,r2]
        0x08000e0e:    eb050641    ..A.    ADD      r6,r5,r1,LSL #1
        0x08000e12:    2100        .!      MOVS     r1,#0
        0x08000e14:    f1a00530    ..0.    SUB      r5,r0,#0x30
        0x08000e18:    2d09        .-      CMP      r5,#9
        0x08000e1a:    d804        ..      BHI      0x8000e26 ; draw_run + 78
        0x08000e1c:    eb000080    ....    ADD      r0,r0,r0,LSL #2
        0x08000e20:    19c1        ..      ADDS     r1,r0,r7
        0x08000e22:    39f0        .9      SUBS     r1,r1,#0xf0
        0x08000e24:    e013        ..      B        0x8000e4e ; draw_run + 118
        0x08000e26:    f1a00541    ..A.    SUB      r5,r0,#0x41
        0x08000e2a:    2d19        .-      CMP      r5,#0x19
        0x08000e2c:    d805        ..      BHI      0x8000e3a ; draw_run + 98
        0x08000e2e:    eb000080    ....    ADD      r0,r0,r0,LSL #2
        0x08000e32:    19c1        ..      ADDS     r1,r0,r7
        0x08000e34:    f2a11113    ....    SUB      r1,r1,#0x113
        0x08000e38:    e009        ..      B        0x8000e4e ; draw_run + 118
        0x08000e3a:    282b        +(      CMP      r0,#0x2b
        0x08000e3c:    d002        ..      BEQ      0x8000e44 ; draw_run + 108
        0x08000e3e:    282d        -(      CMP      r0,#0x2d
        0x08000e40:    d003        ..      BEQ      0x8000e4a ; draw_run + 114
        0x08000e42:    e004        ..      B        0x8000e4e ; draw_run + 118
        0x08000e44:    4912        .I      LDR      r1,[pc,#72] ; [0x8000e90] = 0x8001c4c
        0x08000e46:    31b4        .1      ADDS     r1,r1,#0xb4
        0x08000e48:    e001        ..      B        0x8000e4e ; draw_run + 118
        0x08000e4a:    4911        .I      LDR      r1,[pc,#68] ; [0x8000e90] = 0x8001c4c
        0x08000e4c:    31b9        .1      ADDS     r1,r1,#0xb9
        0x08000e4e:    2000        .       MOVS     r0,#0
        0x08000e50:    b109        ..      CBZ      r1,0x8000e56 ; draw_run + 126
        0x08000e52:    5c0d        .\      LDRB     r5,[r1,r0]
        0x08000e54:    e000        ..      B        0x8000e58 ; draw_run + 128
        0x08000e56:    2500        .%      MOVS     r5,#0
        0x08000e58:    5435        5T      STRB     r5,[r6,r0]
        0x08000e5a:    1c40        @.      ADDS     r0,r0,#1
        0x08000e5c:    2805        .(      CMP      r0,#5
        0x08000e5e:    d3f7        ..      BCC      0x8000e50 ; draw_run + 120
        0x08000e60:    2000        .       MOVS     r0,#0
        0x08000e62:    7170        pq      STRB     r0,[r6,#5]
        0x08000e64:    1c52        R.      ADDS     r2,r2,#1
        0x08000e66:    42a2        .B      CMP      r2,r4
        0x08000e68:    d3cd        ..      BCC      0x8000e06 ; draw_run + 46
        0x08000e6a:    2203        ."      MOVS     r2,#3
        0x08000e6c:    a91b        ..      ADD      r1,sp,#0x6c
        0x08000e6e:    2000        .       MOVS     r0,#0
        0x08000e70:    f000fdb0    ....    BL       transfer ; 0x80019d4
        0x08000e74:    b150        P.      CBZ      r0,0x8000e8c ; draw_run + 180
        0x08000e76:    eb040044    ..D.    ADD      r0,r4,r4,LSL #1
        0x08000e7a:    0042        B.      LSLS     r2,r0,#1
        0x08000e7c:    4669        iF      MOV      r1,sp
        0x08000e7e:    2040        @       MOVS     r0,#0x40
        0x08000e80:    f000fda8    ....    BL       transfer ; 0x80019d4
        0x08000e84:    b110        ..      CBZ      r0,0x8000e8c ; draw_run + 180
        0x08000e86:    2001        .       MOVS     r0,#1
        0x08000e88:    b01d        ..      ADD      sp,sp,#0x74
        0x08000e8a:    bdf0        ..      POP      {r4-r7,pc}
        0x08000e8c:    2000        .       MOVS     r0,#0
        0x08000e8e:    e7fb        ..      B        0x8000e88 ; draw_run + 176
    $d
        0x08000e90:    08001c4c    L...    DCD    134224972
    $t
    i.encoder
    encoder
        0x08000e94:    490d        .I      LDR      r1,[pc,#52] ; [0x8000ecc] = 0x40013c14
        0x08000e96:    f44f7040    O.@p    MOV      r0,#0x300
        0x08000e9a:    6008        .`      STR      r0,[r1,#0]
        0x08000e9c:    4a0c        .J      LDR      r2,[pc,#48] ; [0x8000ed0] = 0x20000000
        0x08000e9e:    6e50        Pn      LDR      r0,[r2,#0x64]
        0x08000ea0:    2800        .(      CMP      r0,#0
        0x08000ea2:    d012        ..      BEQ      0x8000eca ; encoder + 54
        0x08000ea4:    480b        .H      LDR      r0,[pc,#44] ; [0x8000ed4] = 0x40020000
        0x08000ea6:    6900        .i      LDR      r0,[r0,#0x10]
        0x08000ea8:    6c51        Ql      LDR      r1,[r2,#0x44]
        0x08000eaa:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x08000eae:    ea810300    ....    EOR      r3,r1,r0
        0x08000eb2:    2b03        .+      CMP      r3,#3
        0x08000eb4:    d101        ..      BNE      0x8000eba ; encoder + 38
        0x08000eb6:    2301        .#      MOVS     r3,#1
        0x08000eb8:    6493        .d      STR      r3,[r2,#0x48]
        0x08000eba:    4b07        .K      LDR      r3,[pc,#28] ; [0x8000ed8] = 0x8001c28
        0x08000ebc:    eb000181    ....    ADD      r1,r0,r1,LSL #2
        0x08000ec0:    5659        YV      LDRSB    r1,[r3,r1]
        0x08000ec2:    6c13        .l      LDR      r3,[r2,#0x40]
        0x08000ec4:    4419        .D      ADD      r1,r1,r3
        0x08000ec6:    6411        .d      STR      r1,[r2,#0x40]
        0x08000ec8:    6450        Pd      STR      r0,[r2,#0x44]
        0x08000eca:    4770        pG      BX       lr
    $d
        0x08000ecc:    40013c14    .<.@    DCD    1073822740
        0x08000ed0:    20000000    ...     DCD    536870912
        0x08000ed4:    40020000    ...@    DCD    1073872896
        0x08000ed8:    08001c28    (...    DCD    134224936
    $t
    i.grip_status
    grip_status
        0x08000edc:    f0000006    ....    AND      r0,r0,#6
        0x08000ee0:    2802        .(      CMP      r0,#2
        0x08000ee2:    d004        ..      BEQ      0x8000eee ; grip_status + 18
        0x08000ee4:    2804        .(      CMP      r0,#4
        0x08000ee6:    d004        ..      BEQ      0x8000ef2 ; grip_status + 22
        0x08000ee8:    b128        (.      CBZ      r0,0x8000ef6 ; grip_status + 26
        0x08000eea:    2058        X       MOVS     r0,#0x58
        0x08000eec:    4770        pG      BX       lr
        0x08000eee:    2043        C       MOVS     r0,#0x43
        0x08000ef0:    4770        pG      BX       lr
        0x08000ef2:    204f        O       MOVS     r0,#0x4f
        0x08000ef4:    4770        pG      BX       lr
        0x08000ef6:    202d        -       MOVS     r0,#0x2d
        0x08000ef8:    4770        pG      BX       lr
        0x08000efa:    0000        ..      MOVS     r0,r0
    i.guidance
    guidance
        0x08000efc:    e9d01207    ....    LDRD     r1,r2,[r0,#0x1c]
        0x08000f00:    4011        .@      ANDS     r1,r1,r2
        0x08000f02:    68c2        .h      LDR      r2,[r0,#0xc]
        0x08000f04:    2a1e        .*      CMP      r2,#0x1e
        0x08000f06:    db01        ..      BLT      0x8000f0c ; guidance + 16
        0x08000f08:    a027        '.      ADR      r0,{pc}+0xa0 ; 0x8000fa8
        0x08000f0a:    4770        pG      BX       lr
        0x08000f0c:    6942        Bi      LDR      r2,[r0,#0x14]
        0x08000f0e:    b90a        ..      CBNZ     r2,0x8000f14 ; guidance + 24
        0x08000f10:    6982        .i      LDR      r2,[r0,#0x18]
        0x08000f12:    b1ea        ..      CBZ      r2,0x8000f50 ; guidance + 84
        0x08000f14:    6b42        Bk      LDR      r2,[r0,#0x34]
        0x08000f16:    06d3        ..      LSLS     r3,r2,#27
        0x08000f18:    d401        ..      BMI      0x8000f1e ; guidance + 34
        0x08000f1a:    a026        &.      ADR      r0,{pc}+0x9a ; 0x8000fb4
        0x08000f1c:    4770        pG      BX       lr
        0x08000f1e:    0712        ..      LSLS     r2,r2,#28
        0x08000f20:    d401        ..      BMI      0x8000f26 ; guidance + 42
        0x08000f22:    a027        '.      ADR      r0,{pc}+0x9e ; 0x8000fc0
        0x08000f24:    4770        pG      BX       lr
        0x08000f26:    6980        .i      LDR      r0,[r0,#0x18]
        0x08000f28:    2801        .(      CMP      r0,#1
        0x08000f2a:    d007        ..      BEQ      0x8000f3c ; guidance + 64
        0x08000f2c:    2804        .(      CMP      r0,#4
        0x08000f2e:    ea4f6001    O..`    LSL      r0,r1,#24
        0x08000f32:    d007        ..      BEQ      0x8000f44 ; guidance + 72
        0x08000f34:    2800        .(      CMP      r0,#0
        0x08000f36:    da09        ..      BGE      0x8000f4c ; guidance + 80
        0x08000f38:    a024        $.      ADR      r0,{pc}+0x94 ; 0x8000fcc
        0x08000f3a:    4770        pG      BX       lr
        0x08000f3c:    0608        ..      LSLS     r0,r1,#24
        0x08000f3e:    d4fb        ..      BMI      0x8000f38 ; guidance + 60
        0x08000f40:    a024        $.      ADR      r0,{pc}+0x94 ; 0x8000fd4
        0x08000f42:    4770        pG      BX       lr
        0x08000f44:    2800        .(      CMP      r0,#0
        0x08000f46:    dbf7        ..      BLT      0x8000f38 ; guidance + 60
        0x08000f48:    a025        %.      ADR      r0,{pc}+0x98 ; 0x8000fe0
        0x08000f4a:    4770        pG      BX       lr
        0x08000f4c:    a027        '.      ADR      r0,{pc}+0xa0 ; 0x8000fec
        0x08000f4e:    4770        pG      BX       lr
        0x08000f50:    6902        .i      LDR      r2,[r0,#0x10]
        0x08000f52:    2a02        .*      CMP      r2,#2
        0x08000f54:    d008        ..      BEQ      0x8000f68 ; guidance + 108
        0x08000f56:    2a03        .*      CMP      r2,#3
        0x08000f58:    d008        ..      BEQ      0x8000f6c ; guidance + 112
        0x08000f5a:    2a05        .*      CMP      r2,#5
        0x08000f5c:    d008        ..      BEQ      0x8000f70 ; guidance + 116
        0x08000f5e:    b16a        j.      CBZ      r2,0x8000f7c ; guidance + 128
        0x08000f60:    2a04        .*      CMP      r2,#4
        0x08000f62:    d011        ..      BEQ      0x8000f88 ; guidance + 140
        0x08000f64:    a024        $.      ADR      r0,{pc}+0x94 ; 0x8000ff8
        0x08000f66:    4770        pG      BX       lr
        0x08000f68:    a025        %.      ADR      r0,{pc}+0x98 ; 0x8001000
        0x08000f6a:    4770        pG      BX       lr
        0x08000f6c:    a028        (.      ADR      r0,{pc}+0xa4 ; 0x8001010
        0x08000f6e:    4770        pG      BX       lr
        0x08000f70:    6ac0        .j      LDR      r0,[r0,#0x2c]
        0x08000f72:    b108        ..      CBZ      r0,0x8000f78 ; guidance + 124
        0x08000f74:    a02a        *.      ADR      r0,{pc}+0xac ; 0x8001020
        0x08000f76:    4770        pG      BX       lr
        0x08000f78:    a02c        ,.      ADR      r0,{pc}+0xb4 ; 0x800102c
        0x08000f7a:    4770        pG      BX       lr
        0x08000f7c:    6b00        .k      LDR      r0,[r0,#0x30]
        0x08000f7e:    b108        ..      CBZ      r0,0x8000f84 ; guidance + 136
        0x08000f80:    a02c        ,.      ADR      r0,{pc}+0xb4 ; 0x8001034
        0x08000f82:    4770        pG      BX       lr
        0x08000f84:    a02e        ..      ADR      r0,{pc}+0xbc ; 0x8001040
        0x08000f86:    4770        pG      BX       lr
        0x08000f88:    6a40        @j      LDR      r0,[r0,#0x24]
        0x08000f8a:    b118        ..      CBZ      r0,0x8000f94 ; guidance + 152
        0x08000f8c:    078a        ..      LSLS     r2,r1,#30
        0x08000f8e:    d401        ..      BMI      0x8000f94 ; guidance + 152
        0x08000f90:    a02e        ..      ADR      r0,{pc}+0xbc ; 0x800104c
        0x08000f92:    4770        pG      BX       lr
        0x08000f94:    f0010104    ....    AND      r1,r1,#4
        0x08000f98:    4301        .C      ORRS     r1,r1,r0
        0x08000f9a:    d0f1        ..      BEQ      0x8000f80 ; guidance + 132
        0x08000f9c:    b108        ..      CBZ      r0,0x8000fa2 ; guidance + 166
        0x08000f9e:    a02e        ..      ADR      r0,{pc}+0xba ; 0x8001058
        0x08000fa0:    4770        pG      BX       lr
        0x08000fa2:    a031        1.      ADR      r0,{pc}+0xc6 ; 0x8001068
        0x08000fa4:    4770        pG      BX       lr
    $d
        0x08000fa6:    0000        ..      DCW    0
        0x08000fa8:    43454843    CHEC    DCD    1128613955
        0x08000fac:    494c204b    K LI    DCD    1229725771
        0x08000fb0:    00004b4e    NK..    DCD    19278
        0x08000fb4:    454c4552    RELE    DCD    1162626386
        0x08000fb8:    20455341    ASE     DCD    541414209
        0x08000fbc:    0000324b    K2..    DCD    12875
        0x08000fc0:    454c4552    RELE    DCD    1162626386
        0x08000fc4:    20455341    ASE     DCD    541414209
        0x08000fc8:    0000314b    K1..    DCD    12619
        0x08000fcc:    444e4553    SEND    DCD    1145980243
        0x08000fd0:    00005520     U..    DCD    21792
        0x08000fd4:    43454843    CHEC    DCD    1128613955
        0x08000fd8:    364b204b    K K6    DCD    910893131
        0x08000fdc:    00000000    ....    DCD    0
        0x08000fe0:    43454843    CHEC    DCD    1128613955
        0x08000fe4:    354b204b    K K5    DCD    894115915
        0x08000fe8:    00000000    ....    DCD    0
        0x08000fec:    41454c43    CLEA    DCD    1095060547
        0x08000ff0:    41462052    R FA    DCD    1095114834
        0x08000ff4:    00544c55    ULT.    DCD    5524565
        0x08000ff8:    54494157    WAIT    DCD    1414086999
        0x08000ffc:    00000000    ....    DCD    0
        0x08001000:    53455250    PRES    DCD    1397051984
        0x08001004:    314b2053    S K1    DCD    827007059
        0x08001008:    53414d20     MAS    DCD    1396788512
        0x0800100c:    00524554    TER.    DCD    5391700
        0x08001010:    53455250    PRES    DCD    1397051984
        0x08001014:    354b2053    S K5    DCD    894115923
        0x08001018:    414c5320     SLA    DCD    1095521056
        0x0800101c:    00004556    VE..    DCD    17750
        0x08001020:    4e452047    G EN    DCD    1313153095
        0x08001024:    4c205344    DS L    DCD    1277186884
        0x08001028:    00504f4f    OOP.    DCD    5263183
        0x0800102c:    4e4e5552    RUNN    DCD    1313756498
        0x08001030:    00474e49    ING.    DCD    4673097
        0x08001034:    4e45504f    OPEN    DCD    1313165391
        0x08001038:    544f4220     BOT    DCD    1414480416
        0x0800103c:    00000048    H...    DCD    72
        0x08001040:    444e4553    SEND    DCD    1145980243
        0x08001044:    4f204820     H O    DCD    1327515680
        0x08001048:    00472052    R G.    DCD    4661330
        0x0800104c:    534f4c43    CLOS    DCD    1397705795
        0x08001050:    4f422045    E BO    DCD    1329733701
        0x08001054:    00004854    TH..    DCD    18516
        0x08001058:    444e4553    SEND    DCD    1145980243
        0x0800105c:    4d204720     G M    DCD    1293960992
        0x08001060:    20524f20     OR     DCD    542265120
        0x08001064:    0000004f    O...    DCD    79
        0x08001068:    444e4553    SEND    DCD    1145980243
        0x0800106c:    4f204720     G O    DCD    1327515424
        0x08001070:    00432052    R C.    DCD    4399186
    $t
    i.host_irq
    host_irq
        0x08001074:    b570        p.      PUSH     {r4-r6,lr}
        0x08001076:    4818        .H      LDR      r0,[pc,#96] ; [0x80010d8] = 0x40004400
        0x08001078:    6800        .h      LDR      r0,[r0,#0]
        0x0800107a:    4c18        .L      LDR      r4,[pc,#96] ; [0x80010dc] = 0x40004404
        0x0800107c:    4a18        .J      LDR      r2,[pc,#96] ; [0x80010e0] = 0x20000000
        0x0800107e:    f0100f2f    ../.    TST      r0,#0x2f
        0x08001082:    d012        ..      BEQ      0x80010aa ; host_irq + 54
        0x08001084:    6823        #h      LDR      r3,[r4,#0]
        0x08001086:    6d91        .m      LDR      r1,[r2,#0x58]
        0x08001088:    1c49        I.      ADDS     r1,r1,#1
        0x0800108a:    f001017f    ....    AND      r1,r1,#0x7f
        0x0800108e:    0705        ..      LSLS     r5,r0,#28
        0x08001090:    d102        ..      BNE      0x8001098 ; host_irq + 36
        0x08001092:    6d55        Um      LDR      r5,[r2,#0x54]
        0x08001094:    42a9        .B      CMP      r1,r5
        0x08001096:    d102        ..      BNE      0x800109e ; host_irq + 42
        0x08001098:    2101        .!      MOVS     r1,#1
        0x0800109a:    65d1        .e      STR      r1,[r2,#0x5c]
        0x0800109c:    e005        ..      B        0x80010aa ; host_irq + 54
        0x0800109e:    0685        ..      LSLS     r5,r0,#26
        0x080010a0:    d503        ..      BPL      0x80010aa ; host_irq + 54
        0x080010a2:    4d10        .M      LDR      r5,[pc,#64] ; [0x80010e4] = 0x20000260
        0x080010a4:    6d96        .m      LDR      r6,[r2,#0x58]
        0x080010a6:    55ab        .U      STRB     r3,[r5,r6]
        0x080010a8:    6591        .e      STR      r1,[r2,#0x58]
        0x080010aa:    0600        ..      LSLS     r0,r0,#24
        0x080010ac:    d50b        ..      BPL      0x80010c6 ; host_irq + 82
        0x080010ae:    6e90        .n      LDR      r0,[r2,#0x68]
        0x080010b0:    6ed1        .n      LDR      r1,[r2,#0x6c]
        0x080010b2:    4288        .B      CMP      r0,r1
        0x080010b4:    d008        ..      BEQ      0x80010c8 ; host_irq + 84
        0x080010b6:    480c        .H      LDR      r0,[pc,#48] ; [0x80010e8] = 0x2000036c
        0x080010b8:    6e91        .n      LDR      r1,[r2,#0x68]
        0x080010ba:    5c40        @\      LDRB     r0,[r0,r1]
        0x080010bc:    6020         `      STR      r0,[r4,#0]
        0x080010be:    6e90        .n      LDR      r0,[r2,#0x68]
        0x080010c0:    1c40        @.      ADDS     r0,r0,#1
        0x080010c2:    b2c0        ..      UXTB     r0,r0
        0x080010c4:    6690        .f      STR      r0,[r2,#0x68]
        0x080010c6:    bd70        p.      POP      {r4-r6,pc}
        0x080010c8:    4804        .H      LDR      r0,[pc,#16] ; [0x80010dc] = 0x40004404
        0x080010ca:    3008        .0      ADDS     r0,r0,#8
        0x080010cc:    6801        .h      LDR      r1,[r0,#0]
        0x080010ce:    f0210180    !...    BIC      r1,r1,#0x80
        0x080010d2:    6001        .`      STR      r1,[r0,#0]
        0x080010d4:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x080010d6:    0000        ..      DCW    0
        0x080010d8:    40004400    .D.@    DCD    1073759232
        0x080010dc:    40004404    .D.@    DCD    1073759236
        0x080010e0:    20000000    ...     DCD    536870912
        0x080010e4:    20000260    `..     DCD    536871520
        0x080010e8:    2000036c    l..     DCD    536871788
    $t
    i.init_control
    init_control
        0x080010ec:    4a06        .J      LDR      r2,[pc,#24] ; [0x8001108] = 0x2000012c
        0x080010ee:    2100        .!      MOVS     r1,#0
        0x080010f0:    460b        .F      MOV      r3,r1
        0x080010f2:    5453        ST      STRB     r3,[r2,r1]
        0x080010f4:    1c49        I.      ADDS     r1,r1,#1
        0x080010f6:    29b4        .)      CMP      r1,#0xb4
        0x080010f8:    d3fb        ..      BCC      0x80010f2 ; init_control + 6
        0x080010fa:    4903        .I      LDR      r1,[pc,#12] ; [0x8001108] = 0x2000012c
        0x080010fc:    2208        ."      MOVS     r2,#8
        0x080010fe:    6008        .`      STR      r0,[r1,#0]
        0x08001100:    658a        .e      STR      r2,[r1,#0x58]
        0x08001102:    6788        .g      STR      r0,[r1,#0x78]
        0x08001104:    4770        pG      BX       lr
    $d
        0x08001106:    0000        ..      DCW    0
        0x08001108:    2000012c    ,..     DCD    536871212
    $t
    i.line
    line
        0x0800110c:    b5f0        ..      PUSH     {r4-r7,lr}
        0x0800110e:    4923        #I      LDR      r1,[pc,#140] ; [0x800119c] = 0x20000000
        0x08001110:    6dcb        .m      LDR      r3,[r1,#0x5c]
        0x08001112:    2200        ."      MOVS     r2,#0
        0x08001114:    2501        .%      MOVS     r5,#1
        0x08001116:    b93b        ;.      CBNZ     r3,0x8001128 ; line + 28
        0x08001118:    688b        .h      LDR      r3,[r1,#8]
        0x0800111a:    b13b        ;.      CBZ      r3,0x800112c ; line + 32
        0x0800111c:    690b        .i      LDR      r3,[r1,#0x10]
        0x0800111e:    f2427410    B..t    MOV      r4,#0x2710
        0x08001122:    1ac3        ..      SUBS     r3,r0,r3
        0x08001124:    42a3        .B      CMP      r3,r4
        0x08001126:    d901        ..      BLS      0x800112c ; line + 32
        0x08001128:    60cd        .`      STR      r5,[r1,#0xc]
        0x0800112a:    65ca        .e      STR      r2,[r1,#0x5c]
        0x0800112c:    4b1c        .K      LDR      r3,[pc,#112] ; [0x80011a0] = 0x20000084
        0x0800112e:    6d4c        Lm      LDR      r4,[r1,#0x54]
        0x08001130:    6d8e        .m      LDR      r6,[r1,#0x58]
        0x08001132:    42b4        .B      CMP      r4,r6
        0x08001134:    d030        0.      BEQ      0x8001198 ; line + 140
        0x08001136:    4c1b        .L      LDR      r4,[pc,#108] ; [0x80011a4] = 0x20000260
        0x08001138:    6d4e        Nm      LDR      r6,[r1,#0x54]
        0x0800113a:    5da4        .]      LDRB     r4,[r4,r6]
        0x0800113c:    6d4e        Nm      LDR      r6,[r1,#0x54]
        0x0800113e:    1c76        v.      ADDS     r6,r6,#1
        0x08001140:    f006067f    ....    AND      r6,r6,#0x7f
        0x08001144:    654e        Ne      STR      r6,[r1,#0x54]
        0x08001146:    6108        .a      STR      r0,[r1,#0x10]
        0x08001148:    2c0d        .,      CMP      r4,#0xd
        0x0800114a:    d00b        ..      BEQ      0x8001164 ; line + 88
        0x0800114c:    2c0a        .,      CMP      r4,#0xa
        0x0800114e:    d009        ..      BEQ      0x8001164 ; line + 88
        0x08001150:    f1a40620    .. .    SUB      r6,r4,#0x20
        0x08001154:    4637        7F      MOV      r7,r6
        0x08001156:    2e5f        _.      CMP      r6,#0x5f
        0x08001158:    d202        ..      BCS      0x8001160 ; line + 84
        0x0800115a:    688e        .h      LDR      r6,[r1,#8]
        0x0800115c:    2e47        G.      CMP      r6,#0x47
        0x0800115e:    d311        ..      BCC      0x8001184 ; line + 120
        0x08001160:    60cd        .`      STR      r5,[r1,#0xc]
        0x08001162:    e7e4        ..      B        0x800112e ; line + 34
        0x08001164:    688c        .h      LDR      r4,[r1,#8]
        0x08001166:    551a        .U      STRB     r2,[r3,r4]
        0x08001168:    608a        .`      STR      r2,[r1,#8]
        0x0800116a:    68cc        .h      LDR      r4,[r1,#0xc]
        0x0800116c:    b944        D.      CBNZ     r4,0x8001180 ; line + 116
        0x0800116e:    781c        .x      LDRB     r4,[r3,#0]
        0x08001170:    b134        4.      CBZ      r4,0x8001180 ; line + 116
        0x08001172:    6f08        .o      LDR      r0,[r1,#0x70]
        0x08001174:    1c40        @.      ADDS     r0,r0,#1
        0x08001176:    6708        .g      STR      r0,[r1,#0x70]
        0x08001178:    b2e0        ..      UXTB     r0,r4
        0x0800117a:    6748        Hg      STR      r0,[r1,#0x74]
        0x0800117c:    4808        .H      LDR      r0,[pc,#32] ; [0x80011a0] = 0x20000084
        0x0800117e:    bdf0        ..      POP      {r4-r7,pc}
        0x08001180:    60ca        .`      STR      r2,[r1,#0xc]
        0x08001182:    e7d4        ..      B        0x800112e ; line + 34
        0x08001184:    f1a40c61    ..a.    SUB      r12,r4,#0x61
        0x08001188:    f1bc0f19    ....    CMP      r12,#0x19
        0x0800118c:    d800        ..      BHI      0x8001190 ; line + 132
        0x0800118e:    463c        <F      MOV      r4,r7
        0x08001190:    559c        .U      STRB     r4,[r3,r6]
        0x08001192:    1c76        v.      ADDS     r6,r6,#1
        0x08001194:    608e        .`      STR      r6,[r1,#8]
        0x08001196:    e7ca        ..      B        0x800112e ; line + 34
        0x08001198:    2000        .       MOVS     r0,#0
        0x0800119a:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x0800119c:    20000000    ...     DCD    536870912
        0x080011a0:    20000084    ...     DCD    536871044
        0x080011a4:    20000260    `..     DCD    536871520
    $t
    i.link_irq
    link_irq
        0x080011a8:    b570        p.      PUSH     {r4-r6,lr}
        0x080011aa:    4b14        .K      LDR      r3,[pc,#80] ; [0x80011fc] = 0x40011000
        0x080011ac:    6818        .h      LDR      r0,[r3,#0]
        0x080011ae:    4a14        .J      LDR      r2,[pc,#80] ; [0x8001200] = 0x20000000
        0x080011b0:    f0100f2f    ../.    TST      r0,#0x2f
        0x080011b4:    d00d        ..      BEQ      0x80011d2 ; link_irq + 42
        0x080011b6:    685c        \h      LDR      r4,[r3,#4]
        0x080011b8:    6d11        .m      LDR      r1,[r2,#0x50]
        0x080011ba:    1c49        I.      ADDS     r1,r1,#1
        0x080011bc:    f001017f    ....    AND      r1,r1,#0x7f
        0x080011c0:    0705        ..      LSLS     r5,r0,#28
        0x080011c2:    d106        ..      BNE      0x80011d2 ; link_irq + 42
        0x080011c4:    6cd5        .l      LDR      r5,[r2,#0x4c]
        0x080011c6:    42a9        .B      CMP      r1,r5
        0x080011c8:    d003        ..      BEQ      0x80011d2 ; link_irq + 42
        0x080011ca:    4d0e        .M      LDR      r5,[pc,#56] ; [0x8001204] = 0x200001e0
        0x080011cc:    6d16        .m      LDR      r6,[r2,#0x50]
        0x080011ce:    55ac        .U      STRB     r4,[r5,r6]
        0x080011d0:    6511        .e      STR      r1,[r2,#0x50]
        0x080011d2:    0600        ..      LSLS     r0,r0,#24
        0x080011d4:    d510        ..      BPL      0x80011f8 ; link_irq + 80
        0x080011d6:    6850        Ph      LDR      r0,[r2,#4]
        0x080011d8:    2814        .(      CMP      r0,#0x14
        0x080011da:    d20d        ..      BCS      0x80011f8 ; link_irq + 80
        0x080011dc:    6850        Ph      LDR      r0,[r2,#4]
        0x080011de:    490a        .I      LDR      r1,[pc,#40] ; [0x8001208] = 0x200002e0
        0x080011e0:    4401        .D      ADD      r1,r1,r0
        0x080011e2:    1c40        @.      ADDS     r0,r0,#1
        0x080011e4:    6050        P`      STR      r0,[r2,#4]
        0x080011e6:    7808        .x      LDRB     r0,[r1,#0]
        0x080011e8:    6058        X`      STR      r0,[r3,#4]
        0x080011ea:    6850        Ph      LDR      r0,[r2,#4]
        0x080011ec:    2814        .(      CMP      r0,#0x14
        0x080011ee:    d103        ..      BNE      0x80011f8 ; link_irq + 80
        0x080011f0:    68d8        .h      LDR      r0,[r3,#0xc]
        0x080011f2:    f0200080     ...    BIC      r0,r0,#0x80
        0x080011f6:    60d8        .`      STR      r0,[r3,#0xc]
        0x080011f8:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x080011fa:    0000        ..      DCW    0
        0x080011fc:    40011000    ...@    DCD    1073811456
        0x08001200:    20000000    ...     DCD    536870912
        0x08001204:    200001e0    ...     DCD    536871392
        0x08001208:    200002e0    ...     DCD    536871648
    $t
    i.main
    main
        0x0800120c:    f000f88a    ....    BL       node_init ; 0x8001324
        0x08001210:    f000f804    ....    BL       node_banner ; 0x800121c
        0x08001214:    f000f830    ..0.    BL       node_foreground ; 0x8001278
        0x08001218:    e7fc        ..      B        0x8001214 ; main + 8
        0x0800121a:    0000        ..      MOVS     r0,r0
    i.node_banner
    node_banner
        0x0800121c:    a001        ..      ADR      r0,{pc}+8 ; 0x8001224
        0x0800121e:    f000b80b    ....    B.W      node_console ; 0x8001238
    $d
        0x08001222:    0000        ..      DCW    0
        0x08001224:    5453414d    MAST    DCD    1414742349
        0x08001228:    52205245    ER R    DCD    1377849925
        0x0800122c:    59444145    EADY    DCD    1497645381
        0x08001230:    52415520     UAR    DCD    1380013344
        0x08001234:    000a0d54    T...    DCD    658772
    $t
    i.node_console
    node_console
        0x08001238:    b510        ..      PUSH     {r4,lr}
        0x0800123a:    4c0c        .L      LDR      r4,[pc,#48] ; [0x800126c] = 0x20000000
        0x0800123c:    6ee1        .n      LDR      r1,[r4,#0x6c]
        0x0800123e:    4b0c        .K      LDR      r3,[pc,#48] ; [0x8001270] = 0x2000036c
        0x08001240:    e008        ..      B        0x8001254 ; node_console + 28
        0x08001242:    545a        ZT      STRB     r2,[r3,r1]
        0x08001244:    1c49        I.      ADDS     r1,r1,#1
        0x08001246:    6ea2        .n      LDR      r2,[r4,#0x68]
        0x08001248:    b2c9        ..      UXTB     r1,r1
        0x0800124a:    1c40        @.      ADDS     r0,r0,#1
        0x0800124c:    4291        .B      CMP      r1,r2
        0x0800124e:    d101        ..      BNE      0x8001254 ; node_console + 28
        0x08001250:    2000        .       MOVS     r0,#0
        0x08001252:    bd10        ..      POP      {r4,pc}
        0x08001254:    7802        .x      LDRB     r2,[r0,#0]
        0x08001256:    2a00        .*      CMP      r2,#0
        0x08001258:    d1f3        ..      BNE      0x8001242 ; node_console + 10
        0x0800125a:    66e1        .f      STR      r1,[r4,#0x6c]
        0x0800125c:    4805        .H      LDR      r0,[pc,#20] ; [0x8001274] = 0x4000440c
        0x0800125e:    6801        .h      LDR      r1,[r0,#0]
        0x08001260:    f0410180    A...    ORR      r1,r1,#0x80
        0x08001264:    6001        .`      STR      r1,[r0,#0]
        0x08001266:    2001        .       MOVS     r0,#1
        0x08001268:    bd10        ..      POP      {r4,pc}
    $d
        0x0800126a:    0000        ..      DCW    0
        0x0800126c:    20000000    ...     DCD    536870912
        0x08001270:    2000036c    l..     DCD    536871788
        0x08001274:    4000440c    .D.@    DCD    1073759244
    $t
    i.node_foreground
    node_foreground
        0x08001278:    b530        0.      PUSH     {r4,r5,lr}
        0x0800127a:    4c1f        .L      LDR      r4,[pc,#124] ; [0x80012f8] = 0x20000000
        0x0800127c:    b093        ..      SUB      sp,sp,#0x4c
        0x0800127e:    6b60        `k      LDR      r0,[r4,#0x34]
        0x08001280:    b9c0        ..      CBNZ     r0,0x80012b4 ; node_foreground + 60
        0x08001282:    6fa0        .o      LDR      r0,[r4,#0x78]
        0x08001284:    b1b0        ..      CBZ      r0,0x80012b4 ; node_foreground + 60
        0x08001286:    a01d        ..      ADR      r0,{pc}+0x76 ; 0x80012fc
        0x08001288:    ad0f        ..      ADD      r5,sp,#0x3c
        0x0800128a:    c80f        ..      LDM      r0,{r0-r3}
        0x0800128c:    e885000f    ....    STM      r5,{r0-r3}
        0x08001290:    6fa1        .o      LDR      r1,[r4,#0x78]
        0x08001292:    2000        .       MOVS     r0,#0
        0x08001294:    aa0f        ..      ADD      r2,sp,#0x3c
        0x08001296:    f001030f    ....    AND      r3,r1,#0xf
        0x0800129a:    a51c        ..      ADR      r5,{pc}+0x72 ; 0x800130c
        0x0800129c:    0909        ..      LSRS     r1,r1,#4
        0x0800129e:    5ceb        .\      LDRB     r3,[r5,r3]
        0x080012a0:    f1c0050b    ....    RSB      r5,r0,#0xb
        0x080012a4:    1c40        @.      ADDS     r0,r0,#1
        0x080012a6:    5553        SU      STRB     r3,[r2,r5]
        0x080012a8:    2808        .(      CMP      r0,#8
        0x080012aa:    d3f4        ..      BCC      0x8001296 ; node_foreground + 30
        0x080012ac:    4610        .F      MOV      r0,r2
        0x080012ae:    f7ffffc3    ....    BL       node_console ; 0x8001238
        0x080012b2:    6360        `c      STR      r0,[r4,#0x34]
        0x080012b4:    6e20         n      LDR      r0,[r4,#0x60]
        0x080012b6:    6ba1        .k      LDR      r1,[r4,#0x38]
        0x080012b8:    1a40        @.      SUBS     r0,r0,r1
        0x080012ba:    d413        ..      BMI      0x80012e4 ; node_foreground + 108
        0x080012bc:    4668        hF      MOV      r0,sp
        0x080012be:    f000fa83    ....    BL       snapshot ; 0x80017c8
        0x080012c2:    4917        .I      LDR      r1,[pc,#92] ; [0x8001320] = 0x200000e0
        0x080012c4:    4668        hF      MOV      r0,sp
        0x080012c6:    f000fa05    ....    BL       render ; 0x80016d4
        0x080012ca:    980e        ..      LDR      r0,[sp,#0x38]
        0x080012cc:    30c8        .0      ADDS     r0,r0,#0xc8
        0x080012ce:    63a0        .c      STR      r0,[r4,#0x38]
        0x080012d0:    980e        ..      LDR      r0,[sp,#0x38]
        0x080012d2:    6be1        .k      LDR      r1,[r4,#0x3c]
        0x080012d4:    1a40        @.      SUBS     r0,r0,r1
        0x080012d6:    d405        ..      BMI      0x80012e4 ; node_foreground + 108
        0x080012d8:    4811        .H      LDR      r0,[pc,#68] ; [0x8001320] = 0x200000e0
        0x080012da:    f000fc11    ....    BL       uart_status ; 0x8001b00
        0x080012de:    980e        ..      LDR      r0,[sp,#0x38]
        0x080012e0:    30c8        .0      ADDS     r0,r0,#0xc8
        0x080012e2:    63e0        .c      STR      r0,[r4,#0x3c]
        0x080012e4:    6e20         n      LDR      r0,[r4,#0x60]
        0x080012e6:    2828        ((      CMP      r0,#0x28
        0x080012e8:    d303        ..      BCC      0x80012f2 ; node_foreground + 122
        0x080012ea:    490d        .I      LDR      r1,[pc,#52] ; [0x8001320] = 0x200000e0
        0x080012ec:    6e20         n      LDR      r0,[r4,#0x60]
        0x080012ee:    f000f8d1    ....    BL       oled_service ; 0x8001494
        0x080012f2:    bf30        0.      WFI      
        0x080012f4:    b013        ..      ADD      sp,sp,#0x4c
        0x080012f6:    bd30        0.      POP      {r4,r5,pc}
    $d
        0x080012f8:    20000000    ...     DCD    536870912
        0x080012fc:    20435040    @PC     DCD    541282368
        0x08001300:    30303030    0000    DCD    808464432
        0x08001304:    30303030    0000    DCD    808464432
        0x08001308:    00000a0d    ....    DCD    2573
        0x0800130c:    33323130    0123    DCD    858927408
        0x08001310:    37363534    4567    DCD    926299444
        0x08001314:    42413938    89AB    DCD    1111570744
        0x08001318:    46454443    CDEF    DCD    1178944579
        0x0800131c:    00000000    ....    DCD    0
        0x08001320:    200000e0    ...     DCD    536871136
    $t
    i.node_init
    node_init
        0x08001324:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08001326:    483b        ;H      LDR      r0,[pc,#236] ; [0x8001414] = 0x40023830
        0x08001328:    6801        .h      LDR      r1,[r0,#0]
        0x0800132a:    f0410103    A...    ORR      r1,r1,#3
        0x0800132e:    6001        .`      STR      r1,[r0,#0]
        0x08001330:    4838        8H      LDR      r0,[pc,#224] ; [0x8001414] = 0x40023830
        0x08001332:    3010        .0      ADDS     r0,r0,#0x10
        0x08001334:    6801        .h      LDR      r1,[r0,#0]
        0x08001336:    f0411102    A...    ORR      r1,r1,#0x20002
        0x0800133a:    6001        .`      STR      r1,[r0,#0]
        0x0800133c:    1d00        ..      ADDS     r0,r0,#4
        0x0800133e:    6801        .h      LDR      r1,[r0,#0]
        0x08001340:    f2440210    D...    MOV      r2,#0x4010
        0x08001344:    4311        .C      ORRS     r1,r1,r2
        0x08001346:    6001        .`      STR      r1,[r0,#0]
        0x08001348:    6800        .h      LDR      r0,[r0,#0]
        0x0800134a:    4934        4I      LDR      r1,[pc,#208] ; [0x800141c] = 0x40020000
        0x0800134c:    4832        2H      LDR      r0,[pc,#200] ; [0x8001418] = 0x2007700
        0x0800134e:    6208        .b      STR      r0,[r1,#0x20]
        0x08001350:    4a33        3J      LDR      r2,[pc,#204] ; [0x8001420] = 0x40020420
        0x08001352:    0400        ..      LSLS     r0,r0,#16
        0x08001354:    6010        .`      STR      r0,[r2,#0]
        0x08001356:    2500        .%      MOVS     r5,#0
        0x08001358:    60cd        .`      STR      r5,[r1,#0xc]
        0x0800135a:    4831        1H      LDR      r0,[pc,#196] ; [0x8001420] = 0x40020420
        0x0800135c:    3814        .8      SUBS     r0,r0,#0x14
        0x0800135e:    6005        .`      STR      r5,[r0,#0]
        0x08001360:    4830        0H      LDR      r0,[pc,#192] ; [0x8001424] = 0x400020a1
        0x08001362:    6008        .`      STR      r0,[r1,#0]
        0x08001364:    4a2e        .J      LDR      r2,[pc,#184] ; [0x8001420] = 0x40020420
        0x08001366:    f44f40c0    O..@    MOV      r0,#0x6000
        0x0800136a:    3a08        .:      SUBS     r2,r2,#8
        0x0800136c:    6010        .`      STR      r0,[r2,#0]
        0x0800136e:    4a2c        ,J      LDR      r2,[pc,#176] ; [0x8001420] = 0x40020420
        0x08001370:    3a1c        .:      SUBS     r2,r2,#0x1c
        0x08001372:    6010        .`      STR      r0,[r2,#0]
        0x08001374:    1f12        ..      SUBS     r2,r2,#4
        0x08001376:    482c        ,H      LDR      r0,[pc,#176] ; [0x8001428] = 0x1414a005
        0x08001378:    6010        .`      STR      r0,[r2,#0]
        0x0800137a:    4a2c        ,J      LDR      r2,[pc,#176] ; [0x800142c] = 0x40000428
        0x0800137c:    200f        .       MOVS     r0,#0xf
        0x0800137e:    6010        .`      STR      r0,[r2,#0]
        0x08001380:    1d12        ..      ADDS     r2,r2,#4
        0x08001382:    f24030e7    @..0    MOV      r0,#0x3e7
        0x08001386:    6010        .`      STR      r0,[r2,#0]
        0x08001388:    4a28        (J      LDR      r2,[pc,#160] ; [0x800142c] = 0x40000428
        0x0800138a:    1c40        @.      ADDS     r0,r0,#1
        0x0800138c:    320c        .2      ADDS     r2,r2,#0xc
        0x0800138e:    6010        .`      STR      r0,[r2,#0]
        0x08001390:    4a26        &J      LDR      r2,[pc,#152] ; [0x800142c] = 0x40000428
        0x08001392:    2068        h       MOVS     r0,#0x68
        0x08001394:    3a10        .:      SUBS     r2,r2,#0x10
        0x08001396:    6010        .`      STR      r0,[r2,#0]
        0x08001398:    2601        .&      MOVS     r6,#1
        0x0800139a:    1f10        ..      SUBS     r0,r2,#4
        0x0800139c:    6006        .`      STR      r6,[r0,#0]
        0x0800139e:    4823        #H      LDR      r0,[pc,#140] ; [0x800142c] = 0x40000428
        0x080013a0:    3808        .8      SUBS     r0,r0,#8
        0x080013a2:    6006        .`      STR      r6,[r0,#0]
        0x080013a4:    4a21        !J      LDR      r2,[pc,#132] ; [0x800142c] = 0x40000428
        0x080013a6:    2081        .       MOVS     r0,#0x81
        0x080013a8:    3a28        (:      SUBS     r2,r2,#0x28
        0x080013aa:    6010        .`      STR      r0,[r2,#0]
        0x080013ac:    4a20         J      LDR      r2,[pc,#128] ; [0x8001430] = 0x40011000
        0x080013ae:    208b        .       MOVS     r0,#0x8b
        0x080013b0:    6090        .`      STR      r0,[r2,#8]
        0x080013b2:    4b20         K      LDR      r3,[pc,#128] ; [0x8001434] = 0x40004408
        0x080013b4:    f2406083    @..`    MOV      r0,#0x683
        0x080013b8:    6018        .`      STR      r0,[r3,#0]
        0x080013ba:    1d1b        ..      ADDS     r3,r3,#4
        0x080013bc:    f242002c    B.,.    MOV      r0,#0x202c
        0x080013c0:    6018        .`      STR      r0,[r3,#0]
        0x080013c2:    60d0        .`      STR      r0,[r2,#0xc]
        0x080013c4:    6908        .i      LDR      r0,[r1,#0x10]
        0x080013c6:    4f1c        .O      LDR      r7,[pc,#112] ; [0x8001438] = 0x20000000
        0x080013c8:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x080013cc:    491b        .I      LDR      r1,[pc,#108] ; [0x800143c] = 0x40013c0c
        0x080013ce:    6478        xd      STR      r0,[r7,#0x44]
        0x080013d0:    f44f7040    O.@p    MOV      r0,#0x300
        0x080013d4:    6008        .`      STR      r0,[r1,#0]
        0x080013d6:    1f09        ..      SUBS     r1,r1,#4
        0x080013d8:    6008        .`      STR      r0,[r1,#0]
        0x080013da:    4918        .I      LDR      r1,[pc,#96] ; [0x800143c] = 0x40013c0c
        0x080013dc:    3108        .1      ADDS     r1,r1,#8
        0x080013de:    6008        .`      STR      r0,[r1,#0]
        0x080013e0:    4916        .I      LDR      r1,[pc,#88] ; [0x800143c] = 0x40013c0c
        0x080013e2:    390c        .9      SUBS     r1,r1,#0xc
        0x080013e4:    6008        .`      STR      r0,[r1,#0]
        0x080013e6:    f04f24e0    O..$    MOV      r4,#0xe000e000
        0x080013ea:    05f0        ..      LSLS     r0,r6,#23
        0x080013ec:    f8c40100    ....    STR      r0,[r4,#0x100]
        0x080013f0:    2060        `       MOVS     r0,#0x60
        0x080013f2:    f8c40104    ....    STR      r0,[r4,#0x104]
        0x080013f6:    2001        .       MOVS     r0,#1
        0x080013f8:    f7fffe78    ..x.    BL       init_control ; 0x80010ec
        0x080013fc:    667e        ~f      STR      r6,[r7,#0x64]
        0x080013fe:    4910        .I      LDR      r1,[pc,#64] ; [0x8001440] = 0xe000ed20
        0x08001400:    04a0        ..      LSLS     r0,r4,#18
        0x08001402:    6008        .`      STR      r0,[r1,#0]
        0x08001404:    f643607f    C..`    MOV      r0,#0x3e7f
        0x08001408:    6160        `a      STR      r0,[r4,#0x14]
        0x0800140a:    61a5        .a      STR      r5,[r4,#0x18]
        0x0800140c:    2007        .       MOVS     r0,#7
        0x0800140e:    6120         a      STR      r0,[r4,#0x10]
        0x08001410:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x08001412:    0000        ..      DCW    0
        0x08001414:    40023830    08.@    DCD    1073887280
        0x08001418:    02007700    .w..    DCD    33584896
        0x0800141c:    40020000    ...@    DCD    1073872896
        0x08001420:    40020420     ..@    DCD    1073873952
        0x08001424:    400020a1    . .@    DCD    1073750177
        0x08001428:    1414a005    ....    DCD    336896005
        0x0800142c:    40000428    (..@    DCD    1073742888
        0x08001430:    40011000    ...@    DCD    1073811456
        0x08001434:    40004408    .D.@    DCD    1073759240
        0x08001438:    20000000    ...     DCD    536870912
        0x0800143c:    40013c0c    .<.@    DCD    1073822732
        0x08001440:    e000ed20     ...    DCD    3758157088
    $t
    i.number
    number
        0x08001444:    b530        0.      PUSH     {r4,r5,lr}
        0x08001446:    2900        .)      CMP      r1,#0
        0x08001448:    da02        ..      BGE      0x8001450 ; number + 12
        0x0800144a:    f04f022d    O.-.    MOV      r2,#0x2d
        0x0800144e:    e001        ..      B        0x8001454 ; number + 16
        0x08001450:    f04f022b    O.+.    MOV      r2,#0x2b
        0x08001454:    f8002b01    ...+    STRB     r2,[r0],#1
        0x08001458:    da01        ..      BGE      0x800145e ; number + 26
        0x0800145a:    f1c10100    ....    RSB      r1,r1,#0
        0x0800145e:    4a0b        .J      LDR      r2,[pc,#44] ; [0x800148c] = 0x1869f
        0x08001460:    4291        .B      CMP      r1,r2
        0x08001462:    d900        ..      BLS      0x8001466 ; number + 34
        0x08001464:    4611        .F      MOV      r1,r2
        0x08001466:    4d0a        .M      LDR      r5,[pc,#40] ; [0x8001490] = 0x8001c38
        0x08001468:    2300        .#      MOVS     r3,#0
        0x0800146a:    2230        0"      MOVS     r2,#0x30
        0x0800146c:    f8554023    U.#@    LDR      r4,[r5,r3,LSL #2]
        0x08001470:    e002        ..      B        0x8001478 ; number + 52
        0x08001472:    1b09        ..      SUBS     r1,r1,r4
        0x08001474:    1c52        R.      ADDS     r2,r2,#1
        0x08001476:    b2d2        ..      UXTB     r2,r2
        0x08001478:    428c        .B      CMP      r4,r1
        0x0800147a:    d9fa        ..      BLS      0x8001472 ; number + 46
        0x0800147c:    1c5b        [.      ADDS     r3,r3,#1
        0x0800147e:    f8002b01    ...+    STRB     r2,[r0],#1
        0x08001482:    2b05        .+      CMP      r3,#5
        0x08001484:    d3f1        ..      BCC      0x800146a ; number + 38
        0x08001486:    2100        .!      MOVS     r1,#0
        0x08001488:    7001        .p      STRB     r1,[r0,#0]
        0x0800148a:    bd30        0.      POP      {r4,r5,pc}
    $d
        0x0800148c:    0001869f    ....    DCD    99999
        0x08001490:    08001c38    8...    DCD    134224952
    $t
    i.oled_service
    oled_service
        0x08001494:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08001498:    4607        .F      MOV      r7,r0
        0x0800149a:    4841        AH      LDR      r0,[pc,#260] ; [0x80015a0] = 0x2000007c
        0x0800149c:    460b        .F      MOV      r3,r1
        0x0800149e:    b086        ..      SUB      sp,sp,#0x18
        0x080014a0:    6841        Ah      LDR      r1,[r0,#4]
        0x080014a2:    1a79        y.      SUBS     r1,r7,r1
        0x080014a4:    d437        7.      BMI      0x8001516 ; oled_service + 130
        0x080014a6:    4680        .F      MOV      r8,r0
        0x080014a8:    6800        .h      LDR      r0,[r0,#0]
        0x080014aa:    4e3e        >N      LDR      r6,[pc,#248] ; [0x80015a4] = 0x2000046c
        0x080014ac:    f44f7afa    O..z    MOV      r10,#0x1f4
        0x080014b0:    b160        `.      CBZ      r0,0x80014cc ; oled_service + 56
        0x080014b2:    f04f0c00    O...    MOV      r12,#0
        0x080014b6:    466a        jF      MOV      r2,sp
        0x080014b8:    eb0c004c    ..L.    ADD      r0,r12,r12,LSL #1
        0x080014bc:    eb00100c    ....    ADD      r0,r0,r12,LSL #4
        0x080014c0:    18c1        ..      ADDS     r1,r0,r3
        0x080014c2:    2000        .       MOVS     r0,#0
        0x080014c4:    780c        .x      LDRB     r4,[r1,#0]
        0x080014c6:    b34c        L.      CBZ      r4,0x800151c ; oled_service + 136
        0x080014c8:    1c49        I.      ADDS     r1,r1,#1
        0x080014ca:    e028        (.      B        0x800151e ; oled_service + 138
        0x080014cc:    221a        ."      MOVS     r2,#0x1a
        0x080014ce:    4936        6I      LDR      r1,[pc,#216] ; [0x80015a8] = 0x8001d0a
        0x080014d0:    2000        .       MOVS     r0,#0
        0x080014d2:    f000fa7f    ....    BL       transfer ; 0x80019d4
        0x080014d6:    f8c80000    ....    STR      r0,[r8,#0]
        0x080014da:    2800        .(      CMP      r0,#0
        0x080014dc:    d002        ..      BEQ      0x80014e4 ; oled_service + 80
        0x080014de:    f04f0001    O...    MOV      r0,#1
        0x080014e2:    e000        ..      B        0x80014e6 ; oled_service + 82
        0x080014e4:    4650        PF      MOV      r0,r10
        0x080014e6:    4438        8D      ADD      r0,r0,r7
        0x080014e8:    f8c80004    ....    STR      r0,[r8,#4]
        0x080014ec:    d013        ..      BEQ      0x8001516 ; oled_service + 130
        0x080014ee:    f04f0100    O...    MOV      r1,#0
        0x080014f2:    f04f0301    O...    MOV      r3,#1
        0x080014f6:    eb0102c1    ....    ADD      r2,r1,r1,LSL #3
        0x080014fa:    f04f0000    O...    MOV      r0,#0
        0x080014fe:    eb060242    ..B.    ADD      r2,r6,r2,LSL #1
        0x08001502:    5c14        .\      LDRB     r4,[r2,r0]
        0x08001504:    b104        ..      CBZ      r4,0x8001508 ; oled_service + 116
        0x08001506:    5413        .T      STRB     r3,[r2,r0]
        0x08001508:    f1000001    ....    ADD      r0,r0,#1
        0x0800150c:    2812        .(      CMP      r0,#0x12
        0x0800150e:    d3f8        ..      BCC      0x8001502 ; oled_service + 110
        0x08001510:    1c49        I.      ADDS     r1,r1,#1
        0x08001512:    2904        .)      CMP      r1,#4
        0x08001514:    d3ef        ..      BCC      0x80014f6 ; oled_service + 98
        0x08001516:    b006        ..      ADD      sp,sp,#0x18
        0x08001518:    e8bd87f0    ....    POP      {r4-r10,pc}
        0x0800151c:    2420         $      MOVS     r4,#0x20
        0x0800151e:    5414        .T      STRB     r4,[r2,r0]
        0x08001520:    1c40        @.      ADDS     r0,r0,#1
        0x08001522:    2812        .(      CMP      r0,#0x12
        0x08001524:    d3ce        ..      BCC      0x80014c4 ; oled_service + 48
        0x08001526:    eb0c00cc    ....    ADD      r0,r12,r12,LSL #3
        0x0800152a:    2400        .$      MOVS     r4,#0
        0x0800152c:    eb060540    ..@.    ADD      r5,r6,r0,LSL #1
        0x08001530:    5d11        .]      LDRB     r1,[r2,r4]
        0x08001532:    5d28        (]      LDRB     r0,[r5,r4]
        0x08001534:    b900        ..      CBNZ     r0,0x8001538 ; oled_service + 164
        0x08001536:    2020                MOVS     r0,#0x20
        0x08001538:    4281        .B      CMP      r1,r0
        0x0800153a:    d102        ..      BNE      0x8001542 ; oled_service + 174
        0x0800153c:    1c64        d.      ADDS     r4,r4,#1
        0x0800153e:    2c12        .,      CMP      r4,#0x12
        0x08001540:    d3f6        ..      BCC      0x8001530 ; oled_service + 156
        0x08001542:    2c12        .,      CMP      r4,#0x12
        0x08001544:    d001        ..      BEQ      0x800154a ; oled_service + 182
        0x08001546:    1c66        f.      ADDS     r6,r4,#1
        0x08001548:    e00f        ..      B        0x800156a ; oled_service + 214
        0x0800154a:    f10c0c01    ....    ADD      r12,r12,#1
        0x0800154e:    f1bc0f04    ....    CMP      r12,#4
        0x08001552:    d3b1        ..      BCC      0x80014b8 ; oled_service + 36
        0x08001554:    3719        .7      ADDS     r7,r7,#0x19
        0x08001556:    f8c87004    ...p    STR      r7,[r8,#4]
        0x0800155a:    e7dc        ..      B        0x8001516 ; oled_service + 130
        0x0800155c:    5d91        .]      LDRB     r1,[r2,r6]
        0x0800155e:    5da8        .]      LDRB     r0,[r5,r6]
        0x08001560:    b900        ..      CBNZ     r0,0x8001564 ; oled_service + 208
        0x08001562:    2020                MOVS     r0,#0x20
        0x08001564:    4281        .B      CMP      r1,r0
        0x08001566:    d002        ..      BEQ      0x800156e ; oled_service + 218
        0x08001568:    1c76        v.      ADDS     r6,r6,#1
        0x0800156a:    2e12        ..      CMP      r6,#0x12
        0x0800156c:    d3f6        ..      BCC      0x800155c ; oled_service + 200
        0x0800156e:    4691        .F      MOV      r9,r2
        0x08001570:    1913        ..      ADDS     r3,r2,r4
        0x08001572:    1b32        2.      SUBS     r2,r6,r4
        0x08001574:    4621        !F      MOV      r1,r4
        0x08001576:    4660        `F      MOV      r0,r12
        0x08001578:    f7fffc2e    ....    BL       draw_run ; 0x8000dd8
        0x0800157c:    f8c80000    ....    STR      r0,[r8,#0]
        0x08001580:    b148        H.      CBZ      r0,0x8001596 ; oled_service + 258
        0x08001582:    4649        IF      MOV      r1,r9
        0x08001584:    42b4        .B      CMP      r4,r6
        0x08001586:    d203        ..      BCS      0x8001590 ; oled_service + 252
        0x08001588:    5d0b        .]      LDRB     r3,[r1,r4]
        0x0800158a:    552b        +U      STRB     r3,[r5,r4]
        0x0800158c:    1c64        d.      ADDS     r4,r4,#1
        0x0800158e:    e7f9        ..      B        0x8001584 ; oled_service + 240
        0x08001590:    b108        ..      CBZ      r0,0x8001596 ; oled_service + 258
        0x08001592:    2001        .       MOVS     r0,#1
        0x08001594:    e000        ..      B        0x8001598 ; oled_service + 260
        0x08001596:    4650        PF      MOV      r0,r10
        0x08001598:    4438        8D      ADD      r0,r0,r7
        0x0800159a:    f8c80004    ....    STR      r0,[r8,#4]
        0x0800159e:    e7ba        ..      B        0x8001516 ; oled_service + 130
    $d
        0x080015a0:    2000007c    |..     DCD    536871036
        0x080015a4:    2000046c    l..     DCD    536872044
        0x080015a8:    08001d0a    ....    DCD    134225162
    $t
    i.put
    put
        0x080015ac:    4a02        .J      LDR      r2,[pc,#8] ; [0x80015b8] = 0x200002e0
        0x080015ae:    5411        .T      STRB     r1,[r2,r0]
        0x080015b0:    4410        .D      ADD      r0,r0,r2
        0x080015b2:    0a09        ..      LSRS     r1,r1,#8
        0x080015b4:    7041        Ap      STRB     r1,[r0,#1]
        0x080015b6:    4770        pG      BX       lr
    $d
        0x080015b8:    200002e0    ...     DCD    536871648
    $t
    i.receive
    receive
        0x080015bc:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x080015c0:    4c40        @L      LDR      r4,[pc,#256] ; [0x80016c4] = 0x20000318
        0x080015c2:    2700        .'      MOVS     r7,#0
        0x080015c4:    f1a40624    ..$.    SUB      r6,r4,#0x24
        0x080015c8:    f64e2260    N.`"    MOV      r2,#0xea60
        0x080015cc:    6237        7b      STR      r7,[r6,#0x20]
        0x080015ce:    69f0        .i      LDR      r0,[r6,#0x1c]
        0x080015d0:    493d        =I      LDR      r1,[pc,#244] ; [0x80016c8] = 0x20000000
        0x080015d2:    f5a47513    ...u    SUB      r5,r4,#0x24c
        0x080015d6:    4290        .B      CMP      r0,r2
        0x080015d8:    da01        ..      BGE      0x80015de ; receive + 34
        0x080015da:    1c40        @.      ADDS     r0,r0,#1
        0x080015dc:    61f0        .a      STR      r0,[r6,#0x1c]
        0x080015de:    4688        .F      MOV      r8,r1
        0x080015e0:    46c4        .F      MOV      r12,r8
        0x080015e2:    f8d8004c    ..L.    LDR      r0,[r8,#0x4c]
        0x080015e6:    f8d81050    ..P.    LDR      r1,[r8,#0x50]
        0x080015ea:    4288        .B      CMP      r0,r1
        0x080015ec:    d068        h.      BEQ      0x80016c0 ; receive + 260
        0x080015ee:    4837        7H      LDR      r0,[pc,#220] ; [0x80016cc] = 0x200001e0
        0x080015f0:    f8dc104c    ..L.    LDR      r1,[r12,#0x4c]
        0x080015f4:    5c41        A\      LDRB     r1,[r0,r1]
        0x080015f6:    f8dc004c    ..L.    LDR      r0,[r12,#0x4c]
        0x080015fa:    1c40        @.      ADDS     r0,r0,#1
        0x080015fc:    f000007f    ....    AND      r0,r0,#0x7f
        0x08001600:    f8cc004c    ..L.    STR      r0,[r12,#0x4c]
        0x08001604:    f8dc0014    ....    LDR      r0,[r12,#0x14]
        0x08001608:    b110        ..      CBZ      r0,0x8001610 ; receive + 84
        0x0800160a:    2801        .(      CMP      r0,#1
        0x0800160c:    d003        ..      BEQ      0x8001616 ; receive + 90
        0x0800160e:    e00c        ..      B        0x800162a ; receive + 110
        0x08001610:    29a5        .)      CMP      r1,#0xa5
        0x08001612:    d1e5        ..      BNE      0x80015e0 ; receive + 36
        0x08001614:    e009        ..      B        0x800162a ; receive + 110
        0x08001616:    295a        Z)      CMP      r1,#0x5a
        0x08001618:    d007        ..      BEQ      0x800162a ; receive + 110
        0x0800161a:    29a5        .)      CMP      r1,#0xa5
        0x0800161c:    d003        ..      BEQ      0x8001626 ; receive + 106
        0x0800161e:    2000        .       MOVS     r0,#0
        0x08001620:    f8c80014    ....    STR      r0,[r8,#0x14]
        0x08001624:    e7dc        ..      B        0x80015e0 ; receive + 36
        0x08001626:    2001        .       MOVS     r0,#1
        0x08001628:    e7fa        ..      B        0x8001620 ; receive + 100
        0x0800162a:    5429        )T      STRB     r1,[r5,r0]
        0x0800162c:    1c40        @.      ADDS     r0,r0,#1
        0x0800162e:    f8cc0014    ....    STR      r0,[r12,#0x14]
        0x08001632:    2814        .(      CMP      r0,#0x14
        0x08001634:    d3d4        ..      BCC      0x80015e0 ; receive + 36
        0x08001636:    2200        ."      MOVS     r2,#0
        0x08001638:    4610        .F      MOV      r0,r2
        0x0800163a:    f8cc7014    ...p    STR      r7,[r12,#0x14]
        0x0800163e:    5c2b        +\      LDRB     r3,[r5,r0]
        0x08001640:    1c40        @.      ADDS     r0,r0,#1
        0x08001642:    441a        .D      ADD      r2,r2,r3
        0x08001644:    2812        .(      CMP      r0,#0x12
        0x08001646:    d3fa        ..      BCC      0x800163e ; receive + 130
        0x08001648:    290a        .)      CMP      r1,#0xa
        0x0800164a:    d1c9        ..      BNE      0x80015e0 ; receive + 36
        0x0800164c:    78a8        .x      LDRB     r0,[r5,#2]
        0x0800164e:    2802        .(      CMP      r0,#2
        0x08001650:    d1c6        ..      BNE      0x80015e0 ; receive + 36
        0x08001652:    7ca9        .|      LDRB     r1,[r5,#0x12]
        0x08001654:    b2d0        ..      UXTB     r0,r2
        0x08001656:    4288        .B      CMP      r0,r1
        0x08001658:    d1c2        ..      BNE      0x80015e0 ; receive + 36
        0x0800165a:    f8dc0018    ....    LDR      r0,[r12,#0x18]
        0x0800165e:    b158        X.      CBZ      r0,0x8001678 ; receive + 188
        0x08001660:    78e8        .x      LDRB     r0,[r5,#3]
        0x08001662:    f89c1000    ....    LDRB     r1,[r12,#0]
        0x08001666:    4288        .B      CMP      r0,r1
        0x08001668:    d0ba        ..      BEQ      0x80015e0 ; receive + 36
        0x0800166a:    69f2        .i      LDR      r2,[r6,#0x1c]
        0x0800166c:    2a1e        .*      CMP      r2,#0x1e
        0x0800166e:    da03        ..      BGE      0x8001678 ; receive + 188
        0x08001670:    1a40        @.      SUBS     r0,r0,r1
        0x08001672:    b2c0        ..      UXTB     r0,r0
        0x08001674:    287f        .(      CMP      r0,#0x7f
        0x08001676:    d8b3        ..      BHI      0x80015e0 ; receive + 36
        0x08001678:    78e8        .x      LDRB     r0,[r5,#3]
        0x0800167a:    f88c0000    ....    STRB     r0,[r12,#0]
        0x0800167e:    2001        .       MOVS     r0,#1
        0x08001680:    f8cc0018    ....    STR      r0,[r12,#0x18]
        0x08001684:    e9c67007    ...p    STRD     r7,r0,[r6,#0x1c]
        0x08001688:    1d28        (.      ADDS     r0,r5,#4
        0x0800168a:    f000fa8d    ....    BL       word ; 0x8001ba8
        0x0800168e:    6020         `      STR      r0,[r4,#0]
        0x08001690:    1da8        ..      ADDS     r0,r5,#6
        0x08001692:    f000fa89    ....    BL       word ; 0x8001ba8
        0x08001696:    6060        ``      STR      r0,[r4,#4]
        0x08001698:    480d        .H      LDR      r0,[pc,#52] ; [0x80016d0] = 0x200000d4
        0x0800169a:    f000fa85    ....    BL       word ; 0x8001ba8
        0x0800169e:    61a0        .a      STR      r0,[r4,#0x18]
        0x080016a0:    480b        .H      LDR      r0,[pc,#44] ; [0x80016d0] = 0x200000d4
        0x080016a2:    1c80        ..      ADDS     r0,r0,#2
        0x080016a4:    f000fa80    ....    BL       word ; 0x8001ba8
        0x080016a8:    61e0        .a      STR      r0,[r4,#0x1c]
        0x080016aa:    7b28        ({      LDRB     r0,[r5,#0xc]
        0x080016ac:    60a0        .`      STR      r0,[r4,#8]
        0x080016ae:    7b68        h{      LDRB     r0,[r5,#0xd]
        0x080016b0:    60e0        .`      STR      r0,[r4,#0xc]
        0x080016b2:    7ba8        .{      LDRB     r0,[r5,#0xe]
        0x080016b4:    6120         a      STR      r0,[r4,#0x10]
        0x080016b6:    7be8        .{      LDRB     r0,[r5,#0xf]
        0x080016b8:    6160        `a      STR      r0,[r4,#0x14]
        0x080016ba:    7c28        (|      LDRB     r0,[r5,#0x10]
        0x080016bc:    6220         b      STR      r0,[r4,#0x20]
        0x080016be:    e78f        ..      B        0x80015e0 ; receive + 36
        0x080016c0:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x080016c4:    20000318    ...     DCD    536871704
        0x080016c8:    20000000    ...     DCD    536870912
        0x080016cc:    200001e0    ...     DCD    536871392
        0x080016d0:    200000d4    ...     DCD    536871124
    $t
    i.render
    render
        0x080016d4:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x080016d8:    4604        .F      MOV      r4,r0
        0x080016da:    68c0        .h      LDR      r0,[r0,#0xc]
        0x080016dc:    460f        .F      MOV      r7,r1
        0x080016de:    281e        .(      CMP      r0,#0x1e
        0x080016e0:    da01        ..      BGE      0x80016e6 ; render + 18
        0x080016e2:    2501        .%      MOVS     r5,#1
        0x080016e4:    e000        ..      B        0x80016e8 ; render + 20
        0x080016e6:    2500        .%      MOVS     r5,#0
        0x080016e8:    68a6        .h      LDR      r6,[r4,#8]
        0x080016ea:    f106005a    ..Z.    ADD      r0,r6,#0x5a
        0x080016ee:    28b5        .(      CMP      r0,#0xb5
        0x080016f0:    d300        ..      BCC      0x80016f4 ; render + 32
        0x080016f2:    2600        .&      MOVS     r6,#0
        0x080016f4:    a12a        *.      ADR      r1,{pc}+0xac ; 0x80017a0
        0x080016f6:    4638        8F      MOV      r0,r7
        0x080016f8:    f7fefd8f    ....    BL       append ; 0x800021a
        0x080016fc:    6821        !h      LDR      r1,[r4,#0]
        0x080016fe:    f7fffea1    ....    BL       number ; 0x8001444
        0x08001702:    a128        (.      ADR      r1,{pc}+0xa2 ; 0x80017a4
        0x08001704:    f7fefd89    ....    BL       append ; 0x800021a
        0x08001708:    b11d        ..      CBZ      r5,0x8001712 ; render + 62
        0x0800170a:    6861        ah      LDR      r1,[r4,#4]
        0x0800170c:    f7fffe9a    ....    BL       number ; 0x8001444
        0x08001710:    e002        ..      B        0x8001718 ; render + 68
        0x08001712:    a125        %.      ADR      r1,{pc}+0x96 ; 0x80017a8
        0x08001714:    f7fefd81    ....    BL       append ; 0x800021a
        0x08001718:    a125        %.      ADR      r1,{pc}+0x98 ; 0x80017b0
        0x0800171a:    f1070013    ....    ADD      r0,r7,#0x13
        0x0800171e:    f7fefd7c    ..|.    BL       append ; 0x800021a
        0x08001722:    b135        5.      CBZ      r5,0x8001732 ; render + 94
        0x08001724:    e9d42100    ...!    LDRD     r2,r1,[r4,#0]
        0x08001728:    1a89        ..      SUBS     r1,r1,r2
        0x0800172a:    1b89        ..      SUBS     r1,r1,r6
        0x0800172c:    f7fffe8a    ....    BL       number ; 0x8001444
        0x08001730:    e002        ..      B        0x8001738 ; render + 100
        0x08001732:    a11d        ..      ADR      r1,{pc}+0x76 ; 0x80017a8
        0x08001734:    f7fefd71    ..q.    BL       append ; 0x800021a
        0x08001738:    6aa1        .j      LDR      r1,[r4,#0x28]
        0x0800173a:    b119        ..      CBZ      r1,0x8001744 ; render + 112
        0x0800173c:    b115        ..      CBZ      r5,0x8001744 ; render + 112
        0x0800173e:    a11d        ..      ADR      r1,{pc}+0x76 ; 0x80017b4
        0x08001740:    f7fefd6b    ..k.    BL       append ; 0x800021a
        0x08001744:    a11d        ..      ADR      r1,{pc}+0x78 ; 0x80017bc
        0x08001746:    f1070026    ..&.    ADD      r0,r7,#0x26
        0x0800174a:    f7fefd66    ..f.    BL       append ; 0x800021a
        0x0800174e:    4606        .F      MOV      r6,r0
        0x08001750:    69e0        .i      LDR      r0,[r4,#0x1c]
        0x08001752:    f7fffbc3    ....    BL       grip_status ; 0x8000edc
        0x08001756:    f8060b01    ....    STRB     r0,[r6],#1
        0x0800175a:    b11d        ..      CBZ      r5,0x8001764 ; render + 144
        0x0800175c:    6a20         j      LDR      r0,[r4,#0x20]
        0x0800175e:    f7fffbbd    ....    BL       grip_status ; 0x8000edc
        0x08001762:    e000        ..      B        0x8001766 ; render + 146
        0x08001764:    202d        -       MOVS     r0,#0x2d
        0x08001766:    7030        0p      STRB     r0,[r6,#0]
        0x08001768:    1c70        p.      ADDS     r0,r6,#1
        0x0800176a:    a116        ..      ADR      r1,{pc}+0x5a ; 0x80017c4
        0x0800176c:    f7fefd55    ..U.    BL       append ; 0x800021a
        0x08001770:    7d21        !}      LDRB     r1,[r4,#0x14]
        0x08001772:    3130        01      ADDS     r1,r1,#0x30
        0x08001774:    f8001b01    ....    STRB     r1,[r0],#1
        0x08001778:    b11d        ..      CBZ      r5,0x8001782 ; render + 174
        0x0800177a:    7e21        !~      LDRB     r1,[r4,#0x18]
        0x0800177c:    3130        01      ADDS     r1,r1,#0x30
        0x0800177e:    b2c9        ..      UXTB     r1,r1
        0x08001780:    e000        ..      B        0x8001784 ; render + 176
        0x08001782:    212d        -!      MOVS     r1,#0x2d
        0x08001784:    7001        .p      STRB     r1,[r0,#0]
        0x08001786:    2100        .!      MOVS     r1,#0
        0x08001788:    7041        Ap      STRB     r1,[r0,#1]
        0x0800178a:    4620         F      MOV      r0,r4
        0x0800178c:    f7fffbb6    ....    BL       guidance ; 0x8000efc
        0x08001790:    4601        .F      MOV      r1,r0
        0x08001792:    f1070039    ..9.    ADD      r0,r7,#0x39
        0x08001796:    e8bd41f0    ...A    POP      {r4-r8,lr}
        0x0800179a:    f7febd3e    ..>.    B        append ; 0x800021a
    $d
        0x0800179e:    0000        ..      DCW    0
        0x080017a0:    0000004d    M...    DCD    77
        0x080017a4:    00005320     S..    DCD    21280
        0x080017a8:    2d2d2d2d    ----    DCD    757935405
        0x080017ac:    00002d2d    --..    DCD    11565
        0x080017b0:    00000045    E...    DCD    69
        0x080017b4:    414c4120     ALA    DCD    1095516448
        0x080017b8:    00004d52    RM..    DCD    19794
        0x080017bc:    50495247    GRIP    DCD    1346982471
        0x080017c0:    00000020     ...    DCD    32
        0x080017c4:    00004620     F..    DCD    17952
    $t
    i.snapshot
    snapshot
        0x080017c8:    4916        .I      LDR      r1,[pc,#88] ; [0x8001824] = 0x2000033c
        0x080017ca:    b510        ..      PUSH     {r4,lr}
        0x080017cc:    f1a10248    ..H.    SUB      r2,r1,#0x48
        0x080017d0:    f5a17304    ...s    SUB      r3,r1,#0x210
        0x080017d4:    b672        r.      CPSID    i
        0x080017d6:    4c14        .L      LDR      r4,[pc,#80] ; [0x8001828] = 0x40020410
        0x080017d8:    6824        $h      LDR      r4,[r4,#0]
        0x080017da:    6344        Dc      STR      r4,[r0,#0x34]
        0x080017dc:    4c13        .L      LDR      r4,[pc,#76] ; [0x800182c] = 0x20000000
        0x080017de:    6e24        $n      LDR      r4,[r4,#0x60]
        0x080017e0:    6384        .c      STR      r4,[r0,#0x38]
        0x080017e2:    680c        .h      LDR      r4,[r1,#0]
        0x080017e4:    6004        .`      STR      r4,[r0,#0]
        0x080017e6:    6a54        Tj      LDR      r4,[r2,#0x24]
        0x080017e8:    6044        D`      STR      r4,[r0,#4]
        0x080017ea:    6ddc        .m      LDR      r4,[r3,#0x5c]
        0x080017ec:    6084        .`      STR      r4,[r0,#8]
        0x080017ee:    4c0d        .L      LDR      r4,[pc,#52] ; [0x8001824] = 0x2000033c
        0x080017f0:    3c48        H<      SUBS     r4,r4,#0x48
        0x080017f2:    69e4        .i      LDR      r4,[r4,#0x1c]
        0x080017f4:    60c4        .`      STR      r4,[r0,#0xc]
        0x080017f6:    688c        .h      LDR      r4,[r1,#8]
        0x080017f8:    6104        .a      STR      r4,[r0,#0x10]
        0x080017fa:    68cc        .h      LDR      r4,[r1,#0xc]
        0x080017fc:    6144        Da      STR      r4,[r0,#0x14]
        0x080017fe:    6b14        .k      LDR      r4,[r2,#0x30]
        0x08001800:    6184        .a      STR      r4,[r0,#0x18]
        0x08001802:    6a0c        .j      LDR      r4,[r1,#0x20]
        0x08001804:    61c4        .a      STR      r4,[r0,#0x1c]
        0x08001806:    6c54        Tl      LDR      r4,[r2,#0x44]
        0x08001808:    6204        .b      STR      r4,[r0,#0x20]
        0x0800180a:    690c        .i      LDR      r4,[r1,#0x10]
        0x0800180c:    6244        Db      STR      r4,[r0,#0x24]
        0x0800180e:    6949        Ii      LDR      r1,[r1,#0x14]
        0x08001810:    6b92        .k      LDR      r2,[r2,#0x38]
        0x08001812:    4311        .C      ORRS     r1,r1,r2
        0x08001814:    6281        .b      STR      r1,[r0,#0x28]
        0x08001816:    6fd9        .o      LDR      r1,[r3,#0x7c]
        0x08001818:    62c1        .b      STR      r1,[r0,#0x2c]
        0x0800181a:    6f99        .o      LDR      r1,[r3,#0x78]
        0x0800181c:    6301        .c      STR      r1,[r0,#0x30]
        0x0800181e:    b662        b.      CPSIE    i
        0x08001820:    bd10        ..      POP      {r4,pc}
    $d
        0x08001822:    0000        ..      DCW    0
        0x08001824:    2000033c    <..     DCD    536871740
        0x08001828:    40020410    ...@    DCD    1073873936
        0x0800182c:    20000000    ...     DCD    536870912
    $t
    i.tick
    tick
        0x08001830:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x08001834:    4e5e        ^N      LDR      r6,[pc,#376] ; [0x80019b0] = 0x20000000
        0x08001836:    6e70        pn      LDR      r0,[r6,#0x64]
        0x08001838:    2800        .(      CMP      r0,#0
        0x0800183a:    d06f        o.      BEQ      0x800191c ; tick + 236
        0x0800183c:    6e30        0n      LDR      r0,[r6,#0x60]
        0x0800183e:    07c0        ..      LSLS     r0,r0,#31
        0x08001840:    d002        ..      BEQ      0x8001848 ; tick + 24
        0x08001842:    f44f3080    O..0    MOV      r0,#0x10000
        0x08001846:    e000        ..      B        0x800184a ; tick + 26
        0x08001848:    2001        .       MOVS     r0,#1
        0x0800184a:    495a        ZI      LDR      r1,[pc,#360] ; [0x80019b4] = 0x40020000
        0x0800184c:    6188        .a      STR      r0,[r1,#0x18]
        0x0800184e:    6e30        0n      LDR      r0,[r6,#0x60]
        0x08001850:    b908        ..      CBNZ     r0,0x8001856 ; tick + 38
        0x08001852:    4678        xF      MOV      r0,pc
        0x08001854:    67b0        .g      STR      r0,[r6,#0x78]
        0x08001856:    f8d19010    ....    LDR      r9,[r1,#0x10]
        0x0800185a:    468a        .F      MOV      r10,r1
        0x0800185c:    4856        VH      LDR      r0,[pc,#344] ; [0x80019b8] = 0x40020410
        0x0800185e:    6805        .h      LDR      r5,[r0,#0]
        0x08001860:    6e30        0n      LDR      r0,[r6,#0x60]
        0x08001862:    43ec        .C      MVNS     r4,r5
        0x08001864:    1c40        @.      ADDS     r0,r0,#1
        0x08001866:    6630        0f      STR      r0,[r6,#0x60]
        0x08001868:    f7fffea8    ....    BL       receive ; 0x80015bc
        0x0800186c:    4b50        PK      LDR      r3,[pc,#320] ; [0x80019b0] = 0x20000000
        0x0800186e:    f4047090    ...p    AND      r0,r4,#0x120
        0x08001872:    3324        $3      ADDS     r3,r3,#0x24
        0x08001874:    1f1a        ..      SUBS     r2,r3,#4
        0x08001876:    1f11        ..      SUBS     r1,r2,#4
        0x08001878:    f7fffa9c    ....    BL       debounce ; 0x8000db4
        0x0800187c:    4f4f        OO      LDR      r7,[pc,#316] ; [0x80019bc] = 0x200002f4
        0x0800187e:    f04f0b01    O...    MOV      r11,#1
        0x08001882:    4680        .F      MOV      r8,r0
        0x08001884:    f8c7b000    ....    STR      r11,[r7,#0]
        0x08001888:    6c30        0l      LDR      r0,[r6,#0x40]
        0x0800188a:    4b49        IK      LDR      r3,[pc,#292] ; [0x80019b0] = 0x20000000
        0x0800188c:    6078        x`      STR      r0,[r7,#4]
        0x0800188e:    3330        03      ADDS     r3,r3,#0x30
        0x08001890:    1f1a        ..      SUBS     r2,r3,#4
        0x08001892:    1f11        ..      SUBS     r1,r2,#4
        0x08001894:    f3c400c0    ....    UBFX     r0,r4,#3,#1
        0x08001898:    f7fffa8c    ....    BL       debounce ; 0x8000db4
        0x0800189c:    60b8        .`      STR      r0,[r7,#8]
        0x0800189e:    6cb2        .l      LDR      r2,[r6,#0x48]
        0x080018a0:    f3c41100    ....    UBFX     r1,r4,#4,#1
        0x080018a4:    4311        .C      ORRS     r1,r1,r2
        0x080018a6:    60f9        .`      STR      r1,[r7,#0xc]
        0x080018a8:    6e31        1n      LDR      r1,[r6,#0x60]
        0x080018aa:    290c        .)      CMP      r1,#0xc
        0x080018ac:    d103        ..      BNE      0x80018b6 ; tick + 134
        0x080018ae:    b110        ..      CBZ      r0,0x80018b6 ; tick + 134
        0x080018b0:    2004        .       MOVS     r0,#4
        0x080018b2:    f7feffc1    ....    BL       dc_lock ; 0x8000838
        0x080018b6:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x080018ba:    6138        8a      STR      r0,[r7,#0x10]
        0x080018bc:    f3c82000    ...     UBFX     r0,r8,#8,#1
        0x080018c0:    6178        xa      STR      r0,[r7,#0x14]
        0x080018c2:    f3c530c0    ...0    UBFX     r0,r5,#15,#1
        0x080018c6:    61b8        .a      STR      r0,[r7,#0x18]
        0x080018c8:    6e30        0n      LDR      r0,[r6,#0x60]
        0x080018ca:    f7fffc1f    ....    BL       line ; 0x800110c
        0x080018ce:    493b        ;I      LDR      r1,[pc,#236] ; [0x80019bc] = 0x200002f4
        0x080018d0:    4602        .F      MOV      r2,r0
        0x080018d2:    3148        H1      ADDS     r1,r1,#0x48
        0x080018d4:    4839        9H      LDR      r0,[pc,#228] ; [0x80019bc] = 0x200002f4
        0x080018d6:    f7fefcdb    ....    BL       control ; 0x8000290
        0x080018da:    4b38        8K      LDR      r3,[pc,#224] ; [0x80019bc] = 0x200002f4
        0x080018dc:    3348        H3      ADDS     r3,r3,#0x48
        0x080018de:    6a98        .j      LDR      r0,[r3,#0x28]
        0x080018e0:    b138        8.      CBZ      r0,0x80018f2 ; tick + 194
        0x080018e2:    b672        r.      CPSID    i
        0x080018e4:    6878        xh      LDR      r0,[r7,#4]
        0x080018e6:    6c31        1l      LDR      r1,[r6,#0x40]
        0x080018e8:    1a08        ..      SUBS     r0,r1,r0
        0x080018ea:    6430        0d      STR      r0,[r6,#0x40]
        0x080018ec:    b662        b.      CPSIE    i
        0x080018ee:    2000        .       MOVS     r0,#0
        0x080018f0:    6078        x`      STR      r0,[r7,#4]
        0x080018f2:    6ad9        .j      LDR      r1,[r3,#0x2c]
        0x080018f4:    b109        ..      CBZ      r1,0x80018fa ; tick + 202
        0x080018f6:    2000        .       MOVS     r0,#0
        0x080018f8:    e000        ..      B        0x80018fc ; tick + 204
        0x080018fa:    6a58        Xj      LDR      r0,[r3,#0x24]
        0x080018fc:    ea5f6209    _..b    LSLS     r2,r9,#24
        0x08001900:    d502        ..      BPL      0x8001908 ; tick + 216
        0x08001902:    2203        ."      MOVS     r2,#3
        0x08001904:    fb90f0f2    ....    SDIV     r0,r0,r2
        0x08001908:    04ea        ..      LSLS     r2,r5,#19
        0x0800190a:    f44f747a    O.zt    MOV      r4,#0x3e8
        0x0800190e:    d501        ..      BPL      0x8001914 ; tick + 228
        0x08001910:    2000        .       MOVS     r0,#0
        0x08001912:    e008        ..      B        0x8001926 ; tick + 246
        0x08001914:    42a0        .B      CMP      r0,r4
        0x08001916:    dd02        ..      BLE      0x800191e ; tick + 238
        0x08001918:    4620         F      MOV      r0,r4
        0x0800191a:    e004        ..      B        0x8001926 ; tick + 246
        0x0800191c:    e045        E.      B        0x80019aa ; tick + 378
        0x0800191e:    4a28        (J      LDR      r2,[pc,#160] ; [0x80019c0] = 0xfffffc18
        0x08001920:    4290        .B      CMP      r0,r2
        0x08001922:    da00        ..      BGE      0x8001926 ; tick + 246
        0x08001924:    4610        .F      MOV      r0,r2
        0x08001926:    b111        ..      CBZ      r1,0x800192e ; tick + 254
        0x08001928:    f44f4100    O..A    MOV      r1,#0x8000
        0x0800192c:    e001        ..      B        0x8001932 ; tick + 258
        0x0800192e:    f04f4100    O..A    MOV      r1,#0x80000000
        0x08001932:    f8ca1018    ....    STR      r1,[r10,#0x18]
        0x08001936:    2800        .(      CMP      r0,#0
        0x08001938:    dd01        ..      BLE      0x800193e ; tick + 270
        0x0800193a:    4922        "I      LDR      r1,[pc,#136] ; [0x80019c4] = 0x20001
        0x0800193c:    e004        ..      B        0x8001948 ; tick + 280
        0x0800193e:    da01        ..      BGE      0x8001944 ; tick + 276
        0x08001940:    4921        !I      LDR      r1,[pc,#132] ; [0x80019c8] = 0x10002
        0x08001942:    e001        ..      B        0x8001948 ; tick + 280
        0x08001944:    f44f3140    O.@1    MOV      r1,#0x30000
        0x08001948:    691a        .i      LDR      r2,[r3,#0x10]
        0x0800194a:    b112        ..      CBZ      r2,0x8001952 ; tick + 290
        0x0800194c:    f04f0209    O...    MOV      r2,#9
        0x08001950:    e001        ..      B        0x8001956 ; tick + 294
        0x08001952:    f04f0219    O...    MOV      r2,#0x19
        0x08001956:    fa0bf202    ....    LSL      r2,r11,r2
        0x0800195a:    ea410102    A...    ORR      r1,r1,r2
        0x0800195e:    695a        Zi      LDR      r2,[r3,#0x14]
        0x08001960:    b90a        ..      CBNZ     r2,0x8001966 ; tick + 310
        0x08001962:    68da        .h      LDR      r2,[r3,#0xc]
        0x08001964:    b112        ..      CBZ      r2,0x800196c ; tick + 316
        0x08001966:    f04f020a    O...    MOV      r2,#0xa
        0x0800196a:    e001        ..      B        0x8001970 ; tick + 320
        0x0800196c:    f04f021a    O...    MOV      r2,#0x1a
        0x08001970:    fa0bf502    ....    LSL      r5,r11,r2
        0x08001974:    4a15        .J      LDR      r2,[pc,#84] ; [0x80019cc] = 0x40020418
        0x08001976:    ea410105    A...    ORR      r1,r1,r5
        0x0800197a:    6011        .`      STR      r1,[r2,#0]
        0x0800197c:    2800        .(      CMP      r0,#0
        0x0800197e:    d003        ..      BEQ      0x8001988 ; tick + 344
        0x08001980:    da03        ..      BGE      0x800198a ; tick + 346
        0x08001982:    f1c00000    ....    RSB      r0,r0,#0
        0x08001986:    e000        ..      B        0x800198a ; tick + 346
        0x08001988:    4620         F      MOV      r0,r4
        0x0800198a:    4911        .I      LDR      r1,[pc,#68] ; [0x80019d0] = 0x40000434
        0x0800198c:    6008        .`      STR      r0,[r1,#0]
        0x0800198e:    6e30        0n      LDR      r0,[r6,#0x60]
        0x08001990:    f04f0105    O...    MOV      r1,#5
        0x08001994:    fbb0f2f1    ....    UDIV     r2,r0,r1
        0x08001998:    fb010012    ....    MLS      r0,r1,r2,r0
        0x0800199c:    2801        .(      CMP      r0,#1
        0x0800199e:    d104        ..      BNE      0x80019aa ; tick + 378
        0x080019a0:    4648        HF      MOV      r0,r9
        0x080019a2:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x080019a6:    f000b859    ..Y.    B.W      transmit ; 0x8001a5c
        0x080019aa:    e8bd9ff0    ....    POP      {r4-r12,pc}
    $d
        0x080019ae:    0000        ..      DCW    0
        0x080019b0:    20000000    ...     DCD    536870912
        0x080019b4:    40020000    ...@    DCD    1073872896
        0x080019b8:    40020410    ...@    DCD    1073873936
        0x080019bc:    200002f4    ...     DCD    536871668
        0x080019c0:    fffffc18    ....    DCD    4294966296
        0x080019c4:    00020001    ....    DCD    131073
        0x080019c8:    00010002    ....    DCD    65538
        0x080019cc:    40020418    ...@    DCD    1073873944
        0x080019d0:    40000434    4..@    DCD    1073742900
    $t
    i.transfer
    transfer
        0x080019d4:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x080019d8:    4f1f        .O      LDR      r7,[pc,#124] ; [0x8001a58] = 0x40020418
        0x080019da:    4604        .F      MOV      r4,r0
        0x080019dc:    f44f40c0    O..@    MOV      r0,#0x6000
        0x080019e0:    4616        .F      MOV      r6,r2
        0x080019e2:    460d        .F      MOV      r5,r1
        0x080019e4:    6038        8`      STR      r0,[r7,#0]
        0x080019e6:    f7fefc22    ..".    BL       bus_delay ; 0x800022e
        0x080019ea:    481b        .H      LDR      r0,[pc,#108] ; [0x8001a58] = 0x40020418
        0x080019ec:    3808        .8      SUBS     r0,r0,#8
        0x080019ee:    6800        .h      LDR      r0,[r0,#0]
        0x080019f0:    f3c03041    ..A0    UBFX     r0,r0,#13,#2
        0x080019f4:    2803        .(      CMP      r0,#3
        0x080019f6:    d002        ..      BEQ      0x80019fe ; transfer + 42
        0x080019f8:    2000        .       MOVS     r0,#0
        0x080019fa:    e8bd81f0    ....    POP      {r4-r8,pc}
        0x080019fe:    f04f4080    O..@    MOV      r0,#0x40000000
        0x08001a02:    6038        8`      STR      r0,[r7,#0]
        0x08001a04:    f7fefc13    ....    BL       bus_delay ; 0x800022e
        0x08001a08:    f04f5000    O..P    MOV      r0,#0x20000000
        0x08001a0c:    6038        8`      STR      r0,[r7,#0]
        0x08001a0e:    2078        x       MOVS     r0,#0x78
        0x08001a10:    f000f8d0    ....    BL       write_byte ; 0x8001bb4
        0x08001a14:    b128        (.      CBZ      r0,0x8001a22 ; transfer + 78
        0x08001a16:    4620         F      MOV      r0,r4
        0x08001a18:    f000f8cc    ....    BL       write_byte ; 0x8001bb4
        0x08001a1c:    b108        ..      CBZ      r0,0x8001a22 ; transfer + 78
        0x08001a1e:    2401        .$      MOVS     r4,#1
        0x08001a20:    e006        ..      B        0x8001a30 ; transfer + 92
        0x08001a22:    2400        .$      MOVS     r4,#0
        0x08001a24:    e004        ..      B        0x8001a30 ; transfer + 92
        0x08001a26:    f8150b01    ....    LDRB     r0,[r5],#1
        0x08001a2a:    f000f8c3    ....    BL       write_byte ; 0x8001bb4
        0x08001a2e:    4604        .F      MOV      r4,r0
        0x08001a30:    b10c        ..      CBZ      r4,0x8001a36 ; transfer + 98
        0x08001a32:    1e76        v.      SUBS     r6,r6,#1
        0x08001a34:    d2f7        ..      BCS      0x8001a26 ; transfer + 82
        0x08001a36:    f04f40c0    O..@    MOV      r0,#0x60000000
        0x08001a3a:    6038        8`      STR      r0,[r7,#0]
        0x08001a3c:    f7fefbf7    ....    BL       bus_delay ; 0x800022e
        0x08001a40:    f44f5000    O..P    MOV      r0,#0x2000
        0x08001a44:    6038        8`      STR      r0,[r7,#0]
        0x08001a46:    f7fefbf2    ....    BL       bus_delay ; 0x800022e
        0x08001a4a:    f44f4080    O..@    MOV      r0,#0x4000
        0x08001a4e:    6038        8`      STR      r0,[r7,#0]
        0x08001a50:    f7fefbed    ....    BL       bus_delay ; 0x800022e
        0x08001a54:    4620         F      MOV      r0,r4
        0x08001a56:    e7d0        ..      B        0x80019fa ; transfer + 38
    $d
        0x08001a58:    40020418    ...@    DCD    1073873944
    $t
    i.transmit
    transmit
        0x08001a5c:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08001a60:    4f25        %O      LDR      r7,[pc,#148] ; [0x8001af8] = 0x20000000
        0x08001a62:    4680        .F      MOV      r8,r0
        0x08001a64:    4c23        #L      LDR      r4,[pc,#140] ; [0x8001af4] = 0x2000033c
        0x08001a66:    6878        xh      LDR      r0,[r7,#4]
        0x08001a68:    2500        .%      MOVS     r5,#0
        0x08001a6a:    2814        .(      CMP      r0,#0x14
        0x08001a6c:    d340        @.      BCC      0x8001af0 ; transmit + 148
        0x08001a6e:    ea5f60c8    _..`    LSLS     r0,r8,#27
        0x08001a72:    d43d        =.      BMI      0x8001af0 ; transmit + 148
        0x08001a74:    f1a4065c    ..\.    SUB      r6,r4,#0x5c
        0x08001a78:    20a5        .       MOVS     r0,#0xa5
        0x08001a7a:    7030        0p      STRB     r0,[r6,#0]
        0x08001a7c:    205a        Z       MOVS     r0,#0x5a
        0x08001a7e:    7070        pp      STRB     r0,[r6,#1]
        0x08001a80:    2001        .       MOVS     r0,#1
        0x08001a82:    70b0        .p      STRB     r0,[r6,#2]
        0x08001a84:    7878        xx      LDRB     r0,[r7,#1]
        0x08001a86:    70f0        .p      STRB     r0,[r6,#3]
        0x08001a88:    1c40        @.      ADDS     r0,r0,#1
        0x08001a8a:    7078        xp      STRB     r0,[r7,#1]
        0x08001a8c:    f1a40048    ..H.    SUB      r0,r4,#0x48
        0x08001a90:    6841        Ah      LDR      r1,[r0,#4]
        0x08001a92:    2004        .       MOVS     r0,#4
        0x08001a94:    f7fffd8a    ....    BL       put ; 0x80015ac
        0x08001a98:    2006        .       MOVS     r0,#6
        0x08001a9a:    6861        ah      LDR      r1,[r4,#4]
        0x08001a9c:    f7fffd86    ....    BL       put ; 0x80015ac
        0x08001aa0:    2008        .       MOVS     r0,#8
        0x08001aa2:    69a1        .i      LDR      r1,[r4,#0x18]
        0x08001aa4:    f7fffd82    ....    BL       put ; 0x80015ac
        0x08001aa8:    200a        .       MOVS     r0,#0xa
        0x08001aaa:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08001aac:    f7fffd7e    ..~.    BL       put ; 0x80015ac
        0x08001ab0:    7a20         z      LDRB     r0,[r4,#8]
        0x08001ab2:    7330        0s      STRB     r0,[r6,#0xc]
        0x08001ab4:    7b20         {      LDRB     r0,[r4,#0xc]
        0x08001ab6:    7370        ps      STRB     r0,[r6,#0xd]
        0x08001ab8:    7c20         |      LDRB     r0,[r4,#0x10]
        0x08001aba:    73b0        .s      STRB     r0,[r6,#0xe]
        0x08001abc:    7d20         }      LDRB     r0,[r4,#0x14]
        0x08001abe:    73f0        .s      STRB     r0,[r6,#0xf]
        0x08001ac0:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08001ac4:    7430        0t      STRB     r0,[r6,#0x10]
        0x08001ac6:    7838        8x      LDRB     r0,[r7,#0]
        0x08001ac8:    7470        pt      STRB     r0,[r6,#0x11]
        0x08001aca:    2000        .       MOVS     r0,#0
        0x08001acc:    5c31        1\      LDRB     r1,[r6,r0]
        0x08001ace:    1c40        @.      ADDS     r0,r0,#1
        0x08001ad0:    440d        .D      ADD      r5,r5,r1
        0x08001ad2:    2812        .(      CMP      r0,#0x12
        0x08001ad4:    d3fa        ..      BCC      0x8001acc ; transmit + 112
        0x08001ad6:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x08001ada:    4428        (D      ADD      r0,r0,r5
        0x08001adc:    74b0        .t      STRB     r0,[r6,#0x12]
        0x08001ade:    200a        .       MOVS     r0,#0xa
        0x08001ae0:    74f0        .t      STRB     r0,[r6,#0x13]
        0x08001ae2:    2000        .       MOVS     r0,#0
        0x08001ae4:    6078        x`      STR      r0,[r7,#4]
        0x08001ae6:    4805        .H      LDR      r0,[pc,#20] ; [0x8001afc] = 0x40011000
        0x08001ae8:    68c1        .h      LDR      r1,[r0,#0xc]
        0x08001aea:    f0410180    A...    ORR      r1,r1,#0x80
        0x08001aee:    60c1        .`      STR      r1,[r0,#0xc]
        0x08001af0:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08001af4:    2000033c    <..     DCD    536871740
        0x08001af8:    20000000    ...     DCD    536870912
        0x08001afc:    40011000    ...@    DCD    1073811456
    $t
    i.uart_status
    uart_status
        0x08001b00:    b5fe        ..      PUSH     {r1-r7,lr}
        0x08001b02:    4e25        %N      LDR      r6,[pc,#148] ; [0x8001b98] = 0x20000000
        0x08001b04:    6ef4        .n      LDR      r4,[r6,#0x6c]
        0x08001b06:    6eb1        .n      LDR      r1,[r6,#0x68]
        0x08001b08:    1b09        ..      SUBS     r1,r1,r4
        0x08001b0a:    1e49        I.      SUBS     r1,r1,#1
        0x08001b0c:    b2c9        ..      UXTB     r1,r1
        0x08001b0e:    2958        X)      CMP      r1,#0x58
        0x08001b10:    d340        @.      BCC      0x8001b94 ; uart_status + 148
        0x08001b12:    4d22        "M      LDR      r5,[pc,#136] ; [0x8001b9c] = 0x2000036c
        0x08001b14:    2100        .!      MOVS     r1,#0
        0x08001b16:    eb010241    ..A.    ADD      r2,r1,r1,LSL #1
        0x08001b1a:    eb021201    ....    ADD      r2,r2,r1,LSL #4
        0x08001b1e:    4402        .D      ADD      r2,r2,r0
        0x08001b20:    e003        ..      B        0x8001b2a ; uart_status + 42
        0x08001b22:    552b        +U      STRB     r3,[r5,r4]
        0x08001b24:    1c64        d.      ADDS     r4,r4,#1
        0x08001b26:    b2e4        ..      UXTB     r4,r4
        0x08001b28:    1c52        R.      ADDS     r2,r2,#1
        0x08001b2a:    7813        .x      LDRB     r3,[r2,#0]
        0x08001b2c:    2b00        .+      CMP      r3,#0
        0x08001b2e:    d1f8        ..      BNE      0x8001b22 ; uart_status + 34
        0x08001b30:    2903        .)      CMP      r1,#3
        0x08001b32:    d101        ..      BNE      0x8001b38 ; uart_status + 56
        0x08001b34:    6f32        2o      LDR      r2,[r6,#0x70]
        0x08001b36:    b1b2        ..      CBZ      r2,0x8001b66 ; uart_status + 102
        0x08001b38:    227c        |"      MOVS     r2,#0x7c
        0x08001b3a:    552a        *U      STRB     r2,[r5,r4]
        0x08001b3c:    1c64        d.      ADDS     r4,r4,#1
        0x08001b3e:    1c49        I.      ADDS     r1,r1,#1
        0x08001b40:    b2e4        ..      UXTB     r4,r4
        0x08001b42:    2904        .)      CMP      r1,#4
        0x08001b44:    d3e7        ..      BCC      0x8001b16 ; uart_status + 22
        0x08001b46:    6f30        0o      LDR      r0,[r6,#0x70]
        0x08001b48:    b1d0        ..      CBZ      r0,0x8001b80 ; uart_status + 128
        0x08001b4a:    a115        ..      ADR      r1,{pc}+0x56 ; 0x8001ba0
        0x08001b4c:    4668        hF      MOV      r0,sp
        0x08001b4e:    f7fefb64    ..d.    BL       append ; 0x800021a
        0x08001b52:    6f31        1o      LDR      r1,[r6,#0x70]
        0x08001b54:    f7fffc76    ..v.    BL       number ; 0x8001444
        0x08001b58:    6f70        po      LDR      r0,[r6,#0x74]
        0x08001b5a:    5528        (U      STRB     r0,[r5,r4]
        0x08001b5c:    1c64        d.      ADDS     r4,r4,#1
        0x08001b5e:    b2e0        ..      UXTB     r0,r4
        0x08001b60:    2100        .!      MOVS     r1,#0
        0x08001b62:    466b        kF      MOV      r3,sp
        0x08001b64:    e005        ..      B        0x8001b72 ; uart_status + 114
        0x08001b66:    220d        ."      MOVS     r2,#0xd
        0x08001b68:    e7e7        ..      B        0x8001b3a ; uart_status + 58
        0x08001b6a:    542a        *T      STRB     r2,[r5,r0]
        0x08001b6c:    1c40        @.      ADDS     r0,r0,#1
        0x08001b6e:    b2c0        ..      UXTB     r0,r0
        0x08001b70:    1c49        I.      ADDS     r1,r1,#1
        0x08001b72:    5c5a        Z\      LDRB     r2,[r3,r1]
        0x08001b74:    2a00        .*      CMP      r2,#0
        0x08001b76:    d1f8        ..      BNE      0x8001b6a ; uart_status + 106
        0x08001b78:    210d        .!      MOVS     r1,#0xd
        0x08001b7a:    5429        )T      STRB     r1,[r5,r0]
        0x08001b7c:    1c40        @.      ADDS     r0,r0,#1
        0x08001b7e:    b2c4        ..      UXTB     r4,r0
        0x08001b80:    200a        .       MOVS     r0,#0xa
        0x08001b82:    5528        (U      STRB     r0,[r5,r4]
        0x08001b84:    1c64        d.      ADDS     r4,r4,#1
        0x08001b86:    b2e0        ..      UXTB     r0,r4
        0x08001b88:    66f0        .f      STR      r0,[r6,#0x6c]
        0x08001b8a:    4806        .H      LDR      r0,[pc,#24] ; [0x8001ba4] = 0x4000440c
        0x08001b8c:    6801        .h      LDR      r1,[r0,#0]
        0x08001b8e:    f0410180    A...    ORR      r1,r1,#0x80
        0x08001b92:    6001        .`      STR      r1,[r0,#0]
        0x08001b94:    bdfe        ..      POP      {r1-r7,pc}
    $d
        0x08001b96:    0000        ..      DCW    0
        0x08001b98:    20000000    ...     DCD    536870912
        0x08001b9c:    2000036c    l..     DCD    536871788
        0x08001ba0:    00000023    #...    DCD    35
        0x08001ba4:    4000440c    .D.@    DCD    1073759244
    $t
    i.word
    word
        0x08001ba8:    7801        .x      LDRB     r1,[r0,#0]
        0x08001baa:    7840        @x      LDRB     r0,[r0,#1]
        0x08001bac:    eb012000    ...     ADD      r0,r1,r0,LSL #8
        0x08001bb0:    b200        ..      SXTH     r0,r0
        0x08001bb2:    4770        pG      BX       lr
    i.write_byte
    write_byte
        0x08001bb4:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08001bb8:    2480        .$      MOVS     r4,#0x80
        0x08001bba:    01a6        ..      LSLS     r6,r4,#6
        0x08001bbc:    4d13        .M      LDR      r5,[pc,#76] ; [0x8001c0c] = 0x40020418
        0x08001bbe:    4681        .F      MOV      r9,r0
        0x08001bc0:    f44f4880    O..H    MOV      r8,#0x4000
        0x08001bc4:    f04f4a80    O..J    MOV      r10,#0x40000000
        0x08001bc8:    05a7        ..      LSLS     r7,r4,#22
        0x08001bca:    ea190f04    ....    TST      r9,r4
        0x08001bce:    d001        ..      BEQ      0x8001bd4 ; write_byte + 32
        0x08001bd0:    4640        @F      MOV      r0,r8
        0x08001bd2:    e000        ..      B        0x8001bd6 ; write_byte + 34
        0x08001bd4:    4650        PF      MOV      r0,r10
        0x08001bd6:    6028        (`      STR      r0,[r5,#0]
        0x08001bd8:    f7fefb29    ..).    BL       bus_delay ; 0x800022e
        0x08001bdc:    602e        .`      STR      r6,[r5,#0]
        0x08001bde:    f7fefb26    ..&.    BL       bus_delay ; 0x800022e
        0x08001be2:    602f        /`      STR      r7,[r5,#0]
        0x08001be4:    0864        d.      LSRS     r4,r4,#1
        0x08001be6:    d1f0        ..      BNE      0x8001bca ; write_byte + 22
        0x08001be8:    f8c58000    ....    STR      r8,[r5,#0]
        0x08001bec:    f7fefb1f    ....    BL       bus_delay ; 0x800022e
        0x08001bf0:    602e        .`      STR      r6,[r5,#0]
        0x08001bf2:    f7fefb1c    ....    BL       bus_delay ; 0x800022e
        0x08001bf6:    4805        .H      LDR      r0,[pc,#20] ; [0x8001c0c] = 0x40020418
        0x08001bf8:    3808        .8      SUBS     r0,r0,#8
        0x08001bfa:    6800        .h      LDR      r0,[r0,#0]
        0x08001bfc:    f3c03041    ..A0    UBFX     r0,r0,#13,#2
        0x08001c00:    2801        .(      CMP      r0,#1
        0x08001c02:    d000        ..      BEQ      0x8001c06 ; write_byte + 82
        0x08001c04:    2000        .       MOVS     r0,#0
        0x08001c06:    602f        /`      STR      r7,[r5,#0]
        0x08001c08:    e8bd87f0    ....    POP      {r4-r10,pc}
    $d
        0x08001c0c:    40020418    ...@    DCD    1073873944
    $d.realdata
    .constdata
        0x08001c10:    0000005a    Z...    DCD    90
        0x08001c14:    000000f0    ....    DCD    240
        0x08001c18:    ffffffc4    ....    DCD    4294967236
        0x08001c1c:    000000dc    ....    DCD    220
        0x08001c20:    00000000    ....    DCD    0
        0x08001c24:    000000b4    ....    DCD    180
    step
        0x08001c28:    00ff0100    ....    DCD    16711936
        0x08001c2c:    010000ff    ....    DCD    16777471
        0x08001c30:    ff000001    ....    DCD    4278190081
        0x08001c34:    0001ff00    ....    DCD    130816
    places
        0x08001c38:    00002710    .'..    DCD    10000
        0x08001c3c:    000003e8    ....    DCD    1000
        0x08001c40:    00000064    d...    DCD    100
        0x08001c44:    0000000a    ....    DCD    10
        0x08001c48:    00000001    ....    DCD    1
    .constdata
    font
        0x08001c4c:    4549513e    >QIE    DCD    1162432830
        0x08001c50:    7f42003e    >.B.    DCD    2135031870
        0x08001c54:    61420040    @.Ba    DCD    1631715392
        0x08001c58:    21464951    QIF!    DCD    558254417
        0x08001c5c:    314b4541    AEK1    DCD    827016513
        0x08001c60:    7f121418    ....    DCD    2131891224
        0x08001c64:    45452710    .'EE    DCD    1162159888
        0x08001c68:    4a3c3945    E9<J    DCD    1245460805
        0x08001c6c:    01304949    II0.    DCD    19941705
        0x08001c70:    03050971    q...    DCD    50661745
        0x08001c74:    49494936    6III    DCD    1229539638
        0x08001c78:    49490636    6.II    DCD    1229522486
        0x08001c7c:    117e1e29    ).~.    DCD    293477929
        0x08001c80:    7f7e1111    ..~.    DCD    2138968337
        0x08001c84:    36494949    III6    DCD    910772553
        0x08001c88:    4141413e    >AAA    DCD    1094795582
        0x08001c8c:    41417f22    ".AA    DCD    1094811426
        0x08001c90:    497f1c22    "..I    DCD    1233067042
        0x08001c94:    7f414949    IIA.    DCD    2134985033
        0x08001c98:    01090909    ....    DCD    17369353
        0x08001c9c:    4949413e    >AII    DCD    1229537598
        0x08001ca0:    08087f7a    z...    DCD    134774650
        0x08001ca4:    41007f08    ...A    DCD    1090551560
        0x08001ca8:    2000417f    .A.     DCD    536887679
        0x08001cac:    013f4140    @A?.    DCD    20922688
        0x08001cb0:    2214087f    ..."    DCD    571738239
        0x08001cb4:    40407f41    A.@@    DCD    1077968705
        0x08001cb8:    027f4040    @@..    DCD    41893952
        0x08001cbc:    7f7f020c    ....    DCD    2139030028
        0x08001cc0:    7f100804    ....    DCD    2131757060
        0x08001cc4:    4141413e    >AAA    DCD    1094795582
        0x08001cc8:    09097f3e    >...    DCD    151617342
        0x08001ccc:    413e0609    ..>A    DCD    1094583817
        0x08001cd0:    7f5e2151    Q!^.    DCD    2136875345
        0x08001cd4:    46291909    ..)F    DCD    1177098505
        0x08001cd8:    49494946    FIII    DCD    1229539654
        0x08001cdc:    7f010131    1...    DCD    2130772273
        0x08001ce0:    403f0101    ..?@    DCD    1077870849
        0x08001ce4:    1f3f4040    @@?.    DCD    524238912
        0x08001ce8:    1f204020     @ .    DCD    522207264
        0x08001cec:    4038403f    ?@8@    DCD    1077428287
        0x08001cf0:    0814633f    ?c..    DCD    135553855
        0x08001cf4:    08076314    .c..    DCD    134701844
        0x08001cf8:    61070870    p..a    DCD    1627850864
        0x08001cfc:    43454951    QIEC    DCD    1128614225
        0x08001d00:    083e0808    ..>.    DCD    138283016
        0x08001d04:    08080808    ....    DCD    134744072
        0x08001d08:    0808        ..      DCW    2056
    setup
        0x08001d0a:    d5ae        ..      DCW    54702
        0x08001d0c:    d33fa880    ..?.    DCD    3544164480
        0x08001d10:    148d4000    .@..    DCD    344801280
        0x08001d14:    c8a10220     ...    DCD    3365995040
        0x08001d18:    7f8112da    ....    DCD    2139165402
        0x08001d1c:    40dbf1d9    ...@    DCD    1088156121
        0x08001d20:    af2ea6a4    ....    DCD    2939070116
    Region$$Table$$Base
        0x08001d24:    08001d44    D...    DCD    134225220
        0x08001d28:    20000000    ...     DCD    536870912
        0x08001d2c:    00000084    ....    DCD    132
        0x08001d30:    08000118    ....    DCD    134218008
        0x08001d34:    08001dc8    ....    DCD    134225352
        0x08001d38:    20000084    ...     DCD    536871044
        0x08001d3c:    00000490    ....    DCD    1168
        0x08001d40:    08000134    4...    DCD    134218036
    Region$$Table$$Limit

** Section #2 'RW_RAM' (SHT_PROGBITS) [SHF_ALLOC + SHF_WRITE]
    Size   : 132 bytes (alignment 4)
    Address: 0x20000000


** Section #3 'RW_RAM' (SHT_NOBITS) [SHF_ALLOC + SHF_WRITE]
    Size   : 1168 bytes (alignment 4)
    Address: 0x20000084


** Section #4 '.debug_abbrev' (SHT_PROGBITS)
    Size   : 1476 bytes


** Section #5 '.debug_frame' (SHT_PROGBITS)
    Size   : 1784 bytes


** Section #6 '.debug_info' (SHT_PROGBITS)
    Size   : 17680 bytes


** Section #7 '.debug_line' (SHT_PROGBITS)
    Size   : 9504 bytes


** Section #8 '.debug_loc' (SHT_PROGBITS)
    Size   : 1972 bytes


** Section #9 '.debug_macinfo' (SHT_PROGBITS)
    Size   : 2728 bytes


** Section #10 '.debug_pubnames' (SHT_PROGBITS)
    Size   : 385 bytes


** Section #11 '.symtab' (SHT_SYMTAB)
    Size   : 6368 bytes (alignment 4)
    String table #12 '.strtab'
    Last local symbol no. 317


** Section #12 '.strtab' (SHT_STRTAB)
    Size   : 4576 bytes


** Section #13 '.note' (SHT_NOTE)
    Size   : 28 bytes (alignment 4)


** Section #14 '.comment' (SHT_PROGBITS)
    Size   : 2116 bytes


** Section #15 '.shstrtab' (SHT_STRTAB)
    Size   : 152 bytes


