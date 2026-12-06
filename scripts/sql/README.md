# Scripts de modification de la base de données

L'application **ne modifie jamais le schéma** de la base (aucun `CREATE`/`ALTER` dans le code) : les évolutions
de structure sont fournies ici, sous forme de scripts à exécuter **manuellement**, une fois, sur la base de
production.

| Script | Objet | Retour arrière |
|---|---|---|
| `001_utilisateur_responsable.sql` | Table `utilisateur_responsable` : liste des responsables ES-PASS, gérée depuis l'écran Utilisateurs | `001_utilisateur_responsable_rollback.sql` |
| `002_reponses_apres_traitement.sql` | Table `reponse_decision`, index partiel `idx_echanges_reponses_v2` et paramètre `reponses_date_depart` : pastille « ↩ Réponse reçue » sur les demandes Traitée/Fermée qui reçoivent un mail | `002_reponses_apres_traitement_rollback.sql` |
| `003_purge_doublons_mails.sql` | Purge des mails de réponse enregistrés en double par deux collectes (même demande et même Message-ID : le premier est gardé). Les mails supprimés sont copiés dans `echanges_emails_doublons_purges`. Rejouable | `003_purge_doublons_mails_rollback.sql` (remet les mails en place) |
| `004_purge_doublons_pieces_jointes.sql` | Purge des lignes de pièces jointes enregistrées en double à chaque relecture d'un mail (même demande, nom, taille et Content-ID : la plus ancienne est gardée). Les fichiers ne sont pas effacés. Lignes supprimées copiées dans `pieces_jointes_doublons_purges`. Rejouable | `004_purge_doublons_pieces_jointes_rollback.sql` (remet les lignes en place) |

## Procédure

1. **Sauvegarder** le fichier de base de données (copie du `.db`).
2. **Fermer ES-PASS** sur tous les postes (la base est partagée sur le réseau).
3. Exécuter le script : `sqlite3 chemin\vers\ES_PASS.db ".read scripts/sql/001_utilisateur_responsable.sql"`,
   ou le coller dans l'onglet « Exécuter le SQL » de DB Browser for SQLite, puis « Écrire les modifications ».
4. Lancer les requêtes de vérification en bas du script.
5. Relancer ES-PASS (Administrateur) : écran **Utilisateurs**, colonne et case « Responsable ES-PASS ».

Les scripts sont **rejouables** (`IF NOT EXISTS`, `INSERT OR IGNORE`).

## Compatibilité

L'application fonctionne avec ou sans les scripts 001 et 002.

**Script 002** : sans lui, pas de pastille « ↩ Réponse reçue » et la tuile « Réponses reçues » affiche « – ».
Après lui, seules les réponses reçues après la date d'exécution (paramètre `reponses_date_depart`) sont
signalées ; la requête de modification de cette date est en tête du script.

**Script 003** : purge de données, sans effet sur le fonctionnement. Il ne supprime que des mails `REPONSE`
identiques à un mail déjà enregistré pour la même demande (même Message-ID), après les avoir copiés dans
`echanges_emails_doublons_purges`. À rejouer de temps en temps tant que la collecte crée des doublons.

**Script 004** : purge de données, sans effet sur le fonctionnement : retire les lignes de pièces jointes en double
(les fichiers restent dans le dossier). À passer une fois ; la collecte corrigée (1.3.5) ne crée plus ces doublons.

**Script 001** : Tant que la table `utilisateur_responsable` n'existe pas,
les listes « Responsable » proposent tous les utilisateurs actifs (comportement d'avant) et la case
« Responsable ES-PASS » est grisée avec une infobulle.
