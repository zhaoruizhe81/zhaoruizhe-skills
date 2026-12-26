#!/usr/bin/env python3
"""Local ExApp probe for a dedicated, already-open Packet Tracer lab.

Standalone (stdlib only). See references/pt-ipc.md for registration and limits.
PTMP and meta interoperability based in part on packet-tracer-mcp 0.1.1
https://github.com/YanamiAnnaForensic/packet-tracer-mcp

MIT License

Copyright (c) 2026 YanamiAnnaForensic

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""
from __future__ import annotations

import argparse
from collections import deque
from contextlib import contextmanager
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import select
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from xml.etree import ElementTree as ET
import zlib


class ProbeError(RuntimeError):
    """No conclusive observation was obtained."""


class _Rejected(ProbeError):
    """A matching IPC error response, not a broken transport."""


_APP_PREFIX = "org.pktcompose.probe."
_PRIVILEGES = ("GET_NETWORK_INFO", "CHANGE_NETWORK_INFO", "FILE", "MISC_GUI", "APPLICATION")


def _local(path):
    path = Path(path).expanduser()
    if str(path).startswith(("\\\\", "//")) or (os.name == "nt" and ":" in str(path)[len(path.drive):]):
        raise ValueError("Expected a local filesystem path")
    return path.absolute()


def _write_new(path, data):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def setup(pt_home, private_dir, pt_version="8.2"):
    """Use the installation's meta utility. Never touch PT.conf or existing keys."""
    if not re.fullmatch(r"\d{1,2}\.\d{1,2}(?:\.\d{1,2}(?:\.\d{1,4})?)?", pt_version):
        raise ValueError("Expected a numeric PT version, e.g. 8.2")
    home, folder = _local(pt_home), _local(private_dir)
    meta = next((home / p for p in ("bin/meta.exe", "extensions/meta.exe", "bin/meta", "extensions/meta")
                 if (home / p).is_file()), None)
    if not meta:
        raise ProbeError("Cisco meta not found in bin or extensions under --pt-home")
    if os.name == "nt" and sys.version_info < (3, 13):
        raise ProbeError("Use Python >= 3.13 for private directory ACLs on Windows")
    folder.mkdir(mode=0o700)  # Require a fresh leaf under a trusted local parent.
    app_id = _APP_PREFIX + secrets.token_hex(8)
    key = secrets.token_hex(32)
    root = ET.Element("PT_APP_META")
    for tag, value in {
        "PT_VERSION": pt_version, "IPC_VERSION": "1.0", "NAME": "PktCompose Probe",
        "VERSION": "0.1.0", "ID": app_id, "DESCRIPTION": "Local lab verification",
        "AUTHOR": "PktCompose", "CONTACT": "localhost", "EXECUTABLE_PATH": sys.executable,
        "KEY": key,
    }.items():
        ET.SubElement(root, tag).text = value
    security = ET.SubElement(root, "SECURITY_SETTINGS")
    for privilege in _PRIVILEGES:
        ET.SubElement(security, "PRIVILEGE").text = privilege
    for tag, text in (("LOADING", "ON_DEMAND"), ("SAVING", "NEVER"), ("INSTANCES", "1")):
        ET.SubElement(root, tag).text = text

    manifest, credentials = folder / "PktCompose.pta", folder / "connection.json"
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        xml, result = Path(tmp) / "app.xml", Path(tmp) / "PktCompose.pta"
        _write_new(xml, ET.tostring(root, encoding="utf-8", xml_declaration=True))
        run = subprocess.run([str(meta), str(result), str(xml)], cwd=tmp,
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        if run.returncode or not result.is_file() or not result.stat().st_size:
            raise ProbeError(f"Cisco meta failed (exit {run.returncode}), check --pt-home and --pt-version")
        _write_new(manifest, result.read_bytes())
    _write_new(credentials, json.dumps({"app_id": app_id, "secret": key}).encode("ascii"))
    return {"manifest": str(manifest), "credentials": str(credentials), "registered": False}


_MAX_FRAME = 16 * 1024 * 1024
_SHORT, _INT, _STRING, _QSTRING, _IP = 3, 4, 8, 9, 10
_SHOW = frozenset({
    "show ip interface brief", "show ipv6 interface brief", "show interfaces", "show interfaces trunk",
    "show ip route", "show ipv6 route", "show ip ospf neighbor", "show ip eigrp neighbors",
    "show ip dhcp binding", "show ip dhcp pool", "show access-lists", "show ip nat translations",
    "show vlan brief", "show version", "show arp", "show spanning-tree", "show mac address-table",
})


def _command(text):
    if not isinstance(text, str) or not text.isascii() or not text.isprintable():
        raise ValueError("Expected a single printable ASCII command")
    text = text.lower()
    if text in _SHOW or text in ("ipconfig", "ipconfig /all"):
        return text
    if text.startswith("ping "):
        return "ping " + str(ipaddress.IPv4Address(text[5:]))
    raise ValueError("Unsupported command, see references/pt-ipc.md")


def _ping_args(destination, interface):
    if not re.fullmatch(r"(?:FastEthernet|GigabitEthernet|Ethernet|Wireless)[0-9]{1,2}(?:/[0-9]{1,2}){0,2}",
                        interface):
        raise ValueError("Unsupported ping source interface")
    return str(ipaddress.IPv4Address(destination))


def _uid(text):
    try:
        uid = uuid.UUID(str(text))
    except ValueError:
        raise ProbeError("Invalid IPC object UUID") from None
    if not uid.int:
        raise ProbeError("Refusing a wildcard subscription")
    return "{" + str(uid) + "}"


def _check_png(data):
    if not isinstance(data, bytes) or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ProbeError("getWorkspaceImage did not return a PNG")
    pos, pixels = 8, False
    while pos + 12 <= len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        tag = data[pos + 4:pos + 8]
        end = pos + length + 12
        if pos == 8 and (tag != b"IHDR" or length != 13):
            break
        if end > len(data) or zlib.crc32(data[pos + 4:end - 4]) != int.from_bytes(data[end - 4:end], "big"):
            break
        if tag == b"IEND":
            if not length and pixels and end == len(data):
                return
            break
        if tag == b"IDAT" and length:
            pixels = True
        pos = end
    raise ProbeError("Corrupt or incomplete PNG from getWorkspaceImage")


def _transcript(command, code, output, end):
    if type(code) is not int or not isinstance(output, str):
        raise ProbeError("Unexpected command result")
    result = {"command": command, "code": code, "output": output, "end": end}
    if code or not output.strip() or re.search(r"--\s*More\s*--|^\s*%\s+", output, re.I | re.M):
        result.update(status="UNKNOWN", error="Rejected, empty or paginated command result")
    elif command.startswith("ping "):
        destination = command.split()[1]
        counts = re.findall(r"Sent\s*=\s*(\d+),\s*Received\s*=\s*(\d+),\s*Lost\s*=\s*(\d+)", output, re.I)
        headings = re.findall(r"(?:Pinging|Ping statistics for)\s+([0-9.]+)", output, re.I)
        if len(counts) == 1 and headings and set(headings) == {destination}:
            sent, received, lost = map(int, counts[0])
            if sent == 4 and received + lost == sent:
                result.update(sent=sent, received=received, lost=lost)
                return result
        result.update(status="UNKNOWN", error="Missing or inconsistent four-packet statistics")
    return result


def _encode(*fields):
    parts = [str(field).encode("utf-8") for field in fields]
    if any(b"\0" in part for part in parts):
        raise ValueError("NUL in IPC argument")
    body = b"\0".join(parts) + b"\0"
    return str(len(body)).encode("ascii") + b"\0" + body


class _Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def token(self):
        end = self.data.find(b"\0", self.pos)
        if end < 0:
            raise ProbeError("Truncated PTMP field")
        value = self.data[self.pos:end].decode("utf-8")
        self.pos = end + 1
        return value

    def value(self, depth=0):
        kind = int(self.token())
        if kind == 0:
            return None
        if kind in (1, 3, 4, 5):
            return int(self.token())
        if kind in (8, 9, 10, 13):
            return self.token()
        if kind == 2:
            flag = self.token()
            if flag in ("true", "false"):
                return flag == "true"
            raise ProbeError("Invalid PTMP boolean")
        if kind == 14 and depth == 0:
            return self.value(1), self.value(1)
        if kind == 15 and self.token() == "1":
            size = int(self.token())
            if not 0 <= size <= len(self.data) - self.pos:
                raise ProbeError("Truncated byte vector")
            start = self.pos
            self.pos += size
            return self.data[start:self.pos]
        raise ProbeError(f"Unsupported IPC value type {kind}")


class _Wire:
    """One outstanding request. A deadline covers all fragments, events and replies."""

    def __init__(self, sock, deadline):
        self.sock = sock
        self.deadline = deadline
        self.buffer = bytearray()
        self.sequence = 0
        self.events = deque()

    def _limit(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("IPC deadline exceeded")
        self.sock.settimeout(remaining)

    def send(self, *fields):
        self._limit()
        self.sock.sendall(_encode(*fields))

    def _fill(self):
        self._limit()
        chunk = self.sock.recv(65536)
        if not chunk:
            raise ProbeError("Packet Tracer closed IPC")
        self.buffer.extend(chunk)

    def _frame(self):
        self._limit()
        while 0 not in self.buffer:
            if len(self.buffer) > 9:
                raise ProbeError("Overlong PTMP header")
            self._fill()
        start = self.buffer.index(0) + 1
        header = self.buffer[:start - 1]
        if len(header) > 9 or not header.isdigit() or not 1 <= int(header) <= _MAX_FRAME:
            raise ProbeError("Invalid PTMP frame length")
        end = start + int(header)
        while len(self.buffer) < end:
            self._fill()
        body = bytes(self.buffer[start:end])
        del self.buffer[:end]
        return _Reader(body)

    def _message(self):
        while True:
            frame = self._frame()
            kind = frame.token()
            if kind == "7":
                raise ProbeError("ExApp disconnected, check registration and On Demand")
            if kind != "6":
                return kind, frame
            self.send(6)

    def login(self, app_id, secret):
        self.send(0, "PTMP", 1, "{" + str(uuid.uuid4()) + "}", 1, 1, 1, 4,
                  time.strftime("%Y%m%d%H%M%S"), 0, "")
        kind, frame = self._message()
        if kind != "1" or frame.token() != "PTMP" or frame.token() != "1":
            raise ProbeError("Unexpected PTMP negotiation")
        frame.token()  # server UUID
        if [frame.token() for _ in range(4)] != ["1", "1", "1", "4"]:
            raise ProbeError("Unsupported PTMP session options")
        self.send(2, app_id)
        kind, frame = self._message()
        if kind != "3":
            raise ProbeError("No ExApp challenge, check registration")
        # PTMP v1 challenge response, using this probe's own per-installation key.
        digest = hashlib.md5((frame.token() + secret).encode()).hexdigest().upper()
        self.send(4, app_id, digest, "")
        kind, frame = self._message()
        if kind != "5" or frame.token() != "true":
            raise ProbeError("ExApp authentication failed")

    def receive(self):
        kind, frame = self._message()
        if kind != "103":
            return kind, frame
        if len(frame.data) > 65536 or len(self.events) >= 256:
            raise ProbeError("IPC event overflow")
        frame.token()  # event token
        cls, uid, name = frame.token(), frame.token(), frame.token()
        params = []
        while frame.pos < len(frame.data):
            value = frame.value()
            if value is None:
                break
            params.append(value)
            if len(params) > 8:
                raise ProbeError("Excess event arguments")
        self.events.append((cls, uid, name, params))
        return None

    def call(self, *steps):
        self.sequence += 1
        fields = [100, self.sequence]
        for step in steps:
            fields.extend((step,) if isinstance(step, str) else step)
            fields.append(0)
        method = steps[-1] if isinstance(steps[-1], str) else steps[-1][0]
        self.send(*fields)
        while True:
            reply = self.receive()
            if reply is None:
                continue
            kind, frame = reply
            if kind not in ("101", "102") or int(frame.token()) != self.sequence:
                raise ProbeError(f"Unexpected reply to {method}")
            if kind == "101":
                raise _Rejected(f"IPC rejected {method}: {frame.token()[:120]} {frame.token()[:240]}")
            return frame.value() if frame.pos < len(frame.data) else None

    @contextmanager
    def watch(self, path, cls, *names):
        uid = _uid(self.call(*path, "getObjectUuid"))
        for name in names:
            self.send(104, cls, uid, name, "true")
        # The reply separates already-pending events from this command's window.
        if _uid(self.call(*path, "getObjectUuid")) != uid:
            raise ProbeError("IPC object changed while subscribing")
        self.events.clear()
        yield uid
        # On any exception Session closes the socket instead of awaiting cleanup.
        for name in names:
            self.send(104, cls, uid, name, "false")

    def next_event(self, cls, uid):
        while True:
            if not self.events and self.receive() is not None:
                raise ProbeError("Unexpected IPC reply while waiting for event")
            source, obj, name, args = self.events.popleft()
            if source == cls and _uid(obj) == uid:
                return name, args


def _pc(wire, device, command):
    line = (*device, "getCommandPrompt")
    if wire.call(*line, "getCommandInput"):
        raise ProbeError("PC already has pending input")
    with wire.watch(line, "TerminalLine", "commandStarted", "outputWritten", "commandEnded") as uid:
        wire.call(*line, ("enterCommand", _STRING, command))
        started, parts, size = False, [], 0
        while True:
            name, args = wire.next_event("TerminalLine", uid)
            if name in ("commandStarted", "commandEnded"):
                if not args or not isinstance(args[0], str) or args[0].strip().lower() != command:
                    raise ProbeError(f"Unrelated {name} on selected terminal")
                if name == "commandStarted" and not started:
                    started = True
                elif name == "commandEnded" and started and len(args) >= 2:
                    return _transcript(command, args[1], "".join(parts), name)
                else:
                    raise ProbeError(f"Unmatched {name} on selected terminal")
            elif name == "outputWritten" and started:
                if not args or not isinstance(args[0], str):
                    raise ProbeError("Invalid outputWritten event")
                if len(args) >= 2 and args[1] is True:
                    continue
                if len(args) >= 3 and args[2] != 0:
                    raise ProbeError("Non-append terminal output")
                size += len(args[0])
                if size > 1024 * 1024:
                    raise ProbeError("Excess terminal output")
                parts.append(args[0])


def _ping_stats(wire, path, uid):
    # PT may destroy the process immediately after donePing. Sample while live.
    sent = None
    while True:
        wire._limit()
        if (sent != 4 and not wire.events and not wire.buffer and
                not select.select([wire.sock], [], [], min(0.1, wire.sock.gettimeout()))[0]):
            try:
                count = wire.call(*path, "getSentCount")
            except _Rejected:
                if not wire.events:
                    raise
            else:
                if type(count) is not int or not (sent or 0) <= count <= 4:
                    raise ProbeError("Invalid PingProcess send count")
                sent = count
            continue
        name, args = wire.next_event("PingProcess", uid)
        if name != "donePing":
            continue
        # donePing(receiveCount, totalDelay) does not include the number sent.
        if len(args) != 2 or any(type(n) is not int for n in args) or not 0 <= args[0] <= 4:
            raise ProbeError("Invalid donePing counts")
        stats = {"requested": 4, "received": args[0], "total_delay": args[1], "end": name}
        if sent == 4:
            stats.update(sent=4, lost=4 - args[0])
        else:
            stats.update(sent=None, last_sent_sample=sent, status="UNKNOWN",
                         error="donePing arrived before the final send count was observed")
        return stats


def _credentials(private_dir):
    folder = _local(private_dir)
    path = folder / "connection.json"
    if folder.is_symlink() or path.is_symlink() or not (folder / "PktCompose.pta").is_file():
        raise ProbeError("Expected private directory created by setup")
    if os.name == "posix" and (folder.stat().st_mode | path.stat().st_mode) & 0o077:
        raise ProbeError("ExApp directory and connection.json must be private")
    data = json.loads(path.read_text(encoding="ascii"))
    if (not isinstance(data, dict) or set(data) != {"app_id", "secret"}
            or not all(isinstance(value, str) for value in data.values())
            or not re.fullmatch(re.escape(_APP_PREFIX) + "[0-9a-f]{16}", data["app_id"])
            or not re.fullmatch("[0-9a-f]{64}", data["secret"])):
        raise ProbeError("Invalid PktCompose ExApp credentials")
    return data


class Session:
    """One local, serialized probe session bound to an existing test copy."""

    def __init__(self, private_dir, project, *, port=39000, timeout=30):
        if type(port) is not int or not 1 <= port <= 65535 or not 0 < timeout <= 120:
            raise ValueError("Expected port 1..65535 and timeout in (0, 120]")
        if not Path(project).is_absolute():
            raise ValueError("--project must be an absolute local .pkt path")
        self.project = _local(project)
        if self.project.suffix.lower() != ".pkt" or not self.project.is_file():
            raise ValueError("Expected an existing test copy ending in .pkt")
        self.port, self.timeout = port, timeout
        self._private_dir = private_dir
        self._lock = threading.RLock()
        self._wire = None

    def __enter__(self):
        with self._lock:
            if self._wire:
                raise ProbeError("Session already open")
            credentials = _credentials(self._private_dir)
            deadline = time.monotonic() + self.timeout
            sock = socket.create_connection(("127.0.0.1", self.port), timeout=self.timeout)
            self._wire = _Wire(sock, deadline)
            try:
                self._wire.login(**credentials)
                self.version = self._wire.call("appWindow", "getVersion")
                if not isinstance(self.version, str) or not self.version.strip():
                    raise ProbeError("No PT version returned by appWindow")
                self.path = self._check_file()
                return self
            except BaseException:
                self.close()
                raise

    def close(self):
        with self._lock:
            if self._wire:
                wire, self._wire = self._wire, None
                wire.sock.close()

    def __exit__(self, *exc):
        with self._lock:
            try:
                if self._wire and exc[0] is None:
                    self._wire.send(7, "")
            except OSError:
                pass
            finally:
                self.close()

    def _check_file(self):
        actual = self._wire.call("appWindow", "getActiveFile", "getSavedFilename")
        if not isinstance(actual, str) or not Path(actual).is_absolute() or Path(actual) != self.project:
            raise ProbeError(f"Wrong or unnamed PT project (PT {self.version}): {actual!r}")
        return actual

    @contextmanager
    def _operation(self):
        with self._lock:
            if self._wire is None:
                raise ProbeError("Closed session, use a fresh context")
            try:
                self._wire.deadline = time.monotonic() + self.timeout
                self._check_file()
                yield self._wire
                self._check_file()
            except BaseException:
                self.close()
                raise

    def _inventory(self):
        call = self._wire.call
        count = call("network", "getDeviceCount")
        if type(count) is not int or not 0 <= count <= 512:
            raise ProbeError("Invalid or excessive device count")
        devices = []
        for index in range(count):
            path = ("network", ("getDeviceAt", _INT, index))
            device = {"index": index, "uuid": _uid(call(*path, "getObjectUuid")),
                      "name": call(*path, "getName"), "model": call(*path, "getModel"),
                      "type": call(*path, "getType")}
            if type(device["type"]) is not int or not isinstance(device["name"], str):
                raise ProbeError("Incomplete device inventory")
            devices.append(device)
        return devices

    def info(self):
        with self._operation():
            return {"version": self.version, "project": self.path, "port": self.port,
                    "devices": self._inventory()}

    @contextmanager
    def _device(self, selector, types):
        with self._operation() as wire:
            try:
                key = _uid(selector)
            except ProbeError:
                key = None
            matches = [d for d in self._inventory() if d["name"] == selector or d["uuid"] == key]
            if len(matches) != 1:
                raise ProbeError("Device missing or ambiguous, check the inventory and UUID")
            device = matches[0]
            if device["type"] not in types:
                raise ProbeError("Unsupported device type for this probe")
            path = ("network", ("getDeviceAt", _INT, device["index"]))
            self._check_file()
            if _uid(wire.call(*path, "getObjectUuid")) != device["uuid"]:
                raise ProbeError("Device changed before probe")
            yield wire, path, device
            if _uid(wire.call(*path, "getObjectUuid")) != device["uuid"]:
                raise ProbeError("Device changed during probe")

    def command(self, device, command):
        command = _command(command)
        ios = command in _SHOW
        with self._device(device, (0, 1, 16, 17) if ios else (8, 9, 18)) as (wire, path, source):
            if ios:
                if wire.call(*path, "isBooting"):
                    raise ProbeError("IOS is still booting")
                reply = wire.call(*path, ("enterCommand", _STRING, command, _STRING, "enable"))
                if not isinstance(reply, tuple) or len(reply) != 2:
                    raise ProbeError("Expected CiscoDevice.enterCommand result pair")
                record = _transcript(command, *reply, "enterCommand")
            else:
                record = _pc(wire, path, command)
            return {"device": source, **record}

    def workspace_image(self):
        with self._operation() as wire:
            data = wire.call("appWindow", "getActiveWorkspace", "getLogicalWorkspace",
                             ("getWorkspaceImage", _QSTRING, "PNG"))
            _check_png(data)
            return data

    def fast_forward(self):
        with self._operation() as wire:
            if wire.call("appWindow", "isRealtimeMode") is not True:
                raise ProbeError("Fast forward requires Realtime mode")
            before = wire.call("simulation", "getCurrentSimTime")
            wire.call("appWindow", "getRealtimeToolbar", "fastForwardTime")
            after = wire.call("simulation", "getCurrentSimTime")
            return {"method": "fastForwardTime", "sim_before": before, "sim_after": after}

    def ping_process(self, device, destination, interface="FastEthernet0"):
        destination = _ping_args(destination, interface)
        with self._device(device, (0, 8, 9, 16, 17, 18)) as (wire, path, source):
            if wire.call("appWindow", "isRealtimeMode") is not True:
                raise ProbeError("PingProcess requires Realtime mode")
            icmp = (*path, ("getProcess", _STRING, "IcmpProcess"))
            pid = wire.call(*icmp, ("createPingProcess", _IP, destination, _INT, 4,
                                   _INT, 1000, _INT, 1000, _STRING, interface))
            if type(pid) is not int or not 0 <= pid <= 32767:
                raise ProbeError("Invalid PingProcess ID")
            ping = (*icmp, ("getPingProcess", _SHORT, pid))
            if wire.call(*ping, "getDestinationIP") != destination or wire.call(*ping, "getTotalCount") != 4:
                raise ProbeError("Unexpected PingProcess destination or total count")
            with wire.watch(ping, "PingProcess", "donePing") as uid:
                wire.call(*ping, "start")
                stats = _ping_stats(wire, ping, uid)
            return {"device": source, "destination": destination, "interface": interface,
                    "process_id": pid, "process_uuid": uid, **stats}


def _probe(args):
    if (args.command is not None or args.ping_process is not None) != (args.device is not None):
        raise ValueError("Use --device with --command or --ping-process")
    if args.interface is not None and args.ping_process is None:
        raise ValueError("--interface requires --ping-process")
    interface = "FastEthernet0" if args.interface is None else args.interface
    if args.ping_process is not None:
        _ping_args(args.ping_process, interface)
    if args.command is not None:
        _command(args.command)
    if args.image is not None:
        image = _local(args.image)
        if image.suffix.lower() != ".png" or image.exists():
            raise ValueError("Choose an unused .png filename")
    with Session(args.private_dir, args.project, port=args.port, timeout=args.timeout) as session:
        if args.command is not None:
            record = session.command(args.device, args.command)
        elif args.ping_process is not None:
            record = session.ping_process(args.device, args.ping_process, interface)
        elif args.image is not None:
            data = session.workspace_image()
            _write_new(image, data)
            record = {"image": str(image), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        elif args.fast_forward:
            record = session.fast_forward()
        else:
            return session.info()
        return {"version": session.version, "project": session.path, "port": session.port, **record}


def main(argv=None):
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Packet Tracer local lab probe")
    actions = parser.add_subparsers(dest="action", required=True)
    build = actions.add_parser("setup", allow_abbrev=False, help="create a new private ExApp, no registration")
    build.add_argument("--pt-home", required=True)
    build.add_argument("--private-dir", required=True)
    build.add_argument("--pt-version", default="8.2")
    probe = actions.add_parser("probe", allow_abbrev=False, help="inspect an already-open test copy")
    probe.add_argument("--private-dir", required=True)
    probe.add_argument("--project", required=True)
    probe.add_argument("--port", type=int, default=39000)
    probe.add_argument("--timeout", type=float, default=30)
    probe.add_argument("--device", help="exact display name or UUID")
    probe.add_argument("--interface", help="PingProcess source port, default FastEthernet0")
    action = probe.add_mutually_exclusive_group()
    action.add_argument("--command", help="ipconfig, ping IPv4 or an allowed IOS show command")
    action.add_argument("--ping-process", metavar="IPV4", help="independent four-packet ICMP process")
    action.add_argument("--image", help="new workspace PNG file")
    action.add_argument("--fast-forward", action="store_true", help="request one realtime advance")
    args = parser.parse_args(argv)
    try:
        if args.action == "setup":
            result = setup(args.pt_home, args.private_dir, args.pt_version)
        else:
            result = _probe(args)
    except (OSError, ValueError, ProbeError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"ok": False, "status": "UNKNOWN", "error": str(exc)}))
        return 1
    ok = result.get("status") != "UNKNOWN"
    print(json.dumps({"ok": ok, **result}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
