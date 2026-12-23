"""Labels: nobody's are made up, and raters are never mixed."""
import re

import pytest

from p19_evals import LABEL_DIR, PACKAGE_DIR, labels


def write(folder, rater, rows, file=None):
    text = "call,criterion,label,rater\n" + "".join(f"{c},{k},{v},{rater}\n" for c, k, v in rows)
    (folder / f"{file or rater}.csv").write_text(text)


def test_no_file_means_not_yet_measured(tmp_path):
    assert labels.read("owner", tmp_path) is None
    assert labels.table("owner", {}, set(), tmp_path).endswith("not yet measured")


def test_an_empty_sheet_is_not_a_label(tmp_path):
    write(tmp_path, "owner", [("c01", "courtesy", "")])
    assert labels.read("owner", tmp_path) is None


def test_another_raters_labels_are_refused(tmp_path):
    write(tmp_path, "claude-second-rater", [("c01", "courtesy", "yes")], file="owner")
    with pytest.raises(ValueError, match="never mixed"):
        labels.read("owner", tmp_path)


def test_agreement_counts_both_kinds_of_mistake(tmp_path):
    write(tmp_path, "owner", [("c01", "courtesy", "yes"), ("c02", "courtesy", "no"), ("c03", "courtesy", "yes"), ("c04", "courtesy", "can't tell")])
    said = {("c01", "courtesy"): True, ("c02", "courtesy"): True, ("c03", "courtesy"): False, ("c04", "courtesy"): True}
    r = labels.agreement(labels.read("owner", tmp_path), said, "courtesy")
    assert (r["n"], r["same"], r["too_kind"], r["too_strict"], r["always_pass"]) == (3, 1, 1, 1, 2)
    assert "normal" in labels.table("owner", said, {"c02"}, tmp_path)


def test_no_code_writes_the_owners_file():
    for path in PACKAGE_DIR.glob("*.py"):
        assert not re.search(r"owner\.csv.*(write|open\([^)]*[\"']w)", path.read_text()), path.name
    assert LABEL_DIR.name == "labels"
