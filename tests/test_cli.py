from pathlib import Path

import pytest

from gestion_notes.__main__ import main


def test_cli_etudiant_sans_notes(tmp_path, monkeypatch, capsys):
    fichier = tmp_path / "notes.csv"
    contenu = Path("donnees/exemple.csv").read_text(encoding="utf-8")
    fichier.write_text(
        contenu.rstrip() + "\nGaston;\n",
        encoding="utf-8",
    )

    monkeypatch.setattr("sys.argv", ["gestion_notes", str(fichier)])

    main()

    sortie = capsys.readouterr()
    messages = sortie.out + sortie.err

    assert "Gaston" in messages
    assert "avertissement" in messages.lower()
    assert "Abena" in sortie.out


def test_cli_tri_nom(tmp_path, capsys):
    fichier = tmp_path / "notes.csv"
    fichier.write_text(
        "Carine;17\nBella;13\nAbena;15\n",
        encoding="utf-8",
    )

    main([str(fichier), "--tri", "nom"])
    sortie = capsys.readouterr().out
    noms = [
        ligne.split()[1]
        for ligne in sortie.splitlines()
        if ligne.strip() and ligne.split()[0].isdigit()
    ]

    assert noms == ["Abena", "Bella", "Carine"]


def test_cli_tri_moyenne(tmp_path, capsys):
    fichier = tmp_path / "notes.csv"
    fichier.write_text(
        "Bella;13\nCarine;17\nAbena;15\n",
        encoding="utf-8",
    )

    main([str(fichier), "--tri", "moyenne"])
    sortie = capsys.readouterr().out
    noms = [
        ligne.split()[1]
        for ligne in sortie.splitlines()
        if ligne.strip() and ligne.split()[0].isdigit()
    ]

    assert noms == ["Carine", "Abena", "Bella"]


def test_cli_affiche_statistiques_promotion(monkeypatch, capsys):
    monkeypatch.setattr(
        "gestion_notes.__main__.lire_csv",
        lambda _fichier: {
            "Abena": [8],
            "Bella": [12],
            "Carine": [18],
        },
    )

    main(["notes.csv"])
    sortie = capsys.readouterr().out

    assert "Moyenne : 12.67" in sortie
    assert "Médiane : 12.00" in sortie
    assert "Écart : 10.00" in sortie
    assert "Taux de réussite : 66.7 %" in sortie


def test_cli_note_invalide(tmp_path, capsys):
    fichier = tmp_path / "notes.csv"
    fichier.write_text(
        "Abena;15\nBella;25\n",
        encoding="utf-8",
    )

    with pytest.raises(SystemExit) as erreur:
        main([str(fichier)])

    sortie = capsys.readouterr()

    assert erreur.value.code == 2
    assert "Note invalide" in sortie.err
    assert "Bella" in sortie.err
    assert "25" in sortie.err
    assert sortie.out == ""
