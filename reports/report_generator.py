# ============================================================
#  SafeVision — reports/report_generator.py
#  Générateur de rapports PDF + CSV
# ============================================================
import os
from datetime import datetime
from core.database   import get_alertes, get_stats_globales, get_operateurs
from reports.pdf_builder  import PDFBuilder
from reports.csv_exporter import CSVExporter, _dossier_exports_defaut


class ReportGenerator:

    def __init__(self, dossier=None):
        self.dossier = dossier or _dossier_exports_defaut()
        os.makedirs(self.dossier, exist_ok=True)

    def generer_rapport_dashboard(self):
        """Génère le rapport PDF quotidien du tableau de bord."""
        ts    = datetime.now().strftime("%Y%m%d_%H%M%S")
        chemin = os.path.join(self.dossier, f"rapport_dashboard_{ts}.pdf")
        builder = PDFBuilder(chemin)

        # Titre
        now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
        builder.ajouter_titre("SafeVision — Rapport de Conformité EPI")
        builder.ajouter_paragraphe(f"Généré le : {now_str}")
        builder.ajouter_saut()

        # KPIs
        stats = get_stats_globales()
        builder.ajouter_titre("Statistiques du jour", niveau=2)
        builder.ajouter_tableau(
            ["Indicateur", "Valeur"],
            [
                ["Total alertes aujourd'hui", str(stats["total_alertes"])],
                ["Alertes critiques",         str(stats["critiques"])],
                ["Opérateurs enregistrés",    str(len(get_operateurs()))],
            ]
        )
        builder.ajouter_saut()

        # Alertes récentes
        alertes = get_alertes(limite=50)
        builder.ajouter_titre("50 dernières alertes", niveau=2)
        if alertes:
            builder.ajouter_tableau(
                ["Date", "Heure", "Sévérité", "EPI manquant", "Caméra"],
                [[str(a["date"]), str(a["heure"]), str(a["severite"]),
                  str(a["epi_manquant"] or "—"), str(a["camera_id"] or "—")]
                 for a in alertes]
            )
        else:
            builder.ajouter_paragraphe("Aucune alerte enregistrée.")
        builder.ajouter_saut()

        # Opérateurs
        ops = get_operateurs()
        builder.ajouter_titre("Opérateurs enregistrés", niveau=2)
        if ops:
            builder.ajouter_tableau(
                ["Prénom", "Nom", "Rôle", "Date enregistrement"],
                [[op["prenom"], op["nom"], op["responsabilite"],
                  str(op["date_enregistrement"])] for op in ops]
            )
        else:
            builder.ajouter_paragraphe("Aucun opérateur enregistré.")

        ok = builder.generer()
        if ok:
            from core.database import sauvegarder_rapport
            sauvegarder_rapport("dashboard", chemin)
        return chemin

    def exporter_alertes_csv(self):
        exp = CSVExporter(self.dossier)
        return exp.exporter_alertes()

    def exporter_operateurs_csv(self):
        exp = CSVExporter(self.dossier)
        return exp.exporter_operateurs()