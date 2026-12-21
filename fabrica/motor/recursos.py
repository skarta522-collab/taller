"""21-dic: contador y freno de recursos (temas/recursos.json). Antes de usar algo que tiene cupo o que puede cobrar,
el código llama puede("nombre"); al usarlo, contar("nombre", n, usd). Al 90 % del cupo diario o del tope de pago,
puede() dice que no y el trabajador pasa al siguiente gratis o espera. Lo que está apagado nunca se usa."""
import glob, json, os, time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAN = os.path.join(RAIZ, "temas", "recursos.json")
USO = os.path.join(RAIZ, "temas", "uso_recursos")


def plan():
    try: return json.load(open(PLAN))
    except Exception: return {"gratis": [], "pago_barato": [], "tope_pago_usd_mes": 0}  # noqa: BLE001


def _item(nombre):
    P = plan()
    return next((x for x in P.get("gratis", []) + P.get("pago_barato", []) if x["nombre"] == nombre), None), P


def usado(nombre, desde):
    n = usd = 0.0
    for f in glob.glob(os.path.join(USO, "*.json")):
        try:
            for r in json.load(open(f)):
                if r["r"] == nombre and r["t"] >= desde: n += r.get("n", 1); usd += r.get("usd", 0)
        except Exception: pass  # noqa: BLE001
    return n, usd


def puede(nombre, n=1, usd=0.0):
    it, P = _item(nombre)
    if not it or not it.get("encendido"): return False
    if nombre in P.get("pago_apagado", []): return False
    freno = P.get("freno_porcentaje", 90) / 100
    hoy = time.time() - 86400; mes = time.time() - 30 * 86400
    if it.get("limite_diario") and usado(nombre, hoy)[0] + n > it["limite_diario"] * freno: return False
    if it.get("tope_usd_mes") is not None:
        total_pago = sum(usado(x["nombre"], mes)[1] for x in P.get("pago_barato", []))
        if usado(nombre, mes)[1] + usd > it["tope_usd_mes"] * freno or total_pago + usd > P.get("tope_pago_usd_mes", 0) * freno: return False
    return True


def contar(nombre, n=1, usd=0.0):
    os.makedirs(USO, exist_ok=True)
    f = os.path.join(USO, time.strftime("%Y-%m-%d") + "_" + os.environ.get("GITHUB_RUN_ID", "local") + ".json")
    R = json.load(open(f)) if os.path.exists(f) else []
    R.append({"r": nombre, "n": n, "usd": usd, "t": int(time.time())}); json.dump(R, open(f, "w"))
