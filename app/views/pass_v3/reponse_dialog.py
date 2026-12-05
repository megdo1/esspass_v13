"""Fenêtre « Traiter la réponse » : mail reçu sur une demande Traitée / Fermée, et décision de l'équipe.

Fenêtre dédiée (et non QMessageBox) : les libellés des boutons sont longs. Elle ne fait qu'enregistrer le
choix (`self.choix`) ; l'écriture en base est faite par l'écran Demandes (`ReponsesVueMixin`).
"""

import logging

from PyQt5.QtCore import Qt, QUrl  # noqa: F401  (QUrl : type des liens cliqués)
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTextBrowser,
                             QVBoxLayout)

from app.utils.ui_helpers import clear_all_cursors
from app.views.pass_v3.mail_dialog import MailDetailsDialog

logger = logging.getLogger(__name__)

LIBELLES_DECISION = {'IGNOREE': "Ignorée", 'ROUVERTE': "Demande rouverte",
                     'NOUVELLE_DEMANDE': "Nouvelle demande créée"}


class TraiterReponseDialog(QDialog):
    """Affiche les réponses reçues après traitement et propose : nouvelle demande, rouvrir, ignorer."""

    IGNORER = "ignorer"
    ROUVRIR = "rouvrir"
    NOUVELLE = "nouvelle"

    # Rendu du mail identique au détail d'une demande : images intégrées (cid) et liens http/https/mailto
    LIENS_AUTORISES = MailDetailsDialog.LIENS_AUTORISES
    replace_cid_with_images = MailDetailsDialog.replace_cid_with_images
    rendre_liens_images_visibles = MailDetailsDialog.rendre_liens_images_visibles
    open_link = MailDetailsDialog.open_link
    show_link_target = MailDetailsDialog.show_link_target

    def __init__(self, demande, reponses, decisions, data_manager, peut_gerer, peut_creer, parent=None):
        super().__init__(parent)
        self.demande = demande
        self.reponses = reponses
        self.datamanager = data_manager          # nom attendu par replace_cid_with_images
        self.choix = None
        id_demande = demande.get('id_demande')
        self.setWindowTitle(f"Réponse reçue après traitement - demande #{id_demande}")
        self.setMinimumSize(820, 620)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)

        titre = QLabel(f"↩ {len(reponses)} réponse(s) reçue(s) après le traitement de la demande #{id_demande}")
        police = QFont(); police.setPointSize(11); police.setBold(True)
        titre.setFont(police)
        titre.setWordWrap(True)
        layout.addWidget(titre)

        infos = QLabel(
            f"<b>Sujet :</b> {self._echapper(demande.get('sujet'))}<br>"
            f"<b>État :</b> {self._echapper(demande.get('libelle_etat'))} le "
            f"{self._echapper(demande.get('date_traitement'))}"
            f" &nbsp;·&nbsp; <b>Responsable :</b> {self._echapper(demande.get('responsable')) or '—'}")
        infos.setWordWrap(True)
        infos.setStyleSheet("color: #334155;")
        layout.addWidget(infos)

        if decisions:
            d = decisions[0]
            precedent = QLabel(f"Décision précédente : {LIBELLES_DECISION.get(d['decision'], d['decision'])} le "
                               f"{d['date_decision']} par {d['auteur'] or 'inconnu'}"
                               + (f" (demande #{d['id_demande_creee']})" if d.get('id_demande_creee') else ""))
            precedent.setStyleSheet("color: #64748B;")
            layout.addWidget(precedent)

        ligne_choix = QHBoxLayout()
        ligne_choix.addWidget(QLabel("Réponse affichée :"))
        self.combo_reponses = QComboBox()
        for i, r in enumerate(reponses, 1):
            self.combo_reponses.addItem(f"{r['date_reception']} — {r['expediteur']} ({i}/{len(reponses)})")
        self.combo_reponses.currentIndexChanged.connect(self._afficher_reponse)
        ligne_choix.addWidget(self.combo_reponses, 1)
        layout.addLayout(ligne_choix)

        self.text_corps = QTextBrowser()
        self.text_corps.setOpenExternalLinks(False)
        self.text_corps.setOpenLinks(False)
        self.text_corps.anchorClicked.connect(self.open_link)
        self.text_corps.highlighted[QUrl].connect(self.show_link_target)
        layout.addWidget(self.text_corps, 1)

        aide = QLabel("La décision vaut pour toutes les réponses listées. Une réponse reçue plus tard "
                      "rallumera la pastille « ↩ ».")
        aide.setWordWrap(True)
        aide.setStyleSheet("background: #FDF1E3; color: #7C2D12; border-radius: 8px; padding: 8px 10px;")
        layout.addWidget(aide)

        boutons = QHBoxLayout()
        boutons.setSpacing(8)
        self.btn_voir = QPushButton("👁 Voir la demande")
        self.btn_voir.clicked.connect(self._voir_demande)
        boutons.addWidget(self.btn_voir)
        boutons.addStretch()
        self.btn_fermer = QPushButton("Fermer")
        self.btn_fermer.clicked.connect(self.reject)
        boutons.addWidget(self.btn_fermer)
        self.btn_ignorer = QPushButton("🙈 Ignorer")
        self.btn_ignorer.setToolTip("Ne plus signaler ces réponses (la demande reste telle quelle).")
        self.btn_ignorer.clicked.connect(lambda: self._choisir(self.IGNORER))
        boutons.addWidget(self.btn_ignorer)
        self.btn_rouvrir = QPushButton("🔓 Rouvrir la demande")
        self.btn_rouvrir.setToolTip("Repasser la demande à « À étudier ».")
        self.btn_rouvrir.clicked.connect(self._rouvrir)
        boutons.addWidget(self.btn_rouvrir)
        self.btn_nouvelle = QPushButton("🆕 Créer une nouvelle demande")
        self.btn_nouvelle.setToolTip("Nouvelle demande « À étudier » reprenant ce mail, liée à la demande "
                                     f"#{id_demande} (qui reste {demande.get('libelle_etat')}).")
        self.btn_nouvelle.setStyleSheet("QPushButton { color: #1F4E9C; font-weight: bold; }")
        self.btn_nouvelle.clicked.connect(lambda: self._choisir(self.NOUVELLE))
        boutons.addWidget(self.btn_nouvelle)

        refus = "Votre rôle ne permet pas de traiter une réponse."
        for bouton, autorise in ((self.btn_ignorer, peut_gerer), (self.btn_rouvrir, peut_gerer),
                                 (self.btn_nouvelle, peut_gerer and peut_creer)):
            if not autorise:
                bouton.setEnabled(False)
                bouton.setToolTip(refus)
        for b in (self.btn_voir, self.btn_fermer, self.btn_ignorer, self.btn_rouvrir, self.btn_nouvelle):
            b.setMinimumWidth(b.sizeHint().width() + 16)   # jamais tronqué
        layout.addLayout(boutons)

        self.combo_reponses.setCurrentIndex(len(reponses) - 1)   # la plus récente
        self._afficher_reponse(len(reponses) - 1)

    @staticmethod
    def _echapper(valeur):
        import html
        return html.escape(str(valeur)) if valeur not in (None, "") else ""

    @property
    def id_echange_decide(self):
        """Dernier mail de réponse : la décision couvre tous les mails jusqu'à lui."""
        return self.reponses[-1]['id_echange']

    def _afficher_reponse(self, index):
        if not 0 <= index < len(self.reponses):
            return
        r = self.reponses[index]
        entete = (f"<p style='margin: 4px 0;'><b>De :</b> {self._echapper(r['expediteur'])} &nbsp;·&nbsp; "
                  f"<b>Reçu le :</b> {self._echapper(r['date_reception'])}</p><hr>")
        contenu = r.get('contenu') or "<p><em>Aucun contenu</em></p>"
        try:
            contenu = self.replace_cid_with_images(contenu, self.demande.get('id_demande'))
        except Exception:
            logger.debug("Images du mail non résolues", exc_info=True)
        self.text_corps.setHtml(entete + contenu)

    def _voir_demande(self):
        dlg = MailDetailsDialog(self.demande, self.datamanager, self.parent())
        dlg.setWindowTitle(f"Détails de la demande #{self.demande.get('id_demande')}")
        dlg.show()

    def _rouvrir(self):
        boite = QMessageBox(self)
        boite.setIcon(QMessageBox.Question)
        boite.setWindowTitle("Rouvrir la demande")
        boite.setText(f"Repasser la demande #{self.demande.get('id_demande')} à « À étudier » ?\n\n"
                      "Sa date de traitement est conservée jusqu'au prochain traitement.")
        boite.setTextFormat(Qt.PlainText)
        boite.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        boite.setDefaultButton(QMessageBox.No)
        boite.button(QMessageBox.Yes).setText("Oui, rouvrir")
        boite.button(QMessageBox.No).setText("Non")
        clear_all_cursors()
        if boite.exec_() == QMessageBox.Yes:
            self._choisir(self.ROUVRIR)

    def _choisir(self, choix):
        self.choix = choix
        self.accept()
