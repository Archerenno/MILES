# Manual testing: one-click launch and start with Windows

Covers what needs Windows (#280). Run on the laptop, in PowerShell, from the repo root, after `npm run setup` and `npm run build`. These rows use your own MILES and data, because the shortcuts do. Row 12 removes the shortcuts, so run `uv run miles shortcuts add` again afterwards to keep them.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Setup adds both shortcuts | Run `uv run miles shortcuts add`, then `Get-ChildItem -Recurse "$env:APPDATA\Microsoft\Windows\Start Menu\Programs" -Filter "MILES*.lnk"`. If PowerShell 7 (`pwsh`) is installed, do it once from Windows PowerShell and once from PowerShell 7 | Each time, two `Added` lines with no administrator prompt, and the two files | cli |
| 2 | Start menu launch | Press Start, type `MILES`, press Enter | The window opens and no terminal or console window appears | human |
| 3 | Pin to the taskbar | Right-click MILES in the Start menu, choose "Pin to taskbar", close MILES and click the pin | MILES opens with no terminal. Note whether the window shares the pin's button or has its own | human |
| 4 | A second start shows the window | With MILES open, maximise it, minimise it, then start it again from the Start menu. Repeat with another window covering MILES | Each time the same window comes to the front, still maximised in the first case. Task Manager shows no second window | human |
| 5 | A second start while the first is opening | Start MILES twice in quick succession | One window, and no message box | human |
| 6 | Start with Windows | Sign out and back in. As soon as the desktop loads, open Notepad and keep typing until MILES appears in the taskbar and for 10 seconds after | MILES is running, minimised in the taskbar, with no terminal and no message box. Every key you typed is in Notepad. If typing stopped reaching it, MILES took focus: the row fails | human |
| 7 | Start by hand after an automatic start | After row 6, start MILES from the Start menu | The minimised window is restored and comes to the front | human |
| 8 | Port taken | Close MILES. Run `$l = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 8765); $l.Start()` (use your `MILES_PORT` if set), start MILES from the Start menu, then run `$l.Stop()` | A message box starting `MILES could not start: port` | human |
| 9 | Database can't be opened | Close MILES. Run `Set-Content "$env:TEMP\miles-broken.db" ("made up " * 200)` and `setx MILES_DB_PATH "$env:TEMP\miles-broken.db"`, sign out and in, then start MILES from the Start menu. Afterwards run `reg delete HKCU\Environment /v MILES_DB_PATH /f`, delete the file, and sign out and in again | A message box that says `MILES could not start: The file at <temp>\miles-broken.db is not a database, so set MILES_DB_PATH to your MILES database or move that file away.` No terminal | human |
| 10 | Closing stops MILES | Close the window, wait 5 seconds, start it again | It opens normally, with no port message | human |
| 11 | A folder with a space or apostrophe | Only if your user or repo path has one: run row 1, then row 2 | Both work | human |
| 12 | Remove leaves nothing | Run `uv run miles shortcuts remove`, repeat the command in row 1's second half, then sign out and in | Two `Removed` lines, no files, and MILES does not start | human |
| 13 | An unsafe private folder is refused | With MILES open, run `$env:MILES_PRIVATE_DIR="data/exports"; .venv\Scripts\pythonw.exe -m miles.windowed`, then `Remove-Item Env:MILES_PRIVATE_DIR`. This is the program the shortcuts run | A message box starting `MILES could not start: private folder` and ending `Change MILES_PRIVATE_DIR.` The open window doesn't come forward, and no `data` folder appears in the repo | human |
