"""Replay a v4 controller with calibrated, dynamically coupled gripper pads."""

from pathlib import Path

from planning import require

from . import coupled
from .assembly import _fields
from .compliance_fit import calibrate
from .compliance_model import Fixture
from .project import encode


class Experiment(coupled.Experiment):
    def __init__(self, plan):
        self.source = plan.read_bytes()
        raw = coupled._json(self.source)
        _fields(raw, '柔性夹持试验', 'version experiment calibration pads grip')
        require(type(raw['version']) is int and raw['version'] == 1, '柔性夹持试验需要 version=1')
        files, dependencies = {}, {}
        self.fit = calibrate(plan.parent, raw['calibration'], files, dependencies)
        self.fixture = Fixture(raw['pads'], raw['grip'], self.fit)
        super().__init__(raw['experiment'], plan.parent, compliance=self.fixture)
        require(not self.dependencies.keys() & dependencies.keys(), '标定文件与机构依赖重名')
        self.dependencies.update(dependencies)
        self.files.update(files)
        self.files['layout.json'] = encode(dict(cells=self.fixture.cells, edges=self.fixture.edges))

    def execute(self, write):
        require(self.files['source.json'] == self.source, '准备期间柔性试验规划变化')
        summary = dict(kind=self.fit['kind'], parameters=self.fit['parameters'], ok=self.fit['ok'],
                       train=self.fit['train']['ok'], holdout=self.fit['holdout']['ok'])
        if not self.fit['ok']:
            stage = 'train' if not summary['train'] else 'holdout'
            return dict(ok=False, status='failed', calibration=summary, steps=0, duration=0,
                        first_unmet=dict(code='calibration', reason='曲线残差超限，未开始积分', stage=stage))
        result = super().execute(write)
        grip = self.fixture.summary()
        if self.state['failure']:
            grip['ok'] = False
        if result['ok'] and not grip['ok']:
            result.update(ok=False, status='failed', first_unmet=dict(code='hold', reason='提升保持时间不足',
                          actual=grip['hold_s'], minimum=grip['min_hold_s']))
        result.update(calibration=summary, compliance=grip)
        return result


def run(plan: Path, out: Path) -> dict:
    return coupled._process(plan, out, False, prepared=Experiment(Path(plan)))


def audit(plan: Path, directory: Path) -> dict:
    return coupled._process(plan, directory, True, prepared=Experiment(Path(plan)))
