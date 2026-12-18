"""在独立进程实际加载 Qt 插件和 Orange 注册表。"""
from importlib.metadata import version
import json
import platform
import sys


def probe():
    from gate_ows import load_registry
    from AnyQt.QtCore import qVersion
    from AnyQt.QtGui import QImage
    from AnyQt import USED_API
    from Orange.widgets.evaluate.owtestandscore import OWTestAndScore

    app, registry, compatible = load_registry()
    types = {key.split('.')[-1]: widget for key, widget in registry.items()
             if key == widget.qualified_name}
    required = set('''OWCSVFileImport OWSelectAttributes OWTable OWTreeLearner OWRandomForest
        OWSVM OWKNNLearner OWNaiveBayes OWLinearRegression OWTestAndScore OWConfusionMatrix
        OWROCAnalysis OWTreeGraph OWScatterPlot OWDistributions OWBoxPlot OWImpute OWPreprocess
        OWRank OWKMeans OWPCA'''.split())
    if missing := required - types.keys():
        raise RuntimeError(f'注册表缺少 {sorted(missing)}')
    output = next(c for c in types['OWCSVFileImport'].outputs if c.id == 'data')
    sink = next(c for c in types['OWTestAndScore'].inputs if c.id == 'train_data')
    if not compatible(output, sink) or list(OWTestAndScore.NFolds) != [2, 3, 5, 10, 20]:
        raise RuntimeError('当前 Orange 通道或折数接口不兼容')
    image = QImage(2, 2, QImage.Format_ARGB32)
    if app.platformName() != 'offscreen' or image.isNull():
        raise RuntimeError('Qt 离屏绘图初始化失败')
    packages = ['Orange3', 'orange-canvas-core', 'orange-widget-base', 'AnyQt', USED_API,
                'PyYAML', 'numpy', 'pandas', 'scikit-learn', 'scipy']
    return dict(python=platform.python_version(), executable=sys.executable,
                qt=qVersion(), platform=app.platformName(), widgets=len(types),
                versions={name: version(name) for name in packages})


if __name__ == '__main__':
    try:
        print(json.dumps(probe()))
    except Exception as exc:
        sys.exit(f'{type(exc).__name__}: {exc}')
