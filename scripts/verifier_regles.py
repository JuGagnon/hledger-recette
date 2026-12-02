#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Aide à la catégorisation.

    python3 scripts/verifier_regles.py                 ce qui tombe encore dans Divers
    python3 scripts/verifier_regles.py --inutilisees   règles qui ne servent à rien
    python3 scripts/verifier_regles.py --tester "EPICERIE DU COIN #123"

Procédure pour vider Divers :
  1. lancer ce script, choisir les descriptions les plus fréquentes/coûteuses ;
  2. ajouter une règle dans regles/categorisation.csv (spécifique AVANT générique) ;
  3. --tester la description pour vérifier quelle règle gagne ;
  4. git commit, import.py --force, invariants.py (les soldes ne doivent PAS bouger).
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import RACINE, categoriser, charger_config, charger_regles, fmt, lire_livres  # noqa: E402


def fichiers_regles(cfg) -> list:
    vus = []
    for prof in cfg["profils"].values():
        for r in prof.get("regles", []):
            if r not in vus:
                vus.append(r)
    return [RACINE / r for r in vus]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tester")
    ap.add_argument("--inutilisees", action="store_true")
    ap.add_argument("--compte", default=None, help="compte à inspecter (défaut : *:Divers)")
    args = ap.parse_args()
    cfg = charger_config()
    regles = charger_regles(fichiers_regles(cfg))

    if args.tester:
        for signe, nom in ((Decimal(-1), "sortie"), (Decimal(1), "entrée")):
            compte, desc, r = categoriser(args.tester, signe, regles, "Expenses:Divers", "Revenues:Divers")
            print(f"  {nom:<7} → {compte:<40} « {desc} »   règle : {r.texte if r else '(aucune)'}")
        return

    txs = lire_livres(RACINE / "journal" / "main.journal")
    if args.inutilisees:
        textes = [t.brut or t.description for t in txs]
        for r in regles:
            n = sum(1 for s in textes if r.motif.search(s))
            if n == 0:
                print(f"  inutilisée : {r.texte}  → {r.compte}")
        return

    groupes = defaultdict(lambda: [0, Decimal(0)])
    for t in txs:
        for p in t.postings:
            cible = p.compte == args.compte if args.compte else p.compte.endswith(":Divers")
            if cible and p.montant is not None:
                g = groupes[(p.compte, t.brut or t.description)]
                g[0] += 1
                g[1] += p.montant
    if not groupes:
        print("Rien dans Divers. 🎉")
        return
    print(f"{'n':>4} {'total':>10}  compte / description")
    for (compte, desc), (n, total) in sorted(groupes.items(), key=lambda kv: -abs(kv[1][1])):
        print(f"{n:>4} {fmt(total):>10}  {compte} / {desc}")


if __name__ == "__main__":
    main()
