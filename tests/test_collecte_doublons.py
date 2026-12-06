"""Collecte : un même mail collecté depuis deux boîtes (EntryID différents, même Message-ID) n'est enregistré
qu'une fois. Aucun autre comportement de la collecte ne doit changer (rattachement, création, pièces jointes).
"""

from datetime import datetime

import pytest

PROP_MSGID = "http://schemas.microsoft.com/mapi/proptag/0x1035001F"
PROP_INREPLYTO = "http://schemas.microsoft.com/mapi/proptag/0x1042001F"
PROP_REFS = "http://schemas.microsoft.com/mapi/proptag/0x1039001F"


def _mail_en_base(dm, id_demande, entry, message_id, type_message="REPONSE"):
    dm.update_strict("INSERT INTO echanges_emails (id_demande, conversation_id, identifiant_mail_unique, expediteur, "
                     "date_reception, contenu, type_message, message_id) VALUES (?, 'C', ?, 'X', '2026-09-16', "
                     "'<p>x</p>', ?, ?)", (id_demande, entry, type_message, message_id))


# --------------------------------------------------------------------- existe_email_dans_demande
def test_meme_entryid_connu_comme_avant(dm):
    _mail_en_base(dm, 1, "ENTRY-A", "<m1@x>")
    assert dm.existe_email_dans_demande(1, "ENTRY-A") is True
    assert dm.existe_email_dans_demande(1, "ENTRY-A", "<autre@x>") is True


def test_meme_message_id_autre_boite_connu(dm):
    _mail_en_base(dm, 1, "ENTRY-A", "<m1@x>")
    assert dm.existe_email_dans_demande(1, "ENTRY-B", "<m1@x>") is True
    assert dm.existe_email_dans_demande(1, "ENTRY-B", " <m1@x> ") is True        # espaces ignorés


def test_nouveau_mail_inconnu(dm):
    _mail_en_base(dm, 1, "ENTRY-A", "<m1@x>")
    assert dm.existe_email_dans_demande(1, "ENTRY-B", "<m2@x>") is False


def test_message_id_d_une_autre_demande_ne_bloque_pas(dm):
    _mail_en_base(dm, 2, "ENTRY-A", "<m1@x>")
    assert dm.existe_email_dans_demande(1, "ENTRY-B", "<m1@x>") is False


@pytest.mark.parametrize("message_id", [None, "", "   "])
def test_sans_message_id_seul_l_entryid_compte(dm, message_id):
    _mail_en_base(dm, 1, "ENTRY-A", "")                      # mail en base sans Message-ID
    assert dm.existe_email_dans_demande(1, "ENTRY-B", message_id) is False
    assert dm.existe_email_dans_demande(1, "ENTRY-A", message_id) is True


def test_appel_sans_message_id_comportement_inchange(dm):
    """Signature d'avant (2 arguments) : même résultat qu'avant."""
    _mail_en_base(dm, 1, "ENTRY-A", "<m1@x>")
    assert dm.existe_email_dans_demande(1, "ENTRY-B") is False
    assert dm.existe_email_dans_demande(1, "ENTRY-A") is True


def test_requete_par_index_sans_lire_le_html(dm):
    dm.update_strict("CREATE INDEX idx_echanges_emails_demande ON echanges_emails(id_demande)")
    dm.update_strict("CREATE INDEX idx_echanges_message_id ON echanges_emails(message_id)")
    for i in range(50):
        _mail_en_base(dm, i % 5, f"E{i}", f"<m{i}@x>")
    dm.update_strict("ANALYZE")
    plan = [l[-1] for l in dm.query_strict(
        "EXPLAIN QUERY PLAN SELECT 1 WHERE EXISTS (SELECT 1 FROM echanges_emails WHERE id_demande = ? AND "
        "identifiant_mail_unique = ?) OR (? <> '' AND EXISTS (SELECT 1 FROM echanges_emails WHERE message_id = ? "
        "AND id_demande = ?))", (1, "E1", "<m1@x>", "<m1@x>", 1))]
    assert not any(l.startswith("SCAN echanges_emails") for l in plan), plan          # aucun parcours complet
    assert any("idx_echanges_message_id (message_id=?)" in l for l in plan), plan


# --------------------------------------------------------------------- traiter_email (faux mails Outlook)
class _Proprietes:
    def __init__(self, entetes):
        self.entetes = entetes

    def GetProperty(self, schema):
        if schema not in self.entetes or self.entetes[schema] is None:
            raise Exception("propriété absente")
        return self.entetes[schema]


class _PiecesJointes:
    Count = 0


class FauxMail:
    def __init__(self, entry, message_id, conversation="CONV-A", sujet="RE: Problème PIGC", in_reply_to=None,
                 corps="<p>Toujours KO</p>", expediteur="CLIENT Paul"):
        self.ConversationID = conversation
        self.EntryID = entry
        self.Subject = sujet
        self.HTMLBody = corps
        self.Body = "Toujours KO"
        self.SenderName = expediteur
        self.To = "pigc@x.fr"
        self.ReceivedTime = datetime(2026, 9, 16, 11, 4, 52)
        self.PropertyAccessor = _Proprietes({PROP_MSGID: message_id, PROP_INREPLYTO: in_reply_to, PROP_REFS: None})
        self.Attachments = _PiecesJointes()


@pytest.fixture
def collecte(dm):
    pytest.importorskip("win32com")
    import app.logic.logic_extract_mails_unread as collecte
    dm.update_strict("INSERT INTO demandes (id_demande, conversation_id, libelle, sujet, demandeur, date_reception, "
                     "id_etat, updated_at) VALUES (1, 'CONV-A', 'L', 'Problème PIGC', 'd', '2026-09-11', 1, "
                     "'2026-09-14 10:00:00')")
    _mail_en_base(dm, 1, "ENTRY-ORIGINE", "<origine@x>", "DEMANDE")
    return collecte


def _mails(dm):
    return dm.query_strict("SELECT identifiant_mail_unique, message_id, type_message FROM echanges_emails "
                           "WHERE id_demande = 1 ORDER BY id_echange")


def _traiter(collecte, dm, msg, tmp_path):
    return collecte.traiter_email(msg, dm, id_collecte=1, id_canal=1, id_etat=1, pj_path=str(tmp_path))


def test_meme_mail_deux_boites_un_seul_enregistrement(collecte, dm, tmp_path):
    s1 = _traiter(collecte, dm, FauxMail("BOITE1-ENTRY", "<rep1@x>"), tmp_path)
    s2 = _traiter(collecte, dm, FauxMail("BOITE2-ENTRY", "<rep1@x>"), tmp_path)
    assert s1['reponse'] is True and s2['reponse'] is False
    assert [m[0] for m in _mails(dm)] == ["ENTRY-ORIGINE", "BOITE1-ENTRY"]


def test_le_doublon_ne_modifie_pas_la_demande(collecte, dm, tmp_path):
    _traiter(collecte, dm, FauxMail("BOITE1-ENTRY", "<rep1@x>"), tmp_path)
    version = dm.get_demande_by_id(1)['updated_at']
    _traiter(collecte, dm, FauxMail("BOITE2-ENTRY", "<rep1@x>"), tmp_path)
    assert dm.get_demande_by_id(1)['updated_at'] == version     # plus de faux conflit « demande modifiée »


def test_mail_d_origine_recollecte_par_une_autre_boite_ignore(collecte, dm, tmp_path):
    s = _traiter(collecte, dm, FauxMail("BOITE2-ORIGINE", "<origine@x>"), tmp_path)
    assert s['reponse'] is False and len(_mails(dm)) == 1


def test_vraie_nouvelle_reponse_toujours_enregistree(collecte, dm, tmp_path):
    _traiter(collecte, dm, FauxMail("BOITE1-ENTRY", "<rep1@x>"), tmp_path)
    s = _traiter(collecte, dm, FauxMail("BOITE1-ENTRY2", "<rep2@x>"), tmp_path)
    assert s['reponse'] is True and len(_mails(dm)) == 3


def test_meme_boite_meme_entryid_ignore_comme_avant(collecte, dm, tmp_path):
    _traiter(collecte, dm, FauxMail("BOITE1-ENTRY", "<rep1@x>"), tmp_path)
    s = _traiter(collecte, dm, FauxMail("BOITE1-ENTRY", "<rep1@x>"), tmp_path)
    assert s['reponse'] is False and len(_mails(dm)) == 2


def test_sans_message_id_comportement_d_avant(collecte, dm, tmp_path):
    """Sans Message-ID : deux EntryID différents => deux enregistrements, exactement comme avant la correction."""
    _traiter(collecte, dm, FauxMail("BOITE1-ENTRY", None), tmp_path)
    s = _traiter(collecte, dm, FauxMail("BOITE2-ENTRY", None), tmp_path)
    assert s['reponse'] is True and len(_mails(dm)) == 3


def test_creation_d_une_nouvelle_demande_inchangee(collecte, dm, tmp_path):
    avant = dm.query_strict("SELECT COUNT(*) FROM demandes")[0][0]
    s = _traiter(collecte, dm, FauxMail("BOITE1-NEW", "<nouveau@x>", conversation="CONV-NOUVELLE",
                                        sujet="Nouvelle question", expediteur="AUTRE Personne"), tmp_path)
    assert s['nouvelle_demande'] is True
    assert dm.query_strict("SELECT COUNT(*) FROM demandes")[0][0] == avant + 1


# --------------------------------------------------------------------- rattachement : recherche par Message-ID
def _demande(dm, id_demande, conversation, thread_key=None, recu="2026-09-08 07:04:23"):
    dm.update_strict("INSERT INTO demandes (id_demande, conversation_id, thread_key, libelle, sujet, demandeur, "
                     "date_reception, id_etat) VALUES (?, ?, ?, 'L', 'S', 'd', ?, 1)",
                     (id_demande, conversation, thread_key, recu))


def _meta(collecte, msg):
    return collecte.extraire_metadata_email(msg)


def test_rattachement_par_son_propre_message_id_en_priorite(collecte, dm):
    _demande(dm, 2, "CONV-2")
    _mail_en_base(dm, 2, "BOITE1-X", "<deja@x>")
    # ses références pointent vers la demande 1, mais le mail lui-même est déjà enregistré dans la 2
    msg = FauxMail("BOITE2-X", "<deja@x>", conversation="CONV-AUTRE", in_reply_to="<origine@x>")
    assert collecte.rechercher_demande_existante(dm, _meta(collecte, msg)) == 2


def test_message_id_inconnu_les_3_anciennes_methodes_inchangees(collecte, dm):
    # 1. références
    msg = FauxMail("E1", "<neuf1@x>", conversation="CONV-INCONNUE", in_reply_to="<origine@x>")
    assert collecte.rechercher_demande_existante(dm, _meta(collecte, msg)) == 1
    # 2. conversation Outlook
    msg = FauxMail("E2", "<neuf2@x>", conversation="CONV-A")
    assert collecte.rechercher_demande_existante(dm, _meta(collecte, msg)) == 1
    # 3. clé de fil (demande récente)
    cle = collecte.generate_thread_key("Sujet fil", "CLIENT Paul", "pigc@x.fr")
    _demande(dm, 3, "CONV-3", cle, recu=datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"))
    msg = FauxMail("E3", "<neuf3@x>", conversation="CONV-INCONNUE", sujet="RE: Sujet fil")
    assert collecte.rechercher_demande_existante(dm, _meta(collecte, msg)) == 3
    # rien trouvé
    msg = FauxMail("E4", "<neuf4@x>", conversation="CONV-INCONNUE", sujet="Tout autre sujet")
    assert collecte.rechercher_demande_existante(dm, _meta(collecte, msg)) is None


@pytest.mark.parametrize("message_id", [None, ""])
def test_sans_message_id_anciennes_methodes(collecte, dm, message_id):
    msg = FauxMail("E1", message_id, conversation="CONV-A")
    assert collecte.rechercher_demande_existante(dm, _meta(collecte, msg)) == 1
    msg = FauxMail("E2", message_id, conversation="CONV-INCONNUE", sujet="Tout autre sujet")
    assert collecte.rechercher_demande_existante(dm, _meta(collecte, msg)) is None


def test_cas_4171_4192_pas_de_demande_en_double(collecte, dm, tmp_path):
    """1er mail ServiceNow (sans références) collecté par une 1re boîte, puis 52 h plus tard par une 2e boîte :
    ConversationID différent, clé de fil hors fenêtre de 2 jours. Avant : 2e demande créée."""
    cle = collecte.generate_thread_key("[PIGC] Dossier INCR1738710", "Support SI", "pigc@x.fr")
    _demande(dm, 4171, "CONV-BOITE-OUMGHAR", cle, recu="2026-09-08 07:04:23")
    _mail_en_base(dm, 4171, "ENTRY-OUMGHAR", "<206047205.13213@service-now>", "DEMANDE")
    avant = dm.query_strict("SELECT COUNT(*) FROM demandes")[0][0]
    msg = FauxMail("ENTRY-MIKOU", "<206047205.13213@service-now>", conversation="CONV-BOITE-MIKOU",
                   sujet="[PIGC] Dossier INCR1738710", expediteur="Support SI")
    stats = _traiter(collecte, dm, msg, tmp_path)
    assert stats['nouvelle_demande'] is False and stats['reponse'] is False
    assert dm.query_strict("SELECT COUNT(*) FROM demandes")[0][0] == avant
    assert dm.query_strict("SELECT COUNT(*) FROM echanges_emails WHERE id_demande = 4171")[0][0] == 1


# --------------------------------------------------------------------- pièces jointes d'un mail relu
PROP_CID = "http://schemas.microsoft.com/mapi/proptag/0x3712001F"


class FaussePieceJointe:
    def __init__(self, nom, cid=None, contenu=b"donnees"):
        self.FileName = nom
        self.contenu = contenu
        self.PropertyAccessor = _Proprietes({PROP_CID: cid})

    def SaveAsFile(self, chemin):
        with open(chemin, "wb") as f:
            f.write(self.contenu)


class FaussesPiecesJointes:
    def __init__(self, pieces):
        self.pieces = pieces
        self.Count = len(pieces)

    def Item(self, i):
        return self.pieces[i - 1]


def _mail_avec_pj(entry, message_id, pieces):
    msg = FauxMail(entry, message_id)
    msg.Attachments = FaussesPiecesJointes(pieces)
    return msg


def _pj(dm):
    return dm.query_strict("SELECT nom_fichier, content_id FROM pieces_jointes WHERE id_demande = 1 "
                           "ORDER BY id_piece_jointe")


def _fichiers(dossier):
    return len([f for f in dossier.iterdir() if f.name != "test.db"])   # la base de test est dans le même dossier


def _pieces():
    return [FaussePieceJointe("rapport.pdf"), FaussePieceJointe("image001.png", cid="<image001.png@01DD>")]


def test_nouveau_mail_pieces_jointes_enregistrees_comme_avant(collecte, dm, tmp_path):
    s = _traiter(collecte, dm, _mail_avec_pj("BOITE1", "<rep1@x>", _pieces()), tmp_path)
    assert s['nb_pj'] == 2
    assert _pj(dm) == [("rapport.pdf", None), ("image001.png", "image001.png@01DD")]
    assert _fichiers(tmp_path) == 2


def test_mail_relu_meme_boite_pas_de_pj_en_double(collecte, dm, tmp_path):
    _traiter(collecte, dm, _mail_avec_pj("BOITE1", "<rep1@x>", _pieces()), tmp_path)
    s = _traiter(collecte, dm, _mail_avec_pj("BOITE1", "<rep1@x>", _pieces()), tmp_path)
    assert s['nb_pj'] == 0 and len(_pj(dm)) == 2 and _fichiers(tmp_path) == 2


def test_meme_mail_autre_boite_pas_de_pj_en_double(collecte, dm, tmp_path):
    _traiter(collecte, dm, _mail_avec_pj("BOITE1", "<rep1@x>", _pieces()), tmp_path)
    s = _traiter(collecte, dm, _mail_avec_pj("BOITE2", "<rep1@x>", _pieces()), tmp_path)
    assert s['nb_pj'] == 0 and len(_pj(dm)) == 2 and _fichiers(tmp_path) == 2


def test_mail_relu_pj_manquante_rattrapee(collecte, dm, tmp_path):
    """1re collecte : une pièce jointe n'a pas pu être enregistrée ; la relecture la rattrape (comme avant)."""
    _traiter(collecte, dm, _mail_avec_pj("BOITE1", "<rep1@x>", [FaussePieceJointe("rapport.pdf")]), tmp_path)
    s = _traiter(collecte, dm, _mail_avec_pj("BOITE1", "<rep1@x>", _pieces()), tmp_path)
    assert s['nb_pj'] == 1
    assert _pj(dm) == [("rapport.pdf", None), ("image001.png", "image001.png@01DD")]


def test_nouvelle_reponse_meme_nom_de_fichier_enregistree(collecte, dm, tmp_path):
    """Une NOUVELLE réponse garde le comportement d'avant : toutes ses pièces jointes sont enregistrées."""
    _traiter(collecte, dm, _mail_avec_pj("BOITE1", "<rep1@x>", [FaussePieceJointe("export.xlsx", contenu=b"v1")]),
             tmp_path)
    s = _traiter(collecte, dm, _mail_avec_pj("BOITE1-2", "<rep2@x>", [FaussePieceJointe("export.xlsx", contenu=b"v2")]),
                 tmp_path)
    assert s['reponse'] is True and s['nb_pj'] == 1 and len(_pj(dm)) == 2


def test_meme_image_autre_content_id_enregistree(collecte, dm, tmp_path):
    _traiter(collecte, dm, _mail_avec_pj("BOITE1", "<rep1@x>", [FaussePieceJointe("image001.png", cid="<a@1>")]),
             tmp_path)
    s = _traiter(collecte, dm, _mail_avec_pj("BOITE1", "<rep1@x>", [FaussePieceJointe("image001.png", cid="<b@2>")]),
                 tmp_path)
    assert s['nb_pj'] == 1 and len(_pj(dm)) == 2


def test_existe_piece_jointe(dm):
    dm.update_strict("INSERT INTO pieces_jointes (id_demande, nom_fichier, chemin_fichier, content_id) VALUES "
                     "(1, 'a.pdf', '1_a.pdf', NULL), (1, 'img.png', '1_img.png', 'c1')")
    assert dm.existe_piece_jointe(1, "a.pdf") is True
    assert dm.existe_piece_jointe(1, "a.pdf", "") is True              # Content-ID vide = pièce jointe classique
    assert dm.existe_piece_jointe(1, "img.png", "c1") is True
    assert dm.existe_piece_jointe(1, "img.png") is False               # même nom, mais image intégrée
    assert dm.existe_piece_jointe(2, "a.pdf") is False                 # autre demande


def test_existe_piece_jointe_erreur_base_comportement_d_avant(dm):
    dm.update_strict("DROP TABLE pieces_jointes")
    assert dm.existe_piece_jointe(1, "a.pdf") is False                 # => la pièce jointe sera enregistrée
