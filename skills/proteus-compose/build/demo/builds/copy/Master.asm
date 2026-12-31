
========================================================================

** ELF Header Information

    File Name: .\var2\copy\work\Master\MDK-ARM\Master\Master.axf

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

    Program header offset: 56812 (0x0000ddec)
    Section header offset: 56844 (0x0000de0c)

    Section header string table index: 15

========================================================================

** Program header #0 (PT_LOAD) [PF_X + PF_W + PF_R + PF_ARM_ENTRY]
    Size : 8940 bytes (7772 bytes in file)
    Virtual address: 0x08000000 (Alignment 4)


========================================================================

** Section #1 'ER_FLASH' (SHT_PROGBITS) [SHF_ALLOC + SHF_EXECINSTR]
    Size   : 7640 bytes (alignment 4)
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
        0x0800003c:    080018c5    ....    DCD    134224069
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
        0x0800009c:    08000f11    ....    DCD    134221585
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
        0x080000d4:    08001225    %...    DCD    134222373
        0x080000d8:    080010f1    ....    DCD    134222065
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
        0x08000110:    00001ca8    ....    DCD    7336
        0x08000114:    00001cc8    ....    DCD    7368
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
        0x08000158:    f000f867    ..g.    BL       __user_setup_stackheap ; 0x800022a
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
        0x08000162:    f001f891    ....    BL       main ; 0x8001288
        0x08000166:    f000f885    ....    BL       exit ; 0x8000274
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
        0x08000172:    f000f889    ....    BL       _sys_exit ; 0x8000288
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
    __aeabi_memcpy4
    __aeabi_memcpy8
    __rt_memcpy_w
        0x080001c0:    b510        ..      PUSH     {r4,lr}
        0x080001c2:    3a20         :      SUBS     r2,r2,#0x20
        0x080001c4:    f0c0800b    ....    BCC.W    0x80001de ; __aeabi_memcpy4 + 30
        0x080001c8:    e8b15018    ...P    LDM      r1!,{r3,r4,r12,lr}
        0x080001cc:    3a20         :      SUBS     r2,r2,#0x20
        0x080001ce:    e8a05018    ...P    STM      r0!,{r3,r4,r12,lr}
        0x080001d2:    e8b15018    ...P    LDM      r1!,{r3,r4,r12,lr}
        0x080001d6:    e8a05018    ...P    STM      r0!,{r3,r4,r12,lr}
        0x080001da:    f4bfaff5    ....    BCS.W    0x80001c8 ; __aeabi_memcpy4 + 8
        0x080001de:    ea5f7c02    _..|    LSLS     r12,r2,#28
        0x080001e2:    bf24        $.      ITT      CS
        0x080001e4:    e8b15018    ...P    LDMCS    r1!,{r3,r4,r12,lr}
        0x080001e8:    e8a05018    ...P    STMCS    r0!,{r3,r4,r12,lr}
        0x080001ec:    bf44        D.      ITT      MI
        0x080001ee:    c918        ..      LDMMI    r1!,{r3,r4}
        0x080001f0:    c018        ..      STMMI    r0!,{r3,r4}
        0x080001f2:    e8bd4010    ...@    POP      {r4,lr}
        0x080001f6:    ea5f7c82    _..|    LSLS     r12,r2,#30
        0x080001fa:    bf24        $.      ITT      CS
        0x080001fc:    f8513b04    Q..;    LDRCS    r3,[r1],#4
        0x08000200:    f8403b04    @..;    STRCS    r3,[r0],#4
        0x08000204:    bf08        ..      IT       EQ
        0x08000206:    4770        pG      BXEQ     lr
    _memcpy_lastbytes_aligned
        0x08000208:    07d2        ..      LSLS     r2,r2,#31
        0x0800020a:    bf28        (.      IT       CS
        0x0800020c:    f8313b02    1..;    LDRHCS   r3,[r1],#2
        0x08000210:    bf48        H.      IT       MI
        0x08000212:    f8112b01    ...+    LDRBMI   r2,[r1],#1
        0x08000216:    bf28        (.      IT       CS
        0x08000218:    f8203b02     ..;    STRHCS   r3,[r0],#2
        0x0800021c:    bf48        H.      IT       MI
        0x0800021e:    f8002b01    ...+    STRBMI   r2,[r0],#1
        0x08000222:    4770        pG      BX       lr
    .text
    __use_two_region_memory
        0x08000224:    4770        pG      BX       lr
    __rt_heap_escrow$2region
        0x08000226:    4770        pG      BX       lr
    __rt_heap_expand$2region
        0x08000228:    4770        pG      BX       lr
    .text
    __user_setup_stackheap
        0x0800022a:    4675        uF      MOV      r5,lr
        0x0800022c:    f000f828    ..(.    BL       __user_libspace ; 0x8000280
        0x08000230:    46ae        .F      MOV      lr,r5
        0x08000232:    0005        ..      MOVS     r5,r0
        0x08000234:    4669        iF      MOV      r1,sp
        0x08000236:    4653        SF      MOV      r3,r10
        0x08000238:    f0200007     ...    BIC      r0,r0,#7
        0x0800023c:    4685        .F      MOV      sp,r0
        0x0800023e:    b018        ..      ADD      sp,sp,#0x60
        0x08000240:    b520         .      PUSH     {r5,lr}
        0x08000242:    f7ffff99    ....    BL       __user_initial_stackheap ; 0x8000178
        0x08000246:    e8bd4020    .. @    POP      {r5,lr}
        0x0800024a:    f04f0600    O...    MOV      r6,#0
        0x0800024e:    f04f0700    O...    MOV      r7,#0
        0x08000252:    f04f0800    O...    MOV      r8,#0
        0x08000256:    f04f0b00    O...    MOV      r11,#0
        0x0800025a:    f0210107    !...    BIC      r1,r1,#7
        0x0800025e:    46ac        .F      MOV      r12,r5
        0x08000260:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x08000264:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x08000268:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x0800026c:    e8ac09c0    ....    STM      r12!,{r6-r8,r11}
        0x08000270:    468d        .F      MOV      sp,r1
        0x08000272:    4770        pG      BX       lr
    .text
    exit
        0x08000274:    4604        .F      MOV      r4,r0
        0x08000276:    f3af8000    ....    NOP.W    
        0x0800027a:    4620         F      MOV      r0,r4
        0x0800027c:    f7ffff75    ..u.    BL       __rt_exit ; 0x800016a
    .text
    __user_libspace
    __user_perproc_libspace
    __user_perthread_libspace
        0x08000280:    4800        .H      LDR      r0,[pc,#0] ; [0x8000284] = 0x200004b4
        0x08000282:    4770        pG      BX       lr
    $d
        0x08000284:    200004b4    ...     DCD    536872116
    $t
    .text
    _sys_exit
        0x08000288:    4901        .I      LDR      r1,[pc,#4] ; [0x8000290] = 0x20026
        0x0800028a:    2018        .       MOVS     r0,#0x18
        0x0800028c:    beab        ..      BKPT     #0xab
        0x0800028e:    e7fe        ..      B        0x800028e ; _sys_exit + 6
    $d
        0x08000290:    00020026    &...    DCD    131110
    $t
    .text
    __I$use$semihosting
    __use_no_semihosting_swi
        0x08000294:    4770        pG      BX       lr
    i.append
    append
    .text
    __semihosting_library_function
        0x08000296:    e002        ..      B        0x800029e ; append + 8
        0x08000298:    f8002b01    ...+    STRB     r2,[r0],#1
        0x0800029c:    1c49        I.      ADDS     r1,r1,#1
        0x0800029e:    780a        .x      LDRB     r2,[r1,#0]
        0x080002a0:    2a00        .*      CMP      r2,#0
        0x080002a2:    d1f9        ..      BNE      0x8000298 ; append + 2
        0x080002a4:    2100        .!      MOVS     r1,#0
        0x080002a6:    7001        .p      STRB     r1,[r0,#0]
        0x080002a8:    4770        pG      BX       lr
    i.bus_delay
    bus_delay
        0x080002aa:    bf00        ..      NOP      
        0x080002ac:    bf00        ..      NOP      
        0x080002ae:    bf00        ..      NOP      
        0x080002b0:    bf00        ..      NOP      
        0x080002b2:    bf00        ..      NOP      
        0x080002b4:    bf00        ..      NOP      
        0x080002b6:    bf00        ..      NOP      
        0x080002b8:    bf00        ..      NOP      
        0x080002ba:    bf00        ..      NOP      
        0x080002bc:    bf00        ..      NOP      
        0x080002be:    bf00        ..      NOP      
        0x080002c0:    bf00        ..      NOP      
        0x080002c2:    bf00        ..      NOP      
        0x080002c4:    bf00        ..      NOP      
        0x080002c6:    bf00        ..      NOP      
        0x080002c8:    bf00        ..      NOP      
        0x080002ca:    bf00        ..      NOP      
        0x080002cc:    bf00        ..      NOP      
        0x080002ce:    bf00        ..      NOP      
        0x080002d0:    bf00        ..      NOP      
        0x080002d2:    bf00        ..      NOP      
        0x080002d4:    bf00        ..      NOP      
        0x080002d6:    bf00        ..      NOP      
        0x080002d8:    bf00        ..      NOP      
        0x080002da:    bf00        ..      NOP      
        0x080002dc:    bf00        ..      NOP      
        0x080002de:    bf00        ..      NOP      
        0x080002e0:    bf00        ..      NOP      
        0x080002e2:    bf00        ..      NOP      
        0x080002e4:    bf00        ..      NOP      
        0x080002e6:    bf00        ..      NOP      
        0x080002e8:    bf00        ..      NOP      
        0x080002ea:    bf00        ..      NOP      
        0x080002ec:    bf00        ..      NOP      
        0x080002ee:    bf00        ..      NOP      
        0x080002f0:    bf00        ..      NOP      
        0x080002f2:    bf00        ..      NOP      
        0x080002f4:    bf00        ..      NOP      
        0x080002f6:    bf00        ..      NOP      
        0x080002f8:    bf00        ..      NOP      
        0x080002fa:    bf00        ..      NOP      
        0x080002fc:    bf00        ..      NOP      
        0x080002fe:    bf00        ..      NOP      
        0x08000300:    bf00        ..      NOP      
        0x08000302:    bf00        ..      NOP      
        0x08000304:    bf00        ..      NOP      
        0x08000306:    bf00        ..      NOP      
        0x08000308:    bf00        ..      NOP      
        0x0800030a:    4770        pG      BX       lr
    i.control
    control
        0x0800030c:    e92d5fff    -.._    PUSH     {r0-r12,lr}
        0x08000310:    4604        .F      MOV      r4,r0
        0x08000312:    f1000524    ..$.    ADD      r5,r0,#0x24
        0x08000316:    48e2        .H      LDR      r0,[pc,#904] ; [0x80006a0] = 0x2000012c
        0x08000318:    4617        .F      MOV      r7,r2
        0x0800031a:    460e        .F      MOV      r6,r1
        0x0800031c:    6941        Ai      LDR      r1,[r0,#0x14]
        0x0800031e:    6862        bh      LDR      r2,[r4,#4]
        0x08000320:    4291        .B      CMP      r1,r2
        0x08000322:    d001        ..      BEQ      0x8000328 ; control + 28
        0x08000324:    2101        .!      MOVS     r1,#1
        0x08000326:    e000        ..      B        0x800032a ; control + 30
        0x08000328:    2100        .!      MOVS     r1,#0
        0x0800032a:    9101        ..      STR      r1,[sp,#4]
        0x0800032c:    2100        .!      MOVS     r1,#0
        0x0800032e:    4688        .F      MOV      r8,r1
        0x08000330:    9100        ..      STR      r1,[sp,#0]
        0x08000332:    6921        !i      LDR      r1,[r4,#0x10]
        0x08000334:    b119        ..      CBZ      r1,0x800033e ; control + 50
        0x08000336:    6961        ai      LDR      r1,[r4,#0x14]
        0x08000338:    b109        ..      CBZ      r1,0x800033e ; control + 50
        0x0800033a:    2101        .!      MOVS     r1,#1
        0x0800033c:    e000        ..      B        0x8000340 ; control + 52
        0x0800033e:    2100        .!      MOVS     r1,#0
        0x08000340:    9103        ..      STR      r1,[sp,#0xc]
        0x08000342:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08000344:    291e        .)      CMP      r1,#0x1e
        0x08000346:    db01        ..      BLT      0x800034c ; control + 64
        0x08000348:    2101        .!      MOVS     r1,#1
        0x0800034a:    e000        ..      B        0x800034e ; control + 66
        0x0800034c:    2100        .!      MOVS     r1,#0
        0x0800034e:    468b        .F      MOV      r11,r1
        0x08000350:    6a21        !j      LDR      r1,[r4,#0x20]
        0x08000352:    b121        !.      CBZ      r1,0x800035e ; control + 82
        0x08000354:    692a        *i      LDR      r2,[r5,#0x10]
        0x08000356:    b112        ..      CBZ      r2,0x800035e ; control + 82
        0x08000358:    f8d02080    ...     LDR      r2,[r0,#0x80]
        0x0800035c:    b3b2        ..      CBZ      r2,0x80003cc ; control + 192
        0x0800035e:    2200        ."      MOVS     r2,#0
        0x08000360:    9202        ..      STR      r2,[sp,#8]
        0x08000362:    b111        ..      CBZ      r1,0x800036a ; control + 94
        0x08000364:    6929        )i      LDR      r1,[r5,#0x10]
        0x08000366:    f8c01080    ....    STR      r1,[r0,#0x80]
        0x0800036a:    f04f0a00    O...    MOV      r10,#0
        0x0800036e:    f8c6a028    ..(.    STR      r10,[r6,#0x28]
        0x08000372:    6a21        !j      LDR      r1,[r4,#0x20]
        0x08000374:    b109        ..      CBZ      r1,0x800037a ; control + 110
        0x08000376:    2101        .!      MOVS     r1,#1
        0x08000378:    60c1        .`      STR      r1,[r0,#0xc]
        0x0800037a:    f1bb0f00    ....    CMP      r11,#0
        0x0800037e:    d001        ..      BEQ      0x8000384 ; control + 120
        0x08000380:    f8c0a00c    ....    STR      r10,[r0,#0xc]
        0x08000384:    6c82        .l      LDR      r2,[r0,#0x48]
        0x08000386:    4681        .F      MOV      r9,r0
        0x08000388:    eb000082    ....    ADD      r0,r0,r2,LSL #2
        0x0800038c:    6861        ah      LDR      r1,[r4,#4]
        0x0800038e:    6a00        .j      LDR      r0,[r0,#0x20]
        0x08000390:    1a08        ..      SUBS     r0,r1,r0
        0x08000392:    f2401147    @.G.    MOV      r1,#0x147
        0x08000396:    f000f998    ....    BL       dc_bound ; 0x80006ca
        0x0800039a:    2164        d!      MOVS     r1,#0x64
        0x0800039c:    4348        HC      MULS     r0,r1,r0
        0x0800039e:    f8c9004c    ..L.    STR      r0,[r9,#0x4c]
        0x080003a2:    6860        `h      LDR      r0,[r4,#4]
        0x080003a4:    f8c90014    ....    STR      r0,[r9,#0x14]
        0x080003a8:    f8d92048    ..H     LDR      r2,[r9,#0x48]
        0x080003ac:    eb090182    ....    ADD      r1,r9,r2,LSL #2
        0x080003b0:    6208        .b      STR      r0,[r1,#0x20]
        0x080003b2:    f8d90048    ..H.    LDR      r0,[r9,#0x48]
        0x080003b6:    210a        .!      MOVS     r1,#0xa
        0x080003b8:    1c40        @.      ADDS     r0,r0,#1
        0x080003ba:    fb90f2f1    ....    SDIV     r2,r0,r1
        0x080003be:    fb010112    ....    MLS      r1,r1,r2,r0
        0x080003c2:    f8c91048    ..H.    STR      r1,[r9,#0x48]
        0x080003c6:    9801        ..      LDR      r0,[sp,#4]
        0x080003c8:    b938        8.      CBNZ     r0,0x80003da ; control + 206
        0x080003ca:    e002        ..      B        0x80003d2 ; control + 198
        0x080003cc:    e7ff        ..      B        0x80003ce ; control + 194
        0x080003ce:    2201        ."      MOVS     r2,#1
        0x080003d0:    e7c6        ..      B        0x8000360 ; control + 84
        0x080003d2:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x080003d6:    4649        IF      MOV      r1,r9
        0x080003d8:    b110        ..      CBZ      r0,0x80003e0 ; control + 212
        0x080003da:    f8c9a010    ....    STR      r10,[r9,#0x10]
        0x080003de:    e005        ..      B        0x80003ec ; control + 224
        0x080003e0:    6908        .i      LDR      r0,[r1,#0x10]
        0x080003e2:    281e        .(      CMP      r0,#0x1e
        0x080003e4:    da02        ..      BGE      0x80003ec ; control + 224
        0x080003e6:    1c40        @.      ADDS     r0,r0,#1
        0x080003e8:    f8c90010    ....    STR      r0,[r9,#0x10]
        0x080003ec:    68e0        .h      LDR      r0,[r4,#0xc]
        0x080003ee:    b108        ..      CBZ      r0,0x80003f4 ; control + 232
        0x080003f0:    2001        .       MOVS     r0,#1
        0x080003f2:    e071        q.      B        0x80004d8 ; control + 460
        0x080003f4:    f1bb0f00    ....    CMP      r11,#0
        0x080003f8:    d001        ..      BEQ      0x80003fe ; control + 242
        0x080003fa:    2003        .       MOVS     r0,#3
        0x080003fc:    e06c        l.      B        0x80004d8 ; control + 460
        0x080003fe:    9803        ..      LDR      r0,[sp,#0xc]
        0x08000400:    b108        ..      CBZ      r0,0x8000406 ; control + 250
        0x08000402:    2005        .       MOVS     r0,#5
        0x08000404:    e068        h.      B        0x80004d8 ; control + 460
        0x08000406:    b127        '.      CBZ      r7,0x8000412 ; control + 262
        0x08000408:    7838        8x      LDRB     r0,[r7,#0]
        0x0800040a:    2858        X(      CMP      r0,#0x58
        0x0800040c:    d101        ..      BNE      0x8000412 ; control + 262
        0x0800040e:    7878        xx      LDRB     r0,[r7,#1]
        0x08000410:    b140        @.      CBZ      r0,0x8000424 ; control + 280
        0x08000412:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000416:    2806        .(      CMP      r0,#6
        0x08000418:    d006        ..      BEQ      0x8000428 ; control + 284
        0x0800041a:    2807        .(      CMP      r0,#7
        0x0800041c:    d004        ..      BEQ      0x8000428 ; control + 284
        0x0800041e:    69a1        .i      LDR      r1,[r4,#0x18]
        0x08000420:    bbf1        ..      CBNZ     r1,0x80004a0 ; control + 404
        0x08000422:    e04e        N.      B        0x80004c2 ; control + 438
        0x08000424:    2009        .       MOVS     r0,#9
        0x08000426:    e057        W.      B        0x80004d8 ; control + 460
        0x08000428:    68a0        .h      LDR      r0,[r4,#8]
        0x0800042a:    b970        p.      CBNZ     r0,0x800044a ; control + 318
        0x0800042c:    f000fcf4    ....    BL       dc_still ; 0x8000e18
        0x08000430:    b158        X.      CBZ      r0,0x800044a ; control + 318
        0x08000432:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x08000436:    b141        A.      CBZ      r1,0x800044a ; control + 318
        0x08000438:    f8d90050    ..P.    LDR      r0,[r9,#0x50]
        0x0800043c:    b108        ..      CBZ      r0,0x8000442 ; control + 310
        0x0800043e:    6920         i      LDR      r0,[r4,#0x10]
        0x08000440:    e000        ..      B        0x8000444 ; control + 312
        0x08000442:    6960        `i      LDR      r0,[r4,#0x14]
        0x08000444:    b108        ..      CBZ      r0,0x800044a ; control + 318
        0x08000446:    2001        .       MOVS     r0,#1
        0x08000448:    e000        ..      B        0x800044c ; control + 320
        0x0800044a:    2000        .       MOVS     r0,#0
        0x0800044c:    ea5f0800    _...    MOVS     r8,r0
        0x08000450:    f04f0106    O...    MOV      r1,#6
        0x08000454:    d008        ..      BEQ      0x8000468 ; control + 348
        0x08000456:    f8950020    .. .    LDRB     r0,[r5,#0x20]
        0x0800045a:    0600        ..      LSLS     r0,r0,#24
        0x0800045c:    d50d        ..      BPL      0x800047a ; control + 366
        0x0800045e:    b17f        ..      CBZ      r7,0x8000480 ; control + 372
        0x08000460:    7838        8x      LDRB     r0,[r7,#0]
        0x08000462:    2855        U(      CMP      r0,#0x55
        0x08000464:    d003        ..      BEQ      0x800046e ; control + 354
        0x08000466:    e00b        ..      B        0x8000480 ; control + 372
        0x08000468:    f8c91004    ....    STR      r1,[r9,#4]
        0x0800046c:    e0b4        ..      B        0x80005d8 ; control + 716
        0x0800046e:    7878        xx      LDRB     r0,[r7,#1]
        0x08000470:    b930        0.      CBNZ     r0,0x8000480 ; control + 372
        0x08000472:    2107        .!      MOVS     r1,#7
        0x08000474:    f8c91004    ....    STR      r1,[r9,#4]
        0x08000478:    e006        ..      B        0x8000488 ; control + 380
        0x0800047a:    68a8        .h      LDR      r0,[r5,#8]
        0x0800047c:    2806        .(      CMP      r0,#6
        0x0800047e:    d0f3        ..      BEQ      0x8000468 ; control + 348
        0x08000480:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000484:    2807        .(      CMP      r0,#7
        0x08000486:    d14e        N.      BNE      0x8000526 ; control + 538
        0x08000488:    68a8        .h      LDR      r0,[r5,#8]
        0x0800048a:    2807        .(      CMP      r0,#7
        0x0800048c:    d004        ..      BEQ      0x8000498 ; control + 396
        0x0800048e:    2800        .(      CMP      r0,#0
        0x08000490:    d149        I.      BNE      0x8000526 ; control + 538
        0x08000492:    68e8        .h      LDR      r0,[r5,#0xc]
        0x08000494:    2800        .(      CMP      r0,#0
        0x08000496:    d146        F.      BNE      0x8000526 ; control + 538
        0x08000498:    2001        .       MOVS     r0,#1
        0x0800049a:    9000        ..      STR      r0,[sp,#0]
        0x0800049c:    6a20         j      LDR      r0,[r4,#0x20]
        0x0800049e:    e000        ..      B        0x80004a2 ; control + 406
        0x080004a0:    e019        ..      B        0x80004d6 ; control + 458
        0x080004a2:    2800        .(      CMP      r0,#0
        0x080004a4:    d03f        ?.      BEQ      0x8000526 ; control + 538
        0x080004a6:    69a0        .i      LDR      r0,[r4,#0x18]
        0x080004a8:    bbe8        ..      CBNZ     r0,0x8000526 ; control + 538
        0x080004aa:    f8c9a004    ....    STR      r10,[r9,#4]
        0x080004ae:    f8c9a05c    ..\.    STR      r10,[r9,#0x5c]
        0x080004b2:    2008        .       MOVS     r0,#8
        0x080004b4:    f8c9a008    ....    STR      r10,[r9,#8]
        0x080004b8:    f04f0800    O...    MOV      r8,#0
        0x080004bc:    f8c90058    ..X.    STR      r0,[r9,#0x58]
        0x080004c0:    e08a        ..      B        0x80005d8 ; control + 716
        0x080004c2:    f8d9100c    ....    LDR      r1,[r9,#0xc]
        0x080004c6:    b371        q.      CBZ      r1,0x8000526 ; control + 538
        0x080004c8:    68a9        .h      LDR      r1,[r5,#8]
        0x080004ca:    2906        .)      CMP      r1,#6
        0x080004cc:    d003        ..      BEQ      0x80004d6 ; control + 458
        0x080004ce:    2907        .)      CMP      r1,#7
        0x080004d0:    d005        ..      BEQ      0x80004de ; control + 466
        0x080004d2:    68e8        .h      LDR      r0,[r5,#0xc]
        0x080004d4:    b130        0.      CBZ      r0,0x80004e4 ; control + 472
        0x080004d6:    2002        .       MOVS     r0,#2
        0x080004d8:    f000f9ec    ....    BL       dc_lock ; 0x80008b4
        0x080004dc:    e07c        |.      B        0x80005d8 ; control + 716
        0x080004de:    2800        .(      CMP      r0,#0
        0x080004e0:    d1f9        ..      BNE      0x80004d6 ; control + 458
        0x080004e2:    e079        y.      B        0x80005d8 ; control + 716
        0x080004e4:    b12f        /.      CBZ      r7,0x80004f2 ; control + 486
        0x080004e6:    7838        8x      LDRB     r0,[r7,#0]
        0x080004e8:    b118        ..      CBZ      r0,0x80004f2 ; control + 486
        0x080004ea:    4639        9F      MOV      r1,r7
        0x080004ec:    4620         F      MOV      r0,r4
        0x080004ee:    f000f8f3    ....    BL       dc_command ; 0x80006d8
        0x080004f2:    f8d90000    ....    LDR      r0,[r9,#0]
        0x080004f6:    b9c8        ..      CBNZ     r0,0x800052c ; control + 544
        0x080004f8:    9802        ..      LDR      r0,[sp,#8]
        0x080004fa:    b1b8        ..      CBZ      r0,0x800052c ; control + 544
        0x080004fc:    f8d90004    ....    LDR      r0,[r9,#4]
        0x08000500:    2804        .(      CMP      r0,#4
        0x08000502:    d113        ..      BNE      0x800052c ; control + 544
        0x08000504:    68a8        .h      LDR      r0,[r5,#8]
        0x08000506:    2804        .(      CMP      r0,#4
        0x08000508:    d110        ..      BNE      0x800052c ; control + 544
        0x0800050a:    68e8        .h      LDR      r0,[r5,#0xc]
        0x0800050c:    b970        p.      CBNZ     r0,0x800052c ; control + 544
        0x0800050e:    4620         F      MOV      r0,r4
        0x08000510:    f000f8ce    ....    BL       dc_both_still ; 0x80006b0
        0x08000514:    b150        P.      CBZ      r0,0x800052c ; control + 544
        0x08000516:    b127        '.      CBZ      r7,0x8000522 ; control + 534
        0x08000518:    7838        8x      LDRB     r0,[r7,#0]
        0x0800051a:    284f        O(      CMP      r0,#0x4f
        0x0800051c:    d101        ..      BNE      0x8000522 ; control + 534
        0x0800051e:    7878        xx      LDRB     r0,[r7,#1]
        0x08000520:    b120         .      CBZ      r0,0x800052c ; control + 544
        0x08000522:    2001        .       MOVS     r0,#1
        0x08000524:    e000        ..      B        0x8000528 ; control + 540
        0x08000526:    e057        W.      B        0x80005d8 ; control + 716
        0x08000528:    f000fb96    ....    BL       dc_request_grip ; 0x8000c58
        0x0800052c:    f8d90078    ..x.    LDR      r0,[r9,#0x78]
        0x08000530:    464f        OF      MOV      r7,r9
        0x08000532:    b188        ..      CBZ      r0,0x8000558 ; control + 588
        0x08000534:    6878        xh      LDR      r0,[r7,#4]
        0x08000536:    b978        x.      CBNZ     r0,0x8000558 ; control + 588
        0x08000538:    68a8        .h      LDR      r0,[r5,#8]
        0x0800053a:    b968        h.      CBNZ     r0,0x8000558 ; control + 588
        0x0800053c:    4620         F      MOV      r0,r4
        0x0800053e:    f000facd    ....    BL       dc_open ; 0x8000adc
        0x08000542:    b148        H.      CBZ      r0,0x8000558 ; control + 588
        0x08000544:    4620         F      MOV      r0,r4
        0x08000546:    f000f8b3    ....    BL       dc_both_still ; 0x80006b0
        0x0800054a:    b128        (.      CBZ      r0,0x8000558 ; control + 588
        0x0800054c:    f8c7a078    ..x.    STR      r10,[r7,#0x78]
        0x08000550:    2102        .!      MOVS     r1,#2
        0x08000552:    f8c7a01c    ....    STR      r10,[r7,#0x1c]
        0x08000556:    6079        y`      STR      r1,[r7,#4]
        0x08000558:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x0800055a:    b338        8.      CBZ      r0,0x80005ac ; control + 672
        0x0800055c:    6878        xh      LDR      r0,[r7,#4]
        0x0800055e:    2804        .(      CMP      r0,#4
        0x08000560:    d124        $.      BNE      0x80005ac ; control + 672
        0x08000562:    68a8        .h      LDR      r0,[r5,#8]
        0x08000564:    2804        .(      CMP      r0,#4
        0x08000566:    d121        !.      BNE      0x80005ac ; control + 672
        0x08000568:    4620         F      MOV      r0,r4
        0x0800056a:    f000f8a1    ....    BL       dc_both_still ; 0x80006b0
        0x0800056e:    b1e8        ..      CBZ      r0,0x80005ac ; control + 672
        0x08000570:    2001        .       MOVS     r0,#1
        0x08000572:    f000fb71    ..q.    BL       dc_request_grip ; 0x8000c58
        0x08000576:    4620         F      MOV      r0,r4
        0x08000578:    f000f988    ....    BL       dc_gripped ; 0x800088c
        0x0800057c:    b1b0        ..      CBZ      r0,0x80005ac ; control + 672
        0x0800057e:    4949        II      LDR      r1,[pc,#292] ; [0x80006a4] = 0x8001ca4
        0x08000580:    4847        GH      LDR      r0,[pc,#284] ; [0x80006a0] = 0x2000012c
        0x08000582:    e9d12300    ...#    LDRD     r2,r3,[r1,#0]
        0x08000586:    3058        X0      ADDS     r0,r0,#0x58
        0x08000588:    e9c0230b    ...#    STRD     r2,r3,[r0,#0x2c]
        0x0800058c:    e9d12302    ...#    LDRD     r2,r3,[r1,#8]
        0x08000590:    e9c0230d    ...#    STRD     r2,r3,[r0,#0x34]
        0x08000594:    e9d12104    ...!    LDRD     r2,r1,[r1,#0x10]
        0x08000598:    e9c0210f    ...!    STRD     r2,r1,[r0,#0x3c]
        0x0800059c:    6db8        .m      LDR      r0,[r7,#0x58]
        0x0800059e:    2103        .!      MOVS     r1,#3
        0x080005a0:    f0400018    @...    ORR      r0,r0,#0x18
        0x080005a4:    65b8        .e      STR      r0,[r7,#0x58]
        0x080005a6:    4620         F      MOV      r0,r4
        0x080005a8:    f000fb62    ..b.    BL       dc_start_path ; 0x8000c70
        0x080005ac:    6d39        9m      LDR      r1,[r7,#0x50]
        0x080005ae:    b109        ..      CBZ      r1,0x80005b4 ; control + 680
        0x080005b0:    6920         i      LDR      r0,[r4,#0x10]
        0x080005b2:    e000        ..      B        0x80005b6 ; control + 682
        0x080005b4:    6960        `i      LDR      r0,[r4,#0x14]
        0x080005b6:    b110        ..      CBZ      r0,0x80005be ; control + 690
        0x080005b8:    f8c7a054    ..T.    STR      r10,[r7,#0x54]
        0x080005bc:    e008        ..      B        0x80005d0 ; control + 708
        0x080005be:    6d78        xm      LDR      r0,[r7,#0x54]
        0x080005c0:    b118        ..      CBZ      r0,0x80005ca ; control + 702
        0x080005c2:    1e40        @.      SUBS     r0,r0,#1
        0x080005c4:    6578        xe      STR      r0,[r7,#0x54]
        0x080005c6:    f43faf1c    ?...    BEQ      0x8000402 ; control + 246
        0x080005ca:    b109        ..      CBZ      r1,0x80005d0 ; control + 708
        0x080005cc:    2800        .(      CMP      r0,#0
        0x080005ce:    d0fa        ..      BEQ      0x80005c6 ; control + 698
        0x080005d0:    4631        1F      MOV      r1,r6
        0x080005d2:    4620         F      MOV      r0,r4
        0x080005d4:    f000fb5e    ..^.    BL       dc_step ; 0x8000c94
        0x080005d8:    9801        ..      LDR      r0,[sp,#4]
        0x080005da:    b9e0        ..      CBNZ     r0,0x8000616 ; control + 778
        0x080005dc:    464d        MF      MOV      r5,r9
        0x080005de:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x080005e2:    f000f861    ..a.    BL       dc_abs ; 0x80006a8
        0x080005e6:    2864        d(      CMP      r0,#0x64
        0x080005e8:    db15        ..      BLT      0x8000616 ; control + 778
        0x080005ea:    6868        hh      LDR      r0,[r5,#4]
        0x080005ec:    2802        .(      CMP      r0,#2
        0x080005ee:    d012        ..      BEQ      0x8000616 ; control + 778
        0x080005f0:    6ee8        .n      LDR      r0,[r5,#0x6c]
        0x080005f2:    1c40        @.      ADDS     r0,r0,#1
        0x080005f4:    66e8        .f      STR      r0,[r5,#0x6c]
        0x080005f6:    286e        n(      CMP      r0,#0x6e
        0x080005f8:    db02        ..      BLT      0x8000600 ; control + 756
        0x080005fa:    2006        .       MOVS     r0,#6
        0x080005fc:    f000f95a    ..Z.    BL       dc_lock ; 0x80008b4
        0x08000600:    f8d90018    ....    LDR      r0,[r9,#0x18]
        0x08000604:    6270        pb      STR      r0,[r6,#0x24]
        0x08000606:    f8d90004    ....    LDR      r0,[r9,#4]
        0x0800060a:    464d        MF      MOV      r5,r9
        0x0800060c:    2806        .(      CMP      r0,#6
        0x0800060e:    d00d        ..      BEQ      0x800062c ; control + 800
        0x08000610:    2807        .(      CMP      r0,#7
        0x08000612:    d003        ..      BEQ      0x800061c ; control + 784
        0x08000614:    e004        ..      B        0x8000620 ; control + 788
        0x08000616:    f8c9a06c    ..l.    STR      r10,[r9,#0x6c]
        0x0800061a:    e7f1        ..      B        0x8000600 ; control + 756
        0x0800061c:    9800        ..      LDR      r0,[sp,#0]
        0x0800061e:    b128        (.      CBZ      r0,0x800062c ; control + 800
        0x08000620:    2000        .       MOVS     r0,#0
        0x08000622:    62f0        .b      STR      r0,[r6,#0x2c]
        0x08000624:    6ab0        .j      LDR      r0,[r6,#0x28]
        0x08000626:    b118        ..      CBZ      r0,0x8000630 ; control + 804
        0x08000628:    2000        .       MOVS     r0,#0
        0x0800062a:    e002        ..      B        0x8000632 ; control + 806
        0x0800062c:    2001        .       MOVS     r0,#1
        0x0800062e:    e7f8        ..      B        0x8000622 ; control + 790
        0x08000630:    6860        `h      LDR      r0,[r4,#4]
        0x08000632:    6030        0`      STR      r0,[r6,#0]
        0x08000634:    6ce8        .l      LDR      r0,[r5,#0x4c]
        0x08000636:    6070        p`      STR      r0,[r6,#4]
        0x08000638:    6868        hh      LDR      r0,[r5,#4]
        0x0800063a:    60b0        .`      STR      r0,[r6,#8]
        0x0800063c:    68a8        .h      LDR      r0,[r5,#8]
        0x0800063e:    60f0        .`      STR      r0,[r6,#0xc]
        0x08000640:    6e28        (n      LDR      r0,[r5,#0x60]
        0x08000642:    61b0        .a      STR      r0,[r6,#0x18]
        0x08000644:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x08000646:    61f0        .a      STR      r0,[r6,#0x1c]
        0x08000648:    6d28        (m      LDR      r0,[r5,#0x50]
        0x0800064a:    6130        0a      STR      r0,[r6,#0x10]
        0x0800064c:    6e68        hn      LDR      r0,[r5,#0x64]
        0x0800064e:    6170        pa      STR      r0,[r6,#0x14]
        0x08000650:    f000fbe2    ....    BL       dc_still ; 0x8000e18
        0x08000654:    b108        ..      CBZ      r0,0x800065a ; control + 846
        0x08000656:    2120         !      MOVS     r1,#0x20
        0x08000658:    e000        ..      B        0x800065c ; control + 848
        0x0800065a:    2100        .!      MOVS     r1,#0
        0x0800065c:    6960        `i      LDR      r0,[r4,#0x14]
        0x0800065e:    b100        ..      CBZ      r0,0x8000662 ; control + 854
        0x08000660:    2004        .       MOVS     r0,#4
        0x08000662:    4301        .C      ORRS     r1,r1,r0
        0x08000664:    6daa        .m      LDR      r2,[r5,#0x58]
        0x08000666:    6920         i      LDR      r0,[r4,#0x10]
        0x08000668:    b100        ..      CBZ      r0,0x800066c ; control + 864
        0x0800066a:    2002        .       MOVS     r0,#2
        0x0800066c:    4302        .C      ORRS     r2,r2,r0
        0x0800066e:    6ea8        .n      LDR      r0,[r5,#0x68]
        0x08000670:    4311        .C      ORRS     r1,r1,r2
        0x08000672:    b100        ..      CBZ      r0,0x8000676 ; control + 874
        0x08000674:    2040        @       MOVS     r0,#0x40
        0x08000676:    4301        .C      ORRS     r1,r1,r0
        0x08000678:    ea5f0008    _...    MOVS     r0,r8
        0x0800067c:    d000        ..      BEQ      0x8000680 ; control + 884
        0x0800067e:    2080        .       MOVS     r0,#0x80
        0x08000680:    4301        .C      ORRS     r1,r1,r0
        0x08000682:    6868        hh      LDR      r0,[r5,#4]
        0x08000684:    2803        .(      CMP      r0,#3
        0x08000686:    d008        ..      BEQ      0x800069a ; control + 910
        0x08000688:    2804        .(      CMP      r0,#4
        0x0800068a:    d006        ..      BEQ      0x800069a ; control + 910
        0x0800068c:    2805        .(      CMP      r0,#5
        0x0800068e:    d004        ..      BEQ      0x800069a ; control + 910
        0x08000690:    2000        .       MOVS     r0,#0
        0x08000692:    4301        .C      ORRS     r1,r1,r0
        0x08000694:    6231        1b      STR      r1,[r6,#0x20]
        0x08000696:    e8bd9fff    ....    POP      {r0-r12,pc}
        0x0800069a:    2001        .       MOVS     r0,#1
        0x0800069c:    e7f9        ..      B        0x8000692 ; control + 902
    $d
        0x0800069e:    0000        ..      DCW    0
        0x080006a0:    2000012c    ,..     DCD    536871212
        0x080006a4:    08001ca4    ....    DCD    134225060
    $t
    i.dc_abs
    dc_abs
        0x080006a8:    2800        .(      CMP      r0,#0
        0x080006aa:    da00        ..      BGE      0x80006ae ; dc_abs + 6
        0x080006ac:    4240        @B      RSBS     r0,r0,#0
        0x080006ae:    4770        pG      BX       lr
    i.dc_both_still
    dc_both_still
        0x080006b0:    b510        ..      PUSH     {r4,lr}
        0x080006b2:    4604        .F      MOV      r4,r0
        0x080006b4:    f000fbb0    ....    BL       dc_still ; 0x8000e18
        0x080006b8:    b128        (.      CBZ      r0,0x80006c6 ; dc_both_still + 22
        0x080006ba:    f8940044    ..D.    LDRB     r0,[r4,#0x44]
        0x080006be:    0680        ..      LSLS     r0,r0,#26
        0x080006c0:    d501        ..      BPL      0x80006c6 ; dc_both_still + 22
        0x080006c2:    2001        .       MOVS     r0,#1
        0x080006c4:    bd10        ..      POP      {r4,pc}
        0x080006c6:    2000        .       MOVS     r0,#0
        0x080006c8:    bd10        ..      POP      {r4,pc}
    i.dc_bound
    dc_bound
        0x080006ca:    4288        .B      CMP      r0,r1
        0x080006cc:    dc02        ..      BGT      0x80006d4 ; dc_bound + 10
        0x080006ce:    4249        IB      RSBS     r1,r1,#0
        0x080006d0:    4288        .B      CMP      r0,r1
        0x080006d2:    da00        ..      BGE      0x80006d6 ; dc_bound + 12
        0x080006d4:    4608        .F      MOV      r0,r1
        0x080006d6:    4770        pG      BX       lr
    i.dc_command
    dc_command
        0x080006d8:    e92d43f3    -..C    PUSH     {r0,r1,r4-r9,lr}
        0x080006dc:    4d6a        jM      LDR      r5,[pc,#424] ; [0x8000888] = 0x2000012c
        0x080006de:    4606        .F      MOV      r6,r0
        0x080006e0:    b081        ..      SUB      sp,sp,#4
        0x080006e2:    6868        hh      LDR      r0,[r5,#4]
        0x080006e4:    2804        .(      CMP      r0,#4
        0x080006e6:    d102        ..      BNE      0x80006ee ; dc_command + 22
        0x080006e8:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x080006ea:    2804        .(      CMP      r0,#4
        0x080006ec:    d012        ..      BEQ      0x8000714 ; dc_command + 60
        0x080006ee:    2700        .'      MOVS     r7,#0
        0x080006f0:    4630        0F      MOV      r0,r6
        0x080006f2:    f7ffffdd    ....    BL       dc_both_still ; 0x80006b0
        0x080006f6:    4680        .F      MOV      r8,r0
        0x080006f8:    9802        ..      LDR      r0,[sp,#8]
        0x080006fa:    f04f0900    O...    MOV      r9,#0
        0x080006fe:    f8104b01    ...K    LDRB     r4,[r0],#1
        0x08000702:    9002        ..      STR      r0,[sp,#8]
        0x08000704:    2c4a        J,      CMP      r4,#0x4a
        0x08000706:    d007        ..      BEQ      0x8000718 ; dc_command + 64
        0x08000708:    2101        .!      MOVS     r1,#1
        0x0800070a:    2c48        H,      CMP      r4,#0x48
        0x0800070c:    d02b        +.      BEQ      0x8000766 ; dc_command + 142
        0x0800070e:    2c47        G,      CMP      r4,#0x47
        0x08000710:    d031        1.      BEQ      0x8000776 ; dc_command + 158
        0x08000712:    e046        F.      B        0x80007a2 ; dc_command + 202
        0x08000714:    2701        .'      MOVS     r7,#1
        0x08000716:    e7eb        ..      B        0x80006f0 ; dc_command + 24
        0x08000718:    6828        (h      LDR      r0,[r5,#0]
        0x0800071a:    b3a8        ..      CBZ      r0,0x8000788 ; dc_command + 176
        0x0800071c:    6868        hh      LDR      r0,[r5,#4]
        0x0800071e:    b108        ..      CBZ      r0,0x8000724 ; dc_command + 76
        0x08000720:    2801        .(      CMP      r0,#1
        0x08000722:    d13e        >.      BNE      0x80007a2 ; dc_command + 202
        0x08000724:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x08000726:    b108        ..      CBZ      r0,0x800072c ; dc_command + 84
        0x08000728:    2801        .(      CMP      r0,#1
        0x0800072a:    d13a        :.      BNE      0x80007a2 ; dc_command + 202
        0x0800072c:    4630        0F      MOV      r0,r6
        0x0800072e:    f000f9d5    ....    BL       dc_open ; 0x8000adc
        0x08000732:    b348        H.      CBZ      r0,0x8000788 ; dc_command + 176
        0x08000734:    4669        iF      MOV      r1,sp
        0x08000736:    a802        ..      ADD      r0,sp,#8
        0x08000738:    f000f9a8    ....    BL       dc_number ; 0x8000a8c
        0x0800073c:    b320         .      CBZ      r0,0x8000788 ; dc_command + 176
        0x0800073e:    9802        ..      LDR      r0,[sp,#8]
        0x08000740:    7800        .x      LDRB     r0,[r0,#0]
        0x08000742:    bb08        ..      CBNZ     r0,0x8000788 ; dc_command + 176
        0x08000744:    9800        ..      LDR      r0,[sp,#0]
        0x08000746:    f7ffffaf    ....    BL       dc_abs ; 0x80006a8
        0x0800074a:    f5b07f61    ..a.    CMP      r0,#0x384
        0x0800074e:    dc28        (.      BGT      0x80007a2 ; dc_command + 202
        0x08000750:    6868        hh      LDR      r0,[r5,#4]
        0x08000752:    b908        ..      CBNZ     r0,0x8000758 ; dc_command + 128
        0x08000754:    f8c5901c    ....    STR      r9,[r5,#0x1c]
        0x08000758:    9800        ..      LDR      r0,[sp,#0]
        0x0800075a:    61a8        .a      STR      r0,[r5,#0x18]
        0x0800075c:    b100        ..      CBZ      r0,0x8000760 ; dc_command + 136
        0x0800075e:    2001        .       MOVS     r0,#1
        0x08000760:    6068        h`      STR      r0,[r5,#4]
        0x08000762:    e8bd83fe    ....    POP      {r1-r9,pc}
        0x08000766:    7800        .x      LDRB     r0,[r0,#0]
        0x08000768:    b970        p.      CBNZ     r0,0x8000788 ; dc_command + 176
        0x0800076a:    6828        (h      LDR      r0,[r5,#0]
        0x0800076c:    b160        `.      CBZ      r0,0x8000788 ; dc_command + 176
        0x0800076e:    6868        hh      LDR      r0,[r5,#4]
        0x08000770:    b950        P.      CBNZ     r0,0x8000788 ; dc_command + 176
        0x08000772:    67a9        .g      STR      r1,[r5,#0x78]
        0x08000774:    e7f5        ..      B        0x8000762 ; dc_command + 138
        0x08000776:    7800        .x      LDRB     r0,[r0,#0]
        0x08000778:    b930        0.      CBNZ     r0,0x8000788 ; dc_command + 176
        0x0800077a:    6828        (h      LDR      r0,[r5,#0]
        0x0800077c:    b120         .      CBZ      r0,0x8000788 ; dc_command + 176
        0x0800077e:    6fe8        .o      LDR      r0,[r5,#0x7c]
        0x08000780:    b118        ..      CBZ      r0,0x800078a ; dc_command + 178
        0x08000782:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x08000786:    e7ec        ..      B        0x8000762 ; dc_command + 138
        0x08000788:    e00b        ..      B        0x80007a2 ; dc_command + 202
        0x0800078a:    6868        hh      LDR      r0,[r5,#4]
        0x0800078c:    b128        (.      CBZ      r0,0x800079a ; dc_command + 194
        0x0800078e:    2802        .(      CMP      r0,#2
        0x08000790:    d003        ..      BEQ      0x800079a ; dc_command + 194
        0x08000792:    2803        .(      CMP      r0,#3
        0x08000794:    d001        ..      BEQ      0x800079a ; dc_command + 194
        0x08000796:    2804        .(      CMP      r0,#4
        0x08000798:    d1e3        ..      BNE      0x8000762 ; dc_command + 138
        0x0800079a:    67e9        .g      STR      r1,[r5,#0x7c]
        0x0800079c:    2800        .(      CMP      r0,#0
        0x0800079e:    d0e8        ..      BEQ      0x8000772 ; dc_command + 154
        0x080007a0:    e7df        ..      B        0x8000762 ; dc_command + 138
        0x080007a2:    f1b80f00    ....    CMP      r8,#0
        0x080007a6:    d00e        ..      BEQ      0x80007c6 ; dc_command + 238
        0x080007a8:    9802        ..      LDR      r0,[sp,#8]
        0x080007aa:    7800        .x      LDRB     r0,[r0,#0]
        0x080007ac:    b958        X.      CBNZ     r0,0x80007c6 ; dc_command + 238
        0x080007ae:    2c43        C,      CMP      r4,#0x43
        0x080007b0:    d002        ..      BEQ      0x80007b8 ; dc_command + 224
        0x080007b2:    2c4f        O,      CMP      r4,#0x4f
        0x080007b4:    d002        ..      BEQ      0x80007bc ; dc_command + 228
        0x080007b6:    e006        ..      B        0x80007c6 ; dc_command + 238
        0x080007b8:    b9a7        ..      CBNZ     r7,0x80007e4 ; dc_command + 268
        0x080007ba:    e004        ..      B        0x80007c6 ; dc_command + 238
        0x080007bc:    b987        ..      CBNZ     r7,0x80007e0 ; dc_command + 264
        0x080007be:    6868        hh      LDR      r0,[r5,#4]
        0x080007c0:    b908        ..      CBNZ     r0,0x80007c6 ; dc_command + 238
        0x080007c2:    6af0        .j      LDR      r0,[r6,#0x2c]
        0x080007c4:    b160        `.      CBZ      r0,0x80007e0 ; dc_command + 264
        0x080007c6:    6828        (h      LDR      r0,[r5,#0]
        0x080007c8:    2800        .(      CMP      r0,#0
        0x080007ca:    d0ca        ..      BEQ      0x8000762 ; dc_command + 138
        0x080007cc:    6868        hh      LDR      r0,[r5,#4]
        0x080007ce:    2804        .(      CMP      r0,#4
        0x080007d0:    d001        ..      BEQ      0x80007d6 ; dc_command + 254
        0x080007d2:    2800        .(      CMP      r0,#0
        0x080007d4:    d1c5        ..      BNE      0x8000762 ; dc_command + 138
        0x080007d6:    2c46        F,      CMP      r4,#0x46
        0x080007d8:    d00c        ..      BEQ      0x80007f4 ; dc_command + 284
        0x080007da:    2c4b        K,      CMP      r4,#0x4b
        0x080007dc:    d00a        ..      BEQ      0x80007f4 ; dc_command + 284
        0x080007de:    e011        ..      B        0x8000804 ; dc_command + 300
        0x080007e0:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x080007e4:    2c43        C,      CMP      r4,#0x43
        0x080007e6:    d003        ..      BEQ      0x80007f0 ; dc_command + 280
        0x080007e8:    2000        .       MOVS     r0,#0
        0x080007ea:    f000fa35    ..5.    BL       dc_request_grip ; 0x8000c58
        0x080007ee:    e7b8        ..      B        0x8000762 ; dc_command + 138
        0x080007f0:    2001        .       MOVS     r0,#1
        0x080007f2:    e7fa        ..      B        0x80007ea ; dc_command + 274
        0x080007f4:    9902        ..      LDR      r1,[sp,#8]
        0x080007f6:    7808        .x      LDRB     r0,[r1,#0]
        0x080007f8:    2830        0(      CMP      r0,#0x30
        0x080007fa:    d001        ..      BEQ      0x8000800 ; dc_command + 296
        0x080007fc:    2831        1(      CMP      r0,#0x31
        0x080007fe:    d101        ..      BNE      0x8000804 ; dc_command + 300
        0x08000800:    7849        Ix      LDRB     r1,[r1,#1]
        0x08000802:    b311        ..      CBZ      r1,0x800084a ; dc_command + 370
        0x08000804:    2c44        D,      CMP      r4,#0x44
        0x08000806:    d02d        -.      BEQ      0x8000864 ; dc_command + 396
        0x08000808:    2c4d        M,      CMP      r4,#0x4d
        0x0800080a:    d1aa        ..      BNE      0x8000762 ; dc_command + 138
        0x0800080c:    2f00        ./      CMP      r7,#0
        0x0800080e:    d0a8        ..      BEQ      0x8000762 ; dc_command + 138
        0x08000810:    f1b80f00    ....    CMP      r8,#0
        0x08000814:    d0a5        ..      BEQ      0x8000762 ; dc_command + 138
        0x08000816:    4630        0F      MOV      r0,r6
        0x08000818:    f000f838    ..8.    BL       dc_gripped ; 0x800088c
        0x0800081c:    2800        .(      CMP      r0,#0
        0x0800081e:    d0a0        ..      BEQ      0x8000762 ; dc_command + 138
        0x08000820:    6870        ph      LDR      r0,[r6,#4]
        0x08000822:    6de9        .m      LDR      r1,[r5,#0x5c]
        0x08000824:    4408        .D      ADD      r0,r0,r1
        0x08000826:    f7ffff3f    ..?.    BL       dc_abs ; 0x80006a8
        0x0800082a:    f5b06f87    ...o    CMP      r0,#0x438
        0x0800082e:    dc98        ..      BGT      0x8000762 ; dc_command + 138
        0x08000830:    9802        ..      LDR      r0,[sp,#8]
        0x08000832:    f000f969    ..i.    BL       dc_path ; 0x8000b08
        0x08000836:    9000        ..      STR      r0,[sp,#0]
        0x08000838:    2800        .(      CMP      r0,#0
        0x0800083a:    d092        ..      BEQ      0x8000762 ; dc_command + 138
        0x0800083c:    4601        .F      MOV      r1,r0
        0x0800083e:    4630        0F      MOV      r0,r6
        0x08000840:    f8c5907c    ..|.    STR      r9,[r5,#0x7c]
        0x08000844:    f000fa14    ....    BL       dc_start_path ; 0x8000c70
        0x08000848:    e78b        ..      B        0x8000762 ; dc_command + 138
        0x0800084a:    2c46        F,      CMP      r4,#0x46
        0x0800084c:    d006        ..      BEQ      0x800085c ; dc_command + 388
        0x0800084e:    2110        .!      MOVS     r1,#0x10
        0x08000850:    2831        1(      CMP      r0,#0x31
        0x08000852:    6da8        .m      LDR      r0,[r5,#0x58]
        0x08000854:    d004        ..      BEQ      0x8000860 ; dc_command + 392
        0x08000856:    4388        .C      BICS     r0,r0,r1
        0x08000858:    65a8        .e      STR      r0,[r5,#0x58]
        0x0800085a:    e782        ..      B        0x8000762 ; dc_command + 138
        0x0800085c:    2108        .!      MOVS     r1,#8
        0x0800085e:    e7f7        ..      B        0x8000850 ; dc_command + 376
        0x08000860:    4308        .C      ORRS     r0,r0,r1
        0x08000862:    e7f9        ..      B        0x8000858 ; dc_command + 384
        0x08000864:    4669        iF      MOV      r1,sp
        0x08000866:    a802        ..      ADD      r0,sp,#8
        0x08000868:    f000f910    ....    BL       dc_number ; 0x8000a8c
        0x0800086c:    2800        .(      CMP      r0,#0
        0x0800086e:    d08a        ..      BEQ      0x8000786 ; dc_command + 174
        0x08000870:    9802        ..      LDR      r0,[sp,#8]
        0x08000872:    7800        .x      LDRB     r0,[r0,#0]
        0x08000874:    2800        .(      CMP      r0,#0
        0x08000876:    d186        ..      BNE      0x8000786 ; dc_command + 174
        0x08000878:    9800        ..      LDR      r0,[sp,#0]
        0x0800087a:    f7ffff15    ....    BL       dc_abs ; 0x80006a8
        0x0800087e:    285a        Z(      CMP      r0,#0x5a
        0x08000880:    dc8e        ..      BGT      0x80007a0 ; dc_command + 200
        0x08000882:    9800        ..      LDR      r0,[sp,#0]
        0x08000884:    65e8        .e      STR      r0,[r5,#0x5c]
        0x08000886:    e76c        l.      B        0x8000762 ; dc_command + 138
    $d
        0x08000888:    2000012c    ,..     DCD    536871212
    $t
    i.dc_gripped
    dc_gripped
        0x0800088c:    4908        .I      LDR      r1,[pc,#32] ; [0x80008b0] = 0x2000012c
        0x0800088e:    6d09        .m      LDR      r1,[r1,#0x50]
        0x08000890:    b159        Y.      CBZ      r1,0x80008aa ; dc_gripped + 30
        0x08000892:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000894:    b149        I.      CBZ      r1,0x80008aa ; dc_gripped + 30
        0x08000896:    6941        Ai      LDR      r1,[r0,#0x14]
        0x08000898:    b939        9.      CBNZ     r1,0x80008aa ; dc_gripped + 30
        0x0800089a:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x0800089c:    b129        ).      CBZ      r1,0x80008aa ; dc_gripped + 30
        0x0800089e:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x080008a2:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x080008a6:    2801        .(      CMP      r0,#1
        0x080008a8:    d000        ..      BEQ      0x80008ac ; dc_gripped + 32
        0x080008aa:    2000        .       MOVS     r0,#0
        0x080008ac:    4770        pG      BX       lr
    $d
        0x080008ae:    0000        ..      DCW    0
        0x080008b0:    2000012c    ,..     DCD    536871212
    $t
    i.dc_lock
    dc_lock
        0x080008b4:    490b        .I      LDR      r1,[pc,#44] ; [0x80008e4] = 0x2000012c
        0x080008b6:    684a        Jh      LDR      r2,[r1,#4]
        0x080008b8:    2a06        .*      CMP      r2,#6
        0x080008ba:    d000        ..      BEQ      0x80008be ; dc_lock + 10
        0x080008bc:    6088        .`      STR      r0,[r1,#8]
        0x080008be:    2006        .       MOVS     r0,#6
        0x080008c0:    6048        H`      STR      r0,[r1,#4]
        0x080008c2:    2000        .       MOVS     r0,#0
        0x080008c4:    6548        He      STR      r0,[r1,#0x54]
        0x080008c6:    6608        .f      STR      r0,[r1,#0x60]
        0x080008c8:    f8c100a4    ....    STR      r0,[r1,#0xa4]
        0x080008cc:    f8c100b0    ....    STR      r0,[r1,#0xb0]
        0x080008d0:    6188        .a      STR      r0,[r1,#0x18]
        0x080008d2:    6748        Hg      STR      r0,[r1,#0x74]
        0x080008d4:    6708        .g      STR      r0,[r1,#0x70]
        0x080008d6:    66c8        .f      STR      r0,[r1,#0x6c]
        0x080008d8:    6688        .f      STR      r0,[r1,#0x68]
        0x080008da:    6648        Hf      STR      r0,[r1,#0x64]
        0x080008dc:    67c8        .g      STR      r0,[r1,#0x7c]
        0x080008de:    6788        .g      STR      r0,[r1,#0x78]
        0x080008e0:    4770        pG      BX       lr
    $d
        0x080008e2:    0000        ..      DCW    0
        0x080008e4:    2000012c    ,..     DCD    536871212
    $t
    i.dc_motion
    dc_motion
        0x080008e8:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x080008ec:    4e66        fN      LDR      r6,[pc,#408] ; [0x8000a88] = 0x2000012c
        0x080008ee:    4605        .F      MOV      r5,r0
        0x080008f0:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x080008f4:    6a41        Aj      LDR      r1,[r0,#0x24]
        0x080008f6:    6832        2h      LDR      r2,[r6,#0]
        0x080008f8:    6840        @h      LDR      r0,[r0,#4]
        0x080008fa:    b10a        ..      CBZ      r2,0x8000900 ; dc_motion + 24
        0x080008fc:    1a08        ..      SUBS     r0,r1,r0
        0x080008fe:    e000        ..      B        0x8000902 ; dc_motion + 26
        0x08000900:    1a40        @.      SUBS     r0,r0,r1
        0x08000902:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x08000904:    1a40        @.      SUBS     r0,r0,r1
        0x08000906:    4681        .F      MOV      r9,r0
        0x08000908:    f7fffece    ....    BL       dc_abs ; 0x80006a8
        0x0800090c:    f04f0b00    O...    MOV      r11,#0
        0x08000910:    2826        &(      CMP      r0,#0x26
        0x08000912:    dd02        ..      BLE      0x800091a ; dc_motion + 50
        0x08000914:    2001        .       MOVS     r0,#1
        0x08000916:    6670        pf      STR      r0,[r6,#0x64]
        0x08000918:    e00b        ..      B        0x8000932 ; dc_motion + 74
        0x0800091a:    4648        HF      MOV      r0,r9
        0x0800091c:    f7fffec4    ....    BL       dc_abs ; 0x80006a8
        0x08000920:    2816        .(      CMP      r0,#0x16
        0x08000922:    dc02        ..      BGT      0x800092a ; dc_motion + 66
        0x08000924:    f8c6b064    ..d.    STR      r11,[r6,#0x64]
        0x08000928:    e001        ..      B        0x800092e ; dc_motion + 70
        0x0800092a:    6e70        pn      LDR      r0,[r6,#0x64]
        0x0800092c:    b908        ..      CBNZ     r0,0x8000932 ; dc_motion + 74
        0x0800092e:    6960        `i      LDR      r0,[r4,#0x14]
        0x08000930:    b100        ..      CBZ      r0,0x8000934 ; dc_motion + 76
        0x08000932:    2001        .       MOVS     r0,#1
        0x08000934:    66b0        .f      STR      r0,[r6,#0x68]
        0x08000936:    4648        HF      MOV      r0,r9
        0x08000938:    f7fffeb6    ....    BL       dc_abs ; 0x80006a8
        0x0800093c:    2826        &(      CMP      r0,#0x26
        0x0800093e:    dd02        ..      BLE      0x8000946 ; dc_motion + 94
        0x08000940:    6f30        0o      LDR      r0,[r6,#0x70]
        0x08000942:    1c40        @.      ADDS     r0,r0,#1
        0x08000944:    e000        ..      B        0x8000948 ; dc_motion + 96
        0x08000946:    2000        .       MOVS     r0,#0
        0x08000948:    6730        0g      STR      r0,[r6,#0x70]
        0x0800094a:    28dc        .(      CMP      r0,#0xdc
        0x0800094c:    db01        ..      BLT      0x8000952 ; dc_motion + 106
        0x0800094e:    2007        .       MOVS     r0,#7
        0x08000950:    e01b        ..      B        0x800098a ; dc_motion + 162
        0x08000952:    6830        0h      LDR      r0,[r6,#0]
        0x08000954:    b118        ..      CBZ      r0,0x800095e ; dc_motion + 118
        0x08000956:    f000f917    ....    BL       dc_plan ; 0x8000b88
        0x0800095a:    6e30        0n      LDR      r0,[r6,#0x60]
        0x0800095c:    e003        ..      B        0x8000966 ; dc_motion + 126
        0x0800095e:    6820         h      LDR      r0,[r4,#0]
        0x08000960:    6df1        .m      LDR      r1,[r6,#0x5c]
        0x08000962:    4408        .D      ADD      r0,r0,r1
        0x08000964:    6630        0f      STR      r0,[r6,#0x60]
        0x08000966:    6869        ih      LDR      r1,[r5,#4]
        0x08000968:    eba00801    ....    SUB      r8,r0,r1
        0x0800096c:    6830        0h      LDR      r0,[r6,#0]
        0x0800096e:    b138        8.      CBZ      r0,0x8000980 ; dc_motion + 152
        0x08000970:    4640        @F      MOV      r0,r8
        0x08000972:    f7fffe99    ....    BL       dc_abs ; 0x80006a8
        0x08000976:    282d        -(      CMP      r0,#0x2d
        0x08000978:    dd02        ..      BLE      0x8000980 ; dc_motion + 152
        0x0800097a:    6f70        po      LDR      r0,[r6,#0x74]
        0x0800097c:    1c40        @.      ADDS     r0,r0,#1
        0x0800097e:    e000        ..      B        0x8000982 ; dc_motion + 154
        0x08000980:    2000        .       MOVS     r0,#0
        0x08000982:    6770        pg      STR      r0,[r6,#0x74]
        0x08000984:    28b4        .(      CMP      r0,#0xb4
        0x08000986:    db04        ..      BLT      0x8000992 ; dc_motion + 170
        0x08000988:    2008        .       MOVS     r0,#8
        0x0800098a:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x0800098e:    f7ffbf91    ....    B.W      dc_lock ; 0x80008b4
        0x08000992:    6831        1h      LDR      r1,[r6,#0]
        0x08000994:    b111        ..      CBZ      r1,0x800099c ; dc_motion + 180
        0x08000996:    f8d600b0    ....    LDR      r0,[r6,#0xb0]
        0x0800099a:    e006        ..      B        0x80009aa ; dc_motion + 194
        0x0800099c:    f8960058    ..X.    LDRB     r0,[r6,#0x58]
        0x080009a0:    0700        ..      LSLS     r0,r0,#28
        0x080009a2:    d501        ..      BPL      0x80009a8 ; dc_motion + 192
        0x080009a4:    6860        `h      LDR      r0,[r4,#4]
        0x080009a6:    e000        ..      B        0x80009aa ; dc_motion + 194
        0x080009a8:    2000        .       MOVS     r0,#0
        0x080009aa:    f8962058    ..X     LDRB     r2,[r6,#0x58]
        0x080009ae:    06d2        ..      LSLS     r2,r2,#27
        0x080009b0:    d507        ..      BPL      0x80009c2 ; dc_motion + 218
        0x080009b2:    b109        ..      CBZ      r1,0x80009b8 ; dc_motion + 208
        0x080009b4:    270a        .'      MOVS     r7,#0xa
        0x080009b6:    e001        ..      B        0x80009bc ; dc_motion + 212
        0x080009b8:    f06f0709    o...    MVN      r7,#9
        0x080009bc:    fb07f709    ....    MUL      r7,r7,r9
        0x080009c0:    e000        ..      B        0x80009c4 ; dc_motion + 220
        0x080009c2:    2700        .'      MOVS     r7,#0
        0x080009c4:    6cf1        .l      LDR      r1,[r6,#0x4c]
        0x080009c6:    ebc002c0    ....    RSB      r2,r0,r0,LSL #3
        0x080009ca:    eba10181    ....    SUB      r1,r1,r1,LSL #2
        0x080009ce:    eb010242    ..B.    ADD      r2,r1,r2,LSL #1
        0x080009d2:    210a        .!      MOVS     r1,#0xa
        0x080009d4:    fb92f2f1    ....    SDIV     r2,r2,r1
        0x080009d8:    eb080148    ..H.    ADD      r1,r8,r8,LSL #1
        0x080009dc:    46b2        .F      MOV      r10,r6
        0x080009de:    eb0201c1    ....    ADD      r1,r2,r1,LSL #3
        0x080009e2:    19ce        ..      ADDS     r6,r1,r7
        0x080009e4:    b950        P.      CBNZ     r0,0x80009fc ; dc_motion + 276
        0x080009e6:    4640        @F      MOV      r0,r8
        0x080009e8:    f7fffe5e    ..^.    BL       dc_abs ; 0x80006a8
        0x080009ec:    2801        .(      CMP      r0,#1
        0x080009ee:    dc05        ..      BGT      0x80009fc ; dc_motion + 276
        0x080009f0:    4638        8F      MOV      r0,r7
        0x080009f2:    f7fffe59    ..Y.    BL       dc_abs ; 0x80006a8
        0x080009f6:    2814        .(      CMP      r0,#0x14
        0x080009f8:    dc00        ..      BGT      0x80009fc ; dc_motion + 276
        0x080009fa:    2600        .&      MOVS     r6,#0
        0x080009fc:    f8da0068    ..h.    LDR      r0,[r10,#0x68]
        0x08000a00:    4657        WF      MOV      r7,r10
        0x08000a02:    b108        ..      CBZ      r0,0x8000a08 ; dc_motion + 288
        0x08000a04:    21e6        .!      MOVS     r1,#0xe6
        0x08000a06:    e001        ..      B        0x8000a0c ; dc_motion + 292
        0x08000a08:    f24031b6    @..1    MOV      r1,#0x3b6
        0x08000a0c:    4630        0F      MOV      r0,r6
        0x08000a0e:    f7fffe5c    ..\.    BL       dc_bound ; 0x80006ca
        0x08000a12:    61b8        .a      STR      r0,[r7,#0x18]
        0x08000a14:    6838        8h      LDR      r0,[r7,#0]
        0x08000a16:    2800        .(      CMP      r0,#0
        0x08000a18:    d031        1.      BEQ      0x8000a7e ; dc_motion + 406
        0x08000a1a:    e9d7012a    ..*.    LDRD     r0,r1,[r7,#0xa8]
        0x08000a1e:    eb0700c0    ....    ADD      r0,r7,r0,LSL #3
        0x08000a22:    f8d00084    ....    LDR      r0,[r0,#0x84]
        0x08000a26:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x08000a2a:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x08000a2e:    ebb10fc0    ....    CMP      r1,r0,LSL #3
        0x08000a32:    d124        $.      BNE      0x8000a7e ; dc_motion + 406
        0x08000a34:    4640        @F      MOV      r0,r8
        0x08000a36:    f7fffe37    ..7.    BL       dc_abs ; 0x80006a8
        0x08000a3a:    2801        .(      CMP      r0,#1
        0x08000a3c:    dc1f        ..      BGT      0x8000a7e ; dc_motion + 406
        0x08000a3e:    4648        HF      MOV      r0,r9
        0x08000a40:    f7fffe32    ..2.    BL       dc_abs ; 0x80006a8
        0x08000a44:    2801        .(      CMP      r0,#1
        0x08000a46:    dc1a        ..      BGT      0x8000a7e ; dc_motion + 406
        0x08000a48:    f000f9e6    ....    BL       dc_still ; 0x8000e18
        0x08000a4c:    2800        .(      CMP      r0,#0
        0x08000a4e:    d016        ..      BEQ      0x8000a7e ; dc_motion + 406
        0x08000a50:    6a28        (j      LDR      r0,[r5,#0x20]
        0x08000a52:    2800        .(      CMP      r0,#0
        0x08000a54:    d013        ..      BEQ      0x8000a7e ; dc_motion + 406
        0x08000a56:    68a0        .h      LDR      r0,[r4,#8]
        0x08000a58:    2805        .(      CMP      r0,#5
        0x08000a5a:    d110        ..      BNE      0x8000a7e ; dc_motion + 406
        0x08000a5c:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000a60:    0680        ..      LSLS     r0,r0,#26
        0x08000a62:    d50c        ..      BPL      0x8000a7e ; dc_motion + 406
        0x08000a64:    f8d700a8    ....    LDR      r0,[r7,#0xa8]
        0x08000a68:    1c40        @.      ADDS     r0,r0,#1
        0x08000a6a:    f8c700a8    ....    STR      r0,[r7,#0xa8]
        0x08000a6e:    f8d710a4    ....    LDR      r1,[r7,#0xa4]
        0x08000a72:    4288        .B      CMP      r0,r1
        0x08000a74:    d103        ..      BNE      0x8000a7e ; dc_motion + 406
        0x08000a76:    6ff8        .o      LDR      r0,[r7,#0x7c]
        0x08000a78:    b118        ..      CBZ      r0,0x8000a82 ; dc_motion + 410
        0x08000a7a:    f8c7b0a8    ....    STR      r11,[r7,#0xa8]
        0x08000a7e:    e8bd9ff0    ....    POP      {r4-r12,pc}
        0x08000a82:    2004        .       MOVS     r0,#4
        0x08000a84:    6078        x`      STR      r0,[r7,#4]
        0x08000a86:    e7fa        ..      B        0x8000a7e ; dc_motion + 406
    $d
        0x08000a88:    2000012c    ,..     DCD    536871212
    $t
    i.dc_number
    dc_number
        0x08000a8c:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08000a8e:    6802        .h      LDR      r2,[r0,#0]
        0x08000a90:    2300        .#      MOVS     r3,#0
        0x08000a92:    7814        .x      LDRB     r4,[r2,#0]
        0x08000a94:    2c2d        -,      CMP      r4,#0x2d
        0x08000a96:    d015        ..      BEQ      0x8000ac4 ; dc_number + 56
        0x08000a98:    2600        .&      MOVS     r6,#0
        0x08000a9a:    2400        .$      MOVS     r4,#0
        0x08000a9c:    b106        ..      CBZ      r6,0x8000aa0 ; dc_number + 20
        0x08000a9e:    1c52        R.      ADDS     r2,r2,#1
        0x08000aa0:    f06f072f    o./.    MVN      r7,#0x2f
        0x08000aa4:    7815        .x      LDRB     r5,[r2,#0]
        0x08000aa6:    f1a50c30    ..0.    SUB      r12,r5,#0x30
        0x08000aaa:    f1bc0f09    ....    CMP      r12,#9
        0x08000aae:    d80b        ..      BHI      0x8000ac8 ; dc_number + 60
        0x08000ab0:    1c64        d.      ADDS     r4,r4,#1
        0x08000ab2:    2c04        .,      CMP      r4,#4
        0x08000ab4:    dc0f        ..      BGT      0x8000ad6 ; dc_number + 74
        0x08000ab6:    eb030383    ....    ADD      r3,r3,r3,LSL #2
        0x08000aba:    eb070343    ..C.    ADD      r3,r7,r3,LSL #1
        0x08000abe:    442b        +D      ADD      r3,r3,r5
        0x08000ac0:    1c52        R.      ADDS     r2,r2,#1
        0x08000ac2:    e7ef        ..      B        0x8000aa4 ; dc_number + 24
        0x08000ac4:    2601        .&      MOVS     r6,#1
        0x08000ac6:    e7e8        ..      B        0x8000a9a ; dc_number + 14
        0x08000ac8:    b12c        ,.      CBZ      r4,0x8000ad6 ; dc_number + 74
        0x08000aca:    6002        .`      STR      r2,[r0,#0]
        0x08000acc:    b106        ..      CBZ      r6,0x8000ad0 ; dc_number + 68
        0x08000ace:    425b        [B      RSBS     r3,r3,#0
        0x08000ad0:    2001        .       MOVS     r0,#1
        0x08000ad2:    600b        .`      STR      r3,[r1,#0]
        0x08000ad4:    bdf0        ..      POP      {r4-r7,pc}
        0x08000ad6:    2000        .       MOVS     r0,#0
        0x08000ad8:    bdf0        ..      POP      {r4-r7,pc}
        0x08000ada:    0000        ..      MOVS     r0,r0
    i.dc_open
    dc_open
        0x08000adc:    4909        .I      LDR      r1,[pc,#36] ; [0x8000b04] = 0x2000012c
        0x08000ade:    6d09        .m      LDR      r1,[r1,#0x50]
        0x08000ae0:    b959        Y.      CBNZ     r1,0x8000afa ; dc_open + 30
        0x08000ae2:    6941        Ai      LDR      r1,[r0,#0x14]
        0x08000ae4:    b149        I.      CBZ      r1,0x8000afa ; dc_open + 30
        0x08000ae6:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000ae8:    b939        9.      CBNZ     r1,0x8000afa ; dc_open + 30
        0x08000aea:    6b41        Ak      LDR      r1,[r0,#0x34]
        0x08000aec:    b929        ).      CBNZ     r1,0x8000afa ; dc_open + 30
        0x08000aee:    f8900044    ..D.    LDRB     r0,[r0,#0x44]
        0x08000af2:    f3c00041    ..A.    UBFX     r0,r0,#1,#2
        0x08000af6:    2802        .(      CMP      r0,#2
        0x08000af8:    d001        ..      BEQ      0x8000afe ; dc_open + 34
        0x08000afa:    2000        .       MOVS     r0,#0
        0x08000afc:    4770        pG      BX       lr
        0x08000afe:    2001        .       MOVS     r0,#1
        0x08000b00:    4770        pG      BX       lr
    $d
        0x08000b02:    0000        ..      DCW    0
        0x08000b04:    2000012c    ,..     DCD    536871212
    $t
    i.dc_path
    dc_path
        0x08000b08:    b571        q.      PUSH     {r0,r4-r6,lr}
        0x08000b0a:    4d1e        .M      LDR      r5,[pc,#120] ; [0x8000b84] = 0x2000012c
        0x08000b0c:    b083        ..      SUB      sp,sp,#0xc
        0x08000b0e:    2400        .$      MOVS     r4,#0
        0x08000b10:    f44f6687    O..f    MOV      r6,#0x438
        0x08000b14:    4669        iF      MOV      r1,sp
        0x08000b16:    a803        ..      ADD      r0,sp,#0xc
        0x08000b18:    f7ffffb8    ....    BL       dc_number ; 0x8000a8c
        0x08000b1c:    b378        x.      CBZ      r0,0x8000b7e ; dc_path + 118
        0x08000b1e:    9800        ..      LDR      r0,[sp,#0]
        0x08000b20:    f7fffdc2    ....    BL       dc_abs ; 0x80006a8
        0x08000b24:    42b0        .B      CMP      r0,r6
        0x08000b26:    dc2a        *.      BGT      0x8000b7e ; dc_path + 118
        0x08000b28:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x08000b2a:    9900        ..      LDR      r1,[sp,#0]
        0x08000b2c:    4408        .D      ADD      r0,r0,r1
        0x08000b2e:    f7fffdbb    ....    BL       dc_abs ; 0x80006a8
        0x08000b32:    42b0        .B      CMP      r0,r6
        0x08000b34:    dc23        #.      BGT      0x8000b7e ; dc_path + 118
        0x08000b36:    9803        ..      LDR      r0,[sp,#0xc]
        0x08000b38:    f8101b01    ....    LDRB     r1,[r0],#1
        0x08000b3c:    9003        ..      STR      r0,[sp,#0xc]
        0x08000b3e:    292c        ,)      CMP      r1,#0x2c
        0x08000b40:    d11d        ..      BNE      0x8000b7e ; dc_path + 118
        0x08000b42:    a901        ..      ADD      r1,sp,#4
        0x08000b44:    a803        ..      ADD      r0,sp,#0xc
        0x08000b46:    f7ffffa1    ....    BL       dc_number ; 0x8000a8c
        0x08000b4a:    b1c0        ..      CBZ      r0,0x8000b7e ; dc_path + 118
        0x08000b4c:    9801        ..      LDR      r0,[sp,#4]
        0x08000b4e:    281e        .(      CMP      r0,#0x1e
        0x08000b50:    db15        ..      BLT      0x8000b7e ; dc_path + 118
        0x08000b52:    f5b07f16    ....    CMP      r0,#0x258
        0x08000b56:    dc12        ..      BGT      0x8000b7e ; dc_path + 118
        0x08000b58:    eb0501c4    ....    ADD      r1,r5,r4,LSL #3
        0x08000b5c:    9a00        ..      LDR      r2,[sp,#0]
        0x08000b5e:    e9c12021    ..!     STRD     r2,r0,[r1,#0x84]
        0x08000b62:    9903        ..      LDR      r1,[sp,#0xc]
        0x08000b64:    7808        .x      LDRB     r0,[r1,#0]
        0x08000b66:    b120         .      CBZ      r0,0x8000b72 ; dc_path + 106
        0x08000b68:    1c49        I.      ADDS     r1,r1,#1
        0x08000b6a:    9103        ..      STR      r1,[sp,#0xc]
        0x08000b6c:    283b        ;(      CMP      r0,#0x3b
        0x08000b6e:    d106        ..      BNE      0x8000b7e ; dc_path + 118
        0x08000b70:    e002        ..      B        0x8000b78 ; dc_path + 112
        0x08000b72:    1c60        `.      ADDS     r0,r4,#1
        0x08000b74:    b004        ..      ADD      sp,sp,#0x10
        0x08000b76:    bd70        p.      POP      {r4-r6,pc}
        0x08000b78:    1c64        d.      ADDS     r4,r4,#1
        0x08000b7a:    2c04        .,      CMP      r4,#4
        0x08000b7c:    dbca        ..      BLT      0x8000b14 ; dc_path + 12
        0x08000b7e:    2000        .       MOVS     r0,#0
        0x08000b80:    e7f8        ..      B        0x8000b74 ; dc_path + 108
    $d
        0x08000b82:    0000        ..      DCW    0
        0x08000b84:    2000012c    ,..     DCD    536871212
    $t
    i.dc_plan
    dc_plan
        0x08000b88:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08000b8c:    4d30        0M      LDR      r5,[pc,#192] ; [0x8000c50] = 0x2000012c
        0x08000b8e:    f8d500a8    ....    LDR      r0,[r5,#0xa8]
        0x08000b92:    f8d510ac    ....    LDR      r1,[r5,#0xac]
        0x08000b96:    eb0506c0    ....    ADD      r6,r5,r0,LSL #3
        0x08000b9a:    f8560f84    V...    LDR      r0,[r6,#0x84]!
        0x08000b9e:    eb000240    ..@.    ADD      r2,r0,r0,LSL #1
        0x08000ba2:    ebc210c0    ....    RSB      r0,r2,r0,LSL #7
        0x08000ba6:    ebc108c0    ....    RSB      r8,r1,r0,LSL #3
        0x08000baa:    4628        (F      MOV      r0,r5
        0x08000bac:    6ea9        .n      LDR      r1,[r5,#0x68]
        0x08000bae:    f8d020a8    ...     LDR      r2,[r0,#0xa8]
        0x08000bb2:    eb0000c2    ....    ADD      r0,r0,r2,LSL #3
        0x08000bb6:    f8d07088    ...p    LDR      r7,[r0,#0x88]
        0x08000bba:    b111        ..      CBZ      r1,0x8000bc2 ; dc_plan + 58
        0x08000bbc:    2fa0        ./      CMP      r7,#0xa0
        0x08000bbe:    dd00        ..      BLE      0x8000bc2 ; dc_plan + 58
        0x08000bc0:    27a0        .'      MOVS     r7,#0xa0
        0x08000bc2:    f8d500b0    ....    LDR      r0,[r5,#0xb0]
        0x08000bc6:    f7fffd6f    ..o.    BL       dc_abs ; 0x80006a8
        0x08000bca:    4604        .F      MOV      r4,r0
        0x08000bcc:    4640        @F      MOV      r0,r8
        0x08000bce:    f7fffd6b    ..k.    BL       dc_abs ; 0x80006a8
        0x08000bd2:    eb000140    ..@.    ADD      r1,r0,r0,LSL #1
        0x08000bd6:    fb04f004    ....    MUL      r0,r4,r4
        0x08000bda:    ebb00f41    ..A.    CMP      r0,r1,LSL #1
        0x08000bde:    da01        ..      BGE      0x8000be4 ; dc_plan + 92
        0x08000be0:    42bc        .B      CMP      r4,r7
        0x08000be2:    dd05        ..      BLE      0x8000bf0 ; dc_plan + 104
        0x08000be4:    2c03        .,      CMP      r4,#3
        0x08000be6:    dd01        ..      BLE      0x8000bec ; dc_plan + 100
        0x08000be8:    1ee4        ..      SUBS     r4,r4,#3
        0x08000bea:    e006        ..      B        0x8000bfa ; dc_plan + 114
        0x08000bec:    2400        .$      MOVS     r4,#0
        0x08000bee:    e004        ..      B        0x8000bfa ; dc_plan + 114
        0x08000bf0:    4639        9F      MOV      r1,r7
        0x08000bf2:    1ce0        ..      ADDS     r0,r4,#3
        0x08000bf4:    f7fffd69    ..i.    BL       dc_bound ; 0x80006ca
        0x08000bf8:    4604        .F      MOV      r4,r0
        0x08000bfa:    4640        @F      MOV      r0,r8
        0x08000bfc:    f7fffd54    ..T.    BL       dc_abs ; 0x80006a8
        0x08000c00:    42a0        .B      CMP      r0,r4
        0x08000c02:    dc0b        ..      BGT      0x8000c1c ; dc_plan + 148
        0x08000c04:    6830        0h      LDR      r0,[r6,#0]
        0x08000c06:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000c0a:    4348        HC      MULS     r0,r1,r0
        0x08000c0c:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000c10:    2000        .       MOVS     r0,#0
        0x08000c12:    f8c500b0    ....    STR      r0,[r5,#0xb0]
        0x08000c16:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000c1a:    e00a        ..      B        0x8000c32 ; dc_plan + 170
        0x08000c1c:    f1b80f00    ....    CMP      r8,#0
        0x08000c20:    da00        ..      BGE      0x8000c24 ; dc_plan + 156
        0x08000c22:    4264        dB      RSBS     r4,r4,#0
        0x08000c24:    f8c540b0    ...@    STR      r4,[r5,#0xb0]
        0x08000c28:    f8d500ac    ....    LDR      r0,[r5,#0xac]
        0x08000c2c:    4420         D      ADD      r0,r0,r4
        0x08000c2e:    f8c500ac    ....    STR      r0,[r5,#0xac]
        0x08000c32:    2800        .(      CMP      r0,#0
        0x08000c34:    da01        ..      BGE      0x8000c3a ; dc_plan + 178
        0x08000c36:    4907        .I      LDR      r1,[pc,#28] ; [0x8000c54] = 0xfffffe0c
        0x08000c38:    e001        ..      B        0x8000c3e ; dc_plan + 182
        0x08000c3a:    f44f71fa    O..q    MOV      r1,#0x1f4
        0x08000c3e:    4408        .D      ADD      r0,r0,r1
        0x08000c40:    f44f717a    O.zq    MOV      r1,#0x3e8
        0x08000c44:    fb90f0f1    ....    SDIV     r0,r0,r1
        0x08000c48:    6628        (f      STR      r0,[r5,#0x60]
        0x08000c4a:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08000c4e:    0000        ..      DCW    0
        0x08000c50:    2000012c    ,..     DCD    536871212
        0x08000c54:    fffffe0c    ....    DCD    4294966796
    $t
    i.dc_request_grip
    dc_request_grip
        0x08000c58:    4904        .I      LDR      r1,[pc,#16] ; [0x8000c6c] = 0x2000012c
        0x08000c5a:    6d0a        .m      LDR      r2,[r1,#0x50]
        0x08000c5c:    4282        .B      CMP      r2,r0
        0x08000c5e:    d003        ..      BEQ      0x8000c68 ; dc_request_grip + 16
        0x08000c60:    6508        .e      STR      r0,[r1,#0x50]
        0x08000c62:    f2475030    G.0P    MOV      r0,#0x7530
        0x08000c66:    6548        He      STR      r0,[r1,#0x54]
        0x08000c68:    4770        pG      BX       lr
    $d
        0x08000c6a:    0000        ..      DCW    0
        0x08000c6c:    2000012c    ,..     DCD    536871212
    $t
    i.dc_start_path
    dc_start_path
        0x08000c70:    4a07        .J      LDR      r2,[pc,#28] ; [0x8000c90] = 0x2000012c
        0x08000c72:    2305        .#      MOVS     r3,#5
        0x08000c74:    6053        S`      STR      r3,[r2,#4]
        0x08000c76:    6840        @h      LDR      r0,[r0,#4]
        0x08000c78:    f44f737a    O.zs    MOV      r3,#0x3e8
        0x08000c7c:    4358        XC      MULS     r0,r3,r0
        0x08000c7e:    f8c200ac    ....    STR      r0,[r2,#0xac]
        0x08000c82:    2000        .       MOVS     r0,#0
        0x08000c84:    f8c200b0    ....    STR      r0,[r2,#0xb0]
        0x08000c88:    e9c21029    ..).    STRD     r1,r0,[r2,#0xa4]
        0x08000c8c:    4770        pG      BX       lr
    $d
        0x08000c8e:    0000        ..      DCW    0
        0x08000c90:    2000012c    ,..     DCD    536871212
    $t
    i.dc_step
    dc_step
        0x08000c94:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08000c98:    4d5e        ^M      LDR      r5,[pc,#376] ; [0x8000e14] = 0x2000012c
        0x08000c9a:    4607        .F      MOV      r7,r0
        0x08000c9c:    f1000424    ..$.    ADD      r4,r0,#0x24
        0x08000ca0:    4628        (F      MOV      r0,r5
        0x08000ca2:    4689        .F      MOV      r9,r1
        0x08000ca4:    6829        )h      LDR      r1,[r5,#0]
        0x08000ca6:    6840        @h      LDR      r0,[r0,#4]
        0x08000ca8:    f04f0804    O...    MOV      r8,#4
        0x08000cac:    2600        .&      MOVS     r6,#0
        0x08000cae:    b969        i.      CBNZ     r1,0x8000ccc ; dc_step + 56
        0x08000cb0:    6a39        9j      LDR      r1,[r7,#0x20]
        0x08000cb2:    b159        Y.      CBZ      r1,0x8000ccc ; dc_step + 56
        0x08000cb4:    f8941020    .. .    LDRB     r1,[r4,#0x20]
        0x08000cb8:    f0010118    ....    AND      r1,r1,#0x18
        0x08000cbc:    65a9        .e      STR      r1,[r5,#0x58]
        0x08000cbe:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08000cc0:    65e9        .e      STR      r1,[r5,#0x5c]
        0x08000cc2:    b150        P.      CBZ      r0,0x8000cda ; dc_step + 70
        0x08000cc4:    2804        .(      CMP      r0,#4
        0x08000cc6:    d02f        /.      BEQ      0x8000d28 ; dc_step + 148
        0x08000cc8:    2805        .(      CMP      r0,#5
        0x08000cca:    d037        7.      BEQ      0x8000d3c ; dc_step + 168
        0x08000ccc:    2802        .(      CMP      r0,#2
        0x08000cce:    d00e        ..      BEQ      0x8000cee ; dc_step + 90
        0x08000cd0:    2803        .(      CMP      r0,#3
        0x08000cd2:    d00c        ..      BEQ      0x8000cee ; dc_step + 90
        0x08000cd4:    2801        .(      CMP      r0,#1
        0x08000cd6:    d00a        ..      BEQ      0x8000cee ; dc_step + 90
        0x08000cd8:    e010        ..      B        0x8000cfc ; dc_step + 104
        0x08000cda:    68a0        .h      LDR      r0,[r4,#8]
        0x08000cdc:    2803        .(      CMP      r0,#3
        0x08000cde:    d140        @.      BNE      0x8000d62 ; dc_step + 206
        0x08000ce0:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000ce4:    07c0        ..      LSLS     r0,r0,#31
        0x08000ce6:    d03c        <.      BEQ      0x8000d62 ; dc_step + 206
        0x08000ce8:    2002        .       MOVS     r0,#2
        0x08000cea:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000cec:    6068        h`      STR      r0,[r5,#4]
        0x08000cee:    4638        8F      MOV      r0,r7
        0x08000cf0:    f7fffef4    ....    BL       dc_open ; 0x8000adc
        0x08000cf4:    b360        `.      CBZ      r0,0x8000d50 ; dc_step + 188
        0x08000cf6:    6868        hh      LDR      r0,[r5,#4]
        0x08000cf8:    2801        .(      CMP      r0,#1
        0x08000cfa:    d02b        +.      BEQ      0x8000d54 ; dc_step + 192
        0x08000cfc:    6868        hh      LDR      r0,[r5,#4]
        0x08000cfe:    2802        .(      CMP      r0,#2
        0x08000d00:    d031        1.      BEQ      0x8000d66 ; dc_step + 210
        0x08000d02:    2803        .(      CMP      r0,#3
        0x08000d04:    d05e        ^.      BEQ      0x8000dc4 ; dc_step + 304
        0x08000d06:    2804        .(      CMP      r0,#4
        0x08000d08:    d001        ..      BEQ      0x8000d0e ; dc_step + 122
        0x08000d0a:    2805        .(      CMP      r0,#5
        0x08000d0c:    d129        ).      BNE      0x8000d62 ; dc_step + 206
        0x08000d0e:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000d12:    07c0        ..      LSLS     r0,r0,#31
        0x08000d14:    d02c        ,.      BEQ      0x8000d70 ; dc_step + 220
        0x08000d16:    68a0        .h      LDR      r0,[r4,#8]
        0x08000d18:    2804        .(      CMP      r0,#4
        0x08000d1a:    d06d        m.      BEQ      0x8000df8 ; dc_step + 356
        0x08000d1c:    2805        .(      CMP      r0,#5
        0x08000d1e:    d06b        k.      BEQ      0x8000df8 ; dc_step + 356
        0x08000d20:    6869        ih      LDR      r1,[r5,#4]
        0x08000d22:    2904        .)      CMP      r1,#4
        0x08000d24:    d124        $.      BNE      0x8000d70 ; dc_step + 220
        0x08000d26:    e061        a.      B        0x8000dec ; dc_step + 344
        0x08000d28:    68a0        .h      LDR      r0,[r4,#8]
        0x08000d2a:    2805        .(      CMP      r0,#5
        0x08000d2c:    d1ef        ..      BNE      0x8000d0e ; dc_step + 122
        0x08000d2e:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000d32:    07c0        ..      LSLS     r0,r0,#31
        0x08000d34:    d01c        ..      BEQ      0x8000d70 ; dc_step + 220
        0x08000d36:    2005        .       MOVS     r0,#5
        0x08000d38:    6068        h`      STR      r0,[r5,#4]
        0x08000d3a:    e7e8        ..      B        0x8000d0e ; dc_step + 122
        0x08000d3c:    68a0        .h      LDR      r0,[r4,#8]
        0x08000d3e:    2804        .(      CMP      r0,#4
        0x08000d40:    d1e5        ..      BNE      0x8000d0e ; dc_step + 122
        0x08000d42:    672e        .g      STR      r6,[r5,#0x70]
        0x08000d44:    66ae        .f      STR      r6,[r5,#0x68]
        0x08000d46:    666e        nf      STR      r6,[r5,#0x64]
        0x08000d48:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000d4c:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000d4e:    e7de        ..      B        0x8000d0e ; dc_step + 122
        0x08000d50:    2005        .       MOVS     r0,#5
        0x08000d52:    e02f        /.      B        0x8000db4 ; dc_step + 288
        0x08000d54:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000d56:    1c40        @.      ADDS     r0,r0,#1
        0x08000d58:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000d5a:    28c8        .(      CMP      r0,#0xc8
        0x08000d5c:    dd01        ..      BLE      0x8000d62 ; dc_step + 206
        0x08000d5e:    606e        n`      STR      r6,[r5,#4]
        0x08000d60:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000d62:    e8bd87f0    ....    POP      {r4-r10,pc}
        0x08000d66:    6828        (h      LDR      r0,[r5,#0]
        0x08000d68:    b920         .      CBNZ     r0,0x8000d74 ; dc_step + 224
        0x08000d6a:    68a0        .h      LDR      r0,[r4,#8]
        0x08000d6c:    2803        .(      CMP      r0,#3
        0x08000d6e:    d001        ..      BEQ      0x8000d74 ; dc_step + 224
        0x08000d70:    2002        .       MOVS     r0,#2
        0x08000d72:    e01f        ..      B        0x8000db4 ; dc_step + 288
        0x08000d74:    68b8        .h      LDR      r0,[r7,#8]
        0x08000d76:    b1a8        ..      CBZ      r0,0x8000da4 ; dc_step + 272
        0x08000d78:    2101        .!      MOVS     r1,#1
        0x08000d7a:    f8c91028    ..(.    STR      r1,[r9,#0x28]
        0x08000d7e:    6828        (h      LDR      r0,[r5,#0]
        0x08000d80:    b108        ..      CBZ      r0,0x8000d86 ; dc_step + 242
        0x08000d82:    2003        .       MOVS     r0,#3
        0x08000d84:    e000        ..      B        0x8000d88 ; dc_step + 244
        0x08000d86:    2004        .       MOVS     r0,#4
        0x08000d88:    61ee        .a      STR      r6,[r5,#0x1c]
        0x08000d8a:    61ae        .a      STR      r6,[r5,#0x18]
        0x08000d8c:    612e        .a      STR      r6,[r5,#0x10]
        0x08000d8e:    64ee        .d      STR      r6,[r5,#0x4c]
        0x08000d90:    616e        na      STR      r6,[r5,#0x14]
        0x08000d92:    6068        h`      STR      r0,[r5,#4]
        0x08000d94:    2000        .       MOVS     r0,#0
        0x08000d96:    eb050180    ....    ADD      r1,r5,r0,LSL #2
        0x08000d9a:    1c40        @.      ADDS     r0,r0,#1
        0x08000d9c:    620e        .b      STR      r6,[r1,#0x20]
        0x08000d9e:    280a        .(      CMP      r0,#0xa
        0x08000da0:    dbf9        ..      BLT      0x8000d96 ; dc_step + 258
        0x08000da2:    e7de        ..      B        0x8000d62 ; dc_step + 206
        0x08000da4:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000da6:    f64e2160    N.`!    MOV      r1,#0xea60
        0x08000daa:    1c40        @.      ADDS     r0,r0,#1
        0x08000dac:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000dae:    4288        .B      CMP      r0,r1
        0x08000db0:    dd04        ..      BLE      0x8000dbc ; dc_step + 296
        0x08000db2:    2004        .       MOVS     r0,#4
        0x08000db4:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000db8:    f7ffbd7c    ..|.    B.W      dc_lock ; 0x80008b4
        0x08000dbc:    f06f0081    o...    MVN      r0,#0x81
        0x08000dc0:    61a8        .a      STR      r0,[r5,#0x18]
        0x08000dc2:    e7ce        ..      B        0x8000d62 ; dc_step + 206
        0x08000dc4:    6a38        8j      LDR      r0,[r7,#0x20]
        0x08000dc6:    b148        H.      CBZ      r0,0x8000ddc ; dc_step + 328
        0x08000dc8:    68a0        .h      LDR      r0,[r4,#8]
        0x08000dca:    2804        .(      CMP      r0,#4
        0x08000dcc:    d106        ..      BNE      0x8000ddc ; dc_step + 328
        0x08000dce:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08000dd2:    07c0        ..      LSLS     r0,r0,#31
        0x08000dd4:    d002        ..      BEQ      0x8000ddc ; dc_step + 328
        0x08000dd6:    f8c58004    ....    STR      r8,[r5,#4]
        0x08000dda:    e7c2        ..      B        0x8000d62 ; dc_step + 206
        0x08000ddc:    69e8        .i      LDR      r0,[r5,#0x1c]
        0x08000dde:    f64e217e    N.~!    MOV      r1,#0xea7e
        0x08000de2:    1c40        @.      ADDS     r0,r0,#1
        0x08000de4:    61e8        .a      STR      r0,[r5,#0x1c]
        0x08000de6:    4288        .B      CMP      r0,r1
        0x08000de8:    dce3        ..      BGT      0x8000db2 ; dc_step + 286
        0x08000dea:    e7ba        ..      B        0x8000d62 ; dc_step + 206
        0x08000dec:    6829        )h      LDR      r1,[r5,#0]
        0x08000dee:    2900        .)      CMP      r1,#0
        0x08000df0:    d1be        ..      BNE      0x8000d70 ; dc_step + 220
        0x08000df2:    2803        .(      CMP      r0,#3
        0x08000df4:    d1bc        ..      BNE      0x8000d70 ; dc_step + 220
        0x08000df6:    e7b4        ..      B        0x8000d62 ; dc_step + 206
        0x08000df8:    6868        hh      LDR      r0,[r5,#4]
        0x08000dfa:    2805        .(      CMP      r0,#5
        0x08000dfc:    d1b1        ..      BNE      0x8000d62 ; dc_step + 206
        0x08000dfe:    4638        8F      MOV      r0,r7
        0x08000e00:    f7fffd44    ..D.    BL       dc_gripped ; 0x800088c
        0x08000e04:    2800        .(      CMP      r0,#0
        0x08000e06:    d0a3        ..      BEQ      0x8000d50 ; dc_step + 188
        0x08000e08:    4638        8F      MOV      r0,r7
        0x08000e0a:    e8bd47f0    ...G    POP      {r4-r10,lr}
        0x08000e0e:    f7ffbd6b    ..k.    B.W      dc_motion ; 0x80008e8
    $d
        0x08000e12:    0000        ..      DCW    0
        0x08000e14:    2000012c    ,..     DCD    536871212
    $t
    i.dc_still
    dc_still
        0x08000e18:    4804        .H      LDR      r0,[pc,#16] ; [0x8000e2c] = 0x2000012c
        0x08000e1a:    6901        .i      LDR      r1,[r0,#0x10]
        0x08000e1c:    291e        .)      CMP      r1,#0x1e
        0x08000e1e:    db01        ..      BLT      0x8000e24 ; dc_still + 12
        0x08000e20:    6980        .i      LDR      r0,[r0,#0x18]
        0x08000e22:    b108        ..      CBZ      r0,0x8000e28 ; dc_still + 16
        0x08000e24:    2000        .       MOVS     r0,#0
        0x08000e26:    4770        pG      BX       lr
        0x08000e28:    2001        .       MOVS     r0,#1
        0x08000e2a:    4770        pG      BX       lr
    $d
        0x08000e2c:    2000012c    ,..     DCD    536871212
    $t
    i.debounce
    debounce
        0x08000e30:    b510        ..      PUSH     {r4,lr}
        0x08000e32:    6814        .h      LDR      r4,[r2,#0]
        0x08000e34:    4284        .B      CMP      r4,r0
        0x08000e36:    d003        ..      BEQ      0x8000e40 ; debounce + 16
        0x08000e38:    6010        .`      STR      r0,[r2,#0]
        0x08000e3a:    2001        .       MOVS     r0,#1
        0x08000e3c:    6018        .`      STR      r0,[r3,#0]
        0x08000e3e:    e007        ..      B        0x8000e50 ; debounce + 32
        0x08000e40:    681a        .h      LDR      r2,[r3,#0]
        0x08000e42:    2a0c        .*      CMP      r2,#0xc
        0x08000e44:    d204        ..      BCS      0x8000e50 ; debounce + 32
        0x08000e46:    1c52        R.      ADDS     r2,r2,#1
        0x08000e48:    601a        .`      STR      r2,[r3,#0]
        0x08000e4a:    2a0c        .*      CMP      r2,#0xc
        0x08000e4c:    d100        ..      BNE      0x8000e50 ; debounce + 32
        0x08000e4e:    6008        .`      STR      r0,[r1,#0]
        0x08000e50:    6808        .h      LDR      r0,[r1,#0]
        0x08000e52:    bd10        ..      POP      {r4,pc}
    i.draw_run
    draw_run
        0x08000e54:    b5f0        ..      PUSH     {r4-r7,lr}
        0x08000e56:    4614        .F      MOV      r4,r2
        0x08000e58:    b09d        ..      SUB      sp,sp,#0x74
        0x08000e5a:    22b0        ."      MOVS     r2,#0xb0
        0x08000e5c:    eb010141    ..A.    ADD      r1,r1,r1,LSL #1
        0x08000e60:    eb020040    ..@.    ADD      r0,r2,r0,LSL #1
        0x08000e64:    0049        I.      LSLS     r1,r1,#1
        0x08000e66:    f88d006c    ..l.    STRB     r0,[sp,#0x6c]
        0x08000e6a:    f001000f    ....    AND      r0,r1,#0xf
        0x08000e6e:    f88d006d    ..m.    STRB     r0,[sp,#0x6d]
        0x08000e72:    2010        .       MOVS     r0,#0x10
        0x08000e74:    eb001011    ....    ADD      r0,r0,r1,LSR #4
        0x08000e78:    f88d006e    ..n.    STRB     r0,[sp,#0x6e]
        0x08000e7c:    2200        ."      MOVS     r2,#0
        0x08000e7e:    4f23        #O      LDR      r7,[pc,#140] ; [0x8000f0c] = 0x8001ce0
        0x08000e80:    e02f        /.      B        0x8000ee2 ; draw_run + 142
        0x08000e82:    eb020142    ..B.    ADD      r1,r2,r2,LSL #1
        0x08000e86:    466d        mF      MOV      r5,sp
        0x08000e88:    5c98        .\      LDRB     r0,[r3,r2]
        0x08000e8a:    eb050641    ..A.    ADD      r6,r5,r1,LSL #1
        0x08000e8e:    2100        .!      MOVS     r1,#0
        0x08000e90:    f1a00530    ..0.    SUB      r5,r0,#0x30
        0x08000e94:    2d09        .-      CMP      r5,#9
        0x08000e96:    d804        ..      BHI      0x8000ea2 ; draw_run + 78
        0x08000e98:    eb000080    ....    ADD      r0,r0,r0,LSL #2
        0x08000e9c:    19c1        ..      ADDS     r1,r0,r7
        0x08000e9e:    39f0        .9      SUBS     r1,r1,#0xf0
        0x08000ea0:    e013        ..      B        0x8000eca ; draw_run + 118
        0x08000ea2:    f1a00541    ..A.    SUB      r5,r0,#0x41
        0x08000ea6:    2d19        .-      CMP      r5,#0x19
        0x08000ea8:    d805        ..      BHI      0x8000eb6 ; draw_run + 98
        0x08000eaa:    eb000080    ....    ADD      r0,r0,r0,LSL #2
        0x08000eae:    19c1        ..      ADDS     r1,r0,r7
        0x08000eb0:    f2a11113    ....    SUB      r1,r1,#0x113
        0x08000eb4:    e009        ..      B        0x8000eca ; draw_run + 118
        0x08000eb6:    282b        +(      CMP      r0,#0x2b
        0x08000eb8:    d002        ..      BEQ      0x8000ec0 ; draw_run + 108
        0x08000eba:    282d        -(      CMP      r0,#0x2d
        0x08000ebc:    d003        ..      BEQ      0x8000ec6 ; draw_run + 114
        0x08000ebe:    e004        ..      B        0x8000eca ; draw_run + 118
        0x08000ec0:    4912        .I      LDR      r1,[pc,#72] ; [0x8000f0c] = 0x8001ce0
        0x08000ec2:    31b4        .1      ADDS     r1,r1,#0xb4
        0x08000ec4:    e001        ..      B        0x8000eca ; draw_run + 118
        0x08000ec6:    4911        .I      LDR      r1,[pc,#68] ; [0x8000f0c] = 0x8001ce0
        0x08000ec8:    31b9        .1      ADDS     r1,r1,#0xb9
        0x08000eca:    2000        .       MOVS     r0,#0
        0x08000ecc:    b109        ..      CBZ      r1,0x8000ed2 ; draw_run + 126
        0x08000ece:    5c0d        .\      LDRB     r5,[r1,r0]
        0x08000ed0:    e000        ..      B        0x8000ed4 ; draw_run + 128
        0x08000ed2:    2500        .%      MOVS     r5,#0
        0x08000ed4:    5435        5T      STRB     r5,[r6,r0]
        0x08000ed6:    1c40        @.      ADDS     r0,r0,#1
        0x08000ed8:    2805        .(      CMP      r0,#5
        0x08000eda:    d3f7        ..      BCC      0x8000ecc ; draw_run + 120
        0x08000edc:    2000        .       MOVS     r0,#0
        0x08000ede:    7170        pq      STRB     r0,[r6,#5]
        0x08000ee0:    1c52        R.      ADDS     r2,r2,#1
        0x08000ee2:    42a2        .B      CMP      r2,r4
        0x08000ee4:    d3cd        ..      BCC      0x8000e82 ; draw_run + 46
        0x08000ee6:    2203        ."      MOVS     r2,#3
        0x08000ee8:    a91b        ..      ADD      r1,sp,#0x6c
        0x08000eea:    2000        .       MOVS     r0,#0
        0x08000eec:    f000fdbc    ....    BL       transfer ; 0x8001a68
        0x08000ef0:    b150        P.      CBZ      r0,0x8000f08 ; draw_run + 180
        0x08000ef2:    eb040044    ..D.    ADD      r0,r4,r4,LSL #1
        0x08000ef6:    0042        B.      LSLS     r2,r0,#1
        0x08000ef8:    4669        iF      MOV      r1,sp
        0x08000efa:    2040        @       MOVS     r0,#0x40
        0x08000efc:    f000fdb4    ....    BL       transfer ; 0x8001a68
        0x08000f00:    b110        ..      CBZ      r0,0x8000f08 ; draw_run + 180
        0x08000f02:    2001        .       MOVS     r0,#1
        0x08000f04:    b01d        ..      ADD      sp,sp,#0x74
        0x08000f06:    bdf0        ..      POP      {r4-r7,pc}
        0x08000f08:    2000        .       MOVS     r0,#0
        0x08000f0a:    e7fb        ..      B        0x8000f04 ; draw_run + 176
    $d
        0x08000f0c:    08001ce0    ....    DCD    134225120
    $t
    i.encoder
    encoder
        0x08000f10:    490d        .I      LDR      r1,[pc,#52] ; [0x8000f48] = 0x40013c14
        0x08000f12:    f44f7040    O.@p    MOV      r0,#0x300
        0x08000f16:    6008        .`      STR      r0,[r1,#0]
        0x08000f18:    4a0c        .J      LDR      r2,[pc,#48] ; [0x8000f4c] = 0x20000000
        0x08000f1a:    6e50        Pn      LDR      r0,[r2,#0x64]
        0x08000f1c:    2800        .(      CMP      r0,#0
        0x08000f1e:    d012        ..      BEQ      0x8000f46 ; encoder + 54
        0x08000f20:    480b        .H      LDR      r0,[pc,#44] ; [0x8000f50] = 0x40020000
        0x08000f22:    6900        .i      LDR      r0,[r0,#0x10]
        0x08000f24:    6c51        Ql      LDR      r1,[r2,#0x44]
        0x08000f26:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x08000f2a:    ea810300    ....    EOR      r3,r1,r0
        0x08000f2e:    2b03        .+      CMP      r3,#3
        0x08000f30:    d101        ..      BNE      0x8000f36 ; encoder + 38
        0x08000f32:    2301        .#      MOVS     r3,#1
        0x08000f34:    6493        .d      STR      r3,[r2,#0x48]
        0x08000f36:    4b07        .K      LDR      r3,[pc,#28] ; [0x8000f54] = 0x8001cbc
        0x08000f38:    eb000181    ....    ADD      r1,r0,r1,LSL #2
        0x08000f3c:    5659        YV      LDRSB    r1,[r3,r1]
        0x08000f3e:    6c13        .l      LDR      r3,[r2,#0x40]
        0x08000f40:    4419        .D      ADD      r1,r1,r3
        0x08000f42:    6411        .d      STR      r1,[r2,#0x40]
        0x08000f44:    6450        Pd      STR      r0,[r2,#0x44]
        0x08000f46:    4770        pG      BX       lr
    $d
        0x08000f48:    40013c14    .<.@    DCD    1073822740
        0x08000f4c:    20000000    ...     DCD    536870912
        0x08000f50:    40020000    ...@    DCD    1073872896
        0x08000f54:    08001cbc    ....    DCD    134225084
    $t
    i.grip_status
    grip_status
        0x08000f58:    f0000006    ....    AND      r0,r0,#6
        0x08000f5c:    2802        .(      CMP      r0,#2
        0x08000f5e:    d004        ..      BEQ      0x8000f6a ; grip_status + 18
        0x08000f60:    2804        .(      CMP      r0,#4
        0x08000f62:    d004        ..      BEQ      0x8000f6e ; grip_status + 22
        0x08000f64:    b128        (.      CBZ      r0,0x8000f72 ; grip_status + 26
        0x08000f66:    2058        X       MOVS     r0,#0x58
        0x08000f68:    4770        pG      BX       lr
        0x08000f6a:    2043        C       MOVS     r0,#0x43
        0x08000f6c:    4770        pG      BX       lr
        0x08000f6e:    204f        O       MOVS     r0,#0x4f
        0x08000f70:    4770        pG      BX       lr
        0x08000f72:    202d        -       MOVS     r0,#0x2d
        0x08000f74:    4770        pG      BX       lr
        0x08000f76:    0000        ..      MOVS     r0,r0
    i.guidance
    guidance
        0x08000f78:    e9d01207    ....    LDRD     r1,r2,[r0,#0x1c]
        0x08000f7c:    4011        .@      ANDS     r1,r1,r2
        0x08000f7e:    68c2        .h      LDR      r2,[r0,#0xc]
        0x08000f80:    2a1e        .*      CMP      r2,#0x1e
        0x08000f82:    db01        ..      BLT      0x8000f88 ; guidance + 16
        0x08000f84:    a027        '.      ADR      r0,{pc}+0xa0 ; 0x8001024
        0x08000f86:    4770        pG      BX       lr
        0x08000f88:    6942        Bi      LDR      r2,[r0,#0x14]
        0x08000f8a:    b90a        ..      CBNZ     r2,0x8000f90 ; guidance + 24
        0x08000f8c:    6982        .i      LDR      r2,[r0,#0x18]
        0x08000f8e:    b1ea        ..      CBZ      r2,0x8000fcc ; guidance + 84
        0x08000f90:    6b42        Bk      LDR      r2,[r0,#0x34]
        0x08000f92:    06d3        ..      LSLS     r3,r2,#27
        0x08000f94:    d401        ..      BMI      0x8000f9a ; guidance + 34
        0x08000f96:    a026        &.      ADR      r0,{pc}+0x9a ; 0x8001030
        0x08000f98:    4770        pG      BX       lr
        0x08000f9a:    0712        ..      LSLS     r2,r2,#28
        0x08000f9c:    d401        ..      BMI      0x8000fa2 ; guidance + 42
        0x08000f9e:    a027        '.      ADR      r0,{pc}+0x9e ; 0x800103c
        0x08000fa0:    4770        pG      BX       lr
        0x08000fa2:    6980        .i      LDR      r0,[r0,#0x18]
        0x08000fa4:    2801        .(      CMP      r0,#1
        0x08000fa6:    d007        ..      BEQ      0x8000fb8 ; guidance + 64
        0x08000fa8:    2804        .(      CMP      r0,#4
        0x08000faa:    ea4f6001    O..`    LSL      r0,r1,#24
        0x08000fae:    d007        ..      BEQ      0x8000fc0 ; guidance + 72
        0x08000fb0:    2800        .(      CMP      r0,#0
        0x08000fb2:    da09        ..      BGE      0x8000fc8 ; guidance + 80
        0x08000fb4:    a024        $.      ADR      r0,{pc}+0x94 ; 0x8001048
        0x08000fb6:    4770        pG      BX       lr
        0x08000fb8:    0608        ..      LSLS     r0,r1,#24
        0x08000fba:    d4fb        ..      BMI      0x8000fb4 ; guidance + 60
        0x08000fbc:    a024        $.      ADR      r0,{pc}+0x94 ; 0x8001050
        0x08000fbe:    4770        pG      BX       lr
        0x08000fc0:    2800        .(      CMP      r0,#0
        0x08000fc2:    dbf7        ..      BLT      0x8000fb4 ; guidance + 60
        0x08000fc4:    a025        %.      ADR      r0,{pc}+0x98 ; 0x800105c
        0x08000fc6:    4770        pG      BX       lr
        0x08000fc8:    a027        '.      ADR      r0,{pc}+0xa0 ; 0x8001068
        0x08000fca:    4770        pG      BX       lr
        0x08000fcc:    6902        .i      LDR      r2,[r0,#0x10]
        0x08000fce:    2a02        .*      CMP      r2,#2
        0x08000fd0:    d008        ..      BEQ      0x8000fe4 ; guidance + 108
        0x08000fd2:    2a03        .*      CMP      r2,#3
        0x08000fd4:    d008        ..      BEQ      0x8000fe8 ; guidance + 112
        0x08000fd6:    2a05        .*      CMP      r2,#5
        0x08000fd8:    d008        ..      BEQ      0x8000fec ; guidance + 116
        0x08000fda:    b16a        j.      CBZ      r2,0x8000ff8 ; guidance + 128
        0x08000fdc:    2a04        .*      CMP      r2,#4
        0x08000fde:    d011        ..      BEQ      0x8001004 ; guidance + 140
        0x08000fe0:    a024        $.      ADR      r0,{pc}+0x94 ; 0x8001074
        0x08000fe2:    4770        pG      BX       lr
        0x08000fe4:    a025        %.      ADR      r0,{pc}+0x98 ; 0x800107c
        0x08000fe6:    4770        pG      BX       lr
        0x08000fe8:    a028        (.      ADR      r0,{pc}+0xa4 ; 0x800108c
        0x08000fea:    4770        pG      BX       lr
        0x08000fec:    6ac0        .j      LDR      r0,[r0,#0x2c]
        0x08000fee:    b108        ..      CBZ      r0,0x8000ff4 ; guidance + 124
        0x08000ff0:    a02a        *.      ADR      r0,{pc}+0xac ; 0x800109c
        0x08000ff2:    4770        pG      BX       lr
        0x08000ff4:    a02c        ,.      ADR      r0,{pc}+0xb4 ; 0x80010a8
        0x08000ff6:    4770        pG      BX       lr
        0x08000ff8:    6b00        .k      LDR      r0,[r0,#0x30]
        0x08000ffa:    b108        ..      CBZ      r0,0x8001000 ; guidance + 136
        0x08000ffc:    a02c        ,.      ADR      r0,{pc}+0xb4 ; 0x80010b0
        0x08000ffe:    4770        pG      BX       lr
        0x08001000:    a02e        ..      ADR      r0,{pc}+0xbc ; 0x80010bc
        0x08001002:    4770        pG      BX       lr
        0x08001004:    6a40        @j      LDR      r0,[r0,#0x24]
        0x08001006:    b118        ..      CBZ      r0,0x8001010 ; guidance + 152
        0x08001008:    078a        ..      LSLS     r2,r1,#30
        0x0800100a:    d401        ..      BMI      0x8001010 ; guidance + 152
        0x0800100c:    a02e        ..      ADR      r0,{pc}+0xbc ; 0x80010c8
        0x0800100e:    4770        pG      BX       lr
        0x08001010:    f0010104    ....    AND      r1,r1,#4
        0x08001014:    4301        .C      ORRS     r1,r1,r0
        0x08001016:    d0f1        ..      BEQ      0x8000ffc ; guidance + 132
        0x08001018:    b108        ..      CBZ      r0,0x800101e ; guidance + 166
        0x0800101a:    a02e        ..      ADR      r0,{pc}+0xba ; 0x80010d4
        0x0800101c:    4770        pG      BX       lr
        0x0800101e:    a031        1.      ADR      r0,{pc}+0xc6 ; 0x80010e4
        0x08001020:    4770        pG      BX       lr
    $d
        0x08001022:    0000        ..      DCW    0
        0x08001024:    43454843    CHEC    DCD    1128613955
        0x08001028:    494c204b    K LI    DCD    1229725771
        0x0800102c:    00004b4e    NK..    DCD    19278
        0x08001030:    454c4552    RELE    DCD    1162626386
        0x08001034:    20455341    ASE     DCD    541414209
        0x08001038:    0000324b    K2..    DCD    12875
        0x0800103c:    454c4552    RELE    DCD    1162626386
        0x08001040:    20455341    ASE     DCD    541414209
        0x08001044:    0000314b    K1..    DCD    12619
        0x08001048:    444e4553    SEND    DCD    1145980243
        0x0800104c:    00005520     U..    DCD    21792
        0x08001050:    43454843    CHEC    DCD    1128613955
        0x08001054:    364b204b    K K6    DCD    910893131
        0x08001058:    00000000    ....    DCD    0
        0x0800105c:    43454843    CHEC    DCD    1128613955
        0x08001060:    354b204b    K K5    DCD    894115915
        0x08001064:    00000000    ....    DCD    0
        0x08001068:    41454c43    CLEA    DCD    1095060547
        0x0800106c:    41462052    R FA    DCD    1095114834
        0x08001070:    00544c55    ULT.    DCD    5524565
        0x08001074:    54494157    WAIT    DCD    1414086999
        0x08001078:    00000000    ....    DCD    0
        0x0800107c:    53455250    PRES    DCD    1397051984
        0x08001080:    314b2053    S K1    DCD    827007059
        0x08001084:    53414d20     MAS    DCD    1396788512
        0x08001088:    00524554    TER.    DCD    5391700
        0x0800108c:    53455250    PRES    DCD    1397051984
        0x08001090:    354b2053    S K5    DCD    894115923
        0x08001094:    414c5320     SLA    DCD    1095521056
        0x08001098:    00004556    VE..    DCD    17750
        0x0800109c:    4e452047    G EN    DCD    1313153095
        0x080010a0:    4c205344    DS L    DCD    1277186884
        0x080010a4:    00504f4f    OOP.    DCD    5263183
        0x080010a8:    4e4e5552    RUNN    DCD    1313756498
        0x080010ac:    00474e49    ING.    DCD    4673097
        0x080010b0:    4e45504f    OPEN    DCD    1313165391
        0x080010b4:    544f4220     BOT    DCD    1414480416
        0x080010b8:    00000048    H...    DCD    72
        0x080010bc:    444e4553    SEND    DCD    1145980243
        0x080010c0:    4f204820     H O    DCD    1327515680
        0x080010c4:    00472052    R G.    DCD    4661330
        0x080010c8:    534f4c43    CLOS    DCD    1397705795
        0x080010cc:    4f422045    E BO    DCD    1329733701
        0x080010d0:    00004854    TH..    DCD    18516
        0x080010d4:    444e4553    SEND    DCD    1145980243
        0x080010d8:    4d204720     G M    DCD    1293960992
        0x080010dc:    20524f20     OR     DCD    542265120
        0x080010e0:    0000004f    O...    DCD    79
        0x080010e4:    444e4553    SEND    DCD    1145980243
        0x080010e8:    4f204720     G O    DCD    1327515424
        0x080010ec:    00432052    R C.    DCD    4399186
    $t
    i.host_irq
    host_irq
        0x080010f0:    b570        p.      PUSH     {r4-r6,lr}
        0x080010f2:    4818        .H      LDR      r0,[pc,#96] ; [0x8001154] = 0x40004400
        0x080010f4:    6800        .h      LDR      r0,[r0,#0]
        0x080010f6:    4c18        .L      LDR      r4,[pc,#96] ; [0x8001158] = 0x40004404
        0x080010f8:    4a18        .J      LDR      r2,[pc,#96] ; [0x800115c] = 0x20000000
        0x080010fa:    f0100f2f    ../.    TST      r0,#0x2f
        0x080010fe:    d012        ..      BEQ      0x8001126 ; host_irq + 54
        0x08001100:    6823        #h      LDR      r3,[r4,#0]
        0x08001102:    6d91        .m      LDR      r1,[r2,#0x58]
        0x08001104:    1c49        I.      ADDS     r1,r1,#1
        0x08001106:    f001017f    ....    AND      r1,r1,#0x7f
        0x0800110a:    0705        ..      LSLS     r5,r0,#28
        0x0800110c:    d102        ..      BNE      0x8001114 ; host_irq + 36
        0x0800110e:    6d55        Um      LDR      r5,[r2,#0x54]
        0x08001110:    42a9        .B      CMP      r1,r5
        0x08001112:    d102        ..      BNE      0x800111a ; host_irq + 42
        0x08001114:    2101        .!      MOVS     r1,#1
        0x08001116:    65d1        .e      STR      r1,[r2,#0x5c]
        0x08001118:    e005        ..      B        0x8001126 ; host_irq + 54
        0x0800111a:    0685        ..      LSLS     r5,r0,#26
        0x0800111c:    d503        ..      BPL      0x8001126 ; host_irq + 54
        0x0800111e:    4d10        .M      LDR      r5,[pc,#64] ; [0x8001160] = 0x20000260
        0x08001120:    6d96        .m      LDR      r6,[r2,#0x58]
        0x08001122:    55ab        .U      STRB     r3,[r5,r6]
        0x08001124:    6591        .e      STR      r1,[r2,#0x58]
        0x08001126:    0600        ..      LSLS     r0,r0,#24
        0x08001128:    d50b        ..      BPL      0x8001142 ; host_irq + 82
        0x0800112a:    6e90        .n      LDR      r0,[r2,#0x68]
        0x0800112c:    6ed1        .n      LDR      r1,[r2,#0x6c]
        0x0800112e:    4288        .B      CMP      r0,r1
        0x08001130:    d008        ..      BEQ      0x8001144 ; host_irq + 84
        0x08001132:    480c        .H      LDR      r0,[pc,#48] ; [0x8001164] = 0x2000036c
        0x08001134:    6e91        .n      LDR      r1,[r2,#0x68]
        0x08001136:    5c40        @\      LDRB     r0,[r0,r1]
        0x08001138:    6020         `      STR      r0,[r4,#0]
        0x0800113a:    6e90        .n      LDR      r0,[r2,#0x68]
        0x0800113c:    1c40        @.      ADDS     r0,r0,#1
        0x0800113e:    b2c0        ..      UXTB     r0,r0
        0x08001140:    6690        .f      STR      r0,[r2,#0x68]
        0x08001142:    bd70        p.      POP      {r4-r6,pc}
        0x08001144:    4804        .H      LDR      r0,[pc,#16] ; [0x8001158] = 0x40004404
        0x08001146:    3008        .0      ADDS     r0,r0,#8
        0x08001148:    6801        .h      LDR      r1,[r0,#0]
        0x0800114a:    f0210180    !...    BIC      r1,r1,#0x80
        0x0800114e:    6001        .`      STR      r1,[r0,#0]
        0x08001150:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x08001152:    0000        ..      DCW    0
        0x08001154:    40004400    .D.@    DCD    1073759232
        0x08001158:    40004404    .D.@    DCD    1073759236
        0x0800115c:    20000000    ...     DCD    536870912
        0x08001160:    20000260    `..     DCD    536871520
        0x08001164:    2000036c    l..     DCD    536871788
    $t
    i.init_control
    init_control
        0x08001168:    4a06        .J      LDR      r2,[pc,#24] ; [0x8001184] = 0x2000012c
        0x0800116a:    2100        .!      MOVS     r1,#0
        0x0800116c:    460b        .F      MOV      r3,r1
        0x0800116e:    5453        ST      STRB     r3,[r2,r1]
        0x08001170:    1c49        I.      ADDS     r1,r1,#1
        0x08001172:    29b4        .)      CMP      r1,#0xb4
        0x08001174:    d3fb        ..      BCC      0x800116e ; init_control + 6
        0x08001176:    4903        .I      LDR      r1,[pc,#12] ; [0x8001184] = 0x2000012c
        0x08001178:    2208        ."      MOVS     r2,#8
        0x0800117a:    6008        .`      STR      r0,[r1,#0]
        0x0800117c:    658a        .e      STR      r2,[r1,#0x58]
        0x0800117e:    6788        .g      STR      r0,[r1,#0x78]
        0x08001180:    4770        pG      BX       lr
    $d
        0x08001182:    0000        ..      DCW    0
        0x08001184:    2000012c    ,..     DCD    536871212
    $t
    i.line
    line
        0x08001188:    b5f0        ..      PUSH     {r4-r7,lr}
        0x0800118a:    4923        #I      LDR      r1,[pc,#140] ; [0x8001218] = 0x20000000
        0x0800118c:    6dcb        .m      LDR      r3,[r1,#0x5c]
        0x0800118e:    2200        ."      MOVS     r2,#0
        0x08001190:    2501        .%      MOVS     r5,#1
        0x08001192:    b93b        ;.      CBNZ     r3,0x80011a4 ; line + 28
        0x08001194:    688b        .h      LDR      r3,[r1,#8]
        0x08001196:    b13b        ;.      CBZ      r3,0x80011a8 ; line + 32
        0x08001198:    690b        .i      LDR      r3,[r1,#0x10]
        0x0800119a:    f2427410    B..t    MOV      r4,#0x2710
        0x0800119e:    1ac3        ..      SUBS     r3,r0,r3
        0x080011a0:    42a3        .B      CMP      r3,r4
        0x080011a2:    d901        ..      BLS      0x80011a8 ; line + 32
        0x080011a4:    60cd        .`      STR      r5,[r1,#0xc]
        0x080011a6:    65ca        .e      STR      r2,[r1,#0x5c]
        0x080011a8:    4b1c        .K      LDR      r3,[pc,#112] ; [0x800121c] = 0x20000084
        0x080011aa:    6d4c        Lm      LDR      r4,[r1,#0x54]
        0x080011ac:    6d8e        .m      LDR      r6,[r1,#0x58]
        0x080011ae:    42b4        .B      CMP      r4,r6
        0x080011b0:    d030        0.      BEQ      0x8001214 ; line + 140
        0x080011b2:    4c1b        .L      LDR      r4,[pc,#108] ; [0x8001220] = 0x20000260
        0x080011b4:    6d4e        Nm      LDR      r6,[r1,#0x54]
        0x080011b6:    5da4        .]      LDRB     r4,[r4,r6]
        0x080011b8:    6d4e        Nm      LDR      r6,[r1,#0x54]
        0x080011ba:    1c76        v.      ADDS     r6,r6,#1
        0x080011bc:    f006067f    ....    AND      r6,r6,#0x7f
        0x080011c0:    654e        Ne      STR      r6,[r1,#0x54]
        0x080011c2:    6108        .a      STR      r0,[r1,#0x10]
        0x080011c4:    2c0d        .,      CMP      r4,#0xd
        0x080011c6:    d00b        ..      BEQ      0x80011e0 ; line + 88
        0x080011c8:    2c0a        .,      CMP      r4,#0xa
        0x080011ca:    d009        ..      BEQ      0x80011e0 ; line + 88
        0x080011cc:    f1a40620    .. .    SUB      r6,r4,#0x20
        0x080011d0:    4637        7F      MOV      r7,r6
        0x080011d2:    2e5f        _.      CMP      r6,#0x5f
        0x080011d4:    d202        ..      BCS      0x80011dc ; line + 84
        0x080011d6:    688e        .h      LDR      r6,[r1,#8]
        0x080011d8:    2e47        G.      CMP      r6,#0x47
        0x080011da:    d311        ..      BCC      0x8001200 ; line + 120
        0x080011dc:    60cd        .`      STR      r5,[r1,#0xc]
        0x080011de:    e7e4        ..      B        0x80011aa ; line + 34
        0x080011e0:    688c        .h      LDR      r4,[r1,#8]
        0x080011e2:    551a        .U      STRB     r2,[r3,r4]
        0x080011e4:    608a        .`      STR      r2,[r1,#8]
        0x080011e6:    68cc        .h      LDR      r4,[r1,#0xc]
        0x080011e8:    b944        D.      CBNZ     r4,0x80011fc ; line + 116
        0x080011ea:    781c        .x      LDRB     r4,[r3,#0]
        0x080011ec:    b134        4.      CBZ      r4,0x80011fc ; line + 116
        0x080011ee:    6f08        .o      LDR      r0,[r1,#0x70]
        0x080011f0:    1c40        @.      ADDS     r0,r0,#1
        0x080011f2:    6708        .g      STR      r0,[r1,#0x70]
        0x080011f4:    b2e0        ..      UXTB     r0,r4
        0x080011f6:    6748        Hg      STR      r0,[r1,#0x74]
        0x080011f8:    4808        .H      LDR      r0,[pc,#32] ; [0x800121c] = 0x20000084
        0x080011fa:    bdf0        ..      POP      {r4-r7,pc}
        0x080011fc:    60ca        .`      STR      r2,[r1,#0xc]
        0x080011fe:    e7d4        ..      B        0x80011aa ; line + 34
        0x08001200:    f1a40c61    ..a.    SUB      r12,r4,#0x61
        0x08001204:    f1bc0f19    ....    CMP      r12,#0x19
        0x08001208:    d800        ..      BHI      0x800120c ; line + 132
        0x0800120a:    463c        <F      MOV      r4,r7
        0x0800120c:    559c        .U      STRB     r4,[r3,r6]
        0x0800120e:    1c76        v.      ADDS     r6,r6,#1
        0x08001210:    608e        .`      STR      r6,[r1,#8]
        0x08001212:    e7ca        ..      B        0x80011aa ; line + 34
        0x08001214:    2000        .       MOVS     r0,#0
        0x08001216:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x08001218:    20000000    ...     DCD    536870912
        0x0800121c:    20000084    ...     DCD    536871044
        0x08001220:    20000260    `..     DCD    536871520
    $t
    i.link_irq
    link_irq
        0x08001224:    b570        p.      PUSH     {r4-r6,lr}
        0x08001226:    4b14        .K      LDR      r3,[pc,#80] ; [0x8001278] = 0x40011000
        0x08001228:    6818        .h      LDR      r0,[r3,#0]
        0x0800122a:    4a14        .J      LDR      r2,[pc,#80] ; [0x800127c] = 0x20000000
        0x0800122c:    f0100f2f    ../.    TST      r0,#0x2f
        0x08001230:    d00d        ..      BEQ      0x800124e ; link_irq + 42
        0x08001232:    685c        \h      LDR      r4,[r3,#4]
        0x08001234:    6d11        .m      LDR      r1,[r2,#0x50]
        0x08001236:    1c49        I.      ADDS     r1,r1,#1
        0x08001238:    f001017f    ....    AND      r1,r1,#0x7f
        0x0800123c:    0705        ..      LSLS     r5,r0,#28
        0x0800123e:    d106        ..      BNE      0x800124e ; link_irq + 42
        0x08001240:    6cd5        .l      LDR      r5,[r2,#0x4c]
        0x08001242:    42a9        .B      CMP      r1,r5
        0x08001244:    d003        ..      BEQ      0x800124e ; link_irq + 42
        0x08001246:    4d0e        .M      LDR      r5,[pc,#56] ; [0x8001280] = 0x200001e0
        0x08001248:    6d16        .m      LDR      r6,[r2,#0x50]
        0x0800124a:    55ac        .U      STRB     r4,[r5,r6]
        0x0800124c:    6511        .e      STR      r1,[r2,#0x50]
        0x0800124e:    0600        ..      LSLS     r0,r0,#24
        0x08001250:    d510        ..      BPL      0x8001274 ; link_irq + 80
        0x08001252:    6850        Ph      LDR      r0,[r2,#4]
        0x08001254:    2814        .(      CMP      r0,#0x14
        0x08001256:    d20d        ..      BCS      0x8001274 ; link_irq + 80
        0x08001258:    6850        Ph      LDR      r0,[r2,#4]
        0x0800125a:    490a        .I      LDR      r1,[pc,#40] ; [0x8001284] = 0x200002e0
        0x0800125c:    4401        .D      ADD      r1,r1,r0
        0x0800125e:    1c40        @.      ADDS     r0,r0,#1
        0x08001260:    6050        P`      STR      r0,[r2,#4]
        0x08001262:    7808        .x      LDRB     r0,[r1,#0]
        0x08001264:    6058        X`      STR      r0,[r3,#4]
        0x08001266:    6850        Ph      LDR      r0,[r2,#4]
        0x08001268:    2814        .(      CMP      r0,#0x14
        0x0800126a:    d103        ..      BNE      0x8001274 ; link_irq + 80
        0x0800126c:    68d8        .h      LDR      r0,[r3,#0xc]
        0x0800126e:    f0200080     ...    BIC      r0,r0,#0x80
        0x08001272:    60d8        .`      STR      r0,[r3,#0xc]
        0x08001274:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x08001276:    0000        ..      DCW    0
        0x08001278:    40011000    ...@    DCD    1073811456
        0x0800127c:    20000000    ...     DCD    536870912
        0x08001280:    200001e0    ...     DCD    536871392
        0x08001284:    200002e0    ...     DCD    536871648
    $t
    i.main
    main
        0x08001288:    f000f88a    ....    BL       node_init ; 0x80013a0
        0x0800128c:    f000f804    ....    BL       node_banner ; 0x8001298
        0x08001290:    f000f830    ..0.    BL       node_foreground ; 0x80012f4
        0x08001294:    e7fc        ..      B        0x8001290 ; main + 8
        0x08001296:    0000        ..      MOVS     r0,r0
    i.node_banner
    node_banner
        0x08001298:    a001        ..      ADR      r0,{pc}+8 ; 0x80012a0
        0x0800129a:    f000b80b    ....    B.W      node_console ; 0x80012b4
    $d
        0x0800129e:    0000        ..      DCW    0
        0x080012a0:    5453414d    MAST    DCD    1414742349
        0x080012a4:    52205245    ER R    DCD    1377849925
        0x080012a8:    59444145    EADY    DCD    1497645381
        0x080012ac:    52415520     UAR    DCD    1380013344
        0x080012b0:    000a0d54    T...    DCD    658772
    $t
    i.node_console
    node_console
        0x080012b4:    b510        ..      PUSH     {r4,lr}
        0x080012b6:    4c0c        .L      LDR      r4,[pc,#48] ; [0x80012e8] = 0x20000000
        0x080012b8:    6ee1        .n      LDR      r1,[r4,#0x6c]
        0x080012ba:    4b0c        .K      LDR      r3,[pc,#48] ; [0x80012ec] = 0x2000036c
        0x080012bc:    e008        ..      B        0x80012d0 ; node_console + 28
        0x080012be:    545a        ZT      STRB     r2,[r3,r1]
        0x080012c0:    1c49        I.      ADDS     r1,r1,#1
        0x080012c2:    6ea2        .n      LDR      r2,[r4,#0x68]
        0x080012c4:    b2c9        ..      UXTB     r1,r1
        0x080012c6:    1c40        @.      ADDS     r0,r0,#1
        0x080012c8:    4291        .B      CMP      r1,r2
        0x080012ca:    d101        ..      BNE      0x80012d0 ; node_console + 28
        0x080012cc:    2000        .       MOVS     r0,#0
        0x080012ce:    bd10        ..      POP      {r4,pc}
        0x080012d0:    7802        .x      LDRB     r2,[r0,#0]
        0x080012d2:    2a00        .*      CMP      r2,#0
        0x080012d4:    d1f3        ..      BNE      0x80012be ; node_console + 10
        0x080012d6:    66e1        .f      STR      r1,[r4,#0x6c]
        0x080012d8:    4805        .H      LDR      r0,[pc,#20] ; [0x80012f0] = 0x4000440c
        0x080012da:    6801        .h      LDR      r1,[r0,#0]
        0x080012dc:    f0410180    A...    ORR      r1,r1,#0x80
        0x080012e0:    6001        .`      STR      r1,[r0,#0]
        0x080012e2:    2001        .       MOVS     r0,#1
        0x080012e4:    bd10        ..      POP      {r4,pc}
    $d
        0x080012e6:    0000        ..      DCW    0
        0x080012e8:    20000000    ...     DCD    536870912
        0x080012ec:    2000036c    l..     DCD    536871788
        0x080012f0:    4000440c    .D.@    DCD    1073759244
    $t
    i.node_foreground
    node_foreground
        0x080012f4:    b530        0.      PUSH     {r4,r5,lr}
        0x080012f6:    4c1f        .L      LDR      r4,[pc,#124] ; [0x8001374] = 0x20000000
        0x080012f8:    b093        ..      SUB      sp,sp,#0x4c
        0x080012fa:    6b60        `k      LDR      r0,[r4,#0x34]
        0x080012fc:    b9c0        ..      CBNZ     r0,0x8001330 ; node_foreground + 60
        0x080012fe:    6fa0        .o      LDR      r0,[r4,#0x78]
        0x08001300:    b1b0        ..      CBZ      r0,0x8001330 ; node_foreground + 60
        0x08001302:    a01d        ..      ADR      r0,{pc}+0x76 ; 0x8001378
        0x08001304:    ad0f        ..      ADD      r5,sp,#0x3c
        0x08001306:    c80f        ..      LDM      r0,{r0-r3}
        0x08001308:    e885000f    ....    STM      r5,{r0-r3}
        0x0800130c:    6fa1        .o      LDR      r1,[r4,#0x78]
        0x0800130e:    2000        .       MOVS     r0,#0
        0x08001310:    aa0f        ..      ADD      r2,sp,#0x3c
        0x08001312:    f001030f    ....    AND      r3,r1,#0xf
        0x08001316:    a51c        ..      ADR      r5,{pc}+0x72 ; 0x8001388
        0x08001318:    0909        ..      LSRS     r1,r1,#4
        0x0800131a:    5ceb        .\      LDRB     r3,[r5,r3]
        0x0800131c:    f1c0050b    ....    RSB      r5,r0,#0xb
        0x08001320:    1c40        @.      ADDS     r0,r0,#1
        0x08001322:    5553        SU      STRB     r3,[r2,r5]
        0x08001324:    2808        .(      CMP      r0,#8
        0x08001326:    d3f4        ..      BCC      0x8001312 ; node_foreground + 30
        0x08001328:    4610        .F      MOV      r0,r2
        0x0800132a:    f7ffffc3    ....    BL       node_console ; 0x80012b4
        0x0800132e:    6360        `c      STR      r0,[r4,#0x34]
        0x08001330:    6e20         n      LDR      r0,[r4,#0x60]
        0x08001332:    6ba1        .k      LDR      r1,[r4,#0x38]
        0x08001334:    1a40        @.      SUBS     r0,r0,r1
        0x08001336:    d413        ..      BMI      0x8001360 ; node_foreground + 108
        0x08001338:    4668        hF      MOV      r0,sp
        0x0800133a:    f000fa83    ....    BL       snapshot ; 0x8001844
        0x0800133e:    4917        .I      LDR      r1,[pc,#92] ; [0x800139c] = 0x200000e0
        0x08001340:    4668        hF      MOV      r0,sp
        0x08001342:    f000fa05    ....    BL       render ; 0x8001750
        0x08001346:    980e        ..      LDR      r0,[sp,#0x38]
        0x08001348:    30c8        .0      ADDS     r0,r0,#0xc8
        0x0800134a:    63a0        .c      STR      r0,[r4,#0x38]
        0x0800134c:    980e        ..      LDR      r0,[sp,#0x38]
        0x0800134e:    6be1        .k      LDR      r1,[r4,#0x3c]
        0x08001350:    1a40        @.      SUBS     r0,r0,r1
        0x08001352:    d405        ..      BMI      0x8001360 ; node_foreground + 108
        0x08001354:    4811        .H      LDR      r0,[pc,#68] ; [0x800139c] = 0x200000e0
        0x08001356:    f000fc1d    ....    BL       uart_status ; 0x8001b94
        0x0800135a:    980e        ..      LDR      r0,[sp,#0x38]
        0x0800135c:    30c8        .0      ADDS     r0,r0,#0xc8
        0x0800135e:    63e0        .c      STR      r0,[r4,#0x3c]
        0x08001360:    6e20         n      LDR      r0,[r4,#0x60]
        0x08001362:    2828        ((      CMP      r0,#0x28
        0x08001364:    d303        ..      BCC      0x800136e ; node_foreground + 122
        0x08001366:    490d        .I      LDR      r1,[pc,#52] ; [0x800139c] = 0x200000e0
        0x08001368:    6e20         n      LDR      r0,[r4,#0x60]
        0x0800136a:    f000f8d1    ....    BL       oled_service ; 0x8001510
        0x0800136e:    bf30        0.      WFI      
        0x08001370:    b013        ..      ADD      sp,sp,#0x4c
        0x08001372:    bd30        0.      POP      {r4,r5,pc}
    $d
        0x08001374:    20000000    ...     DCD    536870912
        0x08001378:    20435040    @PC     DCD    541282368
        0x0800137c:    30303030    0000    DCD    808464432
        0x08001380:    30303030    0000    DCD    808464432
        0x08001384:    00000a0d    ....    DCD    2573
        0x08001388:    33323130    0123    DCD    858927408
        0x0800138c:    37363534    4567    DCD    926299444
        0x08001390:    42413938    89AB    DCD    1111570744
        0x08001394:    46454443    CDEF    DCD    1178944579
        0x08001398:    00000000    ....    DCD    0
        0x0800139c:    200000e0    ...     DCD    536871136
    $t
    i.node_init
    node_init
        0x080013a0:    b5f0        ..      PUSH     {r4-r7,lr}
        0x080013a2:    483b        ;H      LDR      r0,[pc,#236] ; [0x8001490] = 0x40023830
        0x080013a4:    6801        .h      LDR      r1,[r0,#0]
        0x080013a6:    f0410103    A...    ORR      r1,r1,#3
        0x080013aa:    6001        .`      STR      r1,[r0,#0]
        0x080013ac:    4838        8H      LDR      r0,[pc,#224] ; [0x8001490] = 0x40023830
        0x080013ae:    3010        .0      ADDS     r0,r0,#0x10
        0x080013b0:    6801        .h      LDR      r1,[r0,#0]
        0x080013b2:    f0411102    A...    ORR      r1,r1,#0x20002
        0x080013b6:    6001        .`      STR      r1,[r0,#0]
        0x080013b8:    1d00        ..      ADDS     r0,r0,#4
        0x080013ba:    6801        .h      LDR      r1,[r0,#0]
        0x080013bc:    f2440210    D...    MOV      r2,#0x4010
        0x080013c0:    4311        .C      ORRS     r1,r1,r2
        0x080013c2:    6001        .`      STR      r1,[r0,#0]
        0x080013c4:    6800        .h      LDR      r0,[r0,#0]
        0x080013c6:    4934        4I      LDR      r1,[pc,#208] ; [0x8001498] = 0x40020000
        0x080013c8:    4832        2H      LDR      r0,[pc,#200] ; [0x8001494] = 0x2007700
        0x080013ca:    6208        .b      STR      r0,[r1,#0x20]
        0x080013cc:    4a33        3J      LDR      r2,[pc,#204] ; [0x800149c] = 0x40020420
        0x080013ce:    0400        ..      LSLS     r0,r0,#16
        0x080013d0:    6010        .`      STR      r0,[r2,#0]
        0x080013d2:    2500        .%      MOVS     r5,#0
        0x080013d4:    60cd        .`      STR      r5,[r1,#0xc]
        0x080013d6:    4831        1H      LDR      r0,[pc,#196] ; [0x800149c] = 0x40020420
        0x080013d8:    3814        .8      SUBS     r0,r0,#0x14
        0x080013da:    6005        .`      STR      r5,[r0,#0]
        0x080013dc:    4830        0H      LDR      r0,[pc,#192] ; [0x80014a0] = 0x400020a1
        0x080013de:    6008        .`      STR      r0,[r1,#0]
        0x080013e0:    4a2e        .J      LDR      r2,[pc,#184] ; [0x800149c] = 0x40020420
        0x080013e2:    f44f40c0    O..@    MOV      r0,#0x6000
        0x080013e6:    3a08        .:      SUBS     r2,r2,#8
        0x080013e8:    6010        .`      STR      r0,[r2,#0]
        0x080013ea:    4a2c        ,J      LDR      r2,[pc,#176] ; [0x800149c] = 0x40020420
        0x080013ec:    3a1c        .:      SUBS     r2,r2,#0x1c
        0x080013ee:    6010        .`      STR      r0,[r2,#0]
        0x080013f0:    1f12        ..      SUBS     r2,r2,#4
        0x080013f2:    482c        ,H      LDR      r0,[pc,#176] ; [0x80014a4] = 0x1414a005
        0x080013f4:    6010        .`      STR      r0,[r2,#0]
        0x080013f6:    4a2c        ,J      LDR      r2,[pc,#176] ; [0x80014a8] = 0x40000428
        0x080013f8:    200f        .       MOVS     r0,#0xf
        0x080013fa:    6010        .`      STR      r0,[r2,#0]
        0x080013fc:    1d12        ..      ADDS     r2,r2,#4
        0x080013fe:    f24030e7    @..0    MOV      r0,#0x3e7
        0x08001402:    6010        .`      STR      r0,[r2,#0]
        0x08001404:    4a28        (J      LDR      r2,[pc,#160] ; [0x80014a8] = 0x40000428
        0x08001406:    1c40        @.      ADDS     r0,r0,#1
        0x08001408:    320c        .2      ADDS     r2,r2,#0xc
        0x0800140a:    6010        .`      STR      r0,[r2,#0]
        0x0800140c:    4a26        &J      LDR      r2,[pc,#152] ; [0x80014a8] = 0x40000428
        0x0800140e:    2068        h       MOVS     r0,#0x68
        0x08001410:    3a10        .:      SUBS     r2,r2,#0x10
        0x08001412:    6010        .`      STR      r0,[r2,#0]
        0x08001414:    2601        .&      MOVS     r6,#1
        0x08001416:    1f10        ..      SUBS     r0,r2,#4
        0x08001418:    6006        .`      STR      r6,[r0,#0]
        0x0800141a:    4823        #H      LDR      r0,[pc,#140] ; [0x80014a8] = 0x40000428
        0x0800141c:    3808        .8      SUBS     r0,r0,#8
        0x0800141e:    6006        .`      STR      r6,[r0,#0]
        0x08001420:    4a21        !J      LDR      r2,[pc,#132] ; [0x80014a8] = 0x40000428
        0x08001422:    2081        .       MOVS     r0,#0x81
        0x08001424:    3a28        (:      SUBS     r2,r2,#0x28
        0x08001426:    6010        .`      STR      r0,[r2,#0]
        0x08001428:    4a20         J      LDR      r2,[pc,#128] ; [0x80014ac] = 0x40011000
        0x0800142a:    208b        .       MOVS     r0,#0x8b
        0x0800142c:    6090        .`      STR      r0,[r2,#8]
        0x0800142e:    4b20         K      LDR      r3,[pc,#128] ; [0x80014b0] = 0x40004408
        0x08001430:    f2406083    @..`    MOV      r0,#0x683
        0x08001434:    6018        .`      STR      r0,[r3,#0]
        0x08001436:    1d1b        ..      ADDS     r3,r3,#4
        0x08001438:    f242002c    B.,.    MOV      r0,#0x202c
        0x0800143c:    6018        .`      STR      r0,[r3,#0]
        0x0800143e:    60d0        .`      STR      r0,[r2,#0xc]
        0x08001440:    6908        .i      LDR      r0,[r1,#0x10]
        0x08001442:    4f1c        .O      LDR      r7,[pc,#112] ; [0x80014b4] = 0x20000000
        0x08001444:    f3c02001    ...     UBFX     r0,r0,#8,#2
        0x08001448:    491b        .I      LDR      r1,[pc,#108] ; [0x80014b8] = 0x40013c0c
        0x0800144a:    6478        xd      STR      r0,[r7,#0x44]
        0x0800144c:    f44f7040    O.@p    MOV      r0,#0x300
        0x08001450:    6008        .`      STR      r0,[r1,#0]
        0x08001452:    1f09        ..      SUBS     r1,r1,#4
        0x08001454:    6008        .`      STR      r0,[r1,#0]
        0x08001456:    4918        .I      LDR      r1,[pc,#96] ; [0x80014b8] = 0x40013c0c
        0x08001458:    3108        .1      ADDS     r1,r1,#8
        0x0800145a:    6008        .`      STR      r0,[r1,#0]
        0x0800145c:    4916        .I      LDR      r1,[pc,#88] ; [0x80014b8] = 0x40013c0c
        0x0800145e:    390c        .9      SUBS     r1,r1,#0xc
        0x08001460:    6008        .`      STR      r0,[r1,#0]
        0x08001462:    f04f24e0    O..$    MOV      r4,#0xe000e000
        0x08001466:    05f0        ..      LSLS     r0,r6,#23
        0x08001468:    f8c40100    ....    STR      r0,[r4,#0x100]
        0x0800146c:    2060        `       MOVS     r0,#0x60
        0x0800146e:    f8c40104    ....    STR      r0,[r4,#0x104]
        0x08001472:    2001        .       MOVS     r0,#1
        0x08001474:    f7fffe78    ..x.    BL       init_control ; 0x8001168
        0x08001478:    667e        ~f      STR      r6,[r7,#0x64]
        0x0800147a:    4910        .I      LDR      r1,[pc,#64] ; [0x80014bc] = 0xe000ed20
        0x0800147c:    04a0        ..      LSLS     r0,r4,#18
        0x0800147e:    6008        .`      STR      r0,[r1,#0]
        0x08001480:    f643607f    C..`    MOV      r0,#0x3e7f
        0x08001484:    6160        `a      STR      r0,[r4,#0x14]
        0x08001486:    61a5        .a      STR      r5,[r4,#0x18]
        0x08001488:    2007        .       MOVS     r0,#7
        0x0800148a:    6120         a      STR      r0,[r4,#0x10]
        0x0800148c:    bdf0        ..      POP      {r4-r7,pc}
    $d
        0x0800148e:    0000        ..      DCW    0
        0x08001490:    40023830    08.@    DCD    1073887280
        0x08001494:    02007700    .w..    DCD    33584896
        0x08001498:    40020000    ...@    DCD    1073872896
        0x0800149c:    40020420     ..@    DCD    1073873952
        0x080014a0:    400020a1    . .@    DCD    1073750177
        0x080014a4:    1414a005    ....    DCD    336896005
        0x080014a8:    40000428    (..@    DCD    1073742888
        0x080014ac:    40011000    ...@    DCD    1073811456
        0x080014b0:    40004408    .D.@    DCD    1073759240
        0x080014b4:    20000000    ...     DCD    536870912
        0x080014b8:    40013c0c    .<.@    DCD    1073822732
        0x080014bc:    e000ed20     ...    DCD    3758157088
    $t
    i.number
    number
        0x080014c0:    b530        0.      PUSH     {r4,r5,lr}
        0x080014c2:    2900        .)      CMP      r1,#0
        0x080014c4:    da02        ..      BGE      0x80014cc ; number + 12
        0x080014c6:    f04f022d    O.-.    MOV      r2,#0x2d
        0x080014ca:    e001        ..      B        0x80014d0 ; number + 16
        0x080014cc:    f04f022b    O.+.    MOV      r2,#0x2b
        0x080014d0:    f8002b01    ...+    STRB     r2,[r0],#1
        0x080014d4:    da01        ..      BGE      0x80014da ; number + 26
        0x080014d6:    f1c10100    ....    RSB      r1,r1,#0
        0x080014da:    4a0b        .J      LDR      r2,[pc,#44] ; [0x8001508] = 0x1869f
        0x080014dc:    4291        .B      CMP      r1,r2
        0x080014de:    d900        ..      BLS      0x80014e2 ; number + 34
        0x080014e0:    4611        .F      MOV      r1,r2
        0x080014e2:    4d0a        .M      LDR      r5,[pc,#40] ; [0x800150c] = 0x8001ccc
        0x080014e4:    2300        .#      MOVS     r3,#0
        0x080014e6:    2230        0"      MOVS     r2,#0x30
        0x080014e8:    f8554023    U.#@    LDR      r4,[r5,r3,LSL #2]
        0x080014ec:    e002        ..      B        0x80014f4 ; number + 52
        0x080014ee:    1b09        ..      SUBS     r1,r1,r4
        0x080014f0:    1c52        R.      ADDS     r2,r2,#1
        0x080014f2:    b2d2        ..      UXTB     r2,r2
        0x080014f4:    428c        .B      CMP      r4,r1
        0x080014f6:    d9fa        ..      BLS      0x80014ee ; number + 46
        0x080014f8:    1c5b        [.      ADDS     r3,r3,#1
        0x080014fa:    f8002b01    ...+    STRB     r2,[r0],#1
        0x080014fe:    2b05        .+      CMP      r3,#5
        0x08001500:    d3f1        ..      BCC      0x80014e6 ; number + 38
        0x08001502:    2100        .!      MOVS     r1,#0
        0x08001504:    7001        .p      STRB     r1,[r0,#0]
        0x08001506:    bd30        0.      POP      {r4,r5,pc}
    $d
        0x08001508:    0001869f    ....    DCD    99999
        0x0800150c:    08001ccc    ....    DCD    134225100
    $t
    i.oled_service
    oled_service
        0x08001510:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08001514:    4607        .F      MOV      r7,r0
        0x08001516:    4841        AH      LDR      r0,[pc,#260] ; [0x800161c] = 0x2000007c
        0x08001518:    460b        .F      MOV      r3,r1
        0x0800151a:    b086        ..      SUB      sp,sp,#0x18
        0x0800151c:    6841        Ah      LDR      r1,[r0,#4]
        0x0800151e:    1a79        y.      SUBS     r1,r7,r1
        0x08001520:    d437        7.      BMI      0x8001592 ; oled_service + 130
        0x08001522:    4680        .F      MOV      r8,r0
        0x08001524:    6800        .h      LDR      r0,[r0,#0]
        0x08001526:    4e3e        >N      LDR      r6,[pc,#248] ; [0x8001620] = 0x2000046c
        0x08001528:    f44f7afa    O..z    MOV      r10,#0x1f4
        0x0800152c:    b160        `.      CBZ      r0,0x8001548 ; oled_service + 56
        0x0800152e:    f04f0c00    O...    MOV      r12,#0
        0x08001532:    466a        jF      MOV      r2,sp
        0x08001534:    eb0c004c    ..L.    ADD      r0,r12,r12,LSL #1
        0x08001538:    eb00100c    ....    ADD      r0,r0,r12,LSL #4
        0x0800153c:    18c1        ..      ADDS     r1,r0,r3
        0x0800153e:    2000        .       MOVS     r0,#0
        0x08001540:    780c        .x      LDRB     r4,[r1,#0]
        0x08001542:    b34c        L.      CBZ      r4,0x8001598 ; oled_service + 136
        0x08001544:    1c49        I.      ADDS     r1,r1,#1
        0x08001546:    e028        (.      B        0x800159a ; oled_service + 138
        0x08001548:    221a        ."      MOVS     r2,#0x1a
        0x0800154a:    4936        6I      LDR      r1,[pc,#216] ; [0x8001624] = 0x8001d9e
        0x0800154c:    2000        .       MOVS     r0,#0
        0x0800154e:    f000fa8b    ....    BL       transfer ; 0x8001a68
        0x08001552:    f8c80000    ....    STR      r0,[r8,#0]
        0x08001556:    2800        .(      CMP      r0,#0
        0x08001558:    d002        ..      BEQ      0x8001560 ; oled_service + 80
        0x0800155a:    f04f0001    O...    MOV      r0,#1
        0x0800155e:    e000        ..      B        0x8001562 ; oled_service + 82
        0x08001560:    4650        PF      MOV      r0,r10
        0x08001562:    4438        8D      ADD      r0,r0,r7
        0x08001564:    f8c80004    ....    STR      r0,[r8,#4]
        0x08001568:    d013        ..      BEQ      0x8001592 ; oled_service + 130
        0x0800156a:    f04f0100    O...    MOV      r1,#0
        0x0800156e:    f04f0301    O...    MOV      r3,#1
        0x08001572:    eb0102c1    ....    ADD      r2,r1,r1,LSL #3
        0x08001576:    f04f0000    O...    MOV      r0,#0
        0x0800157a:    eb060242    ..B.    ADD      r2,r6,r2,LSL #1
        0x0800157e:    5c14        .\      LDRB     r4,[r2,r0]
        0x08001580:    b104        ..      CBZ      r4,0x8001584 ; oled_service + 116
        0x08001582:    5413        .T      STRB     r3,[r2,r0]
        0x08001584:    f1000001    ....    ADD      r0,r0,#1
        0x08001588:    2812        .(      CMP      r0,#0x12
        0x0800158a:    d3f8        ..      BCC      0x800157e ; oled_service + 110
        0x0800158c:    1c49        I.      ADDS     r1,r1,#1
        0x0800158e:    2904        .)      CMP      r1,#4
        0x08001590:    d3ef        ..      BCC      0x8001572 ; oled_service + 98
        0x08001592:    b006        ..      ADD      sp,sp,#0x18
        0x08001594:    e8bd87f0    ....    POP      {r4-r10,pc}
        0x08001598:    2420         $      MOVS     r4,#0x20
        0x0800159a:    5414        .T      STRB     r4,[r2,r0]
        0x0800159c:    1c40        @.      ADDS     r0,r0,#1
        0x0800159e:    2812        .(      CMP      r0,#0x12
        0x080015a0:    d3ce        ..      BCC      0x8001540 ; oled_service + 48
        0x080015a2:    eb0c00cc    ....    ADD      r0,r12,r12,LSL #3
        0x080015a6:    2400        .$      MOVS     r4,#0
        0x080015a8:    eb060540    ..@.    ADD      r5,r6,r0,LSL #1
        0x080015ac:    5d11        .]      LDRB     r1,[r2,r4]
        0x080015ae:    5d28        (]      LDRB     r0,[r5,r4]
        0x080015b0:    b900        ..      CBNZ     r0,0x80015b4 ; oled_service + 164
        0x080015b2:    2020                MOVS     r0,#0x20
        0x080015b4:    4281        .B      CMP      r1,r0
        0x080015b6:    d102        ..      BNE      0x80015be ; oled_service + 174
        0x080015b8:    1c64        d.      ADDS     r4,r4,#1
        0x080015ba:    2c12        .,      CMP      r4,#0x12
        0x080015bc:    d3f6        ..      BCC      0x80015ac ; oled_service + 156
        0x080015be:    2c12        .,      CMP      r4,#0x12
        0x080015c0:    d001        ..      BEQ      0x80015c6 ; oled_service + 182
        0x080015c2:    1c66        f.      ADDS     r6,r4,#1
        0x080015c4:    e00f        ..      B        0x80015e6 ; oled_service + 214
        0x080015c6:    f10c0c01    ....    ADD      r12,r12,#1
        0x080015ca:    f1bc0f04    ....    CMP      r12,#4
        0x080015ce:    d3b1        ..      BCC      0x8001534 ; oled_service + 36
        0x080015d0:    3719        .7      ADDS     r7,r7,#0x19
        0x080015d2:    f8c87004    ...p    STR      r7,[r8,#4]
        0x080015d6:    e7dc        ..      B        0x8001592 ; oled_service + 130
        0x080015d8:    5d91        .]      LDRB     r1,[r2,r6]
        0x080015da:    5da8        .]      LDRB     r0,[r5,r6]
        0x080015dc:    b900        ..      CBNZ     r0,0x80015e0 ; oled_service + 208
        0x080015de:    2020                MOVS     r0,#0x20
        0x080015e0:    4281        .B      CMP      r1,r0
        0x080015e2:    d002        ..      BEQ      0x80015ea ; oled_service + 218
        0x080015e4:    1c76        v.      ADDS     r6,r6,#1
        0x080015e6:    2e12        ..      CMP      r6,#0x12
        0x080015e8:    d3f6        ..      BCC      0x80015d8 ; oled_service + 200
        0x080015ea:    4691        .F      MOV      r9,r2
        0x080015ec:    1913        ..      ADDS     r3,r2,r4
        0x080015ee:    1b32        2.      SUBS     r2,r6,r4
        0x080015f0:    4621        !F      MOV      r1,r4
        0x080015f2:    4660        `F      MOV      r0,r12
        0x080015f4:    f7fffc2e    ....    BL       draw_run ; 0x8000e54
        0x080015f8:    f8c80000    ....    STR      r0,[r8,#0]
        0x080015fc:    b148        H.      CBZ      r0,0x8001612 ; oled_service + 258
        0x080015fe:    4649        IF      MOV      r1,r9
        0x08001600:    42b4        .B      CMP      r4,r6
        0x08001602:    d203        ..      BCS      0x800160c ; oled_service + 252
        0x08001604:    5d0b        .]      LDRB     r3,[r1,r4]
        0x08001606:    552b        +U      STRB     r3,[r5,r4]
        0x08001608:    1c64        d.      ADDS     r4,r4,#1
        0x0800160a:    e7f9        ..      B        0x8001600 ; oled_service + 240
        0x0800160c:    b108        ..      CBZ      r0,0x8001612 ; oled_service + 258
        0x0800160e:    2001        .       MOVS     r0,#1
        0x08001610:    e000        ..      B        0x8001614 ; oled_service + 260
        0x08001612:    4650        PF      MOV      r0,r10
        0x08001614:    4438        8D      ADD      r0,r0,r7
        0x08001616:    f8c80004    ....    STR      r0,[r8,#4]
        0x0800161a:    e7ba        ..      B        0x8001592 ; oled_service + 130
    $d
        0x0800161c:    2000007c    |..     DCD    536871036
        0x08001620:    2000046c    l..     DCD    536872044
        0x08001624:    08001d9e    ....    DCD    134225310
    $t
    i.put
    put
        0x08001628:    4a02        .J      LDR      r2,[pc,#8] ; [0x8001634] = 0x200002e0
        0x0800162a:    5411        .T      STRB     r1,[r2,r0]
        0x0800162c:    4410        .D      ADD      r0,r0,r2
        0x0800162e:    0a09        ..      LSRS     r1,r1,#8
        0x08001630:    7041        Ap      STRB     r1,[r0,#1]
        0x08001632:    4770        pG      BX       lr
    $d
        0x08001634:    200002e0    ...     DCD    536871648
    $t
    i.receive
    receive
        0x08001638:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x0800163c:    4c40        @L      LDR      r4,[pc,#256] ; [0x8001740] = 0x20000318
        0x0800163e:    2700        .'      MOVS     r7,#0
        0x08001640:    f1a40624    ..$.    SUB      r6,r4,#0x24
        0x08001644:    f64e2260    N.`"    MOV      r2,#0xea60
        0x08001648:    6237        7b      STR      r7,[r6,#0x20]
        0x0800164a:    69f0        .i      LDR      r0,[r6,#0x1c]
        0x0800164c:    493d        =I      LDR      r1,[pc,#244] ; [0x8001744] = 0x20000000
        0x0800164e:    f5a47513    ...u    SUB      r5,r4,#0x24c
        0x08001652:    4290        .B      CMP      r0,r2
        0x08001654:    da01        ..      BGE      0x800165a ; receive + 34
        0x08001656:    1c40        @.      ADDS     r0,r0,#1
        0x08001658:    61f0        .a      STR      r0,[r6,#0x1c]
        0x0800165a:    4688        .F      MOV      r8,r1
        0x0800165c:    46c4        .F      MOV      r12,r8
        0x0800165e:    f8d8004c    ..L.    LDR      r0,[r8,#0x4c]
        0x08001662:    f8d81050    ..P.    LDR      r1,[r8,#0x50]
        0x08001666:    4288        .B      CMP      r0,r1
        0x08001668:    d068        h.      BEQ      0x800173c ; receive + 260
        0x0800166a:    4837        7H      LDR      r0,[pc,#220] ; [0x8001748] = 0x200001e0
        0x0800166c:    f8dc104c    ..L.    LDR      r1,[r12,#0x4c]
        0x08001670:    5c41        A\      LDRB     r1,[r0,r1]
        0x08001672:    f8dc004c    ..L.    LDR      r0,[r12,#0x4c]
        0x08001676:    1c40        @.      ADDS     r0,r0,#1
        0x08001678:    f000007f    ....    AND      r0,r0,#0x7f
        0x0800167c:    f8cc004c    ..L.    STR      r0,[r12,#0x4c]
        0x08001680:    f8dc0014    ....    LDR      r0,[r12,#0x14]
        0x08001684:    b110        ..      CBZ      r0,0x800168c ; receive + 84
        0x08001686:    2801        .(      CMP      r0,#1
        0x08001688:    d003        ..      BEQ      0x8001692 ; receive + 90
        0x0800168a:    e00c        ..      B        0x80016a6 ; receive + 110
        0x0800168c:    29a5        .)      CMP      r1,#0xa5
        0x0800168e:    d1e5        ..      BNE      0x800165c ; receive + 36
        0x08001690:    e009        ..      B        0x80016a6 ; receive + 110
        0x08001692:    295a        Z)      CMP      r1,#0x5a
        0x08001694:    d007        ..      BEQ      0x80016a6 ; receive + 110
        0x08001696:    29a5        .)      CMP      r1,#0xa5
        0x08001698:    d003        ..      BEQ      0x80016a2 ; receive + 106
        0x0800169a:    2000        .       MOVS     r0,#0
        0x0800169c:    f8c80014    ....    STR      r0,[r8,#0x14]
        0x080016a0:    e7dc        ..      B        0x800165c ; receive + 36
        0x080016a2:    2001        .       MOVS     r0,#1
        0x080016a4:    e7fa        ..      B        0x800169c ; receive + 100
        0x080016a6:    5429        )T      STRB     r1,[r5,r0]
        0x080016a8:    1c40        @.      ADDS     r0,r0,#1
        0x080016aa:    f8cc0014    ....    STR      r0,[r12,#0x14]
        0x080016ae:    2814        .(      CMP      r0,#0x14
        0x080016b0:    d3d4        ..      BCC      0x800165c ; receive + 36
        0x080016b2:    2200        ."      MOVS     r2,#0
        0x080016b4:    4610        .F      MOV      r0,r2
        0x080016b6:    f8cc7014    ...p    STR      r7,[r12,#0x14]
        0x080016ba:    5c2b        +\      LDRB     r3,[r5,r0]
        0x080016bc:    1c40        @.      ADDS     r0,r0,#1
        0x080016be:    441a        .D      ADD      r2,r2,r3
        0x080016c0:    2812        .(      CMP      r0,#0x12
        0x080016c2:    d3fa        ..      BCC      0x80016ba ; receive + 130
        0x080016c4:    290a        .)      CMP      r1,#0xa
        0x080016c6:    d1c9        ..      BNE      0x800165c ; receive + 36
        0x080016c8:    78a8        .x      LDRB     r0,[r5,#2]
        0x080016ca:    2802        .(      CMP      r0,#2
        0x080016cc:    d1c6        ..      BNE      0x800165c ; receive + 36
        0x080016ce:    7ca9        .|      LDRB     r1,[r5,#0x12]
        0x080016d0:    b2d0        ..      UXTB     r0,r2
        0x080016d2:    4288        .B      CMP      r0,r1
        0x080016d4:    d1c2        ..      BNE      0x800165c ; receive + 36
        0x080016d6:    f8dc0018    ....    LDR      r0,[r12,#0x18]
        0x080016da:    b158        X.      CBZ      r0,0x80016f4 ; receive + 188
        0x080016dc:    78e8        .x      LDRB     r0,[r5,#3]
        0x080016de:    f89c1000    ....    LDRB     r1,[r12,#0]
        0x080016e2:    4288        .B      CMP      r0,r1
        0x080016e4:    d0ba        ..      BEQ      0x800165c ; receive + 36
        0x080016e6:    69f2        .i      LDR      r2,[r6,#0x1c]
        0x080016e8:    2a1e        .*      CMP      r2,#0x1e
        0x080016ea:    da03        ..      BGE      0x80016f4 ; receive + 188
        0x080016ec:    1a40        @.      SUBS     r0,r0,r1
        0x080016ee:    b2c0        ..      UXTB     r0,r0
        0x080016f0:    287f        .(      CMP      r0,#0x7f
        0x080016f2:    d8b3        ..      BHI      0x800165c ; receive + 36
        0x080016f4:    78e8        .x      LDRB     r0,[r5,#3]
        0x080016f6:    f88c0000    ....    STRB     r0,[r12,#0]
        0x080016fa:    2001        .       MOVS     r0,#1
        0x080016fc:    f8cc0018    ....    STR      r0,[r12,#0x18]
        0x08001700:    e9c67007    ...p    STRD     r7,r0,[r6,#0x1c]
        0x08001704:    1d28        (.      ADDS     r0,r5,#4
        0x08001706:    f000fa99    ....    BL       word ; 0x8001c3c
        0x0800170a:    6020         `      STR      r0,[r4,#0]
        0x0800170c:    1da8        ..      ADDS     r0,r5,#6
        0x0800170e:    f000fa95    ....    BL       word ; 0x8001c3c
        0x08001712:    6060        ``      STR      r0,[r4,#4]
        0x08001714:    480d        .H      LDR      r0,[pc,#52] ; [0x800174c] = 0x200000d4
        0x08001716:    f000fa91    ....    BL       word ; 0x8001c3c
        0x0800171a:    61a0        .a      STR      r0,[r4,#0x18]
        0x0800171c:    480b        .H      LDR      r0,[pc,#44] ; [0x800174c] = 0x200000d4
        0x0800171e:    1c80        ..      ADDS     r0,r0,#2
        0x08001720:    f000fa8c    ....    BL       word ; 0x8001c3c
        0x08001724:    61e0        .a      STR      r0,[r4,#0x1c]
        0x08001726:    7b28        ({      LDRB     r0,[r5,#0xc]
        0x08001728:    60a0        .`      STR      r0,[r4,#8]
        0x0800172a:    7b68        h{      LDRB     r0,[r5,#0xd]
        0x0800172c:    60e0        .`      STR      r0,[r4,#0xc]
        0x0800172e:    7ba8        .{      LDRB     r0,[r5,#0xe]
        0x08001730:    6120         a      STR      r0,[r4,#0x10]
        0x08001732:    7be8        .{      LDRB     r0,[r5,#0xf]
        0x08001734:    6160        `a      STR      r0,[r4,#0x14]
        0x08001736:    7c28        (|      LDRB     r0,[r5,#0x10]
        0x08001738:    6220         b      STR      r0,[r4,#0x20]
        0x0800173a:    e78f        ..      B        0x800165c ; receive + 36
        0x0800173c:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08001740:    20000318    ...     DCD    536871704
        0x08001744:    20000000    ...     DCD    536870912
        0x08001748:    200001e0    ...     DCD    536871392
        0x0800174c:    200000d4    ...     DCD    536871124
    $t
    i.render
    render
        0x08001750:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08001754:    4604        .F      MOV      r4,r0
        0x08001756:    68c0        .h      LDR      r0,[r0,#0xc]
        0x08001758:    460f        .F      MOV      r7,r1
        0x0800175a:    281e        .(      CMP      r0,#0x1e
        0x0800175c:    da01        ..      BGE      0x8001762 ; render + 18
        0x0800175e:    2501        .%      MOVS     r5,#1
        0x08001760:    e000        ..      B        0x8001764 ; render + 20
        0x08001762:    2500        .%      MOVS     r5,#0
        0x08001764:    68a6        .h      LDR      r6,[r4,#8]
        0x08001766:    f106005a    ..Z.    ADD      r0,r6,#0x5a
        0x0800176a:    28b5        .(      CMP      r0,#0xb5
        0x0800176c:    d300        ..      BCC      0x8001770 ; render + 32
        0x0800176e:    2600        .&      MOVS     r6,#0
        0x08001770:    a12a        *.      ADR      r1,{pc}+0xac ; 0x800181c
        0x08001772:    4638        8F      MOV      r0,r7
        0x08001774:    f7fefd8f    ....    BL       append ; 0x8000296
        0x08001778:    6821        !h      LDR      r1,[r4,#0]
        0x0800177a:    f7fffea1    ....    BL       number ; 0x80014c0
        0x0800177e:    a128        (.      ADR      r1,{pc}+0xa2 ; 0x8001820
        0x08001780:    f7fefd89    ....    BL       append ; 0x8000296
        0x08001784:    b11d        ..      CBZ      r5,0x800178e ; render + 62
        0x08001786:    6861        ah      LDR      r1,[r4,#4]
        0x08001788:    f7fffe9a    ....    BL       number ; 0x80014c0
        0x0800178c:    e002        ..      B        0x8001794 ; render + 68
        0x0800178e:    a125        %.      ADR      r1,{pc}+0x96 ; 0x8001824
        0x08001790:    f7fefd81    ....    BL       append ; 0x8000296
        0x08001794:    a125        %.      ADR      r1,{pc}+0x98 ; 0x800182c
        0x08001796:    f1070013    ....    ADD      r0,r7,#0x13
        0x0800179a:    f7fefd7c    ..|.    BL       append ; 0x8000296
        0x0800179e:    b135        5.      CBZ      r5,0x80017ae ; render + 94
        0x080017a0:    e9d42100    ...!    LDRD     r2,r1,[r4,#0]
        0x080017a4:    1a89        ..      SUBS     r1,r1,r2
        0x080017a6:    1b89        ..      SUBS     r1,r1,r6
        0x080017a8:    f7fffe8a    ....    BL       number ; 0x80014c0
        0x080017ac:    e002        ..      B        0x80017b4 ; render + 100
        0x080017ae:    a11d        ..      ADR      r1,{pc}+0x76 ; 0x8001824
        0x080017b0:    f7fefd71    ..q.    BL       append ; 0x8000296
        0x080017b4:    6aa1        .j      LDR      r1,[r4,#0x28]
        0x080017b6:    b119        ..      CBZ      r1,0x80017c0 ; render + 112
        0x080017b8:    b115        ..      CBZ      r5,0x80017c0 ; render + 112
        0x080017ba:    a11d        ..      ADR      r1,{pc}+0x76 ; 0x8001830
        0x080017bc:    f7fefd6b    ..k.    BL       append ; 0x8000296
        0x080017c0:    a11d        ..      ADR      r1,{pc}+0x78 ; 0x8001838
        0x080017c2:    f1070026    ..&.    ADD      r0,r7,#0x26
        0x080017c6:    f7fefd66    ..f.    BL       append ; 0x8000296
        0x080017ca:    4606        .F      MOV      r6,r0
        0x080017cc:    69e0        .i      LDR      r0,[r4,#0x1c]
        0x080017ce:    f7fffbc3    ....    BL       grip_status ; 0x8000f58
        0x080017d2:    f8060b01    ....    STRB     r0,[r6],#1
        0x080017d6:    b11d        ..      CBZ      r5,0x80017e0 ; render + 144
        0x080017d8:    6a20         j      LDR      r0,[r4,#0x20]
        0x080017da:    f7fffbbd    ....    BL       grip_status ; 0x8000f58
        0x080017de:    e000        ..      B        0x80017e2 ; render + 146
        0x080017e0:    202d        -       MOVS     r0,#0x2d
        0x080017e2:    7030        0p      STRB     r0,[r6,#0]
        0x080017e4:    1c70        p.      ADDS     r0,r6,#1
        0x080017e6:    a116        ..      ADR      r1,{pc}+0x5a ; 0x8001840
        0x080017e8:    f7fefd55    ..U.    BL       append ; 0x8000296
        0x080017ec:    7d21        !}      LDRB     r1,[r4,#0x14]
        0x080017ee:    3130        01      ADDS     r1,r1,#0x30
        0x080017f0:    f8001b01    ....    STRB     r1,[r0],#1
        0x080017f4:    b11d        ..      CBZ      r5,0x80017fe ; render + 174
        0x080017f6:    7e21        !~      LDRB     r1,[r4,#0x18]
        0x080017f8:    3130        01      ADDS     r1,r1,#0x30
        0x080017fa:    b2c9        ..      UXTB     r1,r1
        0x080017fc:    e000        ..      B        0x8001800 ; render + 176
        0x080017fe:    212d        -!      MOVS     r1,#0x2d
        0x08001800:    7001        .p      STRB     r1,[r0,#0]
        0x08001802:    2100        .!      MOVS     r1,#0
        0x08001804:    7041        Ap      STRB     r1,[r0,#1]
        0x08001806:    4620         F      MOV      r0,r4
        0x08001808:    f7fffbb6    ....    BL       guidance ; 0x8000f78
        0x0800180c:    4601        .F      MOV      r1,r0
        0x0800180e:    f1070039    ..9.    ADD      r0,r7,#0x39
        0x08001812:    e8bd41f0    ...A    POP      {r4-r8,lr}
        0x08001816:    f7febd3e    ..>.    B        append ; 0x8000296
    $d
        0x0800181a:    0000        ..      DCW    0
        0x0800181c:    0000004d    M...    DCD    77
        0x08001820:    00005320     S..    DCD    21280
        0x08001824:    2d2d2d2d    ----    DCD    757935405
        0x08001828:    00002d2d    --..    DCD    11565
        0x0800182c:    00000045    E...    DCD    69
        0x08001830:    414c4120     ALA    DCD    1095516448
        0x08001834:    00004d52    RM..    DCD    19794
        0x08001838:    50495247    GRIP    DCD    1346982471
        0x0800183c:    00000020     ...    DCD    32
        0x08001840:    00004620     F..    DCD    17952
    $t
    i.snapshot
    snapshot
        0x08001844:    b570        p.      PUSH     {r4-r6,lr}
        0x08001846:    4e1c        .N      LDR      r6,[pc,#112] ; [0x80018b8] = 0x20000318
        0x08001848:    b094        ..      SUB      sp,sp,#0x50
        0x0800184a:    4604        .F      MOV      r4,r0
        0x0800184c:    f5a675f6    ...u    SUB      r5,r6,#0x1ec
        0x08001850:    b672        r.      CPSID    i
        0x08001852:    481a        .H      LDR      r0,[pc,#104] ; [0x80018bc] = 0x40020410
        0x08001854:    6800        .h      LDR      r0,[r0,#0]
        0x08001856:    6360        `c      STR      r0,[r4,#0x34]
        0x08001858:    4819        .H      LDR      r0,[pc,#100] ; [0x80018c0] = 0x20000000
        0x0800185a:    6e00        .n      LDR      r0,[r0,#0x60]
        0x0800185c:    4916        .I      LDR      r1,[pc,#88] ; [0x80018b8] = 0x20000318
        0x0800185e:    63a0        .c      STR      r0,[r4,#0x38]
        0x08001860:    2224        $"      MOVS     r2,#0x24
        0x08001862:    3124        $1      ADDS     r1,r1,#0x24
        0x08001864:    a802        ..      ADD      r0,sp,#8
        0x08001866:    f7fefcab    ....    BL       __aeabi_memcpy4 ; 0x80001c0
        0x0800186a:    2224        $"      MOVS     r2,#0x24
        0x0800186c:    4631        1F      MOV      r1,r6
        0x0800186e:    a80b        ..      ADD      r0,sp,#0x2c
        0x08001870:    f7fefca6    ....    BL       __aeabi_memcpy4 ; 0x80001c0
        0x08001874:    9802        ..      LDR      r0,[sp,#8]
        0x08001876:    6020         `      STR      r0,[r4,#0]
        0x08001878:    980b        ..      LDR      r0,[sp,#0x2c]
        0x0800187a:    6060        ``      STR      r0,[r4,#4]
        0x0800187c:    6de8        .m      LDR      r0,[r5,#0x5c]
        0x0800187e:    60a0        .`      STR      r0,[r4,#8]
        0x08001880:    480d        .H      LDR      r0,[pc,#52] ; [0x80018b8] = 0x20000318
        0x08001882:    3824        $8      SUBS     r0,r0,#0x24
        0x08001884:    69c0        .i      LDR      r0,[r0,#0x1c]
        0x08001886:    60e0        .`      STR      r0,[r4,#0xc]
        0x08001888:    9804        ..      LDR      r0,[sp,#0x10]
        0x0800188a:    6120         a      STR      r0,[r4,#0x10]
        0x0800188c:    9805        ..      LDR      r0,[sp,#0x14]
        0x0800188e:    6160        `a      STR      r0,[r4,#0x14]
        0x08001890:    980e        ..      LDR      r0,[sp,#0x38]
        0x08001892:    61a0        .a      STR      r0,[r4,#0x18]
        0x08001894:    980a        ..      LDR      r0,[sp,#0x28]
        0x08001896:    61e0        .a      STR      r0,[r4,#0x1c]
        0x08001898:    9813        ..      LDR      r0,[sp,#0x4c]
        0x0800189a:    6220         b      STR      r0,[r4,#0x20]
        0x0800189c:    9806        ..      LDR      r0,[sp,#0x18]
        0x0800189e:    6260        `b      STR      r0,[r4,#0x24]
        0x080018a0:    9807        ..      LDR      r0,[sp,#0x1c]
        0x080018a2:    9910        ..      LDR      r1,[sp,#0x40]
        0x080018a4:    4308        .C      ORRS     r0,r0,r1
        0x080018a6:    62a0        .b      STR      r0,[r4,#0x28]
        0x080018a8:    6fe8        .o      LDR      r0,[r5,#0x7c]
        0x080018aa:    62e0        .b      STR      r0,[r4,#0x2c]
        0x080018ac:    6fa8        .o      LDR      r0,[r5,#0x78]
        0x080018ae:    6320         c      STR      r0,[r4,#0x30]
        0x080018b0:    b662        b.      CPSIE    i
        0x080018b2:    b014        ..      ADD      sp,sp,#0x50
        0x080018b4:    bd70        p.      POP      {r4-r6,pc}
    $d
        0x080018b6:    0000        ..      DCW    0
        0x080018b8:    20000318    ...     DCD    536871704
        0x080018bc:    40020410    ...@    DCD    1073873936
        0x080018c0:    20000000    ...     DCD    536870912
    $t
    i.tick
    tick
        0x080018c4:    e92d5ff0    -.._    PUSH     {r4-r12,lr}
        0x080018c8:    4e5e        ^N      LDR      r6,[pc,#376] ; [0x8001a44] = 0x20000000
        0x080018ca:    6e70        pn      LDR      r0,[r6,#0x64]
        0x080018cc:    2800        .(      CMP      r0,#0
        0x080018ce:    d06f        o.      BEQ      0x80019b0 ; tick + 236
        0x080018d0:    6e30        0n      LDR      r0,[r6,#0x60]
        0x080018d2:    07c0        ..      LSLS     r0,r0,#31
        0x080018d4:    d002        ..      BEQ      0x80018dc ; tick + 24
        0x080018d6:    f44f3080    O..0    MOV      r0,#0x10000
        0x080018da:    e000        ..      B        0x80018de ; tick + 26
        0x080018dc:    2001        .       MOVS     r0,#1
        0x080018de:    495a        ZI      LDR      r1,[pc,#360] ; [0x8001a48] = 0x40020000
        0x080018e0:    6188        .a      STR      r0,[r1,#0x18]
        0x080018e2:    6e30        0n      LDR      r0,[r6,#0x60]
        0x080018e4:    b908        ..      CBNZ     r0,0x80018ea ; tick + 38
        0x080018e6:    4678        xF      MOV      r0,pc
        0x080018e8:    67b0        .g      STR      r0,[r6,#0x78]
        0x080018ea:    f8d19010    ....    LDR      r9,[r1,#0x10]
        0x080018ee:    468a        .F      MOV      r10,r1
        0x080018f0:    4856        VH      LDR      r0,[pc,#344] ; [0x8001a4c] = 0x40020410
        0x080018f2:    6805        .h      LDR      r5,[r0,#0]
        0x080018f4:    6e30        0n      LDR      r0,[r6,#0x60]
        0x080018f6:    43ec        .C      MVNS     r4,r5
        0x080018f8:    1c40        @.      ADDS     r0,r0,#1
        0x080018fa:    6630        0f      STR      r0,[r6,#0x60]
        0x080018fc:    f7fffe9c    ....    BL       receive ; 0x8001638
        0x08001900:    4b50        PK      LDR      r3,[pc,#320] ; [0x8001a44] = 0x20000000
        0x08001902:    f4047090    ...p    AND      r0,r4,#0x120
        0x08001906:    3324        $3      ADDS     r3,r3,#0x24
        0x08001908:    1f1a        ..      SUBS     r2,r3,#4
        0x0800190a:    1f11        ..      SUBS     r1,r2,#4
        0x0800190c:    f7fffa90    ....    BL       debounce ; 0x8000e30
        0x08001910:    4f4f        OO      LDR      r7,[pc,#316] ; [0x8001a50] = 0x200002f4
        0x08001912:    f04f0b01    O...    MOV      r11,#1
        0x08001916:    4680        .F      MOV      r8,r0
        0x08001918:    f8c7b000    ....    STR      r11,[r7,#0]
        0x0800191c:    6c30        0l      LDR      r0,[r6,#0x40]
        0x0800191e:    4b49        IK      LDR      r3,[pc,#292] ; [0x8001a44] = 0x20000000
        0x08001920:    6078        x`      STR      r0,[r7,#4]
        0x08001922:    3330        03      ADDS     r3,r3,#0x30
        0x08001924:    1f1a        ..      SUBS     r2,r3,#4
        0x08001926:    1f11        ..      SUBS     r1,r2,#4
        0x08001928:    f3c400c0    ....    UBFX     r0,r4,#3,#1
        0x0800192c:    f7fffa80    ....    BL       debounce ; 0x8000e30
        0x08001930:    60b8        .`      STR      r0,[r7,#8]
        0x08001932:    6cb2        .l      LDR      r2,[r6,#0x48]
        0x08001934:    f3c41100    ....    UBFX     r1,r4,#4,#1
        0x08001938:    4311        .C      ORRS     r1,r1,r2
        0x0800193a:    60f9        .`      STR      r1,[r7,#0xc]
        0x0800193c:    6e31        1n      LDR      r1,[r6,#0x60]
        0x0800193e:    290c        .)      CMP      r1,#0xc
        0x08001940:    d103        ..      BNE      0x800194a ; tick + 134
        0x08001942:    b110        ..      CBZ      r0,0x800194a ; tick + 134
        0x08001944:    2004        .       MOVS     r0,#4
        0x08001946:    f7feffb5    ....    BL       dc_lock ; 0x80008b4
        0x0800194a:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x0800194e:    6138        8a      STR      r0,[r7,#0x10]
        0x08001950:    f3c82000    ...     UBFX     r0,r8,#8,#1
        0x08001954:    6178        xa      STR      r0,[r7,#0x14]
        0x08001956:    f3c530c0    ...0    UBFX     r0,r5,#15,#1
        0x0800195a:    61b8        .a      STR      r0,[r7,#0x18]
        0x0800195c:    6e30        0n      LDR      r0,[r6,#0x60]
        0x0800195e:    f7fffc13    ....    BL       line ; 0x8001188
        0x08001962:    493b        ;I      LDR      r1,[pc,#236] ; [0x8001a50] = 0x200002f4
        0x08001964:    4602        .F      MOV      r2,r0
        0x08001966:    3148        H1      ADDS     r1,r1,#0x48
        0x08001968:    4839        9H      LDR      r0,[pc,#228] ; [0x8001a50] = 0x200002f4
        0x0800196a:    f7fefccf    ....    BL       control ; 0x800030c
        0x0800196e:    4b38        8K      LDR      r3,[pc,#224] ; [0x8001a50] = 0x200002f4
        0x08001970:    3348        H3      ADDS     r3,r3,#0x48
        0x08001972:    6a98        .j      LDR      r0,[r3,#0x28]
        0x08001974:    b138        8.      CBZ      r0,0x8001986 ; tick + 194
        0x08001976:    b672        r.      CPSID    i
        0x08001978:    6878        xh      LDR      r0,[r7,#4]
        0x0800197a:    6c31        1l      LDR      r1,[r6,#0x40]
        0x0800197c:    1a08        ..      SUBS     r0,r1,r0
        0x0800197e:    6430        0d      STR      r0,[r6,#0x40]
        0x08001980:    b662        b.      CPSIE    i
        0x08001982:    2000        .       MOVS     r0,#0
        0x08001984:    6078        x`      STR      r0,[r7,#4]
        0x08001986:    6ad9        .j      LDR      r1,[r3,#0x2c]
        0x08001988:    b109        ..      CBZ      r1,0x800198e ; tick + 202
        0x0800198a:    2000        .       MOVS     r0,#0
        0x0800198c:    e000        ..      B        0x8001990 ; tick + 204
        0x0800198e:    6a58        Xj      LDR      r0,[r3,#0x24]
        0x08001990:    ea5f6209    _..b    LSLS     r2,r9,#24
        0x08001994:    d502        ..      BPL      0x800199c ; tick + 216
        0x08001996:    2203        ."      MOVS     r2,#3
        0x08001998:    fb90f0f2    ....    SDIV     r0,r0,r2
        0x0800199c:    04ea        ..      LSLS     r2,r5,#19
        0x0800199e:    f44f747a    O.zt    MOV      r4,#0x3e8
        0x080019a2:    d501        ..      BPL      0x80019a8 ; tick + 228
        0x080019a4:    2000        .       MOVS     r0,#0
        0x080019a6:    e008        ..      B        0x80019ba ; tick + 246
        0x080019a8:    42a0        .B      CMP      r0,r4
        0x080019aa:    dd02        ..      BLE      0x80019b2 ; tick + 238
        0x080019ac:    4620         F      MOV      r0,r4
        0x080019ae:    e004        ..      B        0x80019ba ; tick + 246
        0x080019b0:    e045        E.      B        0x8001a3e ; tick + 378
        0x080019b2:    4a28        (J      LDR      r2,[pc,#160] ; [0x8001a54] = 0xfffffc18
        0x080019b4:    4290        .B      CMP      r0,r2
        0x080019b6:    da00        ..      BGE      0x80019ba ; tick + 246
        0x080019b8:    4610        .F      MOV      r0,r2
        0x080019ba:    b111        ..      CBZ      r1,0x80019c2 ; tick + 254
        0x080019bc:    f44f4100    O..A    MOV      r1,#0x8000
        0x080019c0:    e001        ..      B        0x80019c6 ; tick + 258
        0x080019c2:    f04f4100    O..A    MOV      r1,#0x80000000
        0x080019c6:    f8ca1018    ....    STR      r1,[r10,#0x18]
        0x080019ca:    2800        .(      CMP      r0,#0
        0x080019cc:    dd01        ..      BLE      0x80019d2 ; tick + 270
        0x080019ce:    4922        "I      LDR      r1,[pc,#136] ; [0x8001a58] = 0x20001
        0x080019d0:    e004        ..      B        0x80019dc ; tick + 280
        0x080019d2:    da01        ..      BGE      0x80019d8 ; tick + 276
        0x080019d4:    4921        !I      LDR      r1,[pc,#132] ; [0x8001a5c] = 0x10002
        0x080019d6:    e001        ..      B        0x80019dc ; tick + 280
        0x080019d8:    f44f3140    O.@1    MOV      r1,#0x30000
        0x080019dc:    691a        .i      LDR      r2,[r3,#0x10]
        0x080019de:    b112        ..      CBZ      r2,0x80019e6 ; tick + 290
        0x080019e0:    f04f0209    O...    MOV      r2,#9
        0x080019e4:    e001        ..      B        0x80019ea ; tick + 294
        0x080019e6:    f04f0219    O...    MOV      r2,#0x19
        0x080019ea:    fa0bf202    ....    LSL      r2,r11,r2
        0x080019ee:    ea410102    A...    ORR      r1,r1,r2
        0x080019f2:    695a        Zi      LDR      r2,[r3,#0x14]
        0x080019f4:    b90a        ..      CBNZ     r2,0x80019fa ; tick + 310
        0x080019f6:    68da        .h      LDR      r2,[r3,#0xc]
        0x080019f8:    b112        ..      CBZ      r2,0x8001a00 ; tick + 316
        0x080019fa:    f04f020a    O...    MOV      r2,#0xa
        0x080019fe:    e001        ..      B        0x8001a04 ; tick + 320
        0x08001a00:    f04f021a    O...    MOV      r2,#0x1a
        0x08001a04:    fa0bf502    ....    LSL      r5,r11,r2
        0x08001a08:    4a15        .J      LDR      r2,[pc,#84] ; [0x8001a60] = 0x40020418
        0x08001a0a:    ea410105    A...    ORR      r1,r1,r5
        0x08001a0e:    6011        .`      STR      r1,[r2,#0]
        0x08001a10:    2800        .(      CMP      r0,#0
        0x08001a12:    d003        ..      BEQ      0x8001a1c ; tick + 344
        0x08001a14:    da03        ..      BGE      0x8001a1e ; tick + 346
        0x08001a16:    f1c00000    ....    RSB      r0,r0,#0
        0x08001a1a:    e000        ..      B        0x8001a1e ; tick + 346
        0x08001a1c:    4620         F      MOV      r0,r4
        0x08001a1e:    4911        .I      LDR      r1,[pc,#68] ; [0x8001a64] = 0x40000434
        0x08001a20:    6008        .`      STR      r0,[r1,#0]
        0x08001a22:    6e30        0n      LDR      r0,[r6,#0x60]
        0x08001a24:    f04f0105    O...    MOV      r1,#5
        0x08001a28:    fbb0f2f1    ....    UDIV     r2,r0,r1
        0x08001a2c:    fb010012    ....    MLS      r0,r1,r2,r0
        0x08001a30:    2801        .(      CMP      r0,#1
        0x08001a32:    d104        ..      BNE      0x8001a3e ; tick + 378
        0x08001a34:    4648        HF      MOV      r0,r9
        0x08001a36:    e8bd5ff0    ..._    POP      {r4-r12,lr}
        0x08001a3a:    f000b859    ..Y.    B.W      transmit ; 0x8001af0
        0x08001a3e:    e8bd9ff0    ....    POP      {r4-r12,pc}
    $d
        0x08001a42:    0000        ..      DCW    0
        0x08001a44:    20000000    ...     DCD    536870912
        0x08001a48:    40020000    ...@    DCD    1073872896
        0x08001a4c:    40020410    ...@    DCD    1073873936
        0x08001a50:    200002f4    ...     DCD    536871668
        0x08001a54:    fffffc18    ....    DCD    4294966296
        0x08001a58:    00020001    ....    DCD    131073
        0x08001a5c:    00010002    ....    DCD    65538
        0x08001a60:    40020418    ...@    DCD    1073873944
        0x08001a64:    40000434    4..@    DCD    1073742900
    $t
    i.transfer
    transfer
        0x08001a68:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08001a6c:    4f1f        .O      LDR      r7,[pc,#124] ; [0x8001aec] = 0x40020418
        0x08001a6e:    4604        .F      MOV      r4,r0
        0x08001a70:    f44f40c0    O..@    MOV      r0,#0x6000
        0x08001a74:    4616        .F      MOV      r6,r2
        0x08001a76:    460d        .F      MOV      r5,r1
        0x08001a78:    6038        8`      STR      r0,[r7,#0]
        0x08001a7a:    f7fefc16    ....    BL       bus_delay ; 0x80002aa
        0x08001a7e:    481b        .H      LDR      r0,[pc,#108] ; [0x8001aec] = 0x40020418
        0x08001a80:    3808        .8      SUBS     r0,r0,#8
        0x08001a82:    6800        .h      LDR      r0,[r0,#0]
        0x08001a84:    f3c03041    ..A0    UBFX     r0,r0,#13,#2
        0x08001a88:    2803        .(      CMP      r0,#3
        0x08001a8a:    d002        ..      BEQ      0x8001a92 ; transfer + 42
        0x08001a8c:    2000        .       MOVS     r0,#0
        0x08001a8e:    e8bd81f0    ....    POP      {r4-r8,pc}
        0x08001a92:    f04f4080    O..@    MOV      r0,#0x40000000
        0x08001a96:    6038        8`      STR      r0,[r7,#0]
        0x08001a98:    f7fefc07    ....    BL       bus_delay ; 0x80002aa
        0x08001a9c:    f04f5000    O..P    MOV      r0,#0x20000000
        0x08001aa0:    6038        8`      STR      r0,[r7,#0]
        0x08001aa2:    2078        x       MOVS     r0,#0x78
        0x08001aa4:    f000f8d0    ....    BL       write_byte ; 0x8001c48
        0x08001aa8:    b128        (.      CBZ      r0,0x8001ab6 ; transfer + 78
        0x08001aaa:    4620         F      MOV      r0,r4
        0x08001aac:    f000f8cc    ....    BL       write_byte ; 0x8001c48
        0x08001ab0:    b108        ..      CBZ      r0,0x8001ab6 ; transfer + 78
        0x08001ab2:    2401        .$      MOVS     r4,#1
        0x08001ab4:    e006        ..      B        0x8001ac4 ; transfer + 92
        0x08001ab6:    2400        .$      MOVS     r4,#0
        0x08001ab8:    e004        ..      B        0x8001ac4 ; transfer + 92
        0x08001aba:    f8150b01    ....    LDRB     r0,[r5],#1
        0x08001abe:    f000f8c3    ....    BL       write_byte ; 0x8001c48
        0x08001ac2:    4604        .F      MOV      r4,r0
        0x08001ac4:    b10c        ..      CBZ      r4,0x8001aca ; transfer + 98
        0x08001ac6:    1e76        v.      SUBS     r6,r6,#1
        0x08001ac8:    d2f7        ..      BCS      0x8001aba ; transfer + 82
        0x08001aca:    f04f40c0    O..@    MOV      r0,#0x60000000
        0x08001ace:    6038        8`      STR      r0,[r7,#0]
        0x08001ad0:    f7fefbeb    ....    BL       bus_delay ; 0x80002aa
        0x08001ad4:    f44f5000    O..P    MOV      r0,#0x2000
        0x08001ad8:    6038        8`      STR      r0,[r7,#0]
        0x08001ada:    f7fefbe6    ....    BL       bus_delay ; 0x80002aa
        0x08001ade:    f44f4080    O..@    MOV      r0,#0x4000
        0x08001ae2:    6038        8`      STR      r0,[r7,#0]
        0x08001ae4:    f7fefbe1    ....    BL       bus_delay ; 0x80002aa
        0x08001ae8:    4620         F      MOV      r0,r4
        0x08001aea:    e7d0        ..      B        0x8001a8e ; transfer + 38
    $d
        0x08001aec:    40020418    ...@    DCD    1073873944
    $t
    i.transmit
    transmit
        0x08001af0:    e92d41f0    -..A    PUSH     {r4-r8,lr}
        0x08001af4:    4f25        %O      LDR      r7,[pc,#148] ; [0x8001b8c] = 0x20000000
        0x08001af6:    4680        .F      MOV      r8,r0
        0x08001af8:    4c23        #L      LDR      r4,[pc,#140] ; [0x8001b88] = 0x2000033c
        0x08001afa:    6878        xh      LDR      r0,[r7,#4]
        0x08001afc:    2500        .%      MOVS     r5,#0
        0x08001afe:    2814        .(      CMP      r0,#0x14
        0x08001b00:    d340        @.      BCC      0x8001b84 ; transmit + 148
        0x08001b02:    ea5f60c8    _..`    LSLS     r0,r8,#27
        0x08001b06:    d43d        =.      BMI      0x8001b84 ; transmit + 148
        0x08001b08:    f1a4065c    ..\.    SUB      r6,r4,#0x5c
        0x08001b0c:    20a5        .       MOVS     r0,#0xa5
        0x08001b0e:    7030        0p      STRB     r0,[r6,#0]
        0x08001b10:    205a        Z       MOVS     r0,#0x5a
        0x08001b12:    7070        pp      STRB     r0,[r6,#1]
        0x08001b14:    2001        .       MOVS     r0,#1
        0x08001b16:    70b0        .p      STRB     r0,[r6,#2]
        0x08001b18:    7878        xx      LDRB     r0,[r7,#1]
        0x08001b1a:    70f0        .p      STRB     r0,[r6,#3]
        0x08001b1c:    1c40        @.      ADDS     r0,r0,#1
        0x08001b1e:    7078        xp      STRB     r0,[r7,#1]
        0x08001b20:    f1a40048    ..H.    SUB      r0,r4,#0x48
        0x08001b24:    6841        Ah      LDR      r1,[r0,#4]
        0x08001b26:    2004        .       MOVS     r0,#4
        0x08001b28:    f7fffd7e    ..~.    BL       put ; 0x8001628
        0x08001b2c:    2006        .       MOVS     r0,#6
        0x08001b2e:    6861        ah      LDR      r1,[r4,#4]
        0x08001b30:    f7fffd7a    ..z.    BL       put ; 0x8001628
        0x08001b34:    2008        .       MOVS     r0,#8
        0x08001b36:    69a1        .i      LDR      r1,[r4,#0x18]
        0x08001b38:    f7fffd76    ..v.    BL       put ; 0x8001628
        0x08001b3c:    200a        .       MOVS     r0,#0xa
        0x08001b3e:    69e1        .i      LDR      r1,[r4,#0x1c]
        0x08001b40:    f7fffd72    ..r.    BL       put ; 0x8001628
        0x08001b44:    7a20         z      LDRB     r0,[r4,#8]
        0x08001b46:    7330        0s      STRB     r0,[r6,#0xc]
        0x08001b48:    7b20         {      LDRB     r0,[r4,#0xc]
        0x08001b4a:    7370        ps      STRB     r0,[r6,#0xd]
        0x08001b4c:    7c20         |      LDRB     r0,[r4,#0x10]
        0x08001b4e:    73b0        .s      STRB     r0,[r6,#0xe]
        0x08001b50:    7d20         }      LDRB     r0,[r4,#0x14]
        0x08001b52:    73f0        .s      STRB     r0,[r6,#0xf]
        0x08001b54:    f8940020    .. .    LDRB     r0,[r4,#0x20]
        0x08001b58:    7430        0t      STRB     r0,[r6,#0x10]
        0x08001b5a:    7838        8x      LDRB     r0,[r7,#0]
        0x08001b5c:    7470        pt      STRB     r0,[r6,#0x11]
        0x08001b5e:    2000        .       MOVS     r0,#0
        0x08001b60:    5c31        1\      LDRB     r1,[r6,r0]
        0x08001b62:    1c40        @.      ADDS     r0,r0,#1
        0x08001b64:    440d        .D      ADD      r5,r5,r1
        0x08001b66:    2812        .(      CMP      r0,#0x12
        0x08001b68:    d3fa        ..      BCC      0x8001b60 ; transmit + 112
        0x08001b6a:    f3c81040    ..@.    UBFX     r0,r8,#5,#1
        0x08001b6e:    4428        (D      ADD      r0,r0,r5
        0x08001b70:    74b0        .t      STRB     r0,[r6,#0x12]
        0x08001b72:    200a        .       MOVS     r0,#0xa
        0x08001b74:    74f0        .t      STRB     r0,[r6,#0x13]
        0x08001b76:    2000        .       MOVS     r0,#0
        0x08001b78:    6078        x`      STR      r0,[r7,#4]
        0x08001b7a:    4805        .H      LDR      r0,[pc,#20] ; [0x8001b90] = 0x40011000
        0x08001b7c:    68c1        .h      LDR      r1,[r0,#0xc]
        0x08001b7e:    f0410180    A...    ORR      r1,r1,#0x80
        0x08001b82:    60c1        .`      STR      r1,[r0,#0xc]
        0x08001b84:    e8bd81f0    ....    POP      {r4-r8,pc}
    $d
        0x08001b88:    2000033c    <..     DCD    536871740
        0x08001b8c:    20000000    ...     DCD    536870912
        0x08001b90:    40011000    ...@    DCD    1073811456
    $t
    i.uart_status
    uart_status
        0x08001b94:    b5fe        ..      PUSH     {r1-r7,lr}
        0x08001b96:    4e25        %N      LDR      r6,[pc,#148] ; [0x8001c2c] = 0x20000000
        0x08001b98:    6ef4        .n      LDR      r4,[r6,#0x6c]
        0x08001b9a:    6eb1        .n      LDR      r1,[r6,#0x68]
        0x08001b9c:    1b09        ..      SUBS     r1,r1,r4
        0x08001b9e:    1e49        I.      SUBS     r1,r1,#1
        0x08001ba0:    b2c9        ..      UXTB     r1,r1
        0x08001ba2:    2958        X)      CMP      r1,#0x58
        0x08001ba4:    d340        @.      BCC      0x8001c28 ; uart_status + 148
        0x08001ba6:    4d22        "M      LDR      r5,[pc,#136] ; [0x8001c30] = 0x2000036c
        0x08001ba8:    2100        .!      MOVS     r1,#0
        0x08001baa:    eb010241    ..A.    ADD      r2,r1,r1,LSL #1
        0x08001bae:    eb021201    ....    ADD      r2,r2,r1,LSL #4
        0x08001bb2:    4402        .D      ADD      r2,r2,r0
        0x08001bb4:    e003        ..      B        0x8001bbe ; uart_status + 42
        0x08001bb6:    552b        +U      STRB     r3,[r5,r4]
        0x08001bb8:    1c64        d.      ADDS     r4,r4,#1
        0x08001bba:    b2e4        ..      UXTB     r4,r4
        0x08001bbc:    1c52        R.      ADDS     r2,r2,#1
        0x08001bbe:    7813        .x      LDRB     r3,[r2,#0]
        0x08001bc0:    2b00        .+      CMP      r3,#0
        0x08001bc2:    d1f8        ..      BNE      0x8001bb6 ; uart_status + 34
        0x08001bc4:    2903        .)      CMP      r1,#3
        0x08001bc6:    d101        ..      BNE      0x8001bcc ; uart_status + 56
        0x08001bc8:    6f32        2o      LDR      r2,[r6,#0x70]
        0x08001bca:    b1b2        ..      CBZ      r2,0x8001bfa ; uart_status + 102
        0x08001bcc:    227c        |"      MOVS     r2,#0x7c
        0x08001bce:    552a        *U      STRB     r2,[r5,r4]
        0x08001bd0:    1c64        d.      ADDS     r4,r4,#1
        0x08001bd2:    1c49        I.      ADDS     r1,r1,#1
        0x08001bd4:    b2e4        ..      UXTB     r4,r4
        0x08001bd6:    2904        .)      CMP      r1,#4
        0x08001bd8:    d3e7        ..      BCC      0x8001baa ; uart_status + 22
        0x08001bda:    6f30        0o      LDR      r0,[r6,#0x70]
        0x08001bdc:    b1d0        ..      CBZ      r0,0x8001c14 ; uart_status + 128
        0x08001bde:    a115        ..      ADR      r1,{pc}+0x56 ; 0x8001c34
        0x08001be0:    4668        hF      MOV      r0,sp
        0x08001be2:    f7fefb58    ..X.    BL       append ; 0x8000296
        0x08001be6:    6f31        1o      LDR      r1,[r6,#0x70]
        0x08001be8:    f7fffc6a    ..j.    BL       number ; 0x80014c0
        0x08001bec:    6f70        po      LDR      r0,[r6,#0x74]
        0x08001bee:    5528        (U      STRB     r0,[r5,r4]
        0x08001bf0:    1c64        d.      ADDS     r4,r4,#1
        0x08001bf2:    b2e0        ..      UXTB     r0,r4
        0x08001bf4:    2100        .!      MOVS     r1,#0
        0x08001bf6:    466b        kF      MOV      r3,sp
        0x08001bf8:    e005        ..      B        0x8001c06 ; uart_status + 114
        0x08001bfa:    220d        ."      MOVS     r2,#0xd
        0x08001bfc:    e7e7        ..      B        0x8001bce ; uart_status + 58
        0x08001bfe:    542a        *T      STRB     r2,[r5,r0]
        0x08001c00:    1c40        @.      ADDS     r0,r0,#1
        0x08001c02:    b2c0        ..      UXTB     r0,r0
        0x08001c04:    1c49        I.      ADDS     r1,r1,#1
        0x08001c06:    5c5a        Z\      LDRB     r2,[r3,r1]
        0x08001c08:    2a00        .*      CMP      r2,#0
        0x08001c0a:    d1f8        ..      BNE      0x8001bfe ; uart_status + 106
        0x08001c0c:    210d        .!      MOVS     r1,#0xd
        0x08001c0e:    5429        )T      STRB     r1,[r5,r0]
        0x08001c10:    1c40        @.      ADDS     r0,r0,#1
        0x08001c12:    b2c4        ..      UXTB     r4,r0
        0x08001c14:    200a        .       MOVS     r0,#0xa
        0x08001c16:    5528        (U      STRB     r0,[r5,r4]
        0x08001c18:    1c64        d.      ADDS     r4,r4,#1
        0x08001c1a:    b2e0        ..      UXTB     r0,r4
        0x08001c1c:    66f0        .f      STR      r0,[r6,#0x6c]
        0x08001c1e:    4806        .H      LDR      r0,[pc,#24] ; [0x8001c38] = 0x4000440c
        0x08001c20:    6801        .h      LDR      r1,[r0,#0]
        0x08001c22:    f0410180    A...    ORR      r1,r1,#0x80
        0x08001c26:    6001        .`      STR      r1,[r0,#0]
        0x08001c28:    bdfe        ..      POP      {r1-r7,pc}
    $d
        0x08001c2a:    0000        ..      DCW    0
        0x08001c2c:    20000000    ...     DCD    536870912
        0x08001c30:    2000036c    l..     DCD    536871788
        0x08001c34:    00000023    #...    DCD    35
        0x08001c38:    4000440c    .D.@    DCD    1073759244
    $t
    i.word
    word
        0x08001c3c:    7801        .x      LDRB     r1,[r0,#0]
        0x08001c3e:    7840        @x      LDRB     r0,[r0,#1]
        0x08001c40:    eb012000    ...     ADD      r0,r1,r0,LSL #8
        0x08001c44:    b200        ..      SXTH     r0,r0
        0x08001c46:    4770        pG      BX       lr
    i.write_byte
    write_byte
        0x08001c48:    e92d47f0    -..G    PUSH     {r4-r10,lr}
        0x08001c4c:    2480        .$      MOVS     r4,#0x80
        0x08001c4e:    01a6        ..      LSLS     r6,r4,#6
        0x08001c50:    4d13        .M      LDR      r5,[pc,#76] ; [0x8001ca0] = 0x40020418
        0x08001c52:    4681        .F      MOV      r9,r0
        0x08001c54:    f44f4880    O..H    MOV      r8,#0x4000
        0x08001c58:    f04f4a80    O..J    MOV      r10,#0x40000000
        0x08001c5c:    05a7        ..      LSLS     r7,r4,#22
        0x08001c5e:    ea190f04    ....    TST      r9,r4
        0x08001c62:    d001        ..      BEQ      0x8001c68 ; write_byte + 32
        0x08001c64:    4640        @F      MOV      r0,r8
        0x08001c66:    e000        ..      B        0x8001c6a ; write_byte + 34
        0x08001c68:    4650        PF      MOV      r0,r10
        0x08001c6a:    6028        (`      STR      r0,[r5,#0]
        0x08001c6c:    f7fefb1d    ....    BL       bus_delay ; 0x80002aa
        0x08001c70:    602e        .`      STR      r6,[r5,#0]
        0x08001c72:    f7fefb1a    ....    BL       bus_delay ; 0x80002aa
        0x08001c76:    602f        /`      STR      r7,[r5,#0]
        0x08001c78:    0864        d.      LSRS     r4,r4,#1
        0x08001c7a:    d1f0        ..      BNE      0x8001c5e ; write_byte + 22
        0x08001c7c:    f8c58000    ....    STR      r8,[r5,#0]
        0x08001c80:    f7fefb13    ....    BL       bus_delay ; 0x80002aa
        0x08001c84:    602e        .`      STR      r6,[r5,#0]
        0x08001c86:    f7fefb10    ....    BL       bus_delay ; 0x80002aa
        0x08001c8a:    4805        .H      LDR      r0,[pc,#20] ; [0x8001ca0] = 0x40020418
        0x08001c8c:    3808        .8      SUBS     r0,r0,#8
        0x08001c8e:    6800        .h      LDR      r0,[r0,#0]
        0x08001c90:    f3c03041    ..A0    UBFX     r0,r0,#13,#2
        0x08001c94:    2801        .(      CMP      r0,#1
        0x08001c96:    d000        ..      BEQ      0x8001c9a ; write_byte + 82
        0x08001c98:    2000        .       MOVS     r0,#0
        0x08001c9a:    602f        /`      STR      r7,[r5,#0]
        0x08001c9c:    e8bd87f0    ....    POP      {r4-r10,pc}
    $d
        0x08001ca0:    40020418    ...@    DCD    1073873944
    $d.realdata
    .constdata
        0x08001ca4:    0000005a    Z...    DCD    90
        0x08001ca8:    000000f0    ....    DCD    240
        0x08001cac:    ffffffc4    ....    DCD    4294967236
        0x08001cb0:    000000dc    ....    DCD    220
        0x08001cb4:    00000000    ....    DCD    0
        0x08001cb8:    000000b4    ....    DCD    180
    step
        0x08001cbc:    00ff0100    ....    DCD    16711936
        0x08001cc0:    010000ff    ....    DCD    16777471
        0x08001cc4:    ff000001    ....    DCD    4278190081
        0x08001cc8:    0001ff00    ....    DCD    130816
    places
        0x08001ccc:    00002710    .'..    DCD    10000
        0x08001cd0:    000003e8    ....    DCD    1000
        0x08001cd4:    00000064    d...    DCD    100
        0x08001cd8:    0000000a    ....    DCD    10
        0x08001cdc:    00000001    ....    DCD    1
    .constdata
    font
        0x08001ce0:    4549513e    >QIE    DCD    1162432830
        0x08001ce4:    7f42003e    >.B.    DCD    2135031870
        0x08001ce8:    61420040    @.Ba    DCD    1631715392
        0x08001cec:    21464951    QIF!    DCD    558254417
        0x08001cf0:    314b4541    AEK1    DCD    827016513
        0x08001cf4:    7f121418    ....    DCD    2131891224
        0x08001cf8:    45452710    .'EE    DCD    1162159888
        0x08001cfc:    4a3c3945    E9<J    DCD    1245460805
        0x08001d00:    01304949    II0.    DCD    19941705
        0x08001d04:    03050971    q...    DCD    50661745
        0x08001d08:    49494936    6III    DCD    1229539638
        0x08001d0c:    49490636    6.II    DCD    1229522486
        0x08001d10:    117e1e29    ).~.    DCD    293477929
        0x08001d14:    7f7e1111    ..~.    DCD    2138968337
        0x08001d18:    36494949    III6    DCD    910772553
        0x08001d1c:    4141413e    >AAA    DCD    1094795582
        0x08001d20:    41417f22    ".AA    DCD    1094811426
        0x08001d24:    497f1c22    "..I    DCD    1233067042
        0x08001d28:    7f414949    IIA.    DCD    2134985033
        0x08001d2c:    01090909    ....    DCD    17369353
        0x08001d30:    4949413e    >AII    DCD    1229537598
        0x08001d34:    08087f7a    z...    DCD    134774650
        0x08001d38:    41007f08    ...A    DCD    1090551560
        0x08001d3c:    2000417f    .A.     DCD    536887679
        0x08001d40:    013f4140    @A?.    DCD    20922688
        0x08001d44:    2214087f    ..."    DCD    571738239
        0x08001d48:    40407f41    A.@@    DCD    1077968705
        0x08001d4c:    027f4040    @@..    DCD    41893952
        0x08001d50:    7f7f020c    ....    DCD    2139030028
        0x08001d54:    7f100804    ....    DCD    2131757060
        0x08001d58:    4141413e    >AAA    DCD    1094795582
        0x08001d5c:    09097f3e    >...    DCD    151617342
        0x08001d60:    413e0609    ..>A    DCD    1094583817
        0x08001d64:    7f5e2151    Q!^.    DCD    2136875345
        0x08001d68:    46291909    ..)F    DCD    1177098505
        0x08001d6c:    49494946    FIII    DCD    1229539654
        0x08001d70:    7f010131    1...    DCD    2130772273
        0x08001d74:    403f0101    ..?@    DCD    1077870849
        0x08001d78:    1f3f4040    @@?.    DCD    524238912
        0x08001d7c:    1f204020     @ .    DCD    522207264
        0x08001d80:    4038403f    ?@8@    DCD    1077428287
        0x08001d84:    0814633f    ?c..    DCD    135553855
        0x08001d88:    08076314    .c..    DCD    134701844
        0x08001d8c:    61070870    p..a    DCD    1627850864
        0x08001d90:    43454951    QIEC    DCD    1128614225
        0x08001d94:    083e0808    ..>.    DCD    138283016
        0x08001d98:    08080808    ....    DCD    134744072
        0x08001d9c:    0808        ..      DCW    2056
    setup
        0x08001d9e:    d5ae        ..      DCW    54702
        0x08001da0:    d33fa880    ..?.    DCD    3544164480
        0x08001da4:    148d4000    .@..    DCD    344801280
        0x08001da8:    c8a10220     ...    DCD    3365995040
        0x08001dac:    7f8112da    ....    DCD    2139165402
        0x08001db0:    40dbf1d9    ...@    DCD    1088156121
        0x08001db4:    af2ea6a4    ....    DCD    2939070116
    Region$$Table$$Base
        0x08001db8:    08001dd8    ....    DCD    134225368
        0x08001dbc:    20000000    ...     DCD    536870912
        0x08001dc0:    00000084    ....    DCD    132
        0x08001dc4:    08000118    ....    DCD    134218008
        0x08001dc8:    08001e5c    \...    DCD    134225500
        0x08001dcc:    20000084    ...     DCD    536871044
        0x08001dd0:    00000490    ....    DCD    1168
        0x08001dd4:    08000134    4...    DCD    134218036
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
    Size   : 1824 bytes


** Section #6 '.debug_info' (SHT_PROGBITS)
    Size   : 17600 bytes


** Section #7 '.debug_line' (SHT_PROGBITS)
    Size   : 9524 bytes


** Section #8 '.debug_loc' (SHT_PROGBITS)
    Size   : 2000 bytes


** Section #9 '.debug_macinfo' (SHT_PROGBITS)
    Size   : 2728 bytes


** Section #10 '.debug_pubnames' (SHT_PROGBITS)
    Size   : 385 bytes


** Section #11 '.symtab' (SHT_SYMTAB)
    Size   : 6464 bytes (alignment 4)
    String table #12 '.strtab'
    Last local symbol no. 319


** Section #12 '.strtab' (SHT_STRTAB)
    Size   : 4668 bytes


** Section #13 '.note' (SHT_NOTE)
    Size   : 28 bytes (alignment 4)


** Section #14 '.comment' (SHT_PROGBITS)
    Size   : 2136 bytes


** Section #15 '.shstrtab' (SHT_STRTAB)
    Size   : 152 bytes


