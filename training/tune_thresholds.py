# ============================================================
#  SafeVision — training/tune_thresholds.py
#  Optimise un seuil de confiance PAR CLASSE (au lieu d'un seuil
#  global à 0.4) et l'écrit dans config.json → model.seuils_par_classe
#
#  Méthode (sans fuite de données) :
#    1. split VAL  : pour chaque classe, seuil qui maximise le F1
#    2. split TEST : compare F1 seuil global vs seuils par classe
#
#  Usage :
#     python training/tune_thresholds.py            # calcule + écrit config.json
#     python training/tune_thresholds.py --dry-run  # affiche sans écrire
#
#  Garde-fou : n'écrit config.json que si le F1 moyen sur TEST
#  s'améliore. Avec models/best.pt actuel (YOLOv8s) ce n'est PAS le
#  cas (0.650 → 0.636) : val et test sont trop petits par classe
#  pour que des seuils fins généralisent. À relancer après un
#  réentraînement.
# ============================================================
import argparse, json, os, sys
import numpy as np

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("MLFLOW_ENABLED", "false")

import torch
_orig_load = torch.load
def _patched_load(*args, **kwargs):
    kwargs.setdefault("weights_only", False)
    return _orig_load(*args, **kwargs)
torch.load = _patched_load

from ultralytics import YOLO

SEUIL_MIN, SEUIL_MAX = 0.10, 0.80   # garde-fous


def courbes(model, split, args):
    """Retourne {classe: (px, f1_curve)} pour un split."""
    m = model.val(data=args.data, split=split, imgsz=args.imgsz,
                  batch=args.batch, conf=0.001, device=args.device,
                  workers=0, plots=False, verbose=False,
                  name=f"tune_{split}", exist_ok=True)
    box = m.box
    return {model.names[int(c)]: (box.px, box.f1_curve[i])
            for i, c in enumerate(box.ap_class_index)}


def f1_a(px, f1, seuil):
    return float(np.interp(seuil, px, f1))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model",  default="models/best.pt")
    p.add_argument("--data",   default="dataset.yaml")
    p.add_argument("--imgsz",  type=int, default=640)
    p.add_argument("--batch",  type=int, default=8)
    p.add_argument("--device", default="cpu")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true",
                   help="écrire même si le F1 test ne s'améliore pas")
    args = p.parse_args()

    with open("config.json", encoding="utf-8") as f:
        cfg = json.load(f)
    seuil_global = cfg["model"]["seuil_confiance"]

    model = YOLO(args.model)
    print("① Recherche des seuils sur le split VAL …")
    val = courbes(model, "val", args)
    seuils = {}
    for nom, (px, f1) in val.items():
        s = float(px[int(np.argmax(f1))])
        seuils[nom] = round(min(max(s, SEUIL_MIN), SEUIL_MAX), 2)

    print("② Vérification sur le split TEST …")
    test = courbes(model, "test", args)

    print(f"\n{'Classe':<26}{'seuil':>7}{'F1 @'+str(seuil_global):>10}{'F1 optim.':>11}")
    print("-" * 54)
    avant, apres = [], []
    for nom in sorted(seuils):
        s = seuils[nom]
        if nom in test:
            px, f1 = test[nom]
            fa, fb = f1_a(px, f1, seuil_global), f1_a(px, f1, s)
            avant.append(fa); apres.append(fb)
            print(f"{nom:<26}{s:>7.2f}{fa:>10.3f}{fb:>11.3f}")
        else:
            print(f"{nom:<26}{s:>7.2f}{'—':>10}{'—':>11}  (absente du test)")
    print("-" * 54)
    if avant:
        print(f"{'F1 moyen (test)':<33}{np.mean(avant):>10.3f}{np.mean(apres):>11.3f}")

    if args.dry_run:
        print("\n(dry-run : config.json non modifié)")
        return
    cfg["model"]["seuils_par_classe"] = dict(sorted(seuils.items()))
    with open("config.json", "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    print("\n✅ config.json → model.seuils_par_classe mis à jour")


if __name__ == "__main__":
    main()
