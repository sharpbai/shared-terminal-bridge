"""Single-line command text and one-use local file transport."""
import fcntl
import hashlib
import hmac
import os
from pathlib import Path
import re
import stat

MAX_COMMAND_BYTES = 65536
COMMAND_DIR = Path("/tmp") / f"stb-command-files-{os.getuid()}"


def command_directory():
    COMMAND_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = COMMAND_DIR.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise RuntimeError("FILE_DIRECTORY_INVALID")
    if stat.S_IMODE(info.st_mode) != 0o700:
        raise RuntimeError("FILE_DIRECTORY_PERMISSIONS: expected 0700")
    return COMMAND_DIR


def consume_file(ref):
    if not re.fullmatch(r"[0-9a-f]{16}", ref):
        raise RuntimeError("INVALID_FILE_REF")
    directory = command_directory()
    with open(directory / ".consume.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = directory / (ref + ".cmd")
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError as error:
            raise RuntimeError("FILE_NOT_FOUND") from error
        except OSError as error:
            raise RuntimeError("FILE_OPEN_FAILED") from error
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise RuntimeError("FILE_NOT_REGULAR")
            raw = stream.read(MAX_COMMAND_BYTES + 1)
        if not raw or len(raw) > MAX_COMMAND_BYTES:
            raise RuntimeError("FILE_SIZE_INVALID")
        if not hmac.compare_digest(hashlib.sha256(raw).hexdigest()[:16], ref):
            raise RuntimeError("FILE_DIGEST_MISMATCH")
        try:
            text = validate_command(raw.decode("utf-8"))
        except (UnicodeError, RuntimeError) as error:
            raise RuntimeError("FILE_TEXT_INVALID") from error
        try:
            path.unlink()
        except OSError as error:
            raise RuntimeError("FILE_DELETE_FAILED") from error
        return text


def validate_command(text):
    if not text.strip() or len(text.encode("utf-8")) > MAX_COMMAND_BYTES:
        raise RuntimeError("输入须非空，且最多 65536 UTF-8 字节")
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        raise RuntimeError("仅支持无控制字符的单行文本，不添加首尾换行")
    return text
