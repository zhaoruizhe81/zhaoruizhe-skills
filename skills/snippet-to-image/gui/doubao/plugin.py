from scripts.apps.creative_scene import chat, register_creative


NAME = '豆包'
SCENES = {'chat': chat(model='快速')}


def register(registry):
    register_creative(registry, 'doubao', NAME, SCENES)
