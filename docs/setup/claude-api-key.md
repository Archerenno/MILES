# Claude API key (ML-16)

**Status: in use by Chat.** With a key set, sending a message in Chat calls Claude. Without a key, MILES starts normally and old conversation stays readable, but Chat can't send.

Everything goes in gitignored locations. Never paste the key into chat, issues, PRs, code or tests.

| What | Where |
|---|---|
| Claude API key | `.env`: `MILES_ANTHROPIC_API_KEY` |

## Getting the key into MILES

1. Sign in to the Claude Console at <https://platform.claude.com>.
2. If the account has no credit, add some under billing. API use is billed separately from a Claude subscription.
3. Under **API keys**, create a key named "MILES" and copy it. The Console shows it only once.
4. If there is no `.env` at the repo root yet, create one from the template: `cp .env.example .env`.
5. Paste the key after `MILES_ANTHROPIC_API_KEY=`, so the line looks like this (with your key, not this invented one):
   ```text
   MILES_ANTHROPIC_API_KEY=sk-ant-invented-000
   ```
6. Restart MILES. Settings are read once, at start.

MILES reads only `MILES_ANTHROPIC_API_KEY`. An `ANTHROPIC_API_KEY` in your shell is ignored on purpose, so a key meant for other tools never runs up MILES's bill, or the other way round. A blank or whitespace-only value counts as no key. A key with a space inside it or an odd character can't be used: MILES still starts, but Chat says the key looks wrong and can't send until you fix it and restart.

## The other three settings

All three have working defaults, so you don't need to set them. Each change needs a restart.

| Variable | Default | What it does |
|---|---|---|
| `MILES_AI_MONTHLY_CAP_NZD` | `30` | The monthly budget for Claude calls, in NZ dollars. Must be above 0. |
| `MILES_AI_HARD_STOP` | `false` | `true`: refuse every Claude call once the cap is reached. `false`: MILES keeps answering you in a cheaper, shorter form past the cap. |
| `MILES_AI_NZD_PER_USD` | `1.90` | The fixed exchange rate used to turn Claude's US-dollar prices into NZ dollars. Must be above 0. The default is deliberately on the high side, so spend is over-counted until you set the real rate. |

## A wrong value

A cap or rate that is 0, negative or not a number stops MILES from starting, and it names the setting without showing the value:

```text
MILES could not start: MILES_AI_MONTHLY_CAP_NZD: Input should be greater than 0
Fix it in .env or in the environment.
```
