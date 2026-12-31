"""The encrypted container of a backup: round trips, tampering and secrets."""

import hashlib
import io
import logging
import re
import subprocess
import sys
import textwrap
import traceback
import tracemalloc
from pathlib import Path

import pytest
from pydantic import SecretStr

from miles.backup import encryption
from miles.backup.encryption import (
    CHUNK_SIZE,
    HEADER_SIZE,
    DecryptingReader,
    EncryptingWriter,
    ScryptParams,
)
from miles.backup.errors import BackupError, Failure

FORMAT_DOC = Path(__file__).resolve().parent.parent / "docs" / "backup-format.md"
# Cheap, so the tests are quick. A reader takes them from the header.
FAST = ScryptParams(log2_n=4, r=8, p=1)
PASSPHRASE = SecretStr("PASSMARKER-5d1e correct horse")
SEALED = CHUNK_SIZE + 16


def content(size: int) -> bytes:
    """``size`` bytes in which no two chunks are alike."""
    block = bytes(range(251))
    return (block * (size // len(block) + 1))[:size]


def encrypt(data: bytes, passphrase: SecretStr = PASSPHRASE) -> bytes:
    target = io.BytesIO()
    with EncryptingWriter(target, passphrase, FAST) as writer:
        writer.write(data)
    return target.getvalue()


def decrypt(blob: bytes, passphrase: SecretStr = PASSPHRASE) -> bytes:
    reader = DecryptingReader(io.BytesIO(blob), passphrase)
    return b"".join(iter(lambda: reader.read(65536), b""))


def failure(blob: bytes, passphrase: SecretStr = PASSPHRASE) -> Failure:
    with pytest.raises(BackupError) as caught:
        decrypt(blob, passphrase)
    return caught.value.code


def flipped(blob: bytes, at: int) -> bytes:
    changed = bytearray(blob)
    changed[at] ^= 1
    return bytes(changed)


def chunks(blob: bytes) -> list[bytes]:
    body = blob[HEADER_SIZE:]
    return [body[at : at + SEALED] for at in range(0, len(body), SEALED)]


@pytest.fixture(scope="module")
def three_chunks() -> bytes:
    """Two full chunks and a short last one."""
    return encrypt(content(2 * CHUNK_SIZE + 100))


@pytest.mark.parametrize(
    ("size", "count"),
    [
        (0, 1),
        (1, 1),
        (CHUNK_SIZE - 1, 1),
        (CHUNK_SIZE, 1),
        (CHUNK_SIZE + 1, 2),
        (2 * CHUNK_SIZE, 2),
        (3 * CHUNK_SIZE + 7, 4),
    ],
)
def test_round_trip(size: int, count: int) -> None:
    data = content(size)
    blob = encrypt(data)

    assert decrypt(blob) == data
    assert len(blob) == HEADER_SIZE + size + 16 * count
    assert len(chunks(blob)) == count


@pytest.mark.parametrize("piece", [1000, CHUNK_SIZE, CHUNK_SIZE + 1])
def test_round_trip_however_the_content_is_cut_into_writes(piece: int) -> None:
    data = content(2 * CHUNK_SIZE + 5)
    target = io.BytesIO()
    with EncryptingWriter(target, PASSPHRASE, FAST) as writer:
        for at in range(0, len(data), piece):
            assert writer.write(data[at : at + piece]) == len(data[at : at + piece])

    assert decrypt(target.getvalue()) == data


class Trickle(io.BytesIO):
    """Gives and takes a few bytes at a time, as a pipe may."""

    def read(self, size: int = -1) -> bytes:
        return super().read(min(size, 70_000))

    def write(self, data) -> int:
        return super().write(data[:70_000])


def test_short_reads_and_writes_of_the_underlying_file_are_completed() -> None:
    data = content(CHUNK_SIZE + 3)
    target = Trickle()
    with EncryptingWriter(target, PASSPHRASE, FAST) as writer:
        writer.write(data)

    assert len(target.getvalue()) == HEADER_SIZE + len(data) + 32
    reader = DecryptingReader(Trickle(target.getvalue()), PASSPHRASE)
    assert b"".join(iter(lambda: reader.read(65536), b"")) == data


def test_content_is_not_held_whole_in_memory(tmp_path: Path) -> None:
    path = tmp_path / "stream.bin"
    piece = content(65536)
    pieces = 24 * CHUNK_SIZE // len(piece)
    written = hashlib.sha256()
    read = hashlib.sha256()

    tracemalloc.start()
    try:
        with path.open("wb") as target:
            with EncryptingWriter(target, PASSPHRASE, FAST) as writer:
                for _ in range(pieces):
                    writer.write(piece)
                    written.update(piece)
        with path.open("rb") as source:
            reader = DecryptingReader(source, PASSPHRASE)
            while data := reader.read(65536):
                read.update(data)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()

    assert read.digest() == written.digest()
    assert peak < 6 * CHUNK_SIZE


def test_one_huge_write_is_not_buffered_whole(tmp_path: Path) -> None:
    data = content(24 * CHUNK_SIZE)

    tracemalloc.start()
    try:
        with (tmp_path / "stream.bin").open("wb") as target:
            with EncryptingWriter(target, PASSPHRASE, FAST) as writer:
                writer.write(data)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()

    assert peak < 6 * CHUNK_SIZE


def test_header_layout() -> None:
    blob = encrypt(b"x")

    assert HEADER_SIZE == 51
    assert blob[:12] == b"MILESBAK\x01\x04\x08\x01"


def test_each_file_has_its_own_salt_and_nonce_prefix() -> None:
    first, second = encrypt(b"same"), encrypt(b"same")

    assert first[12:28] != second[12:28]
    assert first[28:35] != second[28:35]
    assert first[HEADER_SIZE:] != second[HEADER_SIZE:]


def test_default_parameters() -> None:
    target = io.BytesIO()
    with EncryptingWriter(target, PASSPHRASE) as writer:
        writer.write(b"x")

    assert target.getvalue()[9:12] == bytes([17, 8, 1])
    assert decrypt(target.getvalue()) == b"x"


# Version 1, pinned. If one of these fails, old backups can no longer be read:
# never update the values to make it pass.
VECTOR_PASSPHRASE = SecretStr("test vector passphrase é")
VECTOR_PARAMS = ScryptParams(log2_n=10, r=8, p=1)
VECTOR = bytes.fromhex(
    "4d494c455342414b010a0801000102030405060708090a0b0c0d0e0f64656667"
    "68696a4c9473439119bc2e0b81023b68c06a058d1c6b986f69616751b5e5ba21"
    "938856382bcae8eaa46cced13930cd0294e4d224f97cf0107123"
)
VECTOR_LONG_SHA256 = "ecf828505b697abb7346d41b18a68dd09fb3d22d1ef4a5c09919d09f6cc63854"


def fixed_random(monkeypatch: pytest.MonkeyPatch) -> None:
    values = {16: bytes(range(16)), 7: bytes(range(100, 107))}
    monkeypatch.setattr(encryption, "token_bytes", values.__getitem__)


def write_vector(data: bytes) -> bytes:
    target = io.BytesIO()
    with EncryptingWriter(target, VECTOR_PASSPHRASE, VECTOR_PARAMS) as writer:
        writer.write(data)
    return target.getvalue()


def test_version_1_vector_is_written_byte_for_byte(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_random(monkeypatch)

    assert write_vector(b"MILES backup, version 1") == VECTOR


def test_version_1_vector_is_still_read() -> None:
    assert decrypt(VECTOR, VECTOR_PASSPHRASE) == b"MILES backup, version 1"


def test_version_1_vector_over_several_chunks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_random(monkeypatch)
    blob = write_vector(content(2 * CHUNK_SIZE + 1))

    assert hashlib.sha256(blob).hexdigest() == VECTOR_LONG_SHA256


@pytest.mark.parametrize(
    "blob",
    [b"", b"MILES", b"MILESBAK", b"PK\x03\x04" + bytes(100)],
    ids=["empty", "part-of-magic", "magic-only", "another-file"],
)
def test_not_a_backup(blob: bytes) -> None:
    assert failure(blob) is Failure.NOT_A_BACKUP


@pytest.mark.parametrize("length", [9, 35, HEADER_SIZE - 1])
def test_header_cut_short_is_not_a_backup(length: int) -> None:
    assert failure(encrypt(b"x")[:length]) is Failure.NOT_A_BACKUP


@pytest.mark.parametrize("version", [0, 2, 255])
@pytest.mark.parametrize("length", [9, None])
def test_unsupported_version(version: int, length: int | None) -> None:
    blob = bytearray(encrypt(b"x"))
    blob[8] = version

    assert failure(bytes(blob[:length])) is Failure.UNSUPPORTED_VERSION


def test_wrong_passphrase_is_found_on_opening() -> None:
    blob = encrypt(b"x")

    with pytest.raises(BackupError) as caught:
        DecryptingReader(io.BytesIO(blob), SecretStr("another"))

    assert caught.value.code is Failure.WRONG_PASSPHRASE


@pytest.mark.parametrize(
    ("at", "code"),
    [
        (0, Failure.NOT_A_BACKUP),
        (7, Failure.NOT_A_BACKUP),
        (8, Failure.UNSUPPORTED_VERSION),
        (9, Failure.WRONG_PASSPHRASE),  # log2 N 4 -> 5, still accepted
        (10, Failure.WRONG_PASSPHRASE),  # r 8 -> 9
        (11, Failure.DAMAGED),  # p 1 -> 0
        (12, Failure.WRONG_PASSPHRASE),
        (27, Failure.WRONG_PASSPHRASE),
        (28, Failure.WRONG_PASSPHRASE),
        (34, Failure.WRONG_PASSPHRASE),
        (35, Failure.WRONG_PASSPHRASE),
        (50, Failure.WRONG_PASSPHRASE),
    ],
)
def test_flipped_header_byte(at: int, code: Failure) -> None:
    assert failure(flipped(encrypt(b"content"), at)) is code


@pytest.mark.parametrize(
    "at",
    [
        HEADER_SIZE,
        HEADER_SIZE + CHUNK_SIZE,  # first tag
        HEADER_SIZE + SEALED,
        HEADER_SIZE + 2 * SEALED + 50,
        -1,
    ],
)
def test_flipped_data_byte(three_chunks: bytes, at: int) -> None:
    assert failure(flipped(three_chunks, at)) is Failure.DAMAGED


@pytest.mark.parametrize(
    "length",
    [
        HEADER_SIZE,
        HEADER_SIZE + 1,
        HEADER_SIZE + 16,
        HEADER_SIZE + SEALED - 1,
        HEADER_SIZE + SEALED,  # at a chunk boundary
        HEADER_SIZE + 2 * SEALED,  # at a chunk boundary
        HEADER_SIZE + 2 * SEALED + 1,
        -1,
    ],
)
def test_cut_off_file(three_chunks: bytes, length: int) -> None:
    assert failure(three_chunks[:length]) is Failure.DAMAGED


@pytest.mark.parametrize(
    "order",
    [
        (1, 0, 2),  # reordered
        (0, 2, 1),
        (1, 2),  # dropped
        (0, 2),
        (0, 1),
        (0, 1, 2, 2),  # appended
        (0, 1, 1, 2),
    ],
)
def test_reordered_dropped_and_appended_chunks(
    three_chunks: bytes, order: tuple[int, ...]
) -> None:
    parts = chunks(three_chunks)
    blob = three_chunks[:HEADER_SIZE] + b"".join(parts[i] for i in order)

    assert failure(blob) is Failure.DAMAGED


@pytest.mark.parametrize("size", [0, 10, CHUNK_SIZE])
@pytest.mark.parametrize("extra", [b"\x00", bytes(SEALED)], ids=["byte", "chunk"])
def test_bytes_appended_after_the_last_chunk(size: int, extra: bytes) -> None:
    assert failure(encrypt(content(size)) + extra) is Failure.DAMAGED


def test_a_chunk_of_another_file_is_refused() -> None:
    first = encrypt(content(CHUNK_SIZE + 1))
    second = encrypt(content(CHUNK_SIZE + 1))

    assert failure(first[: HEADER_SIZE + SEALED] + chunks(second)[1]) is Failure.DAMAGED


def test_a_late_failure_releases_only_checked_chunks_and_stays_failed(
    three_chunks: bytes,
) -> None:
    reader = DecryptingReader(
        io.BytesIO(flipped(three_chunks, HEADER_SIZE + SEALED + 5)), PASSPHRASE
    )
    assert reader.read(2 * CHUNK_SIZE) == content(CHUNK_SIZE)

    for _ in range(3):  # never b"", which would mean the stream was complete
        with pytest.raises(BackupError) as caught:
            reader.read(100)
        assert caught.value.code is Failure.DAMAGED


def test_nothing_of_a_chunk_that_fails_is_released() -> None:
    blob = flipped(encrypt(content(100)), HEADER_SIZE + 99)
    reader = DecryptingReader(io.BytesIO(blob), PASSPHRASE)

    with pytest.raises(BackupError):
        reader.read(1)


def test_a_read_error_of_the_source_can_never_end_as_complete() -> None:
    class Failing(io.BytesIO):
        fail = False

        def read(self, size: int = -1) -> bytes:
            if self.fail:
                self.fail = False
                raise OSError("disk")
            return super().read(size)

    source = Failing(encrypt(b"content"))
    reader = DecryptingReader(source, PASSPHRASE)
    source.fail = True

    with pytest.raises(OSError):
        reader.read(100)
    with pytest.raises(BackupError):
        reader.read(100)


def test_the_end_is_reported_again_and_again() -> None:
    reader = DecryptingReader(io.BytesIO(encrypt(b"ab")), PASSPHRASE)

    assert reader.read(0) == b""
    assert [reader.read(1), reader.read(1)] == [b"a", b"b"]
    assert [reader.read(1), reader.read(1)] == [b"", b""]


def test_a_read_without_a_size_is_refused() -> None:
    reader = DecryptingReader(io.BytesIO(encrypt(b"ab")), PASSPHRASE)

    with pytest.raises(ValueError):
        reader.read(-1)


def test_a_block_left_by_an_exception_leaves_no_complete_stream() -> None:
    target = io.BytesIO()
    with pytest.raises(RuntimeError):
        with EncryptingWriter(target, PASSPHRASE, FAST) as writer:
            writer.write(content(CHUNK_SIZE + 10))
            raise RuntimeError("source went away")

    assert failure(target.getvalue()) is Failure.DAMAGED
    with pytest.raises(ValueError):
        writer.close()
    with pytest.raises(ValueError):
        writer.write(b"more")
    assert failure(target.getvalue()) is Failure.DAMAGED


def test_after_a_failed_write_to_the_target_nothing_more_is_written() -> None:
    class Full(io.BytesIO):
        full = False

        def write(self, data) -> int:
            if self.full:
                raise OSError("no space")
            return super().write(data)

    target = Full()
    with pytest.raises(ValueError):
        with EncryptingWriter(target, PASSPHRASE, FAST) as writer:
            target.full = True
            with pytest.raises(OSError):
                writer.write(content(CHUNK_SIZE + 1))
            target.full = False  # a caller that carried on regardless

    assert len(target.getvalue()) == HEADER_SIZE


def test_a_closed_writer_takes_no_more() -> None:
    target = io.BytesIO()
    writer = EncryptingWriter(target, PASSPHRASE, FAST)
    writer.close()
    writer.close()

    with pytest.raises(ValueError):
        writer.write(b"more")
    assert decrypt(target.getvalue()) == b""


def test_a_writer_that_is_never_closed_leaves_no_complete_stream() -> None:
    target = io.BytesIO()
    writer = EncryptingWriter(target, PASSPHRASE, FAST)
    writer.write(b"content")
    del writer

    assert failure(target.getvalue()) is Failure.DAMAGED


@pytest.mark.parametrize(
    "params",
    [
        ScryptParams(log2_n=18, r=8, p=1),  # 256 MiB, the most allowed
        ScryptParams(log2_n=1, r=1, p=4),
        ScryptParams(log2_n=15, r=1, p=1),
        ScryptParams(log2_n=17, r=16, p=1),
    ],
)
def test_accepted_parameters(params: ScryptParams) -> None:
    assert params.is_accepted()


REFUSED = [
    (19, 8, 1),  # 512 MiB
    (18, 9, 1),
    (255, 8, 1),
    (0, 8, 1),
    (4, 0, 1),
    (4, 17, 1),
    (4, 8, 0),
    (4, 8, 5),
    (16, 1, 1),  # scrypt's own limit
]


@pytest.mark.parametrize(("log2_n", "r", "p"), REFUSED)
def test_a_crafted_header_is_refused_before_any_key_is_derived(
    monkeypatch: pytest.MonkeyPatch, log2_n: int, r: int, p: int
) -> None:
    blob = bytearray(encrypt(b"x"))
    blob[9:12] = bytes([log2_n, r, p])

    def derive(**kwargs):
        raise AssertionError("scrypt was asked")

    monkeypatch.setattr(encryption, "Scrypt", derive)

    assert failure(bytes(blob)) is Failure.DAMAGED
    with pytest.raises(ValueError):
        EncryptingWriter(io.BytesIO(), PASSPHRASE, ScryptParams(log2_n, r, p))


def test_the_failure_codes() -> None:
    assert [str(code) for code in Failure] == [
        "not_a_backup",
        "unsupported_version",
        "wrong_passphrase",
        "damaged",
        "private_dir_unsafe",
        "database_missing",
        "database_busy",
        "source_unreadable",
        "source_changed",
        "write_failed",
        "set_id_invalid",
        "destination_unreadable",
        "name_taken",
        "archive_unsafe",
        "contents_mismatch",
        "newer_than_code",
        "incomplete_settings",
        "destination_missing",
        "destination_unsafe",
        "verify_failed",
        "unexpected",
        "stopped",
    ]


def shown(error: BaseException) -> str:
    """Everything an error could put in a log or on a screen."""
    seen = []
    while error is not None:
        seen += [str(error), repr(error), repr(error.args), repr(vars(error))]
        seen += traceback.format_exception(error)
        error = error.__cause__ or error.__context__
    return "\n".join(seen)


def test_the_passphrase_never_shows(
    caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    marker = PASSPHRASE.get_secret_value()
    caplog.set_level(logging.DEBUG)
    target = io.BytesIO()
    errors = []

    with EncryptingWriter(target, PASSPHRASE, FAST) as writer:
        writer.write(b"content")
    blob = target.getvalue()
    reader = DecryptingReader(io.BytesIO(blob), PASSPHRASE)
    for thing in (writer, reader):
        assert "PASSMARKER" not in repr(thing) + str(thing) + repr(vars(thing))

    for broken in (b"junk", blob[:9], flipped(blob, 8), flipped(blob, -1)):
        with pytest.raises(BackupError) as caught:
            decrypt(broken)
        errors.append(caught.value)
    with pytest.raises(BackupError) as caught:
        decrypt(blob, SecretStr(marker + "x"))
    errors.append(caught.value)

    for error in errors:
        assert "PASSMARKER" not in shown(error)
    assert "PASSMARKER" not in caplog.text
    output = capfd.readouterr()
    assert "PASSMARKER" not in output.out + output.err
    assert b"PASSMARKER" not in blob


@pytest.mark.parametrize("value", ["", "PASSMARKER-\udcff"], ids=["empty", "not-text"])
def test_an_unusable_passphrase_is_refused_without_showing_it(value: str) -> None:
    target = io.BytesIO()

    with pytest.raises(ValueError) as caught:
        EncryptingWriter(target, SecretStr(value), FAST)

    assert "PASSMARKER" not in shown(caught.value)
    assert caught.value.__context__ is None
    assert target.getvalue() == b""


def test_the_script_in_the_format_document_decrypts_a_backup(tmp_path: Path) -> None:
    script, _unpack = re.findall(
        r"```python\n(.*?)```", FORMAT_DOC.read_text(encoding="utf-8"), re.DOTALL
    )
    imports = re.findall(r"^(?:from|import) (\w+)", script, re.MULTILINE)
    assert set(imports) == {"sys", "getpass", "cryptography"}
    data = content(2 * CHUNK_SIZE + 9)
    (tmp_path / "backup.milesbackup").write_bytes(encrypt(data))
    # getpass reads from the terminal, so the test answers it instead.
    answer = textwrap.dedent(
        f"""
        import getpass
        getpass.getpass = lambda prompt: {PASSPHRASE.get_secret_value()!r}
        """
    )

    def run(source: str, target: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-c", answer + script, source, target],
            capture_output=True,
            text=True,
            cwd=tmp_path,
        )

    result = run("backup.milesbackup", "content.bin")
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "content.bin").read_bytes() == data

    blob = (tmp_path / "backup.milesbackup").read_bytes()
    (tmp_path / "cut.milesbackup").write_bytes(blob[: HEADER_SIZE + SEALED])
    result = run("cut.milesbackup", "cut.bin")
    assert result.returncode != 0
    assert "InvalidTag" in result.stderr
