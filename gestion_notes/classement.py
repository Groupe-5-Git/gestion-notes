"""Classement des étudiants par moyenne."""
from .notes import moyenne


def classer(etudiants, tri="moyenne"):
    """Renvoie (rang, nom, moyenne), selon le tri demandé.

    Par défaut, trie par moyenne décroissante, puis par ordre alphabétique
    en cas d'égalité. Avec tri="nom", trie par ordre alphabétique.
    """
    lignes = [(nom, moyenne(notes)) for nom, notes in etudiants.items()]

    if tri == "nom":
        lignes.sort(key=lambda ligne: ligne[0])
    elif tri == "moyenne":
        lignes.sort(key=lambda ligne: (-ligne[1], ligne[0]))
    else:
        raise ValueError("Le tri doit être 'nom' ou 'moyenne'.")

    return [
        (rang, nom, moy)
        for rang, (nom, moy) in enumerate(lignes, start=1)
    ]
