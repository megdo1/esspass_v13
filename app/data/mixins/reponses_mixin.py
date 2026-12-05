"""Réponses reçues sur des demandes Traitée / Fermée (pastille « ↩ Réponse reçue » de l'écran Demandes).

Une réponse est **à traiter** quand :
- c'est un mail `REPONSE` de `echanges_emails` rattaché à une demande Traitée ou Fermée ;
- il est arrivé un jour APRÈS la date de traitement (comparaison au jour : `date_traitement` ne contient
  presque jamais l'heure) et après la date de départ `reponses_date_depart` (paramètre global) ;
- il ne vient pas de l'équipe (expéditeur = « NOM Prénom », « Prénom NOM » ou e-mail d'un utilisateur) ;
- il est plus récent que le dernier mail sur lequel une décision a été prise (`reponse_decision`) ;
- ce n'est pas un doublon : un même Message-ID enregistré deux fois pour la demande (collectes de deux
  utilisateurs, l'EntryID Outlook différant d'une boîte à l'autre) n'est compté qu'une fois (le premier).

La collecte n'est pas modifiée : tout est calculé en lecture à partir des mails déjà enregistrés.
Schéma : script manuel `scripts/sql/002_reponses_apres_traitement.sql`. Sans lui (table ou index absent),
le repérage est désactivé (`reponses_disponibles()` False) : sans l'index partiel, la requête lirait le HTML
de tous les mails sur le partage réseau.
"""

import html
import logging
import re
from typing import Dict, List, Optional

from app.data.errors import ConflitModificationError

logger = logging.getLogger(__name__)

DECISION_IGNOREE = 'IGNOREE'
DECISION_ROUVERTE = 'ROUVERTE'
DECISION_NOUVELLE_DEMANDE = 'NOUVELLE_DEMANDE'

ETAT_ROUVERTURE = 'À étudier'

# Conditions communes au comptage (tableau) et au détail (fenêtre de décision). Alias : x = mail, d = demande.
_SQL_REPONSES_A_TRAITER = """
    FROM echanges_emails x INDEXED BY idx_echanges_reponses_v2
    JOIN demandes d ON d.id_demande = x.id_demande
    JOIN etats e ON e.id_etat = d.id_etat
    WHERE x.type_message = 'REPONSE'
      AND e.libelle_etat IN ('Traitée', 'Fermée')
      AND COALESCE(d.date_traitement, '') <> ''
      AND date(x.date_reception) > date(d.date_traitement)
      AND x.date_reception >= COALESCE(
            (SELECT p.valeur FROM parametres_app p
             WHERE p.cle = 'reponses_date_depart' AND p.id_utilisateur IS NULL
             ORDER BY p.rowid DESC LIMIT 1), '')
      AND x.id_echange > COALESCE(
            (SELECT MAX(r.id_echange) FROM reponse_decision r WHERE r.id_demande = x.id_demande), 0)
      -- Doublon : même Message-ID déjà enregistré pour la demande (deux collectes de deux utilisateurs :
      -- l'EntryID Outlook diffère d'une boîte à l'autre). On garde le premier enregistré. INDEXED BY : sans
      -- lui SQLite choisit idx_echanges_message_id ou idx_echanges_emails_demande, non couvrants, et relit le
      -- HTML des mails ; l'index existe forcément (vérifié par reponses_disponibles()).
      AND NOT EXISTS (
            SELECT 1 FROM echanges_emails y INDEXED BY idx_echanges_reponses_v2
            WHERE y.type_message = 'REPONSE' AND y.id_demande = x.id_demande
              AND y.id_echange < x.id_echange
              AND COALESCE(x.message_id, '') <> '' AND y.message_id = x.message_id)
      AND UPPER(TRIM(x.expediteur)) NOT IN (
            -- non corrélée : calculée une fois (et indexée par SQLite), pas pour chaque mail ; jamais NULL
            SELECT UPPER(TRIM(COALESCE(u.nom, '')) || ' ' || TRIM(COALESCE(u.prenom, ''))) FROM utilisateurs u
            UNION ALL
            SELECT UPPER(TRIM(COALESCE(u.prenom, '')) || ' ' || TRIM(COALESCE(u.nom, ''))) FROM utilisateurs u
            UNION ALL
            SELECT UPPER(TRIM(COALESCE(u.email, ''))) FROM utilisateurs u)
"""

LONGUEUR_MAX_RESUME = 4000


def texte_depuis_html(contenu: Optional[str], longueur_max: int = LONGUEUR_MAX_RESUME) -> str:
    """Texte lisible d'un mail HTML (résumé de la nouvelle demande)."""
    if not contenu:
        return ""
    texte = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", contenu)
    texte = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", texte)
    texte = re.sub(r"<[^>]+>", " ", texte)
    texte = html.unescape(texte).replace("\xa0", " ")
    lignes = [re.sub(r"[ \t]+", " ", ligne).strip() for ligne in texte.splitlines()]
    texte = re.sub(r"\n{3,}", "\n\n", "\n".join(lignes)).strip()
    return texte if len(texte) <= longueur_max else texte[:longueur_max - 1].rstrip() + "…"


class ReponsesMixin:
    """Repérage des réponses reçues après traitement et décisions de l'équipe."""

    TABLE_DECISIONS = "reponse_decision"
    INDEX_REPONSES = "idx_echanges_reponses_v2"   # avec message_id (dédoublonnage)
    SCRIPT_REPONSES = "scripts/sql/002_reponses_apres_traitement.sql"

    # ------------------------------------------------------------------ disponibilité
    def reponses_disponibles(self) -> bool:
        """True si le script 002 est passé (table ET index présents). Seul un résultat positif est mis en cache."""
        if getattr(self, "_reponses_ok", False):
            return True
        lignes = self._execute_query(
            "SELECT COUNT(*) FROM sqlite_master WHERE (type = 'table' AND name = ?) OR (type = 'index' AND name = ?)",
            (self.TABLE_DECISIONS, self.INDEX_REPONSES))
        ok = bool(lignes) and lignes[0][0] == 2
        if ok:
            self._reponses_ok = True
        elif lignes is not None and not getattr(self, "_avertissement_reponses", False):
            self._avertissement_reponses = True
            logger.warning("%s Pastille « Réponse reçue » désactivée.", self._message_reponses_absentes())
        return ok

    def _message_reponses_absentes(self) -> str:
        return (f"La table {self.TABLE_DECISIONS} ou l'index {self.INDEX_REPONSES} n'existe pas dans la base : "
                f"exécutez d'abord le script {self.SCRIPT_REPONSES}.")

    # ------------------------------------------------------------------ lecture
    def get_reponses_apres_traitement(self) -> Optional[Dict[int, Dict]]:
        """Demandes ayant au moins une réponse à traiter, en UNE requête (index couvrant, pas de HTML lu).

        Retour : {id_demande: {'nb', 'id_echange' (dernier), 'date_reception', 'expediteur'}} ;
        {} si aucune ; None si le script 002 n'est pas passé ou en cas d'erreur d'accès base.
        """
        if not self.reponses_disponibles():
            return None
        # Colonnes « nues » avec MAX() : SQLite les prend sur la ligne du MAX (le dernier mail reçu).
        lignes = self._execute_query(
            "SELECT x.id_demande, COUNT(*), MAX(x.id_echange), x.date_reception, x.expediteur"
            + _SQL_REPONSES_A_TRAITER + " GROUP BY x.id_demande")
        if lignes is None:
            return None
        return {r[0]: {'nb': r[1], 'id_echange': r[2], 'date_reception': r[3], 'expediteur': r[4]}
                for r in lignes}

    def get_reponses_demande(self, id_demande: int) -> List[Dict]:
        """Réponses à traiter d'une demande, de la plus ancienne à la plus récente, AVEC le contenu HTML."""
        if not self.reponses_disponibles():
            return []
        lignes = self._execute_query(
            "SELECT x.id_echange, x.date_reception, x.expediteur, x.contenu, x.identifiant_mail_unique"
            + _SQL_REPONSES_A_TRAITER + " AND x.id_demande = ? ORDER BY x.id_echange", (id_demande,))
        return [{'id_echange': r[0], 'date_reception': r[1], 'expediteur': r[2], 'contenu': r[3],
                 'identifiant_mail_unique': r[4]} for r in (lignes or [])]

    def get_decisions_reponses(self, id_demande: int) -> List[Dict]:
        """Historique des décisions prises sur les réponses d'une demande (plus récente d'abord)."""
        if not self.reponses_disponibles():
            return []
        lignes = self._execute_query(
            f"""SELECT r.decision, r.date_decision, r.id_demande_creee,
                       TRIM(COALESCE(u.prenom, '') || ' ' || COALESCE(u.nom, ''))
                FROM {self.TABLE_DECISIONS} r LEFT JOIN utilisateurs u ON u.id_utilisateur = r.id_utilisateur
                WHERE r.id_demande = ? ORDER BY r.id_decision DESC""", (id_demande,))
        return [{'decision': r[0], 'date_decision': r[1], 'id_demande_creee': r[2], 'auteur': r[3]}
                for r in (lignes or [])]

    # ------------------------------------------------------------------ décisions (écritures gardées)
    def _id_utilisateur_courant(self) -> Optional[int]:
        ident = str((self.get_current_user() or {}).get('id', ''))
        return int(ident) if ident.isdigit() else None

    def _verifier_ecriture_reponse(self, droit: str, action: str) -> bool:
        """False (et `last_error`) si l'écriture est refusée : droit manquant ou script 002 absent."""
        if self._refuser_si_pas_droit(droit, action):
            return False
        if not self.reponses_disponibles():
            self.last_error = self._message_reponses_absentes()
            return False
        return True

    @staticmethod
    def _echange_reponse_de(cursor, id_demande: int, id_echange: int):
        cursor.execute("SELECT expediteur, date_reception, contenu, identifiant_mail_unique FROM echanges_emails "
                       "WHERE id_echange = ? AND id_demande = ? AND type_message = 'REPONSE'",
                       (id_echange, id_demande))
        return cursor.fetchone()

    def ignorer_reponse(self, id_demande: int, id_echange: int) -> bool:
        """« Ignorer » : les réponses jusqu'au mail `id_echange` ne sont plus signalées. Droit `gerer`."""
        if not self._verifier_ecriture_reponse('gerer', "ignorer une réponse"):
            return False
        try:
            with self._get_connection() as (conn, cursor):
                if self._echange_reponse_de(cursor, id_demande, id_echange) is None:
                    self.last_error = f"Mail de réponse #{id_echange} introuvable pour la demande #{id_demande}."
                    return False
                cursor.execute(f"INSERT INTO {self.TABLE_DECISIONS} (id_demande, id_echange, decision, id_utilisateur) "
                               "VALUES (?, ?, ?, ?)",
                               (id_demande, id_echange, DECISION_IGNOREE, self._id_utilisateur_courant()))
                conn.commit()
            self.last_error = None
            logger.info("Réponse #%s de la demande #%s ignorée", id_echange, id_demande)
            return True
        except Exception as e:
            self._record_error("INSERT", "ignorer_reponse", e)
            return False

    def rouvrir_demande_suite_reponse(self, id_demande: int, id_echange: int, expected_updated_at) -> bool:
        """Repasse la demande à « À étudier » et enregistre la décision, en une transaction. Droit `gerer`.

        Verrou optimiste : `expected_updated_at` = `updated_at` lu à l'ouverture de la fenêtre ; si la demande a
        changé depuis (modifiée, nouveau mail rattaché, supprimée), `ConflitModificationError` est levée et rien
        n'est écrit. La date de traitement est conservée (historique) : elle sera remplacée au prochain traitement.
        """
        if not self._verifier_ecriture_reponse('gerer', "rouvrir une demande"):
            return False
        id_etat = self.get_etat_id_by_libelle(ETAT_ROUVERTURE)
        if not id_etat:
            self.last_error = f"État « {ETAT_ROUVERTURE} » introuvable."
            return False
        conflit = None
        try:
            with self._get_connection() as (conn, cursor):
                if self._echange_reponse_de(cursor, id_demande, id_echange) is None:
                    self.last_error = f"Mail de réponse #{id_echange} introuvable pour la demande #{id_demande}."
                    return False
                cursor.execute("UPDATE demandes SET id_etat = ?, updated_at = CURRENT_TIMESTAMP "
                               "WHERE id_demande = ? AND updated_at IS ?", (id_etat, id_demande, expected_updated_at))
                if cursor.rowcount == 0:
                    cursor.execute("SELECT 1 FROM demandes WHERE id_demande = ?", (id_demande,))
                    conflit = ("La demande a été modifiée par un autre utilisateur (ou a reçu un nouveau mail) "
                               "depuis l'ouverture de la fenêtre." if cursor.fetchone()
                               else "La demande n'existe plus (supprimée par un autre utilisateur).")
                    conn.rollback()
                else:
                    cursor.execute(f"INSERT INTO {self.TABLE_DECISIONS} "
                                   "(id_demande, id_echange, decision, id_utilisateur) VALUES (?, ?, ?, ?)",
                                   (id_demande, id_echange, DECISION_ROUVERTE, self._id_utilisateur_courant()))
                    conn.commit()
            self.last_error = None
        except Exception as e:
            self._record_error("UPDATE", "rouvrir_demande_suite_reponse", e)
            return False
        if conflit:
            raise ConflitModificationError(conflit)
        logger.info("Demande #%s rouverte suite à la réponse #%s", id_demande, id_echange)
        return True

    def creer_demande_suite_reponse(self, id_demande: int, id_echange: int) -> Optional[int]:
        """Crée une demande « À étudier » à partir du mail de réponse, liée à l'ancienne. Droits `gerer` et
        `creer_demande`. Une seule transaction : nouvelle demande + copie du mail + décision.

        La nouvelle demande reprend canal, domaine, catégorie, sous-catégorie, nature, impact, urgence et
        responsable de l'ancienne ; date de réception = date du mail ; demandeur = expéditeur du mail ; le mail
        est copié (sans ses identifiants de messagerie : la collecte continue de rattacher les réponses du fil à
        l'ancienne demande). Les images intégrées restent visibles sur l'ancienne demande.
        Retourne l'id de la nouvelle demande, ou None (voir `last_error`).
        """
        if self._refuser_si_pas_droit('creer_demande', "créer une demande"):
            return None
        if not self._verifier_ecriture_reponse('gerer', "créer une demande depuis une réponse"):
            return None
        id_etat = self.get_etat_id_by_libelle(ETAT_ROUVERTURE)
        if not id_etat:
            self.last_error = f"État « {ETAT_ROUVERTURE} » introuvable."
            return None
        conversation_id = self.generate_conversation_id()
        try:
            with self._get_connection() as (conn, cursor):
                mail = self._echange_reponse_de(cursor, id_demande, id_echange)
                cursor.execute("""SELECT libelle, sujet, id_canal, id_domaine, id_responsable, id_categorie,
                                         id_sous_categorie, id_nature, id_impact, id_urgence, date_traitement
                                  FROM demandes WHERE id_demande = ?""", (id_demande,))
                origine = cursor.fetchone()
                if mail is None or origine is None:
                    self.last_error = (f"Demande #{id_demande} introuvable." if origine is None else
                                       f"Mail de réponse #{id_echange} introuvable pour la demande #{id_demande}.")
                    return None
                expediteur, date_mail, contenu, identifiant = mail
                (libelle, sujet, id_canal, id_domaine, id_responsable, id_categorie, id_sous_categorie,
                 id_nature, id_impact, id_urgence, date_traitement) = origine
                commentaire = (f"Créée depuis la réponse de {expediteur} du {date_mail} reçue sur la demande "
                               f"#{id_demande} (traitée le {date_traitement}).")
                cursor.execute("""
                    INSERT INTO demandes (conversation_id, libelle, sujet, resume, demandeur, date_reception,
                        id_canal, id_domaine, id_responsable, id_categorie, id_sous_categorie, id_nature,
                        id_impact, id_urgence, id_etat, commentaire, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)""",
                    (conversation_id, f"Suite #{id_demande} - {libelle or ''}".strip(),
                     f"Suite #{id_demande} : {sujet or ''}".strip(), texte_depuis_html(contenu), expediteur,
                     date_mail, id_canal, id_domaine, id_responsable, id_categorie, id_sous_categorie, id_nature,
                     id_impact, id_urgence, id_etat, commentaire))
                id_nouvelle = cursor.lastrowid
                cursor.execute("""
                    INSERT INTO echanges_emails (id_demande, conversation_id, identifiant_mail_unique, expediteur,
                        date_reception, contenu, type_message, est_derniere_reponse)
                    VALUES (?, ?, ?, ?, ?, ?, 'DEMANDE', 0)""",
                    (id_nouvelle, conversation_id, f"COPIE-{identifiant}-{id_echange}", expediteur, date_mail,
                     contenu))
                cursor.execute(f"INSERT INTO {self.TABLE_DECISIONS} "
                               "(id_demande, id_echange, decision, id_demande_creee, id_utilisateur) "
                               "VALUES (?, ?, ?, ?, ?)",
                               (id_demande, id_echange, DECISION_NOUVELLE_DEMANDE, id_nouvelle,
                                self._id_utilisateur_courant()))
                conn.commit()
            self.last_error = None
            logger.info("Demande #%s créée depuis la réponse #%s de la demande #%s", id_nouvelle, id_echange, id_demande)
            return id_nouvelle
        except Exception as e:
            self._record_error("INSERT", "creer_demande_suite_reponse", e)
            return None
