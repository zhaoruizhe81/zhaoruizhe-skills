from scripts.apps.creative_scene import Scene, register_creative
from .content import music


NAME = '海绵音乐'
SCENES = {
    'custom': Scene(music, 'lyrics', ('songs.cover',)),
    'agent': Scene(music, 'prompt', ('songs.cover',)),
}


def register(registry):
    register_creative(registry, 'haimian', NAME, SCENES)
