"""工程打包：把拓扑、配置、说明整理成可直接交付的目录。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
import os

from ..lib.serializer import RenderOptions, stable_dev_id
from ..lib.models import get_spec
from ..spec.model import Planning
from ..spec.validate import errors
from ..spec.lint import check_plan
from . import drawio as drawio_mod
from . import xlsx as xlsx_mod
from .config import ManualNote, compile_all, gateway_label
from .topo import write_topo


@dataclass
class BuildResult:
    root: Path
    topo: Path
    configs: list[Path]
    notes: list[ManualNote]
    readme: Path
    xlsx: Path | None = None
    drawio: Path | None = None
    startup_files: tuple[Path, ...] = ()


def check_outputs(root: Path, paths: list[Path]) -> None:
    if any(any(root.glob(pattern))
           for pattern in ('*/vrpcfg.zip', '*/flash.efz', '*/PC.xml')):
        raise ValueError('目录含已保存的 eNSP 工程，请另选输出目录。补终端参数请用 patch')
    _check_files(paths)


def _check_files(paths: list[Path]) -> None:
    for path in paths:
        if path.is_symlink() or path.parent.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f'输出路径不是普通文件：{path}')


def write_configs(cfgdir: Path, cfgs) -> list[Path]:
    # 仅覆盖本次生成的同名文件，保留既有手工配置和备份。
    paths = [cfgdir / c.filename for c in cfgs]
    _check_files(paths)
    cfgdir.mkdir(parents=True, exist_ok=True)
    for path, c in zip(paths, cfgs):
        path.write_text(c.text, encoding='utf-8')
    return paths


def _images(p, root):
    from .startup import compile_startup, pack_startup, SUPPORTED_MODELS, SWITCH_MODELS
    from .topo import server_xml
    from .efz import encode_efz, encode_router
    images = {}
    for d in p.devices:
        if d.model in ('PC', 'STA') or get_spec(d.model).category in ('ap', 'infra'):
            continue
        folder = root / stable_dev_id(p.name, d.name)
        if d.model == 'Server':
            images[folder / 'PC.xml'] = server_xml(p, d)
            continue
        if d.model not in SUPPORTED_MODELS:
            raise ValueError(f'{d.name} 的机型 {d.model} 暂不支持离线预置，请使用普通 build')
        try:
            archive = pack_startup(compile_startup(p, d))
            if d.model == 'Router':
                images[folder / 'flash.efz'] = encode_router(archive)
            elif d.model in SWITCH_MODELS:
                images[folder / 'flash.efz'] = encode_efz(archive)
            else:
                images[folder / 'vrpcfg.zip'] = archive
        except ValueError as exc:
            raise ValueError(f'{d.name} 启动配置失败，{exc}') from exc
    return images


def build(p: Planning, outdir: str | Path, opt: RenderOptions | None = None,
          *, offline: bool = False, strict: bool = False) -> BuildResult:
    issues, _ = check_plan(p)
    if errors(issues) or (strict and issues):
        raise ValueError('\n'.join(map(str, issues if strict else errors(issues))))
    root = Path(outdir)
    if root.is_symlink() or (root.exists() and not root.is_dir()):
        raise ValueError(f'非法工程目录 {root}')
    if offline and (root.is_symlink() or (root.exists() and any(root.iterdir()))):
        raise ValueError('离线预置请指定新目录或空目录')
    if offline and opt and opt.bootmode != 0:
        raise ValueError('离线预置要求 bootmode=0')
    check_outputs(root, [])
    root.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root.parent, prefix='.forge-') as tmp:
        stage = Path(tmp) / 'project'
        result = _render_project(p, stage, opt, offline)
        if not root.exists():
            stage.rename(root)
        else:
            _publish(stage, root, Path(tmp) / 'previous', offline)
        def moved(path):
            return root / path.relative_to(stage)
        return BuildResult(root, moved(result.topo), list(map(moved, result.configs)), result.notes,
                           moved(result.readme), moved(result.xlsx), moved(result.drawio),
                           tuple(map(moved, result.startup_files)))


def _publish(stage, root, previous, offline):
    # 已有目录可能含手工文件。只提交这次生成的文件，提交失败时逆序恢复。
    if offline and any(root.iterdir()):
        raise ValueError('离线预置要求空目录')
    files = [f.relative_to(stage) for f in stage.rglob('*') if f.is_file()]
    check_outputs(root, [root / f for f in files])
    changes, created = [], []
    try:
        for rel in files:
            target = root / rel
            if not target.parent.exists():
                target.parent.mkdir()
                created.append(target.parent)
            backup = None
            if target.exists():
                backup = previous / rel
                backup.parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, backup)
            changes.append((target, backup))
            os.replace(stage / rel, target)
    except BaseException:
        for target, backup in reversed(changes):
            if backup:
                os.replace(backup, target)
            else:
                target.unlink(missing_ok=True)
        for folder in reversed(created):
            folder.rmdir()
        raise


def _render_project(p, root, opt, offline):
    images = _images(p, root) if offline else {}
    topo_path = root / f"{_slug(p.name)}.topo"
    readme = root / "README.md"
    xlsx_path = root / f"{_slug(p.name)}-规划表.xlsx"
    drawio_path = root / f"{_slug(p.name)}-拓扑图.drawio"
    check_outputs(root, [topo_path, readme, xlsx_path, drawio_path])

    cfgs, notes = compile_all(p)
    written = write_configs(root / 'configs', cfgs)
    topo_path = Path(write_topo(p, str(topo_path), opt))
    readme.write_text(_readme(p, cfgs, notes, offline), encoding="utf-8")

    xlsx_mod.write(p, xlsx_path)

    drawio_mod.write(p, drawio_path)
    for path, content in images.items():
        path.parent.mkdir()
        with path.open('xb') as dest:
            dest.write(content)

    return BuildResult(root=root, topo=topo_path, configs=written, notes=notes,
                       readme=readme, xlsx=xlsx_path, drawio=drawio_path, startup_files=tuple(images))


def _slug(name: str) -> str:
    keep = [c if (c.isalnum() or c in "-_") else "_" for c in name]
    return "".join(keep).strip("_") or "topology"


def _readme(p: Planning, cfgs, notes: list[ManualNote], offline=False) -> str:
    lines = [
        f"# {p.name}",
        "",
        f"场景 {p.scenario} ｜ 共 {len(p.devices)} 台设备 ｜ {len(p.vlans)} 个 VLAN",
        "",
        p.description,
        "",
        "## 打开方式",
        "",
        f"1. 用 eNSP 打开 `{_slug(p.name)}.topo`",
        "2. 逐台启动设备",
        ("3. 已预置启动配置，跳过 provision。用 display current-configuration 和 forge accept 核验，configs 下的脚本仅作备用。"
         if offline else f"3. 在工程目录运行 `forge provision {_slug(p.name)}.topo --dry-run`，检查后去掉 `--dry-run` 下发。跨机时加 `--host <Windows-IP>`。"),
        "4. 核对保存结果，回到 eNSP 按 Ctrl+S，交付时保留所有设备子目录。",
        "",
        "## 设备清单",
        "",
        "| 设备 | 机型 | 角色 | 站点 |",
        "|---|---|---|---|",
    ]
    for d in p.devices:
        lines.append(f"| {d.name} | {d.model} | {d.role} | {d.site or '—'} |")

    lines += ["", "## VLAN 规划", "", "| VLAN | 名称 | 用途 | 隔离 |", "|---|---|---|---|"]
    for v in p.vlans:
        lines.append(f"| {v.id} | {v.name} | {v.purpose or v.dept} | {'是' if v.isolated else ''} |")

    lines += ["", "## 站点网段", ""]
    for s in p.sites:
        lines.append(f"### {s.code} — {s.name}")
        lines.append("")
        lines.append("| VLAN | 网段 | 网关 |")
        lines.append("|---|---|---|")
        for vid, cidr in sorted(s.vlans.items(), key=lambda kv: int(kv[0])):
            gw = gateway_label(p, s.code, int(vid))
            lines.append(f"| {vid} | {cidr} | {gw} |")
        lines.append("")

    if notes:
        lines += ["## 终端参数核对", "",
                  "启动后在终端界面核对地址、网关和连通性。", ""]
        for n in notes:
            lines.append(f"### {n.device}（{n.model}）")
            for ln in n.lines:
                lines.append(f"- {ln}")
            lines.append("")

    lines += ["## 配置文件", ""]
    for c in cfgs:
        lines.append(f"- `configs/{c.filename}` — {c.role or c.model}")
    lines.append("")
    return "\n".join(lines)
