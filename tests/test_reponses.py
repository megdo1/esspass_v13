"""Réponses reçues sur des demandes Traitée / Fermée : repérage, décisions, droits, absence du script 002."""

import sqlite3

import pytest
from conftest import SCRIPT_REPONSES, definir_role, executer_script

from app.data.errors import ConflitModificationError
from app.data.mixins.reponses_mixin import texte_depuis_html

DEPART = "2025-01-01 00:00:00"


@pytest.fixture
def rdm(dm, db_path):
    """DataManager avec le script 002, des états réels, l'équipe (Dupont Jean, id 1) et une date de départ ancienne."""
    conn = sqlite3.connect(db_path)
    executer_script(conn, SCRIPT_REPONSES)
    conn.close()
    for libelle in ("Traitée", "Fermée", "À étudier", "En cours de traitement", "Archivée"):
        dm.update_strict("INSERT INTO etats (libelle_etat) VALUES (?)", (libelle,))
    dm.update_strict("UPDATE parametres_app SET valeur = ? WHERE cle = 'reponses_date_depart'", (DEPART,))
    dm.update_strict("INSERT INTO sequence_counter (prefix, last_number) VALUES ('ESPASS', 0)")
    return dm


def _etat(dm, libelle):
    return dm.query_strict("SELECT id_etat FROM etats WHERE libelle_etat = ?", (libelle,))[0][0]


def _demande(dm, etat="Traitée", traite="2025-03-10", libelle="Lib", sujet="Sujet", **champs):
    dm.update_strict(
        "INSERT INTO demandes (conversation_id, libelle, sujet, demandeur, date_reception, id_etat, date_traitement, "
        "id_canal, id_domaine, id_categorie, id_nature, updated_at) "
        "VALUES ('C', ?, ?, 'demandeur@x.fr', '2025-03-01 09:00:00', ?, ?, ?, ?, ?, ?, '2025-03-10 10:00:00')",
        (libelle, sujet, _etat(dm, etat), traite, champs.get("id_canal", 1), champs.get("id_domaine", 2),
         champs.get("id_categorie", 1), champs.get("id_nature", 2)))
    return dm.query_strict("SELECT MAX(id_demande) FROM demandes")[0][0]


def _mail(dm, id_demande, date, expediteur="CLIENT Paul", type_message="REPONSE", contenu="<p>Toujours KO</p>"):
    dm.update_strict(
        "INSERT INTO echanges_emails (id_demande, conversation_id, identifiant_mail_unique, expediteur, "
        "date_reception, contenu, type_message, message_id) VALUES (?, 'C', 'ID', ?, ?, ?, ?, "
        "(SELECT '<' || (COALESCE(MAX(id_echange), 0) + 1) || '@test>' FROM echanges_emails))",   # Message-ID unique
        (id_demande, expediteur, date, contenu, type_message))
    return dm.query_strict("SELECT MAX(id_echange) FROM echanges_emails")[0][0]


def _signalees(dm):
    return set(dm.get_reponses_apres_traitement())


# --------------------------------------------------------------------- repérage
def test_reponse_le_lendemain_du_traitement_est_signalee(rdm):
    d = _demande(rdm)
    id_mail = _mail(rdm, d, "2025-03-11 08:00:00")
    r = rdm.get_reponses_apres_traitement()
    assert r == {d: {'nb': 1, 'id_echange': id_mail, 'date_reception': "2025-03-11 08:00:00",
                     'expediteur': "CLIENT Paul"}}


def test_reponse_le_jour_meme_ou_avant_n_est_pas_signalee(rdm):
    d = _demande(rdm)
    _mail(rdm, d, "2025-03-10 18:00:00")         # même jour : date_traitement n'a pas d'heure
    _mail(rdm, d, "2025-03-05 08:00:00")
    assert _signalees(rdm) == set()


def test_seules_les_demandes_traitees_ou_fermees_comptent(rdm):
    traitee, fermee = _demande(rdm, "Traitée"), _demande(rdm, "Fermée")
    en_cours, archivee = _demande(rdm, "En cours de traitement"), _demande(rdm, "Archivée")
    for d in (traitee, fermee, en_cours, archivee):
        _mail(rdm, d, "2025-03-12 08:00:00")
    assert _signalees(rdm) == {traitee, fermee}


def test_mail_de_type_demande_ignore(rdm):
    d = _demande(rdm)
    _mail(rdm, d, "2025-03-12 08:00:00", type_message="DEMANDE")
    assert _signalees(rdm) == set()


def test_sans_date_de_traitement_pas_de_pastille(rdm):
    for traite in (None, ""):
        _mail(rdm, _demande(rdm, traite=traite), "2025-03-12 08:00:00")
    assert _signalees(rdm) == set()


def test_date_de_traitement_avec_heure(rdm):
    d = _demande(rdm, traite="2025-03-10 15:30:00")
    _mail(rdm, d, "2025-03-10 16:00:00")
    assert _signalees(rdm) == set()
    _mail(rdm, d, "2025-03-11 07:00:00")
    assert _signalees(rdm) == {d}


@pytest.mark.parametrize("expediteur", ["DUPONT Jean", "dupont jean", "Jean Dupont", " DUPONT Jean ", "J@X.FR"])
def test_mails_de_l_equipe_exclus(rdm, expediteur):
    d = _demande(rdm)
    _mail(rdm, d, "2025-03-12 08:00:00", expediteur=expediteur)
    assert _signalees(rdm) == set()


def test_date_de_depart(rdm):
    d = _demande(rdm)
    _mail(rdm, d, "2025-03-12 08:00:00")
    rdm.update_strict("UPDATE parametres_app SET valeur = '2025-03-12 09:00:00' WHERE cle = 'reponses_date_depart'")
    assert _signalees(rdm) == set()
    _mail(rdm, d, "2025-03-12 10:00:00")
    assert rdm.get_reponses_apres_traitement()[d]['nb'] == 1


def test_date_de_depart_propre_a_un_utilisateur_ignoree(rdm):
    """Seul le paramètre global (id_utilisateur NULL) compte."""
    d = _demande(rdm)
    _mail(rdm, d, "2025-03-12 08:00:00")
    # Schéma de production : `cle` n'y est pas unique (une ligne par utilisateur possible)
    rdm.update_strict("CREATE TABLE p2 (id INTEGER PRIMARY KEY AUTOINCREMENT, cle TEXT, valeur TEXT, description TEXT, "
                      "type_valeur TEXT, id_utilisateur INTEGER)")
    rdm.update_strict("INSERT INTO p2 (cle, valeur, description, type_valeur, id_utilisateur) "
                      "SELECT cle, valeur, description, type_valeur, id_utilisateur FROM parametres_app")
    rdm.update_strict("DROP TABLE parametres_app")
    rdm.update_strict("ALTER TABLE p2 RENAME TO parametres_app")
    rdm.update_strict("INSERT INTO parametres_app (cle, valeur, id_utilisateur) "
                      "VALUES ('reponses_date_depart', '2099-01-01', 1)")
    assert _signalees(rdm) == {d}


def test_derniere_reponse_et_nombre(rdm):
    d = _demande(rdm)
    _mail(rdm, d, "2025-03-12 08:00:00", expediteur="A")
    dernier = _mail(rdm, d, "2025-03-13 08:00:00", expediteur="B")
    r = rdm.get_reponses_apres_traitement()[d]
    assert (r['nb'], r['id_echange'], r['expediteur']) == (2, dernier, "B")
    detail = rdm.get_reponses_demande(d)
    assert [m['expediteur'] for m in detail] == ["A", "B"] and detail[0]['contenu'] == "<p>Toujours KO</p>"


def test_doublon_meme_message_id_compte_une_fois(rdm):
    """Même mail enregistré par deux collectes (EntryID différents, même Message-ID) : une seule réponse."""
    d = _demande(rdm)
    premier = _mail(rdm, d, "2025-03-12 08:00:00", expediteur="A")
    rdm.update_strict("UPDATE echanges_emails SET message_id = '<m1@x>' WHERE id_echange = ?", (premier,))
    doublon = _mail(rdm, d, "2025-03-12 08:00:01", expediteur="A")
    rdm.update_strict("UPDATE echanges_emails SET message_id = '<m1@x>' WHERE id_echange = ?", (doublon,))
    autre = _mail(rdm, d, "2025-03-13 08:00:00", expediteur="B")
    rdm.update_strict("UPDATE echanges_emails SET message_id = '<m2@x>' WHERE id_echange = ?", (autre,))
    r = rdm.get_reponses_apres_traitement()[d]
    assert (r['nb'], r['id_echange']) == (2, autre)
    assert [m['id_echange'] for m in rdm.get_reponses_demande(d)] == [premier, autre]


def test_doublon_d_un_mail_deja_decide_ne_rallume_pas(rdm):
    d = _demande(rdm)
    m1 = _mail(rdm, d, "2025-03-12 08:00:00")
    rdm.update_strict("UPDATE echanges_emails SET message_id = '<m1@x>' WHERE id_echange = ?", (m1,))
    assert rdm.ignorer_reponse(d, m1)
    m2 = _mail(rdm, d, "2025-03-12 08:00:00")                    # 2e collecte du même mail, plus tard
    rdm.update_strict("UPDATE echanges_emails SET message_id = '<m1@x>' WHERE id_echange = ?", (m2,))
    assert _signalees(rdm) == set()


def test_sans_message_id_pas_de_dedoublonnage(rdm):
    d = _demande(rdm)
    for date in ("2025-03-12 08:00:00", "2025-03-13 08:00:00"):
        m = _mail(rdm, d, date)
        rdm.update_strict("UPDATE echanges_emails SET message_id = NULL WHERE id_echange = ?", (m,))
    m = _mail(rdm, d, "2025-03-14 08:00:00")
    rdm.update_strict("UPDATE echanges_emails SET message_id = '' WHERE id_echange = ?", (m,))
    m = _mail(rdm, d, "2025-03-15 08:00:00")
    rdm.update_strict("UPDATE echanges_emails SET message_id = '' WHERE id_echange = ?", (m,))
    assert rdm.get_reponses_apres_traitement()[d]['nb'] == 4


# --------------------------------------------------------------------- décisions
def test_ignorer_eteint_la_pastille_puis_une_nouvelle_reponse_la_rallume(rdm):
    d = _demande(rdm)
    m1 = _mail(rdm, d, "2025-03-12 08:00:00")
    assert rdm.ignorer_reponse(d, m1)
    assert _signalees(rdm) == set()
    _mail(rdm, d, "2025-03-20 08:00:00")
    assert rdm.get_reponses_apres_traitement()[d]['nb'] == 1
    decisions = rdm.get_decisions_reponses(d)
    assert decisions[0]['decision'] == "IGNOREE" and decisions[0]['auteur'] == "Jean Dupont"


def test_ignorer_le_dernier_mail_couvre_les_precedents(rdm):
    d = _demande(rdm)
    _mail(rdm, d, "2025-03-12 08:00:00")
    m2 = _mail(rdm, d, "2025-03-13 08:00:00")
    assert rdm.ignorer_reponse(d, m2)
    assert _signalees(rdm) == set()


def test_ignorer_refuse_un_mail_d_une_autre_demande(rdm):
    d1, d2 = _demande(rdm), _demande(rdm)
    m = _mail(rdm, d2, "2025-03-12 08:00:00")
    assert not rdm.ignorer_reponse(d1, m)
    assert "introuvable" in rdm.last_error


def test_rouvrir_repasse_a_etudier_et_eteint_la_pastille(rdm):
    d = _demande(rdm)
    m = _mail(rdm, d, "2025-03-12 08:00:00")
    version = rdm.get_demande_by_id(d)['updated_at']
    assert rdm.rouvrir_demande_suite_reponse(d, m, version)
    demande = rdm.get_demande_by_id(d)
    assert demande['libelle_etat'] == "À étudier"
    assert demande['date_traitement'] == "2025-03-10"            # conservée
    assert _signalees(rdm) == set()
    assert rdm.get_decisions_reponses(d)[0]['decision'] == "ROUVERTE"


def test_rouvrir_conflit_si_la_demande_a_change(rdm):
    d = _demande(rdm)
    m = _mail(rdm, d, "2025-03-12 08:00:00")
    with pytest.raises(ConflitModificationError):
        rdm.rouvrir_demande_suite_reponse(d, m, "2000-01-01 00:00:00")
    assert rdm.get_demande_by_id(d)['libelle_etat'] == "Traitée"
    assert rdm.get_decisions_reponses(d) == []                    # rien écrit
    assert _signalees(rdm) == {d}


def test_creer_une_demande_depuis_la_reponse(rdm):
    d = _demande(rdm, libelle="Pont 12", sujet="Accès SAR", id_canal=2, id_domaine=1)
    m = _mail(rdm, d, "2025-03-12 08:00:00", contenu="<p>Toujours&nbsp;KO</p><p>Merci</p>")
    nouvelle = rdm.creer_demande_suite_reponse(d, m)
    assert nouvelle and nouvelle != d
    n = rdm.get_demande_by_id(nouvelle)
    assert n['libelle_etat'] == "À étudier"
    assert n['libelle'] == f"Suite #{d} - Pont 12" and n['sujet'] == f"Suite #{d} : Accès SAR"
    assert n['demandeur'] == "CLIENT Paul" and n['date_reception'] == "2025-03-12 08:00:00"
    assert (n['id_canal'], n['id_domaine']) == (2, 1)
    assert n['resume'] == "Toujours KO\nMerci"
    assert f"#{d}" in n['commentaire']
    assert n['conversation_id'].startswith("ESPASS")
    copie = rdm.get_echanges_by_demande(nouvelle)
    assert len(copie) == 1 and copie[0][4] == "DEMANDE" and copie[0][3] == "<p>Toujours&nbsp;KO</p><p>Merci</p>"
    # La copie n'a pas d'identifiant de messagerie : la collecte rattache toujours le fil à l'ancienne demande
    assert rdm.query_strict("SELECT message_id FROM echanges_emails WHERE id_demande = ?", (nouvelle,)) == [(None,)]
    assert rdm.get_demande_by_id(d)['libelle_etat'] == "Traitée"   # l'ancienne ne change pas
    assert _signalees(rdm) == set()
    dec = rdm.get_decisions_reponses(d)[0]
    assert dec['decision'] == "NOUVELLE_DEMANDE" and dec['id_demande_creee'] == nouvelle


# --------------------------------------------------------------------- droits
def test_consultant_voit_mais_ne_peut_pas_decider(rdm):
    d = _demande(rdm)
    m = _mail(rdm, d, "2025-03-12 08:00:00")
    definir_role(rdm, "Consultant")
    assert _signalees(rdm) == {d}                                 # lecture : tout le monde
    assert not rdm.ignorer_reponse(d, m)
    assert "Droits insuffisants" in rdm.last_error
    assert not rdm.rouvrir_demande_suite_reponse(d, m, rdm.get_demande_by_id(d)['updated_at'])
    assert rdm.creer_demande_suite_reponse(d, m) is None
    assert rdm.query_strict("SELECT COUNT(*) FROM reponse_decision") == [(0,)]
    assert rdm.get_demande_by_id(d)['libelle_etat'] == "Traitée"


def test_membre_mco_peut_decider(rdm):
    d = _demande(rdm)
    m = _mail(rdm, d, "2025-03-12 08:00:00")
    definir_role(rdm, "Membre MCO")
    assert rdm.creer_demande_suite_reponse(d, m)


# --------------------------------------------------------------------- sans le script 002
def test_sans_script_fonction_desactivee_sans_erreur(dm):
    for libelle in ("Traitée", "À étudier"):
        dm.update_strict("INSERT INTO etats (libelle_etat) VALUES (?)", (libelle,))
    d = _demande(dm)
    m = _mail(dm, d, "2025-03-12 08:00:00")
    erreurs = dm.error_count
    assert dm.reponses_disponibles() is False
    assert dm.get_reponses_apres_traitement() is None
    assert dm.get_reponses_demande(d) == []
    assert dm.error_count == erreurs                              # aucune erreur SQL journalisée
    assert not dm.ignorer_reponse(d, m)
    assert "002_reponses_apres_traitement.sql" in dm.last_error


def test_index_partiel_utilise(rdm):
    """La requête réelle ne lit jamais la table des mails (HTML) : seulement l'index partiel couvrant."""
    from app.data.mixins.reponses_mixin import _SQL_REPONSES_A_TRAITER
    rdm.update_strict("CREATE INDEX idx_echanges_message_id ON echanges_emails(message_id)")   # comme en production
    for i in range(30):
        _mail(rdm, _demande(rdm), "2025-03-12 08:00:00")
    rdm.update_strict("ANALYZE")
    plan = [ligne[-1] for ligne in rdm.query_strict(
        "EXPLAIN QUERY PLAN SELECT x.id_demande, COUNT(*), MAX(x.id_echange), x.date_reception, x.expediteur"
        + _SQL_REPONSES_A_TRAITER + " GROUP BY x.id_demande")]
    acces_mails = [l for l in plan if l.split(" ")[1:2] in (["x"], ["y"])]
    assert len(acces_mails) == 2, plan
    assert all("COVERING INDEX idx_echanges_reponses_v2" in l for l in acces_mails), plan


# --------------------------------------------------------------------- texte du mail
def test_texte_depuis_html():
    assert texte_depuis_html("<html><head><style>p{}</style></head><body><p>A&amp;B</p><br>C</body></html>") == "A&B\n\nC"
    assert texte_depuis_html(None) == ""
    assert texte_depuis_html("x" * 10, longueur_max=5) == "xxxx…"
