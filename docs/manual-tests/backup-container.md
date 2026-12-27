# Manual Backup Container Testing (dev/test-only)

Covers the encrypted container of a backup file (#363, PR #381): `src/miles/backup/encryption.py`, with the format in [`backup-format.md`](../backup-format.md). Nothing in the app uses it yet, so these rows call the real code from a script. No backend, database or network is needed, and all content and passphrases are made up.

Run this once in Git Bash (or any bash shell) from the worktree root, after `npm run setup`. It should print `ready`. Run the rows from the worktree root in the same window. A `warning:` line from uv can be ignored.

```bash
W="${TEMP:-/tmp}/miles-pr381"; rm -rf "$W"; mkdir -p "$W"
cat > "$W/check.py" <<'EOF'
import getpass
import io
import re
import runpy
import sys
import tracemalloc
from pathlib import Path

from pydantic import SecretStr

from miles.backup.encryption import DecryptingReader, EncryptingWriter
from miles.backup.errors import BackupError

HERE = Path(__file__).parent
MIB = 1024 * 1024
SEALED = MIB + 16
WORDS = "invented marker passphrase"


def seal(data, words=WORDS):
    target = io.BytesIO()
    with EncryptingWriter(target, SecretStr(words)) as writer:
        writer.write(data)
    return target.getvalue()


def opened(blob, words=WORDS):
    try:
        reader = DecryptingReader(io.BytesIO(blob), SecretStr(words))
        return b"".join(iter(lambda: reader.read(65536), b""))
    except BackupError as error:
        return str(error)


def flip(blob, at):
    return blob[:at] + bytes([blob[at] ^ 1]) + blob[at + 1:]


what = sys.argv[1]
if what == "sizes":
    for size in (0, 1, MIB, MIB + 1, 3 * MIB + 7):
        data = (bytes(range(251)) * (size // 251 + 1))[:size]
        blob = seal(data)
        print(size, len(blob), opened(blob) == data)
elif what == "header":
    one, two = seal(b"same"), seal(b"same")
    print(one[:8].decode(), *one[8:12])
    print(one[12:28] != two[12:28], one[28:35] != two[28:35], one[51:] != two[51:])
elif what == "results":
    blob = seal(b"invented content")
    print(opened(b"some other file, long enough to hold a whole header of 51 bytes"))
    print(opened(blob[:8] + b"\x02" + blob[9:]))
    print(opened(blob, "another passphrase"))
    print(opened(flip(blob, -1 + len(blob))))
elif what == "tamper":
    blob = seal(bytes(range(256)) * (2 * MIB // 256) + b"end")
    head, a, b, c = blob[:51], blob[51:51 + SEALED], blob[51 + SEALED:51 + 2 * SEALED], blob[51 + 2 * SEALED:]
    for name, changed in (
        ("cut at a chunk boundary", head + a + b), ("cut inside a chunk", blob[:-1]),
        ("reordered", head + b + a + c), ("dropped", head + a + c),
        ("appended", blob + c), ("salt changed", flip(blob, 12)),
        ("scrypt asks for too much memory", blob[:9] + b"\x1e" + blob[10:]),
    ):
        print(f"{name}: {opened(changed)}")
elif what == "memory":
    path, piece = HERE / "big.bin", bytes(MIB)
    tracemalloc.start()
    with path.open("wb") as target, EncryptingWriter(target, SecretStr(WORDS)) as writer:
        for _ in range(200):
            writer.write(piece)
    size = 0
    with path.open("rb") as source:
        reader = DecryptingReader(source, SecretStr(WORDS))
        while data := reader.read(65536):
            size += len(data)
    print(size // MIB, tracemalloc.get_traced_memory()[1] < 6 * MIB)
    path.unlink()
elif what == "stopped":
    target = io.BytesIO()
    try:
        with EncryptingWriter(target, SecretStr(WORDS)) as writer:
            writer.write(b"half of it")
            raise RuntimeError("invented failure")
    except RuntimeError as error:
        print(error)
    print(opened(target.getvalue()))
elif what == "document":
    script = re.search(r"```python\n(.*?)```", Path("docs/backup-format.md").read_text("utf-8"), re.S)[1]
    (HERE / "decrypt.py").write_text(script, "utf-8")
    (HERE / "a.milesbackup").write_bytes(seal(b"invented content"))
    (HERE / "content.bin").unlink(missing_ok=True)
    getpass.getpass = lambda prompt: WORDS
    sys.argv = ["decrypt.py", str(HERE / "a.milesbackup"), str(HERE / "content.bin")]
    runpy.run_path(str(HERE / "decrypt.py"))
    print((HERE / "content.bin").read_bytes().decode())
elif what == "empty":
    try:
        seal(b"x", "")
    except ValueError as error:
        print(error)
EOF
echo ready
```

When finished, run `rm -rf "$W"`.

| # | Functionality | How to simulate/test | Expected output | Mode |
|---|---|---|---|---|
| 1 | Content of every size comes back unchanged | `uv run python "$W/check.py" sizes` | Five lines: `0 67 True`, `1 68 True`, `1048576 1048643 True`, `1048577 1048660 True`, `3145735 3145850 True` | cli |
| 2 | The header is as documented, and two files of the same content share nothing | `uv run python "$W/check.py" header` | `MILESBAK 1 17 8 1`, then `True True True` | cli |
| 3 | Each kind of failure has its own result | `uv run python "$W/check.py" results` | Four lines: `not_a_backup`, `unsupported_version`, `wrong_passphrase`, `damaged` | cli |
| 4 | A file that was changed is never accepted | `uv run python "$W/check.py" tamper` | Seven lines. All end in `: damaged`, except `salt changed: wrong_passphrase` | cli |
| 5 | A large file isn't held in memory | `uv run python "$W/check.py" memory` | `200 True` (200 MiB written and read back, with a peak under 6 MiB of Python memory) | cli |
| 6 | A backup that stopped halfway can't pass as complete | `uv run python "$W/check.py" stopped` | `invented failure`, then `damaged` | cli |
| 7 | The script in the format document opens a file without MILES's own code | `uv run python "$W/check.py" document` | `invented content` | cli |
| 8 | An empty passphrase is refused | `uv run python "$W/check.py" empty` | `the passphrase is empty or isn't valid text` | cli |
| 9 | The automated cases pass, including the pinned version 1 file, the passphrase checks and the import guards | `uv run pytest -q tests/test_backup_encryption.py tests/test_backup_imports.py tests/test_api_imports.py` | Every test passes | cli |
