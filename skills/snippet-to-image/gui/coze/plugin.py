from scripts.apps.creative_scene import Scene, chat, register_creative, workflow_scene
from .content import agent


NAME = '扣子'
SCENES = {
    'chat': chat(model='Auto', name='扣子'),
    'agent': Scene(agent, 'persona', ('avatar', 'messages.images')),
    'workflow': workflow_scene(),
}


def register(registry):
    register_creative(registry, 'coze', NAME, SCENES)
