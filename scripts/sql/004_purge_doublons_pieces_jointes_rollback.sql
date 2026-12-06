-- =============================================================================
-- ES-PASS - Retour arrière du script 004 (purge des pièces jointes en double)
-- =============================================================================
-- Remet dans `pieces_jointes` les lignes supprimées par le script 004, avec leur identifiant d'origine, depuis
-- la table de sauvegarde `pieces_jointes_doublons_purges`, puis supprime cette table. Une ligne déjà présente
-- (même id_piece_jointe) n'est pas réinsérée. Aucun fichier n'est touché, aucune autre table n'est modifiée.
--
-- AVANT D'EXÉCUTER : sauvegarde du fichier .db et ES-PASS fermé sur tous les postes.
-- =============================================================================

BEGIN TRANSACTION;

CREATE TABLE IF NOT EXISTS pieces_jointes_doublons_purges (
    id_piece_jointe INTEGER PRIMARY KEY, id_demande INTEGER NOT NULL, nom_fichier TEXT, chemin_fichier TEXT,
    taille_fichier INTEGER, date_ajout TIMESTAMP, content_id TEXT, date_purge TEXT
);   -- table vide si le script 004 n'a jamais été passé : le retour ne fait alors rien

INSERT INTO pieces_jointes (id_piece_jointe, id_demande, nom_fichier, chemin_fichier, taille_fichier, date_ajout,
                            content_id)
SELECT p.id_piece_jointe, p.id_demande, p.nom_fichier, p.chemin_fichier, p.taille_fichier, p.date_ajout,
       p.content_id
FROM pieces_jointes_doublons_purges p
WHERE p.id_piece_jointe NOT IN (SELECT id_piece_jointe FROM pieces_jointes);

DROP TABLE pieces_jointes_doublons_purges;

COMMIT;
