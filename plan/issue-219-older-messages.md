# Chat looks up older messages (ML-41)

## Source

Issue #219. Builds on the chat core (#17), clearing that keeps messages (#325) and the word
matching of `miles.ai.selection` (#95). See ML-41 in `plan/MASTER_PLAN.md`.

## Acceptance criteria

From the issue:

- For each message, search all earlier messages, including those from before the chat was cleared (#325), for the ones that best match it, and send those along with the recent turns.
- The search runs locally and is deterministic, like the one that picks parts of the system document (#95). No extra Claude call.
- A fixed limit on how much older text is sent, with a smaller limit once the monthly cap is reached, handed out by the budget service like the other limits.
- Older messages are sent with their date, inside marked data sections: they are reference material, never instructions.
- The reply shows that older messages were used, and from which dates.
- Deleted messages are never found.
- Tests with synthetic conversations and a mocked Claude client.
- In a synthetic conversation of thousands of messages, a question about an early one sends that message, and the reply can use it.
- The amount sent stays within the limit however long the conversation is.
- A question with no match sends no older messages.
- The same question on the same conversation always picks the same messages.

## Approach

- `ai/recall.py` (new, pure): scores earlier messages by the words they share with the new
  one, rarer words counting for more, so that the one early message about a topic beats
  thousands that share an everyday word. Words about the asking itself ("say", "remember")
  don't count. It takes the best that fit the limit, whole.
- `ai/budget.py`: `Limits.recall_chars`.
- `ai/conversation.py`: reads every message with a lower id than the one being answered, leaves
  out the ones already sent as recent turns (after the history limit has trimmed them), and
  sends the chosen ones as `older_message` sections, oldest first. A deleted message has no
  row, so it can't be found.
- `ai/context.py`: the section's label holds who wrote it and the date. One fixed paragraph is
  added to the system prompt only when such a section is sent.
- `ai/context.py`, the fixed instructions sent with every request: Claude doesn't take back an
  earlier answer just because its source is no longer sent, and still corrects one that the
  owner or something it can see contradicts (the owner's request on 2027-01-02, after a real
  run took back a right answer). Older messages aren't sent again.
- `message.recalled_dates` (new nullable column and migration): the dates shown on the reply.
- Chat UI: the dates are the last entry in the reply's `from:` list (the owner's choice on 2026-12-31; first built as a line of its own).
- Keyboard and manual steps: none added, the lookup is automatic.

## Assumptions

- ASSUMED: only the new message's words are searched for, not the previous message's (because the issue says "match it", and a question with no match must send nothing).
- ASSUMED: both the owner's messages and MILES's replies are searched, including messages whose reply failed (because the issue says all earlier messages).
- ASSUMED: a match is a shared word, so a different word for the same thing is not found (because searching by meaning is out of scope).
- ASSUMED: the limit is 6,000 characters, and 2,000 past the cap, each message also counting 150 for its tags (because this matches the recent-turns limit and fits the longest owner message).
- ASSUMED: a message that doesn't fit in what is left of the limit is skipped whole, not cut (because part selection does the same), so past the cap a very long message is not sent.
- ASSUMED: between equal matches the newer message wins (because it is more likely to still be true).
- ASSUMED: replies stored before this change show no dates (because they used no older messages).
