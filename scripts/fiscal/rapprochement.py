# -*- coding: utf-8 -*-
"""Rapprochement des quantités avec les relevés du courtier.

Le PBR n'est juste que si aucune opération ne manque. On le vérifie en
comparant, à chaque date de relevé, la quantité détenue selon le calcul avec
celle que montre le relevé (avoirs.csv). Un écart en compte non enregistré
bloque le bien ; en compte enregistré, il ne compte que si le bien subit une
perte (la perte apparente dépend de ces quantités).

Les quantités se comparent à la date de RÈGLEMENT : c'est celle qu'utilisent
les relevés de positions.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date as Date
from decimal import Decimal
from typing import Dict

from .evenements import enregistre
from .nombres import texte_quantite
from .quantites import ARRONDI_ENREGISTRE, RatioManquant, appliquer

ZERO = Decimal("0")
# Les relevés donnent souvent 4 décimales ; vos données peuvent en avoir plus.
TOLERANCE = Decimal("0.00005")


@dataclass
class Releve:
    compte: str
    date: Date
    positions: Dict[str, Decimal]   # bien → quantité (titres prêtés compris)
    source: str


@dataclass
class Ecart:
    compte: str
    bien: str
    date: Date
    releve: Decimal
    calcul: Decimal
    source: str

    @property
    def ecart(self) -> Decimal:
        return self.releve - self.calcul


def rapprocher(evenements, releves, tolerance=TOLERANCE):
    evs = sorted(evenements, key=lambda e: e.cle_tri())
    ecarts = []
    for r in releves:
        q = {}
        for e in evs:
            if e.date > r.date:
                break
            if e.compte == r.compte:
                try:
                    appliquer(q, e)
                except RatioManquant:
                    pass   # déjà bloqué par le contrôle des quantités
        biens = set(r.positions) | {b for (c, b) in q if c == r.compte}
        for b in biens:
            calc, rel = q.get((r.compte, b), ZERO), r.positions.get(b, ZERO)
            if abs(rel - calc) > tolerance:
                ecarts.append(Ecart(r.compte, b, r.date, rel, calc, r.source))
    return sorted(ecarts, key=lambda x: (x.compte, x.bien, x.date))


def blocages(ecarts, regime_de, arrondi=ARRONDI_ENREGISTRE):
    """Renvoie (bloques, incertains), bien → [raisons], en ne gardant que le
    premier écart de chaque (compte, bien). regime_de : compte → régime.
    Un écart enregistré plus petit que `arrondi` est un résidu d'arrondi."""
    vus, bloques, incertains = set(), {}, {}
    for x in ecarts:
        if (x.compte, x.bien) in vus:
            continue
        vus.add((x.compte, x.bien))
        abri = enregistre(regime_de(x.compte))
        if abri and abs(x.ecart) < arrondi:
            continue
        (incertains if abri else bloques).setdefault(x.bien, []).append(
            "quantite_non_rapprochee : %s, relevé %s, calcul %s au %s (%s)"
            % (x.compte, texte_quantite(x.releve), texte_quantite(x.calcul), x.date.isoformat(), x.source))
    return bloques, incertains
