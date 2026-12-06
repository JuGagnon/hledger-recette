# -*- coding: utf-8 -*-
"""Détection des paiements récurrents. Transactions fictives."""
import sys
import unittest
from datetime import date
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from abonnements import ajouter_mois, cle, detecter  # noqa: E402
from commun import Posting, Transaction  # noqa: E402


def tx(jour, desc, montant, compte="Expenses:Loisirs:Abonnements"):
    return Transaction(date=jour, description=desc, fichier=Path("t"),
                       postings=[Posting(compte, D(montant), "CAD"), Posting("Assets:Cheque", -D(montant), "CAD")])


def mensuel(desc, montants, jour=5, debut=1, compte="Expenses:Loisirs:Abonnements"):
    return [tx(date(2026, debut + i, jour), desc, m, compte) for i, m in enumerate(montants)]


class TestAbonnements(unittest.TestCase):

    def test_mensuel_fixe(self):
        r, = detecter(mensuel("Musique en ligne", ["10.99"] * 4))
        self.assertEqual((r.periode, r.fixe, r.prochain), ("mensuel", True, date(2026, 5, 5)))
        self.assertEqual(r.cout_annuel, D("131.88"))
        self.assertTrue(r.actif)

    def test_hausse_de_prix(self):
        r, = detecter(mensuel("Musique en ligne", ["10.99", "10.99", "12.99"]))
        self.assertAlmostEqual(float(r.hausse), 0.182, places=3)

    def test_variable(self):
        r, = detecter(mensuel("Électricité", ["92.10", "85.30", "78.45"]))
        self.assertFalse(r.fixe)
        self.assertEqual(r.cout_annuel, (D("92.10") + D("85.30") + D("78.45")) / 3 * 12)

    def test_irregulier_ou_trop_peu(self):
        self.assertEqual(detecter([tx(date(2026, 1, 3), "Café Lune", "5"), tx(date(2026, 1, 20), "Café Lune", "6"),
                                   tx(date(2026, 3, 1), "Café Lune", "5")]), [])
        self.assertEqual(detecter(mensuel("Musique en ligne", ["10.99"] * 2)), [])

    def test_annuel(self):
        r, = detecter([tx(date(2025, 3, 14), "Antivirus Exemple", "59.99"),
                       tx(date(2026, 3, 14), "Antivirus Exemple", "64.99"),
                       tx(date(2026, 3, 30), "Autre", "1")])
        self.assertEqual((r.periode, r.prochain, r.cout_annuel), ("annuel", date(2027, 3, 14), D("64.99")))
        self.assertIsNotNone(r.hausse)

    def test_arrete(self):
        txs = mensuel("Musique en ligne", ["10.99"] * 3) + [tx(date(2026, 7, 1), "Épicerie du Coin", "80")]
        r, = detecter(txs)
        self.assertFalse(r.actif)    # dernier le 5 mars, plus rien en avril, mai, juin

    def test_description_variable_meme_cle(self):
        self.assertEqual(cle("STREAMING*EX 866-555-0100 QC"), cle("Streaming*Ex 866-555-0199 qc"))
        txs = [tx(date(2026, i, 2), "STREAMING*EX 866-555-%04d QC" % i, "9.99") for i in (1, 2, 3)]
        self.assertEqual(len(detecter(txs)), 1)

    def test_exclus_et_ignores(self):
        txs = mensuel("Vol de travail", ["300"] * 3, compte="Expenses:Travail:Remboursable") + \
            mensuel("RETRAIT GAB", ["60"] * 3, compte="Expenses:Divers")
        self.assertEqual(detecter(txs, exclus=["Expenses:Travail"], ignorer=["^RETRAIT GAB"]), [])

    def test_fin_de_mois(self):
        self.assertEqual(ajouter_mois(date(2026, 1, 31), 1), date(2026, 2, 28))


if __name__ == "__main__":
    unittest.main()
