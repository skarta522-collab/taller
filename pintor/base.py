"""Base del pintor: materiales con pinceladas, mallas y claves de movimiento. Sin dibujos ajenos ni IA."""
import bpy, math, random
from mathutils import Vector, Matrix, noise as mn

def hexa(h, a=1.):
    h = h.lstrip('#'); v = [int(h[i:i+2], 16)/255 for i in (0, 2, 4)]
    return [(x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4) for x in v]+[a]

def limpia():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene; s.world = bpy.data.worlds.new('m'); return s

class N:
    """atajo para armar nodos"""
    def __init__(s, arbol): s.t = arbol
    def __call__(s, tipo, ent=None, **p):
        n = s.t.nodes.new(tipo)
        for k, v in p.items(): setattr(n, k, v)
        for k, v in (ent or {}).items():
            q = n.inputs[k]
            if hasattr(v, 'is_output'): s.t.links.new(v, q)
            else: q.default_value = v
        return n

_m = {}
def pintura(colores, rug=.6, metal=0., trazo=5., estira=(1, 1, .4), giro=(0, 0, 0), fuerza=.22, varia=.55, grano=2., coat=0., sss=0., sssr=(1, .3, .1),
            brilla=0., alfa=None, veta=None, franja=None, espec=.5, coords='Object', transm=0.):
    """Material pintado. colores: de sombra a luz (hex). trazo: pinceladas por unidad. fuerza: cuánto quiebra la luz cada pincelada.
    veta=(eje, frecuencia, color, cuanto): rayas de madera o de lomo. franja=(eje, [(pos,color)...]): color por altura (vientre claro, lomo oscuro)."""
    clave = repr((colores, rug, metal, trazo, estira, giro, fuerza, varia, grano, coat, sss, brilla, alfa, veta, franja, espec, coords, transm))
    if clave in _m and _m[clave].name in bpy.data.materials: return _m[clave]
    m = bpy.data.materials.new('p%d' % len(_m)); m.use_nodes = True; t = m.node_tree; t.nodes.clear(); n = N(t)
    tc = n('ShaderNodeTexCoord'); co = tc.outputs[coords]
    info = n('ShaderNodeObjectInfo')
    az = n('ShaderNodeVectorMath', {0: co, 1: n('ShaderNodeCombineXYZ', {0: n('ShaderNodeMath', {0: info.outputs['Random'], 1: 17.}, operation='MULTIPLY').outputs[0]}).outputs[0]}, operation='ADD').outputs[0]
    ru = n('ShaderNodeTexNoise', {'Vector': az, 'Scale': trazo*.9, 'Detail': 2.}).outputs['Color']
    dis = n('ShaderNodeVectorMath', {0: az, 1: n('ShaderNodeVectorMath', {0: ru, 3: .55/trazo}, operation='SCALE').outputs[0]}, operation='ADD').outputs[0]
    mp = n('ShaderNodeMapping', {'Vector': dis, 'Rotation': giro, 'Scale': estira}).outputs[0]
    vo = n('ShaderNodeTexVoronoi', {'Vector': mp, 'Scale': trazo}, feature='F1'); vc = vo.outputs['Color']
    sep = n('ShaderNodeSeparateColor', {0: vc})
    big = n('ShaderNodeTexNoise', {'Vector': az, 'Scale': grano, 'Detail': 3., 'Roughness': .6}).outputs[0]
    f = n('ShaderNodeMix', {0: .42, 2: big, 3: sep.outputs[0]}, data_type='FLOAT').outputs[0]
    f = n('ShaderNodeMapRange', {0: f, 1: .5-varia*.5, 2: .5+varia*.5}).outputs[0]
    r = n('ShaderNodeValToRGB', {0: f}); cr = r.color_ramp; k = len(colores)
    while len(cr.elements) < k: cr.elements.new(.5)
    for i, c in enumerate(colores): cr.elements[i].position = i/max(1, k-1); cr.elements[i].color = hexa(c)
    col = r.outputs[0]
    if franja:
        eje, ps = franja; s3 = n('ShaderNodeSeparateXYZ', {0: dis}).outputs[eje]
        a, b = ps[0][0], ps[-1][0]
        r2 = n('ShaderNodeValToRGB', {0: n('ShaderNodeMapRange', {0: s3, 1: a, 2: b}).outputs[0]}); c2 = r2.color_ramp
        while len(c2.elements) < len(ps): c2.elements.new(.5)
        for i, (p, c) in enumerate(ps): c2.elements[i].position = (p-a)/(b-a); c2.elements[i].color = hexa(c)
        j = n('ShaderNodeMapRange', {0: f, 3: .72, 4: 1.25}).outputs[0]
        col = n('ShaderNodeVectorMath', {0: r2.outputs[0], 3: j}, operation='SCALE').outputs[0]
    if veta:
        eje, fr, cv, cu = veta[:4]
        est = [1., 1., 1.]; est[eje] = .06
        w = n('ShaderNodeTexNoise', {'Vector': n('ShaderNodeMapping', {'Vector': az, 'Scale': est}).outputs[0], 'Scale': fr, 'Detail': 4., 'Roughness': .65, 'Distortion': .6}).outputs[0]
        w = n('ShaderNodeMapRange', {0: w, 1: .48, 2: .62, 4: cu}).outputs[0]
        if len(veta) > 4:  # solo por encima de cierta altura (rayas del lomo)
            zz = n('ShaderNodeSeparateXYZ', {0: co}).outputs[2]
            w = n('ShaderNodeMath', {0: w, 1: n('ShaderNodeMapRange', {0: zz, 1: veta[4], 2: veta[4]+.03}).outputs[0]}, operation='MULTIPLY').outputs[0]
        col = n('ShaderNodeMix', {0: w, 6: col, 7: hexa(cv)}, data_type='RGBA').outputs[2]
    geo = n('ShaderNodeNewGeometry').outputs['Normal']
    d = n('ShaderNodeVectorMath', {0: vc, 1: (.5, .5, .5)}, operation='SUBTRACT').outputs[0]
    nor = n('ShaderNodeVectorMath', {0: n('ShaderNodeVectorMath', {0: geo, 1: n('ShaderNodeVectorMath', {0: d, 3: fuerza}, operation='SCALE').outputs[0]}, operation='ADD').outputs[0]}, operation='NORMALIZE').outputs[0]
    e = {'Base Color': col, 'Roughness': rug, 'Metallic': metal, 'Normal': nor, 'Coat Weight': coat, 'Coat Roughness': .08, 'Specular IOR Level': espec}
    if sss: e.update({'Subsurface Weight': sss, 'Subsurface Radius': sssr, 'Subsurface Scale': .12})
    if brilla: e.update({'Emission Color': col, 'Emission Strength': brilla})
    if transm: e.update({'Transmission Weight': transm})
    if alfa is not None: e['Alpha'] = alfa
    p = n('ShaderNodeBsdfPrincipled', e); n('ShaderNodeOutputMaterial', {0: p.outputs[0]}); _m[clave] = m; return m

def luzmat(color, fuerza):
    m = bpy.data.materials.new('luz'); m.use_nodes = True; t = m.node_tree; t.nodes.clear(); n = N(t)
    n('ShaderNodeOutputMaterial', {0: n('ShaderNodeEmission', {0: hexa(color), 1: fuerza}).outputs[0]}); return m

def vidrio(color='#ffffff', rug=.02, ior=1.45):
    m = bpy.data.materials.new('vidrio'); m.use_nodes = True; t = m.node_tree; t.nodes.clear(); n = N(t)
    lp = n('ShaderNodeLightPath').outputs['Is Shadow Ray']
    n('ShaderNodeOutputMaterial', {0: n('ShaderNodeMixShader', {0: lp, 1: n('ShaderNodeBsdfGlass', {0: hexa(color), 'Roughness': rug, 'IOR': ior}).outputs[0], 2: n('ShaderNodeBsdfTransparent', {0: hexa(color)}).outputs[0]}).outputs[0]}); return m

def imagen(ruta, rug=.6, coat=0., fuerza=.12, trazo=8., alfa=False, brilla=0., tinte=1.):
    """Dibujo plano nuestro (etiqueta, página, mapa) pegado por UV y con pincelada."""
    m = bpy.data.materials.new('img'); m.use_nodes = True; t = m.node_tree; t.nodes.clear(); n = N(t)
    tx = n('ShaderNodeTexImage', image=bpy.data.images.load(ruta if ruta.startswith('/') else __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), ruta), check_existing=True)); tx.extension = 'EXTEND'
    vc = n('ShaderNodeTexVoronoi', {'Vector': n('ShaderNodeTexCoord').outputs['Object'], 'Scale': trazo}).outputs['Color']
    nor = n('ShaderNodeVectorMath', {0: n('ShaderNodeVectorMath', {0: n('ShaderNodeNewGeometry').outputs['Normal'], 1: n('ShaderNodeVectorMath', {0: n('ShaderNodeVectorMath', {0: vc, 1: (.5,)*3}, operation='SUBTRACT').outputs[0], 3: fuerza}, operation='SCALE').outputs[0]}, operation='ADD').outputs[0]}, operation='NORMALIZE').outputs[0]
    co_ = tx.outputs[0] if tinte == 1 else n('ShaderNodeVectorMath', {0: tx.outputs[0], 3: tinte}, operation='SCALE').outputs[0]
    e = {'Base Color': co_, 'Roughness': rug, 'Coat Weight': coat, 'Normal': nor}
    if alfa: e['Alpha'] = tx.outputs[1]
    if brilla: e.update({'Emission Color': tx.outputs[0], 'Emission Strength': brilla})
    n('ShaderNodeOutputMaterial', {0: n('ShaderNodeBsdfPrincipled', e).outputs[0]}); return m

# ---------- mallas
def malla(nombre, v, c, mat=None, suave=True, padre=None, uv=None, sub=0, bisel=0., mats=None, idx=None):
    me = bpy.data.meshes.new(nombre); me.from_pydata([tuple(x) for x in v], [], c); me.update()
    if suave: me.polygons.foreach_set('use_smooth', [True]*len(me.polygons))
    if uv:
        l = me.uv_layers.new()
        for p in me.polygons:
            for i in p.loop_indices: l.data[i].uv = uv[me.loops[i].vertex_index]
    o = bpy.data.objects.new(nombre, me); bpy.context.scene.collection.objects.link(o)
    for q in (mats or ([mat] if mat else [])): me.materials.append(q)
    if idx: me.polygons.foreach_set('material_index', idx)
    if padre: o.parent = padre
    if bisel: b = o.modifiers.new('b', 'BEVEL'); b.width = bisel; b.segments = 3; b.limit_method = 'ANGLE'
    if sub: s = o.modifiers.new('s', 'SUBSURF'); s.levels = s.render_levels = sub
    return o

def vacio(nombre='raiz', padre=None):
    o = bpy.data.objects.new(nombre, None); bpy.context.scene.collection.objects.link(o)
    if padre: o.parent = padre
    return o

def torno(perfil, mat, n=48, padre=None, nombre='torno', sub=0, irregular=0., sem=0):
    """Gira un perfil [(radio, alto)...]: botellas, jarras, ollas, platos."""
    v, c = [], []; rnd = random.Random(sem)
    for j, (r, z) in enumerate(perfil):
        for i in range(n):
            a = i/n*2*math.pi; k = 1+irregular*mn.noise(Vector((math.cos(a)*1.3+sem, math.sin(a)*1.3, z*1.1)))
            v.append((r*k*math.cos(a), r*k*math.sin(a), z))
    for j in range(len(perfil)-1):
        for i in range(n): a, b = j*n+i, j*n+(i+1) % n; c.append((a, b, b+n, a+n))
    if perfil[0][0] > 1e-4: c.append(tuple(range(n-1, -1, -1)))
    if perfil[-1][0] > 1e-4: c.append(tuple((len(perfil)-1)*n+i for i in range(n)))
    return malla(nombre, v, c, mat, padre=padre, sub=sub)

def caja(tam, mat, pos=(0, 0, 0), rot=(0, 0, 0), bisel=.02, padre=None, nombre='caja'):
    x, y, z = [q/2 for q in tam]
    v = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    o = malla(nombre, v, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat, padre=padre, bisel=bisel, suave=False)
    o.location = pos; o.rotation_euler = rot; return o

def tubo(pts, radio, mat, padre=None, nombre='tubo', radios=None, res=8, cierra=False):
    cu = bpy.data.curves.new(nombre, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = radio; cu.bevel_resolution = res//4; cu.use_fill_caps = True
    s = cu.splines.new('POLY'); s.points.add(len(pts)-1); s.use_cyclic_u = cierra
    for i, p in enumerate(pts): s.points[i].co = (*p, 1); s.points[i].radius = radios[i] if radios else 1
    o = bpy.data.objects.new(nombre, cu); bpy.context.scene.collection.objects.link(o)
    if mat: cu.materials.append(mat)
    if padre: o.parent = padre
    return o

def esfera(r, mat, pos=(0, 0, 0), esc=(1, 1, 1), padre=None, n=24, ruido=0., fr=1., sem=0, nombre='bola'):
    v, c = [], []; m = n//2
    for j in range(m+1):
        for i in range(n):
            a, b = i/n*2*math.pi, -math.pi/2+j/m*math.pi; p = Vector((math.cos(a)*math.cos(b), math.sin(a)*math.cos(b), math.sin(b)))
            v.append(p*r*(1+ruido*mn.noise(p*fr+Vector((sem*3.1, 0, 0)))))
    for j in range(m):
        for i in range(n): a, b = j*n+i, j*n+(i+1) % n; c.append((a, b, b+n, a+n))
    o = malla(nombre, v, c, mat, padre=padre); o.location = pos; o.scale = esc; return o

def fluido(p, k=8):
    """perfil suave: pasa por los puntos (radio, alto) con curva"""
    r = []; P = [p[0]]+list(p)+[p[-1]]
    for i in range(1, len(P)-2):
        a, b, c, d = P[i-1:i+3]
        for j in range(k):
            t = j/k; r.append(tuple(.5*((2*b[q])+(-a[q]+c[q])*t+(2*a[q]-5*b[q]+4*c[q]-d[q])*t*t+(-a[q]+3*b[q]-3*c[q]+d[q])*t**3) for q in range(len(b))))
    return r+[tuple(p[-1])]

# ---------- movimiento por claves
def curva(nombre, x):
    x = max(0., min(1., x))
    if nombre == 'suave': return x*x*(3-2*x)
    if nombre == 'entra': return x*x*x
    if nombre == 'sale': return 1-(1-x)**3
    if nombre == 'corte': return 0. if x < 1 else 1.
    if nombre == 'rebote':
        for a, b, h in ((0, .5, None), (.5, .8, .22), (.8, 1., .05)):
            if x <= b:
                if h is None: return (x/.5)**2
                q = (x-a)/(b-a); return 1-h*4*q*(1-q)
    return x
def clave(ks, t):
    """ks = [[segundo, valor, curva], ...]; la curva es la que llega a esa clave"""
    if not isinstance(ks, list) or not ks or not isinstance(ks[0], list): return ks
    if t <= ks[0][0]: return ks[0][1]
    for a, b in zip(ks, ks[1:]):
        if t <= b[0]:
            x = curva(b[2] if len(b) > 2 else 'suave', (t-a[0])/max(1e-6, b[0]-a[0])); p, q = a[1], b[1]
            return [u+(w-u)*x for u, w in zip(p, q)] if isinstance(p, list) else p+(q-p)*x
    return ks[-1][1]
