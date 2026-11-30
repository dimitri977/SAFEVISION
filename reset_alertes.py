# ============================================================
#  SafeVision — reset_alertes.py
#  Supprime les alertes spam de la base de données
#  Usage : python reset_alertes.py
# ============================================================
import os, sqlite3
os.chdir(os.path.dirname(os.path.abspath(__file__)))

DB_PATH = os.path.join("data", "safevision.db")

if not os.path.exists(DB_PATH):
    print("❌ Base de données introuvable")
    exit()

conn = sqlite3.connect(DB_PATH)

# Compter avant
nb_avant = conn.execute("SELECT COUNT(*) FROM alertes").fetchone()[0]
print(f"Alertes avant nettoyage : {nb_avant}")

# Option 1 : Supprimer TOUTES les alertes
rep = input("Supprimer TOUTES les alertes ? (o = tout supprimer / n = garder les 50 dernières) : ").strip().lower()

if rep == "o":
    conn.execute("DELETE FROM alertes")
    conn.execute("DELETE FROM sqlite_sequence WHERE name='alertes'")
    nb_apres = 0
else:
    # Garder seulement les 50 dernières
    conn.execute("""
        DELETE FROM alertes WHERE id NOT IN (
            SELECT id FROM alertes ORDER BY id DESC LIMIT 50
        )
    """)
    nb_apres = conn.execute("SELECT COUNT(*) FROM alertes").fetchone()[0]

conn.execute("VACUUM")
conn.commit()
conn.close()

print(f"✅ Nettoyage terminé : {nb_avant} → {nb_apres} alertes")
print("   Relance python main.py")