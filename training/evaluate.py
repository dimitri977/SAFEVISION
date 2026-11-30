# ============================================================
#  SafeVision — training/evaluate.py
#  Évaluation du modèle YOLOv8 entraîné sur le split de test
#
#  Usage :
#     python training/evaluate.py                       # models/best.pt, split test
#     python training/evaluate.py --split val
#     python training/evaluate.py --model runs/detect/safevision_epi15/weights/best.pt
#
#  Produit :
#     - mAP@0.5, mAP@0.5:0.95, précision, rappel (global + par classe)
#     - data/exports/evaluation_<date>.csv
#     - graphiques (matrice de confusion, courbes PR) dans runs/detect/<nom>
# ============================================================
import argparse, csv, os, sys
from datetime import datetime

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("MLFLOW_ENABLED", "false")
os.environ.setdefault("WANDB_DISABLED", "true")

import torch

# Correctif PyTorch 2.6+ (weights_only=True par défaut)
_orig_load = torch.load
def _patched_load(*args, **kwargs):
    kwargs.setdefault("weights_only", False)
    return _orig_load(*args, **kwargs)
torch.load = _patched_load

from ultralytics import YOLO

# Classes dont l'absence est critique pour la sécurité sur chantier
CLASSES_CLES = ["Helmet", "Vest", "Without Helmet", "Without Vest", "Person"]


def parse_args():
    p = argparse.ArgumentParser(description="Évaluation SafeVision YOLOv8")
    p.add_argument("--model",  default="models/best.pt")
    p.add_argument("--data",   default="dataset.yaml")
    p.add_argument("--split",  default="test", choices=["train", "val", "test"])
    p.add_argument("--imgsz",  type=int, default=640)
    p.add_argument("--batch",  type=int, default=8)
    p.add_argument("--conf",   type=float, default=0.001,
                   help="seuil bas pour un calcul de mAP correct")
    p.add_argument("--device", default="cpu")
    return p.parse_args()


def main():
    args = parse_args()
    for chemin in (args.model, args.data):
        if not os.path.exists(chemin):
            print(f"❌ Introuvable : {chemin}")
            sys.exit(1)

    print("=" * 60)
    print(f"  SafeVision — Évaluation  ({args.split})")
    print(f"  Modèle : {args.model}")
    print("=" * 60)

    model   = YOLO(args.model)
    metrics = model.val(
        data=args.data, split=args.split, imgsz=args.imgsz,
        batch=args.batch, conf=args.conf, device=args.device,
        workers=0, plots=True, verbose=False,
        name=f"eval_{args.split}", exist_ok=True,
    )

    box   = metrics.box
    noms  = model.names
    lignes = []
    print(f"\n{'Classe':<26}{'P':>8}{'R':>8}{'mAP50':>9}{'mAP50-95':>10}")
    print("-" * 61)
    for i, cls_id in enumerate(box.ap_class_index):
        nom = noms[int(cls_id)]
        p, r, ap50, ap = box.class_result(i)
        marque = " ◀" if nom in CLASSES_CLES else ""
        print(f"{nom:<26}{p:>8.3f}{r:>8.3f}{ap50:>9.3f}{ap:>10.3f}{marque}")
        lignes.append([nom, f"{p:.4f}", f"{r:.4f}", f"{ap50:.4f}", f"{ap:.4f}"])
    print("-" * 61)
    print(f"{'GLOBAL':<26}{box.mp:>8.3f}{box.mr:>8.3f}"
          f"{box.map50:>9.3f}{box.map:>10.3f}")
    lignes.append(["GLOBAL", f"{box.mp:.4f}", f"{box.mr:.4f}",
                   f"{box.map50:.4f}", f"{box.map:.4f}"])

    os.makedirs("data/exports", exist_ok=True)
    ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join("data/exports", f"evaluation_{args.split}_{ts}.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Classe", "Precision", "Rappel", "mAP50", "mAP50-95"])
        w.writerows(lignes)

    print(f"\n✅ Résultats CSV : {path}")
    print(f"✅ Graphiques    : {metrics.save_dir}")


if __name__ == "__main__":
    main()
