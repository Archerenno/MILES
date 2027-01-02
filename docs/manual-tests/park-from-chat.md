# Manual Park From Chat Testing (dev/test-only)

Covers `/park` in Chat and what Chat knows about parked tasks (issue #512). How it works: "Parking from Chat" in [`architecture.md`](../architecture.md#parking-from-chat). The automated checks are `tests/test_park.py` and `frontend/src/sections/ChatPark.test.tsx`.

Run everything in Git Bash from the worktree root, after `npm run setup`. All data is invented and lives in the temporary folder. Nothing calls Claude or costs money, except the `human` row. Never point it at `private/`.

In one window run `npm run fake-claude -- --port 8775 --folder "$TEMP/miles-issue512"` (the folder must not exist yet) and start the UI dev server. In another:

```bash
J="$TEMP/miles-issue512/private/journal.md"
mkdir -p "$(dirname "$J")"
printf '# Journal\r\n\r\nTyped by hand.\r\n\r\n## Currently parked\r\n\r\nNone yet.\r\n\r\n## Later\r\n' > "$J"
cp "$J" "$J.before"
```

Open `/chat` and use only the keyboard. Do the rows in order. When finished: `rm -rf "$TEMP/miles-issue512"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A park is saved and said | Type `/park ABC-123 tiring` and press Ctrl+Enter | One muted line under the conversation: `Parked ABC-123 (tiring). It comes back on <tomorrow>, for 15 minutes at the start of the first work block.` The box is empty and keeps the focus. No message or reply appears | browser |
| 2 | Only the entry is added, with the file's line endings | `diff "$J.before" "$J"; grep -c $'\r$' "$J"; wc -l < "$J"` | The diff shows only `None yet.` replaced by the four lines of the entry. The two numbers are equal | cli |
| 3 | A repeated task adds nothing | Type `/park abc-123 dull`, Ctrl+Enter | `That task is already under Currently parked. Nothing was added.` in the attention colour. The text stays in the box. The file is unchanged | browser |
| 4 | A missing reason shows how to type it | Replace the text with `/park XYZ-9`, Ctrl+Enter | `Nothing was saved. Type /park, then the task, then a one-word reason, on one line. For example: /park ABC-123 tiring`. The text stays | browser |
| 5 | The parked section is sent for a question | Send `what are my parked tasks?`. Then open the sources under the reply | The canned reply appears, and its `from:` line includes `Journal` | browser |
| 6 | A damaged file is never written | `printf '\0' >> "$J"`, then send `/park XYZ-9 later` | `Nothing was saved: journal.md looks damaged. ...`. The text stays. `tail -c 1 "$J" \| od -c` still shows `\0` | browser |
| 7 | A missing file is created | `rm "$J"`, then press Ctrl+Enter again. Then `cat "$J"` | The success line, and a file holding `## Currently parked`, a blank line and the entry for `XYZ-9` | browser |
| 8 | A file another program holds open (Windows only) | Open `$J` in a program that locks it, then send `/park QRS-1 later` | `Nothing was saved: MILES couldn't write journal.md. ...`, the text stays and the file is unchanged. No `.tmp` file is left beside it | human |
| 9 | The real Claude names the parked tasks | In your own MILES with a Claude key, start a new conversation and ask `what are my parked tasks?`. Costs a few cents. Don't copy the reply anywhere public | Each task under "Currently parked" with the date it comes back. No mention of a paper journal | human |
