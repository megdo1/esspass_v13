"""Regroupement des petites parts des camemberts dans « Autres » (rapport par sous-catégorie)."""

from app.logic.regroupement_parts import regrouper_petites_parts


def test_petites_parts_regroupees_dans_autres():
    lignes = [("A", 50), ("B", 30), ("C", 10)] + [(f"p{i}", 1) for i in range(10)]   # total 100
    parts, detail = regrouper_petites_parts(lignes)
    assert parts == [("A", 50), ("B", 30), ("C", 10), ("Autres", 10)]
    assert len(detail) == 10 and sum(n for _, n in detail) == 10


def test_toutes_les_parts_au_dessus_du_seuil_sans_autres():
    parts, detail = regrouper_petites_parts([("B", 40), ("A", 60)])
    assert parts == [("A", 60), ("B", 40)] and detail == []


def test_une_seule_petite_part_garde_son_libelle():
    parts, detail = regrouper_petites_parts([("A", 97), ("B", 3)])
    assert parts == [("A", 97), ("B", 3)] and detail == []


def test_au_plus_max_parts_nommees():
    lignes = [(f"s{i}", 10) for i in range(12)]          # 12 parts de 8,3 %, toutes au-dessus du seuil
    parts, detail = regrouper_petites_parts(lignes, max_parts=8)
    assert len(parts) == 9 and parts[-1] == ("Autres", 40) and len(detail) == 4


def test_toutes_les_parts_de_autres_sont_sous_le_seuil_ou_hors_limite():
    lignes = [("A", 70)] + [(f"p{i}", 2) for i in range(15)]
    parts, detail = regrouper_petites_parts(lignes, seuil_pct=4)
    total = sum(n for _, n in lignes)
    assert sum(n for _, n in parts) == total                 # rien ne se perd
    assert all(n * 100 / total < 4 for _, n in detail)


def test_valeurs_vides_ou_nulles():
    assert regrouper_petites_parts([]) == ([], [])
    assert regrouper_petites_parts([("A", 0)]) == ([], [])
