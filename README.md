# chartscore

Score the values a program read from a chart against the true values.

It answers three questions: how many values were right, how many were wrong, and
how many did the reader decline to give? A reader that says "I can't tell" is
scored differently from one that guesses.

## Use it

Install it:

```
pip install git+https://github.com/tuifvhfe0itr3hpib/chartscore
```

Then:

```python
from chartscore import score

result = score(
    predicted={"Jan": 101, "Feb": 260, "Mar": None},  # None: value withheld
    true={"Jan": 100, "Feb": 200, "Mar": 50},
)

result.within(0.05)  # 0.333..., one of three values is within 5%
result.f1  # 0.33
for match in result.matches:
    print(match.label, match.relative_error)
```

For many charts, put the values in two JSON files shaped like
`{"chart1": {"Jan": 100, "Feb": 200}, "chart2": {...}}` and run:

```
chartscore predicted.json true.json
```

A chart missing from the predictions counts as rejected, so all its values are
unanswered. Add `--json` for output another program can read.

## See the mistakes

A score tells you how often a reader fails. This makes a web page that shows which
charts it fails on, worst first:

```
chartscore-report predicted.json charts
```

![A chart beside a table of true values, the reader's answers and the results](docs/report.png)

The example uses made-up answers, not a real reader.

`charts` is a folder with the images in `images/`, each named after its chart,
such as `chart1.png`. The true values come from `true.json` in that folder, or
from the `labels/` folder that
[barsynth](https://github.com/tuifvhfe0itr3hpib/barsynth) writes. The page works
offline and contains the images, so think before you share it.

## What the numbers mean

| Number | Meaning |
| --- | --- |
| Answered | Share of the true values that got an answer, right or wrong |
| Within 2%, within 5% | Share of all the true values read that closely |
| Wrong answers | Share of the answers given that were more than 5% off, or for a label that isn't in the chart |
| Median error | The middle relative error among the answers |
| RMS F1 | Relative Mapping Similarity, from the [DePlot paper](https://arxiv.org/abs/2212.10505), averaged over charts |

Labels are matched by spelling, so a small OCR mistake such as `Contro1` still
matches `Control`. RMS counts a withheld value as wrong, so use the other
numbers to judge a reader that is allowed to decline.

The RMS scores were compared with
[Google's published code](https://github.com/google-research/google-research/blob/master/deplot/metrics.py)
on about 4,000 random cases and agreed to 15 decimal places. That covers the
label and value scoring. This package doesn't parse tables, score titles or try
swapping rows and columns.

## Limits

- Labels within one chart must be different from each other.
- For charts with several series, put the series in the label, such as
  `"2024 Jan"`.
- When the true value is 0, only an exact 0 counts as right.

## How it was made

Rayan chose the project and its scope. Claude, an AI model by Anthropic, wrote
the first version of the code and tests.

Apache 2.0 licence.
