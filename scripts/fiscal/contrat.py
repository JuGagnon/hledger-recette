# -*- coding: utf-8 -*-
"""Le fichier de sortie fiscal_<annee>.json : ce que lisent un tableau de
bord, un dossier annuel ou une IA.

Déterministe : aucune lecture de l'horloge, montants en chaînes arrondies au
cent, listes triées, clés triées. Mêmes entrées → mêmes octets, donc un
`git diff` de la sortie montre exactement ce qui a changé.

Les sections pas encore calculées sont présentes avec
`statut: non_implemente` : le lecteur sait qu'elles manquent au lieu de
croire qu'elles valent zéro.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal

from .nombres import arrondir, texte_quantite
from .statuts import CONFIRME, plus_faible

SCHEMA = "0.1"
FENETRE = 30
AVERTISSEMENT = ("Estimation traçable, pas un avis fiscal. Les feuillets et "
                 "les avis de cotisation font foi.")

NON_IMPLEMENTE = {
    "revenus": "dividendes, intérêts, distributions",
    "frais_placement": "frais déductibles",
    "regimes": "plafonds et cotisations CELI / REER",
    "t1135": "biens étrangers déterminés",
    "caracterisation": "capital ou revenu d'entreprise",
    "feuillets": "rapprochement avec les feuillets (T5008, RL-18…)",
}


def _m(x):
    return None if x is None else str(arrondir(x))


def _q(x):
    return None if x is None else texte_quantite(x)


def _j(d):
    return d.isoformat() if d else None


def _disposition(d):
    return {
        "date": _j(d.date), "date_operation": _j(d.date_operation), "bien": d.bien,
        "nature": d.nature, "quantite": _q(d.quantite), "produit": _m(d.produit),
        "depenses": _m(d.depenses), "pbr": _m(d.pbr), "gain": _m(d.gain),
        "perte_refusee": _m(d.perte_refusee), "perte_perdue": _m(d.perte_perdue),
        "gain_declarable": _m(d.gain_declarable), "statut": d.statut,
        "notes": sorted(d.notes), "sources": list(d.sources),
    }


def construire(annee, au, resultat, meta, biens_bloques, d1=None, d5=None, d6=None,
               couverture=None) -> dict:
    """resultat : pbr.Resultat. meta : {version_module, empreintes: {fichier:
    sha256}, brouillon}. biens_bloques : biens non enregistrés bloqués qui
    touchent l'année. d1, d5, d6 : année en cours seulement."""
    ds = sorted((d for d in resultat.dispositions if d.annee == annee),
                key=lambda d: (d.date, d.date_operation or d.date, d.bien, d.sources[:1]))
    total, statut, par_titre = Decimal("0"), CONFIRME, {}
    for d in ds:
        total += d.gain_declarable
        statut = plus_faible(statut, d.statut)
        t = par_titre.setdefault(d.bien, {"n": 0, "gain": Decimal("0"),
                                          "declarable": Decimal("0"), "statut": CONFIRME})
        t["n"] += 1
        t["gain"] += d.gain
        t["declarable"] += d.gain_declarable
        t["statut"] = plus_faible(t["statut"], d.statut)

    doc = {
        "schema_version": SCHEMA,
        "meta": {
            "annee": annee, "au": _j(au), "avertissement": AVERTISSEMENT,
            "version_module": meta.get("version_module"),
            "etat": "en_cours" if au <= date(annee, 12, 31) else "estime",
            "brouillon": bool(meta.get("brouillon")),
            "releves_jusqu_au": _j(couverture),
        },
        "gains": {
            "titres": {
                "gain_net_declarable": _m(total), "statut": statut,
                "incomplet": bool(biens_bloques), "biens_bloques": sorted(biens_bloques),
                "par_titre": {b: {"n": t["n"], "gain": _m(t["gain"]), "declarable": _m(t["declarable"]),
                                  "statut": t["statut"]} for b, t in par_titre.items()},
                "dispositions": [_disposition(d) for d in ds],
            },
            "crypto": {"statut": "non_implemente", "etape": "cryptoactifs"},
        },
        "perte_apparente": [
            {"date": _j(d.date), "bien": d.bien, "refusee": _m(d.perte_refusee),
             "perdue": _m(d.perte_perdue), "ajoutee_au_pbr": _m(d.perte_refusee - d.perte_perdue),
             "statut": d.statut, "notes": sorted(d.notes)}
            for d in ds if d.perte_refusee],
        "bloques": {b: list(r) for b, r in sorted(resultat.bloques.items())},
        "provenance": {"entrees": dict(sorted(meta.get("empreintes", {}).items()))},
    }
    for cle, etape in NON_IMPLEMENTE.items():
        doc[cle] = {"statut": "non_implemente", "etape": etape}

    if au.year != annee:
        for cle in ("latents", "declencheurs", "calendrier"):
            doc[cle] = {"statut": "sans_objet", "raison": "année close"}
        return doc

    d5 = sorted(d5 or [], key=lambda f: f.bien)
    doc["latents"] = [
        {"bien": f.bien, "marche": f.marche, "quantite": _q(f.quantite), "pbr": _m(f.pbr),
         "valeur": _m(f.valeur), "date_valeur": _j(f.date_valeur), "latent": _m(f.latent),
         "statut": f.statut} for f in d5]
    doc["declencheurs"] = {
        "D1": None if d1 is None else {
            "declenche": d1.declenche, "gains_nets": _m(d1.gains_nets), "statut_gains": d1.statut_gains,
            "couvert": _m(d1.couvert), "note": d1.note,
            "candidats": [{"bien": b, "perte_utilisee": _m(u), "economie_impot": _m(v), "statut": s}
                          for b, u, v, s in d1.candidats]},
        "D5": [
            {"bien": f.bien, "marche": f.marche, "premiere_operation": _j(f.premiere_operation),
             "reglement": _j(f.reglement), "aucun_achat_jusqu_au": _j(f.aucun_achat_jusqu_au),
             "en_annee": f.en_annee, "vente_totale_suffit": f.vente_totale_suffit,
             "quantite_enregistree": _q(f.enregistre),
             "derniere_acquisition": None if not f.derniere_acquisition else
             {"date": _j(f.derniere_acquisition[0]), "compte": f.derniere_acquisition[1]},
             "achats_recurrents": [{"compte": c, "date": _j(j), "nature": n} for c, j, n in f.recurrents],
             "statut": f.statut, "note": f.note} for f in d5],
    }
    doc["calendrier"] = {
        "dernier_jour_operation": [
            {"marche": x.marche, "nom": x.nom, "date": _j(x.dernier_jour), "reglement": _j(x.reglement),
             "jours_de_bourse_restants": x.jours_restants, "statut": x.statut} for x in (d6 or [])],
        "fenetres_perte_apparente_en_cours": [
            {"bien": d.bien, "vente": _j(d.date), "fin": _j(d.date + timedelta(days=FENETRE))}
            for d in ds if d.gain < 0 and d.date + timedelta(days=FENETRE) >= au],
    }
    return doc


def serialiser(doc) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
