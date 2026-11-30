# ============================================================
#  SafeVision — ui/widgets/alert_badge.py
#  Badge coloré réutilisable : CRITIQUE / AVERTISSEMENT / INFO
#  Usage : badge = AlertBadge("CRITIQUE")
#          layout.addWidget(badge)
# ============================================================
from PyQt6.QtWidgets import QLabel
from PyQt6.QtCore    import Qt

COULEURS = {
    "CRITIQUE":       ("#ef4444", "rgba(239,68,68,0.12)",  "rgba(239,68,68,0.3)"),
    "AVERTISSEMENT":  ("#f59e0b", "rgba(245,158,11,0.12)", "rgba(245,158,11,0.3)"),
    "INFO":           ("#3b82f6", "rgba(59,130,246,0.10)", "rgba(59,130,246,0.3)"),
    "OK":             ("#10b981", "rgba(16,185,129,0.10)", "rgba(16,185,129,0.3)"),
}
MONO = "font-family:'Courier New',monospace;"


class AlertBadge(QLabel):
    """
    Petit badge coloré indiquant une sévérité.
    Exemple d'utilisation :
        badge = AlertBadge("CRITIQUE")
        badge = AlertBadge("AVERTISSEMENT", texte_court="AVERT.")
    """
    def __init__(self, severite: str = "INFO", texte_court: str = None):
        super().__init__()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_severite(severite, texte_court)

    def set_severite(self, severite: str, texte_court: str = None):
        self._severite = severite.upper()
        txt = texte_court or self._severite
        couleur, bg, border = COULEURS.get(
            self._severite, ("#94a3b8", "transparent", "#2a3a4d"))
        self.setText(txt)
        self.setStyleSheet(
            f"color:{couleur};"
            f"background:{bg};"
            f"border:1px solid {border};"
            f"border-radius:3px;"
            f"padding:1px 7px;"
            f"font-size:9px;font-weight:700;{MONO}")