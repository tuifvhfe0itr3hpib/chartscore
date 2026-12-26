"""Command line: `chartscore predicted.json true.json`."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from . import __version__, score, summarise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="chartscore",
        description="Score chart readings against the true values.",
        epilog='Both files look like {"chart1": {"Jan": 12.5, "Feb": 14}, "chart2": {...}}.',
    )
    parser.add_argument("predicted", type=Path)
    parser.add_argument("true", type=Path)
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        summary = summarise(_score_files(_load(args.predicted), _load(args.true)))
    except (OSError, ValueError) as error:
        print(f"chartscore: {error}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(asdict(summary), indent=2))
        return 0
    error = "none" if summary.median_error is None else f"{summary.median_error:.1%}"
    print(f"{summary.charts} charts, {summary.true_values} values")
    print(f"Answered          {summary.coverage:.1%}")
    print(f"Within 2%         {summary.within_2_percent:.1%}")
    print(f"Within 5%         {summary.within_5_percent:.1%}")
    print(f"Wrong answers     {summary.wrong_answers:.1%} of answers given")
    print(f"Median error      {error}")
    print(f"RMS F1            {summary.f1:.3f}")
    return 0


def _load(path: Path) -> dict[str, dict[str, float | None]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except RecursionError:
        raise ValueError(f"{path} is nested too deeply") from None
    if not isinstance(data, dict) or not all(isinstance(points, dict) for points in data.values()):
        raise ValueError(f"{path} must map each chart name to its labels and values")
    for name, points in data.items():
        for label, value in points.items():
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
                raise ValueError(f"{path}: {name}, {label!r}: {value!r} is not a number")
    return data


def _score_files(predicted, true):
    unknown = sorted(predicted.keys() - true.keys())
    if unknown:
        raise ValueError(f"no true values for: {', '.join(unknown[:5])}")
    # A chart with no prediction counts as rejected: every value is missed.
    return [score(predicted.get(name, {}), points) for name, points in true.items()]


if __name__ == "__main__":
    raise SystemExit(main())
