#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Contrôle des invariants — à lancer après CHAQUE import ou recatégorisation.

Fonctionne sans hledger (Python pur). Si hledger est installé, lance aussi
`hledger check`, qui reste la référence.

    1. Chaque transaction est équilibrée (par devise).
    2. Chaque journal de imported/ contient exactement le nombre de
       transactions consigné dans import_log.json (un journal retouché à la
       main ou un parser qui perd des lignes est détecté).
    3. Chaque assertion de solde (`= solde du relevé`) est respectée :
       les livres égalent les relevés de cartes, au cent.
    4. Le compte tampon des paiements de cartes revient près de zéro.
    5. (optionnel) Les journaux MANUELS totalisent le nombre attendu.

Sortie non nulle si un contrôle échoue. Une catégorisation ne doit JAMAIS
faire bouger les contrôles 2 et 3 : s'ils bougent, revenez en arrière.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import RACINE, charger_config, fmt, lire_livres, nfc  # noqa: E402

MAIN = RACINE / "journal" / "main.journal"
IMPORT_LOG = RACINE / "import_log.json"


def main() -> int:
    cfg = charger_config()
    inv = cfg.get("invariants", {})
    txs = lire_livres(MAIN)
    echecs = []
    print(f"Livres : {len(txs)} transactions\n")

    # 1. Équilibre
    deseq = []
    for t in txs:
        par_devise = {}
        for p in t.postings:
            if p.montant is not None:
                par_devise[p.devise] = par_devise.get(p.devise, Decimal(0)) + p.montant
        if any(v != 0 for v in par_devise.values()):
            deseq.append(t)
    print(f"1. Transactions déséquilibrées : {len(deseq)}")
    for t in deseq[:10]:
        print(f"     {t.date} {t.description}  ({t.fichier.name})")
    if deseq:
        echecs.append("transactions déséquilibrées")

    # 2. Journaux générés ↔ import_log.json
    log = json.loads(IMPORT_LOG.read_text(encoding="utf-8")) if IMPORT_LOG.exists() else {}
    compte_par_fichier = {}
    manuelles = 0
    for t in txs:
        if len(t.postings) < 2:  # assertion de solde seule
            continue
        rel = nfc(t.fichier.resolve().relative_to(RACINE).as_posix()) \
            if RACINE in t.fichier.resolve().parents else str(t.fichier)
        if rel.startswith("imported/"):
            compte_par_fichier[rel] = compte_par_fichier.get(rel, 0) + 1
        else:
            manuelles += 1
    ecarts = []
    for src, info in log.items():
        attendu, reel = info["transactions"], compte_par_fichier.get(info["sortie"], 0)
        if attendu and attendu != reel:
            ecarts.append(f"{info['sortie']} : {reel} au lieu de {attendu}")
    non_loggues = set(compte_par_fichier) - {i["sortie"] for i in log.values()}
    ecarts += [f"{f} : absent de import_log.json" for f in sorted(non_loggues)]
    print(f"2. Journaux générés ≠ import_log : {len(ecarts)}")
    for e in ecarts:
        print(f"     {e}")
    if ecarts:
        echecs.append("journaux générés incohérents")

    # 3. Assertions de solde (relevés de cartes)
    ordonnees = sorted(enumerate(txs), key=lambda it: (it[1].date, it[0]))
    courant, fausses, n_assert = {}, [], 0
    for _, t in ordonnees:
        for p in t.postings:
            cle = (p.compte, p.devise)
            courant[cle] = courant.get(cle, Decimal(0)) + (p.montant or 0)
            if p.assertion is not None:
                n_assert += 1
                if courant[cle] != p.assertion:
                    fausses.append(f"{t.date} {p.compte} : livres {fmt(courant[cle])} "
                                   f"≠ relevé {fmt(p.assertion)}  ({t.description})")
    print(f"3. Assertions de solde : {n_assert} vérifiées, {len(fausses)} fausses")
    for f in fausses:
        print(f"     {f}")
    if fausses:
        echecs.append("soldes ≠ relevés")

    # 4. Compte tampon des paiements de cartes
    tampon = inv.get("compte_tampon", "Equity:PaiementsCartes")
    seuil = Decimal(str(inv.get("seuil_tampon", 50)))
    solde_t = sum((p.montant or 0 for t in txs for p in t.postings if p.compte == tampon), Decimal(0))
    print(f"4. {tampon} : {fmt(solde_t)}  (seuil ±{fmt(seuil)})")
    if abs(solde_t) > seuil:
        print("     ⚠️  Un paiement de carte n'est enregistré que d'un côté (chèque OU carte),\n"
              "        ou un paiement de fin de mois attend le relevé suivant. À vérifier.")

    # 5. Journaux manuels
    ref = inv.get("transactions_manuelles")
    print(f"5. Transactions manuelles : {manuelles}" + (f" (attendu {ref})" if ref is not None else ""))
    if ref is not None and manuelles != ref:
        echecs.append("journaux manuels modifiés")

    # hledger, s'il est là
    if shutil.which("hledger"):
        r = subprocess.run(["hledger", "-f", str(MAIN), "check"], capture_output=True, text=True)
        print(f"\nhledger check : {'OK' if r.returncode == 0 else 'ÉCHEC'}")
        if r.returncode:
            print(r.stderr.strip())
            echecs.append("hledger check")

    print("\n" + ("✅ Tous les invariants tiennent." if not echecs
                  else "❌ ÉCHEC : " + ", ".join(echecs) + "\n   → git checkout / git restore, puis corrigez."))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
