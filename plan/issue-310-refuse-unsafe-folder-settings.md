# Refuse empty or unsafe folder settings

**Source:** GitHub issue #310. It closes the matching follow-ups in `docs/TODO.md` ("Core platform (ML-01)").

## Acceptance criteria

From the issue, word for word.

Scope:

1. `Settings` refuses an empty or blank value for either path, with a message that names the setting.
2. Before the window starts, run `miles.privatefiles.check_private_dir` on the resolved private folder and stop with its message if the folder is unsafe.
3. `miles serve` doesn't use that folder, so it still starts, and Chat's existing notice about an unsafe folder stays as it is.

Done when:

4. Tests cover an empty, a blank and a normal value for both settings.
5. A test shows that the window doesn't open, and nothing is written, with a private folder inside the repo that Git doesn't ignore.
6. The setup docs match.

Constraint: `npm run check` must pass, and the `docs/TODO.md` entries this closes are removed.

Out of scope: expanding `~`, and refusing a database that belongs to another program.

## Approach

- `src/miles/config.py`: a `mode="before"` validator on `db_path` and `private_dir` rejects a blank string. It has to run before the value becomes a `Path`, because `Path("")` is `Path(".")`. The message names the `MILES_` variable.
- `src/miles/cli.py`: don't repeat the variable name when the message already starts with it. `_desktop` checks the resolved private folder right after the settings load and before the port and database, so a refused start writes nothing at all. A check that fails with `OSError` also stops the start, as `check_private_dir` requires. `serve` doesn't run it.
- `docs/setup/local-setup.md` and `docs/TODO.md`: match the behaviour.
- No change to `miles.desktop`, `miles.privatefiles` or Chat.

## Assumptions

- ASSUMED: the folder check runs before the port is bound and the database is upgraded, not just before the window (because a start that will be refused shouldn't change anything).
- ASSUMED: after `check_private_dir`'s message the command adds "Change MILES_PRIVATE_DIR." (because the message alone doesn't say which setting to fix).
- ASSUMED: only a blank string is refused; `.` is still accepted by `Settings` (because it was typed on purpose, and the window check refuses it as a private folder).
- ASSUMED: the `docs/TODO.md` entry about unsafe private folders is cut down to the `~` point, not deleted (because expanding `~` is out of scope and still open).
