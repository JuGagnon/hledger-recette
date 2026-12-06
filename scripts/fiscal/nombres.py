# -*- coding: utf-8 -*-
"""Montants en Decimal, jamais en float. On garde toute la précision pendant
le calcul et on n'arrondit au cent (demi vers le haut) qu'à l'export."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
ZERO = Decimal("0")


def arrondir(x, pas: Decimal = CENT) -> Decimal:
    return Decimal(x).quantize(pas, rounding=ROUND_HALF_UP)


def texte_quantite(q) -> str:
    """Quantité sans zéros inutiles ni notation scientifique (10.50 → 10.5)."""
    if q is None:
        return ""
    t = "{:f}".format(Decimal(q).normalize())
    return "0" if t in ("-0", "0E-0") else t
