# SPDX-License-Identifier: MIT
"""Tests unitaires du module oca_mini (unittest, rejouables par pytest).

Depuis la racine du dépôt :

    python -m unittest discover -s outils/tests

Quatre familles : les six fonctions et leurs signatures ; l'exemple à six cas du chapitre 19, refait à
la main ; les résultats du livre sur le jeu `Zones_Critiques` ; l'arrondi au centième, au bord d'un
centième.
"""
import doctest
import inspect
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "outils"))
import oca_mini as om  # noqa: E402

CLASSEUR = RACINE / "donnees" / "MecaPy-Zones_Critiques.xlsx"
ZONES = ["Soudure", "Congé", "Perçage", "Gousset", "Semelle", "Platine"]
SIGNATURES = {
    "dominance": "(contraintes)",
    "ordre": "(contraintes)",
    "couverture": "(contraintes, enveloppe)",
    "kappa_par_zone": "(contraintes, reference, seuil=0.99)",
    "trouver_kappa": "(contraintes, reference, seuil=0.99, *, conjoint=False)",
    "facteur_reserve": "(contraintes, enveloppe)",
}


def jouet():
    """Les six cas et quatre zones de l'exemple du chapitre, en MPa, avec leur référence."""
    contraintes = pd.DataFrame({
        "Soudure": [78, 84, 40, 60, 45, 90],
        "Congé": [60, 55, 70, 88, 40, 50],
        "Perçage": [50, 40, 45, 50, 64, 55],
        "Gousset": [70, 75, 60, 80, 60, 65]},
        index=pd.RangeIndex(1, 7, name="cas"))
    reference = pd.Series([60, 70, 50, 80, 40, 75], index=contraintes.index)
    return contraintes, reference


class TestModule(unittest.TestCase):
    def test_six_fonctions_et_signatures(self):
        fonctions = sorted(nom for nom, objet in vars(om).items()
                           if inspect.isfunction(objet) and objet.__module__ == om.__name__)
        self.assertEqual(fonctions, sorted(SIGNATURES))
        for nom, attendu in SIGNATURES.items():
            self.assertEqual(str(inspect.signature(getattr(om, nom))), attendu, nom)

    def test_exemples_de_la_documentation(self):
        resultat = doctest.testmod(om, verbose=False)
        self.assertEqual(resultat.failed, 0)
        self.assertGreaterEqual(resultat.attempted, 7)


class TestExempleJouet(unittest.TestCase):
    def setUp(self):
        self.contraintes, self.reference = jouet()

    def test_premieres_places(self):
        bilan = om.dominance(self.contraintes)
        self.assertEqual(bilan["n"].to_dict(), {"Soudure": 3, "Congé": 2, "Perçage": 1, "Gousset": 0})
        self.assertAlmostEqual(bilan["cumul"].iloc[-1], 100.0)

    def test_relais_sans_la_soudure(self):
        bilan = om.dominance(self.contraintes.drop(columns="Soudure"))
        self.assertEqual(bilan["n"].to_dict(), {"Gousset": 3, "Congé": 2, "Perçage": 1})

    def test_duels_et_rang_moyen(self):
        matrice, score = om.ordre(self.contraintes)
        self.assertEqual(6 * matrice.loc["Gousset", "Soudure"], 3)
        self.assertEqual(6 * matrice.loc["Gousset", "Perçage"], 5)
        hors_diagonale = ~np.eye(4, dtype=bool)
        self.assertTrue(np.allclose((matrice + matrice.T).to_numpy()[hors_diagonale], 1))
        rang_moyen = self.contraintes.rank(axis=1, ascending=False).mean()
        self.assertTrue(np.allclose(score, 100 * (4 - rang_moyen) / 3))
        self.assertEqual(score.idxmax(), "Gousset")

    def test_enveloppe_qui_couvre_les_six_cas(self):
        par_zone = om.kappa_par_zone(self.contraintes, self.reference, seuil=1.0)
        self.assertEqual(par_zone.to_dict(), {"Soudure": 1.3, "Congé": 1.4, "Perçage": 1.6, "Gousset": 1.5})
        kappa = om.trouver_kappa(self.contraintes, self.reference, seuil=1.0)
        self.assertEqual(kappa, om.trouver_kappa(self.contraintes, self.reference, seuil=1.0, conjoint=True))
        self.assertEqual(kappa, 1.6)
        par_zone_couverte, conjointe = om.couverture(self.contraintes, kappa * self.reference)
        self.assertTrue((par_zone_couverte == 1).all() and conjointe == 1)
        reserve = om.facteur_reserve(self.contraintes, kappa * self.reference)
        self.assertEqual(reserve.idxmin(), 5)
        self.assertAlmostEqual(reserve.min(), 1.0)
        self.assertAlmostEqual(reserve.mean(), 1.2491, places=4)


class TestJeuZonesCritiques(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        jeu = pd.read_excel(CLASSEUR, sheet_name="cas_de_charge", index_col="cas").sort_index()
        cls.reglage, cls.test = jeu.loc[1:1200], jeu.loc[1201:]

    def test_classeur(self):
        self.assertEqual((len(self.reglage), len(self.test)), (1200, 300))
        valeurs = self.reglage[ZONES + ["sigma_ref"]]
        self.assertTrue(np.isfinite(valeurs).all(axis=None) and (valeurs > 0).all(axis=None))

    def test_premieres_places_du_reglage(self):
        bilan = om.dominance(self.reglage[ZONES])
        attendu = {"Congé": 432, "Soudure": 416, "Perçage": 276, "Gousset": 76, "Semelle": 0, "Platine": 0}
        self.assertEqual(bilan["n"].to_dict(), attendu)
        self.assertEqual(om.dominance(self.reglage[ZONES].drop(columns="Congé")).index[0], "Gousset")

    def test_coefficients_et_couvertures(self):
        retenues = ["Congé", "Soudure", "Perçage", "Gousset"]
        reference = self.reglage["sigma_ref"]
        par_zone = om.kappa_par_zone(self.reglage[retenues], reference)
        self.assertEqual(par_zone.to_list(), [1.30, 1.30, 1.01, 1.05])
        kappa = om.trouver_kappa(self.reglage[retenues], reference)
        self.assertEqual(kappa, 1.30)
        self.assertEqual(om.trouver_kappa(self.reglage[retenues], reference, conjoint=True), 1.34)
        _par_zone, conjointe = om.couverture(self.test[retenues], kappa * self.test["sigma_ref"])
        self.assertEqual(round(300 * conjointe), 290)
        reserve = om.facteur_reserve(self.reglage[retenues], kappa * reference)
        self.assertEqual(round(float(reserve.mean()), 3), 1.381)


class TestArrondiAuCentieme(unittest.TestCase):
    def test_bord_du_centieme(self):
        reference = pd.Series([7.5, 2.0])
        contraintes = pd.DataFrame({"A": [1.10 * 7.5, 1.0], "B": [1.0, 2 * (1.10 + 5e-12)]})
        self.assertEqual(om.kappa_par_zone(contraintes, reference, seuil=1.0).to_list(), [1.10, 1.11])
        joint = om.trouver_kappa(contraintes, reference, seuil=1.0, conjoint=True)
        self.assertEqual(joint, 1.11)
        self.assertEqual(om.couverture(contraintes, joint * reference)[1], 1)

    def test_correction_apres_le_pas_flottant(self):
        juste_au_dessus = pd.DataFrame({"A": [np.nextafter(1.13, np.inf)]})
        self.assertEqual(om.kappa_par_zone(juste_au_dessus, pd.Series([1.0]), seuil=1.0)["A"], 1.14)

    def test_entrees_refusees(self):
        contraintes, reference = jouet()
        with self.assertRaises(ValueError):
            om.kappa_par_zone(contraintes, reference, seuil=0)
        with self.assertRaises(ValueError):
            om.kappa_par_zone(contraintes.iloc[:, :0], reference)


if __name__ == "__main__":
    unittest.main()
