import pytest

from gestion_notes.lecture import lire_csv


def test_lecture(tmp_path):
    fichier = tmp_path / "notes.csv"
    fichier.write_text("# nom;notes\nAbena;12;14,5\nBella;10\n", encoding="utf-8")
    assert lire_csv(fichier) == {"Abena": [12.0, 14.5], "Bella": [10.0]}

@pytest.mark.parametrize("note", [-5, 25, -0.01, 20.01])
def test_lecture_note_invalide(tmp_path, note):
    fichier = tmp_path / "notes.csv"
    fichier.write_text(
        f"Abena;{note}\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        lire_csv(fichier)


def test_lecture_notes_limites(tmp_path):
    fichier = tmp_path / "notes.csv"
    fichier.write_text(
        "Abena;0;20\n",
        encoding="utf-8",
    )

    assert lire_csv(fichier) == {"Abena": [0.0, 20.0]}
