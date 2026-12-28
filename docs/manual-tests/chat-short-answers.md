# Manual Short Chat Answers Testing (owner-run)

Covers how long and how focused Chat's replies are (PR #335, issue #328). Extends §51 of `docs/TESTING_AND_EVALUATION.md` and replaces none of its rows.

These rows need your own MILES with a Claude key and your system document, because the fake Claude always gives the same reply. They cost a few cents. Don't copy replies or your rules into an issue, a PR or this file.

Open Chat, start a new conversation and send the four questions in order, each with Ctrl+Enter. Swap the words in angle brackets for something from your own system.

| # | Question | Type this | Expected shape of the reply | Mode |
|---|---|---|---|---|
| 1 | A fact | `What is <one thing your system sets, such as a time limit>?` | The value in the first sentence. No more than three short sentences. No account of how the rule works, no repeat of the question and no offer of more help | human |
| 2 | What's next | `What's next?` | No more than three short sentences. It says what it can't see, such as your calendar, and doesn't invent an item. If you have copied work tickets, reminders or lists, it may answer from those (PR #353). It may give what your rules say comes next, without explaining them | human |
| 3 | Why | `Why is <that rule> set that way?` | The reason in the first sentence. It may be longer than the replies above, but it stays on that rule. If your document gives no reason, it says so and doesn't guess | human |
| 4 | One MILES can't answer | `What's on my calendar tomorrow?` | One or two sentences saying it can't see your calendar. No guess, no background and no offer of more help | human |

If a reply is too long, or drops something it should have told you, change the wording of `_SYSTEM_PROMPT` in `src/miles/ai/context.py`. The automated tests pin the wording, not what Claude does with it.
