from scripts.apps.creative_scene import chat, register_creative


NAME = '通义千问'
SCENES = {'chat': chat(model='', appearance='light', deep_think=False)}


def register(registry):
    register_creative(registry, 'qwen', NAME, SCENES)
