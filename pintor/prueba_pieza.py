"""Juez sin IA de una pieza nueva: primero mira que el código sea inofensivo, luego la arma, la mide y compara sus colores.
python3 prueba_pieza.py ficha.json pieza.py salida.json [foto.exr]"""
import ast, sys, json, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PERMITE = {'range', 'len', 'min', 'max', 'abs', 'sum', 'int', 'float', 'enumerate', 'zip', 'list', 'tuple', 'round', 'sorted', 'reversed', 'any', 'all', 'dict', 'set', 'bool', 'pow', 'map'}
LIBRE = {'pintura', 'malla', 'vacio', 'torno', 'caja', 'tubo', 'esfera', 'fluido', 'Vector', 'mn', 'math', 'random', 'hexa'}
def limpio(src, nombre):
    try: A = ast.parse(src)
    except SyntaxError as e: return ['no compila: línea %s, %s' % (e.lineno, e.msg)]
    F = []
    if [type(q) for q in A.body] != [ast.FunctionDef] or A.body[0].name != nombre or A.body[0].decorator_list: return ['debe ser UNA sola función llamada %s, sin imports ni nada afuera' % nombre]
    for q in ast.walk(A):
        if isinstance(q, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.With, ast.Try, ast.ClassDef, ast.While, ast.AsyncFunctionDef, ast.Await, ast.Yield, ast.YieldFrom)): F.append('no se permite %s' % type(q).__name__)
        if isinstance(q, ast.Attribute) and (q.attr.startswith('_') or q.attr in ('modules', 'handlers', 'driver', 'format', 'format_map')): F.append('atributo no permitido: '+q.attr)
        if isinstance(q, ast.Name) and q.id.startswith('__'): F.append('nombre no permitido: '+q.id)
        if isinstance(q, ast.Name) and isinstance(q.ctx, ast.Load) and hasattr(__builtins__, q.id) and q.id not in PERMITE: F.append('función no permitida: '+q.id)
    return sorted(set(F))
def mide(ficha, src, foto=None):
    F = limpio(src, ficha['nombre'])
    if F: return dict(pasa=False, fallas=F)
    import bpy, base, numpy as np, random, builtins
    s = base.limpia(); base._m.clear(); g = {k: getattr(base, k) for k in LIBRE if hasattr(base, k)}; g.update(math=math, random=random, __builtins__={k: getattr(builtins, k) for k in PERMITE})
    try: exec(compile(src, 'pieza', 'exec'), g); o = g[ficha['nombre']]()
    except Exception as e:
        import traceback; l = [q for q in traceback.extract_tb(e.__traceback__) if q.filename == 'pieza']; return dict(pasa=False, fallas=['falla al armarse: %s: %s (línea %s)' % (type(e).__name__, str(e)[:160], l[-1].lineno if l else '?')])
    bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); V, M = [], set()
    for q in bpy.context.scene.objects:
        if q.type not in ('MESH', 'CURVE'): continue
        e = q.evaluated_get(dg); m = e.to_mesh(); 
        if not len(m.vertices): continue
        a = np.empty(len(m.vertices)*3); m.vertices.foreach_get('co', a); a = a.reshape(-1, 3); w = np.array(q.matrix_world); V.append(a@w[:3, :3].T+w[:3, 3]); M |= {x.name for x in q.data.materials if x}
    if not V: return dict(pasa=False, fallas=['no dibujó nada'])
    V = np.vstack(V); z0, z1 = V[:, 2].min(), V[:, 2].max(); H = z1-z0
    def ancho(f, d=.035): q = V[np.abs((V[:, 2]-z0)/H-f) < d]; return float(np.percentile(np.hypot(q[:, 0], q[:, 1]), 92)*2) if len(q) else 0.
    B = [ancho(i/20) for i in range(21)]; W = max(B); R = dict(alto_entre_ancho=H/W, ancho_del_pie_entre_ancho=ancho(.25)/W, altura_de_lo_mas_ancho=int(np.argmax(B))/20, ancho_arriba_85=ancho(.85)/W)
    R = {k: round(R[k], 3) for k in ficha['medidas']}
    for k, (a, b) in ficha['medidas'].items():
        if not a <= R[k] <= b: F.append('%s mide %.2f y debe estar entre %.2f y %.2f (%s)' % (k, R[k], a, b, ficha['explica'][k]))
    if abs(z0) > .06*H: F.append('no está apoyado en z=0 (la base quedó en %.2f)' % z0)
    if not 400 < len(V) < 400000: F.append('tiene %d puntos; se esperan entre 400 y 400000' % len(V))
    if len(M) < ficha.get('materiales_minimos', 1): F.append('usa %d material(es) y se piden al menos %d' % (len(M), ficha['materiales_minimos']))
    # color: foto con luz neutra y blanca
    from pintor_foto import foto_pieza
    im, mk = foto_pieza(o, float(W), float(z0), float(H), foto); px = im[mk]
    lab = lambda c: __import__('cv2').cvtColor(np.asarray(c, np.float32).reshape(-1, 1, 3), __import__('cv2').COLOR_RGB2LAB).reshape(-1, 3)
    P = lab([[int(h[i:i+2], 16)/255 for i in (1, 3, 5)] for h in ficha['colores']]); q = lab(px[::7]); d = np.sqrt((((q[:, None]-P[None])*np.array([.5, 1, 1]))**2).sum(-1)).min(1); R['color_lejos'] = round(float(np.median(d)), 1); R['puntos'] = len(V)
    if R['color_lejos'] > 16: F.append('los colores quedan lejos de los pedidos (diferencia %.0f; máximo 16)' % R['color_lejos'])
    return dict(pasa=not F, fallas=F, medidas=R)
if __name__ == '__main__':
    r = mide(json.load(open(sys.argv[1])), open(sys.argv[2]).read(), sys.argv[4] if len(sys.argv) > 4 else None); json.dump(r, open(sys.argv[3], 'w'), ensure_ascii=False, indent=1); print(json.dumps(r, ensure_ascii=False))
