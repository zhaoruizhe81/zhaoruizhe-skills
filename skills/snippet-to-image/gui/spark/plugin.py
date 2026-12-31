from scripts.apps.cluster_workspace import register_cluster
from .content import spark_snapshot


VIEWS = {'jobs': (), 'job': ('job_id',), 'stages': (), 'stage': ('stage_id',),
         'executors': (), 'sql': ('query_id',)}


def snapshot(data, view, req):
    return spark_snapshot(data, view, req.job_id, req.stage_id, req.query_id)


def register(registry):
    register_cluster(registry, 'spark', VIEWS, snapshot, lambda req: (1440, 14))
