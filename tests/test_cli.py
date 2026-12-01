from pathlib import Path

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
    noms = [ligne.split()[1] for ligne in sortie.splitlines()]

    assert noms == ["Abena", "Bella", "Carine"]


def test_cli_tri_moyenne(tmp_path, capsys):
    fichier = tmp_path / "notes.csv"
    fichier.write_text(
        "Bella;13\nCarine;17\nAbena;15\n",
        encoding="utf-8",
    )

    main([str(fichier), "--tri", "moyenne"])
    sortie = capsys.readouterr().out
    noms = [ligne.split()[1] for ligne in sortie.splitlines()]

    assert noms == ["Carine", "Abena", "Bella"]
