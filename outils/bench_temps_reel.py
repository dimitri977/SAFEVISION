# ============================================================
#  SafeVision — outils/bench_temps_reel.py
#  Mesure la fluidité RÉELLE de l'application (onglet LIVE).
#
#  Lance la vraie fenêtre (hors écran), instrumente la boucle et
#  affiche : rafraîchissements UI/s, images NOUVELLES affichées/s,
#  débit du thread caméra, latence YOLO, CPU et RAM.
#
#  Usage :
#     python outils/bench_temps_reel.py                     # vraie caméra
#     python outils/bench_temps_reel.py --video recordings/xxx.avi
#     python outils/bench_temps_reel.py --duree 120
#
#  --video simule une caméra à 25 fps en rejouant une vidéo en boucle :
#  utile quand la caméra est absente ou figée (ex. « Lien avec Windows »
#  déconnecté → ~1 image/s), qui fausserait la mesure.
#
#  Chaque image caméra reçoit un numéro incrusté dans un coin, relu à
#  l'affichage : on compte exactement les images réellement nouvelles.
#  La base de données est sauvegardée puis restaurée.
# ============================================================
import argparse, builtins, os, runpy, shutil, statistics as st, sys, threading, time

RACINE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
os.chdir(RACINE)
sys.path.insert(0, RACINE)
os.environ["QT_QPA_PLATFORM"] = "offscreen"

ap = argparse.ArgumentParser()
ap.add_argument("--video", help="vidéo rejouée comme caméra à 25 fps")
ap.add_argument("--duree", type=float, default=60, help="secondes de mesure")
ap.add_argument("--chauffe", type=float, default=25, help="secondes de démarrage ignorées")
ARGS = ap.parse_args()
sys.argv = ["main.py"]

DB = os.path.join("data", "safevision.db")
DB_BAK = DB + ".bench_bak"
if os.path.exists(DB):
    shutil.copy2(DB, DB_BAK)

S = {"tick": [], "affiche": [], "inf": [], "cams": [], "n": 0, "t0": None}


def instrumenter():
    import cv2
    import core.camera_manager as cm
    import core.epi_detector as ed
    import ui.live_module as lm

    if ARGS.video:
        src, fps = ARGS.video, 25.0

        class CameraVideo:
            def __init__(self, *a, **k):
                self.c, self.t = cv2.VideoCapture(src), time.perf_counter()
            def isOpened(self): return True
            def read(self):
                self.t += 1 / fps
                d = self.t - time.perf_counter()
                if d > 0: time.sleep(d)
                else: self.t = time.perf_counter()
                r, f = self.c.read()
                if not r:
                    self.c.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    r, f = self.c.read()
                return r, f
            def release(self): self.c.release()
            def get(self, *a): return 0

        class CV2:
            VideoCapture = CameraVideo
            def __getattr__(self, n): return getattr(cv2, n)
        cm.cv2 = CV2()

    # numéro incrusté dans chaque nouvelle image caméra
    etat = {"id": None}
    o_gf = cm.Camera.get_frame
    def get_frame(self):
        f = o_gf(self)
        if f is not None and id(f) != etat["id"]:
            etat["id"] = id(f)
            S["n"] = (S["n"] + 1) % 65536
            f[0:24, 0:24, 0] = S["n"] % 256
            f[0:24, 0:24, 1] = S["n"] // 256
        return f
    cm.Camera.get_frame = get_frame

    o_init = cm.CameraManager.__init__
    def init(self, *a, **k):
        o_init(self, *a, **k)
        S["cams"] = list(self.cameras.values())
    cm.CameraManager.__init__ = init

    # lecture du numéro au moment de l'affichage
    class CV2Live:
        def __getattr__(self, n): return getattr(cv2, n)
        def cvtColor(self, img, code, *a):
            if code == cv2.COLOR_BGR2RGB and S["t0"] and img.shape[0] > 100:
                k = int(img.shape[0] / 720 * 12)
                S["affiche"].append((time.time(), int(img[k, k, 0]) + 256 * int(img[k, k, 1])))
            return cv2.cvtColor(img, code, *a)
    lm.cv2 = CV2Live()

    o_raf = lm.LiveModule.rafraichir
    def rafraichir(self):
        t = time.perf_counter()
        o_raf(self)
        if S["t0"]:
            S["tick"].append((time.time(), (time.perf_counter() - t) * 1000))
    lm.LiveModule.rafraichir = rafraichir

    o_ar = ed.analyser_resultats
    def analyser(frame, res, ms=None):
        if ms is not None and S["t0"]:
            S["inf"].append(ms)
        return o_ar(frame, res, ms)
    ed.analyser_resultats = analyser


def rapport():
    import psutil
    p = psutil.Process()
    time.sleep(ARGS.chauffe)
    p.cpu_percent(None)
    n0, S["t0"] = S["n"], time.time()
    time.sleep(ARGS.duree)
    T = time.time() - S["t0"]
    cpu = p.cpu_percent(None) / psutil.cpu_count()
    ticks = [d for _, d in S["tick"]]
    aff = S["affiche"]
    nouv = sum(1 for i, (_, n) in enumerate(aff) if i == 0 or n != aff[i-1][1])
    cam_fps = [round(c.get_fps(), 1) for c in S["cams"]]
    p95 = sorted(ticks)[int(len(ticks) * .95) - 1] if ticks else 0

    def ligne(nom, val, ok):
        print(f"  {'✅' if ok else '⚠ '} {nom:<32}{val}")

    print("\n" + "=" * 64)
    print(f"  SafeVision — mesure temps réel ({T:.0f} s, "
          f"{'vidéo ' + os.path.basename(ARGS.video) if ARGS.video else 'caméra réelle'})")
    print("=" * 64)
    ligne("Rafraîchissements UI", f"{len(ticks)/T:.1f} /s", len(ticks)/T >= 15)
    if ticks:
        ligne("Durée d'un tick", f"moy {st.mean(ticks):.1f} ms | p95 {p95:.1f} ms", p95 < 40)
    ligne("Thread caméra", f"{cam_fps} img/s", all(f >= 10 for f in cam_fps))
    ligne("Images NOUVELLES affichées", f"{nouv/T:.1f} /s", nouv/T >= 10)
    if S["inf"]:
        ligne("Latence YOLO", f"{st.mean(S['inf']):.0f} ms ({len(S['inf'])/T:.2f} inf/s)",
              st.mean(S["inf"]) < 3000)
    else:
        ligne("Latence YOLO", "aucune inférence", False)
    vm = psutil.virtual_memory()
    ligne("CPU du processus", f"{cpu:.0f} % de la machine", True)
    ligne("RAM", f"{p.memory_info().rss/2**20:.0f} Mo (libre système : {vm.available/2**20:.0f} Mo)",
          vm.available > 500 * 2**20)
    if not ARGS.video and cam_fps and max(cam_fps) < 5:
        print("\n  ℹ  Caméra < 5 img/s : source absente ou figée ? "
              "Relance avec --video recordings/<fichier>.avi")
    print("=" * 64, flush=True)
    if os.path.exists(DB_BAK):
        shutil.move(DB_BAK, DB)
    os._exit(0)


_import = builtins.__import__
def _hook(name, *a, **k):
    mod = _import(name, *a, **k)
    if name == "ui.main_window" and not S.get("ok"):
        S["ok"] = True
        instrumenter()
    return mod
builtins.__import__ = _hook

threading.Thread(target=rapport, daemon=True).start()
runpy.run_path("main.py", run_name="__main__")
