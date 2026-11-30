import cv2, json

BACKENDS = [
    (cv2.CAP_MSMF,  "MSMF"),
    (cv2.CAP_DSHOW, "DSHOW"),
    (cv2.CAP_ANY,   "ANY"),
]

print("=" * 55)
print("  SafeVision — Détection caméra Lien avec Windows")
print("=" * 55)

found = []

for backend_id, backend_name in BACKENDS:
    print(f"\n  Backend : {backend_name}")
    for idx in range(10):
        try:
            cap = cv2.VideoCapture(idx, backend_id)
            if cap.isOpened():
                ret, frame = cap.read()
                if ret and frame is not None:
                    h, w = frame.shape[:2]
                    print(f"    ✅  Index {idx} → ACTIVE ({w}x{h})")
                    found.append((idx, backend_id, backend_name))
                else:
                    print(f"    ⚠   Index {idx} → ouverte, pas de frame")
                cap.release()
        except:
            pass

print("\n" + "=" * 55)
if found:
    msmf = [f for f in found if f[1] == cv2.CAP_MSMF]
    best = msmf[0] if msmf else found[0]
    idx, backend_id, backend_name = best
    print(f"  ✅ Meilleure caméra : index={idx}, backend={backend_name}")

    # Mise à jour config.json
    with open("config.json", "r", encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["cameras"][0]["url"] = idx
    cfg["cameras"][0]["backend"] = backend_name
    with open("config.json", "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    print(f"  ✅ config.json mis à jour !")
    print(f"\n  → Relance maintenant : python main.py")
else:
    print("  ❌ Aucune caméra trouvée !")
    print("\n  Checklist :")
    print("  1. App 'Lien avec Windows' ouverte et connectée")
    print("  2. Même Wi-Fi PC et téléphone")
    print("  3. Ferme Teams, Zoom, app Caméra Windows")
    print("  4. Redémarre Lien avec Windows sur PC et téléphone")
print("=" * 55)