<p align="center">
  <img src="docs/images/banner.png" alt="MILES: my systems, enforced. Master Integration Lifestyle &amp; Execution System" width="100%">
</p>

**MILES** is a personal system manager that runs on my own computer. It brings the systems I live by (tasks, calendar, work priorities, day plans and goals) into one place, holds me to their rules and automates the routine parts. MILES is also the name of the AI built into it.

**The #1 goal is to make me more productive over the long term**: enforce my systems, keep improving them, get rid of bad habits and cut the time it all takes to run.

> [!NOTE]
> MILES is in active development and built for one person: me. The code is public, but my data isn't: it lives in a folder that git ignores and is never committed.

## What it does

| | Feature | Status |
|---|---|---|
| 🖥️ | **Desktop app:** a local server and database, with a dark, keyboard-first window | Foundation built |
| 💬 | **Chat:** ask MILES about my systems, within a monthly AI budget | Backend built, screens in progress |
| ✏️ | **Design a system:** I type `/design` and a goal in the chat, MILES drafts a written system that fits my others, and saves it once I approve | Built |
| 🧩 | **Systems:** describe any personal system using a small set of building blocks | In progress |
| ✅ | **Tasks:** an inbox, ordered lists, due dates, repeats and checklists | In progress |
| 📅 | **Calendar:** work and personal events in one place, read-only | In progress |
| 📈 | **Activity history:** what I did, skipped or changed, and why | In progress |
| ⚖️ | **Rules engine:** applies my rules exactly and holds me to them | Planned |
| 🗓️ | **Daily plan:** drafts tomorrow for me to approve | Planned |
| 🎙️ | **Voice:** push-to-talk, transcribed on my computer | Planned |
| ⏱️ | **Focus timer:** measures my real productive hours | Built |

The full list is in the [master plan](plan/MASTER_PLAN.md).

## How it works

Rules are run by code, never by AI. The AI can explain a rule or help me write one, but it never decides the outcome. This is the design MILES is being built towards:

```mermaid
flowchart LR
    me([Me]) <--> app[MILES app]
    app <--> rules[Rules engine<br/>plain code, exact answers]
    app <--> ai[MILES AI<br/>explains and suggests]
    rules <--> data[(My data<br/>on my computer)]
    ai -. asks .-> rules
```

My data is stored on my computer. When I chat, MILES sends the Claude API my message, recent messages, and an outline of my systems document and the document itself (only the most relevant parts if it's too long, or the monthly AI cap is reached). It also searches my other systems, notes, reminders, lists, goals and copied work tickets on my computer, and sends only the best matching parts, not the whole database. When I design a system, it sends my goal, answers and draft, my systems document in the same way, and the headings and some parts of my other systems, except my work one.

**Built with** Python, FastAPI and SQLite, React and TypeScript, and the Claude API. The [architecture guide](docs/architecture.md) covers how the parts fit together, and the [design guide](docs/design.md) covers the look.

## How it's built

Most of MILES is written by a pipeline of AI agents that I direct. I write a GitHub issue and run `/autoship <issue>`. Separate agents then plan it, build it, review it and test it in the running app. Low and medium-risk changes merge on their own once they pass. High-risk changes wait for my review. My development process, named Conductor is currently a private repo but keep an eye out for a public release. In the meantime, flick me a DM if you want access.

<details>
<summary><b>See my original sketch of how the agents interact</b></summary>
<br>
<img width="700" alt="Hand-drawn sketch of how the pipeline's agents interact" src="https://github.com/user-attachments/assets/6180cbe8-5565-4c4c-82c7-9016937b5c6a">
</details>

More in the [pipeline guide](docs/pipeline.md).

## Quick start

You need [uv](https://docs.astral.sh/uv/) and Node.js 26. From the repo root:

```powershell
npm run setup    # install everything
npm run build    # build the UI
uv run miles     # open MILES
```

It's early, so for now the window shows only a simple Home page, Chat, the calendar's week and day views, the focus timer with my hours, and the first Systems pages. To open MILES with one click and start it with Windows, see [this guide](docs/setup/start-with-windows.md). Settings, checks and running without the window are in the [local setup guide](docs/setup/local-setup.md).

## For contributors and agents

Start with the [architecture guide](docs/architecture.md). The detailed coding rules are in [Backend conventions](docs/conventions/backend.md) and [Frontend conventions](docs/conventions/frontend.md). Add new rules there, not here.
