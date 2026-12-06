# -*- coding: utf-8 -*-
"""Fabrique d'événements fictifs pour les tests."""
import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "scripts"))

from fiscal.calendrier import Calendrier  # noqa: E402
from fiscal.evenements import Evenement  # noqa: E402

MARGE, CELI, AFF = "Courtier:Marge", "Courtier:CELI", "Conjoint:Marge"
REGIMES = {MARGE: "non_enregistre", CELI: "celi", AFF: "affilie"}
FERIES = {date(2026, 12, 25), date(2027, 1, 1)}


def calendriers(verifie=True):
    return {m: Calendrier(m, FERIES, set(), 1, [2026, 2027], verifie=verifie) for m in ("ca", "us")}


class Fabrique:
    def __init__(self):
        self.n = 0

    def __call__(self, jour, evt, bien, qte, montant="0", compte=MARGE, devise="CAD", **kw):
        self.n += 1
        return Evenement(date=jour, evt=evt, bien=bien, quantite=D(qte), montant=D(montant), devise=devise,
                         compte=compte, regime=REGIMES[compte], source="test:%d" % self.n, **kw)
