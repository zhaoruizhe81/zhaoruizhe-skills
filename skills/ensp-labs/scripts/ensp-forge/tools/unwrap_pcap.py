"""把 eNSP 的 UDP 隧道抓包解封装成普通以太网 pcap，并按主题切分。

eNSP 的每台设备 VM 只有一块 host-only 网卡，所有 GE 口被封装成 UDP：
    以太网(14) + IPv4(20) + UDP(8) + 裸以太网帧
所以 tshark 直接抓到的是一堆 UDP，Wireshark 里看不到 DHCP / OSPF。
本脚本剥掉外层 42 字节，按「VM IP:端口」还原每条链路，再按协议分流。

用法：python3 tools/unwrap_pcap.py <raw.pcap> <outdir> [topo]
"""
import struct
import sys
from collections import defaultdict
from pathlib import Path

ETHERTYPE = {0x0800: "ip", 0x86DD: "ipv6", 0x8100: "dot1q", 0x0806: "arp"}
PCAP_HDR = struct.Struct("<IHHiIII")  # magic, vmaj, vmin, tz, sig, snaplen, linktype
PKT_HDR = struct.Struct("<IIII")
OUT_HDR = struct.Struct("<IHHiIII").pack(0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)


def read_pcap(path):
    """同时支持经典 pcap 和 pcapng（tshark 1.3 默认写 pcapng），返回 [(sec, usec, bytes)]。"""
    data = Path(path).read_bytes()
    if data[:4] == b"\x0a\x0d\x0d\x0a":
        endian = "<" if data[8:12] == b"\x4d\x3c\x2b\x1a" else ">"
        off, pkts, div, checked = 0, [], 1000, False
        while off + 12 <= len(data):
            btype, blen = struct.unpack(endian + "II", data[off:off + 8])
            if blen < 12:
                break
            body = data[off + 8:off + blen - 4]
            if btype == 1:  # Interface Description Block
                if not checked:  # 首个 IDB 的 linktype 必须是 Ethernet
                    checked = True
                    if struct.unpack(endian + "H", body[:2])[0] != 1:
                        raise SystemExit("pcapng linktype is not ethernet")
                opts = body[8:]
                while len(opts) >= 4:
                    code, ln = struct.unpack(endian + "HH", opts[:4])
                    if code == 0:
                        break
                    if code == 9 and ln >= 1 and opts[4] == 9:
                        div = 1
                    opts = opts[4 + ((ln + 3) & ~3):]
            elif btype == 6:  # Enhanced Packet Block
                iface, th, tl, cap, orig = struct.unpack(endian + "IIIII", body[:20])
                pkts.append((th, tl // div, body[20:20 + cap]))
            off += blen
        return pkts
    magic = data[:4]
    endian = "<" if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1") else ">"
    linktype = struct.unpack(endian + "I", data[20:24])[0]
    if linktype != 1:
        raise SystemExit(f"expect ethernet linktype, got {linktype}")
    off, pkts = 24, []
    while off + 16 <= len(data):
        sec, usec, incl, orig = struct.unpack(endian + "IIII", data[off:off + 16])
        off += 16
        pkts.append((sec, usec, data[off:off + incl]))
        off += incl
    return pkts


def eth_kind(frame):
    if len(frame) < 14:
        return None, None
    et = struct.unpack("!H", frame[12:14])[0]
    off = 14
    if et == 0x8100 and len(frame) >= 18:  # 剥一层 dot1q
        et = struct.unpack("!H", frame[16:18])[0]
        off = 18
    return et, off


def l4(frame):
    """返回 (proto, src, dst, sport, dport, 摘要)，看不懂就 None。"""
    et, off = eth_kind(frame)
    if et == 0x0800 and len(frame) >= off + 20:
        ihl = (frame[off] & 0xF) * 4
        proto = frame[off + 9]
        src = ".".join(map(str, frame[off + 12:off + 16]))
        dst = ".".join(map(str, frame[off + 16:off + 20]))
        l4o = off + ihl
        if proto == 17 and len(frame) >= l4o + 8:
            sp, dp = struct.unpack("!HH", frame[l4o:l4o + 4])
            return "udp", src, dst, sp, dp, ""
        if proto == 1 and len(frame) >= l4o + 8:
            typ = frame[l4o]
            seq = struct.unpack("!H", frame[l4o + 6:l4o + 8])[0]
            return "icmp", src, dst, typ, seq, ""
        if proto == 89:
            return "ospf", src, dst, 0, 0, ""
        return {6: "tcp", 2: "igmp", 103: "pim"}.get(proto, f"ip{proto}"), src, dst, 0, 0, ""
    if et == 0x86DD:
        return "ipv6", "", "", 0, 0, ""
    if et == 0x0806:
        return "arp", "", "", 0, 0, ""
    return {0x8100: "dot1q"}.get(et, f"et{et:04x}"), "", "", 0, 0, ""


def classify(kind, src, dst, sp, dp):
    if kind == "udp" and (sp == 67 or sp == 68 or dp == 67 or dp == 68):
        return "dhcp"
    if kind == "ospf":
        return "ospf"
    if kind == "icmp":
        return "icmp"
    return None


def main():
    raw, outdir = sys.argv[1], Path(sys.argv[2])
    outdir.mkdir(parents=True, exist_ok=True)
    pkts = read_pcap(raw)
    # 去重：同一帧会从链路两端的 VM 各抓到一次，按帧字节+时间窗去重
    seen, frames = set(), []
    ports = defaultdict(lambda: {"n": 0, "macs": set()})
    heartbeat = 0
    for sec, usec, pkt in pkts:
        if len(pkt) < 42 or struct.unpack("!H", pkt[12:14])[0] != 0x0800 or pkt[23] != 17:
            continue
        sip = ".".join(map(str, pkt[26:30]))
        dip = ".".join(map(str, pkt[30:34]))
        sport, dport = struct.unpack("!HH", pkt[34:38])
        # VM 侧 = 端口在 10000-10009 的那一端（主机侧是随机高位端口）
        key = (sip, sport) if 10000 <= sport <= 10009 else (dip, dport)
        frame = pkt[42:]
        ports[key]["n"] += 1
        if len(frame) < 20:
            heartbeat += 1
            continue
        if len(frame) >= 14:
            ports[key]["macs"].add(frame[6:12].hex(":"))
            ports[key]["macs"].add(frame[0:6].hex(":"))
        # 两端都抓到：按 (时间秒, 帧内容) 去重，保留先看到的
        sig = (sec, frame)
        if sig in seen:
            continue
        seen.add(sig)
        frames.append((sec, usec, key, frame))

    names = {}
    topo = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    if topo and topo.is_file():
        import re
        txt = topo.read_text(encoding="utf-8", errors="ignore")
        norm = lambda m: m.lower().replace(":", "").replace("-", "")
        for m in re.finditer(r'<dev [^>]*name="([^"]+)"[^>]*system_mac="([^"]+)"', txt):
            names[norm(m.group(2))] = m.group(1)
        for m in re.finditer(r'<dev [^>]*name="([^"]+)"[^>]*settings="([^"]*)"', txt):
            for fld in ("-simpc_mac ", "-apMac ", "-eth "):
                i = m.group(2).find(fld)
                if i >= 0:
                    names[norm(m.group(2)[i + len(fld):].split()[0])] = m.group(1)

    def who(key):
        macs = ports[key]["macs"]
        for mac in macs:
            n = names.get(mac.lower().replace(":", "").replace("-", ""))
            if n:
                return n
        return "?"

    print(f"raw packets={len(pkts)} heartbeat={heartbeat} unique frames={len(frames)}")
    print("\n== UDP 隧道端口表 (VM 侧 ip:port -> 观察到的 MAC / 推断设备) ==")
    for key in sorted(ports, key=lambda k: (tuple(int(x) for x in k[0].split(".")), k[1])):
        macs = sorted(ports[key]["macs"])
        print(f"  {key[0]:>15}:{key[1]:<6} n={ports[key]['n']:5}  {who(key):12} {macs[:4]}")

    topics = defaultdict(list)
    for sec, usec, key, frame in frames:
        kind, src, dst, sp, dp, _ = l4(frame)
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

    sizes = {k: dump(f"{k}.pcap", v) for k, v in topics.items()}
    print("\n== 主题文件 ==")
    for k, v in topics.items():
        print(f"  {k:8} {len(v):5} 帧  {sizes[k]:8} B")

    # DHCP 事务摘要
    print("\n== DHCP 事务 (按 xid) ==")
    xids = {}
    for sec, usec, key, frame, src, dst, sp, dp in topics["dhcp"]:
        et, off = eth_kind(frame)
        if et != 0x0800 or len(frame) < off + 20:
            continue
        # 找 BOOTP 起点：IPv4 头长可变，且要先剥掉 dot1q
        ihl = (frame[off] & 0xF) * 4
        b = off + ihl + 8
        if len(frame) < b + 240:
            continue
        msg_type_off = None
        xid = frame[b + 4:b + 8].hex()
        opt = b + 240
        mtype = None
        while opt < len(frame) and frame[opt] != 255:
            code, ln = frame[opt], frame[opt + 1]
            if code == 53:
                mtype = frame[opt + 2]
            opt += 2 + ln
        ciaddr = ".".join(map(str, frame[b + 12:b + 16]))
        yiaddr = ".".join(map(str, frame[b + 16:b + 20]))
        smac = frame[6:12].hex(":")
        t = {1: "DISCOVER", 2: "OFFER", 3: "REQUEST", 5: "ACK", 6: "NAK", 7: "RELEASE", 8: "DECLINE"}.get(mtype, str(mtype))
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
    main()
