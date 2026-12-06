# -*- coding: utf-8 -*-
"""PBR moyen, dispositions et perte apparente. Données fictives."""
import unittest
from datetime import date
from decimal import Decimal as D

from tests.fiscal.outils import CELI, AFF, Fabrique

from fiscal.pbr import calculer
from fiscal.taux import TableTaux

AU = date(2026, 12, 31)
TAUX = TableTaux({"USD": {date(2026, 3, 2): D("1.40"), date(2026, 3, 3): D("1.50")}})


class TestPBR(unittest.TestCase):

    def setUp(self):
        self.ev = Fabrique()

    def calc(self, evs, **kw):
        kw.setdefault("affilie_atteste", "tous")
        return calculer(evs, TAUX, AU, **kw)

    def test_cout_moyen_et_frais(self):
        ev = self.ev
        r = self.calc([ev(date(2026, 1, 5), "achat", "EXA", "10", "100", frais=D("5")),
                       ev(date(2026, 2, 5), "achat", "EXA", "10", "300"),
                       ev(date(2026, 3, 5), "vente", "EXA", "5", "200", frais=D("2"))])
        d, = r.dispositions
        self.assertEqual(d.pbr, D("101.25"))            # (105 + 300) × 5/20
        self.assertEqual(d.gain, D("96.75"))            # 200 − 2 − 101.25
        self.assertEqual(r.positions["EXA"].quantite, D("15"))

    def test_taux_du_jour_d_operation(self):
        """Opération le 2 mars (1,40), règlement le 3 (1,50) : on prend le 2."""
        r = self.calc([self.ev(date(2026, 3, 3), "achat", "EXU", "1", "100", devise="USD",
                               date_operation=date(2026, 3, 2))])
        self.assertEqual(r.positions["EXU"].pbr, D("140.00"))

    def test_taux_manquant_bloque(self):
        r = self.calc([self.ev(date(2026, 6, 1), "achat", "EXU", "1", "100", devise="USD")])
        self.assertIn("EXU", r.bloques)
        self.assertNotIn("EXU", r.positions)

    def test_quantite_negative_bloque(self):
        r = self.calc([self.ev(date(2026, 3, 5), "vente", "EXA", "5", "200")])
        self.assertIn("quantite_negative", r.bloques["EXA"][0])
        self.assertEqual(r.dispositions, [])

    def test_perte_refusee_rachat_non_enregistre_position_vide(self):
        """Vente totale à perte puis rachat 10 jours plus tard : perte refusée,
        ajoutée au PBR du rachat."""
        ev = self.ev
        r = self.calc([ev(date(2026, 1, 5), "achat", "EXA", "10", "1000"),
                       ev(date(2026, 5, 1), "vente", "EXA", "10", "700"),
                       ev(date(2026, 5, 11), "achat", "EXA", "10", "650")])
        d, = r.dispositions
        self.assertEqual((d.gain, d.perte_refusee, d.gain_declarable), (D("-300"), D("300"), D("0")))
        self.assertEqual(r.positions["EXA"].pbr, D("950"))

    def test_rachat_au_celi_perte_perdue(self):
        ev = self.ev
        r = self.calc([ev(date(2026, 1, 5), "achat", "EXA", "10", "1000"),
                       ev(date(2026, 5, 1), "vente", "EXA", "10", "700"),
                       ev(date(2026, 5, 20), "achat", "EXA", "4", "300", compte=CELI)])
        d, = r.dispositions
        self.assertEqual(d.perte_refusee, D("120"))     # 300 × min(10, 4, 4) / 10
        self.assertEqual(d.perte_perdue, D("120"))
        self.assertIn("perte_perdue_compte_enregistre", d.notes)

    def test_rachat_revendu_avant_30_jours(self):
        """B = 0 au 30e jour : aucune perte refusée."""
        ev = self.ev
        r = self.calc([ev(date(2026, 1, 5), "achat", "EXA", "10", "1000"),
                       ev(date(2026, 5, 1), "vente", "EXA", "10", "700"),
                       ev(date(2026, 5, 5), "achat", "EXA", "10", "700"),
                       ev(date(2026, 5, 20), "vente", "EXA", "10", "710")])
        self.assertEqual(r.dispositions[0].perte_refusee, D("0"))

    def test_fenetre_ouverte_provisoire(self):
        ev = self.ev
        r = calculer([ev(date(2026, 1, 5), "achat", "EXA", "10", "1000"),
                      ev(date(2026, 12, 20), "vente", "EXA", "10", "700")], TAUX, date(2026, 12, 31),
                     affilie_atteste="tous")
        self.assertEqual(r.dispositions[0].statut, "provisoire")
        self.assertIn("fenetre_ouverte", r.dispositions[0].notes)

    def test_affilie_non_atteste_provisoire(self):
        ev = self.ev
        r = calculer([ev(date(2026, 1, 5), "achat", "EXA", "10", "1000"),
                      ev(date(2026, 5, 1), "vente", "EXA", "10", "700")], TAUX, AU)
        self.assertIn("affilie_non_atteste", r.dispositions[0].notes)

    def test_achat_affilie(self):
        ev = self.ev
        r = self.calc([ev(date(2026, 1, 5), "achat", "EXA", "10", "1000"),
                       ev(date(2026, 5, 1), "vente", "EXA", "10", "700"),
                       ev(date(2026, 5, 2), "achat", "EXA", "10", "700", compte=AFF)])
        d, = r.dispositions
        self.assertEqual((d.perte_refusee, d.perte_perdue), (D("300"), D("0")))
        self.assertIn("ajustement_pbr_affilie", d.notes)

    def test_rc_au_dela_du_pbr_gain_repute(self):
        ev = self.ev
        r = self.calc([ev(date(2026, 1, 5), "achat", "EXA", "10", "100"),
                       ev(date(2026, 6, 1), "rc", "EXA", "0", "130")])
        d, = r.dispositions
        self.assertEqual((d.nature, d.gain), ("gain_repute", D("30")))
        self.assertEqual(r.positions["EXA"].pbr, D("0"))

    def test_fractionnement(self):
        ev = self.ev
        r = self.calc([ev(date(2026, 1, 5), "achat", "EXA", "10", "100"),
                       ev(date(2026, 6, 1), "fractionnement", "EXA", "0", ratio=D("3"))])
        self.assertEqual((r.positions["EXA"].quantite, r.positions["EXA"].pbr), (D("30"), D("100")))

    def test_echange_roulement_et_sans_decision(self):
        ev = self.ev
        r = self.calc([ev(date(2026, 1, 5), "achat", "EXA", "10", "100"),
                       ev(date(2026, 6, 1), "echange", "EXA", "10", bien_nouveau="EXN", decision="roulement")])
        self.assertEqual(r.positions["EXN"].pbr, D("100"))
        self.assertEqual(r.dispositions, [])
        r = self.calc([ev(date(2026, 1, 5), "achat", "EXA", "10", "100"),
                       ev(date(2026, 6, 1), "echange", "EXA", "10", bien_nouveau="EXN")])
        self.assertIn("EXA", r.bloques)
        self.assertIn("EXN", r.bloques)

    def test_transfert_a_perte_vers_enregistre(self):
        ev = self.ev
        r = self.calc([ev(date(2026, 1, 5), "achat", "EXA", "10", "1000"),
                       ev(date(2026, 6, 1), "transfert_nature_sortant", "EXA", "10", "800")])
        d, = r.dispositions
        self.assertEqual((d.perte_refusee, d.perte_perdue, d.gain_declarable), (D("200"), D("200"), D("0")))

    def test_ordre_achat_avant_vente_meme_jour(self):
        ev = self.ev
        r = self.calc([ev(date(2026, 3, 5), "vente", "EXA", "5", "200"),
                       ev(date(2026, 3, 5), "achat", "EXA", "5", "100")])
        self.assertEqual(r.bloques, {})


if __name__ == "__main__":
    unittest.main()
