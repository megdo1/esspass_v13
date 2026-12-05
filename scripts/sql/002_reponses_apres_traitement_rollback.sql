-- =============================================================================
-- ES-PASS - Retour arrière du script 002 (réponses reçues après traitement)
-- =============================================================================
-- Supprime la table `reponse_decision`, ses index, les index `idx_echanges_reponses_v2` (et l'ancien `idx_echanges_reponses`) et le paramètre
-- `reponses_date_depart`. Les demandes, les mails (echanges_emails) et les autres paramètres ne sont
-- pas touchés. Les demandes rouvertes ou créées depuis une réponse RESTENT telles quelles.
-- Après ce retour, l'application n'affiche plus la pastille « ↩ Réponse reçue ».
--
-- ATTENTION : l'historique des décisions (qui a ignoré / rouvert / créé quoi) est PERDU. Sauvegarder
-- la base avant, ou exporter la liste :
--   SELECT * FROM reponse_decision;
-- =============================================================================

BEGIN TRANSACTION;

DROP INDEX IF EXISTS idx_echanges_reponses_v2;
DROP INDEX IF EXISTS idx_echanges_reponses;          -- version précédente du script 002
DROP INDEX IF EXISTS idx_reponse_decision_demande;
DROP TABLE IF EXISTS reponse_decision;
DELETE FROM parametres_app WHERE cle = 'reponses_date_depart';

COMMIT;
