"""The local judge: one small model, one yes-or-no question at a time.

What it is: Qwen3-4B in 4 bits, forced into a small JSON answer, with every
answer kept on disk.
Why it exists in a voice agent: nobody listens to a hundred calls after every
change. A model can read them, but only for what can't be counted, and only
as far as people have checked it (labels.py). It reads words. It can't hear tone.
"""
from __future__ import annotations

import hashlib
import json
import re
import time

from p19_evals import DATA_DIR, SEED, rubric, target

MODELS = {"qwen3-4b": {"file": "Qwen3-4B-Q4_K_M.gguf", "repo": "Qwen/Qwen3-4B-GGUF", "revision": "bc640142c66e1fdd12af0bd68f40445458f3869b",
                       "sha256": "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5", "licence": "Apache-2.0"}}
MODEL_DIR = DATA_DIR / "judge"
CACHE_DIR = DATA_DIR / "judge_cache"
CONTEXT_TOKENS = 2_560                   # the longest dev prompt has 786 tokens
BATCH = 256
ANSWER_TOKENS = 220
NEEDS_FREE_GB = 6.2                     # its own measured peak of 2.96 GB, and 3 GB for everybody else


class NoAnswer(RuntimeError):
    """This question is not in the cache, and no model is loaded."""


def chat(system: str, user: str) -> str:
    """Qwen3's own format, with an empty thinking block, so it answers at once."""
    return f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"


def free_gb() -> float:
    with open("/proc/meminfo") as file:
        return next(int(line.split()[1]) for line in file if line.startswith("MemAvailable")) / 1e6


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


# [S11] A verdict without a real quote is not a verdict.
def checked(raw: str, criterion: str, call: dict, line: str = "") -> dict:
    """{"pass": bool or None, "reason", "quote", "error"}. None means the judge failed, not the agent."""
    try:
        answer = json.loads(raw)
        verdict = {"pass": answer["pass"], "reason": str(answer["reason"]), "quote": str(answer.get("quote", line)), "error": ""}
    except (json.JSONDecodeError, KeyError, TypeError):
        return {"pass": None, "reason": "", "quote": "", "error": "not the JSON that was asked for"}
    if not isinstance(verdict["pass"], bool):
        return verdict | {"pass": None, "error": "no yes or no"}
    if criterion in rubric.FINE and (answer.get("kind") == rubric.FINE[criterion]) != verdict["pass"]:
        return verdict | {"pass": None, "error": "the kind of line and the verdict disagree"}
    said = _plain(" ".join(line["text"] for line in call["lines"] if line["who"] == "agent"))
    quote = _plain(re.sub(r"^\s*AGENT:\s*", "", verdict["quote"]))
    if criterion == "account_knowledge" and quote and quote not in said and quote in _plain(call.get("document") or ""):
        return verdict | {"pass": False, "reason": "the answer is in the document, and the agent never said it"}
    if not quote or quote not in said:
        return verdict | {"pass": None, "error": "the quoted line was never said"}
    return verdict


class Judge:
    """`ask` answers from the cache when the very same words were judged before."""
    stop_at = float("inf")

    def __init__(self, name: str = "qwen3-4b", threads: int = 4, cached_only: bool = False):
        self.name, self.threads, self.cached_only, self.model = name, threads, cached_only, None
        self.path = CACHE_DIR / f"{name}.jsonl"
        self.cache = {}
        if self.path.exists():
            self.cache = {row["key"]: row["raw"] for row in map(json.loads, self.path.read_text().splitlines())}

    def _load(self) -> None:
        """Without the memory map: with it, the weights were in memory twice and the peak was 4.95 GB."""
        import llama_cpp
        if free_gb() < NEEDS_FREE_GB:
            raise target.NotNow(f"the judge needs {NEEDS_FREE_GB} GB available, and there are {free_gb():.1f}")
        self.model = llama_cpp.Llama(str(MODEL_DIR / MODELS[self.name]["file"]), n_ctx=CONTEXT_TOKENS, n_batch=BATCH, n_ubatch=BATCH,
                                     use_mmap=False, n_threads=self.threads, n_threads_batch=self.threads, seed=SEED, verbose=False)
        self.grammars = {name: llama_cpp.LlamaGrammar.from_json_schema(json.dumps(schema), verbose=False) for name, schema in rubric.ANSWER_SCHEMAS.items()}

    def key(self, criterion: str, prompt: str) -> str:
        return hashlib.sha256(json.dumps([MODELS[self.name]["sha256"], rubric.ANSWER_SCHEMAS[criterion], prompt]).encode()).hexdigest()[:20]

    def _raw(self, criterion: str, call: dict, words: str) -> str:
        prompt = chat(rubric.SYSTEM, words)
        key = self.key(criterion, prompt)
        if key not in self.cache:
            if self.cached_only or time.monotonic() > self.stop_at:
                raise NoAnswer(key)
            target.free_machine(target.window_owner())          # asked before every question. The answers so far are saved
            if self.model is None:
                self._load()
            raw = self.model.create_completion(prompt, max_tokens=ANSWER_TOKENS, temperature=0.0, grammar=self.grammars[criterion], stop=["<|im_end|>"])["choices"][0]["text"]
            self.cache[key] = raw
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as out:
                out.write(json.dumps({"key": key, "call": call["call"], "criterion": criterion, "raw": raw}) + "\n")
        return self.cache[key]

    def ask(self, criterion: str, call: dict) -> dict:
        """One verdict. For courtesy every line gets its own, and one bad line is enough to fail."""
        lines = rubric.agent_lines(call) if criterion == "courtesy" else [""]
        verdicts = [checked(self._raw(criterion, call, words), criterion, call, line) for words, line in zip(rubric.prompts(criterion, call), lines)]
        order = {False: 0, None: 1, True: 2}
        return min(verdicts, key=lambda v: order[v["pass"]])


def score_rows(rows: list[dict], name: str, threads: int, minutes: float, cached_only: bool = False) -> tuple[list[dict], int]:
    """Rows with a verdict on every question that applies, and how many questions are still open."""
    from p19_evals.textmode import finish_row
    judge, done, left = Judge(name, threads, cached_only), [], 0
    judge.stop_at = time.monotonic() + 60 * minutes
    verdicts = {row["call"]: {} for row in rows}
    for criterion in rubric.QUESTIONS:          # one question over all calls, so the model keeps its work on the question's text
        for row in (r for r in rows if rubric.applies(criterion, r)):
            try:
                verdicts[row["call"]][criterion] = judge.ask(criterion, row)
            except NoAnswer:
                left += 1
    for row in rows:
        if len(verdicts[row["call"]]) == sum(rubric.applies(c, row) for c in rubric.QUESTIONS):
            done.append(finish_row(row | {"verdicts": verdicts[row["call"]], "rubric": rubric.frozen_print()}))
    return done, left


def print_verdicts(rows: list[dict], show: str = "fail") -> None:
    for row in rows:
        for criterion, v in row["verdicts"].items():
            word = {True: "pass", False: "FAIL", None: "JUDGE ERROR"}[v["pass"]]
            if show == "all" or (show == "fail" and v["pass"] is not True):
                print(f"{row['call']:<7}{criterion:<20}{word:<12}{v['error'] or v['reason']}" + (f'\n{"":<27}"{v["quote"]}"' if v["quote"] else ""))
