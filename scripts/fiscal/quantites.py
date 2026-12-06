# -*- coding: utf-8 -*-
"""Effet d'un événement sur les quantités détenues, par (compte, bien).

Une seule définition, utilisée partout où l'on compte des parts : contrôle des
quantités négatives, rapprochement avec les relevés, quantité détenue à la fin
d'une fenêtre de perte apparente. Si ces trois calculs comptaient
différemment, ils finiraient par se contredire.
"""
from __future__ import annotations

from decimal import Decimal

ZERO = Decimal("0")

ENTREES = ("ouverture", "achat", "distribution_reinvestie", "transfert_nature_entrant")
SORTIES = ("vente", "transfert_nature_sortant", "expiration")
RATIOS = ("regroupement", "fractionnement")

# Résidu d'arrondi toléré dans un compte ENREGISTRÉ. Certains courtiers
# achètent des fractions à 4 décimales mais affichent la vente totale à 3 :
# il reste au calcul quelques dix-millièmes de part que le courtier n'a plus.
# Sous ce seuil, la quantité enregistrée est tenue pour nulle. Les comptes non
# enregistrés, eux, restent exacts : leur PBR en dépend.
ARRONDI_ENREGISTRE = Decimal("0.001")


class RatioManquant(Exception):
    """Regroupement ou fractionnement sans ratio : impossible de compter."""


def appliquer(q: dict, e) -> list:
    """Met q[(compte, bien)] à jour selon e ; renvoie les clés touchées."""
    cle = (e.compte, e.bien)
    if e.evt in ENTREES:
        q[cle] = q.get(cle, ZERO) + e.quantite
        return [cle]
    if e.evt in SORTIES:
        q[cle] = q.get(cle, ZERO) - e.quantite
        return [cle]
    if e.evt in RATIOS:
        if not e.ratio:
            raise RatioManquant()
        q[cle] = q.get(cle, ZERO) * e.ratio
        return [cle]
    if e.evt == "echange":
        nouvelle = (e.compte, e.bien_nouveau)
        q[cle] = q.get(cle, ZERO) - e.quantite
        q[nouvelle] = q.get(nouvelle, ZERO) + e.quantite
        return [cle, nouvelle]
    return []
