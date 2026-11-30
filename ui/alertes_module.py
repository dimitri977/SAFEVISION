# ============================================================
#  SafeVision — ui/alertes_module.py  (design exact mockup v2)
# ============================================================
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QFrame, QFileDialog
)
from PyQt6.QtCore import Qt, QDate
from core.database import get_alertes

BG     = "#0a0c0f"
BG2    = "#0f1217"
BG3    = "#151921"
BORDER = "#1e2d3d"
AMBER  = "#f59e0b"
GREEN  = "#10b981"
RED    = "#ef4444"
BLUE   = "#3b82f6"
MONO   = "font-family:'Courier New',monospace;"

# Correspondances EPI → libellés FR
EPI_FR = {
    "Helmet": "CASQUE DE PROTECTION ABSENT",
    "Vest":   "GILET HAUTE VISIBILITÉ ABSENT",
    "Gloves": "GANTS DE PROTECTION ABSENTS",
    "Mask":   "MASQUE DE PROTECTION ABSENT",
    "Glasses":"LUNETTES DE SÉCURITÉ NON PORTÉES",
    "Safety Shoes": "CHAUSSURES DE SÉCURITÉ ABSENTES",
    "Ear Protection": "PROTECTION AUDITIVE ABSENTE",
}

EPI_ICONS = {
    "Helmet": "⚠", "Vest": "⚡", "Gloves": "⚠",
    "Mask": "⚠", "Glasses": "👁", "Safety Shoes": "⚡",
    "Ear Protection": "🔔",
}


def _filter_tab(text, color_active, is_active=False):
    if is_active:
        return (f"QPushButton{{background:rgba({_hex_to_rgb_str(color_active)},0.12);"
                f"border:1px solid {color_active};border-radius:4px;"
                f"color:{color_active};font-size:11px;font-weight:700;padding:5px 14px;}}"
                f"QPushButton:hover{{background:rgba({_hex_to_rgb_str(color_active)},0.18);}}")
    return (f"QPushButton{{background:transparent;border:1px solid {BORDER};"
            f"border-radius:4px;color:#475569;font-size:11px;font-weight:700;padding:5px 14px;}}"
            f"QPushButton:hover{{border-color:{color_active};color:{color_active};}}")


def _hex_to_rgb_str(h):
    h = h.lstrip("#")
    return f"{int(h[0:2],16)},{int(h[2:4],16)},{int(h[4:6],16)}"


class AlertesModule(QWidget):
    def __init__(self):
        super().__init__()
        self.setStyleSheet(f"background:{BG};")
        self._active_filter = "TOUTES"
        self._build()

    def _build(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # ── Barre filtres ────────────────────────────────
        filter_bar = QWidget()
        filter_bar.setFixedHeight(56)
        filter_bar.setStyleSheet(f"background:{BG2};border-bottom:1px solid {BORDER};")
        fh = QHBoxLayout(filter_bar)
        fh.setContentsMargins(16, 10, 16, 10)
        fh.setSpacing(8)

        self.btn_toutes = QPushButton("TOUTES (0)")
        self.btn_crit   = QPushButton("CRITIQUES (0)")
        self.btn_avert  = QPushButton("AVERTISSEMENTS (0)")
        self.btn_info   = QPushButton("INFO (0)")

        self.btn_toutes.setStyleSheet(_filter_tab("TOUTES", BLUE, True))
        self.btn_crit.setStyleSheet(_filter_tab("CRITIQUES", RED))
        self.btn_avert.setStyleSheet(_filter_tab("AVERT.", AMBER))
        self.btn_info.setStyleSheet(_filter_tab("INFO", GREEN))

        for btn in [self.btn_toutes, self.btn_crit, self.btn_avert, self.btn_info]:
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            fh.addWidget(btn)

        self.btn_toutes.clicked.connect(lambda: self._set_filter("TOUTES"))
        self.btn_crit.clicked.connect(lambda: self._set_filter("CRITIQUE"))
        self.btn_avert.clicked.connect(lambda: self._set_filter("AVERTISSEMENT"))
        self.btn_info.clicked.connect(lambda: self._set_filter("INFO"))

        fh.addStretch()

        # Bouton Aujourd'hui
        self.btn_today = QPushButton("📅  AUJOURD'HUI")
        self.btn_today.setStyleSheet(
            f"QPushButton{{background:transparent;border:1px solid {BORDER};border-radius:4px;"
            f"color:#94a3b8;font-size:11px;font-weight:600;padding:5px 12px;}}"
            f"QPushButton:hover{{border-color:{BLUE};color:{BLUE};}}")
        self.btn_today.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_today.setCheckable(True)
        self.btn_today.clicked.connect(self.rafraichir)
        fh.addWidget(self.btn_today)

        # Bouton Exporter
        btn_exp = QPushButton("⬇  EXPORTER")
        btn_exp.setStyleSheet(
            f"QPushButton{{background:transparent;border:1px solid {BORDER};border-radius:4px;"
            f"color:#94a3b8;font-size:11px;font-weight:600;padding:5px 12px;}}"
            f"QPushButton:hover{{border-color:{AMBER};color:{AMBER};}}")
        btn_exp.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_exp.clicked.connect(self._exporter)
        fh.addWidget(btn_exp)
        v.addWidget(filter_bar)

        # ── Zone scroll des cartes ───────────────────────
        self.cards_widget = QWidget()
        self.cards_widget.setStyleSheet("background:transparent;")
        self.cards_layout = QVBoxLayout(self.cards_widget)
        self.cards_layout.setContentsMargins(16, 12, 16, 12)
        self.cards_layout.setSpacing(8)
        self.cards_layout.addStretch()

        scroll = QScrollArea()
        scroll.setWidget(self.cards_widget)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"QScrollArea{{border:none;background:{BG};}}"
                             "QScrollBar:vertical{width:6px;background:#0f1217;}"
                             "QScrollBar::handle:vertical{background:#2a3a4d;border-radius:3px;}")
        v.addWidget(scroll, 1)
        self.rafraichir()

    def _set_filter(self, f):
        self._active_filter = f
        self.btn_toutes.setStyleSheet(_filter_tab("TOUTES", BLUE, f == "TOUTES"))
        self.btn_crit.setStyleSheet(_filter_tab("CRITIQUES", RED, f == "CRITIQUE"))
        self.btn_avert.setStyleSheet(_filter_tab("AVERT.", AMBER, f == "AVERTISSEMENT"))
        self.btn_info.setStyleSheet(_filter_tab("INFO", GREEN, f == "INFO"))
        self.rafraichir()

    def rafraichir(self):
        # Vider les cartes
        while self.cards_layout.count() > 1:
            item = self.cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        alertes = get_alertes(limite=100)

        # Filtre aujourd'hui
        if self.btn_today.isChecked():
            from datetime import datetime
            today = datetime.now().strftime("%Y-%m-%d")
            alertes = [a for a in alertes if str(a["date"]) == today]

        # Filtre sévérité
        if self._active_filter != "TOUTES":
            alertes = [a for a in alertes if a["severite"] == self._active_filter]

        # Comptes globaux pour les boutons
        all_alertes = get_alertes(limite=100)
        n_crit  = sum(1 for a in all_alertes if a["severite"] == "CRITIQUE")
        n_avert = sum(1 for a in all_alertes if a["severite"] == "AVERTISSEMENT")
        n_info  = len(all_alertes) - n_crit - n_avert

        self.btn_toutes.setText(f"TOUTES ({len(all_alertes)})")
        self.btn_crit.setText(f"CRITIQUES ({n_crit})")
        self.btn_avert.setText(f"AVERTISSEMENTS ({n_avert})")
        self.btn_info.setText(f"INFO ({n_info})")

        for a in alertes:
            card = self._make_card(a)
            self.cards_layout.insertWidget(self.cards_layout.count() - 1, card)

        # Message si vide
        if not alertes:
            empty = QLabel("✓  Aucune alerte" + (" pour ce filtre" if self._active_filter != "TOUTES" else ""))
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(f"color:#2a3a4d;font-size:14px;padding:40px;")
            self.cards_layout.insertWidget(0, empty)

    def _make_card(self, a):
        sev = a["severite"] if a["severite"] else "INFO"
        epi = a["epi_manquant"] or "ALERTE"

        # Vraies données depuis la DB (sqlite3.Row — accès par clé)
        cam_id   = a["camera_id"] or 1
        cam_str  = f"CAM-0{cam_id}"
        heure    = str(a["heure"] or "—")
        date_str = str(a["date"]  or "—")
        # Colonne zone (peut ne pas exister dans les vieilles entrées)
        try:
            zone_str = str(a["zone"] or "")
        except (IndexError, KeyError):
            zone_str = ""

        if zone_str:
            detail_zone = f"Zone : {zone_str.capitalize()} — EPI manquant détecté"
        else:
            detail_zone = f"Caméra : {cam_str} — EPI manquant détecté"

        detail_dur = f"Date : {date_str}  —  Heure : {heure}"

        if sev == "CRITIQUE":
            color, icon = RED, "⚠"
        elif sev == "AVERTISSEMENT":
            color, icon = AMBER, "⚡"
        else:
            color, icon = BLUE, "ℹ"

        titre_fr = EPI_FR.get(epi, f"{epi.upper()} ABSENT")
        icone_epi = EPI_ICONS.get(epi, "⚠")
        cam_str   = f"CAM-0{a['camera_id']}" if a["camera_id"] else "CAM-01"

        card = QFrame()
        card.setFixedHeight(80)
        card.setStyleSheet(
            f"background:{BG2};border:1px solid rgba({_hex_to_rgb_str(color)},0.25);"
            f"border-left:4px solid {color};border-radius:4px;")
        h = QHBoxLayout(card)
        h.setContentsMargins(0, 0, 16, 0)
        h.setSpacing(0)

        # Icône carrée
        icon_box = QLabel(icone_epi)
        icon_box.setFixedSize(72, 80)
        icon_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_box.setStyleSheet(
            f"background:rgba({_hex_to_rgb_str(color)},0.10);color:{color};"
            f"font-size:22px;border:none;")
        h.addWidget(icon_box)

        # Contenu texte
        content = QVBoxLayout()
        content.setContentsMargins(12, 12, 12, 12)
        content.setSpacing(4)
        t_lbl = QLabel(f"{icone_epi} {titre_fr}")
        t_lbl.setStyleSheet(f"color:{color};font-size:13px;font-weight:700;")
        d1_lbl = QLabel(detail_zone)
        d1_lbl.setStyleSheet(f"color:#94a3b8;font-size:10px;{MONO}")
        d2_lbl = QLabel(detail_dur)
        d2_lbl.setStyleSheet(f"color:#94a3b8;font-size:10px;{MONO}")
        content.addWidget(t_lbl)
        content.addWidget(d1_lbl)
        content.addWidget(d2_lbl)
        h.addLayout(content, 1)

        # Meta droite
        meta = QVBoxLayout()
        meta.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        meta.setContentsMargins(0, 12, 0, 12)
        meta.setSpacing(6)
        heure_lbl = QLabel(str(a["heure"]) if a["heure"] else "—")
        heure_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        heure_lbl.setStyleSheet(f"color:#475569;font-size:11px;{MONO}")
        cam_lbl = QLabel(cam_str)
        cam_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        cam_lbl.setStyleSheet(f"color:#475569;font-size:11px;{MONO}")
        sev_badge_text = "CRITIQUE" if sev == "CRITIQUE" else ("AVERT." if sev == "AVERTISSEMENT" else "INFO")
        sev_badge = QLabel(sev_badge_text)
        sev_badge.setAlignment(Qt.AlignmentFlag.AlignRight)
        sev_badge.setStyleSheet(
            f"color:{color};background:rgba({_hex_to_rgb_str(color)},0.12);"
            f"border:1px solid {color};border-radius:3px;"
            f"padding:1px 7px;font-size:9px;font-weight:700;{MONO}")
        meta.addWidget(heure_lbl)
        meta.addWidget(cam_lbl)
        meta.addWidget(sev_badge)
        h.addLayout(meta)

        return card

    def _exporter(self):
        from datetime import datetime
        alertes = get_alertes(limite=500)
        path, _ = QFileDialog.getSaveFileName(
            self, "Exporter les alertes",
            f"alertes_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            "CSV (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("date,heure,severite,epi_manquant,camera_id\n")
                for a in alertes:
                    f.write(f"{a['date']},{a['heure']},{a['severite']},"
                            f"{a['epi_manquant'] or ''},{a['camera_id'] or ''}\n")
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(self, "Export", f"✅ Alertes exportées :\n{path}")
        except Exception as e:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Export", f"❌ Erreur : {e}")