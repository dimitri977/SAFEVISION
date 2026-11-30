# ============================================================
#  SafeVision — core/alert_manager.py  v2.2
#  - Cooldown mémoire 30s par EPI+caméra (zéro spam DB)
#  - Sauvegarde DB uniquement sur changement d'état (absent→présent)
#  v2.4 : lissage temporel (confirmations_alerte dans config.json)
#  v2.3 : aucune alerte si aucune personne n'est présente dans le
#         champ (évite les alertes fantômes sur scène vide)
# ============================================================
import json, time

with open("config.json", "r", encoding="utf-8") as f:
    CONFIG = json.load(f)

ZONES           = CONFIG["zones"]
NIVEAUX_ALERTES = CONFIG["alertes"]

DB_COOLDOWN_S = 30   # délai minimum entre 2 sauvegardes pour le même EPI

# Lissage temporel : un EPI doit manquer sur N inférences consécutives
# avant de lever une alerte (évite les fausses alertes dues à une
# détection qui « clignote » sur une seule image).
CONFIRMATIONS = int(CONFIG.get("confirmations_alerte", 2))


class AlertManager:
    def __init__(self, confirmations=None):
        self.confirmations = max(1, int(confirmations or CONFIRMATIONS))
        # {(camera_id, epi): nb d'analyses consécutives où l'EPI manque}
        self._compteur_manquant = {}
        # {(camera_id, epi): timestamp_derniere_sauvegarde}
        self._derniere_sauvegarde = {}
        # {(camera_id, epi): True/False} — état précédent
        self._etat_precedent = {}

    @staticmethod
    def personne_presente(detections, nb_visages=0):
        """
        Vrai si au moins une personne est visible : classe "Person",
        n'importe quel EPI / absence d'EPI détecté, ou un visage.
        """
        if nb_visages > 0:
            return True
        return any(d.get("classe") for d in (detections or []))

    def analyser(self, epi_detectes, zone, epi_absents=None, camera_id=None,
                 personne_presente=True):
        """
        Retourne la liste des alertes actives.
        Sauvegarde en DB seulement si cooldown écoulé ET état changé.
        Si personne_presente est False, aucune alerte n'est levée et
        l'état de la caméra est réinitialisé.
        """
        if epi_absents is None:
            epi_absents = []

        if not personne_presente:
            self.reset_alertes(camera_id)
            return []

        zone_config = ZONES.get(zone, ZONES.get("entree", {}))
        epi_requis  = zone_config.get("epi_obligatoires", [])
        alertes     = []
        now         = time.time()

        for epi in epi_requis:
            cle     = (camera_id, epi)
            brut    = (epi in epi_absents) or (epi not in epi_detectes)
            compte  = self._compteur_manquant.get(cle, 0) + 1 if brut else 0
            self._compteur_manquant[cle] = compte
            manquant = compte >= self.confirmations

            if manquant:
                severite = self._get_severite(epi)
                alertes.append({
                    "epi":             epi,
                    "severite":        severite,
                    "zone":            zone,
                    "camera_id":       camera_id,
                    "message":         f"{epi} manquant — zone {zone}",
                    "confirme_par_ia": epi in epi_absents,
                })

            # Sauvegarder en DB uniquement si :
            # 1. L'EPI vient de passer à l'état "manquant" (changement d'état)
            # 2. ET le cooldown est écoulé
            etait_manquant= self._etat_precedent.get(cle, False)
            dernier_save  = self._derniere_sauvegarde.get(cle, 0)

            if manquant and (not etait_manquant or
                             now - dernier_save >= DB_COOLDOWN_S):
                try:
                    from core.database import sauvegarder_alerte
                    sauvegarder_alerte(
                        severite=self._get_severite(epi),
                        epi_manquant=epi,
                        camera_id=camera_id,
                        zone=zone,
                    )
                    self._derniere_sauvegarde[cle] = now
                except Exception as e:
                    print(f"⚠  DB alerte : {e}")

            self._etat_precedent[cle] = manquant

        return alertes

    def _get_severite(self, epi):
        for niveau, epis in NIVEAUX_ALERTES.items():
            if epi in epis:
                return niveau
        return "INFO"

    def reset_alertes(self, camera_id=None):
        """Réinitialise les états (utile au redémarrage)."""
        if camera_id is None:
            self._etat_precedent.clear()
            self._derniere_sauvegarde.clear()
            self._compteur_manquant.clear()
        else:
            keys = [k for k in self._etat_precedent if k[0] == camera_id]
            for k in keys:
                del self._etat_precedent[k]
                self._derniere_sauvegarde.pop(k, None)
            for k in [k for k in self._compteur_manquant if k[0] == camera_id]:
                del self._compteur_manquant[k]