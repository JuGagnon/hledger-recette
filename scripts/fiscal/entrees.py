# -*- coding: utf-8 -*-
"""Lecture des fichiers CSV canoniques d'un dossier fiscal.

Le module ne connaît aucun courtier : chaque relevé est d'abord traduit,
par vous ou par un parser, dans ces quelques fichiers (docs/fiscal.md) :

    comptes.csv            compte,regime
    operations.csv         date_operation,date_reglement,compte,evt,titre,quantite,
                           devise,montant,frais,ratio,titre_nouveau,decision,statut,note
    ouvertures.csv         date,compte,titre,quantite,pbr_cad,statut,note     (facultatif)
    avoirs.csv             date,compte,titre,quantite,valeur_cad              (facultatif)
    achats_periodiques.csv compte,titre,frequence,fin,drip                    (facultatif)
    saisies.json           taux marginal, attestation « aucune personne affiliée »…
    taux/<DEVISE>_CAD.csv  date,taux

Une ligne invalide n'arrête pas tout : elle devient une anomalie qui BLOQUE
le titre concerné. Un calcul partiel qui dit ce qui manque vaut mieux qu'un
calcul complet faux.
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Dict, List, Optional

from .calendrier import HorsCouverture
from .declencheurs import marche_de
from .evenements import TYPES, Evenement, NON_ENREGISTRE
from .rapprochement import Releve

ZERO = Decimal("0")
REGIMES = ("non_enregistre", "celi", "reer", "celiapp", "ferr", "cri", "frv", "reee", "rpdb", "affilie")
# Opérations qui passent par une chambre de compensation (date de règlement
# T+n) ; les autres prennent effet à leur date.
NEGOCIEES = ("achat", "vente")


@dataclass
class Dossier:
    evenements: List[Evenement]
    regimes: Dict[str, str]
    releves: List[Releve]
    valeurs: Dict[str, tuple]               # bien → (valeur CAD, date)
    achats_periodiques: List[dict]
    saisies: dict
    couverture: Optional[date]
    anomalies: Dict[str, List[str]] = field(default_factory=dict)   # bien → raisons
    avertissements: List[str] = field(default_factory=list)
    empreintes: Dict[str, str] = field(default_factory=dict)

    def regime(self, compte):
        return self.regimes.get(compte)


def option_canonique(titre: str) -> Optional[str]:
    """« SOUS|C|EXERCICE|AAAA-MM-JJ » (C = call, P = put), exercice sans zéros
    inutiles : relevés et saisies doivent nommer la série de la même façon,
    sinon une même option devient deux biens. None si mal formé."""
    p = (titre or "").split("|")
    if len(p) != 4 or p[1].upper() not in ("C", "P"):
        return None
    try:
        exercice = Decimal(p[2])
        date.fromisoformat(p[3])
    except (InvalidOperation, ValueError):
        return None
    return "%s|%s|%s|%s" % (p[0].upper(), p[1].upper(), "{:f}".format(exercice.normalize()), p[3])


def _lire(chemin: Path) -> List[dict]:
    if not chemin.exists():
        return []
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        return [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]


def _dec(s, defaut=None):
    if s in (None, ""):
        return defaut
    return Decimal(s.replace(" ", "").replace(",", "."))


def _jour(s):
    return date.fromisoformat(s) if s else None


def _empreinte(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def charger(dossier, calendriers=None) -> Dossier:
    dossier = Path(dossier)
    anomalies: Dict[str, List[str]] = {}
    avert: List[str] = []

    def anomalie(titre, texte):
        anomalies.setdefault(titre or "?", []).append(texte)

    regimes = {}
    for i, r in enumerate(_lire(dossier / "comptes.csv"), start=2):
        if r.get("regime") not in REGIMES:
            avert.append("comptes.csv:%d : régime inconnu « %s » (attendu : %s)"
                         % (i, r.get("regime"), ", ".join(REGIMES)))
            continue
        regimes[r["compte"]] = r["regime"]
    if not regimes:
        raise SystemExit("%s : comptes.csv absent ou vide" % dossier)

    evs: List[Evenement] = []
    for i, r in enumerate(_lire(dossier / "ouvertures.csv"), start=2):
        src = "ouvertures.csv:%d" % i
        try:
            evs.append(Evenement(
                date=_jour(r["date"]), evt="ouverture", bien=option_canonique(r["titre"]) or r["titre"], quantite=_dec(r["quantite"]),
                montant=_dec(r["pbr_cad"]), devise="CAD", compte=r["compte"],
                regime=regimes.get(r["compte"]) or "?", source=src,
                statut_source=r.get("statut") or "confirme"))
        except (KeyError, ValueError, InvalidOperation, TypeError) as x:
            anomalie(r.get("titre"), "%s illisible (%s)" % (src, x))

    for i, r in enumerate(_lire(dossier / "operations.csv"), start=2):
        src = "operations.csv:%d" % i
        e = _operation(r, src, regimes, calendriers, anomalie)
        if e is not None:
            evs.append(e)
    for e in evs:
        if e.regime == "?":
            anomalie(e.bien, "%s : compte « %s » absent de comptes.csv" % (e.source, e.compte))
    evs = [e for e in evs if e.regime != "?"]
    evs.sort(key=lambda e: e.cle_tri())

    # Avoirs : un relevé par (compte, date), pour le rapprochement des
    # quantités et les valeurs de marché des pertes latentes.
    par_releve: Dict[tuple, Releve] = {}
    valeurs_lignes = []
    for i, r in enumerate(_lire(dossier / "avoirs.csv"), start=2):
        try:
            j, titre = _jour(r["date"]), option_canonique(r["titre"]) or r["titre"]
            rel = par_releve.setdefault((r["compte"], j), Releve(r["compte"], j, {}, "avoirs.csv:%d" % i))
            rel.positions[titre] = rel.positions.get(titre, ZERO) + _dec(r["quantite"], ZERO)
            valeurs_lignes.append((r["compte"], j, titre, _dec(r.get("valeur_cad"))))
        except (KeyError, ValueError, InvalidOperation) as x:
            avert.append("avoirs.csv:%d illisible (%s)" % (i, x))
    releves = sorted(par_releve.values(), key=lambda x: (x.compte, x.date))

    dernier = {}
    for rel in releves:
        dernier[rel.compte] = max(dernier.get(rel.compte, rel.date), rel.date)
    actifs = sorted({e.compte for e in evs})
    sans = [c for c in actifs if c not in dernier]
    couverture = None
    if releves and not sans:
        couverture = min(dernier[c] for c in actifs)
    elif releves:
        avert.append("aucun relevé dans avoirs.csv pour : %s (couverture inconnue)" % ", ".join(sans))

    valeurs: Dict[str, tuple] = {}
    for compte, j, titre, v in valeurs_lignes:
        if regimes.get(compte) != NON_ENREGISTRE or j != dernier.get(compte) or v is None:
            continue
        total, quand = valeurs.get(titre, (ZERO, j))
        valeurs[titre] = (total + v, min(quand, j))

    saisies = {}
    if (dossier / "saisies.json").exists():
        saisies = json.loads((dossier / "saisies.json").read_text(encoding="utf-8"))

    empreintes = {p.relative_to(dossier).as_posix(): _empreinte(p)
                  for p in sorted(dossier.rglob("*")) if p.is_file() and p.suffix in (".csv", ".json")
                  and "sorties" not in p.relative_to(dossier).parts}

    return Dossier(evenements=evs, regimes=regimes, releves=releves, valeurs=valeurs,
                   achats_periodiques=_lire(dossier / "achats_periodiques.csv"), saisies=saisies,
                   couverture=couverture, anomalies=anomalies, avertissements=avert,
                   empreintes=empreintes)


def _operation(r, src, regimes, calendriers, anomalie) -> Optional[Evenement]:
    titre = r.get("titre", "")
    if "|" in titre:
        titre = option_canonique(titre)
        if titre is None:
            anomalie(r.get("titre"), "%s : option mal nommée (SOUS|C|EXERCICE|AAAA-MM-JJ)" % src)
            return None
    evt = r.get("evt", "")
    if evt not in TYPES:
        anomalie(titre, "%s : evt inconnu « %s »" % (src, evt))
        return None
    try:
        op = _jour(r.get("date_operation"))
        reg = _jour(r.get("date_reglement"))
        quantite = _dec(r.get("quantite"), ZERO)
        montant = _dec(r.get("montant"), ZERO)
        frais = _dec(r.get("frais"), ZERO)
        ratio = _dec(r.get("ratio"))
    except (ValueError, InvalidOperation) as x:
        anomalie(titre, "%s illisible (%s)" % (src, x))
        return None
    if op is None and reg is None:
        anomalie(titre, "%s : ni date_operation ni date_reglement" % src)
        return None
    if quantite < 0 or montant < 0 or frais < 0:
        anomalie(titre, "%s : quantite, montant et frais sont positifs ; le sens vient de evt" % src)
        return None
    devise = (r.get("devise") or "CAD").upper()
    e = Evenement(date=reg or op, evt=evt, bien=titre, quantite=quantite, montant=montant,
                  devise=devise, compte=r.get("compte", ""), regime=regimes.get(r.get("compte", "")) or "?",
                  source=src, frais=frais, date_operation=op, ratio=ratio,
                  bien_nouveau=r.get("titre_nouveau") or None, decision=r.get("decision") or None,
                  statut_source=r.get("statut") or "confirme")
    if evt == "expiration":
        e.montant, e.frais, e.devise = ZERO, ZERO, "CAD"   # rien n'est encaissé : pas de taux
    if reg is None and op is not None and evt in NEGOCIEES + ("expiration",):
        e.date = _reglement_calcule(e, calendriers, anomalie)
        if e.date is None:
            return None
    return e


def _reglement_calcule(e, calendriers, anomalie):
    """date_reglement absente : on la calcule avec le calendrier du marché.
    Une option expirée ne se règle pas ; on la date au premier jour de
    règlement qui suit l'échéance, sinon une option achetée le jour même de
    son échéance (réglée le lendemain) expirerait avant d'être détenue."""
    cal = (calendriers or {}).get(marche_de(e.bien, [e]))
    if cal is None:
        anomalie(e.bien, "%s : date_reglement absente et aucun calendrier pour la calculer" % e.source)
        return None
    try:
        if e.evt == "expiration":
            d = e.date_operation + timedelta(days=1)
            while not cal.jour_reglement(d):
                d += timedelta(days=1)
            return d
        return cal.reglement(e.date_operation)
    except (HorsCouverture, ValueError) as x:
        anomalie(e.bien, "%s : règlement non calculable (%s)" % (e.source, x))
        return None
