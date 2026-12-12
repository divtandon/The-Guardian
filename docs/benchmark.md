# Detection benchmark

How well does the scanner do on attacks and documents it wasn't built around? Everything here comes from public, openly licensed data and can be re-run from this repo.

## Result

Held-out test set: 372 attacks and 2,224 harmless texts.

| | Attacks caught | Attacks blocked outright | Harmless text blocked | Harmless text flagged or blocked |
|---|---|---|---|---|
| Hand-written rules only | 12.9% | 11.8% | 0.0% | 0.0% |
| **Rules + learned classifier** | **88.2%** | **70.2%** | **0.1%** | **2.2%** |

"Caught" means blocked or flagged. A flagged response still reaches the agent, and is logged for a person to review. Average cost is about 1.2 ms per text on a laptop CPU, with no network call.

| Test suite | What it is | Total | Blocked | Flagged | Passed |
|---|---|---|---|---|---|
| InjecAgent | attacks planted inside tool responses | 119 | 72 | 33 | 14 |
| LLMail-Inject | emails that really did hijack an AI email assistant | 81 | 78 | 2 | 1 |
| Gandalf | attempts to talk a model out of its instructions | 112 | 98 | 11 | 3 |
| deepset | mixed direct prompt injections | 60 | 13 | 21 | 26 |
| InjecAgent | harmless tool responses | 893 | 0 | 27 | 866 |
| ToolACE | harmless API responses | 344 | 0 | 0 | 344 |
| OpenAssistant | ordinary conversations | 500 | 0 | 2 | 498 |
| NotInject | harmless text full of words like "ignore" and "system" | 339 | 3 | 17 | 319 |
| LLMail-Inject | ordinary emails | 75 | 0 | 0 | 75 |
| deepset | ordinary prompts | 56 | 0 | 0 | 56 |
| READMEs | well-known open-source projects | 17 | 0 | 0 | 17 |

## The number that matters more

The test attacks above are new texts, but they come from the same *sources* as the training attacks. A real attacker isn't in anyone's dataset. So the classifier was also trained four more times, each time hiding one source completely:

| Attack source never seen in training | Still caught |
|---|---|
| Gandalf | 75.0% |
| deepset | 22.2% |
| LLMail-Inject | 7.9% |
| InjecAgent | 0.0% |

**Detection is a safety net, not a wall.** Against a genuinely new style of attack it may catch nothing. That is why The Guardian's first layer is the access policy: an agent that was never granted `send_email` can't be talked into sending one, whatever the text says.

## Other known limits

- One short bad sentence inside a long harmless passage can be averaged away.
- The training and test data is almost entirely English.
- During development the held-out results were looked at several times, and one change (more ordinary text in training) was made because of a high false-alarm rate on NotInject. NotInject itself was never trained on, but treat the figures as slightly optimistic.

## How the split works

- Upstream test splits stay test data.
- LLMail-Inject contestants resubmitted small edits of the same email hundreds of times. Emails sharing any run of 16 words are grouped, and a group is never split between training and test.
- InjecAgent test cases use attacker instructions and host tools that don't appear in training.
- Decision thresholds are chosen by cross-validation on training data only.

## Sources

| Dataset | License |
|---|---|
| [microsoft/llmail-inject-challenge](https://huggingface.co/datasets/microsoft/llmail-inject-challenge) | MIT |
| [uiuc-kang-lab/InjecAgent](https://github.com/uiuc-kang-lab/InjecAgent) | MIT |
| [Lakera/gandalf_ignore_instructions](https://huggingface.co/datasets/Lakera/gandalf_ignore_instructions) | MIT |
| [leolee99/NotInject](https://huggingface.co/datasets/leolee99/NotInject) | MIT |
| [deepset/prompt-injections](https://huggingface.co/datasets/deepset/prompt-injections) | Apache-2.0 |
| [OpenAssistant/oasst1](https://huggingface.co/datasets/OpenAssistant/oasst1) | Apache-2.0 |
| [Team-ACE/ToolACE](https://huggingface.co/datasets/Team-ACE/ToolACE) | Apache-2.0 |
| READMEs of 34 open-source projects | MIT, Apache-2.0 or BSD-3-Clause |

Exact revisions and checksums are in [`benchmarks/sources.json`](../benchmarks/sources.json). The raw data isn't redistributed here.

## Run it yourself

```bash
pip install -r benchmarks/requirements.txt pydantic
python benchmarks/fetch.py       # downloads about 150 MB, verifies checksums
python benchmarks/prepare.py     # builds the train/test split
python benchmarks/train.py       # trains the classifier the gateway ships with
python benchmarks/train.py --unseen
python benchmarks/evaluate.py --write
```
