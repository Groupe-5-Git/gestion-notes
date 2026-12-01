# Contribuer à gestion-notes

## Branches et workflow

- develop : intégration du travail de l'équipe.
- feature/<numero>-<sujet> : nouvelle fonctionnalité.
- fix/<numero>-<sujet> : correction de bug.
- release/<version> : préparation d'une version.
- hotfix/<version> : correction de production depuis main.
- Pas de push direct sur main/develop ni de force-push partagé.

## Commits et pull requests

- Commits atomiques au format type(scope): description.
- Exemple : fix(notes): corriger la moyenne vide.
- Avant revue : git rebase -i develop.
- PR ordinaire vers develop, avec Closes #numero.
- Au moins une revue argumentée et une CI verte.
- Déclarer l'utilisation de l'IA dans la PR.
- Ne jamais commiter de secret ou de fichier généré.

## Activation des hooks

Chaque membre exécute :

git config core.hooksPath .githooks

## Validation avant publication

python -m pytest -q
ruff check .