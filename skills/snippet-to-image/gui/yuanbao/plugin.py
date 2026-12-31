from scripts.apps.creative_scene import chat, register_creative


NAME = '腾讯元宝'
SCENES = {'chat': chat(model='', appearance='dark', deep_think=False, search=True, citations=True)}


def register(registry):
    register_creative(registry, 'yuanbao', NAME, SCENES)
