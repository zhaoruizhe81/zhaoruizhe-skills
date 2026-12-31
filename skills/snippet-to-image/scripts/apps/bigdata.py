"""Compatibility entry point for Hadoop and Spark snapshots."""
from gui.hadoop import plugin as hadoop
from gui.hadoop.content import hadoop_snapshot
from gui.spark import plugin as spark
from gui.spark.content import spark_snapshot
from scripts.apps.cluster_workspace import configuration as _configuration


VIEWS = {'hadoop': hadoop.VIEWS, 'spark': spark.VIEWS}


def register(registry):
    hadoop.register(registry)
    spark.register(registry)


def configuration(plan, clock=None):
    provider = hadoop if plan.spec.app == 'hadoop' else spark
    return _configuration(plan, clock, snapshot=provider.snapshot)
