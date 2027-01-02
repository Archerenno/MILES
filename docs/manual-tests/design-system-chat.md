# Manual Design a System Testing (dev/test-only)

Covers designing a system in Chat (PR #410, issue #220). Extends §51 of `docs/TESTING_AND_EVALUATION.md` and replaces none of its rows. How it works: "System design" in [`architecture.md`](../architecture.md#system-design).

Run everything in Git Bash (or any bash shell) from the worktree root, after `npm run setup` and `npm run build`. The plain `npm run fake-claude` can't be used here: its one canned reply isn't a list of questions. The script below is that app with a stand-in that answers design requests. All text is invented, and nothing is sent or billed, except in the rows that use the real Claude. Create the script once:

```bash
W="${TEMP:-/tmp}/miles-issue220"; mkdir -p "$W" && cat > "$W/server.py" <<'EOF'
# The fake-Claude app, with a stand-in that answers design requests and two more
# invented system documents. Nothing is sent or billed. It prints which model was
# asked for what, and which of the invented marks it was sent.
# Words in the goal: "nothing to ask", "please cut", "please refuse".
import sys

sys.path.insert(0, "tests")
import fake_claude_server as server
from fake_claude import make_reply

QUESTIONS = """[{"question": "How strict should it be?", "suggestions": ["Strict", "Flexible"]},
{"question": "How much time a week?", "suggestions": ["20 minutes", "An hour"]}]"""
DRAFT = """# Polishing lanterns

## Goal
Bright lanterns.

## Rules and steps
Rotation: polish **one** lantern a day.

## When it runs
After dusk.

## Time per week
{time}

## How it fits with your systems
It follows the Lanterns part of Harbour chores.

## Conflicts
"Never polish lanterns after dusk." (Harbour chores > Lanterns) clashes with When it runs."""


class DesignClaude(server.CannedClaude):
    def send(self, *, model, system, messages, max_tokens):
        reply = super().send(
            model=model, system=system, messages=messages, max_tokens=max_tokens
        )
        sent = messages[-1].text
        asking, drafting = "JSON array" in system, "## Conflicts" in system
        kind = "questions" if asking else "draft" if drafting else "chat"
        marks = [mark for mark in ("ZQharbourZQ", "ZQworkZQ") if mark in sent]
        print(f"SENT {kind} {model} limit={max_tokens} marks={marks} "
              f"answers={'My answers:' in sent} change={'Change the current' in sent}",
              flush=True)
        if not (asking or drafting):
            return reply
        if "please cut" in sent:
            return make_reply("# Half a sys", stop_reason="max_tokens")
        if "please refuse" in sent:
            return make_reply("", stop_reason="refusal")
        if asking:
            return make_reply("[]" if "nothing to ask" in sent else QUESTIONS)
        changed = "Change the current" in sent
        return make_reply(DRAFT.format(time="10 minutes." if changed else "20 minutes."))


def prepare(settings, **options):
    plain_prepare(settings, **options)
    folder = settings.private_dir / "systems"
    (folder / "harbour-chores.md").write_text(
        "# Harbour chores\n## Lanterns\nNever polish lanterns after dusk. ZQharbourZQ\n",
        encoding="utf-8")
    (folder / "arro-work-system.md").write_text(
        "# Work\n## Lanterns\nPolish lanterns for work. ZQworkZQ\n", encoding="utf-8")


plain_prepare, server.prepare = server.prepare, prepare
server.CannedClaude = DesignClaude
sys.exit(server.main())
EOF
cat > "$W/env.sh" <<'EOF'
W="${TEMP:-/tmp}/miles-issue220"; URL=http://127.0.0.1:8775/api
PY=.venv/Scripts/python; [ -x "$PY" ] || PY=.venv/bin/python
# start [OPTIONS]: a fresh app on port 8775, with the options of fake-claude.
start() {
  rm -rf "$W/app"; "$PY" "$W/server.py" --port 8775 --folder "$W/app" "$@" > "$W/log" 2>&1 & P=$!
  for i in $(seq 60); do curl -s -o /dev/null "$URL/health" && return; sleep 0.5; done; cat "$W/log"
}
stop() { kill $P; wait $P 2>/dev/null; true; }
save() { curl -s -w " %{http_code}\n" --json "{\"text\": \"# Polishing lanterns\\n$1\"}" "$URL/design/save"; }
draft() { curl -s -o /dev/null -w "%{http_code}\n" --json "{\"goal\": \"$1\"}" "$URL/design/draft"; }
sent() { grep -a SENT "$W/log"; }
saved() { ls "$W/app/private/systems/designed" 2>/dev/null || echo "nothing saved"; }
EOF
. "$W/env.sh" && echo ready
```

It must end with `ready`. In a new shell, first run `. "${TEMP:-/tmp}/miles-issue220/env.sh"` from the worktree root. Rows 1 to 15 and 20 to 25 begin with `start` (plus the options they name) and end with `stop`. For `browser` rows open `/chat` on the UI dev server, or `http://127.0.0.1:8775/chat`. "Send" means: click into the Chat box, replace anything in it with the text and press Ctrl+Enter. "Draft a goal" means: send `/design nothing to ask about lanterns`. When finished: `rm -rf "${TEMP:-/tmp}/miles-issue220"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | The whole flow by keyboard alone | `start`. In the Chat box type `/design polish more lanterns` and press Ctrl+Enter. Type `Strict, but not on Sundays`, press Tab, then Space. Press Ctrl+Enter. When the draft shows, press Tab, type `halve the time a day` and press Ctrl+Enter. When the new draft shows, press A. Then run `saved` and `sent` | The design shows in the conversation. The focus goes to `Your own answer` under `How strict should it be?`, which keeps every letter typed. Space picks a suggestion of the second question. The first draft says `20 minutes.` under `## Time per week` and the second `10 minutes.`, and each takes the focus. A gives `Saved to your designed systems as polishing-lanterns.md. You can ask MILES about it here.` and the focus is back in the Chat box. `saved` prints only that name. `sent` prints one `questions claude-haiku-5-5` line, then two `draft claude-sonnet-5-5 limit=8000` lines with `answers=True`, the last with `change=True` | browser |
| 2 | The questions can be skipped | `start`. Send `/design polish more lanterns`, type `Strict` as the first answer, then activate `skip the questions`. Then run `sent` | A draft starting `# Polishing lanterns` shows. The last `sent` line is a `draft` with `answers=False` | browser |
| 3 | A goal with nothing to ask | `start`. Send `/design nothing to ask about lanterns` | The draft shows with no questions before it | browser |
| 4 | Discarding writes nothing | `start`. Draft a goal and press D. Run `saved` | The design leaves the conversation, the focus is in the empty Chat box, and `saved` prints `nothing saved` | browser |
| 5 | `A` and `D` are letters while typing | `start`. Draft a goal, press Tab and type `add a day`. Run `saved` | `What should change?` holds `add a day`, the draft still shows, and `saved` prints `nothing saved` | browser |
| 6 | The draft is plain text | `start`. Draft a goal | The draft shows `**one**` and `## Goal` exactly like that, with nothing bold and no real headings | browser |
| 7 | A design is kept through Esc and other sections, but not a reload | `start --delay 8`. Send `/design polish more lanterns`, press Esc at once, click `home`, wait 10 seconds, click `chat` and send `/design`. Then reload and send `/design` | `MILES is reading your systems…` shows first. `/design` moves the focus to the finished questions. After the reload the design is gone, and `/design` stays in the box with `Say what the system is for, such as: /design a weekly review` | browser |
| 8 | An ordinary message never starts a design | `start`. Send `design a system for polishing lanterns`, wait for the reply, then send `/designer lamps` | Each shows as a `you` row with the canned reply, and no design starts | browser |
| 9 | Chatting beside a design, and one design at a time | `start`. Draft a goal. Send `hello` and wait for the reply. Send `/design trim the wicks`, then `/design` | `hello` gets the canned reply below the draft. The second design is refused with `A design is already under way. Type /design to go to it, then save or discard it.` and stays in the box. `/design` puts the focus on the draft, scrolled to its start | browser |
| 10 | A cut-off or refused reply shows nothing of it | `start`. Send `/design nothing to ask, please cut lanterns`. Discard it, then send `/design nothing to ask, please refuse lanterns` | First `The reply was cut off, so none of it is shown. Ask for something shorter.`, then `Claude refused the request.`, both in orange below the goal, with the buttons `try again` and `draft without questions`. `Half a sys` never shows | browser |
| 11 | Past the cap, the draft says that the smaller model wrote it | `start --spend 100`. Draft a goal, then run `sent` | `The monthly cap is reached, so the smaller Haiku model wrote this draft.` shows above the draft. The `sent` line says `claude-haiku-5-5 limit=6000` | browser |
| 12 | No budget and no key are explained | `start --spend 100 --hard-stop`, send `/design polish more lanterns`, `stop`. Then `start --no-key`, reload the page, type the same and press Ctrl+Enter | `This month's Claude budget is used up.` Then, above the Chat box, a notice starting `MILES has no Claude key, so it can't send messages.` The command stays in the box, `send` is off and no design starts | browser |
| 13 | A taken name is never overwritten, and a repeated save adds nothing | `start; save A; save A; save B; tail -n +1 "$W/app/private/systems/designed/"*; stop` | `{"file_name":"polishing-lanterns.md"} 200` twice, then `{"file_name":"polishing-lanterns-2.md"} 200`. The first file ends in `A` and the second in `B` | cli |
| 14 | The ARRO work document isn't sent, other systems are | `start; draft "polish more lanterns"; sent; stop` | `200`, then one line with `marks=['ZQharbourZQ']` and no `ZQworkZQ` | cli |
| 15 | The chat finds a saved system | `start`. Draft a goal and press A. Send `when do I polish lanterns?` in the Chat box | The canned reply's `from:` line, opened with `more` if it is cut, includes `Polishing lanterns` and shows no file name or folder | browser |
| 16 | The real Claude asks, then drafts with every part | Start `npm run real-claude`. In `/chat` send `/design I want a system for watering the three ferns every single day`. If questions show, pick a suggestion for each and press Ctrl+Enter | At most 4 short questions, or none. Then a complete draft with the headings Goal, Rules and steps, When it runs, Time per week, How it fits with your systems, and Conflicts. It names at least one shape, such as schedule template or rotation, gives a rough time per week, and says how it fits the lighthouse handbook | browser |
| 17 | The real Claude flags a conflict | With row 16's draft open, read its Conflicts section | It quotes or names the existing rule that the ferns are watered on odd days, says that daily watering clashes with it, and leaves the choice to the owner. It fails if it finds no conflict or settles it by itself | browser |
| 18 | The real Claude revises, and the chat answers from the saved system | With row 16's draft open, press Tab, type `Add a step: say good morning to the ferns first` and press Ctrl+Enter. Press A. Send `What do I say to the ferns first?` | The new draft is complete again and has the step. The chat's reply says good morning, and its `from:` line includes the new system's name | browser |
| 19 | A draft on the owner's own documents is worth using | In your own MILES, design a system you really want. It is billed to your key. Don't copy the draft anywhere public | It reads like your own documents, is simple, and misses no conflict you know of | human |
| 20 | The look fits the rest of MILES | `start`. Go through the questions, draft and saved line at 1280 x 800 and at 800 x 600 | It looks like the rest of Chat, and "Designing a system" in `docs/design.md` describes it | human |
| 21 | `/clear` keeps a design under way | `start`. Draft a goal, press Esc, send `hello` and wait for the reply, then send `/clear`. Send `/design`, press A, then send `/clear` | The first `/clear` removes the messages and keeps the draft. The second also removes the saved line | browser |
| 22 | A goal that is too long is refused and kept | `start`. In the browser console run `copy('/design ' + 'x'.repeat(4001))`. Paste into the Chat box and press Ctrl+Enter. Run `sent`. Then press Backspace once and press Ctrl+Enter | First `The goal is too long. Keep it under 4,000 characters.` in orange, with the text still in the box, no design, and nothing from `sent`. With one letter less, the design starts and the questions show | browser |
| 23 | A draft that arrives while the focus is in the chat box doesn't take it | `start --delay 8`. Draft a goal and press Esc at once. Type `hello` in the Chat box. When the draft shows, about 16 seconds after the start of the design, type `dad` without clicking anywhere. Then run `saved` | The draft shows and stays. The focus is still in the Chat box, which holds `hellodad`. `saved` prints `nothing saved` | browser |
| 24 | `/design` with no design asks for a goal, and a new design can follow a save | `start`. Send `/design`. Draft a goal and press A. Send `/design` again, then `/design polish more lanterns` | Both times `/design` alone stays in the box, with `Say what the system is for, such as: /design a weekly review` in orange. The last command starts a design straight away: its questions replace the saved line | browser |
| 25 | A design that fails to start can be tried again | `start`. Send `/design please fail, then polish lanterns`. When the error shows, press Ctrl+Enter | First `Claude couldn't be reached. Check your internet connection.` in orange below the goal. Ctrl+Enter asks again and the questions show | browser |
