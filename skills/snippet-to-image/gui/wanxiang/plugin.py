from scripts.apps.creative_scene import register_creative, studio


NAME = '通义万相'
MEDIA = studio(image='万相 2.1', video='万相 3.0', mode=True)
SCENES = {'image': MEDIA, 'video': MEDIA}


def register(registry):
    register_creative(registry, 'wanxiang', NAME, SCENES)
