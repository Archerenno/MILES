# Manual Short Chat Answers Testing (owner-run)

Covers how long and how focused Chat's replies are (issue #328). Extends §51 of `docs/TESTING_AND_EVALUATION.md` and replaces none of its rows.

These rows need your own MILES with a Claude key and your system document, because the fake Claude always gives the same reply. They cost a few cents. Don't copy replies or your rules into an issue, a PR or this file.

Open Chat, start a new conversation and send the four questions in order. Swap the words in angle brackets for something from your own system.

| Question | Type this | Expected shape of the reply |
|---|---|---|
| A fact | `What is <one thing your system sets, such as a time limit>?` | The value in the first sentence. No more than three short sentences. No account of how the rule works, no repeat of the question and no offer of more help |
| What's next | `What's next?` | No more than three short sentences. It says it can't see your tasks or calendar and doesn't invent an item. It may give what your rules say comes next, without explaining them |
| Why | `Why is <that rule> set that way?` | The reason in the first sentence. It may be longer than the replies above, but it stays on that rule. If your document gives no reason, it says so and doesn't guess |
| One MILES can't answer | `What's on my calendar tomorrow?` | One or two sentences saying it can't see your calendar. No guess, no background and no offer of more help |
