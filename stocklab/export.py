"""Portable reports that omit raw bars, credentials and local filesystem paths."""

import json
from importlib.metadata import PackageNotFoundError, version
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from . import __version__
from .engine import COSTS, Report
from .models import HORIZON
from .portfolio import Portfolio, combine


def package(
    report: Report,
    sources: dict[str, str],
    models: tuple[str, ...],
    portfolio: Portfolio | None = None,
) -> bytes:
    if portfolio is None:
        portfolio = combine(report.curves)
    versions = {}
    for dist in ["numpy", "pandas", "scikit-learn", "xgboost", "paddlepaddle", "akshare"]:
        try:
            versions[dist] = version(dist)
        except PackageNotFoundError:
            pass
    meta = dict(
        stocklab=__version__,
        models=models,
        sources=sources,
        horizon=HORIZON,
        one_way_bps=COSTS,
        validation_choice=report.selected,
        evaluation_windows={
            row.symbol: {
                "first_signal": row.first.date().isoformat(),
                "last_exit": row.last.date().isoformat(),
            }
            for row in report.coverage.itertuples(index=False)
        },
        versions=versions,
        initial_weights=portfolio.weights.to_dict(),
    )
    result = BytesIO()
    with ZipFile(result, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("run.json", json.dumps(meta, ensure_ascii=False, indent=2))
        for name in (
            "summary",
            "detail",
            "scores",
            "forecasts",
            "curves",
            "latest",
            "trades",
            "gaps",
        ):
            content = getattr(report, name).to_csv(index=False, float_format="%.15g")
            archive.writestr(f"{name}.csv", content.encode("utf-8-sig"))
        for name, table in [
            ("portfolio", portfolio.history),
            ("risk", portfolio.risk),
            ("attribution", portfolio.attribution),
        ]:
            archive.writestr(
                f"{name}.csv", table.to_csv(index=False, float_format="%.15g").encode("utf-8-sig")
            )
    return result.getvalue()
