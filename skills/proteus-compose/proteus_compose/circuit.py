"""把经过静态校验的清单展开为未布线的原理图和位号来源表。"""

from __future__ import annotations

from typing import TYPE_CHECKING
from .profiles import V1_DEVICE, profile_for

if TYPE_CHECKING:
    from core.schematic import Schematic


def _modules(manifest: dict) -> dict[str, tuple[str, dict]]:
    version = manifest["schemaVersion"]
    mcu = manifest.get("mcu")
    if version == 1:
        if not mcu or mcu["ref"] != "U1" or mcu["device"] != V1_DEVICE or mcu["minimalSystem"] is not True:
            raise ValueError(f"/mcu 仅支持位号 U1、型号 {V1_DEVICE} 且 minimalSystem 为 true")
    elif version != 2:
        raise ValueError("/schemaVersion 仅支持版本 1 或 2")
    elif mcu:
        profile_for(manifest)
        if mcu["minimalSystem"] is not True:
            raise ValueError("/mcu/minimalSystem 必须为 true")

    modules = {}
    for index, module in enumerate(manifest.get("modules", [])):
        path = f"/modules/{index}"
        kind = module["type"]
        if kind not in ("keys", "led_bar"):
            raise ValueError(f"{path}/type 不支持 {kind!r}")
        if kind in modules:
            raise ValueError(f"{path}/type 与 {modules[kind][0]}/type 重复声明 {kind}")
        if not module["id"]:
            raise ValueError(f"{path}/id 不能为空")
        if not mcu:
            raise ValueError(f"{path}/target 缺少 /mcu")
        if module["target"] != mcu["ref"]:
            raise ValueError(f"{path}/target 必须为 {mcu['ref']}")
        if module["active"] not in ("low", "high"):
            raise ValueError(f"{path}/active 必须为 low 或 high")
        modules[kind] = (path, module)
    if version == 1 and not modules:
        raise ValueError("/modules 至少需要一组 keys 或 led_bar")
    return modules


def _ohms(value: int) -> str:
    return f"{value // 1000}k" if value % 1000 == 0 else str(value)


def _add_system(sch, manifest, modules):
    from . import circuit_kit as kit

    mcu = manifest["mcu"]
    hz = mcu["clockHz"]
    crystal = f"{hz // 1_000_000}MHz" if hz % 1_000_000 == 0 else f"{hz}Hz"
    firmware = mcu["firmware"] if manifest["schemaVersion"] == 1 else mcu.get("firmware", "")
    program = firmware.replace("\\", "/").rsplit("/", 1)[-1]
    sch.origin = "/mcu"
    from .stm32 import add_system, is_arm
    if is_arm(manifest):
        add_system(sch, mcu, program)
        return
    try:
        controller = kit.add_minimal_system(
            sch, ref=mcu["ref"], device=mcu["device"], clock=str(hz),
            program=program, xtal_value=crystal,
        )
    except (KeyError, ValueError) as exc:
        if manifest["schemaVersion"] == 1:
            raise
        raise ValueError(f"/mcu: {exc}") from exc

    # 固定展开顺序，确保终端编号稳定。灯组预留 R1–R8，按键始终从 R9 起。
    for kind in ("keys", "led_bar"):
        if kind not in modules:
            continue
        path, module = modules[kind]
        sch.origin = path
        options = dict(
            port=module["port"], start=module["start"], count=module["count"],
            active_low=module["active"] == "low",
        )
        try:
            if kind == "keys":
                kit.add_keys(
                    sch, controller, pullup_start=9, pullup_value=_ohms(module["pullOhm"]),
                    at=(-34, 14), dy=7, **options,
                )
            else:
                kit.add_led_bar(
                    sch, controller, res_start=1, res_value=_ohms(module["resistanceOhm"]),
                    at=(33, 10), dx=11, **options,
                )
        except (KeyError, ValueError) as exc:
            raise ValueError(f"{path} ({module['id']}): {exc}") from exc


def build_circuit(manifest: dict) -> tuple[Schematic, dict[str, str]]:
    """由调用方检查清单结构、IO 占用和固件文件，布局留给生成阶段。"""
    modules = _modules(manifest)
    from .expansion import ManifestSchematic, ModuleSchematic

    layout = manifest.get("layout", {})
    if manifest["schemaVersion"] == 1:
        sch = ModuleSchematic(manifest["name"])
        sch.stub_len_grids = layout.get("stubLengthGrids", sch.stub_len_grids)
        _add_system(sch, manifest, modules)
        return sch, dict(sch.origins)

    sch = ManifestSchematic(manifest)
    sch.stub_len_grids = layout.get("stubLengthGrids", sch.stub_len_grids)
    # 先占用显式位号，kit 分配 PWR/GND 终端时会自动跳过它们。
    for i, spec in enumerate(manifest.get("components", [])):
        sch.origin = f"/components/{i}"
        sch.add_component(spec)
    if "mcu" in manifest:
        _add_system(sch, manifest, modules)
    sch.add_connections(manifest)
    sch.check_positions()
    sch.origin = "/"
    return sch, sch.origins
