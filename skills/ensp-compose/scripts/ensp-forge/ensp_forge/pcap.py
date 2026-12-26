"""把 eNSP 的 UDP 隧道抓包解封装成普通以太网 pcap，并按主题切分。

eNSP 的每台设备 VM 只有一块 host-only 网卡，所有 GE 口被封装成 UDP：
    以太网(14) + IPv4(20) + UDP(8) + 裸以太网帧
所以 tshark 直接抓到的是一堆 UDP，Wireshark 里看不到 DHCP / OSPF。
本脚本按实际头长剥掉外层，按「VM IP:端口」还原每条链路，再按协议分流。

入口为 tools/unwrap_pcap.py，协议提取和实时抓包共用这一套帧解析。
"""
import struct
import sys
from collections import defaultdict
from pathlib import Path

ETHERTYPE = {0x0800: "ip", 0x86DD: "ipv6", 0x8100: "dot1q", 0x0806: "arp"}
PCAP_HDR = struct.Struct("<IHHiIII")  # magic, vmaj, vmin, tz, sig, snaplen, linktype
PKT_HDR = struct.Struct("<IIII")
OUT_HDR = PCAP_HDR.pack(0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
PCAP_FORMATS = {
    b"\xd4\xc3\xb2\xa1": ("<", 1), b"\xa1\xb2\xc3\xd4": (">", 1),
    b"\x4d\x3c\xb2\xa1": ("<", 1000), b"\xa1\xb2\x3c\x4d": (">", 1000),
}
SECTION = b"\x0a\x0d\x0d\x0a"
VM_PORTS = range(10000, 10010)


def _options(body, pos, endian):
    options = []
    while pos < len(body):
        code, size = struct.unpack_from(endian + "HH", body, pos)
        pos += 4
        end = pos + size
        if end > len(body) or (code == 0 and size):
            raise SystemExit("invalid pcapng option length")
        if code == 0:
            break
        options.append((code, body[pos:end]))
        pos = (end + 3) & ~3
    return options


def _interface(body, endian):
    if len(body) < 8:
        raise SystemExit("truncated pcapng interface description")
    linktype, snaplen = struct.unpack_from(endian + "H2xI", body)
    if linktype != 1:
        raise SystemExit("pcapng linktype is not ethernet")
    rate, offset = 1_000_000, 0
    for code, value in _options(body, 8, endian):
        if code == 9:  # if_tsresol
            if len(value) != 1:
                raise SystemExit("invalid pcapng if_tsresol")
            n = value[0]
            rate = (1 << (n & 0x7f)) if n & 0x80 else 10 ** n
        elif code == 14:  # if_tsoffset，单位为秒
            if len(value) != 8:
                raise SystemExit("invalid pcapng if_tsoffset")
            offset = struct.unpack(endian + "q", value)[0]
    return rate, offset, snaplen


def _read_pcapng(data, complete_only=False):
    off, pkts = 0, []
    endian, interfaces = None, []
    while off < len(data):
        if off + 12 > len(data):
            raise SystemExit(f"truncated pcapng block at {off}")
        # 每个 Section 的字节序和接口编号独立，连块长度也需按新字节序解析。
        if data[off:off + 4] == SECTION:
            endian = {b"\x4d\x3c\x2b\x1a": "<", b"\x1a\x2b\x3c\x4d": ">"}.get(data[off + 8:off + 12])
            interfaces.clear()
        if endian is None:
            raise SystemExit(f"invalid pcapng byte order at {off}")
        kind, size = struct.unpack_from(endian + "II", data, off)
        end = off + size
        if size < 12 or size % 4 or end > len(data):
            raise SystemExit(f"invalid or truncated pcapng block at {off}")
        if struct.unpack_from(endian + "I", data, end - 4)[0] != size:
            raise SystemExit(f"pcapng block length mismatch at {off}")
        body = data[off + 8:end - 4]
        if kind == 0x0A0D0D0A:
            if len(body) < 16:
                raise SystemExit(f"truncated pcapng section header at {off}")
            _options(body, 16, endian)
        elif kind == 1:
            interfaces.append(_interface(body, endian))
        elif kind == 6:  # Enhanced Packet Block
            if len(body) < 20:
                raise SystemExit(f"truncated pcapng packet header at {off}")
            iface, high, low, cap, orig = struct.unpack_from(endian + "IIIII", body)
            if iface >= len(interfaces):
                raise SystemExit(f"unknown pcapng interface {iface} at {off}")
            rate, offset, snaplen = interfaces[iface]
            if cap > len(body) - 20 or cap > orig or (snaplen and cap > snaplen):
                raise SystemExit(f"invalid pcapng captured length at {off}")
            _options(body, 20 + ((cap + 3) & ~3), endian)
            # 高低字组成同一个计数器。用整数除法截至微秒，避免浮点跨秒舍入。
            sec, rem = divmod((high << 32) | low, rate)
            if not complete_only or cap == orig:
                pkts.append((sec + offset, rem * 1_000_000 // rate, body[20:20 + cap]))
        off = end
    return pkts


def read_pcap(path, *, complete_only=False):
    """同时支持经典 pcap 和 pcapng（tshark 1.3 默认写 pcapng），返回 [(sec, usec, bytes)]。"""
    data = Path(path).read_bytes()
    magic = data[:4]
    if magic == SECTION:
        return _read_pcapng(data, complete_only)
    if len(data) < PCAP_HDR.size or magic not in PCAP_FORMATS:
        raise SystemExit("invalid or truncated pcap header")
    endian, divisor = PCAP_FORMATS[magic]
    snaplen, linktype = struct.unpack_from(endian + "II", data, 16)
    if linktype != 1:
        raise SystemExit(f"expect ethernet linktype, got {linktype}")
    off, pkts = PCAP_HDR.size, []
    while off < len(data):
        if off + PKT_HDR.size > len(data):
            raise SystemExit(f"truncated pcap packet header at {off}")
        sec, fraction, incl, orig = struct.unpack_from(endian + "IIII", data, off)
        off += PKT_HDR.size
        if incl > orig or incl > snaplen or off + incl > len(data):
            raise SystemExit(f"invalid or truncated pcap packet at {off}")
        if fraction >= 1_000_000 * divisor:
            raise SystemExit(f"invalid pcap timestamp at {off}")
        if not complete_only or incl == orig:
            pkts.append((sec, fraction // divisor, data[off:off + incl]))
        off += incl
    return pkts


def eth_kind(frame):
    if len(frame) < 14:
        return None, None
    et = struct.unpack("!H", frame[12:14])[0]
    off = 14
    while et in (0x8100, 0x88a8, 0x9100):
        if off + 4 > len(frame):
            return None, None
        et = struct.unpack_from("!H", frame, off + 2)[0]
        off += 4
    return et, off


def _ipv4(frame, off):
    if off + 20 > len(frame) or frame[off] >> 4 != 4:
        return None
    ihl = (frame[off] & 0xf) * 4
    total, frag = struct.unpack_from("!H2xH", frame, off + 2)
    # 未做重组，带 MF 或非零分片偏移的包不能当成完整报文。
    if ihl < 20 or total < ihl or off + total > len(frame) or frag & 0x3fff:
        return None
    src = ".".join(map(str, frame[off + 12:off + 16]))
    dst = ".".join(map(str, frame[off + 16:off + 20]))
    return frame[off + 9], src, dst, frame[off + ihl:off + total]


def _udp(payload):
    if len(payload) < 8:
        return None
    sp, dp, size = struct.unpack_from("!HHH", payload)
    if not 8 <= size <= len(payload):
        return None
    return sp, dp, payload[8:size]


def l4(frame):
    """返回 (proto, src, dst, sport, dport, 摘要)，看不懂就 None。"""
    et, off = eth_kind(frame)
    if et is None:
        return None
    if et == 0x0800:
        ip = _ipv4(frame, off)
        if ip is None:
            return None
        proto, src, dst, payload = ip
        if proto == 17:
            udp = _udp(payload)
            if udp is None:
                return None
            sp, dp, _ = udp
            return "udp", src, dst, sp, dp, ""
        if proto == 1 and len(payload) >= 8:
            typ = payload[0]
            seq = struct.unpack_from("!H", payload, 6)[0]
            return "icmp", src, dst, typ, seq, ""
        if proto == 89:
            return "ospf", src, dst, 0, 0, ""
        return {6: "tcp", 2: "igmp", 103: "pim"}.get(proto, f"ip{proto}"), src, dst, 0, 0, ""
    if et == 0x86DD:
        return "ipv6", "", "", 0, 0, ""
    if et == 0x0806:
        return "arp", "", "", 0, 0, ""
    return f"et{et:04x}", "", "", 0, 0, ""


def classify(kind, src, dst, sp, dp):
    if kind == "udp" and (sp == 67 or sp == 68 or dp == 67 or dp == 68):
        return "dhcp"
    if kind == "ospf":
        return "ospf"
    if kind == "icmp":
        return "icmp"
    return None


def main():
    if len(sys.argv) not in (3, 4):
        print("用法：python3 tools/unwrap_pcap.py <raw.pcap> <outdir> [topo]", file=sys.stderr)
        raise SystemExit(2)
    raw, outdir = sys.argv[1], Path(sys.argv[2])
    pkts = read_pcap(raw)
    # 去重：同一帧会从链路两端的 VM 各抓到一次，按帧字节+时间窗去重
    seen, frames = set(), []
    ports = defaultdict(lambda: {"n": 0, "macs": set(), "local_macs": set()})
    heartbeat = 0
    for sec, usec, pkt in pkts:
        et, off = eth_kind(pkt)
        ip = _ipv4(pkt, off) if et == 0x0800 else None
        if ip is None or ip[0] != 17:
            continue
        _, sip, dip, payload = ip
        udp = _udp(payload)
        if udp is None:
            continue
        sport, dport, frame = udp
        from_vm = sport in VM_PORTS
        if not from_vm and dport not in VM_PORTS:
            continue
        key = (sip, sport) if from_vm else (dip, dport)
        port = ports[key]
        port["n"] += 1
        if len(frame) < 20:
            heartbeat += 1
            continue
        if not 0 <= sec <= 0xffffffff:
            raise SystemExit(f"timestamp outside classic pcap range: {sec}")
        dst_mac, src_mac = frame[:6], frame[6:12]
        port["macs"].update((src_mac.hex(":"), dst_mac.hex(":")))
        # 去重前分别记录两端的本地单播地址，广播和组播目的地址不标识接收设备。
        local = src_mac if from_vm else dst_mac
        if not (local[0] & 1) and any(local):
            port["local_macs"].add(local.hex())
        # 两端都抓到：按 (时间秒, 帧内容) 去重，保留先看到的
        sig = (sec, frame)
        if sig in seen:
            continue
        seen.add(sig)
        frames.append((sec, usec, key, frame))

    names = defaultdict(set)
    topo = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    if topo and topo.is_file():
        import re
        txt = topo.read_text(encoding="utf-8", errors="ignore")
        norm = lambda m: m.lower().replace(":", "").replace("-", "")
        for m in re.finditer(r'<dev [^>]*name="([^"]+)"[^>]*system_mac="([^"]+)"', txt):
            names[norm(m.group(2))].add(m.group(1))
        for m in re.finditer(r'<dev [^>]*name="([^"]+)"[^>]*settings="([^"]*)"', txt):
            for fld in ("-simpc_mac ", "-apMac ", "-eth "):
                i = m.group(2).find(fld)
                if i >= 0:
                    names[norm(m.group(2)[i + len(fld):].split()[0])].add(m.group(1))

    def who(key):
        candidates = sorted({name for mac in ports[key]["local_macs"] for name in names.get(mac, ())})
        if not candidates:
            return "?"
        if len(candidates) == 1:
            return candidates[0]
        return f"候选[{', '.join(candidates)}]"

    print(f"raw packets={len(pkts)} heartbeat={heartbeat} unique frames={len(frames)}")
    print("\n== UDP 隧道端口表 (VM 侧 ip:port -> 观察到的 MAC / 推断设备) ==")
    for key in sorted(ports, key=lambda k: (tuple(int(x) for x in k[0].split(".")), k[1])):
        macs = sorted(ports[key]["macs"])
        print(f"  {key[0]:>15}:{key[1]:<6} n={ports[key]['n']:5}  {who(key):12} {macs[:4]}")

    topics = defaultdict(list)
    for sec, usec, key, frame in frames:
        kind, src, dst, sp, dp, _ = l4(frame) or (None, "", "", 0, 0, "")
        t = classify(kind, src, dst, sp, dp)
        topics[t or "other"].append((sec, usec, key, frame, src, dst, sp, dp))

    def dump(name, items):
        p = outdir / name
        with p.open("wb") as f:
            f.write(OUT_HDR)
            for sec, usec, _, frame, *_ in items:
                f.write(PKT_HDR.pack(sec, usec, len(frame), len(frame)))
                f.write(frame)
        return p.stat().st_size

    outdir.mkdir(parents=True, exist_ok=True)
    sizes = {k: dump(f"{k}.pcap", v) for k, v in topics.items()}
    print("\n== 主题文件 ==")
    for k, v in topics.items():
        print(f"  {k:8} {len(v):5} 帧  {sizes[k]:8} B")

    # DHCP 事务摘要
    print("\n== DHCP 事务 (按 xid) ==")
    xids = {}
    for sec, usec, key, frame, src, dst, sp, dp in topics["dhcp"]:
        _, off = eth_kind(frame)
        _, _, _, payload = _ipv4(frame, off)
        _, _, bootp = _udp(payload)
        if len(bootp) < 240:
            continue
        xid = bootp[4:8].hex()
        opt = 240
        mtype = None
        while opt < len(bootp) and bootp[opt] != 255:
            code = bootp[opt]
            if code == 0:  # Pad 只有一个字节
                opt += 1
                continue
            if opt + 2 > len(bootp):
                break
            ln = bootp[opt + 1]
            if opt + 2 + ln > len(bootp):
                break
            if code == 53 and ln == 1:
                mtype = bootp[opt + 2]
                break
            opt += 2 + ln
        yiaddr = ".".join(map(str, bootp[16:20]))
        smac = frame[6:12].hex(":")
        t = {1: "DISCOVER", 2: "OFFER", 3: "REQUEST", 4: "DECLINE", 5: "ACK", 6: "NAK", 7: "RELEASE", 8: "INFORM"}.get(mtype, str(mtype))
        xids.setdefault(xid, []).append((t, smac, yiaddr, who(key), sec))

    for xid, evs in xids.items():
        print(f"  xid=0x{xid}")
        for t, smac, yiaddr, w, sec in evs:
            print(f"    {t:9} client={smac} your-ip={yiaddr:15} via={w}")

    print("\n== ICMP 摘要 ==")
    seen_icmp = set()
    for sec, usec, key, frame, src, dst, sp, dp in topics["icmp"]:
        k = (src, dst, sp, dp)
        if k in seen_icmp:
            continue
        seen_icmp.add(k)
        print(f"  type={sp} seq={dp:3} {src:15} -> {dst:15}  ({who(key)})")

    print("\n== OSPF 邻居 (按 src 统计 hello 数) ==")
    hc = defaultdict(int)
    for sec, usec, key, frame, src, dst, sp, dp in topics["ospf"]:
        hc[src] += 1
    for s, n in sorted(hc.items()):
        print(f"  {s:15} hello x{n}")


if __name__ == "__main__":
    try:
        main()
    except OSError as exc:
        raise SystemExit(str(exc)) from None
