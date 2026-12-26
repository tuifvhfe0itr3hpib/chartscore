"""Match labels, compare values, and add up the results."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from statistics import median

import numpy as np
from scipy.optimize import linear_sum_assignment

# The published defaults for Relative Mapping Similarity (RMS).
_TEXT_LIMIT = 0.5
_NUMBER_LIMIT = 0.1


@dataclass(frozen=True)
class Match:
    """A true point and the predicted point matched to it."""

    label: str
    predicted_label: str
    true: float
    predicted: float | None
    label_similarity: float

    @property
    def relative_error(self) -> float | None:
        """`|predicted - true| / |true|`, or None if the value was withheld.

        When the true value is 0 this is 0 for an exact answer, else infinity.
        """
        if self.predicted is None:
            return None
        difference = abs(self.predicted - self.true)
        if self.true == 0:
            return 0.0 if difference == 0 else math.inf
        return difference / abs(self.true)


@dataclass(frozen=True)
class Score:
    """The result for one chart."""

    matches: tuple[Match, ...]
    missed: tuple[str, ...]
    """True labels that nothing was matched to."""
    invented: tuple[str, ...]
    """Predicted labels that match no true label."""
    precision: float
    recall: float
    f1: float

    @property
    def errors(self) -> list[float]:
        """The relative error of every matched value that was not withheld."""
        return [m.relative_error for m in self.matches if m.relative_error is not None]

    @property
    def true_count(self) -> int:
        return len(self.matches) + len(self.missed)

    @property
    def answered(self) -> int:
        """How many values were predicted, right or wrong. Withheld ones don't count."""
        return len(self.errors) + len(self.invented)

    def within(self, tolerance: float) -> float:
        """Share of all true values read to within `tolerance` (0.05 means 5%)."""
        return _share(_close(self.errors, tolerance), self.true_count)


@dataclass(frozen=True)
class Summary:
    """The result for many charts.

    `f1` averages the charts. Everything else counts values, so a chart with
    more bars has more influence.
    """

    charts: int
    true_values: int
    coverage: float
    """Share of true values that got an answer, right or wrong."""
    within_2_percent: float
    within_5_percent: float
    wrong_answers: float
    """Share of the answers given that were invented or more than 5% off."""
    median_error: float | None
    f1: float


def score(predicted: Mapping[str, float | None], true: Mapping[str, float]) -> Score:
    """Score one chart.

    Both arguments map a label to its value. A predicted value of None means the
    reader saw the point but withheld the value.

    Labels are matched by spelling, ignoring case and outer spaces, so small OCR
    mistakes still match. `precision`, `recall` and `f1` are the RMS scores from
    the DePlot paper.
    """
    for name, points in (("predicted", predicted), ("true", true)):
        for label, value in points.items():
            if value is None and name == "predicted":
                continue
            if value is None or not _is_finite(value):
                raise ValueError(f"{name} value for {label!r} is not a finite number")

    guesses, answers = list(predicted), list(true)
    if not guesses or not answers:
        empty_match = float(not guesses and not answers)
        return Score(
            (),
            tuple(answers),
            tuple(g for g in guesses if predicted[g] is not None),
            precision=1.0 if not guesses else 0.0,
            recall=1.0 if not answers else 0.0,
            f1=empty_match,
        )

    similarity = np.array([[_text_similarity(a, g) for g in guesses] for a in answers])
    pairs = [
        (int(row), int(column))
        for row, column in zip(*linear_sum_assignment(-similarity), strict=True)
        if similarity[row, column] > 0
    ]
    matches = tuple(
        Match(
            answers[row],
            guesses[column],
            true[answers[row]],
            predicted[guesses[column]],
            float(similarity[row, column]),
        )
        for row, column in pairs
    )
    used_rows, used_columns = {row for row, _ in pairs}, {column for _, column in pairs}

    total = sum(m.label_similarity * _number_similarity(m.relative_error) for m in matches)
    precision, recall = total / len(guesses), total / len(answers)
    return Score(
        matches,
        missed=tuple(a for i, a in enumerate(answers) if i not in used_rows),
        invented=tuple(
            g for i, g in enumerate(guesses) if i not in used_columns and predicted[g] is not None
        ),
        precision=precision,
        recall=recall,
        f1=2 * precision * recall / (precision + recall) if total else 0.0,
    )


def summarise(scores: Iterable[Score]) -> Summary:
    """Combine the scores of many charts."""
    scores = list(scores)
    if not scores:
        raise ValueError("there are no scores to summarise")
    errors = [error for s in scores for error in s.errors]
    true_values = sum(s.true_count for s in scores)
    answered = sum(s.answered for s in scores)
    return Summary(
        charts=len(scores),
        true_values=true_values,
        coverage=_share(len(errors), true_values),
        within_2_percent=_share(_close(errors, 0.02), true_values),
        within_5_percent=_share(_close(errors, 0.05), true_values),
        wrong_answers=1 - _close(errors, 0.05) / answered if answered else 0.0,
        median_error=median(errors) if errors else None,
        f1=sum(s.f1 for s in scores) / len(scores),
    )


def _is_finite(value: float) -> bool:
    try:
        return math.isfinite(value)
    except OverflowError:  # a whole number too large for a float
        return False


def _close(errors: list[float], tolerance: float) -> int:
    # The tiny allowance keeps 105 against 100 inside 5% despite float rounding.
    return sum(error <= tolerance + 1e-12 for error in errors)


def _share(part: int, whole: int) -> float:
    """`part / whole`, where missing nothing out of nothing counts as perfect."""
    return part / whole if whole else 1.0


def _number_similarity(relative_error: float | None) -> float:
    if relative_error is None or relative_error >= _NUMBER_LIMIT:
        return 0.0
    return 1 - relative_error


def _text_similarity(a: str, b: str) -> float:
    """1 for equal text, falling to 0 once half the characters differ."""
    a, b = a.strip().lower(), b.strip().lower()
    if a == b:
        return 1.0
    distance = _edit_distance(a, b) / max(len(a), len(b))
    return 1 - distance if distance < _TEXT_LIMIT else 0.0


def _edit_distance(a: str, b: str) -> int:
    """Levenshtein distance: the fewest single-character edits from a to b."""
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, start=1):
        current = [i]
        for j, y in enumerate(b, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]
