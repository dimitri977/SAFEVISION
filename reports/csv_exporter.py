# ============================================================
#  SafeVision — reports/csv_exporter.py
#  Export CSV des alertes et opérateurs
# ============================================================
import csv, os
from datetime import datetime
from core.database import get_alertes, get_operateurs


def _dossier_exports_defaut():
    """Dossier d'export défini dans config.json (clé exports_dir)."""
    try:
        import json
        with open("config.json", "r", encoding="utf-8") as f:
            return json.load(f).get("exports_dir", "data/exports")
    except Exception:
        return "data/exports"


class CSVExporter:

    def __init__(self, dossier=None):
        self.dossier = dossier or _dossier_exports_defaut()
        os.makedirs(self.dossier, exist_ok=True)

    def exporter_alertes(self, limite=500):
        ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.dossier, f"alertes_{ts}.csv")
        alertes = get_alertes(limite=limite)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(["ID","Date","Heure","Sévérité","EPI manquant",
                              "Caméra","Opérateur ID","Chemin image"])
            for a in alertes:
                writer.writerow([a["id"], a["date"], a["heure"], a["severite"],
                                  a["epi_manquant"] or "", a["camera_id"] or "",
                                  a["operateur_id"] or "", a["image_path"] or ""])
        print(f"✅ CSV alertes : {path}")
        return path

    def exporter_operateurs(self):
        ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.dossier, f"operateurs_{ts}.csv")
        ops  = get_operateurs(actif_seulement=False)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(["ID","Prénom","Nom","Responsabilité",
                              "Face ID","Date enregistrement","Actif"])
            for op in ops:
                writer.writerow([op["id"], op["prenom"], op["nom"],
                                  op["responsabilite"], op["face_id"],
                                  op["date_enregistrement"],
                                  "Oui" if op["actif"] else "Non"])
        print(f"✅ CSV opérateurs : {path}")
        return path