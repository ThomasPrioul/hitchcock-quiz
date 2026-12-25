# AGENTS.md

## Documentation

Utiliser un français naturel et concis.
Dans la prose Markdown, écrire une phrase par ligne source.
Ne pas modifier `README.md` sans accord.

## Fonctionnement

Le moteur générique est un sous-module Git dans `quizator/`.
Consulter le [skill quizator](quizator/.github/skills/quizator/SKILL.md) avant de toucher à son intégration.
L’application Python est dans `src/hitchcock/` et utilise provisoirement le style par défaut du moteur.
Le thème et ses surcharges de libellés sont dans `src/theme/`, tandis que les gabarits des questions générées sont dans `src/hitchcock/question_labels.json`.

`uv run hitchcock extract` lit les exports de `docs/pages wikipedia/`, archive le Wikitext dans `contenu/sources/` et crée les fiches éditables dans `contenu/fiches/`.
Les fiches existantes ne sont remplacées qu’avec `--overwrite-fiches`.
Les métadonnées des films viennent des infobox et les sections retenues servent à vérifier les questions écrites à la main.
Les questions éditoriales sont dans `contenu/questions/` sous forme de blocs JSON.
Chaque question factuelle indique un identifiant `fiche` et un extrait `evidence`.
Réserver `editorial: true` aux questions originales sans affirmation sourcée, comme le jeu de mots.
`uv run hitchcock build` produit le site statique dans `dist/` avec quizator et vérifie les extraits.

## Vérification

```shell
uv run python -m unittest discover -s tests -v
uv run hitchcock extract
uv run hitchcock build
```
