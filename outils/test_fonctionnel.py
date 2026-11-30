# ============================================================
#  SafeVision — outils/test_fonctionnel.py
#  Test de bout en bout de la vraie application (hors écran) :
#  parcourt les 5 onglets, vérifie que l'aperçu Enregistrement ne
#  tourne que s'il est visible, analyse une image du dataset (TTA),
#  génère PDF + CSV, et échoue sur toute exception Qt non gérée.
#
#  Usage : python outils/test_fonctionnel.py   (code retour 0 = succès)
#  La base data/safevision.db est sauvegardée puis restaurée.
# ============================================================
import sys, os, runpy, threading, time, traceback, glob, shutil, tempfile, atexit
RACINE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
os.chdir(RACINE)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, RACINE); sys.argv = ["main.py"]
DB = os.path.join("data", "safevision.db")
if os.path.exists(DB):
    shutil.copy2(DB, DB + ".test_bak")
def _restaurer():
    if os.path.exists(DB + ".test_bak"):
        shutil.move(DB + ".test_bak", DB)
ERREURS = []
_hook_orig = sys.excepthook
sys.excepthook = lambda t, v, tb: (ERREURS.append("".join(traceback.format_exception(t, v, tb))), _hook_orig(t, v, tb))
import builtins
_imp = builtins.__import__
def hook(name, *a, **k):
    m = _imp(name, *a, **k)
    if name == "ui.main_window" and not getattr(hook, "ok", False):
        hook.ok = True
        mw = m.MainWindow
        o = mw.__init__
        def init(self, *a, **k):
            o(self, *a, **k)
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(15000, lambda: scenario(self))
        mw.__init__ = init
    return m
builtins.__import__ = hook

def ok(nom, cond, info=""):
    print(f"  {'✅' if cond else '❌'} {nom} {info}", flush=True)
    if not cond: ERREURS.append(nom)

def scenario(win):
    from PyQt6.QtWidgets import QApplication
    import cv2
    def pause(s):
        t = time.time()
        while time.time() - t < s: QApplication.processEvents(); time.sleep(0.01)
    print("\n=== TEST FONCTIONNEL ===", flush=True)
    enr = win.enregistrement_module
    ok("Enregistrement : aperçu arrêté hors onglet", not enr._timer_cam.isActive())
    for idx, nom in [(1,"Analyse"),(2,"Alertes"),(3,"Dashboard"),(4,"Enregistrement"),(0,"Live")]:
        try:
            win._switch(idx); pause(3)
            ok(f"Onglet {nom}", True)
            if idx == 4: ok("Enregistrement : aperçu actif quand visible", enr._timer_cam.isActive())
            if idx == 0: ok("Enregistrement : aperçu arrêté en quittant", not enr._timer_cam.isActive())
        except Exception as e:
            ok(f"Onglet {nom}", False, repr(e))
    # Analyse d'une vraie image (TTA)
    imgs = [f for f in glob.glob("dataset/images/test/*.jpg")]
    img = cv2.imread(imgs[3]); t = time.time()
    fa, dets = win.epi_detector.detecter(img)
    ok("Analyse image (TTA)", fa is not None and isinstance(dets, list),
       f"→ {len(dets)} détections en {time.time()-t:.1f} s : {sorted(set(d['classe'] for d in dets))}")
    # Rapports
    d = tempfile.mkdtemp()
    try:
        from reports.report_generator import ReportGenerator
        rg = ReportGenerator(d)
        p = rg.generer_rapport_dashboard(); c1 = rg.exporter_alertes_csv(); c2 = rg.exporter_operateurs_csv()
        ok("Rapport PDF", os.path.getsize(p) > 1000, f"({os.path.getsize(p)} o)")
        ok("Exports CSV", os.path.exists(c1) and os.path.exists(c2))
    except Exception as e:
        ok("Rapports", False, repr(e))
    shutil.rmtree(d, ignore_errors=True)
    ok("Aucune exception Qt non gérée", not [e for e in ERREURS if "Traceback" in e])
    for e in ERREURS: print(e[:800])
    print("=== FIN :", "SUCCÈS" if not ERREURS else f"{len(ERREURS)} ÉCHEC(S)", "===", flush=True)
    _restaurer()
    os._exit(0 if not ERREURS else 1)

runpy.run_path("main.py", run_name="__main__")
