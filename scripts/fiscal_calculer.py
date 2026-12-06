#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gains en capital de l'année, perte apparente et déclencheurs de fin d'année.

    python3 scripts/fiscal_calculer.py --annee 2026 --au 2026-12-07
    python3 scripts/fiscal_calculer.py --dossier exemples/fiscal --annee 2026 --au 2026-12-07

`--au` est obligatoire : le calcul ne lit jamais l'horloge, donc il se refait
à l'identique. Écrit <dossier>/sorties/fiscal_<annee>.json (voir docs/fiscal.md).

Estimation traçable, pas un avis fiscal.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parent
sys.path.insert(0, str(ICI))

from fiscal import VERSION, calendrier, contrat, declencheurs, entrees, quantites  # noqa: E402
from fiscal.evenements import NON_ENREGISTRE  # noqa: E402
from fiscal.nombres import arrondir, texte_quantite  # noqa: E402
from fiscal.pbr import calculer  # noqa: E402
from fiscal.rapprochement import blocages, rapprocher  # noqa: E402
from fiscal.statuts import BLOQUE, CONFIRME, plus_faible  # noqa: E402
from fiscal.taux import TableTaux  # noqa: E402


def m(x) -> str:
    if x is None:
        return "?".rjust(12)
    return "{:>12,.2f}".format(arrondir(x)).replace(",", " ")


def parametre(dossier: Path, annee: int, cle: str, brouillon: bool):
    """Paramètre annuel (fiscal/parametres/<annee>.json). None s'il est absent
    ou si personne ne l'a vérifié, sauf avec --brouillon : un taux d'inclusion
    recopié d'une source périmée ne doit pas produire de chiffre silencieux."""
    p = dossier / ("%d.json" % annee)
    if not p.exists():
        return None
    v = json.loads(p.read_text(encoding="utf-8")).get(cle)
    if not v or not (v.get("verifie_par_humain") or brouillon):
        return None
    return Decimal(str(v["valeur"]))


def biens_bloques_de_l_annee(evs, bloques, annee):
    """Un bien bloqué rend l'année incomplète s'il a bougé en compte non
    enregistré cette année-là, ou s'il y était détenu au 1er janvier."""
    q, actifs = {}, set()
    for e in evs:
        if e.regime != NON_ENREGISTRE:
            continue
        if e.date.year < annee:
            try:
                quantites.appliquer(q, e)
            except quantites.RatioManquant:
                pass
        elif e.date.year == annee:
            actifs.add(e.bien)
    detenus = {b for (_c, b), v in q.items() if v > 0}
    ne = {e.bien for e in evs if e.regime == NON_ENREGISTRE}
    return sorted(b for b in bloques if b in ne and (b in actifs or b in detenus))


def afficher_declencheurs(f6, fs, r1, au, brouillon, couverture):
    print("\nD6 — DERNIER JOUR D'OPÉRATION RÉGLÉE EN %d" % au.year)
    for x in f6:
        if x.statut == declencheurs.BROUILLON and not brouillon:
            print("  %-3s calendrier non vérifié par un humain (--brouillon pour l'afficher quand même)" % x.marche)
        elif x.dernier_jour is None:
            print("  %-3s %s" % (x.marche, x.statut))
        else:
            print("  %-3s %s : opérer au plus tard le %s (règlement %s), %d jours de bourse  [%s]"
                  % (x.marche, x.nom, x.dernier_jour, x.reglement, x.jours_restants, x.statut))

    print("\nD1 — PERTES À RÉCOLTER (gains nets déclarables : %s [%s])" % (m(r1.gains_nets).strip(), r1.statut_gains))
    if not r1.declenche:
        print("  non déclenché : %s" % r1.note)
    else:
        for b, u, v, st in r1.candidats:
            print("  %-24s perte utilisée %s  économie d'impôt %s  [%s]" % (b, m(u), m(v), st))
        print("  couvert : %s sur %s%s" % (m(r1.couvert).strip(), m(r1.gains_nets).strip(),
                                           ("  — " + r1.note) if r1.note else ""))

    print("\nD5 — VENDRE À PERTE SANS PERTE APPARENTE (biens non enregistrés)")
    if couverture and couverture < au:
        print("  ATTENTION : achats connus jusqu'au %s seulement. Vérifier chez le courtier qu'aucun achat"
              " ni DRIP n'a eu lieu depuis, avant de vendre. [provisoire]" % couverture)
    print("  %-24s %-3s %10s %12s %12s  %-11s %-11s %-6s %s" % (
        "titre", "mch", "qté", "PBR", "latent", "dern. achat", "opérer dès", "tout?", "remarques"))
    for f in sorted(fs, key=lambda f: (f.latent is None, f.latent or 0, f.bien)):
        if f.statut == declencheurs.BROUILLON and not brouillon:
            print("  %-24s calendrier non vérifié (--brouillon)" % f.bien)
            continue
        if f.statut.startswith(BLOQUE):
            print("  %-24s %s %s" % (f.bien, f.statut, f.note))
            continue
        rem = []
        if not f.en_annee:
            rem.append("PAS AVANT LA FIN DE %d" % au.year)
        if f.enregistre:
            rem.append("%s aussi en compte enregistré : aucun achat nulle part jusqu'au %s, sinon perte perdue"
                       % (texte_quantite(f.enregistre), f.aucun_achat_jusqu_au))
        for c, j, quoi in f.recurrents:
            rem.append("%s, %s%s : suspendre jusqu'au %s" % (c, quoi, " le %s" % j if j else "", f.aucun_achat_jusqu_au))
        der = f.derniere_acquisition
        print("  %-24s %-3s %10s %s %s  %-11s %-11s %-6s %s" % (
            f.bien[:24], f.marche, texte_quantite(f.quantite), m(f.pbr), m(f.latent),
            der[0].isoformat() if der else "—", f.premiere_operation, "oui" if f.vente_totale_suffit else "non",
            " ; ".join(rem)))
    print("  Après la vente : aucun rachat du titre, dans aucun compte (DRIP compris), avant règlement + 30 jours.")
    print("  « tout? oui » : aucun compte enregistré n'en détient ; vendre TOUTE la position et ne rien racheter")
    print("  pendant 30 jours évite la perte apparente, même après un achat récent.")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--annee", type=int, required=True)
    ap.add_argument("--au", required=True, help="date de calcul AAAA-MM-JJ (jamais l'horloge)")
    ap.add_argument("--dossier", type=Path, default=RACINE / "fiscal" / "donnees",
                    help="dossier des CSV canoniques (défaut : fiscal/donnees)")
    ap.add_argument("--parametres", type=Path, default=RACINE / "fiscal" / "parametres")
    ap.add_argument("--brouillon", action="store_true",
                    help="utiliser aussi les paramètres que personne n'a encore vérifiés")
    a = ap.parse_args()
    au = date.fromisoformat(a.au)

    cals = calendrier.charger(a.parametres / "calendriers.json")
    dos = entrees.charger(a.dossier, cals)
    releves = [r for r in dos.releves if r.date <= au]
    ecarts = rapprocher(dos.evenements, releves)
    bl_rappro, incertains = blocages(ecarts, dos.regime)
    for b, raisons in dos.anomalies.items():
        bl_rappro.setdefault(b, []).extend(raisons)
    couverture = dos.couverture if dos.couverture and dos.couverture <= au else None
    attest = "tous" if dos.saisies.get("aucune_personne_affiliee") else dos.saisies.get("affilie_atteste")
    r = calculer(dos.evenements, TableTaux.depuis_dossier(a.dossier / "taux"), au, affilie_atteste=attest,
                 bloques_initiaux=bl_rappro, incertains=incertains, couverture=couverture)

    print("MODULE FISCAL %s — année %d, calcul au %s — ESTIMATION, PAS UN AVIS FISCAL" % (VERSION, a.annee, au))
    print("dossier : %s (%d événements, %d relevés d'avoirs)" % (a.dossier, len(dos.evenements), len(releves)))
    print("relevés connus jusqu'au %s pour tous les comptes" % (couverture or "?"))
    for x in dos.avertissements:
        print("  ⚠️  " + x)

    print("\nRAPPROCHEMENT avec les relevés : %d écart(s)" % len(ecarts))
    for x in ecarts:
        print("  %-22s %-24s relevé %s  calcul %s  (%s)" % (x.compte, x.bien, texte_quantite(x.releve),
                                                          texte_quantite(x.calcul), x.date))

    bl_annee = biens_bloques_de_l_annee(dos.evenements, r.bloques, a.annee)
    if r.bloques:
        print("\nBLOQUÉS : rien n'est calculé pour ces titres")
        for b in sorted(r.bloques):
            print("  %-24s %s" % (b, r.bloques[b][0]))
            for x in r.bloques[b][1:3]:
                print("  %-24s %s" % ("", x))

    ds = [d for d in r.dispositions if d.annee == a.annee]
    print("\nDISPOSITIONS %d (comptes non enregistrés, date de règlement)" % a.annee)
    print("  %-10s %-24s %8s %12s %12s %12s %12s  %s" % ("date", "titre", "qté", "produit", "PBR+frais",
                                                       "gain", "déclarable", "statut"))
    total, statut = Decimal("0"), CONFIRME
    for d in ds:
        total += d.gain_declarable
        statut = plus_faible(statut, d.statut)
        print("  %s %-24s %8s %s %s %s %s  %s %s" % (
            d.date, d.bien[:24], texte_quantite(d.quantite), m(d.produit), m(d.pbr + d.depenses), m(d.gain),
            m(d.gain_declarable), d.statut, ",".join(d.notes)))
    print("  gain net déclarable %s  [%s]%s" % (m(total).strip(), statut,
          "  — INCOMPLET, titres bloqués : %s" % ", ".join(bl_annee) if bl_annee else ""))
    if r.defauts_appliques:
        print("  défauts appliqués : %d (p. ex. %s)" % (len(r.defauts_appliques), r.defauts_appliques[0]))

    f6 = fs = r1 = None
    if a.annee == au.year:
        f6 = declencheurs.d6(cals, au.year, au)
        fs = declencheurs.d5(dos.evenements, r.positions, au, cals, dos.achats_periodiques, dos.valeurs,
                             couverture, dos.saisies.get("marches"))
        tm = dos.saisies.get("taux_marginal")
        r1 = declencheurs.d1(total, statut, fs, parametre(a.parametres, a.annee, "taux_inclusion", a.brouillon),
                             Decimal(str(tm)) if tm is not None else None)
        afficher_declencheurs(f6, fs, r1, au, a.brouillon, couverture)

    empreintes = dict(dos.empreintes)
    for p in sorted(a.parametres.glob("*.json")):
        empreintes["parametres/" + p.name] = entrees._empreinte(p)
    doc = contrat.construire(a.annee, au, r, {"version_module": VERSION, "empreintes": empreintes,
                                              "brouillon": a.brouillon}, bl_annee, r1, fs, f6, couverture)
    sortie = a.dossier / "sorties" / ("fiscal_%d.json" % a.annee)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(contrat.serialiser(doc), encoding="utf-8")
    print("\n→ %s" % sortie)


if __name__ == "__main__":
    main()
