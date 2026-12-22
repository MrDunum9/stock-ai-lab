"""Headless study runner. All inputs are local unless --symbols is specified."""

import argparse
from datetime import date
from pathlib import Path

from .data import DataError, example, last_complete_date, online, read_file, restrict_dates, symbols
from .engine import experiment
from .export import package
from .models import DEFAULT_MODELS, available
from .portfolio import combine


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--files", nargs="+", type=Path, help="One local CSV/XLSX per asset")
    mode.add_argument("--symbols", help="Comma-separated Shanghai/Shenzhen equity codes")
    parser.add_argument(
        "--start", type=date.fromisoformat, help="Inclusive YYYY-MM-DD (online default 2016-01-01)"
    )
    parser.add_argument(
        "--end",
        type=date.fromisoformat,
        help="Inclusive YYYY-MM-DD (online default yesterday in Shanghai)",
    )
    parser.add_argument("--models", nargs="+", choices=available(), default=DEFAULT_MODELS)
    parser.add_argument("--out", type=Path, help="Create a new ZIP with the complete report")
    parser.add_argument(
        "--weights",
        nargs="+",
        type=float,
        help="Relative starting amounts in input order (default: equal)",
    )
    args = parser.parse_args()
    if args.start and args.end and args.start > args.end:
        parser.error("--start must not be later than --end")
    bars, providers = {}, {}
    try:
        if args.symbols is not None:
            for code in symbols(args.symbols):
                bars[code], providers[code] = online(
                    code, args.start or date(2016, 1, 1), args.end or last_complete_date()
                )
        elif args.files:
            for i, path in enumerate(args.files, start=1):
                key = f"Asset-{i:02}"
                bars[key] = read_file(path.read_bytes(), path.suffix)
                providers[key] = "local"
        else:
            bars = example()
            providers = dict.fromkeys(bars, "synthetic")
        bars = restrict_dates(bars, args.start, args.end)
        names = tuple(args.models)
        result = experiment(bars, names)
        portfolio = combine(result.curves, args.weights)
        print("Initial weights", portfolio.weights.to_dict())
        print("Portfolio risk")
        print(portfolio.risk.to_string(index=False, float_format="{:.4f}".format))
        print("Sources", providers)
        print("Evaluation window by asset")
        print(result.coverage.to_string(index=False))
        if not result.gaps.empty:
            print("Dates missing relative to peers", result.gaps.groupby("symbol").size().to_dict())
        print("Validation choice", result.selected)
        print(result.summary.round(4).to_string(index=False))
        if args.out:
            with args.out.open("xb") as handle:
                handle.write(package(result, providers, names, portfolio))
    except (DataError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
