# ============================================================
#  SafeVision — ui/live_module.py  v3.3
#
#  Corrections :
#  - Stats visage/conformité affichées MÊME sans YOLO
#  - Mise à jour immédiate après reconnaissance opérateur
#  - Alerte sonore déclenchée dès la première reconnaissance
#  - Sans YOLO : affiche "MODÈLE ABSENT" clairement
# ============================================================
import cv2, time
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QGridLayout,
    QLabel, QScrollArea, QFrame, QPushButton
)
from PyQt6.QtCore import Qt, QTime
from PyQt6.QtGui  import QImage, QPixmap

BG     = "#0a0c0f"
BG2    = "#0f1217"
BG3    = "#151921"
BORDER = "#1e2d3d"
AMBER  = "#f59e0b"
GREEN  = "#10b981"
RED    = "#ef4444"
BLUE   = "#3b82f6"
MONO   = "font-family:'Courier New',monospace;"

CAMS_INFO = [
    {"id": 0,  "nom": "CAM-01", "zone": "Zone A (Assemblage)",  "real": True},
    {"id": -1, "nom": "CAM-02", "zone": "Zone B (Soudure)",     "real": False},
    {"id": -2, "nom": "CAM-03", "zone": "Zone C (Stock)",       "real": False},
    {"id": -3, "nom": "CAM-04", "zone": "Zone D (Maintenance)", "real": False},
]

YOLO_MS        = 500
FACE_MS        = 1000  # identité d'un opérateur : 1 vérification/s suffit
ALERT_COOLDOWN = 12


class LiveModule(QWidget):
    def __init__(self, camera_manager, epi_detector, alert_manager,
                 face_manager=None):
        super().__init__()
        self.camera_manager = camera_manager
        self.epi_detector   = epi_detector
        self.alert_manager  = alert_manager
        self.face_manager   = face_manager
        self._recording     = False
        self._tick_count    = 0
        self._db_tick       = 0
        self._t_yolo        = 0.0
        self._t_face        = 0.0
        self._t_alert       = 0.0
        # Résultats YOLO
        self._dets          = []
        self._epi_ok        = []
        self._epi_abs       = []
        self._alertes       = []
        self._zone          = "entree"
        self._yolo_ready    = False
        self._id_resultat_analyse = -1
        self._derniere_signature  = None
        self._css_cache           = {}
        # Résultats visage
        self._operateur     = None
        self._nb_visages    = 0
        self._build()

    def set_recording(self, state: bool):
        self._recording = state

    # ─── BUILD ──────────────────────────────────────────

    def _build(self):
        self.setStyleSheet(f"background:{BG};")
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        feeds = QWidget()
        feeds.setStyleSheet(f"background:{BG};")
        grid  = QGridLayout(feeds)
        grid.setContentsMargins(2, 2, 2, 2)
        grid.setSpacing(2)

        self.feed_containers    = {}
        self.feed_img_labels    = {}
        self.feed_fps_labels    = {}
        self.feed_alert_banners = {}
        self.feed_banner_texts  = {}

        for i, cam in enumerate(CAMS_INFO):
            grid.addWidget(self._make_feed(cam), i // 2, i % 2)

        h.addWidget(feeds, 3)
        h.addWidget(self._build_sidebar(), 0)

    def _make_feed(self, cam):
        cid = cam["id"]
        c   = QFrame()
        c.setStyleSheet(f"background:{BG3};border:1px solid {BORDER};")
        v = QVBoxLayout(c)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # Bannière alerte
        banner = QWidget()
        banner.setFixedHeight(28)
        banner.setStyleSheet(
            f"background:rgba(239,68,68,0.18);border-bottom:2px solid {RED};")
        bh = QHBoxLayout(banner)
        bh.setContentsMargins(10, 0, 10, 0)
        bi = QLabel("⚠")
        bi.setStyleSheet(f"color:{RED};font-size:11px;font-weight:bold;")
        bt = QLabel("NON-CONFORMITÉ DÉTECTÉE")
        bt.setStyleSheet(
            f"color:{RED};font-size:10px;font-weight:700;"
            f"{MONO}letter-spacing:1px;")
        bh.addWidget(bi)
        bh.addWidget(bt)
        bh.addStretch()
        banner.setVisible(False)
        self.feed_alert_banners[cid] = banner
        self.feed_banner_texts[cid]  = bt
        v.addWidget(banner)

        if cam["real"]:
            img = QLabel()
            img.setAlignment(Qt.AlignmentFlag.AlignCenter)
            img.setMinimumHeight(160)
            img.setStyleSheet(
                f"background:{BG3};color:{AMBER};font-size:12px;")
            img.setText("⏳  Connexion caméra en cours...")
            v.addWidget(img, 1)
        else:
            ph = QWidget()
            ph.setStyleSheet(f"background:{BG3};")
            pv = QVBoxLayout(ph)
            pv.setAlignment(Qt.AlignmentFlag.AlignCenter)
            for txt, sz, col in [
                ("✓", 42, "#2a3a4d"),
                ("Zone vide", 13, "#2a3a4d"),
                ("Aucune personne détectée", 11, "#1a2535"),
            ]:
                l = QLabel(txt)
                l.setAlignment(Qt.AlignmentFlag.AlignCenter)
                l.setStyleSheet(
                    f"color:{col};font-size:{sz}px;background:transparent;")
                pv.addWidget(l)
            v.addWidget(ph, 1)
            img = None
        self.feed_img_labels[cid] = img

        # Barre basse
        sb = QWidget()
        sb.setFixedHeight(26)
        sb.setStyleSheet(
            f"background:rgba(0,0,0,0.65);border-top:1px solid {BORDER};")
        sh = QHBoxLayout(sb)
        sh.setContentsMargins(10, 0, 10, 0)
        sh.setSpacing(8)
        rc = QLabel("● REC" if cam["real"] else "● CAM")
        rc.setStyleSheet(
            f"color:{RED if cam['real'] else '#475569'};"
            f"font-size:10px;font-weight:700;{MONO}background:transparent;")
        cn = QLabel(f"📷 {cam['nom']} — {cam['zone']}")
        cn.setStyleSheet(
            f"color:#94a3b8;font-size:10px;{MONO}background:transparent;")
        fp = QLabel("—")
        fp.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        fp.setStyleSheet(
            f"color:{GREEN};font-size:10px;{MONO}background:transparent;")
        sh.addWidget(rc)
        sh.addWidget(cn)
        sh.addStretch()
        sh.addWidget(fp)
        self.feed_fps_labels[cid] = fp
        v.addWidget(sb)
        self.feed_containers[cid] = c
        return c

    def _build_sidebar(self):
        sb = QWidget()
        sb.setFixedWidth(285)
        sb.setStyleSheet(f"background:{BG2};border-left:1px solid {BORDER};")
        v = QVBoxLayout(sb)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # Onglets
        tabs = QWidget()
        tabs.setFixedHeight(42)
        tabs.setStyleSheet(f"background:{BG};border-bottom:1px solid {BORDER};")
        th = QHBoxLayout(tabs)
        th.setContentsMargins(8, 6, 8, 6)
        th.setSpacing(4)
        for lbl, active in [("TOUT", True), ("CAM-01", False)]:
            t = QPushButton(lbl)
            t.setFixedHeight(28)
            t.setCursor(Qt.CursorShape.PointingHandCursor)
            t.setStyleSheet(self._tab_style(active))
            th.addWidget(t)
        v.addWidget(tabs)

        # ── Panneau opérateur reconnu ────────────────────
        self.op_panel = QWidget()
        self.op_panel.setFixedHeight(54)
        self.op_panel.setStyleSheet(
            f"background:rgba(16,185,129,0.06);"
            f"border-bottom:1px solid {BORDER};")
        op_h = QHBoxLayout(self.op_panel)
        op_h.setContentsMargins(14, 6, 14, 6)
        op_ic = QLabel("👤")
        op_ic.setStyleSheet("font-size:18px;background:transparent;")
        self.op_name = QLabel("Aucun opérateur reconnu")
        self.op_name.setStyleSheet(
            f"color:#475569;font-size:11px;font-weight:600;"
            f"background:transparent;")
        self.op_role = QLabel("")
        self.op_role.setStyleSheet(
            f"color:#475569;font-size:9px;{MONO}background:transparent;")
        op_col = QVBoxLayout()
        op_col.setSpacing(2)
        op_col.addWidget(self.op_name)
        op_col.addWidget(self.op_role)
        op_h.addWidget(op_ic)
        op_h.addLayout(op_col)
        op_h.addStretch()
        v.addWidget(self.op_panel)

        # ── Stats 2x2 ────────────────────────────────────
        v.addWidget(self._section_lbl("STATISTIQUES TEMPS RÉEL"))
        sg = QWidget()
        sg.setStyleSheet("background:transparent;")
        g  = QGridLayout(sg)
        g.setContentsMargins(10, 4, 10, 8)
        g.setSpacing(8)
        self.sb_pers = self._stat_box("0", "PERSONNES",  GREEN)
        self.sb_alrt = self._stat_box("0", "ALERTES",    RED)
        self.sb_conf = self._stat_box("—", "CONFORMITÉ", AMBER)
        self.sb_dets = self._stat_box("0", "DÉTECTIONS", BLUE)
        g.addWidget(self.sb_pers, 0, 0)
        g.addWidget(self.sb_alrt, 0, 1)
        g.addWidget(self.sb_conf, 1, 0)
        g.addWidget(self.sb_dets, 1, 1)
        v.addWidget(sg)
        v.addWidget(self._hsep())

        # ── Indicateur modèle ────────────────────────────
        self.model_banner = QWidget()
        self.model_banner.setFixedHeight(28)
        self.model_banner.setStyleSheet(
            f"background:rgba(239,68,68,0.08);"
            f"border-bottom:1px solid rgba(239,68,68,0.2);")
        mb_h = QHBoxLayout(self.model_banner)
        mb_h.setContentsMargins(14, 0, 14, 0)
        self.model_lbl = QLabel("⚠  Modèle YOLO absent — détection EPI inactive")
        self.model_lbl.setStyleSheet(
            f"color:{RED};font-size:9px;{MONO}background:transparent;")
        mb_h.addWidget(self.model_lbl)
        # Masquer si YOLO est chargé
        if self.epi_detector.modele_charge:
            self.model_banner.setVisible(False)
        v.addWidget(self.model_banner)

        # ── Barres EPI ───────────────────────────────────
        v.addWidget(self._section_lbl("TAUX CONFORMITÉ / EPI"))
        ew = QWidget()
        ew.setStyleSheet("background:transparent;")
        ev = QVBoxLayout(ew)
        ev.setContentsMargins(12, 4, 12, 8)
        ev.setSpacing(8)
        self.epi_pct   = {}
        self.epi_fills = {}
        for nom, col in [("Casque", AMBER), ("Gilet", GREEN),
                          ("Gants", RED),   ("Lunettes", GREEN),
                          ("Masque", GREEN)]:
            row = QHBoxLayout()
            row.setSpacing(6)
            nl = QLabel(nom)
            nl.setFixedWidth(68)
            nl.setStyleSheet("color:#94a3b8;font-size:11px;font-weight:600;")
            trk = QFrame()
            trk.setFixedHeight(6)
            trk.setStyleSheet("background:#0a0c0f;border-radius:3px;")
            fl = QFrame(trk)
            fl.setGeometry(0, 0, 0, 6)
            fl.setStyleSheet(f"background:{col};border-radius:3px;")
            pl = QLabel("—")
            pl.setFixedWidth(38)
            pl.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            pl.setStyleSheet(
                f"color:{col};{MONO}font-size:10px;font-weight:700;")
            row.addWidget(nl)
            row.addWidget(trk, 1)
            row.addWidget(pl)
            ev.addLayout(row)
            self.epi_pct[nom]   = pl
            self.epi_fills[nom] = (fl, trk, col)
        v.addWidget(ew)
        v.addWidget(self._hsep())

        # ── Journal alertes ──────────────────────────────
        v.addWidget(self._section_lbl("JOURNAL DES ALERTES"))
        self.log_w = QWidget()
        self.log_w.setStyleSheet("background:transparent;")
        self.log_l = QVBoxLayout(self.log_w)
        self.log_l.setContentsMargins(8, 4, 8, 4)
        self.log_l.setSpacing(4)
        self.log_l.addStretch()
        scr = QScrollArea()
        scr.setWidget(self.log_w)
        scr.setWidgetResizable(True)
        scr.setStyleSheet(
            f"QScrollArea{{border:none;background:{BG2};}}"
            "QScrollBar:vertical{width:4px;background:#0f1217;}"
            "QScrollBar::handle:vertical{background:#2a3a4d;border-radius:2px;}")
        v.addWidget(scr, 1)
        return sb

    # ─── HELPERS ────────────────────────────────────────

    def _tab_style(self, active):
        if active:
            return (f"QPushButton{{background:rgba(245,158,11,0.12);"
                    f"border:1px solid rgba(245,158,11,0.3);"
                    f"border-radius:3px;color:{AMBER};"
                    f"font-size:9px;font-weight:700;{MONO}}}")
        return (f"QPushButton{{background:transparent;"
                f"border:1px solid {BORDER};border-radius:3px;"
                f"color:#475569;font-size:9px;font-weight:700;{MONO}}}"
                f"QPushButton:hover{{border-color:{AMBER};color:{AMBER};}}")

    def _section_lbl(self, text):
        w = QWidget()
        w.setFixedHeight(34)
        h = QHBoxLayout(w)
        h.setContentsMargins(14, 8, 14, 4)
        l = QLabel(text)
        l.setStyleSheet(
            f"color:#475569;font-size:9px;letter-spacing:2px;"
            f"{MONO}font-weight:700;")
        h.addWidget(l)
        return w

    def _stat_box(self, val, label, color):
        f = QFrame()
        f.setStyleSheet(
            f"background:{BG};border:1px solid {BORDER};border-radius:4px;")
        v = QVBoxLayout(f)
        v.setContentsMargins(8, 8, 8, 8)
        v.setAlignment(Qt.AlignmentFlag.AlignCenter)
        vl = QLabel(val)
        vl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        vl.setStyleSheet(
            f"color:{color};font-size:24px;font-weight:800;border:none;")
        ll = QLabel(label)
        ll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ll.setStyleSheet(f"color:#475569;font-size:9px;{MONO}border:none;")
        v.addWidget(vl)
        v.addWidget(ll)
        f._val = vl
        return f

    def _hsep(self):
        s = QFrame()
        s.setFixedHeight(1)
        s.setStyleSheet(f"background:{BORDER};")
        return s

    def _add_log(self, severity, msg, cam, t):
        c = {"danger": RED, "warn": AMBER, "ok": GREEN}.get(severity, "#94a3b8")
        item = QFrame()
        item.setStyleSheet(
            f"background:{BG3};border-radius:3px;border-left:3px solid {c};")
        v = QVBoxLayout(item)
        v.setContentsMargins(8, 6, 8, 6)
        v.setSpacing(2)
        for txt, st in [
            (t,   f"color:#475569;font-size:9px;{MONO}"),
            (msg, f"color:{c};font-size:10px;font-weight:bold;{MONO}"),
            (cam, f"color:#475569;font-size:9px;{MONO}"),
        ]:
            l = QLabel(txt)
            l.setStyleSheet(st)
            v.addWidget(l)
        self.log_l.insertWidget(self.log_l.count() - 1, item)
        if self.log_l.count() > 16:
            w = self.log_l.takeAt(0)
            if w.widget():
                w.widget().deleteLater()

    def _update_epi_bar(self, nom, pct):
        """
        pct = 0-100  → barre colorée + pourcentage
        pct = None   → barre vide + "—" (aucune donnée)
        """
        if nom not in self.epi_fills:
            return
        fl, trk, _ = self.epi_fills[nom]

        if pct is None:
            # Aucune donnée — barre vide
            fl.setGeometry(0, 0, 0, 6)
            fl.setStyleSheet(f"background:#2a3a4d;border-radius:3px;")
            self.epi_pct[nom].setText("—")
            self.epi_pct[nom].setStyleSheet(
                f"color:#475569;{MONO}font-size:10px;font-weight:700;")
        else:
            col = GREEN if pct >= 80 else AMBER if pct >= 40 else RED
            fl.setGeometry(0, 0, int(pct / 100 * (trk.width() or 130)), 6)
            fl.setStyleSheet(f"background:{col};border-radius:3px;")
            self.epi_pct[nom].setText(f"{pct}%")
            self.epi_pct[nom].setStyleSheet(
                f"color:{col};{MONO}font-size:10px;font-weight:700;")

    def _update_op_panel(self, op):
        """Met à jour le panneau opérateur — appelé immédiatement."""
        if op:
            self.op_panel.setStyleSheet(
                f"background:rgba(16,185,129,0.12);"
                f"border-bottom:1px solid rgba(16,185,129,0.4);")
            self.op_name.setText(
                f"{op.get('prenom', '')} {op.get('nom', '')}")
            self.op_name.setStyleSheet(
                f"color:{GREEN};font-size:11px;font-weight:700;"
                f"background:transparent;")
            self.op_role.setText(
                f"● {op.get('responsabilite', '')}")
            self.op_role.setStyleSheet(
                f"color:{GREEN};font-size:9px;{MONO}background:transparent;")
        else:
            self.op_panel.setStyleSheet(
                f"background:rgba(16,185,129,0.06);"
                f"border-bottom:1px solid {BORDER};")
            self.op_name.setText("Aucun opérateur reconnu")
            self.op_name.setStyleSheet(
                f"color:#475569;font-size:11px;font-weight:600;"
                f"background:transparent;")
            self.op_role.setText("")

    def _dessiner_conformite(self, frame, alertes, epi_ok, nb_visages):
        """Bandeau de conformité sur la frame vidéo."""
        h_f, w_f = frame.shape[:2]

        if alertes:
            epis = ", ".join(a["epi"] for a in alertes[:3])
            txt  = f"NON-CONFORME : {epis}"
            bg   = (20, 20, 150)
            fg   = (60, 60, 239)
        elif epi_ok and nb_visages > 0:
            txt = f"CONFORME  ({len(epi_ok)} EPI detectes)"
            bg  = (20, 80, 20)
            fg  = (50, 200, 50)
        elif nb_visages > 0 and not self._yolo_ready:
            txt = "Modele YOLO absent - installer PyTorch CPU"
            bg  = (60, 40, 0)
            fg  = (200, 140, 0)
        else:
            return

        cv2.rectangle(frame, (0, h_f - 36), (w_f, h_f), bg, -1)
        cv2.putText(frame, txt, (10, h_f - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.52, fg, 2)

    # ─── MISES À JOUR QT ÉCONOMES ───────────────────────
    # setStyleSheet() force Qt à recalculer le style de tout le
    # sous-arbre du widget : ne l'appeler que si la valeur change.

    def _css(self, widget, css):
        if self._css_cache.get(id(widget)) != css:
            self._css_cache[id(widget)] = css
            widget.setStyleSheet(css)

    @staticmethod
    def _txt(widget, texte):
        if widget.text() != texte:
            widget.setText(texte)

    # ─── BOUCLE PRINCIPALE ──────────────────────────────

    def rafraichir(self):
        self._tick_count += 1
        now = time.time()

        # Prendre le premier cam_id disponible (pas hardcodé à 0)
        ids = self.camera_manager.get_ids()
        if not ids:
            return
        cam_id = ids[0]

        # ── 1. Frame caméra ──────────────────────────────
        frame   = self.camera_manager.get_frame(cam_id)
        img_lbl = self.feed_img_labels.get(cam_id)
        if frame is None:
            if img_lbl:
                self._txt(img_lbl, "⚠  Caméra non disponible")
                self._css(img_lbl, 
                    f"background:{BG3};color:{AMBER};font-size:12px;")
            return

        # Rien de nouveau (même image caméra, même résultat YOLO) → on ne
        # redessine pas : libère le GIL pour les threads caméra/YOLO.
        signature = (id(frame), self.epi_detector.get_id_resultat())
        if signature == self._derniere_signature:
            return
        self._derniere_signature = signature

        # ── 2. Soumettre à YOLO (~500ms) ─────────────────
        if now - self._t_yolo >= YOLO_MS / 1000:
            self.epi_detector.soumettre_frame(frame)
            self._t_yolo = now

        # ── 3. Soumettre à FaceRecog (~350ms) ────────────
        # Visages : seulement si YOLO voit quelqu'un (ou n'est pas encore
        # prêt) — une scène vide ne coûte rien.
        personne_visible = bool(self._dets) or not self._yolo_ready
        if (self.face_manager and personne_visible
                and now - self._t_face >= FACE_MS / 1000):
            self.face_manager.soumettre_frame(frame)
            self._t_face = now

        # ── 4. Résultat YOLO ─────────────────────────────
        # On affiche TOUJOURS l'image caméra la plus récente (fluide, ~fps
        # caméra) et on y superpose les dernières détections YOLO, qui
        # arrivent au rythme de l'inférence (~1/s sur CPU).
        frame_yolo, detections = self.epi_detector.get_dernier_resultat()
        if frame_yolo is not None:
            from core.epi_detector import dessiner_detections
            frame_ann = dessiner_detections(
                frame.copy(), detections, self.epi_detector.derniere_latence_ms)
            self._yolo_ready = True
            self.model_banner.setVisible(False)
            self._dets    = detections
            self._epi_ok  = self.epi_detector.get_epi_detectes(detections)
            self._epi_abs = self.epi_detector.get_epi_absents(detections)
            self._zone    = self.camera_manager.get_zone(cam_id) or "entree"
            # N'analyser qu'une fois par NOUVELLE inférence : le lissage
            # temporel de l'AlertManager compte des inférences, pas des ticks.
            id_res = self.epi_detector.get_id_resultat()
            if id_res != self._id_resultat_analyse:
                self._id_resultat_analyse = id_res
                nb_vis = (len(self.face_manager.get_reconnaissances()[0])
                          if self.face_manager else 0)
                self._alertes = self.alert_manager.analyser(
                    self._epi_ok, self._zone, self._epi_abs, camera_id=cam_id,
                    personne_presente=self.alert_manager.personne_presente(
                        detections, nb_vis))
        else:
            # Pas de YOLO → utiliser le frame brut
            frame_ann = frame.copy()

        # ── 5. Résultat FaceRecog ─────────────────────────
        reconnaissances = []
        if self.face_manager:
            reconnaissances, op = self.face_manager.get_reconnaissances()
            if not personne_visible:      # scène vide : ignorer l'ancien résultat
                reconnaissances, op = [], None
            self._nb_visages = len(reconnaissances)

            # Mise à jour immédiate du panneau opérateur
            if op != self._operateur:
                self._operateur = op
                self._update_op_panel(op)
                # Si nouvel opérateur reconnu → log immédiat
                if op:
                    self._add_log(
                        "ok",
                        f"✓ {op.get('prenom','')} {op.get('nom','')} reconnu",
                        f"CAM-01 — {op.get('responsabilite','')}",
                        QTime.currentTime().toString("hh:mm:ss"))

            # Dessiner les visages sur la frame
            if reconnaissances:
                self.face_manager.annoter_visages(frame_ann, reconnaissances)

            # Stats PERSONNES = max(personnes YOLO, visages détectés)
            nb_pers_face = self._nb_visages
        else:
            reconnaissances = []
            nb_pers_face = 0

        # ── 6. Overlay conformité ─────────────────────────
        self._dessiner_conformite(
            frame_ann, self._alertes, self._epi_ok, self._nb_visages)

        # ── 7. Afficher frame ─────────────────────────────
        if img_lbl:
            # Réduction OpenCV (INTER_AREA, rapide) AVANT conversion Qt :
            # bien moins coûteux que QPixmap.scaled(Smooth) sur du 1280x720
            h_f, w_f = frame_ann.shape[:2]
            ech = min(img_lbl.width() / w_f, img_lbl.height() / h_f)
            if 0 < ech < 1:
                frame_ann = cv2.resize(
                    frame_ann, (max(1, int(w_f*ech)), max(1, int(h_f*ech))),
                    interpolation=cv2.INTER_LINEAR)
            h_f, w_f, ch = frame_ann.shape
            rgb  = cv2.cvtColor(frame_ann, cv2.COLOR_BGR2RGB)
            qimg = QImage(rgb.data, w_f, h_f, w_f * ch,
                          QImage.Format.Format_RGB888)
            px   = QPixmap.fromImage(qimg)
            if ech >= 1:
                px = px.scaled(img_lbl.width(), img_lbl.height(),
                               Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.FastTransformation)
            img_lbl.setPixmap(px)
            self._css(img_lbl, f"background:{BG3};")

        # ── 8. Bannière alerte + alertes vocales par personne ─
        if self._alertes and self._yolo_ready:
            is_crit = any(a["severite"] == "CRITIQUE" for a in self._alertes)
            bc = RED if is_crit else AMBER
            self._css(self.feed_containers[cam_id], 
                f"background:{BG3};border:2px solid {bc};")
            self.feed_alert_banners[cam_id].setVisible(True)
            epi0 = self._alertes[0]["epi"]
            self._txt(self.feed_banner_texts[cam_id], 
                f"NON-CONFORMITÉ — {epi0.upper()} MANQUANT")
            self._txt(self.feed_fps_labels[cam_id], "⚠ ALERTE!")
            self._css(self.feed_fps_labels[cam_id], 
                f"color:{bc};font-size:10px;font-weight:bold;"
                f"{MONO}background:transparent;")

            # ── Alertes vocales pour CHAQUE personne détectée ─
            if self.face_manager and now - self._t_alert >= ALERT_COOLDOWN:
                self._t_alert = now
                sev = "danger" if is_crit else "warn"

                nb_pers_total = max(
                    sum(1 for d in self._dets if d.get("classe","").lower()=="person"),
                    nb_pers_face)

                if nb_pers_total == 0:
                    nb_pers_total = 1  # au moins 1 si alerte déclenchée

                # Collecter les opérateurs reconnus dans le cadre
                ops_reconnus = [
                    r["operateur"] for r in reconnaissances
                    if r.get("reconnu") and r.get("operateur")
                ]
                nb_inconnus = max(0, nb_pers_total - len(ops_reconnus))

                # 1. Alertes nominatives pour chaque opérateur reconnu
                for op in ops_reconnus:
                    nom_op = f"{op.get('prenom','')} {op.get('nom','')}"
                    role   = op.get("responsabilite", "")
                    for alerte in self._alertes:
                        self._add_log(
                            sev,
                            f"⚡ {alerte['epi'].upper()} ABSENT — {nom_op} ({role})",
                            f"CAM-01 — Zone {self._zone}",
                            QTime.currentTime().toString("hh:mm:ss"))
                    # Message vocal : prénom + nom + rôle + EPI manquants
                    epis_txt = ", ".join(
                        self.face_manager._get_epi_vocal(a["epi"])
                        for a in self._alertes[:2])
                    self.face_manager.alerte_vocale_complete(op, self._alertes)

                # 2. Alertes génériques pour les inconnus
                for _ in range(nb_inconnus):
                    for alerte in self._alertes:
                        self._add_log(
                            sev,
                            f"⚡ {alerte['epi'].upper()} ABSENT — Personne non enregistrée",
                            f"CAM-01 — Zone {self._zone}",
                            QTime.currentTime().toString("hh:mm:ss"))
                    self.face_manager.alerte_vocale_complete(None, self._alertes)
        else:
            self._css(self.feed_containers[cam_id], 
                f"background:{BG3};border:1px solid {BORDER};")
            self.feed_alert_banners[cam_id].setVisible(False)
            if self._yolo_ready:
                fps_v = self.camera_manager.get_fps(cam_id)
                self._txt(self.feed_fps_labels[cam_id], f"{fps_v:.0f} fps")
                self._css(self.feed_fps_labels[cam_id], 
                    f"color:{GREEN};font-size:10px;"
                    f"{MONO}background:transparent;")

        # ── 9. Stats sidebar — valeurs réelles uniquement ────
        nb_pers_yolo = sum(
            1 for d in self._dets if d.get("classe", "").lower() == "person")
        if nb_pers_yolo == 0 and (self._epi_ok or self._epi_abs or self._alertes):
            nb_pers_yolo = 1
        nb_pers = max(nb_pers_yolo, nb_pers_face)
        nb_alrt = len(self._alertes)
        nb_dets = len(self._dets)

        self._txt(self.sb_pers._val, str(nb_pers))
        self._txt(self.sb_alrt._val, str(nb_alrt))
        self._txt(self.sb_dets._val, str(nb_dets))

        # Conformité = calcul réel uniquement si YOLO actif ET personnes détectées
        if self._yolo_ready and nb_pers > 0:
            nb_nc = min(nb_alrt, nb_pers)
            conf = max(0, min(100, int((nb_pers - nb_nc) / nb_pers * 100)))
            c    = GREEN if conf >= 80 else AMBER if conf >= 60 else RED
            self._txt(self.sb_conf._val, f"{conf}%")
            self._css(self.sb_conf._val, 
                f"color:{c};font-size:24px;font-weight:800;border:none;")
        elif not self._yolo_ready:
            # YOLO absent — indiquer clairement
            self._txt(self.sb_conf._val, "—")
            self._css(self.sb_conf._val, 
                f"color:#475569;font-size:24px;font-weight:800;border:none;")
        else:
            # YOLO actif mais aucune personne visible
            self._txt(self.sb_conf._val, "—")
            self._css(self.sb_conf._val, 
                f"color:#475569;font-size:24px;font-weight:800;border:none;")

        # ── 10. Barres EPI — uniquement vraies valeurs ───────
        if self._tick_count % 30 == 0:
            for nom, cls in [("Casque", "Helmet"), ("Gilet", "Vest"),
                              ("Gants", "Gloves"),  ("Lunettes", "Glasses"),
                              ("Masque", "Mask")]:
                if not self._yolo_ready:
                    # YOLO pas encore prêt → "—" (aucune donnée)
                    self._update_epi_bar(nom, None)
                elif cls in self._epi_ok:
                    # Détecté PRÉSENT par YOLO
                    self._update_epi_bar(nom, 100)
                elif cls in self._epi_abs:
                    # Détecté ABSENT par YOLO
                    self._update_epi_bar(nom, 0)
                else:
                    # YOLO actif mais cet EPI non visible dans le cadre
                    self._update_epi_bar(nom, None)

        # ── 11. Snapshot DB (~5s) ─────────────────────────
        self._db_tick += 1
        if self._db_tick >= 150:
            self._db_tick = 0
            try:
                from core.database import sauvegarder_detection
                sauvegarder_detection(
                    camera_id=cam_id,
                    zone=self._zone,
                    nb_personnes=nb_pers,
                    nb_conforme=max(0, nb_pers - nb_alrt),
                    nb_alerte=nb_alrt,
                    epi_detectes=",".join(self._epi_ok),
                    epi_absents =",".join(self._epi_abs),
                )
            except Exception as e:
                print(f"⚠  snapshot DB : {e}")