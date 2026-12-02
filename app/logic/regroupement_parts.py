"""Regroupement des petites parts d'un camembert dans « Autres » (sans Qt ni matplotlib).

Des parts trop fines côte à côte font se chevaucher les pourcentages affichés : on ne garde que les parts
assez grosses (seuil en %) et au plus `max_parts` parts nommées ; le reste est cumulé dans « Autres ».
"""

LIBELLE_AUTRES = "Autres"


def regrouper_petites_parts(lignes, seuil_pct=2.0, max_parts=8, libelle_autres=LIBELLE_AUTRES):
    """Regroupe les petites valeurs.

    `lignes` : itérable de (libellé, nombre). Renvoie (parts, detail_autres) :
    - parts : [(libellé, nombre)] triées par nombre décroissant, avec en dernier (libelle_autres, total) si besoin ;
    - detail_autres : [(libellé, nombre)] regroupées dans « Autres » (vide si aucune).
    Une seule petite valeur restante n'est pas renommée « Autres » : elle garde son libellé.
    """
    lignes = sorted(((lib, n) for lib, n in lignes if n), key=lambda x: x[1], reverse=True)
    total = sum(n for _, n in lignes)
    if not total:
        return [], []

    gardees = []
    reste = []
    for lib, n in lignes:
        if len(gardees) < max_parts and n * 100.0 / total >= seuil_pct:
            gardees.append((lib, n))
        else:
            reste.append((lib, n))

    if len(reste) == 1:
        return gardees + reste, []
    if reste:
        return gardees + [(libelle_autres, sum(n for _, n in reste))], reste
    return gardees, []
