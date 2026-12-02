"""Onglets de rapports (COPIL, catégories, domaines, natures, évolution, métriques)."""

from PyQt5.QtWidgets import QWidget, QGroupBox, QComboBox
from PyQt5.QtWidgets import QCheckBox, QVBoxLayout, QHBoxLayout, QScrollArea, QPushButton, QLabel
import matplotlib
matplotlib.use("Agg")
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import matplotlib.pyplot as plt
import numpy as np
from PyQt5.QtCore import Qt
from datetime import datetime
from app.logic.regroupement_parts import regrouper_petites_parts, LIBELLE_AUTRES
from matplotlib.patches import FancyBboxPatch, Patch
from matplotlib.lines import Line2D
from app.utils.mpl_theme import (
    theme_rapports, finaliser_axes, etiquette_valeur, anneau, couleurs_categorielles, couleur_texte_sur,
    COULEUR_SERIE, ENCRE, ENCRE_2, GRILLE, FOND,
    STATUT_BON, STATUT_BON_FONCE, STATUT_EN_COURS, STATUT_ATTENTION, STATUT_SERIEUX, STATUT_CRITIQUE,
)
from app.utils.mpl_theme import appliquer_police

appliquer_police()   # graduations (créées au dessin) dans la police de l'interface


class RapportTabsMixin:
    """Onglets de rapports (COPIL, catégories, domaines, natures, évolution, métriques)."""

    def create_rapport_copil_tab(self):
        """Onglet COPIL avec sélecteur checkboxes années/trimestres"""
        tab = QWidget()
        mainlayout = QVBoxLayout(tab)

        # ── Sélecteur avec checkboxes ─────────────────────────────────────────
        selectorgroup = QGroupBox("Sélection de la période COPIL")
        # Le titre est dessiné dans le padding (thème global : subcontrol-origin padding) :
        # garder un padding-top suffisant, sinon il chevauche les libellés « Années », « Trimestres »…
        selectorgroup.setStyleSheet("""
            QGroupBox { font-weight: bold; border: 1px solid #475569;
                        border-radius: 4px; margin-top: 4px; padding: 28px 8px 6px 8px; }
            QGroupBox::title { color: #475569; font-size: 11px; }
        """)
        selectorlayout = QHBoxLayout()
        selectorlayout.setContentsMargins(10, 4, 10, 8)
        selectorlayout.setSpacing(20)

        # -- Années (checkboxes) --
        yearcol = QVBoxLayout()
        yearcol.setSpacing(2)
        lbl_year = QLabel("Années :")
        lbl_year.setStyleSheet("font-size: 11px; font-weight: bold; color: #1F4E9C;")
        yearcol.addWidget(lbl_year)

        year_scroll = QScrollArea()
        year_scroll.setWidgetResizable(True)
        year_scroll.setFixedSize(100, 95)
        year_scroll.setStyleSheet("border: 1px solid #ddd; background: white;")
        year_content = QWidget()
        year_content_layout = QVBoxLayout(year_content)
        year_content_layout.setSpacing(1)
        year_content_layout.setContentsMargins(4, 2, 4, 2)

        self.copil_year_checkboxes = []
        current_year = datetime.now().year
        for year in range(current_year, current_year - 6, -1):   # plus récente en haut
            cb = QCheckBox(str(year))
            cb.setStyleSheet("font-size: 11px;")
            cb.setChecked(year == current_year)
            cb.stateChanged.connect(self._copil_update_trimestres)
            year_content_layout.addWidget(cb)
            self.copil_year_checkboxes.append((year, cb))

        year_content_layout.addStretch()
        year_scroll.setWidget(year_content)
        yearcol.addWidget(year_scroll)

        yearbtnlayout = QHBoxLayout()
        yearbtnlayout.setSpacing(4)
        btn_all_y = QPushButton("Tout")
        btn_none_y = QPushButton("Aucun")
        for b in [btn_all_y, btn_none_y]:
            b.setFixedHeight(20)
            b.setStyleSheet("padding: 0px 6px; font-size: 10px;")
            yearbtnlayout.addWidget(b)
        btn_all_y.clicked.connect(lambda: [cb.setChecked(True) for _, cb in self.copil_year_checkboxes])
        btn_none_y.clicked.connect(lambda: [cb.setChecked(False) for _, cb in self.copil_year_checkboxes])
        yearcol.addLayout(yearbtnlayout)
        selectorlayout.addLayout(yearcol)

        # -- Trimestres (checkboxes) --
        trimcol = QVBoxLayout()
        trimcol.setSpacing(2)
        lbl_trim = QLabel("Trimestres :")
        lbl_trim.setStyleSheet("font-size: 11px; font-weight: bold; color: #2F855A;")
        trimcol.addWidget(lbl_trim)

        trim_scroll = QScrollArea()
        trim_scroll.setWidgetResizable(True)
        trim_scroll.setFixedHeight(95)
        trim_scroll.setMinimumWidth(320)
        trim_scroll.setStyleSheet("border: 1px solid #ddd; background: white;")
        self.copil_trim_content = QWidget()
        self.copil_trim_layout = QVBoxLayout(self.copil_trim_content)
        self.copil_trim_layout.setSpacing(1)
        self.copil_trim_layout.setContentsMargins(4, 2, 4, 2)
        trim_scroll.setWidget(self.copil_trim_content)
        self.copil_trim_checkboxes = []
        trimcol.addWidget(trim_scroll)

        trimbtnlayout = QHBoxLayout()
        trimbtnlayout.setSpacing(4)
        btn_all_t = QPushButton("Tout")
        btn_none_t = QPushButton("Aucun")
        for b in [btn_all_t, btn_none_t]:
            b.setFixedHeight(20)
            b.setStyleSheet("padding: 0px 6px; font-size: 10px;")
            trimbtnlayout.addWidget(b)
        btn_all_t.clicked.connect(lambda: [cb.setChecked(True) for _, cb in self.copil_trim_checkboxes])
        btn_none_t.clicked.connect(lambda: [cb.setChecked(False) for _, cb in self.copil_trim_checkboxes])
        trimbtnlayout.addStretch()
        trimcol.addLayout(trimbtnlayout)
        selectorlayout.addLayout(trimcol)

        # -- Domaines (checkboxes, toutes cochées par défaut) --
        domcol = QVBoxLayout()
        domcol.setSpacing(2)
        lbl_dom = QLabel("Domaines :")
        lbl_dom.setStyleSheet("font-size: 11px; font-weight: bold; color: #0F766E;")
        domcol.addWidget(lbl_dom)

        dom_scroll = QScrollArea()
        dom_scroll.setWidgetResizable(True)
        dom_scroll.setFixedHeight(95)
        dom_scroll.setMinimumWidth(180)
        dom_scroll.setStyleSheet("border: 1px solid #ddd; background: white;")
        dom_content = QWidget()
        dom_content_layout = QVBoxLayout(dom_content)
        dom_content_layout.setSpacing(1)
        dom_content_layout.setContentsMargins(4, 2, 4, 2)

        self.copil_domaine_checkboxes = []
        for id_domaine, libelle in self._copil_liste_domaines():
            cb = QCheckBox(libelle)
            cb.setStyleSheet("font-size: 11px;")
            cb.setChecked(True)
            dom_content_layout.addWidget(cb)
            self.copil_domaine_checkboxes.append((id_domaine, libelle, cb))

        dom_content_layout.addStretch()
        dom_scroll.setWidget(dom_content)
        domcol.addWidget(dom_scroll)

        dombtnlayout = QHBoxLayout()
        dombtnlayout.setSpacing(4)
        btn_all_d = QPushButton("Tout")
        btn_none_d = QPushButton("Aucun")
        for b in [btn_all_d, btn_none_d]:
            b.setFixedHeight(20)
            b.setStyleSheet("padding: 0px 6px; font-size: 10px;")
            dombtnlayout.addWidget(b)
        btn_all_d.clicked.connect(lambda: [cb.setChecked(True) for _, _, cb in self.copil_domaine_checkboxes])
        btn_none_d.clicked.connect(lambda: [cb.setChecked(False) for _, _, cb in self.copil_domaine_checkboxes])
        dombtnlayout.addStretch()
        domcol.addLayout(dombtnlayout)
        selectorlayout.addLayout(domcol)

        # -- Bouton Actualiser --
        selectorlayout.addStretch()
        btnrefresh = QPushButton("🔄 Actualiser")
        btnrefresh.setStyleSheet("""
            background: #475569; color: white; font-weight: bold;
            padding: 10px 20px; font-size: 13px; border-radius: 5px;
        """)
        btnrefresh.setFixedHeight(40)
        btnrefresh.setMinimumWidth(140)
        btnrefresh.clicked.connect(lambda: self._copil_refresh_charts(chartarea))
        selectorlayout.addWidget(btnrefresh, alignment=Qt.AlignVCenter)

        selectorgroup.setMaximumHeight(200)
        selectorgroup.setLayout(selectorlayout)

        mainlayout.addWidget(selectorgroup)

        # ── Zone graphiques (scroll) ──────────────────────────────────────────
        chartarea = QScrollArea()
        chartarea.setWidgetResizable(True)
        mainlayout.addWidget(chartarea)

        self.tabs.addTab(tab, "📊 COPIL")

        self._copil_update_trimestres()
        self._copil_refresh_charts(chartarea)

    def _copil_liste_domaines(self):
        """Domaines proposés dans le COPIL : tous ceux de la table (actifs ou non, une ancienne demande peut
        porter un domaine désactivé), puis « Non défini » (id None) pour les demandes sans domaine."""
        lignes = self.data_manager.execute_query(
            "SELECT id_domaine, libelle_domaine FROM domaines ORDER BY libelle_domaine"
        ) or []
        return [(row[0], row[1] or "") for row in lignes] + [(None, "Non défini")]

    def _copil_domaines_selectionnes(self):
        """(identifiants, libellés) des domaines cochés ; (None, []) si tous sont cochés (aucun filtre)."""
        cases = getattr(self, "copil_domaine_checkboxes", [])
        coches = [(id_domaine, libelle) for id_domaine, libelle, cb in cases if cb.isChecked()]
        if len(coches) == len(cases):
            return None, []
        return [c[0] for c in coches], [c[1] for c in coches]

    def _copil_update_trimestres(self):
        """Met à jour les checkboxes trimestres selon les années cochées"""
        # Sauvegarder les trimestres déjà cochés (ex: Q1, Q2...)
        selected_keys = {
            data['q'] for data, cb in self.copil_trim_checkboxes if cb.isChecked()
        }

        # Vider le layout
        while self.copil_trim_layout.count():
            child = self.copil_trim_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self.copil_trim_checkboxes = []

        selected_years = sorted([
            year for year, cb in self.copil_year_checkboxes if cb.isChecked()
        ])

        trim_names = [
            (1, "Jan-Fév-Mar"), (2, "Avr-Mai-Juin"),
            (3, "Juil-Août-Sept"), (4, "Oct-Nov-Déc"),
        ]
        for year in selected_years:
            for q, months in trim_names:
                label = f"T{q} {year}  ({months})"
                cb = QCheckBox(label)
                cb.setStyleSheet("font-size: 11px;")
                cb.setChecked(q in selected_keys)
                self.copil_trim_layout.addWidget(cb)
                self.copil_trim_checkboxes.append(({"label": label, "q": q, "year": year}, cb))

        self.copil_trim_layout.addStretch()

    def create_rapport_sous_categorie_tab(self):
        """Crée l'onglet rapport par sous-catégorie avec filtre par catégorie"""
        tab = QWidget()
        main_layout = QVBoxLayout(tab)

        # Zone de filtre
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("Filtrer par catégorie :"))

        self.combo_filter_categorie = QComboBox()
        self.combo_filter_categorie.addItem("Toutes les catégories", None)

        # Récupérer les catégories disponibles
        query_categories = """
			SELECT DISTINCT COALESCE(cat.libelle_categorie, 'Non défini')
			FROM demandes d
			LEFT JOIN categories cat ON d.id_categorie = cat.id_categorie
			WHERE date(d.date_reception) BETWEEN ? AND ?
			ORDER BY cat.libelle_categorie
		"""

        categories = self.data_manager.execute_query(query_categories, (self.date_debut, self.date_fin))
        if categories:
            for (categorie,) in categories:
                self.combo_filter_categorie.addItem(categorie, categorie)

        # ✅ IMPORTANT : Utiliser currentIndexChanged au lieu de currentTextChanged
        self.combo_filter_categorie.currentIndexChanged.connect(lambda: self.update_sous_categorie_graph())

        filter_layout.addWidget(self.combo_filter_categorie)
        filter_layout.addStretch()

        main_layout.addLayout(filter_layout)

        # Zone pour le graphique
        self.sous_categorie_layout = QVBoxLayout()
        main_layout.addLayout(self.sous_categorie_layout)

        # Générer le graphique initial
        self.update_sous_categorie_graph()

        self.tabs.addTab(tab, "📊 Par sous-catégorie")

    def update_sous_categorie_graph(self):
        """Met à jour le graphique des sous-catégories selon le filtre"""
        # Vider le layout
        while self.sous_categorie_layout.count():
            item = self.sous_categorie_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()

        categorie_filter = self.combo_filter_categorie.currentData()

        # Construire la requête selon le filtre
        if categorie_filter and categorie_filter != 'Toutes les catégories':
            query = """
                SELECT COALESCE(sc.libelle_sous_categorie, 'Non défini') as sous_categorie, COUNT(*) as nombre
                FROM demandes d
                LEFT JOIN sous_categories sc ON d.id_sous_categorie = sc.id_sous_categorie
                LEFT JOIN categories cat ON d.id_categorie = cat.id_categorie
                WHERE date(d.date_reception) BETWEEN ? AND ?
                AND cat.libelle_categorie = ?
                GROUP BY sc.libelle_sous_categorie
                ORDER BY nombre DESC
            """
            results = self.data_manager.execute_query(query, (self.date_debut, self.date_fin, categorie_filter))
        else:
            query = """
                SELECT COALESCE(sc.libelle_sous_categorie, 'Non défini') as sous_categorie, COUNT(*) as nombre
                FROM demandes d
                LEFT JOIN sous_categories sc ON d.id_sous_categorie = sc.id_sous_categorie
                WHERE date(d.date_reception) BETWEEN ? AND ?
                GROUP BY sc.libelle_sous_categorie
                ORDER BY nombre DESC
            """
            results = self.data_manager.execute_query(query, (self.date_debut, self.date_fin))

        if results:
            fig = self._figure_repartition(
                [row[0] for row in results], [row[1] for row in results],
                'Répartition par sous-catégorie', 'Volume par sous-catégorie', 'sous-catégories')
            canvas = FigureCanvas(fig)
            self.sous_categorie_layout.addWidget(canvas)
        else:
            no_data_label = QLabel("Aucune donnée pour cette sélection")
            no_data_label.setStyleSheet("font-size: 14px; color: #999; padding: 50px;")
            no_data_label.setAlignment(Qt.AlignCenter)
            self.sous_categorie_layout.addWidget(no_data_label)

    @theme_rapports
    def _figure_repartition(self, libelles, nombres, titre_anneau, titre_barres, nom_pluriel, hauteur_min=7):
        """Anneau (parts < 2 % et au-delà de 8 regroupées dans « Autres ») + barres horizontales (toutes les
        valeurs, une seule couleur). Commun aux rapports par catégorie et par sous-catégorie."""
        n = len(libelles)
        fig = Figure(figsize=(16, max(hauteur_min, n * 0.4)))   # hauteur selon le nombre de barres

        # Anneau : regroupement pour que les pourcentages des parts fines ne se chevauchent pas
        ax1 = fig.add_subplot(1, 2, 1)
        parts, detail_autres = regrouper_petites_parts(zip(libelles, nombres))
        vals = [nb for _, nb in parts]
        couleurs = couleurs_categorielles(len(vals), avec_autres=bool(detail_autres))
        wedges, _, autotexts = anneau(ax1, vals, couleurs, autopct='%1.1f%%')

        # Petites parts (< 6 %) consécutives : pourcentage alterné dans l'anneau / à l'extérieur
        total_parts = sum(vals) or 1
        dehors = False
        for wedge, autotext, nb in zip(wedges, autotexts, vals):
            if nb * 100.0 / total_parts >= 6:
                dehors = False
                continue
            if dehors:
                angle = np.deg2rad((wedge.theta1 + wedge.theta2) / 2)
                autotext.set_position((1.14 * np.cos(angle), 1.14 * np.sin(angle)))
                autotext.set_color(ENCRE_2)
                autotext.set_fontsize(8)
            dehors = not dehors

        legende = [f"{lib} ({nb})" for lib, nb in parts]
        if detail_autres:
            legende[-1] = f"{LIBELLE_AUTRES} ({vals[-1]}) : {len(detail_autres)} {nom_pluriel}"
        ax1.legend(wedges, legende, loc='upper left', bbox_to_anchor=(-0.42, 1.0),
                   fontsize=8, handlelength=0.9, handleheight=0.9)
        ax1.set_title(titre_anneau)

        # Barres horizontales : toutes les valeurs, une seule série = une seule couleur
        ax2 = fig.add_subplot(1, 2, 2)
        positions = range(n)
        ax2.barh(positions, nombres, height=0.62, color=COULEUR_SERIE)
        ax2.set_yticks(list(positions))
        ax2.set_yticklabels(libelles)
        ax2.invert_yaxis()
        marge = max(nombres) * 0.01
        for i, nombre in enumerate(nombres):
            etiquette_valeur(ax2, nombre + marge, i, str(nombre), va='center', fontsize=8)
        ax2.set_xlabel('Nombre de demandes')
        ax2.set_title(titre_barres)
        finaliser_axes(ax2, grille='x')
        ax2.tick_params(axis='y', labelsize=8, colors=ENCRE)

        fig.tight_layout(pad=2.0)
        return fig

    def create_rapport_categorie_tab(self):
        """Crée l'onglet rapport par catégorie"""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        query = """
            SELECT COALESCE(cat.libelle_categorie, 'Non défini') as categorie, COUNT(*) as nombre
            FROM demandes d
            LEFT JOIN categories cat ON d.id_categorie = cat.id_categorie
            WHERE date(d.date_reception) BETWEEN ? AND ?
            GROUP BY cat.libelle_categorie
            ORDER BY nombre DESC
        """
        results = self.data_manager.execute_query(query, (self.date_debut, self.date_fin))

        if results:
            fig = self._figure_repartition(
                [row[0] for row in results], [row[1] for row in results],
                'Répartition par catégorie', 'Volume par catégorie', 'catégories', hauteur_min=7)
            canvas = FigureCanvas(fig)
            layout.addWidget(canvas)
        else:
            no_data_label = QLabel("Aucune donnée disponible pour cette période")
            no_data_label.setStyleSheet("font-size: 14px; color: #999; padding: 50px;")
            no_data_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(no_data_label)

        self.tabs.addTab(tab, "📂 Par catégorie")

    @theme_rapports
    def create_rapport_domaine_tab(self):
        """Crée l'onglet rapport par domaine"""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        query = """
            SELECT COALESCE(dom.libelle_domaine, 'Non défini') as domaine,
                   COUNT(*) as total,
                   SUM(CASE WHEN et.libelle_etat = 'Traitée' THEN 1 ELSE 0 END) as realisees,
                   SUM(CASE WHEN et.libelle_etat LIKE '%En cours%' THEN 1 ELSE 0 END) as encours,
                   SUM(CASE WHEN et.libelle_etat = 'À étudier' THEN 1 ELSE 0 END) as aetudier
            FROM demandes d
            LEFT JOIN domaines dom ON d.id_domaine = dom.id_domaine
            LEFT JOIN etats et ON d.id_etat = et.id_etat
            WHERE date(d.date_reception) BETWEEN ? AND ?
            GROUP BY dom.libelle_domaine
            ORDER BY total DESC
        """
        results = self.data_manager.execute_query(query, (self.date_debut, self.date_fin))

        if results:
            fig = Figure(figsize=(14, 6))
            ax = fig.add_subplot(111)

            domaines  = [row[0] for row in results]
            realisees = [row[2] for row in results]
            encours   = [row[3] for row in results]
            aetudier  = [row[4] for row in results]

            x = list(range(len(domaines)))
            width = 0.56
            segments = [
                ('Réalisées', realisees, STATUT_BON),
                ('En cours', encours, STATUT_EN_COURS),
                ('À étudier', aetudier, STATUT_ATTENTION),
            ]
            bas = [0] * len(domaines)
            seuil_etiquette = max([r + e + a for r, e, a in zip(realisees, encours, aetudier)] or [0]) * 0.03
            for libelle, valeurs, couleur in segments:
                ax.bar(x, valeurs, width, bottom=bas, label=libelle, color=couleur,
                       edgecolor=FOND, linewidth=1.5)          # séparation blanche entre segments
                for i, (v, b) in enumerate(zip(valeurs, bas)):
                    if v > 0 and v >= seuil_etiquette:   # segment trop fin : chiffre omis (total au-dessus)
                        ax.text(i, b + v / 2, str(v), ha='center', va='center',
                                fontweight='semibold', fontsize=9, color=couleur_texte_sur(couleur))
                bas = [b + v for b, v in zip(bas, valeurs)]

            marge = max(bas) * 0.015 if bas and max(bas) else 0.3
            for i, total in enumerate(bas):
                etiquette_valeur(ax, i, total + marge, str(total), ha='center', va='bottom', color=ENCRE)

            ax.set_ylabel('Nombre de demandes')
            ax.set_title('Situation des demandes par domaine')
            ax.set_xticks(x)
            ax.set_xticklabels(domaines, rotation=45, ha='right')
            ax.legend(loc='upper right', ncol=3, handlelength=0.9, handleheight=0.9)
            finaliser_axes(ax, grille='y')
            ax.tick_params(axis='x', colors=ENCRE)

            fig.tight_layout()
            canvas = FigureCanvas(fig)
            layout.addWidget(canvas)
        else:
            no_data_label = QLabel("Aucune donnée disponible")
            no_data_label.setStyleSheet("font-size: 14px; color: #999;")
            no_data_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(no_data_label)

        self.tabs.addTab(tab, "🏢 Par domaine")

    @theme_rapports
    def create_rapport_nature_tab(self):
        """Crée l'onglet rapport par nature"""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        query = """
            SELECT 
                COALESCE(n.libelle_nature, 'Non défini') as nature,
                COUNT(*) as nombre
            FROM demandes d
            LEFT JOIN natures n ON d.id_nature = n.id_nature
            WHERE date(d.date_reception) BETWEEN ? AND ?
            GROUP BY n.libelle_nature
            ORDER BY nombre DESC
        """

        results = self.data_manager.execute_query(query, (self.date_debut, self.date_fin))

        if results:
            fig = Figure(figsize=(10, 6))
            ax = fig.add_subplot(111)

            natures = [row[0][:30] for row in results]
            nombres = [row[1] for row in results]

            positions = list(range(len(natures)))
            epaisseur = 0.56 if len(natures) > 4 else 0.32    # peu de natures : barres fines, pas des pavés
            bars = ax.barh(positions, nombres, height=epaisseur, color=COULEUR_SERIE)
            ax.set_yticks(positions)
            ax.set_yticklabels(natures)
            marge = max(nombres) * 0.01
            for bar in bars:
                width = bar.get_width()
                etiquette_valeur(ax, width + marge, bar.get_y() + bar.get_height() / 2,
                                 f'{int(width)}', ha='left', va='center')

            ax.set_xlabel('Nombre de demandes')
            ax.set_title('Répartition par nature')
            ax.invert_yaxis()
            finaliser_axes(ax, grille='x')
            ax.tick_params(axis='y', colors=ENCRE)

            fig.tight_layout()

            canvas = FigureCanvas(fig)
            # toolbar = NavigationToolbar(canvas, tab)

            # layout.addWidget(toolbar)
            layout.addWidget(canvas)
        else:
            no_data_label = QLabel("Aucune donnée disponible")
            no_data_label.setStyleSheet("font-size: 14px; color: #999;")
            no_data_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(no_data_label)

        self.tabs.addTab(tab, "🔍 Par nature")

    @theme_rapports
    def create_rapport_evolution_tab(self):
        """Crée l'onglet évolutions"""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        query = """
            SELECT COALESCE(et.libelle_etat, 'Non défini') as etat, COUNT(*) as nombre
            FROM demandes d
            LEFT JOIN etats et ON d.id_etat = et.id_etat
            LEFT JOIN natures n ON d.id_nature = n.id_nature
            WHERE date(d.date_reception) BETWEEN ? AND ?
            AND n.libelle_nature = 'Evolution'
            GROUP BY et.libelle_etat
            ORDER BY nombre DESC
        """
        results = self.data_manager.execute_query(query, (self.date_debut, self.date_fin))

        if results:
            fig = Figure(figsize=(10, 6))
            ax = fig.add_subplot(111)

            etats = [row[0] for row in results]
            nombres = [row[1] for row in results]

            # Couleurs par état (statuts) — Annulée en rouge
            colors = []
            for e in etats:
                if 'nnul' in e:          # Annulée / Annulé
                    colors.append(STATUT_CRITIQUE)
                elif 'Réalis' in e or 'Traité' in e or 'Traite' in e:
                    colors.append(STATUT_BON)
                elif 'Ferm' in e:
                    colors.append(STATUT_BON_FONCE)
                elif 'cours' in e:
                    colors.append(STATUT_EN_COURS)
                else:
                    colors.append(STATUT_ATTENTION)

            # autopct personnalisé : affiche % ET nombre
            def make_autopct(values):
                def autopct(pct):
                    absolute = round(pct / 100. * sum(values))
                    return f'{pct:.1f}%\n({absolute})'
                return autopct

            wedges, texts, autotexts = anneau(ax, nombres, colors, autopct=make_autopct(nombres),
                                              libelle_centre='évolutions')

            # Légende externe avec état + nombre
            ax.legend(
                wedges,
                [f"{e} ({n})" for e, n in zip(etats, nombres)],
                loc='upper left',
                bbox_to_anchor=(-0.25, 1.0),
                handlelength=0.9, handleheight=0.9,
            )

            ax.set_title('État des évolutions demandées')
            fig.tight_layout(pad=2.0)

            canvas = FigureCanvas(fig)
            layout.addWidget(canvas)
        else:
            no_data_label = QLabel("Aucune évolution trouvée pour cette période")
            no_data_label.setStyleSheet("font-size: 14px; color: #999;")
            no_data_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(no_data_label)

        self.tabs.addTab(tab, "📈 Évolutions")

    @theme_rapports
    def create_rapport_metriques_tab(self):
        """Crée l'onglet métriques de délais"""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        # REQUÊTE 1 : Stats globales (calcul central : voir get_metriques_periode)
        metriques = self.data_manager.get_metriques_periode(self.date_debut, self.date_fin)

        # REQUÊTE 2 : Délais par domaine — alignée sur le même critère (état)
        query_domaine = """
            SELECT
                COALESCE(dom.libelle_domaine, 'Non défini') as domaine,
                COUNT(*) as nombre,
                ROUND(AVG(
                    CASE WHEN d.date_traitement IS NOT NULL
                         AND julianday(d.date_traitement) >= julianday(d.date_reception)
                    THEN julianday(d.date_traitement) - julianday(d.date_reception)
                    ELSE NULL END
                ), 1) as delai_moyen
            FROM demandes d
            LEFT JOIN domaines dom ON d.id_domaine = dom.id_domaine
            LEFT JOIN etats et ON d.id_etat = et.id_etat
            WHERE date(d.date_reception) BETWEEN ? AND ?
              AND (et.libelle_etat LIKE 'Trait%' OR et.libelle_etat LIKE 'Ferm%')
            GROUP BY dom.libelle_domaine
            ORDER BY nombre DESC
        """
        results = self.data_manager.execute_query(query_domaine, (self.date_debut, self.date_fin))

        # REQUÊTE 3 : Distribution des délais — alignée sur le même critère (état)
        query_distrib = """
            SELECT
            COALESCE(
                MAX(
                    CAST(julianday(d.date_traitement) - julianday(d.date_reception) AS INTEGER),
                    0
                ),
                0
            ) as delai_jours
        FROM demandes d
        LEFT JOIN etats et ON d.id_etat = et.id_etat
        WHERE date(d.date_reception) BETWEEN ? AND ?
          AND (et.libelle_etat LIKE 'Trait%' OR et.libelle_etat LIKE 'Ferm%')
        """
        distrib = self.data_manager.execute_query(query_distrib, (self.date_debut, self.date_fin))

        if metriques and results:
            total        = metriques['total']
            delai_moy    = metriques['delai_moyen'] if metriques['delai_moyen'] is not None else 0
            nb_realisees = metriques['realisees']

            fig = Figure(figsize=(14, 8))

            # Disposition : bande d'indicateurs compacte en haut à gauche, distribution dessous,
            # délais par domaine sur toute la hauteur à droite.
            gs = fig.add_gridspec(2, 2, height_ratios=[0.5, 1])

            # --- KPIs : une ligne de tuiles compactes (chiffre + libellé discret) ---
            ax1 = fig.add_subplot(gs[0, 0])
            ax1.axis('off')
            taux = f"{nb_realisees / total * 100:.1f}%" if total > 0 else "0%"
            delai = f"{delai_moy:.1f} j" if delai_moy > 0 else "N/A"
            tuiles = [
                ("Total demandes", f"{total}"),
                ("Réalisées", f"{nb_realisees}"),
                ("En cours", f"{metriques['en_cours']}"),
                ("Taux de réalisation", taux),
                ("Délai moyen", delai),
            ]
            # Une seule case, un indicateur par ligne : libellé à gauche, valeur alignée à droite,
            # lignes séparées par un trait fin
            x_case, largeur_case, y0, hauteur = 0.0, 0.62, 0.16, 0.82
            ax1.add_patch(FancyBboxPatch((x_case, y0), largeur_case, hauteur,
                                         boxstyle='round,pad=0,rounding_size=0.03',
                                         transform=ax1.transAxes, facecolor='#F8FAFC',
                                         edgecolor=GRILLE, linewidth=1))
            pas = hauteur / len(tuiles)
            for k, (libelle, valeur) in enumerate(tuiles):
                y = y0 + hauteur - (k + 0.5) * pas
                if k:
                    y_trait = y0 + hauteur - k * pas
                    ax1.plot([x_case + 0.02, x_case + largeur_case - 0.02], [y_trait, y_trait],
                             transform=ax1.transAxes, color=GRILLE, linewidth=0.8)
                ax1.text(x_case + 0.03, y, libelle, transform=ax1.transAxes, fontsize=10,
                         color=ENCRE_2, va='center')
                ax1.text(x_case + largeur_case - 0.03, y, valeur, transform=ax1.transAxes, fontsize=11,
                         fontweight='bold', color=ENCRE, va='center', ha='right')
            ax1.text(0.0, 0.0, f"Hors calcul : demandes annulées, archivées, hors assistance ou non applicables "
                               f"({metriques['hors_calcul']})",
                     transform=ax1.transAxes, ha='left', va='bottom', fontsize=8, color=ENCRE_2, wrap=True)
            ax1.set_title('Indicateurs')

            # --- Délais par domaine ---
            ax2 = fig.add_subplot(gs[:, 1])
            domaines = [row[0][:30] for row in results]
            nombres  = [row[1] for row in results]
            delais   = [row[2] if row[2] is not None else 0 for row in results]
            colors   = [STATUT_CRITIQUE if d > 15 else STATUT_SERIEUX if d > 7 else STATUT_BON for d in delais]
            positions = list(range(len(domaines)))
            bars = ax2.barh(positions, delais, height=0.56, color=colors)
            ax2.set_yticks(positions)
            ax2.set_yticklabels(domaines)
            if delai_moy > 0:
                ax2.axvline(x=delai_moy, color=ENCRE, linestyle='-', linewidth=1.2)
            for bar, delai_d, nb in zip(bars, delais, nombres):
                width = bar.get_width()
                etiquette_valeur(ax2, max(width + 0.2, 0.3), bar.get_y() + bar.get_height() / 2,
                                 f'{delai_d:.1f} j  ({nb} dem.)', ha='left', va='center',
                                 bbox=dict(facecolor=FOND, edgecolor='none', pad=1.5))
            ax2.set_xlabel('Délai moyen (jours)')
            ax2.set_title('Délais moyens de traitement par domaine')
            ax2.invert_yaxis()
            # Légende : seuils de couleur + ligne du délai moyen
            poignees = [Patch(color=STATUT_BON, label='≤ 7 j'), Patch(color=STATUT_SERIEUX, label='8 à 15 j'),
                        Patch(color=STATUT_CRITIQUE, label='> 15 j')]
            if delai_moy > 0:
                poignees.append(Line2D([0], [0], color=ENCRE, linewidth=1.2, label=f'Délai moyen {delai_moy:.1f} j'))
            ax2.legend(handles=poignees, loc='upper center', bbox_to_anchor=(0.5, -0.09), ncol=len(poignees),
                       handlelength=1.2)
            finaliser_axes(ax2, grille='x')
            ax2.tick_params(axis='y', colors=ENCRE)

            # --- Distribution des délais ---
            ax3 = fig.add_subplot(gs[1, 0])
            if distrib:
                delais_list = [row[0] if row[0] is not None else 0 for row in distrib]
                if delais_list:
                    n_bins = min(20, len(set(delais_list)))
                    counts, bins, patches = ax3.hist(
                        delais_list, bins=n_bins,
                        color=COULEUR_SERIE, edgecolor=FOND, linewidth=1
                    )
                    for count, patch in zip(counts, patches):
                        if count > 0:
                            etiquette_valeur(ax3, patch.get_x() + patch.get_width() / 2,
                                             patch.get_height() + 0.1, str(int(count)),
                                             ha='center', va='bottom', fontsize=8)
                    ax3.set_xlabel('Délai (jours)')
                    ax3.set_ylabel('Nombre de demandes')
                    ax3.set_title(f'Distribution des délais ({len(delais_list)} demandes traitées)', fontsize=12)
                    finaliser_axes(ax3, grille='y')

            fig.tight_layout()
            canvas = FigureCanvas(fig)
            layout.addWidget(canvas)
        else:
            no_data_label = QLabel("Données insuffisantes pour calculer les métriques")
            no_data_label.setStyleSheet("font-size: 14px; color: #999;")
            no_data_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(no_data_label)

        self.tabs.addTab(tab, "Métriques")
