# -*- coding: utf-8 -*-
"""Calendriers de bourse et de règlement. Fériés fictifs sauf mention."""
import unittest
from datetime import date

from tests.fiscal.outils import RACINE

from fiscal.calendrier import Calendrier, HorsCouverture, charger

# Un férié bancaire : bourse ouverte le 30 septembre, aucun règlement.
CAL = Calendrier("ca", {date(2026, 12, 25), date(2026, 12, 28), date(2027, 1, 1)},
                 {date(2026, 9, 30)}, 1, [2026, 2027])


class TestCalendrier(unittest.TestCase):

    def test_t_plus_1_saute_le_ferie_bancaire(self):
        self.assertTrue(CAL.ouvert(date(2026, 9, 30)))
        self.assertEqual(CAL.reglement(date(2026, 9, 29)), date(2026, 10, 1))

    def test_fin_de_semaine(self):
        self.assertEqual(CAL.reglement(date(2026, 12, 4)), date(2026, 12, 7))

    def test_dernier_jour_d_operation(self):
        self.assertEqual(CAL.dernier_jour_operation(2026), date(2026, 12, 30))

    def test_annee_suivante_absente_sans_erreur(self):
        """Le 31 décembre 2027 se lit sans le calendrier de 2028."""
        cal = Calendrier("ca", set(), set(), 1, [2027])
        self.assertEqual(cal.dernier_jour_operation(2027), date(2027, 12, 30))

    def test_hors_couverture(self):
        with self.assertRaises(HorsCouverture):
            CAL.ouvert(date(2028, 1, 3))

    def test_premiere_operation_reglee_au_plus_tot(self):
        self.assertEqual(CAL.premiere_operation_reglee_au_plus_tot(date(2026, 12, 26), date(2026, 12, 7)),
                         date(2026, 12, 24))   # réglée le 29 (25 et 28 fermés)

    def test_fichier_publie(self):
        cals = charger(RACINE / "fiscal" / "parametres" / "calendriers.json")
        self.assertEqual(set(cals), {"ca", "us"})
        self.assertFalse(cals["ca"].verifie)   # à relire par l'utilisateur
        self.assertEqual(cals["ca"].dernier_jour_operation(2026), date(2026, 12, 30))


if __name__ == "__main__":
    unittest.main()
