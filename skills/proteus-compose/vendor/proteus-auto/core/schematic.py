# -*- coding: utf-8 -*-
"""声明式原理图构建 API (Schematic)。

用户只需声明器件与引脚连接关系（可选是否指定坐标），即可自动完成：
1. 从本机 Proteus `.LIB` 动态提取精确引脚与包围盒；
2. Sugiyama 信号流自动分层布局；
3. 二维半格 A* 自动避障正交布线与形式化连通校验；
4. 离线几何预览图渲染；
5. 生成真机 Proteus `.pdsprj`、导出并 100% 集合比对 `.SDF` 网表、运行仿真与导出 300 DPI PNG。
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from core.autorouter import DEFAULT_STUB_LENGTH_GRIDS, GridAutorouter
from core.layout import auto_layout
from core.lib_scanner import DEFAULT_PACKAGES, ProteusLibScanner
from core.models import ComponentInstance, Net, PinRef, Point2D, RoutingResult


class Schematic:
    """Proteus 原理图声明式构建器。"""

    def __init__(
        self,
        name: str,
        scanner: Optional[ProteusLibScanner] = None,
    ) -> None:
        self.name = name
        self.scanner = scanner or ProteusLibScanner()
        self.components: Dict[str, ComponentInstance] = {}
        self.nets: List[Net] = []
        self._net_index: Dict[str, Net] = {}
        self.routing: Optional[RoutingResult] = None
        self.stub_len_grids = DEFAULT_STUB_LENGTH_GRIDS
        self._auto_net_seq = 0
        self._auto_pwr_seq = 0
        self._auto_gnd_seq = 0

    def add(
        self,
        ref: str,
        device: str,
        at: Optional[Point2D] = None,
        part: str = "A",
        rotation: int = 0,
        properties: Optional[Dict[str, str]] = None,
        layer_hint: Optional[int] = None,
    ) -> ComponentInstance:
        """向原理图添加一个器件、激励源或电源/地终端。"""
        if ref in self.components:
            raise ValueError(f"位号 '{ref}' 已存在")
        props = dict(properties or {})
        if device.strip().upper() in DEFAULT_PACKAGES:
            # 与 DSN 属性合并使用相同的键名规则，避免按默认封装接线却写入另一封装。
            keys = [key for key in props if key.strip().upper() == "PACKAGE"]
            if len(keys) > 1:
                raise ValueError(f"{ref} 重复指定 PACKAGE")
            if keys:
                package = props.pop(keys[0])
                if not isinstance(package, str) or not package.strip():
                    raise ValueError(f"{ref} PACKAGE 须为非空封装名")
                props["PACKAGE"] = package.strip().upper()
            fp = self.scanner.scan_device(device, package=props.get("PACKAGE"))
        else:
            fp = self.scanner.scan_device(device)
        inst = ComponentInstance(
            ref=ref,
            device=fp.name,
            footprint=fp,
            part=part.upper(),
            pos=(float(at[0]), float(at[1])) if at is not None else None,
            rotation=rotation,
            properties=props,
            layer_hint=layer_hint,
        )
        self.components[ref] = inst
        return inst

    def _parse_endpoint(self, ep: str | PinRef) -> PinRef:
        if isinstance(ep, PinRef):
            ref, pin = ep.ref, ep.pin
        else:
            s = str(ep).strip()
            if "." in s:
                ref, pin = s.split(".", 1)
            else:
                # 针对单引脚终端或激励源（如 PWR1 / GND1 / CLK1 / S1）自动取其唯一可见引脚
                ref = s
                if ref not in self.components:
                    raise KeyError(f"未找到位号 '{ref}'")
                vis = self.components[ref].footprint.visible_pins()
                if len(vis) != 1:
                    raise ValueError(f"多引脚器件 '{ref}' 必须使用 'REF.PIN' 语法指定引脚")
                pin = vis[0].name

        if ref not in self.components:
            raise KeyError(f"连接端点引用了未添加的位号: '{ref}'")
        inst = self.components[ref]
        # 校验并规范化为库中的标准引脚名
        pin_obj = inst.footprint.get_pin(pin, part=inst.part)
        if pin_obj.hidden:
            raise ValueError(f"隐藏引脚 {ref}.{pin_obj.name} 不可显式接线")
        return PinRef(ref=ref, pin=pin_obj.name)

    def connect(
        self,
        *endpoints: str | PinRef,
        net_name: Optional[str] = None,
    ) -> Net:
        """将若干引脚连接至同一电气网络；若其中已有引脚属于某网络则自动合并。"""
        if len(endpoints) < 2:
            raise ValueError("connect() 至少需要 2 个引脚端点")
        parsed = [self._parse_endpoint(ep) for ep in endpoints]
        if len(set(parsed)) < 2:
            raise ValueError("connect() 至少需要 2 个不同的引脚端点")

        # 检查是否与已有网络重名或共用引脚
        existing_nets: List[Net] = []
        if net_name and net_name in self._net_index:
            existing_nets.append(self._net_index[net_name])
        for pref in parsed:
            for n in self.nets:
                if pref in n.pins and n not in existing_nets:
                    existing_nets.append(n)

        if existing_nets:
            target = existing_nets[0]
            if net_name and target.name.startswith("N$"):
                old = target.name
                target.name = net_name
                self._net_index.pop(old, None)
                self._net_index[net_name] = target
            for other in existing_nets[1:]:
                for p in other.pins:
                    if p not in target.pins:
                        target.pins.append(p)
                self.nets.remove(other)
                self._net_index.pop(other.name, None)
        else:
            if not net_name:
                self._auto_net_seq += 1
                net_name = f"N${self._auto_net_seq:03d}"
            target = Net(name=net_name)
            self.nets.append(target)
            self._net_index[net_name] = target

        for p in parsed:
            if p not in target.pins:
                target.pins.append(p)

        # 标记电源/地属性
        for p in target.pins:
            dev = self.components[p.ref].device.upper()
            if dev == "POWER":
                target.is_power = True
            elif dev == "GROUND":
                target.is_ground = True

        return target

    def tie_power(self, *endpoints: str | PinRef, ref: Optional[str] = None) -> Net:
        """创建一个就近 POWER (+5V) 终端并将指定引脚组接入该电源端。"""
        self._auto_pwr_seq += 1
        tref = ref or f"PWR{self._auto_pwr_seq}"
        self.add(tref, "POWER")
        return self.connect(tref, *endpoints, net_name=f"VCC_{tref}")

    def tie_ground(self, *endpoints: str | PinRef, ref: Optional[str] = None) -> Net:
        """创建一个就近 GROUND (GND) 终端并将指定引脚组接入该接地端。"""
        self._auto_gnd_seq += 1
        tref = ref or f"GND{self._auto_gnd_seq}"
        self.add(tref, "GROUND")
        return self.connect(tref, *endpoints, net_name=f"GND_{tref}")

    def layout_and_route(self) -> RoutingResult:
        """执行自动布局与二维网格 A* 自动避障布线。"""
        auto_layout(self.components, self.nets)
        router = GridAutorouter(self.components, self.nets, stub_len_grids=self.stub_len_grids)
        self.routing = router.route_all()
        return self.routing

    def render_preview(self, out_path: str | Path) -> Path:
        """输出离线布局与布线几何预览 PNG。"""
        from core.preview import render_preview_png

        if self.routing is None:
            self.layout_and_route()
        assert self.routing is not None
        return render_preview_png(self.name, self.components, self.routing, out_path)

    def build_and_verify(
        self,
        out_dir: str | Path,
        tag: str,
        sim_seconds: float = 2.2,
    ):
        """在新路径生成工程。ERC 缺证或非零时停止，保留本轮证据供复核。"""
        from core.driver import ProteusDriver

        driver = ProteusDriver()
        return driver.build_and_verify(self, out_dir=out_dir, tag=tag, sim_seconds=sim_seconds)

    def expected_net_pin_sets(self, include_hidden_power: bool = True) -> List[Set[Tuple[str, str]]]:
        """导出期望的电气连通集合（用于与 Proteus 原生 SDF 网表做 100% 集合相等比对）。

        说明：
        - 所有连接到 POWER 终端的引脚与所有带隐藏 VCC 的芯片电源脚共同归入同一 VCC 等价类；
        - 所有连接到 GROUND 终端的引脚与所有带隐藏 GND 的芯片地脚共同归入同一 GND 等价类；
        - 普通信号网络保留其实际芯片/激励源/负载引脚集合（格式为 (位号, 规范引脚名或号)）。
        """
        vcc_set: Set[Tuple[str, str]] = set()
        gnd_set: Set[Tuple[str, str]] = set()
        signal_sets: List[Set[Tuple[str, str]]] = []

        # 收集每个非终端、非激励源组件的物理引脚规范键
        def canonical_sdf_pin(ref: str, pin_name: str) -> Optional[Tuple[str, str]]:
            inst = self.components[ref]
            if inst.footprint.kind == "terminal":
                return None
            # 对普通器件和激励源，返回 (ref, pin_name)
            return (ref.upper(), pin_name.upper())

        for net in self.nets:
            members: Set[Tuple[str, str]] = set()
            for p in net.pins:
                cp = canonical_sdf_pin(p.ref, p.pin)
                if cp is not None:
                    members.add(cp)
            if net.is_power:
                vcc_set.update(members)
            elif net.is_ground:
                gnd_set.update(members)
            elif len(members) >= 2:
                signal_sets.append(members)

        if include_hidden_power:
            for ref, inst in self.components.items():
                for hp_name in inst.footprint.hidden_power_pins:
                    up = hp_name.upper()
                    if up in ("VCC", "VDD", "+5V"):
                        vcc_set.add((ref.upper(), up))
                    elif up in ("GND", "VSS", "0V"):
                        gnd_set.add((ref.upper(), up))

        out: List[Set[Tuple[str, str]]] = []
        if len(vcc_set) >= 2:
            out.append(vcc_set)
        if len(gnd_set) >= 2:
            out.append(gnd_set)
        out.extend(signal_sets)
        return out
