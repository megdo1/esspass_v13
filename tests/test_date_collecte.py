"""Collecte : la date de départ est relue en base juste avant de collecter (dernière collecte, tous postes
confondus), moins une marge courte. Avant : date lue à l'ouverture de l'écran, souvent périmée.

Nécessite PyQt5 (ignoré sinon). Affichage hors écran, base temporaire.
"""

import os
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PyQt5")
pytest.importorskip("win32com")

from PyQt5.QtWidgets import QApplication, QWidget  # noqa: E402

import app.views.pass_v3.table_mixin as table_mixin  # noqa: E402
from app.views.pass_v3.table_mixin import TableMixin  # noqa: E402

MARGE = TableMixin.MARGE_RELECTURE_COLLECTE


@pytest.fixture(scope="module")
def app_qt():
    return QApplication.instance() or QApplication([])


class Hote(TableMixin, QWidget):
    def __init__(self, dm):
        super().__init__()
        self.data_manager = dm
        self.user_info = {"id": 1, "role": "Administrateur"}
        self.collecte_info = dm.get_last_collecte()       # lu « à l'ouverture de l'écran »
        self.recharge = 0

    def update_display_info(self):
        pass

    def load_demandes_table(self, ids_tri=None):
        self.recharge += 1
        return 0


def _collecte(dm, date):
    dm.update_strict("INSERT INTO metadonnees_collecte (id_utilisateur_lanceur, date_collecte) VALUES (1, ?)", (date,))


def test_derniere_collecte_relue_juste_avant(app_qt, dm):
    _collecte(dm, "2026-09-07 15:26:53")
    h = Hote(dm)                                          # écran ouvert le 07/09
    _collecte(dm, "2026-09-08 18:31:49")                  # collectes d'autres postes pendant ce temps
    _collecte(dm, "2026-09-09 11:18:28")
    assert h.date_debut_collecte() == datetime(2026, 9, 9, 11, 18, 28) - MARGE
    assert h.collecte_info['date_time'] == datetime(2026, 9, 9, 11, 18, 28)   # écran à jour aussi


def test_marge_courte(app_qt):
    assert timedelta(0) < MARGE <= timedelta(minutes=5)


def test_erreur_de_lecture_garde_la_date_connue(app_qt, dm, monkeypatch):
    _collecte(dm, "2026-09-07 15:26:53")
    h = Hote(dm)

    def en_erreur():
        dm.error_count += 1
        dm.last_error = "base verrouillée"
        return {'date_collecte': 'Aucune collecte', 'date_time': datetime(2026, 6, 1)}   # repli « mail_days »

    monkeypatch.setattr(dm, "get_last_collecte", en_erreur)
    assert h.date_debut_collecte() == datetime(2026, 9, 7, 15, 26, 53) - MARGE   # jamais 90 jours de relecture


def test_premiere_collecte_profondeur_mail_days_sans_marge(app_qt, dm):
    dm.update_strict("INSERT INTO parametres_app (cle, valeur, type_valeur) VALUES ('mail_days', '90', 'int')")
    h = Hote(dm)
    attendu = h.collecte_info['date_time']
    debut = h.date_debut_collecte()
    assert h.collecte_info['date_collecte'] == 'Aucune collecte'
    assert abs((debut - attendu).total_seconds()) < 5 and debut < datetime.now() - timedelta(days=89)


def test_refresh_data_utilise_la_date_relue(app_qt, dm, monkeypatch):
    _collecte(dm, "2026-09-07 15:26:53")
    h = Hote(dm)
    _collecte(dm, "2026-09-09 11:18:28")
    appels = []
    monkeypatch.setattr(table_mixin.sync_outlook, "sync_outlook_to_sqlite",
                        lambda user, dossier, pj, date_debut, progress_callback=None: appels.append(date_debut) or (0, 0))
    monkeypatch.setattr(table_mixin, "show_info", lambda *a, **k: None)
    monkeypatch.setattr(table_mixin, "show_error", lambda *a, **k: pytest.fail(f"erreur affichée : {a}"))
    h.refresh_data()
    assert appels == [datetime(2026, 9, 9, 11, 18, 28) - MARGE]
    assert h.recharge == 1
