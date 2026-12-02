#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Génère les relevés FICTIFS de la démo (aucune dépendance hors stdlib).

    python3 exemples/generer_exemples.py            janvier → mars 2026
    python3 exemples/generer_exemples.py --inbox    + deux téléchargements
                                                    « mal nommés » dans _INBOX
                                                    (démo de classer.py)

Banque Exemple : export CSV du compte chèque (« ; », décimales « , »).
Carte Exemple  : relevé PDF mensuel, fermé le 20, crédits suffixés « CR ».
Les montants se tiennent : le paiement de carte du compte chèque égale le
nouveau solde du relevé précédent, et chaque relevé réconcilie.
"""
from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path

ICI = Path(__file__).resolve().parent
SOURCES = ICI / "sources"

# ── Carte : (date, description, montant relevé) — crédit = négatif ──────────
CARTE = {
    1: [(date(2025, 12, 23), "EPICERIE DU COIN MONTREAL QC", D("84.12")),
        (date(2025, 12, 28), "CAFE LUNE MONTREAL QC", D("6.75")),
        (date(2026, 1, 3), "PAIEMENT - MERCI", None),  # = solde précédent
        (date(2026, 1, 5), "STREAMING EXEMPLE 800-555-0100", D("16.99")),
        (date(2026, 1, 9), "BISTRO DU PORT QUEBEC QC", D("58.40")),
        (date(2026, 1, 12), "CONFERENCE EXEMPLE INSCRIPTION", D("249.00")),
        (date(2026, 1, 15), "PHARMACIE EXEMPLE #0042", D("23.18")),
        (date(2026, 1, 17), "BOUTIQUE INCONNUE INC", D("41.00"))],
    2: [(date(2026, 1, 24), "MARCHE FICTIF LAVAL QC", D("112.35")),
        (date(2026, 2, 1), "TRANSPORT EN COMMUN EXEMPLE", D("97.00")),
        (date(2026, 2, 5), "STREAMING EXEMPLE 800-555-0100", D("16.99")),
        (date(2026, 2, 6), "PAIEMENT - MERCI", None),
        (date(2026, 2, 10), "CAFE LUNE MONTREAL QC", D("5.25")),
        (date(2026, 2, 14), "UBER CANADA/UBERTRIP", D("18.60")),
        (date(2026, 2, 18), "REMISE EN ARGENT", D("-12.50"))],
    3: [(date(2026, 2, 22), "EPICERIE DU COIN MONTREAL QC", D("1203.47")),
        (date(2026, 3, 1), "TRANSPORT EN COMMUN EXEMPLE", D("97.00")),
        (date(2026, 3, 5), "STREAMING EXEMPLE 800-555-0100", D("16.99")),
        (date(2026, 3, 6), "PAIEMENT - MERCI", None),
        (date(2026, 3, 11), "LIBRAIRIE DU QUARTIER", D("34.49")),
        (date(2026, 3, 14), "CINEMA FICTIF", D("28.00")),
        (date(2026, 3, 18), "INTERETS SUR ACHATS", D("3.12"))],
}
OUVERTURE_CARTE = D("612.40")


def releves_carte():
    """→ {mois: (prev, nouveau, lignes complètes)}"""
    res, prev = {}, OUVERTURE_CARTE
    for m in sorted(CARTE):
        lignes = [(d, desc, -prev if mt is None else mt) for d, desc, mt in CARTE[m]]
        nouveau = prev + sum(mt for _, _, mt in lignes)
        res[m] = (prev, nouveau, lignes)
        prev = nouveau
    return res


def cheque(mois: int, paiement_carte: D):
    a = 2026
    ops = [
        (date(a, mois, 1), "LOYER 123 RUE FICTIVE", D("1150.00"), None),
        (date(a, mois, 5), "PAIEMENT CARTE EXEMPLE", paiement_carte, None),
        (date(a, mois, 6), "PAIE EMPLOYEUR EXEMPLE INC", None, D("2400.00")),
        (date(a, mois, 8), "HYDRO FICTIVE", {1: D("92.10"), 2: D("85.30"), 3: D("78.45")}[mois], None),
        (date(a, mois, 12), "INTERNET EXEMPLE", D("65.00"), None),
        (date(a, mois, 15), "VIREMENT VERS CELI", D("500.00"), None),
        (date(a, mois, 17), "RETRAIT GAB", D("60.00"), None),
        (date(a, mois, 20), "PAIE EMPLOYEUR EXEMPLE INC", None, D("2400.00")),
        (date(a, mois, 28), "FRAIS MENSUELS", D("4.95"), None),
    ]
    if mois == 2:
        ops.append((date(a, 2, 20), "REMBOURSEMENT DE DEPENSES EMPLOYEUR EXEMPLE", None, D("249.00")))
    return sorted(ops, key=lambda o: o[0])


def fr(x: D) -> str:
    return f"{x:.2f}".replace(".", ",")


def fr_milliers(x: D) -> str:
    entier, dec = f"{abs(x):.2f}".split(".")
    groupes = []
    while entier:
        groupes.insert(0, entier[-3:])
        entier = entier[:-3]
    return " ".join(groupes) + "," + dec + (" CR" if x < 0 else "")


def ecrire_csv(chemin: Path, ops):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    lignes = ["Date;Description;Retrait;Dépôt"]
    for d, desc, ret, dep in ops:
        lignes.append(f"{d.isoformat()};{desc};{fr(ret) if ret else ''};{fr(dep) if dep else ''}")
    chemin.write_text("\n".join(lignes) + "\n", encoding="utf-8")


# ── PDF minimal (une page, Helvetica, texte positionné) ─────────────────────

def _esc(s: str) -> bytes:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("cp1252")


def ecrire_pdf(chemin: Path, segments):
    """segments : [(x, y, taille, texte)]"""
    flux = b"BT\n" + b"".join(
        b"/F1 %d Tf 1 0 0 1 %d %d Tm (" % (t, x, y) + _esc(s) + b") Tj\n" for x, y, t, s in segments
    ) + b"ET"
    objets = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length %d >>\nstream\n" % len(flux) + flux + b"\nendstream",
    ]
    sortie, positions = b"%PDF-1.4\n", []
    for i, o in enumerate(objets, 1):
        positions.append(len(sortie))
        sortie += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(sortie)
    sortie += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objets) + 1)
    sortie += b"".join(b"%010d 00000 n \n" % p for p in positions)
    sortie += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objets) + 1, xref)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(sortie)


def ecrire_releve(chemin: Path, mois: int, prev: D, nouveau: D, lignes):
    s = [(50, 740, 16, "CARTE EXEMPLE — Relevé mensuel"),
         (50, 718, 10, "Titulaire : TITULAIRE FICTIF     Carte : XXXX XXXX XXXX 0000"),
         (50, 700, 10, f"Date du relevé : 20/{mois:02d}/2026"),
         (50, 670, 10, "Solde précédent"), (420, 670, 10, fr_milliers(prev)),
         (50, 640, 10, "Date"), (110, 640, 10, "Description"), (420, 640, 10, "Montant ($)")]
    y = 620
    for d, desc, mt in lignes:
        s += [(50, y, 10, f"{d.day:02d}/{d.month:02d}"), (110, y, 10, desc), (420, y, 10, fr_milliers(mt))]
        y -= 16
    s += [(50, y - 14, 10, "Nouveau solde"), (420, y - 14, 10, fr_milliers(nouveau)),
          (50, y - 44, 8, "Document fictif généré pour la démonstration — aucune donnée réelle.")]
    ecrire_pdf(chemin, s)


def main():
    rel = releves_carte()
    paiements = {1: OUVERTURE_CARTE, 2: rel[1][1], 3: rel[2][1]}
    for m in (1, 2, 3):
        ecrire_csv(SOURCES / "2026/Comptes/BanqueExemple" / f"cheque_2026-{m:02d}.csv", cheque(m, paiements[m]))
        prev, nouveau, lignes = rel[m]
        ecrire_releve(SOURCES / "2026/Cartes/CarteExemple" / f"releve_2026-{m:02d}.pdf", m, prev, nouveau, lignes)
        print(f"  2026-{m:02d} : CSV chèque + relevé carte ({fr_milliers(prev)} → {fr_milliers(nouveau)})")

    if "--inbox" in sys.argv:
        # Avril : téléchargé sous des noms inutiles, à ranger avec classer.py
        inbox = SOURCES / "_INBOX"
        ecrire_csv(inbox / "export (2).csv", [
            (date(2026, 4, 1), "LOYER 123 RUE FICTIVE", D("1150.00"), None),
            (date(2026, 4, 5), "PAIEMENT CARTE EXEMPLE", rel[3][1], None),
            (date(2026, 4, 6), "PAIE EMPLOYEUR EXEMPLE INC", None, D("2400.00")),
        ])
        lignes = [(date(2026, 4, 2), "CAFE LUNE MONTREAL QC", D("4.50")),
                  (date(2026, 4, 5), "PAIEMENT - MERCI", -rel[3][1])]
        ecrire_releve(inbox / "8f3c2a71-5b0e-4d9a-9c11-2e6f0b7d4a55.pdf", 4, rel[3][1],
                      rel[3][1] + sum(mt for _, _, mt in lignes), lignes)
        print("  _INBOX : 2 fichiers à classer (python3 scripts/classer.py)")


if __name__ == "__main__":
    main()
