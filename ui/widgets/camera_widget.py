# ============================================================
#  SafeVision — ui/widgets/camera_widget.py
#  Widget autonome d'une cellule caméra (feed vidéo + barre basse)
#  Réutilisable dans le module Live et ailleurs
#  Usage :
#      cam = CameraWidget(cam_id=0, nom="CAM-01", zone="Assemblage")
#      cam.update_frame(pixmap)
#      cam.set_alerte(True, "CASQUE MANQUANT", critique=True)
# ============================================================
import cv2
from PyQt6.QtWidgets import QFrame, QVBoxLayout, QHBoxLayout, QLabel, QWidget
from PyQt6.QtCore    import Qt, pyqtSignal
from PyQt6.QtGui     import QPixmap, QImage

BG3    = "#151921"
BORDER = "#1e2d3d"
AMBER  = "#f59e0b"
GREEN  = "#10b981"
RED    = "#ef4444"
MONO   = "font-family:'Courier New',monospace;"


class CameraWidget(QFrame):
    """
    Widget complet d'une cellule caméra :
    - Bannière d'alerte (masquée par défaut)
    - Zone image (QLabel)
    - Barre basse avec nom, zone, fps
    """

    clicked = pyqtSignal(int)   # émet le cam_id au clic

    def __init__(self, cam_id: int, nom: str, zone: str, real: bool = True):
        super().__init__()
        self.cam_id = cam_id
        self.nom    = nom
        self.zone   = zone
        self.real   = real
        self.setStyleSheet(f"background:{BG3};border:1px solid {BORDER};")
        self._build()

    def _build(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # ── Bannière alerte ──────────────────────────────
        self._banner = QWidget()
        self._banner.setFixedHeight(28)
        self._banner.setStyleSheet(
            f"background:rgba(239,68,68,0.18);border-bottom:2px solid {RED};")
        bh = QHBoxLayout(self._banner)
        bh.setContentsMargins(10, 0, 10, 0)
        self._banner_icon = QLabel("⚠")
        self._banner_icon.setStyleSheet(f"color:{RED};font-size:11px;font-weight:bold;")
        self._banner_text = QLabel("NON-CONFORMITÉ DÉTECTÉE")
        self._banner_text.setStyleSheet(
            f"color:{RED};font-size:10px;font-weight:700;{MONO}letter-spacing:1px;")
        bh.addWidget(self._banner_icon)
        bh.addWidget(self._banner_text)
        bh.addStretch()
        self._banner.setVisible(False)
        v.addWidget(self._banner)

        # ── Zone image ───────────────────────────────────
        self._img_lbl = QLabel()
        self._img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._img_lbl.setMinimumHeight(160)
        if self.real:
            self._img_lbl.setStyleSheet(
                f"background:{BG3};color:{AMBER};font-size:12px;")
            self._img_lbl.setText("⏳  Connexion caméra...")
        else:
            self._img_lbl.setStyleSheet(f"background:{BG3};")
            self._show_empty_placeholder()
        v.addWidget(self._img_lbl, 1)

        # ── Barre basse ──────────────────────────────────
        sb = QWidget()
        sb.setFixedHeight(26)
        sb.setStyleSheet(
            f"background:rgba(0,0,0,0.65);border-top:1px solid {BORDER};")
        sh = QHBoxLayout(sb)
        sh.setContentsMargins(10, 0, 10, 0)
        sh.setSpacing(8)
        rec_col = RED if self.real else "#475569"
        rec_txt = "● REC" if self.real else "● CAM"
        self._rec_lbl = QLabel(rec_txt)
        self._rec_lbl.setStyleSheet(
            f"color:{rec_col};font-size:10px;font-weight:700;"
            f"{MONO}background:transparent;")
        self._cam_lbl = QLabel(f"📷 {self.nom} — {self.zone}")
        self._cam_lbl.setStyleSheet(
            f"color:#94a3b8;font-size:10px;{MONO}background:transparent;")
        self._fps_lbl = QLabel("—")
        self._fps_lbl.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._fps_lbl.setStyleSheet(
            f"color:{GREEN};font-size:10px;{MONO}background:transparent;")
        sh.addWidget(self._rec_lbl)
        sh.addWidget(self._cam_lbl)
        sh.addStretch()
        sh.addWidget(self._fps_lbl)
        v.addWidget(sb)

    def _show_empty_placeholder(self):
        """Affiche le placeholder 'Zone vide' pour les caméras inactives."""
        # Effacer le contenu existant
        self._img_lbl.setText("")
        # Créer un overlay
        overlay = QWidget(self._img_lbl)
        ov = QVBoxLayout(overlay)
        ov.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for txt, sz, col in [
            ("✓", 42, "#2a3a4d"),
            ("Zone vide", 13, "#2a3a4d"),
            ("Aucune personne détectée", 11, "#1a2535"),
        ]:
            l = QLabel(txt)
            l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            l.setStyleSheet(
                f"color:{col};font-size:{sz}px;background:transparent;")
            ov.addWidget(l)
        overlay.setGeometry(0, 0, 400, 300)

    # ── API publique ─────────────────────────────────────

    def update_frame(self, frame_bgr):
        """Met à jour l'image affichée depuis un frame OpenCV (BGR)."""
        if frame_bgr is None:
            return
        h, w, ch = frame_bgr.shape
        rgb  = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        qimg = QImage(rgb.data, w, h, w * ch, QImage.Format.Format_RGB888)
        px   = QPixmap.fromImage(qimg).scaled(
            self._img_lbl.width(), self._img_lbl.height(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        self._img_lbl.setPixmap(px)
        self._img_lbl.setStyleSheet(f"background:{BG3};")

    def update_pixmap(self, pixmap: QPixmap):
        """Met à jour depuis un QPixmap déjà prêt."""
        self._img_lbl.setPixmap(pixmap)

    def set_alerte(self, active: bool, message: str = "", critique: bool = True):
        """Active ou désactive la bannière d'alerte."""
        self._banner.setVisible(active)
        if active:
            couleur = RED if critique else AMBER
            self._banner.setStyleSheet(
                f"background:rgba(239,68,68,0.18);"
                f"border-bottom:2px solid {couleur};")
            self._banner_text.setText(message or "NON-CONFORMITÉ DÉTECTÉE")
            self._banner_text.setStyleSheet(
                f"color:{couleur};font-size:10px;font-weight:700;"
                f"{MONO}letter-spacing:1px;")
            self.setStyleSheet(
                f"background:{BG3};border:2px solid {couleur};")
            self._fps_lbl.setText("⚠ ALERTE!")
            self._fps_lbl.setStyleSheet(
                f"color:{couleur};font-size:10px;font-weight:bold;"
                f"{MONO}background:transparent;")
        else:
            self.setStyleSheet(f"background:{BG3};border:1px solid {BORDER};")

    def set_fps(self, fps: float):
        """Met à jour l'affichage du FPS."""
        self._fps_lbl.setText(f"{fps:.0f} fps")
        self._fps_lbl.setStyleSheet(
            f"color:{GREEN};font-size:10px;{MONO}background:transparent;")

    def set_recording(self, recording: bool):
        """Met à jour le badge REC."""
        col = RED if recording else "#475569"
        txt = "● REC" if recording else "● CAM"
        self._rec_lbl.setText(txt)
        self._rec_lbl.setStyleSheet(
            f"color:{col};font-size:10px;font-weight:700;"
            f"{MONO}background:transparent;")

    def mousePressEvent(self, e):
        self.clicked.emit(self.cam_id)
        super().mousePressEvent(e)