from gestion_notes.classement import classer


def test_premier():
    etudiants = {"Abena": [12, 14], "Carine": [16, 18], "Daouda": [9, 8]}
    assert classer(etudiants)[0] == (1, "Carine", 17)


def test_dernier():
    etudiants = {"Abena": [12, 14], "Carine": [16, 18], "Daouda": [9, 8]}
    assert classer(etudiants)[-1][1] == "Daouda"


def test_ex_aequo_ordre_alphabetique():
    etudiants = {
        "Bella": [13, 13],
        "Abena": [12, 14],
        "Carine": [17, 17],
        "Daouda": [9, 9],
    }

    assert classer(etudiants) == [
        (1, "Carine", 17.0),
        (2, "Abena", 13.0),
        (3, "Bella", 13.0),
        (4, "Daouda", 9.0),
    ]
