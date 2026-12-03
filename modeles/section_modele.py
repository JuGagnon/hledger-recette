#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MODÈLE DE SECTION pour le tableau de bord — à copier pour ajouter vos vues.

Une section est une fonction qui reçoit `d` (les données déjà calculées par
tableau_de_bord.calculer) et retourne un fragment HTML. Ce fichier en
définit deux, branchées dans la démo par config.json :

    "tableau_de_bord": {
      "modules":  ["modeles/section_modele.py"],
      "sections": ["tuiles", "valeur_nette", "mois", "a_classer",
                   "plus_grosses_depenses", "categories", "cartes"]
    }

Pour la vôtre : copiez ce fichier (où vous voulez, par ex. scripts/mes_sections.py),
écrivez une fonction, ajoutez-la au dict SECTIONS en bas, puis son nom dans
« sections ». tableau_de_bord.py n'a pas à être modifié.

Ce que contient `d` :
    d["mois"]        les mois affichés, ["2026-01", …] (complets, dans l'ordre)
    d["lignes"]      une ligne par mois : mois, revenus, depenses, epargne, taux
    d["categories"]  [(compte, moyenne mensuelle)], du plus gros au plus petit
    d["cartes"]      {compte: {solde, releve, date, ok}}
    d["txs"]         TOUTES les transactions des livres (commun.Transaction :
                     date, description, postings[compte, montant, devise], brut)
    d["exclus"]      comptes exclus des vues (config « comptes_exclus »)
    d["devise"]      devise des vues
    d["cfg"]         la configuration complète (pour vos propres clés)

Briques : bloc(titre, html), tuile(libellé, valeur, sous-titre),
barre(fraction, "rev"|"dep"), argent(montant), pct(x), svg_ligne(points).
Les montants des postings suivent le signe hledger : une dépense est un
posting Expenses POSITIF.
"""
from __future__ import annotations

import html
from collections import Counter
from decimal import Decimal

from tableau_de_bord import argent, barre, bloc, exclu, mois_de  # noqa: E402


def a_classer(d: dict) -> str:
    """Ce qui attend encore une règle de catégorisation (Expenses:Divers…)."""
    comptes = d["cfg"].get("tableau_de_bord", {}).get("comptes_a_classer",
                                                    ["Expenses:Divers", "Revenues:Divers"])
    compte_par_desc, total = Counter(), Decimal(0)
    for t in d["txs"]:
        if mois_de(t.date) not in d["mois"]:
            continue
        for p in t.postings:
            if p.compte in comptes and p.montant is not None:
                compte_par_desc[t.brut or t.description] += 1
                total += abs(p.montant)
    if not compte_par_desc:
        return bloc("À classer", "<p class='muet'>Rien dans Divers : toutes les transactions ont une règle.</p>")
    items = "".join(f"<li>{html.escape(desc)} <span class='muet'>× {n}</span></li>"
                    for desc, n in compte_par_desc.most_common(8))
    return bloc("À classer",
                f"<p class='muet'>{sum(compte_par_desc.values())} transactions, {argent(total)} — "
                f"ajoutez des règles dans <code>regles/categorisation.csv</code>, "
                f"puis <code>python3 scripts/import.py --force</code>.</p>"
                f"<ul>{items}</ul>")


def plus_grosses_depenses(d: dict, combien: int = 8) -> str:
    """Les plus grosses dépenses du dernier mois affiché."""
    if not d["mois"]:
        return ""
    dernier = d["mois"][-1]
    depenses = []
    for t in d["txs"]:
        if mois_de(t.date) != dernier:
            continue
        for p in t.postings:
            if (p.compte.startswith("Expenses") and p.montant and p.montant > 0
                    and p.devise == d["devise"] and not exclu(p.compte, d["exclus"])):
                depenses.append((p.montant, t.date, t.description, p.compte))
    depenses.sort(key=lambda x: -x[0])
    if not depenses:
        return ""
    plus_grosse = float(depenses[0][0])
    rangs = "".join(
        f"<tr><td>{dt}</td><td>{html.escape(desc)}</td>"
        f"<td class='muet'>{html.escape(compte.split(':', 1)[-1])}</td>"
        f"<td class='num'>{argent(m)}</td><td class='barres'>{barre(float(m) / plus_grosse)}</td></tr>"
        for m, dt, desc, compte in depenses[:combien])
    return bloc(f"Plus grosses dépenses — {dernier}", f"<table><tbody>{rangs}</tbody></table>")


# Nom utilisé dans config.json → fonction.
SECTIONS = {
    "a_classer": a_classer,
    "plus_grosses_depenses": plus_grosses_depenses,
}
