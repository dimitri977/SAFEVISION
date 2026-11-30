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

class _FauxBox:
    def __init__(self, cls_id, conf):
        import torch
        self.cls  = torch.tensor([cls_id])
        self.conf = torch.tensor([conf])
        self.xyxy = torch.tensor([[10, 20, 50, 80]])


class _FauxResultat:
    def __init__(self, boxes):
        self.boxes = boxes


def test_seuils_par_classe(monkeypatch):
    import core.epi_detector as ed
    monkeypatch.setattr(ed, "SEUILS_CLASSE", {"Helmet": 0.6, "Gloves": 0.2})
    monkeypatch.setattr(ed, "SEUIL", 0.4)
    helmet = ed.CLASSES_EPI.index("Helmet")
    gloves = ed.CLASSES_EPI.index("Gloves")
    vest   = ed.CLASSES_EPI.index("Vest")
    res = [_FauxResultat([_FauxBox(helmet, 0.5),   # < 0.6 → rejeté
                          _FauxBox(gloves, 0.3),   # > 0.2 → gardé
                          _FauxBox(vest,   0.45)])] # > 0.4 (global) → gardé
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    _, dets = ed.analyser_resultats(frame, res)
    assert sorted(d["classe"] for d in dets) == ["Gloves", "Vest"]


def test_dessiner_detections_ne_modifie_que_la_copie():
    import core.epi_detector as ed
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    dets = [{"classe": "Helmet", "confiance": 0.9,
             "bbox": (10, 30, 60, 90), "est_absence": False}]
    out = ed.dessiner_detections(frame.copy(), dets, ms=1234)
    assert out.shape == frame.shape
    assert out.any() and not frame.any()
