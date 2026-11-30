# ============================================================
#  SafeVision — ui/analyse_module.py  v2.2
#  Bouton Parcourir visible + drag-drop + stats temps réel
# ============================================================
import os, cv2, time
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QPushButton, QFrame, QFileDialog, QProgressBar
)
from PyQt6.QtCore  import Qt, QThread, pyqtSignal
from PyQt6.QtGui   import QImage, QPixmap, QDragEnterEvent, QDropEvent

BG     = "#0a0c0f"
BG2    = "#0f1217"
BG3    = "#151921"
BORDER = "#1e2d3d"
AMBER  = "#f59e0b"
GREEN  = "#10b981"
RED    = "#ef4444"
BLUE   = "#3b82f6"
MONO   = "font-family:'Courier New',monospace;"

EPI_LIST = [
    ("Casque",   "Helmet",  AMBER),
    ("Gilet",    "Vest",    GREEN),
    ("Gants",    "Gloves",  RED),
    ("Masque",   "Mask",    GREEN),
    ("Lunettes", "Glasses", AMBER),
]

BTN_IMPORT = f"""QPushButton{{
    background:{AMBER};border:none;border-radius:6px;
    color:#0a0c0f;font-size:13px;font-weight:700;padding:12px 28px;}}
QPushButton:hover{{background:#fbbf24;}}"""

BTN_GHOST = f"""QPushButton{{
    background:transparent;border:1px solid #2a3a4d;border-radius:4px;
    color:#94a3b8;font-size:11px;font-weight:600;padding:6px 14px;}}
QPushButton:hover{{border-color:{AMBER};color:{AMBER};background:rgba(245,158,11,0.06);}}"""


class AnalyseWorker(QThread):
    """Worker thread pour l'analyse sans bloquer l'UI."""
    finished = pyqtSignal(object, object, float)  # (frame_ann, detections, ms)

    def __init__(self, epi_detector, frame):
        super().__init__()
        self.epi_detector = epi_detector
        self.frame        = frame

    def run(self):
        t0 = time.time()
        frame_ann, detections = self.epi_detector.detecter(self.frame)
        ms = (time.time() - t0) * 1000
        self.finished.emit(frame_ann, detections, ms)


class DropArea(QWidget):
    """Zone de dépôt avec flèche + texte + bouton Parcourir."""
    file_selected = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setStyleSheet(
            f"background:{BG2};border:2px dashed #2a3a4d;border-radius:8px;")
        self.setMinimumHeight(200)

        v = QVBoxLayout(self)
        v.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.setSpacing(12)

        icon_lbl = QLabel("⬆")
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setStyleSheet(f"color:#2a3a4d;font-size:40px;border:none;background:transparent;")

        title_lbl = QLabel("Déposer une image ou une vidéo")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_lbl.setStyleSheet(f"color:#94a3b8;font-size:14px;font-weight:600;border:none;background:transparent;")

        sub_lbl = QLabel("ou cliquer sur le bouton ci-dessous pour parcourir")
        sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub_lbl.setStyleSheet(f"color:#475569;font-size:11px;{MONO}border:none;background:transparent;")

        # Formats supportés en badges
        formats_row = QHBoxLayout()
        formats_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        formats_row.setSpacing(6)
        for fmt in [".jpg", ".png", ".mp4", ".avi", ".mov"]:
            f_lbl = QLabel(fmt)
            f_lbl.setStyleSheet(
                f"color:{BLUE};background:rgba(59,130,246,0.1);"
                f"border:1px solid rgba(59,130,246,0.3);border-radius:3px;"
                f"padding:2px 8px;font-size:10px;{MONO}font-weight:700;")
            formats_row.addWidget(f_lbl)

        # Bouton principal "Parcourir"
        self.btn_browse = QPushButton("📁   PARCOURIR LES FICHIERS")
        self.btn_browse.setStyleSheet(BTN_IMPORT)
        self.btn_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_browse.setFixedWidth(260)
        self.btn_browse.clicked.connect(self._browse)

        v.addWidget(icon_lbl)
        v.addWidget(title_lbl)
        v.addWidget(sub_lbl)
        frm_w = QWidget(); frm_w.setStyleSheet("background:transparent;")
        fh = QHBoxLayout(frm_w); fh.setAlignment(Qt.AlignmentFlag.AlignCenter)
        fh.addLayout(formats_row)
        v.addWidget(frm_w)
        v.addWidget(self.btn_browse, alignment=Qt.AlignmentFlag.AlignHCenter)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Ouvrir un fichier",
            os.path.expanduser("~"),
            "Images & Vidéos (*.jpg *.jpeg *.png *.bmp *.mp4 *.avi *.mov)")
        if path:
            self.file_selected.emit(path)

    def dragEnterEvent(self, e: QDragEnterEvent):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self.setStyleSheet(
                f"background:rgba(245,158,11,0.06);border:2px dashed {AMBER};border-radius:8px;")

    def dragLeaveEvent(self, e):
        self.setStyleSheet(
            f"background:{BG2};border:2px dashed #2a3a4d;border-radius:8px;")

    def dropEvent(self, e: QDropEvent):
        self.setStyleSheet(
            f"background:{BG2};border:2px dashed #2a3a4d;border-radius:8px;")
        urls = e.mimeData().urls()
        if urls:
            self.file_selected.emit(urls[0].toLocalFile())


class AnalyseModule(QWidget):
    def __init__(self, epi_detector, alert_manager):
        super().__init__()
        self.epi_detector  = epi_detector
        self.alert_manager = alert_manager
        self._worker       = None
        self._last_frame   = None
        self._build()

    def _build(self):
        self.setStyleSheet(f"background:{BG};")
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        # ── Zone principale ──────────────────────────────
        main = QWidget(); main.setStyleSheet(f"background:{BG};")
        mv = QVBoxLayout(main)
        mv.setContentsMargins(16, 16, 8, 16)
        mv.setSpacing(12)

        # Drop area
        self.drop_area = DropArea()
        self.drop_area.file_selected.connect(self._analyser_fichier)
        mv.addWidget(self.drop_area)

        # Barre de progression (cachée par défaut)
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(4)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 0)  # mode indéterminé
        self.progress_bar.setStyleSheet(
            f"QProgressBar{{background:{BG3};border:none;border-radius:2px;}}"
            f"QProgressBar::chunk{{background:{AMBER};border-radius:2px;}}")
        self.progress_bar.setVisible(False)
        mv.addWidget(self.progress_bar)

        # Résultat
        result_card = QFrame()
        result_card.setStyleSheet(f"background:{BG2};border:1px solid {BORDER};border-radius:6px;")
        rv = QVBoxLayout(result_card)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(0)

        # Header résultat
        rh_bar = QWidget()
        rh_bar.setFixedHeight(36)
        rh_bar.setStyleSheet(f"background:{BG3};border-bottom:1px solid {BORDER};border-radius:6px 6px 0 0;")
        rh = QHBoxLayout(rh_bar); rh.setContentsMargins(14, 0, 14, 0)
        self.result_fname = QLabel("Aucune analyse — déposez ou importez un fichier")
        self.result_fname.setStyleSheet(f"color:#475569;font-size:11px;{MONO}")
        self.result_badge = QLabel("")
        self.result_badge.setStyleSheet("font-size:0px;")
        rh.addWidget(self.result_fname); rh.addStretch(); rh.addWidget(self.result_badge)
        rv.addWidget(rh_bar)

        # Image résultat
        self.result_img = QLabel()
        self.result_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result_img.setMinimumHeight(260)
        self.result_img.setStyleSheet(f"background:{BG3};color:#2a3a4d;font-size:12px;")
        self.result_img.setText("Aucune image analysée")
        rv.addWidget(self.result_img, 1)

        # Boutons action sous le résultat
        btn_row = QWidget()
        btn_row.setStyleSheet(f"background:{BG3};border-top:1px solid {BORDER};border-radius:0 0 6px 6px;")
        bh = QHBoxLayout(btn_row); bh.setContentsMargins(14, 8, 14, 8); bh.setSpacing(8)
        self.btn_reanalyser = QPushButton("🔄  Ré-analyser")
        self.btn_reanalyser.setStyleSheet(BTN_GHOST)
        self.btn_reanalyser.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reanalyser.clicked.connect(self._reanalyser)
        self.btn_reanalyser.setEnabled(False)
        btn_save = QPushButton("💾  Sauvegarder résultat")
        btn_save.setStyleSheet(BTN_GHOST)
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.clicked.connect(self._sauvegarder)
        bh.addWidget(self.btn_reanalyser); bh.addWidget(btn_save); bh.addStretch()
        rv.addWidget(btn_row)
        mv.addWidget(result_card, 1)

        h.addWidget(main, 1)
        h.addWidget(self._build_sidebar())

    def _build_sidebar(self):
        sb = QWidget()
        sb.setFixedWidth(280)
        sb.setStyleSheet(f"background:{BG2};border-left:1px solid {BORDER};")
        v = QVBoxLayout(sb)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # Titre
        th = QWidget(); th.setFixedHeight(42)
        th.setStyleSheet(f"background:{BG3};border-bottom:1px solid {BORDER};")
        thl = QHBoxLayout(th); thl.setContentsMargins(14, 0, 14, 0)
        t = QLabel("DÉTECTIONS EPI")
        t.setStyleSheet(f"color:#475569;font-size:9px;letter-spacing:2px;{MONO}font-weight:700;")
        thl.addWidget(t)
        v.addWidget(th)

        # Lignes EPI
        self.epi_rows = {}
        for nom_fr, classe, color in EPI_LIST:
            row_w = QWidget()
            row_w.setFixedHeight(46)
            row_w.setStyleSheet(f"background:{BG2};border-bottom:1px solid {BORDER};")
            rh = QHBoxLayout(row_w); rh.setContentsMargins(14, 0, 14, 0); rh.setSpacing(10)
            dot   = QLabel("●"); dot.setFixedWidth(14)
            dot.setStyleSheet(f"color:#475569;font-size:12px;")
            name  = QLabel(nom_fr)
            name.setStyleSheet(f"color:#94a3b8;font-size:12px;font-weight:600;")
            right = QVBoxLayout(); right.setSpacing(1); right.setAlignment(Qt.AlignmentFlag.AlignRight)
            status = QLabel("—")
            status.setAlignment(Qt.AlignmentFlag.AlignRight)
            status.setStyleSheet(f"color:#475569;font-size:11px;font-weight:700;{MONO}")
            conf = QLabel("")
            conf.setAlignment(Qt.AlignmentFlag.AlignRight)
            conf.setStyleSheet(f"color:#475569;font-size:9px;{MONO}")
            right.addWidget(status); right.addWidget(conf)
            rh.addWidget(dot); rh.addWidget(name); rh.addStretch(); rh.addLayout(right)
            v.addWidget(row_w)
            self.epi_rows[classe] = {
                "widget": row_w, "dot": dot,
                "status": status, "conf": conf, "color": color
            }

        v.addWidget(self._hsep())

        # Confiance globale
        conf_w = QWidget(); conf_w.setStyleSheet("background:transparent;")
        ch = QHBoxLayout(conf_w); ch.setContentsMargins(14, 12, 14, 12)
        cl = QLabel("Confiance globale")
        cl.setStyleSheet(f"color:#94a3b8;font-size:12px;font-weight:600;")
        self.conf_val = QLabel("—")
        self.conf_val.setStyleSheet(f"color:{AMBER};font-size:20px;font-weight:800;{MONO}")
        self.conf_val.setAlignment(Qt.AlignmentFlag.AlignRight)
        ch.addWidget(cl); ch.addStretch(); ch.addWidget(self.conf_val)
        v.addWidget(conf_w)
        v.addWidget(self._hsep())

        # Verdict
        self.verdict_card = QFrame()
        self.verdict_card.setStyleSheet(
            f"background:{BG3};border:none;border-radius:6px;margin:10px;")
        vc = QVBoxLayout(self.verdict_card)
        vc.setContentsMargins(12, 14, 12, 14)
        self.verdict_icon   = QLabel("—")
        self.verdict_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.verdict_icon.setStyleSheet(f"color:#475569;font-size:18px;font-weight:800;letter-spacing:1px;")
        self.verdict_detail = QLabel("")
        self.verdict_detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.verdict_detail.setStyleSheet(f"color:#475569;font-size:10px;{MONO}")
        self.verdict_detail.setWordWrap(True)
        vc.addWidget(self.verdict_icon); vc.addWidget(self.verdict_detail)
        v.addWidget(self.verdict_card)
        v.addWidget(self._hsep())

        # Infos analyse
        info_hdr = QLabel("INFORMATIONS ANALYSE")
        info_hdr.setStyleSheet(
            f"color:#475569;font-size:9px;letter-spacing:2px;{MONO}font-weight:700;"
            f"margin:10px 14px 4px 14px;")
        v.addWidget(info_hdr)
        iw = QWidget(); iw.setStyleSheet("background:transparent;")
        iv = QVBoxLayout(iw); iv.setContentsMargins(14, 4, 14, 12); iv.setSpacing(5)
        self.info_vals = {}
        for key, lbl in [("modele","Modèle"),("temps","Temps d'inférence"),
                          ("resolution","Résolution"),("personnes","Personnes détectées")]:
            rh = QHBoxLayout(); rh.setSpacing(4)
            kl = QLabel(lbl); kl.setStyleSheet(f"color:#475569;font-size:10px;{MONO}")
            vl = QLabel("—"); vl.setAlignment(Qt.AlignmentFlag.AlignRight)
            vl.setStyleSheet(f"color:#94a3b8;font-size:10px;font-weight:600;{MONO}")
            rh.addWidget(kl); rh.addStretch(); rh.addWidget(vl)
            iv.addLayout(rh)
            self.info_vals[key] = vl
        v.addWidget(iw)
        v.addStretch()
        return sb

    def _hsep(self):
        s = QFrame(); s.setFixedHeight(1)
        s.setStyleSheet(f"background:{BORDER};")
        return s

    # ─── ANALYSE ────────────────────────────────────────────

    def _analyser_fichier(self, path):
        self._current_path = path
        fname = os.path.basename(path)
        self.result_fname.setText(f"⚙  Analyse en cours — {fname}...")
        self.result_fname.setStyleSheet(f"color:{AMBER};font-size:11px;{MONO}")
        self.progress_bar.setVisible(True)

        # Charger image ou vidéo
        frame = cv2.imread(path)
        if frame is None:
            cap = cv2.VideoCapture(path)
            ret, frame = cap.read()
            cap.release()

        if frame is None:
            self.result_fname.setText(f"❌ Impossible de lire : {fname}")
            self.progress_bar.setVisible(False)
            return

        self._last_frame = frame

        # Lancer l'analyse dans un thread séparé
        self._worker = AnalyseWorker(self.epi_detector, frame)
        self._worker.finished.connect(lambda fa, det, ms: self._on_analyse_done(fa, det, ms, fname))
        self._worker.start()

    def _reanalyser(self):
        if self._current_path:
            self._analyser_fichier(self._current_path)

    def _on_analyse_done(self, frame_ann, detections, ms, fname):
        self.progress_bar.setVisible(False)
        self.result_fname.setText(f"⚠  RÉSULTAT D'ANALYSE — {fname}")
        self.result_fname.setStyleSheet(f"color:#94a3b8;font-size:11px;{MONO}")
        self.btn_reanalyser.setEnabled(True)

        # Afficher image annotée
        h, w, ch = frame_ann.shape
        rgb  = cv2.cvtColor(frame_ann, cv2.COLOR_BGR2RGB)
        qimg = QImage(rgb.data, w, h, w * ch, QImage.Format.Format_RGB888)
        px = QPixmap.fromImage(qimg).scaled(
            self.result_img.width(), self.result_img.height(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        self.result_img.setPixmap(px)
        self.result_img.setStyleSheet(f"background:{BG3};")
        self._frame_ann = frame_ann

        # Stats
        epi_ok     = self.epi_detector.get_epi_detectes(detections)
        epi_absent = self.epi_detector.get_epi_absents(detections)
        nb_persons = sum(1 for d in detections if d.get("classe","").lower() == "person")
        confs      = [d.get("confiance", 0) for d in detections]
        avg_conf   = (sum(confs) / len(confs) * 100) if confs else 0

        # Mettre à jour lignes EPI
        for classe, row in self.epi_rows.items():
            present = classe in epi_ok
            color   = row["color"]
            if present:
                row["dot"].setStyleSheet(f"color:{GREEN};font-size:12px;")
                row["status"].setText("PRÉSENT")
                row["status"].setStyleSheet(f"color:{GREEN};font-size:11px;font-weight:700;{MONO}")
                row["widget"].setStyleSheet(f"background:{BG2};border-bottom:1px solid {BORDER};")
                c_val = next((d.get("confiance",0)*100 for d in detections
                              if d.get("classe","").lower() == classe.lower()), 0)
                row["conf"].setText(f"conf  {c_val:.0f}%")
            else:
                row["dot"].setStyleSheet(f"color:{RED};font-size:12px;")
                row["status"].setText("ABSENT")
                row["status"].setStyleSheet(f"color:{RED};font-size:11px;font-weight:700;{MONO}")
                row["widget"].setStyleSheet(
                    f"background:rgba(239,68,68,0.05);border-bottom:1px solid {BORDER};")
                row["conf"].setText("")

        # Confiance
        self.conf_val.setText(f"{avg_conf:.1f}%")

        # Verdict
        manquants = list(epi_absent)
        if not manquants:
            self.verdict_card.setStyleSheet(
                f"background:rgba(16,185,129,0.1);border:1px solid rgba(16,185,129,0.3);"
                f"border-radius:6px;margin:10px;")
            self.verdict_icon.setText("✓  CONFORME")
            self.verdict_icon.setStyleSheet(f"color:{GREEN};font-size:18px;font-weight:800;")
            self.verdict_detail.setText("Tous les EPI requis sont détectés")
            self.result_badge.setText("CONFORME")
            self.result_badge.setStyleSheet(
                f"color:{GREEN};background:rgba(16,185,129,0.12);"
                f"border:1px solid rgba(16,185,129,0.3);border-radius:3px;"
                f"padding:3px 10px;font-size:11px;font-weight:700;{MONO}")
        else:
            noms = ", ".join(manquants[:3])
            self.verdict_card.setStyleSheet(
                f"background:rgba(239,68,68,0.1);border:1px solid rgba(239,68,68,0.3);"
                f"border-radius:6px;margin:10px;")
            self.verdict_icon.setText("⚠  NON-CONFORME")
            self.verdict_icon.setStyleSheet(f"color:{RED};font-size:18px;font-weight:800;")
            self.verdict_detail.setText(f"{len(manquants)} EPI manquant(s) — {noms}")
            self.result_badge.setText("NON-CONFORME")
            self.result_badge.setStyleSheet(
                f"color:{RED};background:rgba(239,68,68,0.12);"
                f"border:1px solid rgba(239,68,68,0.3);border-radius:3px;"
                f"padding:3px 10px;font-size:11px;font-weight:700;{MONO}")

        # Infos
        self.info_vals["modele"].setText("YOLOv8-EPI")
        self.info_vals["temps"].setText(f"{ms:.0f} ms")
        h2, w2 = self._last_frame.shape[:2]
        self.info_vals["resolution"].setText(f"{w2}×{h2}")
        self.info_vals["personnes"].setText(str(nb_persons))

    def _sauvegarder(self):
        if not hasattr(self, "_frame_ann"):
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Sauvegarder le résultat", "resultat_analyse.jpg",
            "Images (*.jpg *.png)")
        if path:
            cv2.imwrite(path, self._frame_ann)
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(self, "Sauvegarde", f"✅ Image sauvegardée :\n{path}")

    # Pour accès depuis d'autres modules
    _current_path = None
    _frame_ann    = None