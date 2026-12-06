# -*- coding: utf-8 -*-
"""L'événement normalisé : seule chose que voient les calculs.

Peu importe d'où viennent les données (CSV canonique, journal hledger, export
d'un courtier) : elles sont d'abord traduites en Evenement par entrees.py ou
par votre propre lecteur.

Conventions
- `date` : date de RÉFÉRENCE fiscale = date de RÈGLEMENT. C'est elle qui
  place une vente dans l'année et dans la fenêtre de perte apparente.
- `date_operation` : date de l'opération ; sert au taux de change. Absente,
  on prend `date`.
- `quantite` et `montant` sont positifs ; le sens est donné par `evt`.
- `montant` : montant BRUT dans `devise`, sans les frais. Un achat coûte
  montant + frais ; une vente rapporte montant, et les frais sont des
  dépenses de disposition.
- `regime` : non_enregistre, celi, reer, celiapp, ferr, cri, reee, affilie…
  Seul non_enregistre porte un PBR ; tous comptent pour la perte apparente.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date as Date
from decimal import Decimal
from typing import List, Optional

NON_ENREGISTRE = "non_enregistre"
AFFILIE = "affilie"   # compte d'une personne affiliée (conjoint, société contrôlée…)

TYPES = (
    "ouverture",                 # position de départ, PBR connu (ouvertures.csv)
    "achat",
    "vente",
    "distribution_reinvestie",   # DRIP ou distribution réinvestie : ajoute au PBR
    "rc",                        # remboursement de capital : retranché du PBR
    "regroupement",              # quantité × ratio, PBR inchangé
    "fractionnement",            # idem
    "echange",                   # le titre devient un autre (fusion, conversion)
    "transfert_nature_entrant",  # titres reçus d'une autre institution
    "transfert_nature_sortant",  # titres sortis vers un autre compte
    "expiration",                # option achetée arrivée à échéance sans valeur
)

# Ce qui augmente la position compte AVANT ce qui la diminue à la même date :
# les relevés ne donnent pas l'heure, et un achat suivi d'une vente le même
# jour ne doit jamais produire une quantité négative selon l'ordre des lignes.
RANG = {"ouverture": 0, "achat": 0, "distribution_reinvestie": 0,
        "transfert_nature_entrant": 0, "vente": 2, "transfert_nature_sortant": 2,
        "expiration": 2}

# « Acquérir » au sens de la perte apparente. Un transfert entre ses propres
# comptes n'en est pas une : le bien était déjà à vous.
ACQUISITIONS = ("achat", "distribution_reinvestie")


@dataclass
class Evenement:
    date: Date
    evt: str
    bien: str
    quantite: Decimal
    montant: Decimal
    devise: str
    compte: str
    regime: str
    source: str                         # « fichier:ligne » : d'où vient le chiffre
    frais: Decimal = Decimal("0")
    date_operation: Optional[Date] = None
    ratio: Optional[Decimal] = None     # regroupement / fractionnement : nouveau ÷ ancien
    bien_nouveau: Optional[str] = None  # echange
    decision: Optional[str] = None      # echange : roulement | disposition
    statut_source: str = "confirme"
    notes: List[str] = field(default_factory=list)

    @property
    def date_taux(self) -> Date:
        return self.date_operation or self.date

    def cle_tri(self):
        """Ordre total et stable : mêmes entrées → même ordre → mêmes chiffres."""
        return (self.date, self.date_taux, RANG.get(self.evt, 1), self.compte,
                self.bien, self.source)


def enregistre(regime: Optional[str]) -> bool:
    """Compte à l'abri de l'impôt (CELI, REER…), où une perte ne se déduit pas."""
    return regime not in (None, NON_ENREGISTRE, AFFILIE)
