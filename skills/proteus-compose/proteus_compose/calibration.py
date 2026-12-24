"""8051 独立校准固件。冷复位后从 0000h 执行，12 MHz、12T，每机器周期 1 µs。

运行前仅从外部拉低 P1.0，5000 µs 时释放。复位使端口锁存器为 FFh，
TR0、TF0 和中断使能均为 0。下表时间从首条指令开始算，按指令结束标记。
"""


_CODE = bytes.fromhex(
    # 地址  指令                    累计周期
    "85 90 30 "  # 0000  MOV 30h,P1                 2  源地址在前，读引脚 FEh
    "B2 91 "     # 0003  CPL P1.1                   3  读锁存器 FFh，写 FDh，引脚 FCh
    "75 B0 FE "  # 0005  MOV P3,#0FEh               5  下降沿
    "00 00 00 "  # 0008  NOP × 3                    8
    "75 B0 FE "  # 000B  MOV P3,#0FEh              10  同值写，无边沿
    "00 00 00 "  # 000E  NOP × 3                   13
    "75 B0 FF "  # 0011  MOV P3,#0FFh              15  上升沿，低宽 3+2+3+2 = 10
    "75 89 01 "  # 0014  MOV TMOD,#01h             17  Timer 0 模式 1，内部时钟
    "75 8C D8 "  # 0017  MOV TH0,#0D8h             19
    "75 8A F0 "  # 001A  MOV TL0,#0F0h             21  10000h - D8F0h = 10000 次
    "75 A0 FE "  # 001D  MOV P2,#0FEh              23  开始标记
    "D2 8C "     # 0020  SETB TR0                  24  5000 µs 正好是轮询边界
    "30 8D FD "  # 0022  JNB TF0,$              10026  每轮 2 周期，0025h - 3
    "C2 8C "     # 0025  CLR TR0                10027  保留 TF0 和溢出余数
    "75 A0 FF "  # 0027  MOV P2,#0FFh           10029  溢出标记
    "85 90 31 "  # 002A  MOV 31h,P1             10031  已释放，读引脚 FDh
    "75 32 A5 "  # 002D  MOV 32h,#0A5h          10033  完成
    "80 FE "     # 0030  SJMP $                        0032h - 2，保持现场
)

# 上表按 JNB 在指令开始时检查 TF0 计算。第 10024 周期溢出，第 5001 次
# JNB 退出。P2 低宽 = 启动 1 + 计数 10000 + 退出 2 + 停表 1 + 写口 2
# = 10006 µs。若第 5000 次 JNB 已读到溢出，则低宽和后续时间均缩短 2 µs。


def make_hex() -> str:
    """返回从地址 0 开始、每行至多 16 字节数据的 ASCII Intel HEX。"""
    lines = []
    for address in range(0, len(_CODE), 16):
        data = _CODE[address:address + 16]
        record = bytes([len(data)]) + address.to_bytes(2, "big") + b"\x00" + data
        lines.append(f":{record.hex().upper()}{-sum(record) & 0xFF:02X}")
    lines.append(":00000001FF")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(make_hex(), end="")
