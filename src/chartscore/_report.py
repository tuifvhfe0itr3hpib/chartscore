"""Sort every value into right, wrong or no answer, and draw the page."""

from __future__ import annotations

import base64
import math
from collections.abc import Mapping
from dataclasses import dataclass
from html import escape
from pathlib import Path

from ._score import score

Points = Mapping[str, float | None]

_IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
_VERDICTS = ("wrong", "no answer", "right")


@dataclass(frozen=True)
class Reading:
    """One line of the page. `true` is None for a label that isn't in the chart."""

    label: str
    true: float | None
    predicted_label: str | None
    predicted: float | None
    error: float | None
    verdict: str


def compare(predicted: Points, true: Mapping[str, float], tolerance: float = 0.05) -> list[Reading]:
    """Sort one chart's values into "right", "wrong" and "no answer".

    Labels are matched as in `score`, so small spelling mistakes are allowed.
    """
    result = score(predicted, true)
    readings = []
    for match in result.matches:
        error = match.relative_error
        if error is None:
            verdict = "no answer"
        else:
            # The same tiny allowance as in _score.py, for float rounding.
            verdict = "right" if error <= tolerance + 1e-12 else "wrong"
        readings.append(
            Reading(match.label, match.true, match.predicted_label, match.predicted, error, verdict)
        )
    readings += [Reading(label, true[label], None, None, None, "no answer") for label in result.missed]
    order = {label: position for position, label in enumerate(true)}
    readings.sort(key=lambda reading: order[reading.label])
    return readings + [
        Reading(label, None, label, predicted[label], None, "wrong") for label in result.invented
    ]


def report(
    predicted: Mapping[str, Points],
    true: Mapping[str, Mapping[str, float]],
    images: str | Path,
    *,
    tolerance: float = 0.05,
    limit: int = 200,
) -> str:
    """Build the page as one HTML text, with the images inside it.

    `images` is a folder where each chart's image is named after the chart, such
    as `chart1.png`. Only the `limit` worst charts are shown, to keep the page small.
    """
    unknown = sorted(predicted.keys() - true.keys())
    if unknown:
        raise ValueError(f"no true values for: {', '.join(unknown[:5])}")
    if not true:
        raise ValueError("there are no charts")
    if limit < 1:
        raise ValueError("limit must be at least 1")

    charts = [(name, compare(predicted.get(name, {}), points, tolerance)) for name, points in true.items()]
    charts.sort(key=lambda chart: _badness(chart[1]), reverse=True)
    totals = {v: sum(r.verdict == v for _, readings in charts for r in readings) for v in _VERDICTS}

    files = {p.stem: p for p in sorted(Path(images).iterdir()) if p.suffix.lower() in _IMAGE_TYPES}
    cards = "\n".join(_card(name, readings, files.get(name)) for name, readings in charts[:limit])
    shown = f"the worst {limit} of {len(charts)} charts" if len(charts) > limit else _count(len(charts))
    return _PAGE.format(
        cards=cards,
        shown=shown,
        tolerance=f"{tolerance * 100:g}%",
        wrong=totals["wrong"],
        no_answer=totals["no answer"],
        right=totals["right"],
    )


def _badness(readings: list[Reading]) -> tuple[int, float, int]:
    """More wrong answers first, then the biggest miss, then the most gaps."""
    wrong = [r for r in readings if r.verdict == "wrong"]
    biggest = max((math.inf if r.error is None else r.error for r in wrong), default=0.0)
    return len(wrong), biggest, sum(r.verdict == "no answer" for r in readings)


def _card(name: str, readings: list[Reading], image: Path | None) -> str:
    if image is None:
        picture = '<p class="missing">No image found</p>'
    else:
        data = base64.b64encode(image.read_bytes()).decode("ascii")
        kind = _IMAGE_TYPES[image.suffix.lower()]
        picture = f'<img alt="Chart {escape(name)}" src="data:{kind};base64,{data}">'
    verdicts = {r.verdict for r in readings}
    worst = next((v for v in _VERDICTS if v in verdicts), "right")
    rows = "\n".join(map(_row, readings))
    return (
        f'<article data-worst="{worst}"><h2>{escape(name)}</h2><div class="pair">{picture}'
        '<div class="scroll"><table><thead><tr><th scope="col">Label</th><th scope="col">True</th>'
        '<th scope="col">Reader said</th><th scope="col">Off by</th><th scope="col">Result</th></tr></thead>'
        f"<tbody>\n{rows}\n</tbody></table></div></div></article>"
    )


def _row(reading: Reading) -> str:
    said = "" if reading.predicted is None else _number(reading.predicted)
    label = f'<bdi dir="auto">{escape(reading.label)}</bdi>'
    if reading.true is None:
        label += " <small>(not in the chart)</small>"
    elif reading.predicted_label not in (None, reading.label):
        label += f' <small>(read as <bdi dir="auto">{escape(reading.predicted_label)}</bdi>)</small>'
    true = "" if reading.true is None else _number(reading.true)
    return (
        f'<tr class="{reading.verdict.replace(" ", "-")}"><th scope="row">{label}</th><td>{true}</td>'
        f"<td>{said}</td><td>{_percent(reading.error)}</td><td>{reading.verdict.capitalize()}</td></tr>"
    )


def _number(value: float) -> str:
    return f"{value:,.10g}"


def _percent(error: float | None) -> str:
    if error is None:
        return ""
    # A share of zero has no meaning, and `Match` calls that error infinite.
    return "true value is 0" if math.isinf(error) else f"{error:.1%}"


def _count(charts: int) -> str:
    return "1 chart" if charts == 1 else f"{charts} charts"


_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Chart reading results</title>
<style>
:root {{ color-scheme: light dark; --line: #8886; --wrong: #b3261e; --gap: #8a5a00; }}
@media (prefers-color-scheme: dark) {{ :root {{ --wrong: #ff9d94; --gap: #f0bf66; }} }}
body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 1100px; margin: 0 auto; padding: 24px 16px; }}
h1 {{ font-size: 1.6rem; margin: 0 0 4px; }}
h2 {{ font-size: 1.05rem; margin: 0 0 12px; overflow-wrap: anywhere; }}
p {{ margin: 0 0 16px; }}
fieldset {{ border: 0; padding: 0; margin: 0 0 24px; display: flex; flex-wrap: wrap; gap: 4px 20px; }}
legend {{ padding: 0; font-weight: 600; }}
article {{ border-top: 1px solid var(--line); padding: 20px 0; }}
.pair {{ display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 24px; align-items: start; }}
@media (max-width: 760px) {{ .pair {{ grid-template-columns: minmax(0, 1fr); }} }}
img {{ max-width: 100%; height: auto; }}
.scroll {{ overflow-x: auto; }}
table {{ border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }}
th, td {{ text-align: right; padding: 5px 8px; border-bottom: 1px solid var(--line); font-weight: 400; }}
th:first-child, td:last-child, thead th:last-child {{ text-align: left; }}
thead th {{ font-weight: 600; }}
.wrong td:last-child {{ color: var(--wrong); font-weight: 700; }}
.no-answer td:last-child {{ color: var(--gap); font-weight: 700; }}
body:has(#only-wrong:checked) article:not([data-worst="wrong"]),
body:has(#only-gaps:checked) article:not([data-worst="no answer"]),
body:has(#only-right:checked) article:not([data-worst="right"]) {{ display: none; }}
</style>
</head>
<body>
<h1>{wrong} wrong, {no_answer} not answered, {right} right</h1>
<p>Showing {shown}, worst first. Right means within {tolerance} of the true value.</p>
<fieldset>
<legend>Show charts with</legend>
<label><input type="radio" name="show" checked> anything</label>
<label><input type="radio" name="show" id="only-wrong"> a wrong answer</label>
<label><input type="radio" name="show" id="only-gaps"> gaps but nothing wrong</label>
<label><input type="radio" name="show" id="only-right"> everything right</label>
</fieldset>
{cards}
</body>
</html>
"""
