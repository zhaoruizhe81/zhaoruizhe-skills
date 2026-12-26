"""匹配完整交换，输出参与判定的以太网帧。"""
import struct
import subprocess
import tempfile
import threading
import time

from .pcap import (PCAP_FORMATS, OUT_HDR, PKT_HDR, VM_PORTS, eth_kind,
                   _ipv4, _udp, read_pcap)


def _stream(pipe):
    header = pipe.read(24)
    if not header:
        return
    if len(header) != 24 or header[:4] not in PCAP_FORMATS:
        raise ValueError('tshark 未输出经典 pcap')
    endian, scale = PCAP_FORMATS[header[:4]]
    if struct.unpack_from(endian+'I', header, 20)[0] != 1:
        raise ValueError('只接受以太网接口')
    while raw := pipe.read(16):
        if len(raw) != 16:
            break
        sec, part, size, orig = struct.unpack(endian+'IIII', raw)
        if size > 262144 or size > orig:
            raise ValueError('pcap 帧长度无效')
        frame = pipe.read(size)
        if len(frame) < size:
            break
        if size == orig:
            yield sec, part // scale, frame


def _dhcp(udp):
    sp, dp, data = udp
    if ((sp,dp) not in ((67,68),(68,67),(67,67)) or len(data) < 244
            or data[236:240] != b'\x63\x82\x53\x63' or data[1:3] != b'\x01\x06'):
        return
    at = 240
    options = {}
    while at < len(data):
        code = data[at]
        at += 1
        if code == 255:
            kind = options.get(53)
            if kind not in (b'\x01', b'\x02', b'\x03', b'\x05'):
                return
            client = kind[0] in (1, 3)
            if data[0] != (1 if client else 2) or (sp, dp) not in ((67, 67), (68, 67) if client else (67, 68)):
                return
            if not client and len(options.get(54, b'')) != 4:
                return
            return (data[4:8], data[28:34]), kind[0], data[16:20], options
        if code == 0:
            continue
        if at >= len(data) or at+1+data[at] > len(data):
            return
        n = data[at]
        if code in (50, 53, 54) and code in options:
            return
        options[code] = data[at+1:at+1+n]
        at += n+1


def _tags(frame, off):
    # 标签顺序和 VID 决定广播域。优先级及丢弃标志可在往返途中变化。
    return tuple((tpid, tci & 0xfff) for tpid, tci in
                 struct.iter_unpack('!HH', frame[12:off-2]))


def match(packets, until):
    pending = {}
    for sec, usec, frame in packets:
        et, off = eth_kind(frame)
        ip = _ipv4(frame, off) if et == 0x800 else None
        if not ip:
            continue
        domain = (_tags(frame, off),)
        if ip[0] == 17:
            outer = _udp(ip[3])
            if outer and any(port in VM_PORTS for port in outer[:2]):
                frame = outer[2]
                et, off = eth_kind(frame)
                ip = _ipv4(frame, off) if et == 0x800 else None
                if ip:
                    domain += (_tags(frame, off),)
        if not ip or len(frame) > 65535:
            continue
        proto, src, dst, body = ip
        packet = (sec, usec, frame)
        if until == 'ospf' and proto == 89 and len(body) >= 44 and body[:2] == b'\x02\x01':
            length = int.from_bytes(body[2:4], 'big')
            if 44 <= length <= len(body) and length % 4 == 0:
                return [packet]
        if until == 'icmp' and proto == 1 and len(body) >= 8 and body[1] == 0:
            if body[0] == 8:
                pending[domain, src, dst, body[4:]] = packet
            elif body[0] == 0:
                request = pending.get((domain, dst, src, body[4:]))
                if request:
                    return [request, packet]
        if until == 'dhcp' and proto == 17:
            udp = _udp(body)
            event = udp and _dhcp(udp)
            if not event:
                continue
            key, kind, addr, opts = event
            key = domain, key
            if kind == 1:
                pending[key] = [packet], {}
            elif key in pending:
                chain, offers = pending[key]
                if kind == 2 and addr != bytes(4) and len(chain) == 1:
                    offers[addr, opts[54]] = packet
                elif kind == 3 and len(chain) == 1:
                    chosen = opts.get(50), opts.get(54)
                    if chosen in offers:
                        pending[key] = [chain[0], offers[chosen], packet], {chosen: offers[chosen]}
                elif kind == 5 and len(chain) == 3 and (addr, opts[54]) in offers:
                    return [*chain, packet]
    return []


def _live(args):
    cmd = [args.tshark, '-i', args.interface, '-n', '-F', 'pcap', '-w', '-',
           '-a', f'duration:{args.timeout}']
    with tempfile.TemporaryFile() as log, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log) as proc:
        watchdog = threading.Timer(args.timeout + 3, proc.kill)
        watchdog.start()
        try:
            found = match(_stream(proc.stdout), args.until)
            if not found and proc.wait():
                log.seek(0)
                raise ValueError(log.read().decode(errors='replace')[-400:] or '抓包进程异常结束')
            return found
        finally:
            watchdog.cancel()
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()


def capture(args):
    if args.timeout < 1 or args.out.exists() or args.out.is_symlink():
        raise ValueError('请使用正整数超时和未占用的输出路径')
    start = time.monotonic()
    try:
        frames = match(read_pcap(args.read, complete_only=True), args.until) if args.read else _live(args)
    except SystemExit as exc:
        raise ValueError(str(exc)) from exc
    if frames:
        if any(not 0 <= sec <= 0xffffffff or not 0 <= usec < 1_000_000 for sec, usec, _ in frames):
            raise ValueError('时间戳超出经典 pcap 范围')
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open('xb') as out:
            out.write(OUT_HDR)
            for sec, usec, frame in frames:
                out.write(PKT_HDR.pack(sec, usec, len(frame), len(frame)))
                out.write(frame)
    return dict(ok=bool(frames), protocol=args.until, frames=len(frames),
                seconds=time.monotonic()-start, output=str(args.out) if frames else None)
