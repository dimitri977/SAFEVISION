# ============================================================
#  SafeVision — training/train.py  v2
#  Entraînement YOLO sur Inowork-PPE v8 (15 classes)
#
#  Usage :
#     python training/train.py                              # recommandé (GPU)
#     python training/train.py --model yolo26m.pt --imgsz 800 # max précision
#     python training/train.py --resume                     # reprendre après coupure
#
#  Sur Google Colab : voir training/colab_train.ipynb
#
#  Leçon du modèle précédent (YOLOv8s, 640 px, 100 epochs) :
#  la mAP@0.5 plafonnait à ~0.67 dès l'epoch 33 → ce n'est pas le
#  nombre d'epochs qui limite mais la capacité du modèle et la
#  résolution (gants, lunettes, bouchons d'oreille = petits objets).
# ============================================================
import argparse, os, sys, shutil

import torch

# Correctif PyTorch 2.6+ (weights_only=True par défaut)
_orig_load = torch.load
def _patched_load(*args, **kwargs):
    kwargs.setdefault("weights_only", False)
    return _orig_load(*args, **kwargs)
torch.load = _patched_load

RACINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(RACINE)
sys.path.insert(0, os.getcwd())
os.environ.setdefault("MLFLOW_ENABLED", "false")
os.environ.setdefault("WANDB_DISABLED", "true")

from ultralytics import YOLO
from training.augmentation import HYPERPARAMS_CHANTIER


def parse_args():
    gpu = torch.cuda.is_available()
    p = argparse.ArgumentParser(description="Entraînement SafeVision")
    p.add_argument("--model",    default="yolo26s.pt",
                   help="yolo26s.pt (rapide, temps réel CPU) | yolo26m.pt (plus précis)")
    p.add_argument("--data",     default="dataset.yaml")
    p.add_argument("--epochs",   type=int, default=150)
    p.add_argument("--imgsz",    type=int, default=640)
    p.add_argument("--batch",    type=int, default=16 if gpu else 4)
    p.add_argument("--device",   default="0" if gpu else "cpu")
    p.add_argument("--patience", type=int, default=30)
    p.add_argument("--name",     default="safevision_v2")
    p.add_argument("--project",  default="runs/detect",
                   help="sur Colab : un dossier Google Drive pour survivre aux coupures")
    p.add_argument("--resume",   action="store_true")
    return p.parse_args()


def main():
    args = parse_args()
    if not os.path.exists(args.data):
        print(f"❌ {args.data} introuvable")
        sys.exit(1)

    print("=" * 60)
    print(f"  SafeVision — Entraînement {args.model}")
    print(f"  imgsz {args.imgsz} | epochs {args.epochs} | batch {args.batch}"
          f" | device {args.device}")
    if args.device == "cpu":
        print("  ⚠  CPU détecté : l'entraînement sera TRÈS long.")
        print("     Utilise plutôt Google Colab (training/colab_train.ipynb).")
    print("=" * 60)

    dossier_run = os.path.join(args.project, args.name)
    if args.resume:
        last = os.path.join(dossier_run, "weights", "last.pt")
        if not os.path.exists(last):
            print(f"❌ Rien à reprendre : {last} introuvable")
            sys.exit(1)
        YOLO(last).train(resume=True)
    else:
        YOLO(args.model).train(
            data=args.data,
            epochs=args.epochs,
            imgsz=args.imgsz,
            batch=args.batch,
            device=args.device,
            workers=0 if os.name == "nt" else 4,   # Windows : 0 recommandé
            project=args.project,
            name=args.name,
            exist_ok=True,
            patience=args.patience,
            optimizer="AdamW",
            lr0=0.001,
            cos_lr=True,            # décroissance douce → meilleur plateau final
            warmup_epochs=3,
            plots=True,
            verbose=True,
            **HYPERPARAMS_CHANTIER,
        )

    src = os.path.join(dossier_run, "weights", "best.pt")
    if os.path.exists(src):
        os.makedirs("models", exist_ok=True)
        dst = os.path.join("models", f"best_{args.name}.pt")
        shutil.copy2(src, dst)
        print(f"\n✅ Entraînement terminé → {dst}")
        print(f"   Comparer : python training/evaluate.py --model {dst}")
        print("   Si meilleur que models/best.pt, remplace-le puis lance")
        print("   python training/tune_thresholds.py")
    else:
        print(f"\n⚠  best.pt introuvable dans {src}")


if __name__ == "__main__":
    main()
