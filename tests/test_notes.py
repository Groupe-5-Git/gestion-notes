import pytest

from gestion_notes.notes import admis, mention, moyenne


def test_moyenne_simple():
    assert moyenne([10, 12, 14]) == 12


def test_mentions():
    assert mention(8) == "Ajourné"
    assert mention(11) == "Passable"
    assert mention(13) == "Assez bien"
    assert mention(15) == "Bien"
    assert mention(17.5) == "Très bien"


def test_admis():
    assert admis(10)
    assert not admis(9.99)


def test_moyenne_vide():
    with pytest.raises(ValueError):
        moyenne([])


def test_moyenne_ponderee():
    assert moyenne([10, 15], [1, 3]) == 13.75


def test_moyenne_ponderee_coefficients_egaux():
    notes = [8, 12, 16]
    assert moyenne(notes, [2, 2, 2]) == moyenne(notes)


def test_moyenne_ponderee_arrondie():
    assert moyenne([10, 11], [1, 2]) == 10.67


def test_moyenne_ponderee_vide():
    with pytest.raises(ValueError):
        moyenne([], [])


def test_moyenne_ponderee_tailles_differentes():
    with pytest.raises(ValueError):
        moyenne([10, 12], [1])


def test_moyenne_ponderee_coefficient_negatif():
    with pytest.raises(ValueError):
        moyenne([10, 12], [1, -1])


def test_moyenne_ponderee_somme_nulle():
    with pytest.raises(ValueError):
        moyenne([10, 12], [0, 0])


def test_moyenne_ponderee_coefficient_nul():
    assert moyenne([10, 15], [0, 1]) == 15


def test_mention_excellent():
    assert mention(17.99) == "Très bien"
    assert mention(18) == "Excellent"
    assert mention(19) == "Excellent"
    assert mention(20) == "Excellent"
