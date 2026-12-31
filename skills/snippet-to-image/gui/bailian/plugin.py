from scripts.apps.creative_scene import register_creative, workflow_scene


NAME = '阿里云百炼'
SCENES = {'workflow': workflow_scene()}


def register(registry):
    register_creative(registry, 'bailian', NAME, SCENES)
