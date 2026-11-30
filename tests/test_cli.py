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
