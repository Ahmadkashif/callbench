"""Callbench (P19): a harness that places test calls to P18 and scores them on five criteria.

What it is: constants shared by every module: paths, limits, seeds, names.
Why it exists in a voice agent: judges place test calls to answering services
for months. This places a hundred against our own agent. The five names come
from a member company's public page. The rules that decide a pass are ours.
"""
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent
OUTPUT_DIR = PACKAGE_DIR / "outputs"
SCENARIO_DIR = PACKAGE_DIR / "scenarios"
LABEL_DIR = PROJECT_DIR / "labels"
DATA_DIR = PROJECT_DIR / "data" / "p19_callbench"       # recordings, models and judge caches. Never committed

HOST = "127.0.0.1"                      # nothing here dials or listens anywhere else
SEED = 19

CRITERIA = ("response_time", "courtesy", "accuracy", "account_knowledge", "overall_impression")
CRITERIA_LABELS = {"response_time": "Response time", "courtesy": "Courtesy", "accuracy": "Accuracy",
                   "account_knowledge": "Account knowledge", "overall_impression": "Overall impression"}
BY_MODEL = ("courtesy", "account_knowledge")     # courtesy also has a part that code counts
CRITERIA_SOURCE = "https://www.abetteranswer.com/atsi-award-of-excellence"      # a member company's page, read on 23 Dec 2026

# [S4] Frozen on 23 Dec 2026, before any call. What a caller expects, not what P18 can do.
MEDIAN_WAIT_LIMIT_MS = 1_500
LONGEST_WAIT_LIMIT_MS = 4_000
MOST_TIMES_ASKED = 2                    # the same detail asked a third time is discourteous
SHARED_CORES = "8 logical CPUs that share physical cores with other work"
