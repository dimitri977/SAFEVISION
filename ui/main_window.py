# ============================================================
#  SafeVision — ui/main_window.py  v2.3
# ============================================================
import os, cv2, datetime
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QStackedWidget, QMessageBox
)
from PyQt6.QtCore import Qt, QTimer, QTime
from ui.live_module           import LiveModule
from ui.analyse_module        import AnalyseModule
from ui.alertes_module        import AlertesModule
from ui.dashboard_module      import DashboardModule
from ui.enregistrement_module import EnregistrementModule
from core.camera_manager      import CameraManager
from core.epi_detector        import EPIDetector
from core.alert_manager       import AlertManager
from core.face_manager        import FaceManager
from core.compliance_engine   import ComplianceEngine
from core.database            import get_alertes

BG     = "#0a0c0f"
BG2    = "#0f1217"
BORDER = "#1e2d3d"
AMBER  = "#f59e0b"
MONO   = "font-family:'Courier New',monospace;"

STYLE_GLOBAL = (f"QMainWindow,QWidget{{background:{BG};color:#e2e8f0;"
                f"font-family:'Segoe UI',sans-serif;}}")

NAV_NORMAL = """QPushButton{
    background:transparent;border:none;border-radius:8px;
    color:#475569;font-size:8px;font-weight:700;
    padding:6px 2px;letter-spacing:1px;}
QPushButton:hover{background:#151921;color:#94a3b8;}"""

NAV_ACTIVE = """QPushButton{
    background:rgba(245,158,11,0.15);border:none;border-radius:8px;
    color:#f59e0b;font-size:8px;font-weight:700;
    padding:6px 2px;letter-spacing:1px;}"""

BTN_BELL = """QPushButton{background:transparent;border:1px solid #2a3a4d;
    border-radius:4px;color:#94a3b8;font-size:11px;font-weight:600;padding:5px 12px;}
QPushButton:hover{border-color:#ef4444;color:#ef4444;background:rgba(239,68,68,0.08);}"""

BTN_GHOST = """QPushButton{background:transparent;border:1px solid #2a3a4d;
    border-radius:4px;color:#94a3b8;font-size:11px;font-weight:600;padding:5px 12px;}
QPushButton:hover{border-color:#f59e0b;color:#f59e0b;background:rgba(245,158,11,0.08);}"""

BTN_AMBER = """QPushButton{background:#f59e0b;border:none;border-radius:4px;
    color:#0a0c0f;font-size:11px;font-weight:700;padding:5px 12px;}
QPushButton:hover{background:#fbbf24;}"""

BTN_AMBER_ON = """QPushButton{background:#ef4444;border:none;border-radius:4px;
    color:#fff;font-size:11px;font-weight:700;padding:5px 12px;}
QPushButton:hover{background:#dc2626;}"""


class NavButton(QPushButton):
    def __init__(self, icon, label):
        super().__init__(f"{icon}\n{label}")
        self.setFixedSize(72, 58)       # ← plus large pour éviter la troncature
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(NAV_NORMAL)

    def set_active(self, active):
        self.setStyleSheet(NAV_ACTIVE if active else NAV_NORMAL)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SafeVision — Système de Détection EPI v2.1.0")
        self.setMinimumSize(1366, 800)
        self.setStyleSheet(STYLE_GLOBAL)

        self.camera_manager    = CameraManager()
        self.epi_detector      = EPIDetector()
        self.alert_manager     = AlertManager()
        self.face_manager      = FaceManager()
        self.compliance_engine = ComplianceEngine(self.alert_manager, self.face_manager)
        self._fps_frames    = 0
        self._recording     = False
        self._video_writers = {}

        self._build_ui()
        self.camera_manager.demarrer_toutes()

        self.timer = QTimer()
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)  # ~30 Hz réels sous Windows
        self.timer.timeout.connect(self._tick)
        self.timer.start(33)

        self.timer_clock = QTimer()
        self.timer_clock.timeout.connect(self._update_clock)
        self.timer_clock.start(1000)
        self._update_clock()

        self.timer_stats = QTimer()
        self.timer_stats.timeout.connect(self._update_topbar_stats)
        self.timer_stats.start(1000)

    # ─── BUILD ──────────────────────────────────────────

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        v.addWidget(self._build_topbar())
        body = QWidget()
        h = QHBoxLayout(body)
        h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        h.addWidget(self._build_sidebar())
        h.addWidget(self._build_content(), 1)
        v.addWidget(body, 1)

    def _build_topbar(self):
        bar = QWidget(); bar.setFixedHeight(52)
        bar.setStyleSheet(f"background:{BG2};border-bottom:1px solid {BORDER};")
        h = QHBoxLayout(bar); h.setContentsMargins(16,0,20,0); h.setSpacing(12)

        lgo = QLabel("⬡"); lgo.setStyleSheet(f"color:{AMBER};font-size:28px;")
        nm  = QLabel("SAFEVISION")
        nm.setStyleSheet(f"color:{AMBER};font-size:17px;font-weight:800;letter-spacing:3px;")
        sub = QLabel("SYSTÈME DE DÉTECTION EPI v2.1.0")
        sub.setStyleSheet(f"color:#475569;font-size:8px;letter-spacing:1px;{MONO}")
        col = QVBoxLayout(); col.setSpacing(0)
        col.addWidget(nm); col.addWidget(sub)
        h.addWidget(lgo); h.addLayout(col); h.addStretch()

        def pill(color, text):
            l = QLabel(f"● {text}")
            l.setStyleSheet(f"color:{color};background:{BG2};border:1px solid {BORDER};"
                            f"border-radius:3px;padding:4px 10px;{MONO}font-size:11px;")
            return l

        # Indicateur modèle chargé/non chargé
        model_ok    = self.epi_detector.modele_charge
        model_color = "#10b981" if model_ok else "#ef4444"
        model_txt   = "MODÈLE ACTIF" if model_ok else "MODÈLE ABSENT"
        h.addWidget(pill(model_color, model_txt))
        h.addWidget(pill("#10b981", "1 CAMÉRA"))
        self.pill_alerts = pill(AMBER, "0 ALERTES")
        h.addWidget(self.pill_alerts)
        self.pill_fps = pill("#10b981", "-- FPS")
        h.addWidget(self.pill_fps)
        h.addSpacing(16)
        self.clock_lbl = QLabel("--:--:--")
        self.clock_lbl.setStyleSheet(
            f"color:{AMBER};{MONO}font-size:17px;font-weight:800;letter-spacing:2px;")
        h.addWidget(self.clock_lbl)
        return bar

    def _build_sidebar(self):
        sb = QWidget(); sb.setFixedWidth(82)   # ← 82px au lieu de 72px
        sb.setStyleSheet(f"background:{BG2};border-right:1px solid {BORDER};")
        v = QVBoxLayout(sb)
        v.setContentsMargins(4,14,4,14); v.setSpacing(4)
        v.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.nav_btns = []
        for icon, lbl, idx in [("📷","LIVE",0),("🔍","ANALYSE",1),
                                 ("🔔","ALERTES",2),("📊","STATS",3),
                                 ("👤","OPÉRATEURS",4)]:
            b = NavButton(icon, lbl)
            b.clicked.connect(lambda _, i=idx: self._switch(i))
            self.nav_btns.append(b)
            v.addWidget(b, alignment=Qt.AlignmentFlag.AlignHCenter)

        v.addStretch()
        sep = QWidget(); sep.setFixedSize(60, 1)
        sep.setStyleSheet(f"background:{BORDER};")
        v.addWidget(sep, alignment=Qt.AlignmentFlag.AlignHCenter)
        v.addSpacing(4)
        cfg = NavButton("⚙", "CONFIG")
        cfg.clicked.connect(self._open_config)
        v.addWidget(cfg, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.nav_btns[0].set_active(True)
        return sb

    def _build_content(self):
        c = QWidget(); c.setStyleSheet(f"background:{BG};")
        v = QVBoxLayout(c)
        v.setContentsMargins(0,0,0,0); v.setSpacing(0)

        ph = QWidget(); ph.setFixedHeight(50)
        ph.setStyleSheet(f"background:{BG2};border-bottom:1px solid {BORDER};")
        ph_h = QHBoxLayout(ph); ph_h.setContentsMargins(20,0,16,0); ph_h.setSpacing(10)

        self.panel_title = QLabel("SURVEILLANCE EN TEMPS RÉEL")
        self.panel_title.setStyleSheet(
            "color:#e2e8f0;font-size:15px;font-weight:700;letter-spacing:1px;")
        self.panel_tag = QLabel("LIVE")
        self.panel_tag.setStyleSheet(
            f"color:{AMBER};background:rgba(245,158,11,0.12);"
            f"border:1px solid rgba(245,158,11,0.25);border-radius:3px;"
            f"padding:2px 8px;{MONO}font-size:10px;letter-spacing:1px;font-weight:700;")
        ph_h.addWidget(self.panel_title)
        ph_h.addWidget(self.panel_tag)
        ph_h.addStretch()

        for txt, style, slot in [
            ("🔔  TEST ALERTE",  BTN_BELL,  self._test_alerte),
            ("⬇  EXPORTER",     BTN_GHOST, self._exporter),
            ("▶  ENREGISTRER",  BTN_AMBER, self._toggle_enregistrement),
        ]:
            btn = QPushButton(txt); btn.setStyleSheet(style)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(slot)
            ph_h.addWidget(btn)
            if "ENREGISTRER" in txt:
                self.btn_rec = btn
        v.addWidget(ph)

        self.stack = QStackedWidget()
        self.live_module           = LiveModule(self.camera_manager, self.epi_detector,
                                               self.alert_manager, self.face_manager)
        self.analyse_module        = AnalyseModule(self.epi_detector, self.alert_manager)
        self.alertes_module        = AlertesModule()
        self.dashboard_module      = DashboardModule()
        self.enregistrement_module = EnregistrementModule(self.camera_manager,
                                                           self.face_manager)
        self.stack.addWidget(self.live_module)           # 0
        self.stack.addWidget(self.analyse_module)        # 1
        self.stack.addWidget(self.alertes_module)        # 2
        self.stack.addWidget(self.dashboard_module)      # 3
        self.stack.addWidget(self.enregistrement_module) # 4
        v.addWidget(self.stack, 1)
        return c

    # ─── NAVIGATION ─────────────────────────────────────

    SCREENS = {
        0: ("SURVEILLANCE EN TEMPS RÉEL", "LIVE"),
        1: ("ANALYSE IMAGE / VIDÉO",       "ANALYSE"),
        2: ("JOURNAL DES ALERTES",         "HISTORIQUE"),
        3: ("TABLEAU DE BORD STATISTIQUE", "STATS"),
        4: ("GESTION DES OPÉRATEURS",      "OPÉRATEURS"),
    }

    def _switch(self, idx):
        self.stack.setCurrentIndex(idx)
        for i, b in enumerate(self.nav_btns):
            b.set_active(i == idx)
        t, tag = self.SCREENS.get(idx, ("",""))
        self.panel_title.setText(t); self.panel_tag.setText(tag)
        if idx == 2: self.alertes_module.rafraichir()
        elif idx == 3: self.dashboard_module.rafraichir()

    # ─── ACTIONS ────────────────────────────────────────

    def _test_alerte(self):
        from core.database import sauvegarder_alerte
        sauvegarder_alerte("CRITIQUE", "Helmet", camera_id=1)
        self.alertes_module.rafraichir()
        QMessageBox.information(self, "Test Alerte",
            "✅ Alerte test générée !\nType : CRITIQUE — Helmet\n"
            "Consultez le Journal des Alertes.")

    def _exporter(self):
        try:
            from reports.report_generator import ReportGenerator
            chemin = ReportGenerator().generer_rapport_dashboard()
            QMessageBox.information(self, "Export", f"✅ PDF exporté :\n{chemin}")
        except Exception as e:
            QMessageBox.warning(self, "Export", f"❌ {e}")

    def _toggle_enregistrement(self):
        if not self._recording:
            os.makedirs("recordings", exist_ok=True)
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            started = 0
            for cam_id in self.camera_manager.get_ids():
                frame = self.camera_manager.get_frame(cam_id)
                if frame is not None:
                    h, w = frame.shape[:2]
                    path   = f"recordings/safevision_{cam_id}_{ts}.avi"
                    writer = cv2.VideoWriter(
                        path, cv2.VideoWriter_fourcc(*"XVID"), 20.0, (w, h))
                    self._video_writers[cam_id] = (writer, path)
                    started += 1
            if started == 0:
                QMessageBox.warning(self, "Enregistrer",
                    "⚠ Aucune caméra disponible.")
                return
            self._recording = True
            self.btn_rec.setText("⏹  ARRÊTER")
            self.btn_rec.setStyleSheet(BTN_AMBER_ON)
            self.live_module.set_recording(True)
        else:
            paths = []
            for _, (writer, path) in self._video_writers.items():
                writer.release(); paths.append(path)
            self._video_writers.clear()
            self._recording = False
            self.btn_rec.setText("▶  ENREGISTRER")
            self.btn_rec.setStyleSheet(BTN_AMBER)
            self.live_module.set_recording(False)
            if paths:
                QMessageBox.information(self, "Enregistrement terminé",
                    f"✅ {len(paths)} vidéo(s) sauvegardée(s) :\n" + "\n".join(paths))

    def _open_config(self):
        QMessageBox.information(self, "Configuration SafeVision",
            "⚙  Configuration SafeVision v2.1.0\n\n"
            f"Modèle YOLO  : {'✅ Chargé' if self.epi_detector.modele_charge else '❌ Non chargé — installe PyTorch CPU'}\n"
            "Caméra       : CAM-01 (index 0)\n"
            "Seuil conf.  : 0.5\n\n"
            "Zones :\n"
            "  • entree     → Helmet, Vest\n"
            "  • soudure    → Helmet, Vest, Gloves, Glasses\n"
            "  • chimique   → Helmet, Vest, Gloves, Mask, Ear Protection\n"
            "  • logistique → Helmet, Vest, Safety Shoes\n\n"
            "PyTorch manquant ? Lance :\n"
            "pip uninstall torch torchvision -y\n"
            "pip install torch torchvision --index-url "
            "https://download.pytorch.org/whl/cpu")

    # ─── TIMERS ─────────────────────────────────────────

    def _update_clock(self):
        self.clock_lbl.setText(QTime.currentTime().toString("hh:mm:ss"))

    def _update_topbar_stats(self):
        fps = self._fps_frames; self._fps_frames = 0
        c_fps = "#10b981" if fps >= 20 else AMBER if fps >= 10 else "#ef4444"
        self.pill_fps.setStyleSheet(
            f"color:{c_fps};background:{BG2};border:1px solid {BORDER};"
            f"border-radius:3px;padding:4px 10px;{MONO}font-size:11px;")
        self.pill_fps.setText(f"● {fps} FPS")

        from datetime import datetime
        alertes = get_alertes(limite=500)
        today   = datetime.now().strftime("%Y-%m-%d")
        n       = sum(1 for a in alertes if str(a["date"]) == today)
        ac      = "#ef4444" if n > 10 else AMBER if n > 0 else "#10b981"
        self.pill_alerts.setStyleSheet(
            f"color:{ac};background:{BG2};border:1px solid {BORDER};"
            f"border-radius:3px;padding:4px 10px;{MONO}font-size:11px;")
        self.pill_alerts.setText(f"● {n} ALERTE{'S' if n!=1 else ''}")

    def _tick(self):
        self._fps_frames += 1
        if self._recording:
            for cam_id, (writer, _) in self._video_writers.items():
                frame = self.camera_manager.get_frame(cam_id)
                if frame is not None: writer.write(frame)
        if self.stack.currentIndex() == 0:
            self.live_module.rafraichir()

    def closeEvent(self, e):
        if self._recording:
            for _, (writer, _) in self._video_writers.items():
                writer.release()
        self.timer.stop(); self.timer_clock.stop(); self.timer_stats.stop()
        self.epi_detector.arreter()
        self.face_manager.arreter()
        self.camera_manager.arreter_toutes()
        e.accept()