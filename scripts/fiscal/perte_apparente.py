# -*- coding: utf-8 -*-
"""Perte apparente (Loi de l'impôt sur le revenu, art. 54 ; guide T4037).

Une perte sur la vente d'un bien est refusée si vous (ou une personne
affiliée) acquérez un bien identique dans les 30 jours avant ou après la
vente, et en détenez encore au 30e jour après. Pour une vente réglée le jour J :

    S = quantité vendue
    P = quantité de biens identiques acquise dans [J − 30, J + 30], TOUS
        comptes confondus (CELI et REER compris) et personnes affiliées
    B = quantité détenue à J + 30, mêmes comptes
    perte refusée = perte × min(S, P, B) / S

Où va la perte refusée ? Selon où sont les biens de remplacement, au prorata
des acquisitions de la fenêtre :
    compte non enregistré → ajoutée au PBR des biens rachetés (récupérée plus tard)
    compte enregistré     → PERDUE pour toujours
    personne affiliée     → ajoutée au PBR de cette personne (hors de vos livres)
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from .evenements import ACQUISITIONS, AFFILIE, NON_ENREGISTRE
from .quantites import ARRONDI_ENREGISTRE, RatioManquant, appliquer
from .statuts import CONFIRME, PROVISOIRE

FENETRE = 30
ZERO = Decimal("0")


def categorie(regime) -> str:
    if regime == NON_ENREGISTRE:
        return "non_enregistre"
    if regime == AFFILIE:
        return "affilie"
    return "enregistre"


def quantite_detenue(evs, bien, jour) -> Decimal:
    """Quantité du bien détenue à la fin de `jour`, tous comptes confondus.
    Les comptes d'une personne affiliée comptent comme si elle avait gardé ce
    qu'elle a acheté (hypothèse prudente). Un résidu d'arrondi en compte
    enregistré compte pour zéro (quantites.ARRONDI_ENREGISTRE)."""
    q, regimes = {}, {}
    for e in evs:
        if e.date > jour:
            break
        if bien not in (e.bien, e.bien_nouveau):
            continue
        regimes[e.compte] = e.regime
        try:
            appliquer(q, e)
        except RatioManquant:
            pass
    total = ZERO
    for (compte, b), v in q.items():
        if b != bien:
            continue
        if categorie(regimes.get(compte)) == "enregistre" and abs(v) < ARRONDI_ENREGISTRE:
            continue
        total += v
    return total


def atteste(affilie_atteste, bien) -> bool:
    """L'utilisateur a-t-il déclaré qu'aucune personne affiliée n'a acheté ce
    bien ? « tous » vaut pour tous les biens."""
    if affilie_atteste == "tous":
        return True
    return bool(affilie_atteste) and bien in affilie_atteste


def evaluer(vente, perte, evs, au, affilie_atteste=None) -> dict:
    """vente : l'Evenement de vente ; perte : gain négatif en CAD ; evs : TOUS
    les événements triés, tous régimes ; au : date jusqu'où les données sont
    connues. Renvoie refusee, ajustement_pbr, perdue, affilie, statut, notes."""
    debut = vente.date - timedelta(days=FENETRE)
    fin = vente.date + timedelta(days=FENETRE)
    acquis = {"non_enregistre": ZERO, "enregistre": ZERO, "affilie": ZERO}
    notes, statut = [], CONFIRME
    ratio_dans_fenetre = False
    for e in evs:
        if e.date > fin:
            break
        if e is vente or e.bien != vente.bien or e.date < debut:
            continue
        if e.evt in ACQUISITIONS:
            acquis[categorie(e.regime)] += e.quantite
        elif e.evt in ("regroupement", "fractionnement"):
            ratio_dans_fenetre = True   # S, P et B ne sont plus dans la même unité

    s = vente.quantite
    p = sum(acquis.values(), ZERO)
    b = quantite_detenue(evs, vente.bien, fin)
    retenu = max(ZERO, min(s, p, b))

    if fin > au:
        statut = PROVISOIRE
        notes.append("fenetre_ouverte")
    if ratio_dans_fenetre:
        statut = PROVISOIRE
        notes.append("regroupement_dans_fenetre")
    if acquis["affilie"] == ZERO and not atteste(affilie_atteste, vente.bien):
        statut = PROVISOIRE
        notes.append("affilie_non_atteste")

    res = {"refusee": ZERO, "ajustement_pbr": ZERO, "perdue": ZERO, "affilie": ZERO,
           "statut": statut, "notes": notes}
    if retenu == ZERO:
        return res
    refusee = -perte * retenu / s
    res["refusee"] = refusee
    res["ajustement_pbr"] = refusee * acquis["non_enregistre"] / p
    res["perdue"] = refusee * acquis["enregistre"] / p
    res["affilie"] = refusee * acquis["affilie"] / p
    if sum(1 for v in acquis.values() if v) > 1:
        notes.append("repartition_proportionnelle")
    if res["ajustement_pbr"]:
        notes.append("perte_ajoutee_au_pbr")
    if res["perdue"]:
        notes.append("perte_perdue_compte_enregistre")
    if res["affilie"]:
        notes.append("ajustement_pbr_affilie")
    return res
