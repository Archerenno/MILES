# One-click launch and start with Windows

Run from the repo root, after `npm run setup` and `npm run build`:

```powershell
uv run miles shortcuts add
```

It adds two shortcuts for the current user, with no administrator rights:

- **MILES** in the Start menu. It opens the window with no terminal. To pin it to the taskbar, find it in the Start menu, right-click it and choose "Pin to taskbar". The open window may show its own taskbar button beside the pin.
- **MILES (start with Windows)** in your Startup folder. It opens the window minimised when you sign in.

Starting MILES while its window is open brings that window forward. A start that fails shows a message box.

To remove both:

```powershell
uv run miles shortcuts remove
```

A taskbar pin you made yourself stays; right-click it and choose "Unpin from taskbar".

The shortcuts point at this checkout. If you move the folder, run `add` again. Also run it once if you added the shortcuts before MILES had its own icon. Windows may keep showing the old icon for a while. They use your `.env` and your data where they are. A `MILES_` variable set only in one terminal doesn't apply to them.

Run `remove` before going back to a version of MILES from before the shortcuts existed. Otherwise they stay behind and open nothing. After going back to a version from before the icon, run `add` again: until then the shortcuts still open MILES but point at a missing icon.

## Updating MILES

The shortcuts open whatever is on disk, including the UI as last built. Each time one of them starts MILES, it first checks GitHub for a newer `main`. If the app itself has changed (not only docs or tests), it asks whether to update:

- **Yes** opens a terminal that pulls, installs and rebuilds, then opens MILES. If a step fails, the terminal stays open with the error.
- **No** opens the version you have. It asks again at the next start.

It asks nothing when MILES is already open, when GitHub can't be reached within 5 seconds, or when this checkout is on another branch or has commits of its own. `uv run miles` never asks.

To update by hand, close MILES, then from the repo root:

```powershell
git pull
npm run setup
npm run build
```
