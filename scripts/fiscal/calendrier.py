# -*- coding: utf-8 -*-
"""Jours de bourse et jours de règlement, par marché.

Deux listes distinctes : un jour peut être ouvert en bourse et fermé au
règlement (au Canada, certains fériés bancaires ; aux États-Unis, certains
fériés fédéraux). Une opération faite le jour de bourse d se règle le n-ième
jour de règlement qui suit (T+n).

Les dates viennent de fiscal/parametres/calendriers.json. Hors des années
couvertes : HorsCouverture. On ne devine jamais un jour férié.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

UN_JOUR = timedelta(days=1)


class HorsCouverture(Exception):
    pass


class Calendrier:
    def __init__(self, marche, fermetures_bourse, fermetures_reglement, n, annees,
                 verifie=False, nom=""):
        self.marche = marche
        self.nom = nom or marche
        self.fermetures_bourse = set(fermetures_bourse)
        self.fermetures_reglement = set(fermetures_reglement) | self.fermetures_bourse
        self.n = n
        self.annees = set(annees)
        self.verifie = verifie   # toutes les valeurs relues par un humain

    def _couvert(self, d):
        if d.year not in self.annees:
            raise HorsCouverture("%s : %s hors des années couvertes %s"
                                 % (self.marche, d.isoformat(), sorted(self.annees)))

    def ouvert(self, d) -> bool:
        self._couvert(d)
        return d.weekday() < 5 and d not in self.fermetures_bourse

    def jour_reglement(self, d) -> bool:
        self._couvert(d)
        return d.weekday() < 5 and d not in self.fermetures_reglement

    def reglement(self, d):
        """Date de règlement d'une opération faite le jour de bourse d."""
        if not self.ouvert(d):
            raise ValueError("%s : le %s n'est pas un jour de bourse" % (self.marche, d.isoformat()))
        r, k = d, 0
        while k < self.n:
            r += UN_JOUR
            if self.jour_reglement(r):
                k += 1
        return r

    def prochain_jour_operation(self, d):
        """Premier jour de bourse ≥ d."""
        while not self.ouvert(d):
            d += UN_JOUR
        return d

    def premiere_operation_reglee_au_plus_tot(self, s, des):
        """Premier jour de bourse ≥ des dont le règlement tombe le jour s ou après."""
        t = self.prochain_jour_operation(des)
        while self.reglement(t) < s:
            t = self.prochain_jour_operation(t + UN_JOUR)
        return t

    def dernier_jour_operation(self, annee):
        """Dernier jour de bourse dont le règlement tombe encore dans l'année :
        après lui, une vente compte pour l'année suivante."""
        fin = date(annee, 12, 31)
        d = fin
        while not (self.ouvert(d) and self._reglee_au_plus_tard(d, fin)):
            d -= UN_JOUR
        return d

    def _reglee_au_plus_tard(self, d, limite) -> bool:
        """Ne lit jamais le calendrier au-delà de `limite` : l'année suivante
        n'est peut-être pas encore saisie."""
        r, k = d, 0
        while k < self.n:
            r += UN_JOUR
            if r > limite:
                return False
            if self.jour_reglement(r):
                k += 1
        return True

    def jours_operation(self, debut, fin) -> int:
        k, d = 0, debut
        while d <= fin:
            k += self.ouvert(d)
            d += UN_JOUR
        return k


def charger(chemin) -> dict:
    """{marché: Calendrier}. Un marché n'est « vérifié » que si ses trois
    valeurs portent verifie_par_humain = true."""
    with open(chemin, encoding="utf-8") as f:
        doc = json.load(f)
    out = {}
    for m, p in doc["marches"].items():
        champs = ("reglement_jours", "fermetures_bourse", "fermetures_reglement")
        verifie = all(p[c].get("verifie_par_humain") for c in champs)

        def jours(c):
            return {date.fromisoformat(k) for k in p[c]["valeur"]}

        out[m] = Calendrier(m, jours("fermetures_bourse"), jours("fermetures_reglement"),
                            int(p["reglement_jours"]["valeur"]), doc["annees"], verifie, p.get("nom", ""))
    return out
