"""foto de una pieza sola, con luz neutra, para medir su color"""
import bpy, math, numpy as np, tempfile, os
from mathutils import Vector
def foto_pieza(o, W, z0, H, ruta=None):
    s = bpy.context.scene; s.render.engine = 'CYCLES'; s.cycles.samples = 12; s.cycles.use_denoising = True; s.render.resolution_x = s.render.resolution_y = 360; s.render.film_transparent = True; s.view_settings.view_transform = 'Raw'
    w = s.world; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (1, 1, 1, 1) if 'Background' in w.node_tree.nodes else None
    l = bpy.data.lights.new('s', 'SUN'); l.energy = 1.6; q = bpy.data.objects.new('s', l); s.collection.objects.link(q); q.rotation_euler = (math.radians(40), 0, math.radians(-35))
    c = bpy.data.objects.new('c', bpy.data.cameras.new('c')); s.collection.objects.link(c); s.camera = c; D = max(W, H)*2.6; c.location = (0, -D, z0+H*.75); c.rotation_euler = (Vector((0, 0, z0+H*.48))-c.location).to_track_quat('-Z', 'Y').to_euler(); c.data.lens = 60
    r = ruta or tempfile.mktemp(suffix='.exr'); im = s.render.image_settings
    try: im.media_type = 'IMAGE'
    except Exception: pass
    im.file_format = 'OPEN_EXR'; im.color_mode = 'RGBA'; s.render.filepath = r; bpy.ops.render.render(write_still=True)
    import OpenEXR; a = np.asarray(OpenEXR.File(r).channels()['RGBA'].pixels, np.float32); mk = a[..., 3] > .95; x = np.clip(a[..., :3], 0, 1)**(1/2.2)
    if not ruta: os.remove(r)
    return x, mk
