# ============================================================
#  SafeVision — ui/dashboard_module.py  v2.3
#  100 % données réelles depuis la base SQLite
#  Rafraîchissement automatique toutes les 5 secondes
# ============================================================
import matplotlib
matplotlib.use("QtAgg")
# ── Fix QFont::setPixelSize <= 0 sous Windows ──
# Doit être fait AVANT tout import de Figure/Canvas
import matplotlib as _mpl
_mpl.rcParams["font.size"]       = 9
_mpl.rcParams["axes.titlesize"]  = 9
_mpl.rcParams["axes.labelsize"]  = 9
_mpl.rcParams["xtick.labelsize"] = 8
_mpl.rcParams["ytick.labelsize"] = 8
_mpl.rcParams["font.family"]     = "DejaVu Sans"
_mpl.rcParams["figure.dpi"]      = 96
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.colors import LinearSegmentedColormap
import numpy as np
from datetime import datetime, timedelta

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QFrame, QTableWidget,
    QTableWidgetItem, QHeaderView, QMessageBox
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui  import QColor

from core.database import (
    get_stats_globales, get_alertes_par_heure,
    get_alertes_par_heure_semaine, get_conformite_par_epi,
    get_conformite_par_zone, get_historique_conformite
)

BG     = "#0a0c0f"
BG2    = "#0f1217"
BG3    = "#151921"
BORDER = "#1e2d3d"
AMBER  = "#f59e0b"
GREEN  = "#10b981"
RED    = "#ef4444"
BLUE   = "#3b82f6"
MONO   = "font-family:'Courier New',monospace;"

JOURS_FR = {"Mon":"Lun","Tue":"Mar","Wed":"Mer","Thu":"Jeu",
            "Fri":"Ven","Sat":"Sam","Sun":"Dim"}

import matplotlib
matplotlib.use("agg") # Neutralise la détection interactive automatique
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure


class DashboardModule(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(400, 300)
        self.setStyleSheet(f"background:{BG};")
        self._build()

        # Auto-refresh toutes les 5 secondes
        self._timer = QTimer()
        self._timer.timeout.connect(
            lambda: self.rafraichir() if self.isVisible() else None)
        self._timer.start(5000)

        self.rafraichir()  # 1er chargement immédiat

    # ─── BUILD ──────────────────────────────────────────

    def _build(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"QScrollArea{{border:none;background:{BG};}}"
                             "QScrollBar:vertical{width:6px;background:#0f1217;}"
                             "QScrollBar::handle:vertical{background:#2a3a4d;border-radius:3px;}")
        content = QWidget(); content.setStyleSheet(f"background:{BG};")
        v = QVBoxLayout(content)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(14)

        # ── Indicateur dernière MAJ ──────────────────────
        top_row = QHBoxLayout()
        self.lbl_maj = QLabel("Dernière MAJ : —")
        self.lbl_maj.setStyleSheet(f"color:#475569;font-size:10px;{MONO}")
        btn_refresh = QPushButton("↻  Actualiser")
        btn_refresh.setStyleSheet(
            f"QPushButton{{background:transparent;border:1px solid {BORDER};"
            f"border-radius:3px;color:#94a3b8;font-size:10px;padding:3px 10px;}}"
            f"QPushButton:hover{{border-color:{AMBER};color:{AMBER};}}")
        btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_refresh.clicked.connect(self.rafraichir)
        top_row.addWidget(self.lbl_maj)
        top_row.addStretch()
        top_row.addWidget(btn_refresh)
        v.addLayout(top_row)

        # ── KPI cards ────────────────────────────────────
        kpi_row = QHBoxLayout(); kpi_row.setSpacing(12)
        self.kpi_conf  = self._kpi_card("CONFORMITÉ GLOBALE (AUJOURD'HUI)", "—",  GREEN)
        self.kpi_crit  = self._kpi_card("ALERTES CRITIQUES (AUJOURD'HUI)",  "—",  RED)
        self.kpi_ops   = self._kpi_card("OPÉRATEURS ENREGISTRÉS",           "—",  AMBER)
        self.kpi_det   = self._kpi_card("TOTAL ALERTES AUJOURD'HUI",        "—",  BLUE)
        for k in [self.kpi_conf, self.kpi_crit, self.kpi_ops, self.kpi_det]:
            kpi_row.addWidget(k)
        v.addLayout(kpi_row)

        # ── Charts row ───────────────────────────────────
        charts_row = QHBoxLayout(); charts_row.setSpacing(12)

        # Bar chart alertes par heure
        bar_card = self._card()
        bv = QVBoxLayout(bar_card); bv.setContentsMargins(14,12,14,10); bv.setSpacing(6)
        bv.addWidget(self._section_label("ALERTES PAR HEURE — AUJOURD'HUI"))
        self.fig_bar    = Figure(figsize=(5, 2.4), facecolor=BG2)
        self.canvas_bar = FigureCanvas(self.fig_bar)
        self.canvas_bar.setStyleSheet(f"background:{BG2};")
        bv.addWidget(self.canvas_bar)
        charts_row.addWidget(bar_card, 3)

        # Donut conformité
        donut_card = self._card()
        dv = QVBoxLayout(donut_card); dv.setContentsMargins(14,12,14,10); dv.setSpacing(6)
        dv.addWidget(self._section_label("CONFORMITÉ GLOBALE"))
        donut_inner = QHBoxLayout()
        self.fig_donut    = Figure(figsize=(2.2, 2.2), facecolor=BG2)
        self.canvas_donut = FigureCanvas(self.fig_donut)
        self.canvas_donut.setStyleSheet(f"background:{BG2};")
        self.legend_widget = QWidget(); self.legend_widget.setStyleSheet("background:transparent;")
        lv = QVBoxLayout(self.legend_widget); lv.setAlignment(Qt.AlignmentFlag.AlignVCenter); lv.setSpacing(10)
        self.leg_labels = {}
        for key, txt, color in [("conforme","Conformes",GREEN),
                                  ("partiel", "Partiels", AMBER),
                                  ("nonconf", "Non conf.",RED)]:
            row = QHBoxLayout(); row.setSpacing(6)
            dot = QLabel("●"); dot.setStyleSheet(f"color:{color};font-size:14px;")
            lbl = QLabel(txt); lbl.setStyleSheet(f"color:#94a3b8;font-size:10px;")
            pct = QLabel("—"); pct.setStyleSheet(f"color:{color};font-size:11px;font-weight:700;{MONO}")
            row.addWidget(dot); row.addWidget(lbl); row.addStretch(); row.addWidget(pct)
            lv.addLayout(row)
            self.leg_labels[key] = pct
        donut_inner.addWidget(self.canvas_donut)
        donut_inner.addWidget(self.legend_widget, 1)
        dv.addLayout(donut_inner, 1)
        charts_row.addWidget(donut_card, 2)
        v.addLayout(charts_row)

        # ── Courbe historique conformité 7j ─────────────
        hist_card = self._card()
        hv = QVBoxLayout(hist_card); hv.setContentsMargins(14,12,14,10); hv.setSpacing(6)
        hv.addWidget(self._section_label("TAUX DE CONFORMITÉ — 7 DERNIERS JOURS"))
        self.fig_hist    = Figure(figsize=(12, 1.8), facecolor=BG2)
        self.canvas_hist = FigureCanvas(self.fig_hist)
        self.canvas_hist.setStyleSheet(f"background:{BG2};")
        self.canvas_hist.setFixedHeight(110)
        hv.addWidget(self.canvas_hist)
        v.addWidget(hist_card)

        # ── Heatmap alertes semaine ──────────────────────
        heat_card = self._card()
        htv = QVBoxLayout(heat_card); htv.setContentsMargins(14,12,14,12); htv.setSpacing(6)
        htv.addWidget(self._section_label("HEATMAP — ALERTES PAR HEURE & JOUR (SEMAINE EN COURS)"))
        self.fig_heat    = Figure(figsize=(12, 1.8), facecolor=BG2)
        self.canvas_heat = FigureCanvas(self.fig_heat)
        self.canvas_heat.setStyleSheet(f"background:{BG2};")
        self.canvas_heat.setFixedHeight(120)
        htv.addWidget(self.canvas_heat)
        v.addWidget(heat_card)

        # ── Conformité par EPI ───────────────────────────
        epi_card = self._card()
        ev = QVBoxLayout(epi_card); ev.setContentsMargins(14,12,14,12); ev.setSpacing(8)
        ev.addWidget(self._section_label("CONFORMITÉ PAR EPI — AUJOURD'HUI"))
        self.epi_bars_widget = QWidget(); self.epi_bars_widget.setStyleSheet("background:transparent;")
        self.epi_bars_layout = QVBoxLayout(self.epi_bars_widget)
        self.epi_bars_layout.setContentsMargins(0,0,0,0); self.epi_bars_layout.setSpacing(8)
        ev.addWidget(self.epi_bars_widget)
        v.addWidget(epi_card)

        # ── Tableau conformité par zone ──────────────────
        table_card = self._card()
        tv = QVBoxLayout(table_card); tv.setContentsMargins(14,12,14,12); tv.setSpacing(8)
        tv.addWidget(self._section_label("CONFORMITÉ PAR ZONE — AUJOURD'HUI"))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Zone","Personnes","Alertes","Conformité"])
        self.table.setStyleSheet(
            f"QTableWidget{{background:{BG2};color:#94a3b8;gridline-color:{BORDER};"
            f"border:none;outline:none;}}"
            f"QHeaderView::section{{background:{BG3};color:#475569;padding:8px 14px;"
            f"{MONO}font-size:9px;letter-spacing:1px;border:none;"
            f"border-right:1px solid {BORDER};}}"
            f"QTableWidget::item{{padding:10px 14px;{MONO}font-size:11px;"
            f"border-bottom:1px solid {BORDER};}}"
            f"QTableWidget::item:selected{{background:rgba(245,158,11,0.08);}}")
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.setShowGrid(False)
        self.table.setFixedHeight(160)
        tv.addWidget(self.table)
        v.addWidget(table_card)

        # ── Export ───────────────────────────────────────
        btn_row = QHBoxLayout(); btn_row.setSpacing(10)
        for txt, slot in [("📄  RAPPORT PDF COMPLET", self._export_pdf),
                           ("📊  EXPORTER CSV ALERTES", self._export_csv_alertes),
                           ("👤  EXPORTER CSV OPÉRATEURS", self._export_csv_ops)]:
            btn = QPushButton(txt)
            btn.setStyleSheet(
                f"QPushButton{{background:{AMBER};border:none;border-radius:4px;"
                f"color:{BG};font-size:11px;font-weight:700;padding:10px 16px;}}"
                f"QPushButton:hover{{background:#fbbf24;}}")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(slot)
            btn_row.addWidget(btn)
        v.addLayout(btn_row)
        v.addStretch()

        scroll.setWidget(content)
        ml = QVBoxLayout(self); ml.setContentsMargins(0,0,0,0); ml.addWidget(scroll)

    # ─── WIDGETS HELPERS ────────────────────────────────

    def _card(self):
        f = QFrame()
        f.setStyleSheet(f"background:{BG2};border:1px solid {BORDER};border-radius:6px;")
        return f

    def _kpi_card(self, label, val, color):
        card = QFrame()
        card.setStyleSheet(
            f"background:{BG2};border:1px solid {BORDER};border-radius:6px;"
            f"border-top:2px solid {color};")
        v = QVBoxLayout(card); v.setContentsMargins(16,14,16,14); v.setSpacing(4)
        lbl = QLabel(label)
        lbl.setStyleSheet(f"color:#475569;font-size:9px;letter-spacing:1px;{MONO}font-weight:700;")
        lbl.setWordWrap(True)
        val_l = QLabel(val)
        val_l.setStyleSheet(f"color:{color};font-size:32px;font-weight:800;")
        sub_l = QLabel("—")
        sub_l.setStyleSheet(f"color:#475569;font-size:10px;{MONO}margin-top:4px;")
        sub_l.setWordWrap(True)
        v.addWidget(lbl); v.addWidget(val_l); v.addWidget(sub_l)
        card._val = val_l
        card._sub = sub_l
        card._color = color
        return card

    def _section_label(self, text):
        l = QLabel(text)
        l.setStyleSheet(f"color:#475569;font-size:9px;letter-spacing:2px;{MONO}font-weight:700;")
        return l

    # ─── RAFRAÎCHISSEMENT PRINCIPAL ─────────────────────

    def rafraichir(self):
        stats = get_stats_globales()
        self.lbl_maj.setText(f"Dernière MAJ : {datetime.now().strftime('%H:%M:%S')}")

        self._update_kpis(stats)
        self._draw_bar()
        self._draw_donut(stats)
        self._draw_hist()
        self._draw_heatmap()
        self._update_epi_bars()
        self._update_table_zones()

    # ─── KPIs ────────────────────────────────────────────

    def _update_kpis(self, stats):
        # Conformité
        conf = stats["conformite_pct"]
        delta = stats["delta_conformite"]
        self.kpi_conf._val.setText(f"{conf:.1f}%")
        signe = "▲" if delta >= 0 else "▼"
        c_delta = GREEN if delta >= 0 else RED
        self.kpi_conf._sub.setStyleSheet(
            f"color:{c_delta};font-size:10px;{MONO}margin-top:4px;")
        hier = stats["conf_hier"]
        self.kpi_conf._sub.setText(
            f"{signe} {abs(delta):.1f}% vs hier ({hier:.1f}%)")

        # Alertes critiques
        crit = stats["critiques"]
        hier_crit = stats["critiques_hier"]
        self.kpi_crit._val.setText(str(crit))
        delta_c = crit - hier_crit
        signe_c = "▲" if delta_c >= 0 else "▼"
        c2 = RED if delta_c > 0 else GREEN
        self.kpi_crit._sub.setStyleSheet(f"color:{c2};font-size:10px;{MONO}margin-top:4px;")
        self.kpi_crit._sub.setText(f"{signe_c} {abs(delta_c)} vs hier")

        # Opérateurs
        self.kpi_ops._val.setText(str(stats["nb_operateurs"]))
        self.kpi_ops._sub.setText("opérateurs actifs enregistrés")

        # Total alertes
        total = stats["total_alertes"]
        hier_tot = stats["total_alertes_hier"]
        self.kpi_det._val.setText(str(total))
        delta_t = total - hier_tot
        st = "▲" if delta_t >= 0 else "▼"
        ct = RED if delta_t > 0 else GREEN
        self.kpi_det._sub.setStyleSheet(f"color:{ct};font-size:10px;{MONO}margin-top:4px;")
        self.kpi_det._sub.setText(f"{st} {abs(delta_t)} vs hier ({hier_tot})")

    # ─── BAR CHART ──────────────────────────────────────

    def _draw_bar(self):
        data = get_alertes_par_heure()
        all_hours = {f"{h:02d}": 0 for h in range(7, 20)}
        for row in data:
            h = str(row["h"]).zfill(2)
            if h in all_hours:
                all_hours[h] = row["nb"]

        heures  = list(all_hours.keys())
        valeurs = list(all_hours.values())
        max_val = max(valeurs) if any(v > 0 for v in valeurs) else 1

        self.fig_bar.clear()
        ax = self.fig_bar.add_subplot(111)
        ax.set_facecolor(BG2); self.fig_bar.patch.set_facecolor(BG2)
        for spine in ax.spines.values():
            spine.set_color(BORDER); spine.set_linewidth(0.5)
        ax.tick_params(colors="#475569", labelsize=8, length=0)
        ax.yaxis.set_visible(False)
        ax.set_xlim(-0.5, len(heures) - 0.5)

        colors_bar = []
        for v in valeurs:
            if v == 0:
                colors_bar.append("#1e2d3d")
            elif v >= max_val * 0.7:
                colors_bar.append(RED)
            else:
                colors_bar.append(AMBER)

        bars = ax.bar(range(len(heures)), valeurs if any(v > 0 for v in valeurs)
                      else [0.1]*len(heures),
                      color=colors_bar, width=0.7, alpha=0.9)

        # Valeurs au-dessus des barres
        for i, (bar, v) in enumerate(zip(bars, valeurs)):
            if v > 0:
                ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.05,
                        str(v), ha='center', va='bottom',
                        color="#94a3b8", fontsize=7)

        ax.set_xticks(range(len(heures)))
        ax.set_xticklabels([f"{h}h" for h in heures], color="#475569", fontsize=8)
        self.fig_bar.tight_layout(pad=0.3)
        self.canvas_bar.draw()

    # ─── DONUT ──────────────────────────────────────────

    def _draw_donut(self, stats):
        conf = stats["conformite_pct"]
        # conforme = conformite_pct, partiel = max 10%, non conforme = reste
        non_conf = max(0, 100 - conf)
        partiel = min(non_conf * 0.3, 15)
        non_conf_pur = max(0, non_conf - partiel)

        self.fig_donut.clear()
        ax = self.fig_donut.add_subplot(111)
        ax.set_facecolor(BG2); self.fig_donut.patch.set_facecolor(BG2)

        vals = [conf, non_conf]
        if sum(vals) == 0:
            vals = [1, 0, 0]

        ax.pie(vals,
               colors=[GREEN, AMBER, RED],
               wedgeprops=dict(width=0.45, edgecolor=BG2, linewidth=2),
               startangle=90, counterclock=False)
        ax.text(0, 0, f"{conf:.0f}%", ha="center", va="center",
                color=GREEN if conf >= 80 else AMBER if conf >= 60 else RED,
                fontsize=14, fontweight="bold", fontfamily="monospace")

        # Légende
        self.leg_labels["conforme"].setText(f"{conf:.0f}%")
        self.leg_labels["partiel"].setText(f"{partiel:.0f}%")
        self.leg_labels["nonconf"].setText(f"{non_conf_pur:.0f}%")

        self.fig_donut.tight_layout(pad=0.1)
        self.canvas_donut.draw()

    # ─── HISTORIQUE 7 JOURS ─────────────────────────────

    def _draw_hist(self):
        data = get_historique_conformite(jours=7)
        if not data:
            return
        jours  = [d[0] for d in data]
        valeurs= [d[1] for d in data]

        self.fig_hist.clear()
        ax = self.fig_hist.add_subplot(111)
        ax.set_facecolor(BG2); self.fig_hist.patch.set_facecolor(BG2)
        for spine in ax.spines.values():
            spine.set_color(BORDER); spine.set_linewidth(0.5)
        ax.tick_params(colors="#475569", labelsize=8, length=0)

        x = range(len(jours))
        # Zone de remplissage
        ax.fill_between(x, valeurs, alpha=0.15, color=GREEN)
        ax.plot(x, valeurs, color=GREEN, linewidth=2, marker="o",
                markersize=5, markerfacecolor=AMBER)

        # Valeurs sur les points
        for xi, yi in zip(x, valeurs):
            if yi > 0:
                ax.text(xi, yi + 2, f"{yi:.0f}%",
                        ha="center", va="bottom", color="#94a3b8", fontsize=7)

        ax.set_xticks(list(x))
        ax.set_xticklabels(jours, color="#475569", fontsize=8)
        ax.set_ylim(0, 110)
        ax.axhline(80, color=AMBER, linewidth=0.8, linestyle="--", alpha=0.5)
        self.fig_hist.tight_layout(pad=0.3)
        self.canvas_hist.draw()

    # ─── HEATMAP ────────────────────────────────────────

    def _draw_heatmap(self):
        raw = get_alertes_par_heure_semaine()
        # Construire la grille 7 jours × 13 heures (7h-19h)
        heures = list(range(7, 20))
        jours  = [(datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
                  for i in range(6, -1, -1)]
        grid   = np.zeros((len(jours), len(heures)))

        for row in raw:
            d = str(row["date"])
            h = int(str(row["h"]))
            if d in jours and h in heures:
                gi = jours.index(d)
                hi = heures.index(h)
                grid[gi][hi] = row["nb"]

        self.fig_heat.clear()
        ax = self.fig_heat.add_subplot(111)
        ax.set_facecolor(BG2); self.fig_heat.patch.set_facecolor(BG2)

        cmap = LinearSegmentedColormap.from_list(
            "sv", [BG3, "#7c4d00", AMBER, RED], N=256)
        vmax = max(grid.max(), 1)
        ax.imshow(grid, aspect="auto", cmap=cmap,
                  vmin=0, vmax=vmax, interpolation="nearest")

        # Labels axes
        jours_fr = []
        for d in jours:
            try:
                dt = datetime.strptime(d, "%Y-%m-%d")
                fr = JOURS_FR.get(dt.strftime("%a"), dt.strftime("%a"))
                jours_fr.append(fr)
            except:
                jours_fr.append(d[-5:])

        ax.set_xticks(range(len(heures)))
        ax.set_xticklabels([f"{h}h" for h in heures], color="#475569", fontsize=8)
        ax.set_yticks(range(len(jours)))
        ax.set_yticklabels(jours_fr, color="#475569", fontsize=8)
        ax.tick_params(length=0)
        for spine in ax.spines.values(): spine.set_visible(False)
        ax.set_xticks(np.arange(-0.5, len(heures), 1), minor=True)
        ax.set_yticks(np.arange(-0.5, len(jours), 1), minor=True)
        ax.grid(which="minor", color=BG2, linewidth=1.5)

        self.fig_heat.tight_layout(pad=0.3)
        self.canvas_heat.draw()

    # ─── BARRES EPI ─────────────────────────────────────

    def _update_epi_bars(self):
        epi_data = get_conformite_par_epi()

        # Vider le layout existant
        while self.epi_bars_layout.count():
            item = self.epi_bars_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()

        EPI_FR = {
            "Helmet":        "Casque",
            "Vest":          "Gilet",
            "Gloves":        "Gants",
            "Glasses":       "Lunettes",
            "Mask":          "Masque",
            "Safety Shoes":  "Chaussures",
            "Ear Protection":"Protection auditive",
        }

        if not epi_data:
            lbl = QLabel("Aucune donnée — démarrez la surveillance")
            lbl.setStyleSheet(f"color:#2a3a4d;font-size:11px;padding:8px;")
            self.epi_bars_layout.addWidget(lbl)
            return

        for epi, pct in epi_data.items():
            nom_fr = EPI_FR.get(epi, epi)
            color  = GREEN if pct >= 80 else AMBER if pct >= 60 else RED

            row_w = QWidget(); row_w.setStyleSheet("background:transparent;")
            rh = QHBoxLayout(row_w); rh.setContentsMargins(0,0,0,0); rh.setSpacing(8)

            name_l = QLabel(nom_fr); name_l.setFixedWidth(130)
            name_l.setStyleSheet(f"color:#94a3b8;font-size:11px;font-weight:600;")

            track = QFrame(); track.setFixedHeight(8)
            track.setStyleSheet(f"background:#0a0c0f;border-radius:4px;")
            fill = QFrame(track)
            fill.setGeometry(0, 0, int(pct * 1.5), 8)
            fill.setStyleSheet(f"background:{color};border-radius:4px;")

            pct_l = QLabel(f"{pct:.1f}%"); pct_l.setFixedWidth(45)
            pct_l.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            pct_l.setStyleSheet(f"color:{color};{MONO}font-size:11px;font-weight:700;")

            rh.addWidget(name_l); rh.addWidget(track, 1); rh.addWidget(pct_l)
            self.epi_bars_layout.addWidget(row_w)

    # ─── TABLE ZONES ─────────────────────────────────────

    def _update_table_zones(self):
        zones_data = get_conformite_par_zone()
        self.table.setRowCount(0)

        if not zones_data:
            self.table.setRowCount(1)
            item = QTableWidgetItem("Aucune donnée — démarrez la surveillance")
            item.setForeground(QColor("#2a3a4d"))
            self.table.setItem(0, 0, item)
            return

        for zone_info in zones_data:
            row = self.table.rowCount()
            self.table.insertRow(row)

            z_item = QTableWidgetItem(zone_info["zone"].capitalize())
            z_item.setForeground(QColor("#e2e8f0"))
            self.table.setItem(row, 0, z_item)

            p_item = QTableWidgetItem(str(zone_info["nb_personnes"]))
            p_item.setForeground(QColor(BLUE))
            p_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 1, p_item)

            a_item = QTableWidgetItem(str(zone_info["nb_alertes"]))
            a_color = RED if zone_info["nb_alertes"] > 5 else AMBER if zone_info["nb_alertes"] > 0 else GREEN
            a_item.setForeground(QColor(a_color))
            a_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 2, a_item)

            pct = zone_info["conformite_pct"]
            c_item = QTableWidgetItem(f"{pct:.1f}%")
            c_color = GREEN if pct >= 80 else AMBER if pct >= 60 else RED
            c_item.setForeground(QColor(c_color))
            c_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 3, c_item)
            self.table.setRowHeight(row, 42)

        self.table.setFixedHeight(min(42 * len(zones_data) + 40, 260))

    # ─── EXPORTS ────────────────────────────────────────

    def _export_pdf(self):
        try:
            from reports.report_generator import ReportGenerator
            chemin = ReportGenerator().generer_rapport_dashboard()
            QMessageBox.information(self, "Export PDF",
                f"✅ Rapport exporté :\n{chemin}")
        except Exception as e:
            QMessageBox.warning(self, "Erreur", f"❌ {e}")

    def _export_csv_alertes(self):
        try:
            from reports.report_generator import ReportGenerator
            chemin = ReportGenerator().exporter_alertes_csv()
            QMessageBox.information(self, "Export CSV",
                f"✅ CSV alertes exporté :\n{chemin}")
        except Exception as e:
            QMessageBox.warning(self, "Erreur", f"❌ {e}")

    def _export_csv_ops(self):
        try:
            from reports.report_generator import ReportGenerator
            chemin = ReportGenerator().exporter_operateurs_csv()
            QMessageBox.information(self, "Export CSV",
                f"✅ CSV opérateurs exporté :\n{chemin}")
        except Exception as e:
            QMessageBox.warning(self, "Erreur", f"❌ {e}")