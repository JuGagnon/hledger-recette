#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Parser générique : export CSV d'un compte bancaire (chèque, épargne…).

Tout ce qui varie d'une banque à l'autre vit dans le PROFIL (config.json,
section « profils ») — aucune modification de code pour une nouvelle banque
tant que son export est un CSV « une ligne = une transaction ».

Exemple de profil :

    "banque_exemple_cheque": {
      "compte": "Assets:Banque:Exemple:Cheque",
      "devise": "CAD",
      "encodage": "utf-8",            // souvent "latin-1" ou "utf-8-sig"
      "delimiteur": ",",
      "entete": true,                 // false → colonnes données par index
      "lignes_a_sauter": 0,           // lignes de préambule avant l'en-tête
      "format_date": "%Y-%m-%d",
      "colonnes": {
        "date": "Date",
        "description": "Description",
        "retrait": "Retrait",          // OU  "montant": "Montant"
        "depot": "Dépôt"
      },
      "inverser_signe": false,         // si la banque imprime les retraits en +
      "regles": ["regles/categorisation.csv"]
    }

Contrat commun à tous les parsers : convert(source, sortie, profil) → int
    > 0  nombre de transactions écrites
    = 0  fichier lu, aucun mouvement (mois vide) — sera journalisé
    < 0  fichier REFUSÉ (illisible, ne réconcilie pas) — non journalisé,
         sera retenté au prochain import
"""
from __future__ import annotations

import csv
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import (RACINE, Mouvement, charger_regles, ecrire_journal, nfc,  # noqa: E402
                    parse_montant)


def _cellule(row, cle):
    if cle is None:
        return ""
    if isinstance(row, dict):
        return (row.get(cle) or "").strip()
    return row[int(cle)].strip() if int(cle) < len(row) else ""


def lire(source: Path, profil: dict):
    col = profil["colonnes"]
    with open(source, encoding=profil.get("encodage", "utf-8"), newline="") as f:
        for _ in range(profil.get("lignes_a_sauter", 0)):
            next(f)
        if profil.get("entete", True):
            lecteur = csv.DictReader(f, delimiter=profil.get("delimiteur", ","))
            lecteur.fieldnames = [nfc(c).strip() for c in (lecteur.fieldnames or [])]
        else:
            lecteur = csv.reader(f, delimiter=profil.get("delimiteur", ","))
        for row in lecteur:
            brut_date = _cellule(row, col["date"])
            if not brut_date:
                continue
            d = datetime.strptime(brut_date, profil.get("format_date", "%Y-%m-%d")).date()
            desc = nfc(_cellule(row, col["description"]))
            if "montant" in col:
                montant = parse_montant(_cellule(row, col["montant"]))
            else:
                retrait = _cellule(row, col.get("retrait"))
                depot = _cellule(row, col.get("depot"))
                montant = (parse_montant(depot) if depot else Decimal(0)) - \
                          (abs(parse_montant(retrait)) if retrait else Decimal(0))
            if profil.get("inverser_signe"):
                montant = -montant
            if montant == 0:
                continue
            yield Mouvement(d, desc, montant)


def convert(source: Path, sortie: Path, profil: dict) -> int:
    try:
        mouvements = list(lire(source, profil))
    except (ValueError, KeyError, IndexError) as e:
        print(f"  ❌ {source.name} : {e}")
        return -1
    if not mouvements:
        return 0
    regles = charger_regles([RACINE / r for r in profil.get("regles", [])])
    return ecrire_journal(
        sortie, mouvements, profil["compte"], regles, profil.get("devise", "CAD"),
        origine=source.name,
        defaut_sortie=profil.get("defaut_sortie", "Expenses:Divers"),
        defaut_entree=profil.get("defaut_entree", "Revenues:Divers"),
    )


if __name__ == "__main__":
    # Test isolé : python3 scripts/parser_csv_banque.py fichier.csv profil_nom
    from commun import charger_config
    cfg = charger_config()
    src = Path(sys.argv[1])
    n = convert(src, Path("/dev/stdout") if len(sys.argv) < 4 else Path(sys.argv[3]),
                cfg["profils"][sys.argv[2]])
    print(f"\n→ {n} transactions", file=sys.stderr)
