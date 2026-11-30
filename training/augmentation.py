# ============================================================
#  SafeVision — training/augmentation.py
#  Augmentation de données adaptée aux chantiers
#
#  Deux usages :
#   1. HYPERPARAMS_CHANTIER : augmentations « en ligne » passées
#      à model.train() (utilisé par training/train.py)
#   2. Script hors-ligne : génère des copies augmentées des images
#      d'entraînement simulant les conditions réelles d'un chantier
#      (plein soleil, ombre, poussière, flou de mouvement, bruit
#      de caméra bas de gamme, faible luminosité).
#
#  Usage hors-ligne :
#     python training/augmentation.py --n 1          # 1 copie par image
#     python training/augmentation.py --n 1 --max 500
#     python training/augmentation.py --clean        # supprime les copies
#
#  Les copies sont nommées  aug_<transfo>_<nom>.jpg  et leurs labels
#  YOLO sont recopiés (transformations photométriques → boîtes
#  inchangées ; le flip horizontal met à jour les coordonnées x).
# ============================================================
import argparse, os, random, sys
import cv2
import numpy as np

# ── Augmentations en ligne (Ultralytics) ────────────────────
HYPERPARAMS_CHANTIER = {
    "hsv_h": 0.015,     # teinte : variations légères (gilets fluo)
    "hsv_s": 0.6,       # saturation : soleil fort / poussière
    "hsv_v": 0.5,       # luminosité : ombre ↔ plein soleil
    "degrees": 5.0,     # caméra légèrement inclinée
    "translate": 0.1,
    "scale": 0.5,       # ouvriers proches / lointains
    "fliplr": 0.5,
    "flipud": 0.0,      # jamais d'ouvrier à l'envers
    "mosaic": 1.0,
    "mixup": 0.1,
    "close_mosaic": 10,
}

PREFIXE = "aug_"


# ── Transformations hors-ligne ──────────────────────────────

def soleil_fort(img):
    """Surexposition + contraste élevé (plein soleil)."""
    alpha = random.uniform(1.15, 1.35)
    beta  = random.randint(20, 45)
    return cv2.convertScaleAbs(img, alpha=alpha, beta=beta)


def faible_lumiere(img):
    """Fin de journée / zone couverte : sombre + bruit."""
    gamma = random.uniform(1.6, 2.4)
    lut   = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)],
                     dtype=np.uint8)
    out   = cv2.LUT(img, lut)
    return bruit_camera(out, sigma=random.uniform(4, 9))


def poussiere(img):
    """Voile de poussière / brume ocre."""
    h, w   = img.shape[:2]
    voile  = np.full((h, w, 3), (150, 175, 195), dtype=np.uint8)  # BGR ocre
    alpha  = random.uniform(0.18, 0.35)
    return cv2.addWeighted(img, 1 - alpha, voile, alpha, 0)


def flou_mouvement(img):
    """Ouvrier en mouvement ou caméra qui vibre."""
    k      = random.choice([5, 7, 9])
    noyau  = np.zeros((k, k), dtype=np.float32)
    if random.random() < 0.5:
        noyau[k // 2, :] = 1.0
    else:
        noyau[:, k // 2] = 1.0
    return cv2.filter2D(img, -1, noyau / k)


def bruit_camera(img, sigma=None):
    """Capteur de webcam / caméra IP bon marché."""
    sigma = sigma or random.uniform(5, 12)
    bruit = np.random.normal(0, sigma, img.shape).astype(np.float32)
    return np.clip(img.astype(np.float32) + bruit, 0, 255).astype(np.uint8)


def compression_jpeg(img):
    """Flux RTSP fortement compressé."""
    q = random.randint(20, 45)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR) if ok else img


TRANSFORMATIONS = {
    "soleil":      soleil_fort,
    "sombre":      faible_lumiere,
    "poussiere":   poussiere,
    "flou":        flou_mouvement,
    "bruit":       bruit_camera,
    "jpeg":        compression_jpeg,
}


def flip_horizontal(img, lignes_label):
    """Flip horizontal + mise à jour des boîtes YOLO (x → 1 - x)."""
    nouvelles = []
    for ligne in lignes_label:
        parts = ligne.split()
        if len(parts) == 5:
            cls, x, y, w, h = parts
            x = f"{1.0 - float(x):.6f}"
            nouvelles.append(" ".join([cls, x, y, w, h]))
    return cv2.flip(img, 1), nouvelles


# ── Pipeline hors-ligne ─────────────────────────────────────

def augmenter_dossier(dossier_images, dossier_labels, n=1, maximum=None,
                      seed=42):
    random.seed(seed)
    np.random.seed(seed)
    images = sorted(f for f in os.listdir(dossier_images)
                    if f.lower().endswith((".jpg", ".jpeg", ".png"))
                    and not f.startswith(PREFIXE))
    if maximum:
        images = random.sample(images, min(maximum, len(images)))

    crees = 0
    for i, nom in enumerate(images, 1):
        base       = os.path.splitext(nom)[0]
        chemin_lbl = os.path.join(dossier_labels, base + ".txt")
        if not os.path.exists(chemin_lbl):
            continue
        img = cv2.imread(os.path.join(dossier_images, nom))
        if img is None:
            continue
        with open(chemin_lbl, encoding="utf-8") as f:
            lignes = [l.strip() for l in f if l.strip()]

        for _ in range(n):
            cle  = random.choice(list(TRANSFORMATIONS))
            out  = TRANSFORMATIONS[cle](img)
            lbl  = lignes
            if random.random() < 0.5:
                out, lbl = flip_horizontal(out, lignes)
                cle += "_flip"
            nom_out = f"{PREFIXE}{cle}_{crees:05d}_{base}"
            cv2.imwrite(os.path.join(dossier_images, nom_out + ".jpg"), out)
            with open(os.path.join(dossier_labels, nom_out + ".txt"), "w",
                      encoding="utf-8") as f:
                f.write("\n".join(lbl) + ("\n" if lbl else ""))
            crees += 1

        if i % 200 == 0:
            print(f"  … {i}/{len(images)} images traitées")
    return crees


def nettoyer(dossier_images, dossier_labels):
    nb = 0
    for d in (dossier_images, dossier_labels):
        for f in os.listdir(d):
            if f.startswith(PREFIXE):
                os.remove(os.path.join(d, f))
                nb += 1
    return nb


def main():
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    p = argparse.ArgumentParser(description="Augmentation chantier SafeVision")
    p.add_argument("--images", default="dataset/images/train")
    p.add_argument("--labels", default="dataset/labels/train")
    p.add_argument("--n",      type=int, default=1, help="copies par image")
    p.add_argument("--max",    type=int, default=None,
                   help="nombre max d'images sources")
    p.add_argument("--clean",  action="store_true",
                   help="supprime les copies augmentées existantes")
    args = p.parse_args()

    if not (os.path.isdir(args.images) and os.path.isdir(args.labels)):
        print(f"❌ Dossiers introuvables : {args.images} / {args.labels}")
        sys.exit(1)

    if args.clean:
        print(f"✅ {nettoyer(args.images, args.labels)} fichiers supprimés")
        return

    print(f"Augmentation de {args.images} (n={args.n}) …")
    nb = augmenter_dossier(args.images, args.labels, args.n, args.max)
    print(f"✅ {nb} images augmentées créées")
    print("   Supprime les fichiers labels/*.cache avant de ré-entraîner.")


if __name__ == "__main__":
    main()
