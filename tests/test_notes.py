import pytest  # type: ignore

from gestion_notes.notes import admis, mention, moyenne, moyenne_ponderee  # type: ignore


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
    # (10*1 + 15*3) / 4 = 13.75
    assert moyenne_ponderee([10, 15], [1, 3]) == 13.75


def test_moyenne_ponderee_coefficients_egaux():
    notes = [8, 12, 16]
    assert moyenne_ponderee(notes, [2, 2, 2]) == moyenne(notes)


def test_moyenne_ponderee_arrondie():
    assert moyenne_ponderee([10, 11], [1, 2]) == 10.67


def test_moyenne_ponderee_vide():
    with pytest.raises(ValueError):
        moyenne_ponderee([], [])


def test_moyenne_ponderee_tailles_differentes():
    with pytest.raises(ValueError):
        moyenne_ponderee([10, 12], [1])


def test_moyenne_ponderee_coefficient_negatif():
    with pytest.raises(ValueError):
        moyenne_ponderee([10, 12], [1, -1])


def test_moyenne_ponderee_somme_nulle():
    with pytest.raises(ValueError):
        moyenne_ponderee([10, 12], [0, 0])


def test_mention_excellent():
    assert mention(18) == "Excellent"
    assert mention(20) == "Excellent"
    assert mention(17.99) == "Très bien"
