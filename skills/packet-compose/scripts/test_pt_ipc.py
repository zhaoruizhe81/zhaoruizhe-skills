"""Offline PTMP fixtures. No real sockets, Packet Tracer or Cisco meta required."""
from contextlib import contextmanager, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET
import zlib

from pkt_compose import pt_ipc as ipc


PC = "{00000000-0000-0000-0000-000000000001}"
ROUTER = "{00000000-0000-0000-0000-000000000002}"
LINE = "{00000000-0000-0000-0000-000000000003}"
PING = "{00000000-0000-0000-0000-000000000004}"
DST = "192.168.47.1"


@contextmanager
def _raises(error):
    try:
        yield
    except error:
        return
    raise AssertionError(f"Expected {error}")


def _frame(*fields, tail=b""):
    data = b"".join(str(v).encode() + b"\0" for v in fields) + tail
    return str(len(data)).encode() + b"\0" + data


def _png():
    def chunk(tag, data):
        return len(data).to_bytes(4, "big") + tag + data + zlib.crc32(tag + data).to_bytes(4, "big")
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"\0\0\0\1" * 2 + b"\x08\x02\0\0\0")
            + chunk(b"IDAT", zlib.compress(b"\0\0\xff\0")) + chunk(b"IEND", b""))


class _Peer:
    """An in-memory PT endpoint. Deliver responses in tiny chunks, including NULs."""

    def __init__(self, tmp):
        self.project = Path(tmp).absolute() / "测试.pkt"
        self.project.touch()
        self.current = self.project
        self.rx = bytearray()
        self.sent = []
        self.closed = False
        self.devices = [(PC, "Client", "PC-PT", 8), (ROUTER, "R1", "2811", 0)]
        self.output = "IPv4 Address 192.168.47.100"
        self.start, self.end = True, True
        self.received, self.last_sent = 4, 4

    def settimeout(self, seconds):
        assert 0 < seconds <= 30
        self.timeout = seconds

    def gettimeout(self):
        return self.timeout

    def recv(self, size):
        if not self.rx:
            raise TimeoutError("synthetic timeout")
        chunk = self.rx[:min(size, 5)]
        del self.rx[:len(chunk)]
        return bytes(chunk)

    def close(self):
        self.closed = True

    def sendall(self, raw):
        assert not self.closed
        n, body = raw.split(b"\0", 1)
        assert int(n) == len(body) and body.endswith(b"\0")
        fields = body[:-1].decode().split("\0")
        self.sent.append(fields)
        kind = fields[0]
        if kind == "0":
            assert fields[1:3] == ["PTMP", "1"] and fields[4:8] == ["1", "1", "1", "4"]
            self.rx += _frame(1, "PTMP", 1, PC, 1, 1, 1, 4, "20260102030405", 0, ":PTVER8.2.0.0162")
        elif kind == "2":
            assert fields[1] == "test.app"
            self.rx += _frame(3, "X" * 32)
        elif kind == "4":
            assert fields[2] == hashlib.md5(b"X" * 32 + b"synthetic").hexdigest().upper()
            self.rx += _frame(5, "true")
        elif kind == "104" and fields[3:] == ["outputWritten", "true"]:
            self.rx += _frame(103, 1, "TerminalLine", LINE, "outputWritten", 8, "old", 0)
        elif kind == "100":
            self._call(fields[1], fields[2:])
        else:
            assert kind in ("104", "7")

    def _call(self, seq, path):
        def reply(*args, **kwargs):
            self.rx.extend(_frame(102, seq, *args, **kwargs))

        if "enterCommand" in path:
            index = path.index("enterCommand")
            command = path[index + 2]
            if "getCommandPrompt" not in path:
                assert path[index + 1:] == ["8", "show ip interface brief", "8", "enable", "0"]
                reply(14, 4, 0, 8, self.output)
                return
            self.rx += _frame(103, 2, "TerminalLine", ROUTER, "commandEnded", 8, command, 4, 0, 0)
            self.rx += _frame(103, 3, "TerminalLine", LINE, "outputWritten", 8, "unrelated", 0)
            if self.start:
                self.rx += _frame(103, 4, "TerminalLine", LINE, "commandStarted", 8, command, 0)
            self.rx += _frame(103, 5, "TerminalLine", LINE, "outputWritten", 8, self.output, 2, "false", 4, 0, 0)
            reply(0)
            if self.end:
                self.rx += _frame(103, 6, "TerminalLine", LINE, "commandEnded", 8, command, 4, 0, 0)
            return
        if "getWorkspaceImage" in path:
            assert path[-3:] == ["9", "PNG", "0"]
            reply(15, 1, len(_png()), tail=_png())
            return
        if "createPingProcess" in path:
            assert path[-11:] == ["10", DST, "4", "4", "4", "1000", "4", "1000", "8", "FastEthernet0", "0"]
            reply(3, 77)
            return
        if "getPingProcess" in path:
            assert "77" in path and path[path.index("77") - 1] == "3"
            if "getSentCount" in path:
                reply(4, self.last_sent)
                self.rx += _frame(103, 7, "PingProcess", PING, "donePing", 4, self.received, 4, 97, 0)
                return
            reply(*{"getDestinationIP": (10, DST), "getTotalCount": (4, 4),
                    "getObjectUuid": (13, PING), "start": (0,)}[path[-2]])
            return
        if "getDeviceAt" in path:
            uid, name, model, kind = self.devices[int(path[4])]
            reply(*{"getObjectUuid": (13, LINE if "getCommandPrompt" in path else uid),
                    "getName": (9, name), "getModel": (8, model), "getType": (4, kind),
                    "isBooting": (2, "false"), "getCommandInput": (8, "")}[path[-2]])
            return
        reply(*{"getVersion": (9, "8.2.0.0162"), "getSavedFilename": (9, self.current),
                "getDeviceCount": (4, len(self.devices)), "isRealtimeMode": (2, "true"),
                "getCurrentSimTime": (5, int(seq)), "fastForwardTime": (0,)}[path[-2]])

    @contextmanager
    def session(self):
        creds = {"app_id": "test.app", "secret": "synthetic"}
        with patch.object(ipc, "_credentials", return_value=creds), \
                patch.object(ipc.socket, "create_connection", return_value=self) as dial:
            with ipc.Session("private", self.project) as session:
                dial.assert_called_once_with(("127.0.0.1", 39000), timeout=30)
                yield session
        assert self.closed


def test_ipc_setup(tmp):
    home = Path(tmp)
    (home / "bin").mkdir()
    (home / "bin/meta.exe").touch()
    seen = []

    def fake_meta(command, **kwargs):
        _, pta, xml = map(Path, command)
        root = ET.parse(xml).getroot()
        assert root.tag == "PT_APP_META" and root.findtext("LOADING") == "ON_DEMAND"
        assert root.findtext("SAVING") == "NEVER" and root.findtext("PT_VERSION") == "8.2"
        assert "ACTIVITY_WIZARD" not in xml.read_text(encoding="utf-8")
        seen.append((root.findtext("ID"), root.findtext("KEY")))
        pta.write_bytes(b"synthetic manifest")
        return ipc.subprocess.CompletedProcess(command, 0)

    with patch.object(ipc.subprocess, "run", side_effect=fake_meta):
        for folder in (home / "first", home / "second"):
            record = ipc.setup(home, folder)
            assert sorted(p.name for p in folder.iterdir()) == ["PktCompose.pta", "connection.json"]
            if os.name == "posix":
                assert not any(p.stat().st_mode & 0o077 for p in (folder, *folder.iterdir()))
            creds = ipc._credentials(folder)
            assert (creds["app_id"], creds["secret"]) == seen[-1]
            assert not record["registered"] and creds["secret"] not in json.dumps(record)
            with _raises(FileExistsError):
                ipc.setup(home, folder)
        assert seen[0][0] != seen[1][0] and seen[0][1] != seen[1][1]


def test_ipc_info_image_and_time(tmp):
    peer = _Peer(tmp)
    with peer.session() as session:
        record = session.info()
        assert record["version"] == "8.2.0.0162" and record["project"] == str(peer.project)
        assert record["devices"][0]["uuid"] == PC and record["devices"][1]["name"] == "R1"
        assert session.workspace_image() == _png()
        clock = session.fast_forward()
        assert clock["sim_before"] < clock["sim_after"]
    for data in (b"not a PNG", _png()[:-1], _png()[:-7] + bytes(7)):
        with _raises(ipc.ProbeError):
            ipc._check_png(data)


def test_ipc_commands_and_counts(tmp):
    peer = _Peer(tmp)
    with peer.session() as session:
        assert session.command("Client", "ipconfig")["output"] == peer.output
        for n in (4, 0, 2):
            peer.output = f"Pinging {DST} with 32 bytes\r\nSent = 4, Received = {n}, Lost = {4-n}"
            result = session.command(PC.strip("{}"), "ping " + DST)
            assert result["sent"] == 4 and result["received"] == n and result["lost"] == 4-n
            assert result["output"] == peer.output and result["end"] == "commandEnded"
        assert session.command("Client", "ping 192.168.47.2")["status"] == "UNKNOWN"
        peer.output = "FastEthernet0/0 up up"
        assert session.command(ROUTER, "show ip interface brief")["output"] == peer.output
        peer.output += "\r\n--More--"
        assert session.command("R1", "show ip interface brief")["status"] == "UNKNOWN"
    assert not any("fastForwardTime" in request for request in peer.sent)


def test_ipc_ping_process(tmp):
    peer = _Peer(tmp)
    with peer.session() as session, patch.object(ipc.select, "select", return_value=([], [], [])):
        for n in (4, 0, 3):
            peer.received = n
            result = session.ping_process("Client", DST)
            assert result["sent"] == 4 and result["received"] == n and result["lost"] == 4-n
            assert result["total_delay"] == 97 and result["end"] == "donePing"
        peer.last_sent = 3
        result = session.ping_process(PC, DST)
        assert result["status"] == "UNKNOWN" and result["sent"] is None
    assert not any("enterCommand" in request for request in peer.sent)


def test_ipc_stale_output_and_timeout(tmp):
    for flag, error in (("start", ipc.ProbeError), ("end", TimeoutError)):
        peer = _Peer(tmp)
        setattr(peer, flag, False)
        with peer.session() as session:
            with _raises(error):
                session.command(PC, "ipconfig")
            assert peer.closed
            with _raises(ipc.ProbeError):
                session.command(PC, "ipconfig")
        assert sum("enterCommand" in req for req in peer.sent) == 1


def test_ipc_reject_wrong_source(tmp):
    for bad in ("basename", "switched", "ambiguous", "type"):
        peer = _Peer(tmp)
        if bad == "basename":
            peer.current = peer.project.name
        if bad == "ambiguous":
            peer.devices.append((PING, "Client", "PC-PT", 8))
        with _raises(ipc.ProbeError), peer.session() as session:
            if bad == "switched":
                peer.current = peer.project.with_name("other.pkt")
            session.command("R1" if bad == "type" else "Client", "ipconfig")
        assert peer.closed and not any("enterCommand" in req for req in peer.sent)


def test_ipc_bad_frames(tmp):
    for data in (b"999999999\0", b"9999999999", b"-1\0", b"10\0partial", _frame(7, "bye"),
                 _frame(102, 9, 0), _frame(102, 1, 15, 1, 7, tail=b"abc"), _frame(102, 1, 16),
                 _frame(101, 1, "example", "missing API")):
        sock = Mock()
        sock.recv.side_effect = [data, b""]
        with _raises(ipc.ProbeError):
            ipc._Wire(sock, ipc.time.monotonic() + 1).call("appWindow", "getVersion")
    sock = Mock()
    sock.recv.return_value = _frame(1, "PTMP", 1, PC, 1, 1, 1, 1)
    with _raises(ipc.ProbeError):
        ipc._Wire(sock, ipc.time.monotonic() + 1).login("test", "never-sent")
    assert sock.sendall.call_count == 1


def test_ipc_reject_arguments(tmp):
    peer = _Peer(tmp)
    for command in ("", "ipconfig /release", "ipconfig\n", "ping 10.0.0.1 & dir", "ping host",
                    "ping ::1", "show run", "show ip route | redirect x", "show ip route\0reload"):
        with _raises(ValueError):
            ipc._command(command)
    for arg in ({"port": 0}, {"port": 65536}, {"timeout": float("nan")}, {"timeout": 121}):
        with _raises(ValueError):
            ipc.Session(tmp, peer.project, **arg)
    with _raises(ValueError):
        ipc.Session(tmp, "relative.pkt")
    with _raises(ValueError):
        ipc._local("//server/share/lab.pkt")
    output = io.StringIO()
    with patch.object(ipc.socket, "create_connection") as dial, redirect_stdout(output):
        assert ipc.main(["probe", "--project", str(peer.project), "--private-dir", tmp,
                         "--device", "R1", "--command", "reload"]) == 1
        assert json.loads(output.getvalue())["status"] == "UNKNOWN"
        dial.assert_not_called()


def test_ipc_cli_image(tmp):
    peer = _Peer(tmp)
    image = Path(tmp) / "one.png"
    args = ["probe", "--project", str(peer.project), "--private-dir", tmp, "--image", str(image)]
    output = io.StringIO()
    creds = {"app_id": "test.app", "secret": "synthetic"}
    with patch.object(ipc, "_credentials", return_value=creds), redirect_stdout(output), \
            patch.object(ipc.socket, "create_connection", return_value=peer) as dial:
        assert ipc.main(args) == 0 and peer.closed
        assert ipc.main(args) == 1 and dial.call_count == 1
    success, existing = map(json.loads, output.getvalue().splitlines())
    assert success["ok"] and success["sha256"] == hashlib.sha256(_png()).hexdigest()
    assert existing["status"] == "UNKNOWN" and image.read_bytes() == _png()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    for name, test in sorted(globals().copy().items()):
        if name.startswith("test_"):
            with tempfile.TemporaryDirectory() as tmp:
                test(tmp)
            print("ok", name)
