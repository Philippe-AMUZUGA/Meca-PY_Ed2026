"""Simule les contraintes aux zones d'un support mécano-soudé.

Les efforts sont tirés en kN, les dimensions en mm. Les réponses locales
sont des lois de substitution en MPa. La seconde campagne est réservée
à la vérification d'une enveloppe déterminée sur la première.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

NOM_FICHIER = "MecaPy-Zones_Critiques.xlsx"
FEUILLE = "cas_de_charge"
GRAINE = 42
N_REGLAGE, N_TEST = 1200, 300
BRAS_LEVIER_MM = 70
ZONES = ["Soudure", "Congé", "Perçage", "Gousset", "Semelle", "Platine"]


def campagne(rng, n):
    intensite = rng.uniform(0.32, 1, n)
    traction = intensite * rng.uniform(5, 105, n)
    flexion = intensite * rng.uniform(0.2, 5.5, n)
    cisaillement = intensite * rng.uniform(2, 52, n)
    largeur = rng.uniform(75, 100, n)
    epaisseur = rng.uniform(18, 26, n)
    aire = largeur * epaisseur

    # Référence nominale : maxima de la contrainte normale et du cisaillement.
    a = 1000 * traction / aire
    d = 6 * 1000 * flexion * BRAS_LEVIER_MM / (aire * epaisseur)
    tau_moyen = 1000 * cisaillement / aire
    tau = 1.5 * tau_moyen
    sigma_ref = np.sqrt((a + d)**2 + 3 * tau**2)

    # Réponses locales, chacune avec ses propres sensibilités aux efforts.
    composantes = np.column_stack((a, d, np.sqrt(3) * tau_moyen))
    facteurs = np.array([
        [1.52, 0.73, 0.87], [0.83, 1.53, 0.75], [0.78, 0.82, 1.54],
        [1.17, 1.17, 1.15], [0.91, 0.96, 0.94], [0.68, 0.83, 0.89],
    ])
    contraintes = np.linalg.norm(composantes[:, None, :] * facteurs, axis=2)
    data = pd.DataFrame({
        "Fx_kN": traction, "Fz_kN": flexion, "Fy_kN": cisaillement,
        "b_mm": largeur, "t_mm": epaisseur, "sigma_ref": sigma_ref,
    })
    return data.join(pd.DataFrame(contraintes, columns=ZONES))


def generer(graine=GRAINE):
    graines = np.random.SeedSequence(graine).spawn(2)
    reglage = campagne(np.random.default_rng(graines[0]), N_REGLAGE)
    test = campagne(np.random.default_rng(graines[1]), N_TEST)
    data = pd.concat([reglage, test], ignore_index=True).round(3)
    data.insert(0, "cas", np.arange(1, len(data) + 1))
    return data


def exporter(data, chemin):
    with pd.ExcelWriter(chemin, engine="openpyxl") as fichier:
        data.to_excel(fichier, sheet_name=FEUILLE, index=False, freeze_panes=(1, 0))
        feuille = fichier.sheets[FEUILLE]
        tableau = Table(displayName="CasDeCharge", ref=feuille.dimensions)
        tableau.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=False)
        feuille.add_table(tableau)
        feuille.row_dimensions[1].height = 23
        for cellule in feuille[1]:
            cellule.fill = PatternFill("solid", fgColor="0B3D6B")
            cellule.font = Font(name="Calibri", bold=True, color="FFFFFF")
            feuille.column_dimensions[cellule.column_letter].width = 13
        for ligne in feuille.iter_rows(min_row=2, min_col=2):
            for cellule in ligne:
                cellule.number_format = "0.000"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generer", "verifier"), nargs="?", default="generer")
    parser.add_argument("dossier", type=Path, nargs="?", default=Path.cwd())
    args = parser.parse_args()
    data = generer()
    chemin = args.dossier / NOM_FICHIER
    if args.action == "verifier":
        relu = pd.read_excel(chemin, sheet_name=FEUILLE)
        pd.testing.assert_frame_equal(data, relu, check_exact=True)
        print(f"{chemin.name} : valeurs identiques au générateur")
    else:
        exporter(data, chemin)
        print(f"{chemin.name} : {data.shape[0]} lignes, {data.shape[1]} colonnes")
