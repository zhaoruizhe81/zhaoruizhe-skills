"""Normalize a saved Spark application snapshot. IDs are identifiers, not row numbers."""
from collections import Counter, defaultdict
from graphlib import CycleError, TopologicalSorter

from scripts.content.cluster import derived, record, unique


_IO = ('input', 'output', 'shuffle_read', 'shuffle_write')
_METRICS = dict(gc_time=0, **dict.fromkeys(_IO, 0))
_COUNTS = dict(tasks=0, completed=0, active=0, failed=0)


def _indexed(raw, label, **defaults):
    rows = []
    for i, data in enumerate(raw):
        if not isinstance(data, dict) or 'id' not in data:
            raise ValueError(f'{label}[{i}] requires id')
        rows.append(record(data, f'{label}[{i}]', id=0, **defaults))
    return unique(rows, 'id', label)


def _links(ids, index, label):
    seen = set()
    for key in ids:
        if type(key) is not int or key not in index or key in seen:
            raise ValueError(f'{label} contains an unknown or duplicate ID: {key!r}')
        seen.add(key)
        yield index[key]


def _dag(index, label):
    graph = TopologicalSorter()
    for key, row in index.items():
        list(_links(row['parents'], index, f'{label} {key}.parents'))
        graph.add(key, *row['parents'])
    try:
        graph.prepare()
    except CycleError as exc:
        raise ValueError(f'{label} contains a cycle: {exc.args[1]}') from None


def _status(row, label, allowed):
    if row['status'] not in allowed:
        raise ValueError(f'{label}.status must be one of {", ".join(allowed)}')


def _task_stats(rows):
    states = Counter(t['status'] for t in rows)
    return dict(active=states['RUNNING'], completed=states['SUCCESS'], failed=states['FAILED'],
                **{key: sum(t[key] for t in rows) for key in _METRICS})


def _stage(stage, raw, tasks_by_executor):
    label = f'stage {stage["id"]}'
    rows = list(_indexed(stage['task_rows'], label + '.task_rows', index=0, attempt=0, status='SUCCESS',
                         executor='', host='', locality='', launch_time='', duration=0, **_METRICS).values())
    stage['job_ids'] = []
    if rows:
        attempts = set()
        for i, task in enumerate(rows):
            if 'index' not in stage['task_rows'][i]:
                task['index'] = i
            _status(task, f'task {task["id"]}', ('RUNNING', 'SUCCESS', 'FAILED', 'KILLED'))
            key = task['index'], task['attempt']
            if key in attempts:
                raise ValueError(f'{label} repeats task index and attempt {key}')
            attempts.add(key)
            if task['executor']:
                tasks_by_executor[task['executor']].append(task)
        derived(stage, raw, label, **_task_stats(rows))
        minimum = max(t['index'] for t in rows) + 1
        if 'tasks' not in raw:
            stage['tasks'] = minimum
        if stage['tasks'] < minimum:
            raise ValueError(f'{label} task index exceeds tasks')
        locality = Counter(t['locality'] for t in rows if t['locality'])
        stage['locality'] = ', '.join(f'{key}: {count}' for key, count in locality.items())
    stage['task_rows'] = rows
    if 'status' not in raw:
        stage['status'] = 'ACTIVE' if stage['active'] else (
            'COMPLETE' if stage['completed'] == stage['tasks'] else 'PENDING')
    _status(stage, label, ('ACTIVE', 'COMPLETE', 'PENDING', 'FAILED', 'SKIPPED'))
    if stage['status'] == 'COMPLETE' and 'completed' not in raw and not rows:
        stage['completed'] = stage['tasks']
    if stage['completed'] + stage['active'] > stage['tasks']:
        raise ValueError(f'{label}: completed + active exceeds tasks')
    if stage['status'] == 'COMPLETE' and stage['completed'] != stage['tasks']:
        raise ValueError(f'{label} has unfinished tasks')
    if stage['active'] and stage['status'] != 'ACTIVE':
        raise ValueError(f'{label} has running tasks')


def _jobs(raw, stages):
    jobs = _indexed(raw, 'jobs', name='', submitted='', duration=0, status='', stage_ids=[])
    for job in jobs.values():
        label = f'job {job["id"]}'
        linked = list(_links(job['stage_ids'], stages, label + '.stage_ids'))
        for stage in linked:
            stage['job_ids'].append(job['id'])
        states = Counter(s['status'] for s in linked)
        job['stages_completed'] = states['COMPLETE']
        for key in _COUNTS:
            job[key] = sum(s[key] for s in linked if s['status'] != 'SKIPPED')
        running = states['ACTIVE'] or states['PENDING']
        if not job['status']:
            job['status'] = 'FAILED' if states['FAILED'] else 'RUNNING' if running else 'SUCCEEDED'
        _status(job, label, ('SUCCEEDED', 'RUNNING', 'FAILED'))
        if job['status'] == 'SUCCEEDED' and (running or states['FAILED']):
            raise ValueError(f'{label} succeeded with unfinished or failed stages')
    return jobs


def _executors(raw, by_executor):
    rows = []
    for i, data in enumerate(raw):
        label = f'executors[{i}]'
        row = record(data, label, id='', host='', status='Active', cores=0, added='', duration=0,
                     storage_total=0, storage_used=0, rdd_blocks=0, disk_used=0,
                     **_METRICS, **_COUNTS)
        _status(row, label, ('Active', 'Dead'))
        if row['storage_used'] > row['storage_total']:
            raise ValueError(f'{label}.storage_used exceeds storage_total')
        tasks = by_executor.get(row['id'], [])
        if tasks:
            for task in tasks:
                task['host'] = task['host'] or row['host']
            stats = _task_stats(tasks)
            stats.update(tasks=len(tasks), duration=sum(t['duration'] for t in tasks))
            for key, value in stats.items():
                # Executor counters may include stages outside the supplied snapshot.
                if key not in data:
                    row[key] = value
                elif value > row[key]:
                    raise ValueError(f'{label}.{key} is below its recorded tasks')
        total = row['completed'] + row['active'] + row['failed']
        if 'tasks' not in data:
            row['tasks'] = max(row['tasks'], total)
        if total > row['tasks']:
            raise ValueError(f'{label} task counts exceed tasks')
        rows.append(row)
    known = unique(rows, 'id', 'executors')
    if rows and by_executor.keys() - known.keys():
        raise ValueError('task references an unknown executor')
    return rows


def _queries(raw, jobs):
    queries = _indexed(raw, 'queries', description='', submitted='', duration=0, status='', job_ids=[], plan=[])
    for query in queries.values():
        label = f'query {query["id"]}'
        linked = list(_links(query['job_ids'], jobs, label + '.job_ids'))
        states = {j['status'] for j in linked}
        if not query['status']:
            query['status'] = 'FAILED' if 'FAILED' in states else 'RUNNING' if 'RUNNING' in states else 'COMPLETED'
        _status(query, label, ('COMPLETED', 'RUNNING', 'FAILED'))
        if query['status'] == 'COMPLETED' and 'RUNNING' in states:
            raise ValueError(f'{label} completed with running jobs')
        operators = _indexed(query['plan'], label + '.plan', name='', detail='', parents=[])
        _dag(operators, label + '.plan')
        query['plan'] = list(operators.values())
    return queries


def _select(index, key, label, required=True):
    if key is None:
        if index:
            return next(iter(index.values()))
        if not required:
            return None
    if key not in index:
        raise ValueError(f'--{label}-id requires a {label} ID in the snapshot, got {key}')
    return index[key]


def spark_snapshot(raw, view, job_id=None, stage_id=None, query_id=None):
    data = record(raw, 'spark', app={}, jobs=[], stages=[], executors=[], queries=[], timeline=False, dag=False)
    app = record(data['app'], 'app', name='', id='', version='3.5.7', user='', uptime='',
                 scheduler='FIFO', started='')
    stages = _indexed(data['stages'], 'stages', name='', submitted='', duration=0, attempt=0,
                      status='', parents=[], locality='', task_rows=[], **_COUNTS, **_METRICS)
    _dag(stages, 'stage')
    by_executor = defaultdict(list)
    for row, source in zip(stages.values(), data['stages']):
        _stage(row, source, by_executor)
    jobs = _jobs(data['jobs'], stages)
    executors = _executors(data['executors'], by_executor)
    queries = _queries(data['queries'], jobs)
    return dict(app=app, timeline=data['timeline'], dag=data['dag'], jobs=list(jobs.values()),
                job=_select(jobs, job_id, 'job') if view == 'job' else None,
                stages=list(stages.values()), stage=_select(stages, stage_id, 'stage') if view == 'stage' else None,
                executors=executors, queries=list(queries.values()),
                query=_select(queries, query_id, 'query', False) if view == 'sql' else None)
