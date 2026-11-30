# ============================================================
#  SafeVision — ui/widgets/confidence_bar.py
#  Barre de confiance/conformité réutilisable
#  Usage :
#      bar = ConfidenceBar("Casque", 85)
#      bar.set_value(92)   # mise à jour dynamique
# ============================================================
from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel, QFrame
from PyQt6.QtCore    import Qt

MONO = "font-family:'Courier New',monospace;"
GREEN = "#10b981"
AMBER = "#f59e0b"
RED   = "#ef4444"


def _color_for_pct(pct: float) -> str:
    """Retourne la couleur selon le pourcentage."""
    if pct >= 80:   return GREEN
    if pct >= 40:   return AMBER
    return RED


class ConfidenceBar(QWidget):
    """
    Barre horizontale affichant un taux de conformité.

    Paramètres :
        label   : nom de l'EPI (ex: "Casque")
        value   : valeur initiale 0-100
        show_pct: afficher le pourcentage à droite

    Exemple :
        bar = ConfidenceBar("Gilet", 75)
        bar.set_value(90)
    """

    def __init__(self, label: str = "", value: float = 0,
                 show_pct: bool = True):
        super().__init__()
        self._value    = value
        self._show_pct = show_pct
        self._build(label)
        self.set_value(value)

    def _build(self, label: str):
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)

        # Label
        self._label = QLabel(label)
        self._label.setFixedWidth(68)
        self._label.setStyleSheet(
            "color:#94a3b8;font-size:11px;font-weight:600;")
        h.addWidget(self._label)

        # Track (fond gris)
        self._track = QFrame()
        self._track.setFixedHeight(6)
        self._track.setStyleSheet(
            "background:#0a0c0f;border-radius:3px;")

        # Fill (couleur variable)
        self._fill = QFrame(self._track)
        self._fill.setGeometry(0, 0, 0, 6)
        self._fill.setStyleSheet(f"background:{GREEN};border-radius:3px;")

        h.addWidget(self._track, 1)

        # Pourcentage
        if show_pct:
            self._pct_lbl = QLabel("—")
            self._pct_lbl.setFixedWidth(38)
            self._pct_lbl.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._pct_lbl.setStyleSheet(
                f"color:{GREEN};{MONO}font-size:10px;font-weight:700;")
            h.addWidget(self._pct_lbl)

    def set_value(self, value: float):
        """Met à jour la valeur (0-100) et la couleur."""
        self._value = max(0.0, min(100.0, value))
        color = _color_for_pct(self._value)

        # Redimensionner le fill
        track_w = self._track.width() or 130
        fill_w  = int(self._value / 100 * track_w)
        self._fill.setGeometry(0, 0, fill_w, 6)
        self._fill.setStyleSheet(
            f"background:{color};border-radius:3px;")

        if self._show_pct and hasattr(self, "_pct_lbl"):
            txt = f"{self._value:.0f}%" if self._value > 0 else "—"
            self._pct_lbl.setText(txt)
            self._pct_lbl.setStyleSheet(
                f"color:{color};{MONO}font-size:10px;font-weight:700;")

    def set_label(self, label: str):
        self._label.setText(label)

    def resizeEvent(self, e):
        """Redessine le fill quand le widget est redimensionné."""
        super().resizeEvent(e)
        self.set_value(self._value)

    @property
    def value(self) -> float:
        return self._value