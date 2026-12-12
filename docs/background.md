# Where this came from

I'm Divyanshu, a CS junior at ASU. I kept reading about one problem and wanted to understand it
properly: an agent hooked up to real tools inherits whatever access those tools have, and a single
sentence hidden in a document it fetches can quietly redirect it. No stolen credentials, no
malware, just text. So I built something that stands in the way.

[PROJECT_SPEC.md](../PROJECT_SPEC.md) is the plan I started from in version 0.1. Some of it has
changed since: the scanner now has a learned part, the dashboard has sign-in, and the gateway
connects to real servers.

## The classes behind it

I didn't want this to be a tutorial clone of some gateway pattern I found online. Once the core spec was working, I went back through and made sure the harder design decisions actually reflected what I've learned at ASU so far, instead of just picking the first approach that worked:

- **CSE 365 (Information Assurance), which runs on pwn.college**: this is the whole reason the project exists. The scanner and the threat model in [threat-model.md](threat-model.md) are basically me applying that class to a problem nobody assigned me.
- **CSE 355 (Theory of Computation) and CSE 310 (Data Structures & Algorithms)**: the scanner's rules are, honestly, just finite-automaton pattern matching, and I wrote the doc to say that plainly instead of hiding it behind "AI security" language. Rules run in one pass per category, not a naive loop per rule.
- **IEE 380 (Probability & Statistics)**: the risk score isn't a bag of if-statements. It's a noisy-OR combination of independent rule weights, which is a real way to combine weak evidence, not just clipping a sum at 1.0. `scripts/llm_judge_eval.py` reports precision and recall for the same reason, since that's the actual vocabulary for judging a classifier.
- **FSE 294 (SQL) and CSE 412 (Databases)**: the audit log schema has real indices and isn't just a JSON blob dumped into a table.
- **FSE 394 and DAT 301 (data analysis in Python and R)**: the dashboard's activity feed computes block-rate and top-denied-tools with actual SQL aggregation, not a Python loop pretending to be one.
- **CSE 360 (Software Engineering)**: the whole thing was built one commit per unit, tests next to the code that needs them, CI on every single push. Not because a rubric said so, but because that's genuinely how I'd want to hand this off to someone.
- **CSE 464 (Software QA and Testing), which I'm in right now**: [test-plan.md](test-plan.md) isn't just "we have tests." It splits black-box from white-box and says outright what isn't covered yet.
- **CSE 330 (Operating Systems)**: Docker isn't just "it runs in a container" here; it's the actual process isolation boundary between the gateway and the dashboard, and I mean that specifically, not as a buzzword.
- **CSE 301 (Computing Ethics)**: the "Responsible use" section in the threat model doc isn't boilerplate. I wrote it because a security tool that nobody can inspect isn't one you should trust, and I wanted that stated, not implied.
- **CSE 471 (Intro AI), also in progress**: `scripts/llm_judge_eval.py` is me actually testing the assumption that a heuristic scanner is "good enough" against a real learned judge, instead of just asserting it.
- **CSE 485 (Capstone), which starts for real this semester**: this is the bar I held the whole thing to, would I actually be comfortable showing this to a sponsor, not just turning it in.

If you made it this far, thanks for reading. Open an issue or reach out if something looks off; I'd genuinely like to know.
