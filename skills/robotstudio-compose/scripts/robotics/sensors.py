"""Timestamped external samples and measured pose switches. Each decision sees one input image."""

from planning import require

from .behaviors import exact, real, value
from .limits import within


class Bank:
    def __init__(self, assembly, plan):
        self.specs = plan.get('inputs', {})
        self.assembly = assembly
        self.last = {
            k: (-1, 0.0, spec['initial']) for k, spec in self.specs.items() if 'initial' in spec
        }
        self.read_at = None

    def expired(self, at, image=None):
        for key, (_, stamp, _) in (self.last if image is None else image).items():
            if at - stamp > self.specs[key]['max_age'] + 1e-9:
                return f'{key} 输入超时，最后采样 {stamp}s'
        return None

    def read(self, tick, row, packet):
        from .controller import difference

        now = row['t']
        observed = now if self.read_at is None else self.read_at
        samples = [] if packet is None else packet
        require(
            isinstance(samples, list) and len(samples) <= len(self.last),
            '每路外部输入每周期至多采样一次',
        )
        seen = set()
        image = self.last.copy()
        for event in samples:
            exact(event, 'signal seq t value', '传感器采样')
            k, seq, reading = event['signal'], event['seq'], event['value']
            require(
                isinstance(k, str) and k in self.last and k not in seen, f'未知、内部或重复的输入 {k}'
            )
            seen.add(k)
            stamp = real(event['t'], '采样时间', 0, 3600)
            old_seq, old_t, _ = self.last[k]
            require(type(seq) is int and seq > old_seq and stamp >= old_t, f'{k} 重复或乱序采样')
            require(stamp <= observed + 1e-9, f'{k} 输入时间超前')
            if self.specs[k]['source'] == 'digital':
                value('bool', reading)
            else:
                real(reading, k)
            image[k] = seq, stamp, reading
        failure = self.expired(observed, image)
        if failure:
            raise ValueError(failure)
        bits, detail = {}, {}
        for k, s in self.specs.items():
            source = s['source']
            seq, stamp = tick, now
            if k in self.last:
                seq, stamp, raw = image[k]
                state = raw if source == 'digital' else raw >= s['threshold']
            elif source == 'joint':
                raw = row['q'][self.assembly.names.index(s['joint'])]
                state = within(raw, s['value'], s['tolerance'])
            else:
                raw = row['tools'][s['tool']]
                state = difference(raw, s['target']) <= s['tolerance']
            bits[k] = bool(state)
            detail[k] = dict(source=source, seq=seq, t=stamp, value=raw, high=bits[k])
        self.last = image
        return bits, detail
