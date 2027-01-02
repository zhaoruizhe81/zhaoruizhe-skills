"""按 MCU 档案检查静态供电、启动和时钟。"""

from .erc_loads import quantity
from .profiles import POWER, STM32, canonical_pin, profile_for, system_for

DATASHEET = STM32['io5V']['source']
NON_FT = set(STM32['io5V']['nonFT'])
HZ = {"": 1, "Hz": 1, "kHz": 1000, "MHz": 1e6}
PF = {"pF": 1, "nF": 1000, "uF": 1e6}
DECOUPLING_PF = {f'SYSC{i}': int(quantity(v, PF)) for i, v in enumerate(STM32['decoupling'], 1)}
HSE_PARTS = ("SYSY", "SYSCX1", "SYSCX2")
FIVE_VOLT = set(POWER['fiveVoltRails'])


def _supplies(c, pins, system):
    limits = system['io5V']
    if c.manifest.get('vccRail') == POWER['sharedRail']:
        for pin, label in POWER['sharedProperties'].items():
            target = c.prop(c.mcu['ref'], pin)
            c.test('STM32.VDD_BINDING', target == label, [pins.get(pin)],
                   f'隐藏 {pin} 脚与可见 {label} 端子命名不一致', f'设置主控属性 {pin}={label}。',
                   origin='/vccRail', actual=target)
    for name, expected in system['supply'].items():
        ep = pins.get(name)
        if ep:
            c.system_pins[ep] = "supply"
        c.test("MCU.POWER", c.supply(ep) == expected, [ep], f"{c.mcu['ref']}.{name} 未接 {expected}",
               "核对隐藏供电映射和显式电源接线。", origin="/mcu", pin=name, expected=expected,
               actual=c.supply(ep), actualV=c.voltage.get(c.on.get(ep)))

    for name, ep in pins.items():
        if 'gpioPrefix' in limits:
            # A pin's analog/alternate mode cannot be deduced from the net alone.
            forbidden = name in limits['forbidden']
            if not forbidden and not name.startswith(limits['gpioPrefix']) and name not in limits['modeDependent']:
                continue
            key = c.on[ep]
            if c.supply(ep) in FIVE_VOLT or FIVE_VOLT.intersection(c.pulls(key).values()):
                c.test('STM32.IO_5V', False if forbidden else None, [ep],
                       f'{ep} 的 5 V 路径需核对模式与耐压', '检查引脚模式、上拉和电平转换。',
                       origin='/mcu', pin=name, supply=c.supply(ep), model=c.mcu['device'])
            continue
        if name not in limits['nonFT']:
            continue
        net = c.on[ep]
        rail = c.supply(ep)
        terminals = [p for p, supply in c.terminals[net].items() if supply in FIVE_VOLT]
        ok = rail not in FIVE_VOLT and not terminals and c.voltage.get(net) != 5.0
        pulls = c.pulls(net) if ok and not rail else {}
        if FIVE_VOLT.intersection(pulls.values()):
            # 分压或多路偏置需要另外核算引脚电位。
            ok = None if set(pulls.values()) - FIVE_VOLT else False
        c.test("STM32.IO_5V", ok, [ep] + terminals + [p for r in pulls for p in c.pair(r)],
               f"{ep} 非 5 V 耐压脚，存在 5 V 供电路径", "改接 3V3 或核对电平转换与分压。",
               origin="/mcu", pin=name, supply=rail, pulls=pulls, source=limits['source'])


def _branch(c, rule, ref, device, terminal, rail, value):
    """检查无极性元件的两端。起点可以是专用信号脚或去耦电容的 3V3 电源。"""
    ends = c.ends(ref)
    supplies = [c.rail.get(node) for node in ends]
    if terminal == POWER['sharedRail']:
        path = set(supplies) == {terminal, rail}
    else:
        node = c.on.get(terminal)
        path = node is not None and not c.rail[node] and node in ends and rail in supplies
    resistor = device == "RES"
    actual = c.ohms(ref) if resistor else quantity(c.prop(ref, "VALUE"), PF)
    unit = "Ω" if resistor else "pF"
    ok = path and c.device(ref) == device and (None if actual is None else actual == value)
    target = terminal or "缺失的主控引脚"
    c.test(rule, ok, [terminal] + c.pair(ref), f"{ref} 接线或参数不符合最小系统",
           f"核对 {target} 与 {rail} 之间的 {ref}（{value} {unit}）。", origin="/mcu/minimalSystem",
           component=ref, terminal=terminal, expectedRail=rail, actualRails=supplies,
           expected=value, actual=actual, unit=unit)


def _dedicated(c, rule, ep, role, *refs):
    if not ep:
        return
    c.system_pins[ep] = role
    if c.supply(ep):
        return  # 直接接电源已由对应的支路检查报告。
    allowed = {p for ref in refs for p in c.pair(ref)}
    extra = sorted(set(c.nets[c.on[ep]]) - allowed - {ep})
    if extra:
        c.test(rule, False, [ep] + extra, f"{ep} 专用网络与其他端点短接",
               "分开启动、复位、晶振和外部信号网络。", origin="/mcu/minimalSystem", extra=extra)


def _bias(c, pins, system):
    bias = system['biasKOhm'] * 1000
    for name, ref in zip(system['bootPins'], ('SYSB', 'SYSB1'), strict=True):
        ep = pins.get(name)
        _dedicated(c, "STM32.BOOT", ep, "boot", ref)
        _branch(c, "STM32.BOOT", ref, "RES", ep, "GND", bias)
    reset = pins.get(system['resetPin'])
    _dedicated(c, "STM32.RESET", reset, "reset", "SYSR", "SYSC")
    _branch(c, "STM32.RESET", "SYSR", "RES", reset, POWER['sharedRail'], bias)
    _branch(c, "STM32.RESET", "SYSC", "CAP", reset, "GND", system['resetCapNF'] * 1000)
    for i, value in enumerate(system['decoupling'], 1):
        _branch(c, "STM32.DECOUPLING", f'SYSC{i}', "CAP", POWER['sharedRail'], "GND", quantity(value, PF))
    for i, (pin, value) in enumerate(system['regulatorCaps'].items(), 1):
        name, ep = f'SYSV{i}', pins.get(pin)
        _dedicated(c, 'STM32.VCAP', ep, 'regulator', name)
        _branch(c, 'STM32.VCAP', name, 'CAP', ep, 'GND', quantity(value, PF))


def _clock(c, pins, profile, system):
    ref = c.mcu["ref"]
    source = c.mcu.get("clockSource", "HSI")
    hz = c.mcu.get("clockHz")
    expected = profile["clockSources"].get(source)
    board = profile.get("onboard")
    external = source == "HSE" and not board
    osc = quantity(c.prop(ref, "OSC"), HZ)
    scale = c.prop(ref, "CLOCK_SCALE")
    # OSC 描述外部晶振，即使板卡从 HSI 启动也要核对板载频率。
    osc_hz = board["oscillatorsHz"]["HSE"] if board else (expected if external else 0)
    pads = [pins.get(pin) for pin in system['hsePins']]
    anchor = [pins.get(pin) for pin in POWER['sharedProperties']] if board else pads
    ok = expected is not None and hz == expected and osc == osc_hz and scale == system['clockScale']
    c.test("STM32.CLOCK", ok, anchor, "时钟源、输入频率或 Proteus 模型属性不符",
           "核对 clockSource、clockHz、OSC 和 CLOCK_SCALE。系统时钟由固件的 RCC 配置决定。",
           origin="/mcu/clockHz", source=source, expectedHz=expected, clockHz=hz,
           expectedOscHz=osc_hz, oscHz=osc, clockScale=scale)

    if not external:
        generated = set(HSE_PARTS)
        if board:
            generated.update(("SYSB", "SYSB1", "SYSR", "SYSC", *DECOUPLING_PF))
        extra = generated.intersection(c.parts)
        for ep in filter(None, pads):
            members = c.nets[c.on[ep]]
            if members == [ep] and not c.supply(ep):
                c.system_pins[ep] = "unusedClock"
            for member in members:
                part = member.split(".", 1)[0]
                if c.device(part) == "CRYSTAL":
                    extra.add(part)
        c.test("STM32.ONBOARD" if board else "STM32.CRYSTAL", not extra,
               [p for r in extra for p in c.pair(r)], "重复生成板载最小系统" if board else "HSI 方案多接外部晶振支路",
               "移除额外的系统器件。", origin="/mcu", components=sorted(extra))
        return

    nodes = [c.on.get(ep) for ep in pads]
    valid = (c.device("SYSY") == "CRYSTAL" and None not in nodes and len(set(nodes)) == 2
             and not any(c.rail[n] for n in nodes) and set(c.ends("SYSY")) == set(nodes))
    labels = ' 和 '.join(pin.replace('.', '') for pin in system['hsePins'])
    c.test("STM32.CRYSTAL", valid, pads + c.pair("SYSY"), "HSE 晶振未跨接两个独立的振荡器网络",
           f"核对 SYSY 两端分别接 {labels}。", origin="/mcu/clockSource", crystal="SYSY")
    if c.device("SYSY") == "CRYSTAL":
        frequencies = {k: quantity(c.prop("SYSY", k), HZ) for k in ("FREQ", "VALUE")
                       if c.prop("SYSY", k) is not None}
        c.test("STM32.CLOCK", set(frequencies.values()) == {expected}, pads + c.pair("SYSY"),
               "SYSY 晶振频率缺失或与 HSE 不符", "核对 SYSY 的 FREQ 和 VALUE。",
               origin="/mcu/clockHz", expectedHz=expected, actualHz=frequencies)
    for ep, cap in zip(pads, HSE_PARTS[1:]):
        _dedicated(c, "STM32.CRYSTAL", ep, "hse", "SYSY", cap)
        _branch(c, "STM32.CAP_PATH", cap, "CAP", ep, "GND", system['hseCapPF'])


def check_stm32(c):
    ref = c.mcu.get("ref")
    try:
        profile = profile_for(c.manifest)
    except ValueError as exc:
        c.test("MCU.MODEL", None, [], str(exc), "核对 STM32 型号和配置。", origin="/mcu/profile", ref=ref)
        return
    if c.device(ref) != profile["device"]:
        c.test("MCU.MODEL", False, [], "主控位号缺失或与清单型号不符", "核对 MCU 位号与型号。",
               origin="/mcu", ref=ref, expected=profile["device"], actual=c.device(ref))
        return
    pins = {}
    for label in c.parts[ref]["pins"]:
        ep = f"{ref}.{label}"
        name = canonical_pin(c.manifest, ep).split(".", 1)[1]
        pins[name] = ep
    system = system_for(profile)
    _supplies(c, pins, system)
    _clock(c, pins, profile, system)
    if "onboard" in profile:
        ep = pins.get(system['resetPin'])
        if ep:
            c.system_pins[ep] = "boardReset"
            c.test("STM32.RESET", c.nets[c.on[ep]] == [ep] and not c.supply(ep), [ep],
                   f"{system['boardName']} 板载复位脚被外部网络占用", f"保留板载 {system['resetPin']} 接线。", origin="/mcu")
        return
    _bias(c, pins, system)
    for name in system['swdPins']:
        ep = pins.get(name)
        members = c.nets[c.on[ep]] if ep else []
        if ep:
            c.system_pins[ep] = "swd"
        c.test("STM32.SWD", members == [ep] and not c.supply(ep), members, f"{ref}.{name} 调试口缺失或被占用",
               system['swdHint'], origin="/mcu", pin=name)
