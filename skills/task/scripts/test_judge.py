"""The judge agent's frontmatter and the shape of its rubric."""
import re
import sys
from pathlib import Path

import pytest
import yaml

SKILL_DIR = Path(__file__).resolve().parents[1]
STEPS = "spec|build|review|close|pr|decide|finish"
SOURCE = re.compile(rf"Source: `(?:{STEPS})` · [^·\"“”]+ · ~?\d+\.?$")


def read(*parts: str) -> str:
    return SKILL_DIR.joinpath(*parts).read_text(encoding="utf-8")


def rules_by_category() -> dict[str, list[str]]:
    section = read("judge", "rubric.md").split("\n## Rules\n", 1)[1].split("\n## ", 1)[0]
    rules, category = {}, None
    for line in section.splitlines():
        heading = re.match(r"### `([\w-]+)`$", line)
        if heading:
            category = heading.group(1)
            rules[category] = []
        elif line.startswith("- ") and category:
            rules[category].append(line)
    return rules


def test_judge_agent_is_a_read_only_goldfish() -> None:
    front = yaml.safe_load(read("agents", "judge.md").split("---\n")[1])
    tools = {t.strip() for t in front["tools"].split(",")}
    assert front["name"] == "judge"
    assert tools == {"Read", "Grep", "Glob"}, "the judge must have no tool that writes or runs commands"
    assert (front["model"], front["effort"]) == ("sonnet", "high")
    assert front["omitClaudeMd"] is True, "the judge must start without any CLAUDE.md"


def test_rubric_reads_the_requirements_and_decisions() -> None:
    rubric = read("judge", "rubric.md")
    intro = rubric.split("\n## ", 1)[0]
    assert "`acs.yaml`" in intro and "`comment`" in intro and "requirements" in intro
    assert "every decision your prompt lists" in intro
    signals = {m[0]: m[1] for m in re.findall(r"^- `([\w-]+)`: (.*)$", rubric, re.M)}
    assert all("`acs.yaml`" in signals[s] for s in ("against-decision", "scope-change"))
    spec = rules_by_category()["spec"]
    assert "`acs.yaml`" in next(r for r in spec if "criteria each trace to" in r)
    assert "`acs.yaml`" in next(r for r in spec if "`scope-change`" in r)
    assert "`acs.yaml`" in next(r for r in rules_by_category()["pr-open"] if "milestone diff" in r)


def test_every_rubric_rule_cites_its_source() -> None:
    rules = rules_by_category()
    assert rules, "the rubric has no category under Rules"
    for category, lines in rules.items():
        assert lines, f"category {category} has no rule"
        bad = [line for line in lines if not SOURCE.search(line)]
        assert not bad, f"rules of {category} whose source names no known step, quotes, or has no count: {bad}"


def rubric_values(section: str, indent: str) -> list[str]:
    body = read("judge", "rubric.md").split(f"\n## {section}\n", 1)[1].split("\n## ", 1)[0]
    return re.findall(rf"^{indent}- `([\w-]+)`:", body, re.M)


def test_task_py_accepts_the_rubric_values(tmp_path: Path, capsys) -> None:
    sys.path.insert(0, str(SKILL_DIR / "scripts"))
    import task

    judge = next(p for a in task.build_parser()._actions if a.choices and "judge" in a.choices
                 for p in [a.choices["judge"]])
    stops = next(a.choices for a in judge._actions if "--stop" in a.option_strings)
    assert list(stops) == list(rules_by_category()), "task.py judge --stop differs from the rubric's categories"
    verdicts, signals = rubric_values("Answer", "  "), rubric_values("Signals", "")
    assert verdicts == ["pass", "pass-with-notes", "escalate"] and len(signals) == 5
    (tmp_path / "acs.yaml").write_text("[]\n", encoding="utf-8")

    def answer(verdict: str, sigs: list[str], notes: list[str]) -> int:
        block = "judge:\n  verdict: %s\n  reason: r\n  signals: [%s]\n  notes: [%s]\n" % (
            verdict, ", ".join(sigs), ", ".join(notes))
        return task.main([str(tmp_path), "judge", "--stop", "spec", "--target", "F1.1-x",
                          "--answer", "```yaml\n%s```\n" % block])

    assert answer("pass", [], []) == 0
    assert answer("pass-with-notes", [], ["n"]) == 0
    assert all(answer("escalate", [s], []) == 0 for s in signals)
    assert answer("escalate", signals, []) == 0
    assert answer("approve", [], []) == 1
    assert answer("escalate", ["gut-feeling"], []) == 1
    capsys.readouterr()


def test_judge_reads_the_answer_from_a_file(tmp_path: Path, capsys) -> None:
    sys.path.insert(0, str(SKILL_DIR / "scripts"))
    import task

    (tmp_path / "acs.yaml").write_text("[]\n", encoding="utf-8")
    reason = "keeps `$(rm -rf ~)` and `whoami` as text"
    reply = tmp_path / "reply.md"
    reply.write_text('```yaml\njudge:\n  verdict: pass\n  reason: "%s"\n  signals: []\n  notes: []\n```\n' % reason,
                     encoding="utf-8")
    judge = [str(tmp_path), "judge", "--stop", "spec", "--target", "F1.1-x"]
    assert task.main(judge + ["--answer-file", str(reply)]) == 0
    recorded = yaml.safe_load((tmp_path / "judge.yaml").read_text(encoding="utf-8"))
    assert [e["reason"] for e in recorded] == [reason]
    assert task.main(judge + ["--answer-file", str(tmp_path / "missing.md")]) == 1
    with pytest.raises(SystemExit):
        task.main(judge + ["--answer", "x", "--answer-file", str(reply)])
    assert len(yaml.safe_load((tmp_path / "judge.yaml").read_text(encoding="utf-8"))) == 1
    capsys.readouterr()
    call = read("judge", "call.md").split("\n## Record\n", 1)[1]
    assert "--answer-file <file>" in call and '--answer "<reply>"' not in call


def test_autonomy_example_starts_every_category_in_shadow() -> None:
    example = yaml.safe_load(read("autonomy.example.yaml"))
    assert list(example) == list(rules_by_category()), "autonomy.example.yaml differs from the rubric's categories"
    assert {c: e["mode"] for c, e in example.items()} == dict.fromkeys(example, "shadow")
    models = {"spec": "opus", "build-ask": "opus", "findings": "sonnet", "manual-checks": "sonnet",
              "pr-open": "sonnet", "feedback": "sonnet", "close": "haiku"}
    assert {c: e["model"] for c, e in example.items()} == models


def categories_named(path: Path) -> set[str]:
    return set(re.findall(r"judge category `([\w-]+)`", path.read_text(encoding="utf-8")))


def test_task_stops_name_their_category_and_call_passes_the_model() -> None:
    expected = {"pr.md": {"pr-open"}, "feedback.md": {"feedback"}, "finish.md": {"close"}, "close.md": {"close"}}
    named = {step: categories_named(SKILL_DIR / "steps" / step) for step in expected}
    assert named == expected
    flow_steps = SKILL_DIR.parent / "flow" / "steps"
    everywhere = set().union(*named.values(), *(categories_named(flow_steps / s) for s in ("spec.md", "build.md", "close.md")))
    assert everywhere == set(rules_by_category()), "a rubric category is named by no stop, or a stop by none"
    spawn = read("judge", "call.md").split("\n## Spawn\n", 1)[1].split("\n## ", 1)[0]
    assert "pass `model`" in spawn and "autonomy.yaml" in spawn and "pass no `model`" not in spawn


def test_pr_open_rubric_checks_a_milestone_diff() -> None:
    rules = rules_by_category()["pr-open"]
    assert any("milestone diff" in r and "a later milestone completes" in r and "`against-decision`" in r for r in rules)
    assert any("no `mergeable_alone` reason" in r and "`doubt`" in r for r in rules)


def test_findings_rubric_escalates_an_unproven_wontfix() -> None:
    rules = [r.split("Source:")[0] for r in rules_by_category()["findings"]]
    proof = [r for r in rules if "independent" in r and "cannot occur" in r]
    assert len(proof) == 1
    assert all(w in proof[0] for w in ("`wontfix`", "`blocker`", "`should-fix`", "`file:line`", "unlikely",
                                       "out of scope", "`low` confidence", "`doubt`", "`R-n`"))
    severity = next(r for r in rules if "severity rule" in r)
    assert "except" in severity and "independent" in severity


def test_feedback_rubric_passes_push_and_replies() -> None:
    rules = rules_by_category()["feedback"]
    assert any("plain push" in r and "replies" in r and "not `irreversible`" in r for r in rules)
    assert any("--force-with-lease" in r and "stays `irreversible`" in r for r in rules)
    assert any("`reason`" in r and "`R-n`" in r for r in rules)
    assert any("`🤖 *Written by Claude (AI assistant) on behalf of the PR author.*`" in r and "note" in r
               for r in rules)


def test_rubric_proposes_a_follow_up_for_an_improvement() -> None:
    for category in ("spec", "build-ask"):
        rules = [r for r in rules_by_category()[category] if r.lower().lstrip("- ").startswith("an improvement")]
        assert len(rules) == 1, category
        rule = rules[0].split("Source:")[0]  # the source keeps what the owner answered before follow-ups existed
        assert "proposing a follow-up" in rule and "pending item" not in rule, category


def test_close_rubric_passes_the_folder_removal() -> None:
    rules = rules_by_category()["close"]
    assert any("removal of the task folder" in r and "not `irreversible`" in r and "restore" in r for r in rules)


def test_close_rubric_checks_globs_and_follow_ups() -> None:
    rules = rules_by_category()["close"]
    assert any("`--exclude` glob" in r and "evidence" in r and "attachment" in r and "note" in r for r in rules)
    assert any("`FU-n`" in r and "`done`" in r and "`dropped`" in r and "note" in r for r in rules)
    asked = [r.split("Source:")[0] for r in rules]
    assert not [r for r in asked if "`P-n`" in r or "pending" in r]


def test_rubric_covers_every_category() -> None:
    categories = ["spec", "build-ask", "findings", "manual-checks", "pr-open", "feedback", "close"]
    rules = rules_by_category()
    assert list(rules) == categories, f"rubric categories {list(rules)}, expected {categories}"
    assert all(rules.values()), "a category has no rule"
