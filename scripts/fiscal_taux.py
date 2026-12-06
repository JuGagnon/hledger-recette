#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Télécharge les taux de change quotidiens de la Banque du Canada.

Seule commande du module fiscal qui touche au réseau. Elle écrit un fichier
que vous versionnez ; le calcul ne lit que ce fichier.

    python3 scripts/fiscal_taux.py 2025 2026 [--devise USD] [--dossier fiscal/donnees]

Sortie : <dossier>/taux/<DEVISE>_CAD.csv (date,taux), fusionnée avec
l'existant. Série Valet FX<DEVISE>CAD : dollars canadiens pour une unité.
"""
from __future__ import annotations

import argparse
import csv
import json
import urllib.request
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
VALET = "https://www.bankofcanada.ca/valet/observations/FX{devise}CAD/json?start_date={debut}&end_date={fin}"


def telecharger(devise: str, debut: date, fin: date) -> dict:
    url = VALET.format(devise=devise, debut=debut.isoformat(), fin=fin.isoformat())
    with urllib.request.urlopen(url, timeout=30) as r:
        donnees = json.load(r)
    serie = "FX%sCAD" % devise
    # Le taux reste une chaîne, tel que publié : aucun passage par float.
    return {o["d"]: o[serie]["v"] for o in donnees.get("observations", []) if o.get(serie, {}).get("v")}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("annees", nargs="+", type=int)
    ap.add_argument("--devise", default="USD")
    ap.add_argument("--dossier", type=Path, default=RACINE / "fiscal" / "donnees")
    a = ap.parse_args()
    dest = a.dossier / "taux" / ("%s_CAD.csv" % a.devise.upper())
    dest.parent.mkdir(parents=True, exist_ok=True)
    taux = {}
    if dest.exists():
        with open(dest, encoding="utf-8", newline="") as f:
            taux = {r["date"]: r["taux"] for r in csv.DictReader(f)}
    for an in a.annees:
        nouveaux = telecharger(a.devise.upper(), date(an, 1, 1), min(date(an, 12, 31), date.today()))
        print("%s %d : %d taux" % (a.devise.upper(), an, len(nouveaux)))
        taux.update(nouveaux)
    with open(dest, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "taux"])
        for d in sorted(taux):
            w.writerow([d, taux[d]])
    print("→ %s (%d lignes)" % (dest, len(taux)))


if __name__ == "__main__":
    main()
