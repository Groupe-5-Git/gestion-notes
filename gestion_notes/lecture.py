"""Lecture d'un fichier de notes au format CSV.

Format attendu : une ligne par étudiant, séparateur point-virgule,
le nom puis les notes sur 20. Exemple : « Abena;12;14;15 ».
"""
import csv


def lire_csv(chemin):
    """Renvoie un dictionnaire {nom: [notes]}."""
    etudiants = {}

    with open(chemin, encoding="utf-8", newline="") as f:
        for ligne in csv.reader(f, delimiter=";"):
            if not ligne or ligne[0].startswith("#"):
                continue

            nom, *notes = ligne
            nom = nom.strip()
            notes_valides = []

            for n in notes:
                if not n.strip():
                    continue

                note = float(n.replace(",", "."))

                if not 0 <= note <= 20:
                    raise ValueError(
                        f"Note invalide pour {nom} : {note}. "
                        "La note doit être comprise entre 0 et 20."
                    )

                notes_valides.append(note)

            etudiants[nom] = notes_valides

    return etudiants
