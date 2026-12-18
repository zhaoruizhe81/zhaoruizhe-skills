"""将有序 VRP 配置段序列化成 tools/zip_probe.py 验证过的无版本头格式。"""

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from ..spec.model import DeviceSpec, Planning, SpecError
from .config import Section, compile_sections

ROUTER_MODELS = frozenset({'AR201', 'AR1220', 'AR2220', 'AR2240', 'AR3260', 'Router'})
SWITCH_MODELS = frozenset({'S3700', 'S5700'})
SUPPORTED_MODELS = ROUTER_MODELS | SWITCH_MODELS | {'AC6005'}


def pack_startup(cfg: bytes) -> bytes:
    """固定条目时间，重复构建同一配置时 ZIP 内容稳定。"""
    out = BytesIO()
    with ZipFile(out, 'w') as archive:
        archive.writestr(ZipInfo('vrpcfg.cfg'), cfg, compress_type=ZIP_DEFLATED)
    return out.getvalue()


def _render(section: Section, lines: list[str], indent: str = '') -> None:
    if section.header:
        lines.append(indent + section.header)
    for cmd in section.commands:
        if isinstance(cmd, Section):
            _render(cmd, lines, indent + ' ')
        else:
            lines.append(indent + ' ' + cmd)


def compile_startup(p: Planning, d: DeviceSpec) -> bytes:
    """输入应先通过规划校验。交换机 ZIP 还需封装进 EFZ 或手动导入。"""
    if d.model not in SUPPORTED_MODELS:
        raise SpecError(f'{d.name} 启动配置不支持机型 {d.model}')
    if d.terminal or (d.wlan and d.model != 'AC6005'):
        raise SpecError(f'{d.name} 启动配置不支持 WLAN 或 terminal')
    if d.model in ROUTER_MODELS and (d.svis or d.vlans):
        raise SpecError(f'{d.name} {d.model} 仅支持 dot1q 子接口，未支持 VLAN/Vlanif')
    if d.model not in ROUTER_MODELS and (d.subinterfaces or d.nat):
        raise SpecError(f'{d.name} {d.model} 不支持 dot1q 子接口或 NAT')
    if d.model == 'AC6005' and d.telnet:
        raise SpecError(f'{d.name} AC6005 不支持标准 Telnet 密码命令')
    if d.wlan:
        src = d.wlan.capwap_source_vlan or d.wlan.vlan
        if not any(s.vlan == src for s in d.svis):
            raise SpecError(f'{d.name} 缺少 CAPWAP 源接口 Vlanif{src}')
        if d.wlan.auth_mode != 'no-auth':
            raise SpecError(f'{d.name} 暂不支持 AP 认证模式 {d.wlan.auth_mode}')

    lines = ['#']
    for section in compile_sections(p, d, online=False):
        _render(section, lines)
        lines.append('#')
    lines.append('return')
    return ('\r\n'.join(lines) + '\r\n').encode('utf-8')
