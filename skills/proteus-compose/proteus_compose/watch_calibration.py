"""Proteus 8.17 debugger version and menu checks for acquisition and replay."""
from .evidence_io import EvidenceMissing


def calibrated(pds):
    if (pds['version'] != [8, 17, 37159, 0] or pds['sha256'] !=
            '0c867df27ff9f472290ae7a0441650ce2b3608988e5f05884241e89b824e561e'):
        raise EvidenceMissing('该 PDS 版本或文件摘要未校准')


def menu_item(menu, path, cmd):
    matches = [r for r in menu if r['path'] == path or r['command'] == cmd]
    if (len(matches) != 1 or matches[0]['path'] != path or matches[0]['command'] != cmd
            or matches[0]['flags'] & 11):
        raise EvidenceMissing(f'调试菜单缺少唯一可用项 {path}')
    return matches[0]


def panes(dual):
    for i in range(2 if dual else 1):
        for offset, title in ((0, '3. Registers'), (3, '6. RAM at 0x20000000')):
            yield ['调试', f'{3+i}. CM3', f'{title} - U{i+1}'], 644+38*i+offset
