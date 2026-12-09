# -*- coding: utf-8 -*-
"""Rejoue les blocs de code du livre comme les rejouerait un lecteur qui a cloné le dépôt.

Chaque bloc d'un chapitre (environnement lstlisting) est exécuté dans l'ordre du texte, dans un espace de noms commun au
chapitre ; la sortie obtenue est comparée, ligne à ligne, à la sortie imprimée qui suit le bloc (style=sortie). Les
fiches de fonction et les études, que les chapitres appellent par une ligne \\input{sections/...}, sont développées à leur
place : leurs blocs s'exécutent donc au milieu du chapitre, comme à la lecture, et une fiche qui écraserait une
variable du chapitre se voit tout de suite. Les chapitres 17 et 18 partagent un espace de noms : le chapitre 18 poursuit
les calculs du chapitre 17. Une exception levée par un bloc s'écrit dans sa sortie : elle concorde si le livre l'imprime,
elle fait un écart sinon, y compris dans un bloc placé après la dernière sortie imprimée du chapitre.

Mise en page jouée : celle du dépôt cloné. Le script cherche le dépôt (le dossier qui contient les classeurs et
outils/meca.py) dans la variable d'environnement MECAPY_DEPOT, sinon dans son propre dossier, sinon dans les dossiers
parents du livre et leurs voisins, en prend une copie dans un dossier temporaire et y exécute les blocs : les chemins des
classeurs, tels que le livre les écrit, et la recherche de outils/meca.py depuis le dossier courant se comportent comme
chez le lecteur. Les blocs sont lus dans les sources LaTeX du livre : le dossier de la variable MECAPY_LIVRE, sinon le
dossier qui contient le dossier PROD où le script est rangé.

Le même fichier est rangé à deux endroits : dans PROD, parmi les sources du livre, et à la racine du dépôt, à côté du
journal journal_rejeu.txt qu'il produit. Le journal s'écrit à côté du script, à chaque lancement : date, versions de
Python et des bibliothèques de requirements.txt, écarts, bilan et code de retour. Depuis la racine du dépôt cloné :
    MECAPY_LIVRE=<dossier des sources du livre> python rejeu_blocs_codes.py

Usage : python rejeu_blocs_codes.py [numéros de chapitres, par exemple 9 18 19]   (sans argument : les vingt chapitres)
Un numéro 17 ou 18 rejoue les deux chapitres ensemble, à la place du premier des deux cités.
Code de retour : 0 si toutes les sorties concordent, 1 sinon (une ligne « DÉFAUT : ... » par écart).
"""
import contextlib
import datetime
import io
import os
import platform
import re
import shutil
import sys
import tempfile
import types
from importlib import metadata
from pathlib import Path

os.environ["MPLBACKEND"] = "Agg"
sys.stdout.reconfigure(encoding="utf-8")

ICI = Path(__file__).resolve().parent


def trouver_livre():
    """Les sources LaTeX du livre : variable MECAPY_LIVRE, sinon le dossier au-dessus de PROD."""
    for candidat in (os.environ.get("MECAPY_LIVRE"), ICI.parent):
        if candidat and (Path(candidat) / "Chapitre02.tex").is_file():
            return Path(candidat)
    sys.exit("DÉFAUT : sources du livre introuvables (variable MECAPY_LIVRE : dossier qui contient Chapitre02.tex)")


LIVRE = trouver_livre()
RX = re.compile(r"\\begin\{lstlisting\}(\[[^\]]*\])?[ \t]*\n(.*?)\\end\{lstlisting\}", re.S)
RX_INPUT = re.compile(r"^\\input\{(sections/[^}]+)\}[ \t]*$", re.M)
JEUX = "donnees"          # nom du dossier des classeurs dans le dépôt


def developper(texte):
    """Insère les fiches de fonction et les études (\\input{sections/...}) là où le chapitre les appelle."""
    def sub(m):
        p = LIVRE / (m.group(1) + ".tex")
        return p.read_text(encoding="utf-8") if p.is_file() else m.group(0)
    return RX_INPUT.sub(sub, texte)


def est_depot(dossier):
    return (dossier / JEUX).is_dir() and (dossier / "outils" / "meca.py").is_file()


def trouver_depot():
    """Le dépôt cloné : variable MECAPY_DEPOT, sinon le dossier du script, sinon un parent du livre ou un voisin."""
    explicite = os.environ.get("MECAPY_DEPOT")
    if explicite and est_depot(Path(explicite)):
        return Path(explicite)
    if est_depot(ICI):                   # script rangé à la racine du dépôt
        return ICI
    for parent in LIVRE.parents:
        if est_depot(parent):
            return parent
        for voisin in sorted(p for p in parent.iterdir() if p.is_dir()):
            if est_depot(voisin):
                return voisin
    sys.exit("DÉFAUT : dépôt introuvable (variable MECAPY_DEPOT : dossier qui contient les classeurs et outils/meca.py)")


def normaliser(texte):
    return "\n".join(l.rstrip() for l in texte.strip("\n").split("\n")).strip("\n")


def rejouer(numeros):
    """Rejoue les chapitres dans un même espace de noms ; rend (blocs de code, liste de défauts).

    L'espace de noms est celui d'un module inscrit comme __main__, comme dans un notebook : doctest.testmod() y trouve
    les fonctions que les blocs définissent."""
    module = types.ModuleType("__main__")
    espace = module.__dict__
    original = sys.modules.get("__main__")
    sys.modules["__main__"] = module
    try:
        return _rejouer(numeros, espace)
    finally:
        sys.modules["__main__"] = original


def _rejouer(numeros, espace):
    n_code, defauts = 0, []
    for numero in numeros:
        nom = {1: "Chapitre_PremiersPas.tex", 19: "Chapitre_oca.tex"}.get(numero, "Chapitre%02d.tex" % numero)
        chemin = LIVRE / nom
        texte = developper(chemin.read_text(encoding="utf-8"))
        tampon, exceptions = [], []
        for m in RX.finditer(texte):
            options, corps = m.group(1) or "", m.group(2)
            ligne = texte.count("\n", 0, m.start()) + 1
            if "language={}" in options:      # texte non exécuté : commandes d'un terminal, exemple de traceback
                continue
            if "style=sortie" in options:
                obtenu, attendu = normaliser("".join(tampon)), normaliser(corps)
                if obtenu != attendu:
                    paires = zip(attendu.split("\n") + [""], obtenu.split("\n") + [""])
                    premier = next(((a, o) for a, o in paires if a != o), ("", ""))
                    defauts.append("%s ligne %d : imprimé « %s », obtenu « %s »" % (chemin.name, ligne, premier[0][:60], premier[1][:60]))
                tampon, exceptions = [], []
                continue
            n_code += 1
            sortie = io.StringIO()
            with contextlib.redirect_stdout(sortie):
                try:
                    exec(compile(corps, "%s:%d" % (chemin.name, ligne), "exec"), espace)
                except Exception as erreur:
                    print("%s: %s" % (type(erreur).__name__, erreur))
                    exceptions.append("%s ligne %d : %s: %s" % (chemin.name, ligne, type(erreur).__name__, str(erreur)[:60]))
            tampon.append(sortie.getvalue())
        # après la dernière sortie imprimée du chapitre, aucune comparaison ne révélerait l'exception : elle est un écart
        defauts += [e + " (bloc sans sortie imprimée qui le suive)" for e in exceptions]
    return n_code, defauts


def ecrire_journal(depot, numeros, defauts, total, code):
    """Écrit journal_rejeu.txt à côté du script : date, environnement, écarts, bilan et code de retour."""
    exigences = depot / "requirements.txt"
    noms = [l.split("==")[0].strip() for l in exigences.read_text(encoding="utf-8").splitlines()
            if "==" in l and not l.lstrip().startswith("#")] if exigences.is_file() else []
    lance = ("sur les chapitres " + " ".join(map(str, numeros)) if numeros else
             "sans argument (les vingt chapitres, fiches de fonction et études développées à leur place)")
    lignes = ["Journal du rejeu des blocs de code du livre",
              "Date du rejeu : %s" % datetime.date.today().isoformat(),
              "Script : %s, rangé à la racine du dépôt et dans les sources du livre (dossier PROD), lancé %s"
              % (Path(__file__).name, lance),
              "Dépôt rejoué : dossier %s (classeurs %s/, outils/meca.py), copie jetable en dossier temporaire" % (depot.name, JEUX),
              "", "Environnement : Python %s" % platform.python_version()]
    lignes += ["%s %s" % (n, metadata.version(n)) for n in noms]
    lignes += ["", "Résultat :"] + ["DÉFAUT : " + d for d in defauts]
    lignes += ["%d blocs de code rejoués, %d écart(s)" % (total, len(defauts)), "Code de retour : %d" % code]
    (ICI / "journal_rejeu.txt").write_text("\n".join(lignes) + "\n", encoding="utf-8", newline="\n")


def main():
    numeros = [int(a) for a in sys.argv[1:]]
    if numeros:
        groupes = []
        for n in numeros:
            if n in (17, 18):          # le chapitre 18 poursuit les calculs du 17 : ils se rejouent ensemble
                if [17, 18] not in groupes:
                    groupes.append([17, 18])
            else:
                groupes.append([n])
    else:
        groupes = [[n] for n in range(1, 21) if n not in (17, 18)] + [[17, 18]]
    depot = trouver_depot()
    travail = Path(tempfile.mkdtemp(prefix="rejeu_depot_"))
    shutil.copytree(depot / JEUX, travail / JEUX)
    shutil.copytree(depot / "outils", travail / "outils", ignore=shutil.ignore_patterns("__pycache__", "tests"))
    ancien = Path.cwd()
    os.chdir(travail)
    import matplotlib.pyplot as plt
    total, defauts = 0, []
    for groupe in groupes:
        n_code, d = rejouer(groupe)
        total += n_code
        defauts += d
        plt.close("all")
    os.chdir(ancien)
    shutil.rmtree(travail, ignore_errors=True)
    for d in defauts:
        print("DÉFAUT : " + d)
    print("%d blocs de code rejoués, %d écart(s)" % (total, len(defauts)))
    code = 1 if defauts else 0
    ecrire_journal(depot, numeros, defauts, total, code)
    return code


if __name__ == "__main__":
    sys.exit(main())
