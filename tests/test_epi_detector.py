# ============================================================
#  SafeVision — tests/test_epi_detector.py
#  Tests unitaires détecteur EPI
# ============================================================
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.chdir(os.path.join(os.path.dirname(__file__), ".."))


class TestEPIDetector:
    def test_import(self):
        from core.epi_detector import EPIDetector
        det = EPIDetector()
        assert det is not None

    def test_detecter_frame_vide(self):
        from core.epi_detector import EPIDetector
        det = EPIDetector()
        frame, dets = det.detecter(None)
        assert frame is None
        assert dets == []

    def test_detecter_frame_noire(self):
        from core.epi_detector import EPIDetector
        det = EPIDetector()
        frame_noire = np.zeros((480, 640, 3), dtype=np.uint8)
        frame_ann, dets = det.detecter(frame_noire)
        assert frame_ann is not None
        assert isinstance(dets, list)

    def test_get_epi_detectes_vide(self):
        from core.epi_detector import EPIDetector
        det = EPIDetector()
        assert det.get_epi_detectes([]) == []

    def test_get_epi_absents_vide(self):
        from core.epi_detector import EPIDetector
        det = EPIDetector()
        assert det.get_epi_absents([]) == []

    def test_get_epi_detectes_filtre_absence(self):
        from core.epi_detector import EPIDetector
        det = EPIDetector()
        faux_dets = [
            {"classe": "Helmet",         "confiance": 0.9, "est_absence": False},
            {"classe": "Without Helmet", "confiance": 0.8, "est_absence": True},
            {"classe": "Person",         "confiance": 0.95,"est_absence": False},
        ]
        ok = det.get_epi_detectes(faux_dets)
        assert "Helmet" in ok
        assert "Without Helmet" not in ok
        assert "Person" not in ok

    def test_get_epi_absents_extraction(self):
        from core.epi_detector import EPIDetector
        det = EPIDetector()
        faux_dets = [
            {"classe": "Without Helmet", "confiance": 0.8, "est_absence": True},
            {"classe": "Without Vest",   "confiance": 0.7, "est_absence": True},
        ]
        absents = det.get_epi_absents(faux_dets)
        assert "Helmet" in absents
        assert "Vest"   in absents