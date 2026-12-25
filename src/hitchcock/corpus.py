import json
import re
import unicodedata
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from urllib.parse import quote

import wikitextparser as wtp
from quizator import fenced, json_blocks, write_text

from .paths import CONTENT, SOURCES

LICENSE = "https://creativecommons.org/licenses/by-sa/4.0/"
BIOGRAPHY = "Alfred_Hitchcock"
ARTICLE_NAMES = {"Mais_qui_a_tué_Harry__": "Mais_qui_a_tué_Harry_?"}
GENRES = {
    "film dramatique": "Drame",
    "film d’espionnage": "Espionnage",
    "film policier": "Policier",
}


@dataclass(frozen=True)
class Film:
    title: str
    original_title: str
    year: int
    actors: list[str]
    genres: list[str]


@dataclass(frozen=True)
class Entry:
    id: str
    title: str
    url: str
    path: Path
    text: str
    film: Film | None

    @property
    def document(self) -> str:
        return f"fiches/{self.path.name}"


def slug(value: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")


def article(page: Path) -> str:
    return "https://fr.wikipedia.org/wiki/" + quote(ARTICLE_NAMES.get(page.stem, page.stem))


def render_template(template: wtp.Template) -> str:
    name = template.name.strip().casefold()
    args = {arg.name.strip(): arg.value.strip() for arg in template.arguments}
    if name in {"lang", "langue"}:
        return readable(args.get("texte") or args.get("2", ""))
    if name == "lien":
        return readable(args.get("texte") or args.get("fr") or args.get("1") or args.get("trad", ""))
    if name in {"date", "date-", "citation", "unité", "nobr"}:
        return " ".join(readable(value) for key, value in args.items() if key.isdigit())
    if name in {"mme", "m.", "dr", "1er", "1re", ","}:
        return {"mme": "Mme", "m.": "M.", "dr": "Dr"}.get(name, name)
    return str(template)


def readable(value: str) -> str:
    parsed = wtp.parse(re.sub(r"<br\s*/?>", "\n", value, flags=re.I))
    for tag in reversed(parsed.get_tags("ref")):
        tag.string = ""
    for link in reversed(parsed.wikilinks):
        if link.target.split(":", 1)[0].casefold() in {"fichier", "image", "file", "catégorie"}:
            link.string = ""
    text = parsed.plain_text(replace_templates=render_template, replace_parser_functions=False)
    text = re.sub(r"(?m)^(\*+)[ \t]*", lambda match: "  " * (len(match[1]) - 1) + "- ", text)
    return unescape(text).strip()


def infobox(wiki: wtp.WikiText, name: str, page: Path) -> dict[str, str]:
    matches = [item for item in wiki.templates if item.name.strip().casefold() == name]
    if len(matches) != 1:
        raise ValueError(f"{page.name} : une infobox « {name} » est requise")
    return {arg.name.strip(): arg.value.strip() for arg in matches[0].arguments}


def genre_list(raw: str) -> list[str]:
    text = readable(raw)
    parts = re.split(r"[\n,()]+", text)
    return list(dict.fromkeys(
        GENRES.get(key, key[0].upper() + key[1:])
        for part in parts if (key := part.strip().lower().replace("'", "’"))
    ))


def film_metadata(wiki: wtp.WikiText, page: Path) -> dict:
    fields = infobox(wiki, "infobox cinéma (film)", page)
    year = readable(fields.get("année de sortie") or fields.get("sortie", ""))
    if not re.fullmatch(r"[0-9]{4}", year):
        raise ValueError(f"{page.name} : année de sortie invalide : {year!r}")
    title = readable(fields.get("titre", ""))
    original = readable(fields.get("titre original", ""))
    if not original and page.stem == "Rebecca_(film,_1940)" and title == "Rebecca":
        original = title
    return {
        "title": title,
        "original_title": original,
        "year": int(year),
        "actors": readable(fields.get("acteur", "")).splitlines(),
        "genres": genre_list(fields.get("genre", "")),
    }


def validate_film(info: dict, path: Path) -> Film:
    def text(key: str) -> str:
        value = info.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{path.name} : champ {key} manquant")
        return value.strip()

    def items(key: str) -> list[str]:
        value = info.get(key)
        if not isinstance(value, list) or not value or not all(isinstance(item, str) and item.strip() for item in value):
            raise ValueError(f"{path.name} : liste {key} invalide")
        return [item.strip() for item in value]

    year = info.get("year")
    if type(year) is not int or not 1900 <= year <= 1999:
        raise ValueError(f"{path.name} : année de sortie invalide")
    return Film(text("title"), text("original_title"), year, items("actors"), items("genres"))


def sections(wiki: wtp.WikiText, *, biography: bool) -> str:
    ignored = {"notes", "notes et références", "références", "voir aussi", "annexes", "liens externes", "galerie",
               "galerie de photos", "articles connexes", "article connexe", "bibliographie", "vidéographie"}
    result = []
    for section in wiki.get_sections(level=2):
        title = (section.title or "").strip()
        if title.casefold() in ignored or (biography and title != "Biographie"):
            continue
        heading = re.compile(r"(?m)^(={3,6})[ \t]*(.+?)[ \t]*\1[ \t]*$")
        body = heading.sub(lambda match: "#" * len(match[1]) + " " + readable(match[2]), readable(section.contents))
        if body:
            result.append(f"## {title}\n\n{body}\n")
    return "\n".join(result)


def pages(source_dir: Path) -> dict[str, Path]:
    result: dict[str, Path] = {}
    for page in sorted(source_dir.glob("*.wikitext")):
        key = slug(page.stem)
        if not key or key in result:
            raise ValueError(f"Nom d’export ambigu : {page.name}")
        result[key] = page
    if slug(BIOGRAPHY) not in result or len(result) < 2:
        raise ValueError(f"Biographie et exports de films requis dans {source_dir}")
    return result


def extract(source_dir: Path = SOURCES, content_dir: Path = CONTENT, overwrite: bool = False) -> None:
    exports = pages(source_dir)
    updated = 0
    for key, page in exports.items():
        raw = page.read_bytes().decode("utf-8-sig")
        credit = f"[Contributeurs de Wikipédia]({article(page)}) · [CC BY-SA 4.0]({LICENSE})"
        path = content_dir / "fiches" / f"{key}.md"
        if overwrite or not path.exists():
            wiki = wtp.parse(raw)
            biography = page.stem == BIOGRAPHY
            info = {"title": "Alfred Hitchcock"} if biography else film_metadata(wiki, page)
            if not biography:
                validate_film(info, path)
            text = f"# {info['title']}\n\n" + fenced(json.dumps(info, ensure_ascii=False, indent=2), "json")
            text += f"\n{credit} · [Export fourni](../sources/{key}.md)\n\n"
            text += "Texte adapté : mise en forme simplifiée et sections sélectionnées.\n\n"
            text += sections(wiki, biography=biography)
            write_text(path, text)
            updated += 1
        archive = f"# {page.stem.replace('_', ' ')}\n\n{credit}\n\n"
        archive += "Export fourni, révision exacte inconnue.\n\n" + fenced(raw, "wikitext")
        write_text(content_dir / "sources" / f"{key}.md", archive)
    print(f"{len(exports)} exports archivés, {updated} fiches écrites, {len(exports) - updated} préservées.")


def load_entries(source_dir: Path = SOURCES, content_dir: Path = CONTENT) -> dict[str, Entry]:
    entries = {}
    for key, page in pages(source_dir).items():
        path = content_dir / "fiches" / f"{key}.md"
        archive = content_dir / "sources" / f"{key}.md"
        if not path.is_file() or not archive.is_file():
            raise ValueError(f"{page.name} : fiche ou archive manquante. Exécuter « uv run hitchcock extract ».")
        text = path.read_text("utf-8")
        blocks = json_blocks(text)
        if not blocks or not isinstance(blocks[0], dict):
            raise ValueError(f"{path.name} : métadonnées JSON absentes")
        info = blocks[0]
        if page.stem == BIOGRAPHY:
            if info.get("title") != "Alfred Hitchcock":
                raise ValueError(f"{path.name} : titre de biographie invalide")
            film = None
            title = info["title"]
        else:
            film = validate_film(info, path)
            title = film.title
        entries[key] = Entry(key, title, article(page), path, text, film)
    return entries
