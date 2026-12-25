import argparse

from .build import build
from .corpus import extract


def main() -> None:
    parser = argparse.ArgumentParser(description="Extraire les fiches et compiler le quiz Hitchcock.")
    parser.add_argument("commande", choices=("extract", "build"), nargs="?", default="build")
    parser.add_argument("--overwrite-fiches", action="store_true", help="Remplacer les fiches existantes")
    args = parser.parse_args()
    if args.commande == "extract":
        extract(overwrite=args.overwrite_fiches)
    elif args.overwrite_fiches:
        parser.error("--overwrite-fiches s’utilise uniquement avec extract")
    else:
        build()


if __name__ == "__main__":
    main()
