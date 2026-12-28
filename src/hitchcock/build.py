import json
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from random import Random

from quizator import build_site, json_blocks, load_credits, normal

from .corpus import LICENSE, Entry, Film, load_entries, slug
from .paths import CONTENT, DIST, MEDIA, SOURCES, THEME


def distractors(values: Iterable[str], excluded: Iterable[str]) -> list[str]:
    seen = {normal(value) for value in excluded}
    result = []
    for value in values:
        key = normal(value)
        if key not in seen:
            result.append(value)
            seen.add(key)
    return result


def source_for(entry: Entry, evidence: str) -> dict[str, str]:
    if not evidence.strip() or normal(evidence) not in normal(entry.text):
        raise ValueError(f"{entry.path.name} : extrait introuvable : {evidence!r}")
    return {"title": entry.title, "excerpt": evidence, "url": entry.url, "document": entry.document}


def generated_questions(entries: Iterable[Entry], labels: dict) -> list[dict]:
    films = [(entry, entry.film) for entry in entries if entry.film is not None]
    actors = [actor for _, film in films for actor in film.actors]
    actor_films: dict[str, list[tuple[Entry, Film, str]]] = {}
    for entry, film in films:
        for actor in film.actors:
            appearances = actor_films.setdefault(normal(actor), [])
            if not any(previous.id == entry.id for previous, _, _ in appearances):
                appearances.append((entry, film, actor))
    genres = [genre for _, film in films for genre in film.genres]
    genre_counts = Counter(map(normal, genres))
    titles = [film.title for _, film in films]
    originals = [film.original_title for _, film in films]
    years = sorted({film.year for _, film in films})
    questions = []
    for entry, film in films:
        context = f"{film.title} ({film.year})"
        genre = min(film.genres, key=lambda value: genre_counts[normal(value)])
        nearby_years = sorted(years, key=lambda year: (abs(year - film.year), year))
        cases = [
            ("annee", str(film.year), map(str, nearby_years[:4]), [str(film.year)]),
            ("acteurs", film.actors[0], actors, film.actors),
            ("genres", genre, genres, film.genres),
        ]
        if normal(film.title) != normal(film.original_title):
            cases.extend([
                ("vo", film.original_title, originals, [film.original_title, film.title]),
                ("fr", film.title, titles, [film.title, film.original_title]),
            ])
        for kind, answer, pool, excluded in cases:
            question_id = f"{kind}-{entry.id}"
            options = distractors(pool, excluded)
            if len(options) < 3:
                raise ValueError(f"{question_id} : trois distracteurs distincts sont requis")
            choices = [answer, *Random(question_id).sample(options, 3)]
            fields = {"title": film.title, "original": film.original_title, "answer": answer}
            questions.append({
                "id": question_id,
                "category": labels[kind]["category"],
                "question": labels[kind]["question"].format(**fields),
                "choices": choices,
                "answer": answer,
                "explanation": labels[kind]["explanation"].format(**fields),
                "context": context,
                **({"context_before_answer": film.title} if normal(film.title) != normal(answer) else {}),
                "sources": [source_for(entry, answer)],
            })
        for index, actor in enumerate(film.actors[1:], start=1):
            question_id = f"acteur-secondaire-{entry.id}-{index}-{slug(actor)}"
            options = distractors(actors, film.actors)
            if len(options) < 3:
                raise ValueError(f"{question_id} : trois distracteurs distincts sont requis")
            choices = [actor, *Random(question_id).sample(options, 3)]
            fields = {"title": film.title, "answer": actor}
            questions.append({
                "id": question_id,
                "category": labels["acteurs_secondaires"]["category"],
                "question": labels["acteurs_secondaires"]["question"].format(**fields),
                "choices": choices,
                "answer": actor,
                "explanation": labels["acteurs_secondaires"]["explanation"].format(**fields),
                "context": context,
                "sources": [source_for(entry, actor)],
            })
    for appearances in actor_films.values():
        if len(appearances) < 2:
            continue
        actor = appearances[0][2]
        count = len(appearances)
        count_id = f"acteur-nombre-{slug(actor)}"
        count_options = distractors(map(str, range(1, len(films) + 1)), [str(count)])
        if len(count_options) < 3:
            raise ValueError(f"{count_id} : trois distracteurs distincts sont requis")
        questions.append({
            "id": count_id,
            "category": labels["acteurs_recurrents_nombre"]["category"],
            "question": labels["acteurs_recurrents_nombre"]["question"].format(actor=actor),
            "choices": [str(count), *Random(count_id).sample(count_options, 3)],
            "answer": str(count),
            "explanation": labels["acteurs_recurrents_nombre"]["explanation"].format(
                actor=actor, answer=count,
            ),
            "context": f"Filmographie d’Alfred Hitchcock · {actor}",
            "sources": [
                source_for(appearance, appearance_actor)
                for appearance, _, appearance_actor in appearances
            ],
        })
        films_id = f"acteur-autres-films-{slug(actor)}"
        film_options = distractors(titles, [film.title for _, film, _ in appearances])
        if len(film_options) < 3:
            raise ValueError(f"{films_id} : trois distracteurs distincts sont requis")
        answer_film = appearances[1][1]
        choices = [answer_film.title, *Random(films_id).sample(film_options, 3)]
        questions.append({
            "id": films_id,
            "category": labels["acteurs_recurrents_films"]["category"],
            "question": labels["acteurs_recurrents_films"]["question"].format(actor=actor),
            "choices": choices,
            "answer": answer_film.title,
            "explanation": labels["acteurs_recurrents_films"]["explanation"].format(
                actor=actor, answer=answer_film.title,
            ),
            "context": f"Filmographie d’Alfred Hitchcock · {actor}",
            "sources": [
                source_for(appearance, appearance_actor)
                for appearance, _, appearance_actor in appearances
            ],
        })
    return questions


def authored_questions(entries: dict[str, Entry], content_dir: Path) -> list[dict]:
    questions = []
    for path in sorted((content_dir / "questions").glob("*.md")):
        for block in json_blocks(path.read_text("utf-8")):
            for item in block if isinstance(block, list) else [block]:
                if not isinstance(item, dict):
                    raise ValueError(f"{path.name} : question JSON invalide")
                question = item.copy()
                key = question.pop("fiche", None)
                evidence = question.pop("evidence", None)
                editorial = question.pop("editorial", False)
                label = question.get("id")
                if editorial is True and key is None and evidence is None:
                    questions.append(question)
                    continue
                if editorial is not False or not isinstance(key, str) or key not in entries:
                    raise ValueError(f"{path.name} · {label} : fiche de référence invalide")
                if not isinstance(evidence, str) or not evidence.strip():
                    raise ValueError(f"{path.name} · {label} : extrait justificatif requis")
                entry = entries[key]
                question["context"] = f"{entry.title} ({entry.film.year})" if entry.film else entry.title
                answer = question.get("answer")
                answers = answer if isinstance(answer, list) else [answer]
                if all(isinstance(answer, str) and normal(entry.title) != normal(answer) for answer in answers):
                    question["context_before_answer"] = entry.title
                question["sources"] = [source_for(entry, evidence)]
                questions.append(question)
    return questions


def build(
    source_dir: Path = SOURCES, content_dir: Path = CONTENT, output_dir: Path = DIST,
) -> None:
    entries = load_entries(source_dir, content_dir)
    labels = json.loads((Path(__file__).with_name("question_labels.json")).read_text("utf-8"))
    questions = generated_questions(entries.values(), labels) + authored_questions(entries, content_dir)
    credits = load_credits(MEDIA)
    files: dict[str, Path | str] = {entry.document: entry.path for entry in entries.values()}
    for entry in entries.values():
        files[f"sources/{entry.id}.md"] = content_dir / "sources" / f"{entry.id}.md"
    text = "# Sources et licences\n\n"
    text += f"Fiches adaptées de Wikipédia par simplification du Wikitext, sous licence [CC BY-SA 4.0]({LICENSE}).\n"
    text += "Chaque fiche renvoie vers l’article, avec son historique des contributions, et vers l’export utilisé.\n\n"
    text += "".join(
        f"- [{entry.title}]({entry.url}) — [fiche locale]({entry.document})\n"
        for entry in entries.values()
    )
    if credits:
        text += "\n## Images\n\n" + "".join(
            f"- [{image['file']}]({image['source']}) — {image['author']} — {image['license']}"
            + (f" ([licence]({image['license_url']}))" if image.get("license_url") else "") + "\n"
            for image in credits.values()
        )
    files["credits.md"] = text
    build_site(THEME, output_dir, questions, credits, MEDIA, files)
    print(f"Site prêt : {sum(entry.film is not None for entry in entries.values())} films, {len(questions)} questions.")
