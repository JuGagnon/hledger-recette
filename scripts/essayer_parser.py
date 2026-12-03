#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Essaie un parser sur UN fichier, sans rien écrire.

    python3 scripts/essayer_parser.py exemples/sources/2026/Cartes/CarteExemple/releve_2026-01.pdf
    python3 scripts/essayer_parser.py ~/Téléchargements/releve.pdf --parser parser_ma_banque --profil ma_banque

Sans --parser/--profil, la route est trouvée comme le ferait import.py (section
« sources » de config.json), à condition que le fichier soit dans le dossier
des relevés.

Affiche chaque mouvement lu, le compte que les règles lui donneraient, la
réconciliation et l'assertion qui serait écrite. Ni imported/, ni
import_log.json, ni les journaux ne sont touchés : c'est l'outil de mise au
point de tout parser bâti sur le cadre commun (une fonction analyser()).
"""
from __future__ import annotations

import argparse
import importlib
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import (RACINE, Refus, categoriser, chemin_cfg, charger_config,  # noqa: E402
                    charger_regles, ecart, fmt, nfc, route)


def trouver_route(source: Path, cfg: dict, parser, profil):
    if parser and profil:
        return parser, profil
    try:
        rel = nfc(source.resolve().relative_to(chemin_cfg(cfg, "sources").resolve()).as_posix())
    except ValueError:
        sys.exit("  Fichier hors du dossier des relevés : précisez --parser et --profil.")
    r = route(rel, cfg)
    if r is None:
        sys.exit(f"  Aucune route pour {rel} : ajoutez-en une dans config.json « sources », "
                 "ou précisez --parser et --profil.")
    return parser or r["parser"], profil or r["profil"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("fichier", type=Path)
    ap.add_argument("--parser", help="module de scripts/ (ex. parser_pdf_carte)")
    ap.add_argument("--profil", help="nom du profil dans config.json")
    args = ap.parse_args()

    cfg = charger_config()
    nom_parser, nom_profil = trouver_route(args.fichier, cfg, args.parser, args.profil)
    profil = cfg["profils"][nom_profil]
    module = importlib.import_module(nom_parser)
    if not hasattr(module, "analyser"):
        sys.exit(f"  {nom_parser} n'expose pas analyser(source, profil) → Releve "
                 "(voir modeles/parser_modele.py).")

    print(f"{args.fichier.name}  →  {nom_parser} / {nom_profil}  →  {profil['compte']}\n")
    try:
        releve = module.analyser(args.fichier, profil)
    except (Refus, ValueError, KeyError, IndexError) as e:
        print(f"  ❌ Refusé : {type(e).__name__}: {e}")
        return 1

    regles = charger_regles([RACINE / r for r in profil.get("regles", [])])
    divers = 0
    for m in sorted(releve.mouvements, key=lambda m: m.date):
        compte, desc, regle = categoriser(
            m.description, m.montant, regles,
            profil.get("defaut_sortie", "Expenses:Divers"),
            profil.get("defaut_entree", "Revenues:Divers"))
        divers += regle is None
        marque = "  " if regle else "? "
        print(f"  {marque}{m.date}  {fmt(m.montant):>10}  {compte:<34} {desc[:40]}")

    somme = sum((m.montant for m in releve.mouvements), Decimal(0))
    print(f"\n  {len(releve.mouvements)} mouvements, Σ = {fmt(somme)} (signe des livres)"
          f" · {divers} sans règle (marqués ?)")
    e = ecart(releve)
    if e is None:
        print("  Réconciliation : impossible, le parser ne fournit pas les soldes du relevé.")
    else:
        print(f"  Réconciliation : {fmt(releve.solde_debut)} + {fmt(somme)} = "
              f"{fmt(releve.solde_debut + somme)}, attendu {fmt(releve.solde_fin)}"
              f" → {'OK' if e == 0 else 'ÉCART ' + fmt(e)}")
        if releve.date_fin is not None and e == 0:
            print(f"  Assertion qui serait écrite : {releve.date_fin} {profil['compte']} "
                  f"= {fmt(releve.solde_fin)}")
    return 0 if e in (None, 0) else 1


if __name__ == "__main__":
    sys.exit(main())
