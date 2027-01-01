import json
from pathlib import Path
import unittest

from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.content.hadoop import hadoop_snapshot
from scripts.content.spark import spark_snapshot
from scripts.core.plan import make_plans


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def snapshot(name):
    return json.loads((EXAMPLES / 'bigdata' / (name + '.json')).read_text(encoding='utf-8'))


def config(preset, *args):
    argv = ['--app', preset, '--input', str(EXAMPLES / 'bigdata' / (preset + '.json')),
            *args, '--output', 'unused.png']
    plan = next(make_plans(next(read_requests(argv, make_parser()))))
    return plan.spec.template.configure(plan)


class BigDataTest(unittest.TestCase):
    def test_manifest_and_defaults(self):
        requests = manifest_requests(EXAMPLES / 'bigdata.json', make_parser())
        configs = []
        for request in requests:
            plan = next(make_plans(request))
            configs.append(plan.spec.template.configure(plan))
        self.assertEqual([c['view'] for c in configs], ['namenode', 'datanodes', 'datanode', 'yarn',
                         'jobs', 'job', 'stages', 'stage', 'executors', 'sql'])
        self.assertEqual(config('hadoop')['view'], 'namenode')
        self.assertEqual(config('spark')['view'], 'jobs')
        self.assertEqual(configs[3]['yarn']['apps'][0]['id'], configs[4]['app']['id'])
        self.assertIn(', r' + configs[0]['cluster']['revision'], configs[0]['cluster']['version'])
        self.assertEqual(configs[2]['node']['version'], '3.4.2')
        self.assertEqual(configs[-1]['query']['id'], 0)

    def test_disk_totals_and_selected_host(self):
        selected = config('hadoop', '--view', 'datanode', '--node', '192.0.2.12')['node']
        self.assertEqual((selected['host'], selected['http_port'], selected['transfer_port']), ('worker02', 9864, 9866))
        self.assertEqual(selected['blocks'], 11243)
        self.assertEqual(selected['remaining'], 128 * 2**30)
        self.assertEqual(selected, config('hadoop', '--view', 'datanode', '--node', 'worker02')['node'])
        totals = config('hadoop')['summary']
        self.assertEqual(totals['capacity'], 2**40)
        self.assertEqual((totals['blocks'], totals['replicas']), (14224, 42671))
        self.assertEqual(totals['used'] + totals['non_dfs'] + totals['remaining'], totals['capacity'])

    def test_block_pool_and_heartbeat_missing_vs_zero(self):
        raw = {'nodes': [{'host': 'worker', 'last_heartbeat': 0, 'report_size': 0}]}
        data = hadoop_snapshot(raw, 'datanode')
        self.assertEqual(data['cluster']['port'], 8020)
        self.assertIsNone(data['cluster']['block_pool_used'])
        self.assertIsNone(data['node']['heartbeat_response'])
        self.assertIsNone(data['node']['max_report_size'])
        self.assertEqual((data['node']['last_heartbeat'], data['node']['report_size']), (0, 0))
        raw['cluster'] = {'block_pool_used': 0, 'blocks': 0}
        data = hadoop_snapshot(raw, 'namenode')
        self.assertEqual((data['cluster']['block_pool_used'], data['summary']['blocks']), (0, 0))
        data = config('hadoop')
        self.assertEqual(data['cluster']['block_pool_used'], data['summary']['used'])

    def test_histogram_boundaries_and_resources(self):
        nodes = [dict(host=f'n{i}', capacity=100, used=n) for i, n in enumerate([0, 4, 5, 99, 100])]
        nodes.append(dict(host='gone', state='Dead', capacity=100, used=50))
        raw = {'nodes': nodes, 'yarn': {'active_nodes': 3, 'apps': [
            {'id': 'a', 'state': 'FINISHED'}, {'id': 'b', 'state': 'ACCEPTED'}, {'id': 'c'}]}}
        data = hadoop_snapshot(raw, 'namenode')
        summary, yarn = data['summary'], data['yarn']
        self.assertEqual(summary['histogram'], [2, 1] + [0] * 17 + [2])
        self.assertIsNone(summary['blocks'])
        self.assertEqual((summary['capacity'], summary['live'], summary['dead']), (500, 5, 1))
        self.assertEqual((yarn['submitted'], yarn['completed'], yarn['pending'], yarn['running']), (3, 1, 1, 1))
        self.assertEqual((yarn['active_nodes'], yarn['apps'][0]['progress']), (3, 100))
        self.assertNotIn('remaining', nodes[0])

    def test_bad_node_or_capacity_is_rejected(self):
        for data, error in (({'nodes': [{'host': 'x', 'capacity': 9, 'used': 8, 'non_dfs': 2}]}, 'capacity'),
                            ({'nodes': [{'host': 'x', 'blocks': 5, 'volumes': [{'path': '/d'}]}]}, 'conflicts'),
                            ({'nodes': [{'host': 'x'}, {'host': 'x'}]}, 'duplicate'),
                            ({'nodes': [{'host': 'x', 'used': True}]}, 'requires int'),
                            ({'cluster': {'port': 0}}, 'port'), ({'yarn': {'vcores_used': 2}}, 'vcores_used'),
                            ({'yarn': {'apps': [{'id': 'a', 'progress': 101}]}}, 'progress'),
                            ({'cluster': {'files': 2**53}}, 'integer'), ({'address': 'example.org'}, 'unknown')):
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, error):
                hadoop_snapshot(data, 'namenode')
        with self.assertRaisesRegex(ValueError, '--node'):
            config('hadoop', '--view', 'datanode', '--node', 'missing')

    def test_progress_and_metrics_are_shared_across_views(self):
        data = config('spark', '--view', 'stage', '--stage-id', '2')
        stage = data['stage']
        self.assertEqual((stage['job_ids'], stage['tasks'], stage['completed'], stage['gc_time']), ([1], 4, 4, 200))
        self.assertEqual(stage['shuffle_read'], data['stages'][2]['shuffle_write'])
        self.assertEqual(stage['task_rows'][0]['host'], 'worker01:39427')
        for metric in ('tasks', 'active', 'completed', 'failed', 'input', 'output', 'shuffle_read', 'shuffle_write'):
            self.assertEqual(sum(row[metric] for row in data['stages']),
                             sum(row[metric] for row in data['executors']), metric)
        job = config('spark', '--view', 'job', '--job-id', '1')['job']
        self.assertEqual((job['stages_completed'], job['tasks'], job['completed']), (2, 12, 12))
        self.assertEqual(data['jobs'][0]['status'], 'RUNNING')
        self.assertEqual(config('spark', '--view', 'job', '--job-id', '0')['job']['id'], 0)
        sql = config('spark', '--view', 'sql', '--query-id', '0')['query']
        self.assertEqual((sql['job_ids'], sql['status'], sql['plan'][0]['parents']), ([1], 'COMPLETED', []))

    def test_attempts_and_empty_views(self):
        raw = {'stages': [{'id': 7, 'task_rows': [{'id': 4, 'status': 'FAILED'},
                                                  {'id': 5, 'index': 0, 'attempt': 1}]}]}
        stage = spark_snapshot(raw, 'stage')['stage']
        self.assertEqual((stage['tasks'], stage['completed'], stage['failed'], stage['status']), (1, 1, 1, 'COMPLETE'))
        self.assertIsNone(spark_snapshot({}, 'sql')['query'])
        with self.assertRaisesRegex(ValueError, '--stage-id'):
            spark_snapshot(raw, 'stage', stage_id=0)
        with self.assertRaisesRegex(ValueError, '--query-id'):
            spark_snapshot({}, 'sql', query_id=0)

    def test_inconsistent_task_counters_and_links(self):
        for raw, error in (({'jobs': [{'id': 1, 'stage_ids': [0]}]}, 'unknown'),
                           ({'stages': [{'id': 0, 'parents': [1]}, {'id': 1, 'parents': [0]}]}, 'cycle'),
                           ({'stages': [{'id': 3, 'tasks': 3, 'active': 2, 'completed': 2}]}, 'exceeds'),
                           ({'stages': [{'id': 4, 'gc_time': 1, 'task_rows': [{'id': 1}]}]}, 'conflicts'),
                           ({'queries': [{'id': 0, 'plan': [{'id': 0, 'parents': [0]}]}]}, 'cycle'),
                           ({'jobs': [{'id': 0, 'status': 'RUNNING'}],
                             'queries': [{'id': 1, 'status': 'COMPLETED', 'job_ids': [0]}]}, 'running'),
                           ({'executors': [{'id': '1', 'storage_used': 3}]}, 'storage_used')):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, error):
                spark_snapshot(raw, 'jobs')
        data = snapshot('spark')
        data['executors'].pop()
        with self.assertRaisesRegex(ValueError, 'unknown executor'):
            spark_snapshot(data, 'jobs')

    def test_view_boundaries_and_declared_aliases(self):
        for args in [('--stage-id', '0'), ('--node', 'worker02'), ('--view', 'sql', '--job-id', '1'),
                     ('--locale', 'zh-CN'), ('--ansi',), ('--ui-version', '3.4.2')]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                config('spark', *args)
        parser = make_parser()
        self.assertTrue(parser.parse_args(['--st']).structure)
        self.assertEqual(parser.parse_args(['--no', 'survey']).notebook_name, 'survey')

    def test_batch_selection_reset_on_replacement(self):
        data = {'version': 2, 'defaults': {'preset': 'spark', 'view': 'stage', 'stage_id': 2, 'input': 'a.json'},
                'items': [{'input': 'b.json', 'output': 'a.png'}, {'output': 'b.png', 'stage_id': 0},
                          {'view': 'job', 'job_id': 0, 'output': 'c.png'}]}
        rows = [values for _, values, _ in batch_items(Path('batch.json'), make_parser(), data=data)]
        self.assertNotIn('stage_id', rows[0])
        self.assertEqual(rows[1]['stage_id'], 0)
        self.assertNotIn('stage_id', rows[2])
        self.assertEqual(rows[2]['job_id'], 0)
