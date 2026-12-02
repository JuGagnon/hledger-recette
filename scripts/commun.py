#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fonctions partagées par tous les scripts.

- lecture de la configuration (config.json) ;
- normalisation Unicode (NFC) ;
- lecture des montants (« 1 234,56 », « 1,234.56 », « 12.00 CR », « (5.00) ») ;
- catégorisation par règles regex (regles/*.csv) ;
- écriture d'un journal hledger généré ;
- lecture des livres (main.journal + include) sans dépendre de hledger.

Convention de signe UNIQUE pour tous les parsers
-------------------------------------------------
Un parser produit des `Mouvement` dont le montant est exprimé du point de vue
du COMPTE SOURCE, avec le signe hledger :

    compte chèque (actif)  : dépôt  → +   retrait → −
    carte de crédit (passif): achat → −   paiement / remise → +

La contrepartie reçoit toujours −montant. Une contrepartie positive est donc
une sortie d'argent (dépense), une contrepartie négative une entrée (revenu).
"""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple

RACINE = Path(__file__).resolve().parent.parent


# ── Unicode ──────────────────────────────────────────────────────────────────

def nfc(s: str) -> str:
    """macOS renvoie les noms de fichiers en NFD (é = e + accent combinant).
    Toute comparaison de chemins ou de textes passe par NFC."""
    return unicodedata.normalize("NFC", s)


# ── Configuration ────────────────────────────────────────────────────────────

def charger_config(chemin: Optional[Path] = None) -> dict:
    chemin = Path(chemin) if chemin else RACINE / "config.json"
    if not chemin.exists():
        raise SystemExit(
            f"Configuration introuvable : {chemin}\n"
            f"  → cp config.example.json config.json   puis adaptez-la."
        )
    return json.loads(chemin.read_text(encoding="utf-8"))


def chemin_cfg(cfg: dict, cle: str) -> Path:
    """Chemin de la section « chemins » de la config, relatif à la racine."""
    p = Path(cfg["chemins"][cle]).expanduser()
    return p if p.is_absolute() else RACINE / p


# ── Montants ─────────────────────────────────────────────────────────────────

_ESPACES = re.compile(r"[\s  ]")


def parse_montant(txt: str) -> Decimal:
    """Lit un montant tel qu'imprimé sur un relevé.

    Gère : séparateur décimal « , » ou « . », espaces de milliers (y compris
    insécables), « $ », signe devant ou derrière, parenthèses, suffixe « CR »
    (crédit, donc négatif — convention des relevés de cartes canadiens).
    """
    s = nfc(str(txt)).strip().replace("$", "").strip()
    negatif = False
    if s.upper().endswith("CR"):
        negatif = True
        s = s[:-2].strip()
    if s.startswith("(") and s.endswith(")"):
        negatif, s = True, s[1:-1]
    s = _ESPACES.sub("", s)
    if s.startswith("-"):
        negatif, s = True, s[1:]
    elif s.endswith("-"):
        negatif, s = True, s[:-1]
    if s.startswith("+"):
        s = s[1:]
    if not s:
        raise ValueError(f"Montant vide : {txt!r}")
    # Le séparateur décimal est le dernier « , » ou « . » suivi de 1-2 chiffres.
    dernier = max(s.rfind(","), s.rfind("."))
    if dernier != -1 and len(s) - dernier - 1 in (1, 2):
        entier, dec = s[:dernier], s[dernier + 1:]
    else:
        entier, dec = s, "0"
    entier = re.sub(r"[.,]", "", entier) or "0"
    if not entier.isdigit() or not dec.isdigit():
        raise ValueError(f"Montant illisible : {txt!r}")
    val = Decimal(f"{entier}.{dec}")
    return -val if negatif else val


def fmt(m: Decimal) -> str:
    return f"{m.quantize(Decimal('0.01')):.2f}"


# ── Catégorisation ───────────────────────────────────────────────────────────

@dataclass
class Regle:
    motif: "re.Pattern[str]"
    compte: str
    description: Optional[str]
    sens: str  # "" | "sortie" | "entree"
    texte: str  # motif brut, pour les rapports


def charger_regles(chemins: List[Path]) -> List[Regle]:
    """Charge un ou plusieurs fichiers CSV de règles, dans l'ordre.

    Colonnes : motif,compte,description,sens   (description et sens optionnels)
    Lignes commençant par « # » = commentaires. La PREMIÈRE règle qui
    correspond gagne : mettez les règles spécifiques avant les génériques.
    """
    regles: List[Regle] = []
    for chemin in chemins:
        with open(chemin, encoding="utf-8", newline="") as f:
            lignes = [l for l in f if l.strip() and not l.lstrip().startswith("#")]
        for row in csv.DictReader(lignes):
            motif = (row.get("motif") or "").strip()
            compte = (row.get("compte") or "").strip()
            if not motif or not compte:
                continue
            regles.append(Regle(
                motif=re.compile(nfc(motif), re.IGNORECASE),
                compte=compte,
                description=(row.get("description") or "").strip() or None,
                sens=(row.get("sens") or "").strip().lower(),
                texte=motif,
            ))
    return regles


def categoriser(description: str, montant_source: Decimal, regles: List[Regle],
                defaut_sortie: str, defaut_entree: str) -> Tuple[str, str, Optional[Regle]]:
    """→ (compte de contrepartie, description finale, règle appliquée ou None)."""
    desc = nfc(description)
    sens = "sortie" if montant_source < 0 else "entree"
    for r in regles:
        if r.sens and r.sens != sens:
            continue
        if r.motif.search(desc):
            return r.compte, (r.description or nettoyer(desc)), r
    return (defaut_sortie if sens == "sortie" else defaut_entree), nettoyer(desc), None


def nettoyer(desc: str) -> str:
    return re.sub(r"\s+", " ", desc).strip()


# ── Écriture d'un journal généré ─────────────────────────────────────────────

@dataclass
class Mouvement:
    date: date
    description: str
    montant: Decimal  # signe du compte source (voir l'en-tête du module)


@dataclass
class Assertion:
    """Solde imprimé sur le relevé, vérifié par hledger (`= solde`)."""
    date: date
    compte: str
    solde: Decimal  # signe hledger (une dette de carte est négative)
    libelle: str


def ecrire_journal(sortie: Path, mouvements: List[Mouvement], compte_source: str,
                   regles: List[Regle], devise: str, origine: str,
                   defaut_sortie: str = "Expenses:Divers",
                   defaut_entree: str = "Revenues:Divers",
                   assertions: Optional[List[Assertion]] = None) -> int:
    """Écrit le journal et retourne le nombre de transactions (hors assertions)."""
    lignes = [
        f"; Généré depuis : {origine}",
        "; FICHIER GÉNÉRÉ — ne pas éditer à la main.",
        "; Corriger le parser ou les règles, puis réimporter.",
        "",
    ]
    for mv in sorted(mouvements, key=lambda m: m.date):  # tri stable
        compte, desc, _ = categoriser(mv.description, mv.montant, regles,
                                      defaut_sortie, defaut_entree)
        lignes.append(f"{mv.date.isoformat()} {desc}")
        if desc != nettoyer(nfc(mv.description)):
            lignes.append(f"    ; brut: {nettoyer(nfc(mv.description))}")
        lignes.append(f"    {compte:<48}{fmt(-mv.montant):>12} {devise}")
        lignes.append(f"    {compte_source:<48}{fmt(mv.montant):>12} {devise}")
        lignes.append("")
    for a in assertions or []:
        lignes.append(f"{a.date.isoformat()} {a.libelle}")
        lignes.append(f"    {a.compte:<48}{'0.00':>12} {devise} = {fmt(a.solde)} {devise}")
        lignes.append("")
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text("\n".join(lignes), encoding="utf-8")
    return len(mouvements)


# ── Lecture des livres (sans hledger) ────────────────────────────────────────

@dataclass
class Posting:
    compte: str
    montant: Optional[Decimal]
    devise: str
    assertion: Optional[Decimal] = None


@dataclass
class Transaction:
    date: date
    description: str
    fichier: Path
    postings: List[Posting] = field(default_factory=list)
    brut: Optional[str] = None


_DATE = re.compile(r"^(\d{4})[-/.](\d{2})[-/.](\d{2})(?:=\S+)?\s*(?:[*!]\s*)?(?:\([^)]*\)\s*)?(.*)$")
_POSTING = re.compile(r"^\s+([^\s;][^;]*?)(?:(?:\s{2,}|\t)\s*([^;=]*?))?\s*(?:=\s*([^;]*?))?\s*(?:;(.*))?$")
_COMMODITE = re.compile(r"[A-Za-z\"$€][A-Za-z0-9.\"$€]*")


def _lire_quantite(txt: str) -> Tuple[Optional[Decimal], str]:
    txt = txt.strip()
    if not txt:
        return None, ""
    txt = txt.split("@")[0].strip()  # ignore les prix (@ / @@)
    devises = _COMMODITE.findall(txt)
    devise = devises[0].strip('"') if devises else ""
    nombre = _COMMODITE.sub("", txt).strip()
    return parse_montant(nombre), devise


def fichiers_inclus(principal: Path, vus: Optional[set] = None) -> List[Path]:
    """Le journal principal et ses include, récursivement, sans doublon NFC.
    Les chemins relatifs sont résolus par rapport au fichier qui les inclut."""
    vus = vus if vus is not None else set()
    cle = nfc(str(principal.resolve()))
    if cle in vus:
        return []
    vus.add(cle)
    res = [principal]
    for ligne in principal.read_text(encoding="utf-8").splitlines():
        if ligne.startswith("include "):
            cible = Path(ligne[len("include "):].strip()).expanduser()
            if not cible.is_absolute():
                cible = principal.parent / cible
            if cible.exists():
                res += fichiers_inclus(cible, vus)
            else:
                print(f"  ⚠️  include introuvable : {cible}")
    return res


def lire_livres(principal: Path) -> List[Transaction]:
    """Lit le sous-ensemble du format hledger utilisé par ce projet :
    transactions datées, postings avec montant (un seul peut être omis),
    assertions « = solde », commentaires. Les directives sont ignorées."""
    txs: List[Transaction] = []
    for fichier in fichiers_inclus(principal):
        courant: Optional[Transaction] = None
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            if not ligne.strip():
                courant = None
                continue
            if ligne[0] in ";#*%":
                continue
            m = _DATE.match(ligne)
            if m and not ligne[0].isspace():
                a, mo, j, desc = m.groups()
                courant = Transaction(date(int(a), int(mo), int(j)),
                                      nfc(desc.split(";")[0].strip()), fichier)
                txs.append(courant)
                continue
            if courant is None or not ligne[0].isspace():
                courant = None
                continue
            s = ligne.strip()
            if s.startswith(";"):
                if s[1:].strip().startswith("brut:"):
                    courant.brut = s[1:].strip()[5:].strip()
                continue
            p = _POSTING.match(ligne)
            if not p:
                continue
            compte, qte, assertion = p.group(1).strip(), p.group(2) or "", p.group(3) or ""
            montant, devise = _lire_quantite(qte)
            asrt, dev_a = _lire_quantite(assertion) if assertion.strip() else (None, "")
            courant.postings.append(Posting(compte, montant, devise or dev_a, asrt))
        # montant omis : déduit des autres postings
    for t in txs:
        manquants = [p for p in t.postings if p.montant is None]
        if len(manquants) == 1:
            devises = {p.devise for p in t.postings if p.montant is not None}
            manquants[0].montant = -sum((p.montant for p in t.postings if p.montant is not None), Decimal(0))
            manquants[0].devise = devises.pop() if len(devises) == 1 else manquants[0].devise
    return txs


def soldes(txs: List[Transaction], jusqua: Optional[date] = None) -> Dict[Tuple[str, str], Decimal]:
    """{(compte, devise): solde} à une date (incluse)."""
    res: Dict[Tuple[str, str], Decimal] = {}
    for t in txs:
        if jusqua and t.date > jusqua:
            continue
        for p in t.postings:
            if p.montant is not None:
                res[(p.compte, p.devise)] = res.get((p.compte, p.devise), Decimal(0)) + p.montant
    return res
