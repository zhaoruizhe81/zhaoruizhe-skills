
========================================================================

** ELF Header Information

    File Name: .\variants\base\work\Slave\MDK-ARM\Slave\Slave.axf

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

    Program header offset: 43664 (0x0000aa90)
    Section header offset: 43696 (0x0000aab0)

    Section header string table index: 15

========================================================================

** Program header #0 (PT_LOAD) [PF_X + PF_W + PF_R + PF_ARM_ENTRY]
    Size : 6516 bytes (5496 bytes in file)
    Virtual address: 0x08000000 (Alignment 4)


========================================================================

** Section #1 'ER_FLASH' (SHT_PROGBITS) [SHF_ALLOC + SHF_EXECINSTR]
    Size   : 5380 bytes (alignment 4)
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
        0x0800003c:    08001265    e...    DCD    134222437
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
        0x0800009c:    08000d7d    }...    DCD    134221181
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
        0x080000d4:    08000ef9    ....    DCD    134221561
        0x080000d8:    08000dc5    ....    DCD    134221253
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
        0x08000110:    000013d4    ....    DCD    5076
        0x08000114:    000013f4    ....    DCD    5108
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
        0x08000162:    f000fefb    ....    BL       main ; 0x8000f5c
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
        0x0800021c:    4800        .H      LDR      r0,[pc,#0] ; [0x8000220] = 0x20000410
        0x0800021e:    4770        pG      BX       lr
    $d
        0x08000220:    20000410    ...     DCD    536871952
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
    .text
    __semihosting_library_function
        0x08000232:    0000        ..      MOVS     r0,r0
    i.control
    control
        0x08000234:    e92d5fff    -.._    PUSH     {r0-r12,lr}
        0x08000238:    4604        .F      MOV      r4,r0
        0x0800023a:    f1000524    ..$.    ADD      r5,r0,#0x24
        0x0800023e:    48e2        .H      LDR      r0,[pc,#904] ; [0x80005c8] = 0x200000d0
        0x08000240:    4617        .F      MOV      r7,r2
        0x08000242:    460e        .F      MOV      r6,r1
        0x08000244:    6941        Ai      LDR      r1,[r0,#0x14]
        0x08000246:    6862        bh      LDR      r2,[r4,#4]
        0x08000248:    4291        .B      CMP      r1,r2
        0x0800024a:    d001        ..      BEQ      0x8000250 ; control + 28
        0x0800024c:    2101        .!      MOVS     r1,#1
        0x0800024e:    e000        ..      B        0x8000252 ; control + 30
        0x08000250:    2100        .!      MOVS     r1,#0
        0x08000252:    9101        ..      STR      r1,[sp,#4]
        0x08000254:    2100        .!      MOVS     r1,#0
        0x08000256:    4688        .F      MOV      r8,r1
        0x08000258:    9100        ..      STR      r1,[sp,#0]
        0x0800025a:    6921        !i      LDR      r1,[r4,#0x10]
        0x0800025c:    b119        ..      CBZ      r1,0x8000266 ; control + 50
        0x0800025e:    6961        ai      LDR      r1,[r4,#0x14]
        0x08000260:    b109        ..      CBZ      r1,0x8000266 ; control + 50
        0x08000262:    2101        .!      MOVS     r1,#1
        0x08000264:    e000        ..      B        0x8000268 ; control + 52
        0x08000266:    2100        .!      MOVS     r1,#0
        0x08000268:    9103        ..      STR      r1,[sp,#0xc]
        0x0800026a:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x0800026c:    291e        .)      CMP      r1,#0x1e
        0x0800026e:    db01        ..      BLT      0x8000274 ; control + 64
        0x08000270:    2101        .!      MOVS     r1,#1
        0x08000272:    e000        ..      B        0x8000276 ; control + 66
        0x08000274:    2100        .!      MOVS     r1,#0
        0x08000276:    468b        .F      MOV      r11,r1
        0x08000278:    6a21        !j      LDR      r1,[r4,#0x20]
        0x0800027a:    b121        !.      CBZ      r1,0x8000286 ; control + 82
        0x0800027c:    692a        *i      LDR      r2,[r5,#0x10]
        0x0800027e:    b112        ..      CBZ      r2,0x8000286 ; control + 82
        0x08000280:    f8d02080    ...     LDR      r2,[r0,#0x80]
        0x08000284:    b3b2        ..      CBZ      r2,0x80002f4 ; control + 192
        0x08000286:    2200        ."      MOVS     r2,#0
        0x08000288:    9202        ..      STR      r2,[sp,#8]
        0x0800028a:    b111        ..      CBZ      r1,0x8000292 ; control + 94
        0x0800028c:    6929        )i      LDR      r1,[r5,#0x10]
        0x0800028e:    f8c01080    ....    STR      r1,[r0,#0x80]
        0x08000292:    f04f0a00    O...    MOV      r10,#0
        0x08000296:    f8c6a028    ..(.    STR      r10,[r6,#0x28]
        0x0800029a:    6a21        !j      LDR      r1,[r4,#0x20]
        0x0800029c:    b109        ..      CBZ      r1,0x80002a2 ; control + 110
        0x0800029e:    2101        .!      MOVS     r1,#1
        0x080002a0:    60c1        .`      STR      r1,[r0,#0xc]
        0x080002a2:    f1bb0f00    ....    CMP      r11,#0
        0x080002a6:    d001        ..      BEQ      0x80002ac ; control + 120
        0x080002a8:    f8c0a00c    ....    STR      r10,[r0,#0xc]
        0x080002ac:    6c82        .l      LDR      r2,[r0,#0x48]
        0x080002ae:    4681        .F      MOV      r9,r0
        0x080002b0:    eb000082    ....    ADD      r0,r0,r2,LSL #2
        0x080002b4:    6861        ah      LDR      r1,[r4,#4]
        0x080002b6:    6a00        .j      LDR      r0,[r0,#0x20]
        0x080002b8:    1a08        ..      SUBS     r0,r1,r0
        0x080002ba:    f2401147    @.G.    MOV      r1,#0x147
        0x080002be:    f000f998    ....    BL       dc_bound ; 0x80005f2
        0x080002c2:    2164        d!      MOVS     r1,#0x64
        0x080002c4:    4348        HC      MULS     r0,r1,r0
        0x080002c6:    f8c9004c    ..L.    STR      r0,[r9,#0x4c]
        0x080002ca:    6860        `h      LDR      r0,[r4,#4]
        0x080002cc:    f8c90014    ....    STR      r0,[r9,#0x14]
        0x080002d0:    f8d92048    ..H     LDR      r2,[r9,#0x48]
        0x080002d4:    eb090182    ....    ADD      r1,r9,r2,LSL #2
        0x080002d8:    6208        .b      STR      r0,[r1,#0x20]
        0x080002da:    f8d90048    ..H.    LDR      r0,[r9,#0x48]
        0x080002de:    210a        .!      MOVS     r1,#0xa
        0x080002e0:    1c40        @.      ADDS     r0,r0,#1
        0x080002e2:    fb90f2f1    ....    SDIV     r2,r0,r1
        0x080002e6:    fb010112    ....    MLS      r1,r1,r2,r0
        0x080002ea:    f8c91048    ..H.    STR      r1,[r9,#0x48]
        0x080002ee:    9801        ..      LDR      r0,[sp,#4]
        0x080002f0:    b938        8.      CBNZ     r0,0x8000302 ; control + 206
        0x080002f2:    e002        ..      B        0x80002fa ; control + 198
        0x080002f4:    e7ff        ..      B        0x80002f6 ; control + 194
        0x080002f6:    2201        ."      MOVS     r2,#1
        0x080002f8:    e7c6        ..      B        0x8000288 ; control + 84
        0x080002fa:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x080002fe:    4649        IF      MOV      r1,r9
        0x08000300:    b110        ..      CBZ      r0,0x8000308 ; control + 212
        0x08000302:    f8c9a010    ....    STR      r10,[r9,#0x10]
        0x08000306:    e005        ..      B        0x8000314 ; control + 224
        0x08000308:    6908        .i      LDR      r0,[r1,#0x10]
        0x0800030a:    281e        .(      CMP      r0,#0x1e
        0x0800030c:    da02        ..      BGE      0x8000314 ; control + 224
        0x0800030e:    1c40        @.      ADDS     r0,r0,#1
        0x08000310:    f8c90010    ....    STR      r0,[r9,#0x10]
        0x08000314:    68e0        .h      LDR      r0,[r4,#0xc]
        0x08000316:    b108        ..      CBZ      r0,0x800031c ; control + 232
        0x08000318:    2001        .       MOVS     r0,#1
        0x0800031a:    e071        q.      B        0x8000400 ; control + 460
        0x0800031c:    f1bb0f00    ....    CMP      r11,#0
        0x08000320:    d001        ..      BEQ      0x8000326 ; control + 242
        0x08000322:    2003        .       MOVS     r0,#3
        0x08000324:    e06c        l.      B        0x8000400 ; control + 460
        0x08000326:    9803        ..      LDR      r0,[sp,#0xc]
        0x08000328:    b108        ..      CBZ      r0,0x800032e ; control + 250
        0x0800032a:    2005        .       MOVS     r0,#5
        0x0800032c:    e068        h.      B        0x8000400 ; control + 460
        0x0800032e:    b127        '.      CBZ      r7,0x800033a ; control + 262
        0x08000330:    7838        8x      LDRB     r0,[r7,#0]
        0x08000332:    2858        X(      CMP      r0,#0x58
        0x08000334:    d101        ..      BNE      0x800033a ; control + 262
        0x08000336:    7878        xx      LDRB     r0,[r7,#1]
        0x08000338:    b140        @.      CBZ      r0,0x800034c ; control + 280
        0x0800033a:    f8d90004    ....    LDR      r0,[r9,#4]
        0x0800033e:    2806        .(      CMP      r0,#6
        0x08000340:    d006        ..      BEQ      0x8000350 ; control + 284
        0x08000342:    2807        .(      CMP      r0,#7
        0x08000344:    d004        ..      BEQ      0x8000350 ; control + 284
        0x08000346:    69a1        .i      LDR      r1,[r4,#0x18]
        0x08000348:    bbf1        ..      CBNZ     r1,0x80003c8 ; control + 404
        0x0800034a:    e04e        N.      B        0x80003ea ; control + 438
        0x0800034c:    2009        .       MOVS     r0,#9
        0x0800034e:    e057        W.      B        0x8000400 ; control + 460
        0x08000350:    68a0        .h      LDR      r0,[r4,#8]
        0x08000352:    b970        p.      CBNZ     r0,0x8000372 ; control + 318
        0x08000354:    f000fcf4    ....    BL       dc_still ; 0x8000d40
        0x08000358:    b158        X.      CBZ      r0,0x8000372 ; control + 318
        0x0800035a:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x0800035e:    b141        A.      CBZ      r1,0x8000372 ; control + 318
        0x08000360:    f8d90050    ..P.    LDR      r0,[r9,#0x50]
        0x08000364:    b108        ..      CBZ      r0,0x800036a ; control + 310
        0x08000366:    6920         i      LDR      r0,[r4,#0x10]
        0x08000368:    e000        ..      B        0x800036c ; control + 312
        0x0800036a:    6960        `i      LDR      r0,[r4,#0x14]
        0x0800036c:    b108        ..      CBZ      r0,0x8000372 ; control + 318
        0x0800036e:    2001        .       MOVS     r0,#1
        0x08000370:    e000        ..      B        0x8000374 ; control + 320
        0x08000372:    2000        .       MOVS     r0,#0
        0x08000374:    ea5f0800    _...    MOVS     r8,r0
        0x08000378:    f04f0106    O...    MOV      r1,#6
        0x0800037c:    d008        ..      BEQ      0x8000390 ; control + 348
        0x0800037e:    f8950020    .. .    LDRB     r0,[r5,#0x20]
        0x08000382:    0600        ..      LSLS     r0,r0,#24
        0x08000384:    d50d        ..      BPL      0x80003a2 ; control + 366
        0x08000386:    b17f        ..      CBZ      r7,0x80003a8 ; control + 372
        0x08000388:    7838        8x      LDRB     r0,[r7,#0]
        0x0800038a:    2855        U(      CMP      r0,#0x55
        0x0800038c:    d003        ..      BEQ      0x8000396 ; control + 354
        0x0800038e:    e00b        ..      B        0x80003a8 ; control + 372
        0x08000390:    f8c91004    ....    STR      r1,[r9,#4]
        0x08000394:    e0b4        ..      B        0x8000500 ; control + 716
        0x08000396:    7878        xx      LDRB     r0,[r7,#1]
        0x08000398:    b930        0.      CBNZ     r0,0x80003a8 ; control + 372
        0x0800039a:    2107        .!      MOVS     r1,#7
        0x0800039c:    f8c91004    ....    STR      r1,[r9,#4]
        0x080003a0:    e006        ..      B        0x80003b0 ; control + 380
        0x080003a2:    68a8        .h      LDR      r0,[r5,#8]
        0x080003a4:    2806        .(      CMP      r0,#6
        0x080003a6:    d0f3        ..      BEQ      0x8000390 ; control + 348
        0x080003a8:    f8d90004    ....    LDR      r0,[r9,#4]
        0x080003ac:    2807        .(      CMP      r0,#7
        0x080003ae:    d14e        N.      BNE      0x800044e ; control + 538
        0x080003b0:    68a8        .h      LDR      r0,[r5,#8]
        0x080003b2:    2807        .(      CMP      r0,#7
        0x080003b4:    d004        ..      BEQ      0x80003c0 ; control + 396
        0x080003b6:    2800        .(      CMP      r0,#0
        0x080003b8:    d149        I.      BNE      0x800044e ; control + 538
        0x080003ba:    68e8        .h      LDR      r0,[r5,#0xc]
        0x080003bc:    2800        .(      CMP      r0,#0
        0x080003be:    d146        F.      BNE      0x800044e ; control + 538
        0x080003c0:    2001        .       MOVS     r0,#1
        0x080003c2:    9000        ..      STR      r0,[sp,#0]
        0x080003c4:    6a20         j      LDR      r0,[r4,#0x20]
        0x080003c6:    e000        ..      B        0x80003ca ; control + 406
        0x080003c8:    e019        ..      B        0x80003fe ; control + 458
        0x080003ca:    2800        .(      CMP      r0,#0
        0x080003cc:    d03f        ?.      BEQ      0x800044e ; control + 538
        0x080003ce:    69a0        .i      LDR      r0,[r4,#0x18]
        0x080003d0:    bbe8        ..      CBNZ     r0,0x800044e ; control + 538
        0x080003d2:    f8c9a004    ....    STR      r10,[r9,#4]
        0x080003d6:    f8c9a05c    ..\.    STR      r10,[r9,#0x5c]
        0x080003da:    2008        .       MOVS     r0,#8
        0x080003dc:    f8c9a008    ....    STR      r10,[r9,#8]
        0x080003e0:    f04f0800    O...    MOV      r8,#0
        0x080003e4:    f8c90058    ..X.    STR      r0,[r9,#0x58]
        0x080003e8:    e08a        ..      B        0x8000500 ; control + 716
        0x080003ea:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x080003ee:    b371        q.      CBZ      r1,0x800044e ; control + 538
        0x080003f0:    68a9        .h      LDR      r1,[r5,#8]
        0x080003f2:    2906        .)      CMP      r1,#6
        0x080003f4:    d003        ..      BEQ      0x80003fe ; control + 458
        0x080003f6:    2907        .)      CMP      r1,#7
        0x080003f8:    d005        ..      BEQ      0x8000406 ; control + 466
        0x080003fa:    68e8        .h      LDR      r0,[r5,#0xc]
        0x080003fc:    b130        0.      CBZ      r0,0x800040c ; control + 472
        0x080003fe:    2002        .       MOVS     r0,#2
        0x08000400:    f000f9ec    ....    BL       dc_lock ; 0x80007dc
        0x08000404:    e07c        |.      B        0x8000500 ; control + 716
        0x08000406:    2800        .(      CMP      r0,#0
        0x08000408:    d1f9        ..      BNE      0x80003fe ; control + 458
        0x0800040a:    e079        y.      B        0x8000500 ; control + 716
        0x0800040c:    b12f        /.      CBZ      r7,0x800041a ; control + 486
        0x0800040e:    7838        8x      LDRB     r0,[r7,#0]
        0x08000410:    b118        ..      CBZ      r0,0x800041a ; control + 486
        0x08000412:    4639        9F      MOV      r1,r7
        0x08000414:    4620         F      MOV      r0,r4
        0x08000416:    f000f8f3    ....    BL       dc_command ; 0x8000600
        0x0800041a:    f8d90000    ....    LDR      r0,[r9,#0]
        0x0800041e:    b9c8        ..      CBNZ     r0,0x8000454 ; control + 544
        0x08000420:    9802        ..      LDR      r0,[sp,#8]
        0x08000422:    b1b8        ..      CBZ      r0,0x8000454 ; control + 544
        0x08000424:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000428:    2804        .(      CMP      r0,#4
        0x0800042a:    d113        ..      BNE      0x8000454 ; control + 544
        0x0800042c:    68a8        .h      LDR      r0,[r5,#8]
        0x0800042e:    2804        .(      CMP      r0,#4
        0x08000430:    d110        ..      BNE      0x8000454 ; control + 544
        0x08000432:    68e8        .h      LDR      r0,[r5,#0xc]
        0x08000434:    b970        p.      CBNZ     r0,0x8000454 ; control + 544
        0x08000436:    4620         F      MOV      r0,r4
        0x08000438:    f000f8ce    ....    BL       dc_both_still ; 0x80005d8
        0x0800043c:    b150        P.      CBZ      r0,0x8000454 ; control + 544
        0x0800043e:    b127        '.      CBZ      r7,0x800044a ; control + 534
        0x08000440:    7838        8x      LDRB     r0,[r7,#0]
        0x08000442:    284f        O(      CMP      r0,#0x4f
        0x08000444:    d101        ..      BNE      0x800044a ; control + 534
        0x08000446:    7878        xx      LDRB     r0,[r7,#1]
        0x08000448:    b120         .      CBZ      r0,0x8000454 ; control + 544
        0x0800044a:    2001        .       MOVS     r0,#1
        0x0800044c:    e000        ..      B        0x8000450 ; control + 540
        0x0800044e:    e057        W.      B        0x8000500 ; control + 716
        0x08000450:    f000fb96    ....    BL       dc_request_grip ; 0x8000b80
        0x08000454:    f8d90078    ..x.    LDR      r0,[r9,#0x78]
        0x08000458:    464f        OF      MOV      r7,r9
        0x0800045a:    b188        ..      CBZ      r0,0x8000480 ; control + 588
        0x0800045c:    6878        xh      LDR      r0,[r7,#4]
        0x0800045e:    b978        x.      CBNZ     r0,0x8000480 ; control + 588
        0x08000460:    68a8        .h      LDR      r0,[r5,#8]
        0x08000462:    b968        h.      CBNZ     r0,0x8000480 ; control + 588
        0x08000464:    4620         F      MOV      r0,r4
        0x08000466:    f000facd    ....    BL       dc_open ; 0x8000a04
        0x0800046a:    b148        H.      CBZ      r0,0x8000480 ; control + 588
        0x0800046c:    4620         F      MOV      r0,r4
        0x0800046e:    f000f8b3    ....    BL       dc_both_still ; 0x80005d8
        0x08000472:    b128        (.      CBZ      r0,0x8000480 ; control + 588
        0x08000474:    f8c7a078    ..x.    STR      r10,[r7,#0x78]
        0x08000478:    2102        .!      MOVS     r1,#2
        0x0800047a:    f8c7a01c    ....    STR      r10,[r7,#0x1c]
        0x0800047e:    6079        y`      STR      r1,[r7,#4]
        0x08000480:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x08000482:    b338        8.      CBZ      r0,0x80004d4 ; control + 672
        0x08000484:    6878        xh      LDR      r0,[r7,#4]
        0x08000486:    2804        .(      CMP      r0,#4
        0x08000488:    d124        $.      BNE      0x80004d4 ; control + 672
        0x0800048a:    68a8        .h      LDR      r0,[r5,#8]
        0x0800048c:    2804        .(      CMP      r0,#4
        0x0800048e:    d121        !.      BNE      0x80004d4 ; control + 672
        0x08000490:    4620         F      MOV      r0,r4
        0x08000492:    f000f8a1    ....    BL       dc_both_still ; 0x80005d8
        0x08000496:    b1e8        ..      CBZ      r0,0x80004d4 ; control + 672
        0x08000498:    2001        .       MOVS     r0,#1
        0x0800049a:    f000fb71    ..q.    BL       dc_request_grip ; 0x8000b80
        0x0800049e:    4620         F      MOV      r0,r4
        0x080004a0:    f000f988    ....    BL       dc_gripped ; 0x80007b4
        0x080004a4:    b1b0        ..      CBZ      r0,0x80004d4 ; control + 672
        0x080004a6:    4949        II      LDR      r1,[pc,#292] ; [0x80005cc] = 0x80014bc
        0x080004a8:    4847        GH      LDR      r0,[pc,#284] ; [0x80005c8] = 0x200000d0
        0x080004aa:    e9d12300    ...#    LDRD     r2,r3,[r1,#0]
        0x080004ae:    3024        $0      ADDS     r0,r0,#0x24
        0x080004b0:    e9c02318    ...#    STRD     r2,r3,[r0,#0x60]
        0x080004b4:    e9d12302    ...#    LDRD     r2,r3,[r1,#8]
        0x080004b8:    e9c0231a    ...#    STRD     r2,r3,[r0,#0x68]
        0x080004bc:    e9d12104    ...!    LDRD     r2,r1,[r1,#0x10]
        0x080004c0:    e9c0211c    ...!    STRD     r2,r1,[r0,#0x70]
        0x080004c4:    6db8        .m      LDR      r0,[r7,#0x58]
        0x080004c6:    2103        .!      MOVS     r1,#3
        0x080004c8:    f0400018    @...    ORR      r0,r0,#0x18
        0x080004cc:    65b8        .e      STR      r0,[r7,#0x58]
        0x080004ce:    4620         F      MOV      r0,r4
        0x080004d0:    f000fb62    ..b.    BL       dc_start_path ; 0x8000b98
        0x080004d4:    6d39        9m      LDR      r1,[r7,#0x50]
        0x080004d6:    b109        ..      CBZ      r1,0x80004dc ; control + 680
        0x080004d8:    6920         i      LDR      r0,[r4,#0x10]
        0x080004da:    e000        ..      B        0x80004de ; control + 682
        0x080004dc:    6960        `i      LDR      r0,[r4,#0x14]
        0x080004de:    b110        ..      CBZ      r0,0x80004e6 ; control + 690
        0x080004e0:    f8c7a054    ..T.    STR      r10,[r7,#0x54]
        0x080004e4:    e008        ..      B        0x80004f8 ; control + 708
        0x080004e6:    6d78        xm      LDR      r0,[r7,#0x54]
        0x080004e8:    b118        ..      CBZ      r0,0x80004f2 ; control + 702
        0x080004ea:    1e40        @.      SUBS     r0,r0,#1
        0x080004ec:    6578        xe      STR      r0,[r7,#0x54]
        0x080004ee:    f43faf1c    ?...    BEQ      0x800032a ; control + 246
        0x080004f2:    b109        ..      CBZ      r1,0x80004f8 ; control + 708
        0x080004f4:    2800        .(      CMP      r0,#0
        0x080004f6:    d0fa        ..      BEQ      0x80004ee ; control + 698
        0x080004f8:    4631        1F      MOV      r1,r6
        0x080004fa:    4620         F      MOV      r0,r4
        0x080004fc:    f000fb5e    ..^.    BL       dc_step ; 0x8000bbc
        0x08000500:    9801        ..      LDR      r0,[sp,#4]
        0x08000502:    b9e0        ..      CBNZ     r0,0x800053e ; control + 778
        0x08000504:    464d        MF      MOV      r5,r9
        0x08000506:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x0800050a:    f000f861    ..a.    BL       dc_abs ; 0x80005d0
        0x0800050e:    2864        d(      CMP      r0,#0x64
        0x08000510:    db15        ..      BLT      0x800053e ; control + 778
        0x08000512:    6868        hh      LDR      r0,[r5,#4]
        0x08000514:    2802        .(      CMP      r0,#2
        0x08000516:    d012        ..      BEQ      0x800053e ; control + 778
        0x08000518:    6ee8        .n      LDR      r0,[r5,#0x6c]
        0x0800051a:    1c40        @.      ADDS     r0,r0,#1
        0x0800051c:    66e8        .f      STR      r0,[r5,#0x6c]
        0x0800051e:    286e        n(      CMP      r0,#0x6e
        0x08000520:    db02        ..      BLT      0x8000528 ; control + 756
        0x08000522:    2006        .       MOVS     r0,#6
        0x08000524:    f000f95a    ..Z.    BL       dc_lock ; 0x80007dc
        0x08000528:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x0800052c:    6270        pb      STR      r0,[r6,#0x24]
        0x0800052e:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000532:    464d        MF      MOV      r5,r9
        0x08000534:    2806        .(      CMP      r0,#6
        0x08000536:    d00d        ..      BEQ      0x8000554 ; control + 800
        0x08000538:    2807        .(      CMP      r0,#7
        0x0800053a:    d003        ..      BEQ      0x8000544 ; control + 784
        0x0800053c:    e004        ..      B        0x8000548 ; control + 788
        0x0800053e:    f8c9a06c    ..l.    STR      r10,[r9,#0x6c]
        0x08000542:    e7f1        ..      B        0x8000528 ; control + 756
        0x08000544:    9800        ..      LDR      r0,[sp,#0]
        0x08000546:    b128        (.      CBZ      r0,0x8000554 ; control + 800
        0x08000548:    2000        .       MOVS     r0,#0
        0x0800054a:    62f0        .b      STR      r0,[r6,#0x2c]
        0x0800054c:    6ab0        .j      LDR      r0,[r6,#0x28]
        0x0800054e:    b118        ..      CBZ      r0,0x8000558 ; control + 804
        0x08000550:    2000        .       MOVS     r0,#0
        0x08000552:    e002        ..      B        0x800055a ; control + 806
        0x08000554:    2001        .       MOVS     r0,#1
        0x08000556:    e7f8        ..      B        0x800054a ; control + 790
        0x08000558:    6860        `h      LDR      r0,[r4,#4]
        0x0800055a:    6030        0`      STR      r0,[r6,#0]
        0x0800055c:    6ce8        .l      LDR      r0,[r5,#0x4c]
        0x0800055e:    6070        p`      STR      r0,[r6,#4]
        0x08000560:    6868        hh      LDR      r0,[r5,#4]
        0x08000562:    60b0        .`      STR      r0,[r6,#8]
        0x08000564:    68a8        .h      LDR      r0,[r5,#8]
        0x08000566:    60f0        .`      STR      r0,[r6,#0xc]
        0x08000568:    6e28        (n      LDR      r0,[r5,#0x60]
        0x0800056a:    61b0        .a      STR      r0,[r6,#0x18]
        0x0800056c:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x0800056e:    61f0        .a      STR      r0,[r6,#0x1c]
        0x08000570:    6d28        (m      LDR      r0,[r5,#0x50]
        0x08000572:    6130        0a      STR      r0,[r6,#0x10]
        0x08000574:    6e68        hn      LDR      r0,[r5,#0x64]
        0x08000576:    6170        pa      STR      r0,[r6,#0x14]
        0x08000578:    f000fbe2    ....    BL       dc_still ; 0x8000d40
        0x0800057c:    b108        ..      CBZ      r0,0x8000582 ; control + 846
        0x0800057e:    2120         !      MOVS     r1,#0x20
        0x08000580:    e000        ..      B        0x8000584 ; control + 848
        0x08000582:    2100        .!      MOVS     r1,#0
        0x08000584:    6960        `i      LDR      r0,[r4,#0x14]
        0x08000586:    b100        ..      CBZ      r0,0x800058a ; control + 854
        0x08000588:    2004        .       MOVS     r0,#4
        0x0800058a:    4301        .C      ORRS     r1,r1,r0
        0x0800058c:    6daa        .m      LDR      r2,[r5,#0x58]
        0x0800058e:    6920         i      LDR      r0,[r4,#0x10]
        0x08000590:    b100        ..      CBZ      r0,0x8000594 ; control + 864
        0x08000592:    2002        .       MOVS     r0,#2
        0x08000594:    4302        .C      ORRS     r2,r2,r0
        0x08000596:    6ea8        .n      LDR      r0,[r5,#0x68]
        0x08000598:    4311        .C      ORRS     r1,r1,r2
        0x0800059a:    b100        ..      CBZ      r0,0x800059e ; control + 874
        0x0800059c:    2040        @       MOVS     r0,#0x40
        0x0800059e:    4301        .C      ORRS     r1,r1,r0
        0x080005a0:    ea5f0008    _...    MOVS     r0,r8
        0x080005a4:    d000        ..      BEQ      0x80005a8 ; control + 884
        0x080005a6:    2080        .       MOVS     r0,#0x80
        0x080005a8:    4301        .C      ORRS     r1,r1,r0
        0x080005aa:    6868        hh      LDR      r0,[r5,#4]
        0x080005ac:    2803        .(      CMP      r0,#3
        0x080005ae:    d008        ..      BEQ      0x80005c2 ; control + 910
        0x080005b0:    2804        .(      CMP      r0,#4
        0x080005b2:    d006        ..      BEQ      0x80005c2 ; control + 910
        0x080005b4:    2805        .(      CMP      r0,#5
        0x080005b6:    d004        ..      BEQ      0x80005c2 ; control + 910
        0x080005b8:    2000        .       MOVS     r0,#0
        0x080005ba:    4301        .C      ORRS     r1,r1,r0
        0x080005bc:    6231        1b      STR      r1,[r6,#0x20]
        0x080005be:    e8bd9fff    ....    POP      {r0-r12,pc}
        0x080005c2:    2001        .       MOVS     r0,#1
        0x080005c4:    e7f9        ..      B        0x80005ba ; control + 902
    $d
        0x080005c6:    0000        ..      DCW    0
        0x080005c8:    200000d0    ...     DCD    536871120
        0x080005cc:    080014bc    ....    DCD    134223036
    $t
    i.dc_abs
    dc_abs
        0x080005d0:    2800        .(      CMP      r0,#0
        0x080005d2:    da00        ..      BGE      0x80005d6 ; dc_abs + 6
        0x080005d4:    4240        @B      RSBS     r0,r0,#0
        0x080005d6:    4770        pG      BX       lr
    i.dc_both_still
    dc_both_still
        0x080005d8:    b510        ..      PUSH     {r4,lr}
        0x080005da:    4604        .F      MOV      r4,r0
        0x080005dc:    f000fbb0    ....    BL       dc_still ; 0x8000d40
        0x080005e0:    b128        (.      CBZ      r0,0x80005ee ; dc_both_still + 22
        0x080005e2:    f8940044    ..D.    LDRB     r0,[r4,#0x44]
        0x080005e6:    0680        ..      LSLS     r0,r0,#26
        0x080005e8:    d501        ..      BPL      0x80005ee ; dc_both_still + 22
        0x080005ea:    2001        .       MOVS     r0,#1
        0x080005ec:    bd10        ..      POP      {r4,pc}
        0x080005ee:    2000        .       MOVS     r0,#0
        0x080005f0:    bd10        ..      POP      {r4,pc}
    i.dc_bound
    dc_bound
        0x080005f2:    4288        .B      CMP      r0,r1
        0x080005f4:    dc02        ..      BGT      0x80005fc ; dc_bound + 10
        0x080005f6:    4249        IB      RSBS     r1,r1,#0
        0x080005f8:    4288        .B      CMP      r0,r1
        0x080005fa:    da00        ..      BGE      0x80005fe ; dc_bound + 12
        0x080005fc:    4608        .F      MOV      r0,r1
        0x080005fe:    4770        pG      BX       lr
    i.dc_command
    dc_command
        0x08000600:    e92d43f3    -..C    PUSH     {r0,r1,r4-r9,lr}
        0x08000604:    4d6a        jM      LDR      r5,[pc,#424] ; [0x80007b0] = 0x200000d0
        0x08000606:    4606        .F      MOV      r6,r0
        0x08000608:    b081        ..      SUB      sp,sp,#4
        0x0800060a:    6868        hh      LDR      r0,[r5,#4]
        0x0800060c:    2804        .(      CMP      r0,#4
        0x0800060e:    d102        ..      BNE      0x8000616 ; dc_command + 22
        0x08000610:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x08000612:    2804        .(      CMP      r0,#4
        0x08000614:    d012        ..      BEQ      0x800063c ; dc_command + 60
        0x08000616:    2700        .'      MOVS     r7,#0
        0x08000618:    4630        0F      MOV      r0,r6
        0x0800061a:    f7ffffdd    ....    BL       dc_both_still ; 0x80005d8
        0x0800061e:    4680        .F      MOV      r8,r0
        0x08000620:    9802        ..      LDR      r0,[sp,#8]
        0x08000622:    f04f0900    O...    MOV      r9,#0
        0x08000626:    f8104b01    ...K    LDRB     r4,[r0],#1
        0x0800062a:    9002        ..      STR      r0,[sp,#8]
        0x0800062c:    2c4a        J,      CMP      r4,#0x4a
        0x0800062e:    d007        ..      BEQ      0x8000640 ; dc_command + 64
        0x08000630:    2101        .!      MOVS     r1,#1
        0x08000632:    2c48        H,      CMP      r4,#0x48
        0x08000634:    d02b        +.      BEQ      0x800068e ; dc_command + 142
        0x08000636:    2c47        G,      CMP      r4,#0x47
        0x08000638:    d031        1.      BEQ      0x800069e ; dc_command + 158
        0x0800063a:    e046        F.      B        0x80006ca ; dc_command + 202
        0x0800063c:    2701        .'      MOVS     r7,#1
        0x0800063e:    e7eb        ..      B        0x8000618 ; dc_command + 24
        0x08000640:    6828        (h      LDR      r0,[r5,#0]
        0x08000642:    b3a8        ..      CBZ      r0,0x80006b0 ; dc_command + 176
        0x08000644:    6868        hh      LDR      r0,[r5,#4]
        0x08000646:    b108        ..      CBZ      r0,0x800064c ; dc_command + 76
        0x08000648:    2801        .(      CMP      r0,#1
        0x0800064a:    d13e        >.      BNE      0x80006ca ; dc_command + 202
        0x0800064c:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x0800064e:    b108        ..      CBZ      r0,0x8000654 ; dc_command + 84
        0x08000650:    2801        .(      CMP      r0,#1
        0x08000652:    d13a        :.      BNE      0x80006ca ; dc_command + 202
        0x08000654:    4630        0F      MOV      r0,r6
        0x08000656:    f000f9d5    ....    BL       dc_open ; 0x8000a04
        0x0800065a:    b348        H.      CBZ      r0,0x80006b0 ; dc_command + 176
        0x0800065c:    4669        iF      MOV      r1,sp
        0x0800065e:    a802        ..      ADD      r0,sp,#8
        0x08000660:    f000f9a8    ....    BL       dc_number ; 0x80009b4
        0x08000664:    b320         .      CBZ      r0,0x80006b0 ; dc_command + 176
        0x08000666:    9802        ..      LDR      r0,[sp,#8]
        0x08000668:    7800        .x      LDRB     r0,[r0,#0]
        0x0800066a:    bb08        ..      CBNZ     r0,0x80006b0 ; dc_command + 176
        0x0800066c:    9800        ..      LDR      r0,[sp,#0]
        0x0800066e:    f7ffffaf    ....    BL       dc_abs ; 0x80005d0
        0x08000672:    f5b07f61    ..a.    CMP      r0,#0x384
        0x08000676:    dc28        (.      BGT      0x80006ca ; dc_command + 202
        0x08000678:    6868        hh      LDR      r0,[r5,#4]
        0x0800067a:    b908        ..      CBNZ     r0,0x8000680 ; dc_command + 128
        0x0800067c:    f8c5901c    ....    STR      r9,[r5,#0x1c]
        0x08000680:    9800        ..      LDR      r0,[sp,#0]
        0x08000682:    61a8        .a      STR      r0,[r5,#0x18]
        0x08000684:    b100        ..      CBZ      r0,0x8000688 ; dc_command + 136
        0x08000686:    2001        .       MOVS     r0,#1
        0x08000688:    6068        h`      STR      r0,[r5,#4]
        0x0800068a:    e8bd83fe    ....    POP      {r1-r9,pc}
        0x0800068e:    7800        .x      LDRB     r0,[r0,#0]
        0x08000690:    b970        p.      CBNZ     r0,0x80006b0 ; dc_command + 176
        0x08000692:    6828        (h      LDR      r0,[r5,#0]
        0x08000694:    b160        `.      CBZ      r0,0x80006b0 ; dc_command + 176
        0x08000696:    6868        hh      LDR      r0,[r5,#4]
        0x08000698:    b950        P.      CBNZ     r0,0x80006b0 ; dc_command + 176
        0x0800069a:    67a9        .g      STR      r1,[r5,#0x78]
        0x0800069c:    e7f5        ..      B        0x800068a ; dc_command + 138
        0x0800069e:    7800        .x      LDRB     r0,[r0,#0]
        0x080006a0:    b930        0.      CBNZ     r0,0x80006b0 ; dc_command + 176
        0x080006a2:    6828        (h      LDR      r0,[r5,#0]
        0x080006a4:    b120         .      CBZ      r0,0x80006b0 ; dc_command + 176
        0x080006a6:    6fe8        .o      LDR      r0,[r5,#0x7c]
        0x080006a8:    b118        ..      CBZ      r0,0x80006b2 ; dc_command + 178
        0x080006aa:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x080006ae:    e7ec        ..      B        0x800068a ; dc_command + 138
        0x080006b0:    e00b        ..      B        0x80006ca ; dc_command + 202
        0x080006b2:    6868        hh      LDR      r0,[r5,#4]
        0x080006b4:    b128        (.      CBZ      r0,0x80006c2 ; dc_command + 194
        0x080006b6:    2802        .(      CMP      r0,#2
        0x080006b8:    d003        ..      BEQ      0x80006c2 ; dc_command + 194
        0x080006ba:    2803        .(      CMP      r0,#3
        0x080006bc:    d001        ..      BEQ      0x80006c2 ; dc_command + 194
        0x080006be:    2804        .(      CMP      r0,#4
        0x080006c0:    d1e3        ..      BNE      0x800068a ; dc_command + 138
        0x080006c2:    67e9        .g      STR      r1,[r5,#0x7c]
        0x080006c4:    2800        .(      CMP      r0,#0
        0x080006c6:    d0e8        ..      BEQ      0x800069a ; dc_command + 154
        0x080006c8:    e7df        ..      B        0x800068a ; dc_command + 138
        0x080006ca:    f1b80f00    ....    CMP      r8,#0
        0x080006ce:    d00e        ..      BEQ      0x80006ee ; dc_command + 238
        0x080006d0:    9802        ..      LDR      r0,[sp,#8]
        0x080006d2:    7800        .x      LDRB     r0,[r0,#0]
        0x080006d4:    b958        X.      CBNZ     r0,0x80006ee ; dc_command + 238
        0x080006d6:    2c43        C,      CMP      r4,#0x43
        0x080006d8:    d002        ..      BEQ      0x80006e0 ; dc_command + 224
        0x080006da:    2c4f        O,      CMP      r4,#0x4f
        0x080006dc:    d002        ..      BEQ      0x80006e4 ; dc_command + 228
        0x080006de:    e006        ..      B        0x80006ee ; dc_command + 238
        0x080006e0:    b9a7        ..      CBNZ     r7,0x800070c ; dc_command + 268
        0x080006e2:    e004        ..      B        0x80006ee ; dc_command + 238
        0x080006e4:    b987        ..      CBNZ     r7,0x8000708 ; dc_command + 264
        0x080006e6:    6868        hh      LDR      r0,[r5,#4]
        0x080006e8:    b908        ..      CBNZ     r0,0x80006ee ; dc_command + 238
        0x080006ea:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x080006ec:    b160        `.      CBZ      r0,0x8000708 ; dc_command + 264
        0x080006ee:    6828        (h      LDR      r0,[r5,#0]
        0x080006f0:    2800        .(      CMP      r0,#0
        0x080006f2:    d0ca        ..      BEQ      0x800068a ; dc_command + 138
        0x080006f4:    6868        hh      LDR      r0,[r5,#4]
        0x080006f6:    2804        .(      CMP      r0,#4
        0x080006f8:    d001        ..      BEQ      0x80006fe ; dc_command + 254
        0x080006fa:    2800        .(      CMP      r0,#0
        0x080006fc:    d1c5        ..      BNE      0x800068a ; dc_command + 138
        0x080006fe:    2c46        F,      CMP      r4,#0x46
        0x08000700:    d00c        ..      BEQ      0x800071c ; dc_command + 284
        0x08000702:    2c4b        K,      CMP      r4,#0x4b
        0x08000704:    d00a        ..      BEQ      0x800071c ; dc_command + 284
        0x08000706:    e011        ..      B        0x800072c ; dc_command + 300
        0x08000708:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x0800070c:    2c43        C,      CMP      r4,#0x43
        0x0800070e:    d003        ..      BEQ      0x8000718 ; dc_command + 280
        0x08000710:    2000        .       MOVS     r0,#0
        0x08000712:    f000fa35    ..5.    BL       dc_request_grip ; 0x8000b80
        0x08000716:    e7b8        ..      B        0x800068a ; dc_command + 138
        0x08000718:    2001        .       MOVS     r0,#1
        0x0800071a:    e7fa        ..      B        0x8000712 ; dc_command + 274
        0x0800071c:    9902        ..      LDR      r1,[sp,#8]
        0x0800071e:    7808        .x      LDRB     r0,[r1,#0]
        0x08000720:    2830        0(      CMP      r0,#0x30
        0x08000722:    d001        ..      BEQ      0x8000728 ; dc_command + 296
        0x08000724:    2831        1(      CMP      r0,#0x31
        0x08000726:    d101        ..      BNE      0x800072c ; dc_command + 300
        0x08000728:    7849        Ix      LDRB     r1,[r1,#1]
        0x0800072a:    b311        ..      CBZ      r1,0x8000772 ; dc_command + 370
        0x0800072c:    2c44        D,      CMP      r4,#0x44
        0x0800072e:    d02d        -.      BEQ      0x800078c ; dc_command + 396
        0x08000730:    2c4d        M,      CMP      r4,#0x4d
        0x08000732:    d1aa        ..      BNE      0x800068a ; dc_command + 138
        0x08000734:    2f00        ./      CMP      r7,#0
        0x08000736:    d0a8        ..      BEQ      0x800068a ; dc_command + 138
        0x08000738:    f1b80f00    ....    CMP      r8,#0
        0x0800073c:    d0a5        ..      BEQ      0x800068a ; dc_command + 138
        0x0800073e:    4630        0F      MOV      r0,r6
        0x08000740:    f000f838    ..8.    BL       dc_gripped ; 0x80007b4
        0x08000744:    2800        .(      CMP      r0,#0
        0x08000746:    d0a0        ..      BEQ      0x800068a ; dc_command + 138
        0x08000748:    6870        ph      LDR      r0,[r6,#4]
        0x0800074a:    6de9        .m      LDR      r1,[r5,#0x5c]
        0x0800074c:    4408        .D      ADD      r0,r0,r1
        0x0800074e:    f7ffff3f    ..?.    BL       dc_abs ; 0x80005d0
        0x08000752:    f5b06f87    ...o    CMP      r0,#0x438
        0x08000756:    dc98        ..      BGT      0x800068a ; dc_command + 138
        0x08000758:    9802        ..      LDR      r0,[sp,#8]
        0x0800075a:    f000f969    ..i.    BL       dc_path ; 0x8000a30
        0x0800075e:    9000        ..      STR      r0,[sp,#0]
        0x08000760:    2800        .(      CMP      r0,#0
        0x08000762:    d092        ..      BEQ      0x800068a ; dc_command + 138
        0x08000764:    4601        .F      MOV      r1,r0
        0x08000766:    4630        0F      MOV      r0,r6
        0x08000768:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x0800076c:    f000fa14    ....    BL       dc_start_path ; 0x8000b98
        0x08000770:    e78b        ..      B        0x800068a ; dc_command + 138
        0x08000772:    2c46        F,      CMP      r4,#0x46
        0x08000774:    d006        ..      BEQ      0x8000784 ; dc_command + 388
        0x08000776:    2110        .!      MOVS     r1,#0x10
        0x08000778:    2831        1(      CMP      r0,#0x31
        0x0800077a:    6da8        .m      LDR      r0,[r5,#0x58]
        0x0800077c:    d004        ..      BEQ      0x8000788 ; dc_command + 392
        0x0800077e:    4388        .C      BICS     r0,r0,r1
        0x08000780:    65a8        .e      STR      r0,[r5,#0x58]
        0x08000782:    e782        ..      B        0x800068a ; dc_command + 138
        0x08000784:    2108        .!      MOVS     r1,#8
        0x08000786:    e7f7        ..      B        0x8000778 ; dc_command + 376
        0x08000788:    4308        .C      ORRS     r0,r0,r1
        0x0800078a:    e7f9        ..      B        0x8000780 ; dc_command + 384
        0x0800078c:    4669        iF      MOV      r1,sp
        0x0800078e:    a802        ..      ADD      r0,sp,#8
        0x08000790:    f000f910    ....    BL       dc_number ; 0x80009b4
        0x08000794:    2800        .(      CMP      r0,#0
        0x08000796:    d08a        ..      BEQ      0x80006ae ; dc_command + 174
        0x08000798:    9802        ..      LDR      r0,[sp,#8]
        0x0800079a:    7800        .x      LDRB     r0,[r0,#0]
        0x0800079c:    2800        .(      CMP      r0,#0
        0x0800079e:    d186        ..      BNE      0x80006ae ; dc_command + 174
        0x080007a0:    9800        ..      LDR      r0,[sp,#0]
        0x080007a2:    f7ffff15    ....    BL       dc_abs ; 0x80005d0
        0x080007a6:    285a        Z(      CMP      r0,#0x5a
        0x080007a8:    dc8e        ..      BGT      0x80006c8 ; dc_command + 200
        0x080007aa:    9800        ..      LDR      r0,[sp,#0]
        0x080007ac:    65e8        .e      STR      r0,[r5,#0x5c]
        0x080007ae:    e76c        l.      B        0x800068a ; dc_command + 138
    $d
        0x080007b0:    200000d0    ...     DCD    536871120
    $t
    i.dc_gripped
    dc_gripped
        0x080007b4:    4908        .I      LDR      r1,[pc,#32] ; [0x80007d8] = 0x200000d0
        0x080007b6:    6d09        .m      LDR      r1,[r1,#0x50]
        0x080007b8:    b159        Y.      CBZ      r1,0x80007d2 ; dc_gripped + 30
        0x080007ba:    6901        .i      LDR      r1,[r0,#0x10]
        0x080007bc:    b149        I.      CBZ      r1,0x80007d2 ; dc_gripped + 30
        0x080007be:    6941        Ai      LDR      r1,[r0,#0x14]
        0x080007c0:    b939        9.      CBNZ     r1,0x80007d2 ; dc_gripped + 30
        0x080007c2:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x080007c4:    b129        ).      CBZ      r1,0x80007d2 ; dc_gripped + 30
        0x080007c6:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x080007ca:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x080007ce:    2801        .(      CMP      r0,#1
        0x080007d0:    d000        ..      BEQ      0x80007d4 ; dc_gripped + 32
        0x080007d2:    2000        .       MOVS     r0,#0
        0x080007d4:    4770        pG      BX       lr
    $d
        0x080007d6:    0000        ..      DCW    0
        0x080007d8:    200000d0    ...     DCD    536871120
    $t
    i.dc_lock
    dc_lock
        0x080007dc:    490b        .I      LDR      r1,[pc,#44] ; [0x800080c] = 0x200000d0
        0x080007de:    684a        Jh      LDR      r2,[r1,#4]
        0x080007e0:    2a06        .*      CMP      r2,#6
        0x080007e2:    d000        ..      BEQ      0x80007e6 ; dc_lock + 10
        0x080007e4:    6088        .`      STR      r0,[r1,#8]
        0x080007e6:    2006        .       MOVS     r0,#6
        0x080007e8:    6048        H`      STR      r0,[r1,#4]
        0x080007ea:    2000        .       MOVS     r0,#0
        0x080007ec:    6548        He      STR      r0,[r1,#0x54]
        0x080007ee:    6608        .f      STR      r0,[r1,#0x60]
        0x080007f0:    f8c100a4    ....    STR      r0,[r1,#0xa4]
        0x080007f4:    f8c100b0    ....    STR      r0,[r1,#0xb0]
        0x080007f8:    6188        .a      STR      r0,[r1,#0x18]
        0x080007fa:    6748        Hg      STR      r0,[r1,#0x74]
        0x080007fc:    6708        .g      STR      r0,[r1,#0x70]
        0x080007fe:    66c8        .f      STR      r0,[r1,#0x6c]
        0x08000800:    6688        .f      STR      r0,[r1,#0x68]
        0x08000802:    6648        Hf      STR      r0,[r1,#0x64]
        0x08000804:    67c8        .g      STR      r0,[r1,#0x7c]
        0x08000806:    6788        .g      STR      r0,[r1,#0x78]
        0x08000808:    4770        pG      BX       lr
    $d
        0x0800080a:    0000        ..      DCW    0
        0x0800080c:    200000d0    ...     DCD    536871120
    $t
    i.dc_motion
    dc_motion
        0x08000810:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x08000814:    4e66        fN      LDR      r6,[pc,#408] ; [0x80009b0] = 0x200000d0
        0x08000816:    4605        .F      MOV      r5,r0
        0x08000818:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x0800081c:    6a41        Aj      LDR      r1,[r0,#0x24]
        0x0800081e:    6832        2h      LDR      r2,[r6,#0]
        0x08000820:    6840        @h      LDR      r0,[r0,#4]
        0x08000822:    b10a        ..      CBZ      r2,0x8000828 ; dc_motion + 24
        0x08000824:    1a08        ..      SUBS     r0,r1,r0
        0x08000826:    e000        ..      B        0x800082a ; dc_motion + 26
        0x08000828:    1a40        @.      SUBS     r0,r0,r1
        0x0800082a:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x0800082c:    1a40        @.      SUBS     r0,r0,r1
        0x0800082e:    4681        .F      MOV      r9,r0
        0x08000830:    f7fffece    ....    BL       dc_abs ; 0x80005d0
        0x08000834:    f04f0b00    O...    MOV      r11,#0
        0x08000838:    2826        &(      CMP      r0,#0x26
        0x0800083a:    dd02        ..      BLE      0x8000842 ; dc_motion + 50
        0x0800083c:    2001        .       MOVS     r0,#1
        0x0800083e:    6670        pf      STR      r0,[r6,#0x64]
        0x08000840:    e00b        ..      B        0x800085a ; dc_motion + 74
        0x08000842:    4648        HF      MOV      r0,r9
        0x08000844:    f7fffec4    ....    BL       dc_abs ; 0x80005d0
        0x08000848:    2816        .(      CMP      r0,#0x16
        0x0800084a:    dc02        ..      BGT      0x8000852 ; dc_motion + 66
        0x0800084c:    f8c6b064    ..d.    STR      r11,[r6,#0x64]
        0x08000850:    e001        ..      B        0x8000856 ; dc_motion + 70
        0x08000852:    6e70        pn      LDR      r0,[r6,#0x64]
        0x08000854:    b908        ..      CBNZ     r0,0x800085a ; dc_motion + 74
        0x08000856:    6960        `i      LDR      r0,[r4,#0x14]
        0x08000858:    b100        ..      CBZ      r0,0x800085c ; dc_motion + 76
        0x0800085a:    2001        .       MOVS     r0,#1
        0x0800085c:    66b0        .f      STR      r0,[r6,#0x68]
        0x0800085e:    4648        HF      MOV      r0,r9
        0x08000860:    f7fffeb6    ....    BL       dc_abs ; 0x80005d0
        0x08000864:    2826        &(      CMP      r0,#0x26
        0x08000866:    dd02        ..      BLE      0x800086e ; dc_motion + 94
        0x08000868:    6f30        0o      LDR      r0,[r6,#0x70]
        0x0800086a:    1c40        @.      ADDS     r0,r0,#1
        0x0800086c:    e000        ..      B        0x8000870 ; dc_motion + 96
        0x0800086e:    2000        .       MOVS     r0,#0
        0x08000870:    6730        0g      STR      r0,[r6,#0x70]
        0x08000872:    28dc        .(      CMP      r0,#0xdc
        0x08000874:    db01        ..      BLT      0x800087a ; dc_motion + 106
        0x08000876:    2007        .       MOVS     r0,#7
        0x08000878:    e01b        ..      B        0x80008b2 ; dc_motion + 162
        0x0800087a:    6830        0h      LDR      r0,[r6,#0]
        0x0800087c:    b118        ..      CBZ      r0,0x8000886 ; dc_motion + 118
        0x0800087e:    f000f917    ....    BL       dc_plan ; 0x8000ab0
        0x08000882:    6e30        0n      LDR      r0,[r6,#0x60]
        0x08000884:    e003        ..      B        0x800088e ; dc_motion + 126
        0x08000886:    6820         h      LDR      r0,[r4,#0]
        0x08000888:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x0800088a:    4408        .D      ADD      r0,r0,r1
        0x0800088c:    6630        0f      STR      r0,[r6,#0x60]
        0x0800088e:    6869        ih      LDR      r1,[r5,#4]
        0x08000890:    eba00801    ....    SUB      r8,r0,r1
        0x08000894:    6830        0h      LDR      r0,[r6,#0]
        0x08000896:    b138        8.      CBZ      r0,0x80008a8 ; dc_motion + 152
        0x08000898:    4640        @F      MOV      r0,r8
        0x0800089a:    f7fffe99    ....    BL       dc_abs ; 0x80005d0
        0x0800089e:    282d        -(      CMP      r0,#0x2d
        0x080008a0:    dd02        ..      BLE      0x80008a8 ; dc_motion + 152
        0x080008a2:    6f70        po      LDR      r0,[r6,#0x74]
        0x080008a4:    1c40        @.      ADDS     r0,r0,#1
        0x080008a6:    e000        ..      B        0x80008aa ; dc_motion + 154
        0x080008a8:    2000        .       MOVS     r0,#0
        0x080008aa:    6770        pg      STR      r0,[r6,#0x74]
        0x080008ac:    28b4        .(      CMP      r0,#0xb4
        0x080008ae:    db04        ..      BLT      0x80008ba ; dc_motion + 170
        0x080008b0:    2008        .       MOVS     r0,#8
        0x080008b2:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x080008b6:    f7ffbf91    ....    B.W      dc_lock ; 0x80007dc
        0x080008ba:    6831        1h      LDR      r1,[r6,#0]
        0x080008bc:    b111        ..      CBZ      r1,0x80008c4 ; dc_motion + 180
        0x080008be:    f8d600b0    ....    LDR      r0,[r6,#0xb0]
        0x080008c2:    e006        ..      B        0x80008d2 ; dc_motion + 194
        0x080008c4:    f8960058    ..X.    LDRB     r0,[r6,#0x58]
        0x080008c8:    0700        ..      LSLS     r0,r0,#28
        0x080008ca:    d501        ..      BPL      0x80008d0 ; dc_motion + 192
        0x080008cc:    6860        `h      LDR      r0,[r4,#4]
        0x080008ce:    e000        ..      B        0x80008d2 ; dc_motion + 194
        0x080008d0:    2000        .       MOVS     r0,#0
        0x080008d2:    f8962058    ..X     LDRB     r2,[r6,#0x58]
        0x080008d6:    06d2        ..      LSLS     r2,r2,#27
        0x080008d8:    d507        ..      BPL      0x80008ea ; dc_motion + 218
        0x080008da:    b109        ..      CBZ      r1,0x80008e0 ; dc_motion + 208
        0x080008dc:    270a        .'      MOVS     r7,#0xa
        0x080008de:    e001        ..      B        0x80008e4 ; dc_motion + 212
        0x080008e0:    f06f0709    o...    MVN      r7,#9
        0x080008e4:    fb07f709    ....    MUL      r7,r7,r9
        0x080008e8:    e000        ..      B        0x80008ec ; dc_motion + 220
        0x080008ea:    2700        .'      MOVS     r7,#0
        0x080008ec:    6cf1        .l      LDR      r1,[r6,#0x4c]
        0x080008ee:    ebc002c0    ....    RSB      r2,r0,r0,LSL #3
        0x080008f2:    eba10181    ....    SUB      r1,r1,r1,LSL #2
        0x080008f6:    eb010242    ..B.    ADD      r2,r1,r2,LSL #1
        0x080008fa:    210a        .!      MOVS     r1,#0xa
        0x080008fc:    fb92f2f1    ....    SDIV     r2,r2,r1
        0x08000900:    eb080148    ..H.    ADD      r1,r8,r8,LSL #1
        0x08000904:    46b2        .F      MOV      r10,r6
        0x08000906:    eb0201c1    ....    ADD      r1,r2,r1,LSL #3
        0x0800090a:    19ce        ..      ADDS     r6,r1,r7
        0x0800090c:    b950        P.      CBNZ     r0,0x8000924 ; dc_motion + 276
        0x0800090e:    4640        @F      MOV      r0,r8
        0x08000910:    f7fffe5e    ..^.    BL       dc_abs ; 0x80005d0
        0x08000914:    2801        .(      CMP      r0,#1
        0x08000916:    dc05        ..      BGT      0x8000924 ; dc_motion + 276
        0x08000918:    4638        8F      MOV      r0,r7
        0x0800091a:    f7fffe59    ..Y.    BL       dc_abs ; 0x80005d0
        0x0800091e:    2814        .(      CMP      r0,#0x14
        0x08000920:    dc00        ..      BGT      0x8000924 ; dc_motion + 276
        0x08000922:    2600        .&      MOVS     r6,#0
        0x08000924:    f8da0068    ..h.    LDR      r0,[r10,#0x68]
        0x08000928:    4657        WF      MOV      r7,r10
        0x0800092a:    b108        ..      CBZ      r0,0x8000930 ; dc_motion + 288
        0x0800092c:    21e6        .!      MOVS     r1,#0xe6
        0x0800092e:    e001        ..      B        0x8000934 ; dc_motion + 292
        0x08000930:    f24031b6    @..1    MOV      r1,#0x3b6
        0x08000934:    4630        0F      MOV      r0,r6
        0x08000936:    f7fffe5c    ..\.    BL       dc_bound ; 0x80005f2
        0x0800093a:    61b8        .a      STR      r0,[r7,#0x18]
        0x0800093c:    6838        8h      LDR      r0,[r7,#0]
        0x0800093e:    2800        .(      CMP      r0,#0
        0x08000940:    d031        1.      BEQ      0x80009a6 ; dc_motion + 406
        0x08000942:    e9d7012a    ..*.    LDRD     r0,r1,[r7,#0xa8]
        0x08000946:    eb0700c0    ....    ADD      r0,r7,r0,LSL #3
        0x0800094a:    f8d00084    ....    LDR      r0,[r0,#0x84]
        0x0800094e:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x08000952:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x08000956:    ebb10fc0    ....    CMP      r1,r0,LSL #3
        0x0800095a:    d124        $.      BNE      0x80009a6 ; dc_motion + 406
        0x0800095c:    4640        @F      MOV      r0,r8
        0x0800095e:    f7fffe37    ..7.    BL       dc_abs ; 0x80005d0
        0x08000962:    2801        .(      CMP      r0,#1
        0x08000964:    dc1f        ..      BGT      0x80009a6 ; dc_motion + 406
        0x08000966:    4648        HF      MOV      r0,r9
        0x08000968:    f7fffe32    ..2.    BL       dc_abs ; 0x80005d0
        0x0800096c:    2801        .(      CMP      r0,#1
        0x0800096e:    dc1a        ..      BGT      0x80009a6 ; dc_motion + 406
        0x08000970:    f000f9e6    ....    BL       dc_still ; 0x8000d40
        0x08000974:    2800        .(      CMP      r0,#0
        0x08000976:    d016        ..      BEQ      0x80009a6 ; dc_motion + 406
        0x08000978:    6a28        (j      LDR      r0,[r5,#0x20]
        0x0800097a:    2800        .(      CMP      r0,#0
        0x0800097c:    d013        ..      BEQ      0x80009a6 ; dc_motion + 406
        0x0800097e:    68a0        .h      LDR      r0,[r4,#8]
        0x08000980:    2805        .(      CMP      r0,#5
        0x08000982:    d110        ..      BNE      0x80009a6 ; dc_motion + 406
        0x08000984:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000988:    0680        ..      LSLS     r0,r0,#26
        0x0800098a:    d50c        ..      BPL      0x80009a6 ; dc_motion + 406
        0x0800098c:    f8d700a8    ....    LDR      r0,[r7,#0xa8]
        0x08000990:    1c40        @.      ADDS     r0,r0,#1
        0x08000992:    f8c700a8    ....    STR      r0,[r7,#0xa8]
        0x08000996:    f8d710a4    ....    LDR      r1,[r7,#0xa4]
        0x0800099a:    4288        .B      CMP      r0,r1
        0x0800099c:    d103        ..      BNE      0x80009a6 ; dc_motion + 406
        0x0800099e:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x080009a0:    b118        ..      CBZ      r0,0x80009aa ; dc_motion + 410
        0x080009a2:    f8c7b0a8    ....    STR      r11,[r7,#0xa8]
        0x080009a6:    e8bd9ff0    ....    POP      {r4-r12,pc}
        0x080009aa:    2004        .       MOVS     r0,#4
        0x080009ac:    6078        x`      STR      r0,[r7,#4]
        0x080009ae:    e7fa        ..      B        0x80009a6 ; dc_motion + 406
    $d
        0x080009b0:    200000d0    ...     DCD    536871120
    $t
    i.dc_number
    dc_number
        0x080009b4:    b5f0        ..      PUSH     {r4-r7,lr}
        0x080009b6:    6802        .h      LDR      r2,[r0,#0]
        0x080009b8:    2300        .#      MOVS     r3,#0
        0x080009ba:    7814        .x      LDRB     r4,[r2,#0]
        0x080009bc:    2c2d        -,      CMP      r4,#0x2d
        0x080009be:    d015        ..      BEQ      0x80009ec ; dc_number + 56
        0x080009c0:    2600        .&      MOVS     r6,#0
        0x080009c2:    2400        .$      MOVS     r4,#0
        0x080009c4:    b106        ..      CBZ      r6,0x80009c8 ; dc_number + 20
        0x080009c6:    1c52        R.      ADDS     r2,r2,#1
        0x080009c8:    f06f072f    o./.    MVN      r7,#0x2f
        0x080009cc:    7815        .x      LDRB     r5,[r2,#0]
        0x080009ce:    f1a50c30    ..0.    SUB      r12,r5,#0x30
        0x080009d2:    f1bc0f09    ....    CMP      r12,#9
        0x080009d6:    d80b        ..      BHI      0x80009f0 ; dc_number + 60
        0x080009d8:    1c64        d.      ADDS     r4,r4,#1
        0x080009da:    2c04        .,      CMP      r4,#4
        0x080009dc:    dc0f        ..      BGT      0x80009fe ; dc_number + 74
        0x080009de:    eb030383    ....    ADD      r3,r3,r3,LSL #2
        0x080009e2:    eb070343    ..C.    ADD      r3,r7,r3,LSL #1
        0x080009e6:    442b        +D      ADD      r3,r3,r5
        0x080009e8:    1c52        R.      ADDS     r2,r2,#1
        0x080009ea:    e7ef        ..      B        0x80009cc ; dc_number + 24
        0x080009ec:    2601        .&      MOVS     r6,#1
        0x080009ee:    e7e8        ..      B        0x80009c2 ; dc_number + 14
        0x080009f0:    b12c        ,.      CBZ      r4,0x80009fe ; dc_number + 74
        0x080009f2:    6002        .`      STR      r2,[r0,#0]
        0x080009f4:    b106        ..      CBZ      r6,0x80009f8 ; dc_number + 68
        0x080009f6:    425b        [B      RSBS     r3,r3,#0
        0x080009f8:    2001        .       MOVS     r0,#1
        0x080009fa:    600b        .`      STR      r3,[r1,#0]
        0x080009fc:    bdf0        ..      POP      {r4-r7,pc}
        0x080009fe:    2000        .       MOVS     r0,#0
        0x08000a00:    bdf0        ..      POP      {r4-r7,pc}
        0x08000a02:    0000        ..      MOVS     r0,r0
    i.dc_open
    dc_open
        0x08000a04:    4909        .I      LDR      r1,[pc,#36] ; [0x8000a2c] = 0x200000d0
        0x08000a06:    6d09        .m      LDR      r1,[r1,#0x50]
        0x08000a08:    b959        Y.      CBNZ     r1,0x8000a22 ; dc_open + 30
        0x08000a0a:    6941        Ai      LDR      r1,[r0,#0x14]
        0x08000a0c:    b149        I.      CBZ      r1,0x8000a22 ; dc_open + 30
        0x08000a0e:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000a10:    b939        9.      CBNZ     r1,0x8000a22 ; dc_open + 30
        0x08000a12:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x08000a14:    b929        ).      CBNZ     r1,0x8000a22 ; dc_open + 30
        0x08000a16:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x08000a1a:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x08000a1e:    2802        .(      CMP      r0,#2
        0x08000a20:    d001        ..      BEQ      0x8000a26 ; dc_open + 34
        0x08000a22:    2000        .       MOVS     r0,#0
        0x08000a24:    4770        pG      BX       lr
        0x08000a26:    2001        .       MOVS     r0,#1
        0x08000a28:    4770        pG      BX       lr
    $d
        0x08000a2a:    0000        ..      DCW    0
        0x08000a2c:    200000d0    ...     DCD    536871120
    $t
    i.dc_path
    dc_path
        0x08000a30:    b571        q.      PUSH     {r0,r4-r6,lr}
        0x08000a32:    4d1e        .M      LDR      r5,[pc,#120] ; [0x8000aac] = 0x200000d0
        0x08000a34:    b083        ..      SUB      sp,sp,#0xc
        0x08000a36:    2400        .$      MOVS     r4,#0
        0x08000a38:    f44f6687    O..f    MOV      r6,#0x438
        0x08000a3c:    4669        iF      MOV      r1,sp
        0x08000a3e:    a803        ..      ADD      r0,sp,#0xc
        0x08000a40:    f7ffffb8    ....    BL       dc_number ; 0x80009b4
        0x08000a44:    b378        x.      CBZ      r0,0x8000aa6 ; dc_path + 118
        0x08000a46:    9800        ..      LDR      r0,[sp,#0]
        0x08000a48:    f7fffdc2    ....    BL       dc_abs ; 0x80005d0
        0x08000a4c:    42b0        .B      CMP      r0,r6
        0x08000a4e:    dc2a        *.      BGT      0x8000aa6 ; dc_path + 118
        0x08000a50:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x08000a52:    9900        ..      LDR      r1,[sp,#0]
        0x08000a54:    4408        .D      ADD      r0,r0,r1
        0x08000a56:    f7fffdbb    ....    BL       dc_abs ; 0x80005d0
        0x08000a5a:    42b0        .B      CMP      r0,r6
        0x08000a5c:    dc23        #.      BGT      0x8000aa6 ; dc_path + 118
        0x08000a5e:    9803        ..      LDR      r0,[sp,#0xc]
        0x08000a60:    f8101b01    ....    LDRB     r1,[r0],#1
        0x08000a64:    9003        ..      STR      r0,[sp,#0xc]
        0x08000a66:    292c        ,)      CMP      r1,#0x2c
        0x08000a68:    d11d        ..      BNE      0x8000aa6 ; dc_path + 118
        0x08000a6a:    a901        ..      ADD      r1,sp,#4
        0x08000a6c:    a803        ..      ADD      r0,sp,#0xc
        0x08000a6e:    f7ffffa1    ....    BL       dc_number ; 0x80009b4
        0x08000a72:    b1c0        ..      CBZ      r0,0x8000aa6 ; dc_path + 118
        0x08000a74:    9801        ..      LDR      r0,[sp,#4]
        0x08000a76:    281e        .(      CMP      r0,#0x1e
        0x08000a78:    db15        ..      BLT      0x8000aa6 ; dc_path + 118
        0x08000a7a:    f5b07f16    ....    CMP      r0,#0x258
        0x08000a7e:    dc12        ..      BGT      0x8000aa6 ; dc_path + 118
        0x08000a80:    eb0501c4    ....    ADD      r1,r5,r4,LSL #3
        0x08000a84:    9a00        ..      LDR      r2,[sp,#0]
        0x08000a86:    e9c12021    ..!     STRD     r2,r0,[r1,#0x84]
        0x08000a8a:    9903        ..      LDR      r1,[sp,#0xc]
        0x08000a8c:    7808        .x      LDRB     r0,[r1,#0]
        0x08000a8e:    b120         .      CBZ      r0,0x8000a9a ; dc_path + 106
        0x08000a90:    1c49        I.      ADDS     r1,r1,#1
        0x08000a92:    9103        ..      STR      r1,[sp,#0xc]
        0x08000a94:    283b        ;(      CMP      r0,#0x3b
        0x08000a96:    d106        ..      BNE      0x8000aa6 ; dc_path + 118
        0x08000a98:    e002        ..      B        0x8000aa0 ; dc_path + 112
        0x08000a9a:    1c60        `.      ADDS     r0,r4,#1
        0x08000a9c:    b004        ..      ADD      sp,sp,#0x10
        0x08000a9e:    bd70        p.      POP      {r4-r6,pc}
        0x08000aa0:    1c64        d.      ADDS     r4,r4,#1
        0x08000aa2:    2c04        .,      CMP      r4,#4
        0x08000aa4:    dbca        ..      BLT      0x8000a3c ; dc_path + 12
        0x08000aa6:    2000        .       MOVS     r0,#0
        0x08000aa8:    e7f8        ..      B        0x8000a9c ; dc_path + 108
    $d
        0x08000aaa:    0000        ..      DCW    0
        0x08000aac:    200000d0    ...     DCD    536871120
    $t
    i.dc_plan
    dc_plan
        0x08000ab0:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08000ab4:    4d30        0M      LDR      r5,[pc,#192] ; [0x8000b78] = 0x200000d0
        0x08000ab6:    f8d500a8    ....    LDR      r0,[r5,#0xa8]
        0x08000aba:    f8d510ac    ....    LDR      r1,[r5,#0xac]
        0x08000abe:    eb0506c0    ....    ADD      r6,r5,r0,LSL #3
        0x08000ac2:    f8560f84    V...    LDR      r0,[r6,#0x84]!
        0x08000ac6:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x08000aca:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x08000ace:    ebc108c0    ....    RSB      r8,r1,r0,LSL #3
        0x08000ad2:    4628        (F      MOV      r0,r5
        0x08000ad4:    6ea9        .n      LDR      r1,[r5,#0x68]
        0x08000ad6:    f8d020a8    ...     LDR      r2,[r0,#0xa8]
        0x08000ada:    eb0000c2    ....    ADD      r0,r0,r2,LSL #3
        0x08000ade:    f8d07088    ...p    LDR      r7,[r0,#0x88]
        0x08000ae2:    b111        ..      CBZ      r1,0x8000aea ; dc_plan + 58
        0x08000ae4:    2fa0        ./      CMP      r7,#0xa0
        0x08000ae6:    dd00        ..      BLE      0x8000aea ; dc_plan + 58
        0x08000ae8:    27a0        .'      MOVS     r7,#0xa0
        0x08000aea:    f8d500b0    ....    LDR      r0,[r5,#0xb0]
        0x08000aee:    f7fffd6f    ..o.    BL       dc_abs ; 0x80005d0
        0x08000af2:    4604        .F      MOV      r4,r0
        0x08000af4:    4640        @F      MOV      r0,r8
        0x08000af6:    f7fffd6b    ..k.    BL       dc_abs ; 0x80005d0
        0x08000afa:    eb000140    ..@.    ADD      r1,r0,r0,LSL #1
        0x08000afe:    fb04f004    ....    MUL      r0,r4,r4
        0x08000b02:    ebb00f41    ..A.    CMP      r0,r1,LSL #1
        0x08000b06:    da01        ..      BGE      0x8000b0c ; dc_plan + 92
        0x08000b08:    42bc        .B      CMP      r4,r7
        0x08000b0a:    dd05        ..      BLE      0x8000b18 ; dc_plan + 104
        0x08000b0c:    2c03        .,      CMP      r4,#3
        0x08000b0e:    dd01        ..      BLE      0x8000b14 ; dc_plan + 100
        0x08000b10:    1ee4        ..      SUBS     r4,r4,#3
        0x08000b12:    e006        ..      B        0x8000b22 ; dc_plan + 114
        0x08000b14:    2400        .$      MOVS     r4,#0
        0x08000b16:    e004        ..      B        0x8000b22 ; dc_plan + 114
        0x08000b18:    4639        9F      MOV      r1,r7
        0x08000b1a:    1ce0        ..      ADDS     r0,r4,#3
        0x08000b1c:    f7fffd69    ..i.    BL       dc_bound ; 0x80005f2
        0x08000b20:    4604        .F      MOV      r4,r0
        0x08000b22:    4640        @F      MOV      r0,r8
        0x08000b24:    f7fffd54    ..T.    BL       dc_abs ; 0x80005d0
        0x08000b28:    42a0        .B      CMP      r0,r4
        0x08000b2a:    dc0b        ..      BGT      0x8000b44 ; dc_plan + 148
        0x08000b2c:    6830        0h      LDR      r0,[r6,#0]
        0x08000b2e:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000b32:    4348        HC      MULS     r0,r1,r0
        0x08000b34:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000b38:    2000        .       MOVS     r0,#0
        0x08000b3a:    f8c500b0    ....    STR      r0,[r5,#0xb0]
        0x08000b3e:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000b42:    e00a        ..      B        0x8000b5a ; dc_plan + 170
        0x08000b44:    f1b80f00    ....    CMP      r8,#0
        0x08000b48:    da00        ..      BGE      0x8000b4c ; dc_plan + 156
        0x08000b4a:    4264        dB      RSBS     r4,r4,#0
        0x08000b4c:    f8c540b0    ...@    STR      r4,[r5,#0xb0]
        0x08000b50:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000b54:    4420         D      ADD      r0,r0,r4
        0x08000b56:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000b5a:    2800        .(      CMP      r0,#0
        0x08000b5c:    da01        ..      BGE      0x8000b62 ; dc_plan + 178
        0x08000b5e:    4907        .I      LDR      r1,[pc,#28] ; [0x8000b7c] = 0xfffffe0c
        0x08000b60:    e001        ..      B        0x8000b66 ; dc_plan + 182
        0x08000b62:    f44f71fa    O..q    MOV      r1,#0x1f4
        0x08000b66:    4408        .D      ADD      r0,r0,r1
        0x08000b68:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000b6c:    fb90f0f1    ....    SDIV     r0,r0,r1
        0x08000b70:    6628        (f      STR      r0,[r5,#0x60]
        0x08000b72:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08000b76:    0000        ..      DCW    0
        0x08000b78:    200000d0    ...     DCD    536871120
        0x08000b7c:    fffffe0c    ....    DCD    4294966796
    $t
    i.dc_request_grip
    dc_request_grip
        0x08000b80:    4904        .I      LDR      r1,[pc,#16] ; [0x8000b94] = 0x200000d0
        0x08000b82:    6d0a        .m      LDR      r2,[r1,#0x50]
        0x08000b84:    4282        .B      CMP      r2,r0
        0x08000b86:    d003        ..      BEQ      0x8000b90 ; dc_request_grip + 16
        0x08000b88:    6508        .e      STR      r0,[r1,#0x50]
        0x08000b8a:    f2475030    G.0P    MOV      r0,#0x7530
        0x08000b8e:    6548        He      STR      r0,[r1,#0x54]
        0x08000b90:    4770        pG      BX       lr
    $d
        0x08000b92:    0000        ..      DCW    0
        0x08000b94:    200000d0    ...     DCD    536871120
    $t
    i.dc_start_path
    dc_start_path
        0x08000b98:    4a07        .J      LDR      r2,[pc,#28] ; [0x8000bb8] = 0x200000d0
        0x08000b9a:    2305        .#      MOVS     r3,#5
        0x08000b9c:    6053        S`      STR      r3,[r2,#4]
        0x08000b9e:    6840        @h      LDR      r0,[r0,#4]
        0x08000ba0:    f44f737a    O.zs    MOV      r3,#0x3e8
        0x08000ba4:    4358        XC      MULS     r0,r3,r0
        0x08000ba6:    f8c200ac    ....    STR      r0,[r2,#0xac]
        0x08000baa:    2000        .       MOVS     r0,#0
        0x08000bac:    f8c200b0    ....    STR      r0,[r2,#0xb0]
        0x08000bb0:    e9c21029    ..).    STRD     r1,r0,[r2,#0xa4]
        0x08000bb4:    4770        pG      BX       lr
    $d
        0x08000bb6:    0000        ..      DCW    0
        0x08000bb8:    200000d0    ...     DCD    536871120
    $t
    i.dc_step
    dc_step
        0x08000bbc:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08000bc0:    4d5e        ^M      LDR      r5,[pc,#376] ; [0x8000d3c] = 0x200000d0
        0x08000bc2:    4607        .F      MOV      r7,r0
        0x08000bc4:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x08000bc8:    4628        (F      MOV      r0,r5
        0x08000bca:    4689        .F      MOV      r9,r1
        0x08000bcc:    6829        )h      LDR      r1,[r5,#0]
        0x08000bce:    6840        @h      LDR      r0,[r0,#4]
        0x08000bd0:    f04f0804    O...    MOV      r8,#4
        0x08000bd4:    2600        .&      MOVS     r6,#0
        0x08000bd6:    b969        i.      CBNZ     r1,0x8000bf4 ; dc_step + 56
        0x08000bd8:    6a39        9j      LDR      r1,[r7,#0x20]
        0x08000bda:    b159        Y.      CBZ      r1,0x8000bf4 ; dc_step + 56
        0x08000bdc:    f8941020    .. .    LDRB     r1,[r4,#0x20]
        0x08000be0:    f0010118    ....    AND      r1,r1,#0x18
        0x08000be4:    65a9        .e      STR      r1,[r5,#0x58]
        0x08000be6:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08000be8:    65e9        .e      STR      r1,[r5,#0x5c]
        0x08000bea:    b150        P.      CBZ      r0,0x8000c02 ; dc_step + 70
        0x08000bec:    2804        .(      CMP      r0,#4
        0x08000bee:    d02f        /.      BEQ      0x8000c50 ; dc_step + 148
        0x08000bf0:    2805        .(      CMP      r0,#5
        0x08000bf2:    d037        7.      BEQ      0x8000c64 ; dc_step + 168
        0x08000bf4:    2802        .(      CMP      r0,#2
        0x08000bf6:    d00e        ..      BEQ      0x8000c16 ; dc_step + 90
        0x08000bf8:    2803        .(      CMP      r0,#3
        0x08000bfa:    d00c        ..      BEQ      0x8000c16 ; dc_step + 90
        0x08000bfc:    2801        .(      CMP      r0,#1
        0x08000bfe:    d00a        ..      BEQ      0x8000c16 ; dc_step + 90
        0x08000c00:    e010        ..      B        0x8000c24 ; dc_step + 104
        0x08000c02:    68a0        .h      LDR      r0,[r4,#8]
        0x08000c04:    2803        .(      CMP      r0,#3
        0x08000c06:    d140        @.      BNE      0x8000c8a ; dc_step + 206
        0x08000c08:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000c0c:    07c0        ..      LSLS     r0,r0,#31
        0x08000c0e:    d03c        <.      BEQ      0x8000c8a ; dc_step + 206
        0x08000c10:    2002        .       MOVS     r0,#2
        0x08000c12:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000c14:    6068        h`      STR      r0,[r5,#4]
        0x08000c16:    4638        8F      MOV      r0,r7
        0x08000c18:    f7fffef4    ....    BL       dc_open ; 0x8000a04
        0x08000c1c:    b360        `.      CBZ      r0,0x8000c78 ; dc_step + 188
        0x08000c1e:    6868        hh      LDR      r0,[r5,#4]
        0x08000c20:    2801        .(      CMP      r0,#1
        0x08000c22:    d02b        +.      BEQ      0x8000c7c ; dc_step + 192
        0x08000c24:    6868        hh      LDR      r0,[r5,#4]
        0x08000c26:    2802        .(      CMP      r0,#2
        0x08000c28:    d031        1.      BEQ      0x8000c8e ; dc_step + 210
        0x08000c2a:    2803        .(      CMP      r0,#3
        0x08000c2c:    d05e        ^.      BEQ      0x8000cec ; dc_step + 304
        0x08000c2e:    2804        .(      CMP      r0,#4
        0x08000c30:    d001        ..      BEQ      0x8000c36 ; dc_step + 122
        0x08000c32:    2805        .(      CMP      r0,#5
        0x08000c34:    d129        ).      BNE      0x8000c8a ; dc_step + 206
        0x08000c36:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000c3a:    07c0        ..      LSLS     r0,r0,#31
        0x08000c3c:    d02c        ,.      BEQ      0x8000c98 ; dc_step + 220
        0x08000c3e:    68a0        .h      LDR      r0,[r4,#8]
        0x08000c40:    2804        .(      CMP      r0,#4
        0x08000c42:    d06d        m.      BEQ      0x8000d20 ; dc_step + 356
        0x08000c44:    2805        .(      CMP      r0,#5
        0x08000c46:    d06b        k.      BEQ      0x8000d20 ; dc_step + 356
        0x08000c48:    6869        ih      LDR      r1,[r5,#4]
        0x08000c4a:    2904        .)      CMP      r1,#4
        0x08000c4c:    d124        $.      BNE      0x8000c98 ; dc_step + 220
        0x08000c4e:    e061        a.      B        0x8000d14 ; dc_step + 344
        0x08000c50:    68a0        .h      LDR      r0,[r4,#8]
        0x08000c52:    2805        .(      CMP      r0,#5
        0x08000c54:    d1ef        ..      BNE      0x8000c36 ; dc_step + 122
        0x08000c56:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000c5a:    07c0        ..      LSLS     r0,r0,#31
        0x08000c5c:    d01c        ..      BEQ      0x8000c98 ; dc_step + 220
        0x08000c5e:    2005        .       MOVS     r0,#5
        0x08000c60:    6068        h`      STR      r0,[r5,#4]
        0x08000c62:    e7e8        ..      B        0x8000c36 ; dc_step + 122
        0x08000c64:    68a0        .h      LDR      r0,[r4,#8]
        0x08000c66:    2804        .(      CMP      r0,#4
        0x08000c68:    d1e5        ..      BNE      0x8000c36 ; dc_step + 122
        0x08000c6a:    672e        .g      STR      r6,[r5,#0x70]
        0x08000c6c:    66ae        .f      STR      r6,[r5,#0x68]
        0x08000c6e:    666e        nf      STR      r6,[r5,#0x64]
        0x08000c70:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000c74:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000c76:    e7de        ..      B        0x8000c36 ; dc_step + 122
        0x08000c78:    2005        .       MOVS     r0,#5
        0x08000c7a:    e02f        /.      B        0x8000cdc ; dc_step + 288
        0x08000c7c:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000c7e:    1c40        @.      ADDS     r0,r0,#1
        0x08000c80:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000c82:    28c8        .(      CMP      r0,#0xc8
        0x08000c84:    dd01        ..      BLE      0x8000c8a ; dc_step + 206
        0x08000c86:    606e        n`      STR      r6,[r5,#4]
        0x08000c88:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000c8a:    e8bd87f0    ....    POP      {r4-r10,pc}
        0x08000c8e:    6828        (h      LDR      r0,[r5,#0]
        0x08000c90:    b920         .      CBNZ     r0,0x8000c9c ; dc_step + 224
        0x08000c92:    68a0        .h      LDR      r0,[r4,#8]
        0x08000c94:    2803        .(      CMP      r0,#3
        0x08000c96:    d001        ..      BEQ      0x8000c9c ; dc_step + 224
        0x08000c98:    2002        .       MOVS     r0,#2
        0x08000c9a:    e01f        ..      B        0x8000cdc ; dc_step + 288
        0x08000c9c:    68b8        .h      LDR      r0,[r7,#8]
        0x08000c9e:    b1a8        ..      CBZ      r0,0x8000ccc ; dc_step + 272
        0x08000ca0:    2101        .!      MOVS     r1,#1
        0x08000ca2:    f8c91028    ..(.    STR      r1,[r9,#0x28]
        0x08000ca6:    6828        (h      LDR      r0,[r5,#0]
        0x08000ca8:    b108        ..      CBZ      r0,0x8000cae ; dc_step + 242
        0x08000caa:    2003        .       MOVS     r0,#3
        0x08000cac:    e000        ..      B        0x8000cb0 ; dc_step + 244
        0x08000cae:    2004        .       MOVS     r0,#4
        0x08000cb0:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000cb2:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000cb4:    612e        .a      STR      r6,[r5,#0x10]
        0x08000cb6:    64ee        .d      STR      r6,[r5,#0x4c]
        0x08000cb8:    616e        na      STR      r6,[r5,#0x14]
        0x08000cba:    6068        h`      STR      r0,[r5,#4]
        0x08000cbc:    2000        .       MOVS     r0,#0
        0x08000cbe:    eb050180    ....    ADD      r1,r5,r0,LSL #2
        0x08000cc2:    1c40        @.      ADDS     r0,r0,#1
        0x08000cc4:    620e        .b      STR      r6,[r1,#0x20]
        0x08000cc6:    280a        .(      CMP      r0,#0xa
        0x08000cc8:    dbf9        ..      BLT      0x8000cbe ; dc_step + 258
        0x08000cca:    e7de        ..      B        0x8000c8a ; dc_step + 206
        0x08000ccc:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000cce:    f64e2160    N.`!    MOV      r1,#0xea60
        0x08000cd2:    1c40        @.      ADDS     r0,r0,#1
        0x08000cd4:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000cd6:    4288        .B      CMP      r0,r1
        0x08000cd8:    dd04        ..      BLE      0x8000ce4 ; dc_step + 296
        0x08000cda:    2004        .       MOVS     r0,#4
        0x08000cdc:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000ce0:    f7ffbd7c    ..|.    B.W      dc_lock ; 0x80007dc
        0x08000ce4:    f06f0081    o...    MVN      r0,#0x81
        0x08000ce8:    61a8        .a      STR      r0,[r5,#0x18]
        0x08000cea:    e7ce        ..      B        0x8000c8a ; dc_step + 206
        0x08000cec:    6a38        8j      LDR      r0,[r7,#0x20]
        0x08000cee:    b148        H.      CBZ      r0,0x8000d04 ; dc_step + 328
        0x08000cf0:    68a0        .h      LDR      r0,[r4,#8]
        0x08000cf2:    2804        .(      CMP      r0,#4
        0x08000cf4:    d106        ..      BNE      0x8000d04 ; dc_step + 328
        0x08000cf6:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000cfa:    07c0        ..      LSLS     r0,r0,#31
        0x08000cfc:    d002        ..      BEQ      0x8000d04 ; dc_step + 328
        0x08000cfe:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000d02:    e7c2        ..      B        0x8000c8a ; dc_step + 206
        0x08000d04:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000d06:    f64e217e    N.~!    MOV      r1,#0xea7e
        0x08000d0a:    1c40        @.      ADDS     r0,r0,#1
        0x08000d0c:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000d0e:    4288        .B      CMP      r0,r1
        0x08000d10:    dce3        ..      BGT      0x8000cda ; dc_step + 286
        0x08000d12:    e7ba        ..      B        0x8000c8a ; dc_step + 206
        0x08000d14:    6829        )h      LDR      r1,[r5,#0]
        0x08000d16:    2900        .)      CMP      r1,#0
        0x08000d18:    d1be        ..      BNE      0x8000c98 ; dc_step + 220
        0x08000d1a:    2803        .(      CMP      r0,#3
        0x08000d1c:    d1bc        ..      BNE      0x8000c98 ; dc_step + 220
        0x08000d1e:    e7b4        ..      B        0x8000c8a ; dc_step + 206
        0x08000d20:    6868        hh      LDR      r0,[r5,#4]
        0x08000d22:    2805        .(      CMP      r0,#5
        0x08000d24:    d1b1        ..      BNE      0x8000c8a ; dc_step + 206
        0x08000d26:    4638        8F      MOV      r0,r7
        0x08000d28:    f7fffd44    ..D.    BL       dc_gripped ; 0x80007b4
        0x08000d2c:    2800        .(      CMP      r0,#0
        0x08000d2e:    d0a3        ..      BEQ      0x8000c78 ; dc_step + 188
        0x08000d30:    4638        8F      MOV      r0,r7
        0x08000d32:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000d36:    f7ffbd6b    ..k.    B.W      dc_motion ; 0x8000810
    $d
        0x08000d3a:    0000        ..      DCW    0
        0x08000d3c:    200000d0    ...     DCD    536871120
    $t
    i.dc_still
    dc_still
        0x08000d40:    4804        .H      LDR      r0,[pc,#16] ; [0x8000d54] = 0x200000d0
        0x08000d42:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000d44:    291e        .)      CMP      r1,#0x1e
        0x08000d46:    db01        ..      BLT      0x8000d4c ; dc_still + 12
        0x08000d48:    6980        .i      LDR      r0,[r0,#0x18]
        0x08000d4a:    b108        ..      CBZ      r0,0x8000d50 ; dc_still + 16
        0x08000d4c:    2000        .       MOVS     r0,#0
        0x08000d4e:    4770        pG      BX       lr
        0x08000d50:    2001        .       MOVS     r0,#1
        0x08000d52:    4770        pG      BX       lr
    $d
        0x08000d54:    200000d0    ...     DCD    536871120
    $t
    i.debounce
    debounce
        0x08000d58:    b510        ..      PUSH     {r4,lr}
        0x08000d5a:    6814        .h      LDR      r4,[r2,#0]
        0x08000d5c:    4284        .B      CMP      r4,r0
        0x08000d5e:    d003        ..      BEQ      0x8000d68 ; debounce + 16
        0x08000d60:    6010        .`      STR      r0,[r2,#0]
        0x08000d62:    2001        .       MOVS     r0,#1
        0x08000d64:    6018        .`      STR      r0,[r3,#0]
        0x08000d66:    e007        ..      B        0x8000d78 ; debounce + 32
        0x08000d68:    681a        .h      LDR      r2,[r3,#0]
        0x08000d6a:    2a0c        .*      CMP      r2,#0xc
        0x08000d6c:    d204        ..      BCS      0x8000d78 ; debounce + 32
        0x08000d6e:    1c52        R.      ADDS     r2,r2,#1
        0x08000d70:    601a        .`      STR      r2,[r3,#0]
        0x08000d72:    2a0c        .*      CMP      r2,#0xc
        0x08000d74:    d100        ..      BNE      0x8000d78 ; debounce + 32
        0x08000d76:    6008        .`      STR      r0,[r1,#0]
        0x08000d78:    6808        .h      LDR      r0,[r1,#0]
        0x08000d7a:    bd10        ..      POP      {r4,pc}
    i.encoder
    encoder
        0x08000d7c:    490d        .I      LDR      r1,[pc,#52] ; [0x8000db4] = 0x40013c14
        0x08000d7e:    f44f7040    O.@p    MOV      r0,#0x300
        0x08000d82:    6008        .`      STR      r0,[r1,#0]
        0x08000d84:    4a0c        .J      LDR      r2,[pc,#48] ; [0x8000db8] = 0x20000000
        0x08000d86:    6dd0        .m      LDR      r0,[r2,#0x5c]
        0x08000d88:    2800        .(      CMP      r0,#0
        0x08000d8a:    d012        ..      BEQ      0x8000db2 ; encoder + 54
        0x08000d8c:    480b        .H      LDR      r0,[pc,#44] ; [0x8000dbc] = 0x40020000
        0x08000d8e:    6900        .i      LDR      r0,[r0,#0x10]
        0x08000d90:    6bd1        .k      LDR      r1,[r2,#0x3c]
        0x08000d92:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x08000d96:    ea810300    ....    EOR      r3,r1,r0
        0x08000d9a:    2b03        .+      CMP      r3,#3
        0x08000d9c:    d101        ..      BNE      0x8000da2 ; encoder + 38
        0x08000d9e:    2301        .#      MOVS     r3,#1
        0x08000da0:    6413        .d      STR      r3,[r2,#0x40]
        0x08000da2:    4b07        .K      LDR      r3,[pc,#28] ; [0x8000dc0] = 0x80014d4
        0x08000da4:    eb000181    ....    ADD      r1,r0,r1,LSL #2
        0x08000da8:    5659        YV      LDRSB    r1,[r3,r1]
        0x08000daa:    6b93        .k      LDR      r3,[r2,#0x38]
        0x08000dac:    4419        .D      ADD      r1,r1,r3
        0x08000dae:    6391        .c      STR      r1,[r2,#0x38]
        0x08000db0:    63d0        .c      STR      r0,[r2,#0x3c]
        0x08000db2:    4770        pG      BX       lr
    $d
        0x08000db4:    40013c14    .<.@    DCD    1073822740
        0x08000db8:    20000000    ...     DCD    536870912
        0x08000dbc:    40020000    ...@    DCD    1073872896
        0x08000dc0:    080014d4    ....    DCD    134223060
    $t
    i.host_irq
    host_irq
        0x08000dc4:    b570        p.      PUSH     {r4-r6,lr}
        0x08000dc6:    4818        .H      LDR      r0,[pc,#96] ; [0x8000e28] = 0x40004400
        0x08000dc8:    6800        .h      LDR      r0,[r0,#0]
        0x08000dca:    4c18        .L      LDR      r4,[pc,#96] ; [0x8000e2c] = 0x40004404
        0x08000dcc:    4a18        .J      LDR      r2,[pc,#96] ; [0x8000e30] = 0x20000000
        0x08000dce:    f0100f2f    ../.    TST      r0,#0x2f
        0x08000dd2:    d012        ..      BEQ      0x8000dfa ; host_irq + 54
        0x08000dd4:    6823        #h      LDR      r3,[r4,#0]
        0x08000dd6:    6d11        .m      LDR      r1,[r2,#0x50]
        0x08000dd8:    1c49        I.      ADDS     r1,r1,#1
        0x08000dda:    f001017f    ....    AND      r1,r1,#0x7f
        0x08000dde:    0705        ..      LSLS     r5,r0,#28
        0x08000de0:    d102        ..      BNE      0x8000de8 ; host_irq + 36
        0x08000de2:    6cd5        .l      LDR      r5,[r2,#0x4c]
        0x08000de4:    42a9        .B      CMP      r1,r5
        0x08000de6:    d102        ..      BNE      0x8000dee ; host_irq + 42
        0x08000de8:    2101        .!      MOVS     r1,#1
        0x08000dea:    6551        Qe      STR      r1,[r2,#0x54]
        0x08000dec:    e005        ..      B        0x8000dfa ; host_irq + 54
        0x08000dee:    0685        ..      LSLS     r5,r0,#26
        0x08000df0:    d503        ..      BPL      0x8000dfa ; host_irq + 54
        0x08000df2:    4d10        .M      LDR      r5,[pc,#64] ; [0x8000e34] = 0x20000204
        0x08000df4:    6d16        .m      LDR      r6,[r2,#0x50]
        0x08000df6:    55ab        .U      STRB     r3,[r5,r6]
        0x08000df8:    6511        .e      STR      r1,[r2,#0x50]
        0x08000dfa:    0600        ..      LSLS     r0,r0,#24
        0x08000dfc:    d50b        ..      BPL      0x8000e16 ; host_irq + 82
        0x08000dfe:    6e10        .n      LDR      r0,[r2,#0x60]
        0x08000e00:    6e51        Qn      LDR      r1,[r2,#0x64]
        0x08000e02:    4288        .B      CMP      r0,r1
        0x08000e04:    d008        ..      BEQ      0x8000e18 ; host_irq + 84
        0x08000e06:    480c        .H      LDR      r0,[pc,#48] ; [0x8000e38] = 0x20000310
        0x08000e08:    6e11        .n      LDR      r1,[r2,#0x60]
        0x08000e0a:    5c40        @\      LDRB     r0,[r0,r1]
        0x08000e0c:    6020         `      STR      r0,[r4,#0]
        0x08000e0e:    6e10        .n      LDR      r0,[r2,#0x60]
        0x08000e10:    1c40        @.      ADDS     r0,r0,#1
        0x08000e12:    b2c0        ..      UXTB     r0,r0
        0x08000e14:    6610        .f      STR      r0,[r2,#0x60]
        0x08000e16:    bd70        p.      POP      {r4-r6,pc}
        0x08000e18:    4804        .H      LDR      r0,[pc,#16] ; [0x8000e2c] = 0x40004404
        0x08000e1a:    3008        .0      ADDS     r0,r0,#8
        0x08000e1c:    6801        .h      LDR      r1,[r0,#0]
        0x08000e1e:    f0210180    !...    BIC      r1,r1,#0x80
        0x08000e22:    6001        .`      STR      r1,[r0,#0]
        0x08000e24:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x08000e26:    0000        ..      DCW    0
        0x08000e28:    40004400    .D.@    DCD    1073759232
        0x08000e2c:    40004404    .D.@    DCD    1073759236
        0x08000e30:    20000000    ...     DCD    536870912
        0x08000e34:    20000204    ...     DCD    536871428
        0x08000e38:    20000310    ...     DCD    536871696
    $t
    i.init_control
    init_control
        0x08000e3c:    4a06        .J      LDR      r2,[pc,#24] ; [0x8000e58] = 0x200000d0
        0x08000e3e:    2100        .!      MOVS     r1,#0
        0x08000e40:    460b        .F      MOV      r3,r1
        0x08000e42:    5453        ST      STRB     r3,[r2,r1]
        0x08000e44:    1c49        I.      ADDS     r1,r1,#1
        0x08000e46:    29b4        .)      CMP      r1,#0xb4
        0x08000e48:    d3fb        ..      BCC      0x8000e42 ; init_control + 6
        0x08000e4a:    4903        .I      LDR      r1,[pc,#12] ; [0x8000e58] = 0x200000d0
        0x08000e4c:    2208        ."      MOVS     r2,#8
        0x08000e4e:    6008        .`      STR      r0,[r1,#0]
        0x08000e50:    658a        .e      STR      r2,[r1,#0x58]
        0x08000e52:    6788        .g      STR      r0,[r1,#0x78]
        0x08000e54:    4770        pG      BX       lr
    $d
        0x08000e56:    0000        ..      DCW    0
        0x08000e58:    200000d0    ...     DCD    536871120
    $t
    i.line
    line
        0x08000e5c:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08000e5e:    4923        #I      LDR      r1,[pc,#140] ; [0x8000eec] = 0x20000000
        0x08000e60:    6d4b        Km      LDR      r3,[r1,#0x54]
        0x08000e62:    2200        ."      MOVS     r2,#0
        0x08000e64:    2501        .%      MOVS     r5,#1
        0x08000e66:    b93b        ;.      CBNZ     r3,0x8000e78 ; line + 28
        0x08000e68:    688b        .h      LDR      r3,[r1,#8]
        0x08000e6a:    b13b        ;.      CBZ      r3,0x8000e7c ; line + 32
        0x08000e6c:    690b        .i      LDR      r3,[r1,#0x10]
        0x08000e6e:    f2427410    B..t    MOV      r4,#0x2710
        0x08000e72:    1ac3        ..      SUBS     r3,r0,r3
        0x08000e74:    42a3        .B      CMP      r3,r4
        0x08000e76:    d901        ..      BLS      0x8000e7c ; line + 32
        0x08000e78:    60cd        .`      STR      r5,[r1,#0xc]
        0x08000e7a:    654a        Je      STR      r2,[r1,#0x54]
        0x08000e7c:    4b1c        .K      LDR      r3,[pc,#112] ; [0x8000ef0] = 0x20000074
        0x08000e7e:    6ccc        .l      LDR      r4,[r1,#0x4c]
        0x08000e80:    6d0e        .m      LDR      r6,[r1,#0x50]
        0x08000e82:    42b4        .B      CMP      r4,r6
        0x08000e84:    d030        0.      BEQ      0x8000ee8 ; line + 140
        0x08000e86:    4c1b        .L      LDR      r4,[pc,#108] ; [0x8000ef4] = 0x20000204
        0x08000e88:    6cce        .l      LDR      r6,[r1,#0x4c]
        0x08000e8a:    5da4        .]      LDRB     r4,[r4,r6]
        0x08000e8c:    6cce        .l      LDR      r6,[r1,#0x4c]
        0x08000e8e:    1c76        v.      ADDS     r6,r6,#1
        0x08000e90:    f006067f    ....    AND      r6,r6,#0x7f
        0x08000e94:    64ce        .d      STR      r6,[r1,#0x4c]
        0x08000e96:    6108        .a      STR      r0,[r1,#0x10]
        0x08000e98:    2c0d        .,      CMP      r4,#0xd
        0x08000e9a:    d00b        ..      BEQ      0x8000eb4 ; line + 88
        0x08000e9c:    2c0a        .,      CMP      r4,#0xa
        0x08000e9e:    d009        ..      BEQ      0x8000eb4 ; line + 88
        0x08000ea0:    f1a40620    .. .    SUB      r6,r4,#0x20
        0x08000ea4:    4637        7F      MOV      r7,r6
        0x08000ea6:    2e5f        _.      CMP      r6,#0x5f
        0x08000ea8:    d202        ..      BCS      0x8000eb0 ; line + 84
        0x08000eaa:    688e        .h      LDR      r6,[r1,#8]
        0x08000eac:    2e47        G.      CMP      r6,#0x47
        0x08000eae:    d311        ..      BCC      0x8000ed4 ; line + 120
        0x08000eb0:    60cd        .`      STR      r5,[r1,#0xc]
        0x08000eb2:    e7e4        ..      B        0x8000e7e ; line + 34
        0x08000eb4:    688c        .h      LDR      r4,[r1,#8]
        0x08000eb6:    551a        .U      STRB     r2,[r3,r4]
        0x08000eb8:    608a        .`      STR      r2,[r1,#8]
        0x08000eba:    68cc        .h      LDR      r4,[r1,#0xc]
        0x08000ebc:    b944        D.      CBNZ     r4,0x8000ed0 ; line + 116
        0x08000ebe:    781c        .x      LDRB     r4,[r3,#0]
        0x08000ec0:    b134        4.      CBZ      r4,0x8000ed0 ; line + 116
        0x08000ec2:    6e88        .n      LDR      r0,[r1,#0x68]
        0x08000ec4:    1c40        @.      ADDS     r0,r0,#1
        0x08000ec6:    6688        .f      STR      r0,[r1,#0x68]
        0x08000ec8:    b2e0        ..      UXTB     r0,r4
        0x08000eca:    66c8        .f      STR      r0,[r1,#0x6c]
        0x08000ecc:    4808        .H      LDR      r0,[pc,#32] ; [0x8000ef0] = 0x20000074
        0x08000ece:    bdf0        ..      POP      {r4-r7,pc}
        0x08000ed0:    60ca        .`      STR      r2,[r1,#0xc]
        0x08000ed2:    e7d4        ..      B        0x8000e7e ; line + 34
        0x08000ed4:    f1a40c61    ..a.    SUB      r12,r4,#0x61
        0x08000ed8:    f1bc0f19    ....    CMP      r12,#0x19
        0x08000edc:    d800        ..      BHI      0x8000ee0 ; line + 132
        0x08000ede:    463c        <F      MOV      r4,r7
        0x08000ee0:    559c        .U      STRB     r4,[r3,r6]
        0x08000ee2:    1c76        v.      ADDS     r6,r6,#1
        0x08000ee4:    608e        .`      STR      r6,[r1,#8]
        0x08000ee6:    e7ca        ..      B        0x8000e7e ; line + 34
        0x08000ee8:    2000        .       MOVS     r0,#0
        0x08000eea:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x08000eec:    20000000    ...     DCD    536870912
        0x08000ef0:    20000074    t..     DCD    536871028
        0x08000ef4:    20000204    ...     DCD    536871428
    $t
    i.link_irq
    link_irq
        0x08000ef8:    b570        p.      PUSH     {r4-r6,lr}
        0x08000efa:    4b14        .K      LDR      r3,[pc,#80] ; [0x8000f4c] = 0x40011000
        0x08000efc:    6818        .h      LDR      r0,[r3,#0]
        0x08000efe:    4a14        .J      LDR      r2,[pc,#80] ; [0x8000f50] = 0x20000000
        0x08000f00:    f0100f2f    ../.    TST      r0,#0x2f
        0x08000f04:    d00d        ..      BEQ      0x8000f22 ; link_irq + 42
        0x08000f06:    685c        \h      LDR      r4,[r3,#4]
        0x08000f08:    6c91        .l      LDR      r1,[r2,#0x48]
        0x08000f0a:    1c49        I.      ADDS     r1,r1,#1
        0x08000f0c:    f001017f    ....    AND      r1,r1,#0x7f
        0x08000f10:    0705        ..      LSLS     r5,r0,#28
        0x08000f12:    d106        ..      BNE      0x8000f22 ; link_irq + 42
        0x08000f14:    6c55        Ul      LDR      r5,[r2,#0x44]
        0x08000f16:    42a9        .B      CMP      r1,r5
        0x08000f18:    d003        ..      BEQ      0x8000f22 ; link_irq + 42
        0x08000f1a:    4d0e        .M      LDR      r5,[pc,#56] ; [0x8000f54] = 0x20000184
        0x08000f1c:    6c96        .l      LDR      r6,[r2,#0x48]
        0x08000f1e:    55ac        .U      STRB     r4,[r5,r6]
        0x08000f20:    6491        .d      STR      r1,[r2,#0x48]
        0x08000f22:    0600        ..      LSLS     r0,r0,#24
        0x08000f24:    d510        ..      BPL      0x8000f48 ; link_irq + 80
        0x08000f26:    6850        Ph      LDR      r0,[r2,#4]
        0x08000f28:    2814        .(      CMP      r0,#0x14
        0x08000f2a:    d20d        ..      BCS      0x8000f48 ; link_irq + 80
        0x08000f2c:    6850        Ph      LDR      r0,[r2,#4]
        0x08000f2e:    490a        .I      LDR      r1,[pc,#40] ; [0x8000f58] = 0x20000284
        0x08000f30:    4401        .D      ADD      r1,r1,r0
        0x08000f32:    1c40        @.      ADDS     r0,r0,#1
        0x08000f34:    6050        P`      STR      r0,[r2,#4]
        0x08000f36:    7808        .x      LDRB     r0,[r1,#0]
        0x08000f38:    6058        X`      STR      r0,[r3,#4]
        0x08000f3a:    6850        Ph      LDR      r0,[r2,#4]
        0x08000f3c:    2814        .(      CMP      r0,#0x14
        0x08000f3e:    d103        ..      BNE      0x8000f48 ; link_irq + 80
        0x08000f40:    68d8        .h      LDR      r0,[r3,#0xc]
        0x08000f42:    f0200080     ...    BIC      r0,r0,#0x80
        0x08000f46:    60d8        .`      STR      r0,[r3,#0xc]
        0x08000f48:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x08000f4a:    0000        ..      DCW    0
        0x08000f4c:    40011000    ...@    DCD    1073811456
        0x08000f50:    20000000    ...     DCD    536870912
        0x08000f54:    20000184    ...     DCD    536871300
        0x08000f58:    20000284    ...     DCD    536871556
    $t
    i.main
    main
        0x08000f5c:    f000f866    ..f.    BL       node_init ; 0x800102c
        0x08000f60:    f000f804    ....    BL       node_banner ; 0x8000f6c
        0x08000f64:    f000f830    ..0.    BL       node_foreground ; 0x8000fc8
        0x08000f68:    e7fc        ..      B        0x8000f64 ; main + 8
        0x08000f6a:    0000        ..      MOVS     r0,r0
    i.node_banner
    node_banner
        0x08000f6c:    a001        ..      ADR      r0,{pc}+8 ; 0x8000f74
        0x08000f6e:    f000b80b    ....    B.W      node_console ; 0x8000f88
    $d
        0x08000f72:    0000        ..      DCW    0
        0x08000f74:    56414c53    SLAV    DCD    1447119955
        0x08000f78:    45522045    E RE    DCD    1163010117
        0x08000f7c:    20594441    ADY     DCD    542721089
        0x08000f80:    54524155    UART    DCD    1414676821
        0x08000f84:    00000a0d    ....    DCD    2573
    $t
    i.node_console
    node_console
        0x08000f88:    b510        ..      PUSH     {r4,lr}
        0x08000f8a:    4c0c        .L      LDR      r4,[pc,#48] ; [0x8000fbc] = 0x20000000
        0x08000f8c:    6e61        an      LDR      r1,[r4,#0x64]
        0x08000f8e:    4b0c        .K      LDR      r3,[pc,#48] ; [0x8000fc0] = 0x20000310
        0x08000f90:    e008        ..      B        0x8000fa4 ; node_console + 28
        0x08000f92:    545a        ZT      STRB     r2,[r3,r1]
        0x08000f94:    1c49        I.      ADDS     r1,r1,#1
        0x08000f96:    6e22        "n      LDR      r2,[r4,#0x60]
        0x08000f98:    b2c9        ..      UXTB     r1,r1
        0x08000f9a:    1c40        @.      ADDS     r0,r0,#1
        0x08000f9c:    4291        .B      CMP      r1,r2
        0x08000f9e:    d101        ..      BNE      0x8000fa4 ; node_console + 28
        0x08000fa0:    2000        .       MOVS     r0,#0
        0x08000fa2:    bd10        ..      POP      {r4,pc}
        0x08000fa4:    7802        .x      LDRB     r2,[r0,#0]
        0x08000fa6:    2a00        .*      CMP      r2,#0
        0x08000fa8:    d1f3        ..      BNE      0x8000f92 ; node_console + 10
        0x08000faa:    6661        af      STR      r1,[r4,#0x64]
        0x08000fac:    4805        .H      LDR      r0,[pc,#20] ; [0x8000fc4] = 0x4000440c
        0x08000fae:    6801        .h      LDR      r1,[r0,#0]
        0x08000fb0:    f0410180    A...    ORR      r1,r1,#0x80
        0x08000fb4:    6001        .`      STR      r1,[r0,#0]
        0x08000fb6:    2001        .       MOVS     r0,#1
        0x08000fb8:    bd10        ..      POP      {r4,pc}
    $d
        0x08000fba:    0000        ..      DCW    0
        0x08000fbc:    20000000    ...     DCD    536870912
        0x08000fc0:    20000310    ...     DCD    536871696
        0x08000fc4:    4000440c    .D.@    DCD    1073759244
    $t
    i.node_foreground
    node_foreground
        0x08000fc8:    b53f        ?.      PUSH     {r0-r5,lr}
        0x08000fca:    4c0e        .L      LDR      r4,[pc,#56] ; [0x8001004] = 0x20000000
        0x08000fcc:    6b60        `k      LDR      r0,[r4,#0x34]
        0x08000fce:    b9b8        ..      CBNZ     r0,0x8001000 ; node_foreground + 56
        0x08000fd0:    6f20         o      LDR      r0,[r4,#0x70]
        0x08000fd2:    b1a8        ..      CBZ      r0,0x8001000 ; node_foreground + 56
        0x08000fd4:    a00c        ..      ADR      r0,{pc}+0x34 ; 0x8001008
        0x08000fd6:    c80f        ..      LDM      r0,{r0-r3}
        0x08000fd8:    e88d000f    ....    STM      sp,{r0-r3}
        0x08000fdc:    6f21        !o      LDR      r1,[r4,#0x70]
        0x08000fde:    2000        .       MOVS     r0,#0
        0x08000fe0:    466a        jF      MOV      r2,sp
        0x08000fe2:    f001030f    ....    AND      r3,r1,#0xf
        0x08000fe6:    a50c        ..      ADR      r5,{pc}+0x32 ; 0x8001018
        0x08000fe8:    0909        ..      LSRS     r1,r1,#4
        0x08000fea:    5ceb        .\      LDRB     r3,[r5,r3]
        0x08000fec:    f1c0050b    ....    RSB      r5,r0,#0xb
        0x08000ff0:    1c40        @.      ADDS     r0,r0,#1
        0x08000ff2:    5553        SU      STRB     r3,[r2,r5]
        0x08000ff4:    2808        .(      CMP      r0,#8
        0x08000ff6:    d3f4        ..      BCC      0x8000fe2 ; node_foreground + 26
        0x08000ff8:    4610        .F      MOV      r0,r2
        0x08000ffa:    f7ffffc5    ....    BL       node_console ; 0x8000f88
        0x08000ffe:    6360        `c      STR      r0,[r4,#0x34]
        0x08001000:    bf30        0.      WFI      
        0x08001002:    bd3f        ?.      POP      {r0-r5,pc}
    $d
        0x08001004:    20000000    ...     DCD    536870912
        0x08001008:    20435040    @PC     DCD    541282368
        0x0800100c:    30303030    0000    DCD    808464432
        0x08001010:    30303030    0000    DCD    808464432
        0x08001014:    00000a0d    ....    DCD    2573
        0x08001018:    33323130    0123    DCD    858927408
        0x0800101c:    37363534    4567    DCD    926299444
        0x08001020:    42413938    89AB    DCD    1111570744
        0x08001024:    46454443    CDEF    DCD    1178944579
        0x08001028:    00000000    ....    DCD    0
    $t
    i.node_init
    node_init
        0x0800102c:    b5f0        ..      PUSH     {r4-r7,lr}
        0x0800102e:    4837        7H      LDR      r0,[pc,#220] ; [0x800110c] = 0x40023830
        0x08001030:    6801        .h      LDR      r1,[r0,#0]
        0x08001032:    f0410103    A...    ORR      r1,r1,#3
        0x08001036:    6001        .`      STR      r1,[r0,#0]
        0x08001038:    4834        4H      LDR      r0,[pc,#208] ; [0x800110c] = 0x40023830
        0x0800103a:    3010        .0      ADDS     r0,r0,#0x10
        0x0800103c:    6801        .h      LDR      r1,[r0,#0]
        0x0800103e:    f0411102    A...    ORR      r1,r1,#0x20002
        0x08001042:    6001        .`      STR      r1,[r0,#0]
        0x08001044:    1d00        ..      ADDS     r0,r0,#4
        0x08001046:    6801        .h      LDR      r1,[r0,#0]
        0x08001048:    f2440210    D...    MOV      r2,#0x4010
        0x0800104c:    4311        .C      ORRS     r1,r1,r2
        0x0800104e:    6001        .`      STR      r1,[r0,#0]
        0x08001050:    6800        .h      LDR      r0,[r0,#0]
        0x08001052:    4930        0I      LDR      r1,[pc,#192] ; [0x8001114] = 0x40020000
        0x08001054:    482e        .H      LDR      r0,[pc,#184] ; [0x8001110] = 0x2007700
        0x08001056:    6208        .b      STR      r0,[r1,#0x20]
        0x08001058:    4a2f        /J      LDR      r2,[pc,#188] ; [0x8001118] = 0x40020420
        0x0800105a:    0400        ..      LSLS     r0,r0,#16
        0x0800105c:    6010        .`      STR      r0,[r2,#0]
        0x0800105e:    2500        .%      MOVS     r5,#0
        0x08001060:    60cd        .`      STR      r5,[r1,#0xc]
        0x08001062:    482d        -H      LDR      r0,[pc,#180] ; [0x8001118] = 0x40020420
        0x08001064:    3814        .8      SUBS     r0,r0,#0x14
        0x08001066:    6005        .`      STR      r5,[r0,#0]
        0x08001068:    482c        ,H      LDR      r0,[pc,#176] ; [0x800111c] = 0x400020a1
        0x0800106a:    6008        .`      STR      r0,[r1,#0]
        0x0800106c:    4a2a        *J      LDR      r2,[pc,#168] ; [0x8001118] = 0x40020420
        0x0800106e:    482c        ,H      LDR      r0,[pc,#176] ; [0x8001120] = 0x14a005
        0x08001070:    3a20         :      SUBS     r2,r2,#0x20
        0x08001072:    6010        .`      STR      r0,[r2,#0]
        0x08001074:    4a2b        +J      LDR      r2,[pc,#172] ; [0x8001124] = 0x40000428
        0x08001076:    200f        .       MOVS     r0,#0xf
        0x08001078:    6010        .`      STR      r0,[r2,#0]
        0x0800107a:    1d12        ..      ADDS     r2,r2,#4
        0x0800107c:    f24030e7    @..0    MOV      r0,#0x3e7
        0x08001080:    6010        .`      STR      r0,[r2,#0]
        0x08001082:    4a28        (J      LDR      r2,[pc,#160] ; [0x8001124] = 0x40000428
        0x08001084:    1c40        @.      ADDS     r0,r0,#1
        0x08001086:    320c        .2      ADDS     r2,r2,#0xc
        0x08001088:    6010        .`      STR      r0,[r2,#0]
        0x0800108a:    4a26        &J      LDR      r2,[pc,#152] ; [0x8001124] = 0x40000428
        0x0800108c:    2068        h       MOVS     r0,#0x68
        0x0800108e:    3a10        .:      SUBS     r2,r2,#0x10
        0x08001090:    6010        .`      STR      r0,[r2,#0]
        0x08001092:    2601        .&      MOVS     r6,#1
        0x08001094:    1f10        ..      SUBS     r0,r2,#4
        0x08001096:    6006        .`      STR      r6,[r0,#0]
        0x08001098:    4822        "H      LDR      r0,[pc,#136] ; [0x8001124] = 0x40000428
        0x0800109a:    3808        .8      SUBS     r0,r0,#8
        0x0800109c:    6006        .`      STR      r6,[r0,#0]
        0x0800109e:    4a21        !J      LDR      r2,[pc,#132] ; [0x8001124] = 0x40000428
        0x080010a0:    2081        .       MOVS     r0,#0x81
        0x080010a2:    3a28        (:      SUBS     r2,r2,#0x28
        0x080010a4:    6010        .`      STR      r0,[r2,#0]
        0x080010a6:    4a20         J      LDR      r2,[pc,#128] ; [0x8001128] = 0x40011000
        0x080010a8:    208b        .       MOVS     r0,#0x8b
        0x080010aa:    6090        .`      STR      r0,[r2,#8]
        0x080010ac:    4b1f        .K      LDR      r3,[pc,#124] ; [0x800112c] = 0x40004408
        0x080010ae:    f2406083    @..`    MOV      r0,#0x683
        0x080010b2:    6018        .`      STR      r0,[r3,#0]
        0x080010b4:    1d1b        ..      ADDS     r3,r3,#4
        0x080010b6:    f242002c    B.,.    MOV      r0,#0x202c
        0x080010ba:    6018        .`      STR      r0,[r3,#0]
        0x080010bc:    60d0        .`      STR      r0,[r2,#0xc]
        0x080010be:    6908        .i      LDR      r0,[r1,#0x10]
        0x080010c0:    4f1b        .O      LDR      r7,[pc,#108] ; [0x8001130] = 0x20000000
        0x080010c2:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x080010c6:    491b        .I      LDR      r1,[pc,#108] ; [0x8001134] = 0x40013c0c
        0x080010c8:    63f8        .c      STR      r0,[r7,#0x3c]
        0x080010ca:    f44f7040    O.@p    MOV      r0,#0x300
        0x080010ce:    6008        .`      STR      r0,[r1,#0]
        0x080010d0:    1f09        ..      SUBS     r1,r1,#4
        0x080010d2:    6008        .`      STR      r0,[r1,#0]
        0x080010d4:    4917        .I      LDR      r1,[pc,#92] ; [0x8001134] = 0x40013c0c
        0x080010d6:    3108        .1      ADDS     r1,r1,#8
        0x080010d8:    6008        .`      STR      r0,[r1,#0]
        0x080010da:    4916        .I      LDR      r1,[pc,#88] ; [0x8001134] = 0x40013c0c
        0x080010dc:    390c        .9      SUBS     r1,r1,#0xc
        0x080010de:    6008        .`      STR      r0,[r1,#0]
        0x080010e0:    f04f24e0    O..$    MOV      r4,#0xe000e000
        0x080010e4:    05f0        ..      LSLS     r0,r6,#23
        0x080010e6:    f8c40100    ....    STR      r0,[r4,#0x100]
        0x080010ea:    2060        `       MOVS     r0,#0x60
        0x080010ec:    f8c40104    ....    STR      r0,[r4,#0x104]
        0x080010f0:    2000        .       MOVS     r0,#0
        0x080010f2:    f7fffea3    ....    BL       init_control ; 0x8000e3c
        0x080010f6:    65fe        .e      STR      r6,[r7,#0x5c]
        0x080010f8:    490f        .I      LDR      r1,[pc,#60] ; [0x8001138] = 0xe000ed20
        0x080010fa:    04a0        ..      LSLS     r0,r4,#18
        0x080010fc:    6008        .`      STR      r0,[r1,#0]
        0x080010fe:    f643607f    C..`    MOV      r0,#0x3e7f
        0x08001102:    6160        `a      STR      r0,[r4,#0x14]
        0x08001104:    61a5        .a      STR      r5,[r4,#0x18]
        0x08001106:    2007        .       MOVS     r0,#7
        0x08001108:    6120         a      STR      r0,[r4,#0x10]
        0x0800110a:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x0800110c:    40023830    08.@    DCD    1073887280
        0x08001110:    02007700    .w..    DCD    33584896
        0x08001114:    40020000    ...@    DCD    1073872896
        0x08001118:    40020420     ..@    DCD    1073873952
        0x0800111c:    400020a1    . .@    DCD    1073750177
        0x08001120:    0014a005    ....    DCD    1351685
        0x08001124:    40000428    (..@    DCD    1073742888
        0x08001128:    40011000    ...@    DCD    1073811456
        0x0800112c:    40004408    .D.@    DCD    1073759240
        0x08001130:    20000000    ...     DCD    536870912
        0x08001134:    40013c0c    .<.@    DCD    1073822732
        0x08001138:    e000ed20     ...    DCD    3758157088
    $t
    i.put
    put
        0x0800113c:    4a02        .J      LDR      r2,[pc,#8] ; [0x8001148] = 0x20000284
        0x0800113e:    5411        .T      STRB     r1,[r2,r0]
        0x08001140:    4410        .D      ADD      r0,r0,r2
        0x08001142:    0a09        ..      LSRS     r1,r1,#8
        0x08001144:    7041        Ap      STRB     r1,[r0,#1]
        0x08001146:    4770        pG      BX       lr
    $d
        0x08001148:    20000284    ...     DCD    536871556
    $t
    i.receive
    receive
        0x0800114c:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08001150:    4c41        AL      LDR      r4,[pc,#260] ; [0x8001258] = 0x200002bc
        0x08001152:    2700        .'      MOVS     r7,#0
        0x08001154:    f1a40624    ..$.    SUB      r6,r4,#0x24
        0x08001158:    f64e2260    N.`"    MOV      r2,#0xea60
        0x0800115c:    6237        7b      STR      r7,[r6,#0x20]
        0x0800115e:    69f0        .i      LDR      r0,[r6,#0x1c]
        0x08001160:    493e        >I      LDR      r1,[pc,#248] ; [0x800125c] = 0x20000000
        0x08001162:    f5a47500    ...u    SUB      r5,r4,#0x200
        0x08001166:    4290        .B      CMP      r0,r2
        0x08001168:    da01        ..      BGE      0x800116e ; receive + 34
        0x0800116a:    1c40        @.      ADDS     r0,r0,#1
        0x0800116c:    61f0        .a      STR      r0,[r6,#0x1c]
        0x0800116e:    4688        .F      MOV      r8,r1
        0x08001170:    46c4        .F      MOV      r12,r8
        0x08001172:    f8d80044    ..D.    LDR      r0,[r8,#0x44]
        0x08001176:    f8d81048    ..H.    LDR      r1,[r8,#0x48]
        0x0800117a:    4288        .B      CMP      r0,r1
        0x0800117c:    d069        i.      BEQ      0x8001252 ; receive + 262
        0x0800117e:    4838        8H      LDR      r0,[pc,#224] ; [0x8001260] = 0x20000184
        0x08001180:    f8dc1044    ..D.    LDR      r1,[r12,#0x44]
        0x08001184:    5c41        A\      LDRB     r1,[r0,r1]
        0x08001186:    f8dc0044    ..D.    LDR      r0,[r12,#0x44]
        0x0800118a:    1c40        @.      ADDS     r0,r0,#1
        0x0800118c:    f000007f    ....    AND      r0,r0,#0x7f
        0x08001190:    f8cc0044    ..D.    STR      r0,[r12,#0x44]
        0x08001194:    f8dc0014    ....    LDR      r0,[r12,#0x14]
        0x08001198:    b110        ..      CBZ      r0,0x80011a0 ; receive + 84
        0x0800119a:    2801        .(      CMP      r0,#1
        0x0800119c:    d003        ..      BEQ      0x80011a6 ; receive + 90
        0x0800119e:    e00c        ..      B        0x80011ba ; receive + 110
        0x080011a0:    29a5        .)      CMP      r1,#0xa5
        0x080011a2:    d1e5        ..      BNE      0x8001170 ; receive + 36
        0x080011a4:    e009        ..      B        0x80011ba ; receive + 110
        0x080011a6:    295a        Z)      CMP      r1,#0x5a
        0x080011a8:    d007        ..      BEQ      0x80011ba ; receive + 110
        0x080011aa:    29a5        .)      CMP      r1,#0xa5
        0x080011ac:    d003        ..      BEQ      0x80011b6 ; receive + 106
        0x080011ae:    2000        .       MOVS     r0,#0
        0x080011b0:    f8c80014    ....    STR      r0,[r8,#0x14]
        0x080011b4:    e7dc        ..      B        0x8001170 ; receive + 36
        0x080011b6:    2001        .       MOVS     r0,#1
        0x080011b8:    e7fa        ..      B        0x80011b0 ; receive + 100
        0x080011ba:    5429        )T      STRB     r1,[r5,r0]
        0x080011bc:    1c40        @.      ADDS     r0,r0,#1
        0x080011be:    f8cc0014    ....    STR      r0,[r12,#0x14]
        0x080011c2:    2814        .(      CMP      r0,#0x14
        0x080011c4:    d3d4        ..      BCC      0x8001170 ; receive + 36
        0x080011c6:    2200        ."      MOVS     r2,#0
        0x080011c8:    4610        .F      MOV      r0,r2
        0x080011ca:    f8cc7014    ...p    STR      r7,[r12,#0x14]
        0x080011ce:    5c2b        +\      LDRB     r3,[r5,r0]
        0x080011d0:    1c40        @.      ADDS     r0,r0,#1
        0x080011d2:    441a        .D      ADD      r2,r2,r3
        0x080011d4:    2812        .(      CMP      r0,#0x12
        0x080011d6:    d3fa        ..      BCC      0x80011ce ; receive + 130
        0x080011d8:    290a        .)      CMP      r1,#0xa
        0x080011da:    d1c9        ..      BNE      0x8001170 ; receive + 36
        0x080011dc:    78a8        .x      LDRB     r0,[r5,#2]
        0x080011de:    2801        .(      CMP      r0,#1
        0x080011e0:    d1c6        ..      BNE      0x8001170 ; receive + 36
        0x080011e2:    7ca9        .|      LDRB     r1,[r5,#0x12]
        0x080011e4:    b2d0        ..      UXTB     r0,r2
        0x080011e6:    4288        .B      CMP      r0,r1
        0x080011e8:    d1c2        ..      BNE      0x8001170 ; receive + 36
        0x080011ea:    f8dc0018    ....    LDR      r0,[r12,#0x18]
        0x080011ee:    b158        X.      CBZ      r0,0x8001208 ; receive + 188
        0x080011f0:    78e8        .x      LDRB     r0,[r5,#3]
        0x080011f2:    f89c1000    ....    LDRB     r1,[r12,#0]
        0x080011f6:    4288        .B      CMP      r0,r1
        0x080011f8:    d0ba        ..      BEQ      0x8001170 ; receive + 36
        0x080011fa:    69f2        .i      LDR      r2,[r6,#0x1c]
        0x080011fc:    2a1e        .*      CMP      r2,#0x1e
        0x080011fe:    da03        ..      BGE      0x8001208 ; receive + 188
        0x08001200:    1a40        @.      SUBS     r0,r0,r1
        0x08001202:    b2c0        ..      UXTB     r0,r0
        0x08001204:    287f        .(      CMP      r0,#0x7f
        0x08001206:    d8b3        ..      BHI      0x8001170 ; receive + 36
        0x08001208:    78e8        .x      LDRB     r0,[r5,#3]
        0x0800120a:    f88c0000    ....    STRB     r0,[r12,#0]
        0x0800120e:    2001        .       MOVS     r0,#1
        0x08001210:    f8cc0018    ....    STR      r0,[r12,#0x18]
        0x08001214:    e9c67007    ...p    STRD     r7,r0,[r6,#0x1c]
        0x08001218:    1d28        (.      ADDS     r0,r5,#4
        0x0800121a:    f000f949    ..I.    BL       word ; 0x80014b0
        0x0800121e:    6020         `      STR      r0,[r4,#0]
        0x08001220:    1da8        ..      ADDS     r0,r5,#6
        0x08001222:    f000f945    ..E.    BL       word ; 0x80014b0
        0x08001226:    6060        ``      STR      r0,[r4,#4]
        0x08001228:    480d        .H      LDR      r0,[pc,#52] ; [0x8001260] = 0x20000184
        0x0800122a:    38c0        .8      SUBS     r0,r0,#0xc0
        0x0800122c:    f000f940    ..@.    BL       word ; 0x80014b0
        0x08001230:    61a0        .a      STR      r0,[r4,#0x18]
        0x08001232:    480b        .H      LDR      r0,[pc,#44] ; [0x8001260] = 0x20000184
        0x08001234:    38be        .8      SUBS     r0,r0,#0xbe
        0x08001236:    f000f93b    ..;.    BL       word ; 0x80014b0
        0x0800123a:    61e0        .a      STR      r0,[r4,#0x1c]
        0x0800123c:    7b28        ({      LDRB     r0,[r5,#0xc]
        0x0800123e:    60a0        .`      STR      r0,[r4,#8]
        0x08001240:    7b68        h{      LDRB     r0,[r5,#0xd]
        0x08001242:    60e0        .`      STR      r0,[r4,#0xc]
        0x08001244:    7ba8        .{      LDRB     r0,[r5,#0xe]
        0x08001246:    6120         a      STR      r0,[r4,#0x10]
        0x08001248:    7be8        .{      LDRB     r0,[r5,#0xf]
        0x0800124a:    6160        `a      STR      r0,[r4,#0x14]
        0x0800124c:    7c28        (|      LDRB     r0,[r5,#0x10]
        0x0800124e:    6220         b      STR      r0,[r4,#0x20]
        0x08001250:    e78e        ..      B        0x8001170 ; receive + 36
        0x08001252:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08001256:    0000        ..      DCW    0
        0x08001258:    200002bc    ...     DCD    536871612
        0x0800125c:    20000000    ...     DCD    536870912
        0x08001260:    20000184    ...     DCD    536871300
    $t
    i.tick
    tick
        0x08001264:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x08001268:    4e5f        _N      LDR      r6,[pc,#380] ; [0x80013e8] = 0x20000000
        0x0800126a:    6df0        .m      LDR      r0,[r6,#0x5c]
        0x0800126c:    2800        .(      CMP      r0,#0
        0x0800126e:    d06f        o.      BEQ      0x8001350 ; tick + 236
        0x08001270:    6db0        .m      LDR      r0,[r6,#0x58]
        0x08001272:    07c0        ..      LSLS     r0,r0,#31
        0x08001274:    d002        ..      BEQ      0x800127c ; tick + 24
        0x08001276:    f44f3080    O..0    MOV      r0,#0x10000
        0x0800127a:    e000        ..      B        0x800127e ; tick + 26
        0x0800127c:    2001        .       MOVS     r0,#1
        0x0800127e:    495b        [I      LDR      r1,[pc,#364] ; [0x80013ec] = 0x40020000
        0x08001280:    6188        .a      STR      r0,[r1,#0x18]
        0x08001282:    6db0        .m      LDR      r0,[r6,#0x58]
        0x08001284:    b908        ..      CBNZ     r0,0x800128a ; tick + 38
        0x08001286:    4678        xF      MOV      r0,pc
        0x08001288:    6730        0g      STR      r0,[r6,#0x70]
        0x0800128a:    f8d19010    ....    LDR      r9,[r1,#0x10]
        0x0800128e:    468a        .F      MOV      r10,r1
        0x08001290:    4857        WH      LDR      r0,[pc,#348] ; [0x80013f0] = 0x40020410
        0x08001292:    6805        .h      LDR      r5,[r0,#0]
        0x08001294:    6db0        .m      LDR      r0,[r6,#0x58]
        0x08001296:    43ec        .C      MVNS     r4,r5
        0x08001298:    1c40        @.      ADDS     r0,r0,#1
        0x0800129a:    65b0        .e      STR      r0,[r6,#0x58]
        0x0800129c:    f7ffff56    ..V.    BL       receive ; 0x800114c
        0x080012a0:    4b51        QK      LDR      r3,[pc,#324] ; [0x80013e8] = 0x20000000
        0x080012a2:    f4047090    ...p    AND      r0,r4,#0x120
        0x080012a6:    3324        $3      ADDS     r3,r3,#0x24
        0x080012a8:    1f1a        ..      SUBS     r2,r3,#4
        0x080012aa:    1f11        ..      SUBS     r1,r2,#4
        0x080012ac:    f7fffd54    ..T.    BL       debounce ; 0x8000d58
        0x080012b0:    4f50        PO      LDR      r7,[pc,#320] ; [0x80013f4] = 0x20000298
        0x080012b2:    f04f0b00    O...    MOV      r11,#0
        0x080012b6:    4680        .F      MOV      r8,r0
        0x080012b8:    f8c7b000    ....    STR      r11,[r7,#0]
        0x080012bc:    6bb0        .k      LDR      r0,[r6,#0x38]
        0x080012be:    4b4a        JK      LDR      r3,[pc,#296] ; [0x80013e8] = 0x20000000
        0x080012c0:    6078        x`      STR      r0,[r7,#4]
        0x080012c2:    3330        03      ADDS     r3,r3,#0x30
        0x080012c4:    1f1a        ..      SUBS     r2,r3,#4
        0x080012c6:    1f11        ..      SUBS     r1,r2,#4
        0x080012c8:    f3c400c0    ....    UBFX     r0,r4,#3,#1
        0x080012cc:    f7fffd44    ..D.    BL       debounce ; 0x8000d58
        0x080012d0:    60b8        .`      STR      r0,[r7,#8]
        0x080012d2:    6c32        2l      LDR      r2,[r6,#0x40]
        0x080012d4:    f3c41100    ....    UBFX     r1,r4,#4,#1
        0x080012d8:    4311        .C      ORRS     r1,r1,r2
        0x080012da:    60f9        .`      STR      r1,[r7,#0xc]
        0x080012dc:    6db1        .m      LDR      r1,[r6,#0x58]
        0x080012de:    290c        .)      CMP      r1,#0xc
        0x080012e0:    d103        ..      BNE      0x80012ea ; tick + 134
        0x080012e2:    b110        ..      CBZ      r0,0x80012ea ; tick + 134
        0x080012e4:    2004        .       MOVS     r0,#4
        0x080012e6:    f7fffa79    ..y.    BL       dc_lock ; 0x80007dc
        0x080012ea:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x080012ee:    6138        8a      STR      r0,[r7,#0x10]
        0x080012f0:    f3c82000    ...     UBFX     r0,r8,#8,#1
        0x080012f4:    6178        xa      STR      r0,[r7,#0x14]
        0x080012f6:    f3c530c0    ...0    UBFX     r0,r5,#15,#1
        0x080012fa:    61b8        .a      STR      r0,[r7,#0x18]
        0x080012fc:    6db0        .m      LDR      r0,[r6,#0x58]
        0x080012fe:    f7fffdad    ....    BL       line ; 0x8000e5c
        0x08001302:    493c        <I      LDR      r1,[pc,#240] ; [0x80013f4] = 0x20000298
        0x08001304:    4602        .F      MOV      r2,r0
        0x08001306:    3148        H1      ADDS     r1,r1,#0x48
        0x08001308:    483a        :H      LDR      r0,[pc,#232] ; [0x80013f4] = 0x20000298
        0x0800130a:    f7feff93    ....    BL       control ; 0x8000234
        0x0800130e:    4b39        9K      LDR      r3,[pc,#228] ; [0x80013f4] = 0x20000298
        0x08001310:    3348        H3      ADDS     r3,r3,#0x48
        0x08001312:    6a98        .j      LDR      r0,[r3,#0x28]
        0x08001314:    b138        8.      CBZ      r0,0x8001326 ; tick + 194
        0x08001316:    b672        r.      CPSID    i
        0x08001318:    6878        xh      LDR      r0,[r7,#4]
        0x0800131a:    6bb1        .k      LDR      r1,[r6,#0x38]
        0x0800131c:    1a08        ..      SUBS     r0,r1,r0
        0x0800131e:    63b0        .c      STR      r0,[r6,#0x38]
        0x08001320:    b662        b.      CPSIE    i
        0x08001322:    f8c7b004    ....    STR      r11,[r7,#4]
        0x08001326:    6ad9        .j      LDR      r1,[r3,#0x2c]
        0x08001328:    b109        ..      CBZ      r1,0x800132e ; tick + 202
        0x0800132a:    2000        .       MOVS     r0,#0
        0x0800132c:    e000        ..      B        0x8001330 ; tick + 204
        0x0800132e:    6a58        Xj      LDR      r0,[r3,#0x24]
        0x08001330:    ea5f6209    _..b    LSLS     r2,r9,#24
        0x08001334:    d502        ..      BPL      0x800133c ; tick + 216
        0x08001336:    2203        ."      MOVS     r2,#3
        0x08001338:    fb90f0f2    ....    SDIV     r0,r0,r2
        0x0800133c:    04ea        ..      LSLS     r2,r5,#19
        0x0800133e:    f44f747a    O.zt    MOV      r4,#0x3e8
        0x08001342:    d501        ..      BPL      0x8001348 ; tick + 228
        0x08001344:    2000        .       MOVS     r0,#0
        0x08001346:    e008        ..      B        0x800135a ; tick + 246
        0x08001348:    42a0        .B      CMP      r0,r4
        0x0800134a:    dd02        ..      BLE      0x8001352 ; tick + 238
        0x0800134c:    4620         F      MOV      r0,r4
        0x0800134e:    e004        ..      B        0x800135a ; tick + 246
        0x08001350:    e047        G.      B        0x80013e2 ; tick + 382
        0x08001352:    4a29        )J      LDR      r2,[pc,#164] ; [0x80013f8] = 0xfffffc18
        0x08001354:    4290        .B      CMP      r0,r2
        0x08001356:    da00        ..      BGE      0x800135a ; tick + 246
        0x08001358:    4610        .F      MOV      r0,r2
        0x0800135a:    b111        ..      CBZ      r1,0x8001362 ; tick + 254
        0x0800135c:    f44f4100    O..A    MOV      r1,#0x8000
        0x08001360:    e001        ..      B        0x8001366 ; tick + 258
        0x08001362:    f04f4100    O..A    MOV      r1,#0x80000000
        0x08001366:    f8ca1018    ....    STR      r1,[r10,#0x18]
        0x0800136a:    2800        .(      CMP      r0,#0
        0x0800136c:    dd01        ..      BLE      0x8001372 ; tick + 270
        0x0800136e:    4923        #I      LDR      r1,[pc,#140] ; [0x80013fc] = 0x20001
        0x08001370:    e004        ..      B        0x800137c ; tick + 280
        0x08001372:    da01        ..      BGE      0x8001378 ; tick + 276
        0x08001374:    4922        "I      LDR      r1,[pc,#136] ; [0x8001400] = 0x10002
        0x08001376:    e001        ..      B        0x800137c ; tick + 280
        0x08001378:    f44f3140    O.@1    MOV      r1,#0x30000
        0x0800137c:    691a        .i      LDR      r2,[r3,#0x10]
        0x0800137e:    b112        ..      CBZ      r2,0x8001386 ; tick + 290
        0x08001380:    f04f0209    O...    MOV      r2,#9
        0x08001384:    e001        ..      B        0x800138a ; tick + 294
        0x08001386:    f04f0219    O...    MOV      r2,#0x19
        0x0800138a:    f04f0501    O...    MOV      r5,#1
        0x0800138e:    fa05f202    ....    LSL      r2,r5,r2
        0x08001392:    ea410102    A...    ORR      r1,r1,r2
        0x08001396:    695a        Zi      LDR      r2,[r3,#0x14]
        0x08001398:    b90a        ..      CBNZ     r2,0x800139e ; tick + 314
        0x0800139a:    68da        .h      LDR      r2,[r3,#0xc]
        0x0800139c:    b112        ..      CBZ      r2,0x80013a4 ; tick + 320
        0x0800139e:    f04f020a    O...    MOV      r2,#0xa
        0x080013a2:    e001        ..      B        0x80013a8 ; tick + 324
        0x080013a4:    f04f021a    O...    MOV      r2,#0x1a
        0x080013a8:    fa05f502    ....    LSL      r5,r5,r2
        0x080013ac:    4a15        .J      LDR      r2,[pc,#84] ; [0x8001404] = 0x40020418
        0x080013ae:    ea410105    A...    ORR      r1,r1,r5
        0x080013b2:    6011        .`      STR      r1,[r2,#0]
        0x080013b4:    2800        .(      CMP      r0,#0
        0x080013b6:    d003        ..      BEQ      0x80013c0 ; tick + 348
        0x080013b8:    da03        ..      BGE      0x80013c2 ; tick + 350
        0x080013ba:    f1c00000    ....    RSB      r0,r0,#0
        0x080013be:    e000        ..      B        0x80013c2 ; tick + 350
        0x080013c0:    4620         F      MOV      r0,r4
        0x080013c2:    4911        .I      LDR      r1,[pc,#68] ; [0x8001408] = 0x40000434
        0x080013c4:    6008        .`      STR      r0,[r1,#0]
        0x080013c6:    6db0        .m      LDR      r0,[r6,#0x58]
        0x080013c8:    f04f0105    O...    MOV      r1,#5
        0x080013cc:    fbb0f2f1    ....    UDIV     r2,r0,r1
        0x080013d0:    fb010012    ....    MLS      r0,r1,r2,r0
        0x080013d4:    2801        .(      CMP      r0,#1
        0x080013d6:    d104        ..      BNE      0x80013e2 ; tick + 382
        0x080013d8:    4648        HF      MOV      r0,r9
        0x080013da:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x080013de:    f000b815    ....    B.W      transmit ; 0x800140c
        0x080013e2:    e8bd9ff0    ....    POP      {r4-r12,pc}
    $d
        0x080013e6:    0000        ..      DCW    0
        0x080013e8:    20000000    ...     DCD    536870912
        0x080013ec:    40020000    ...@    DCD    1073872896
        0x080013f0:    40020410    ...@    DCD    1073873936
        0x080013f4:    20000298    ...     DCD    536871576
        0x080013f8:    fffffc18    ....    DCD    4294966296
        0x080013fc:    00020001    ....    DCD    131073
        0x08001400:    00010002    ....    DCD    65538
        0x08001404:    40020418    ...@    DCD    1073873944
        0x08001408:    40000434    4..@    DCD    1073742900
    $t
    i.transmit
    transmit
        0x0800140c:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08001410:    4f25        %O      LDR      r7,[pc,#148] ; [0x80014a8] = 0x20000000
        0x08001412:    4680        .F      MOV      r8,r0
        0x08001414:    4c23        #L      LDR      r4,[pc,#140] ; [0x80014a4] = 0x200002e0
        0x08001416:    6878        xh      LDR      r0,[r7,#4]
        0x08001418:    2500        .%      MOVS     r5,#0
        0x0800141a:    2814        .(      CMP      r0,#0x14
        0x0800141c:    d340        @.      BCC      0x80014a0 ; transmit + 148
        0x0800141e:    ea5f60c8    _..`    LSLS     r0,r8,#27
        0x08001422:    d43d        =.      BMI      0x80014a0 ; transmit + 148
        0x08001424:    f1a4065c    ..\.    SUB      r6,r4,#0x5c
        0x08001428:    20a5        .       MOVS     r0,#0xa5
        0x0800142a:    7030        0p      STRB     r0,[r6,#0]
        0x0800142c:    205a        Z       MOVS     r0,#0x5a
        0x0800142e:    7070        pp      STRB     r0,[r6,#1]
        0x08001430:    2002        .       MOVS     r0,#2
        0x08001432:    70b0        .p      STRB     r0,[r6,#2]
        0x08001434:    7878        xx      LDRB     r0,[r7,#1]
        0x08001436:    70f0        .p      STRB     r0,[r6,#3]
        0x08001438:    1c40        @.      ADDS     r0,r0,#1
        0x0800143a:    7078        xp      STRB     r0,[r7,#1]
        0x0800143c:    f1a40048    ..H.    SUB      r0,r4,#0x48
        0x08001440:    6841        Ah      LDR      r1,[r0,#4]
        0x08001442:    2004        .       MOVS     r0,#4
        0x08001444:    f7fffe7a    ..z.    BL       put ; 0x800113c
        0x08001448:    2006        .       MOVS     r0,#6
        0x0800144a:    6861        ah      LDR      r1,[r4,#4]
        0x0800144c:    f7fffe76    ..v.    BL       put ; 0x800113c
        0x08001450:    2008        .       MOVS     r0,#8
        0x08001452:    69a1        .i      LDR      r1,[r4,#0x18]
        0x08001454:    f7fffe72    ..r.    BL       put ; 0x800113c
        0x08001458:    200a        .       MOVS     r0,#0xa
        0x0800145a:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x0800145c:    f7fffe6e    ..n.    BL       put ; 0x800113c
        0x08001460:    7a20         z      LDRB     r0,[r4,#8]
        0x08001462:    7330        0s      STRB     r0,[r6,#0xc]
        0x08001464:    7b20         {      LDRB     r0,[r4,#0xc]
        0x08001466:    7370        ps      STRB     r0,[r6,#0xd]
        0x08001468:    7c20         |      LDRB     r0,[r4,#0x10]
        0x0800146a:    73b0        .s      STRB     r0,[r6,#0xe]
        0x0800146c:    7d20         }      LDRB     r0,[r4,#0x14]
        0x0800146e:    73f0        .s      STRB     r0,[r6,#0xf]
        0x08001470:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08001474:    7430        0t      STRB     r0,[r6,#0x10]
        0x08001476:    7838        8x      LDRB     r0,[r7,#0]
        0x08001478:    7470        pt      STRB     r0,[r6,#0x11]
        0x0800147a:    2000        .       MOVS     r0,#0
        0x0800147c:    5c31        1\      LDRB     r1,[r6,r0]
        0x0800147e:    1c40        @.      ADDS     r0,r0,#1
        0x08001480:    440d        .D      ADD      r5,r5,r1
        0x08001482:    2812        .(      CMP      r0,#0x12
        0x08001484:    d3fa        ..      BCC      0x800147c ; transmit + 112
        0x08001486:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x0800148a:    4428        (D      ADD      r0,r0,r5
        0x0800148c:    74b0        .t      STRB     r0,[r6,#0x12]
        0x0800148e:    200a        .       MOVS     r0,#0xa
        0x08001490:    74f0        .t      STRB     r0,[r6,#0x13]
        0x08001492:    2000        .       MOVS     r0,#0
        0x08001494:    6078        x`      STR      r0,[r7,#4]
        0x08001496:    4805        .H      LDR      r0,[pc,#20] ; [0x80014ac] = 0x40011000
        0x08001498:    68c1        .h      LDR      r1,[r0,#0xc]
        0x0800149a:    f0410180    A...    ORR      r1,r1,#0x80
        0x0800149e:    60c1        .`      STR      r1,[r0,#0xc]
        0x080014a0:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x080014a4:    200002e0    ...     DCD    536871648
        0x080014a8:    20000000    ...     DCD    536870912
        0x080014ac:    40011000    ...@    DCD    1073811456
    $t
    i.word
    word
        0x080014b0:    7801        .x      LDRB     r1,[r0,#0]
        0x080014b2:    7840        @x      LDRB     r0,[r0,#1]
        0x080014b4:    eb012000    ...     ADD      r0,r1,r0,LSL #8
        0x080014b8:    b200        ..      SXTH     r0,r0
        0x080014ba:    4770        pG      BX       lr
    $d.realdata
    .constdata
        0x080014bc:    0000005a    Z...    DCD    90
        0x080014c0:    000000f0    ....    DCD    240
        0x080014c4:    ffffffc4    ....    DCD    4294967236
        0x080014c8:    000000dc    ....    DCD    220
        0x080014cc:    00000000    ....    DCD    0
        0x080014d0:    000000b4    ....    DCD    180
    step
        0x080014d4:    00ff0100    ....    DCD    16711936
        0x080014d8:    010000ff    ....    DCD    16777471
        0x080014dc:    ff000001    ....    DCD    4278190081
        0x080014e0:    0001ff00    ....    DCD    130816
    Region$$Table$$Base
        0x080014e4:    08001504    ....    DCD    134223108
        0x080014e8:    20000000    ...     DCD    536870912
        0x080014ec:    00000074    t...    DCD    116
        0x080014f0:    08000118    ....    DCD    134218008
        0x080014f4:    08001578    x...    DCD    134223224
        0x080014f8:    20000074    t..     DCD    536871028
        0x080014fc:    000003fc    ....    DCD    1020
        0x08001500:    08000134    4...    DCD    134218036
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
    Size   : 12820 bytes


** Section #7 '.debug_line' (SHT_PROGBITS)
    Size   : 6884 bytes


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


