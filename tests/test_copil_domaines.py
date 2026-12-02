"""Rapport COPIL : filtre multi-domaines (onglet COPIL et graphiques).

Nécessite PyQt5 et matplotlib (ignoré sinon). Affichage hors écran.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PyQt5")
pytest.importorskip("matplotlib")

from matplotlib.figure import Figure  # noqa: E402
from PyQt5.QtWidgets import QApplication, QCheckBox  # noqa: E402

from app.views.pass_v3.rapports import RapportCOPILViewerDialog  # noqa: E402
from app.views.pass_v3.rapport_tabs_mixin import RapportTabsMixin  # noqa: E402

T1_2026 = [{"q": 1, "year": 2026}]


@pytest.fixture(scope="module")
def app_qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def dm_demandes(dm):
    """Domaines de test : 1 = 'A', 2 = 'B'. Trois demandes au T1 2026 (A, B, sans domaine), une hors période."""
    for date, domaine in [("2026-01-10", 1), ("2026-02-10", 2), ("2026-03-10", None), ("2025-12-31", 1)]:
        dm.update_strict(
            "INSERT INTO demandes (date_reception, id_domaine, id_categorie) VALUES (?, ?, 1)", (date, domaine))
    return dm


def _compter(dm, helper):
    where_sql, params = helper.filtre_sql()
    return dm.query_strict(f"SELECT COUNT(*) FROM demandes d WHERE {where_sql}", params)[0][0]


@pytest.mark.parametrize("domaines, attendu", [
    (None, 3),          # pas de filtre : comportement historique
    ([1], 1),
    ([1, 2], 2),
    ([None], 1),        # « Non défini »
    ([2, None], 2),
    ([], 0),
])
def test_filtre_sql_par_domaine(app_qt, dm_demandes, domaines, attendu):
    helper = RapportCOPILViewerDialog(dm_demandes, T1_2026, domaines=domaines, generer=False)
    assert _compter(dm_demandes, helper) == attendu


def test_graphiques_filtres_sur_les_domaines(app_qt, dm_demandes):
    helper = RapportCOPILViewerDialog(dm_demandes, T1_2026, domaines=[1], libelles_domaines=["A"],
                                      generer=False)
    fig = Figure(figsize=(16, 10))
    axes = [fig.add_subplot(2, 3, 1), fig.add_subplot(2, 3, 2), fig.add_subplot(2, 3, 3),
            fig.add_subplot(2, 1, 2)]
    helper.create_categories_chart(axes[0])
    helper.create_monthly_distribution(axes[1])
    helper.create_anomalies_evolutions_pie(axes[2])
    helper.create_domaines_pie(axes[3])
    helper.ajouter_mention_domaines(fig)

    assert [t.get_text() for t in axes[0].texts] == ["1"]          # une seule demande (domaine A)
    assert len(axes[1].patches) == 1 and [t.get_text() for t in axes[1].texts] == ["1"]   # janvier seul
    libelles_camembert = [t.get_text() for t in axes[3].texts if "(" in t.get_text()]
    assert libelles_camembert == ["A (1)"]                     # libellé sur une ligne
    assert "Domaines : A" in [t.get_text() for t in fig.texts]


def test_sans_filtre_pas_de_mention(app_qt, dm_demandes):
    helper = RapportCOPILViewerDialog(dm_demandes, T1_2026, generer=False)
    fig = Figure()
    helper.ajouter_mention_domaines(fig)
    assert fig.texts == []
    assert helper.texte_domaines() == ""


class _OngletCopil(RapportTabsMixin):
    def __init__(self, dm):
        self.data_manager = dm


def test_liste_et_selection_des_domaines(app_qt, dm_demandes):
    onglet = _OngletCopil(dm_demandes)
    assert onglet._copil_liste_domaines() == [(1, "A"), (2, "B"), (None, "Non défini")]

    onglet.copil_domaine_checkboxes = [(i, lib, QCheckBox(lib)) for i, lib in onglet._copil_liste_domaines()]
    for _, _, cb in onglet.copil_domaine_checkboxes:
        cb.setChecked(True)
    assert onglet._copil_domaines_selectionnes() == (None, [])      # tout coché = aucun filtre

    onglet.copil_domaine_checkboxes[1][2].setChecked(False)
    assert onglet._copil_domaines_selectionnes() == ([1, None], ["A", "Non défini"])

    for _, _, cb in onglet.copil_domaine_checkboxes:
        cb.setChecked(False)
    assert onglet._copil_domaines_selectionnes() == ([], [])


# ── Export Excel : feuille COPIL (avant : absente, classeur réduit à la page de garde) ──────────────
from app.views.pass_v3.rapport_export_mixin import RapportExportMixin  # noqa: E402


class _ExportCopil(RapportExportMixin):
    def __init__(self, aide=None, message=None):
        self.copil_aide_affichee = aide
        self.copil_message_affiche = message


def _valeurs(ws):
    return [tuple(c for c in ligne) for ligne in ws.iter_rows(values_only=True)]


def test_export_excel_copil_reprend_la_selection(app_qt, dm_demandes):
    import openpyxl
    aide = RapportCOPILViewerDialog(dm_demandes, T1_2026, domaines=[1, None], libelles_domaines=["A", "Non défini"],
                                    generer=False)
    wb = openpyxl.Workbook()
    _ExportCopil(aide)._export_copil_to_excel(wb)
    lignes = _valeurs(wb["📊 COPIL"])

    assert ("Période : T1 2026", None, None) in lignes
    assert ("Domaines : A, Non défini", None, None) in lignes
    assert ("A", 2, None) in lignes                    # catégorie 'A' : 2 demandes (domaine A + sans domaine)
    assert ("Janv 2026", 1, None) in lignes and ("Mars 2026", 1, None) in lignes
    assert ("Févr 2026", 1, None) not in lignes and ("Fév 2026", 1, None) not in lignes   # février = domaine B
    assert ("A", 1, 50.0) in lignes and ("Non défini", 1, 50.0) in lignes


def test_export_excel_copil_sans_selection(app_qt):
    import openpyxl
    wb = openpyxl.Workbook()
    _ExportCopil(None, "Veuillez sélectionner au moins un domaine.")._export_copil_to_excel(wb)
    assert "Veuillez sélectionner au moins un domaine." in [l[0] for l in _valeurs(wb["📊 COPIL"])]
