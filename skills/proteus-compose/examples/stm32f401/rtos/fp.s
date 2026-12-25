        PRESERVE8
        THUMB
        AREA |.text|, CODE, READONLY
        ; Test-only sentinel in S16. Both tasks use only integer C code.
        EXPORT set_fp
        EXPORT read_fp
set_fp
        VMOV S16, R0
        VADD.F32 S16, S16, S16
        BX LR
read_fp
        VMOV R0, S16
        BX LR
        END
