from scripts.apps.cluster_workspace import register_cluster
from .content import hadoop_snapshot


VIEWS = {'namenode': (), 'datanodes': (), 'datanode': ('node',), 'yarn': ()}


def snapshot(data, view, req):
    return hadoop_snapshot(data, view, req.node)


def register(registry):
    register_cluster(registry, 'hadoop', VIEWS, snapshot, lambda req: (1440 if req.view == 'yarn' else 1280, 14))
