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

Seule compte la suite régulière la plus récente : un mois manquant dans
l'historique ne masque pas l'abonnement actuel. Il faut trois paiements
pour un mensuel ou un trimestriel, deux pour un annuel (à quelques jours de
la même date, montants à ±10 %). « Arrêté » se juge à la dernière date du
compte qui paie : une carte dont le dernier relevé n'est pas encore importé
ne fait pas de faux arrêts.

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
# sur l'intervalle, nombre minimal de paiements, marge avant de déclarer le
# paiement arrêté (jours). Un renouvellement annuel tombe à quelques jours
# près à la même date : la fenêtre étroite écarte deux visites au même
# commerce à un an d'écart.
PERIODES = (
    ("mensuel", 1, (25, 35), 3, 10),
    ("trimestriel", 3, (85, 97), 3, 20),
    ("annuel", 12, (358, 372), 2, 30),
)
PAR_AN = {"mensuel": 12, "trimestriel": 4, "annuel": 1}
# Montants à ±3 % l'un de l'autre : le même prix. La marge absorbe un
# abonnement facturé en devise, dont le montant en CAD bouge avec le taux.
ECART_FIXE = Decimal("0.03")
# Paiements du même nom à plus de 10 % l'un de l'autre, hors de la série
# principale : peut-être un autre abonnement (second forfait, forfait résilié).
ECART_GROUPE = Decimal("0.10")
# Une série de deux paiements seulement (annuel) : montants à ±10 %.
ECART_DEUX = Decimal("0.10")
# D'un paiement au suivant, au-delà de 25 % : un saut de prix.
ECART_SAUT = Decimal("0.25")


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
        par_an = PAR_AN[self.periode]
        if self.fixe:
            return self.dernier * par_an
        recents = [m for _, m in self.paiements[-par_an:]]
        return sum(recents, Decimal(0)) / len(recents) * par_an


def cle(description: str) -> str:
    """Clé de regroupement : sans accents, minuscules, sans chiffres ni
    ponctuation (numéros de référence, dates, villes à code), sans le texte
    entre parenthèses : « Logiciel » et « Logiciel (Éditeur Inc) », ou une
    conversion « (23.00 USD @ 1.43) », donnent la même clé."""
    s = re.sub(r"\([^)]*\)", " ", description)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    s = re.sub(r"[^a-z]+", " ", s)
    return " ".join(s.split())


def ajouter_mois(d: date, n: int) -> date:
    m = d.month - 1 + n
    a, m = d.year + m // 12, m % 12 + 1
    return date(a, m, min(d.day, calendar.monthrange(a, m)[1]))


def _proches(a: Decimal, b: Decimal, ecart: Decimal) -> bool:
    return abs(a - b) <= max(a, b) * ecart


def detecter(txs, devise="CAD", exclus=(), ignorer=(), min_occurrences=3) -> List[Recurrent]:
    """txs : commun.Transaction. Ne regarde que les dépenses (postings
    Expenses positifs) dans `devise`, hors comptes `exclus` et leurs sous-comptes."""
    motifs = [re.compile(m, re.I) for m in ignorer]
    groupes: Dict[str, list] = {}
    # Dernière date vue de chaque compte payeur : le relevé d'une carte peut
    # s'arrêter avant celui du compte chèque, et un abonnement payé par cette
    # carte n'est pas « arrêté » pour autant.
    references: Dict[Optional[str], date] = {}
    reference = None
    for t in txs:
        reference = t.date if reference is None or t.date > reference else reference
        for p in t.postings:
            if not p.compte.startswith("Expenses") and t.date > references.get(p.compte, date.min):
                references[p.compte] = t.date
        if any(m.search(t.description) for m in motifs):
            continue
        payeur = next((p.compte for p in t.postings if not p.compte.startswith("Expenses")), None)
        for p in t.postings:
            if (p.compte.startswith("Expenses") and p.montant is not None and p.montant > 0
                    and p.devise == devise and not any(p.compte == x or p.compte.startswith(x + ":") for x in exclus)):
                groupes.setdefault(cle(t.description), []).append(
                    (t.date, p.montant, t.description, p.compte, payeur))
    references[None] = reference

    out = []
    for lignes in groupes.values():
        # Deux paiements le même jour (achat en deux temps) comptent pour un.
        par_jour: Dict[date, list] = {}
        for d, m, desc, compte, payeur in sorted(lignes, key=lambda x: x[0]):
            par_jour.setdefault(d, [d, Decimal(0), desc, compte, payeur])[1] += m
        lignes = sorted(par_jour.values(), key=lambda x: x[0])
        trouves = []
        suite, r = _serie(lignes, references, min_occurrences)
        if r is not None:
            trouves.append(r)
            pris = {id(x) for x in suite}
            lignes = [x for x in lignes if id(x) not in pris]
        # Le reste : peut-être d'autres abonnements sous le même nom (un
        # second forfait, un forfait résilié). Pas d'annuel ici : dans un
        # commerce fréquenté, deux achats du même montant à un an d'écart
        # sont une coïncidence. Un groupe au prix d'une série déjà trouvée
        # n'en est que l'historique.
        for sous in _par_montant(lignes):
            if any(_proches(sous[-1][1], t.dernier, ECART_GROUPE) for t in trouves):
                continue
            _s, r = _serie(sous, references, min_occurrences, PERIODES[:2])
            if r is not None:
                trouves.append(r)
        out.extend(trouves)
    out.sort(key=lambda r: (not r.actif, -r.cout_annuel, r.description))
    return out


def _suite_reguliere(lignes, bas, haut):
    """Les derniers paiements, en remontant depuis le plus récent tant que
    l'intervalle reste dans la fenêtre : un trou ou un vieil historique
    n'empêche pas de reconnaître l'abonnement actuel.

    Un saut de montant (plus de ECART_SAUT d'un paiement au suivant) n'est
    accepté qu'une fois, et seulement si l'ancien prix tenait au moins deux
    paiements réguliers : c'est un changement de forfait. Sinon, le paiement
    d'avant est un supplément facturé sous le même nom (l'usage en sus d'un
    forfait, par exemple), et la suite s'arrête là."""
    def regulier(a, b):
        return bas <= (b[0] - a[0]).days <= haut

    k, saute = len(lignes) - 1, False
    while k > 0 and regulier(lignes[k - 1], lignes[k]):
        if not _proches(lignes[k - 1][1], lignes[k][1], ECART_SAUT):
            ancien_stable = (k >= 2 and regulier(lignes[k - 2], lignes[k - 1])
                             and _proches(lignes[k - 2][1], lignes[k - 1][1], ECART_SAUT))
            if saute or not ancien_stable:
                break
            saute = True
        k -= 1
    return lignes[k:]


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


def _serie(lignes, references, min_occurrences, periodes=PERIODES):
    """lignes : [date, montant, description, compte, payeur] triées par date.
    Renvoie (paiements retenus, Recurrent) ou (None, None)."""
    for nom, mois, (bas, haut), minimum, marge in periodes:
        suite = _suite_reguliere(lignes, bas, haut)
        if nom == "mensuel":
            minimum = min_occurrences
        if len(suite) < minimum:
            continue
        if len(suite) == 2 and not _proches(suite[0][1], suite[1][1], ECART_DEUX):
            continue
        break
    else:
        return None, None
    montants = [x[1] for x in suite]
    dernier = montants[-1]
    r = Recurrent(description=suite[-1][2], compte=suite[-1][3], periode=nom,
                  paiements=[(x[0], x[1]) for x in suite])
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
    r.prochain = ajouter_mois(suite[-1][0], mois)
    r.actif = references[suite[-1][4]] <= r.prochain + timedelta(days=marge)
    return suite, r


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
