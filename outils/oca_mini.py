# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
"""oca_mini : classer des zones par les rangs, puis régler une formule enveloppe.

Version courte de l'algorithme de corrélation ordinale (OCA) d'Amuzuga et al. (2026), écrite pour le
chapitre 19 du livre. Les contraintes forment un tableau : une ligne par cas de charge, une colonne par
zone, des valeurs finies, positives et de même unité. Usage, après avoir ajouté `outils/` au chemin de
recherche des modules :

    from oca_mini import dominance, ordre, couverture, kappa_par_zone, trouver_kappa, facteur_reserve

    `dominance(contraintes)`                  premières places strictes, part et cumul, ordre du Pareto
    `ordre(contraintes)`                      duels par paire et score moyen de chaque zone, en pour cent
    `couverture(contraintes, enveloppe)`      part des cas couverts, zone par zone puis toutes à la fois
    `kappa_par_zone(contraintes, reference)`  plus petit coefficient au centième qui couvre le seuil par zone
    `trouver_kappa(contraintes, reference)`   coefficient unique : le plus grand par zone, ou le conjoint
    `facteur_reserve(contraintes, enveloppe)` enveloppe rapportée à la plus forte contrainte de chaque cas

L'exemple à six cas et quatre zones du chapitre, en MPa :

>>> import pandas as pd
>>> jouet = pd.DataFrame({"Soudure": [78, 84, 40, 60, 45, 90], "Congé": [60, 55, 70, 88, 40, 50],
...                       "Perçage": [50, 40, 45, 50, 64, 55], "Gousset": [70, 75, 60, 80, 60, 65]})
>>> reference = pd.Series([60, 70, 50, 80, 40, 75])
>>> [int(n) for n in dominance(jouet)["n"]]
[3, 2, 1, 0]
>>> [round(float(s), 2) for s in ordre(jouet)[1]]
[61.11, 44.44, 27.78, 66.67]
>>> float(trouver_kappa(jouet, reference, seuil=1.0))
1.6
>>> round(float(facteur_reserve(jouet, 1.6 * reference).mean()), 3)
1.249
"""
import numpy as np
import pandas as pd


def dominance(contraintes):
    """Premières places strictes de chaque zone : nombre `n`, part `p` en pour cent et `cumul`.

    Une ligne dont le maximum est partagé reste dans l'effectif sans donner de place à personne. Les
    zones sont rangées par nombre décroissant, dans l'ordre des colonnes à égalité : l'ordre du Pareto.
    """
    valeurs = contraintes.to_numpy()
    au_max = valeurs == valeurs.max(axis=1, keepdims=True)
    maximum_unique = au_max.sum(axis=1) == 1
    n = pd.Series(au_max[maximum_unique].sum(axis=0), index=contraintes.columns)
    bilan = n.sort_values(ascending=False, kind="stable").to_frame("n")
    bilan["p"] = 100 * bilan["n"] / len(contraintes)
    bilan["cumul"] = bilan["p"].cumsum()
    return bilan


def ordre(contraintes):
    """Matrice des duels et score moyen de chaque zone.

    La case de la ligne i et de la colonne j est la part des cas où la zone i passe devant la zone j :
    une victoire vaut un point, une égalité un demi-point. Le score d'une zone est la moyenne de sa ligne
    hors diagonale, en pour cent ; sans égalité, il se déduit du rang moyen de la zone.
    """
    valeurs = contraintes.to_numpy()
    gauche, droite = valeurs[:, :, None], valeurs[:, None, :]
    parts = ((gauche > droite) + 0.5 * (gauche == droite)).mean(axis=0)
    np.fill_diagonal(parts, np.nan)
    matrice = pd.DataFrame(parts, index=contraintes.columns, columns=contraintes.columns)
    return matrice, 100 * matrice.mean(axis=1)


def couverture(contraintes, enveloppe):
    """Parts des cas où l'enveloppe atteint au moins la contrainte : par zone, puis toutes à la fois."""
    couvert = contraintes.le(enveloppe, axis="index")
    return couvert.mean(), couvert.all(axis=1).mean()


def kappa_par_zone(contraintes, reference, seuil=0.99):
    """Plus petit coefficient, en centièmes, qui couvre la part `seuil` des cas de chaque zone.

    Pour chaque zone, les rapports de la contrainte à la `reference` sont triés et l'on lit celui de
    rang h, le plus petit entier tel que h divisé par le nombre de cas atteigne `seuil`, puis on
    l'arrondit au centième supérieur. Un pas flottant vers le bas, avant l'arrondi, évite de monter d'un
    centième quand le rapport tombe juste sur un centième ; la couverture recalculée dans l'unité des
    contraintes ajoute un centième si elle reste sous le seuil.
    """
    if contraintes.empty or not 0 < seuil <= 1:
        raise ValueError("Il faut des zones et un seuil dans ]0, 1].")
    rapports = contraintes.div(reference, axis="index")
    n = len(rapports)
    h = int(seuil * n)
    h += h / n < seuil
    rang = np.sort(rapports.to_numpy(), axis=0)[h - 1]
    crans = np.ceil(np.nextafter(100 * rang, -np.inf))
    sigma_ref = reference.reindex(contraintes.index).to_numpy()
    enveloppes = sigma_ref[:, None] * (crans / 100)
    couverts = contraintes.to_numpy() <= enveloppes
    crans += couverts.mean(axis=0) < seuil
    return pd.Series(crans / 100, index=contraintes.columns)


def trouver_kappa(contraintes, reference, seuil=0.99, *, conjoint=False):
    """Coefficient unique : le plus grand des coefficients par zone ou, avec `conjoint=True`, celui qui
    couvre la part `seuil` des cas pour toutes les zones à la fois."""
    if conjoint:
        maxima = contraintes.max(axis=1).to_frame("conjoint")
        return kappa_par_zone(maxima, reference, seuil).iloc[0]
    return kappa_par_zone(contraintes, reference, seuil).max()


def facteur_reserve(contraintes, enveloppe):
    """Facteur de réserve de chaque cas : l'enveloppe divisée par la plus forte contrainte de la ligne.

    Il vaut au moins un quand le cas est couvert ; sa moyenne mesure le conservatisme moyen de
    l'enveloppe.
    """
    return enveloppe / contraintes.max(axis=1)
