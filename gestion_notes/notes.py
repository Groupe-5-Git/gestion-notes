"""Calcul des moyennes et des mentions."""


def moyenne(notes, coefficients=None):
    """Calcule la moyenne simple ou ponderee des notes."""
    if not notes:
        raise ValueError(
            "Impossible de calculer la moyenne sans notes."
        )
    if coefficients is None:
        return round(sum(notes) / len(notes), 2)
    if len(notes) != len(coefficients):
        raise ValueError(
            "Il faut autant de coefficients que de notes."
        )
    if any(c < 0 for c in coefficients):
        raise ValueError(
            "Les coefficients ne peuvent pas être négatifs."
        )
    total = sum(coefficients)
    if total == 0:
        raise ValueError(
            "La somme des coefficients ne peut pas être nulle."
        )
    return round(
        sum(n * c for n, c in zip(notes, coefficients, strict=True))
        / total,
        2,
    )


def mention(m):
    """Mention correspondant a une moyenne sur 20."""
    if m < 10:
        return "Ajourné"
    if m < 12:
        return "Passable"
    if m < 14:
        return "Assez bien"
    if m < 16:
        return "Bien"
    if m < 18:
        return "Très bien"
    return "Excellent"


def admis(m):
    """Un étudiant est admis à partir de 10 de moyenne."""
    return m >= 10

