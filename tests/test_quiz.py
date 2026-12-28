import json
import shutil
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from quizator import normal

from hitchcock.build import authored_questions, build
from hitchcock.corpus import extract, load_entries, slug
from hitchcock.paths import CONTENT, SOURCES


class HitchcockQuizTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.content = Path(work.name) / "contenu"
        cls.dist = Path(work.name) / "dist"
        shutil.copytree(CONTENT / "questions", cls.content / "questions")
        extract(SOURCES, cls.content)
        cls.entries = load_entries(SOURCES, cls.content)

    def test_extract_real_infobox_variants(self):
        films = {key: entry.film for key, entry in self.entries.items() if entry.film is not None}
        self.assertEqual(len(films), 33)
        self.assertIsNone(self.entries["alfred-hitchcock"].film)
        self.assertEqual(films["rebecca-film-1940"].original_title, "Rebecca")
        self.assertEqual(films["le-rideau-dechire"].year, 1966)
        self.assertEqual(films["la-loi-du-silence"].original_title, "I Confess")
        self.assertIn("Louise Latham", films["pas-de-printemps-pour-marnie"].actors)
        self.assertEqual(films["joies-matrimoniales"].genres, ["Comédie romantique", "Comédie de remariage"])
        self.assertTrue(self.entries["mais-qui-a-tue-harry"].url.endswith("Mais_qui_a_tu%C3%A9_Harry_%3F"))

    def test_extract_preserves_existing_editorial_changes(self):
        path = self.content / "fiches" / "la-corde.md"
        original = path.read_text("utf-8")
        self.addCleanup(path.write_text, original, "utf-8")
        edited = original + "\n## Complément éditorial\n"
        path.write_text(edited, "utf-8")
        extract(SOURCES, self.content)
        self.assertEqual(path.read_text("utf-8"), edited)

    def test_build_uses_all_films_and_bundles_offline_sources(self):
        build(SOURCES, self.content, self.dist)
        data = json.loads((self.dist / "data.json").read_text("utf-8"))
        questions = {item["id"]: item for item in data["questions"]}
        self.assertEqual(len(questions), len(data["questions"]))
        self.assertEqual(data["images"], {})
        self.assertEqual(questions["hitchcock-jeu-de-mots"]["answer"], "démange bite")
        self.assertEqual(questions["psychose-sort-mere"]["category"], "Dénouements")
        self.assertTrue(any(item["category"] == "Tournages" for item in questions.values()))
        self.assertTrue(any(item["category"] == "Anecdotes" for item in questions.values()))
        self.assertTrue(any(item["category"] == "Biographie" for item in questions.values()))
        self.assertEqual(
            questions["genres-la-corde"]["question"],
            "Quel est le genre cinématographique de « La Corde » ?",
        )
        self.assertEqual(
            questions["acteurs-la-corde"]["question"],
            "Qui joue le rôle principal dans « La Corde » ?",
        )
        self.assertEqual(questions["genres-la-corde"]["context_before_answer"], "La Corde")
        self.assertNotIn("context_before_answer", questions["fr-la-corde"])
        self.assertEqual(questions["psychose-identite-marion"]["context_before_answer"], "Psychose")
        self.assertTrue((self.dist / "badges.css").is_file())
        self.assertIn('href="./badges.css"', (self.dist / "index.html").read_text("utf-8"))
        self.assertEqual(questions["hitchcock-intertitres"]["answer"], "Auteur et graphiste d’intertitres")
        self.assertEqual(questions["hitchcock-jardin-du-plaisir"]["answer"], "Le Jardin du plaisir")
        self.assertEqual(questions["hitchcock-murnau"]["answer"], "Friedrich Wilhelm Murnau")
        self.assertEqual(questions["hitchcock-chantage-parlant"]["answer"], "Chantage")

        actor_counts = Counter(
            normal(actor)
            for entry in self.entries.values()
            if entry.film is not None
            for actor in entry.film.actors
        )
        recurring_actors = {
            normal(actor): actor
            for entry in self.entries.values()
            if entry.film is not None
            for actor in entry.film.actors
            if actor_counts[normal(actor)] > 1
        }
        for actor_key, actor in recurring_actors.items():
            with self.subTest(actor=actor):
                count_question = questions[f"acteur-nombre-{slug(actor)}"]
                films_question = questions[f"acteur-autres-films-{slug(actor)}"]
                self.assertEqual(count_question["answer"], str(actor_counts[actor_key]))
                self.assertEqual(len(count_question["sources"]), actor_counts[actor_key])
                self.assertEqual(len(films_question["choices"]), 4)
                self.assertIn(films_question["answer"], films_question["choices"])
                self.assertEqual(
                    sum(
                        choice in {
                            entry.film.title
                            for entry in self.entries.values()
                            if entry.film is not None
                            and any(normal(name) == actor_key for name in entry.film.actors)
                        }
                        for choice in films_question["choices"]
                    ),
                    1,
                )

        for key, entry in self.entries.items():
            if entry.film is None:
                continue
            with self.subTest(film=key):
                for kind, accepted in (
                    ("annee", [str(entry.film.year)]),
                    ("acteurs", entry.film.actors),
                    ("genres", entry.film.genres),
                ):
                    item = questions[f"{kind}-{key}"]
                    self.assertEqual(set(map(normal, item["choices"])) & set(map(normal, accepted)),
                                     {normal(item["answer"])})
                for index, actor in enumerate(entry.film.actors[1:], start=1):
                    cast_question = questions[
                        f"acteur-secondaire-{key}-{index}-{slug(actor)}"
                    ]
                    self.assertEqual(cast_question["answer"], actor)
                translated = normal(entry.film.title) != normal(entry.film.original_title)
                self.assertEqual(f"vo-{key}" in questions, translated)
                self.assertEqual(f"fr-{key}" in questions, translated)
        worker = (self.dist / "service-worker.js").read_text("utf-8")
        for item in questions.values():
            for source in item.get("sources", []):
                document = source["document"]
                self.assertTrue((self.dist / document).is_file())
                self.assertIn(f'"./{document}"', worker)

    def test_authored_question_rejects_missing_evidence(self):
        with TemporaryDirectory() as work:
            question_dir = Path(work) / "questions"
            question_dir.mkdir()
            (question_dir / "incorrecte.md").write_text(
                '```json\n{"id":"incorrecte","fiche":"la-corde","evidence":"extrait absent 123"}\n```\n',
                "utf-8",
            )
            with self.assertRaisesRegex(ValueError, "extrait introuvable"):
                authored_questions(self.entries, Path(work))


if __name__ == "__main__":
    unittest.main()
