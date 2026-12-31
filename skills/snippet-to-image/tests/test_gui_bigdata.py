class BigdataGuiMixin:
    def test_bigdata_hdfs_overview_and_distribution(self):
        with self.scene('hadoop', '../bigdata/hadoop') as page:
            self.assertTrue(page.locator('.navbar').is_visible())
            self.assertIn('master:8020', page.locator('.overview').inner_text())
            summary = page.locator('.summary').inner_text()
            self.assertIn('Block Pool Used', summary)
            self.assertIn('14,224 blocks', summary)
            self.assertNotIn('42,671 blocks', summary)
        with self.scene('hadoop', '../bigdata/hadoop', '--view', 'datanodes', '--width', '480') as page:
            bars = page.locator('.histogram .bar').evaluate_all('bars => bars.map(b => +b.dataset.count)')
            self.assertEqual(bars, [0] * 6 + [2, 0, 0, 2] + [0] * 10)
            self.assertEqual(page.locator('.nodes-table .node-row').count(), 4)
            self.assertIn('9864', page.locator('.node-row[data-host="worker02"]').inner_text())

    def test_bigdata_node_and_yarn(self):
        with self.scene('hadoop', '../bigdata/hadoop', '--view', 'datanode', '--node', '192.0.2.12',
                        '--frame', 'session') as page:
            self.assertFalse(page.locator('.navbar').count())
            self.assertIn('9866', page.locator('.content').inner_text())
            pools = page.locator('.block-pools')
            self.assertIn('master:8020', pools.inner_text())
            self.assertIn('RUNNING', pools.inner_text())
            self.assertEqual(pools.locator('thead th').count(), 8)
            self.assertEqual(page.locator('.volumes tbody tr').count(), 2)
            self.assertIn('/data/02/hdfs/dn', page.locator('.volumes').inner_text())
        with self.scene('hadoop', '../bigdata/hadoop', '--view', 'yarn', '--width', '480') as page:
            self.assertIn('master:8088', page.locator('.overview').inner_text())
            self.assertIn('Cluster Metrics', page.locator('.metrics').inner_text())
            self.assertEqual(page.locator('.applications tbody tr').count(), 3)
            self.assertIn('DailySales', page.locator('.applications').inner_text())

    def test_bigdata_job_and_stage_links(self):
        with self.scene('spark', '../bigdata/spark') as page:
            self.assertIn('DailySales', page.locator('.navbar').inner_text())
            self.assertEqual(page.locator('.jobs-table tbody tr[data-id]').count(), 3)
            self.assertTrue(page.locator('.timeline .event').first.is_visible())
        with self.scene('spark', '../bigdata/spark', '--view', 'job', '--job-id', '1') as page:
            self.assertIn('Job 1', page.locator('.page-title').inner_text())
            self.assertEqual(page.locator('.dag .stage-node').count(), 2)
            self.assertEqual(page.locator('.dag .edge[data-from="1"][data-to="2"]').count(), 1)
            self.assertEqual(page.locator('.stages-table tbody tr[data-id]').count(), 2)
        with self.scene('spark', '../bigdata/spark', '--view', 'stages', '--frame', 'none') as page:
            self.assertFalse(page.locator('.navbar, .page-title').count())
            self.assertEqual(page.locator('.stages-table tbody tr[data-id]').count(), 4)
            self.assertIn('parquet', page.locator('.stages-table tr[data-id="3"]').inner_text())
        with self.scene('spark', '../bigdata/spark', '--view', 'stage', '--stage-id', '2') as page:
            self.assertIn('4 Completed Tasks', page.locator('.metrics').inner_text())
            self.assertIn('GC Time', page.locator('.metrics').inner_text())
            self.assertEqual(page.locator('.tasks-table tbody tr[data-id]').count(), 4)
            self.assertIn('worker01', page.locator('.tasks-table tr[data-id="12"]').inner_text())

    def test_bigdata_executors_and_query_zero(self):
        with self.scene('spark', '../bigdata/spark', '--view', 'executors', '--width', '480') as page:
            self.assertIn('Total(3)', page.locator('.summary').inner_text())
            self.assertEqual(page.locator('.executors-table tbody tr[data-id]').count(), 3)
            self.assertIn('worker02:42115', page.locator('.executors-table tr[data-id="2"]').inner_text())
        with self.scene('spark', '../bigdata/spark', '--view', 'sql', '--query-id', '0', '--width', '480') as page:
            self.assertEqual(page.locator('.sql-table tbody tr[data-id]').count(), 2)
            self.assertIn('Query 0', page.locator('.sql-plan').inner_text())
            self.assertEqual(page.locator('.sql-plan .operator').count(), 5)
            self.assertEqual(page.locator('.sql-plan .edge').count(), 4)
            self.assertIn('HashAggregate', page.locator('.operator[data-id="5"]').inner_text())
