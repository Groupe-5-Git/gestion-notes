"""Ligne de commande : python -m gestion_notes donnees/exemple.csv"""

import argparse
import sys

from .classement import classer
from .export import exporter_csv, exporter_json
from .lecture import lire_csv
from .notes import admis, mention
from .stats import ecart, mediane


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="gestion_notes",
        description="Classement d'une promotion",
    )
    parser.add_argument(
        "fichier",
        help="fichier CSV de notes (nom;note1;note2;...)",
    )
    parser.add_argument(
        "--export",
        metavar="FICHIER",
        help="exporter le classement en CSV",
    )
    parser.add_argument(
        "--json",
        metavar="FICHIER",
        help="exporter le classement en JSON",
    )
    parser.add_argument(
        "--tri",
        choices=("nom", "moyenne"),
        default="moyenne",
        help="classer par nom ou par moyenne (par défaut)",
    )
    args = parser.parse_args(argv)

    try:
        etudiants = lire_csv(args.fichier)
    except ValueError as erreur:
        parser.error(str(erreur))

    for nom, notes in list(etudiants.items()):
        if not notes:
            print(
                f"Avertissement : {nom} ne possède aucune note.",
                file=sys.stderr,
            )
            del etudiants[nom]

    lignes = classer(etudiants, tri=args.tri)
    for rang, nom, moy in lignes:
        statut = "Admis" if admis(moy) else "Ajourné"
        print(f"{rang:>3}  {nom:<12} {moy:6.2f}  {mention(moy)}  {statut}")

    moyennes = [moy for _, _, moy in lignes]

    if moyennes:
        moyenne_promotion = sum(moyennes) / len(moyennes)
        taux_reussite = sum(admis(moy) for moy in moyennes) / len(moyennes) * 100

        print("\nStatistiques de la promotion :")
        print(f"Moyenne : {moyenne_promotion:.2f}")
        print(f"Médiane : {mediane(moyennes):.2f}")
        print(f"Écart : {ecart(moyennes):.2f}")
        print(f"Taux de réussite : {taux_reussite:.1f} %")
    else:
        print("\nStatistiques indisponibles : aucun étudiant avec des notes.")
    if args.export:
        exporter_csv(lignes, args.export)
        print(f"Classement exporté dans {args.export}")

    if args.json:
        exporter_json(lignes, args.json)
        print(f"Classement exporté dans {args.json}")


if __name__ == "__main__":
    main()
