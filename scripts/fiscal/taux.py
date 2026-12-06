# -*- coding: utf-8 -*-
"""Taux de change lus dans des fichiers versionnés, jamais sur le réseau.

Un fichier par devise : <dossier>/<DEVISE>_CAD.csv, colonnes `date,taux`
(CAD pour une unité de devise ; la Banque du Canada publie cette série, voir
scripts/fiscal_taux.py). Le calcul ne lit que ces fichiers : refaire le
calcul dans un an donne le même résultat.
"""
from __future__ import annotations

import csv
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path


class TauxManquant(Exception):
    pass


class TableTaux:
    # Un jour sans taux publié (férié) : on remonte au dernier jour publié,
    # au plus ce nombre de jours ouvrables, et on le signale.
    JOURS_MAX = 5

    def __init__(self, tables: dict):
        self.tables = tables   # {devise: {date: Decimal}}

    @classmethod
    def depuis_dossier(cls, dossier) -> "TableTaux":
        tables = {}
        dossier = Path(dossier)
        if dossier.is_dir():
            for p in sorted(dossier.glob("*_CAD.csv")):
                with open(p, encoding="utf-8", newline="") as f:
                    tables[p.name.split("_")[0].upper()] = {
                        date.fromisoformat(r["date"]): Decimal(r["taux"]) for r in csv.DictReader(f)}
        return cls(tables)

    def taux(self, devise: str, jour: date):
        """Renvoie (taux, defaut) ; defaut vaut « taux_veille » si le taux
        vient d'un jour précédent, sinon None."""
        if devise == "CAD":
            return Decimal("1"), None
        table = self.tables.get(devise)
        if not table:
            raise TauxManquant("aucun fichier de taux pour %s" % devise)
        d, ouvrables = jour, 0
        while ouvrables <= self.JOURS_MAX:
            if d in table:
                return table[d], (None if d == jour else "taux_veille")
            d -= timedelta(days=1)
            if d.weekday() < 5:
                ouvrables += 1
        raise TauxManquant("%s : aucun taux dans les %d jours ouvrables précédant le %s"
                           % (devise, self.JOURS_MAX, jour.isoformat()))
