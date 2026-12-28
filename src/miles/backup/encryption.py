"""The encrypted container of a backup file: a passphrase and a byte stream.

The only module that imports ``cryptography``. The format is a long-term
promise, described in ``docs/backup-format.md``: code that reads version 1 is
never removed, and a change to what is written needs a new version number.

A header, then the content in chunks of ``CHUNK_SIZE`` bytes, each sealed with
AES-256-GCM. A chunk's nonce is the header's random prefix, a counter and a
"last chunk" flag (the STREAM construction), and the whole header is its
associated data. So chunks can't be changed, reordered, dropped, added or cut
off without a check failing.
"""

import struct
from dataclasses import dataclass
from secrets import token_bytes
from typing import BinaryIO, Self

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from pydantic import SecretStr

from miles.backup.errors import BackupError, Failure

MAGIC = b"MILESBAK"
VERSION = 1
CHUNK_SIZE = 1024 * 1024
TAG_SIZE = 16
SALT_SIZE = 16
NONCE_PREFIX_SIZE = 7
KEY_SIZE = 32

# magic, version, scrypt log2 N, r, p, salt, nonce prefix
_FIELDS = struct.Struct(f">8sBBBB{SALT_SIZE}s{NONCE_PREFIX_SIZE}s")
HEADER_SIZE = _FIELDS.size + TAG_SIZE  # the key-check tag ends the header

# What a header may ask for, so that a crafted one can't demand unlimited
# memory or time.
MAX_SCRYPT_MEMORY = 256 * 1024 * 1024
MAX_SCRYPT_R = 16
MAX_SCRYPT_P = 4


@dataclass(frozen=True)
class ScryptParams:
    """The cost of turning a passphrase into a key. Stored in each header."""

    log2_n: int = 17
    r: int = 8
    p: int = 1

    def is_accepted(self) -> bool:
        return (
            1 <= self.r <= MAX_SCRYPT_R
            and 1 <= self.p <= MAX_SCRYPT_P
            # scrypt itself needs N < 2 ** (16 * r).
            and 1 <= self.log2_n < 16 * self.r
            and 128 * self.r * 2**self.log2_n <= MAX_SCRYPT_MEMORY
        )


class EncryptingWriter:
    """Encrypts what is written to it into ``target``.

    Use it as a context manager. Leaving the block normally seals the last
    chunk. Leaving it with an exception doesn't, so what is in ``target`` can
    never be read as a complete stream. ``target`` is not flushed or closed.
    """

    def __init__(
        self,
        target: BinaryIO,
        passphrase: SecretStr,
        params: ScryptParams = ScryptParams(),
    ) -> None:
        if not params.is_accepted():
            raise ValueError("scrypt parameters outside the accepted bounds")
        salt = token_bytes(SALT_SIZE)
        self._prefix = token_bytes(NONCE_PREFIX_SIZE)
        fields = _FIELDS.pack(
            MAGIC, VERSION, params.log2_n, params.r, params.p, salt, self._prefix
        )
        self._cipher = _cipher(passphrase, salt, params)
        self._header = fields + self._cipher.encrypt(
            _nonce(self._prefix, 0, last=False), b"", fields
        )
        self._target = target
        self._buffer = bytearray()
        self._counter = 1
        self._closed = False
        self._broken = False
        _write_all(target, self._header)

    def write(self, data: bytes) -> int:
        self._require_usable()
        if self._closed:
            raise ValueError("the encrypted stream is closed")
        view = memoryview(data).cast("B")
        size = len(view)
        while view:
            # A full chunk is sealed only once more follows, because until
            # then it may be the last one.
            if len(self._buffer) == CHUNK_SIZE:
                self._seal(last=False)
            take = CHUNK_SIZE - len(self._buffer)
            self._buffer += view[:take]
            view = view[take:]
        return size

    def close(self) -> None:
        """Seal the last chunk, which makes the stream complete."""
        if self._closed:
            return
        self._require_usable()
        self._seal(last=True)
        self._closed = True

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        if exc_type is None:
            self.close()
        else:
            self._broken = True

    def _require_usable(self) -> None:
        if self._broken:
            raise ValueError("the encrypted stream failed and stays incomplete")

    def _seal(self, *, last: bool) -> None:
        try:
            nonce = _nonce(self._prefix, self._counter, last=last)
            _write_all(
                self._target,
                self._cipher.encrypt(nonce, self._buffer, self._header),
            )
        except BaseException:
            # Part of a chunk may be written, so nothing may follow it.
            self._broken = True
            raise
        self._buffer.clear()
        self._counter += 1


class DecryptingReader:
    """Reads back the content that an ``EncryptingWriter`` wrote to ``source``.

    Opening it checks the header and the passphrase. ``read`` returns only bytes
    of chunks that have passed their check. It returns ``b""`` only once the
    last chunk has passed, and raises ``BackupError`` otherwise. A later chunk
    can still fail, so what was read counts for nothing until ``read`` has
    returned ``b""``. Read to that point even if the content seemed to end
    sooner.
    """

    def __init__(self, source: BinaryIO, passphrase: SecretStr) -> None:
        header = _read_up_to(source, HEADER_SIZE)
        if not header.startswith(MAGIC) or len(header) == len(MAGIC):
            raise BackupError(Failure.NOT_A_BACKUP)
        if header[len(MAGIC)] != VERSION:
            raise BackupError(Failure.UNSUPPORTED_VERSION)
        if len(header) < HEADER_SIZE:
            raise BackupError(Failure.NOT_A_BACKUP)
        fields, tag = header[: _FIELDS.size], header[_FIELDS.size :]
        _, _, log2_n, r, p, salt, prefix = _FIELDS.unpack(fields)
        params = ScryptParams(log2_n, r, p)
        if not params.is_accepted():
            raise BackupError(Failure.DAMAGED)
        cipher = _cipher(passphrase, salt, params)
        try:
            cipher.decrypt(_nonce(prefix, 0, last=False), tag, fields)
        except InvalidTag:
            raise BackupError(Failure.WRONG_PASSPHRASE) from None
        self._source = source
        self._cipher = cipher
        self._header = header
        self._prefix = prefix
        self._counter = 1
        self._carry = b""  # the first byte of the next chunk
        self._plain = memoryview(b"")  # checked and not yet returned
        self._last_seen = False
        self._failed = False

    def read(self, size: int) -> bytes:
        """Up to ``size`` bytes, possibly fewer before the end is reached."""
        if size < 0:
            raise ValueError("read needs a size, to keep memory use bounded")
        if self._failed:
            raise BackupError(Failure.DAMAGED)
        if size == 0:
            return b""
        if not self._plain and not self._last_seen:
            try:
                self._open_chunk()
            except BaseException:
                # The place in the source is lost, so no later read may succeed.
                self._failed = True
                raise
        data = bytes(self._plain[:size])
        self._plain = self._plain[size:]
        return data

    def _open_chunk(self) -> None:
        sealed_size = CHUNK_SIZE + TAG_SIZE
        # One byte more than a chunk shows whether this is the last one.
        data = self._carry + _read_up_to(
            self._source, sealed_size + 1 - len(self._carry)
        )
        last = len(data) <= sealed_size
        nonce = _nonce(self._prefix, self._counter, last=last)
        try:
            plain = self._cipher.decrypt(nonce, data[:sealed_size], self._header)
        except InvalidTag:
            raise BackupError(Failure.DAMAGED) from None
        self._plain = memoryview(plain)
        self._carry = data[sealed_size:]
        self._last_seen = last
        self._counter += 1


def _nonce(prefix: bytes, counter: int, *, last: bool) -> bytes:
    return prefix + counter.to_bytes(4, "big") + bytes([last])


def _cipher(passphrase: SecretStr, salt: bytes, params: ScryptParams) -> AESGCM:
    try:
        secret = passphrase.get_secret_value().encode("utf-8")
    except UnicodeEncodeError:
        secret = b""
    # Raised out here, so the encoding error, which holds the passphrase, isn't
    # kept as this error's context.
    if not secret:
        raise ValueError("the passphrase is empty or isn't valid text")
    kdf = Scrypt(salt=salt, length=KEY_SIZE, n=2**params.log2_n, r=params.r, p=params.p)
    return AESGCM(kdf.derive(secret))


def _write_all(target: BinaryIO, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[target.write(view) :]


def _read_up_to(source: BinaryIO, size: int) -> bytes:
    """``size`` bytes of ``source``, or fewer only if it ends first."""
    parts = []
    while size:
        part = source.read(size)
        if not part:
            break
        parts.append(part)
        size -= len(part)
    return b"".join(parts)
