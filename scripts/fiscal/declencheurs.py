# -*- coding: utf-8 -*-
"""Déclencheurs de fin d'année : quoi faire avant le 31 décembre, et quand.

D6 — dernier jour d'opération : le dernier jour de bourse dont le règlement
     tombe encore dans l'année. Une vente faite après compte pour l'année
     suivante.

D5 — vendre à perte sans perte apparente, pour chaque bien détenu en compte
     non enregistré :
     - une vente réglée le jour S subit la perte apparente si un bien
       identique a été acquis dans [S − 30, S + 30], dans N'IMPORTE QUEL
       compte, et qu'il en reste à S + 30 ;
     - première opération sûre : celle dont le règlement tombe au moins
       31 jours après la dernière acquisition ;
     - exception : si aucun compte enregistré n'en détient, vendre TOUTE la
       position sans racheter avant S + 30 laisse B = 0 : pas de perte
       apparente, même avec un achat récent dans la fenêtre ;
     - achats récurrents (DRIP, achats programmés) : à suspendre jusqu'à
       S + 30, sinon ils recréent la perte apparente après la vente.

D1 — récolter des pertes : seulement si les gains nets de l'année sont
     positifs. Les pertes latentes vendables dans l'année (D5) sont listées,
     la plus grosse d'abord, jusqu'à couvrir ces gains. Sans gains à
     compenser, récolter une perte ne fait que la reporter : le déclencheur
     reste éteint et le dit.

Les valeurs de marché viennent du dernier relevé (avoirs.csv) : les pertes
latentes sont datées et marquées `estime`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from typing import List, Optional, Tuple

from .calendrier import HorsCouverture
from .evenements import ACQUISITIONS, enregistre
from .quantites import ARRONDI_ENREGISTRE, RatioManquant, appliquer
from .statuts import BLOQUE, ESTIME, PROVISOIRE

ZERO = Decimal("0")
FENETRE = 30
# Un achat fractionnaire récent trahit un DRIP ou un achat programmé ; plus
# vieux que ceci, on ne le tient plus pour récurrent.
RECENT_FRACTIONNAIRE = 120
BROUILLON = "brouillon"   # calendrier dont les dates n'ont pas été relues


@dataclass
class D6:
    marche: str
    nom: str
    dernier_jour: object
    reglement: object
    jours_restants: int
    statut: str


@dataclass
class FenetreD5:
    bien: str
    marche: str
    quantite: Decimal
    pbr: Decimal
    valeur: Optional[Decimal] = None
    date_valeur: object = None
    derniere_acquisition: Optional[Tuple[object, str]] = None   # (date, compte)
    premiere_operation: object = None
    reglement: object = None
    aucun_achat_jusqu_au: object = None
    en_annee: bool = True
    vente_totale_suffit: bool = False
    enregistre: Decimal = ZERO
    recurrents: List[Tuple[str, object, str]] = field(default_factory=list)
    statut: str = ESTIME
    note: str = ""

    @property
    def latent(self) -> Optional[Decimal]:
        return None if self.valeur is None else self.valeur - self.pbr


@dataclass
class D1:
    declenche: bool
    gains_nets: Decimal
    statut_gains: str
    candidats: List[Tuple[str, Decimal, Optional[Decimal], str]] = field(default_factory=list)
    couvert: Decimal = ZERO
    note: str = ""


def d1(gains_nets, statut_gains, fenetres, taux_inclusion=None, taux_marginal=None) -> D1:
    """Candidat = (bien, perte utilisée, économie d'impôt ou None, statut).
    La dernière perte retenue peut n'être utilisée qu'en partie."""
    if gains_nets <= ZERO:
        return D1(False, gains_nets, statut_gains,
                  note="gains nets de l'année ≤ 0 : une perte récoltée ne ferait que se reporter")
    pertes = sorted((f for f in fenetres if f.latent is not None and f.latent < ZERO
                     and f.en_annee and not f.statut.startswith(BLOQUE)),
                    key=lambda f: (f.latent, f.bien))
    res, reste = D1(True, gains_nets, statut_gains), gains_nets
    for f in pertes:
        if reste <= ZERO:
            break
        utilisee = min(-f.latent, reste)
        economie = None
        if taux_inclusion is not None and taux_marginal is not None:
            economie = utilisee * taux_inclusion * taux_marginal
        res.candidats.append((f.bien, utilisee, economie, f.statut))
        reste -= utilisee
    res.couvert = gains_nets - reste
    if taux_marginal is None:
        res.note = "économie d'impôt non chiffrée : taux marginal non saisi (saisies.json)"
    elif taux_inclusion is None:
        res.note = "économie d'impôt non chiffrée : taux d'inclusion non vérifié"
    return res


def d6(calendriers, annee, au) -> List[D6]:
    out = []
    for m, cal in sorted(calendriers.items()):
        try:
            j = cal.dernier_jour_operation(annee)
            out.append(D6(m, cal.nom, j, cal.reglement(j),
                          cal.jours_operation(au, j) if au <= j else 0,
                          ESTIME if cal.verifie else BROUILLON))
        except HorsCouverture as x:
            out.append(D6(m, cal.nom, None, None, 0, "%s : %s" % (BLOQUE, x)))
    return out


def marche_de(bien, evs, marches=None) -> str:
    """Marché où se négocie le bien : `marches` s'il le précise, sinon
    options → us, devise USD → us, le reste → ca."""
    if marches and bien in marches:
        return marches[bien]
    if "|" in bien:
        return "us"
    devise = "CAD"
    for e in evs:
        if e.bien == bien and e.devise:
            devise = e.devise
    return "us" if devise == "USD" else "ca"


def d5(evs, positions, au, calendriers, achats_periodiques=(), valeurs=None,
       couverture=None, marches=None) -> List[FenetreD5]:
    """evs : tous les événements triés, tous régimes. positions : sortie de
    pbr.calculer (non enregistrées). achats_periodiques : lignes {compte,
    titre, frequence, fin, drip}. valeurs : {bien: (valeur_cad, date)}.
    couverture : dernière date où tous les comptes ont un relevé ; au-delà,
    un achat peut manquer → provisoire."""
    valeurs = valeurs or {}
    q, regimes = {}, {}
    for e in evs:
        if e.date > au:
            break
        regimes[e.compte] = e.regime
        try:
            appliquer(q, e)
        except RatioManquant:
            pass

    out = []
    for bien, p in sorted(positions.items()):
        if p.quantite <= ZERO:
            continue
        m = marche_de(bien, evs, marches)
        f = FenetreD5(bien=bien, marche=m, quantite=p.quantite, pbr=p.pbr)
        if bien in valeurs:
            f.valeur, f.date_valeur = valeurs[bien]
        f.enregistre = sum((v for (c, b), v in q.items() if b == bien and enregistre(regimes.get(c))
                            and abs(v) >= ARRONDI_ENREGISTRE), ZERO)
        f.vente_totale_suffit = f.enregistre == ZERO

        acq = [e for e in evs if e.bien == bien and e.evt in ACQUISITIONS and e.date <= au]
        if acq:
            der = max(acq, key=lambda e: e.date)
            f.derniere_acquisition = (der.date, der.compte)
        for e in acq:
            if e.quantite != e.quantite.to_integral_value() and (au - e.date).days <= RECENT_FRACTIONNAIRE:
                f.recurrents = [r for r in f.recurrents if r[0] != e.compte]
                f.recurrents.append((e.compte, e.date, "achat fractionnaire récent (DRIP ou achat programmé ?)"))
        for r in achats_periodiques:
            if r.get("titre") == bien and (not r.get("fin") or r["fin"] >= au.isoformat()):
                f.recurrents.append((r.get("compte", "?"), None, "achat périodique déclaré (%s%s)"
                                     % (r.get("frequence") or "?", ", DRIP" if r.get("drip") == "oui" else "")))

        cal = calendriers.get(m)
        if cal is None:
            f.statut, f.note = BLOQUE, "aucun calendrier pour le marché %s" % m
            out.append(f)
            continue
        try:
            t = cal.prochain_jour_operation(au)
            if acq:
                s_min = f.derniere_acquisition[0] + timedelta(days=FENETRE + 1)
                if cal.reglement(t) < s_min:
                    t = cal.premiere_operation_reglee_au_plus_tot(s_min, t)
            f.premiere_operation, f.reglement = t, cal.reglement(t)
            f.aucun_achat_jusqu_au = f.reglement + timedelta(days=FENETRE)
            f.en_annee = t <= cal.dernier_jour_operation(au.year)
            f.statut = ESTIME if cal.verifie else BROUILLON
            if couverture and couverture < au and f.statut == ESTIME:
                f.statut = PROVISOIRE
                f.note = "achats connus jusqu'au %s seulement" % couverture.isoformat()
        except HorsCouverture as x:
            f.statut, f.note = BLOQUE, str(x)
        out.append(f)
    return out
