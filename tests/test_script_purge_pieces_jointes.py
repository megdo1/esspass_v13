"""Script 004 : purge des lignes de pièces jointes enregistrées en double, sauvegarde et retour arrière.

Les scripts sont exécutés tels que livrés au client, sur une base de test.
"""

import sqlite3

import pytest

from conftest import SCRIPT_PURGE_PJ, SCRIPT_PURGE_PJ_RETOUR, _creer_schema, executer_script

COLONNES = "id_piece_jointe, id_demande, nom_fichier, chemin_fichier, taille_fichier, date_ajout, content_id"


@pytest.fixture
def base():
    conn = sqlite3.connect(":memory:")
    _creer_schema(conn, avec_table_responsables=False)
    yield conn
    conn.close()


def _pj(conn, id_demande, nom, taille=100, cid=None, chemin=None):
    cur = conn.execute("INSERT INTO pieces_jointes (id_demande, nom_fichier, chemin_fichier, taille_fichier, "
                       "content_id) VALUES (?, ?, ?, ?, ?)", (id_demande, nom, chemin or f"{id_demande}_x_{nom}",
                                                              taille, cid))
    conn.commit()
    return cur.lastrowid


def _ids(conn):
    return sorted(r[0] for r in conn.execute("SELECT id_piece_jointe FROM pieces_jointes"))


def test_garde_la_plus_ancienne_et_supprime_les_copies(base):
    a = _pj(base, 1, "rapport.pdf")
    _pj(base, 1, "rapport.pdf")                            # relecture 1
    _pj(base, 1, "rapport.pdf")                            # relecture 2
    i = _pj(base, 1, "image001.png", 20, "image001.png@01DD")
    _pj(base, 1, "image001.png", 20, "image001.png@01DD")
    executer_script(base, SCRIPT_PURGE_PJ)
    assert _ids(base) == [a, i]


@pytest.mark.parametrize("difference", ["demande", "nom", "taille", "content_id"])
def test_pieces_jointes_differentes_conservees(base, difference):
    a = _pj(base, 1, "f.png", 10, "c1")
    b = _pj(base, 2 if difference == "demande" else 1, "g.png" if difference == "nom" else "f.png",
            11 if difference == "taille" else 10, "c2" if difference == "content_id" else "c1")
    executer_script(base, SCRIPT_PURGE_PJ)
    assert _ids(base) == [a, b]


def test_image_integree_et_piece_jointe_de_meme_nom_conservees(base):
    a, b = _pj(base, 1, "image001.png", 10, None), _pj(base, 1, "image001.png", 10, "cid1")
    executer_script(base, SCRIPT_PURGE_PJ)
    assert _ids(base) == [a, b]


def test_taille_inconnue_comparee_comme_valeur(base):
    a = _pj(base, 1, "f.pdf", None)
    _pj(base, 1, "f.pdf", None)
    b = _pj(base, 1, "f.pdf", 5)
    executer_script(base, SCRIPT_PURGE_PJ)
    assert _ids(base) == [a, b]


def test_lignes_supprimees_sauvegardees_a_l_identique(base):
    _pj(base, 1, "rapport.pdf")
    copie = _pj(base, 1, "rapport.pdf", chemin="1_20260916_copie_rapport.pdf")
    avant = base.execute(f"SELECT {COLONNES} FROM pieces_jointes WHERE id_piece_jointe = ?", (copie,)).fetchall()
    executer_script(base, SCRIPT_PURGE_PJ)
    assert base.execute(f"SELECT {COLONNES} FROM pieces_jointes_doublons_purges").fetchall() == avant
    assert base.execute("SELECT date_purge FROM pieces_jointes_doublons_purges").fetchone()[0]


def test_rejouable(base):
    a = _pj(base, 1, "rapport.pdf")
    _pj(base, 1, "rapport.pdf")
    executer_script(base, SCRIPT_PURGE_PJ)
    executer_script(base, SCRIPT_PURGE_PJ)
    assert _ids(base) == [a]
    _pj(base, 1, "rapport.pdf")                            # nouveau doublon
    executer_script(base, SCRIPT_PURGE_PJ)
    assert _ids(base) == [a]
    assert base.execute("SELECT COUNT(*) FROM pieces_jointes_doublons_purges").fetchone()[0] == 2


def test_aucune_autre_table_modifiee(base):
    base.execute("INSERT INTO demandes (id_demande, id_etat) VALUES (1, 1)")
    base.execute("INSERT INTO echanges_emails (id_demande, conversation_id, identifiant_mail_unique, expediteur, "
                 "date_reception) VALUES (1, 'C', 'E', 'X', '2026-01-01')")
    base.commit()
    _pj(base, 1, "rapport.pdf"), _pj(base, 1, "rapport.pdf")
    tables = ("demandes", "echanges_emails", "utilisateurs", "parametres_app")
    avant = {t: base.execute(f"SELECT * FROM {t}").fetchall() for t in tables}
    structure = base.execute("PRAGMA table_info(pieces_jointes)").fetchall()
    executer_script(base, SCRIPT_PURGE_PJ)
    assert {t: base.execute(f"SELECT * FROM {t}").fetchall() for t in tables} == avant
    assert base.execute("PRAGMA table_info(pieces_jointes)").fetchall() == structure


def test_le_script_ne_supprime_que_des_lignes_de_pieces_jointes():
    with open(SCRIPT_PURGE_PJ, encoding="utf8") as f:
        code = " ".join(l for l in f.read().splitlines() if not l.strip().startswith("--")).upper()
    assert "DROP " not in code and "ALTER " not in code and "UPDATE " not in code
    assert code.count("DELETE FROM") == 1 and "DELETE FROM PIECES_JOINTES " in code


def test_retour_arriere_remet_les_lignes_a_l_identique(base):
    for nom in ("a.pdf", "a.pdf", "b.png", "b.png", "c.txt"):
        _pj(base, 1, nom)
    avant = base.execute(f"SELECT {COLONNES} FROM pieces_jointes ORDER BY 1").fetchall()
    executer_script(base, SCRIPT_PURGE_PJ)
    assert len(_ids(base)) == 3
    executer_script(base, SCRIPT_PURGE_PJ_RETOUR)
    assert base.execute(f"SELECT {COLONNES} FROM pieces_jointes ORDER BY 1").fetchall() == avant
    assert base.execute("SELECT COUNT(*) FROM sqlite_master WHERE name = 'pieces_jointes_doublons_purges'"
                        ).fetchone()[0] == 0


def test_retour_arriere_sans_purge_prealable_sans_effet(base):
    a, b = _pj(base, 1, "a.pdf"), _pj(base, 1, "a.pdf")
    executer_script(base, SCRIPT_PURGE_PJ_RETOUR)
    executer_script(base, SCRIPT_PURGE_PJ_RETOUR)
    assert _ids(base) == [a, b]
