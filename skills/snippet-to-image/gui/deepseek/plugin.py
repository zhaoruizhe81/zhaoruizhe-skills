from scripts.apps.creative_scene import chat, register_creative


NAME = 'DeepSeek'
SCENES = {'chat': chat(model='', appearance='dark', deep_think=False, search=True)}


def register(registry):
    register_creative(registry, 'deepseek', NAME, SCENES)
