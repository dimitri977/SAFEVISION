# ============================================================
#  SafeVision — tests/test_augmentation.py
# ============================================================
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from training.augmentation import (TRANSFORMATIONS, flip_horizontal,
                                   augmenter_dossier, nettoyer)


def test_transformations_gardent_la_forme():
    img = np.random.randint(0, 255, (64, 80, 3), dtype=np.uint8)
    for nom, fn in TRANSFORMATIONS.items():
        out = fn(img)
        assert out.shape == img.shape, nom
        assert out.dtype == np.uint8, nom


def test_flip_met_a_jour_x():
    img = np.zeros((10, 10, 3), dtype=np.uint8)
    _, lbl = flip_horizontal(img, ["3 0.25 0.5 0.1 0.2"])
    cls, x, y, w, h = lbl[0].split()
    assert cls == "3" and abs(float(x) - 0.75) < 1e-6 and y == "0.5"


def test_augmenter_puis_nettoyer(tmp_path):
    import cv2
    im, lb = tmp_path / "images", tmp_path / "labels"
    im.mkdir(); lb.mkdir()
    cv2.imwrite(str(im / "a.jpg"), np.zeros((32, 32, 3), dtype=np.uint8))
    (lb / "a.txt").write_text("0 0.5 0.5 0.2 0.2\n", encoding="utf-8")
    assert augmenter_dossier(str(im), str(lb), n=2) == 2
    assert len(os.listdir(im)) == 3 and len(os.listdir(lb)) == 3
    assert nettoyer(str(im), str(lb)) == 4
    assert os.listdir(im) == ["a.jpg"]
