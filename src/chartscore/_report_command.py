"""Command line: `chartscore-report predicted.json charts`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from ._report import report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="chartscore-report",
        description="Make a web page showing what a chart reader got wrong, worst first.",
        epilog='predicted.json looks like {"chart1": {"Jan": 12.5, "Feb": null}, "chart2": {...}}.',
    )
    parser.add_argument("predicted", type=Path)
    parser.add_argument("charts", type=Path, help="a folder with images, and labels or true.json, inside")
    parser.add_argument("-o", "--output", type=Path, default=Path("misses.html"))
    parser.add_argument("--tolerance", type=float, default=0.05, help="0.05 (the default) means 5%%")
    parser.add_argument("--limit", type=int, default=200, help="show at most this many charts (default 200)")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        page = report(
            _points(args.predicted, withheld=True),
            _true_values(args.charts),
            args.charts / "images",
            tolerance=args.tolerance,
            limit=args.limit,
        )
        args.output.write_text(page, encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"chartscore-report: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {args.output}. Open it in a browser.")
    return 0


def _true_values(folder: Path) -> dict[str, dict[str, float]]:
    """Read `true.json`, or else the label files that barsynth writes."""
    if (folder / "true.json").exists():
        return _points(folder / "true.json", withheld=False)
    charts = {}
    for path in sorted((folder / "labels").glob("*.json")):
        try:
            charts[path.stem] = {bar["category"]: bar["value"] for bar in _load(path)["bars"]}
        except (KeyError, TypeError):
            raise ValueError(f"{path} is not a barsynth label file") from None
    if not charts:
        raise ValueError(f"{folder} has no true.json and no label files")
    return charts


def _points(path: Path, *, withheld: bool) -> dict:
    data = _load(path)
    if not isinstance(data, dict) or not all(isinstance(points, dict) for points in data.values()):
        raise ValueError(f"{path} must map each chart name to its labels and values")
    for name, points in data.items():
        for label, value in points.items():
            if value is None and withheld:
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{path}: {name}, {label!r}: {value!r} is not a number")  # noqa: TRY004 - the file is wrong, not the call
    return data


def _load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except RecursionError:
        raise ValueError(f"{path} is nested too deeply") from None


if __name__ == "__main__":
    raise SystemExit(main())
