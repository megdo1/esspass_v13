-- =============================================================================
-- ES-PASS - Script 004 : purge des pièces jointes enregistrées en double
-- =============================================================================
-- Objet     : avant la correction de la collecte (ES-PASS 1.3.5, commit 41e2822), chaque relecture d'un mail par la collecte (collecte suivante, ou même
--             mail dans la boîte d'un autre utilisateur) réenregistrait ses pièces jointes : une copie du fichier
--             (nom unique horodaté) et une ligne de plus dans `pieces_jointes`. Le détail d'une demande affiche
--             alors plusieurs fois la même pièce jointe.
-- Règle     : pour une même demande, un même nom de fichier, une même taille et un même Content-ID (vide pour
--             une pièce jointe classique), on GARDE la ligne la plus ancienne (plus petit id_piece_jointe) et on
--             supprime les suivantes.
-- Fichiers  : seules les LIGNES de la base sont supprimées. Les fichiers en double restent dans le dossier des
--             pièces jointes (ils ne sont simplement plus référencés) ; aucun fichier n'est effacé.
-- Sauvegarde: les lignes supprimées sont d'abord COPIÉES dans `pieces_jointes_doublons_purges` (avec la date de
--             purge) : le retour arrière les remet en place.
-- Rejouable : oui (purge les nouveaux doublons éventuels et les ajoute à la sauvegarde).
-- Retour    : 004_purge_doublons_pieces_jointes_rollback.sql
--
-- AVANT D'EXÉCUTER
--   1. Faire une sauvegarde du fichier de base de données (copie du .db) et fermer ES-PASS sur tous les postes.
--   2. Compter ce qui sera supprimé (requête « AVANT » en bas du fichier).
--   3. Exécuter : sqlite3 chemin\vers\ES_PASS.db ".read scripts/sql/004_purge_doublons_pieces_jointes.sql"
--      ou, avec DB Browser for SQLite : onglet « Exécuter le SQL », coller ce fichier, exécuter, puis
--      « Écrire les modifications ».
-- =============================================================================

BEGIN TRANSACTION;

-- 1. Table de sauvegarde : mêmes colonnes que pieces_jointes + date de purge.
CREATE TABLE IF NOT EXISTS pieces_jointes_doublons_purges (
    id_piece_jointe INTEGER PRIMARY KEY,
    id_demande      INTEGER NOT NULL,
    nom_fichier     TEXT,
    chemin_fichier  TEXT,
    taille_fichier  INTEGER,
    date_ajout      TIMESTAMP,
    content_id      TEXT,
    date_purge      TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 2. Copie des doublons à supprimer.
INSERT OR IGNORE INTO pieces_jointes_doublons_purges (
    id_piece_jointe, id_demande, nom_fichier, chemin_fichier, taille_fichier, date_ajout, content_id)
SELECT p.id_piece_jointe, p.id_demande, p.nom_fichier, p.chemin_fichier, p.taille_fichier, p.date_ajout,
       p.content_id
FROM pieces_jointes p
WHERE EXISTS (SELECT 1 FROM pieces_jointes q
              WHERE q.id_demande = p.id_demande
                AND q.nom_fichier = p.nom_fichier
                AND q.taille_fichier IS p.taille_fichier
                AND COALESCE(q.content_id, '') = COALESCE(p.content_id, '')
                AND q.id_piece_jointe < p.id_piece_jointe);

-- 3. Suppression : uniquement les lignes sauvegardées à l'étape 2 et encore présentes.
DELETE FROM pieces_jointes
WHERE id_piece_jointe IN (SELECT id_piece_jointe FROM pieces_jointes_doublons_purges);

COMMIT;

-- =============================================================================
-- REQUÊTES DE CONTRÔLE (lecture seule)
-- =============================================================================
-- AVANT (nombre de lignes qui seront supprimées, et de demandes concernées) :
--   SELECT COUNT(*) AS a_supprimer, COUNT(DISTINCT id_demande) AS demandes
--   FROM pieces_jointes p
--   WHERE EXISTS (SELECT 1 FROM pieces_jointes q WHERE q.id_demande = p.id_demande
--                 AND q.nom_fichier = p.nom_fichier AND q.taille_fichier IS p.taille_fichier
--                 AND COALESCE(q.content_id, '') = COALESCE(p.content_id, '')
--                 AND q.id_piece_jointe < p.id_piece_jointe);
--
-- APRÈS : la même requête doit renvoyer 0, et la sauvegarde contient les lignes supprimées :
--   SELECT COUNT(*), MIN(date_purge), MAX(date_purge) FROM pieces_jointes_doublons_purges;
-- =============================================================================
