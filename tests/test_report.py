import json
import re

import pytest

from chartscore import compare, report
from chartscore._report_command import main

TRUE = {"Jan": 10, "Feb": 20, "Mar": 30, "Apr": 40}


def verdicts(readings):
    return {r.label: r.verdict for r in readings}


@pytest.fixture
def charts(tmp_path):
    (tmp_path / "images").mkdir()
    for name in ("a", "b", "c"):
        (tmp_path / "images" / f"{name}.png").write_bytes(b"picture " + name.encode())
    true = {name: {"Jan": 100, "Feb": 200} for name in ("a", "b", "c")}
    (tmp_path / "true.json").write_text(json.dumps(true), encoding="utf-8")
    return tmp_path


def test_three_piles():
    readings = compare({"Jan": 10.5, "Feb": 25, "Mar": None, "Zebra": 5}, TRUE)
    assert verdicts(readings) == {
        "Jan": "right",
        "Feb": "wrong",
        "Mar": "no answer",
        "Apr": "no answer",
        "Zebra": "wrong",
    }
    assert [r.label for r in readings] == ["Jan", "Feb", "Mar", "Apr", "Zebra"]
    assert readings[1].error == 0.25


def test_misspelled_label_still_matches():
    (reading,) = compare({"Contro1": 7}, {"Control": 7})
    assert (reading.label, reading.predicted_label, reading.verdict) == ("Control", "Contro1", "right")


def test_tolerance():
    assert verdicts(compare({"Jan": 10.5}, {"Jan": 10}, tolerance=0.02)) == {"Jan": "wrong"}


def test_worst_first(charts):
    predicted = {"a": {"Jan": 100, "Feb": 200}, "b": {"Jan": 100}, "c": {"Jan": 100, "Feb": 300}}
    page = report(predicted, json.loads((charts / "true.json").read_text()), charts / "images")
    assert re.findall(r'data-worst="([^"]+)"><h2>(\w)', page) == [
        ("wrong", "c"),
        ("no answer", "b"),
        ("right", "a"),
    ]
    assert "1 wrong, 1 not answered, 4 right" in page
    assert page.count("data:image/png;base64,") == 3


def test_limit_keeps_the_worst(charts):
    true = json.loads((charts / "true.json").read_text())
    page = report({"b": {"Jan": 1, "Feb": 200}}, true, charts / "images", limit=1)
    assert re.findall(r"<h2>(\w)", page) == ["b"]
    assert "the worst 1 of 3 charts" in page
    assert "1 wrong, 4 not answered, 1 right" in page  # the totals still count every chart


def test_text_from_files_is_escaped(tmp_path):
    nasty = "<script>alert(1)</script>"
    page = report({nasty: {nasty: 1, "Zebra": 5}}, {nasty: {nasty: 1}}, tmp_path)
    assert "<script" not in page
    assert "No image found" in page


def test_chart_name_cannot_reach_other_folders(tmp_path):
    (tmp_path / "images").mkdir()
    (tmp_path / "secret.png").write_bytes(b"secret")
    page = report({}, {"../secret": {"Jan": 1}}, tmp_path / "images")
    assert "No image found" in page


def test_true_value_of_zero(tmp_path):
    assert "true value is 0" in report({"a": {"Jan": 3}}, {"a": {"Jan": 0}}, tmp_path)


def test_command_line(charts, capsys):
    predicted, output = charts / "predicted.json", charts / "out.html"
    predicted.write_text('{"a": {"Jan": 100, "Feb": null}}', encoding="utf-8")
    assert main([str(predicted), str(charts), "-o", str(output)]) == 0
    assert "0 wrong, 5 not answered, 1 right" in output.read_text(encoding="utf-8")

    for bad in ('{"z": {}}', '{"a": {"Jan": "100"}}', "[]", "{", '{"a": {"Jan": NaN}}'):
        predicted.write_text(bad, encoding="utf-8")
        assert main([str(predicted), str(charts), "-o", str(output)]) == 1
        assert capsys.readouterr().err.startswith("chartscore-report: ")


def test_reads_barsynth_labels(charts):
    (charts / "true.json").unlink()
    (charts / "labels").mkdir()
    label = {"bars": [{"category": "يناير", "value": 7}]}
    (charts / "labels/a.json").write_text(json.dumps(label), encoding="utf-8")
    (charts / "predicted.json").write_text(json.dumps({"a": {"يناير": 7}}), encoding="utf-8")
    assert main([str(charts / "predicted.json"), str(charts), "-o", str(charts / "out.html")]) == 0
    assert "0 wrong, 0 not answered, 1 right" in (charts / "out.html").read_text(encoding="utf-8")
