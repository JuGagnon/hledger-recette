# -*- coding: utf-8 -*-
"""Degré de confiance attaché à chaque nombre.

Du plus faible au plus fort : bloque < provisoire < estime < confirme <
rapproche. Un total prend le statut le plus faible de ses parties : une seule
donnée estimée suffit à rendre le total estimé.
"""
from __future__ import annotations

BLOQUE = "bloque"          # le calcul serait faux sans le dire : aucun chiffre
PROVISOIRE = "provisoire"  # peut encore changer (fenêtre ouverte, relevé manquant)
ESTIME = "estime"          # calculé, mais une entrée est une estimation
CONFIRME = "confirme"      # calculé à partir de relevés
RAPPROCHE = "rapproche"    # confirmé ET recoupé avec un feuillet officiel

ORDRE = (BLOQUE, PROVISOIRE, ESTIME, CONFIRME, RAPPROCHE)


def plus_faible(*statuts: str) -> str:
    return min(statuts, key=ORDRE.index)
