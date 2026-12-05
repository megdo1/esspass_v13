"""Écran Demandes : pastille « ↩ Réponse reçue », tuile compteur et décision sur les réponses reçues après traitement.

- `self.reponses_recues` : {id_demande: {...}} calculé en UNE requête à chaque chargement du tableau
  (`DataManager.get_reponses_apres_traitement`) ; None = script 002 absent (fonction désactivée).
- Pastille : bouton orange « ↩ » ajouté aux boutons de la ligne ; visible par tous, la fenêtre de décision
  grise les actions sans le droit `gerer`.
- Tuile « Réponses reçues » cliquable comme les autres tuiles (filtre générique : `TuilesFiltreMixin`).
- Après une décision : seule la ligne est mise à jour (Ignorer, Rouvrir) ; rechargement en place pour une
  nouvelle demande (elle doit apparaître dans le tableau).
"""

import logging

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QHBoxLayout, QPushButton

from app.data.errors import ConflitModificationError
from app.utils.auth import has_permission
from app.utils.ui_helpers import show_error, show_info, show_warning
from app.views.pass_v3.tuiles_filtre_mixin import TuilesFiltreMixin

logger = logging.getLogger(__name__)

LARGEUR_ACTIONS_AVEC_PASTILLE = 100   # 3 boutons de 28 px + espacements
STYLE_PASTILLE = """
    QPushButton { background: #FDF1E3; color: #B45309; font-weight: bold; border-radius: 6px; font-size: 14px;
                  border: 1px solid #B45309; margin: 0px; padding: 0px; }
    QPushButton:hover { background: #B45309; color: white; }
"""


class ReponsesVueMixin(TuilesFiltreMixin):
    """Réponses reçues sur des demandes Traitée / Fermée (voir le docstring du module)."""

    # ------------------------------------------------------------------ données
    def charger_reponses_recues(self):
        """Une requête par chargement du tableau ; None si la fonction est indisponible ou en erreur."""
        self.reponses_recues = self.data_manager.get_reponses_apres_traitement()
        return self.reponses_recues

    def nb_reponses_recues(self):
        reponses = getattr(self, 'reponses_recues', None)
        return None if reponses is None else len(reponses)

    # ------------------------------------------------------------------ pastille
    def ajouter_pastille_reponse(self, actions_widget, id_demande):
        """Ajoute le bouton « ↩ » à la cellule d'actions si la demande a une réponse à traiter."""
        info = (getattr(self, 'reponses_recues', None) or {}).get(id_demande)
        if not info or actions_widget is None or not isinstance(actions_widget.layout(), QHBoxLayout):
            return None
        btn = QPushButton("↩")
        btn.setFixedSize(28, 24)
        btn.setStyleSheet(STYLE_PASTILLE)
        btn.setToolTip(f"Réponse reçue après traitement ({info['nb']} mail(s))\n"
                       f"Dernière : {info['date_reception']} — {info['expediteur']}\n"
                       "Cliquer pour la traiter")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda: self.traiter_reponse(id_demande))
        actions_widget.layout().insertWidget(0, btn)
        return btn

    def _colonne_actions(self):
        for col, config in enumerate(getattr(self, 'colonnes_tableau', None) or []):
            if config['type'] == 'actions':
                return col
        return None

    def ajuster_colonne_actions(self):
        """Élargit la colonne d'actions si au moins une pastille est affichée (sinon un bouton serait coupé)."""
        col = self._colonne_actions()
        if col is not None and getattr(self, 'reponses_recues', None):
            if self.table.columnWidth(col) < LARGEUR_ACTIONS_AVEC_PASTILLE:
                self.table.setColumnWidth(col, LARGEUR_ACTIONS_AVEC_PASTILLE)

    def _reconstruire_actions_ligne(self, row, id_demande):
        col = self._colonne_actions()
        if col is None or row is None or row < 0:
            return
        widget = self.create_actions_widget(row)
        self.ajouter_pastille_reponse(widget, id_demande)
        self.table.setCellWidget(row, col, widget)

    # ------------------------------------------------------------------ tuile
    def maj_tuile_reponses(self):
        """Valeur de la tuile « Réponses reçues » (« – » si le script 002 n'est pas passé) et style des tuiles."""
        label = getattr(self, 'kpi_label_reponses', None)
        if label is not None:
            nb = self.nb_reponses_recues()
            label.setText("–" if nb is None else str(nb))
        self.maj_style_tuiles()

    # ------------------------------------------------------------------ décision
    def traiter_reponse(self, id_demande):
        from app.views.pass_v3.reponse_dialog import TraiterReponseDialog   # utile seulement au clic

        demande = self.data_manager.get_demande_by_id(id_demande)
        reponses = self.data_manager.get_reponses_demande(id_demande) if demande else []
        if not demande or not reponses:
            show_info(self, "Réponse déjà traitée",
                      f"La demande #{id_demande} n'a plus de réponse à traiter (décision prise sur un autre poste, "
                      "ou demande modifiée). Le tableau va être actualisé.")
            self._recharger_tableau_en_place()
            return
        # Une seule fenêtre par demande : la remettre au premier plan si elle est déjà ouverte
        ouvertes = self.__dict__.setdefault('dialogues_reponse', {})
        if id_demande in ouvertes:
            ouvertes[id_demande].raise_()
            ouvertes[id_demande].activateWindow()
            return
        role = (getattr(self, 'user_info', None) or {}).get('role')
        dialog = TraiterReponseDialog(demande, reponses, self.data_manager.get_decisions_reponses(id_demande),
                                      self.data_manager, has_permission(role, 'gerer'),
                                      has_permission(role, 'creer_demande'), self)
        # NON modale : une fenêtre modale bloquait le détail ouvert par « Voir la demande » (aucun clic possible,
        # pas même Fermer). La décision est appliquée à la fermeture de la fenêtre.
        dialog.setWindowModality(Qt.NonModal)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        ouvertes[id_demande] = dialog
        dialog.finished.connect(lambda resultat: self._fin_dialogue_reponse(id_demande, demande, dialog, resultat))
        dialog.show()

    def _fin_dialogue_reponse(self, id_demande, demande, dialog, resultat):
        self.__dict__.setdefault('dialogues_reponse', {}).pop(id_demande, None)
        if resultat == QDialog.Accepted and dialog.choix:
            self.appliquer_decision_reponse(id_demande, demande, dialog.choix, dialog.id_echange_decide)

    def appliquer_decision_reponse(self, id_demande, demande, choix, id_echange):
        """Enregistre la décision prise dans la fenêtre et met à jour l'écran."""
        from app.views.pass_v3.reponse_dialog import TraiterReponseDialog as Dialogue
        dm = self.data_manager

        if choix == Dialogue.IGNORER:
            if not dm.ignorer_reponse(id_demande, id_echange):
                show_error(self, "Décision non enregistrée", dm.last_error or "Erreur inconnue.")
                return
            self._apres_decision(id_demande)

        elif choix == Dialogue.ROUVRIR:
            try:
                ok = dm.rouvrir_demande_suite_reponse(id_demande, id_echange, demande.get('updated_at'))
            except ConflitModificationError as e:
                show_warning(self, "Demande modifiée par un autre utilisateur",
                             f"{e}\n\nLa demande n'a PAS été rouverte. Le tableau va être actualisé ; "
                             "recommencez si nécessaire.")
                self._recharger_tableau_en_place()
                return
            if not ok:
                show_error(self, "Réouverture impossible", dm.last_error or "Erreur inconnue.")
                return
            self._apres_decision(id_demande, etat_change=True)

        elif choix == Dialogue.NOUVELLE:
            nouvelle = dm.creer_demande_suite_reponse(id_demande, id_echange)
            if not nouvelle:
                show_error(self, "Création impossible", dm.last_error or "Erreur inconnue.")
                return
            show_info(self, "Nouvelle demande créée",
                      f"✅ Demande #{nouvelle} créée (« À étudier ») à partir de la réponse.\n"
                      f"La demande #{id_demande} reste {demande.get('libelle_etat')}.")
            self._recharger_tableau_en_place()        # la nouvelle demande doit apparaître

    def _apres_decision(self, id_demande, etat_change=False):
        """Met à jour la seule ligne : pastille retirée, état (si rouverte), tuile et filtre."""
        if getattr(self, 'reponses_recues', None):
            self.reponses_recues.pop(id_demande, None)
        row = self._find_row_by_id(id_demande)
        if row < 0:
            self._recharger_tableau_en_place()
            return
        self._reconstruire_actions_ligne(row, id_demande)
        if etat_change:
            if not self._rafraichir_ligne(row, id_demande):    # état masqué par les filtres, etc.
                self._recharger_tableau_en_place()
                return
            if getattr(self, 'kpi_value_labels', None):
                self.dashboard_stats = self.data_manager.get_dashboard_stats()   # « à étudier » a changé
                self.update_dashboard()
        self.maj_tuile_reponses()
        self.appliquer_filtre_tuile()
