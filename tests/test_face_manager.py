# ============================================================
#  SafeVision — tests/test_face_manager.py
#  Tests unitaires reconnaissance faciale
# ============================================================
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.chdir(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(autouse=True)
def setup_dirs(tmp_path, monkeypatch):
    import core.face_manager as fm
    monkeypatch.setattr(fm, "FACES_DIR",   str(tmp_path / "faces"))
    monkeypatch.setattr(fm, "MODEL_PATH",  str(tmp_path / "model.yml"))
    os.makedirs(str(tmp_path / "faces"), exist_ok=True)
    yield


class TestFaceManager:
    def test_import(self):
        from core.face_manager import FaceManager
        fm = FaceManager()
        assert fm is not None

    def test_detecter_frame_noire(self):
        from core.face_manager import FaceManager
        fm = FaceManager()
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        visages = fm.detecter_visages(frame)
        assert isinstance(visages, list)

    def test_reconnaitre_sans_modele(self):
        from core.face_manager import FaceManager
        fm = FaceManager()
        fm.modele_ok = False
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        fm.soumettre_frame(frame)
        res, op = fm.get_reconnaissances()
        assert res == []
        assert op is None

    def test_entrainer_sans_donnees(self):
        from core.face_manager import FaceManager
        fm = FaceManager()
        ok, msg = fm.entrainer_modele()
        assert ok is False
        assert "insuffisantes" in msg.lower() or "aucune" in msg.lower()

    def test_sauvegarder_echantillons(self, tmp_path):
        import core.face_manager as fm_module
        fm_module.FACES_DIR = str(tmp_path / "faces")
        from core.face_manager import FaceManager
        fm = FaceManager()
        roi = np.zeros((200, 200), dtype=np.uint8)
        echantillons = [(roi, 0), (roi, 0)]
        dossier = fm.sauvegarder_echantillons(echantillons, 0)
        fichiers = os.listdir(dossier)
        assert len(fichiers) == 2

    def test_nb_images_inexistant(self):
        from core.face_manager import FaceManager
        fm = FaceManager()
        assert fm.nb_images_par_operateur(999) == 0