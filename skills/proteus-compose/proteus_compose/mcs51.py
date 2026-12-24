"""经典 8051 片内程序的保守范围检查。只检查可达代码，跳过常量与填充区。"""

from .engine import Incomplete


# 高四位选行、低四位选列，值为该操作码占用的字节数。
_LENGTH = tuple(map(int, (
    '1231121111111111' '3231121111111111' '3211221111111111' '3211221111111111'
    '2223221111111111' '2223221111111111' '2223221111111111' '2221232222222222'
    '2221132222222222' '3221221111111111' '2221112222222222' '2221333333333333'
    '2221121111111111' '2221131122222222' '1211121111111111' '1211121111111111'
)))
_DIRECT = {0x05, 0x15, 0x25, 0x35, 0x42, 0x43, 0x45, 0x52, 0x53, 0x55, 0x62, 0x63, 0x65,
           0x75, *range(0x85, 0x90), 0x95, *range(0xA6, 0xB0), 0xB5, 0xC0, 0xC5, 0xD0,
           0xD5, 0xE5, 0xF5}
_BIT = {0x10, 0x20, 0x30, 0x72, 0x82, 0x92, 0xA0, 0xA2, 0xB0, 0xB2, 0xC2, 0xD2}
_RELATIVE = {0x10, 0x20, 0x30, 0x40, 0x50, 0x60, 0x70, 0x80, *range(0xB4, 0xC0),
             0xD5, *range(0xD8, 0xE0)}
_SFR = {0x80, 0x81, 0x82, 0x83, 0x89, 0x8A, 0x8C, 0x90, 0xA0, 0xB0, 0xD0, 0xE0, 0xF0}
_OTHER = {0x87: 'PCON', 0x88: 'TCON 整字节', 0x8B: 'Timer 1', 0x8D: 'Timer 1',
          0x98: 'UART', 0x99: 'UART', 0xA8: '中断 IE', 0xB8: '中断 IP'}
_UNMODELED = {0x32: '中断返回 RETI', 0x73: '动态跳转 JMP @A+DPTR', 0x83: 'MOVC', 0x93: 'MOVC',
              **{op: '外部存储器 MOVX' for op in (0xE0, 0xE2, 0xE3, 0xF0, 0xF2, 0xF3)}}


def _registers(pc, op, args):
    if op in _BIT and args[0] >= 0x80:
        # TCON 只开放 Timer 0 的运行位和溢出位。
        if args[0] in (0x8C, 0x8D):
            return
        addresses = [args[0] & 0xF8]
    elif op in _DIRECT:
        addresses = args if op == 0x85 else args[:1]
    else:
        return
    for addr in addresses:
        if addr < 0x80:
            continue
        if addr not in _SFR:
            name = _OTHER.get(addr, '未知外设')
            raise Incomplete(f'0x{pc:04X} 暂未覆盖 {name} (SFR 0x{addr:02X})')
        if addr == 0x89 and not (op == 0x75 and args[1] == 1):
            raise Incomplete(f'0x{pc:04X} 只验证了 Timer 0 模式 1，TMOD 须直接装入 0x01')


def check_code(image):
    """从复位向量追踪静态分支，两侧都查，调用同时检查目标和返回点。"""
    pending = [(0, False)]
    seen = set()
    starts = set()
    while pending:
        pc, in_call = pending.pop()
        if (pc, in_call) in seen:
            continue
        seen.add((pc, in_call))
        starts.add(pc)
        if not 0 <= pc < 4096:
            raise ValueError(f'取指地址 0x{pc & 0xFFFF:04X} 超出 4 KiB 片内程序空间')
        if pc not in image:
            raise ValueError(f'取指地址 0x{pc:04X} 未装载')
        op = image[pc]
        end = pc + _LENGTH[op]
        try:
            args = bytes(image[i] for i in range(pc+1, end))
        except KeyError as exc:
            raise ValueError(f'0x{pc:04X} 指令截断，缺少地址 0x{exc.args[0]:04X}') from None
        if op == 0xA5:
            raise ValueError(f'0x{pc:04X} 是经典 8051 保留操作码 0xA5')
        if op in _UNMODELED:
            raise Incomplete(f'0x{pc:04X} 暂未覆盖 {_UNMODELED[op]} (0x{op:02X})')
        _registers(pc, op, args)
        if op == 0x22:  # RET
            if not in_call:
                raise Incomplete(f'0x{pc:04X} 存在没有静态调用来源的 RET')
            continue
        if op in (0x02, 0x12) or op & 0x1F in (0x01, 0x11):
            # LJMP/LCALL 是 16 位地址，AJMP/ACALL 使用下一条指令所在的 2 KiB 页。
            target = (int.from_bytes(args, 'big') if len(args) == 2 else
                      (end & 0xF800) | ((op & 0xE0) << 3) | args[0])
            call = bool(op & 0x10)
            pending.append((target, in_call or call))
            if not call:
                continue
        if op in _RELATIVE:
            target = end + int.from_bytes(args[-1:], 'big', signed=True)
            pending.append((target, in_call))
            if op == 0x80:
                continue
        pending.append((end, in_call))
    return starts


def port_write_sites(image, starts, addresses):
    """Possible fetch addresses immediately after byte/bit writes to the selected SFRs."""
    sites = set()
    for pc in starts:
        op = image[pc]
        if op in {0x10, 0x92, 0xB2, 0xC2, 0xD2}:
            addr = image[pc+1] & 0xF8
        elif op == 0x85:  # MOV direct,direct encodes source first.
            addr = image[pc+2]
        elif op in {0x05, 0x15, 0x42, 0x43, 0x52, 0x53, 0x62, 0x63, 0x75,
                    *range(0x86, 0x90), 0xC5, 0xD0, 0xD5, 0xF5}:
            addr = image[pc+1]
        else:
            continue
        if addr in addresses:
            end = pc + _LENGTH[op]
            sites.add(end)
            if op in (0x10, 0xD5):  # JBC / DJNZ
                offset = image[end-1]
                sites.add(end + (offset if offset < 128 else offset-256))
    return sorted(sites)
