"""Écran Demandes : pastille « ↩ Réponse reçue », tuile, filtre et mise à jour de la seule ligne après décision.

Nécessite PyQt5 (ignoré sinon). Affichage hors écran, base temporaire.
"""

import os
import sqlite3

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PyQt5")

from PyQt5.QtWidgets import QApplication, QCheckBox, QFrame, QLabel, QPushButton, QTableWidget, QWidget  # noqa: E402

from conftest import SCRIPT_REPONSES, executer_script  # noqa: E402
from app.views.pass_v3.edition_cellule_mixin import EditionCelluleMixin  # noqa: E402
from app.views.pass_v3.filtres_mixin import FiltresMixin  # noqa: E402
from app.views.pass_v3.layout_mixin import LayoutMixin  # noqa: E402
from app.views.pass_v3.reponses_vue_mixin import ReponsesVueMixin  # noqa: E402
from app.views.pass_v3.table_mixin import TableMixin  # noqa: E402

COLONNES = [  # nom, libellé, champ, largeur, visible, ordre, alignement, tronquer, type
    ("id", "ID", "id_demande", 60, 1, 1, "left", 50, "texte"),
    ("etat", "État", "etat", 100, 1, 2, "left", 50, "etat"),
    ("actions", "Actions", "", 80, 1, 3, "center", 0, "actions"),
]


@pytest.fixture(scope="module")
def app_qt():
    return QApplication.instance() or QApplication([])


class Hote(TableMixin, EditionCelluleMixin, FiltresMixin, ReponsesVueMixin, QWidget):
    create_actions_widget = LayoutMixin.create_actions_widget
    update_dashboard = LayoutMixin.update_dashboard

    def __init__(self, dm):
        super().__init__()
        self.data_manager = dm
        self.user_info = {"role": "Administrateur"}
        self.table = QTableWidget()
        self.cb_archives, self.cb_annulees, self.cb_realisees = QCheckBox(), QCheckBox(), QCheckBox()
        self.cb_realisees.setChecked(True)
        self.mots_cles = {i: [] for i in range(len(COLONNES))}
        self.open_dialogs = {}
        self.kpi_label_reponses, self.kpi_tuiles = QLabel(), {"reponses": QFrame(), "a_etudier": QFrame()}
        self.rechargements = 0

    def update_info_label(self):
        self.texte_info = self.texte_info_filtre_tuile()

    def update_corner_position(self):
        pass

    def update_selection_count(self):
        pass

    def majHeaderIndicateurs(self):
        pass

    def load_demandes_table(self, ids_tri=None):
        self.rechargements += 1
        return super().load_demandes_table(ids_tri=ids_tri)


def _demande(dm, etat):
    dm.update_strict("INSERT INTO demandes (conversation_id, libelle, sujet, demandeur, date_reception, id_etat, "
                     "date_traitement, updated_at) VALUES ('C', 'L', 'S', 'd', '2025-03-01', "
                     "(SELECT id_etat FROM etats WHERE libelle_etat = ?), '2025-03-10', '2025-03-10 10:00:00')",
                     (etat,))
    return dm.query_strict("SELECT MAX(id_demande) FROM demandes")[0][0]


def _reponse(dm, id_demande):
    dm.update_strict("INSERT INTO echanges_emails (id_demande, conversation_id, identifiant_mail_unique, expediteur, "
                     "date_reception, contenu, type_message) VALUES (?, 'C', 'I', 'CLIENT Paul', "
                     "'2025-03-12 08:00:00', '<p>KO</p>', 'REPONSE')", (id_demande,))
    return dm.query_strict("SELECT MAX(id_echange) FROM echanges_emails")[0][0]


@pytest.fixture
def base(dm):
    conn = sqlite3.connect(dm.db_path)
    conn.executemany("INSERT INTO colonnes_config VALUES (?,?,?,?,?,?,?,?,?,NULL)", COLONNES)
    conn.commit()
    conn.close()
    for libelle in ("Traitée", "À étudier"):
        dm.update_strict("INSERT INTO etats (libelle_etat) VALUES (?)", (libelle,))
    return dm


@pytest.fixture
def hote(app_qt, base):
    conn = sqlite3.connect(base.db_path)
    executer_script(conn, SCRIPT_REPONSES)
    conn.execute("UPDATE parametres_app SET valeur = '2025-01-01' WHERE cle = 'reponses_date_depart'")
    conn.commit()
    conn.close()
    d1, d2, d3 = _demande(base, "Traitée"), _demande(base, "Traitée"), _demande(base, "Traitée")
    m1, m2 = _reponse(base, d1), _reponse(base, d2)
    h = Hote(base)
    h.load_demandes_table()
    h.rechargements = 0
    h.ids, h.mails = (d1, d2, d3), (m1, m2)
    return h


def _pastille(h, id_demande):
    row = h._find_row_by_id(id_demande)
    widget = h.table.cellWidget(row, h._colonne_actions())
    return any(b.text() == "↩" for b in widget.findChildren(QPushButton))


def test_pastille_sur_les_seules_demandes_avec_reponse(hote):
    d1, d2, d3 = hote.ids
    assert (_pastille(hote, d1), _pastille(hote, d2), _pastille(hote, d3)) == (True, True, False)
    assert hote.kpi_label_reponses.text() == "2"
    assert hote.table.columnWidth(hote._colonne_actions()) >= 100     # 80 configurés : élargie pour la pastille


def test_ignorer_met_a_jour_la_seule_ligne(hote, base):
    d1, d2, _ = hote.ids
    assert base.ignorer_reponse(d1, hote.mails[0])
    hote._apres_decision(d1)
    assert not _pastille(hote, d1) and _pastille(hote, d2)
    assert hote.kpi_label_reponses.text() == "1"
    assert hote.rechargements == 0


def test_rouvrir_met_a_jour_l_etat_de_la_ligne(hote, base):
    d1 = hote.ids[0]
    assert base.rouvrir_demande_suite_reponse(d1, hote.mails[0], base.get_demande_by_id(d1)["updated_at"])
    hote._apres_decision(d1, etat_change=True)
    row = hote._find_row_by_id(d1)
    assert hote.table.item(row, 1).text() == "À étudier"
    assert not _pastille(hote, d1)


def test_filtre_de_la_tuile(hote):
    d1, d2, d3 = hote.ids
    hote.basculer_filtre_reponses()
    visibles = {int(hote.table.verticalHeaderItem(r).text()) for r in range(hote.table.rowCount())
                if not hote.table.isRowHidden(r)}
    assert visibles == {d1, d2}
    assert "filtre" in hote.texte_info
    hote.basculer_filtre_reponses()
    assert not any(hote.table.isRowHidden(r) for r in range(hote.table.rowCount()))


def test_fenetre_non_modale_et_decision_a_la_fermeture(hote, app_qt):
    """Une fenêtre modale bloquait le détail ouvert par « Voir la demande » (aucun clic, pas même Fermer)."""
    d1 = hote.ids[0]
    hote.traiter_reponse(d1)
    dialog = hote.dialogues_reponse[d1]
    assert dialog.isVisible() and not dialog.isModal() and QApplication.activeModalWidget() is None
    hote.traiter_reponse(d1)                                    # 2e clic : même fenêtre, pas de doublon
    assert len(hote.dialogues_reponse) == 1
    dialog._choisir(dialog.IGNORER)                             # décision → fermeture → enregistrement
    assert d1 not in hote.dialogues_reponse
    assert not _pastille(hote, d1) and hote.kpi_label_reponses.text() == "1"


def test_fermer_sans_decision_ne_change_rien(hote):
    d1 = hote.ids[0]
    hote.traiter_reponse(d1)
    hote.dialogues_reponse[d1].reject()
    assert _pastille(hote, d1) and hote.kpi_label_reponses.text() == "2"
    assert hote.data_manager.get_decisions_reponses(d1) == []


def test_tuile_compteur_filtre_le_tableau_et_change_de_filtre(hote, base):
    d1, d2, d3 = hote.ids
    base.update_strict("UPDATE demandes SET id_etat = (SELECT id_etat FROM etats WHERE libelle_etat = 'À étudier') "
                       "WHERE id_demande = ?", (d3,))
    hote.load_demandes_table()

    def visibles():
        return {int(hote.table.verticalHeaderItem(r).text()) for r in range(hote.table.rowCount())
                if not hote.table.isRowHidden(r)}

    hote.basculer_filtre_tuile('a_etudier')
    assert visibles() == {d3} and "Demandes à étudier" in hote.texte_info
    hote.basculer_filtre_tuile('reponses')                    # autre tuile : le filtre change
    assert visibles() == {d1, d2}
    hote.basculer_filtre_tuile('a_etudier')
    # La tuile suit les données au rechargement : d1 passe à « À étudier »
    base.update_strict("UPDATE demandes SET id_etat = (SELECT id_etat FROM etats WHERE libelle_etat = 'À étudier') "
                       "WHERE id_demande = ?", (d1,))
    hote.load_demandes_table()
    assert visibles() == {d1, d3}
    hote.basculer_filtre_tuile('a_etudier')                   # même tuile : filtre retiré
    assert visibles() == {d1, d2, d3} and hote.filtre_tuile_courant() is None


def test_sans_script_ni_pastille_ni_erreur(app_qt, base):
    d = _demande(base, "Traitée")
    _reponse(base, d)
    h = Hote(base)
    erreurs = base.error_count
    h.load_demandes_table()
    assert h.reponses_recues is None and h.kpi_label_reponses.text() == "–"
    assert not _pastille(h, d)
    assert base.error_count == erreurs
