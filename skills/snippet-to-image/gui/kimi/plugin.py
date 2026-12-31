from scripts.apps.creative_scene import chat, register_creative


NAME = 'Kimi'
SCENES = {'chat': chat(model='快速', appearance='dark')}


def register(registry):
    register_creative(registry, 'kimi', NAME, SCENES)
