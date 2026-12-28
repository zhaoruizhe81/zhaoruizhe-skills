"""Independent RobotStudio readback of a patched, flat static station."""
import json
import math
from pathlib import PureWindowsPath
import shutil
import uuid

from compile_plan import ROOT, digest
from evidence import started_at
from planning import load, require
from repair import patch
from station import inspect


def _parts(report):
    require(not report['backups'] and len(report['stations']) == 1, '需单座静态站，无控制器备份')
    st = report['stations'][0]
    for key in ('dependencies','controllers','attachments','tasks','wires','code','assets','unknown'):
        require(not st[key], '静态复开不支持 '+key)
    roots = [item for item in st['objects'] if item['type'] == 'AssemblyRoot']
    require(len(roots) == 1, '缺少唯一的根装配')
    parts = {}
    for obj in st['objects']:
        if obj is roots[0]:
            continue
        require(obj['parent'] == roots[0]['id'] and obj['type'] in ('Part','ComponentInstance')
                and not obj['model'], '只支持顶层本地独立零件 @'+obj['id'])
        require(obj['name'] and obj['name'] not in parts, '静态复开需非空且唯一的零件名')
        parts[obj['name']] = obj
    require(parts, '没有静态零件')
    return st['path'], parts


def _audit(folder, binding, station, parts):
    stage, launch, result = (load(folder/name) for name in ('probe.json','launch.json','result.json'))
    require(all(stage[k] == v for k,v in binding.items()), '来源、变更单或候选包指纹不符')
    require(str(uuid.UUID(stage['run'])) == stage['run'] == result['run'] == launch['run'], '运行标识不符')
    require(result['ok'] is True and launch['mode'] == result['mode'] == 'reopened', '独立解包未完成')
    require(type(launch['pid']) is int and launch['pid'] > 0 and launch['pid'] == result['pid'] and
            launch['started'] and launch['started'] == result['started'], '启动会话不符')
    require(result['sha256'] == binding['package'] == launch['candidateHash'], '实际解包指纹不符')
    package = PureWindowsPath(result['package'])
    started_at(launch['started'])
    require(package.is_absolute() and '..' not in package.parts and package.name == 'candidate.rspag' and
            PureWindowsPath(result['stationPath']) == package.parent/'Reopened'/station, '活动站与解包目标不匹配')
    log=(folder/'build.log').read_text(encoding='utf-8-sig').splitlines()
    require(log==['Add-in loaded: reopened',
                  'Empty station checked, run={run} pid={pid} started={started}'.format(**launch),
                  f"Unpacking {package} sha256={binding['package']}",
                  f"Recorded reopened station={result['stationPath']} parts={len(parts)} sha256={binding['package']}"],
            '独立启动或解包记录不符')
    actual = {obj['name']:obj['world'] for obj in result['objects']}
    require(len(actual) == len(result['objects']) and actual.keys() == parts.keys(), '实测零件重名、缺失或多余')
    observations = []
    for name, obj in parts.items():
        world = actual[name]
        require(len(world) == 4 and all(len(row) == 4 and all(type(v) in (int,float) and math.isfinite(v)
                for v in row) for row in world), '实测矩阵格式错误 '+name)
        error = max(abs(world[i][j]-obj['world'][i][j]) for i in range(4) for j in range(4))
        require(error <= 1e-6, f"@{obj['id']} {name} 原生世界矩阵不符，最大偏差 {error:g}")
        observations.append(dict(id=obj['id'], name=name, world=world, max_error=error))
    return dict(run=stage['run'], pid=launch['pid'], objects=observations, trace=digest(folder/'result.json'))


def probe(source, changes, candidate, out=None, evidence=None):
    require(source.suffix.lower() == candidate.suffix.lower() == '.rspag', '静态复开需两个 .rspag')
    require((out is None) != (evidence is None), '选择生成或复判')
    binding = dict(source=digest(source), changes=digest(changes), package=digest(candidate))
    try:
        # Reconstruct the exact permitted XML edits, including the unchanged members.
        check = patch(source, changes, audit=candidate)
        require(check['ok'], '、'.join(check['blockers']))
        station, parts = _parts(inspect(candidate))
        require(digest(source) == binding['source'] and digest(changes) == binding['changes'] and
                digest(candidate) == binding['package'], '核对期间输入发生变化')
        if evidence is not None:
            measured = _audit(evidence, binding, station, parts)
            return dict(ok=True, status='verified', **binding, readback=check['readback'], **measured)
        out.mkdir(parents=True, exist_ok=False)
        for name in ('StaticProbe.cs','StaticProbe.rsaddin','run.ps1'):
            shutil.copyfile(ROOT/'scripts/static608'/name, out/name)
        shutil.copyfile(candidate, out/'candidate.rspag')
        require(digest(out/'candidate.rspag') == binding['package'], '复制期间候选包变化')
        binding['run'] = str(uuid.uuid4())
        (out/'probe.json').write_text(json.dumps(binding), encoding='ascii')
        return dict(ok=True, status='staged', directory=str(out), **binding, pending=['RobotStudio 独立复开'])
    except (ValueError,KeyError,TypeError,IndexError) as exc:
        return dict(ok=False, status='blocked', reason=str(exc), **binding)
