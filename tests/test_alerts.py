# ============================================================
#  SafeVision — tests/test_alert_manager.py
#  Tests unitaires gestionnaire d'alertes
# ============================================================
import os, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.chdir(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(autouse=True)
def setup_db(tmp_path, monkeypatch):
    import core.database as db
    db.DB_PATH = str(tmp_path / "test.db")
    from core.database import initialiser_base
    initialiser_base()
    yield


class TestAlertManager:
    def test_import(self):
        from core.alert_manager import AlertManager
        am = AlertManager(confirmations=1)
        assert am is not None

    def test_alerte_helmet_manquant(self):
        from core.alert_manager import AlertManager
        am = AlertManager(confirmations=1)
        # Zone entree requiert Helmet + Vest
        alertes = am.analyser(
            epi_detectes=["Vest"],   # Helmet manquant
            zone="entree",
            epi_absents=[],
            camera_id=1
        )
        epi_noms = [a["epi"] for a in alertes]
        assert "Helmet" in epi_noms

    def test_pas_alerte_si_conforme(self):
        from core.alert_manager import AlertManager
        am = AlertManager(confirmations=1)
        # Zone logistique : Helmet + Vest + Safety Shoes
        alertes = am.analyser(
            epi_detectes=["Helmet", "Vest", "Safety Shoes"],
            zone="logistique",
            epi_absents=[],
            camera_id=1
        )
        assert alertes == []

    def test_zone_soudure(self):
        from core.alert_manager import AlertManager
        am = AlertManager(confirmations=1)
        # Zone soudure : Helmet + Vest + Gloves + Glasses
        alertes = am.analyser(
            epi_detectes=["Helmet", "Vest"],
            zone="soudure",
            camera_id=1
        )
        epi_noms = [a["epi"] for a in alertes]
        assert "Gloves"  in epi_noms
        assert "Glasses" in epi_noms

    def test_severite_critique(self):
        from core.alert_manager import AlertManager
        am = AlertManager(confirmations=1)
        alertes = am.analyser([], "soudure", camera_id=1)
        critiques = [a for a in alertes if a["severite"] == "CRITIQUE"]
        assert len(critiques) > 0

    def test_alerte_confirme_par_ia(self):
        from core.alert_manager import AlertManager
        am = AlertManager(confirmations=1)
        alertes = am.analyser(
            epi_detectes=[],
            zone="entree",
            epi_absents=["Helmet"],
            camera_id=1
        )
        helmet_alerte = next((a for a in alertes if a["epi"] == "Helmet"), None)
        assert helmet_alerte is not None
        assert helmet_alerte["confirme_par_ia"] is True

    def test_pas_alerte_scene_vide(self):
        """Aucune personne dans le champ → aucune alerte (pas de spam DB)."""
        from core.alert_manager import AlertManager
        from core.database import get_alertes
        am = AlertManager(confirmations=1)
        alertes = am.analyser([], "entree", [], camera_id=1,
                              personne_presente=False)
        assert alertes == []
        assert get_alertes(limite=10) == []

    def test_personne_presente(self):
        from core.alert_manager import AlertManager
        assert AlertManager.personne_presente([]) is False
        assert AlertManager.personne_presente([], nb_visages=1) is True
        assert AlertManager.personne_presente([{"classe": "Person"}]) is True
        assert AlertManager.personne_presente(
            [{"classe": "Without Helmet"}]) is True

    def test_reset_apres_depart(self):
        """Quand l'ouvrier quitte le champ puis revient, l'alerte est re-sauvegardée."""
        from core.alert_manager import AlertManager
        from core.database import get_alertes
        am = AlertManager(confirmations=1)
        am.analyser(["Vest"], "logistique", camera_id=1)
        n1 = len(get_alertes(limite=100))
        am.analyser([], "logistique", camera_id=1, personne_presente=False)
        am.analyser(["Vest"], "logistique", camera_id=1)
        assert len(get_alertes(limite=100)) > n1


    def test_lissage_temporel(self):
        """Avec 2 confirmations, un EPI absent sur UNE seule inférence n'alerte pas."""
        from core.alert_manager import AlertManager
        am = AlertManager(confirmations=2)
        ok = ["Helmet", "Vest", "Safety Shoes"]
        assert am.analyser(["Vest", "Safety Shoes"], "logistique", camera_id=1) == []
        assert am.analyser(ok, "logistique", camera_id=1) == []          # clignotement
        assert am.analyser(["Vest", "Safety Shoes"], "logistique", camera_id=1) == []
        alertes = am.analyser(["Vest", "Safety Shoes"], "logistique", camera_id=1)
        assert [a["epi"] for a in alertes] == ["Helmet"]
