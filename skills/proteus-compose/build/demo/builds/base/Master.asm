
========================================================================

** ELF Header Information

    File Name: .\variants\base\work\Master\MDK-ARM\Master\Master.axf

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

    Program header offset: 56548 (0x0000dce4)
    Section header offset: 56580 (0x0000dd04)

    Section header string table index: 15

========================================================================

** Program header #0 (PT_LOAD) [PF_X + PF_W + PF_R + PF_ARM_ENTRY]
    Size : 8816 bytes (7648 bytes in file)
    Virtual address: 0x08000000 (Alignment 4)


========================================================================

** Section #1 'ER_FLASH' (SHT_PROGBITS) [SHF_ALLOC + SHF_EXECINSTR]
    Size   : 7516 bytes (alignment 4)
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
        0x0800003c:    08001849    I...    DCD    134223945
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
        0x0800009c:    08000ead    ....    DCD    134221485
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
        0x080000d4:    080011c1    ....    DCD    134222273
        0x080000d8:    0800108d    ....    DCD    134221965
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
        0x08000110:    00001c2c    ,...    DCD    7212
        0x08000114:    00001c4c    L...    DCD    7244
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
        0x08000158:    f000f835    ..5.    BL       __user_setup_stackheap ; 0x80001c6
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
        0x08000162:    f001f85f    .._.    BL       main ; 0x8001224
        0x08000166:    f000f853    ..S.    BL       exit ; 0x8000210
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
        0x08000172:    f000f857    ..W.    BL       _sys_exit ; 0x8000224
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
    __use_two_region_memory
        0x080001c0:    4770        pG      BX       lr
    __rt_heap_escrow$2region
        0x080001c2:    4770        pG      BX       lr
    __rt_heap_expand$2region
        0x080001c4:    4770        pG      BX       lr
    .text
    __user_setup_stackheap
        0x080001c6:    4675        uF      MOV      r5,lr
        0x080001c8:    f000f828    ..(.    BL       __user_libspace ; 0x800021c
        0x080001cc:    46ae        .F      MOV      lr,r5
        0x080001ce:    0005        ..      MOVS     r5,r0
        0x080001d0:    4669        iF      MOV      r1,sp
        0x080001d2:    4653        SF      MOV      r3,r10
        0x080001d4:    f0200007     ...    BIC      r0,r0,#7
        0x080001d8:    4685        .F      MOV      sp,r0
        0x080001da:    b018        ..      ADD      sp,sp,#0x60
        0x080001dc:    b520         .      PUSH     {r5,lr}
        0x080001de:    f7ffffcb    ....    BL       __user_initial_stackheap ; 0x8000178
        0x080001e2:    e8bd4020    .. @    POP      {r5,lr}
        0x080001e6:    f04f0600    O...    MOV      r6,#0
        0x080001ea:    f04f0700    O...    MOV      r7,#0
        0x080001ee:    f04f0800    O...    MOV      r8,#0
        0x080001f2:    f04f0b00    O...    MOV      r11,#0
        0x080001f6:    f0210107    !...    BIC      r1,r1,#7
        0x080001fa:    46ac        .F      MOV      r12,r5
        0x080001fc:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x08000200:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x08000204:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x08000208:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x0800020c:    468d        .F      MOV      sp,r1
        0x0800020e:    4770        pG      BX       lr
    .text
    exit
        0x08000210:    4604        .F      MOV      r4,r0
        0x08000212:    f3af8000    ....    NOP.W    
        0x08000216:    4620         F      MOV      r0,r4
        0x08000218:    f7ffffa7    ....    BL       __rt_exit ; 0x800016a
    .text
    __user_libspace
    __user_perproc_libspace
    __user_perthread_libspace
        0x0800021c:    4800        .H      LDR      r0,[pc,#0] ; [0x8000220] = 0x200004b4
        0x0800021e:    4770        pG      BX       lr
    $d
        0x08000220:    200004b4    ...     DCD    536872116
    $t
    .text
    _sys_exit
        0x08000224:    4901        .I      LDR      r1,[pc,#4] ; [0x800022c] = 0x20026
        0x08000226:    2018        .       MOVS     r0,#0x18
        0x08000228:    beab        ..      BKPT     #0xab
        0x0800022a:    e7fe        ..      B        0x800022a ; _sys_exit + 6
    $d
        0x0800022c:    00020026    &...    DCD    131110
    $t
    .text
    __I$use$semihosting
    __use_no_semihosting_swi
        0x08000230:    4770        pG      BX       lr
    i.append
    append
    .text
    __semihosting_library_function
        0x08000232:    e002        ..      B        0x800023a ; append + 8
        0x08000234:    f8002b01    ...+    STRB     r2,[r0],#1
        0x08000238:    1c49        I.      ADDS     r1,r1,#1
        0x0800023a:    780a        .x      LDRB     r2,[r1,#0]
        0x0800023c:    2a00        .*      CMP      r2,#0
        0x0800023e:    d1f9        ..      BNE      0x8000234 ; append + 2
        0x08000240:    2100        .!      MOVS     r1,#0
        0x08000242:    7001        .p      STRB     r1,[r0,#0]
        0x08000244:    4770        pG      BX       lr
    i.bus_delay
    bus_delay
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
        0x0800028e:    bf00        ..      NOP      
        0x08000290:    bf00        ..      NOP      
        0x08000292:    bf00        ..      NOP      
        0x08000294:    bf00        ..      NOP      
        0x08000296:    bf00        ..      NOP      
        0x08000298:    bf00        ..      NOP      
        0x0800029a:    bf00        ..      NOP      
        0x0800029c:    bf00        ..      NOP      
        0x0800029e:    bf00        ..      NOP      
        0x080002a0:    bf00        ..      NOP      
        0x080002a2:    bf00        ..      NOP      
        0x080002a4:    bf00        ..      NOP      
        0x080002a6:    4770        pG      BX       lr
    i.control
    control
        0x080002a8:    e92d5fff    -.._    PUSH     {r0-r12,lr}
        0x080002ac:    4604        .F      MOV      r4,r0
        0x080002ae:    f1000524    ..$.    ADD      r5,r0,#0x24
        0x080002b2:    48e2        .H      LDR      r0,[pc,#904] ; [0x800063c] = 0x2000012c
        0x080002b4:    4617        .F      MOV      r7,r2
        0x080002b6:    460e        .F      MOV      r6,r1
        0x080002b8:    6941        Ai      LDR      r1,[r0,#0x14]
        0x080002ba:    6862        bh      LDR      r2,[r4,#4]
        0x080002bc:    4291        .B      CMP      r1,r2
        0x080002be:    d001        ..      BEQ      0x80002c4 ; control + 28
        0x080002c0:    2101        .!      MOVS     r1,#1
        0x080002c2:    e000        ..      B        0x80002c6 ; control + 30
        0x080002c4:    2100        .!      MOVS     r1,#0
        0x080002c6:    9101        ..      STR      r1,[sp,#4]
        0x080002c8:    2100        .!      MOVS     r1,#0
        0x080002ca:    4688        .F      MOV      r8,r1
        0x080002cc:    9100        ..      STR      r1,[sp,#0]
        0x080002ce:    6921        !i      LDR      r1,[r4,#0x10]
        0x080002d0:    b119        ..      CBZ      r1,0x80002da ; control + 50
        0x080002d2:    6961        ai      LDR      r1,[r4,#0x14]
        0x080002d4:    b109        ..      CBZ      r1,0x80002da ; control + 50
        0x080002d6:    2101        .!      MOVS     r1,#1
        0x080002d8:    e000        ..      B        0x80002dc ; control + 52
        0x080002da:    2100        .!      MOVS     r1,#0
        0x080002dc:    9103        ..      STR      r1,[sp,#0xc]
        0x080002de:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x080002e0:    291e        .)      CMP      r1,#0x1e
        0x080002e2:    db01        ..      BLT      0x80002e8 ; control + 64
        0x080002e4:    2101        .!      MOVS     r1,#1
        0x080002e6:    e000        ..      B        0x80002ea ; control + 66
        0x080002e8:    2100        .!      MOVS     r1,#0
        0x080002ea:    468b        .F      MOV      r11,r1
        0x080002ec:    6a21        !j      LDR      r1,[r4,#0x20]
        0x080002ee:    b121        !.      CBZ      r1,0x80002fa ; control + 82
        0x080002f0:    692a        *i      LDR      r2,[r5,#0x10]
        0x080002f2:    b112        ..      CBZ      r2,0x80002fa ; control + 82
        0x080002f4:    f8d02080    ...     LDR      r2,[r0,#0x80]
        0x080002f8:    b3b2        ..      CBZ      r2,0x8000368 ; control + 192
        0x080002fa:    2200        ."      MOVS     r2,#0
        0x080002fc:    9202        ..      STR      r2,[sp,#8]
        0x080002fe:    b111        ..      CBZ      r1,0x8000306 ; control + 94
        0x08000300:    6929        )i      LDR      r1,[r5,#0x10]
        0x08000302:    f8c01080    ....    STR      r1,[r0,#0x80]
        0x08000306:    f04f0a00    O...    MOV      r10,#0
        0x0800030a:    f8c6a028    ..(.    STR      r10,[r6,#0x28]
        0x0800030e:    6a21        !j      LDR      r1,[r4,#0x20]
        0x08000310:    b109        ..      CBZ      r1,0x8000316 ; control + 110
        0x08000312:    2101        .!      MOVS     r1,#1
        0x08000314:    60c1        .`      STR      r1,[r0,#0xc]
        0x08000316:    f1bb0f00    ....    CMP      r11,#0
        0x0800031a:    d001        ..      BEQ      0x8000320 ; control + 120
        0x0800031c:    f8c0a00c    ....    STR      r10,[r0,#0xc]
        0x08000320:    6c82        .l      LDR      r2,[r0,#0x48]
        0x08000322:    4681        .F      MOV      r9,r0
        0x08000324:    eb000082    ....    ADD      r0,r0,r2,LSL #2
        0x08000328:    6861        ah      LDR      r1,[r4,#4]
        0x0800032a:    6a00        .j      LDR      r0,[r0,#0x20]
        0x0800032c:    1a08        ..      SUBS     r0,r1,r0
        0x0800032e:    f2401147    @.G.    MOV      r1,#0x147
        0x08000332:    f000f998    ....    BL       dc_bound ; 0x8000666
        0x08000336:    2164        d!      MOVS     r1,#0x64
        0x08000338:    4348        HC      MULS     r0,r1,r0
        0x0800033a:    f8c9004c    ..L.    STR      r0,[r9,#0x4c]
        0x0800033e:    6860        `h      LDR      r0,[r4,#4]
        0x08000340:    f8c90014    ....    STR      r0,[r9,#0x14]
        0x08000344:    f8d92048    ..H     LDR      r2,[r9,#0x48]
        0x08000348:    eb090182    ....    ADD      r1,r9,r2,LSL #2
        0x0800034c:    6208        .b      STR      r0,[r1,#0x20]
        0x0800034e:    f8d90048    ..H.    LDR      r0,[r9,#0x48]
        0x08000352:    210a        .!      MOVS     r1,#0xa
        0x08000354:    1c40        @.      ADDS     r0,r0,#1
        0x08000356:    fb90f2f1    ....    SDIV     r2,r0,r1
        0x0800035a:    fb010112    ....    MLS      r1,r1,r2,r0
        0x0800035e:    f8c91048    ..H.    STR      r1,[r9,#0x48]
        0x08000362:    9801        ..      LDR      r0,[sp,#4]
        0x08000364:    b938        8.      CBNZ     r0,0x8000376 ; control + 206
        0x08000366:    e002        ..      B        0x800036e ; control + 198
        0x08000368:    e7ff        ..      B        0x800036a ; control + 194
        0x0800036a:    2201        ."      MOVS     r2,#1
        0x0800036c:    e7c6        ..      B        0x80002fc ; control + 84
        0x0800036e:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x08000372:    4649        IF      MOV      r1,r9
        0x08000374:    b110        ..      CBZ      r0,0x800037c ; control + 212
        0x08000376:    f8c9a010    ....    STR      r10,[r9,#0x10]
        0x0800037a:    e005        ..      B        0x8000388 ; control + 224
        0x0800037c:    6908        .i      LDR      r0,[r1,#0x10]
        0x0800037e:    281e        .(      CMP      r0,#0x1e
        0x08000380:    da02        ..      BGE      0x8000388 ; control + 224
        0x08000382:    1c40        @.      ADDS     r0,r0,#1
        0x08000384:    f8c90010    ....    STR      r0,[r9,#0x10]
        0x08000388:    68e0        .h      LDR      r0,[r4,#0xc]
        0x0800038a:    b108        ..      CBZ      r0,0x8000390 ; control + 232
        0x0800038c:    2001        .       MOVS     r0,#1
        0x0800038e:    e071        q.      B        0x8000474 ; control + 460
        0x08000390:    f1bb0f00    ....    CMP      r11,#0
        0x08000394:    d001        ..      BEQ      0x800039a ; control + 242
        0x08000396:    2003        .       MOVS     r0,#3
        0x08000398:    e06c        l.      B        0x8000474 ; control + 460
        0x0800039a:    9803        ..      LDR      r0,[sp,#0xc]
        0x0800039c:    b108        ..      CBZ      r0,0x80003a2 ; control + 250
        0x0800039e:    2005        .       MOVS     r0,#5
        0x080003a0:    e068        h.      B        0x8000474 ; control + 460
        0x080003a2:    b127        '.      CBZ      r7,0x80003ae ; control + 262
        0x080003a4:    7838        8x      LDRB     r0,[r7,#0]
        0x080003a6:    2858        X(      CMP      r0,#0x58
        0x080003a8:    d101        ..      BNE      0x80003ae ; control + 262
        0x080003aa:    7878        xx      LDRB     r0,[r7,#1]
        0x080003ac:    b140        @.      CBZ      r0,0x80003c0 ; control + 280
        0x080003ae:    f8d90004    ....    LDR      r0,[r9,#4]
        0x080003b2:    2806        .(      CMP      r0,#6
        0x080003b4:    d006        ..      BEQ      0x80003c4 ; control + 284
        0x080003b6:    2807        .(      CMP      r0,#7
        0x080003b8:    d004        ..      BEQ      0x80003c4 ; control + 284
        0x080003ba:    69a1        .i      LDR      r1,[r4,#0x18]
        0x080003bc:    bbf1        ..      CBNZ     r1,0x800043c ; control + 404
        0x080003be:    e04e        N.      B        0x800045e ; control + 438
        0x080003c0:    2009        .       MOVS     r0,#9
        0x080003c2:    e057        W.      B        0x8000474 ; control + 460
        0x080003c4:    68a0        .h      LDR      r0,[r4,#8]
        0x080003c6:    b970        p.      CBNZ     r0,0x80003e6 ; control + 318
        0x080003c8:    f000fcf4    ....    BL       dc_still ; 0x8000db4
        0x080003cc:    b158        X.      CBZ      r0,0x80003e6 ; control + 318
        0x080003ce:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x080003d2:    b141        A.      CBZ      r1,0x80003e6 ; control + 318
        0x080003d4:    f8d90050    ..P.    LDR      r0,[r9,#0x50]
        0x080003d8:    b108        ..      CBZ      r0,0x80003de ; control + 310
        0x080003da:    6920         i      LDR      r0,[r4,#0x10]
        0x080003dc:    e000        ..      B        0x80003e0 ; control + 312
        0x080003de:    6960        `i      LDR      r0,[r4,#0x14]
        0x080003e0:    b108        ..      CBZ      r0,0x80003e6 ; control + 318
        0x080003e2:    2001        .       MOVS     r0,#1
        0x080003e4:    e000        ..      B        0x80003e8 ; control + 320
        0x080003e6:    2000        .       MOVS     r0,#0
        0x080003e8:    ea5f0800    _...    MOVS     r8,r0
        0x080003ec:    f04f0106    O...    MOV      r1,#6
        0x080003f0:    d008        ..      BEQ      0x8000404 ; control + 348
        0x080003f2:    f8950020    .. .    LDRB     r0,[r5,#0x20]
        0x080003f6:    0600        ..      LSLS     r0,r0,#24
        0x080003f8:    d50d        ..      BPL      0x8000416 ; control + 366
        0x080003fa:    b17f        ..      CBZ      r7,0x800041c ; control + 372
        0x080003fc:    7838        8x      LDRB     r0,[r7,#0]
        0x080003fe:    2855        U(      CMP      r0,#0x55
        0x08000400:    d003        ..      BEQ      0x800040a ; control + 354
        0x08000402:    e00b        ..      B        0x800041c ; control + 372
        0x08000404:    f8c91004    ....    STR      r1,[r9,#4]
        0x08000408:    e0b4        ..      B        0x8000574 ; control + 716
        0x0800040a:    7878        xx      LDRB     r0,[r7,#1]
        0x0800040c:    b930        0.      CBNZ     r0,0x800041c ; control + 372
        0x0800040e:    2107        .!      MOVS     r1,#7
        0x08000410:    f8c91004    ....    STR      r1,[r9,#4]
        0x08000414:    e006        ..      B        0x8000424 ; control + 380
        0x08000416:    68a8        .h      LDR      r0,[r5,#8]
        0x08000418:    2806        .(      CMP      r0,#6
        0x0800041a:    d0f3        ..      BEQ      0x8000404 ; control + 348
        0x0800041c:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000420:    2807        .(      CMP      r0,#7
        0x08000422:    d14e        N.      BNE      0x80004c2 ; control + 538
        0x08000424:    68a8        .h      LDR      r0,[r5,#8]
        0x08000426:    2807        .(      CMP      r0,#7
        0x08000428:    d004        ..      BEQ      0x8000434 ; control + 396
        0x0800042a:    2800        .(      CMP      r0,#0
        0x0800042c:    d149        I.      BNE      0x80004c2 ; control + 538
        0x0800042e:    68e8        .h      LDR      r0,[r5,#0xc]
        0x08000430:    2800        .(      CMP      r0,#0
        0x08000432:    d146        F.      BNE      0x80004c2 ; control + 538
        0x08000434:    2001        .       MOVS     r0,#1
        0x08000436:    9000        ..      STR      r0,[sp,#0]
        0x08000438:    6a20         j      LDR      r0,[r4,#0x20]
        0x0800043a:    e000        ..      B        0x800043e ; control + 406
        0x0800043c:    e019        ..      B        0x8000472 ; control + 458
        0x0800043e:    2800        .(      CMP      r0,#0
        0x08000440:    d03f        ?.      BEQ      0x80004c2 ; control + 538
        0x08000442:    69a0        .i      LDR      r0,[r4,#0x18]
        0x08000444:    bbe8        ..      CBNZ     r0,0x80004c2 ; control + 538
        0x08000446:    f8c9a004    ....    STR      r10,[r9,#4]
        0x0800044a:    f8c9a05c    ..\.    STR      r10,[r9,#0x5c]
        0x0800044e:    2008        .       MOVS     r0,#8
        0x08000450:    f8c9a008    ....    STR      r10,[r9,#8]
        0x08000454:    f04f0800    O...    MOV      r8,#0
        0x08000458:    f8c90058    ..X.    STR      r0,[r9,#0x58]
        0x0800045c:    e08a        ..      B        0x8000574 ; control + 716
        0x0800045e:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x08000462:    b371        q.      CBZ      r1,0x80004c2 ; control + 538
        0x08000464:    68a9        .h      LDR      r1,[r5,#8]
        0x08000466:    2906        .)      CMP      r1,#6
        0x08000468:    d003        ..      BEQ      0x8000472 ; control + 458
        0x0800046a:    2907        .)      CMP      r1,#7
        0x0800046c:    d005        ..      BEQ      0x800047a ; control + 466
        0x0800046e:    68e8        .h      LDR      r0,[r5,#0xc]
        0x08000470:    b130        0.      CBZ      r0,0x8000480 ; control + 472
        0x08000472:    2002        .       MOVS     r0,#2
        0x08000474:    f000f9ec    ....    BL       dc_lock ; 0x8000850
        0x08000478:    e07c        |.      B        0x8000574 ; control + 716
        0x0800047a:    2800        .(      CMP      r0,#0
        0x0800047c:    d1f9        ..      BNE      0x8000472 ; control + 458
        0x0800047e:    e079        y.      B        0x8000574 ; control + 716
        0x08000480:    b12f        /.      CBZ      r7,0x800048e ; control + 486
        0x08000482:    7838        8x      LDRB     r0,[r7,#0]
        0x08000484:    b118        ..      CBZ      r0,0x800048e ; control + 486
        0x08000486:    4639        9F      MOV      r1,r7
        0x08000488:    4620         F      MOV      r0,r4
        0x0800048a:    f000f8f3    ....    BL       dc_command ; 0x8000674
        0x0800048e:    f8d90000    ....    LDR      r0,[r9,#0]
        0x08000492:    b9c8        ..      CBNZ     r0,0x80004c8 ; control + 544
        0x08000494:    9802        ..      LDR      r0,[sp,#8]
        0x08000496:    b1b8        ..      CBZ      r0,0x80004c8 ; control + 544
        0x08000498:    f8d90004    ....    LDR      r0,[r9,#4]
        0x0800049c:    2804        .(      CMP      r0,#4
        0x0800049e:    d113        ..      BNE      0x80004c8 ; control + 544
        0x080004a0:    68a8        .h      LDR      r0,[r5,#8]
        0x080004a2:    2804        .(      CMP      r0,#4
        0x080004a4:    d110        ..      BNE      0x80004c8 ; control + 544
        0x080004a6:    68e8        .h      LDR      r0,[r5,#0xc]
        0x080004a8:    b970        p.      CBNZ     r0,0x80004c8 ; control + 544
        0x080004aa:    4620         F      MOV      r0,r4
        0x080004ac:    f000f8ce    ....    BL       dc_both_still ; 0x800064c
        0x080004b0:    b150        P.      CBZ      r0,0x80004c8 ; control + 544
        0x080004b2:    b127        '.      CBZ      r7,0x80004be ; control + 534
        0x080004b4:    7838        8x      LDRB     r0,[r7,#0]
        0x080004b6:    284f        O(      CMP      r0,#0x4f
        0x080004b8:    d101        ..      BNE      0x80004be ; control + 534
        0x080004ba:    7878        xx      LDRB     r0,[r7,#1]
        0x080004bc:    b120         .      CBZ      r0,0x80004c8 ; control + 544
        0x080004be:    2001        .       MOVS     r0,#1
        0x080004c0:    e000        ..      B        0x80004c4 ; control + 540
        0x080004c2:    e057        W.      B        0x8000574 ; control + 716
        0x080004c4:    f000fb96    ....    BL       dc_request_grip ; 0x8000bf4
        0x080004c8:    f8d90078    ..x.    LDR      r0,[r9,#0x78]
        0x080004cc:    464f        OF      MOV      r7,r9
        0x080004ce:    b188        ..      CBZ      r0,0x80004f4 ; control + 588
        0x080004d0:    6878        xh      LDR      r0,[r7,#4]
        0x080004d2:    b978        x.      CBNZ     r0,0x80004f4 ; control + 588
        0x080004d4:    68a8        .h      LDR      r0,[r5,#8]
        0x080004d6:    b968        h.      CBNZ     r0,0x80004f4 ; control + 588
        0x080004d8:    4620         F      MOV      r0,r4
        0x080004da:    f000facd    ....    BL       dc_open ; 0x8000a78
        0x080004de:    b148        H.      CBZ      r0,0x80004f4 ; control + 588
        0x080004e0:    4620         F      MOV      r0,r4
        0x080004e2:    f000f8b3    ....    BL       dc_both_still ; 0x800064c
        0x080004e6:    b128        (.      CBZ      r0,0x80004f4 ; control + 588
        0x080004e8:    f8c7a078    ..x.    STR      r10,[r7,#0x78]
        0x080004ec:    2102        .!      MOVS     r1,#2
        0x080004ee:    f8c7a01c    ....    STR      r10,[r7,#0x1c]
        0x080004f2:    6079        y`      STR      r1,[r7,#4]
        0x080004f4:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x080004f6:    b338        8.      CBZ      r0,0x8000548 ; control + 672
        0x080004f8:    6878        xh      LDR      r0,[r7,#4]
        0x080004fa:    2804        .(      CMP      r0,#4
        0x080004fc:    d124        $.      BNE      0x8000548 ; control + 672
        0x080004fe:    68a8        .h      LDR      r0,[r5,#8]
        0x08000500:    2804        .(      CMP      r0,#4
        0x08000502:    d121        !.      BNE      0x8000548 ; control + 672
        0x08000504:    4620         F      MOV      r0,r4
        0x08000506:    f000f8a1    ....    BL       dc_both_still ; 0x800064c
        0x0800050a:    b1e8        ..      CBZ      r0,0x8000548 ; control + 672
        0x0800050c:    2001        .       MOVS     r0,#1
        0x0800050e:    f000fb71    ..q.    BL       dc_request_grip ; 0x8000bf4
        0x08000512:    4620         F      MOV      r0,r4
        0x08000514:    f000f988    ....    BL       dc_gripped ; 0x8000828
        0x08000518:    b1b0        ..      CBZ      r0,0x8000548 ; control + 672
        0x0800051a:    4949        II      LDR      r1,[pc,#292] ; [0x8000640] = 0x8001c28
        0x0800051c:    4847        GH      LDR      r0,[pc,#284] ; [0x800063c] = 0x2000012c
        0x0800051e:    e9d12300    ...#    LDRD     r2,r3,[r1,#0]
        0x08000522:    3058        X0      ADDS     r0,r0,#0x58
        0x08000524:    e9c0230b    ...#    STRD     r2,r3,[r0,#0x2c]
        0x08000528:    e9d12302    ...#    LDRD     r2,r3,[r1,#8]
        0x0800052c:    e9c0230d    ...#    STRD     r2,r3,[r0,#0x34]
        0x08000530:    e9d12104    ...!    LDRD     r2,r1,[r1,#0x10]
        0x08000534:    e9c0210f    ...!    STRD     r2,r1,[r0,#0x3c]
        0x08000538:    6db8        .m      LDR      r0,[r7,#0x58]
        0x0800053a:    2103        .!      MOVS     r1,#3
        0x0800053c:    f0400018    @...    ORR      r0,r0,#0x18
        0x08000540:    65b8        .e      STR      r0,[r7,#0x58]
        0x08000542:    4620         F      MOV      r0,r4
        0x08000544:    f000fb62    ..b.    BL       dc_start_path ; 0x8000c0c
        0x08000548:    6d39        9m      LDR      r1,[r7,#0x50]
        0x0800054a:    b109        ..      CBZ      r1,0x8000550 ; control + 680
        0x0800054c:    6920         i      LDR      r0,[r4,#0x10]
        0x0800054e:    e000        ..      B        0x8000552 ; control + 682
        0x08000550:    6960        `i      LDR      r0,[r4,#0x14]
        0x08000552:    b110        ..      CBZ      r0,0x800055a ; control + 690
        0x08000554:    f8c7a054    ..T.    STR      r10,[r7,#0x54]
        0x08000558:    e008        ..      B        0x800056c ; control + 708
        0x0800055a:    6d78        xm      LDR      r0,[r7,#0x54]
        0x0800055c:    b118        ..      CBZ      r0,0x8000566 ; control + 702
        0x0800055e:    1e40        @.      SUBS     r0,r0,#1
        0x08000560:    6578        xe      STR      r0,[r7,#0x54]
        0x08000562:    f43faf1c    ?...    BEQ      0x800039e ; control + 246
        0x08000566:    b109        ..      CBZ      r1,0x800056c ; control + 708
        0x08000568:    2800        .(      CMP      r0,#0
        0x0800056a:    d0fa        ..      BEQ      0x8000562 ; control + 698
        0x0800056c:    4631        1F      MOV      r1,r6
        0x0800056e:    4620         F      MOV      r0,r4
        0x08000570:    f000fb5e    ..^.    BL       dc_step ; 0x8000c30
        0x08000574:    9801        ..      LDR      r0,[sp,#4]
        0x08000576:    b9e0        ..      CBNZ     r0,0x80005b2 ; control + 778
        0x08000578:    464d        MF      MOV      r5,r9
        0x0800057a:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x0800057e:    f000f861    ..a.    BL       dc_abs ; 0x8000644
        0x08000582:    2864        d(      CMP      r0,#0x64
        0x08000584:    db15        ..      BLT      0x80005b2 ; control + 778
        0x08000586:    6868        hh      LDR      r0,[r5,#4]
        0x08000588:    2802        .(      CMP      r0,#2
        0x0800058a:    d012        ..      BEQ      0x80005b2 ; control + 778
        0x0800058c:    6ee8        .n      LDR      r0,[r5,#0x6c]
        0x0800058e:    1c40        @.      ADDS     r0,r0,#1
        0x08000590:    66e8        .f      STR      r0,[r5,#0x6c]
        0x08000592:    286e        n(      CMP      r0,#0x6e
        0x08000594:    db02        ..      BLT      0x800059c ; control + 756
        0x08000596:    2006        .       MOVS     r0,#6
        0x08000598:    f000f95a    ..Z.    BL       dc_lock ; 0x8000850
        0x0800059c:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x080005a0:    6270        pb      STR      r0,[r6,#0x24]
        0x080005a2:    f8d90004    ....    LDR      r0,[r9,#4]
        0x080005a6:    464d        MF      MOV      r5,r9
        0x080005a8:    2806        .(      CMP      r0,#6
        0x080005aa:    d00d        ..      BEQ      0x80005c8 ; control + 800
        0x080005ac:    2807        .(      CMP      r0,#7
        0x080005ae:    d003        ..      BEQ      0x80005b8 ; control + 784
        0x080005b0:    e004        ..      B        0x80005bc ; control + 788
        0x080005b2:    f8c9a06c    ..l.    STR      r10,[r9,#0x6c]
        0x080005b6:    e7f1        ..      B        0x800059c ; control + 756
        0x080005b8:    9800        ..      LDR      r0,[sp,#0]
        0x080005ba:    b128        (.      CBZ      r0,0x80005c8 ; control + 800
        0x080005bc:    2000        .       MOVS     r0,#0
        0x080005be:    62f0        .b      STR      r0,[r6,#0x2c]
        0x080005c0:    6ab0        .j      LDR      r0,[r6,#0x28]
        0x080005c2:    b118        ..      CBZ      r0,0x80005cc ; control + 804
        0x080005c4:    2000        .       MOVS     r0,#0
        0x080005c6:    e002        ..      B        0x80005ce ; control + 806
        0x080005c8:    2001        .       MOVS     r0,#1
        0x080005ca:    e7f8        ..      B        0x80005be ; control + 790
        0x080005cc:    6860        `h      LDR      r0,[r4,#4]
        0x080005ce:    6030        0`      STR      r0,[r6,#0]
        0x080005d0:    6ce8        .l      LDR      r0,[r5,#0x4c]
        0x080005d2:    6070        p`      STR      r0,[r6,#4]
        0x080005d4:    6868        hh      LDR      r0,[r5,#4]
        0x080005d6:    60b0        .`      STR      r0,[r6,#8]
        0x080005d8:    68a8        .h      LDR      r0,[r5,#8]
        0x080005da:    60f0        .`      STR      r0,[r6,#0xc]
        0x080005dc:    6e28        (n      LDR      r0,[r5,#0x60]
        0x080005de:    61b0        .a      STR      r0,[r6,#0x18]
        0x080005e0:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x080005e2:    61f0        .a      STR      r0,[r6,#0x1c]
        0x080005e4:    6d28        (m      LDR      r0,[r5,#0x50]
        0x080005e6:    6130        0a      STR      r0,[r6,#0x10]
        0x080005e8:    6e68        hn      LDR      r0,[r5,#0x64]
        0x080005ea:    6170        pa      STR      r0,[r6,#0x14]
        0x080005ec:    f000fbe2    ....    BL       dc_still ; 0x8000db4
        0x080005f0:    b108        ..      CBZ      r0,0x80005f6 ; control + 846
        0x080005f2:    2120         !      MOVS     r1,#0x20
        0x080005f4:    e000        ..      B        0x80005f8 ; control + 848
        0x080005f6:    2100        .!      MOVS     r1,#0
        0x080005f8:    6960        `i      LDR      r0,[r4,#0x14]
        0x080005fa:    b100        ..      CBZ      r0,0x80005fe ; control + 854
        0x080005fc:    2004        .       MOVS     r0,#4
        0x080005fe:    4301        .C      ORRS     r1,r1,r0
        0x08000600:    6daa        .m      LDR      r2,[r5,#0x58]
        0x08000602:    6920         i      LDR      r0,[r4,#0x10]
        0x08000604:    b100        ..      CBZ      r0,0x8000608 ; control + 864
        0x08000606:    2002        .       MOVS     r0,#2
        0x08000608:    4302        .C      ORRS     r2,r2,r0
        0x0800060a:    6ea8        .n      LDR      r0,[r5,#0x68]
        0x0800060c:    4311        .C      ORRS     r1,r1,r2
        0x0800060e:    b100        ..      CBZ      r0,0x8000612 ; control + 874
        0x08000610:    2040        @       MOVS     r0,#0x40
        0x08000612:    4301        .C      ORRS     r1,r1,r0
        0x08000614:    ea5f0008    _...    MOVS     r0,r8
        0x08000618:    d000        ..      BEQ      0x800061c ; control + 884
        0x0800061a:    2080        .       MOVS     r0,#0x80
        0x0800061c:    4301        .C      ORRS     r1,r1,r0
        0x0800061e:    6868        hh      LDR      r0,[r5,#4]
        0x08000620:    2803        .(      CMP      r0,#3
        0x08000622:    d008        ..      BEQ      0x8000636 ; control + 910
        0x08000624:    2804        .(      CMP      r0,#4
        0x08000626:    d006        ..      BEQ      0x8000636 ; control + 910
        0x08000628:    2805        .(      CMP      r0,#5
        0x0800062a:    d004        ..      BEQ      0x8000636 ; control + 910
        0x0800062c:    2000        .       MOVS     r0,#0
        0x0800062e:    4301        .C      ORRS     r1,r1,r0
        0x08000630:    6231        1b      STR      r1,[r6,#0x20]
        0x08000632:    e8bd9fff    ....    POP      {r0-r12,pc}
        0x08000636:    2001        .       MOVS     r0,#1
        0x08000638:    e7f9        ..      B        0x800062e ; control + 902
    $d
        0x0800063a:    0000        ..      DCW    0
        0x0800063c:    2000012c    ,..     DCD    536871212
        0x08000640:    08001c28    (...    DCD    134224936
    $t
    i.dc_abs
    dc_abs
        0x08000644:    2800        .(      CMP      r0,#0
        0x08000646:    da00        ..      BGE      0x800064a ; dc_abs + 6
        0x08000648:    4240        @B      RSBS     r0,r0,#0
        0x0800064a:    4770        pG      BX       lr
    i.dc_both_still
    dc_both_still
        0x0800064c:    b510        ..      PUSH     {r4,lr}
        0x0800064e:    4604        .F      MOV      r4,r0
        0x08000650:    f000fbb0    ....    BL       dc_still ; 0x8000db4
        0x08000654:    b128        (.      CBZ      r0,0x8000662 ; dc_both_still + 22
        0x08000656:    f8940044    ..D.    LDRB     r0,[r4,#0x44]
        0x0800065a:    0680        ..      LSLS     r0,r0,#26
        0x0800065c:    d501        ..      BPL      0x8000662 ; dc_both_still + 22
        0x0800065e:    2001        .       MOVS     r0,#1
        0x08000660:    bd10        ..      POP      {r4,pc}
        0x08000662:    2000        .       MOVS     r0,#0
        0x08000664:    bd10        ..      POP      {r4,pc}
    i.dc_bound
    dc_bound
        0x08000666:    4288        .B      CMP      r0,r1
        0x08000668:    dc02        ..      BGT      0x8000670 ; dc_bound + 10
        0x0800066a:    4249        IB      RSBS     r1,r1,#0
        0x0800066c:    4288        .B      CMP      r0,r1
        0x0800066e:    da00        ..      BGE      0x8000672 ; dc_bound + 12
        0x08000670:    4608        .F      MOV      r0,r1
        0x08000672:    4770        pG      BX       lr
    i.dc_command
    dc_command
        0x08000674:    e92d43f3    -..C    PUSH     {r0,r1,r4-r9,lr}
        0x08000678:    4d6a        jM      LDR      r5,[pc,#424] ; [0x8000824] = 0x2000012c
        0x0800067a:    4606        .F      MOV      r6,r0
        0x0800067c:    b081        ..      SUB      sp,sp,#4
        0x0800067e:    6868        hh      LDR      r0,[r5,#4]
        0x08000680:    2804        .(      CMP      r0,#4
        0x08000682:    d102        ..      BNE      0x800068a ; dc_command + 22
        0x08000684:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x08000686:    2804        .(      CMP      r0,#4
        0x08000688:    d012        ..      BEQ      0x80006b0 ; dc_command + 60
        0x0800068a:    2700        .'      MOVS     r7,#0
        0x0800068c:    4630        0F      MOV      r0,r6
        0x0800068e:    f7ffffdd    ....    BL       dc_both_still ; 0x800064c
        0x08000692:    4680        .F      MOV      r8,r0
        0x08000694:    9802        ..      LDR      r0,[sp,#8]
        0x08000696:    f04f0900    O...    MOV      r9,#0
        0x0800069a:    f8104b01    ...K    LDRB     r4,[r0],#1
        0x0800069e:    9002        ..      STR      r0,[sp,#8]
        0x080006a0:    2c4a        J,      CMP      r4,#0x4a
        0x080006a2:    d007        ..      BEQ      0x80006b4 ; dc_command + 64
        0x080006a4:    2101        .!      MOVS     r1,#1
        0x080006a6:    2c48        H,      CMP      r4,#0x48
        0x080006a8:    d02b        +.      BEQ      0x8000702 ; dc_command + 142
        0x080006aa:    2c47        G,      CMP      r4,#0x47
        0x080006ac:    d031        1.      BEQ      0x8000712 ; dc_command + 158
        0x080006ae:    e046        F.      B        0x800073e ; dc_command + 202
        0x080006b0:    2701        .'      MOVS     r7,#1
        0x080006b2:    e7eb        ..      B        0x800068c ; dc_command + 24
        0x080006b4:    6828        (h      LDR      r0,[r5,#0]
        0x080006b6:    b3a8        ..      CBZ      r0,0x8000724 ; dc_command + 176
        0x080006b8:    6868        hh      LDR      r0,[r5,#4]
        0x080006ba:    b108        ..      CBZ      r0,0x80006c0 ; dc_command + 76
        0x080006bc:    2801        .(      CMP      r0,#1
        0x080006be:    d13e        >.      BNE      0x800073e ; dc_command + 202
        0x080006c0:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x080006c2:    b108        ..      CBZ      r0,0x80006c8 ; dc_command + 84
        0x080006c4:    2801        .(      CMP      r0,#1
        0x080006c6:    d13a        :.      BNE      0x800073e ; dc_command + 202
        0x080006c8:    4630        0F      MOV      r0,r6
        0x080006ca:    f000f9d5    ....    BL       dc_open ; 0x8000a78
        0x080006ce:    b348        H.      CBZ      r0,0x8000724 ; dc_command + 176
        0x080006d0:    4669        iF      MOV      r1,sp
        0x080006d2:    a802        ..      ADD      r0,sp,#8
        0x080006d4:    f000f9a8    ....    BL       dc_number ; 0x8000a28
        0x080006d8:    b320         .      CBZ      r0,0x8000724 ; dc_command + 176
        0x080006da:    9802        ..      LDR      r0,[sp,#8]
        0x080006dc:    7800        .x      LDRB     r0,[r0,#0]
        0x080006de:    bb08        ..      CBNZ     r0,0x8000724 ; dc_command + 176
        0x080006e0:    9800        ..      LDR      r0,[sp,#0]
        0x080006e2:    f7ffffaf    ....    BL       dc_abs ; 0x8000644
        0x080006e6:    f5b07f61    ..a.    CMP      r0,#0x384
        0x080006ea:    dc28        (.      BGT      0x800073e ; dc_command + 202
        0x080006ec:    6868        hh      LDR      r0,[r5,#4]
        0x080006ee:    b908        ..      CBNZ     r0,0x80006f4 ; dc_command + 128
        0x080006f0:    f8c5901c    ....    STR      r9,[r5,#0x1c]
        0x080006f4:    9800        ..      LDR      r0,[sp,#0]
        0x080006f6:    61a8        .a      STR      r0,[r5,#0x18]
        0x080006f8:    b100        ..      CBZ      r0,0x80006fc ; dc_command + 136
        0x080006fa:    2001        .       MOVS     r0,#1
        0x080006fc:    6068        h`      STR      r0,[r5,#4]
        0x080006fe:    e8bd83fe    ....    POP      {r1-r9,pc}
        0x08000702:    7800        .x      LDRB     r0,[r0,#0]
        0x08000704:    b970        p.      CBNZ     r0,0x8000724 ; dc_command + 176
        0x08000706:    6828        (h      LDR      r0,[r5,#0]
        0x08000708:    b160        `.      CBZ      r0,0x8000724 ; dc_command + 176
        0x0800070a:    6868        hh      LDR      r0,[r5,#4]
        0x0800070c:    b950        P.      CBNZ     r0,0x8000724 ; dc_command + 176
        0x0800070e:    67a9        .g      STR      r1,[r5,#0x78]
        0x08000710:    e7f5        ..      B        0x80006fe ; dc_command + 138
        0x08000712:    7800        .x      LDRB     r0,[r0,#0]
        0x08000714:    b930        0.      CBNZ     r0,0x8000724 ; dc_command + 176
        0x08000716:    6828        (h      LDR      r0,[r5,#0]
        0x08000718:    b120         .      CBZ      r0,0x8000724 ; dc_command + 176
        0x0800071a:    6fe8        .o      LDR      r0,[r5,#0x7c]
        0x0800071c:    b118        ..      CBZ      r0,0x8000726 ; dc_command + 178
        0x0800071e:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x08000722:    e7ec        ..      B        0x80006fe ; dc_command + 138
        0x08000724:    e00b        ..      B        0x800073e ; dc_command + 202
        0x08000726:    6868        hh      LDR      r0,[r5,#4]
        0x08000728:    b128        (.      CBZ      r0,0x8000736 ; dc_command + 194
        0x0800072a:    2802        .(      CMP      r0,#2
        0x0800072c:    d003        ..      BEQ      0x8000736 ; dc_command + 194
        0x0800072e:    2803        .(      CMP      r0,#3
        0x08000730:    d001        ..      BEQ      0x8000736 ; dc_command + 194
        0x08000732:    2804        .(      CMP      r0,#4
        0x08000734:    d1e3        ..      BNE      0x80006fe ; dc_command + 138
        0x08000736:    67e9        .g      STR      r1,[r5,#0x7c]
        0x08000738:    2800        .(      CMP      r0,#0
        0x0800073a:    d0e8        ..      BEQ      0x800070e ; dc_command + 154
        0x0800073c:    e7df        ..      B        0x80006fe ; dc_command + 138
        0x0800073e:    f1b80f00    ....    CMP      r8,#0
        0x08000742:    d00e        ..      BEQ      0x8000762 ; dc_command + 238
        0x08000744:    9802        ..      LDR      r0,[sp,#8]
        0x08000746:    7800        .x      LDRB     r0,[r0,#0]
        0x08000748:    b958        X.      CBNZ     r0,0x8000762 ; dc_command + 238
        0x0800074a:    2c43        C,      CMP      r4,#0x43
        0x0800074c:    d002        ..      BEQ      0x8000754 ; dc_command + 224
        0x0800074e:    2c4f        O,      CMP      r4,#0x4f
        0x08000750:    d002        ..      BEQ      0x8000758 ; dc_command + 228
        0x08000752:    e006        ..      B        0x8000762 ; dc_command + 238
        0x08000754:    b9a7        ..      CBNZ     r7,0x8000780 ; dc_command + 268
        0x08000756:    e004        ..      B        0x8000762 ; dc_command + 238
        0x08000758:    b987        ..      CBNZ     r7,0x800077c ; dc_command + 264
        0x0800075a:    6868        hh      LDR      r0,[r5,#4]
        0x0800075c:    b908        ..      CBNZ     r0,0x8000762 ; dc_command + 238
        0x0800075e:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x08000760:    b160        `.      CBZ      r0,0x800077c ; dc_command + 264
        0x08000762:    6828        (h      LDR      r0,[r5,#0]
        0x08000764:    2800        .(      CMP      r0,#0
        0x08000766:    d0ca        ..      BEQ      0x80006fe ; dc_command + 138
        0x08000768:    6868        hh      LDR      r0,[r5,#4]
        0x0800076a:    2804        .(      CMP      r0,#4
        0x0800076c:    d001        ..      BEQ      0x8000772 ; dc_command + 254
        0x0800076e:    2800        .(      CMP      r0,#0
        0x08000770:    d1c5        ..      BNE      0x80006fe ; dc_command + 138
        0x08000772:    2c46        F,      CMP      r4,#0x46
        0x08000774:    d00c        ..      BEQ      0x8000790 ; dc_command + 284
        0x08000776:    2c4b        K,      CMP      r4,#0x4b
        0x08000778:    d00a        ..      BEQ      0x8000790 ; dc_command + 284
        0x0800077a:    e011        ..      B        0x80007a0 ; dc_command + 300
        0x0800077c:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x08000780:    2c43        C,      CMP      r4,#0x43
        0x08000782:    d003        ..      BEQ      0x800078c ; dc_command + 280
        0x08000784:    2000        .       MOVS     r0,#0
        0x08000786:    f000fa35    ..5.    BL       dc_request_grip ; 0x8000bf4
        0x0800078a:    e7b8        ..      B        0x80006fe ; dc_command + 138
        0x0800078c:    2001        .       MOVS     r0,#1
        0x0800078e:    e7fa        ..      B        0x8000786 ; dc_command + 274
        0x08000790:    9902        ..      LDR      r1,[sp,#8]
        0x08000792:    7808        .x      LDRB     r0,[r1,#0]
        0x08000794:    2830        0(      CMP      r0,#0x30
        0x08000796:    d001        ..      BEQ      0x800079c ; dc_command + 296
        0x08000798:    2831        1(      CMP      r0,#0x31
        0x0800079a:    d101        ..      BNE      0x80007a0 ; dc_command + 300
        0x0800079c:    7849        Ix      LDRB     r1,[r1,#1]
        0x0800079e:    b311        ..      CBZ      r1,0x80007e6 ; dc_command + 370
        0x080007a0:    2c44        D,      CMP      r4,#0x44
        0x080007a2:    d02d        -.      BEQ      0x8000800 ; dc_command + 396
        0x080007a4:    2c4d        M,      CMP      r4,#0x4d
        0x080007a6:    d1aa        ..      BNE      0x80006fe ; dc_command + 138
        0x080007a8:    2f00        ./      CMP      r7,#0
        0x080007aa:    d0a8        ..      BEQ      0x80006fe ; dc_command + 138
        0x080007ac:    f1b80f00    ....    CMP      r8,#0
        0x080007b0:    d0a5        ..      BEQ      0x80006fe ; dc_command + 138
        0x080007b2:    4630        0F      MOV      r0,r6
        0x080007b4:    f000f838    ..8.    BL       dc_gripped ; 0x8000828
        0x080007b8:    2800        .(      CMP      r0,#0
        0x080007ba:    d0a0        ..      BEQ      0x80006fe ; dc_command + 138
        0x080007bc:    6870        ph      LDR      r0,[r6,#4]
        0x080007be:    6de9        .m      LDR      r1,[r5,#0x5c]
        0x080007c0:    4408        .D      ADD      r0,r0,r1
        0x080007c2:    f7ffff3f    ..?.    BL       dc_abs ; 0x8000644
        0x080007c6:    f5b06f87    ...o    CMP      r0,#0x438
        0x080007ca:    dc98        ..      BGT      0x80006fe ; dc_command + 138
        0x080007cc:    9802        ..      LDR      r0,[sp,#8]
        0x080007ce:    f000f969    ..i.    BL       dc_path ; 0x8000aa4
        0x080007d2:    9000        ..      STR      r0,[sp,#0]
        0x080007d4:    2800        .(      CMP      r0,#0
        0x080007d6:    d092        ..      BEQ      0x80006fe ; dc_command + 138
        0x080007d8:    4601        .F      MOV      r1,r0
        0x080007da:    4630        0F      MOV      r0,r6
        0x080007dc:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x080007e0:    f000fa14    ....    BL       dc_start_path ; 0x8000c0c
        0x080007e4:    e78b        ..      B        0x80006fe ; dc_command + 138
        0x080007e6:    2c46        F,      CMP      r4,#0x46
        0x080007e8:    d006        ..      BEQ      0x80007f8 ; dc_command + 388
        0x080007ea:    2110        .!      MOVS     r1,#0x10
        0x080007ec:    2831        1(      CMP      r0,#0x31
        0x080007ee:    6da8        .m      LDR      r0,[r5,#0x58]
        0x080007f0:    d004        ..      BEQ      0x80007fc ; dc_command + 392
        0x080007f2:    4388        .C      BICS     r0,r0,r1
        0x080007f4:    65a8        .e      STR      r0,[r5,#0x58]
        0x080007f6:    e782        ..      B        0x80006fe ; dc_command + 138
        0x080007f8:    2108        .!      MOVS     r1,#8
        0x080007fa:    e7f7        ..      B        0x80007ec ; dc_command + 376
        0x080007fc:    4308        .C      ORRS     r0,r0,r1
        0x080007fe:    e7f9        ..      B        0x80007f4 ; dc_command + 384
        0x08000800:    4669        iF      MOV      r1,sp
        0x08000802:    a802        ..      ADD      r0,sp,#8
        0x08000804:    f000f910    ....    BL       dc_number ; 0x8000a28
        0x08000808:    2800        .(      CMP      r0,#0
        0x0800080a:    d08a        ..      BEQ      0x8000722 ; dc_command + 174
        0x0800080c:    9802        ..      LDR      r0,[sp,#8]
        0x0800080e:    7800        .x      LDRB     r0,[r0,#0]
        0x08000810:    2800        .(      CMP      r0,#0
        0x08000812:    d186        ..      BNE      0x8000722 ; dc_command + 174
        0x08000814:    9800        ..      LDR      r0,[sp,#0]
        0x08000816:    f7ffff15    ....    BL       dc_abs ; 0x8000644
        0x0800081a:    285a        Z(      CMP      r0,#0x5a
        0x0800081c:    dc8e        ..      BGT      0x800073c ; dc_command + 200
        0x0800081e:    9800        ..      LDR      r0,[sp,#0]
        0x08000820:    65e8        .e      STR      r0,[r5,#0x5c]
        0x08000822:    e76c        l.      B        0x80006fe ; dc_command + 138
    $d
        0x08000824:    2000012c    ,..     DCD    536871212
    $t
    i.dc_gripped
    dc_gripped
        0x08000828:    4908        .I      LDR      r1,[pc,#32] ; [0x800084c] = 0x2000012c
        0x0800082a:    6d09        .m      LDR      r1,[r1,#0x50]
        0x0800082c:    b159        Y.      CBZ      r1,0x8000846 ; dc_gripped + 30
        0x0800082e:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000830:    b149        I.      CBZ      r1,0x8000846 ; dc_gripped + 30
        0x08000832:    6941        Ai      LDR      r1,[r0,#0x14]
        0x08000834:    b939        9.      CBNZ     r1,0x8000846 ; dc_gripped + 30
        0x08000836:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x08000838:    b129        ).      CBZ      r1,0x8000846 ; dc_gripped + 30
        0x0800083a:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x0800083e:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x08000842:    2801        .(      CMP      r0,#1
        0x08000844:    d000        ..      BEQ      0x8000848 ; dc_gripped + 32
        0x08000846:    2000        .       MOVS     r0,#0
        0x08000848:    4770        pG      BX       lr
    $d
        0x0800084a:    0000        ..      DCW    0
        0x0800084c:    2000012c    ,..     DCD    536871212
    $t
    i.dc_lock
    dc_lock
        0x08000850:    490b        .I      LDR      r1,[pc,#44] ; [0x8000880] = 0x2000012c
        0x08000852:    684a        Jh      LDR      r2,[r1,#4]
        0x08000854:    2a06        .*      CMP      r2,#6
        0x08000856:    d000        ..      BEQ      0x800085a ; dc_lock + 10
        0x08000858:    6088        .`      STR      r0,[r1,#8]
        0x0800085a:    2006        .       MOVS     r0,#6
        0x0800085c:    6048        H`      STR      r0,[r1,#4]
        0x0800085e:    2000        .       MOVS     r0,#0
        0x08000860:    6548        He      STR      r0,[r1,#0x54]
        0x08000862:    6608        .f      STR      r0,[r1,#0x60]
        0x08000864:    f8c100a4    ....    STR      r0,[r1,#0xa4]
        0x08000868:    f8c100b0    ....    STR      r0,[r1,#0xb0]
        0x0800086c:    6188        .a      STR      r0,[r1,#0x18]
        0x0800086e:    6748        Hg      STR      r0,[r1,#0x74]
        0x08000870:    6708        .g      STR      r0,[r1,#0x70]
        0x08000872:    66c8        .f      STR      r0,[r1,#0x6c]
        0x08000874:    6688        .f      STR      r0,[r1,#0x68]
        0x08000876:    6648        Hf      STR      r0,[r1,#0x64]
        0x08000878:    67c8        .g      STR      r0,[r1,#0x7c]
        0x0800087a:    6788        .g      STR      r0,[r1,#0x78]
        0x0800087c:    4770        pG      BX       lr
    $d
        0x0800087e:    0000        ..      DCW    0
        0x08000880:    2000012c    ,..     DCD    536871212
    $t
    i.dc_motion
    dc_motion
        0x08000884:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x08000888:    4e66        fN      LDR      r6,[pc,#408] ; [0x8000a24] = 0x2000012c
        0x0800088a:    4605        .F      MOV      r5,r0
        0x0800088c:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x08000890:    6a41        Aj      LDR      r1,[r0,#0x24]
        0x08000892:    6832        2h      LDR      r2,[r6,#0]
        0x08000894:    6840        @h      LDR      r0,[r0,#4]
        0x08000896:    b10a        ..      CBZ      r2,0x800089c ; dc_motion + 24
        0x08000898:    1a08        ..      SUBS     r0,r1,r0
        0x0800089a:    e000        ..      B        0x800089e ; dc_motion + 26
        0x0800089c:    1a40        @.      SUBS     r0,r0,r1
        0x0800089e:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x080008a0:    1a40        @.      SUBS     r0,r0,r1
        0x080008a2:    4681        .F      MOV      r9,r0
        0x080008a4:    f7fffece    ....    BL       dc_abs ; 0x8000644
        0x080008a8:    f04f0b00    O...    MOV      r11,#0
        0x080008ac:    2826        &(      CMP      r0,#0x26
        0x080008ae:    dd02        ..      BLE      0x80008b6 ; dc_motion + 50
        0x080008b0:    2001        .       MOVS     r0,#1
        0x080008b2:    6670        pf      STR      r0,[r6,#0x64]
        0x080008b4:    e00b        ..      B        0x80008ce ; dc_motion + 74
        0x080008b6:    4648        HF      MOV      r0,r9
        0x080008b8:    f7fffec4    ....    BL       dc_abs ; 0x8000644
        0x080008bc:    2816        .(      CMP      r0,#0x16
        0x080008be:    dc02        ..      BGT      0x80008c6 ; dc_motion + 66
        0x080008c0:    f8c6b064    ..d.    STR      r11,[r6,#0x64]
        0x080008c4:    e001        ..      B        0x80008ca ; dc_motion + 70
        0x080008c6:    6e70        pn      LDR      r0,[r6,#0x64]
        0x080008c8:    b908        ..      CBNZ     r0,0x80008ce ; dc_motion + 74
        0x080008ca:    6960        `i      LDR      r0,[r4,#0x14]
        0x080008cc:    b100        ..      CBZ      r0,0x80008d0 ; dc_motion + 76
        0x080008ce:    2001        .       MOVS     r0,#1
        0x080008d0:    66b0        .f      STR      r0,[r6,#0x68]
        0x080008d2:    4648        HF      MOV      r0,r9
        0x080008d4:    f7fffeb6    ....    BL       dc_abs ; 0x8000644
        0x080008d8:    2826        &(      CMP      r0,#0x26
        0x080008da:    dd02        ..      BLE      0x80008e2 ; dc_motion + 94
        0x080008dc:    6f30        0o      LDR      r0,[r6,#0x70]
        0x080008de:    1c40        @.      ADDS     r0,r0,#1
        0x080008e0:    e000        ..      B        0x80008e4 ; dc_motion + 96
        0x080008e2:    2000        .       MOVS     r0,#0
        0x080008e4:    6730        0g      STR      r0,[r6,#0x70]
        0x080008e6:    28dc        .(      CMP      r0,#0xdc
        0x080008e8:    db01        ..      BLT      0x80008ee ; dc_motion + 106
        0x080008ea:    2007        .       MOVS     r0,#7
        0x080008ec:    e01b        ..      B        0x8000926 ; dc_motion + 162
        0x080008ee:    6830        0h      LDR      r0,[r6,#0]
        0x080008f0:    b118        ..      CBZ      r0,0x80008fa ; dc_motion + 118
        0x080008f2:    f000f917    ....    BL       dc_plan ; 0x8000b24
        0x080008f6:    6e30        0n      LDR      r0,[r6,#0x60]
        0x080008f8:    e003        ..      B        0x8000902 ; dc_motion + 126
        0x080008fa:    6820         h      LDR      r0,[r4,#0]
        0x080008fc:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x080008fe:    4408        .D      ADD      r0,r0,r1
        0x08000900:    6630        0f      STR      r0,[r6,#0x60]
        0x08000902:    6869        ih      LDR      r1,[r5,#4]
        0x08000904:    eba00801    ....    SUB      r8,r0,r1
        0x08000908:    6830        0h      LDR      r0,[r6,#0]
        0x0800090a:    b138        8.      CBZ      r0,0x800091c ; dc_motion + 152
        0x0800090c:    4640        @F      MOV      r0,r8
        0x0800090e:    f7fffe99    ....    BL       dc_abs ; 0x8000644
        0x08000912:    282d        -(      CMP      r0,#0x2d
        0x08000914:    dd02        ..      BLE      0x800091c ; dc_motion + 152
        0x08000916:    6f70        po      LDR      r0,[r6,#0x74]
        0x08000918:    1c40        @.      ADDS     r0,r0,#1
        0x0800091a:    e000        ..      B        0x800091e ; dc_motion + 154
        0x0800091c:    2000        .       MOVS     r0,#0
        0x0800091e:    6770        pg      STR      r0,[r6,#0x74]
        0x08000920:    28b4        .(      CMP      r0,#0xb4
        0x08000922:    db04        ..      BLT      0x800092e ; dc_motion + 170
        0x08000924:    2008        .       MOVS     r0,#8
        0x08000926:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x0800092a:    f7ffbf91    ....    B.W      dc_lock ; 0x8000850
        0x0800092e:    6831        1h      LDR      r1,[r6,#0]
        0x08000930:    b111        ..      CBZ      r1,0x8000938 ; dc_motion + 180
        0x08000932:    f8d600b0    ....    LDR      r0,[r6,#0xb0]
        0x08000936:    e006        ..      B        0x8000946 ; dc_motion + 194
        0x08000938:    f8960058    ..X.    LDRB     r0,[r6,#0x58]
        0x0800093c:    0700        ..      LSLS     r0,r0,#28
        0x0800093e:    d501        ..      BPL      0x8000944 ; dc_motion + 192
        0x08000940:    6860        `h      LDR      r0,[r4,#4]
        0x08000942:    e000        ..      B        0x8000946 ; dc_motion + 194
        0x08000944:    2000        .       MOVS     r0,#0
        0x08000946:    f8962058    ..X     LDRB     r2,[r6,#0x58]
        0x0800094a:    06d2        ..      LSLS     r2,r2,#27
        0x0800094c:    d507        ..      BPL      0x800095e ; dc_motion + 218
        0x0800094e:    b109        ..      CBZ      r1,0x8000954 ; dc_motion + 208
        0x08000950:    270a        .'      MOVS     r7,#0xa
        0x08000952:    e001        ..      B        0x8000958 ; dc_motion + 212
        0x08000954:    f06f0709    o...    MVN      r7,#9
        0x08000958:    fb07f709    ....    MUL      r7,r7,r9
        0x0800095c:    e000        ..      B        0x8000960 ; dc_motion + 220
        0x0800095e:    2700        .'      MOVS     r7,#0
        0x08000960:    6cf1        .l      LDR      r1,[r6,#0x4c]
        0x08000962:    ebc002c0    ....    RSB      r2,r0,r0,LSL #3
        0x08000966:    eba10181    ....    SUB      r1,r1,r1,LSL #2
        0x0800096a:    eb010242    ..B.    ADD      r2,r1,r2,LSL #1
        0x0800096e:    210a        .!      MOVS     r1,#0xa
        0x08000970:    fb92f2f1    ....    SDIV     r2,r2,r1
        0x08000974:    eb080148    ..H.    ADD      r1,r8,r8,LSL #1
        0x08000978:    46b2        .F      MOV      r10,r6
        0x0800097a:    eb0201c1    ....    ADD      r1,r2,r1,LSL #3
        0x0800097e:    19ce        ..      ADDS     r6,r1,r7
        0x08000980:    b950        P.      CBNZ     r0,0x8000998 ; dc_motion + 276
        0x08000982:    4640        @F      MOV      r0,r8
        0x08000984:    f7fffe5e    ..^.    BL       dc_abs ; 0x8000644
        0x08000988:    2801        .(      CMP      r0,#1
        0x0800098a:    dc05        ..      BGT      0x8000998 ; dc_motion + 276
        0x0800098c:    4638        8F      MOV      r0,r7
        0x0800098e:    f7fffe59    ..Y.    BL       dc_abs ; 0x8000644
        0x08000992:    2814        .(      CMP      r0,#0x14
        0x08000994:    dc00        ..      BGT      0x8000998 ; dc_motion + 276
        0x08000996:    2600        .&      MOVS     r6,#0
        0x08000998:    f8da0068    ..h.    LDR      r0,[r10,#0x68]
        0x0800099c:    4657        WF      MOV      r7,r10
        0x0800099e:    b108        ..      CBZ      r0,0x80009a4 ; dc_motion + 288
        0x080009a0:    21e6        .!      MOVS     r1,#0xe6
        0x080009a2:    e001        ..      B        0x80009a8 ; dc_motion + 292
        0x080009a4:    f24031b6    @..1    MOV      r1,#0x3b6
        0x080009a8:    4630        0F      MOV      r0,r6
        0x080009aa:    f7fffe5c    ..\.    BL       dc_bound ; 0x8000666
        0x080009ae:    61b8        .a      STR      r0,[r7,#0x18]
        0x080009b0:    6838        8h      LDR      r0,[r7,#0]
        0x080009b2:    2800        .(      CMP      r0,#0
        0x080009b4:    d031        1.      BEQ      0x8000a1a ; dc_motion + 406
        0x080009b6:    e9d7012a    ..*.    LDRD     r0,r1,[r7,#0xa8]
        0x080009ba:    eb0700c0    ....    ADD      r0,r7,r0,LSL #3
        0x080009be:    f8d00084    ....    LDR      r0,[r0,#0x84]
        0x080009c2:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x080009c6:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x080009ca:    ebb10fc0    ....    CMP      r1,r0,LSL #3
        0x080009ce:    d124        $.      BNE      0x8000a1a ; dc_motion + 406
        0x080009d0:    4640        @F      MOV      r0,r8
        0x080009d2:    f7fffe37    ..7.    BL       dc_abs ; 0x8000644
        0x080009d6:    2801        .(      CMP      r0,#1
        0x080009d8:    dc1f        ..      BGT      0x8000a1a ; dc_motion + 406
        0x080009da:    4648        HF      MOV      r0,r9
        0x080009dc:    f7fffe32    ..2.    BL       dc_abs ; 0x8000644
        0x080009e0:    2801        .(      CMP      r0,#1
        0x080009e2:    dc1a        ..      BGT      0x8000a1a ; dc_motion + 406
        0x080009e4:    f000f9e6    ....    BL       dc_still ; 0x8000db4
        0x080009e8:    2800        .(      CMP      r0,#0
        0x080009ea:    d016        ..      BEQ      0x8000a1a ; dc_motion + 406
        0x080009ec:    6a28        (j      LDR      r0,[r5,#0x20]
        0x080009ee:    2800        .(      CMP      r0,#0
        0x080009f0:    d013        ..      BEQ      0x8000a1a ; dc_motion + 406
        0x080009f2:    68a0        .h      LDR      r0,[r4,#8]
        0x080009f4:    2805        .(      CMP      r0,#5
        0x080009f6:    d110        ..      BNE      0x8000a1a ; dc_motion + 406
        0x080009f8:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x080009fc:    0680        ..      LSLS     r0,r0,#26
        0x080009fe:    d50c        ..      BPL      0x8000a1a ; dc_motion + 406
        0x08000a00:    f8d700a8    ....    LDR      r0,[r7,#0xa8]
        0x08000a04:    1c40        @.      ADDS     r0,r0,#1
        0x08000a06:    f8c700a8    ....    STR      r0,[r7,#0xa8]
        0x08000a0a:    f8d710a4    ....    LDR      r1,[r7,#0xa4]
        0x08000a0e:    4288        .B      CMP      r0,r1
        0x08000a10:    d103        ..      BNE      0x8000a1a ; dc_motion + 406
        0x08000a12:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x08000a14:    b118        ..      CBZ      r0,0x8000a1e ; dc_motion + 410
        0x08000a16:    f8c7b0a8    ....    STR      r11,[r7,#0xa8]
        0x08000a1a:    e8bd9ff0    ....    POP      {r4-r12,pc}
        0x08000a1e:    2004        .       MOVS     r0,#4
        0x08000a20:    6078        x`      STR      r0,[r7,#4]
        0x08000a22:    e7fa        ..      B        0x8000a1a ; dc_motion + 406
    $d
        0x08000a24:    2000012c    ,..     DCD    536871212
    $t
    i.dc_number
    dc_number
        0x08000a28:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08000a2a:    6802        .h      LDR      r2,[r0,#0]
        0x08000a2c:    2300        .#      MOVS     r3,#0
        0x08000a2e:    7814        .x      LDRB     r4,[r2,#0]
        0x08000a30:    2c2d        -,      CMP      r4,#0x2d
        0x08000a32:    d015        ..      BEQ      0x8000a60 ; dc_number + 56
        0x08000a34:    2600        .&      MOVS     r6,#0
        0x08000a36:    2400        .$      MOVS     r4,#0
        0x08000a38:    b106        ..      CBZ      r6,0x8000a3c ; dc_number + 20
        0x08000a3a:    1c52        R.      ADDS     r2,r2,#1
        0x08000a3c:    f06f072f    o./.    MVN      r7,#0x2f
        0x08000a40:    7815        .x      LDRB     r5,[r2,#0]
        0x08000a42:    f1a50c30    ..0.    SUB      r12,r5,#0x30
        0x08000a46:    f1bc0f09    ....    CMP      r12,#9
        0x08000a4a:    d80b        ..      BHI      0x8000a64 ; dc_number + 60
        0x08000a4c:    1c64        d.      ADDS     r4,r4,#1
        0x08000a4e:    2c04        .,      CMP      r4,#4
        0x08000a50:    dc0f        ..      BGT      0x8000a72 ; dc_number + 74
        0x08000a52:    eb030383    ....    ADD      r3,r3,r3,LSL #2
        0x08000a56:    eb070343    ..C.    ADD      r3,r7,r3,LSL #1
        0x08000a5a:    442b        +D      ADD      r3,r3,r5
        0x08000a5c:    1c52        R.      ADDS     r2,r2,#1
        0x08000a5e:    e7ef        ..      B        0x8000a40 ; dc_number + 24
        0x08000a60:    2601        .&      MOVS     r6,#1
        0x08000a62:    e7e8        ..      B        0x8000a36 ; dc_number + 14
        0x08000a64:    b12c        ,.      CBZ      r4,0x8000a72 ; dc_number + 74
        0x08000a66:    6002        .`      STR      r2,[r0,#0]
        0x08000a68:    b106        ..      CBZ      r6,0x8000a6c ; dc_number + 68
        0x08000a6a:    425b        [B      RSBS     r3,r3,#0
        0x08000a6c:    2001        .       MOVS     r0,#1
        0x08000a6e:    600b        .`      STR      r3,[r1,#0]
        0x08000a70:    bdf0        ..      POP      {r4-r7,pc}
        0x08000a72:    2000        .       MOVS     r0,#0
        0x08000a74:    bdf0        ..      POP      {r4-r7,pc}
        0x08000a76:    0000        ..      MOVS     r0,r0
    i.dc_open
    dc_open
        0x08000a78:    4909        .I      LDR      r1,[pc,#36] ; [0x8000aa0] = 0x2000012c
        0x08000a7a:    6d09        .m      LDR      r1,[r1,#0x50]
        0x08000a7c:    b959        Y.      CBNZ     r1,0x8000a96 ; dc_open + 30
        0x08000a7e:    6941        Ai      LDR      r1,[r0,#0x14]
        0x08000a80:    b149        I.      CBZ      r1,0x8000a96 ; dc_open + 30
        0x08000a82:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000a84:    b939        9.      CBNZ     r1,0x8000a96 ; dc_open + 30
        0x08000a86:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x08000a88:    b929        ).      CBNZ     r1,0x8000a96 ; dc_open + 30
        0x08000a8a:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x08000a8e:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x08000a92:    2802        .(      CMP      r0,#2
        0x08000a94:    d001        ..      BEQ      0x8000a9a ; dc_open + 34
        0x08000a96:    2000        .       MOVS     r0,#0
        0x08000a98:    4770        pG      BX       lr
        0x08000a9a:    2001        .       MOVS     r0,#1
        0x08000a9c:    4770        pG      BX       lr
    $d
        0x08000a9e:    0000        ..      DCW    0
        0x08000aa0:    2000012c    ,..     DCD    536871212
    $t
    i.dc_path
    dc_path
        0x08000aa4:    b571        q.      PUSH     {r0,r4-r6,lr}
        0x08000aa6:    4d1e        .M      LDR      r5,[pc,#120] ; [0x8000b20] = 0x2000012c
        0x08000aa8:    b083        ..      SUB      sp,sp,#0xc
        0x08000aaa:    2400        .$      MOVS     r4,#0
        0x08000aac:    f44f6687    O..f    MOV      r6,#0x438
        0x08000ab0:    4669        iF      MOV      r1,sp
        0x08000ab2:    a803        ..      ADD      r0,sp,#0xc
        0x08000ab4:    f7ffffb8    ....    BL       dc_number ; 0x8000a28
        0x08000ab8:    b378        x.      CBZ      r0,0x8000b1a ; dc_path + 118
        0x08000aba:    9800        ..      LDR      r0,[sp,#0]
        0x08000abc:    f7fffdc2    ....    BL       dc_abs ; 0x8000644
        0x08000ac0:    42b0        .B      CMP      r0,r6
        0x08000ac2:    dc2a        *.      BGT      0x8000b1a ; dc_path + 118
        0x08000ac4:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x08000ac6:    9900        ..      LDR      r1,[sp,#0]
        0x08000ac8:    4408        .D      ADD      r0,r0,r1
        0x08000aca:    f7fffdbb    ....    BL       dc_abs ; 0x8000644
        0x08000ace:    42b0        .B      CMP      r0,r6
        0x08000ad0:    dc23        #.      BGT      0x8000b1a ; dc_path + 118
        0x08000ad2:    9803        ..      LDR      r0,[sp,#0xc]
        0x08000ad4:    f8101b01    ....    LDRB     r1,[r0],#1
        0x08000ad8:    9003        ..      STR      r0,[sp,#0xc]
        0x08000ada:    292c        ,)      CMP      r1,#0x2c
        0x08000adc:    d11d        ..      BNE      0x8000b1a ; dc_path + 118
        0x08000ade:    a901        ..      ADD      r1,sp,#4
        0x08000ae0:    a803        ..      ADD      r0,sp,#0xc
        0x08000ae2:    f7ffffa1    ....    BL       dc_number ; 0x8000a28
        0x08000ae6:    b1c0        ..      CBZ      r0,0x8000b1a ; dc_path + 118
        0x08000ae8:    9801        ..      LDR      r0,[sp,#4]
        0x08000aea:    281e        .(      CMP      r0,#0x1e
        0x08000aec:    db15        ..      BLT      0x8000b1a ; dc_path + 118
        0x08000aee:    f5b07f16    ....    CMP      r0,#0x258
        0x08000af2:    dc12        ..      BGT      0x8000b1a ; dc_path + 118
        0x08000af4:    eb0501c4    ....    ADD      r1,r5,r4,LSL #3
        0x08000af8:    9a00        ..      LDR      r2,[sp,#0]
        0x08000afa:    e9c12021    ..!     STRD     r2,r0,[r1,#0x84]
        0x08000afe:    9903        ..      LDR      r1,[sp,#0xc]
        0x08000b00:    7808        .x      LDRB     r0,[r1,#0]
        0x08000b02:    b120         .      CBZ      r0,0x8000b0e ; dc_path + 106
        0x08000b04:    1c49        I.      ADDS     r1,r1,#1
        0x08000b06:    9103        ..      STR      r1,[sp,#0xc]
        0x08000b08:    283b        ;(      CMP      r0,#0x3b
        0x08000b0a:    d106        ..      BNE      0x8000b1a ; dc_path + 118
        0x08000b0c:    e002        ..      B        0x8000b14 ; dc_path + 112
        0x08000b0e:    1c60        `.      ADDS     r0,r4,#1
        0x08000b10:    b004        ..      ADD      sp,sp,#0x10
        0x08000b12:    bd70        p.      POP      {r4-r6,pc}
        0x08000b14:    1c64        d.      ADDS     r4,r4,#1
        0x08000b16:    2c04        .,      CMP      r4,#4
        0x08000b18:    dbca        ..      BLT      0x8000ab0 ; dc_path + 12
        0x08000b1a:    2000        .       MOVS     r0,#0
        0x08000b1c:    e7f8        ..      B        0x8000b10 ; dc_path + 108
    $d
        0x08000b1e:    0000        ..      DCW    0
        0x08000b20:    2000012c    ,..     DCD    536871212
    $t
    i.dc_plan
    dc_plan
        0x08000b24:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08000b28:    4d30        0M      LDR      r5,[pc,#192] ; [0x8000bec] = 0x2000012c
        0x08000b2a:    f8d500a8    ....    LDR      r0,[r5,#0xa8]
        0x08000b2e:    f8d510ac    ....    LDR      r1,[r5,#0xac]
        0x08000b32:    eb0506c0    ....    ADD      r6,r5,r0,LSL #3
        0x08000b36:    f8560f84    V...    LDR      r0,[r6,#0x84]!
        0x08000b3a:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x08000b3e:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x08000b42:    ebc108c0    ....    RSB      r8,r1,r0,LSL #3
        0x08000b46:    4628        (F      MOV      r0,r5
        0x08000b48:    6ea9        .n      LDR      r1,[r5,#0x68]
        0x08000b4a:    f8d020a8    ...     LDR      r2,[r0,#0xa8]
        0x08000b4e:    eb0000c2    ....    ADD      r0,r0,r2,LSL #3
        0x08000b52:    f8d07088    ...p    LDR      r7,[r0,#0x88]
        0x08000b56:    b111        ..      CBZ      r1,0x8000b5e ; dc_plan + 58
        0x08000b58:    2fa0        ./      CMP      r7,#0xa0
        0x08000b5a:    dd00        ..      BLE      0x8000b5e ; dc_plan + 58
        0x08000b5c:    27a0        .'      MOVS     r7,#0xa0
        0x08000b5e:    f8d500b0    ....    LDR      r0,[r5,#0xb0]
        0x08000b62:    f7fffd6f    ..o.    BL       dc_abs ; 0x8000644
        0x08000b66:    4604        .F      MOV      r4,r0
        0x08000b68:    4640        @F      MOV      r0,r8
        0x08000b6a:    f7fffd6b    ..k.    BL       dc_abs ; 0x8000644
        0x08000b6e:    eb000140    ..@.    ADD      r1,r0,r0,LSL #1
        0x08000b72:    fb04f004    ....    MUL      r0,r4,r4
        0x08000b76:    ebb00f41    ..A.    CMP      r0,r1,LSL #1
        0x08000b7a:    da01        ..      BGE      0x8000b80 ; dc_plan + 92
        0x08000b7c:    42bc        .B      CMP      r4,r7
        0x08000b7e:    dd05        ..      BLE      0x8000b8c ; dc_plan + 104
        0x08000b80:    2c03        .,      CMP      r4,#3
        0x08000b82:    dd01        ..      BLE      0x8000b88 ; dc_plan + 100
        0x08000b84:    1ee4        ..      SUBS     r4,r4,#3
        0x08000b86:    e006        ..      B        0x8000b96 ; dc_plan + 114
        0x08000b88:    2400        .$      MOVS     r4,#0
        0x08000b8a:    e004        ..      B        0x8000b96 ; dc_plan + 114
        0x08000b8c:    4639        9F      MOV      r1,r7
        0x08000b8e:    1ce0        ..      ADDS     r0,r4,#3
        0x08000b90:    f7fffd69    ..i.    BL       dc_bound ; 0x8000666
        0x08000b94:    4604        .F      MOV      r4,r0
        0x08000b96:    4640        @F      MOV      r0,r8
        0x08000b98:    f7fffd54    ..T.    BL       dc_abs ; 0x8000644
        0x08000b9c:    42a0        .B      CMP      r0,r4
        0x08000b9e:    dc0b        ..      BGT      0x8000bb8 ; dc_plan + 148
        0x08000ba0:    6830        0h      LDR      r0,[r6,#0]
        0x08000ba2:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000ba6:    4348        HC      MULS     r0,r1,r0
        0x08000ba8:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000bac:    2000        .       MOVS     r0,#0
        0x08000bae:    f8c500b0    ....    STR      r0,[r5,#0xb0]
        0x08000bb2:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000bb6:    e00a        ..      B        0x8000bce ; dc_plan + 170
        0x08000bb8:    f1b80f00    ....    CMP      r8,#0
        0x08000bbc:    da00        ..      BGE      0x8000bc0 ; dc_plan + 156
        0x08000bbe:    4264        dB      RSBS     r4,r4,#0
        0x08000bc0:    f8c540b0    ...@    STR      r4,[r5,#0xb0]
        0x08000bc4:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000bc8:    4420         D      ADD      r0,r0,r4
        0x08000bca:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000bce:    2800        .(      CMP      r0,#0
        0x08000bd0:    da01        ..      BGE      0x8000bd6 ; dc_plan + 178
        0x08000bd2:    4907        .I      LDR      r1,[pc,#28] ; [0x8000bf0] = 0xfffffe0c
        0x08000bd4:    e001        ..      B        0x8000bda ; dc_plan + 182
        0x08000bd6:    f44f71fa    O..q    MOV      r1,#0x1f4
        0x08000bda:    4408        .D      ADD      r0,r0,r1
        0x08000bdc:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000be0:    fb90f0f1    ....    SDIV     r0,r0,r1
        0x08000be4:    6628        (f      STR      r0,[r5,#0x60]
        0x08000be6:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08000bea:    0000        ..      DCW    0
        0x08000bec:    2000012c    ,..     DCD    536871212
        0x08000bf0:    fffffe0c    ....    DCD    4294966796
    $t
    i.dc_request_grip
    dc_request_grip
        0x08000bf4:    4904        .I      LDR      r1,[pc,#16] ; [0x8000c08] = 0x2000012c
        0x08000bf6:    6d0a        .m      LDR      r2,[r1,#0x50]
        0x08000bf8:    4282        .B      CMP      r2,r0
        0x08000bfa:    d003        ..      BEQ      0x8000c04 ; dc_request_grip + 16
        0x08000bfc:    6508        .e      STR      r0,[r1,#0x50]
        0x08000bfe:    f2475030    G.0P    MOV      r0,#0x7530
        0x08000c02:    6548        He      STR      r0,[r1,#0x54]
        0x08000c04:    4770        pG      BX       lr
    $d
        0x08000c06:    0000        ..      DCW    0
        0x08000c08:    2000012c    ,..     DCD    536871212
    $t
    i.dc_start_path
    dc_start_path
        0x08000c0c:    4a07        .J      LDR      r2,[pc,#28] ; [0x8000c2c] = 0x2000012c
        0x08000c0e:    2305        .#      MOVS     r3,#5
        0x08000c10:    6053        S`      STR      r3,[r2,#4]
        0x08000c12:    6840        @h      LDR      r0,[r0,#4]
        0x08000c14:    f44f737a    O.zs    MOV      r3,#0x3e8
        0x08000c18:    4358        XC      MULS     r0,r3,r0
        0x08000c1a:    f8c200ac    ....    STR      r0,[r2,#0xac]
        0x08000c1e:    2000        .       MOVS     r0,#0
        0x08000c20:    f8c200b0    ....    STR      r0,[r2,#0xb0]
        0x08000c24:    e9c21029    ..).    STRD     r1,r0,[r2,#0xa4]
        0x08000c28:    4770        pG      BX       lr
    $d
        0x08000c2a:    0000        ..      DCW    0
        0x08000c2c:    2000012c    ,..     DCD    536871212
    $t
    i.dc_step
    dc_step
        0x08000c30:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08000c34:    4d5e        ^M      LDR      r5,[pc,#376] ; [0x8000db0] = 0x2000012c
        0x08000c36:    4607        .F      MOV      r7,r0
        0x08000c38:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x08000c3c:    4628        (F      MOV      r0,r5
        0x08000c3e:    4689        .F      MOV      r9,r1
        0x08000c40:    6829        )h      LDR      r1,[r5,#0]
        0x08000c42:    6840        @h      LDR      r0,[r0,#4]
        0x08000c44:    f04f0804    O...    MOV      r8,#4
        0x08000c48:    2600        .&      MOVS     r6,#0
        0x08000c4a:    b969        i.      CBNZ     r1,0x8000c68 ; dc_step + 56
        0x08000c4c:    6a39        9j      LDR      r1,[r7,#0x20]
        0x08000c4e:    b159        Y.      CBZ      r1,0x8000c68 ; dc_step + 56
        0x08000c50:    f8941020    .. .    LDRB     r1,[r4,#0x20]
        0x08000c54:    f0010118    ....    AND      r1,r1,#0x18
        0x08000c58:    65a9        .e      STR      r1,[r5,#0x58]
        0x08000c5a:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08000c5c:    65e9        .e      STR      r1,[r5,#0x5c]
        0x08000c5e:    b150        P.      CBZ      r0,0x8000c76 ; dc_step + 70
        0x08000c60:    2804        .(      CMP      r0,#4
        0x08000c62:    d02f        /.      BEQ      0x8000cc4 ; dc_step + 148
        0x08000c64:    2805        .(      CMP      r0,#5
        0x08000c66:    d037        7.      BEQ      0x8000cd8 ; dc_step + 168
        0x08000c68:    2802        .(      CMP      r0,#2
        0x08000c6a:    d00e        ..      BEQ      0x8000c8a ; dc_step + 90
        0x08000c6c:    2803        .(      CMP      r0,#3
        0x08000c6e:    d00c        ..      BEQ      0x8000c8a ; dc_step + 90
        0x08000c70:    2801        .(      CMP      r0,#1
        0x08000c72:    d00a        ..      BEQ      0x8000c8a ; dc_step + 90
        0x08000c74:    e010        ..      B        0x8000c98 ; dc_step + 104
        0x08000c76:    68a0        .h      LDR      r0,[r4,#8]
        0x08000c78:    2803        .(      CMP      r0,#3
        0x08000c7a:    d140        @.      BNE      0x8000cfe ; dc_step + 206
        0x08000c7c:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000c80:    07c0        ..      LSLS     r0,r0,#31
        0x08000c82:    d03c        <.      BEQ      0x8000cfe ; dc_step + 206
        0x08000c84:    2002        .       MOVS     r0,#2
        0x08000c86:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000c88:    6068        h`      STR      r0,[r5,#4]
        0x08000c8a:    4638        8F      MOV      r0,r7
        0x08000c8c:    f7fffef4    ....    BL       dc_open ; 0x8000a78
        0x08000c90:    b360        `.      CBZ      r0,0x8000cec ; dc_step + 188
        0x08000c92:    6868        hh      LDR      r0,[r5,#4]
        0x08000c94:    2801        .(      CMP      r0,#1
        0x08000c96:    d02b        +.      BEQ      0x8000cf0 ; dc_step + 192
        0x08000c98:    6868        hh      LDR      r0,[r5,#4]
        0x08000c9a:    2802        .(      CMP      r0,#2
        0x08000c9c:    d031        1.      BEQ      0x8000d02 ; dc_step + 210
        0x08000c9e:    2803        .(      CMP      r0,#3
        0x08000ca0:    d05e        ^.      BEQ      0x8000d60 ; dc_step + 304
        0x08000ca2:    2804        .(      CMP      r0,#4
        0x08000ca4:    d001        ..      BEQ      0x8000caa ; dc_step + 122
        0x08000ca6:    2805        .(      CMP      r0,#5
        0x08000ca8:    d129        ).      BNE      0x8000cfe ; dc_step + 206
        0x08000caa:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000cae:    07c0        ..      LSLS     r0,r0,#31
        0x08000cb0:    d02c        ,.      BEQ      0x8000d0c ; dc_step + 220
        0x08000cb2:    68a0        .h      LDR      r0,[r4,#8]
        0x08000cb4:    2804        .(      CMP      r0,#4
        0x08000cb6:    d06d        m.      BEQ      0x8000d94 ; dc_step + 356
        0x08000cb8:    2805        .(      CMP      r0,#5
        0x08000cba:    d06b        k.      BEQ      0x8000d94 ; dc_step + 356
        0x08000cbc:    6869        ih      LDR      r1,[r5,#4]
        0x08000cbe:    2904        .)      CMP      r1,#4
        0x08000cc0:    d124        $.      BNE      0x8000d0c ; dc_step + 220
        0x08000cc2:    e061        a.      B        0x8000d88 ; dc_step + 344
        0x08000cc4:    68a0        .h      LDR      r0,[r4,#8]
        0x08000cc6:    2805        .(      CMP      r0,#5
        0x08000cc8:    d1ef        ..      BNE      0x8000caa ; dc_step + 122
        0x08000cca:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000cce:    07c0        ..      LSLS     r0,r0,#31
        0x08000cd0:    d01c        ..      BEQ      0x8000d0c ; dc_step + 220
        0x08000cd2:    2005        .       MOVS     r0,#5
        0x08000cd4:    6068        h`      STR      r0,[r5,#4]
        0x08000cd6:    e7e8        ..      B        0x8000caa ; dc_step + 122
        0x08000cd8:    68a0        .h      LDR      r0,[r4,#8]
        0x08000cda:    2804        .(      CMP      r0,#4
        0x08000cdc:    d1e5        ..      BNE      0x8000caa ; dc_step + 122
        0x08000cde:    672e        .g      STR      r6,[r5,#0x70]
        0x08000ce0:    66ae        .f      STR      r6,[r5,#0x68]
        0x08000ce2:    666e        nf      STR      r6,[r5,#0x64]
        0x08000ce4:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000ce8:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000cea:    e7de        ..      B        0x8000caa ; dc_step + 122
        0x08000cec:    2005        .       MOVS     r0,#5
        0x08000cee:    e02f        /.      B        0x8000d50 ; dc_step + 288
        0x08000cf0:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000cf2:    1c40        @.      ADDS     r0,r0,#1
        0x08000cf4:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000cf6:    28c8        .(      CMP      r0,#0xc8
        0x08000cf8:    dd01        ..      BLE      0x8000cfe ; dc_step + 206
        0x08000cfa:    606e        n`      STR      r6,[r5,#4]
        0x08000cfc:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000cfe:    e8bd87f0    ....    POP      {r4-r10,pc}
        0x08000d02:    6828        (h      LDR      r0,[r5,#0]
        0x08000d04:    b920         .      CBNZ     r0,0x8000d10 ; dc_step + 224
        0x08000d06:    68a0        .h      LDR      r0,[r4,#8]
        0x08000d08:    2803        .(      CMP      r0,#3
        0x08000d0a:    d001        ..      BEQ      0x8000d10 ; dc_step + 224
        0x08000d0c:    2002        .       MOVS     r0,#2
        0x08000d0e:    e01f        ..      B        0x8000d50 ; dc_step + 288
        0x08000d10:    68b8        .h      LDR      r0,[r7,#8]
        0x08000d12:    b1a8        ..      CBZ      r0,0x8000d40 ; dc_step + 272
        0x08000d14:    2101        .!      MOVS     r1,#1
        0x08000d16:    f8c91028    ..(.    STR      r1,[r9,#0x28]
        0x08000d1a:    6828        (h      LDR      r0,[r5,#0]
        0x08000d1c:    b108        ..      CBZ      r0,0x8000d22 ; dc_step + 242
        0x08000d1e:    2003        .       MOVS     r0,#3
        0x08000d20:    e000        ..      B        0x8000d24 ; dc_step + 244
        0x08000d22:    2004        .       MOVS     r0,#4
        0x08000d24:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000d26:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000d28:    612e        .a      STR      r6,[r5,#0x10]
        0x08000d2a:    64ee        .d      STR      r6,[r5,#0x4c]
        0x08000d2c:    616e        na      STR      r6,[r5,#0x14]
        0x08000d2e:    6068        h`      STR      r0,[r5,#4]
        0x08000d30:    2000        .       MOVS     r0,#0
        0x08000d32:    eb050180    ....    ADD      r1,r5,r0,LSL #2
        0x08000d36:    1c40        @.      ADDS     r0,r0,#1
        0x08000d38:    620e        .b      STR      r6,[r1,#0x20]
        0x08000d3a:    280a        .(      CMP      r0,#0xa
        0x08000d3c:    dbf9        ..      BLT      0x8000d32 ; dc_step + 258
        0x08000d3e:    e7de        ..      B        0x8000cfe ; dc_step + 206
        0x08000d40:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000d42:    f64e2160    N.`!    MOV      r1,#0xea60
        0x08000d46:    1c40        @.      ADDS     r0,r0,#1
        0x08000d48:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000d4a:    4288        .B      CMP      r0,r1
        0x08000d4c:    dd04        ..      BLE      0x8000d58 ; dc_step + 296
        0x08000d4e:    2004        .       MOVS     r0,#4
        0x08000d50:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000d54:    f7ffbd7c    ..|.    B.W      dc_lock ; 0x8000850
        0x08000d58:    f06f0081    o...    MVN      r0,#0x81
        0x08000d5c:    61a8        .a      STR      r0,[r5,#0x18]
        0x08000d5e:    e7ce        ..      B        0x8000cfe ; dc_step + 206
        0x08000d60:    6a38        8j      LDR      r0,[r7,#0x20]
        0x08000d62:    b148        H.      CBZ      r0,0x8000d78 ; dc_step + 328
        0x08000d64:    68a0        .h      LDR      r0,[r4,#8]
        0x08000d66:    2804        .(      CMP      r0,#4
        0x08000d68:    d106        ..      BNE      0x8000d78 ; dc_step + 328
        0x08000d6a:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000d6e:    07c0        ..      LSLS     r0,r0,#31
        0x08000d70:    d002        ..      BEQ      0x8000d78 ; dc_step + 328
        0x08000d72:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000d76:    e7c2        ..      B        0x8000cfe ; dc_step + 206
        0x08000d78:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000d7a:    f64e217e    N.~!    MOV      r1,#0xea7e
        0x08000d7e:    1c40        @.      ADDS     r0,r0,#1
        0x08000d80:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000d82:    4288        .B      CMP      r0,r1
        0x08000d84:    dce3        ..      BGT      0x8000d4e ; dc_step + 286
        0x08000d86:    e7ba        ..      B        0x8000cfe ; dc_step + 206
        0x08000d88:    6829        )h      LDR      r1,[r5,#0]
        0x08000d8a:    2900        .)      CMP      r1,#0
        0x08000d8c:    d1be        ..      BNE      0x8000d0c ; dc_step + 220
        0x08000d8e:    2803        .(      CMP      r0,#3
        0x08000d90:    d1bc        ..      BNE      0x8000d0c ; dc_step + 220
        0x08000d92:    e7b4        ..      B        0x8000cfe ; dc_step + 206
        0x08000d94:    6868        hh      LDR      r0,[r5,#4]
        0x08000d96:    2805        .(      CMP      r0,#5
        0x08000d98:    d1b1        ..      BNE      0x8000cfe ; dc_step + 206
        0x08000d9a:    4638        8F      MOV      r0,r7
        0x08000d9c:    f7fffd44    ..D.    BL       dc_gripped ; 0x8000828
        0x08000da0:    2800        .(      CMP      r0,#0
        0x08000da2:    d0a3        ..      BEQ      0x8000cec ; dc_step + 188
        0x08000da4:    4638        8F      MOV      r0,r7
        0x08000da6:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000daa:    f7ffbd6b    ..k.    B.W      dc_motion ; 0x8000884
    $d
        0x08000dae:    0000        ..      DCW    0
        0x08000db0:    2000012c    ,..     DCD    536871212
    $t
    i.dc_still
    dc_still
        0x08000db4:    4804        .H      LDR      r0,[pc,#16] ; [0x8000dc8] = 0x2000012c
        0x08000db6:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000db8:    291e        .)      CMP      r1,#0x1e
        0x08000dba:    db01        ..      BLT      0x8000dc0 ; dc_still + 12
        0x08000dbc:    6980        .i      LDR      r0,[r0,#0x18]
        0x08000dbe:    b108        ..      CBZ      r0,0x8000dc4 ; dc_still + 16
        0x08000dc0:    2000        .       MOVS     r0,#0
        0x08000dc2:    4770        pG      BX       lr
        0x08000dc4:    2001        .       MOVS     r0,#1
        0x08000dc6:    4770        pG      BX       lr
    $d
        0x08000dc8:    2000012c    ,..     DCD    536871212
    $t
    i.debounce
    debounce
        0x08000dcc:    b510        ..      PUSH     {r4,lr}
        0x08000dce:    6814        .h      LDR      r4,[r2,#0]
        0x08000dd0:    4284        .B      CMP      r4,r0
        0x08000dd2:    d003        ..      BEQ      0x8000ddc ; debounce + 16
        0x08000dd4:    6010        .`      STR      r0,[r2,#0]
        0x08000dd6:    2001        .       MOVS     r0,#1
        0x08000dd8:    6018        .`      STR      r0,[r3,#0]
        0x08000dda:    e007        ..      B        0x8000dec ; debounce + 32
        0x08000ddc:    681a        .h      LDR      r2,[r3,#0]
        0x08000dde:    2a0c        .*      CMP      r2,#0xc
        0x08000de0:    d204        ..      BCS      0x8000dec ; debounce + 32
        0x08000de2:    1c52        R.      ADDS     r2,r2,#1
        0x08000de4:    601a        .`      STR      r2,[r3,#0]
        0x08000de6:    2a0c        .*      CMP      r2,#0xc
        0x08000de8:    d100        ..      BNE      0x8000dec ; debounce + 32
        0x08000dea:    6008        .`      STR      r0,[r1,#0]
        0x08000dec:    6808        .h      LDR      r0,[r1,#0]
        0x08000dee:    bd10        ..      POP      {r4,pc}
    i.draw_run
    draw_run
        0x08000df0:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08000df2:    4614        .F      MOV      r4,r2
        0x08000df4:    b09d        ..      SUB      sp,sp,#0x74
        0x08000df6:    22b0        ."      MOVS     r2,#0xb0
        0x08000df8:    eb010141    ..A.    ADD      r1,r1,r1,LSL #1
        0x08000dfc:    eb020040    ..@.    ADD      r0,r2,r0,LSL #1
        0x08000e00:    0049        I.      LSLS     r1,r1,#1
        0x08000e02:    f88d006c    ..l.    STRB     r0,[sp,#0x6c]
        0x08000e06:    f001000f    ....    AND      r0,r1,#0xf
        0x08000e0a:    f88d006d    ..m.    STRB     r0,[sp,#0x6d]
        0x08000e0e:    2010        .       MOVS     r0,#0x10
        0x08000e10:    eb001011    ....    ADD      r0,r0,r1,LSR #4
        0x08000e14:    f88d006e    ..n.    STRB     r0,[sp,#0x6e]
        0x08000e18:    2200        ."      MOVS     r2,#0
        0x08000e1a:    4f23        #O      LDR      r7,[pc,#140] ; [0x8000ea8] = 0x8001c64
        0x08000e1c:    e02f        /.      B        0x8000e7e ; draw_run + 142
        0x08000e1e:    eb020142    ..B.    ADD      r1,r2,r2,LSL #1
        0x08000e22:    466d        mF      MOV      r5,sp
        0x08000e24:    5c98        .\      LDRB     r0,[r3,r2]
        0x08000e26:    eb050641    ..A.    ADD      r6,r5,r1,LSL #1
        0x08000e2a:    2100        .!      MOVS     r1,#0
        0x08000e2c:    f1a00530    ..0.    SUB      r5,r0,#0x30
        0x08000e30:    2d09        .-      CMP      r5,#9
        0x08000e32:    d804        ..      BHI      0x8000e3e ; draw_run + 78
        0x08000e34:    eb000080    ....    ADD      r0,r0,r0,LSL #2
        0x08000e38:    19c1        ..      ADDS     r1,r0,r7
        0x08000e3a:    39f0        .9      SUBS     r1,r1,#0xf0
        0x08000e3c:    e013        ..      B        0x8000e66 ; draw_run + 118
        0x08000e3e:    f1a00541    ..A.    SUB      r5,r0,#0x41
        0x08000e42:    2d19        .-      CMP      r5,#0x19
        0x08000e44:    d805        ..      BHI      0x8000e52 ; draw_run + 98
        0x08000e46:    eb000080    ....    ADD      r0,r0,r0,LSL #2
        0x08000e4a:    19c1        ..      ADDS     r1,r0,r7
        0x08000e4c:    f2a11113    ....    SUB      r1,r1,#0x113
        0x08000e50:    e009        ..      B        0x8000e66 ; draw_run + 118
        0x08000e52:    282b        +(      CMP      r0,#0x2b
        0x08000e54:    d002        ..      BEQ      0x8000e5c ; draw_run + 108
        0x08000e56:    282d        -(      CMP      r0,#0x2d
        0x08000e58:    d003        ..      BEQ      0x8000e62 ; draw_run + 114
        0x08000e5a:    e004        ..      B        0x8000e66 ; draw_run + 118
        0x08000e5c:    4912        .I      LDR      r1,[pc,#72] ; [0x8000ea8] = 0x8001c64
        0x08000e5e:    31b4        .1      ADDS     r1,r1,#0xb4
        0x08000e60:    e001        ..      B        0x8000e66 ; draw_run + 118
        0x08000e62:    4911        .I      LDR      r1,[pc,#68] ; [0x8000ea8] = 0x8001c64
        0x08000e64:    31b9        .1      ADDS     r1,r1,#0xb9
        0x08000e66:    2000        .       MOVS     r0,#0
        0x08000e68:    b109        ..      CBZ      r1,0x8000e6e ; draw_run + 126
        0x08000e6a:    5c0d        .\      LDRB     r5,[r1,r0]
        0x08000e6c:    e000        ..      B        0x8000e70 ; draw_run + 128
        0x08000e6e:    2500        .%      MOVS     r5,#0
        0x08000e70:    5435        5T      STRB     r5,[r6,r0]
        0x08000e72:    1c40        @.      ADDS     r0,r0,#1
        0x08000e74:    2805        .(      CMP      r0,#5
        0x08000e76:    d3f7        ..      BCC      0x8000e68 ; draw_run + 120
        0x08000e78:    2000        .       MOVS     r0,#0
        0x08000e7a:    7170        pq      STRB     r0,[r6,#5]
        0x08000e7c:    1c52        R.      ADDS     r2,r2,#1
        0x08000e7e:    42a2        .B      CMP      r2,r4
        0x08000e80:    d3cd        ..      BCC      0x8000e1e ; draw_run + 46
        0x08000e82:    2203        ."      MOVS     r2,#3
        0x08000e84:    a91b        ..      ADD      r1,sp,#0x6c
        0x08000e86:    2000        .       MOVS     r0,#0
        0x08000e88:    f000fdb0    ....    BL       transfer ; 0x80019ec
        0x08000e8c:    b150        P.      CBZ      r0,0x8000ea4 ; draw_run + 180
        0x08000e8e:    eb040044    ..D.    ADD      r0,r4,r4,LSL #1
        0x08000e92:    0042        B.      LSLS     r2,r0,#1
        0x08000e94:    4669        iF      MOV      r1,sp
        0x08000e96:    2040        @       MOVS     r0,#0x40
        0x08000e98:    f000fda8    ....    BL       transfer ; 0x80019ec
        0x08000e9c:    b110        ..      CBZ      r0,0x8000ea4 ; draw_run + 180
        0x08000e9e:    2001        .       MOVS     r0,#1
        0x08000ea0:    b01d        ..      ADD      sp,sp,#0x74
        0x08000ea2:    bdf0        ..      POP      {r4-r7,pc}
        0x08000ea4:    2000        .       MOVS     r0,#0
        0x08000ea6:    e7fb        ..      B        0x8000ea0 ; draw_run + 176
    $d
        0x08000ea8:    08001c64    d...    DCD    134224996
    $t
    i.encoder
    encoder
        0x08000eac:    490d        .I      LDR      r1,[pc,#52] ; [0x8000ee4] = 0x40013c14
        0x08000eae:    f44f7040    O.@p    MOV      r0,#0x300
        0x08000eb2:    6008        .`      STR      r0,[r1,#0]
        0x08000eb4:    4a0c        .J      LDR      r2,[pc,#48] ; [0x8000ee8] = 0x20000000
        0x08000eb6:    6e50        Pn      LDR      r0,[r2,#0x64]
        0x08000eb8:    2800        .(      CMP      r0,#0
        0x08000eba:    d012        ..      BEQ      0x8000ee2 ; encoder + 54
        0x08000ebc:    480b        .H      LDR      r0,[pc,#44] ; [0x8000eec] = 0x40020000
        0x08000ebe:    6900        .i      LDR      r0,[r0,#0x10]
        0x08000ec0:    6c51        Ql      LDR      r1,[r2,#0x44]
        0x08000ec2:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x08000ec6:    ea810300    ....    EOR      r3,r1,r0
        0x08000eca:    2b03        .+      CMP      r3,#3
        0x08000ecc:    d101        ..      BNE      0x8000ed2 ; encoder + 38
        0x08000ece:    2301        .#      MOVS     r3,#1
        0x08000ed0:    6493        .d      STR      r3,[r2,#0x48]
        0x08000ed2:    4b07        .K      LDR      r3,[pc,#28] ; [0x8000ef0] = 0x8001c40
        0x08000ed4:    eb000181    ....    ADD      r1,r0,r1,LSL #2
        0x08000ed8:    5659        YV      LDRSB    r1,[r3,r1]
        0x08000eda:    6c13        .l      LDR      r3,[r2,#0x40]
        0x08000edc:    4419        .D      ADD      r1,r1,r3
        0x08000ede:    6411        .d      STR      r1,[r2,#0x40]
        0x08000ee0:    6450        Pd      STR      r0,[r2,#0x44]
        0x08000ee2:    4770        pG      BX       lr
    $d
        0x08000ee4:    40013c14    .<.@    DCD    1073822740
        0x08000ee8:    20000000    ...     DCD    536870912
        0x08000eec:    40020000    ...@    DCD    1073872896
        0x08000ef0:    08001c40    @...    DCD    134224960
    $t
    i.grip_status
    grip_status
        0x08000ef4:    f0000006    ....    AND      r0,r0,#6
        0x08000ef8:    2802        .(      CMP      r0,#2
        0x08000efa:    d004        ..      BEQ      0x8000f06 ; grip_status + 18
        0x08000efc:    2804        .(      CMP      r0,#4
        0x08000efe:    d004        ..      BEQ      0x8000f0a ; grip_status + 22
        0x08000f00:    b128        (.      CBZ      r0,0x8000f0e ; grip_status + 26
        0x08000f02:    2058        X       MOVS     r0,#0x58
        0x08000f04:    4770        pG      BX       lr
        0x08000f06:    2043        C       MOVS     r0,#0x43
        0x08000f08:    4770        pG      BX       lr
        0x08000f0a:    204f        O       MOVS     r0,#0x4f
        0x08000f0c:    4770        pG      BX       lr
        0x08000f0e:    202d        -       MOVS     r0,#0x2d
        0x08000f10:    4770        pG      BX       lr
        0x08000f12:    0000        ..      MOVS     r0,r0
    i.guidance
    guidance
        0x08000f14:    e9d01207    ....    LDRD     r1,r2,[r0,#0x1c]
        0x08000f18:    4011        .@      ANDS     r1,r1,r2
        0x08000f1a:    68c2        .h      LDR      r2,[r0,#0xc]
        0x08000f1c:    2a1e        .*      CMP      r2,#0x1e
        0x08000f1e:    db01        ..      BLT      0x8000f24 ; guidance + 16
        0x08000f20:    a027        '.      ADR      r0,{pc}+0xa0 ; 0x8000fc0
        0x08000f22:    4770        pG      BX       lr
        0x08000f24:    6942        Bi      LDR      r2,[r0,#0x14]
        0x08000f26:    b90a        ..      CBNZ     r2,0x8000f2c ; guidance + 24
        0x08000f28:    6982        .i      LDR      r2,[r0,#0x18]
        0x08000f2a:    b1ea        ..      CBZ      r2,0x8000f68 ; guidance + 84
        0x08000f2c:    6b42        Bk      LDR      r2,[r0,#0x34]
        0x08000f2e:    06d3        ..      LSLS     r3,r2,#27
        0x08000f30:    d401        ..      BMI      0x8000f36 ; guidance + 34
        0x08000f32:    a026        &.      ADR      r0,{pc}+0x9a ; 0x8000fcc
        0x08000f34:    4770        pG      BX       lr
        0x08000f36:    0712        ..      LSLS     r2,r2,#28
        0x08000f38:    d401        ..      BMI      0x8000f3e ; guidance + 42
        0x08000f3a:    a027        '.      ADR      r0,{pc}+0x9e ; 0x8000fd8
        0x08000f3c:    4770        pG      BX       lr
        0x08000f3e:    6980        .i      LDR      r0,[r0,#0x18]
        0x08000f40:    2801        .(      CMP      r0,#1
        0x08000f42:    d007        ..      BEQ      0x8000f54 ; guidance + 64
        0x08000f44:    2804        .(      CMP      r0,#4
        0x08000f46:    ea4f6001    O..`    LSL      r0,r1,#24
        0x08000f4a:    d007        ..      BEQ      0x8000f5c ; guidance + 72
        0x08000f4c:    2800        .(      CMP      r0,#0
        0x08000f4e:    da09        ..      BGE      0x8000f64 ; guidance + 80
        0x08000f50:    a024        $.      ADR      r0,{pc}+0x94 ; 0x8000fe4
        0x08000f52:    4770        pG      BX       lr
        0x08000f54:    0608        ..      LSLS     r0,r1,#24
        0x08000f56:    d4fb        ..      BMI      0x8000f50 ; guidance + 60
        0x08000f58:    a024        $.      ADR      r0,{pc}+0x94 ; 0x8000fec
        0x08000f5a:    4770        pG      BX       lr
        0x08000f5c:    2800        .(      CMP      r0,#0
        0x08000f5e:    dbf7        ..      BLT      0x8000f50 ; guidance + 60
        0x08000f60:    a025        %.      ADR      r0,{pc}+0x98 ; 0x8000ff8
        0x08000f62:    4770        pG      BX       lr
        0x08000f64:    a027        '.      ADR      r0,{pc}+0xa0 ; 0x8001004
        0x08000f66:    4770        pG      BX       lr
        0x08000f68:    6902        .i      LDR      r2,[r0,#0x10]
        0x08000f6a:    2a02        .*      CMP      r2,#2
        0x08000f6c:    d008        ..      BEQ      0x8000f80 ; guidance + 108
        0x08000f6e:    2a03        .*      CMP      r2,#3
        0x08000f70:    d008        ..      BEQ      0x8000f84 ; guidance + 112
        0x08000f72:    2a05        .*      CMP      r2,#5
        0x08000f74:    d008        ..      BEQ      0x8000f88 ; guidance + 116
        0x08000f76:    b16a        j.      CBZ      r2,0x8000f94 ; guidance + 128
        0x08000f78:    2a04        .*      CMP      r2,#4
        0x08000f7a:    d011        ..      BEQ      0x8000fa0 ; guidance + 140
        0x08000f7c:    a024        $.      ADR      r0,{pc}+0x94 ; 0x8001010
        0x08000f7e:    4770        pG      BX       lr
        0x08000f80:    a025        %.      ADR      r0,{pc}+0x98 ; 0x8001018
        0x08000f82:    4770        pG      BX       lr
        0x08000f84:    a028        (.      ADR      r0,{pc}+0xa4 ; 0x8001028
        0x08000f86:    4770        pG      BX       lr
        0x08000f88:    6ac0        .j      LDR      r0,[r0,#0x2c]
        0x08000f8a:    b108        ..      CBZ      r0,0x8000f90 ; guidance + 124
        0x08000f8c:    a02a        *.      ADR      r0,{pc}+0xac ; 0x8001038
        0x08000f8e:    4770        pG      BX       lr
        0x08000f90:    a02c        ,.      ADR      r0,{pc}+0xb4 ; 0x8001044
        0x08000f92:    4770        pG      BX       lr
        0x08000f94:    6b00        .k      LDR      r0,[r0,#0x30]
        0x08000f96:    b108        ..      CBZ      r0,0x8000f9c ; guidance + 136
        0x08000f98:    a02c        ,.      ADR      r0,{pc}+0xb4 ; 0x800104c
        0x08000f9a:    4770        pG      BX       lr
        0x08000f9c:    a02e        ..      ADR      r0,{pc}+0xbc ; 0x8001058
        0x08000f9e:    4770        pG      BX       lr
        0x08000fa0:    6a40        @j      LDR      r0,[r0,#0x24]
        0x08000fa2:    b118        ..      CBZ      r0,0x8000fac ; guidance + 152
        0x08000fa4:    078a        ..      LSLS     r2,r1,#30
        0x08000fa6:    d401        ..      BMI      0x8000fac ; guidance + 152
        0x08000fa8:    a02e        ..      ADR      r0,{pc}+0xbc ; 0x8001064
        0x08000faa:    4770        pG      BX       lr
        0x08000fac:    f0010104    ....    AND      r1,r1,#4
        0x08000fb0:    4301        .C      ORRS     r1,r1,r0
        0x08000fb2:    d0f1        ..      BEQ      0x8000f98 ; guidance + 132
        0x08000fb4:    b108        ..      CBZ      r0,0x8000fba ; guidance + 166
        0x08000fb6:    a02e        ..      ADR      r0,{pc}+0xba ; 0x8001070
        0x08000fb8:    4770        pG      BX       lr
        0x08000fba:    a031        1.      ADR      r0,{pc}+0xc6 ; 0x8001080
        0x08000fbc:    4770        pG      BX       lr
    $d
        0x08000fbe:    0000        ..      DCW    0
        0x08000fc0:    43454843    CHEC    DCD    1128613955
        0x08000fc4:    494c204b    K LI    DCD    1229725771
        0x08000fc8:    00004b4e    NK..    DCD    19278
        0x08000fcc:    454c4552    RELE    DCD    1162626386
        0x08000fd0:    20455341    ASE     DCD    541414209
        0x08000fd4:    0000324b    K2..    DCD    12875
        0x08000fd8:    454c4552    RELE    DCD    1162626386
        0x08000fdc:    20455341    ASE     DCD    541414209
        0x08000fe0:    0000314b    K1..    DCD    12619
        0x08000fe4:    444e4553    SEND    DCD    1145980243
        0x08000fe8:    00005520     U..    DCD    21792
        0x08000fec:    43454843    CHEC    DCD    1128613955
        0x08000ff0:    364b204b    K K6    DCD    910893131
        0x08000ff4:    00000000    ....    DCD    0
        0x08000ff8:    43454843    CHEC    DCD    1128613955
        0x08000ffc:    354b204b    K K5    DCD    894115915
        0x08001000:    00000000    ....    DCD    0
        0x08001004:    41454c43    CLEA    DCD    1095060547
        0x08001008:    41462052    R FA    DCD    1095114834
        0x0800100c:    00544c55    ULT.    DCD    5524565
        0x08001010:    54494157    WAIT    DCD    1414086999
        0x08001014:    00000000    ....    DCD    0
        0x08001018:    53455250    PRES    DCD    1397051984
        0x0800101c:    314b2053    S K1    DCD    827007059
        0x08001020:    53414d20     MAS    DCD    1396788512
        0x08001024:    00524554    TER.    DCD    5391700
        0x08001028:    53455250    PRES    DCD    1397051984
        0x0800102c:    354b2053    S K5    DCD    894115923
        0x08001030:    414c5320     SLA    DCD    1095521056
        0x08001034:    00004556    VE..    DCD    17750
        0x08001038:    4e452047    G EN    DCD    1313153095
        0x0800103c:    4c205344    DS L    DCD    1277186884
        0x08001040:    00504f4f    OOP.    DCD    5263183
        0x08001044:    4e4e5552    RUNN    DCD    1313756498
        0x08001048:    00474e49    ING.    DCD    4673097
        0x0800104c:    4e45504f    OPEN    DCD    1313165391
        0x08001050:    544f4220     BOT    DCD    1414480416
        0x08001054:    00000048    H...    DCD    72
        0x08001058:    444e4553    SEND    DCD    1145980243
        0x0800105c:    4f204820     H O    DCD    1327515680
        0x08001060:    00472052    R G.    DCD    4661330
        0x08001064:    534f4c43    CLOS    DCD    1397705795
        0x08001068:    4f422045    E BO    DCD    1329733701
        0x0800106c:    00004854    TH..    DCD    18516
        0x08001070:    444e4553    SEND    DCD    1145980243
        0x08001074:    4d204720     G M    DCD    1293960992
        0x08001078:    20524f20     OR     DCD    542265120
        0x0800107c:    0000004f    O...    DCD    79
        0x08001080:    444e4553    SEND    DCD    1145980243
        0x08001084:    4f204720     G O    DCD    1327515424
        0x08001088:    00432052    R C.    DCD    4399186
    $t
    i.host_irq
    host_irq
        0x0800108c:    b570        p.      PUSH     {r4-r6,lr}
        0x0800108e:    4818        .H      LDR      r0,[pc,#96] ; [0x80010f0] = 0x40004400
        0x08001090:    6800        .h      LDR      r0,[r0,#0]
        0x08001092:    4c18        .L      LDR      r4,[pc,#96] ; [0x80010f4] = 0x40004404
        0x08001094:    4a18        .J      LDR      r2,[pc,#96] ; [0x80010f8] = 0x20000000
        0x08001096:    f0100f2f    ../.    TST      r0,#0x2f
        0x0800109a:    d012        ..      BEQ      0x80010c2 ; host_irq + 54
        0x0800109c:    6823        #h      LDR      r3,[r4,#0]
        0x0800109e:    6d91        .m      LDR      r1,[r2,#0x58]
        0x080010a0:    1c49        I.      ADDS     r1,r1,#1
        0x080010a2:    f001017f    ....    AND      r1,r1,#0x7f
        0x080010a6:    0705        ..      LSLS     r5,r0,#28
        0x080010a8:    d102        ..      BNE      0x80010b0 ; host_irq + 36
        0x080010aa:    6d55        Um      LDR      r5,[r2,#0x54]
        0x080010ac:    42a9        .B      CMP      r1,r5
        0x080010ae:    d102        ..      BNE      0x80010b6 ; host_irq + 42
        0x080010b0:    2101        .!      MOVS     r1,#1
        0x080010b2:    65d1        .e      STR      r1,[r2,#0x5c]
        0x080010b4:    e005        ..      B        0x80010c2 ; host_irq + 54
        0x080010b6:    0685        ..      LSLS     r5,r0,#26
        0x080010b8:    d503        ..      BPL      0x80010c2 ; host_irq + 54
        0x080010ba:    4d10        .M      LDR      r5,[pc,#64] ; [0x80010fc] = 0x20000260
        0x080010bc:    6d96        .m      LDR      r6,[r2,#0x58]
        0x080010be:    55ab        .U      STRB     r3,[r5,r6]
        0x080010c0:    6591        .e      STR      r1,[r2,#0x58]
        0x080010c2:    0600        ..      LSLS     r0,r0,#24
        0x080010c4:    d50b        ..      BPL      0x80010de ; host_irq + 82
        0x080010c6:    6e90        .n      LDR      r0,[r2,#0x68]
        0x080010c8:    6ed1        .n      LDR      r1,[r2,#0x6c]
        0x080010ca:    4288        .B      CMP      r0,r1
        0x080010cc:    d008        ..      BEQ      0x80010e0 ; host_irq + 84
        0x080010ce:    480c        .H      LDR      r0,[pc,#48] ; [0x8001100] = 0x2000036c
        0x080010d0:    6e91        .n      LDR      r1,[r2,#0x68]
        0x080010d2:    5c40        @\      LDRB     r0,[r0,r1]
        0x080010d4:    6020         `      STR      r0,[r4,#0]
        0x080010d6:    6e90        .n      LDR      r0,[r2,#0x68]
        0x080010d8:    1c40        @.      ADDS     r0,r0,#1
        0x080010da:    b2c0        ..      UXTB     r0,r0
        0x080010dc:    6690        .f      STR      r0,[r2,#0x68]
        0x080010de:    bd70        p.      POP      {r4-r6,pc}
        0x080010e0:    4804        .H      LDR      r0,[pc,#16] ; [0x80010f4] = 0x40004404
        0x080010e2:    3008        .0      ADDS     r0,r0,#8
        0x080010e4:    6801        .h      LDR      r1,[r0,#0]
        0x080010e6:    f0210180    !...    BIC      r1,r1,#0x80
        0x080010ea:    6001        .`      STR      r1,[r0,#0]
        0x080010ec:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x080010ee:    0000        ..      DCW    0
        0x080010f0:    40004400    .D.@    DCD    1073759232
        0x080010f4:    40004404    .D.@    DCD    1073759236
        0x080010f8:    20000000    ...     DCD    536870912
        0x080010fc:    20000260    `..     DCD    536871520
        0x08001100:    2000036c    l..     DCD    536871788
    $t
    i.init_control
    init_control
        0x08001104:    4a06        .J      LDR      r2,[pc,#24] ; [0x8001120] = 0x2000012c
        0x08001106:    2100        .!      MOVS     r1,#0
        0x08001108:    460b        .F      MOV      r3,r1
        0x0800110a:    5453        ST      STRB     r3,[r2,r1]
        0x0800110c:    1c49        I.      ADDS     r1,r1,#1
        0x0800110e:    29b4        .)      CMP      r1,#0xb4
        0x08001110:    d3fb        ..      BCC      0x800110a ; init_control + 6
        0x08001112:    4903        .I      LDR      r1,[pc,#12] ; [0x8001120] = 0x2000012c
        0x08001114:    2208        ."      MOVS     r2,#8
        0x08001116:    6008        .`      STR      r0,[r1,#0]
        0x08001118:    658a        .e      STR      r2,[r1,#0x58]
        0x0800111a:    6788        .g      STR      r0,[r1,#0x78]
        0x0800111c:    4770        pG      BX       lr
    $d
        0x0800111e:    0000        ..      DCW    0
        0x08001120:    2000012c    ,..     DCD    536871212
    $t
    i.line
    line
        0x08001124:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08001126:    4923        #I      LDR      r1,[pc,#140] ; [0x80011b4] = 0x20000000
        0x08001128:    6dcb        .m      LDR      r3,[r1,#0x5c]
        0x0800112a:    2200        ."      MOVS     r2,#0
        0x0800112c:    2501        .%      MOVS     r5,#1
        0x0800112e:    b93b        ;.      CBNZ     r3,0x8001140 ; line + 28
        0x08001130:    688b        .h      LDR      r3,[r1,#8]
        0x08001132:    b13b        ;.      CBZ      r3,0x8001144 ; line + 32
        0x08001134:    690b        .i      LDR      r3,[r1,#0x10]
        0x08001136:    f2427410    B..t    MOV      r4,#0x2710
        0x0800113a:    1ac3        ..      SUBS     r3,r0,r3
        0x0800113c:    42a3        .B      CMP      r3,r4
        0x0800113e:    d901        ..      BLS      0x8001144 ; line + 32
        0x08001140:    60cd        .`      STR      r5,[r1,#0xc]
        0x08001142:    65ca        .e      STR      r2,[r1,#0x5c]
        0x08001144:    4b1c        .K      LDR      r3,[pc,#112] ; [0x80011b8] = 0x20000084
        0x08001146:    6d4c        Lm      LDR      r4,[r1,#0x54]
        0x08001148:    6d8e        .m      LDR      r6,[r1,#0x58]
        0x0800114a:    42b4        .B      CMP      r4,r6
        0x0800114c:    d030        0.      BEQ      0x80011b0 ; line + 140
        0x0800114e:    4c1b        .L      LDR      r4,[pc,#108] ; [0x80011bc] = 0x20000260
        0x08001150:    6d4e        Nm      LDR      r6,[r1,#0x54]
        0x08001152:    5da4        .]      LDRB     r4,[r4,r6]
        0x08001154:    6d4e        Nm      LDR      r6,[r1,#0x54]
        0x08001156:    1c76        v.      ADDS     r6,r6,#1
        0x08001158:    f006067f    ....    AND      r6,r6,#0x7f
        0x0800115c:    654e        Ne      STR      r6,[r1,#0x54]
        0x0800115e:    6108        .a      STR      r0,[r1,#0x10]
        0x08001160:    2c0d        .,      CMP      r4,#0xd
        0x08001162:    d00b        ..      BEQ      0x800117c ; line + 88
        0x08001164:    2c0a        .,      CMP      r4,#0xa
        0x08001166:    d009        ..      BEQ      0x800117c ; line + 88
        0x08001168:    f1a40620    .. .    SUB      r6,r4,#0x20
        0x0800116c:    4637        7F      MOV      r7,r6
        0x0800116e:    2e5f        _.      CMP      r6,#0x5f
        0x08001170:    d202        ..      BCS      0x8001178 ; line + 84
        0x08001172:    688e        .h      LDR      r6,[r1,#8]
        0x08001174:    2e47        G.      CMP      r6,#0x47
        0x08001176:    d311        ..      BCC      0x800119c ; line + 120
        0x08001178:    60cd        .`      STR      r5,[r1,#0xc]
        0x0800117a:    e7e4        ..      B        0x8001146 ; line + 34
        0x0800117c:    688c        .h      LDR      r4,[r1,#8]
        0x0800117e:    551a        .U      STRB     r2,[r3,r4]
        0x08001180:    608a        .`      STR      r2,[r1,#8]
        0x08001182:    68cc        .h      LDR      r4,[r1,#0xc]
        0x08001184:    b944        D.      CBNZ     r4,0x8001198 ; line + 116
        0x08001186:    781c        .x      LDRB     r4,[r3,#0]
        0x08001188:    b134        4.      CBZ      r4,0x8001198 ; line + 116
        0x0800118a:    6f08        .o      LDR      r0,[r1,#0x70]
        0x0800118c:    1c40        @.      ADDS     r0,r0,#1
        0x0800118e:    6708        .g      STR      r0,[r1,#0x70]
        0x08001190:    b2e0        ..      UXTB     r0,r4
        0x08001192:    6748        Hg      STR      r0,[r1,#0x74]
        0x08001194:    4808        .H      LDR      r0,[pc,#32] ; [0x80011b8] = 0x20000084
        0x08001196:    bdf0        ..      POP      {r4-r7,pc}
        0x08001198:    60ca        .`      STR      r2,[r1,#0xc]
        0x0800119a:    e7d4        ..      B        0x8001146 ; line + 34
        0x0800119c:    f1a40c61    ..a.    SUB      r12,r4,#0x61
        0x080011a0:    f1bc0f19    ....    CMP      r12,#0x19
        0x080011a4:    d800        ..      BHI      0x80011a8 ; line + 132
        0x080011a6:    463c        <F      MOV      r4,r7
        0x080011a8:    559c        .U      STRB     r4,[r3,r6]
        0x080011aa:    1c76        v.      ADDS     r6,r6,#1
        0x080011ac:    608e        .`      STR      r6,[r1,#8]
        0x080011ae:    e7ca        ..      B        0x8001146 ; line + 34
        0x080011b0:    2000        .       MOVS     r0,#0
        0x080011b2:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x080011b4:    20000000    ...     DCD    536870912
        0x080011b8:    20000084    ...     DCD    536871044
        0x080011bc:    20000260    `..     DCD    536871520
    $t
    i.link_irq
    link_irq
        0x080011c0:    b570        p.      PUSH     {r4-r6,lr}
        0x080011c2:    4b14        .K      LDR      r3,[pc,#80] ; [0x8001214] = 0x40011000
        0x080011c4:    6818        .h      LDR      r0,[r3,#0]
        0x080011c6:    4a14        .J      LDR      r2,[pc,#80] ; [0x8001218] = 0x20000000
        0x080011c8:    f0100f2f    ../.    TST      r0,#0x2f
        0x080011cc:    d00d        ..      BEQ      0x80011ea ; link_irq + 42
        0x080011ce:    685c        \h      LDR      r4,[r3,#4]
        0x080011d0:    6d11        .m      LDR      r1,[r2,#0x50]
        0x080011d2:    1c49        I.      ADDS     r1,r1,#1
        0x080011d4:    f001017f    ....    AND      r1,r1,#0x7f
        0x080011d8:    0705        ..      LSLS     r5,r0,#28
        0x080011da:    d106        ..      BNE      0x80011ea ; link_irq + 42
        0x080011dc:    6cd5        .l      LDR      r5,[r2,#0x4c]
        0x080011de:    42a9        .B      CMP      r1,r5
        0x080011e0:    d003        ..      BEQ      0x80011ea ; link_irq + 42
        0x080011e2:    4d0e        .M      LDR      r5,[pc,#56] ; [0x800121c] = 0x200001e0
        0x080011e4:    6d16        .m      LDR      r6,[r2,#0x50]
        0x080011e6:    55ac        .U      STRB     r4,[r5,r6]
        0x080011e8:    6511        .e      STR      r1,[r2,#0x50]
        0x080011ea:    0600        ..      LSLS     r0,r0,#24
        0x080011ec:    d510        ..      BPL      0x8001210 ; link_irq + 80
        0x080011ee:    6850        Ph      LDR      r0,[r2,#4]
        0x080011f0:    2814        .(      CMP      r0,#0x14
        0x080011f2:    d20d        ..      BCS      0x8001210 ; link_irq + 80
        0x080011f4:    6850        Ph      LDR      r0,[r2,#4]
        0x080011f6:    490a        .I      LDR      r1,[pc,#40] ; [0x8001220] = 0x200002e0
        0x080011f8:    4401        .D      ADD      r1,r1,r0
        0x080011fa:    1c40        @.      ADDS     r0,r0,#1
        0x080011fc:    6050        P`      STR      r0,[r2,#4]
        0x080011fe:    7808        .x      LDRB     r0,[r1,#0]
        0x08001200:    6058        X`      STR      r0,[r3,#4]
        0x08001202:    6850        Ph      LDR      r0,[r2,#4]
        0x08001204:    2814        .(      CMP      r0,#0x14
        0x08001206:    d103        ..      BNE      0x8001210 ; link_irq + 80
        0x08001208:    68d8        .h      LDR      r0,[r3,#0xc]
        0x0800120a:    f0200080     ...    BIC      r0,r0,#0x80
        0x0800120e:    60d8        .`      STR      r0,[r3,#0xc]
        0x08001210:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x08001212:    0000        ..      DCW    0
        0x08001214:    40011000    ...@    DCD    1073811456
        0x08001218:    20000000    ...     DCD    536870912
        0x0800121c:    200001e0    ...     DCD    536871392
        0x08001220:    200002e0    ...     DCD    536871648
    $t
    i.main
    main
        0x08001224:    f000f88a    ....    BL       node_init ; 0x800133c
        0x08001228:    f000f804    ....    BL       node_banner ; 0x8001234
        0x0800122c:    f000f830    ..0.    BL       node_foreground ; 0x8001290
        0x08001230:    e7fc        ..      B        0x800122c ; main + 8
        0x08001232:    0000        ..      MOVS     r0,r0
    i.node_banner
    node_banner
        0x08001234:    a001        ..      ADR      r0,{pc}+8 ; 0x800123c
        0x08001236:    f000b80b    ....    B.W      node_console ; 0x8001250
    $d
        0x0800123a:    0000        ..      DCW    0
        0x0800123c:    5453414d    MAST    DCD    1414742349
        0x08001240:    52205245    ER R    DCD    1377849925
        0x08001244:    59444145    EADY    DCD    1497645381
        0x08001248:    52415520     UAR    DCD    1380013344
        0x0800124c:    000a0d54    T...    DCD    658772
    $t
    i.node_console
    node_console
        0x08001250:    b510        ..      PUSH     {r4,lr}
        0x08001252:    4c0c        .L      LDR      r4,[pc,#48] ; [0x8001284] = 0x20000000
        0x08001254:    6ee1        .n      LDR      r1,[r4,#0x6c]
        0x08001256:    4b0c        .K      LDR      r3,[pc,#48] ; [0x8001288] = 0x2000036c
        0x08001258:    e008        ..      B        0x800126c ; node_console + 28
        0x0800125a:    545a        ZT      STRB     r2,[r3,r1]
        0x0800125c:    1c49        I.      ADDS     r1,r1,#1
        0x0800125e:    6ea2        .n      LDR      r2,[r4,#0x68]
        0x08001260:    b2c9        ..      UXTB     r1,r1
        0x08001262:    1c40        @.      ADDS     r0,r0,#1
        0x08001264:    4291        .B      CMP      r1,r2
        0x08001266:    d101        ..      BNE      0x800126c ; node_console + 28
        0x08001268:    2000        .       MOVS     r0,#0
        0x0800126a:    bd10        ..      POP      {r4,pc}
        0x0800126c:    7802        .x      LDRB     r2,[r0,#0]
        0x0800126e:    2a00        .*      CMP      r2,#0
        0x08001270:    d1f3        ..      BNE      0x800125a ; node_console + 10
        0x08001272:    66e1        .f      STR      r1,[r4,#0x6c]
        0x08001274:    4805        .H      LDR      r0,[pc,#20] ; [0x800128c] = 0x4000440c
        0x08001276:    6801        .h      LDR      r1,[r0,#0]
        0x08001278:    f0410180    A...    ORR      r1,r1,#0x80
        0x0800127c:    6001        .`      STR      r1,[r0,#0]
        0x0800127e:    2001        .       MOVS     r0,#1
        0x08001280:    bd10        ..      POP      {r4,pc}
    $d
        0x08001282:    0000        ..      DCW    0
        0x08001284:    20000000    ...     DCD    536870912
        0x08001288:    2000036c    l..     DCD    536871788
        0x0800128c:    4000440c    .D.@    DCD    1073759244
    $t
    i.node_foreground
    node_foreground
        0x08001290:    b530        0.      PUSH     {r4,r5,lr}
        0x08001292:    4c1f        .L      LDR      r4,[pc,#124] ; [0x8001310] = 0x20000000
        0x08001294:    b093        ..      SUB      sp,sp,#0x4c
        0x08001296:    6b60        `k      LDR      r0,[r4,#0x34]
        0x08001298:    b9c0        ..      CBNZ     r0,0x80012cc ; node_foreground + 60
        0x0800129a:    6fa0        .o      LDR      r0,[r4,#0x78]
        0x0800129c:    b1b0        ..      CBZ      r0,0x80012cc ; node_foreground + 60
        0x0800129e:    a01d        ..      ADR      r0,{pc}+0x76 ; 0x8001314
        0x080012a0:    ad0f        ..      ADD      r5,sp,#0x3c
        0x080012a2:    c80f        ..      LDM      r0,{r0-r3}
        0x080012a4:    e885000f    ....    STM      r5,{r0-r3}
        0x080012a8:    6fa1        .o      LDR      r1,[r4,#0x78]
        0x080012aa:    2000        .       MOVS     r0,#0
        0x080012ac:    aa0f        ..      ADD      r2,sp,#0x3c
        0x080012ae:    f001030f    ....    AND      r3,r1,#0xf
        0x080012b2:    a51c        ..      ADR      r5,{pc}+0x72 ; 0x8001324
        0x080012b4:    0909        ..      LSRS     r1,r1,#4
        0x080012b6:    5ceb        .\      LDRB     r3,[r5,r3]
        0x080012b8:    f1c0050b    ....    RSB      r5,r0,#0xb
        0x080012bc:    1c40        @.      ADDS     r0,r0,#1
        0x080012be:    5553        SU      STRB     r3,[r2,r5]
        0x080012c0:    2808        .(      CMP      r0,#8
        0x080012c2:    d3f4        ..      BCC      0x80012ae ; node_foreground + 30
        0x080012c4:    4610        .F      MOV      r0,r2
        0x080012c6:    f7ffffc3    ....    BL       node_console ; 0x8001250
        0x080012ca:    6360        `c      STR      r0,[r4,#0x34]
        0x080012cc:    6e20         n      LDR      r0,[r4,#0x60]
        0x080012ce:    6ba1        .k      LDR      r1,[r4,#0x38]
        0x080012d0:    1a40        @.      SUBS     r0,r0,r1
        0x080012d2:    d413        ..      BMI      0x80012fc ; node_foreground + 108
        0x080012d4:    4668        hF      MOV      r0,sp
        0x080012d6:    f000fa83    ....    BL       snapshot ; 0x80017e0
        0x080012da:    4917        .I      LDR      r1,[pc,#92] ; [0x8001338] = 0x200000e0
        0x080012dc:    4668        hF      MOV      r0,sp
        0x080012de:    f000fa05    ....    BL       render ; 0x80016ec
        0x080012e2:    980e        ..      LDR      r0,[sp,#0x38]
        0x080012e4:    30c8        .0      ADDS     r0,r0,#0xc8
        0x080012e6:    63a0        .c      STR      r0,[r4,#0x38]
        0x080012e8:    980e        ..      LDR      r0,[sp,#0x38]
        0x080012ea:    6be1        .k      LDR      r1,[r4,#0x3c]
        0x080012ec:    1a40        @.      SUBS     r0,r0,r1
        0x080012ee:    d405        ..      BMI      0x80012fc ; node_foreground + 108
        0x080012f0:    4811        .H      LDR      r0,[pc,#68] ; [0x8001338] = 0x200000e0
        0x080012f2:    f000fc11    ....    BL       uart_status ; 0x8001b18
        0x080012f6:    980e        ..      LDR      r0,[sp,#0x38]
        0x080012f8:    30c8        .0      ADDS     r0,r0,#0xc8
        0x080012fa:    63e0        .c      STR      r0,[r4,#0x3c]
        0x080012fc:    6e20         n      LDR      r0,[r4,#0x60]
        0x080012fe:    2828        ((      CMP      r0,#0x28
        0x08001300:    d303        ..      BCC      0x800130a ; node_foreground + 122
        0x08001302:    490d        .I      LDR      r1,[pc,#52] ; [0x8001338] = 0x200000e0
        0x08001304:    6e20         n      LDR      r0,[r4,#0x60]
        0x08001306:    f000f8d1    ....    BL       oled_service ; 0x80014ac
        0x0800130a:    bf30        0.      WFI      
        0x0800130c:    b013        ..      ADD      sp,sp,#0x4c
        0x0800130e:    bd30        0.      POP      {r4,r5,pc}
    $d
        0x08001310:    20000000    ...     DCD    536870912
        0x08001314:    20435040    @PC     DCD    541282368
        0x08001318:    30303030    0000    DCD    808464432
        0x0800131c:    30303030    0000    DCD    808464432
        0x08001320:    00000a0d    ....    DCD    2573
        0x08001324:    33323130    0123    DCD    858927408
        0x08001328:    37363534    4567    DCD    926299444
        0x0800132c:    42413938    89AB    DCD    1111570744
        0x08001330:    46454443    CDEF    DCD    1178944579
        0x08001334:    00000000    ....    DCD    0
        0x08001338:    200000e0    ...     DCD    536871136
    $t
    i.node_init
    node_init
        0x0800133c:    b5f0        ..      PUSH     {r4-r7,lr}
        0x0800133e:    483b        ;H      LDR      r0,[pc,#236] ; [0x800142c] = 0x40023830
        0x08001340:    6801        .h      LDR      r1,[r0,#0]
        0x08001342:    f0410103    A...    ORR      r1,r1,#3
        0x08001346:    6001        .`      STR      r1,[r0,#0]
        0x08001348:    4838        8H      LDR      r0,[pc,#224] ; [0x800142c] = 0x40023830
        0x0800134a:    3010        .0      ADDS     r0,r0,#0x10
        0x0800134c:    6801        .h      LDR      r1,[r0,#0]
        0x0800134e:    f0411102    A...    ORR      r1,r1,#0x20002
        0x08001352:    6001        .`      STR      r1,[r0,#0]
        0x08001354:    1d00        ..      ADDS     r0,r0,#4
        0x08001356:    6801        .h      LDR      r1,[r0,#0]
        0x08001358:    f2440210    D...    MOV      r2,#0x4010
        0x0800135c:    4311        .C      ORRS     r1,r1,r2
        0x0800135e:    6001        .`      STR      r1,[r0,#0]
        0x08001360:    6800        .h      LDR      r0,[r0,#0]
        0x08001362:    4934        4I      LDR      r1,[pc,#208] ; [0x8001434] = 0x40020000
        0x08001364:    4832        2H      LDR      r0,[pc,#200] ; [0x8001430] = 0x2007700
        0x08001366:    6208        .b      STR      r0,[r1,#0x20]
        0x08001368:    4a33        3J      LDR      r2,[pc,#204] ; [0x8001438] = 0x40020420
        0x0800136a:    0400        ..      LSLS     r0,r0,#16
        0x0800136c:    6010        .`      STR      r0,[r2,#0]
        0x0800136e:    2500        .%      MOVS     r5,#0
        0x08001370:    60cd        .`      STR      r5,[r1,#0xc]
        0x08001372:    4831        1H      LDR      r0,[pc,#196] ; [0x8001438] = 0x40020420
        0x08001374:    3814        .8      SUBS     r0,r0,#0x14
        0x08001376:    6005        .`      STR      r5,[r0,#0]
        0x08001378:    4830        0H      LDR      r0,[pc,#192] ; [0x800143c] = 0x400020a1
        0x0800137a:    6008        .`      STR      r0,[r1,#0]
        0x0800137c:    4a2e        .J      LDR      r2,[pc,#184] ; [0x8001438] = 0x40020420
        0x0800137e:    f44f40c0    O..@    MOV      r0,#0x6000
        0x08001382:    3a08        .:      SUBS     r2,r2,#8
        0x08001384:    6010        .`      STR      r0,[r2,#0]
        0x08001386:    4a2c        ,J      LDR      r2,[pc,#176] ; [0x8001438] = 0x40020420
        0x08001388:    3a1c        .:      SUBS     r2,r2,#0x1c
        0x0800138a:    6010        .`      STR      r0,[r2,#0]
        0x0800138c:    1f12        ..      SUBS     r2,r2,#4
        0x0800138e:    482c        ,H      LDR      r0,[pc,#176] ; [0x8001440] = 0x1414a005
        0x08001390:    6010        .`      STR      r0,[r2,#0]
        0x08001392:    4a2c        ,J      LDR      r2,[pc,#176] ; [0x8001444] = 0x40000428
        0x08001394:    200f        .       MOVS     r0,#0xf
        0x08001396:    6010        .`      STR      r0,[r2,#0]
        0x08001398:    1d12        ..      ADDS     r2,r2,#4
        0x0800139a:    f24030e7    @..0    MOV      r0,#0x3e7
        0x0800139e:    6010        .`      STR      r0,[r2,#0]
        0x080013a0:    4a28        (J      LDR      r2,[pc,#160] ; [0x8001444] = 0x40000428
        0x080013a2:    1c40        @.      ADDS     r0,r0,#1
        0x080013a4:    320c        .2      ADDS     r2,r2,#0xc
        0x080013a6:    6010        .`      STR      r0,[r2,#0]
        0x080013a8:    4a26        &J      LDR      r2,[pc,#152] ; [0x8001444] = 0x40000428
        0x080013aa:    2068        h       MOVS     r0,#0x68
        0x080013ac:    3a10        .:      SUBS     r2,r2,#0x10
        0x080013ae:    6010        .`      STR      r0,[r2,#0]
        0x080013b0:    2601        .&      MOVS     r6,#1
        0x080013b2:    1f10        ..      SUBS     r0,r2,#4
        0x080013b4:    6006        .`      STR      r6,[r0,#0]
        0x080013b6:    4823        #H      LDR      r0,[pc,#140] ; [0x8001444] = 0x40000428
        0x080013b8:    3808        .8      SUBS     r0,r0,#8
        0x080013ba:    6006        .`      STR      r6,[r0,#0]
        0x080013bc:    4a21        !J      LDR      r2,[pc,#132] ; [0x8001444] = 0x40000428
        0x080013be:    2081        .       MOVS     r0,#0x81
        0x080013c0:    3a28        (:      SUBS     r2,r2,#0x28
        0x080013c2:    6010        .`      STR      r0,[r2,#0]
        0x080013c4:    4a20         J      LDR      r2,[pc,#128] ; [0x8001448] = 0x40011000
        0x080013c6:    208b        .       MOVS     r0,#0x8b
        0x080013c8:    6090        .`      STR      r0,[r2,#8]
        0x080013ca:    4b20         K      LDR      r3,[pc,#128] ; [0x800144c] = 0x40004408
        0x080013cc:    f2406083    @..`    MOV      r0,#0x683
        0x080013d0:    6018        .`      STR      r0,[r3,#0]
        0x080013d2:    1d1b        ..      ADDS     r3,r3,#4
        0x080013d4:    f242002c    B.,.    MOV      r0,#0x202c
        0x080013d8:    6018        .`      STR      r0,[r3,#0]
        0x080013da:    60d0        .`      STR      r0,[r2,#0xc]
        0x080013dc:    6908        .i      LDR      r0,[r1,#0x10]
        0x080013de:    4f1c        .O      LDR      r7,[pc,#112] ; [0x8001450] = 0x20000000
        0x080013e0:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x080013e4:    491b        .I      LDR      r1,[pc,#108] ; [0x8001454] = 0x40013c0c
        0x080013e6:    6478        xd      STR      r0,[r7,#0x44]
        0x080013e8:    f44f7040    O.@p    MOV      r0,#0x300
        0x080013ec:    6008        .`      STR      r0,[r1,#0]
        0x080013ee:    1f09        ..      SUBS     r1,r1,#4
        0x080013f0:    6008        .`      STR      r0,[r1,#0]
        0x080013f2:    4918        .I      LDR      r1,[pc,#96] ; [0x8001454] = 0x40013c0c
        0x080013f4:    3108        .1      ADDS     r1,r1,#8
        0x080013f6:    6008        .`      STR      r0,[r1,#0]
        0x080013f8:    4916        .I      LDR      r1,[pc,#88] ; [0x8001454] = 0x40013c0c
        0x080013fa:    390c        .9      SUBS     r1,r1,#0xc
        0x080013fc:    6008        .`      STR      r0,[r1,#0]
        0x080013fe:    f04f24e0    O..$    MOV      r4,#0xe000e000
        0x08001402:    05f0        ..      LSLS     r0,r6,#23
        0x08001404:    f8c40100    ....    STR      r0,[r4,#0x100]
        0x08001408:    2060        `       MOVS     r0,#0x60
        0x0800140a:    f8c40104    ....    STR      r0,[r4,#0x104]
        0x0800140e:    2001        .       MOVS     r0,#1
        0x08001410:    f7fffe78    ..x.    BL       init_control ; 0x8001104
        0x08001414:    667e        ~f      STR      r6,[r7,#0x64]
        0x08001416:    4910        .I      LDR      r1,[pc,#64] ; [0x8001458] = 0xe000ed20
        0x08001418:    04a0        ..      LSLS     r0,r4,#18
        0x0800141a:    6008        .`      STR      r0,[r1,#0]
        0x0800141c:    f643607f    C..`    MOV      r0,#0x3e7f
        0x08001420:    6160        `a      STR      r0,[r4,#0x14]
        0x08001422:    61a5        .a      STR      r5,[r4,#0x18]
        0x08001424:    2007        .       MOVS     r0,#7
        0x08001426:    6120         a      STR      r0,[r4,#0x10]
        0x08001428:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x0800142a:    0000        ..      DCW    0
        0x0800142c:    40023830    08.@    DCD    1073887280
        0x08001430:    02007700    .w..    DCD    33584896
        0x08001434:    40020000    ...@    DCD    1073872896
        0x08001438:    40020420     ..@    DCD    1073873952
        0x0800143c:    400020a1    . .@    DCD    1073750177
        0x08001440:    1414a005    ....    DCD    336896005
        0x08001444:    40000428    (..@    DCD    1073742888
        0x08001448:    40011000    ...@    DCD    1073811456
        0x0800144c:    40004408    .D.@    DCD    1073759240
        0x08001450:    20000000    ...     DCD    536870912
        0x08001454:    40013c0c    .<.@    DCD    1073822732
        0x08001458:    e000ed20     ...    DCD    3758157088
    $t
    i.number
    number
        0x0800145c:    b530        0.      PUSH     {r4,r5,lr}
        0x0800145e:    2900        .)      CMP      r1,#0
        0x08001460:    da02        ..      BGE      0x8001468 ; number + 12
        0x08001462:    f04f022d    O.-.    MOV      r2,#0x2d
        0x08001466:    e001        ..      B        0x800146c ; number + 16
        0x08001468:    f04f022b    O.+.    MOV      r2,#0x2b
        0x0800146c:    f8002b01    ...+    STRB     r2,[r0],#1
        0x08001470:    da01        ..      BGE      0x8001476 ; number + 26
        0x08001472:    f1c10100    ....    RSB      r1,r1,#0
        0x08001476:    4a0b        .J      LDR      r2,[pc,#44] ; [0x80014a4] = 0x1869f
        0x08001478:    4291        .B      CMP      r1,r2
        0x0800147a:    d900        ..      BLS      0x800147e ; number + 34
        0x0800147c:    4611        .F      MOV      r1,r2
        0x0800147e:    4d0a        .M      LDR      r5,[pc,#40] ; [0x80014a8] = 0x8001c50
        0x08001480:    2300        .#      MOVS     r3,#0
        0x08001482:    2230        0"      MOVS     r2,#0x30
        0x08001484:    f8554023    U.#@    LDR      r4,[r5,r3,LSL #2]
        0x08001488:    e002        ..      B        0x8001490 ; number + 52
        0x0800148a:    1b09        ..      SUBS     r1,r1,r4
        0x0800148c:    1c52        R.      ADDS     r2,r2,#1
        0x0800148e:    b2d2        ..      UXTB     r2,r2
        0x08001490:    428c        .B      CMP      r4,r1
        0x08001492:    d9fa        ..      BLS      0x800148a ; number + 46
        0x08001494:    1c5b        [.      ADDS     r3,r3,#1
        0x08001496:    f8002b01    ...+    STRB     r2,[r0],#1
        0x0800149a:    2b05        .+      CMP      r3,#5
        0x0800149c:    d3f1        ..      BCC      0x8001482 ; number + 38
        0x0800149e:    2100        .!      MOVS     r1,#0
        0x080014a0:    7001        .p      STRB     r1,[r0,#0]
        0x080014a2:    bd30        0.      POP      {r4,r5,pc}
    $d
        0x080014a4:    0001869f    ....    DCD    99999
        0x080014a8:    08001c50    P...    DCD    134224976
    $t
    i.oled_service
    oled_service
        0x080014ac:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x080014b0:    4607        .F      MOV      r7,r0
        0x080014b2:    4841        AH      LDR      r0,[pc,#260] ; [0x80015b8] = 0x2000007c
        0x080014b4:    460b        .F      MOV      r3,r1
        0x080014b6:    b086        ..      SUB      sp,sp,#0x18
        0x080014b8:    6841        Ah      LDR      r1,[r0,#4]
        0x080014ba:    1a79        y.      SUBS     r1,r7,r1
        0x080014bc:    d437        7.      BMI      0x800152e ; oled_service + 130
        0x080014be:    4680        .F      MOV      r8,r0
        0x080014c0:    6800        .h      LDR      r0,[r0,#0]
        0x080014c2:    4e3e        >N      LDR      r6,[pc,#248] ; [0x80015bc] = 0x2000046c
        0x080014c4:    f44f7afa    O..z    MOV      r10,#0x1f4
        0x080014c8:    b160        `.      CBZ      r0,0x80014e4 ; oled_service + 56
        0x080014ca:    f04f0c00    O...    MOV      r12,#0
        0x080014ce:    466a        jF      MOV      r2,sp
        0x080014d0:    eb0c004c    ..L.    ADD      r0,r12,r12,LSL #1
        0x080014d4:    eb00100c    ....    ADD      r0,r0,r12,LSL #4
        0x080014d8:    18c1        ..      ADDS     r1,r0,r3
        0x080014da:    2000        .       MOVS     r0,#0
        0x080014dc:    780c        .x      LDRB     r4,[r1,#0]
        0x080014de:    b34c        L.      CBZ      r4,0x8001534 ; oled_service + 136
        0x080014e0:    1c49        I.      ADDS     r1,r1,#1
        0x080014e2:    e028        (.      B        0x8001536 ; oled_service + 138
        0x080014e4:    221a        ."      MOVS     r2,#0x1a
        0x080014e6:    4936        6I      LDR      r1,[pc,#216] ; [0x80015c0] = 0x8001d22
        0x080014e8:    2000        .       MOVS     r0,#0
        0x080014ea:    f000fa7f    ....    BL       transfer ; 0x80019ec
        0x080014ee:    f8c80000    ....    STR      r0,[r8,#0]
        0x080014f2:    2800        .(      CMP      r0,#0
        0x080014f4:    d002        ..      BEQ      0x80014fc ; oled_service + 80
        0x080014f6:    f04f0001    O...    MOV      r0,#1
        0x080014fa:    e000        ..      B        0x80014fe ; oled_service + 82
        0x080014fc:    4650        PF      MOV      r0,r10
        0x080014fe:    4438        8D      ADD      r0,r0,r7
        0x08001500:    f8c80004    ....    STR      r0,[r8,#4]
        0x08001504:    d013        ..      BEQ      0x800152e ; oled_service + 130
        0x08001506:    f04f0100    O...    MOV      r1,#0
        0x0800150a:    f04f0301    O...    MOV      r3,#1
        0x0800150e:    eb0102c1    ....    ADD      r2,r1,r1,LSL #3
        0x08001512:    f04f0000    O...    MOV      r0,#0
        0x08001516:    eb060242    ..B.    ADD      r2,r6,r2,LSL #1
        0x0800151a:    5c14        .\      LDRB     r4,[r2,r0]
        0x0800151c:    b104        ..      CBZ      r4,0x8001520 ; oled_service + 116
        0x0800151e:    5413        .T      STRB     r3,[r2,r0]
        0x08001520:    f1000001    ....    ADD      r0,r0,#1
        0x08001524:    2812        .(      CMP      r0,#0x12
        0x08001526:    d3f8        ..      BCC      0x800151a ; oled_service + 110
        0x08001528:    1c49        I.      ADDS     r1,r1,#1
        0x0800152a:    2904        .)      CMP      r1,#4
        0x0800152c:    d3ef        ..      BCC      0x800150e ; oled_service + 98
        0x0800152e:    b006        ..      ADD      sp,sp,#0x18
        0x08001530:    e8bd87f0    ....    POP      {r4-r10,pc}
        0x08001534:    2420         $      MOVS     r4,#0x20
        0x08001536:    5414        .T      STRB     r4,[r2,r0]
        0x08001538:    1c40        @.      ADDS     r0,r0,#1
        0x0800153a:    2812        .(      CMP      r0,#0x12
        0x0800153c:    d3ce        ..      BCC      0x80014dc ; oled_service + 48
        0x0800153e:    eb0c00cc    ....    ADD      r0,r12,r12,LSL #3
        0x08001542:    2400        .$      MOVS     r4,#0
        0x08001544:    eb060540    ..@.    ADD      r5,r6,r0,LSL #1
        0x08001548:    5d11        .]      LDRB     r1,[r2,r4]
        0x0800154a:    5d28        (]      LDRB     r0,[r5,r4]
        0x0800154c:    b900        ..      CBNZ     r0,0x8001550 ; oled_service + 164
        0x0800154e:    2020                MOVS     r0,#0x20
        0x08001550:    4281        .B      CMP      r1,r0
        0x08001552:    d102        ..      BNE      0x800155a ; oled_service + 174
        0x08001554:    1c64        d.      ADDS     r4,r4,#1
        0x08001556:    2c12        .,      CMP      r4,#0x12
        0x08001558:    d3f6        ..      BCC      0x8001548 ; oled_service + 156
        0x0800155a:    2c12        .,      CMP      r4,#0x12
        0x0800155c:    d001        ..      BEQ      0x8001562 ; oled_service + 182
        0x0800155e:    1c66        f.      ADDS     r6,r4,#1
        0x08001560:    e00f        ..      B        0x8001582 ; oled_service + 214
        0x08001562:    f10c0c01    ....    ADD      r12,r12,#1
        0x08001566:    f1bc0f04    ....    CMP      r12,#4
        0x0800156a:    d3b1        ..      BCC      0x80014d0 ; oled_service + 36
        0x0800156c:    3719        .7      ADDS     r7,r7,#0x19
        0x0800156e:    f8c87004    ...p    STR      r7,[r8,#4]
        0x08001572:    e7dc        ..      B        0x800152e ; oled_service + 130
        0x08001574:    5d91        .]      LDRB     r1,[r2,r6]
        0x08001576:    5da8        .]      LDRB     r0,[r5,r6]
        0x08001578:    b900        ..      CBNZ     r0,0x800157c ; oled_service + 208
        0x0800157a:    2020                MOVS     r0,#0x20
        0x0800157c:    4281        .B      CMP      r1,r0
        0x0800157e:    d002        ..      BEQ      0x8001586 ; oled_service + 218
        0x08001580:    1c76        v.      ADDS     r6,r6,#1
        0x08001582:    2e12        ..      CMP      r6,#0x12
        0x08001584:    d3f6        ..      BCC      0x8001574 ; oled_service + 200
        0x08001586:    4691        .F      MOV      r9,r2
        0x08001588:    1913        ..      ADDS     r3,r2,r4
        0x0800158a:    1b32        2.      SUBS     r2,r6,r4
        0x0800158c:    4621        !F      MOV      r1,r4
        0x0800158e:    4660        `F      MOV      r0,r12
        0x08001590:    f7fffc2e    ....    BL       draw_run ; 0x8000df0
        0x08001594:    f8c80000    ....    STR      r0,[r8,#0]
        0x08001598:    b148        H.      CBZ      r0,0x80015ae ; oled_service + 258
        0x0800159a:    4649        IF      MOV      r1,r9
        0x0800159c:    42b4        .B      CMP      r4,r6
        0x0800159e:    d203        ..      BCS      0x80015a8 ; oled_service + 252
        0x080015a0:    5d0b        .]      LDRB     r3,[r1,r4]
        0x080015a2:    552b        +U      STRB     r3,[r5,r4]
        0x080015a4:    1c64        d.      ADDS     r4,r4,#1
        0x080015a6:    e7f9        ..      B        0x800159c ; oled_service + 240
        0x080015a8:    b108        ..      CBZ      r0,0x80015ae ; oled_service + 258
        0x080015aa:    2001        .       MOVS     r0,#1
        0x080015ac:    e000        ..      B        0x80015b0 ; oled_service + 260
        0x080015ae:    4650        PF      MOV      r0,r10
        0x080015b0:    4438        8D      ADD      r0,r0,r7
        0x080015b2:    f8c80004    ....    STR      r0,[r8,#4]
        0x080015b6:    e7ba        ..      B        0x800152e ; oled_service + 130
    $d
        0x080015b8:    2000007c    |..     DCD    536871036
        0x080015bc:    2000046c    l..     DCD    536872044
        0x080015c0:    08001d22    "...    DCD    134225186
    $t
    i.put
    put
        0x080015c4:    4a02        .J      LDR      r2,[pc,#8] ; [0x80015d0] = 0x200002e0
        0x080015c6:    5411        .T      STRB     r1,[r2,r0]
        0x080015c8:    4410        .D      ADD      r0,r0,r2
        0x080015ca:    0a09        ..      LSRS     r1,r1,#8
        0x080015cc:    7041        Ap      STRB     r1,[r0,#1]
        0x080015ce:    4770        pG      BX       lr
    $d
        0x080015d0:    200002e0    ...     DCD    536871648
    $t
    i.receive
    receive
        0x080015d4:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x080015d8:    4c40        @L      LDR      r4,[pc,#256] ; [0x80016dc] = 0x20000318
        0x080015da:    2700        .'      MOVS     r7,#0
        0x080015dc:    f1a40624    ..$.    SUB      r6,r4,#0x24
        0x080015e0:    f64e2260    N.`"    MOV      r2,#0xea60
        0x080015e4:    6237        7b      STR      r7,[r6,#0x20]
        0x080015e6:    69f0        .i      LDR      r0,[r6,#0x1c]
        0x080015e8:    493d        =I      LDR      r1,[pc,#244] ; [0x80016e0] = 0x20000000
        0x080015ea:    f5a47513    ...u    SUB      r5,r4,#0x24c
        0x080015ee:    4290        .B      CMP      r0,r2
        0x080015f0:    da01        ..      BGE      0x80015f6 ; receive + 34
        0x080015f2:    1c40        @.      ADDS     r0,r0,#1
        0x080015f4:    61f0        .a      STR      r0,[r6,#0x1c]
        0x080015f6:    4688        .F      MOV      r8,r1
        0x080015f8:    46c4        .F      MOV      r12,r8
        0x080015fa:    f8d8004c    ..L.    LDR      r0,[r8,#0x4c]
        0x080015fe:    f8d81050    ..P.    LDR      r1,[r8,#0x50]
        0x08001602:    4288        .B      CMP      r0,r1
        0x08001604:    d068        h.      BEQ      0x80016d8 ; receive + 260
        0x08001606:    4837        7H      LDR      r0,[pc,#220] ; [0x80016e4] = 0x200001e0
        0x08001608:    f8dc104c    ..L.    LDR      r1,[r12,#0x4c]
        0x0800160c:    5c41        A\      LDRB     r1,[r0,r1]
        0x0800160e:    f8dc004c    ..L.    LDR      r0,[r12,#0x4c]
        0x08001612:    1c40        @.      ADDS     r0,r0,#1
        0x08001614:    f000007f    ....    AND      r0,r0,#0x7f
        0x08001618:    f8cc004c    ..L.    STR      r0,[r12,#0x4c]
        0x0800161c:    f8dc0014    ....    LDR      r0,[r12,#0x14]
        0x08001620:    b110        ..      CBZ      r0,0x8001628 ; receive + 84
        0x08001622:    2801        .(      CMP      r0,#1
        0x08001624:    d003        ..      BEQ      0x800162e ; receive + 90
        0x08001626:    e00c        ..      B        0x8001642 ; receive + 110
        0x08001628:    29a5        .)      CMP      r1,#0xa5
        0x0800162a:    d1e5        ..      BNE      0x80015f8 ; receive + 36
        0x0800162c:    e009        ..      B        0x8001642 ; receive + 110
        0x0800162e:    295a        Z)      CMP      r1,#0x5a
        0x08001630:    d007        ..      BEQ      0x8001642 ; receive + 110
        0x08001632:    29a5        .)      CMP      r1,#0xa5
        0x08001634:    d003        ..      BEQ      0x800163e ; receive + 106
        0x08001636:    2000        .       MOVS     r0,#0
        0x08001638:    f8c80014    ....    STR      r0,[r8,#0x14]
        0x0800163c:    e7dc        ..      B        0x80015f8 ; receive + 36
        0x0800163e:    2001        .       MOVS     r0,#1
        0x08001640:    e7fa        ..      B        0x8001638 ; receive + 100
        0x08001642:    5429        )T      STRB     r1,[r5,r0]
        0x08001644:    1c40        @.      ADDS     r0,r0,#1
        0x08001646:    f8cc0014    ....    STR      r0,[r12,#0x14]
        0x0800164a:    2814        .(      CMP      r0,#0x14
        0x0800164c:    d3d4        ..      BCC      0x80015f8 ; receive + 36
        0x0800164e:    2200        ."      MOVS     r2,#0
        0x08001650:    4610        .F      MOV      r0,r2
        0x08001652:    f8cc7014    ...p    STR      r7,[r12,#0x14]
        0x08001656:    5c2b        +\      LDRB     r3,[r5,r0]
        0x08001658:    1c40        @.      ADDS     r0,r0,#1
        0x0800165a:    441a        .D      ADD      r2,r2,r3
        0x0800165c:    2812        .(      CMP      r0,#0x12
        0x0800165e:    d3fa        ..      BCC      0x8001656 ; receive + 130
        0x08001660:    290a        .)      CMP      r1,#0xa
        0x08001662:    d1c9        ..      BNE      0x80015f8 ; receive + 36
        0x08001664:    78a8        .x      LDRB     r0,[r5,#2]
        0x08001666:    2802        .(      CMP      r0,#2
        0x08001668:    d1c6        ..      BNE      0x80015f8 ; receive + 36
        0x0800166a:    7ca9        .|      LDRB     r1,[r5,#0x12]
        0x0800166c:    b2d0        ..      UXTB     r0,r2
        0x0800166e:    4288        .B      CMP      r0,r1
        0x08001670:    d1c2        ..      BNE      0x80015f8 ; receive + 36
        0x08001672:    f8dc0018    ....    LDR      r0,[r12,#0x18]
        0x08001676:    b158        X.      CBZ      r0,0x8001690 ; receive + 188
        0x08001678:    78e8        .x      LDRB     r0,[r5,#3]
        0x0800167a:    f89c1000    ....    LDRB     r1,[r12,#0]
        0x0800167e:    4288        .B      CMP      r0,r1
        0x08001680:    d0ba        ..      BEQ      0x80015f8 ; receive + 36
        0x08001682:    69f2        .i      LDR      r2,[r6,#0x1c]
        0x08001684:    2a1e        .*      CMP      r2,#0x1e
        0x08001686:    da03        ..      BGE      0x8001690 ; receive + 188
        0x08001688:    1a40        @.      SUBS     r0,r0,r1
        0x0800168a:    b2c0        ..      UXTB     r0,r0
        0x0800168c:    287f        .(      CMP      r0,#0x7f
        0x0800168e:    d8b3        ..      BHI      0x80015f8 ; receive + 36
        0x08001690:    78e8        .x      LDRB     r0,[r5,#3]
        0x08001692:    f88c0000    ....    STRB     r0,[r12,#0]
        0x08001696:    2001        .       MOVS     r0,#1
        0x08001698:    f8cc0018    ....    STR      r0,[r12,#0x18]
        0x0800169c:    e9c67007    ...p    STRD     r7,r0,[r6,#0x1c]
        0x080016a0:    1d28        (.      ADDS     r0,r5,#4
        0x080016a2:    f000fa8d    ....    BL       word ; 0x8001bc0
        0x080016a6:    6020         `      STR      r0,[r4,#0]
        0x080016a8:    1da8        ..      ADDS     r0,r5,#6
        0x080016aa:    f000fa89    ....    BL       word ; 0x8001bc0
        0x080016ae:    6060        ``      STR      r0,[r4,#4]
        0x080016b0:    480d        .H      LDR      r0,[pc,#52] ; [0x80016e8] = 0x200000d4
        0x080016b2:    f000fa85    ....    BL       word ; 0x8001bc0
        0x080016b6:    61a0        .a      STR      r0,[r4,#0x18]
        0x080016b8:    480b        .H      LDR      r0,[pc,#44] ; [0x80016e8] = 0x200000d4
        0x080016ba:    1c80        ..      ADDS     r0,r0,#2
        0x080016bc:    f000fa80    ....    BL       word ; 0x8001bc0
        0x080016c0:    61e0        .a      STR      r0,[r4,#0x1c]
        0x080016c2:    7b28        ({      LDRB     r0,[r5,#0xc]
        0x080016c4:    60a0        .`      STR      r0,[r4,#8]
        0x080016c6:    7b68        h{      LDRB     r0,[r5,#0xd]
        0x080016c8:    60e0        .`      STR      r0,[r4,#0xc]
        0x080016ca:    7ba8        .{      LDRB     r0,[r5,#0xe]
        0x080016cc:    6120         a      STR      r0,[r4,#0x10]
        0x080016ce:    7be8        .{      LDRB     r0,[r5,#0xf]
        0x080016d0:    6160        `a      STR      r0,[r4,#0x14]
        0x080016d2:    7c28        (|      LDRB     r0,[r5,#0x10]
        0x080016d4:    6220         b      STR      r0,[r4,#0x20]
        0x080016d6:    e78f        ..      B        0x80015f8 ; receive + 36
        0x080016d8:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x080016dc:    20000318    ...     DCD    536871704
        0x080016e0:    20000000    ...     DCD    536870912
        0x080016e4:    200001e0    ...     DCD    536871392
        0x080016e8:    200000d4    ...     DCD    536871124
    $t
    i.render
    render
        0x080016ec:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x080016f0:    4604        .F      MOV      r4,r0
        0x080016f2:    68c0        .h      LDR      r0,[r0,#0xc]
        0x080016f4:    460f        .F      MOV      r7,r1
        0x080016f6:    281e        .(      CMP      r0,#0x1e
        0x080016f8:    da01        ..      BGE      0x80016fe ; render + 18
        0x080016fa:    2501        .%      MOVS     r5,#1
        0x080016fc:    e000        ..      B        0x8001700 ; render + 20
        0x080016fe:    2500        .%      MOVS     r5,#0
        0x08001700:    68a6        .h      LDR      r6,[r4,#8]
        0x08001702:    f106005a    ..Z.    ADD      r0,r6,#0x5a
        0x08001706:    28b5        .(      CMP      r0,#0xb5
        0x08001708:    d300        ..      BCC      0x800170c ; render + 32
        0x0800170a:    2600        .&      MOVS     r6,#0
        0x0800170c:    a12a        *.      ADR      r1,{pc}+0xac ; 0x80017b8
        0x0800170e:    4638        8F      MOV      r0,r7
        0x08001710:    f7fefd8f    ....    BL       append ; 0x8000232
        0x08001714:    6821        !h      LDR      r1,[r4,#0]
        0x08001716:    f7fffea1    ....    BL       number ; 0x800145c
        0x0800171a:    a128        (.      ADR      r1,{pc}+0xa2 ; 0x80017bc
        0x0800171c:    f7fefd89    ....    BL       append ; 0x8000232
        0x08001720:    b11d        ..      CBZ      r5,0x800172a ; render + 62
        0x08001722:    6861        ah      LDR      r1,[r4,#4]
        0x08001724:    f7fffe9a    ....    BL       number ; 0x800145c
        0x08001728:    e002        ..      B        0x8001730 ; render + 68
        0x0800172a:    a125        %.      ADR      r1,{pc}+0x96 ; 0x80017c0
        0x0800172c:    f7fefd81    ....    BL       append ; 0x8000232
        0x08001730:    a125        %.      ADR      r1,{pc}+0x98 ; 0x80017c8
        0x08001732:    f1070013    ....    ADD      r0,r7,#0x13
        0x08001736:    f7fefd7c    ..|.    BL       append ; 0x8000232
        0x0800173a:    b135        5.      CBZ      r5,0x800174a ; render + 94
        0x0800173c:    e9d42100    ...!    LDRD     r2,r1,[r4,#0]
        0x08001740:    1a89        ..      SUBS     r1,r1,r2
        0x08001742:    1b89        ..      SUBS     r1,r1,r6
        0x08001744:    f7fffe8a    ....    BL       number ; 0x800145c
        0x08001748:    e002        ..      B        0x8001750 ; render + 100
        0x0800174a:    a11d        ..      ADR      r1,{pc}+0x76 ; 0x80017c0
        0x0800174c:    f7fefd71    ..q.    BL       append ; 0x8000232
        0x08001750:    6aa1        .j      LDR      r1,[r4,#0x28]
        0x08001752:    b119        ..      CBZ      r1,0x800175c ; render + 112
        0x08001754:    b115        ..      CBZ      r5,0x800175c ; render + 112
        0x08001756:    a11d        ..      ADR      r1,{pc}+0x76 ; 0x80017cc
        0x08001758:    f7fefd6b    ..k.    BL       append ; 0x8000232
        0x0800175c:    a11d        ..      ADR      r1,{pc}+0x78 ; 0x80017d4
        0x0800175e:    f1070026    ..&.    ADD      r0,r7,#0x26
        0x08001762:    f7fefd66    ..f.    BL       append ; 0x8000232
        0x08001766:    4606        .F      MOV      r6,r0
        0x08001768:    69e0        .i      LDR      r0,[r4,#0x1c]
        0x0800176a:    f7fffbc3    ....    BL       grip_status ; 0x8000ef4
        0x0800176e:    f8060b01    ....    STRB     r0,[r6],#1
        0x08001772:    b11d        ..      CBZ      r5,0x800177c ; render + 144
        0x08001774:    6a20         j      LDR      r0,[r4,#0x20]
        0x08001776:    f7fffbbd    ....    BL       grip_status ; 0x8000ef4
        0x0800177a:    e000        ..      B        0x800177e ; render + 146
        0x0800177c:    202d        -       MOVS     r0,#0x2d
        0x0800177e:    7030        0p      STRB     r0,[r6,#0]
        0x08001780:    1c70        p.      ADDS     r0,r6,#1
        0x08001782:    a116        ..      ADR      r1,{pc}+0x5a ; 0x80017dc
        0x08001784:    f7fefd55    ..U.    BL       append ; 0x8000232
        0x08001788:    7d21        !}      LDRB     r1,[r4,#0x14]
        0x0800178a:    3130        01      ADDS     r1,r1,#0x30
        0x0800178c:    f8001b01    ....    STRB     r1,[r0],#1
        0x08001790:    b11d        ..      CBZ      r5,0x800179a ; render + 174
        0x08001792:    7e21        !~      LDRB     r1,[r4,#0x18]
        0x08001794:    3130        01      ADDS     r1,r1,#0x30
        0x08001796:    b2c9        ..      UXTB     r1,r1
        0x08001798:    e000        ..      B        0x800179c ; render + 176
        0x0800179a:    212d        -!      MOVS     r1,#0x2d
        0x0800179c:    7001        .p      STRB     r1,[r0,#0]
        0x0800179e:    2100        .!      MOVS     r1,#0
        0x080017a0:    7041        Ap      STRB     r1,[r0,#1]
        0x080017a2:    4620         F      MOV      r0,r4
        0x080017a4:    f7fffbb6    ....    BL       guidance ; 0x8000f14
        0x080017a8:    4601        .F      MOV      r1,r0
        0x080017aa:    f1070039    ..9.    ADD      r0,r7,#0x39
        0x080017ae:    e8bd41f0    ...A    POP      {r4-r8,lr}
        0x080017b2:    f7febd3e    ..>.    B        append ; 0x8000232
    $d
        0x080017b6:    0000        ..      DCW    0
        0x080017b8:    0000004d    M...    DCD    77
        0x080017bc:    00005320     S..    DCD    21280
        0x080017c0:    2d2d2d2d    ----    DCD    757935405
        0x080017c4:    00002d2d    --..    DCD    11565
        0x080017c8:    00000045    E...    DCD    69
        0x080017cc:    414c4120     ALA    DCD    1095516448
        0x080017d0:    00004d52    RM..    DCD    19794
        0x080017d4:    50495247    GRIP    DCD    1346982471
        0x080017d8:    00000020     ...    DCD    32
        0x080017dc:    00004620     F..    DCD    17952
    $t
    i.snapshot
    snapshot
        0x080017e0:    4916        .I      LDR      r1,[pc,#88] ; [0x800183c] = 0x2000033c
        0x080017e2:    b510        ..      PUSH     {r4,lr}
        0x080017e4:    f1a10248    ..H.    SUB      r2,r1,#0x48
        0x080017e8:    f5a17304    ...s    SUB      r3,r1,#0x210
        0x080017ec:    b672        r.      CPSID    i
        0x080017ee:    4c14        .L      LDR      r4,[pc,#80] ; [0x8001840] = 0x40020410
        0x080017f0:    6824        $h      LDR      r4,[r4,#0]
        0x080017f2:    6344        Dc      STR      r4,[r0,#0x34]
        0x080017f4:    4c13        .L      LDR      r4,[pc,#76] ; [0x8001844] = 0x20000000
        0x080017f6:    6e24        $n      LDR      r4,[r4,#0x60]
        0x080017f8:    6384        .c      STR      r4,[r0,#0x38]
        0x080017fa:    680c        .h      LDR      r4,[r1,#0]
        0x080017fc:    6004        .`      STR      r4,[r0,#0]
        0x080017fe:    6a54        Tj      LDR      r4,[r2,#0x24]
        0x08001800:    6044        D`      STR      r4,[r0,#4]
        0x08001802:    6ddc        .m      LDR      r4,[r3,#0x5c]
        0x08001804:    6084        .`      STR      r4,[r0,#8]
        0x08001806:    4c0d        .L      LDR      r4,[pc,#52] ; [0x800183c] = 0x2000033c
        0x08001808:    3c48        H<      SUBS     r4,r4,#0x48
        0x0800180a:    69e4        .i      LDR      r4,[r4,#0x1c]
        0x0800180c:    60c4        .`      STR      r4,[r0,#0xc]
        0x0800180e:    688c        .h      LDR      r4,[r1,#8]
        0x08001810:    6104        .a      STR      r4,[r0,#0x10]
        0x08001812:    68cc        .h      LDR      r4,[r1,#0xc]
        0x08001814:    6144        Da      STR      r4,[r0,#0x14]
        0x08001816:    6b14        .k      LDR      r4,[r2,#0x30]
        0x08001818:    6184        .a      STR      r4,[r0,#0x18]
        0x0800181a:    6a0c        .j      LDR      r4,[r1,#0x20]
        0x0800181c:    61c4        .a      STR      r4,[r0,#0x1c]
        0x0800181e:    6c54        Tl      LDR      r4,[r2,#0x44]
        0x08001820:    6204        .b      STR      r4,[r0,#0x20]
        0x08001822:    690c        .i      LDR      r4,[r1,#0x10]
        0x08001824:    6244        Db      STR      r4,[r0,#0x24]
        0x08001826:    6949        Ii      LDR      r1,[r1,#0x14]
        0x08001828:    6b92        .k      LDR      r2,[r2,#0x38]
        0x0800182a:    4311        .C      ORRS     r1,r1,r2
        0x0800182c:    6281        .b      STR      r1,[r0,#0x28]
        0x0800182e:    6fd9        .o      LDR      r1,[r3,#0x7c]
        0x08001830:    62c1        .b      STR      r1,[r0,#0x2c]
        0x08001832:    6f99        .o      LDR      r1,[r3,#0x78]
        0x08001834:    6301        .c      STR      r1,[r0,#0x30]
        0x08001836:    b662        b.      CPSIE    i
        0x08001838:    bd10        ..      POP      {r4,pc}
    $d
        0x0800183a:    0000        ..      DCW    0
        0x0800183c:    2000033c    <..     DCD    536871740
        0x08001840:    40020410    ...@    DCD    1073873936
        0x08001844:    20000000    ...     DCD    536870912
    $t
    i.tick
    tick
        0x08001848:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x0800184c:    4e5e        ^N      LDR      r6,[pc,#376] ; [0x80019c8] = 0x20000000
        0x0800184e:    6e70        pn      LDR      r0,[r6,#0x64]
        0x08001850:    2800        .(      CMP      r0,#0
        0x08001852:    d06f        o.      BEQ      0x8001934 ; tick + 236
        0x08001854:    6e30        0n      LDR      r0,[r6,#0x60]
        0x08001856:    07c0        ..      LSLS     r0,r0,#31
        0x08001858:    d002        ..      BEQ      0x8001860 ; tick + 24
        0x0800185a:    f44f3080    O..0    MOV      r0,#0x10000
        0x0800185e:    e000        ..      B        0x8001862 ; tick + 26
        0x08001860:    2001        .       MOVS     r0,#1
        0x08001862:    495a        ZI      LDR      r1,[pc,#360] ; [0x80019cc] = 0x40020000
        0x08001864:    6188        .a      STR      r0,[r1,#0x18]
        0x08001866:    6e30        0n      LDR      r0,[r6,#0x60]
        0x08001868:    b908        ..      CBNZ     r0,0x800186e ; tick + 38
        0x0800186a:    4678        xF      MOV      r0,pc
        0x0800186c:    67b0        .g      STR      r0,[r6,#0x78]
        0x0800186e:    f8d19010    ....    LDR      r9,[r1,#0x10]
        0x08001872:    468a        .F      MOV      r10,r1
        0x08001874:    4856        VH      LDR      r0,[pc,#344] ; [0x80019d0] = 0x40020410
        0x08001876:    6805        .h      LDR      r5,[r0,#0]
        0x08001878:    6e30        0n      LDR      r0,[r6,#0x60]
        0x0800187a:    43ec        .C      MVNS     r4,r5
        0x0800187c:    1c40        @.      ADDS     r0,r0,#1
        0x0800187e:    6630        0f      STR      r0,[r6,#0x60]
        0x08001880:    f7fffea8    ....    BL       receive ; 0x80015d4
        0x08001884:    4b50        PK      LDR      r3,[pc,#320] ; [0x80019c8] = 0x20000000
        0x08001886:    f4047090    ...p    AND      r0,r4,#0x120
        0x0800188a:    3324        $3      ADDS     r3,r3,#0x24
        0x0800188c:    1f1a        ..      SUBS     r2,r3,#4
        0x0800188e:    1f11        ..      SUBS     r1,r2,#4
        0x08001890:    f7fffa9c    ....    BL       debounce ; 0x8000dcc
        0x08001894:    4f4f        OO      LDR      r7,[pc,#316] ; [0x80019d4] = 0x200002f4
        0x08001896:    f04f0b01    O...    MOV      r11,#1
        0x0800189a:    4680        .F      MOV      r8,r0
        0x0800189c:    f8c7b000    ....    STR      r11,[r7,#0]
        0x080018a0:    6c30        0l      LDR      r0,[r6,#0x40]
        0x080018a2:    4b49        IK      LDR      r3,[pc,#292] ; [0x80019c8] = 0x20000000
        0x080018a4:    6078        x`      STR      r0,[r7,#4]
        0x080018a6:    3330        03      ADDS     r3,r3,#0x30
        0x080018a8:    1f1a        ..      SUBS     r2,r3,#4
        0x080018aa:    1f11        ..      SUBS     r1,r2,#4
        0x080018ac:    f3c400c0    ....    UBFX     r0,r4,#3,#1
        0x080018b0:    f7fffa8c    ....    BL       debounce ; 0x8000dcc
        0x080018b4:    60b8        .`      STR      r0,[r7,#8]
        0x080018b6:    6cb2        .l      LDR      r2,[r6,#0x48]
        0x080018b8:    f3c41100    ....    UBFX     r1,r4,#4,#1
        0x080018bc:    4311        .C      ORRS     r1,r1,r2
        0x080018be:    60f9        .`      STR      r1,[r7,#0xc]
        0x080018c0:    6e31        1n      LDR      r1,[r6,#0x60]
        0x080018c2:    290c        .)      CMP      r1,#0xc
        0x080018c4:    d103        ..      BNE      0x80018ce ; tick + 134
        0x080018c6:    b110        ..      CBZ      r0,0x80018ce ; tick + 134
        0x080018c8:    2004        .       MOVS     r0,#4
        0x080018ca:    f7feffc1    ....    BL       dc_lock ; 0x8000850
        0x080018ce:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x080018d2:    6138        8a      STR      r0,[r7,#0x10]
        0x080018d4:    f3c82000    ...     UBFX     r0,r8,#8,#1
        0x080018d8:    6178        xa      STR      r0,[r7,#0x14]
        0x080018da:    f3c530c0    ...0    UBFX     r0,r5,#15,#1
        0x080018de:    61b8        .a      STR      r0,[r7,#0x18]
        0x080018e0:    6e30        0n      LDR      r0,[r6,#0x60]
        0x080018e2:    f7fffc1f    ....    BL       line ; 0x8001124
        0x080018e6:    493b        ;I      LDR      r1,[pc,#236] ; [0x80019d4] = 0x200002f4
        0x080018e8:    4602        .F      MOV      r2,r0
        0x080018ea:    3148        H1      ADDS     r1,r1,#0x48
        0x080018ec:    4839        9H      LDR      r0,[pc,#228] ; [0x80019d4] = 0x200002f4
        0x080018ee:    f7fefcdb    ....    BL       control ; 0x80002a8
        0x080018f2:    4b38        8K      LDR      r3,[pc,#224] ; [0x80019d4] = 0x200002f4
        0x080018f4:    3348        H3      ADDS     r3,r3,#0x48
        0x080018f6:    6a98        .j      LDR      r0,[r3,#0x28]
        0x080018f8:    b138        8.      CBZ      r0,0x800190a ; tick + 194
        0x080018fa:    b672        r.      CPSID    i
        0x080018fc:    6878        xh      LDR      r0,[r7,#4]
        0x080018fe:    6c31        1l      LDR      r1,[r6,#0x40]
        0x08001900:    1a08        ..      SUBS     r0,r1,r0
        0x08001902:    6430        0d      STR      r0,[r6,#0x40]
        0x08001904:    b662        b.      CPSIE    i
        0x08001906:    2000        .       MOVS     r0,#0
        0x08001908:    6078        x`      STR      r0,[r7,#4]
        0x0800190a:    6ad9        .j      LDR      r1,[r3,#0x2c]
        0x0800190c:    b109        ..      CBZ      r1,0x8001912 ; tick + 202
        0x0800190e:    2000        .       MOVS     r0,#0
        0x08001910:    e000        ..      B        0x8001914 ; tick + 204
        0x08001912:    6a58        Xj      LDR      r0,[r3,#0x24]
        0x08001914:    ea5f6209    _..b    LSLS     r2,r9,#24
        0x08001918:    d502        ..      BPL      0x8001920 ; tick + 216
        0x0800191a:    2203        ."      MOVS     r2,#3
        0x0800191c:    fb90f0f2    ....    SDIV     r0,r0,r2
        0x08001920:    04ea        ..      LSLS     r2,r5,#19
        0x08001922:    f44f747a    O.zt    MOV      r4,#0x3e8
        0x08001926:    d501        ..      BPL      0x800192c ; tick + 228
        0x08001928:    2000        .       MOVS     r0,#0
        0x0800192a:    e008        ..      B        0x800193e ; tick + 246
        0x0800192c:    42a0        .B      CMP      r0,r4
        0x0800192e:    dd02        ..      BLE      0x8001936 ; tick + 238
        0x08001930:    4620         F      MOV      r0,r4
        0x08001932:    e004        ..      B        0x800193e ; tick + 246
        0x08001934:    e045        E.      B        0x80019c2 ; tick + 378
        0x08001936:    4a28        (J      LDR      r2,[pc,#160] ; [0x80019d8] = 0xfffffc18
        0x08001938:    4290        .B      CMP      r0,r2
        0x0800193a:    da00        ..      BGE      0x800193e ; tick + 246
        0x0800193c:    4610        .F      MOV      r0,r2
        0x0800193e:    b111        ..      CBZ      r1,0x8001946 ; tick + 254
        0x08001940:    f44f4100    O..A    MOV      r1,#0x8000
        0x08001944:    e001        ..      B        0x800194a ; tick + 258
        0x08001946:    f04f4100    O..A    MOV      r1,#0x80000000
        0x0800194a:    f8ca1018    ....    STR      r1,[r10,#0x18]
        0x0800194e:    2800        .(      CMP      r0,#0
        0x08001950:    dd01        ..      BLE      0x8001956 ; tick + 270
        0x08001952:    4922        "I      LDR      r1,[pc,#136] ; [0x80019dc] = 0x20001
        0x08001954:    e004        ..      B        0x8001960 ; tick + 280
        0x08001956:    da01        ..      BGE      0x800195c ; tick + 276
        0x08001958:    4921        !I      LDR      r1,[pc,#132] ; [0x80019e0] = 0x10002
        0x0800195a:    e001        ..      B        0x8001960 ; tick + 280
        0x0800195c:    f44f3140    O.@1    MOV      r1,#0x30000
        0x08001960:    691a        .i      LDR      r2,[r3,#0x10]
        0x08001962:    b112        ..      CBZ      r2,0x800196a ; tick + 290
        0x08001964:    f04f0209    O...    MOV      r2,#9
        0x08001968:    e001        ..      B        0x800196e ; tick + 294
        0x0800196a:    f04f0219    O...    MOV      r2,#0x19
        0x0800196e:    fa0bf202    ....    LSL      r2,r11,r2
        0x08001972:    ea410102    A...    ORR      r1,r1,r2
        0x08001976:    695a        Zi      LDR      r2,[r3,#0x14]
        0x08001978:    b90a        ..      CBNZ     r2,0x800197e ; tick + 310
        0x0800197a:    68da        .h      LDR      r2,[r3,#0xc]
        0x0800197c:    b112        ..      CBZ      r2,0x8001984 ; tick + 316
        0x0800197e:    f04f020a    O...    MOV      r2,#0xa
        0x08001982:    e001        ..      B        0x8001988 ; tick + 320
        0x08001984:    f04f021a    O...    MOV      r2,#0x1a
        0x08001988:    fa0bf502    ....    LSL      r5,r11,r2
        0x0800198c:    4a15        .J      LDR      r2,[pc,#84] ; [0x80019e4] = 0x40020418
        0x0800198e:    ea410105    A...    ORR      r1,r1,r5
        0x08001992:    6011        .`      STR      r1,[r2,#0]
        0x08001994:    2800        .(      CMP      r0,#0
        0x08001996:    d003        ..      BEQ      0x80019a0 ; tick + 344
        0x08001998:    da03        ..      BGE      0x80019a2 ; tick + 346
        0x0800199a:    f1c00000    ....    RSB      r0,r0,#0
        0x0800199e:    e000        ..      B        0x80019a2 ; tick + 346
        0x080019a0:    4620         F      MOV      r0,r4
        0x080019a2:    4911        .I      LDR      r1,[pc,#68] ; [0x80019e8] = 0x40000434
        0x080019a4:    6008        .`      STR      r0,[r1,#0]
        0x080019a6:    6e30        0n      LDR      r0,[r6,#0x60]
        0x080019a8:    f04f0105    O...    MOV      r1,#5
        0x080019ac:    fbb0f2f1    ....    UDIV     r2,r0,r1
        0x080019b0:    fb010012    ....    MLS      r0,r1,r2,r0
        0x080019b4:    2801        .(      CMP      r0,#1
        0x080019b6:    d104        ..      BNE      0x80019c2 ; tick + 378
        0x080019b8:    4648        HF      MOV      r0,r9
        0x080019ba:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x080019be:    f000b859    ..Y.    B.W      transmit ; 0x8001a74
        0x080019c2:    e8bd9ff0    ....    POP      {r4-r12,pc}
    $d
        0x080019c6:    0000        ..      DCW    0
        0x080019c8:    20000000    ...     DCD    536870912
        0x080019cc:    40020000    ...@    DCD    1073872896
        0x080019d0:    40020410    ...@    DCD    1073873936
        0x080019d4:    200002f4    ...     DCD    536871668
        0x080019d8:    fffffc18    ....    DCD    4294966296
        0x080019dc:    00020001    ....    DCD    131073
        0x080019e0:    00010002    ....    DCD    65538
        0x080019e4:    40020418    ...@    DCD    1073873944
        0x080019e8:    40000434    4..@    DCD    1073742900
    $t
    i.transfer
    transfer
        0x080019ec:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x080019f0:    4f1f        .O      LDR      r7,[pc,#124] ; [0x8001a70] = 0x40020418
        0x080019f2:    4604        .F      MOV      r4,r0
        0x080019f4:    f44f40c0    O..@    MOV      r0,#0x6000
        0x080019f8:    4616        .F      MOV      r6,r2
        0x080019fa:    460d        .F      MOV      r5,r1
        0x080019fc:    6038        8`      STR      r0,[r7,#0]
        0x080019fe:    f7fefc22    ..".    BL       bus_delay ; 0x8000246
        0x08001a02:    481b        .H      LDR      r0,[pc,#108] ; [0x8001a70] = 0x40020418
        0x08001a04:    3808        .8      SUBS     r0,r0,#8
        0x08001a06:    6800        .h      LDR      r0,[r0,#0]
        0x08001a08:    f3c03041    ..A0    UBFX     r0,r0,#13,#2
        0x08001a0c:    2803        .(      CMP      r0,#3
        0x08001a0e:    d002        ..      BEQ      0x8001a16 ; transfer + 42
        0x08001a10:    2000        .       MOVS     r0,#0
        0x08001a12:    e8bd81f0    ....    POP      {r4-r8,pc}
        0x08001a16:    f04f4080    O..@    MOV      r0,#0x40000000
        0x08001a1a:    6038        8`      STR      r0,[r7,#0]
        0x08001a1c:    f7fefc13    ....    BL       bus_delay ; 0x8000246
        0x08001a20:    f04f5000    O..P    MOV      r0,#0x20000000
        0x08001a24:    6038        8`      STR      r0,[r7,#0]
        0x08001a26:    2078        x       MOVS     r0,#0x78
        0x08001a28:    f000f8d0    ....    BL       write_byte ; 0x8001bcc
        0x08001a2c:    b128        (.      CBZ      r0,0x8001a3a ; transfer + 78
        0x08001a2e:    4620         F      MOV      r0,r4
        0x08001a30:    f000f8cc    ....    BL       write_byte ; 0x8001bcc
        0x08001a34:    b108        ..      CBZ      r0,0x8001a3a ; transfer + 78
        0x08001a36:    2401        .$      MOVS     r4,#1
        0x08001a38:    e006        ..      B        0x8001a48 ; transfer + 92
        0x08001a3a:    2400        .$      MOVS     r4,#0
        0x08001a3c:    e004        ..      B        0x8001a48 ; transfer + 92
        0x08001a3e:    f8150b01    ....    LDRB     r0,[r5],#1
        0x08001a42:    f000f8c3    ....    BL       write_byte ; 0x8001bcc
        0x08001a46:    4604        .F      MOV      r4,r0
        0x08001a48:    b10c        ..      CBZ      r4,0x8001a4e ; transfer + 98
        0x08001a4a:    1e76        v.      SUBS     r6,r6,#1
        0x08001a4c:    d2f7        ..      BCS      0x8001a3e ; transfer + 82
        0x08001a4e:    f04f40c0    O..@    MOV      r0,#0x60000000
        0x08001a52:    6038        8`      STR      r0,[r7,#0]
        0x08001a54:    f7fefbf7    ....    BL       bus_delay ; 0x8000246
        0x08001a58:    f44f5000    O..P    MOV      r0,#0x2000
        0x08001a5c:    6038        8`      STR      r0,[r7,#0]
        0x08001a5e:    f7fefbf2    ....    BL       bus_delay ; 0x8000246
        0x08001a62:    f44f4080    O..@    MOV      r0,#0x4000
        0x08001a66:    6038        8`      STR      r0,[r7,#0]
        0x08001a68:    f7fefbed    ....    BL       bus_delay ; 0x8000246
        0x08001a6c:    4620         F      MOV      r0,r4
        0x08001a6e:    e7d0        ..      B        0x8001a12 ; transfer + 38
    $d
        0x08001a70:    40020418    ...@    DCD    1073873944
    $t
    i.transmit
    transmit
        0x08001a74:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08001a78:    4f25        %O      LDR      r7,[pc,#148] ; [0x8001b10] = 0x20000000
        0x08001a7a:    4680        .F      MOV      r8,r0
        0x08001a7c:    4c23        #L      LDR      r4,[pc,#140] ; [0x8001b0c] = 0x2000033c
        0x08001a7e:    6878        xh      LDR      r0,[r7,#4]
        0x08001a80:    2500        .%      MOVS     r5,#0
        0x08001a82:    2814        .(      CMP      r0,#0x14
        0x08001a84:    d340        @.      BCC      0x8001b08 ; transmit + 148
        0x08001a86:    ea5f60c8    _..`    LSLS     r0,r8,#27
        0x08001a8a:    d43d        =.      BMI      0x8001b08 ; transmit + 148
        0x08001a8c:    f1a4065c    ..\.    SUB      r6,r4,#0x5c
        0x08001a90:    20a5        .       MOVS     r0,#0xa5
        0x08001a92:    7030        0p      STRB     r0,[r6,#0]
        0x08001a94:    205a        Z       MOVS     r0,#0x5a
        0x08001a96:    7070        pp      STRB     r0,[r6,#1]
        0x08001a98:    2001        .       MOVS     r0,#1
        0x08001a9a:    70b0        .p      STRB     r0,[r6,#2]
        0x08001a9c:    7878        xx      LDRB     r0,[r7,#1]
        0x08001a9e:    70f0        .p      STRB     r0,[r6,#3]
        0x08001aa0:    1c40        @.      ADDS     r0,r0,#1
        0x08001aa2:    7078        xp      STRB     r0,[r7,#1]
        0x08001aa4:    f1a40048    ..H.    SUB      r0,r4,#0x48
        0x08001aa8:    6841        Ah      LDR      r1,[r0,#4]
        0x08001aaa:    2004        .       MOVS     r0,#4
        0x08001aac:    f7fffd8a    ....    BL       put ; 0x80015c4
        0x08001ab0:    2006        .       MOVS     r0,#6
        0x08001ab2:    6861        ah      LDR      r1,[r4,#4]
        0x08001ab4:    f7fffd86    ....    BL       put ; 0x80015c4
        0x08001ab8:    2008        .       MOVS     r0,#8
        0x08001aba:    69a1        .i      LDR      r1,[r4,#0x18]
        0x08001abc:    f7fffd82    ....    BL       put ; 0x80015c4
        0x08001ac0:    200a        .       MOVS     r0,#0xa
        0x08001ac2:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08001ac4:    f7fffd7e    ..~.    BL       put ; 0x80015c4
        0x08001ac8:    7a20         z      LDRB     r0,[r4,#8]
        0x08001aca:    7330        0s      STRB     r0,[r6,#0xc]
        0x08001acc:    7b20         {      LDRB     r0,[r4,#0xc]
        0x08001ace:    7370        ps      STRB     r0,[r6,#0xd]
        0x08001ad0:    7c20         |      LDRB     r0,[r4,#0x10]
        0x08001ad2:    73b0        .s      STRB     r0,[r6,#0xe]
        0x08001ad4:    7d20         }      LDRB     r0,[r4,#0x14]
        0x08001ad6:    73f0        .s      STRB     r0,[r6,#0xf]
        0x08001ad8:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08001adc:    7430        0t      STRB     r0,[r6,#0x10]
        0x08001ade:    7838        8x      LDRB     r0,[r7,#0]
        0x08001ae0:    7470        pt      STRB     r0,[r6,#0x11]
        0x08001ae2:    2000        .       MOVS     r0,#0
        0x08001ae4:    5c31        1\      LDRB     r1,[r6,r0]
        0x08001ae6:    1c40        @.      ADDS     r0,r0,#1
        0x08001ae8:    440d        .D      ADD      r5,r5,r1
        0x08001aea:    2812        .(      CMP      r0,#0x12
        0x08001aec:    d3fa        ..      BCC      0x8001ae4 ; transmit + 112
        0x08001aee:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x08001af2:    4428        (D      ADD      r0,r0,r5
        0x08001af4:    74b0        .t      STRB     r0,[r6,#0x12]
        0x08001af6:    200a        .       MOVS     r0,#0xa
        0x08001af8:    74f0        .t      STRB     r0,[r6,#0x13]
        0x08001afa:    2000        .       MOVS     r0,#0
        0x08001afc:    6078        x`      STR      r0,[r7,#4]
        0x08001afe:    4805        .H      LDR      r0,[pc,#20] ; [0x8001b14] = 0x40011000
        0x08001b00:    68c1        .h      LDR      r1,[r0,#0xc]
        0x08001b02:    f0410180    A...    ORR      r1,r1,#0x80
        0x08001b06:    60c1        .`      STR      r1,[r0,#0xc]
        0x08001b08:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08001b0c:    2000033c    <..     DCD    536871740
        0x08001b10:    20000000    ...     DCD    536870912
        0x08001b14:    40011000    ...@    DCD    1073811456
    $t
    i.uart_status
    uart_status
        0x08001b18:    b5fe        ..      PUSH     {r1-r7,lr}
        0x08001b1a:    4e25        %N      LDR      r6,[pc,#148] ; [0x8001bb0] = 0x20000000
        0x08001b1c:    6ef4        .n      LDR      r4,[r6,#0x6c]
        0x08001b1e:    6eb1        .n      LDR      r1,[r6,#0x68]
        0x08001b20:    1b09        ..      SUBS     r1,r1,r4
        0x08001b22:    1e49        I.      SUBS     r1,r1,#1
        0x08001b24:    b2c9        ..      UXTB     r1,r1
        0x08001b26:    2958        X)      CMP      r1,#0x58
        0x08001b28:    d340        @.      BCC      0x8001bac ; uart_status + 148
        0x08001b2a:    4d22        "M      LDR      r5,[pc,#136] ; [0x8001bb4] = 0x2000036c
        0x08001b2c:    2100        .!      MOVS     r1,#0
        0x08001b2e:    eb010241    ..A.    ADD      r2,r1,r1,LSL #1
        0x08001b32:    eb021201    ....    ADD      r2,r2,r1,LSL #4
        0x08001b36:    4402        .D      ADD      r2,r2,r0
        0x08001b38:    e003        ..      B        0x8001b42 ; uart_status + 42
        0x08001b3a:    552b        +U      STRB     r3,[r5,r4]
        0x08001b3c:    1c64        d.      ADDS     r4,r4,#1
        0x08001b3e:    b2e4        ..      UXTB     r4,r4
        0x08001b40:    1c52        R.      ADDS     r2,r2,#1
        0x08001b42:    7813        .x      LDRB     r3,[r2,#0]
        0x08001b44:    2b00        .+      CMP      r3,#0
        0x08001b46:    d1f8        ..      BNE      0x8001b3a ; uart_status + 34
        0x08001b48:    2903        .)      CMP      r1,#3
        0x08001b4a:    d101        ..      BNE      0x8001b50 ; uart_status + 56
        0x08001b4c:    6f32        2o      LDR      r2,[r6,#0x70]
        0x08001b4e:    b1b2        ..      CBZ      r2,0x8001b7e ; uart_status + 102
        0x08001b50:    227c        |"      MOVS     r2,#0x7c
        0x08001b52:    552a        *U      STRB     r2,[r5,r4]
        0x08001b54:    1c64        d.      ADDS     r4,r4,#1
        0x08001b56:    1c49        I.      ADDS     r1,r1,#1
        0x08001b58:    b2e4        ..      UXTB     r4,r4
        0x08001b5a:    2904        .)      CMP      r1,#4
        0x08001b5c:    d3e7        ..      BCC      0x8001b2e ; uart_status + 22
        0x08001b5e:    6f30        0o      LDR      r0,[r6,#0x70]
        0x08001b60:    b1d0        ..      CBZ      r0,0x8001b98 ; uart_status + 128
        0x08001b62:    a115        ..      ADR      r1,{pc}+0x56 ; 0x8001bb8
        0x08001b64:    4668        hF      MOV      r0,sp
        0x08001b66:    f7fefb64    ..d.    BL       append ; 0x8000232
        0x08001b6a:    6f31        1o      LDR      r1,[r6,#0x70]
        0x08001b6c:    f7fffc76    ..v.    BL       number ; 0x800145c
        0x08001b70:    6f70        po      LDR      r0,[r6,#0x74]
        0x08001b72:    5528        (U      STRB     r0,[r5,r4]
        0x08001b74:    1c64        d.      ADDS     r4,r4,#1
        0x08001b76:    b2e0        ..      UXTB     r0,r4
        0x08001b78:    2100        .!      MOVS     r1,#0
        0x08001b7a:    466b        kF      MOV      r3,sp
        0x08001b7c:    e005        ..      B        0x8001b8a ; uart_status + 114
        0x08001b7e:    220d        ."      MOVS     r2,#0xd
        0x08001b80:    e7e7        ..      B        0x8001b52 ; uart_status + 58
        0x08001b82:    542a        *T      STRB     r2,[r5,r0]
        0x08001b84:    1c40        @.      ADDS     r0,r0,#1
        0x08001b86:    b2c0        ..      UXTB     r0,r0
        0x08001b88:    1c49        I.      ADDS     r1,r1,#1
        0x08001b8a:    5c5a        Z\      LDRB     r2,[r3,r1]
        0x08001b8c:    2a00        .*      CMP      r2,#0
        0x08001b8e:    d1f8        ..      BNE      0x8001b82 ; uart_status + 106
        0x08001b90:    210d        .!      MOVS     r1,#0xd
        0x08001b92:    5429        )T      STRB     r1,[r5,r0]
        0x08001b94:    1c40        @.      ADDS     r0,r0,#1
        0x08001b96:    b2c4        ..      UXTB     r4,r0
        0x08001b98:    200a        .       MOVS     r0,#0xa
        0x08001b9a:    5528        (U      STRB     r0,[r5,r4]
        0x08001b9c:    1c64        d.      ADDS     r4,r4,#1
        0x08001b9e:    b2e0        ..      UXTB     r0,r4
        0x08001ba0:    66f0        .f      STR      r0,[r6,#0x6c]
        0x08001ba2:    4806        .H      LDR      r0,[pc,#24] ; [0x8001bbc] = 0x4000440c
        0x08001ba4:    6801        .h      LDR      r1,[r0,#0]
        0x08001ba6:    f0410180    A...    ORR      r1,r1,#0x80
        0x08001baa:    6001        .`      STR      r1,[r0,#0]
        0x08001bac:    bdfe        ..      POP      {r1-r7,pc}
    $d
        0x08001bae:    0000        ..      DCW    0
        0x08001bb0:    20000000    ...     DCD    536870912
        0x08001bb4:    2000036c    l..     DCD    536871788
        0x08001bb8:    00000023    #...    DCD    35
        0x08001bbc:    4000440c    .D.@    DCD    1073759244
    $t
    i.word
    word
        0x08001bc0:    7801        .x      LDRB     r1,[r0,#0]
        0x08001bc2:    7840        @x      LDRB     r0,[r0,#1]
        0x08001bc4:    eb012000    ...     ADD      r0,r1,r0,LSL #8
        0x08001bc8:    b200        ..      SXTH     r0,r0
        0x08001bca:    4770        pG      BX       lr
    i.write_byte
    write_byte
        0x08001bcc:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08001bd0:    2480        .$      MOVS     r4,#0x80
        0x08001bd2:    01a6        ..      LSLS     r6,r4,#6
        0x08001bd4:    4d13        .M      LDR      r5,[pc,#76] ; [0x8001c24] = 0x40020418
        0x08001bd6:    4681        .F      MOV      r9,r0
        0x08001bd8:    f44f4880    O..H    MOV      r8,#0x4000
        0x08001bdc:    f04f4a80    O..J    MOV      r10,#0x40000000
        0x08001be0:    05a7        ..      LSLS     r7,r4,#22
        0x08001be2:    ea190f04    ....    TST      r9,r4
        0x08001be6:    d001        ..      BEQ      0x8001bec ; write_byte + 32
        0x08001be8:    4640        @F      MOV      r0,r8
        0x08001bea:    e000        ..      B        0x8001bee ; write_byte + 34
        0x08001bec:    4650        PF      MOV      r0,r10
        0x08001bee:    6028        (`      STR      r0,[r5,#0]
        0x08001bf0:    f7fefb29    ..).    BL       bus_delay ; 0x8000246
        0x08001bf4:    602e        .`      STR      r6,[r5,#0]
        0x08001bf6:    f7fefb26    ..&.    BL       bus_delay ; 0x8000246
        0x08001bfa:    602f        /`      STR      r7,[r5,#0]
        0x08001bfc:    0864        d.      LSRS     r4,r4,#1
        0x08001bfe:    d1f0        ..      BNE      0x8001be2 ; write_byte + 22
        0x08001c00:    f8c58000    ....    STR      r8,[r5,#0]
        0x08001c04:    f7fefb1f    ....    BL       bus_delay ; 0x8000246
        0x08001c08:    602e        .`      STR      r6,[r5,#0]
        0x08001c0a:    f7fefb1c    ....    BL       bus_delay ; 0x8000246
        0x08001c0e:    4805        .H      LDR      r0,[pc,#20] ; [0x8001c24] = 0x40020418
        0x08001c10:    3808        .8      SUBS     r0,r0,#8
        0x08001c12:    6800        .h      LDR      r0,[r0,#0]
        0x08001c14:    f3c03041    ..A0    UBFX     r0,r0,#13,#2
        0x08001c18:    2801        .(      CMP      r0,#1
        0x08001c1a:    d000        ..      BEQ      0x8001c1e ; write_byte + 82
        0x08001c1c:    2000        .       MOVS     r0,#0
        0x08001c1e:    602f        /`      STR      r7,[r5,#0]
        0x08001c20:    e8bd87f0    ....    POP      {r4-r10,pc}
    $d
        0x08001c24:    40020418    ...@    DCD    1073873944
    $d.realdata
    .constdata
        0x08001c28:    0000005a    Z...    DCD    90
        0x08001c2c:    000000f0    ....    DCD    240
        0x08001c30:    ffffffc4    ....    DCD    4294967236
        0x08001c34:    000000dc    ....    DCD    220
        0x08001c38:    00000000    ....    DCD    0
        0x08001c3c:    000000b4    ....    DCD    180
    step
        0x08001c40:    00ff0100    ....    DCD    16711936
        0x08001c44:    010000ff    ....    DCD    16777471
        0x08001c48:    ff000001    ....    DCD    4278190081
        0x08001c4c:    0001ff00    ....    DCD    130816
    places
        0x08001c50:    00002710    .'..    DCD    10000
        0x08001c54:    000003e8    ....    DCD    1000
        0x08001c58:    00000064    d...    DCD    100
        0x08001c5c:    0000000a    ....    DCD    10
        0x08001c60:    00000001    ....    DCD    1
    .constdata
    font
        0x08001c64:    4549513e    >QIE    DCD    1162432830
        0x08001c68:    7f42003e    >.B.    DCD    2135031870
        0x08001c6c:    61420040    @.Ba    DCD    1631715392
        0x08001c70:    21464951    QIF!    DCD    558254417
        0x08001c74:    314b4541    AEK1    DCD    827016513
        0x08001c78:    7f121418    ....    DCD    2131891224
        0x08001c7c:    45452710    .'EE    DCD    1162159888
        0x08001c80:    4a3c3945    E9<J    DCD    1245460805
        0x08001c84:    01304949    II0.    DCD    19941705
        0x08001c88:    03050971    q...    DCD    50661745
        0x08001c8c:    49494936    6III    DCD    1229539638
        0x08001c90:    49490636    6.II    DCD    1229522486
        0x08001c94:    117e1e29    ).~.    DCD    293477929
        0x08001c98:    7f7e1111    ..~.    DCD    2138968337
        0x08001c9c:    36494949    III6    DCD    910772553
        0x08001ca0:    4141413e    >AAA    DCD    1094795582
        0x08001ca4:    41417f22    ".AA    DCD    1094811426
        0x08001ca8:    497f1c22    "..I    DCD    1233067042
        0x08001cac:    7f414949    IIA.    DCD    2134985033
        0x08001cb0:    01090909    ....    DCD    17369353
        0x08001cb4:    4949413e    >AII    DCD    1229537598
        0x08001cb8:    08087f7a    z...    DCD    134774650
        0x08001cbc:    41007f08    ...A    DCD    1090551560
        0x08001cc0:    2000417f    .A.     DCD    536887679
        0x08001cc4:    013f4140    @A?.    DCD    20922688
        0x08001cc8:    2214087f    ..."    DCD    571738239
        0x08001ccc:    40407f41    A.@@    DCD    1077968705
        0x08001cd0:    027f4040    @@..    DCD    41893952
        0x08001cd4:    7f7f020c    ....    DCD    2139030028
        0x08001cd8:    7f100804    ....    DCD    2131757060
        0x08001cdc:    4141413e    >AAA    DCD    1094795582
        0x08001ce0:    09097f3e    >...    DCD    151617342
        0x08001ce4:    413e0609    ..>A    DCD    1094583817
        0x08001ce8:    7f5e2151    Q!^.    DCD    2136875345
        0x08001cec:    46291909    ..)F    DCD    1177098505
        0x08001cf0:    49494946    FIII    DCD    1229539654
        0x08001cf4:    7f010131    1...    DCD    2130772273
        0x08001cf8:    403f0101    ..?@    DCD    1077870849
        0x08001cfc:    1f3f4040    @@?.    DCD    524238912
        0x08001d00:    1f204020     @ .    DCD    522207264
        0x08001d04:    4038403f    ?@8@    DCD    1077428287
        0x08001d08:    0814633f    ?c..    DCD    135553855
        0x08001d0c:    08076314    .c..    DCD    134701844
        0x08001d10:    61070870    p..a    DCD    1627850864
        0x08001d14:    43454951    QIEC    DCD    1128614225
        0x08001d18:    083e0808    ..>.    DCD    138283016
        0x08001d1c:    08080808    ....    DCD    134744072
        0x08001d20:    0808        ..      DCW    2056
    setup
        0x08001d22:    d5ae        ..      DCW    54702
        0x08001d24:    d33fa880    ..?.    DCD    3544164480
        0x08001d28:    148d4000    .@..    DCD    344801280
        0x08001d2c:    c8a10220     ...    DCD    3365995040
        0x08001d30:    7f8112da    ....    DCD    2139165402
        0x08001d34:    40dbf1d9    ...@    DCD    1088156121
        0x08001d38:    af2ea6a4    ....    DCD    2939070116
    Region$$Table$$Base
        0x08001d3c:    08001d5c    \...    DCD    134225244
        0x08001d40:    20000000    ...     DCD    536870912
        0x08001d44:    00000084    ....    DCD    132
        0x08001d48:    08000118    ....    DCD    134218008
        0x08001d4c:    08001de0    ....    DCD    134225376
        0x08001d50:    20000084    ...     DCD    536871044
        0x08001d54:    00000490    ....    DCD    1168
        0x08001d58:    08000134    4...    DCD    134218036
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
    Size   : 17748 bytes


** Section #7 '.debug_line' (SHT_PROGBITS)
    Size   : 9508 bytes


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
    Size   : 2120 bytes


** Section #15 '.shstrtab' (SHT_STRTAB)
    Size   : 152 bytes


