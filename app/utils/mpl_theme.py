"""Thème graphique des rapports (matplotlib) : style sobre et actuel, commun à tous les graphiques des rapports.

- Palette catégorielle de 8 couleurs dans un ordre fixe (validée daltonisme) ; au-delà, regrouper dans « Autres » (gris).
- Une seule série = une seule couleur (pas d'arc-en-ciel sur des barres d'un même indicateur).
- Statuts (réalisé, en cours, à étudier, annulé / délais) : couleurs réservées, toujours avec une légende.
- Axes discrets : pas de cadre haut/droite, graduations sans tirets, grille fine sur l'axe des valeurs seulement.
- Camemberts en anneau avec séparation blanche et total au centre.

Le thème s'applique pendant la construction (`@theme_rapports`) ; les graduations, créées au dessin, sont réglées
explicitement par `finaliser_axes`. Seule la police est fixée globalement (`appliquer_police`).
"""

import functools

import matplotlib as mpl

# Encres et fonds (charte de l'application, voir app/styles/style.css)
ENCRE = "#1E293B"
ENCRE_2 = "#64748B"
GRILLE = "#E7EAEE"
AXE = "#CBD5E1"
FOND = "#FFFFFF"
ENCRE_SUR_CLAIR = "#0B0B0B"

# Palette catégorielle (ordre fixe : l'ordre fait la sûreté daltonisme, ne pas le permuter)
SERIES = ["#257DE0", "#F47230", "#00B894", "#F2A600", "#EE7FAC", "#008A17", "#6A4CE2", "#EC4647"]
GRIS_AUTRES = "#C2C8D0"
COULEUR_SERIE = SERIES[0]

# Statuts (réservés, jamais utilisés comme couleur de série)
STATUT_BON = "#0AAC23"
STATUT_BON_FONCE = "#006C10"     # réalisé et clos (Fermée), à côté de STATUT_BON
STATUT_ATTENTION = "#FBB315"
STATUT_SERIEUX = "#F18A59"
STATUT_CRITIQUE = "#DC3C3D"
STATUT_EN_COURS = "#257DE0"

_FONDS_CLAIRS = {SERIES[3].upper(), STATUT_ATTENTION.upper(), GRIS_AUTRES.upper(), SERIES[4].upper()}

POLICE = ["Segoe UI", "DejaVu Sans", "Arial", "sans-serif"]

RC_RAPPORTS = {
    "font.family": "sans-serif",
    "font.sans-serif": POLICE,
    "font.size": 10,
    "text.color": ENCRE,
    "axes.facecolor": FOND,
    "axes.edgecolor": AXE,
    "axes.linewidth": 0.8,
    "axes.labelcolor": ENCRE_2,
    "axes.labelsize": 10,
    "axes.labelweight": "normal",
    "axes.titlesize": 13,
    "axes.titleweight": "semibold",
    "axes.titlelocation": "left",
    "axes.titlepad": 12,
    "axes.titlecolor": ENCRE,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.axisbelow": True,
    "axes.grid": False,
    "axes.prop_cycle": mpl.cycler(color=SERIES),
    "grid.color": GRILLE,
    "grid.linewidth": 0.8,
    "grid.linestyle": "-",
    "legend.frameon": False,
    "legend.fontsize": 9,
    "figure.facecolor": FOND,
    "savefig.facecolor": FOND,
    "patch.linewidth": 0,
}


def appliquer_police():
    """Police de l'interface (Segoe UI) pour les textes créés au dessin (graduations)."""
    mpl.rcParams["font.family"] = "sans-serif"
    mpl.rcParams["font.sans-serif"] = POLICE + [p for p in mpl.rcParams["font.sans-serif"] if p not in POLICE]


def theme_rapports(fonction):
    """Décorateur : construit le graphique sous le thème des rapports."""
    @functools.wraps(fonction)
    def enveloppe(*args, **kwargs):
        with mpl.rc_context(RC_RAPPORTS):
            return fonction(*args, **kwargs)
    return enveloppe


def couleur_texte_sur(fond):
    """Blanc sur les fonds soutenus, quasi-noir sur les fonds clairs (jaune, gris, rose)."""
    return ENCRE_SUR_CLAIR if str(fond).upper() in _FONDS_CLAIRS else "#FFFFFF"


def couleurs_categorielles(n, avec_autres=False):
    """n couleurs dans l'ordre fixe de la palette ; la dernière en gris si c'est « Autres »."""
    couleurs = [SERIES[i % len(SERIES)] for i in range(n)]
    if avec_autres and n:
        couleurs[-1] = GRIS_AUTRES
    return couleurs


def finaliser_axes(ax, grille=None):
    """Graduations discrètes (sans tirets, gris) et grille fine sur l'axe des valeurs ('x' ou 'y')."""
    ax.tick_params(axis="both", which="both", length=0, colors=ENCRE_2, labelsize=9, pad=6)
    if grille:
        ax.grid(axis=grille, color=GRILLE, linewidth=0.8, linestyle="-")
        ax.set_axisbelow(True)
        if grille == "y":
            ax.spines["left"].set_visible(False)
        else:
            ax.spines["bottom"].set_visible(False)


def etiquette_valeur(ax, x, y, texte, **kwargs):
    """Valeur posée au bout d'une barre, en encre secondaire."""
    options = dict(fontsize=9, color=ENCRE_2, fontweight="semibold")
    options.update(kwargs)
    return ax.text(x, y, texte, **options)


def anneau(ax, valeurs, couleurs, autopct="%1.0f%%", total_centre=True, libelle_centre="demandes",
           seuil_pct_affiche=0, **kwargs):
    """Camembert en anneau : séparations blanches, pourcentages dans l'anneau, total au centre.

    `seuil_pct_affiche` : sous ce pourcentage, le pourcentage n'est pas écrit dans la part.
    Renvoie (wedges, texts, autotexts) comme `ax.pie`.
    """
    options = dict(
        startangle=90, counterclock=False, colors=couleurs, autopct=autopct, pctdistance=0.79,
        wedgeprops=dict(width=0.42, edgecolor=FOND, linewidth=2),
        textprops=dict(fontsize=9, color=ENCRE),
    )
    options.update(kwargs)
    wedges, texts, autotexts = ax.pie(valeurs, **options)
    total = sum(valeurs) or 1
    for wedge, autotext, valeur in zip(wedges, autotexts, valeurs):
        autotext.set_color(couleur_texte_sur(_hex(wedge.get_facecolor())))
        autotext.set_fontweight("semibold")
        autotext.set_fontsize(9)
        if valeur * 100.0 / total < seuil_pct_affiche:
            autotext.set_text("")
    if total_centre:
        ax.text(0, 0.07, f"{sum(valeurs)}", ha="center", va="center", fontsize=20, fontweight="bold", color=ENCRE)
        ax.text(0, -0.15, libelle_centre, ha="center", va="center", fontsize=9, color=ENCRE_2)
    ax.set_aspect("equal")
    return wedges, texts, autotexts


def _hex(rgba):
    r, g, b = (int(round(c * 255)) for c in rgba[:3])
    return f"#{r:02X}{g:02X}{b:02X}"
