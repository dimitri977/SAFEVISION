# ============================================================
#  SafeVision — tests/test_database.py
#  Tests unitaires base de données
#  Usage : python -m pytest tests/ -v
# ============================================================
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.chdir(os.path.join(os.path.dirname(__file__), ".."))

from core.database import (
    initialiser_base, sauvegarder_alerte, get_alertes,
    ajouter_operateur, get_operateurs, supprimer_operateur,
    get_prochain_face_id, get_stats_globales
)


@pytest.fixture(autouse=True)
def setup_db(tmp_path, monkeypatch):
    """Utilise une base temporaire pour chaque test."""
    import core.database as db
    db.DB_PATH = str(tmp_path / "test.db")
    initialiser_base()
    yield
    if os.path.exists(db.DB_PATH):
        os.remove(db.DB_PATH)


class TestAlertes:
    def test_sauvegarder_et_lire(self):
        sauvegarder_alerte("CRITIQUE", "Helmet", camera_id=1)
        alertes = get_alertes()
        assert len(alertes) == 1
        assert alertes[0]["severite"] == "CRITIQUE"
        assert alertes[0]["epi_manquant"] == "Helmet"

    def test_filtre_severite(self):
        sauvegarder_alerte("CRITIQUE",       "Helmet")
        sauvegarder_alerte("AVERTISSEMENT",  "Vest")
        assert len(get_alertes("CRITIQUE"))      == 1
        assert len(get_alertes("AVERTISSEMENT")) == 1
        assert len(get_alertes())                == 2

    def test_stats_globales(self):
        sauvegarder_alerte("CRITIQUE", "Helmet")
        sauvegarder_alerte("CRITIQUE", "Vest")
        sauvegarder_alerte("AVERTISSEMENT", "Gloves")
        stats = get_stats_globales()
        assert stats["total_alertes"] == 3
        assert stats["critiques"]     == 2


class TestOperateurs:
    def test_ajouter_et_lire(self):
        face_id = get_prochain_face_id()
        op_id = ajouter_operateur("Kouam", "Dimitri", "Opérateur",
                                   face_id, "data/faces/0")
        ops = get_operateurs()
        assert len(ops) == 1
        assert ops[0]["nom"]    == "Kouam"
        assert ops[0]["prenom"] == "Dimitri"

    def test_prochain_face_id(self):
        assert get_prochain_face_id() == 0
        ajouter_operateur("A", "B", "Tech", 0, "data/faces/0")
        assert get_prochain_face_id() == 1

    def test_supprimer_operateur(self):
        face_id = get_prochain_face_id()
        op_id = ajouter_operateur("X", "Y", "Vis.", face_id, "data/faces/0")
        assert len(get_operateurs()) == 1
        supprimer_operateur(op_id)
        assert len(get_operateurs()) == 0