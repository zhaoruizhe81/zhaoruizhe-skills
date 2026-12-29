"""文件身份按实际字节计算，允许整包搬迁。"""

import hashlib
from pathlib import Path


def digest_stream(stream):
    digest = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        digest.update(chunk)
    return digest.hexdigest()


def digest_file(path):
    with path.open('rb') as stream:
        return digest_stream(stream)


def fingerprint(path):
    if not path.is_file():
        raise ValueError(f'缺少验收输入 {path}')
    return {'size': path.stat().st_size, 'sha256': digest_file(path)}


def spec_files(spec_path, spec):
    paths = {'spec': spec_path}
    for i, table in enumerate(spec.get('tables', [])):
        if isinstance(table.get('csv'), str) and table['csv']:
            paths[f'csv:{i}:{table.get("name", "")}'] = Path(table['csv'])
    return paths


def input_files(pbix, config, observations, spec_path, spec):
    paths = {'pbix': pbix, 'checks': config}
    if observations is not None:
        paths['observations'] = observations
    if spec_path is not None:
        paths.update(spec_files(spec_path, spec))
    return paths


def snapshot(paths):
    return {key: fingerprint(path) for key, path in paths.items()}
