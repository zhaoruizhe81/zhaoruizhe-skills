from scripts.apps.creative_scene import register_creative, studio


NAME = '即梦'
MEDIA = studio(image='Seedream 5.0 Pro', video='即梦 Seedance 2.0 mini')
SCENES = {'image': MEDIA, 'video': MEDIA}


def register(registry):
    register_creative(registry, 'jimeng', NAME, SCENES)
