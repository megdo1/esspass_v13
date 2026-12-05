"""Écran Demandes : tuiles du tableau de bord cliquables, qui filtrent le tableau sur les demandes comptées.

- Un clic sur une tuile n'affiche que ses demandes ; un 2e clic sur la même tuile réaffiche tout ; un clic sur
  une autre tuile change de filtre. Le filtre se cumule aux filtres de colonnes (`filtrerDonnees`).
- Les identifiants viennent de la MÊME condition SQL que le compteur (`StatsMixin._sql_tuile`) : une requête
  au clic, puis une à chaque rechargement du tableau tant que le filtre est actif (les demandes ont pu changer).
  Tuile « Réponses reçues » : identifiants = `self.reponses_recues` (déjà chargés, aucune requête).
- Une demande comptée mais absente du tableau (limite de chargement, état masqué par les cases à cocher) est
  signalée dans la ligne d'information.
- Les tuiles sont retrouvées par leur clé (`self.kpi_tuiles`), jamais par leur titre ou leur style.
"""

import logging

from app.utils.ui_helpers import show_error, show_info

logger = logging.getLogger(__name__)

# Clé -> (titre, couleur du texte et de la bordure, couleur de fond, info-bulle). Ordre = ordre d'affichage.
TUILES = {
    'recentes': ("🆕 Demandes récentes\n(moins de 24h)", "#1F4E9C", "#E8EEF9",
                 "Demandes reçues depuis moins de 24 heures."),
    'non_affectees': ("⚠️ Demandes non affectées", "#B45309", "#FDF1E3",
                      "Demandes sans responsable (hors Traitée, Fermée, Archivée, Annulée)."),
    'a_etudier': ("📝 Demandes à étudier", "#4C51BF", "#EEF0FD", "Demandes à l'état « À étudier »."),
    'mes_demandes': ("👤 Mes demandes en cours", "#2F855A", "#E6F4EC",
                     "Demandes À étudier ou En cours de traitement dont vous êtes le responsable."),
    'reponses': ("↩ Réponses reçues\n(après traitement)", "#C2410C", "#FDF1E3",
                 "Demandes Traitée/Fermée qui ont reçu un mail après leur traitement."),
}
TITRES_COURTS = {'recentes': "Demandes récentes", 'non_affectees': "Demandes non affectées",
                 'a_etudier': "Demandes à étudier", 'mes_demandes': "Mes demandes en cours",
                 'reponses': "↩ Réponses reçues"}
# Tuiles qui peuvent compter des demandes Traitée : on coche « Afficher les demandes Traitée » au clic
TUILES_AVEC_TRAITEES = ('recentes', 'reponses')


class TuilesFiltreMixin:
    """Filtre du tableau par clic sur une tuile du tableau de bord (voir le docstring du module)."""

    # ------------------------------------------------------------------ état
    def filtre_tuile_courant(self):
        return getattr(self, 'filtre_tuile', None)

    def _ids_tuile(self, cle):
        """Identifiants de la tuile (requête pour les compteurs, données déjà chargées pour les réponses)."""
        if cle == 'reponses':
            reponses = getattr(self, 'reponses_recues', None)
            return None if reponses is None else set(reponses)
        return self.data_manager.get_ids_tuile(cle)

    def ids_filtre_tuile(self):
        if self.filtre_tuile_courant() == 'reponses':          # suit les décisions prises sans recharger
            return set(getattr(self, 'reponses_recues', None) or {})
        return getattr(self, '_ids_filtre_tuile', None) or set()

    # ------------------------------------------------------------------ clic
    def basculer_filtre_tuile(self, cle):
        """Clic sur une tuile : filtre sur ses demandes, ou retire le filtre si c'était déjà le sien."""
        if self.filtre_tuile_courant() == cle:
            self.filtre_tuile = None
            self.appliquer_filtre_tuile()
            return
        if cle == 'reponses' and getattr(self, 'reponses_recues', None) is None:
            show_info(self, "Réponses reçues après traitement",
                      "Fonction non activée : le script scripts/sql/002_reponses_apres_traitement.sql n'a pas été "
                      "exécuté sur la base.")
            return
        ids = self._ids_tuile(cle)
        if ids is None:
            show_error(self, "Filtre impossible", "Les demandes de la tuile n'ont pas pu être lues.\n\n"
                       + (self.data_manager.last_error or ""))
            return
        self.filtre_tuile, self._ids_filtre_tuile = cle, ids
        if cle in TUILES_AVEC_TRAITEES and not self.cb_realisees.isChecked():
            self.cb_realisees.setChecked(True)        # recharge le tableau (les Traitées étaient masquées)
        self.appliquer_filtre_tuile()

    def basculer_filtre_reponses(self):
        self.basculer_filtre_tuile('reponses')

    def rafraichir_filtre_tuile(self):
        """À chaque rechargement du tableau : relit les demandes de la tuile active (elles ont pu changer)."""
        cle = self.filtre_tuile_courant()
        if cle is None or cle == 'reponses':
            return
        ids = self._ids_tuile(cle)
        if ids is not None:
            self._ids_filtre_tuile = ids

    # ------------------------------------------------------------------ filtrage
    def filtres_lignes_actifs(self):
        """True si un filtre de lignes est actif (colonnes ou tuile)."""
        return bool(self.filtre_tuile_courant()
                    or (hasattr(self, 'mots_cles') and any(self.mots_cles.values())))

    def ligne_masquee_par_filtre_tuile(self, row):
        if not self.filtre_tuile_courant():
            return False
        entete = self.table.verticalHeaderItem(row)
        try:
            return int(entete.text()) not in self.ids_filtre_tuile()
        except (AttributeError, ValueError):
            return True

    def appliquer_filtre_tuile(self):
        if hasattr(self, 'filtrerDonnees'):
            self.filtrerDonnees()
        if hasattr(self, 'majHeaderIndicateurs'):
            self.majHeaderIndicateurs()
        self.maj_style_tuiles()
        self.update_info_label()

    # ------------------------------------------------------------------ affichage
    def maj_style_tuiles(self):
        """Bordure épaisse sur la tuile active, info-bulle adaptée."""
        actif = self.filtre_tuile_courant()
        for cle, tuile in (getattr(self, 'kpi_tuiles', None) or {}).items():
            _titre, couleur, fond, aide = TUILES[cle]
            if cle == 'reponses' and getattr(self, 'reponses_recues', None) is None:
                bulle = "Fonction non activée (script SQL 002 non exécuté)"
            elif cle == actif:
                bulle = "Filtre actif : cliquer pour réafficher toutes les demandes"
            else:
                bulle = aide + "\nCliquer pour n'afficher qu'elles."
            tuile.setToolTip(bulle)
            tuile.setStyleSheet(f"QFrame#KpiTile {{ background-color: {fond}; "
                                f"border: {'3px' if cle == actif else '1px'} solid {couleur}; border-radius: 10px; }}")

    def texte_info_filtre_tuile(self):
        """Complément du libellé d'information quand un filtre de tuile est actif (demandes hors tableau)."""
        cle = self.filtre_tuile_courant()
        if not cle:
            return ""
        ids_tableau = set()
        for r in range(self.table.rowCount()):
            entete = self.table.verticalHeaderItem(r)
            if entete is not None and entete.text().isdigit():
                ids_tableau.add(int(entete.text()))
        absentes = sorted(self.ids_filtre_tuile() - ids_tableau)
        texte = f" — filtre « {TITRES_COURTS[cle]} » actif"
        if absentes:
            liste = ", ".join(f"#{i}" for i in absentes[:10]) + (" …" if len(absentes) > 10 else "")
            texte += (f" ({len(absentes)} hors du tableau : limite de chargement ou état masqué par les cases "
                      f"à cocher : {liste})")
        return texte
