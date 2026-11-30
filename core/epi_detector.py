# ============================================================
#  SafeVision — core/epi_detector.py  v3.0  OPTIMISÉ
#  Inférence YOLO dans un thread séparé (non-bloquant)
#  File de frames + résultats partagés thread-safe
# ============================================================
import cv2, json, os, threading, time
from collections import deque

with open("config.json", "r", encoding="utf-8") as f:
    CONFIG = json.load(f)

CLASSES_EPI      = CONFIG["classes_epi"]
CLASSES_ABSENCE  = CONFIG["classes_absence"]
CLASSES_PRESENCE = CONFIG["classes_presence"]
SEUIL            = CONFIG["model"]["seuil_confiance"]
TAILLE_IMAGE     = CONFIG["model"].get("taille_image", 640)  # 320 = ~4x plus rapide sur CPU
CHEMIN_MODEL     = CONFIG["model"]["chemin"]

COULEURS = {
    "Ear Protection":         (180,  50, 255),
    "Glasses":                (255, 255,   0),
    "Gloves":                 (255, 165,   0),
    "Helmet":                 (  0, 220,   0),
    "Mask":                   (  0, 255, 255),
    "Safety Shoes":           (200,  80, 200),
    "Vest":                   ( 50, 200,  50),
    "Person":                 (120, 120, 120),
    "Without Ear Protection": ( 60,  60, 239),
    "Without Glasses":        ( 60,  60, 239),
    "Without Gloves":         ( 60,  60, 239),
    "Without Helmet":         ( 60,  60, 239),
    "Without Mask":           ( 60,  60, 239),
    "Without Safety Shoes":   ( 60,  60, 239),
    "Without Vest":           ( 60,  60, 239),
}


class EPIDetector:
    """
    Détecteur non-bloquant :
    - Un thread d'inférence tourne en arrière-plan
    - Le thread UI récupère le dernier résultat annoté sans attendre
    - Si l'inférence prend 500ms, l'affichage reste fluide à 30fps
    """

    def __init__(self):
        self.modele         = None
        self.modele_charge  = False
        self._lock          = threading.Lock()
        self._derniere_frame_ann   = None
        self._dernieres_detections = []
        self._frame_en_attente = None
        self._frame_lock    = threading.Lock()
        self._nouveau_frame = threading.Event()
        self._stop          = False
        self._thread        = None
        # Charger YOLO dans le thread principal (signal handlers obligatoires)
        self._charger_modele()
        self._demarrer_thread()

    # ─── CHARGEMENT MODÈLE ──────────────────────────────

    def _charger_modele(self):
        try:
            import sys, torch
            # Fix PyTorch 2.6
            _orig = torch.load
            def _patched(*a, **kw):
                kw.setdefault("weights_only", False)
                return _orig(*a, **kw)
            torch.load = _patched

            # Récupérer YOLO depuis le cache créé dans main.py
            # (évite tout réimport après le stub IPython)
            _yolo_mod = sys.modules.get("_safevision_yolo")
            if _yolo_mod:
                YOLO = _yolo_mod.YOLO
            else:
                from ultralytics import YOLO

            chemin = CHEMIN_MODEL if os.path.exists(CHEMIN_MODEL) else "yolov8n.pt"
            self.modele = YOLO(chemin)
            import numpy as np
            dummy = np.zeros((320, 320, 3), dtype="uint8")
            self.modele.predict(source=dummy, imgsz=TAILLE_IMAGE,
                                verbose=False, device="cpu")
            self.modele_charge = True
            print(f"✅ Modèle YOLO chargé : {chemin}")
        except Exception as e:
            print(f"⚠️  Modèle non chargé : {e}")
            self.modele_charge = False

    # ─── THREAD D'INFÉRENCE ─────────────────────────────

    def _demarrer_thread(self):
        self._thread = threading.Thread(
            target=self._boucle_inference, daemon=True, name="YOLOInference")
        self._thread.start()

    def _boucle_inference(self):
        """Tourne en arrière-plan : traite les frames soumises."""
        while not self._stop:
            # Attendre qu'un frame soit disponible (max 200ms)
            got = self._nouveau_frame.wait(timeout=0.2)
            if not got or self._stop:
                continue
            self._nouveau_frame.clear()

            # Récupérer le frame (peut être None si remplacé entre-temps)
            with self._frame_lock:
                frame = self._frame_en_attente
                self._frame_en_attente = None

            if frame is None or not self.modele_charge:
                continue

            try:
                t0 = time.time()
                resultats = self.modele.predict(
                    source  = frame,
                    conf    = SEUIL,
                    imgsz   = TAILLE_IMAGE,
                    verbose = False,
                    device  = "cpu",
                    half    = False,
                )
                ms = (time.time() - t0) * 1000

                detections = []
                frame_ann  = frame.copy()

                for r in resultats:
                    for box in r.boxes:
                        cls_id    = int(box.cls[0])
                        confiance = float(box.conf[0])
                        x1, y1, x2, y2 = map(int, box.xyxy[0])
                        if cls_id >= len(CLASSES_EPI):
                            continue
                        nom        = CLASSES_EPI[cls_id]
                        est_absent = nom in CLASSES_ABSENCE
                        couleur    = COULEURS.get(nom, (255, 255, 255))
                        epaisseur  = 3 if est_absent else 2
                        cv2.rectangle(frame_ann, (x1,y1), (x2,y2), couleur, epaisseur)
                        label = f"{nom}  {confiance:.0%}"
                        (tw, th), _ = cv2.getTextSize(
                            label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
                        cv2.rectangle(frame_ann,
                                      (x1, y1-th-8), (x1+tw+6, y1), couleur, -1)
                        cv2.putText(frame_ann, label, (x1+3, y1-3),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0,0,0), 1)
                        detections.append({
                            "classe":      nom,
                            "confiance":   confiance,
                            "bbox":        (x1, y1, x2, y2),
                            "est_absence": est_absent,
                        })

                # FPS inférence (overlay discret)
                cv2.putText(frame_ann, f"inf: {ms:.0f}ms",
                            (8, frame_ann.shape[0]-8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, (80,80,80), 1)

                # Stocker thread-safe
                with self._lock:
                    self._derniere_frame_ann       = frame_ann
                    self._dernieres_detections     = detections

            except Exception as e:
                print(f"❌ Inférence : {e}")

    # ─── API PUBLIQUE ────────────────────────────────────

    def soumettre_frame(self, frame):
        """
        Soumet un frame pour inférence (non-bloquant).
        Si une frame est déjà en attente, elle est remplacée (drop).
        """
        if frame is None:
            return
        with self._frame_lock:
            self._frame_en_attente = frame.copy()
        self._nouveau_frame.set()

    def get_dernier_resultat(self):
        """
        Retourne (frame_annotée, detections) du dernier résultat disponible.
        Retourne (None, []) si aucun résultat encore.
        Non-bloquant.
        """
        with self._lock:
            return self._derniere_frame_ann, list(self._dernieres_detections)

    # Méthode legacy pour compatibilité (bloquante, utilisée dans analyse_module)
    def detecter(self, frame):
        if not self.modele_charge or frame is None:
            return frame, []
        try:
            resultats = self.modele.predict(
                source=frame, conf=SEUIL, imgsz=TAILLE_IMAGE,
                verbose=False, device="cpu")
            detections = []
            frame_ann  = frame.copy()
            for r in resultats:
                for box in r.boxes:
                    cls_id    = int(box.cls[0])
                    confiance = float(box.conf[0])
                    x1,y1,x2,y2 = map(int, box.xyxy[0])
                    if cls_id >= len(CLASSES_EPI): continue
                    nom       = CLASSES_EPI[cls_id]
                    est_absent= nom in CLASSES_ABSENCE
                    couleur   = COULEURS.get(nom, (255,255,255))
                    cv2.rectangle(frame_ann,(x1,y1),(x2,y2),couleur,3 if est_absent else 2)
                    label = f"{nom}  {confiance:.0%}"
                    (tw,th),_ = cv2.getTextSize(label,cv2.FONT_HERSHEY_SIMPLEX,0.45,1)
                    cv2.rectangle(frame_ann,(x1,y1-th-8),(x1+tw+6,y1),couleur,-1)
                    cv2.putText(frame_ann,label,(x1+3,y1-3),
                                cv2.FONT_HERSHEY_SIMPLEX,0.45,(0,0,0),1)
                    detections.append({"classe":nom,"confiance":confiance,
                                       "bbox":(x1,y1,x2,y2),"est_absence":est_absent})
            return frame_ann, detections
        except Exception as e:
            print(f"❌ detecter : {e}")
            return frame, []

    def get_epi_detectes(self, detections):
        return list(set(
            d["classe"] for d in detections
            if not d.get("est_absence") and d["classe"] != "Person"
        ))

    def get_epi_absents(self, detections):
        return list(set(
            d["classe"].replace("Without ", "")
            for d in detections if d.get("est_absence")
        ))

    def arreter(self):
        self._stop = True
        self._nouveau_frame.set()