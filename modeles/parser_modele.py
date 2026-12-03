#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MODÈLE DE PARSER — à copier pour une institution que les profils
génériques (parser_csv_banque, parser_pdf_carte) ne savent pas lire.

    cp modeles/parser_modele.py scripts/parser_ma_banque.py

Vous n'écrivez QU'UNE fonction : analyser(source, profil) → Releve.
Le cadre commun (commun.executer) fait déjà tout le reste, pareil pour tous
les parsers :

    analyser() lève une erreur   →  fichier REFUSÉ (−1), retenté au prochain import
    soldes fournis et Σ ≠ écart  →  REFUSÉ, avec le calcul affiché
    aucun mouvement              →  0 (mois vide, journalisé)
    sinon                        →  catégorisation (regles/*.csv), journal écrit
                                    dans imported/, assertion du solde final

Étapes :
  1. Copier ce fichier dans scripts/ (nom libre, préfixe parser_ conseillé).
  2. Dans config.json : un profil (au minimum « compte » et « regles ») et
     une route dans « sources » vers ce module.
  3. Remplir les trois blocs À ADAPTER ci-dessous.
  4. Mettre au point, sans rien écrire :
         python3 scripts/essayer_parser.py chemin/vers/un_releve.pdf
     sur PLUSIEURS relevés (un avec remboursement, un de janvier, un en devise).
  5. git commit, puis python3 scripts/import.py et scripts/invariants.py.

Convention de signe (commun.py) : montants du point de vue du COMPTE SOURCE,
signe hledger. Compte chèque : dépôt +, retrait −. Carte de crédit : achat −,
paiement +. Les soldes d'une carte sont donc NÉGATIFS dans le Releve.
"""
from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path
from typing import List

# Fonctionne copié dans scripts/ comme laissé dans modeles/.
ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI if (ICI / "commun.py").exists() else ICI.parent / "scripts"))
from commun import Mouvement, Refus, Releve, executer, nfc, parse_montant  # noqa: E402


# ── À ADAPTER (1) : les motifs ───────────────────────────────────────────────
# Valeurs par défaut ici ; un profil peut les remplacer (même nom de clé), ce
# qui permet d'utiliser ce module pour deux variantes d'un même relevé.
# Écrivez et testez-les sur des lignes INVENTÉES du même format
# (regex101.com, saveur « Python »), jamais sur vos vraies lignes en ligne.
MOTIFS = {
    "date_fin": r"P[eé]riode du .* au (?P<jour>\d{2})/(?P<mois>\d{2})/(?P<annee>\d{4})",
    "solde_debut": r"Solde d'ouverture\s+(?P<montant>-?[\d\s]+,\d{2})",
    "solde_fin": r"Solde de cl[oô]ture\s+(?P<montant>-?[\d\s]+,\d{2})",
    "transaction": r"^(?P<jour>\d{2})/(?P<mois>\d{2})\s+(?P<description>.+?)\s+(?P<montant>-?[\d\s]+,\d{2})$",
}


def motif(profil: dict, cle: str) -> "re.Pattern[str]":
    return re.compile(profil.get(cle, MOTIFS[cle]), re.IGNORECASE)


# ── À ADAPTER (2) : extraire le texte ────────────────────────────────────────
def extraire(source: Path) -> List[str]:
    """Le fichier → une liste de lignes de texte, normalisées NFC."""
    if source.suffix.lower() == ".pdf":
        import pdfplumber
        with pdfplumber.open(source) as pdf:
            texte = "\n".join((p.extract_text() or "") for p in pdf.pages)
            # Texte dans le désordre ? Essayez extract_text(layout=True), ou
            # extract_words() trié par position verticale (« top »).
    else:
        texte = source.read_text(encoding="utf-8")  # « latin-1 », « utf-8-sig »…
    return [nfc(l).strip() for l in texte.splitlines() if l.strip()]


def premier(rx: "re.Pattern[str]", lignes: List[str], quoi: str):
    for l in lignes:
        m = rx.search(l)
        if m:
            return m
    raise Refus(f"{quoi} introuvable")


# ── À ADAPTER (3) : lire le relevé ───────────────────────────────────────────
def analyser(source: Path, profil: dict) -> Releve:
    lignes = extraire(source)

    # a) La date de fin de période : elle date l'assertion et sert à deviner
    #    l'année des transactions qui n'impriment que jour/mois.
    m = premier(motif(profil, "date_fin"), lignes, "date de fin de période")
    fin = date(int(m["annee"]), int(m["mois"]), int(m["jour"]))

    # b) Les soldes imprimés. Ne les retirez pas : ce sont eux qui permettent
    #    de refuser un relevé mal lu. (Relevé sans soldes → laissez None, le
    #    fichier sera écrit sans réconciliation ni assertion.)
    debut_rel = parse_montant(premier(motif(profil, "solde_debut"), lignes, "solde d'ouverture")["montant"])
    fin_rel = parse_montant(premier(motif(profil, "solde_fin"), lignes, "solde de clôture")["montant"])

    # c) Les mouvements.
    rx = motif(profil, "transaction")
    mouvements = []
    for l in lignes:
        t = rx.search(l)
        if not t:
            continue
        mois, jour = int(t["mois"]), int(t["jour"])
        annee = fin.year - 1 if mois > fin.month else fin.year  # relevé de janvier
        montant = parse_montant(t["montant"])
        # Si l'institution imprime les retraits en positif (ou les achats d'une
        # carte en positif), inversez ici pour revenir au signe des livres.
        if profil.get("inverser_signe"):
            montant = -montant
        mouvements.append(Mouvement(date(annee, mois, jour), t["description"], montant))

    # Une carte de crédit imprime sa dette en positif : passez alors
    # solde_debut=-debut_rel, solde_fin=-fin_rel (voir parser_pdf_carte.py).
    signe = -1 if profil.get("soldes_en_dette") else 1
    return Releve(mouvements, date_fin=fin,
                  solde_debut=signe * debut_rel, solde_fin=signe * fin_rel)


# ── Ne pas modifier : le contrat attendu par import.py ───────────────────────
def convert(source: Path, sortie: Path, profil: dict) -> int:
    return executer(analyser, source, sortie, profil)


if __name__ == "__main__":
    print("Mise au point : python3 scripts/essayer_parser.py <fichier> --parser <ce_module> --profil <nom>")
