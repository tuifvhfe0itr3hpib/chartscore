import json

import pytest

from chartscore import score, summarise
from chartscore.__main__ import main

TRUE = {"Jan": 100.0, "Feb": 200.0, "Mar": 50.0}


def test_perfect_reading():
    result = score(TRUE, TRUE)
    assert (result.precision, result.recall, result.f1) == (1, 1, 1)
    assert result.within(0) == 1
    assert not result.missed and not result.invented


def test_order_and_case_do_not_matter():
    assert score({" mar": 50, "FEB": 200, "jan ": 100}, TRUE).f1 == 1


def test_small_spelling_mistake_still_matches():
    result = score({"Contro1": 10}, {"Control": 10})
    assert result.matches[0].label == "Control"
    assert result.f1 == pytest.approx(6 / 7)


def test_unrelated_label_is_both_missed_and_invented():
    result = score({"Zebra": 100}, {"Jan": 100})
    assert result.missed == ("Jan",)
    assert result.invented == ("Zebra",)
    assert result.f1 == 0


def test_best_overall_matching_wins():
    """A near match must not steal the label that another point matches exactly."""
    result = score({"Group 2": 2, "Group 1": 1}, {"Group 1": 1, "Group 2": 2})
    assert {m.label: m.predicted for m in result.matches} == {"Group 1": 1, "Group 2": 2}


def test_tolerance_is_inclusive():
    result = score({"Jan": 105, "Feb": 211, "Mar": 50}, TRUE)
    assert result.within(0.05) == pytest.approx(2 / 3)


def test_withheld_value_is_not_an_answer():
    result = score({"Jan": 100, "Feb": None, "Mar": 50}, TRUE)
    assert result.answered == 2
    assert result.missed == ()
    assert result.within(0.05) == pytest.approx(2 / 3)
    assert summarise([result]).wrong_answers == 0


def test_true_value_of_zero():
    assert score({"Jan": 0}, {"Jan": 0}).f1 == 1
    wrong = score({"Jan": 1}, {"Jan": 0})
    assert wrong.f1 == 0
    assert wrong.within(0.05) == 0


def test_negative_values():
    assert score({"Jan": -98}, {"Jan": -100}).matches[0].relative_error == pytest.approx(0.02)


def test_nothing_predicted_and_nothing_to_find():
    rejected = score({}, TRUE)
    assert (rejected.precision, rejected.recall, rejected.f1) == (1, 0, 0)
    assert score({}, {}).f1 == 1
    assert score({"Jan": 1}, {}).f1 == 0


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), 10**400])
def test_non_finite_values_are_refused(bad):
    with pytest.raises(ValueError, match="Jan"):
        score({"Jan": bad}, {"Jan": 1})
    with pytest.raises(ValueError, match="true"):
        score({}, {"Jan": None})


def test_summary_counts_values_not_charts():
    good = score(TRUE, TRUE)
    rejected = score({}, {"A": 1})
    invented = score({"A": 1, "Zebra": 5}, {"A": 1})
    summary = summarise([good, rejected, invented])
    assert summary.true_values == 5
    assert summary.coverage == pytest.approx(4 / 5)
    assert summary.wrong_answers == pytest.approx(1 / 5)
    assert summary.median_error == 0


def test_summary_of_all_rejections_has_no_error():
    summary = summarise([score({}, TRUE)])
    assert summary.median_error is None
    assert summary.wrong_answers == 0


def test_summary_needs_scores():
    with pytest.raises(ValueError):
        summarise([])


def write(path, data):
    path.write_text(json.dumps(data))
    return str(path)


def test_command_line_counts_missing_chart_as_rejected(tmp_path, capsys):
    true = write(tmp_path / "true.json", {"a": {"Jan": 10}, "b": {"Jan": 10}})
    predicted = write(tmp_path / "predicted.json", {"a": {"Jan": 10}})
    assert main([predicted, true, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["coverage"] == 0.5
    assert main([predicted, true]) == 0
    assert "Within 5%         50.0%" in capsys.readouterr().out


@pytest.mark.parametrize("data", [[1], {"a": 3}, {"a": {"Jan": "10"}}, {"zzz": {"Jan": 1}}])
def test_command_line_explains_bad_input(tmp_path, capsys, data):
    true = write(tmp_path / "true.json", {"a": {"Jan": 10}})
    assert main([write(tmp_path / "predicted.json", data), true]) == 1
    assert capsys.readouterr().err.startswith("chartscore: ")


def test_deeply_nested_file_is_refused(tmp_path, capsys):
    (tmp_path / "bad.json").write_text("[" * 200_000)
    assert main([str(tmp_path / "bad.json"), str(tmp_path / "bad.json")]) == 1
    assert "nested too deeply" in capsys.readouterr().err
