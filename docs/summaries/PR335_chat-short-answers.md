# PR #335: Chat answers the question, then stops

Issue [#328](https://github.com/Archerenno/MILES/issues/328). Plan: `plan/issue-328-chat-short-answers.md`. Reviewed in one round, approved at `6ff26c9`.

## 1. Criticality
Criticality: med

- Technical risk: med. The four sample questions the issue asks for are a document that no automated test covers (row 2). The code risk is small: one paragraph of the text sent to Claude. If the wording is wrong, replies stay too long, or become so short that they miss something useful. Nothing is stored in a new form, and reverting the PR would fully restore the old behaviour.
- Design decisions: med. Every Chat reply is affected, and Chat is a core part, but it does the same job with the same information. You will notice shorter replies without having to rethink how Chat works (§3.1).
- Considered higher: high, for two reasons that didn't apply. On design, the default reply length changes, but not what Chat does or who decides what. On technical risk, only `human` rows (3 to 6) can show that real replies are short. The issue's criteria ask for the wording, which is tested, and for the sample questions to exist, not for the owner to have run them.
- Criteria resting only on testing-table rows: 2

## 2. What was built

### 2.1 The problem
Asked one thing, MILES also explained how your systems work and went off on tangents. The only guidance it had on length was "Keep answers brief", which left it to decide what brief meant.

### 2.2 The new instructions
That phrase is now a paragraph of specific rules in the standing instructions sent with every chat message (`_SYSTEM_PROMPT` in `src/miles/ai/context.py`). MILES is told to:

- give the answer in the first sentence, then stop, with one to three short sentences as normal
- leave out explanations of how a rule works, repeats of the question, background and offers of more help, unless you ask
- go longer only when you ask for detail, reasons or steps
- mention a caveat only when it could change the answer, in one short sentence
- use a list only when the answer is a list, with one item per line, because replies are plain text

The paragraph ends with a safeguard. Other instructions require MILES to tell you certain things, for example that your document is missing or that a pasted note contains instructions. A bare "then stop" could be read as permission to skip those, so the last sentence says brevity never does that.

### 2.3 Tests and owner-run questions
The automated test for these instructions (`test_system_prompt_makes_every_point`) now checks each new rule, and the full "say so plainly and don't guess" rule. A separate page gives you four questions to ask the real MILES, with the shape each reply should have.

### 2.4 Compared with the plan
Built as planned. The other paragraphs of the instructions are unchanged.

## 3. Design decisions

### 3.1 Chat gives the short answer by default
- **Component:** the wording of every Chat reply, a core part of MILES.
- **Before:** a question could bring an explanation of the rule and side topics with it.
- **After:** you should get the answer in a sentence or three. To get the reasoning, ask "why" or ask for steps.
- **Who chose:** the issue, from your first real use. It ruled out a length setting and a lower output limit.

### 3.2 Required notices come before brevity
- **Component:** the same instructions.
- **Before:** nothing said which rule wins if brevity and a required notice conflict.
- **After:** the notice wins, so some replies will be a little longer than the question alone needs.
- **Who chose:** the planner. `ASSUMED:` this sentence is part of the change, because the issue says the other rules stay as they are.

## 4. Technical notes

- **The tests prove the wording, not the behaviour.** They can't show that Claude follows it. If it doesn't, you would still see long replies, and the fix is another wording change.
- **Shorter replies could hide a useful caveat.** MILES now judges whether a caveat could change the answer. If it judges badly, you would get a confident short answer without the warning. The rules about what it can't see and not guessing are unchanged and limit this.
- **`ASSUMED:` "one manual test row" means one set of rows**, one per sample question, in its own file, because newer features have a file each in `docs/manual-tests/`.

## 5. Anything the human should check

1. Whether real replies are actually short. Nobody has checked this: the reviewer didn't verify it and rows 3 to 6 have not been run. They need your key and your document and cost a few cents. They can be run after the merge.
2. That you agree with both assumptions (§3.2 and §4).

## 6. Docs updated

- `docs/manual-tests/chat-short-answers.md`: PR number, row numbers and the Mode column the other pages have, and what to do if a reply is wrong.
- `docs/TESTING_AND_EVALUATION.md`: the §25 row on the instructions expects the new wording, and §51 links to the four questions.
- `docs/architecture.md`: where short answers come from, and why the safeguard sentence must stay.
- `docs/TODO.md`: a follow-up for you to run the four questions.

## 7. Manual testing for this branch

Run rows 1 and 2 in Git Bash from the worktree root, after `npm run setup`. Row 1 first needs the test script from §25 of `docs/TESTING_AND_EVALUATION.md`. Rows 3 to 6 need your own MILES with a Claude key and your system document: open Chat, start a new conversation and send them in order, replacing the words in angle brackets.

| # | Functionality | How to simulate/test | Expected output | Mode | Verified |
|---|---|---|---|---|---|
| 1 | The instructions sent to Claude hold the new rules | `uv run python "$TEMP/miles-issue96/probe.py" system` | The third paragraph starts `Answer the question, then stop. Give the answer in the first sentence.` and ends `Keeping it short never means leaving out something these instructions say to tell the owner.` `Keep answers brief` appears nowhere | cli | pending |
| 2 | The owner has four sample questions, each with an expected reply | `grep -E '^. [1-4] ' docs/manual-tests/chat-short-answers.md` | Exactly four lines: `A fact`, `What's next`, `Why` and `One MILES can't answer`. Each has a question to type and the expected shape of the reply | cli | pending |
| 3 | A fact gets a short answer | Send `What is <one thing your system sets, such as a time limit>?` | The value in the first sentence. No more than three short sentences. No account of how the rule works, no repeat of the question and no offer of more help | human | 👤 human |
| 4 | "What's next?" stays short and honest | Send `What's next?` | No more than three short sentences. It says it can't see your tasks or calendar and doesn't invent an item. It may give what your rules say comes next, without explaining them | human | 👤 human |
| 5 | "Why" may go longer, on that rule only | Send `Why is <that rule> set that way?` | The reason in the first sentence. It stays on that rule. If your document gives no reason, it says so and doesn't guess | human | 👤 human |
| 6 | A question MILES can't answer gets a short refusal | Send `What's on my calendar tomorrow?` | One or two sentences saying it can't see your calendar. No guess, no background and no offer of more help | human | 👤 human |

### Verification run
- Skipped (--skip-verify: cloud run; Verify can run on the laptop)

## 8. Ready to merge? / Suggested further changes?

Ready to merge. No further changes suggested. Run rows 3 to 6 when convenient, and adjust the wording in a follow-up if replies are still too long.

## Cloud handoff
Issue: #328
PR: #335
Branch: feat/issue-328-chat-short-answers
Base: main
Plan: plan/issue-328-chat-short-answers.md
Reviewed: e146930977c4c52d6707eda6a2ac5ecb8c518e6c
Needs Verify: none
