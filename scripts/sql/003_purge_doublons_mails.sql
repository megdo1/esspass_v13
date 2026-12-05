-- =============================================================================
-- ES-PASS - Script 003 : purge des mails de réponse enregistrés en double
-- =============================================================================
-- Objet     : la collecte reconnaît un mail déjà enregistré par son EntryID Outlook, qui DIFFÈRE d'une
--             boîte aux lettres à l'autre : quand deux utilisateurs collectent le même mail, il est enregistré
--             deux fois (ou le mail d'origine est réenregistré comme « réponse »). Ces doublons apparaissent
--             dans le détail des demandes.
-- Règle     : pour une même demande et un même Message-ID (non vide), on GARDE le premier mail enregistré
--             (plus petit id_echange) et on supprime les suivants, uniquement s'ils sont de type REPONSE.
--             Les mails sans Message-ID et les mails de type DEMANDE ne sont jamais supprimés.
--             Les pièces jointes sont rattachées à la demande, pas au mail : elles ne sont pas touchées.
-- Sauvegarde: les mails supprimés sont d'abord COPIÉS dans la table `echanges_emails_doublons_purges`
--             (avec la date de purge) : le retour arrière les remet en place.
-- Rejouable : oui. Rejoué plus tard, il purge les nouveaux doublons (la collecte en crée tant qu'elle n'est
--             pas corrigée) et les ajoute à la sauvegarde.
-- Retour    : 003_purge_doublons_mails_rollback.sql
--
-- AVANT D'EXÉCUTER
--   1. Faire une sauvegarde du fichier de base de données (copie du .db) et fermer ES-PASS sur tous les
--      postes (la base est partagée : éviter toute écriture pendant le script).
--   2. Compter ce qui sera supprimé (requête « AVANT » en bas du fichier).
--   3. Exécuter : sqlite3 chemin\vers\ES_PASS.db ".read scripts/sql/003_purge_doublons_mails.sql"
--      ou, avec DB Browser for SQLite : onglet « Exécuter le SQL », coller ce fichier, exécuter, puis
--      « Écrire les modifications ».
--
-- La place libérée n'est pas rendue au disque (un VACUUM réécrirait tout le fichier : à éviter sur le
-- partage réseau, sauf ponctuellement, application fermée partout).
-- =============================================================================

BEGIN TRANSACTION;

-- 1. Table de sauvegarde : mêmes colonnes que echanges_emails + date de purge.
CREATE TABLE IF NOT EXISTS echanges_emails_doublons_purges (
    id_echange              INTEGER PRIMARY KEY,
    id_demande              INTEGER NOT NULL,
    conversation_id         TEXT,
    identifiant_mail_unique TEXT,
    expediteur              TEXT,
    date_reception          TIMESTAMP,
    contenu                 TEXT,
    type_message            TEXT,
    est_derniere_reponse    INTEGER,
    created_at              TIMESTAMP,
    message_id              TEXT,
    in_reply_to             TEXT,
    email_references        TEXT,
    date_purge              TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 2. Copie des doublons à supprimer.
INSERT OR IGNORE INTO echanges_emails_doublons_purges (
    id_echange, id_demande, conversation_id, identifiant_mail_unique, expediteur, date_reception, contenu,
    type_message, est_derniere_reponse, created_at, message_id, in_reply_to, email_references)
SELECT x.id_echange, x.id_demande, x.conversation_id, x.identifiant_mail_unique, x.expediteur, x.date_reception,
       x.contenu, x.type_message, x.est_derniere_reponse, x.created_at, x.message_id, x.in_reply_to,
       x.email_references
FROM echanges_emails x
WHERE x.type_message = 'REPONSE'
  AND COALESCE(x.message_id, '') <> ''
  AND EXISTS (SELECT 1 FROM echanges_emails y
              WHERE y.id_demande = x.id_demande
                AND y.message_id = x.message_id
                AND y.id_echange < x.id_echange);

-- 3. Suppression : uniquement les mails sauvegardés à l'étape 2 et encore présents.
DELETE FROM echanges_emails
WHERE id_echange IN (SELECT id_echange FROM echanges_emails_doublons_purges);

COMMIT;

-- =============================================================================
-- REQUÊTES DE CONTRÔLE (lecture seule)
-- =============================================================================
-- AVANT (nombre de mails qui seront supprimés, et de demandes concernées) :
--   SELECT COUNT(*) AS a_supprimer, COUNT(DISTINCT id_demande) AS demandes
--   FROM echanges_emails x
--   WHERE x.type_message = 'REPONSE' AND COALESCE(x.message_id, '') <> ''
--     AND EXISTS (SELECT 1 FROM echanges_emails y WHERE y.id_demande = x.id_demande
--                 AND y.message_id = x.message_id AND y.id_echange < x.id_echange);
--
-- APRÈS : la même requête doit renvoyer 0, et la sauvegarde contient les mails supprimés :
--   SELECT COUNT(*), MIN(date_purge), MAX(date_purge) FROM echanges_emails_doublons_purges;
-- =============================================================================
