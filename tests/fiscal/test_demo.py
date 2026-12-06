# -*- coding: utf-8 -*-
"""Lecture des CSV canoniques et contrat JSON, sur la démo exemples/fiscal."""
import json
import unittest
from datetime import date
from decimal import Decimal as D

from tests.fiscal.outils import RACINE

from fiscal import calendrier, contrat, declencheurs, entrees
from fiscal.pbr import calculer
from fiscal.taux import TableTaux

DEMO = RACINE / "exemples" / "fiscal"
AU = date(2026, 12, 7)


def calcul(au=AU):
    cals = calendrier.charger(RACINE / "fiscal" / "parametres" / "calendriers.json")
    dos = entrees.charger(DEMO, cals)
    r = calculer(dos.evenements, TableTaux.depuis_dossier(DEMO / "taux"), au, affilie_atteste="tous",
                 couverture=dos.couverture)
    return cals, dos, r


def document(au=AU):
    cals, dos, r = calcul(au)
    total = sum((d.gain_declarable for d in r.dispositions if d.annee == 2026), D("0"))
    f5 = declencheurs.d5(dos.evenements, r.positions, au, cals, dos.achats_periodiques, dos.valeurs, dos.couverture)
    return contrat.construire(2026, au, r, {"version_module": "t", "empreintes": dos.empreintes}, [],
                              declencheurs.d1(total, "estime", f5), f5, declencheurs.d6(cals, 2026, au),
                              dos.couverture)


class TestEntrees(unittest.TestCase):

    def test_reglement_calcule_et_option(self):
        _, dos, _ = calcul()
        par_source = {e.source: e for e in dos.evenements}
        self.assertEqual(par_source["operations.csv:2"].date, date(2026, 2, 11))    # T+1
        self.assertEqual(par_source["operations.csv:4"].date, date(2026, 3, 17))
        exp = par_source["operations.csv:10"]
        self.assertEqual((exp.bien, exp.date), ("EXU|C|55|2026-07-17", date(2026, 7, 20)))
        self.assertEqual(dos.couverture, date(2026, 11, 30))
        self.assertEqual(dos.anomalies, {})

    def test_option_canonique(self):
        self.assertEqual(entrees.option_canonique("exu|c|55.00|2026-07-17"), "EXU|C|55|2026-07-17")
        self.assertIsNone(entrees.option_canonique("EXU|X|55|2026-07-17"))

    def test_gains_de_la_demo(self):
        _, _, r = calcul()
        g = {d.bien: d for d in r.dispositions}
        self.assertEqual(g["EXO"].gain_declarable, D("0"))
        self.assertIn("perte_ajoutee_au_pbr", g["EXO"].notes)
        self.assertEqual(r.positions["EXO"].pbr, D("950.00"))
        self.assertGreater(g["EXU"].perte_perdue, 0)
        self.assertEqual(g["EXA"].statut, "estime")      # ouverture estimée


class TestAnomalies(unittest.TestCase):

    def test_ligne_invalide_bloque_le_titre(self):
        import shutil
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "f"
            shutil.copytree(DEMO, d, ignore=shutil.ignore_patterns("sorties"))
            with open(d / "operations.csv", "a", encoding="utf-8") as f:
                f.write("2026-08-04,,Courtier:Marge,vente,EXA,-3,CAD,50,0,,,,,\n")
                f.write("2026-08-04,,Courtier:Inconnu,achat,EXZ,3,CAD,50,0,,,,,\n")
            dos = entrees.charger(d, calendrier.charger(RACINE / "fiscal" / "parametres" / "calendriers.json"))
            self.assertIn("positifs", dos.anomalies["EXA"][0])
            self.assertIn("comptes.csv", dos.anomalies["EXZ"][0])


class TestContrat(unittest.TestCase):

    def test_memes_entrees_memes_octets(self):
        self.assertEqual(contrat.serialiser(document()), contrat.serialiser(document()))

    def test_contenu(self):
        doc = json.loads(contrat.serialiser(document()))
        self.assertEqual(doc["gains"]["titres"]["gain_net_declarable"], "252.61")
        self.assertTrue(doc["declencheurs"]["D1"]["declenche"])
        self.assertEqual(doc["calendrier"]["dernier_jour_operation"][0]["date"], "2026-12-30")
        self.assertEqual(doc["revenus"]["statut"], "non_implemente")
        self.assertIn("operations.csv", doc["provenance"]["entrees"])

    def test_annee_close(self):
        doc = document(date(2027, 3, 1))
        self.assertEqual(doc["meta"]["etat"], "estime")
        self.assertEqual(doc["declencheurs"]["statut"], "sans_objet")


if __name__ == "__main__":
    unittest.main()
