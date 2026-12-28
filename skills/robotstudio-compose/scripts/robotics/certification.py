"""Attribute positive edges and negative checks to the same expanded module call."""

from itertools import count


def instrument(program):
    # The two arms of a conditional may call the same export with the same arguments.
    # Number sites before execution so a changed branch cannot impersonate a missed call.
    numbers = count(1)

    def visit(steps, parent=None):
        stack, result = [], []
        for original in steps:
            # repeat can reference the same source dict more than once. Copy per occurrence.
            step = original.copy()
            if step['op'] == 'enter':
                stack.append(next(numbers))
            elif step['op'] == 'leave':
                step['site'] = stack.pop()
                step['parent'] = stack[-1] if stack else parent
            elif step['op'] == 'set':
                step['site'] = next(numbers)
            elif step['op'] == 'if':
                for branch in ('then', 'else'):
                    step[branch] = visit(step[branch], stack[-1] if stack else parent)
            result.append(step)
        return result

    return {task: visit(steps) for task, steps in program.items()}


def writes(trace):
    for e in trace['events']:
        if e['op'] == 'set' and e['action']['value']:
            yield e, e['action']['signal'], e['action']['site']


def effects(trace):
    """A call owns edges produced in its own task, including its nested calls."""
    signals = [frame['signals'] for frame in trace['frames']]
    by_task = {}
    for event, channel, site in writes(trace):
        start, end = event['start'], event['end']
        if not signals[start][channel] and signals[end][channel]:
            by_task.setdefault(event['task'], []).append((start, channel, site))

    rows = []
    for call in trace['calls']:
        channels = {}
        for tick, channel, site in by_task.get(call['task'], ()):
            if call['start'] <= tick < call['end']:
                channels.setdefault(channel, []).append(site)
        observed = {c['signal'] for c in call['checks'] if 'signal' in c} - channels.keys()
        rows.append(
            dict(
                module=call['name'],
                task=call['task'],
                site=call['site'],
                parent=call['parent'],
                start=call['start'],
                end=call['end'],
                outputs=channels,
                observed=sorted(observed),
                detected=[],
            )
        )
    return rows


def attribute(rows, channel, trace, verdict):
    attempted = {site for _, signal, site in writes(trace) if signal == channel}
    failures = {
        check['site']
        for check in verdict['checks']
        if 'site' in check and not check['ok'] and check['check'].get('signal') == channel
    }
    detected = set()
    for row in rows:
        sites = row['outputs'].get(channel)
        if sites and set(sites) <= attempted and row['site'] in failures:
            row['detected'].append(channel)
            detected.add(row['module'])
    return sorted(detected)
