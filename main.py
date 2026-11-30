# ============================================================
#  SafeVision — main.py  v2.8
#  Ordre absolu :
#  1. torch/lib  → add_dll_directory  (c10.dll + dépendances)
#  2. Qt6/bin    → add_dll_directory  (QtCore.dll etc.)
#  3. PyQt6 import
#  4. matplotlib
#  5. App
# ============================================================
import sys, os, ctypes, types

os.chdir(os.path.dirname(os.path.abspath(__file__)))

# Les messages console contiennent des émojis (✅ ⚠ ❌) : sur une console
# Windows en cp1252 (ou sortie redirigée) print() lèverait UnicodeEncodeError.
for _flux in (sys.stdout, sys.stderr):
    try:
        _flux.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# sys.executable = .venv\Scripts\python.exe
# venv_root doit être .venv\ (pas .venv\Scripts\)
_exe      = os.path.abspath(sys.executable)
_scripts  = os.path.dirname(_exe)              # .venv\Scripts\
venv_root = os.path.dirname(_scripts)          # .venv\
# Vérifier que c'est bien un venv (contient Lib\site-packages)
if not os.path.isdir(os.path.join(venv_root, "Lib", "site-packages")):
    venv_root = _scripts  # fallback si layout différent


def _preload_dir(folder, dlls=None):
    """
    Enregistre folder comme répertoire de recherche DLL (Python 3.8+)
    et précharge optionnellement des DLLs spécifiques via ctypes.
    """
    if not os.path.isdir(folder):
        return False
    folder = os.path.abspath(folder)
    # Méthode 1 : add_dll_directory (la plus fiable sur Win 3.8+)
    if hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(folder)
        except Exception:
            pass
    # Méthode 2 : PATH (fallback pour les chargeurs tiers)
    os.environ["PATH"] = folder + os.pathsep + os.environ.get("PATH", "")
    # Méthode 3 : ctypes.WinDLL (précharge explicitement)
    if dlls:
        for dll in dlls:
            p = os.path.join(folder, dll)
            if os.path.exists(p):
                try:
                    ctypes.WinDLL(p)
                except Exception:
                    pass
    return True


# ── ÉTAPE 1 : torch/lib EN PREMIER ──────────────────────
# c10.dll dépend de asmjit.dll, fbgemm.dll, etc.
# tous dans le même dossier — il faut l'enregistrer entier
torch_lib = os.path.join(venv_root, "Lib", "site-packages", "torch", "lib")
if _preload_dir(torch_lib, ["c10.dll", "torch_cpu.dll", "torch.dll"]):
    print(f"✅ torch/lib enregistré")
else:
    print(f"⚠  torch/lib introuvable : {torch_lib}")

# ── ÉTAPE 2 : Qt6/bin ────────────────────────────────────
qt_bin = os.path.join(venv_root, "Lib", "site-packages", "PyQt6", "Qt6", "bin")
if _preload_dir(qt_bin, ["Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll"]):
    print(f"✅ Qt6/bin enregistré")

# ── ÉTAPE 3 : PyQt6 ──────────────────────────────────────
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui     import QIcon
from PyQt6.QtCore    import QtMsgType, qInstallMessageHandler

# Silencer QFont::setPixelSize warnings
def _qt_msg(t, ctx, msg):
    if "setPixelSize" in msg or "Pixel size" in msg:
        return
    if t in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
        print(f"Qt {'⚠' if t==QtMsgType.QtWarningMsg else '❌'} {msg}")

qInstallMessageHandler(_qt_msg)
os.environ.setdefault("QT_FONT_DPI", "96")
os.environ.setdefault("QT_SCALE_FACTOR", "1")

# ── ÉTAPE 4 : Pré-charger ultralytics AVANT le stub IPython ─
try:
    import torch as _torch
    _orig_torch_load = _torch.load
    def _safe_torch_load(*a, **kw):
        kw.setdefault("weights_only", False)
        return _orig_torch_load(*a, **kw)
    _torch.load = _safe_torch_load

    # Importer TOUS les sous-modules ultralytics maintenant
    import ultralytics.nn.modules.conv
    import ultralytics.nn.modules.block
    import ultralytics.nn.modules.head
    import ultralytics.nn.tasks
    from ultralytics import YOLO as _YOLO_cls

    # Stocker sous une clé dédiée — accessible sans réimport
    import sys as _sys
    _sys.modules["_safevision_yolo"] = type(
        "_yolo_mod", (), {"YOLO": _YOLO_cls})()
    print("✅ ultralytics pré-chargé")
except Exception as _ue:
    print(f"⚠  ultralytics : {_ue}")

# ── ÉTAPE 4b : OpenCV mono-thread ────────────────────────
# OpenCV et PyTorch ont chacun leur pool de threads. Sur un CPU 2 cœurs
# ils se battent : une convolution YOLO attend son thread le plus lent.
# Mesuré (vidéo 25 fps) : latence YOLO 7,6 s → 3,4 s, affichage 10 → 14 img/s.
# Les opérations OpenCV de l'appli (resize, cvtColor, Haar) sont petites.
try:
    import cv2 as _cv2
    _cv2.setNumThreads(1)
except Exception:
    pass

# ── ÉTAPE 5 : IPython stub + matplotlib ──────────────────
# FORCER le remplacement — setdefault ne suffit pas si IPython
# a déjà été partiellement chargé par une autre lib
_ipy = types.ModuleType("IPython")
_ipy.version_info = (9, 0, 0)
_ipy.get_ipython  = lambda: None
_disp = types.ModuleType("IPython.display")
_disp.display = _disp.clear_output = lambda *a, **k: None
_ipy.display = _disp
sys.modules["IPython"]         = _ipy
sys.modules["IPython.display"] = _disp

import matplotlib
matplotlib.use("QtAgg")
matplotlib.rcParams.update({
    "font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9,
    "xtick.labelsize": 8, "ytick.labelsize": 8,
    "font.family": "DejaVu Sans", "figure.dpi": 96,
})

# ── ÉTAPE 5 : Dossiers + DB ──────────────────────────────
for d in ["data", "data/faces", "models", "data/exports",
          "recordings", "captures",
          "assets/sounds", "assets/icons", "assets/fonts"]:
    os.makedirs(d, exist_ok=True)

from core.database import initialiser_base
initialiser_base()

# ── ÉTAPE 6 : Lancer l'app ───────────────────────────────
from ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("SafeVision")
    app.setApplicationVersion("2.2.0")
    app.setOrganizationName("IUC — Institut Universitaire de la Côte")
    icon_path = os.path.join("assets", "icons", "safevision.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()