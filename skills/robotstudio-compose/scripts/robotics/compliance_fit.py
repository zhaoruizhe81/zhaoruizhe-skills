"""Fit a coupled Kelvin–Voigt foundation and sliding law to two pinned test series."""

import math

import numpy as np
from planning import require

from .assembly import _fields
from .coupled import _json
from .project import encode, sha
from .rigid_model import _friction, _scalar
from .workcell import _dependency


def _series(root, ref, name, files, dependencies):
    _fields(ref, name, 'path sha256')
    key = ref['path']
    require(isinstance(key, str) and key not in dependencies, '标定数据需各自独立的相对路径')
    blob = _dependency(root, key).read_bytes()
    require(sha(blob) == ref['sha256'], f'{name} 标定原始字节指纹不符')
    dependencies[key] = sha(blob)
    files[name + '.json'] = blob
    data = _json(blob)
    _fields(data, name, 'series kind note coupon normal sliding')
    require(data['kind'] in ('synthetic', 'measured'), '标定来源须声明 synthetic 或 measured')
    for field in ('series', 'note'):
        text = data[field]
        require(isinstance(text, str) and text.strip() == text and text, f'{name}.{field} 需要来源说明')
    coupon = data['coupon']
    _fields(coupon, 'coupon', 'width_m height_m thickness_m gap_m mass_kg')
    for key, value in coupon.items():
        _scalar(value, key, 1e-6, 1)
    require(coupon['gap_m'] < min(coupon['width_m'], coupon['height_m']), '单元间隙过大')
    for key, minimum in [('normal', 6), ('sliding', 3)]:
        rows = data[key]
        require(isinstance(rows, list) and minimum <= len(rows) <= 2000,
                f'{name}.{key} 需要 {minimum} 至 2000 个样点')
    x, y = [], []
    for row in data['normal']:
        _fields(row, 'normal', 'compression_m speed_m_s neighbor_delta_m force_N')
        depth = _scalar(row['compression_m'], 'compression_m', 0, coupon['thickness_m'] * 0.5)
        speed = _scalar(row['speed_m_s'], 'speed_m_s', -100, 100)
        delta = _scalar(row['neighbor_delta_m'], 'neighbor_delta_m', -2, 2)
        require(4 * (depth - coupon['thickness_m'] * 0.5) <= delta <= 4 * depth,
                '相邻单元差量超出四邻域压缩范围')
        x.append([depth, speed, delta])
        y.append(_scalar(row['force_N'], 'force_N'))
    loads, shear = [], []
    for row in data['sliding']:
        _fields(row, 'sliding', 'normal_N shear_N')
        loads.append(_scalar(row['normal_N'], 'normal_N', 1e-9))
        shear.append(_scalar(row['shear_N'], 'shear_N', 1e-12, 10 * loads[-1]))
    require(len(set(map(tuple, x))) == len(x) and len(set(loads)) == len(loads), '标定工况重复')
    inputs = np.array(x)
    require(min(inputs[:, 0]) == 0 and all(min(col) < 0 < max(col) for col in inputs[:, 1:].T),
            '标定需包含零压缩、加载和卸载及双向邻接差量')
    scale = np.max(abs(inputs), axis=0)
    require(min(scale) > 1e-9, '标定激励不足')
    singular = np.linalg.svd(inputs / scale, compute_uv=False)
    require(singular[-1] > 1e-4 * singular[0], '标定工况相关，参数不可辨识')
    return data, inputs, np.array(y), np.array(loads), np.array(shear)


def _residual(actual, estimate, tolerance):
    error = estimate - actual
    worst = int(np.argmax(abs(error)))
    peak = abs(float(error[worst]))
    return dict(ok=peak <= tolerance, samples=len(actual), worst_index=worst, peak_N=peak,
                rmse_N=math.sqrt(float(error @ error) / len(actual)), predicted_N=estimate.tolist(),
                residual_N=error.tolist())


def calibrate(root, spec, files, dependencies):
    _fields(spec, 'calibration', 'train holdout max_error_N')
    train = _series(root, spec['train'], 'train', files, dependencies)
    holdout = _series(root, spec['holdout'], 'holdout', files, dependencies)
    source, x, force, loads, shear = train
    other = holdout[0]
    require(source['series'] != other['series'] and source['kind'] == other['kind']
            and source['coupon'] == other['coupon'], '留出试验须来自同类来源、同规格单元及不同批次')
    require(set(map(tuple, x)).isdisjoint(map(tuple, holdout[1]))
            and set(loads).isdisjoint(holdout[3]), '留出工况与拟合工况重叠')
    tolerance = _scalar(spec['max_error_N'], 'max_error_N', 1e-12, 0.1 * min(max(force), max(shear)))

    # 按列缩放，留出数据既不决定缩放与系数，也不决定适用区间。
    scale = np.max(abs(x), axis=0)
    coef = np.linalg.lstsq(x / scale, force, rcond=1e-12)[0] / scale
    k, damping, coupling = map(float, coef)
    require(all(math.isfinite(v) and 0 < v <= 1e9 for v in coef), '拟合刚度、阻尼、邻接刚度须为正')
    mu = _friction(float((loads @ shear) / (loads @ loads)), 'calibration')
    require(mu > 0, '标定滑动摩擦须为正')
    params = dict(stiffness_N_m=k, damping_Ns_m=damping, coupling_N_m=coupling, friction=mu)
    domain = dict(compression_m=float(scale[0]), speed_m_s=float(scale[1]),
                  neighbor_delta_m=float(scale[2]), normal_N=float(max(loads)))
    fit = dict(kind=source['kind'], coupon=source['coupon'], parameters=params, domain=domain,
               max_error_N=tolerance)
    for key, (data, inputs, forces, normal, tangential) in [('train', train), ('holdout', holdout)]:
        require((abs(inputs) <= scale).all() and max(normal) <= domain['normal_N'], '留出工况超出标定范围')
        require((np.max(abs(inputs), axis=0) * coef > tolerance).all() and max(normal) * mu > tolerance,
                f'{key} 中有参数的最大响应不超过容差，无法独立验证')
        a = _residual(forces, inputs @ coef, tolerance)
        b = _residual(tangential, normal * mu, tolerance)
        fit[key] = dict(ok=a['ok'] and b['ok'], series=data['series'], normal=a, sliding=b)
    fit['ok'] = fit['train']['ok'] and fit['holdout']['ok']
    files['fit.json'] = encode(fit)
    return fit
