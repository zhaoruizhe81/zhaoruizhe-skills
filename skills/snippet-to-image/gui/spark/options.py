"""Spark job, stage and SQL selection."""
from dataclasses import dataclass

from scripts.core.options import option


@dataclass(frozen=True, kw_only=True)
class ClusterOptions:
    __module__ = 'scripts.apps.spark_options'  # Preserve the public pickle path.
    cli_heading = 'Spark'
    cli_order = 120
    cli_shared = {'ssms': ('query_id',)}

    job_id: int | None = option('Spark job ID for the job detail page', type=int, bounds=(0, None))
    stage_id: int | None = option('Spark stage ID for the stage detail page', type=int, bounds=(0, None))
    query_id: int | None = option('Spark SQL execution ID or SSMS ShowPlan statement number (1-based)', type=int,
                                  bounds=(0, None))
