"""Headless study runner. All inputs are local unless --symbols is specified."""

import argparse
from datetime import date
from pathlib import Path

from .data import DataError, example, last_complete_date, online, read_file, symbols
from .engine import experiment
from .export import package
from .models import DEFAULT_MODELS, available


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--files", nargs="+", type=Path, help="One local CSV/XLSX per asset")
    mode.add_argument("--symbols", help="Comma-separated Shanghai/Shenzhen equity codes")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2016, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=last_complete_date())
    parser.add_argument("--models", nargs="+", choices=available(), default=DEFAULT_MODELS)
    parser.add_argument("--out", type=Path, help="Create a new ZIP with the complete report")
    args = parser.parse_args()
    bars, providers = {}, {}
    try:
        if args.symbols is not None:
            for code in symbols(args.symbols):
                bars[code], providers[code] = online(code, args.start, args.end)
        elif args.files:
            for i, path in enumerate(args.files, start=1):
                key = f"Asset-{i:02}"
                bars[key] = read_file(path.read_bytes(), path.suffix)
                providers[key] = "local"
        else:
            bars = example()
            providers = dict.fromkeys(bars, "synthetic")
        names = tuple(args.models)
        result = experiment(bars, names)
        print("Sources", providers)
        print("Validation choice", result.selected)
        print(result.summary.round(4).to_string(index=False))
        if args.out:
            with args.out.open("xb") as handle:
                handle.write(package(result, providers, names))
    except (DataError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
