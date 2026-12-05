-- =============================================================================
-- ES-PASS - Script 002 : réponses reçues sur des demandes Traitée / Fermée
-- =============================================================================
-- Objet     : repérer les mails de réponse arrivés APRÈS le traitement d'une demande (pastille
--             « ↩ Réponse reçue » de l'écran Demandes) et garder la décision prise par l'équipe
--             (ignorer, rouvrir la demande, créer une nouvelle demande).
-- Schéma    : - crée la table `reponse_decision` (une ligne par décision) et son index ;
--             - crée l'index partiel `idx_echanges_reponses_v2` sur `echanges_emails` (réponses seulement,
--               sans le contenu HTML : le repérage lit quelques centaines de Ko au lieu de dizaines de Mo
--               sur le partage réseau ; avec le Message-ID pour ne compter qu'une fois un mail enregistré
--               en double par deux collectes).
--             Version précédente du script (index `idx_echanges_reponses`, sans Message-ID) : rejouer ce
--             script suffit, il ajoute le nouvel index ; l'ancien, devenu inutile, est retiré par le retour
--             arrière ou par : DROP INDEX IF EXISTS idx_echanges_reponses;
--             Aucune table existante n'est modifiée ; aucune donnée existante n'est modifiée.
-- Données   : ajoute le paramètre global `reponses_date_depart` = date et heure d'exécution du script.
--             Seules les réponses reçues après cette date allument la pastille (l'historique ne remonte
--             pas d'un coup). Pour la changer :
--               UPDATE parametres_app SET valeur = '2026-12-01 00:00:00'
--               WHERE cle = 'reponses_date_depart' AND id_utilisateur IS NULL;
-- Idempotent: peut être rejoué sans risque (IF NOT EXISTS ; le paramètre n'est créé qu'une fois).
-- Retour    : 002_reponses_apres_traitement_rollback.sql
--
-- AVANT D'EXÉCUTER
--   1. Faire une sauvegarde du fichier de base de données (copie du .db) et fermer ES-PASS
--      sur tous les postes (la base est partagée : éviter toute écriture pendant le script).
--   2. Exécuter sur la base de production, une seule fois :
--        sqlite3 chemin\vers\ES_PASS.db ".read scripts/sql/002_reponses_apres_traitement.sql"
--      ou, avec DB Browser for SQLite : onglet « Exécuter le SQL », coller ce fichier,
--      exécuter, puis « Écrire les modifications ».
--   Durée : moins d'une seconde en local, quelques secondes sur le partage réseau (création de l'index).
--
-- SANS CE SCRIPT l'application continue de fonctionner : pas de pastille, la tuile
-- « Réponses reçues » affiche « – » (le repérage sans l'index serait trop lent sur le réseau).
-- =============================================================================

BEGIN TRANSACTION;

-- 1. Décisions prises sur les réponses reçues après traitement.
--    id_echange = dernier mail de réponse vu au moment de la décision : les réponses plus anciennes
--    (ou égales) sont considérées comme traitées, une réponse plus récente rallume la pastille.
CREATE TABLE IF NOT EXISTS reponse_decision (
    id_decision      INTEGER PRIMARY KEY AUTOINCREMENT,
    id_demande       INTEGER NOT NULL,
    id_echange       INTEGER NOT NULL,
    decision         TEXT    NOT NULL CHECK (decision IN ('IGNOREE', 'ROUVERTE', 'NOUVELLE_DEMANDE')),
    id_demande_creee INTEGER,                    -- demande créée (décision NOUVELLE_DEMANDE)
    id_utilisateur   INTEGER,                    -- auteur de la décision
    date_decision    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (id_demande) REFERENCES demandes (id_demande) ON DELETE CASCADE,
    FOREIGN KEY (id_echange) REFERENCES echanges_emails (id_echange) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_reponse_decision_demande
    ON reponse_decision (id_demande, id_echange);

-- 2. Index partiel couvrant : uniquement les réponses, uniquement les colonnes utiles (pas le HTML).
--    message_id : un même mail enregistré deux fois (collectes de deux utilisateurs) n'est compté qu'une fois.
--    type_message : redondant avec le WHERE, mais indispensable pour que SQLite 3.37 (celui de l'exécutable)
--    considère l'index comme couvrant ; sans lui il relit chaque ligne de mail, donc le HTML.
CREATE INDEX IF NOT EXISTS idx_echanges_reponses_v2
    ON echanges_emails (id_demande, id_echange, date_reception, expediteur, message_id, type_message)
    WHERE type_message = 'REPONSE';

-- 3. Date de départ : les réponses reçues avant ne sont pas signalées.
INSERT INTO parametres_app (cle, valeur, description, type_valeur)
SELECT 'reponses_date_depart', datetime('now', 'localtime'),
       'Réponses après traitement : seules les réponses reçues après cette date sont signalées', 'text'
WHERE NOT EXISTS (SELECT 1 FROM parametres_app WHERE cle = 'reponses_date_depart');

COMMIT;

-- =============================================================================
-- VÉRIFICATIONS (lecture seule, à lancer après le script)
-- =============================================================================
-- Objets créés :
--   SELECT type, name FROM sqlite_master
--   WHERE name IN ('reponse_decision', 'idx_reponse_decision_demande', 'idx_echanges_reponses_v2');
--
-- Date de départ :
--   SELECT valeur FROM parametres_app WHERE cle = 'reponses_date_depart';
--
-- L'index est bien utilisé (doit afficher « USING COVERING INDEX idx_echanges_reponses_v2 ») :
--   EXPLAIN QUERY PLAN
--   SELECT x.id_demande, MAX(x.id_echange) FROM echanges_emails x
--   WHERE x.type_message = 'REPONSE' GROUP BY x.id_demande;
--
-- Décisions prises :
--   SELECT * FROM reponse_decision ORDER BY id_decision DESC;
