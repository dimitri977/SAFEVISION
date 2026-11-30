# 🛡️ SafeVision — Système de Détection Automatique d'EPI

> Application desktop industrielle de détection d'Équipements de Protection Individuelle (EPI) par vision par ordinateur et intelligence artificielle (YOLOv8).

---

## 📋 Description

SafeVision surveille en temps réel la conformité au port des EPI dans des environnements industriels via des caméras, génère des alertes instantanées et produit des rapports statistiques.

### EPI détectés (15 classes — présence + absence)
| EPI | Classe (présent / absent) | Sévérité si absent |
|---|---|---|
| Casque de protection | `Helmet` / `Without Helmet` | 🔴 CRITIQUE |
| Gilet haute visibilité | `Vest` / `Without Vest` | 🔴 CRITIQUE |
| Gants de protection | `Gloves` / `Without Gloves` | 🟡 AVERTISSEMENT |
| Lunettes de sécurité | `Glasses` / `Without Glasses` | 🟡 AVERTISSEMENT |
| Protection auditive | `Ear Protection` / `Without Ear Protection` | 🟡 AVERTISSEMENT |
| Masque respiratoire | `Mask` / `Without Mask` | 🔵 INFO |
| Chaussures de sécurité | `Safety Shoes` / `Without Safety Shoes` | 🔵 INFO |
| Personne | `Person` | — |

Les EPI obligatoires dépendent de la **zone** de la caméra (`entree`, `soudure`,
`chimique`, `logistique`) — voir `config.json`. Aucune alerte n'est levée tant
qu'aucune personne n'est visible dans le champ.

### Fonctionnalités
- Détection EPI temps réel (YOLOv8s, thread d'inférence non bloquant)
- Reconnaissance faciale des opérateurs (OpenCV LBPH) → alertes **vocales nominatives** (pyttsx3)
- Journal des alertes SQLite avec cooldown anti-spam
- Enregistrement vidéo, analyse d'images/vidéos importées
- Tableau de bord (KPIs, heatmap horaire) + export PDF / CSV

---

## 🗂️ Structure du projet

```
SAFEVISION/
├── main.py                  # Point d'entrée (ordre de chargement DLL torch/Qt)
├── config.json              # Caméras, zones, seuils, niveaux d'alerte
├── dataset.yaml             # Configuration entraînement YOLOv8 (15 classes)
├── detect_camera.py         # Détecte la webcam active et met à jour config.json
├── reset_alertes.py         # Purge les alertes de la base
├── requirements.txt
│
├── core/
│   ├── camera_manager.py    # Flux caméras USB / RTSP (thread de capture)
│   ├── epi_detector.py      # Inférence YOLOv8 en arrière-plan
│   ├── alert_manager.py     # Règles de conformité par zone + anti-spam
│   ├── face_manager.py      # Reconnaissance faciale + synthèse vocale
│   ├── compliance_engine.py # Combine EPI + visage + alertes vocales
│   └── database.py          # SQLite (alertes, opérateurs, rapports)
│
├── ui/                      # Interface PyQt6
│   ├── main_window.py       # Fenêtre principale
│   ├── live_module.py       # Surveillance temps réel
│   ├── analyse_module.py    # Analyse d'images / vidéos importées
│   ├── alertes_module.py    # Journal des alertes
│   ├── dashboard_module.py  # KPIs, graphiques, exports
│   ├── enregistrement_module.py # Enrôlement des opérateurs (visages)
│   └── widgets/
│
├── reports/                 # Export PDF (ReportLab) et CSV
├── training/
│   ├── train.py             # Entraînement YOLOv8s
│   ├── colab_train.ipynb    # Réentraînement sur GPU (Google Colab)
│   ├── augmentation.py      # Augmentations « conditions chantier »
│   ├── evaluate.py          # mAP / précision / rappel par classe
│   └── tune_thresholds.py   # Seuils de confiance optimaux par classe
├── tests/                   # Tests unitaires (pytest)
├── outils/
│   ├── test_fonctionnel.py  # Test de bout en bout de l'appli
│   └── bench_temps_reel.py  # Mesure de fluidité temps réel
│
├── models/best.pt           # Modèle entraîné (versionné)
└── data/                    # Base SQLite, visages, exports (non versionnés)
```

---

## ⚙️ Installation

### 1. Cloner le projet
```bash
git clone https://github.com/dimitri977/SAFEVISION.git
cd SAFEVISION
```

### 2. Créer un environnement virtuel
```bash
python -m venv venv
# Windows :
venv\Scripts\activate
# Linux/Mac :
source venv/bin/activate
```

### 3. Installer les dépendances
```bash
pip install -r requirements.txt
```

### 4. (Optionnel) Installer PyTorch avec GPU CUDA
```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
```

---

## 🚀 Lancement

```bash
python detect_camera.py   # (optionnel) détecte la caméra et met à jour config.json
python main.py
```

## ✅ Tests

```bash
pip install pytest
python -m pytest tests -q                 # tests unitaires
python outils/test_fonctionnel.py         # tous les onglets de la vraie appli
python outils/bench_temps_reel.py         # fluidité temps réel (vraie caméra)
python outils/bench_temps_reel.py --video recordings/<fichier>.avi   # caméra simulée 25 fps
```

### Performances temps réel mesurées (i5-6200U, 2 cœurs, sans GPU)

Caméra simulée à 25 img/s, onglet LIVE, 60 s :

| Mesure | Avant optimisation | Après |
|---|---|---|
| Rafraîchissements de l'interface | 2,4 /s | **26 /s** |
| Images lues par le thread caméra | 12 /s | **25 /s** |
| Images nouvelles affichées | ≤ 10 /s | **15 /s** |
| Latence d'une détection YOLO | 7,9 s | **1,7 s** |
| Durée d'un rafraîchissement | 17–41 ms | **4 ms** |

Principales causes corrigées : détection de visages lancée 20×/s dans le thread
de l'interface même onglet caché ; image affichée figée sur la dernière image
analysée par YOLO ; `setStyleSheet` rappelé à chaque image ; pools de threads
OpenCV et PyTorch en concurrence ; reconnaissance faciale trop fréquente.
YOLO tourne en 512 px (`taille_image`) : 30 % plus rapide qu'en 640 px pour une
mAP@0.5 équivalente sur le split test (0,676 contre 0,666).

> ⚠️ Si la caméra « Lien avec Windows » est déconnectée, elle fournit ~1 image/s
> figée : l'aperçu paraît bloqué alors que l'appli tourne normalement.
> `python detect_camera.py` aide à trouver la bonne source.

---

## 🤖 Entraîner le modèle

### 1. Préparer le dataset
Le dataset n'est pas versionné (≈ 270 Mo). Télécharger **Inowork-PPE v8**
au format *YOLOv8* depuis Roboflow :
https://universe.roboflow.com/test-xdw5a/inowork-ppe/dataset/8 (licence CC BY 4.0)

Placer les images annotées dans :
```
dataset/images/train/   ← 70% des images
dataset/images/val/     ← 15% des images
dataset/images/test/    ← 15% des images
dataset/labels/train/   ← Annotations .txt format YOLO
dataset/labels/val/
dataset/labels/test/
```

### 2. (Optionnel) Augmentation hors-ligne « conditions chantier »
Simule plein soleil, faible lumière, poussière, flou de mouvement, bruit et
compression de caméras IP :
```bash
python training/augmentation.py --n 1      # 1 copie augmentée par image
python training/augmentation.py --clean    # supprimer les copies
```

### 3. Lancer l'entraînement (GPU recommandé → Google Colab)
Le plus simple : ouvrir **`training/colab_train.ipynb`** dans Google Colab
(GPU T4 gratuit) et exécuter les cellules. En local :
```bash
python training/train.py                                 # YOLO26s 640 px (temps réel CPU)
python training/train.py --model yolo26m.pt --imgsz 800  # précision max
python training/train.py --resume                        # reprendre après coupure
```
Le modèle est copié dans `models/best_<nom>.pt`. Le remplacer dans
`models/best.pt` seulement s'il est meilleur à l'évaluation.

### 4. Évaluer
```bash
python training/evaluate.py              # split test
python training/evaluate.py --split val
```
Affiche précision / rappel / mAP par classe et écrit un CSV dans `data/exports/`.

### 5. Optimiser les seuils de confiance par classe
```bash
python training/tune_thresholds.py
```
Cherche sur le split *val* le seuil qui maximise le F1 de chaque classe, vérifie
le gain sur le split *test*, et ne l'écrit dans `config.json`
(`model.seuils_par_classe`) **que si le test s'améliore**. Avec le modèle actuel
ce n'est pas le cas (F1 0,650 → 0,636) : le seuil global 0,4 est conservé.
À relancer après chaque nouveau modèle.

### Réglages anti-fausses alertes (`config.json`)
- `confirmations_alerte` (défaut 2) : un EPI doit manquer sur N inférences
  consécutives avant de déclencher une alerte.
- `model.seuils_par_classe` : seuil propre à chaque classe (sinon `seuil_confiance`).

---

## 📊 Performances mesurées

Modèle actuel `models/best.pt` (YOLOv8s, 30 epochs CPU) évalué sur le split
**test** d'Inowork-PPE v8 (191 images, 562 objets) avec `training/evaluate.py` :

| Classe | Précision | Rappel | mAP@0.5 |
|---|---|---|---|
| Helmet | 0.751 | 0.742 | 0.713 |
| Without Helmet | 0.519 | 0.569 | 0.641 |
| Vest | 0.723 | 0.949 | 0.905 |
| Without Vest | 0.778 | 0.481 | 0.682 |
| Person | 0.535 | 0.767 | 0.712 |
| Glasses | 0.848 | 0.812 | 0.885 |
| Gloves | 0.516 | 0.571 | 0.479 |
| Without Ear Protection | 0.720 | 0.406 | 0.371 |
| **Global (14 classes)** | **0.688** | **0.648** | **0.666** (mAP@0.5:0.95 = 0.383) |

**TTA** (test-time augmentation) : mAP@0.5 **0,685** (+1,9 pt) mais ~3× plus lent →
activé uniquement dans l'onglet *Analyse* (`model.tta_analyse`). Inférer en 800 px
avec ce modèle entraîné en 640 n'aide pas (0,658).

Inférence CPU (Intel i5-6200U), modèle seul : ≈ 0,9 s en 640 px, 0,6 s en
512 px (réglage par défaut), 0,4 s en 416 px.

Ce modèle a été entraîné 100 epochs sur Colab mais plafonnait dès l'epoch 33 :
plus d'epochs n'aideront pas. Pistes : modèle plus récent / plus gros (YOLO26,
`training/colab_train.ipynb`), résolution plus élevée pour les petits EPI, et
images de chantiers locaux dans le dataset. Remarque : le split test ne contient
aucune instance `Safety Shoes`, et le split val seulement 11 `Without Glasses`.

---

## 🖥️ Modules de l'application

| Onglet | Fonction |
|---|---|
| 📷 LIVE | Surveillance temps réel 4 caméras simultanées |
| 🔍 ANALYSE | Upload image/vidéo + détection + export PDF |
| 🚨 ALERTES | Journal filtrable CRITIQUE/AVERTISSEMENT/INFO |
| 📊 DASHBOARD | KPIs, graphiques d'alertes, export rapport |

---

## 🛠️ Stack technologique

| Composant | Technologie |
|---|---|
| Modèle IA | YOLOv8s (Ultralytics) |
| Interface | PyQt6 |
| Traitement vidéo | OpenCV |
| Graphiques | Matplotlib |
| Base de données | SQLite |
| Export PDF | ReportLab |
| Suivi entraînement | MLflow |

---

## 🔒 Données personnelles

Les photos de visages des opérateurs (`data/faces/`), le modèle facial
(`data/face_model.yml`) et la base SQLite sont des **données personnelles** :
ils sont exclus du dépôt via `.gitignore` et restent sur le poste local.

---

## 👤 Auteur

**Dimitri** — Étudiant Génie Logiciel, IUC Douala, Cameroun  
Projet : SafeVision — Dataset Africa

---

## 📄 Références

1. Gallo et al. (2022) — Real-Time PPE Detection on the Edge. *IEEE Access*
2. Al-Azani et al. (2024) — Real-Time Monitoring of PPE Compliance. *IEEE Access*
3. Vukicevic et al. (2024) — Systematic review of CV-based PPE monitoring. *AI Review*
4. Ultralytics (2023) — YOLOv8. https://github.com/ultralytics/ultralytics