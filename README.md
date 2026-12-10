# ai-prompt-eval

A small command-line scorer for model answers. It reads a rubric of atomic pass/fail checks and reports which ones the answer meets.

Supervised fine-tuning (SFT) trains a model on each prompt paired with a gold answer, so the update pulls the model's tokens toward that answer. Reinforcement learning from human feedback (RLHF) trains a reward model on human comparisons between two answers, then updates the model to raise that reward while a penalty keeps the policy near the SFT model. This CLI grades one answer with explicit pass/fail checks, which is the record an eval set keeps before any training run uses it.

## Run

From this directory, with Python 3.11 or newer (the standard library is enough):

```bash
python3 -m prompt_eval --answer samples/gold_answer.md --rubric samples/rubric.json
```

The process prints one line per check. It exits 0 when every check passes, 1 when any check fails, and 2 when the answer or the rubric cannot be read.

```bash
python3 -m unittest discover -s tests -t .
```

## Samples

- `samples/prompt.txt` is the instruction the gold answer responds to.
- `samples/gold_answer.md` is an answer written to pass the rubric.
- `samples/rubric.json` sets a word limit, a required section, and an exact bullet count.

## Checks

Each object in `checks` needs a unique `id` and a `type`.

| type | passes when |
| --- | --- |
| `word_limit` | the answer has at most `max_words` whitespace-separated tokens (Markdown markers count) |
| `required_section` | an ATX heading (`#` through `######`) matches `heading`, ignoring case |
| `exact_bullet_count` | the number of unordered Markdown bullets (`-`, `*`, or `+`) equals `count` |

When `exact_bullet_count` includes `section`, only bullets under the first matching heading are counted, through nested headings, and stopping at the next heading of the same or higher level. Fenced code blocks are not special-cased.
