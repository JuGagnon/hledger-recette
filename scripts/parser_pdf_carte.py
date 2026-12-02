#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Parser générique : relevé PDF de carte de crédit, piloté par regex.

Le texte du PDF est extrait ligne par ligne (pdfplumber), puis le PROFIL dit
comment y trouver :

    date_releve      date de fin de période (groupes nommés jour/mois/annee)
    solde_precedent  solde au début de la période
    nouveau_solde    solde à la fin de la période
    transaction      une ligne de transaction : groupes nommés
                     jour, mois, description, montant  (+ annee optionnel)

Exemple de profil :

    "carte_exemple": {
      "compte": "Liabilities:CarteCredit:Exemple",
      "devise": "CAD",
      "date_releve":     "Date du relevé\\s*:\\s*(?P<jour>\\d{2})/(?P<mois>\\d{2})/(?P<annee>\\d{4})",
      "solde_precedent": "Solde précédent\\s+(?P<montant>[\\d\\s,.]+(?:CR)?)",
      "nouveau_solde":   "Nouveau solde\\s+(?P<montant>[\\d\\s,.]+(?:CR)?)",
      "transaction":     "^(?P<jour>\\d{2})/(?P<mois>\\d{2})\\s+(?P<description>.+?)\\s+(?P<montant>[\\d\\s]+,\\d{2}(?:\\s?CR)?)$",
      "regles": ["regles/categorisation.csv"]
    }

Sur le relevé, un achat est imprimé en positif et un crédit (paiement,
remise) en négatif ou suffixé « CR ». Dans les livres, la carte est un
PASSIF : un achat la rend plus négative.

RÉCONCILIATION OBLIGATOIRE : solde précédent + Σ montants = nouveau solde,
au cent près. Sinon le fichier est REFUSÉ (retour −1) : une ligne a été mal
lue, et un journal faux est pire qu'un journal absent.

Le nouveau solde est écrit comme ASSERTION hledger (`= -1234.56 CAD`) :
`hledger check` vérifie alors à chaque exécution que les livres égalent le
relevé. C'est l'invariant le plus important du système.
"""
from __future__ import annotations

import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import (RACINE, Assertion, Mouvement, charger_regles,  # noqa: E402
                    ecrire_journal, fmt, nfc, parse_montant)


def texte_pdf(source: Path) -> list:
    import pdfplumber
    lignes = []
    with pdfplumber.open(source) as pdf:
        for page in pdf.pages:
            lignes += (page.extract_text() or "").splitlines()
    return [nfc(l).strip() for l in lignes if l.strip()]


def _chercher(motif: str, lignes: list):
    rx = re.compile(motif, re.IGNORECASE)
    for l in lignes:
        m = rx.search(l)
        if m:
            return m
    return None


def analyser(lignes: list, profil: dict):
    """→ (date_releve, solde_prec, nouveau_solde, [Mouvement]) en signe RELEVÉ
    pour les soldes (dette positive) et en signe LIVRES pour les mouvements."""
    m = _chercher(profil["date_releve"], lignes)
    if not m:
        raise ValueError("date du relevé introuvable")
    d_rel = date(int(m["annee"]), int(m["mois"]), int(m["jour"]))

    m_prec = _chercher(profil["solde_precedent"], lignes)
    m_new = _chercher(profil["nouveau_solde"], lignes)
    if not (m_prec and m_new):
        raise ValueError("solde précédent ou nouveau solde introuvable")
    prec, nouveau = parse_montant(m_prec["montant"]), parse_montant(m_new["montant"])

    rx = re.compile(profil["transaction"], re.IGNORECASE)
    mouvements = []
    for l in lignes:
        t = rx.search(l)
        if not t:
            continue
        mois, jour = int(t["mois"]), int(t["jour"])
        gd = t.groupdict()
        if gd.get("annee"):
            annee = int(gd["annee"])
        else:
            # Relevé de janvier contenant des achats de décembre.
            annee = d_rel.year - 1 if mois > d_rel.month else d_rel.year
        montant_releve = parse_montant(t["montant"])
        mouvements.append(Mouvement(date(annee, mois, jour), t["description"], -montant_releve))
    return d_rel, prec, nouveau, mouvements


def convert(source: Path, sortie: Path, profil: dict) -> int:
    try:
        d_rel, prec, nouveau, mouvements = analyser(texte_pdf(source), profil)
    except (ValueError, KeyError) as e:
        print(f"  ❌ {source.name} : {e}")
        return -1

    # Σ en signe relevé = −Σ en signe livres
    somme_releve = -sum((m.montant for m in mouvements), Decimal(0))
    if prec + somme_releve != nouveau:
        print(f"  ⚠️  {source.name} NE RÉCONCILIE PAS : "
              f"{fmt(prec)} + {fmt(somme_releve)} = {fmt(prec + somme_releve)} "
              f"≠ nouveau solde {fmt(nouveau)} (écart {fmt(nouveau - prec - somme_releve)})")
        print("      Fichier refusé. Ajustez la regex « transaction » du profil.")
        return -1

    regles = charger_regles([RACINE / r for r in profil.get("regles", [])])
    assertion = Assertion(d_rel, profil["compte"], -nouveau,
                          f"Solde du relevé {source.stem}")
    n = ecrire_journal(
        sortie, mouvements, profil["compte"], regles, profil.get("devise", "CAD"),
        origine=source.name,
        defaut_sortie=profil.get("defaut_sortie", "Expenses:Divers"),
        defaut_entree=profil.get("defaut_entree", "Revenues:Divers"),
        assertions=[assertion],
    )
    print(f"  ✓ {source.name} réconcilié : {fmt(prec)} → {fmt(nouveau)} ({n} transactions)")
    return n


if __name__ == "__main__":
    # Mise au point d'un profil : affiche le texte extrait et ce que les regex trouvent.
    #   python3 scripts/parser_pdf_carte.py releve.pdf profil_nom
    from commun import charger_config
    cfg = charger_config()
    src, profil = Path(sys.argv[1]), cfg["profils"][sys.argv[2]]
    lignes = texte_pdf(src)
    print("── Texte extrait ──")
    for i, l in enumerate(lignes):
        marque = "TX " if re.search(profil["transaction"], l, re.I) else "   "
        print(f"{marque}{i:>3} | {l}")
    d_rel, prec, nouveau, mvts = analyser(lignes, profil)
    somme = -sum((m.montant for m in mvts), Decimal(0))
    print(f"\nRelevé du {d_rel} : {fmt(prec)} + {fmt(somme)} = {fmt(prec + somme)} "
          f"(attendu {fmt(nouveau)}) → {'OK' if prec + somme == nouveau else 'ÉCART'}")
