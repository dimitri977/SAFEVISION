# ============================================================
#  SafeVision — training/train.py
#  Entraînement YOLOv8 sur Inowork-PPE v8 (15 classes)
# ============================================================
import os, sys, shutil
import torch

# --- 1. CORRECTIF DE SÉCURITÉ (PYTORCH 2.6+) ---
# On force weights_only=False pour éviter l'UnpicklingError
os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] = "0"
original_load = torch.load


def patched_load(*args, **kwargs):
    kwargs['weights_only'] = False
    return original_load(*args, **kwargs)


torch.load = patched_load
# -----------------------------------------------

# Configuration de base
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ["MLFLOW_ENABLED"] = "false"
os.environ["WANDB_DISABLED"] = "true"

from ultralytics import YOLO

sys.path.insert(0, os.getcwd())
from training.augmentation import HYPERPARAMS_CHANTIER

# ── Configuration ────────────────────────────────────────
DATASET_YAML = "dataset.yaml"
MODELE_BASE = "yolov8s.pt"
NOM_RUN = "safevision_epi15"
EPOCHS = 30
BATCH = 8
IMGSZ = 640
DEVICE = "cpu"
WORKERS = 0  # Recommandé sur Windows
PATIENCE = 10
LR0 = 0.01


def main():
    print("=" * 60)
    print("  SafeVision — Entraînement YOLOv8s EPI (15 classes)")
    print(f"  Dataset : {DATASET_YAML}")
    print(f"  Epochs  : {EPOCHS}  |  Batch : {BATCH}  |  Device : {DEVICE}")
    print("=" * 60)

    if not os.path.exists(DATASET_YAML):
        print(f"❌ dataset.yaml introuvable à la racine du projet")
        sys.exit(1)

    # Chargement du modèle (le patch s'applique ici)
    model = YOLO(MODELE_BASE)

    # Lancement de l'entraînement
    model.train(
        data=DATASET_YAML,
        epochs=EPOCHS,
        batch=BATCH,
        imgsz=IMGSZ,
        device=DEVICE,
        workers=WORKERS,
        name=NOM_RUN,
        patience=PATIENCE,
        lr0=LR0,
        exist_ok=True,
        verbose=True,
        plots=True,
        **HYPERPARAMS_CHANTIER,   # augmentations conditions chantier
    )

    # Finalisation : Copier best.pt dans le dossier models/
    os.makedirs("models", exist_ok=True)
    src = os.path.join("runs", "detect", NOM_RUN, "weights", "best.pt")
    dst = os.path.join("models", "best.pt")

    if os.path.exists(src):
        shutil.copy2(src, dst)
        print(f"\n✅ Entraînement terminé ! Modèle sauvegardé : {dst}")
    else:
        print(f"\n⚠  Attention : best.pt non trouvé dans {src}")


if __name__ == "__main__":
    main()