#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Paiements récurrents : abonnements, loyer, forfaits… trouvés dans les livres.

    python3 scripts/abonnements.py            # rapport texte
    (section « abonnements » du tableau de bord, via config.json)

On regroupe les dépenses par description (après catégorisation : les règles
ont déjà unifié « NETFLIX.COM 866… » et « Netflix ») et on garde les groupes
dont les dates tombent à intervalles réguliers : chaque mois, chaque
trimestre ou chaque année. Pour chacun : montant, prochain prélèvement prévu,
coût annuel, et une hausse de prix si le dernier montant dépasse le
précédent (un changement de forfait aussi).

Un paiement à montant variable (électricité) est gardé mais marqué
« variable » ; son coût annuel est une moyenne. Un paiement qui ne revient
plus (le dernier date de plus d'une période et d'une marge) est « arrêté » :
utile pour vérifier qu'un abonnement résilié l'est vraiment.

La date de référence est la dernière transaction des livres, jamais
l'horloge : le rapport ne change que si les livres changent.

Réglages facultatifs, config.json → « abonnements » :
    "ignorer":        motifs regex de descriptions à écarter (ex. retraits au guichet)
    "min_occurrences": nombre minimal de paiements mensuels (défaut 3)
"""
from __future__ import annotations

import calendar
import html
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

# Périodes reconnues : nom, mois entre deux paiements, écart toléré (jours)
# sur l'intervalle, marge avant de déclarer le paiement arrêté (jours).
PERIODES = (
    ("mensuel", 1, (25, 35), 10),
    ("trimestriel", 3, (85, 97), 20),
    ("annuel", 12, (350, 380), 30),
)
# Montants à ±3 % l'un de l'autre : le même prix. La marge absorbe un
# abonnement facturé en devise, dont le montant en CAD bouge avec le taux.
ECART_FIXE = Decimal("0.03")
# Deux paiements du même nom dont les montants diffèrent de plus de 30 % et
# qui ne se suivent pas sont deux abonnements distincts (ex. un forfait et un
# supplément facturés à d'autres dates sous le même nom).
ECART_GROUPE = Decimal("0.30")


@dataclass
class Recurrent:
    description: str
    compte: str
    periode: str
    paiements: List[tuple]            # (date, montant), du plus ancien au plus récent
    fixe: bool = True
    changement: Optional[Decimal] = None  # dernier changement de prix, fraction (+0.10 = +10 %)
    actif: bool = True
    prochain: Optional[date] = None
    notes: List[str] = field(default_factory=list)

    @property
    def dernier(self) -> Decimal:
        return self.paiements[-1][1]

    @property
    def cout_annuel(self) -> Decimal:
        par_an = {"mensuel": 12, "trimestriel": 4, "annuel": 1}[self.periode]
        if self.fixe:
            return self.dernier * par_an
        recents = [m for _, m in self.paiements[-par_an:]]
        return sum(recents, Decimal(0)) / len(recents) * par_an


def cle(description: str) -> str:
    """Clé de regroupement : sans accents, minuscules, sans chiffres ni
    ponctuation (numéros de référence, dates, villes à code)."""
    s = unicodedata.normalize("NFKD", description)
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    s = re.sub(r"[^a-z]+", " ", s)
    return " ".join(s.split())


def ajouter_mois(d: date, n: int) -> date:
    m = d.month - 1 + n
    a, m = d.year + m // 12, m % 12 + 1
    return date(a, m, min(d.day, calendar.monthrange(a, m)[1]))


def _periode(dates: List[date]):
    ecarts = [(b - a).days for a, b in zip(dates, dates[1:])]
    for nom, mois, (bas, haut), marge in PERIODES:
        if ecarts and all(bas <= e <= haut for e in ecarts):
            return nom, mois, marge
    return None


def detecter(txs, devise="CAD", exclus=(), ignorer=(), min_occurrences=3) -> List[Recurrent]:
    """txs : commun.Transaction. Ne regarde que les dépenses (postings
    Expenses positifs) dans `devise`, hors comptes `exclus` et leurs sous-comptes."""
    motifs = [re.compile(m, re.I) for m in ignorer]
    groupes: Dict[str, list] = {}
    reference = None
    for t in txs:
        reference = t.date if reference is None or t.date > reference else reference
        if any(m.search(t.description) for m in motifs):
            continue
        for p in t.postings:
            if (p.compte.startswith("Expenses") and p.montant is not None and p.montant > 0
                    and p.devise == devise and not any(p.compte == x or p.compte.startswith(x + ":") for x in exclus)):
                groupes.setdefault(cle(t.description), []).append((t.date, p.montant, t.description, p.compte))

    out = []
    for lignes in groupes.values():
        # Deux paiements le même jour (achat en deux temps) comptent pour un.
        par_jour: Dict[date, list] = {}
        for d, m, desc, compte in sorted(lignes, key=lambda x: x[0]):
            par_jour.setdefault(d, [d, Decimal(0), desc, compte])[1] += m
        lignes = sorted(par_jour.values(), key=lambda x: x[0])
        r = _serie(lignes, reference, min_occurrences)
        if r is not None:
            out.append(r)
            continue
        # Irrégulier en bloc : peut-être deux abonnements sous le même nom.
        for sous in _par_montant(lignes):
            r = _serie(sous, reference, min_occurrences)
            if r is not None:
                out.append(r)
    out.sort(key=lambda r: (not r.actif, -r.cout_annuel, r.description))
    return out


def _proches(a: Decimal, b: Decimal, ecart: Decimal) -> bool:
    return abs(a - b) <= max(a, b) * ecart


def _par_montant(lignes) -> List[list]:
    """Sépare les paiements d'un même nom par montant : chaque groupe réunit
    des montants à moins de ECART_GROUPE les uns des autres."""
    groupes: List[list] = []
    for x in sorted(lignes, key=lambda x: x[1]):
        if groupes and _proches(groupes[-1][0][1], x[1], ECART_GROUPE):
            groupes[-1].append(x)
        else:
            groupes.append([x])
    return [sorted(g, key=lambda x: x[0]) for g in groupes if len(g) >= 2]


def _serie(lignes, reference, min_occurrences) -> Optional[Recurrent]:
    """lignes : [date, montant, description, compte] triées par date."""
    dates = [x[0] for x in lignes]
    p = _periode(dates)
    if p is None:
        return None
    nom, mois, marge = p
    if len(lignes) < (min_occurrences if nom == "mensuel" else 2):
        return None
    montants = [x[1] for x in lignes]
    dernier = montants[-1]
    r = Recurrent(description=lignes[-1][2], compte=lignes[-1][3], periode=nom,
                  paiements=[(x[0], x[1]) for x in lignes])
    # Le prix actuel : les derniers paiements proches du dernier montant.
    n = 0
    while n < len(montants) and _proches(montants[-1 - n], dernier, ECART_FIXE):
        n += 1
    avant = montants[:-n][-3:]
    if avant:
        if all(_proches(m, avant[-1], ECART_FIXE) for m in avant):
            r.changement = (dernier - avant[-1]) / avant[-1]   # un palier : le prix a changé
        else:
            r.fixe = False                                     # le montant bouge sans cesse
    r.prochain = ajouter_mois(dates[-1], mois)
    r.actif = reference <= r.prochain + timedelta(days=marge)
    return r


def _remarques(r) -> List[str]:
    rem = []
    if not r.fixe:
        rem.append("variable")
    if r.changement:
        rem.append("%s %+.0f %%" % ("hausse" if r.changement > 0 else "baisse", r.changement * 100))
    return rem


# ── Tableau de bord ──────────────────────────────────────────────────────────

def _cents(x) -> str:
    return "{:,.2f} $".format(x).replace(",", " ").replace(".", ",")


def section(d: dict) -> str:
    from tableau_de_bord import argent, bloc   # importé ici : le rapport texte s'en passe

    reglages = d["cfg"].get("abonnements", {})
    rs = detecter(d["txs"], d["devise"], d["exclus"], reglages.get("ignorer", []),
                  reglages.get("min_occurrences", 3))
    actifs = [r for r in rs if r.actif]
    if not actifs:
        return bloc("Paiements récurrents", "<p class='muet'>Aucun paiement récurrent détecté.</p>")
    total = sum((r.cout_annuel for r in actifs), Decimal(0))
    rangs = []
    for r in actifs:
        rem = [f"<span class='neg'>{x}</span>" if x.startswith("hausse") else x for x in _remarques(r)]
        rangs.append(
            f"<tr><td>{html.escape(r.description)}</td><td class='muet'>{r.periode}</td>"
            f"<td class='num'>{'≈ ' if not r.fixe else ''}{_cents(r.dernier)}</td>"
            f"<td>{r.prochain.isoformat()}</td><td class='num'>{argent(r.cout_annuel)}</td>"
            f"<td class='muet'>{' · '.join(rem)}</td></tr>")
    arretes = [r for r in rs if not r.actif]
    pied = ""
    if arretes:
        pied = ("<p class='muet'>Arrêtés (plus de prélèvement depuis une période) : "
                + ", ".join(html.escape(r.description) for r in arretes) + "</p>")
    return bloc("Paiements récurrents",
                f"<p class='muet'>{len(actifs)} paiements, {argent(total)} par an.</p>"
                "<table><thead><tr><th>Description</th><th>Période</th><th class='num'>Montant</th>"
                "<th>Prochain</th><th class='num'>Par an</th><th></th></tr></thead>"
                f"<tbody>{''.join(rangs)}</tbody></table>{pied}")


SECTIONS = {"abonnements": section}


# ── Rapport texte ────────────────────────────────────────────────────────────

def main():
    from commun import RACINE, charger_config, lire_livres
    cfg = charger_config()
    tb, reglages = cfg.get("tableau_de_bord", {}), cfg.get("abonnements", {})
    rs = detecter(lire_livres(RACINE / "journal" / "main.journal"), tb.get("devise", "CAD"),
                  tb.get("comptes_exclus", []), reglages.get("ignorer", []), reglages.get("min_occurrences", 3))
    if not rs:
        print("Aucun paiement récurrent détecté.")
        return
    total = Decimal(0)
    print(f"{'description':32} {'période':12} {'montant':>10} {'prochain':10} {'par an':>10}  remarques")
    for r in rs:
        rem = ([] if r.actif else ["ARRÊTÉ ?"]) + _remarques(r)
        if r.actif:
            total += r.cout_annuel
        print(f"{r.description[:32]:32} {r.periode:12} {r.dernier:>10.2f} {r.prochain.isoformat():10} "
              f"{r.cout_annuel:>10.2f}  {', '.join(rem)}")
    print(f"\nTotal des paiements actifs : {total:.2f} par an")


if __name__ == "__main__":
    main()
