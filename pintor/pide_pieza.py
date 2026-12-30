"""Pide a Gemini (parte gratis) que escriba una pieza en código a partir de medidas y colores; el juez la mide y, si no cumple, se la devuelve con las fallas. Máximo 3 intentos.
GEMINI_API_KEY=... python3 pide_pieza.py ficha.json salida/"""
import os, sys, json, re, subprocess, time, urllib.request
AQ = os.path.dirname(os.path.abspath(__file__)); API = 'https://generativelanguage.googleapis.com/v1beta/models/'
MODELOS = os.environ.get('MODELOS', 'gemini-flash-latest,gemini-flash-lite-latest').split(',')
GUIA = '''Escribe en Python UNA pieza para una biblioteca de objetos pintados en 3D. Devuelve SOLO la función dentro de un bloque ```python, sin imports ni texto.
Ya existen estas ayudas (no las definas): math, random, Vector, mn (mn.noise(Vector) da ruido suave de -1 a 1).
- vacio('nombre') -> objeto raíz. Todas las partes llevan padre=raíz y la función devuelve la raíz.
- pintura([colores de sombra a luz en hex], rug=.6 rugosidad, trazo=8 pinceladas por unidad, estira=(1,1,.4), fuerza=.14 cuánto quiebra la luz, varia=.6, sss=.2 luz que atraviesa, coat=0 barniz, metal=0) -> material pintado.
- torno([(radio, alto), ...], material, n=48, padre=o, irregular=.05, sem=0): gira un perfil alrededor del eje z.
- fluido([(radio, alto), ...], 6): suaviza un perfil para torno, pasa por esos puntos.
- esfera(radio, material, (x,y,z), (escala x,y,z), padre=o, ruido=0, fr=1, sem=0)
- caja((ancho,fondo,alto), material, (x,y,z), (rotación en radianes), bisel, padre=o)   # posición y rotación en ese orden
- tubo([(x,y,z), ...], radio, material, padre=o, radios=[multiplicador por punto])
- malla('nombre', vertices, caras, material, padre=o)
Reglas: apoyada en z=0, centrada en x=0,y=0, eje z hacia arriba. Prohibido while, try, clases, archivos. Que se vea pintada a mano por un ilustrador: silueta clara, detalles pequeños, nada de formas perfectas.
'''
def pregunta(tx):
    for m in MODELOS:
        for k in range(3):
            try:
                r = urllib.request.Request(API+m+':generateContent', json.dumps({'contents': [{'parts': [{'text': tx}]}], 'generationConfig': {'temperature': .7}}).encode(), {'Content-Type': 'application/json', 'x-goog-api-key': os.environ['GEMINI_API_KEY']})
                d = json.load(urllib.request.urlopen(r, timeout=180)); return m, ''.join(p.get('text', '') for p in d['candidates'][0]['content']['parts'])
            except Exception as e: print(m, 'no respondió:', getattr(e, 'code', type(e).__name__)); time.sleep(12*(k+1))
    raise SystemExit('Gemini no respondió')
def main(f, sal):
    F = json.load(open(f)); os.makedirs(sal, exist_ok=True); H = []
    base = GUIA+'\nPieza: def %s(%s): %s. %s.\nMedidas que se van a comprobar con un programa:\n%s\nColores de sombra a luz (principales): %s\nDetalles: %s\n' % (F['nombre'], F['args'], F['que'], F['tamano'], '\n'.join('- %s: entre %.2f y %.2f' % (F['explica'][k], *v) for k, v in F['medidas'].items()), ', '.join(F['colores']), '; '.join(F['detalles'])); tx = base
    for i in range(1, 4):
        m, r = pregunta(tx); c = re.search(r'```(?:python)?\s*(.*?)```', r, re.S); src = (c[1] if c else r).strip()+'\n'; p = '%s/%s_%d.py' % (sal, F['nombre'], i); open(p, 'w').write(src)
        e = {k: v for k, v in os.environ.items() if 'KEY' not in k and 'TOKEN' not in k and 'LLAVE' not in k}  # el código de la IA nunca ve las llaves
        q = subprocess.run([sys.executable, AQ+'/prueba_pieza.py', f, p, p+'.json'], env=e, capture_output=True, text=True, timeout=240); J = json.load(open(p+'.json')) if os.path.exists(p+'.json') else dict(pasa=False, fallas=['el juez se cayó: '+q.stderr[-300:]]); H.append(dict(intento=i, modelo=m, **J)); print(i, m, json.dumps(J, ensure_ascii=False))
        if J['pasa']: break
        tx = base+'\nTu versión anterior:\n```python\n%s```\nEl programa encontró estas fallas, corrígelas:\n- %s' % (src, '\n- '.join(J['fallas']))
    json.dump(H, open(sal+'/informe.json', 'w'), ensure_ascii=False, indent=1); return H[-1]['pasa']
if __name__ == '__main__': sys.exit(0 if main(*sys.argv[1:3]) else 3)
