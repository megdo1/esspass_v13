"""Script 003 : purge des mails de réponse enregistrés en double, sauvegarde et retour arrière.

Les scripts sont exécutés tels que livrés au client, sur une base de test.
"""

import sqlite3

import pytest

from conftest import SCRIPT_PURGE_DOUBLONS, SCRIPT_PURGE_DOUBLONS_RETOUR, _creer_schema, executer_script

COLONNES = ("id_echange, id_demande, conversation_id, identifiant_mail_unique, expediteur, date_reception, contenu, "
            "type_message, est_derniere_reponse, created_at, message_id, in_reply_to, email_references")


@pytest.fixture
def base():
    conn = sqlite3.connect(":memory:")
    _creer_schema(conn, avec_table_responsables=False)
    yield conn
    conn.close()


def _mail(conn, id_demande, message_id, type_message="REPONSE", contenu="<p>x</p>", entry="E"):
    cur = conn.execute(
        "INSERT INTO echanges_emails (id_demande, conversation_id, identifiant_mail_unique, expediteur, "
        "date_reception, contenu, type_message, message_id, in_reply_to, email_references) "
        "VALUES (?, 'C', ?, 'Exp', '2026-09-16 11:04:52', ?, ?, ?, '<prec@x>', '<ref@x>')",
        (id_demande, entry, contenu, type_message, message_id))
    conn.commit()
    return cur.lastrowid


def _ids(conn):
    return sorted(r[0] for r in conn.execute("SELECT id_echange FROM echanges_emails"))


def _jeu_4226(conn):
    """Reprend le cas réel de la demande 4226 : mail d'origine recopié en réponse, 2 réponses collectées 2 fois."""
    ids = {}
    ids['demande'] = _mail(conn, 1, "<orig@x>", "DEMANDE", entry="A1")
    ids['copie_demande'] = _mail(conn, 1, "<orig@x>", "REPONSE", entry="B1")      # à purger
    ids['gall'] = _mail(conn, 1, "<gall@x>", entry="B2")
    ids['lacombe'] = _mail(conn, 1, "<lacombe@x>", entry="B3")
    ids['gall_bis'] = _mail(conn, 1, "<gall@x>", entry="C2")                     # à purger
    ids['lacombe_bis'] = _mail(conn, 1, "<lacombe@x>", entry="C3")               # à purger
    return ids


# --------------------------------------------------------------------- purge
def test_purge_garde_le_premier_et_supprime_les_doublons(base):
    ids = _jeu_4226(base)
    executer_script(base, SCRIPT_PURGE_DOUBLONS)
    assert _ids(base) == sorted([ids['demande'], ids['gall'], ids['lacombe']])


def test_meme_message_id_sur_deux_demandes_differentes_conserve(base):
    a, b = _mail(base, 1, "<m@x>"), _mail(base, 2, "<m@x>")
    executer_script(base, SCRIPT_PURGE_DOUBLONS)
    assert _ids(base) == [a, b]


@pytest.mark.parametrize("message_id", [None, ""])
def test_sans_message_id_jamais_supprime(base, message_id):
    a, b = _mail(base, 1, message_id), _mail(base, 1, message_id)
    executer_script(base, SCRIPT_PURGE_DOUBLONS)
    assert _ids(base) == [a, b]


def test_un_mail_demande_n_est_jamais_supprime(base):
    a = _mail(base, 1, "<m@x>", "REPONSE")
    b = _mail(base, 1, "<m@x>", "DEMANDE")        # doublon mais de type DEMANDE : conservé
    executer_script(base, SCRIPT_PURGE_DOUBLONS)
    assert _ids(base) == [a, b]


def test_les_mails_supprimes_sont_sauvegardes_a_l_identique(base):
    ids = _jeu_4226(base)
    purges = sorted([ids['copie_demande'], ids['gall_bis'], ids['lacombe_bis']])
    avant = base.execute(f"SELECT {COLONNES} FROM echanges_emails WHERE id_echange IN (?, ?, ?) ORDER BY 1",
                         purges).fetchall()
    executer_script(base, SCRIPT_PURGE_DOUBLONS)
    sauvegarde = base.execute(f"SELECT {COLONNES} FROM echanges_emails_doublons_purges ORDER BY 1").fetchall()
    assert sauvegarde == avant
    assert all(d[0] for d in base.execute("SELECT date_purge FROM echanges_emails_doublons_purges"))


def test_rejouable_et_purge_les_nouveaux_doublons(base):
    ids = _jeu_4226(base)
    executer_script(base, SCRIPT_PURGE_DOUBLONS)
    restants = _ids(base)
    executer_script(base, SCRIPT_PURGE_DOUBLONS)                  # 2e passage : rien de plus
    assert _ids(base) == restants
    nouveau = _mail(base, 1, "<gall@x>", entry="D2")              # nouvelle collecte en double
    executer_script(base, SCRIPT_PURGE_DOUBLONS)
    assert nouveau not in _ids(base) and _ids(base) == restants
    assert base.execute("SELECT COUNT(*) FROM echanges_emails_doublons_purges").fetchone()[0] == 4
    assert ids['gall'] in _ids(base)


def test_aucune_autre_table_modifiee(base):
    base.execute("INSERT INTO demandes (id_demande, id_etat) VALUES (1, 1)")
    base.execute("INSERT INTO pieces_jointes (id_piece_jointe, id_demande, nom_fichier, chemin_fichier) "
                 "VALUES (1, 1, 'a.pdf', '1_a.pdf')")
    base.commit()
    _jeu_4226(base)
    tables = ("demandes", "pieces_jointes", "utilisateurs", "parametres_app")
    avant = {t: base.execute(f"SELECT * FROM {t}").fetchall() for t in tables}
    structure = base.execute("PRAGMA table_info(echanges_emails)").fetchall()
    executer_script(base, SCRIPT_PURGE_DOUBLONS)
    assert {t: base.execute(f"SELECT * FROM {t}").fetchall() for t in tables} == avant
    assert base.execute("PRAGMA table_info(echanges_emails)").fetchall() == structure


def test_le_script_ne_supprime_que_des_mails():
    with open(SCRIPT_PURGE_DOUBLONS, encoding="utf8") as f:
        code = " ".join(l for l in f.read().splitlines() if not l.strip().startswith("--")).upper()
    assert "DROP " not in code and "ALTER " not in code and "UPDATE " not in code
    assert code.count("DELETE FROM") == 1 and "DELETE FROM ECHANGES_EMAILS " in code


# --------------------------------------------------------------------- retour arrière
def test_retour_arriere_remet_les_mails_a_l_identique(base):
    _jeu_4226(base)
    avant = base.execute(f"SELECT {COLONNES} FROM echanges_emails ORDER BY 1").fetchall()
    executer_script(base, SCRIPT_PURGE_DOUBLONS)
    executer_script(base, SCRIPT_PURGE_DOUBLONS_RETOUR)
    assert base.execute(f"SELECT {COLONNES} FROM echanges_emails ORDER BY 1").fetchall() == avant
    assert base.execute("SELECT COUNT(*) FROM sqlite_master WHERE name = 'echanges_emails_doublons_purges'"
                        ).fetchone()[0] == 0


def test_retour_arriere_sans_purge_prealable_sans_effet(base):
    _jeu_4226(base)
    avant = _ids(base)
    executer_script(base, SCRIPT_PURGE_DOUBLONS_RETOUR)
    executer_script(base, SCRIPT_PURGE_DOUBLONS_RETOUR)
    assert _ids(base) == avant


def test_retour_arriere_ne_duplique_pas_un_mail_present(base):
    ids = _jeu_4226(base)
    executer_script(base, SCRIPT_PURGE_DOUBLONS)
    # un mail purgé a été réinséré entre-temps (même id) : le retour ne doit pas échouer ni le dupliquer
    base.execute(f"INSERT INTO echanges_emails ({COLONNES}) SELECT {COLONNES} FROM echanges_emails_doublons_purges "
                 "WHERE id_echange = ?", (ids['gall_bis'],))
    base.commit()
    executer_script(base, SCRIPT_PURGE_DOUBLONS_RETOUR)
    assert len(_ids(base)) == 6 == len(set(_ids(base)))
