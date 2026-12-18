"""Build a fresh, isolated eNSP ZIP boot experiment. Run from ensp-forge."""
import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from ensp_forge.lib.serializer import Topo, TopoDevice, save, stable_dev_id
from ensp_forge.driver.console import ConsoleConfig, ConsoleSession


def build(root: Path):
    root.mkdir(parents=True, exist_ok=False)
    topo = Topo(title='ZipProbe')
    for i, (name, model, marker) in enumerate([
        ('Router', 'AR2220', 'ZipAR'), ('Switch', 'S5700', 'ZipSW'),
        ('Control', 'S5700', 'GuiSW'),
    ]):
        uid = stable_dev_id(topo.title, name)
        topo.devices.append(TopoDevice(name, model, 200 + i * 320, 300, uid, 2000 + i))
        cfg = (f'#\r\n sysname {marker}\r\n#\r\ninterface LoopBack7\r\n'
               f' ip address 10.87.0.{i+1} 255.255.255.255\r\n#\r\nreturn\r\n').encode()
        folder = root / uid if i < 2 else root / 'import'
        folder.mkdir()
        if i == 2:
            (folder / 'vrpcfg.cfg').write_bytes(cfg)
        with ZipFile(folder / 'vrpcfg.zip', 'x') as archive:
            archive.writestr(ZipInfo('vrpcfg.cfg'), cfg, compress_type=ZIP_DEFLATED)
    save(topo, str(root / 'ZipProbe.topo'))


def observe(host, ports=range(2000, 2003)):
    records = []
    for port in ports:
        with ConsoleSession(ConsoleConfig(host=host, port=port)) as session:
            if not session.prompt():
                raise TimeoutError(f'{host}:{port} 尚未就绪')
            records.append({'port': port, 'prompt': session.prompt(), 'outputs': {
                cmd: session.run(cmd, check=False) for cmd in (
                    'display current-configuration | include sysname',
                    'display current-configuration interface LoopBack 7',
                    'display saved-configuration | include sysname',
                    'display saved-configuration | include 10.87.0.',
                    'display startup',
                )}})
    return records


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--build', type=Path, help='新建实验目录')
    mode.add_argument('--observe', metavar='HOST', help='只读查询实验控制台 2000–2002')
    mode.add_argument('--control', metavar='HOST', help='只读查询重开的 GUI 导入组')
    args = parser.parse_args()
    if args.build:
        build(args.build)
    elif args.control:
        print(json.dumps(observe(args.control, [2002]), indent=2, ensure_ascii=False))
    else:
        print(json.dumps(observe(args.observe), indent=2, ensure_ascii=False))
