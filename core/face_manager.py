# ============================================================
#  SafeVision — core/face_manager.py  v3.2
#  Détection multi-angle : Haar + profil + DNN si dispo
#  Reconnaissance LBPH continue dans thread dédié
# ============================================================
import cv2, os, threading, time, queue
import numpy as np
from core.database import get_operateur_par_face_id, get_prochain_face_id

FACES_DIR       = os.path.join("data", "faces")
MODEL_PATH      = os.path.join("data", "face_model.yml")
HAAR_FRONT      = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
HAAR_ALT        = cv2.data.haarcascades + "haarcascade_frontalface_alt2.xml"
HAAR_PROFILE    = cv2.data.haarcascades + "haarcascade_profileface.xml"
SEUIL_CONFIANCE = 85.0
COOLDOWN_ALERTE = 12

EPI_VOCAL = {
    "Helmet":        "casque de protection",
    "Vest":          "gilet de haute visibilité",
    "Gloves":        "gants de protection",
    "Glasses":       "lunettes de sécurité",
    "Mask":          "masque de protection",
    "Safety Shoes":  "chaussures de sécurité",
    "Ear Protection":"protection auditive",
}


class FaceManager:
    def __init__(self):
        os.makedirs(FACES_DIR, exist_ok=True)
        # Cascades (frontal + profil pour détecter de biais)
        self._front   = cv2.CascadeClassifier(HAAR_FRONT)
        self._alt     = cv2.CascadeClassifier(HAAR_ALT)
        self._profile = cv2.CascadeClassifier(HAAR_PROFILE)
        self.recognizer = cv2.face.LBPHFaceRecognizer_create()
        self.modele_ok  = False

        # Résultats thread-safe
        self._lock          = threading.Lock()
        self._reconnaissances = []
        self._operateur_actuel= None
        self._frame_lock    = threading.Lock()
        self._frame_waiting = None
        self._ev_frame      = threading.Event()

        # Cooldowns
        self._cooldowns = {}

        # TTS
        self._tts_queue  = queue.Queue(maxsize=5)
        self._tts_engine = None
        self._tts_ready  = threading.Event()

        self._stop = False
        self._charger_modele()
        threading.Thread(target=self._boucle_recog,  daemon=True, name="FaceRecog").start()
        threading.Thread(target=self._boucle_tts,    daemon=True, name="TTSWorker").start()
        self._tts_ready.wait(timeout=6)

    # ─── CHARGEMENT MODÈLE ──────────────────────────────

    def _charger_modele(self):
        if os.path.exists(MODEL_PATH):
            try:
                self.recognizer.read(MODEL_PATH)
                self.modele_ok = True
                print(f"✅ Modèle facial chargé")
            except Exception as e:
                print(f"⚠  Modèle facial invalide : {e}")
        else:
            print("ℹ  Pas de modèle facial — enregistre des opérateurs d'abord")

    # ─── DÉTECTION MULTI-ANGLE ──────────────────────────

    def _detecter_visages(self, gris):
        """
        Détecte les visages avec les cascades disponibles.
        Vérifie que chaque cascade est chargée avant utilisation.
        """
        params  = dict(scaleFactor=1.1, minNeighbors=4, minSize=(50, 50))
        visages = []

        # Passes de la moins chère / plus fiable à la plus coûteuse ;
        # on s'arrête dès qu'une cascade trouve un visage (avant : les
        # 4 passes à chaque fois, ce qui ralentissait YOLO en parallèle).
        def frontal():
            return self._front.detectMultiScale(gris, **params)
        def frontal_alt():
            return self._alt.detectMultiScale(gris, **params)
        def profils():
            res = list(self._profile.detectMultiScale(gris, **params))
            w_img = gris.shape[1]
            for (x, y, w, h) in self._profile.detectMultiScale(
                    cv2.flip(gris, 1), **params):
                res.append([w_img - x - w, y, w, h])
            return res

        for cascade, passe in ((self._front, frontal),
                               (self._alt, frontal_alt),
                               (self._profile, profils)):
            if cascade.empty():
                continue
            try:
                trouves = passe()
                if len(trouves) > 0:
                    visages.extend([list(map(int, v)) for v in trouves])
                    break
            except Exception:
                pass

        if not visages:
            return []

        return self._nms(visages)

    def _nms(self, boxes, overlap=0.5):
        """Suppression des boîtes redondantes (Non-Maximum Suppression simple)."""
        if not boxes:
            return []
        boxes = sorted(boxes, key=lambda b: b[2]*b[3], reverse=True)
        kept = []
        for b in boxes:
            x1,y1,w1,h1 = b
            redondant = False
            for k in kept:
                x2,y2,w2,h2 = k
                # Intersection
                ix = max(0, min(x1+w1,x2+w2) - max(x1,x2))
                iy = max(0, min(y1+h1,y2+h2) - max(y1,y2))
                inter = ix * iy
                union = w1*h1 + w2*h2 - inter
                if union > 0 and inter/union > overlap:
                    redondant = True
                    break
            if not redondant:
                kept.append(b)
        return kept

    # ─── THREAD RECONNAISSANCE ──────────────────────────

    def _boucle_recog(self):
        while not self._stop:
            got = self._ev_frame.wait(timeout=0.3)
            if not got or self._stop:
                continue
            self._ev_frame.clear()

            with self._frame_lock:
                frame = self._frame_waiting
                self._frame_waiting = None
            if frame is None:
                continue

            try:
                # Redimensionner pour accélérer la détection
                h, w = frame.shape[:2]
                scale = min(1.0, 480 / max(h, w))
                small = cv2.resize(frame,
                                   (int(w*scale), int(h*scale))) if scale < 1 else frame
                gris  = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                gris  = cv2.equalizeHist(gris)

                visages_small = self._detecter_visages(gris)

                resultats = []
                op_trouve = None

                for (xs, ys, ws, hs) in visages_small:
                    # Remettre à l'échelle originale
                    x = int(xs / scale); y = int(ys / scale)
                    ww= int(ws / scale); hh= int(hs / scale)
                    # Clamp
                    x = max(0, min(x, w-1))
                    y = max(0, min(y, h-1))
                    ww= min(ww, w-x)
                    hh= min(hh, h-y)

                    operateur = None
                    reconnu   = False
                    confiance = 0.0
                    face_id   = -1

                    if self.modele_ok and ww > 0 and hh > 0:
                        try:
                            roi_g = cv2.cvtColor(
                                frame[y:y+hh, x:x+ww], cv2.COLOR_BGR2GRAY)
                            roi   = cv2.resize(roi_g, (200, 200))
                            fid, dist = self.recognizer.predict(roi)
                            confiance = max(0.0, round(100 - dist, 1))
                            reconnu   = dist < SEUIL_CONFIANCE
                            face_id   = fid
                            if reconnu:
                                row = get_operateur_par_face_id(fid)
                                if row:
                                    operateur = dict(row)
                                    op_trouve = operateur
                        except Exception:
                            pass

                    resultats.append({
                        "bbox":      (x, y, ww, hh),
                        "face_id":   face_id,
                        "confiance": confiance,
                        "operateur": operateur,
                        "reconnu":   reconnu and operateur is not None,
                    })

                with self._lock:
                    self._reconnaissances  = resultats
                    self._operateur_actuel = op_trouve

            except Exception as e:
                print(f"⚠  FaceRecog : {e}")

    def soumettre_frame(self, frame):
        if frame is None: return
        with self._frame_lock:
            self._frame_waiting = frame.copy()
        self._ev_frame.set()

    def get_reconnaissances(self):
        with self._lock:
            return list(self._reconnaissances), self._operateur_actuel

    def annoter_visages(self, frame, reconnaissances=None):
        if reconnaissances is None:
            reconnaissances, _ = self.get_reconnaissances()
        for r in reconnaissances:
            x, y, w, h = r["bbox"]
            if r.get("reconnu") and r.get("operateur"):
                op    = r["operateur"]
                label = f"{op['prenom']} {op['nom']}"
                color = (0, 220, 0)
            else:
                label = "Inconnu"
                color = (0, 140, 255)
            cv2.rectangle(frame, (x, y), (x+w, y+h), color, 2)
            (tw, th), _ = cv2.getTextSize(
                label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            y0 = max(y - th - 10, 0)
            cv2.rectangle(frame, (x, y0), (x+tw+6, y0+th+8), color, -1)
            cv2.putText(frame, label, (x+3, y0+th+2),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,0,0), 1)
        return frame

    # ─── TTS ────────────────────────────────────────────

    def _boucle_tts(self):
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", 150)
            engine.setProperty("volume", 1.0)
            for v in engine.getProperty("voices"):
                if any(x in (v.id+v.name).lower()
                       for x in ["fr","french","hortense","julie","thomas"]):
                    engine.setProperty("voice", v.id)
                    print(f"✅ Voix TTS : {v.name}")
                    break
            self._tts_engine = engine
            self._tts_ready.set()
            print("✅ TTS prêt")
            while not self._stop:
                try:
                    msg = self._tts_queue.get(timeout=1.0)
                    if msg is None: break
                    engine.say(msg)
                    engine.runAndWait()
                    self._tts_queue.task_done()
                except queue.Empty:
                    continue
                except Exception as e:
                    print(f"⚠  TTS : {e}")
        except Exception as e:
            print(f"⚠  TTS non dispo : {e}")
            self._tts_ready.set()

    def _get_epi_vocal(self, epi):
        return EPI_VOCAL.get(epi, epi.lower())

    def _construire_message(self, operateur, alertes):
        """Construit le message vocal complet avec tous les EPI manquants."""
        epis = [EPI_VOCAL.get(a["epi"], a["epi"].lower()) for a in alertes]
        if len(epis) == 1:
            epis_str = epis[0]
        elif len(epis) == 2:
            epis_str = f"{epis[0]} et {epis[1]}"
        else:
            epis_str = ", ".join(epis[:-1]) + f" et {epis[-1]}"

        urgence = "immédiatement" if any(
            a.get("severite") == "CRITIQUE" for a in alertes) else "dès que possible"

        if operateur and isinstance(operateur, dict):
            prenom = operateur.get("prenom", "")
            nom    = operateur.get("nom", "")
            role   = operateur.get("responsabilite", "")
            return (
                f"Attention {prenom} {nom}, {role}. "
                f"Il vous manque : {epis_str}. "
                f"Veuillez mettre votre équipement de protection {urgence}."
            )
        else:
            return (
                f"Attention, personne non enregistrée. "
                f"Équipements manquants : {epis_str}. "
                f"Veuillez vous équiper {urgence}."
            )

    def alerte_vocale_complete(self, operateur, alertes):
        """
        Alerte vocale pour une personne avec TOUS les EPI manquants.
        Enregistrée → prénom, nom, rôle + liste EPI.
        Inconnue    → message générique + liste EPI.
        """
        if not alertes:
            return
        op_id = operateur.get("id", -1) if isinstance(operateur, dict) else -1
        now   = time.time()
        if op_id in self._cooldowns and now - self._cooldowns[op_id] < COOLDOWN_ALERTE:
            return
        self._cooldowns[op_id] = now

        msg = self._construire_message(operateur, alertes)
        print(f"🔊 {msg}")
        self._enqueue_tts(msg)

    def alerte_vocale(self, operateur, epi_manquant):
        """Compatibilité legacy — délègue à alerte_vocale_complete."""
        self.alerte_vocale_complete(
            operateur,
            [{"epi": epi_manquant, "severite": "CRITIQUE"}]
        )

    def _enqueue_tts(self, msg):
        if self._tts_engine:
            try:
                while not self._tts_queue.empty():
                    try: self._tts_queue.get_nowait()
                    except: break
                self._tts_queue.put_nowait(msg)
            except queue.Full:
                pass
        else:
            self.alerte_beep()

    def alerte_beep(self):
        def _b():
            try:
                import winsound
                winsound.Beep(1200, 350); time.sleep(0.1); winsound.Beep(900, 250)
            except: print("\a")
        threading.Thread(target=_b, daemon=True).start()

    # ─── ENTRAÎNEMENT ────────────────────────────────────

    def detecter_visages(self, frame, max_cote=480):
        """
        Détection rapide : travaille sur une copie réduite (≤ max_cote px)
        puis remet les boîtes à l'échelle de l'image d'origine.
        En 1280x720, c'est ~7x moins de pixels pour les cascades Haar.
        """
        h, w  = frame.shape[:2]
        scale = min(1.0, max_cote / max(h, w))
        small = cv2.resize(frame, (int(w*scale), int(h*scale))) if scale < 1 else frame
        gris  = cv2.equalizeHist(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
        return [[int(v / scale) for v in box]
                for box in self._detecter_visages(gris)]

    def capturer_visages(self, frame, face_id):
        gris = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gris = cv2.equalizeHist(gris)
        vis  = self._detecter_visages(gris)
        return [(cv2.resize(gris[y:y+h, x:x+w], (200,200)), face_id)
                for (x, y, w, h) in vis if w > 0 and h > 0]

    def sauvegarder_echantillons(self, echantillons, face_id):
        dossier = os.path.join(FACES_DIR, str(face_id))
        os.makedirs(dossier, exist_ok=True)
        existants = len([f for f in os.listdir(dossier) if f.endswith(".jpg")])
        for i, (roi, _) in enumerate(echantillons):
            cv2.imwrite(os.path.join(dossier, f"face_{existants+i:04d}.jpg"), roi)
        return dossier

    def entrainer_modele(self):
        faces, labels = [], []
        if not os.path.exists(FACES_DIR):
            return False, "Aucune donnée faciale"
        for fid_str in os.listdir(FACES_DIR):
            d = os.path.join(FACES_DIR, fid_str)
            if not os.path.isdir(d): continue
            try: fid = int(fid_str)
            except: continue
            for fname in os.listdir(d):
                if fname.endswith(".jpg"):
                    img = cv2.imread(os.path.join(d, fname), cv2.IMREAD_GRAYSCALE)
                    if img is not None:
                        faces.append(img); labels.append(fid)
        if len(faces) < 5:
            return False, f"Données insuffisantes ({len(faces)} images, min 5)"
        try:
            self.recognizer.train(faces, np.array(labels))
            self.recognizer.save(MODEL_PATH)
            self.modele_ok = True
            msg = f"Modèle entraîné : {len(faces)} images, {len(set(labels))} personne(s)"
            print(f"✅ {msg}")
            return True, msg
        except Exception as e:
            return False, f"Erreur : {e}"

    def nb_images_par_operateur(self, face_id):
        d = os.path.join(FACES_DIR, str(face_id))
        return len([f for f in os.listdir(d) if f.endswith(".jpg")]) \
               if os.path.isdir(d) else 0

    def supprimer_visages_operateur(self, face_id):
        import shutil
        d = os.path.join(FACES_DIR, str(face_id))
        if os.path.isdir(d): shutil.rmtree(d)
        self.entrainer_modele()

    def arreter(self):
        self._stop = True
        self._ev_frame.set()
        try: self._tts_queue.put_nowait(None)
        except: pass