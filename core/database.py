# ============================================================
#  SafeVision — core/database.py  v2.3
#  Tables + toutes les requêtes analytiques dashboard
# ============================================================
import sqlite3, os
from datetime import datetime, timedelta

DB_PATH = os.path.join("data", "safevision.db")


def get_connexion():
    os.makedirs("data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def initialiser_base():
    conn = get_connexion()
    cur  = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS alertes (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            date          TEXT NOT NULL,
            heure         TEXT NOT NULL,
            type          TEXT NOT NULL DEFAULT 'EPI_MANQUANT',
            severite      TEXT NOT NULL,
            camera_id     INTEGER,
            epi_manquant  TEXT,
            zone          TEXT,
            operateur_id  INTEGER,
            image_path    TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cameras (
            id     INTEGER PRIMARY KEY,
            nom    TEXT NOT NULL,
            url    TEXT NOT NULL,
            zone   TEXT NOT NULL,
            statut TEXT DEFAULT 'inactif'
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS zones (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            nom              TEXT NOT NULL,
            epi_obligatoires TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS rapports (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            date_generation  TEXT NOT NULL,
            type             TEXT NOT NULL,
            chemin_fichier   TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS operateurs (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            nom                 TEXT NOT NULL,
            prenom              TEXT NOT NULL,
            responsabilite      TEXT NOT NULL,
            face_id             INTEGER UNIQUE,
            face_images_path    TEXT,
            date_enregistrement TEXT NOT NULL,
            actif               INTEGER DEFAULT 1
        )
    """)
    # Table de suivi des détections (personnes vues + conformité)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS detections (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            date         TEXT NOT NULL,
            heure        TEXT NOT NULL,
            camera_id    INTEGER,
            zone         TEXT,
            nb_personnes INTEGER DEFAULT 0,
            nb_conforme  INTEGER DEFAULT 0,
            nb_alerte    INTEGER DEFAULT 0,
            epi_detectes TEXT,
            epi_absents  TEXT
        )
    """)
    conn.commit()

    # ── Migration : ajouter colonnes manquantes si DB ancienne ──
    colonnes_alertes = [row[1] for row in
                        cur.execute("PRAGMA table_info(alertes)").fetchall()]
    if "operateur_id" not in colonnes_alertes:
        cur.execute("ALTER TABLE alertes ADD COLUMN operateur_id INTEGER")
        print("✅ Migration : colonne operateur_id ajoutée à alertes")
    if "image_path" not in colonnes_alertes:
        cur.execute("ALTER TABLE alertes ADD COLUMN image_path TEXT")
        print("✅ Migration : colonne image_path ajoutée à alertes")
    if "zone" not in colonnes_alertes:
        cur.execute("ALTER TABLE alertes ADD COLUMN zone TEXT")
        print("✅ Migration : colonne zone ajoutée à alertes")

    conn.commit()
    conn.close()
    print("✅ Base de données initialisée.")


# ─── Alertes ─────────────────────────────────────────────

def sauvegarder_alerte(severite, epi_manquant, camera_id=None,
                        zone=None, image_path=None, operateur_id=None):
    now = datetime.now()
    conn = get_connexion()
    conn.execute("""
        INSERT INTO alertes (date, heure, type, severite, camera_id,
                             epi_manquant, zone, operateur_id, image_path)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S"),
          "EPI_MANQUANT", severite, camera_id,
          epi_manquant, zone, operateur_id, image_path))
    conn.commit()
    conn.close()


def sauvegarder_detection(camera_id, zone, nb_personnes,
                           nb_conforme, nb_alerte,
                           epi_detectes="", epi_absents=""):
    """Enregistre un snapshot de détection (appelé depuis live_module toutes les 5s)."""
    now = datetime.now()
    conn = get_connexion()
    conn.execute("""
        INSERT INTO detections (date, heure, camera_id, zone,
                                nb_personnes, nb_conforme, nb_alerte,
                                epi_detectes, epi_absents)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S"),
          camera_id, zone, nb_personnes, nb_conforme, nb_alerte,
          epi_detectes, epi_absents))
    conn.commit()
    conn.close()


def get_alertes(severite=None, limite=100):
    conn = get_connexion()
    if severite:
        rows = conn.execute(
            "SELECT * FROM alertes WHERE severite=? ORDER BY id DESC LIMIT ?",
            (severite, limite)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM alertes ORDER BY id DESC LIMIT ?",
            (limite,)).fetchall()
    conn.close()
    return rows


def get_alertes_par_heure():
    """Nombre d'alertes par heure pour aujourd'hui."""
    conn = get_connexion()
    rows = conn.execute("""
        SELECT substr(heure,1,2) AS h, COUNT(*) AS nb
        FROM alertes WHERE date=?
        GROUP BY h ORDER BY h
    """, (datetime.now().strftime("%Y-%m-%d"),)).fetchall()
    conn.close()
    return rows


def get_alertes_par_heure_semaine():
    """
    Heatmap : alertes par heure ET par jour pour les 7 derniers jours.
    Retourne liste de (date, heure, nb).
    """
    conn  = get_connexion()
    debut = (datetime.now() - timedelta(days=6)).strftime("%Y-%m-%d")
    rows  = conn.execute("""
        SELECT date, substr(heure,1,2) AS h, COUNT(*) AS nb
        FROM alertes
        WHERE date >= ?
        GROUP BY date, h
        ORDER BY date, h
    """, (debut,)).fetchall()
    conn.close()
    return rows


def get_stats_globales():
    """KPIs principaux pour le dashboard."""
    conn  = get_connexion()
    today = datetime.now().strftime("%Y-%m-%d")
    hier  = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

    total_aujourd  = conn.execute(
        "SELECT COUNT(*) FROM alertes WHERE date=?", (today,)).fetchone()[0]
    total_hier     = conn.execute(
        "SELECT COUNT(*) FROM alertes WHERE date=?", (hier,)).fetchone()[0]
    critiques_auj  = conn.execute(
        "SELECT COUNT(*) FROM alertes WHERE severite='CRITIQUE' AND date=?",
        (today,)).fetchone()[0]
    critiques_hier = conn.execute(
        "SELECT COUNT(*) FROM alertes WHERE severite='CRITIQUE' AND date=?",
        (hier,)).fetchone()[0]

    # Détections du jour
    det = conn.execute("""
        SELECT COALESCE(SUM(nb_personnes),0), COALESCE(SUM(nb_conforme),0),
               COALESCE(SUM(nb_alerte),0)
        FROM detections WHERE date=?
    """, (today,)).fetchone()
    nb_personnes = det[0] if det else 0
    nb_conforme  = det[1] if det else 0
    nb_det_total = conn.execute(
        "SELECT COUNT(*) FROM detections WHERE date=?", (today,)).fetchone()[0]

    # Conformité globale
    if nb_personnes > 0:
        conformite = round((nb_conforme / nb_personnes) * 100, 1)
    else:
        conformite = 0.0

    # Variation vs hier
    det_hier = conn.execute("""
        SELECT COALESCE(SUM(nb_personnes),0), COALESCE(SUM(nb_conforme),0)
        FROM detections WHERE date=?
    """, (hier,)).fetchone()
    nb_pers_hier = det_hier[0] if det_hier else 0
    conf_hier = round((det_hier[1] / nb_pers_hier * 100), 1) if nb_pers_hier > 0 else 0.0
    delta_conf = round(conformite - conf_hier, 1)

    # Nb opérateurs actifs
    nb_ops = conn.execute(
        "SELECT COUNT(*) FROM operateurs WHERE actif=1").fetchone()[0]

    conn.close()
    return {
        "total_alertes":     total_aujourd,
        "total_alertes_hier":total_hier,
        "critiques":         critiques_auj,
        "critiques_hier":    critiques_hier,
        "nb_personnes":      nb_personnes,
        "nb_conforme":       nb_conforme,
        "conformite_pct":    conformite,
        "delta_conformite":  delta_conf,
        "conf_hier":         conf_hier,
        "nb_operateurs":     nb_ops,
        "nb_detections":     nb_det_total,
    }


def get_conformite_par_epi():
    """
    Taux de présence de chaque EPI aujourd'hui.
    Retourne dict {epi: taux_pct}.
    """
    conn  = get_connexion()
    today = datetime.now().strftime("%Y-%m-%d")

    # Total frames du jour
    total = conn.execute(
        "SELECT COUNT(*) FROM detections WHERE date=? AND nb_personnes>0",
        (today,)).fetchone()[0]

    if total == 0:
        conn.close()
        return {}

    # Alertes par EPI aujourd'hui (= absences)
    rows = conn.execute("""
        SELECT epi_manquant, COUNT(*) AS nb
        FROM alertes WHERE date=?
        GROUP BY epi_manquant
    """, (today,)).fetchall()
    conn.close()

    # On calcule le taux de présence = 100 - (absences/total*100)
    absences = {r["epi_manquant"]: r["nb"] for r in rows}
    epis = ["Helmet","Vest","Gloves","Glasses","Mask","Safety Shoes","Ear Protection"]
    result = {}
    for epi in epis:
        nb_abs = absences.get(epi, 0)
        taux   = max(0, round(100 - (nb_abs / total * 100), 1))
        result[epi] = taux
    return result


def get_conformite_par_zone():
    """
    Conformité par zone aujourd'hui.
    Retourne liste de dicts {zone, nb_alertes, nb_detections, conformite_pct}.
    """
    conn  = get_connexion()
    today = datetime.now().strftime("%Y-%m-%d")

    zones_det = conn.execute("""
        SELECT zone,
               SUM(nb_personnes) AS pers,
               SUM(nb_conforme)  AS conf,
               SUM(nb_alerte)    AS alrt
        FROM detections WHERE date=? AND zone IS NOT NULL
        GROUP BY zone
    """, (today,)).fetchall()

    result = []
    for row in zones_det:
        pers = row["pers"] or 0
        conf = row["conf"] or 0
        pct  = round((conf / pers * 100), 1) if pers > 0 else 0.0
        result.append({
            "zone":          row["zone"],
            "nb_personnes":  pers,
            "nb_alertes":    row["alrt"] or 0,
            "conformite_pct":pct,
        })
    conn.close()
    return result


def get_historique_conformite(jours=7):
    """
    Conformité globale sur les N derniers jours.
    Retourne liste de (date_str, conformite_pct).
    """
    conn   = get_connexion()
    result = []
    for i in range(jours - 1, -1, -1):
        d = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
        row = conn.execute("""
            SELECT COALESCE(SUM(nb_personnes),0), COALESCE(SUM(nb_conforme),0)
            FROM detections WHERE date=?
        """, (d,)).fetchone()
        pers = row[0] or 0
        conf = row[1] or 0
        pct  = round((conf / pers * 100), 1) if pers > 0 else 0.0
        result.append((d[-5:], pct))  # "MM-DD", pct
    conn.close()
    return result


# ─── Opérateurs ──────────────────────────────────────────

def ajouter_operateur(nom, prenom, responsabilite, face_id, face_images_path):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connexion()
    cur  = conn.cursor()
    cur.execute("""
        INSERT INTO operateurs (nom, prenom, responsabilite, face_id,
                                face_images_path, date_enregistrement)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (nom, prenom, responsabilite, face_id, face_images_path, now))
    op_id = cur.lastrowid
    conn.commit()
    conn.close()
    return op_id


def get_operateurs(actif_seulement=True):
    conn = get_connexion()
    if actif_seulement:
        rows = conn.execute(
            "SELECT * FROM operateurs WHERE actif=1 ORDER BY nom").fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM operateurs ORDER BY nom").fetchall()
    conn.close()
    return rows


def get_operateur_par_face_id(face_id):
    conn = get_connexion()
    row  = conn.execute(
        "SELECT * FROM operateurs WHERE face_id=? AND actif=1",
        (face_id,)).fetchone()
    conn.close()
    return row


def supprimer_operateur(op_id):
    conn = get_connexion()
    conn.execute("UPDATE operateurs SET actif=0 WHERE id=?", (op_id,))
    conn.commit()
    conn.close()


def get_prochain_face_id():
    conn = get_connexion()
    row  = conn.execute("SELECT MAX(face_id) FROM operateurs").fetchone()
    conn.close()
    return (row[0] + 1) if row[0] is not None else 0


# ─── Rapports ────────────────────────────────────────────

def sauvegarder_rapport(type_rapport, chemin):
    conn = get_connexion()
    conn.execute("""
        INSERT INTO rapports (date_generation, type, chemin_fichier)
        VALUES (?, ?, ?)
    """, (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), type_rapport, chemin))
    conn.commit()
    conn.close()