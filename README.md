# Hitchcock Cards

Un quiz en français sur Alfred Hitchcock et 33 de ses films, jouable hors ligne après le premier chargement.
Choisissez un thème : titres, années de sortie, distribution, genres, intrigues, dénouements, tournages, anecdotes, biographie ou jeu de mots.
Le thème « Dénouements » révèle la fin de certains films et fait aussi partie du parcours « Toutes les questions ».

## Jouer en local

Avec [uv](https://docs.astral.sh/uv/) installé, lancez ces commandes à la racine du dépôt :

```shell
git submodule update --init
uv run hitchcock extract
uv run hitchcock build
uv run python -m http.server 8765 --directory dist
```

Ouvrez <http://localhost:8765>.
Le quiz utilise les exports de Wikipédia fournis dans le dépôt et ne télécharge aucune image de film.
Les crédits de chaque article sont accessibles depuis les options.
