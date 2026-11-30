# ============================================================
#  SafeVision — ui/enregistrement_module.py
#  Module d'enregistrement des opérateurs avec reconnaissance faciale
# ============================================================
import cv2
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QFrame, QScrollArea, QProgressBar,
    QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView
)
from PyQt6.QtCore  import Qt, QTimer, pyqtSignal, QThread
from PyQt6.QtGui   import QImage, QPixmap, QColor

from core.database  import (ajouter_operateur, get_operateurs,
                              supprimer_operateur, get_prochain_face_id)

BG     = "#0a0c0f"
BG2    = "#0f1217"
BG3    = "#151921"
BORDER = "#1e2d3d"
AMBER  = "#f59e0b"
GREEN  = "#10b981"
RED    = "#ef4444"
BLUE   = "#3b82f6"
MONO   = "font-family:'Courier New',monospace;"

RESPONSABILITES = [
    "Opérateur", "Technicien", "Superviseur", "Chef de chantier",
    "Ingénieur sécurité", "Visiteur", "Sous-traitant", "Stagiaire"
]

BTN_GREEN  = (f"QPushButton{{background:{GREEN};border:none;border-radius:4px;"
              f"color:#0a0c0f;font-size:11px;font-weight:700;padding:8px 16px;}}"
              f"QPushButton:hover{{background:#34d399;}}"
              f"QPushButton:disabled{{background:#1e2d3d;color:#475569;}}")
BTN_AMBER  = (f"QPushButton{{background:{AMBER};border:none;border-radius:4px;"
              f"color:#0a0c0f;font-size:11px;font-weight:700;padding:8px 16px;}}"
              f"QPushButton:hover{{background:#fbbf24;}}")
BTN_RED    = (f"QPushButton{{background:transparent;border:1px solid {RED};"
              f"border-radius:4px;color:{RED};font-size:11px;font-weight:600;padding:6px 14px;}}"
              f"QPushButton:hover{{background:rgba(239,68,68,0.1);}}")
BTN_GHOST  = (f"QPushButton{{background:transparent;border:1px solid #2a3a4d;"
              f"border-radius:4px;color:#94a3b8;font-size:11px;font-weight:600;padding:8px 16px;}}"
              f"QPushButton:hover{{border-color:{AMBER};color:{AMBER};}}")
FIELD_STYLE= (f"QLineEdit,QComboBox{{background:{BG3};border:1px solid {BORDER};"
              f"border-radius:4px;color:#e2e8f0;font-size:12px;padding:8px 12px;}}"
              f"QLineEdit:focus,QComboBox:focus{{border-color:{AMBER};}}"
              f"QComboBox::drop-down{{border:none;}}"
              f"QComboBox QAbstractItemView{{background:{BG3};color:#e2e8f0;"
              f"selection-background-color:rgba(245,158,11,0.2);}}")


class TrainWorker(QThread):
    finished = pyqtSignal(bool, str)

    def __init__(self, face_manager):
        super().__init__()
        self.face_manager = face_manager

    def run(self):
        ok, msg = self.face_manager.entrainer_modele()
        self.finished.emit(ok, msg)


class EnregistrementModule(QWidget):
    operateur_enregistre = pyqtSignal(dict)  # signal vers live_module

    def __init__(self, camera_manager, face_manager):
        super().__init__()
        self.camera_manager = camera_manager
        self.face_manager   = face_manager
        self._capture_actif = False
        self._echantillons  = []
        self._face_id_courant = None
        self._nb_cible      = 40  # images à capturer
        self.setStyleSheet(f"background:{BG};")
        self._build()

        # Timer caméra preview
        self._timer_cam = QTimer()
        self._timer_cam.timeout.connect(self._update_preview)
        # Démarré/arrêté par showEvent/hideEvent : la détection de visages
        # ne doit PAS tourner quand l'onglet est caché (elle ralentissait
        # tout le temps réel de l'onglet LIVE).

    def showEvent(self, e):
        super().showEvent(e)
        self._timer_cam.start(50)  # 20fps

    def hideEvent(self, e):
        super().hideEvent(e)
        self._timer_cam.stop()

    # ─── BUILD ──────────────────────────────────────────

    def _build(self):
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self._build_left(), 1)
        h.addWidget(self._build_right())

    def _build_left(self):
        """Partie gauche : formulaire + aperçu caméra."""
        w = QWidget(); w.setStyleSheet(f"background:{BG};")
        v = QVBoxLayout(w); v.setContentsMargins(20, 20, 10, 20); v.setSpacing(16)

        # ── Formulaire ──────────────────────────────────
        form_card = QFrame()
        form_card.setStyleSheet(f"background:{BG2};border:1px solid {BORDER};border-radius:6px;")
        fv = QVBoxLayout(form_card); fv.setContentsMargins(20, 16, 20, 16); fv.setSpacing(12)
        form_title = QLabel("INFORMATIONS DE L'OPÉRATEUR")
        form_title.setStyleSheet(f"color:#475569;font-size:9px;letter-spacing:2px;{MONO}font-weight:700;")
        fv.addWidget(form_title)

        # Champs
        for attr, placeholder in [
            ("field_prenom", "Prénom *"),
            ("field_nom",    "Nom *"),
        ]:
            field = QLineEdit(); field.setPlaceholderText(placeholder)
            field.setStyleSheet(FIELD_STYLE)
            fv.addWidget(field)
            setattr(self, attr, field)

        self.field_resp = QComboBox()
        self.field_resp.addItems(RESPONSABILITES)
        self.field_resp.setStyleSheet(FIELD_STYLE)
        fv.addWidget(self.field_resp)
        v.addWidget(form_card)

        # ── Aperçu caméra ────────────────────────────────
        cam_card = QFrame()
        cam_card.setStyleSheet(f"background:{BG2};border:1px solid {BORDER};border-radius:6px;")
        cv_ = QVBoxLayout(cam_card); cv_.setContentsMargins(0, 0, 0, 0); cv_.setSpacing(0)

        cam_header = QWidget(); cam_header.setFixedHeight(36)
        cam_header.setStyleSheet(f"background:{BG3};border-bottom:1px solid {BORDER};border-radius:6px 6px 0 0;")
        ch = QHBoxLayout(cam_header); ch.setContentsMargins(14, 0, 14, 0)
        h_lbl = QLabel("APERÇU CAMÉRA — CAPTURE VISAGE")
        h_lbl.setStyleSheet(f"color:#475569;font-size:9px;letter-spacing:2px;{MONO}font-weight:700;")
        self.cam_status = QLabel("● EN ATTENTE")
        self.cam_status.setStyleSheet(f"color:#475569;font-size:10px;{MONO}font-weight:700;")
        ch.addWidget(h_lbl); ch.addStretch(); ch.addWidget(self.cam_status)
        cv_.addWidget(cam_header)

        self.cam_preview = QLabel()
        self.cam_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cam_preview.setMinimumHeight(260)
        self.cam_preview.setStyleSheet(f"background:{BG3};color:#2a3a4d;font-size:12px;")
        self.cam_preview.setText("Caméra non disponible")
        cv_.addWidget(self.cam_preview, 1)

        # Barre progression capture
        self.progress = QProgressBar()
        self.progress.setFixedHeight(6)
        self.progress.setRange(0, self._nb_cible)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setStyleSheet(
            f"QProgressBar{{background:{BG3};border:none;border-top:1px solid {BORDER};}}"
            f"QProgressBar::chunk{{background:{AMBER};}}")
        cv_.addWidget(self.progress)

        self.progress_lbl = QLabel("0 / 0 images capturées")
        self.progress_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.progress_lbl.setFixedHeight(28)
        self.progress_lbl.setStyleSheet(f"color:#475569;font-size:10px;{MONO}background:{BG3};")
        cv_.addWidget(self.progress_lbl)
        v.addWidget(cam_card, 1)

        # ── Boutons ──────────────────────────────────────
        btn_row = QHBoxLayout(); btn_row.setSpacing(8)
        self.btn_capture = QPushButton("📷  DÉMARRER LA CAPTURE")
        self.btn_capture.setStyleSheet(BTN_AMBER)
        self.btn_capture.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_capture.clicked.connect(self._toggle_capture)

        self.btn_enregistrer = QPushButton("✅  ENREGISTRER L'OPÉRATEUR")
        self.btn_enregistrer.setStyleSheet(BTN_GREEN)
        self.btn_enregistrer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_enregistrer.setEnabled(False)
        self.btn_enregistrer.clicked.connect(self._enregistrer_operateur)

        btn_row.addWidget(self.btn_capture)
        btn_row.addWidget(self.btn_enregistrer)
        v.addLayout(btn_row)
        return w

    def _build_right(self):
        """Partie droite : liste des opérateurs enregistrés."""
        w = QWidget(); w.setFixedWidth(400)
        w.setStyleSheet(f"background:{BG2};border-left:1px solid {BORDER};")
        v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)

        # Header
        hdr = QWidget(); hdr.setFixedHeight(42)
        hdr.setStyleSheet(f"background:{BG3};border-bottom:1px solid {BORDER};")
        hh = QHBoxLayout(hdr); hh.setContentsMargins(14, 0, 14, 0)
        hl = QLabel("OPÉRATEURS ENREGISTRÉS")
        hl.setStyleSheet(f"color:#475569;font-size:9px;letter-spacing:2px;{MONO}font-weight:700;")
        self.nb_op_lbl = QLabel("0")
        self.nb_op_lbl.setStyleSheet(
            f"color:{AMBER};background:rgba(245,158,11,0.12);border:1px solid rgba(245,158,11,0.3);"
            f"border-radius:10px;padding:1px 8px;{MONO}font-size:10px;font-weight:700;")
        hh.addWidget(hl); hh.addStretch(); hh.addWidget(self.nb_op_lbl)
        v.addWidget(hdr)

        # Tableau
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Prénom Nom", "Rôle", "Images", "Action"])
        self.table.setStyleSheet(
            f"QTableWidget{{background:{BG2};color:#94a3b8;gridline-color:{BORDER};border:none;outline:none;}}"
            f"QHeaderView::section{{background:{BG3};color:#475569;padding:8px;{MONO}font-size:9px;"
            f"letter-spacing:1px;border:none;border-right:1px solid {BORDER};}}"
            f"QTableWidget::item{{padding:8px;{MONO}font-size:11px;border-bottom:1px solid {BORDER};}}"
            f"QTableWidget::item:selected{{background:rgba(245,158,11,0.08);}}")
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, 80)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        v.addWidget(self.table, 1)

        # Bouton réentraîner
        train_bar = QWidget(); train_bar.setFixedHeight(60)
        train_bar.setStyleSheet(f"background:{BG3};border-top:1px solid {BORDER};")
        th = QHBoxLayout(train_bar); th.setContentsMargins(14, 10, 14, 10)
        self.btn_train = QPushButton("🧠  RÉENTRAÎNER LE MODÈLE")
        self.btn_train.setStyleSheet(BTN_AMBER)
        self.btn_train.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_train.clicked.connect(self._entrainer)
        self.train_lbl = QLabel("")
        self.train_lbl.setStyleSheet(f"color:#475569;font-size:10px;{MONO}")
        th.addWidget(self.btn_train); th.addWidget(self.train_lbl, 1)
        v.addWidget(train_bar)

        self._rafraichir_table()
        return w

    # ─── LOGIQUE CAPTURE ────────────────────────────────

    def _toggle_capture(self):
        if not self._capture_actif:
            # Valider formulaire
            prenom = self.field_prenom.text().strip()
            nom    = self.field_nom.text().strip()
            if not prenom or not nom:
                QMessageBox.warning(self, "Champs manquants",
                    "⚠ Veuillez renseigner le prénom et le nom avant la capture.")
                return
            self._face_id_courant = get_prochain_face_id()
            self._echantillons.clear()
            self._capture_actif = True
            self.btn_capture.setText("⏹  ARRÊTER LA CAPTURE")
            self.btn_capture.setStyleSheet(BTN_RED)
            self.cam_status.setText("● CAPTURE EN COURS")
            self.cam_status.setStyleSheet(f"color:{RED};font-size:10px;{MONO}font-weight:700;")
        else:
            self._capture_actif = False
            self.btn_capture.setText("📷  DÉMARRER LA CAPTURE")
            self.btn_capture.setStyleSheet(BTN_AMBER)
            self.cam_status.setText("● ARRÊTÉE")
            self.cam_status.setStyleSheet(f"color:{AMBER};font-size:10px;{MONO}font-weight:700;")
            nb = len(self._echantillons)
            if nb >= 10:
                self.btn_enregistrer.setEnabled(True)
                self.cam_status.setText(f"✓ {nb} images — prêt à enregistrer")
                self.cam_status.setStyleSheet(f"color:{GREEN};font-size:10px;{MONO}font-weight:700;")

    def _update_preview(self):
        """Mise à jour de l'aperçu caméra + capture si actif."""
        frame = self.camera_manager.get_frame(0)
        if frame is None:
            return

        # Détecter les visages
        visages = self.face_manager.detecter_visages(frame)
        frame_show = frame.copy()

        for (x, y, w, h) in visages:
            if self._capture_actif:
                # Capturer cet échantillon
                if len(self._echantillons) < self._nb_cible:
                    echant = self.face_manager.capturer_visages(
                        frame, self._face_id_courant)
                    self._echantillons.extend(echant)
                    n = len(self._echantillons)
                    self.progress.setValue(n)
                    self.progress_lbl.setText(f"{n} / {self._nb_cible} images capturées")

                    if n >= self._nb_cible:
                        self._capture_actif = False
                        self.btn_capture.setText("📷  DÉMARRER LA CAPTURE")
                        self.btn_capture.setStyleSheet(BTN_AMBER)
                        self.btn_enregistrer.setEnabled(True)
                        self.cam_status.setText(f"✅ {n} images — prêt à enregistrer")
                        self.cam_status.setStyleSheet(
                            f"color:{GREEN};font-size:10px;{MONO}font-weight:700;")

                # Bordure verte pendant capture
                cv2.rectangle(frame_show, (x, y), (x+w, y+h), (0, 220, 0), 3)
                cv2.putText(frame_show, f"{len(self._echantillons)}/{self._nb_cible}",
                            (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 220, 0), 2)
            else:
                cv2.rectangle(frame_show, (x, y), (x+w, y+h), (245, 158, 11), 2)

        # Afficher dans le QLabel
        h_f, w_f, ch = frame_show.shape
        rgb  = cv2.cvtColor(frame_show, cv2.COLOR_BGR2RGB)
        qimg = QImage(rgb.data, w_f, h_f, w_f * ch, QImage.Format.Format_RGB888)
        px   = QPixmap.fromImage(qimg).scaled(
            self.cam_preview.width(), self.cam_preview.height(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        self.cam_preview.setPixmap(px)
        self.cam_preview.setStyleSheet(f"background:{BG3};")

    # ─── ENREGISTREMENT ─────────────────────────────────

    def _enregistrer_operateur(self):
        prenom = self.field_prenom.text().strip()
        nom    = self.field_nom.text().strip()
        resp   = self.field_resp.currentText()

        if not self._echantillons:
            QMessageBox.warning(self, "Aucune image",
                "⚠ Aucun visage capturé.\nDémarre la capture d'abord.")
            return

        # Sauvegarder les images
        dossier = self.face_manager.sauvegarder_echantillons(
            self._echantillons, self._face_id_courant)

        # Sauvegarder en base
        op_id = ajouter_operateur(
            nom=nom, prenom=prenom, responsabilite=resp,
            face_id=self._face_id_courant, face_images_path=dossier)

        # Entraîner le modèle
        self.btn_enregistrer.setEnabled(False)
        self.btn_enregistrer.setText("⏳  Entraînement...")
        ok, msg = self.face_manager.entrainer_modele()

        if ok:
            QMessageBox.information(self, "Opérateur enregistré",
                f"✅ {prenom} {nom} enregistré(e) avec succès !\n"
                f"Rôle : {resp}\n"
                f"Images : {len(self._echantillons)}\n\n{msg}")
            # Réinitialiser le formulaire
            self.field_prenom.clear()
            self.field_nom.clear()
            self._echantillons.clear()
            self.progress.setValue(0)
            self.progress_lbl.setText("0 / 0 images capturées")
            self.operateur_enregistre.emit(
                {"id": op_id, "prenom": prenom, "nom": nom, "responsabilite": resp})
        else:
            QMessageBox.warning(self, "Avertissement",
                f"Opérateur enregistré mais entraînement incomplet :\n{msg}")

        self.btn_enregistrer.setText("✅  ENREGISTRER L'OPÉRATEUR")
        self._rafraichir_table()

    def _entrainer(self):
        self.btn_train.setEnabled(False)
        self.btn_train.setText("⏳  Entraînement en cours...")
        self._train_worker = TrainWorker(self.face_manager)
        self._train_worker.finished.connect(self._on_train_done)
        self._train_worker.start()

    def _on_train_done(self, ok, msg):
        self.btn_train.setEnabled(True)
        self.btn_train.setText("🧠  RÉENTRAÎNER LE MODÈLE")
        color = GREEN if ok else RED
        self.train_lbl.setText(msg)
        self.train_lbl.setStyleSheet(f"color:{color};font-size:10px;{MONO}")

    # ─── TABLE OPÉRATEURS ───────────────────────────────

    def _rafraichir_table(self):
        operateurs = get_operateurs()
        self.table.setRowCount(0)
        self.nb_op_lbl.setText(str(len(operateurs)))

        for op in operateurs:
            row = self.table.rowCount()
            self.table.insertRow(row)

            name_item = QTableWidgetItem(f"{op['prenom']} {op['nom']}")
            name_item.setForeground(QColor("#e2e8f0"))
            self.table.setItem(row, 0, name_item)

            role_item = QTableWidgetItem(op["responsabilite"])
            role_item.setForeground(QColor(AMBER))
            role_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 1, role_item)

            nb_img = self.face_manager.nb_images_par_operateur(op["face_id"])
            img_item = QTableWidgetItem(str(nb_img))
            img_item.setForeground(QColor(GREEN if nb_img >= 20 else AMBER))
            img_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 2, img_item)

            btn_del = QPushButton("🗑")
            btn_del.setStyleSheet(
                f"QPushButton{{background:transparent;border:none;color:{RED};font-size:14px;}}"
                f"QPushButton:hover{{color:#dc2626;}}")
            btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_del.clicked.connect(lambda _, oid=op["id"], fid=op["face_id"]:
                                    self._supprimer(oid, fid))
            self.table.setCellWidget(row, 3, btn_del)
            self.table.setRowHeight(row, 44)

    def _supprimer(self, op_id, face_id):
        rep = QMessageBox.question(self, "Supprimer",
            "⚠ Supprimer cet opérateur ?\nSes données faciales seront effacées.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if rep == QMessageBox.StandardButton.Yes:
            supprimer_operateur(op_id)
            self.face_manager.supprimer_visages_operateur(face_id)
            self._rafraichir_table()