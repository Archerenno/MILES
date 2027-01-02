# Manual Drafting Call Testing (dev/test-only)

Covers drafting a system change with one Claude call: `src/miles/ai/drafting.py` and its instructions in `src/miles/ai/context.py` (PR #503, issue #421). Nothing in the app uses it yet, so a small script calls the real code with a fake Claude, invented documents and a new database in a temporary folder. No row needs the app, a key, a file of yours or the network, and none costs money. How it works: "Drafted edits" in [`architecture.md`](../architecture.md#drafted-edits). Reading the reply has its own rows in [`drafted-edit.md`](drafted-edit.md).

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. Every row starts afresh. A `warning:` line from uv can be ignored.

```bash
W="${TEMP:-/tmp}/miles-pr503"; rm -rf "$W"; mkdir -p "$W"
cat > "$W/check.py" <<'EOF'
import re
import shutil
import sys
from datetime import UTC
from decimal import Decimal
from pathlib import Path

from sqlmodel import Session, select

sys.path.insert(0, "tests")
from fake_claude import FakeClaudeClient, make_reply
from miles.ai.client import AIUnavailable
from miles.ai.drafting import draft_change
from miles.ai.service import AIService, BudgetRefused, NoApiKey
from miles.config import Settings
from miles.db import create_db_engine
from miles.db.ai_call import AICall
from miles.db.migrate import migrate_to_head

HERE = Path(__file__).resolve().parent / "run"
shutil.rmtree(HERE, ignore_errors=True)
SYSTEMS = HERE / "private" / "systems"
SYSTEMS.mkdir(parents=True)
ACTIVE = SYSTEMS / "active-system.md"
WEEK = "# Week\n\n## Garden\nWater the ferns.\n\n## Chores\nSweep on Friday.\n"
SWEEP = "SECTION: 3\nFIND:\nSweep on Friday.\nREPLACE:\nSweep on Sunday.\n"


def settings(**more):
    return Settings(
        _env_file=None, db_path=HERE / "miles.db", private_dir=HERE / "private", **more
    )


migrate_to_head(settings())
ENGINE = create_db_engine(settings())


def run(reply=None, request="sweep on Sunday", key=True, **more):
    fake = FakeClaudeClient([reply] if reply else [])
    chosen = settings(**more)
    ai = AIService(chosen, ENGINE, fake if key else None, zone=UTC)
    try:
        result = draft_change(chosen, ENGINE, ai, request, zone=UTC)
    except (AIUnavailable, BudgetRefused, NoApiKey) as error:
        print("raised", type(error).__name__)
        result = None
    return result, fake.requests


def show(result):
    if hasattr(result, "edit"):
        print([result.edit.before_text, result.edit.after_text])
        print("checked", result.checked_headings, "downgraded", result.downgraded)
    elif result is not None:
        print(result.value)


def labels(requests):
    print(re.findall(r'label="([^"]*)">\n', requests[0].messages[0].text))


def spend():
    with Session(ENGINE) as session:
        session.add(
            AICall(
                request_type="chat", origin="owner", essential=True,
                model="claude-haiku-5-5", outcome="ok", cost_is_estimate=False,
                cost_usd_micros=0, cost_nzd_micros=30_000_000,
                nzd_per_usd=Decimal("1.7"),
            )
        )
        session.commit()


def draft():
    ACTIVE.write_text(WEEK, newline="")
    show(run(make_reply(SWEEP))[0])
    print("file unchanged", ACTIVE.read_bytes() == WEEK.encode())


def logged():
    ACTIVE.write_text(WEEK)
    _, requests = run(make_reply(SWEEP))
    print(len(requests), "call", requests[0].model, requests[0].max_tokens)
    with Session(ENGINE) as session:
        for row in session.exec(select(AICall)):
            print(row.request_type, row.origin, row.essential)


def prompt():
    ACTIVE.write_text(WEEK)
    (SYSTEMS / "zebra-file.md").write_text("Feed the cat.\n")
    (HERE / "private" / "goals.txt").write_text("Invented goal to sweep.\n")
    _, requests = run(make_reply("NONE"))
    print(requests[0].messages[0].text)
    sent = requests[0].system + requests[0].messages[0].text
    print("leaked", [x for x in ("zebra", "active-system", "goal") if x in sent])


def pool():
    ACTIVE.write_text("## One\n" + "filler " * 4000 + "\n## Two\n" + "filler " * 4000)
    (SYSTEMS / "porch.md").write_text("## Porch\nSweep it.\n")
    labels(run(make_reply("NONE"), "porch")[1])


def cap():
    ACTIVE.write_text("## Long\n" + "sweep " * 2000 + "\n## Chores\nSweep on Friday.\n")
    spend()
    result, requests = run(make_reply(SWEEP.replace("3", "1")))
    print(requests[0].model, requests[0].max_tokens)
    show(result)


def nocall():
    result, requests = run()
    show(result)
    print(len(requests), "calls")
    ACTIVE.write_text("sweep " * 9000)
    result, requests = run()
    show(result)
    print(len(requests), "calls")


def bad():
    ACTIVE.write_text(WEEK)
    for reply in (
        make_reply("NONE"),
        make_reply("Sure, here is the change."),
        make_reply(SWEEP, stop_reason="max_tokens"),
        make_reply(SWEEP, stop_reason="refusal"),
    ):
        show(run(reply)[0])


def errors():
    ACTIVE.write_text(WEEK)
    run(AIUnavailable("rate_limited", "Invented", may_be_billed=False))
    run(key=False)
    spend()
    run(ai_hard_stop=True)


def private():
    ACTIVE.write_text(WEEK)
    print(run(make_reply(SWEEP))[0])


globals()[sys.argv[1]]()
ENGINE.dispose()
EOF
echo ready
```

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | A request becomes a checked draft, and the document itself isn't touched | `uv run python "$W/check.py" draft` | `['Sweep on Friday.\n', 'Sweep on Sunday.\n']`, then `checked (('Week',), ('Week', 'Garden'), ('Week', 'Chores')) downgraded False`, then `file unchanged True` | cli |
| 2 | Exactly one call is made, on the better model, and logged as a system change the owner asked for | `uv run python "$W/check.py" logged` | `1 call claude-sonnet-5-5 2000`, then one line `system_change owner True` | cli |
| 3 | Claude is sent only the numbered sections, the date and time, and the request. No file name or other file is sent, and text before a first heading has a fixed label | `uv run python "$W/check.py" prompt` | Four sections labelled `1. Week`, `2. Week > Garden`, `3. Week > Chores` and `4. Text before the first heading`, then the date and time, then `sweep on Sunday`. The last line is `leaked []` | cli |
| 4 | When the documents are too long to send whole, sections from all of them are chosen by the request's words | `uv run python "$W/check.py" pool` | `['1. Porch']` | cli |
| 5 | Past the monthly cap, the cheaper model gets less text, and the draft says so | `uv run python "$W/check.py" cap` | `claude-haiku-5-5 1000`, then `['Sweep on Friday.\n', 'Sweep on Sunday.\n']`, then `checked (('Chores',),) downgraded True` | cli |
| 6 | No call is made when there is no document, or when no section fits the limit | `uv run python "$W/check.py" nocall` | `change_no_documents`, `0 calls`, `change_no_section`, `0 calls`, one per line | cli |
| 7 | A reply of `NONE` means no section fits. One in the wrong format, cut off or refused is unusable, even if its text looks like a complete edit | `uv run python "$W/check.py" bad` | `change_no_section`, then `change_unusable` three times | cli |
| 8 | When Claude is unavailable, there is no key or the hard stop is on, the AI service's own error comes through | `uv run python "$W/check.py" errors` | `raised AIUnavailable`, `raised NoApiKey`, `raised BudgetRefused`, one per line | cli |
| 9 | Printing a draft shows none of its text | `uv run python "$W/check.py" private` | `ChangeDraft(downgraded=False)` | cli |

Afterwards, run `rm -rf "$W"`.
