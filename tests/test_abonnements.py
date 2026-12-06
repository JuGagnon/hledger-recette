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
        self.assertAlmostEqual(float(r.changement), 0.182, places=3)
        self.assertTrue(r.fixe)
        self.assertEqual(r.cout_annuel, D("12.99") * 12)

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
        self.assertTrue(r.fixe)
        self.assertGreater(r.changement, 0)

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

    def test_facture_en_devise_sans_fausse_hausse(self):
        """Montant en CAD qui bouge avec le taux de change : ni variable ni hausse."""
        r, = detecter(mensuel("Logiciel Exemple", ["27.61", "27.94", "27.35", "28.02", "28.10"], jour=9))
        self.assertTrue(r.fixe)
        self.assertIsNone(r.changement)

    def test_changement_de_forfait(self):
        r, = detecter(mensuel("Logiciel Exemple", ["27.61", "27.94", "27.35", "138.50", "139.10"], jour=9))
        self.assertTrue(r.fixe)
        self.assertGreater(r.changement, 3)
        self.assertEqual(r.cout_annuel, D("139.10") * 12)

    def test_deux_abonnements_meme_nom(self):
        txs = [tx(date(2026, m, j), "Logiciel Exemple", a) for m in (1, 2, 3) for j, a in ((9, "27.61"), (20, "5.12"))]
        rs = detecter(txs)
        self.assertEqual(sorted(r.dernier for r in rs), [D("5.12"), D("27.61")])

    def test_prime_annuelle(self):
        r, = detecter([tx(date(2025, 4, 2), "Assurance Exemple", "910", "Expenses:Assurances"),
                       tx(date(2026, 4, 2), "Assurance Exemple", "955", "Expenses:Assurances")])
        self.assertEqual((r.periode, r.cout_annuel, r.prochain), ("annuel", D("955"), date(2027, 4, 2)))

    def test_parentheses_retirees(self):
        self.assertEqual(cle("Logiciel Exemple"), cle("Logiciel Exemple (Éditeur Inc)"))
        self.assertEqual(cle("Musique (12.00 USD @ 1.38)"), cle("Musique"))

    def test_trou_dans_l_historique(self):
        """Un vieil abonnement, un an sans rien, puis le forfait actuel : reconnu
        (et l'ancien prix affiché à part, arrêté)."""
        txs = [tx(date(2024, m, 5), "Musique en ligne", "8.99") for m in (1, 2, 3)] + \
            mensuel("Musique en ligne", ["10.99"] * 3)
        actuel, ancien = detecter(txs)
        self.assertEqual((actuel.dernier, len(actuel.paiements), actuel.changement, actuel.actif),
                         (D("10.99"), 3, None, True))
        self.assertEqual((ancien.dernier, ancien.actif), (D("8.99"), False))

    def test_supplement_d_usage(self):
        """Un supplément facturé une fois sous le même nom ne casse pas la série."""
        txs = [tx(date(2025, 12, 5), "Logiciel Exemple", "48.20")] + mensuel("Logiciel Exemple", ["22.00"] * 3)
        r, = detecter(txs)
        self.assertEqual((r.dernier, len(r.paiements), r.changement), (D("22.00"), 3, None))

    def test_forfait_resilie_visible(self):
        """Un forfait résilié sous le même nom qu'un forfait actif : affiché arrêté."""
        txs = mensuel("Logiciel Exemple", ["44.00"] * 3, jour=20) + mensuel("Logiciel Exemple", ["15.00"] * 6, jour=9)
        rs = {r.dernier: r.actif for r in detecter(txs)}
        self.assertEqual(rs, {D("15.00"): True, D("44.00"): False})

    def test_arret_juge_au_compte_payeur(self):
        """La carte n'a pas encore son relevé de juin : pas de faux arrêt."""
        carte = [Transaction(date=date(2026, m, 5), description="Musique en ligne", fichier=Path("t"),
                             postings=[Posting("Expenses:Loisirs:Abonnements", D("10.99"), "CAD"),
                                       Posting("Liabilities:Carte", D("-10.99"), "CAD")]) for m in (1, 2, 3, 4)]
        r, = detecter(carte + [tx(date(2026, 6, 28), "Épicerie du Coin", "80")])
        self.assertTrue(r.actif)

    def test_coincidence_annuelle_ecartee(self):
        """Deux achats au même commerce à un an d'écart, montants différents : rien."""
        self.assertEqual(detecter([tx(date(2025, 6, 2), "Bistro du Port", "42.10"),
                                   tx(date(2026, 6, 1), "Bistro du Port", "61.75")]), [])

    def test_fin_de_mois(self):
        self.assertEqual(ajouter_mois(date(2026, 1, 31), 1), date(2026, 2, 28))


if __name__ == "__main__":
    unittest.main()
