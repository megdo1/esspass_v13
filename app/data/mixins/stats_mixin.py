"""Indicateurs et statistiques du tableau de bord."""

from typing import Dict, List, Optional, Tuple


class StatsMixin:
    """Indicateurs et statistiques du tableau de bord."""

    # Définition des indicateurs de période (écran Métriques, export Excel) :
    #  - réalisées  = Traitée + Fermée
    #  - en cours   = À étudier + En cours de traitement
    #  - hors calcul = demandes qui ne sont ni réalisées ni "à réaliser" : exclues de TOUS les indicateurs
    ETATS_REALISES = ("Traitée", "Fermée")
    ETAT_A_ETUDIER = "À étudier"
    ETAT_EN_COURS_TRAITEMENT = "En cours de traitement"
    ETATS_HORS_CALCUL = ("Archivée", "Annulée", "Hors assistance", "Non applicable")
    # États pour lesquels une demande n'a plus à être affectée (clôturée, traitée, archivée ou annulée) :
    # la tuile « Demandes non affectées » ne les compte pas. Les autres états (À étudier, En cours de
    # traitement, Hors assistance, Non applicable) restent comptés.
    ETATS_NON_A_AFFECTER = ("Archivée", "Annulée", "Fermée", "Traitée")

    def get_metriques_periode(self, date_debut: str, date_fin: str) -> Optional[Dict]:
        """
        Indicateurs clés des demandes REÇUES entre date_debut et date_fin (bornes incluses).

        Les demandes Archivée / Annulée / Hors assistance / Non applicable sont exclues du total,
        du taux de réalisation et du délai moyen ; leur nombre est restitué dans 'hors_calcul'.
        Retourne None en cas d'erreur SQL.
        """
        hors = ", ".join("?" for _ in self.ETATS_HORS_CALCUL)
        reals = ", ".join("?" for _ in self.ETATS_REALISES)
        query = f"""
            SELECT
                SUM(CASE WHEN COALESCE(et.libelle_etat, '') NOT IN ({hors}) THEN 1 ELSE 0 END),
                SUM(CASE WHEN et.libelle_etat IN ({reals}) THEN 1 ELSE 0 END),
                SUM(CASE WHEN et.libelle_etat = ? THEN 1 ELSE 0 END),
                SUM(CASE WHEN et.libelle_etat = ? THEN 1 ELSE 0 END),
                SUM(CASE WHEN COALESCE(et.libelle_etat, '') IN ({hors}) THEN 1 ELSE 0 END),
                ROUND(AVG(CASE WHEN COALESCE(et.libelle_etat, '') NOT IN ({hors})
                                AND d.date_traitement IS NOT NULL
                                AND julianday(d.date_traitement) >= julianday(d.date_reception)
                          THEN julianday(d.date_traitement) - julianday(d.date_reception)
                          ELSE NULL END), 1)
            FROM demandes d
            LEFT JOIN etats et ON d.id_etat = et.id_etat
            WHERE date(d.date_reception) BETWEEN ? AND ?
        """
        params = (*self.ETATS_HORS_CALCUL, *self.ETATS_REALISES, self.ETAT_A_ETUDIER,
                  self.ETAT_EN_COURS_TRAITEMENT, *self.ETATS_HORS_CALCUL, *self.ETATS_HORS_CALCUL,
                  date_debut, date_fin)
        rows = self._execute_query(query, params)
        if not rows:
            return None
        total, realisees, a_etudier, en_traitement, hors_calcul, delai = rows[0]
        total, realisees = total or 0, realisees or 0
        a_etudier, en_traitement, hors_calcul = a_etudier or 0, en_traitement or 0, hors_calcul or 0
        return {
            "total": total,
            "realisees": realisees,
            "a_etudier": a_etudier,
            "en_cours_traitement": en_traitement,
            "en_cours": a_etudier + en_traitement,
            "hors_calcul": hors_calcul,
            "delai_moyen": delai,
            "taux": round(realisees / total * 100, 1) if total else 0.0,
        }

    def get_nb_jours(self) -> int:
        """Récupère le nombre total de demandes"""
        query = "select CAST(valeur AS INTEGER) from parametres_app where cle='mail_days'"
        results = self._execute_query(query)

        if results and len(results) > 0:
            return results[0][0]
        return 0

    def get_total_demandes(self) -> int:
        """Récupère le nombre total de demandes"""
        query = "SELECT COUNT(*) FROM demandes"
        results = self._execute_query(query)

        if results and len(results) > 0:
            return results[0][0]
        return 0

    # ------------------------------------------------------------------ tuiles du tableau de bord
    # Une seule définition par tuile : le compteur (COUNT) et le filtre du tableau (liste des id) utilisent la
    # même condition, ils ne peuvent donc pas diverger.
    TUILES = ('recentes', 'non_affectees', 'a_etudier', 'mes_demandes')

    def _id_utilisateur_mes_demandes(self, id_utilisateur=None):
        """Identifiant pour « Mes demandes » : entier, dict utilisateur (clé 'id') ou None (= utilisateur connecté)."""
        if id_utilisateur is None:
            id_utilisateur = self.get_current_user()
        if isinstance(id_utilisateur, dict):
            id_utilisateur = id_utilisateur.get('id')
        if id_utilisateur is None or id_utilisateur == '-1':
            return None
        return id_utilisateur

    def _sql_tuile(self, cle: str, id_utilisateur=None) -> Optional[Tuple[str, tuple]]:
        """(FROM … WHERE …, paramètres) des demandes comptées par une tuile ; None si rien à compter
        (« Mes demandes » sans utilisateur connu). Alias de la table des demandes : d."""
        if cle == 'recentes':
            # Demandes reçues dans les dernières 24h
            return "FROM demandes d WHERE d.date_reception >= datetime('now', '-1 day')", ()
        if cle == 'non_affectees':
            # Sans responsable, hors Archivée, Annulée, Fermée et Traitée (plus rien à affecter). Les autres
            # états (À étudier, En cours de traitement, Hors assistance, Non applicable) restent comptés.
            masques = ", ".join("?" for _ in self.ETATS_NON_A_AFFECTER)
            return (f"""FROM demandes d LEFT JOIN etats e ON d.id_etat = e.id_etat
                        WHERE d.id_responsable IS NULL AND COALESCE(e.libelle_etat, '') NOT IN ({masques})""",
                    tuple(self.ETATS_NON_A_AFFECTER))
        if cle == 'a_etudier':
            return "FROM demandes d JOIN etats e ON d.id_etat = e.id_etat WHERE e.libelle_etat = 'À étudier'", ()
        if cle == 'mes_demandes':
            ident = self._id_utilisateur_mes_demandes(id_utilisateur)
            if ident is None:
                return None
            return ("""FROM demandes d INNER JOIN etats e ON e.id_etat = d.id_etat
                       WHERE e.libelle_etat IN ('À étudier', 'En cours de traitement') AND d.id_responsable = ?""",
                    (ident,))
        raise ValueError(f"Tuile inconnue : {cle}")

    def _compter_tuile(self, cle: str, id_utilisateur=None) -> int:
        sql = self._sql_tuile(cle, id_utilisateur)
        if sql is None:
            return 0
        results = self._execute_query("SELECT COUNT(*) " + sql[0], sql[1])
        if results and len(results) > 0:
            return results[0][0]
        return 0

    def get_ids_tuile(self, cle: str) -> Optional[set]:
        """Identifiants des demandes comptées par la tuile `cle` (filtre du tableau) ; None en cas d'erreur."""
        sql = self._sql_tuile(cle)
        if sql is None:
            return set()
        lignes = self._execute_query("SELECT d.id_demande " + sql[0], sql[1])
        return None if lignes is None else {r[0] for r in lignes}

    def get_demandes_recentes(self) -> int:
        """Compte les demandes reçues dans les dernières 24h"""
        return self._compter_tuile('recentes')

    def get_demandes_non_affectees(self) -> int:
        """Compte les demandes sans responsable qui restent à affecter.

        Exclut les demandes Archivée, Annulée, Fermée et Traitée (plus rien à affecter). Pour retrouver ce
        nombre dans le tableau, filtrer « responsable vide » en écartant aussi ces états.
        """
        return self._compter_tuile('non_affectees')

    def get_demandes_a_etudier(self) -> int:
        """Compte les demandes avec état 'À étudier'"""
        return self._compter_tuile('a_etudier')

    def get_mes_demandes(self, id_utilisateur: int = None) -> int:
        """Compte les demandes À étudier / En cours de traitement affectées à un utilisateur.

        Accepte un identifiant, un dict utilisateur (clé 'id') ou None (= utilisateur connecté).
        """
        return self._compter_tuile('mes_demandes', id_utilisateur)

    def get_dashboard_stats(self) -> Dict[str, int]:
        """Récupère toutes les statistiques du tableau de bord"""
        return {
            'recentes': self.get_demandes_recentes(),
            'non_affectees': self.get_demandes_non_affectees(),
            'a_etudier': self.get_demandes_a_etudier(),
            'mes_demandes': self.get_mes_demandes()
        }

    def get_rapport_sous_categories(self, date_debut: str, date_fin: str, categorie_filter: str = None) -> Optional[
        List[Tuple]]:
        """Récupère les statistiques par sous-catégorie avec filtre optionnel"""
        if categorie_filter:
            query = """
                SELECT 
                    COALESCE(sc.libelle_sous_categorie , 'Non défini') as sous_categorie,
                    COUNT(*) as nombre
                FROM demandes d
                LEFT JOIN sous_categories sc ON d.id_sous_categorie = sc.id_sous_categorie
                LEFT JOIN categories cat ON d.id_categorie = cat.id_categorie
                WHERE d.date_reception BETWEEN ? AND ?
                 AND cat.libelle_categorie = ?
                GROUP BY sc.libelle_sous_categorie
                ORDER BY nombre DESC
            """
            return self._execute_query(query, (date_debut, date_fin, categorie_filter))
        else:
            query = """
                SELECT 
                    COALESCE(sc.libelle_sous_categorie, 'Non défini') as sous_categorie,
                    COUNT(*) as nombre
                FROM demandes d
                LEFT JOIN sous_categories sc ON d.id_sous_categorie = sc.id_sous_categorie
                WHERE d.date_reception BETWEEN ? AND ?
                GROUP BY sc.libelle_sous_categorie
                ORDER BY nombre DESC
                LIMIT 15
            """
            return self._execute_query(query, (date_debut, date_fin))
