# ============================================================
#  SafeVision — core/compliance_engine.py
#  Moteur de conformité : combine détection EPI + visage
#  + alertes vocales nominatives
# ============================================================
import json, time

with open("config.json", "r", encoding="utf-8") as f:
    CONFIG = json.load(f)

ZONES           = CONFIG["zones"]
NIVEAUX_ALERTES = CONFIG["alertes"]


class ComplianceEngine:
    """
    Couche haut niveau qui :
      1. Analyse les détections YOLO
      2. Identifie l'opérateur via FaceManager
      3. Décide des alertes EPI
      4. Déclenche les alertes vocales nominatives
    """

    def __init__(self, alert_manager, face_manager):
        self.alert_manager = alert_manager
        self.face_manager  = face_manager
        self._dernier_check = {}   # {camera_id: timestamp}
        self._intervalle    = 3.0  # secondes entre deux analyses complètes

    def analyser_frame(self, frame, detections, zone, camera_id):
        """
        Analyse complète d'une frame :
          - Détections EPI YOLO
          - Reconnaissance visage
          - Alertes EPI + alertes vocales nominatives

        Retourne dict :
          {
            "alertes": [...],
            "reconnaissances": [...],
            "frame_annotee": frame,
            "operateur_actif": dict|None,
          }
        """
        # --- Visage : soumission non-bloquante (limitée pour la perf) ---
        now = time.time()
        if now - self._dernier_check.get(camera_id, 0) >= self._intervalle:
            self._dernier_check[camera_id] = now
            self.face_manager.soumettre_frame(frame)
        reconnaissances, operateur_actif = self.face_manager.get_reconnaissances()

        # --- EPI (uniquement si une personne est présente) ---
        epi_ok     = [d["classe"] for d in detections
                      if not d.get("est_absence") and d["classe"] != "Person"]
        epi_absent = [d["classe"].replace("Without ", "")
                      for d in detections if d.get("est_absence")]
        presente   = self.alert_manager.personne_presente(
            detections, len(reconnaissances))
        alertes    = self.alert_manager.analyser(
            epi_ok, zone, epi_absent, camera_id=camera_id,
            personne_presente=presente)

        # --- Annoter le visage sur la frame ---
        frame_annotee = self.face_manager.annoter_visages(frame, reconnaissances)

        # --- Alerte vocale (nominative si l'opérateur est reconnu) ---
        if alertes:
            self.face_manager.alerte_vocale_complete(operateur_actif, alertes)

        return {
            "alertes":          alertes,
            "reconnaissances":  reconnaissances,
            "frame_annotee":    frame_annotee,
            "operateur_actif":  operateur_actif,
        }

    def get_conformite_zone(self, zone):
        """Retourne la liste des EPI obligatoires d'une zone."""
        return ZONES.get(zone, {}).get("epi_obligatoires", [])