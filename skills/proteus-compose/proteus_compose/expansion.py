"""需要本地引擎的清单展开逻辑。静态检查和离线快照读取不导入本模块。"""

from __future__ import annotations

from . import circuit_kit as kit
from .pipeline import ensure_bundled_core
from .profiles import canonical_pin
from .stm32 import is_arm, power_script

ensure_bundled_core()
from core.layout import _bboxes_overlap, _device_outer_bbox, _find_non_overlapping_pos, auto_layout
from core.schematic import Schematic


class _SourcedSchematic(Schematic):
    """在 kit 和显式器件共用的入口记录来源，包括每个自动生成的终端。"""

    def __init__(self, name):
        super().__init__(name)
        self.origin = "/"
        self.origins = {}

    def add(self, ref, device, *args, **kwargs):
        inst = super().add(ref, device, *args, **kwargs)
        self.origins[ref] = self.origin
        return inst


class ModuleSchematic(_SourcedSchematic):
    """保留 v1 模块接线与后续手工追加接线的原有诊断。"""

    def connect(self, *endpoints, net_name=None):
        pins = [self._parse_endpoint(ep) for ep in endpoints]
        supplies = {self.components[p.ref].device for p in pins}
        if {"GROUND", "POWER"} <= supplies:
            raise ValueError(f"电源与地短接 {endpoints}")
        if len(set(map(str, pins))) != len(pins):
            raise ValueError(f"重复端点 {endpoints}")
        for net in self.nets:
            shared = [str(p) for p in pins if p in net.pins]
            if shared or net.name == net_name:
                raise ValueError(f"与已有网络 {net.name} 冲突 {shared}")
        return super().connect(*pins, net_name=net_name)


class ManifestSchematic(_SourcedSchematic):
    """v2 既要保留显式网络名称，又要定位每次端点占用的来源。"""

    def __init__(self, manifest):
        super().__init__(manifest["name"])
        self._pin_sources = {}
        self._net_sources = {}
        self._profile = {"mcu": dict(manifest["mcu"])} if "mcu" in manifest else {}
        self.arm = is_arm(manifest)
        if self.arm:
            self.vcc_rail = manifest.get('vccRail', '5V')
            self.power_script = power_script(self.vcc_rail)
            # One visible name per physical rail. Mixing VDD and VCC terminals
            # on VCC/VDD causes a multiple-power-names warning in ISIS 8.17.
            self.power_labels = {'3V3': 'VCC' if self.vcc_rail == '3V3' else 'VDD', '5V': '+5V'}
        self._fixed = {c["ref"] for c in manifest.get("components", []) if "at" in c}

    def add(self, ref, device, *args, **kwargs):
        explicit = self.origin.startswith("/components/")
        if ref in self.origins:
            path = self.origin + "/ref" if explicit else self.origin
            raise ValueError(f"{path} 位号 {ref} 与 {self.origins[ref]} 重复")
        try:
            return super().add(ref, device, *args, **kwargs)
        except (KeyError, ValueError) as exc:
            path = self.origin + "/device" if explicit else self.origin
            raise ValueError(f"{path} ({ref}, {device}): {exc}") from exc

    def add_component(self, spec):
        # DSN 属性以大写存储，激励源也按大写 FREQ 读取。
        props = {k.upper(): v for k, v in spec.get("properties", {}).items()}
        if "value" in spec:
            if "VALUE" in props:
                raise ValueError(f"{self.origin}/value 与 properties.VALUE 重复")
            props["VALUE"] = spec["value"]
        ref = spec["ref"]
        inst = self.add(ref, spec["device"], at=spec.get("at"), part=spec.get("part", "A"),
                        rotation=spec.get("rotation", 0), properties=props, layer_hint=spec.get("layerHint"))
        if len(inst.part) != 1 or not 0 <= ord(inst.part) - ord("A") < inst.footprint.elements:
            raise ValueError(f"{self.origin}/part {ref} 没有单元 {inst.part}")
        if inst.rotation not in (0, 90, 180, 270):
            raise ValueError(f"{self.origin}/rotation {ref} 无效旋转角度 {inst.rotation}")

    def _resolve(self, ep):
        if self._profile and isinstance(ep, str):
            ref, _, pin = canonical_pin(self._profile, ep).partition(".")
            if ref == self._profile["mcu"]["ref"] and pin.startswith("P") and "." in pin and "/" not in pin:
                if self.arm:
                    from .profiles import profile_for
                    port, bit = pin.split('.')
                    number = profile_for(self._profile)['ports'][port]['pins'][int(bit)]
                    if number is None:
                        raise ValueError(f'{ep} 未引出')
                    ep = f'{ref}.{number}'
                else:
                    ep = kit.ep(self.components[ref], pin)
        resolved = self._parse_endpoint(ep)
        inst = self.components[resolved.ref]
        if inst.footprint.get_pin(resolved.pin, part=inst.part).hidden:
            raise ValueError(f"隐藏引脚 {resolved} 不可显式接线")
        # get_pin 在所选单元未命中时还会回退到默认单元的脚号。
        number = inst.footprint.subpart_pins.get(inst.part, {}).get(resolved.pin)
        query = str(ep).partition(".")[2]
        if number and query.isdigit() and query not in (resolved.pin, str(number)):
            raise ValueError(f"{inst.ref}:{inst.part} 的 {resolved.pin} 对应脚号 {number}")
        return resolved

    def connect(self, *endpoints, net_name=None, paths=None):
        # 先解析为库中的 PinRef，再按物理端点判重。整张网通过后才交给 core。
        pins = {}
        supplies = set()
        for i, ep in enumerate(endpoints):
            path = paths[i] if paths else self.origin
            try:
                pin = self._resolve(ep)
            except (KeyError, ValueError) as exc:
                raise ValueError(f"{path} ({ep}): {exc}") from exc
            previous = pins.get(pin) or self._pin_sources.get(pin)
            if previous:
                raise ValueError(f"{path} 与 {previous} 重复占用端点 {pin}")
            pins[pin] = path
            supplies.add(self.components[pin.ref].device)
            if {"GROUND", "POWER"} <= supplies:
                raise ValueError(f"{path} 电源与地短接 {endpoints}")
        if len(pins) < 2:
            raise ValueError(f"{self.origin} 至少需要两个端点")
        key = net_name.upper() if net_name else None
        if key in self._net_sources:
            raise ValueError(f"{self.origin}/name 与 {self._net_sources[key]} 网络 {net_name} 重名")
        if not net_name:
            while f"N${self._auto_net_seq + 1:03d}" in self._net_sources:
                self._auto_net_seq += 1
        net = super().connect(*pins, net_name=net_name)
        self._pin_sources.update(pins)
        self._net_sources[key or net.name] = self.origin
        return net

    def _terminal(self, supply):
        power = supply != 'GND'
        ref = kit._next_term_ref(self, "PWR" if power else "GND")
        props = {}
        if power and self.arm:
            rail = self.vcc_rail if supply == 'VCC' else supply
            props['LABEL'] = self.power_labels[rail]
        self.add(ref, "POWER" if power else "GROUND", properties=props)
        return ref

    def rail(self, net):
        if net.is_ground:
            return 'GND'
        if not net.is_power:
            return None
        if not self.arm:
            return 'VCC'
        labels = {self.components[p.ref].properties['LABEL'] for p in net.pins
                  if self.components[p.ref].device == 'POWER'}
        if len(labels) != 1:
            raise ValueError(f'{net.name} 电源轨冲突')
        for rail, label in self.power_labels.items():
            if labels == {label}:
                return rail
        raise ValueError(f'{net.name} 电源端子与绑定不符 {labels}')

    def add_connections(self, manifest):
        for i, spec in enumerate(manifest.get("nets", [])):
            self.origin = path = f"/nets/{i}"
            pins, name = spec, None
            if isinstance(spec, dict):
                pins, name = spec["pins"], spec["name"]
                path += "/pins"
            endpoints = list(pins)
            paths = [f"{path}/{j}" for j in range(len(pins))]
            supply = None
            for j, ep in enumerate(pins):
                if ep in ("VCC", "GND", "3V3", "5V"):
                    if ep in ('3V3', '5V') and not self.arm:
                        raise ValueError(f'{paths[j]} 显式多电压仅支持 STM32 清单')
                    if supply:
                        reason = "电源与地短接" if ep != supply else "重复电源端点"
                        raise ValueError(f"{paths[j]} {reason} {ep}")
                    supply = ep
                    endpoints[j] = self._terminal(ep)
                    name = name or f"{ep}_{endpoints[j]}"
            self.connect(*endpoints, net_name=name, paths=paths)

        for group, rail in (("power_pins", "VCC"), ("ground_pins", "GND")):
            for i, ep in enumerate(manifest.get(group, [])):
                self.origin = f"/{group}/{i}"
                ref = self._terminal(rail)
                self.connect(ref, ep, net_name=f"{rail}_{ref}")

    def _position_source(self, ref):
        path = self.origins[ref]
        return f"{path}/at" if ref in self._fixed else path

    def check_positions(self):
        placed = []
        for ref, inst in self.components.items():
            if inst.pos is None:
                continue
            box = _device_outer_bbox(inst, inst.pos)
            for other, previous in placed:
                if _bboxes_overlap(box, previous, margin=0):
                    raise ValueError(f"{self._position_source(ref)} {ref} 与 "
                                     f"{self._position_source(other)} {other} 碰撞")
            placed.append((ref, box))

    def layout_and_route(self):
        self._place_components()
        return super().layout_and_route()

    def _place_components(self):
        # core.layout 第 4A 步会跳过固定器件，却仍从同一坐标开始摆放逻辑列。
        # 仅修正自动位置，终端留给最后一轮按修正后的引脚坐标就近贴合。
        parts = {r: c for r, c in self.components.items() if c.footprint.kind != "terminal"}
        movable = [c for c in parts.values() if c.pos is None]
        if not movable:
            return
        fixed = [(r, _device_outer_bbox(c, c.pos)) for r, c in self.components.items() if c.pos is not None]
        if not fixed and not any(c.rotation for c in movable):
            return
        signals = [n for n in self.nets if not n.is_power and not n.is_ground]
        auto_layout(parts, signals)
        for inst in movable:
            inst.pos = _find_non_overlapping_pos(inst, inst.pos, fixed)
            fixed.append((inst.ref, _device_outer_bbox(inst, inst.pos)))
        self.check_positions()
