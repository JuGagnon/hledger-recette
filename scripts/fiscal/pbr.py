# -*- coding: utf-8 -*-
"""Registre du prix de base rajusté (PBR) et des dispositions.

Au Canada, le PBR d'un bien est le coût MOYEN de tous les biens identiques
détenus dans l'ensemble de vos comptes NON enregistrés, en dollars canadiens.
Le coût d'un achat en devise est converti au taux du jour de l'opération.

Fonction pure : calculer(evenements, taux, au, …) → Resultat. Aucun accès au
disque, au réseau ni à l'horloge.

Un bien est BLOQUÉ quand le calcul serait faux sans le dire : quantité
négative dans un compte (un événement manque), quantité qui ne concorde pas
avec un relevé, taux manquant, regroupement sans ratio, échange sans
décision, transfert entrant sans PBR. Un bien bloqué ne produit aucun chiffre,
seulement la raison du blocage.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from typing import Dict, List

from . import perte_apparente
from .evenements import NON_ENREGISTRE
from .quantites import RatioManquant, appliquer
from .statuts import CONFIRME, PROVISOIRE, plus_faible
from .taux import TauxManquant

ZERO = Decimal("0")


@dataclass
class Position:
    quantite: Decimal = ZERO
    pbr: Decimal = ZERO
    statut: str = CONFIRME
    sources: List[str] = field(default_factory=list)

    @property
    def pbr_unitaire(self) -> Decimal:
        return self.pbr / self.quantite if self.quantite else ZERO


@dataclass
class Disposition:
    date: object                 # règlement (date de référence)
    date_operation: object
    bien: str
    nature: str                  # vente | expiration | echange | transfert_enregistre | gain_repute
    quantite: Decimal
    produit: Decimal             # CAD
    depenses: Decimal            # frais de disposition, CAD
    pbr: Decimal                 # PBR de la quantité vendue, CAD
    statut: str
    sources: List[str]
    notes: List[str] = field(default_factory=list)
    perte_refusee: Decimal = ZERO
    perte_perdue: Decimal = ZERO   # part de la perte refusée qui ne reviendra jamais

    @property
    def gain(self) -> Decimal:
        return self.produit - self.depenses - self.pbr

    @property
    def gain_declarable(self) -> Decimal:
        return self.gain + self.perte_refusee

    @property
    def annee(self) -> int:
        return self.date.year


@dataclass
class Resultat:
    positions: Dict[str, Position]     # non enregistrées, biens non bloqués
    dispositions: List[Disposition]
    bloques: Dict[str, List[str]]      # bien → raisons
    defauts_appliques: List[str]       # p. ex. taux de la veille


def _bloquer(bloques, bien, raison):
    liste = bloques.setdefault(bien, [])
    if raison not in liste:
        liste.append(raison)


def _controle_quantites(evs, bloques):
    """Aucune quantité ne doit devenir négative, dans aucun compte, à aucune
    date : sinon un achat, un transfert ou un fractionnement manque."""
    q = {}
    for e in evs:
        try:
            cles = appliquer(q, e)
        except RatioManquant:
            _bloquer(bloques, e.bien, "%s sans ratio le %s (%s)" % (e.evt, e.date.isoformat(), e.source))
            continue
        if cles and q[cles[0]] < ZERO:
            _bloquer(bloques, e.bien, "quantite_negative : %s à %s le %s (%s)"
                     % (e.compte, q[cles[0]], e.date.isoformat(), e.source))


def calculer(evenements, taux, au, affilie_atteste=None, bloques_initiaux=None,
             incertains=None, couverture=None) -> Resultat:
    """evenements : tous régimes confondus (les comptes enregistrés servent à
    la perte apparente). taux : TableTaux. au : date de calcul ; ce qui suit
    est ignoré.
    affilie_atteste : biens (ou « tous ») pour lesquels l'utilisateur déclare
    qu'aucune personne affiliée n'a acheté de bien identique.
    bloques_initiaux : bien → raisons venues d'un contrôle externe
    (rapprochement avec les relevés).
    incertains : bien → raisons ; quantités en compte ENREGISTRÉ douteuses.
    Le bien n'est bloqué que s'il subit une perte, seul cas où elles comptent.
    couverture : dernière date où TOUS les comptes ont un relevé. Une fenêtre
    de perte apparente qui la dépasse reste provisoire : un rachat peut
    figurer dans un relevé pas encore reçu."""
    evs = sorted((e for e in evenements if e.date <= au), key=lambda e: e.cle_tri())
    bloques = {b: list(r) for b, r in (bloques_initiaux or {}).items()}
    connu_jusqu_au = min(au, couverture) if couverture else au
    _controle_quantites(evs, bloques)

    positions: Dict[str, Position] = {}
    dispositions: List[Disposition] = []
    defauts: List[str] = []
    # Perte refusée alors que la position était vide : elle ira au PBR du
    # rachat qui viendra dans la fenêtre. bien → [(fin_fenetre, montant, disposition)]
    en_attente: Dict[str, list] = {}

    def pos(bien):
        return positions.setdefault(bien, Position())

    for e in evs:
        if e.regime != NON_ENREGISTRE or e.bien in bloques:
            continue
        try:
            t, defaut = taux.taux(e.devise, e.date_taux)
        except TauxManquant as x:
            _bloquer(bloques, e.bien, "taux_manquant : %s" % x)
            continue
        if defaut:
            defauts.append("%s : %s %s le %s" % (defaut, e.devise, e.bien, e.date_taux.isoformat()))
        p = pos(e.bien)

        if e.evt in ("ouverture", "achat", "transfert_nature_entrant"):
            if e.evt == "transfert_nature_entrant" and e.montant == ZERO:
                _bloquer(bloques, e.bien, "pbr_inconnu : transfert entrant le %s sans PBR "
                         "(le donner dans ouvertures.csv ou la colonne montant)" % e.date.isoformat())
                continue
            p.quantite += e.quantite
            p.pbr += (e.montant + e.frais) * t
            p.statut = plus_faible(p.statut, e.statut_source)
            p.sources.append(e.source)
            _verser_attente(en_attente, e, p)

        elif e.evt == "distribution_reinvestie":
            p.quantite += e.quantite
            p.pbr += e.montant * t
            p.sources.append(e.source)
            _verser_attente(en_attente, e, p)

        elif e.evt == "rc":
            p.pbr -= e.montant * t
            p.sources.append(e.source)
            if p.pbr < ZERO:
                # PBR négatif : l'excédent est un gain réputé, le PBR repart de zéro.
                dispositions.append(Disposition(
                    date=e.date, date_operation=e.date_taux, bien=e.bien, nature="gain_repute",
                    quantite=ZERO, produit=ZERO, depenses=ZERO, pbr=p.pbr, statut=p.statut,
                    sources=[e.source], notes=["pbr_negatif"]))
                p.pbr = ZERO

        elif e.evt in ("regroupement", "fractionnement"):
            p.quantite *= e.ratio
            p.sources.append(e.source)

        elif e.evt in ("vente", "echange", "transfert_nature_sortant", "expiration"):
            if e.evt == "echange":
                if e.decision not in ("roulement", "disposition"):
                    _bloquer(bloques, e.bien, "echange sans decision le %s : roulement ou "
                             "disposition (colonne decision)" % e.date.isoformat())
                    if e.bien_nouveau:
                        _bloquer(bloques, e.bien_nouveau, "issu d'un echange bloque")
                    continue
                if e.decision == "disposition" and e.montant == ZERO:
                    _bloquer(bloques, e.bien, "echange imposable le %s sans juste valeur "
                             "marchande (colonne montant)" % e.date.isoformat())
                    continue
            if p.quantite == ZERO or e.quantite > p.quantite:
                _bloquer(bloques, e.bien, "quantite_negative (registre) le %s" % e.date.isoformat())
                continue
            pbr_sorti = p.pbr * e.quantite / p.quantite
            p.pbr -= pbr_sorti
            p.quantite -= e.quantite

            if e.evt == "echange" and e.decision == "roulement":
                # Report d'impôt : le nouveau bien reprend le PBR de l'ancien.
                n = pos(e.bien_nouveau)
                n.quantite += e.quantite
                n.pbr += pbr_sorti
                n.statut = plus_faible(n.statut, p.statut)
                n.sources.append(e.source)
                continue

            nature = {"vente": "vente", "echange": "echange", "expiration": "expiration",
                      "transfert_nature_sortant": "transfert_enregistre"}[e.evt]
            d = Disposition(
                date=e.date, date_operation=e.date_taux, bien=e.bien, nature=nature,
                quantite=e.quantite, produit=e.montant * t, depenses=e.frais * t,
                pbr=pbr_sorti, statut=p.statut, sources=list(p.sources) + [e.source])
            if e.evt == "echange":
                # Échange imposable : disposition à la juste valeur marchande,
                # le nouveau bien entre à cette même valeur.
                n = pos(e.bien_nouveau)
                n.quantite += e.quantite
                n.pbr += e.montant * t
                n.sources.append(e.source)

            if d.gain < ZERO:
                if nature == "transfert_enregistre":
                    # Titres à perte transférés en nature vers un CELI ou un
                    # REER : la perte est refusée et ne revient jamais.
                    d.perte_refusee = d.perte_perdue = -d.gain
                    d.notes.append("perte_refusee_transfert_enregistre")
                elif incertains and e.bien in incertains:
                    for raison in incertains[e.bien]:
                        _bloquer(bloques, e.bien, "perte le %s, quantites enregistrees "
                                 "incertaines : %s" % (e.date.isoformat(), raison))
                    continue
                else:
                    pa = perte_apparente.evaluer(e, d.gain, evs, connu_jusqu_au, affilie_atteste)
                    d.perte_refusee, d.perte_perdue = pa["refusee"], pa["perdue"]
                    d.statut = plus_faible(d.statut, pa["statut"])
                    d.notes.extend(pa["notes"])
                    if pa["ajustement_pbr"]:
                        if p.quantite > ZERO:
                            p.pbr += pa["ajustement_pbr"]
                        else:
                            fin = e.date + timedelta(days=perte_apparente.FENETRE)
                            en_attente.setdefault(e.bien, []).append((fin, pa["ajustement_pbr"], d))
            dispositions.append(d)

    for liste in en_attente.values():
        for _fin, _montant, d in liste:
            # Perte refusée mais aucun rachat non enregistré n'a pu la recevoir.
            d.notes.append("ajustement_orphelin")
            d.statut = plus_faible(d.statut, PROVISOIRE)

    return Resultat(
        positions={b: p for b, p in positions.items() if b not in bloques},
        dispositions=[d for d in dispositions if d.bien not in bloques],
        bloques=bloques, defauts_appliques=defauts)


def _verser_attente(en_attente, e, p):
    """Rachat dans la fenêtre d'une vente à perte faite position vide : la
    perte refusée s'ajoute au PBR du bien racheté."""
    liste = en_attente.get(e.bien)
    if not liste:
        return
    reste = []
    for fin, montant, d in liste:
        if e.date <= fin:
            p.pbr += montant
        else:
            reste.append((fin, montant, d))
    if reste:
        en_attente[e.bien] = reste
    else:
        del en_attente[e.bien]
