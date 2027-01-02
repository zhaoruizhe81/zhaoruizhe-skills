"""8051 常用电路接线器。"""

from .profiles import V1_DEVICE, V1_SYSTEM


def pin_name(inst, prefix):
    """精确名优先，低有效别名或前缀必须唯一，保留库中的完整引脚名。"""
    def normalize(name):
        return name.upper().lstrip('/~').replace('$', '')

    names = [p.name for p in inst.footprint.visible_pins()]
    want = prefix.upper()
    key = normalize(want)
    matches = [name for name in names if name.upper() == want]
    if not matches:
        matches = [name for name in names if normalize(name) == key]
    if not matches:
        matches = [name for name in names if normalize(name).startswith(key)]
    ref = getattr(inst, 'ref', '?')
    if not matches:
        raise KeyError(f"器件 {ref} 没有以 {prefix!r} 开头的引脚；可用引脚：{names}")
    if len(matches) > 1:
        raise ValueError(f"器件 {ref} 引脚 {prefix!r} 有歧义，候选：{matches}")
    return matches[0]


def ep(inst_or_ref, prefix=None):
    """拼端点字符串。"""
    if isinstance(inst_or_ref, str):
        return f'{inst_or_ref}.{prefix}'
    return f'{inst_or_ref.ref}.{pin_name(inst_or_ref, prefix)}'


def portpin(port, idx):
    return "%s.%d" % (port.rstrip("."), idx)


def _next_term_ref(sch, kind):
    # 计数随图释放，避免重用对象地址时沿用旧位号。
    d = vars(sch).setdefault('_kit_term_counter', {})
    d[kind] = d.get(kind, 0) + 1
    while f"{kind}{d[kind]}" in sch.components:
        d[kind] += 1
    return "%s%d" % (kind, d[kind])


def add_minimal_system(sch, ref="U1", device=V1_DEVICE, at=(0, 0),
                       clock="12000000", program=None,
                       xtal_refs=("Y1", "C1", "C2"), xtal_value="12MHz",
                       cap_value="22pF", extra_properties=None):
    """MCU + 晶振 + 两只 22pF + RST 接地 + EA 接 VCC。"""
    props = {"CLOCK": clock}
    if program:
        props["PROGRAM"] = program
    if extra_properties:
        props.update(extra_properties)

    u1 = sch.add(ref, device, at=at, properties=props)

    y1, c1, c2 = xtal_refs
    sch.add(y1, "CRYSTAL", at=(-22, 0), properties={"VALUE": xtal_value, "FREQ": xtal_value})
    for cap, y in ((c1, 5), (c2, -5)):
        sch.add(cap, "CAP", at=(-32, y), properties={"VALUE": cap_value})

    for idx, (pin, cap) in enumerate(zip(V1_SYSTEM['crystalPins'], (c1, c2)), 1):
        sch.connect(ep(u1, pin), f'{y1}.{idx}', f'{cap}.1')
    sch.tie_ground("%s.2" % c1, "%s.2" % c2, ref=_next_term_ref(sch, "GND"))
    for rail, tie, kind in (('GND', sch.tie_ground, 'GND'), ('VCC', sch.tie_power, 'PWR')):
        for pin, supply in V1_SYSTEM['supply'].items():
            if supply == rail and pin not in V1_SYSTEM['hiddenPowerPins']:
                tie(ep(u1, pin), ref=_next_term_ref(sch, kind))
    return u1


def _tie(sch, vcc_pins, gnd_pins):
    for p in vcc_pins:
        sch.tie_power(p, ref=_next_term_ref(sch, "PWR"))
    for p in gnd_pins:
        sch.tie_ground(p, ref=_next_term_ref(sch, "GND"))


def add_keys(sch, u1, port="P1", start=0, count=4,
             ref_prefix="K", ref_start=1,
             pullup_value="10k", pullup_prefix="R", pullup_start=9,
             at=(-40, 20), dx=8, dy=10, active_low=True):
    """一组独立按键，每个配一只上拉/下拉电阻。"""
    keys, key_pins, pull_pins = [], [], []
    for i in range(count):
        k_ref = f'{ref_prefix}{ref_start + i}'
        r_ref = f'{pullup_prefix}{pullup_start + i}'
        x = at[0] + i * dx
        sch.add(k_ref, "BUTTON", at=(x, at[1]))
        sch.add(r_ref, "RES", at=(x, at[1] + dy), properties={"VALUE": pullup_value})
        sch.connect(f'{k_ref}.1', ep(u1, portpin(port, start + i)), f'{r_ref}.1')
        key_pins.append(f'{k_ref}.2')
        pull_pins.append(f'{r_ref}.2')
        keys.append(k_ref)

    # 逐脚挂终端，避免总线挤占布线通道。
    vcc, gnd = (pull_pins, key_pins) if active_low else (key_pins, pull_pins)
    _tie(sch, vcc, gnd)
    return keys


def add_led_bar(sch, u1, port="P3", start=0, count=8,
                led_prefix="LED", led_start=1,
                res_prefix="R", res_start=1, res_value="220",
                at=(50, 0), dy=-6, dx=12, active_low=True):
    """一排 LED，每只串一只限流电阻接 IO。"""
    vcc_pins, gnd_pins = [], []
    for i in range(count):
        led_ref = "%s%d" % (led_prefix, led_start + i)
        r_ref = "%s%d" % (res_prefix, res_start + i)
        sch.add(led_ref, "LED-GREEN", at=(at[0], at[1] + i * dy))
        sch.add(r_ref, "RES", at=(at[0] + dx, at[1] + i * dy), properties={"VALUE": res_value})
        io = ep(u1, portpin(port, start + i))
        if active_low:
            # 阳极经电阻到 VCC，阴极接 IO，IO 拉低点亮
            sch.connect("%s.A" % led_ref, "%s.1" % r_ref)
            sch.connect("%s.K" % led_ref, io)
            vcc_pins.append("%s.2" % r_ref)
        else:
            # IO 经电阻到阳极，阴极接地，IO 拉高点亮
            sch.connect("%s.1" % r_ref, io)
            sch.connect("%s.2" % r_ref, "%s.A" % led_ref)
            gnd_pins.append("%s.K" % led_ref)
    _tie(sch, vcc_pins, gnd_pins)
