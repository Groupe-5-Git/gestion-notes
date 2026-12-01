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
def test_tri_par_nom():
    etudiants = {
        "Carine": [17],
        "Bella": [13],
        "Abena": [15],
    }
    assert classer(etudiants, tri="nom") == [
        (1, "Abena", 15.0),
        (2, "Bella", 13.0),
        (3, "Carine", 17.0),
    ]


def test_tri_par_moyenne():
    etudiants = {
        "Bella": [13],
        "Abena": [15],
        "Carine": [17],
    }
    assert classer(etudiants, tri="moyenne") == [
        (1, "Carine", 17.0),
        (2, "Abena", 15.0),
        (3, "Bella", 13.0),
    ]


def test_tri_par_defaut():
    etudiants = {
        "Abena": [12],
        "Carine": [17],
    }
    assert classer(etudiants) == classer(
        etudiants, tri="moyenne"
    )
