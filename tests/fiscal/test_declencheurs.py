# -*- coding: utf-8 -*-
"""D1, D5 et D6. Calendrier fictif T+1, seuls fériés : 25 déc. et 1er janv."""
import unittest
from datetime import date
from decimal import Decimal as D

from tests.fiscal.outils import CELI, MARGE, Fabrique, calendriers

from fiscal.declencheurs import BROUILLON, d1, d5, d6
from fiscal.pbr import Position

AU = date(2026, 12, 7)   # lundi
CAL = calendriers()


def pos(**kw):
    return {b: Position(quantite=D(q), pbr=D("1000")) for b, q in kw.items()}


class TestD6(unittest.TestCase):

    def test_compte_a_rebours(self):
        r = {x.marche: x for x in d6(CAL, 2026, AU)}
        self.assertEqual((r["ca"].dernier_jour, r["ca"].reglement), (date(2026, 12, 30), date(2026, 12, 31)))
        self.assertEqual(r["ca"].jours_restants, 17)

    def test_non_verifie_brouillon(self):
        self.assertEqual(d6(calendriers(False), 2026, AU)[0].statut, BROUILLON)


class TestD5(unittest.TestCase):

    def setUp(self):
        self.ev = Fabrique()

    def test_libre_tout_de_suite(self):
        f, = d5([self.ev(date(2026, 6, 1), "achat", "EXA", "10")], pos(EXA="10"), AU, CAL)
        self.assertEqual((f.premiere_operation, f.reglement), (AU, date(2026, 12, 8)))
        self.assertTrue(f.en_annee and f.vente_totale_suffit)

    def test_achat_recent_repousse(self):
        """Achat réglé le 20 nov. : règlement de la vente au plus tôt le 21 déc."""
        evs = [self.ev(date(2026, 6, 1), "achat", "EXA", "10"), self.ev(date(2026, 11, 20), "achat", "EXA", "5")]
        f, = d5(evs, pos(EXA="15"), AU, CAL)
        self.assertEqual((f.premiere_operation, f.reglement), (date(2026, 12, 18), date(2026, 12, 21)))
        self.assertEqual(f.derniere_acquisition, (date(2026, 11, 20), MARGE))

    def test_achat_au_celi(self):
        evs = [self.ev(date(2026, 6, 1), "achat", "EXA", "10"),
               self.ev(date(2026, 12, 3), "achat", "EXA", "2", compte=CELI)]
        f, = d5(evs, pos(EXA="10"), AU, CAL)
        self.assertFalse(f.vente_totale_suffit)
        self.assertEqual(f.enregistre, D("2"))
        self.assertEqual(f.reglement, date(2027, 1, 4))
        self.assertFalse(f.en_annee)

    def test_drip_et_achat_periodique(self):
        evs = [self.ev(date(2026, 6, 1), "achat", "EXA", "10"),
               self.ev(date(2026, 10, 1), "distribution_reinvestie", "EXA", "0.0627", compte=CELI)]
        f, = d5(evs, pos(EXA="10"), AU, CAL, achats_periodiques=[{"compte": MARGE, "titre": "EXA",
                                                                    "frequence": "mensuelle"}])
        self.assertEqual([c for c, _, _ in f.recurrents], [CELI, MARGE])

    def test_couverture_provisoire(self):
        f, = d5([self.ev(date(2026, 6, 1), "achat", "EXA", "10")], pos(EXA="10"), AU, CAL,
                couverture=date(2026, 10, 31))
        self.assertEqual(f.statut, "provisoire")

    def test_marche_et_latent(self):
        f, = d5([self.ev(date(2026, 6, 1), "achat", "EXU", "10", devise="USD")], pos(EXU="10"), AU, CAL,
                valeurs={"EXU": (D("700"), date(2026, 11, 30))})
        self.assertEqual((f.marche, f.latent), ("us", D("-300")))


class TestD1(unittest.TestCase):

    def fenetres(self):
        ev = Fabrique()
        evs = [ev(date(2026, 6, 1), "achat", b, "10") for b in ("EXA", "EXB", "EXC")]
        vals = {"EXA": (D("700"), AU), "EXB": (D("400"), AU), "EXC": (D("1100"), AU)}
        return d5(evs, pos(EXA="10", EXB="10", EXC="10"), AU, CAL, valeurs=vals)

    def test_eteint_sans_gains(self):
        r = d1(D("-50"), "confirme", self.fenetres())
        self.assertFalse(r.declenche)

    def test_plus_grosse_perte_d_abord(self):
        r = d1(D("800"), "confirme", self.fenetres(), D("0.5"), D("0.4"))
        self.assertEqual([(b, u, v) for b, u, v, _ in r.candidats],
                         [("EXB", D("600"), D("120.0")), ("EXA", D("200"), D("40.0"))])
        self.assertEqual(r.couvert, D("800"))

    def test_sans_taux_marginal(self):
        r = d1(D("100"), "confirme", self.fenetres(), D("0.5"))
        self.assertIsNone(r.candidats[0][2])
        self.assertIn("taux marginal", r.note)


if __name__ == "__main__":
    unittest.main()
