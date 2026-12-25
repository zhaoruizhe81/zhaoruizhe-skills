"""M1 自产工程的只读验收。固件内容由发布流程另行校验。"""

from collections import Counter
from pathlib import Path
from zipfile import ZipFile


class IncompleteReadback(RuntimeError):
    """根图未完整解析，证据不足。"""


def check_project(path: Path, sch) -> dict:
    """用本轮器件库重新解析成品，与已规范化的 Schematic 对照。"""
    from core.project_inspector import IncompleteInspection, ProteusProjectInspector

    inspector = ProteusProjectInspector(scanner=sch.scanner)
    try:
        report = inspector.inspect_pdsprj(path, expected_schematic=sch, strict=True)
    except IncompleteInspection as exc:
        raise IncompleteReadback(str(exc)) from exc

    expected = {ref: c for ref, c in sch.components.items() if c.footprint.kind != "terminal"}
    actual = {c.ref: c for c in report.components if c.kind != "terminal"}
    errors = []
    if getattr(sch, 'power_script', None):
        with ZipFile(path) as project:
            script = 'SCRIPTS/PWRRAILS.DAT'
            if (project.namelist().count(script) != 1 or project.read(script) != sch.power_script
                    or b'PWRRAILS.DAT' not in project.read('PROJECT.XML')):
                errors.append('PWRRAILS.DAT 供电电压或隐藏脚绑定不符')
        expected_power = {str(p): sch.rail(n) for n in sch.nets if n.is_power
                          for p in n.pins if p.ref in expected}
        rails = {f'POWER ({label})': rail for rail, label in sch.power_labels.items()}
        actual_power = {ep: rails.get(n['type'], n['type'])
                        for n in report.reconstructed_nets if n['type'].startswith('POWER')
                        for ep in n['pins'] if ep.split('.', 1)[0] in actual}
        if expected_power != actual_power:
            errors.append(f'供电端点不符 {sorted(set(expected_power.items()) ^ set(actual_power.items()))}')
    for ref, count in Counter(c.ref for c in report.components).items():
        if count > 1:
            errors.append(f"重复位号 {ref}")
    for ref in sorted(expected.keys() - actual.keys()):
        errors.append(f"缺少器件 {ref} ({expected[ref].device})")
    for ref in sorted(actual.keys() - expected.keys()):
        errors.append(f"多余器件 {ref} ({actual[ref].device})")

    property_count = 0
    for ref in sorted(expected.keys() & actual.keys()):
        want, got = expected[ref], actual[ref]
        if (want.device, want.part) != (got.device, got.part):
            errors.append(f"{ref} 型号预期 {want.device}:{want.part}，实际 {got.device}:{got.part}")
            continue
        numbers = want.footprint.subpart_pins.get(want.part, {})
        expected_pins = [(p.name, numbers.get(p.name, p.number or '')) for p in want.footprint.visible_pins()]
        if [(p.pin_name, p.pin_number) for p in got.pins] != expected_pins:
            raise IncompleteReadback(f"{ref} 可见引脚未完整回读")
        # 库默认属性与显式覆盖合并存储，按清单声明的键核对。
        properties = {k.strip().upper(): v for k, v in want.properties.items()}
        if want.device == 'DCLOCK':
            properties.setdefault('FREQ', '1Hz')
        for key, value in properties.items():
            observed = got.properties.get(key)
            if observed != str(value).strip():
                errors.append(f"{ref}.{key} 预期 {value!r}，实际 {observed!r}")
            property_count += 1

    # 终端的原始位号未写入 DSN。同类终端全局等电位，按类型计数、按接入引脚比对。
    terminals = Counter(c.device for c in report.components if c.kind == "terminal")
    wanted = Counter(c.device for c in sch.components.values() if c.footprint.kind == "terminal")
    if terminals != wanted:
        errors.append(f"终端数量预期 {dict(wanted)}，实际 {dict(terminals)}")
    for issue in report.issues:
        if issue.code.startswith("TOPOLOGY_") or issue.code == "POWER_GROUND_SHORT":
            errors.append(issue.title)
    for net in report.reconstructed_nets:
        if len(net["pins"]) < 2 or not any(pin.split(".", 1)[0] in actual for pin in net["pins"]):
            errors.append(f"无有效连接的网络 {net['pins']}")
    if errors:
        raise ValueError("工程回读不符：" + "；".join(errors))

    return {
        "component_count": len(actual),
        "terminal_count": sum(terminals.values()),
        "property_count": property_count,
        "wire_count": len(report.wires),
        "junction_count": len(report.junctions),
        "signal_net_count": sum(n["type"] == "SIGNAL" for n in report.reconstructed_nets),
        "power_pin_count": sum(len(n["pins"]) for n in report.reconstructed_nets
                               if n["type"].startswith("POWER")) - terminals["POWER"],
        "ground_pin_count": sum(len(n["pins"]) for n in report.reconstructed_nets
                                if n["type"].startswith("GROUND")) - terminals["GROUND"],
    }
