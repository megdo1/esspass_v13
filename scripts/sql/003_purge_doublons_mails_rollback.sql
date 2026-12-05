-- =============================================================================
-- ES-PASS - Retour arrière du script 003 (purge des mails en double)
-- =============================================================================
-- Remet dans `echanges_emails` les mails supprimés par le script 003, avec leur identifiant d'origine,
-- depuis la table de sauvegarde `echanges_emails_doublons_purges`, puis supprime cette table.
-- Un mail déjà présent (même id_echange) n'est pas réinséré. Aucune autre table n'est touchée.
--
-- AVANT D'EXÉCUTER : sauvegarde du fichier .db et ES-PASS fermé sur tous les postes.
-- =============================================================================

BEGIN TRANSACTION;

CREATE TABLE IF NOT EXISTS echanges_emails_doublons_purges (
    id_echange INTEGER PRIMARY KEY, id_demande INTEGER NOT NULL, conversation_id TEXT,
    identifiant_mail_unique TEXT, expediteur TEXT, date_reception TIMESTAMP, contenu TEXT, type_message TEXT,
    est_derniere_reponse INTEGER, created_at TIMESTAMP, message_id TEXT, in_reply_to TEXT, email_references TEXT,
    date_purge TEXT
);   -- table vide si le script 003 n'a jamais été passé : le retour ne fait alors rien

INSERT INTO echanges_emails (
    id_echange, id_demande, conversation_id, identifiant_mail_unique, expediteur, date_reception, contenu,
    type_message, est_derniere_reponse, created_at, message_id, in_reply_to, email_references)
SELECT p.id_echange, p.id_demande, p.conversation_id, p.identifiant_mail_unique, p.expediteur, p.date_reception,
       p.contenu, p.type_message, p.est_derniere_reponse, p.created_at, p.message_id, p.in_reply_to,
       p.email_references
FROM echanges_emails_doublons_purges p
WHERE p.id_echange NOT IN (SELECT id_echange FROM echanges_emails);

DROP TABLE echanges_emails_doublons_purges;

COMMIT;

-- Contrôle (lecture seule) : nombre de doublons remis en place
--   SELECT COUNT(*) FROM echanges_emails x
--   WHERE x.type_message = 'REPONSE' AND COALESCE(x.message_id, '') <> ''
--     AND EXISTS (SELECT 1 FROM echanges_emails y WHERE y.id_demande = x.id_demande
--                 AND y.message_id = x.message_id AND y.id_echange < x.id_echange);
