"""Aggregate HDFS disk volumes and YARN application states from local JSON only."""
from scripts.content.cluster import derived, record, unique


_STORAGE = dict(capacity=0, used=0, non_dfs=0, blocks=0)
_REPORT = ('last_heartbeat', 'heartbeat_response', 'report_size', 'max_report_size')
_STATES = ('In service', 'Dead', 'Decommissioned', 'Decommission in progress', 'In maintenance')


def _storage(row, label):
    row['remaining'] = row['capacity'] - row['used'] - row['non_dfs']
    if row['remaining'] < 0:
        raise ValueError(f'{label}: used + non_dfs exceeds capacity')
    row['percent'] = 100 * row['used'] / row['capacity'] if row['capacity'] else 0


def _port(number, label):
    if not 1 <= number <= 65535:
        raise ValueError(f'{label} must be a port in 1..65535')


def _node(raw, label, cluster):
    node = record(raw, label, host='', ip='', http_port=9864, transfer_port=9866,
                  version=cluster['version'], started='', state='In service', rack='/default-rack',
                  last_contact=0, last_block_report='', cache_capacity=0, cache_used=0,
                  failed_volumes=0, actor_state='', volumes=[], **dict.fromkeys(_REPORT, 0), **_STORAGE)
    for key in _REPORT:
        if key not in raw:
            node[key] = None
    if node['state'] not in _STATES:
        raise ValueError(f'{label}.state must be one of {", ".join(_STATES)}')
    if node['cache_used'] > node['cache_capacity']:
        raise ValueError(f'{label}.cache_used exceeds cache_capacity')
    for key in ('http_port', 'transfer_port'):
        _port(node[key], f'{label}.{key}')
    volumes = []
    for i, item in enumerate(node['volumes']):
        location = f'{label}.volumes[{i}]'
        volume = record(item, location, path='', storage_type='DISK', storage_id='',
                        reserved=0, reserved_replicas=0, **_STORAGE)
        _storage(volume, location)
        volumes.append(volume)
    if volumes:
        unique(volumes, 'path', label + '.volumes')
        derived(node, raw, label, **{key: sum(v[key] for v in volumes) for key in _STORAGE})
    node['volumes'] = volumes
    _storage(node, label)
    return node


def _summary(nodes):
    live = [n for n in nodes if n['state'] != 'Dead']
    available = [n for n in live if n['state'] == 'In service']
    totals = {k: sum(n[k] for n in available) for k in (*_STORAGE, 'cache_capacity', 'cache_used', 'failed_volumes')}
    # DataNodes count replicas. The NameNode's logical block count is independent.
    totals['replicas'] = totals.pop('blocks')
    _storage(totals, 'nodes')
    # Calculate bins from the unrounded ratios. A full disk belongs in the last bin.
    bins = [0] * 20
    for n in live:
        bins[min(19, 20 * n['used'] // max(1, n['capacity']))] += 1
    return dict(live=len(live), dead=len(nodes) - len(live), histogram=bins,
                decommissioned=sum(n['state'] == 'Decommissioned' for n in nodes), **totals)


def _yarn(raw, cluster):
    rm = record(raw, 'yarn', host=cluster['host'], port=8088, version=cluster['version'], started='',
                state='STARTED', user='', queue='default', apps=[], containers=0, memory_used=0,
                memory_total=0, vcores_used=0, vcores_total=0, active_nodes=0,
                lost_nodes=0, unhealthy_nodes=0, decommissioned_nodes=0)
    _port(rm['port'], 'yarn.port')
    for key in ('memory', 'vcores'):
        if rm[key + '_used'] > rm[key + '_total']:
            raise ValueError(f'yarn.{key}_used exceeds {key}_total')
    apps = []
    for i, item in enumerate(rm['apps']):
        label = f'yarn.apps[{i}]'
        app = record(item, label, id='', user=rm['user'], name='', type='', queue=rm['queue'],
                     started='', finished='', state='RUNNING', final_status='', progress=0)
        state = app['state']
        if state not in ('NEW', 'NEW_SAVING', 'SUBMITTED', 'ACCEPTED', 'RUNNING', 'FINISHED', 'FAILED', 'KILLED'):
            raise ValueError(f'{label}.state is not a YARN application state')
        if state in ('FINISHED', 'FAILED', 'KILLED') and 'progress' not in item:
            app['progress'] = 100
        if app['progress'] > 100:
            raise ValueError(f'{label}.progress must be in 0..100')
        apps.append(app)
    unique(apps, 'id', 'yarn.apps')
    rm.update(apps=apps, submitted=len(apps))
    for key, state in [('completed', 'FINISHED'), ('failed', 'FAILED'), ('killed', 'KILLED'), ('running', 'RUNNING')]:
        rm[key] = sum(app['state'] == state for app in apps)
    rm['pending'] = len(apps) - sum(rm[k] for k in ('running', 'completed', 'failed', 'killed'))
    return rm


def hadoop_snapshot(raw, view, selected=None):
    data = record(raw, 'hadoop', cluster={}, nodes=[], yarn={})
    # The NameNode title and DataNode block pool identify the RPC endpoint, not the HTTP listener.
    cluster = record(data['cluster'], 'cluster', host='', port=8020, version='3.4.2', revision='', started='',
                     compiled='', cluster_id='', block_pool_id='', state='active', safemode='',
                     files=0, directories=0, blocks=0, block_pool_used=0, missing_blocks=0,
                     under_replicated=0, corrupt_blocks=0)
    if 'block_pool_used' not in data['cluster']:
        cluster['block_pool_used'] = None
    _port(cluster['port'], 'cluster.port')
    nodes = [_node(row, f'nodes[{i}]', cluster) for i, row in enumerate(data['nodes'])]
    unique(nodes, 'host', 'nodes')
    selected_node = None
    if view == 'datanode':
        matches = nodes if selected is None else [n for n in nodes if selected and selected in (n['host'], n['ip'])]
        if not matches or selected is not None and len(matches) != 1:
            raise ValueError('datanode requires a node. Select a unique host or IP with --node')
        selected_node = matches[0]
    summary = _summary(nodes)
    summary['blocks'] = cluster['blocks'] if 'blocks' in data['cluster'] else None
    yarn = _yarn(data['yarn'], cluster)
    if view == 'namenode' and cluster['revision']:
        cluster['version'] += ', r' + cluster['revision']
    return dict(cluster=cluster, nodes=nodes, node=selected_node, summary=summary, yarn=yarn)
