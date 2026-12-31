from scripts.apps.creative_scene import register_creative, studio


NAME = '可灵 AI'
MEDIA = studio(image='可灵 Image 4.0', video='可灵 3.0', mode=True)
SCENES = {'video': MEDIA, 'image': MEDIA}


def register(registry):
    register_creative(registry, 'kling', NAME, SCENES)
