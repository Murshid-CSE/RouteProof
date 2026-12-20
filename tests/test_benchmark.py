from benchmarks.validation import build, validate


def test_generated_oracle():
    raw, expected = build(10)
    assert expected == [True, False, False, False, False] * 2
    assert [r["passed"] for r in validate(raw)["checks"]] == expected
