from scripts.apps.surface import surface


SURFACES = {
    'spark': surface({
        'navbar': '.navbar', 'content': '.content', 'summary': '.summary', 'jobs': '.jobs-table',
        'stages': '.stages-table', 'timeline': '.timeline', 'dag': '.dag', 'metrics': '.metrics',
        'tasks': '.tasks-table', 'executors': '.executors-table', 'sql': '.sql-table', 'plan': '.sql-plan',
    }, version='3.5.7', locales=('en-US',)),
}
