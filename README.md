# gestion-notes

Petit outil en Python qui calcule les moyennes, les mentions et le classement d'une promotion à partir d'un fichier CSV.

C'est le dépôt de départ du TP final du cours « Versionning avec Git et GitHub » (Bachelor 3, KEYCE). Le code est volontairement simple : ce qui compte dans ce TP, c'est la façon dont votre équipe le fait évoluer avec Git et GitHub.

## Site du projet

Le site du projet, généré automatiquement à partir des versions et des commits :
https://groupe-5-git.github.io/gestion-notes/

## Installation

Python 3.10 ou plus récent est nécessaire. Vérifiez avec `python --version`
(ou `python3 --version` sous Linux et macOS).

### Windows

Dans PowerShell :

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Si PowerShell refuse d'activer l'environnement, utilisez l'invite de commandes
(`cmd`) avec `.venv\Scripts\activate.bat`, ou Git Bash avec
`source .venv/Scripts/activate`.

### Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Utilisation

```bash
python -m gestion_notes donnees/exemple.csv
python -m gestion_notes donnees/exemple.csv --export classement.csv
python -m gestion_notes donnees/exemple.csv --json classement.json
python -m gestion_notes donnees/exemple.csv --tri nom
```

| Option | Effet |
|---|---|
| `--export FICHIER` | exporte le classement au format CSV |
| `--json FICHIER` | exporte le classement au format JSON |
| `--tri {nom,moyenne}` | classe par nom ou par moyenne (par défaut) |

### Exemple de sortie

```text
  1  Carine        17.00  Très bien  Admis
  2  Emmanuel      15.00  Bien  Admis
  3  Abena         13.00  Assez bien  Admis
  4  Bella         13.00  Assez bien  Admis
  5  Fanta         11.00  Passable  Admis
  6  Daouda         9.33  Ajourné  Ajourné

Statistiques de la promotion :
Moyenne : 13.05
Médiane : 13.00
Écart : 7.67
Taux de réussite : 83.3 %
```

Les colonnes sont : le rang, le nom, la moyenne, la mention, puis le statut
(`Admis` ou `Ajourné`). Un étudiant ajourné a donc « Ajourné » à la fois comme
mention et comme statut.

### Exemple d'export JSON

```json
[
  {
    "rang": 1,
    "nom": "Carine",
    "moyenne": 17.0,
    "mention": "Très bien"
  }
]
```

## Tests

```bash
pytest
ruff check .
```

## Organisation du dépôt

| Dossier | Contenu |
|---|---|
| `gestion_notes/` | le code (notes, classement, statistiques, lecture et export CSV) |
| `tests/` | les tests pytest |
| `donnees/` | un fichier de notes d'exemple |
| `site/` | le modèle de la page GitHub Pages du projet |
| `outils/` | création des labels, milestones et issues ; génération du site |

## Pour l'équipe

1. Complétez `EQUIPE.md`.
2. Créez les labels, milestones et issues : `python outils/initialiser_github.py --repo <organisation>/<depot>`.
3. Lisez l'énoncé du TP : les règles de branches, de commits et de revue y sont décrites.

## Test GitHub Actions
Modification effectuee pour verifier le workflow CI.
