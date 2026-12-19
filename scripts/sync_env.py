"""Bring ``.env`` in line with ``.env.example`` without touching what is already in ``.env``.

Usage: ``python scripts/sync_env.py [--check] [--yes] [--root DIR]``, or ``make env``.

What it does:
- Variables that the template has and ``.env`` lacks are appended to the end of ``.env`` together
  with the template comments above them. Nothing else in ``.env`` changes, byte for byte.
- Variables only in ``.env``, optional variables (commented out in the template), and values that
  differ from the template are reported by name and never changed.
- ``.env`` is created from the template when it does not exist.
- It shows the plan and asks first; the default answer is no. Without an interactive terminal it
  writes nothing and exits with 1 unless ``--yes`` is given. ``--check`` never writes.

Values of ``.env`` are never printed, not even in error messages: only variable names and line
numbers. If ``.env`` changed while the question was open, nothing is written. Before overwriting,
the old file is copied to ``.env.bak.<UTC time>`` (an existing backup is never
replaced) and both names must be ignored by git, otherwise ``.gitignore`` gets the
missing patterns as part of the same confirmed plan. The write is atomic: a temporary file in the
same directory, then ``os.replace``.

Exit codes: 0 in sync or written, 1 changes are pending or were declined, 2 error.
"""

import argparse
import io
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

ENV_NAME = ".env"
EXAMPLE_NAME = ".env.example"
GITIGNORE_NAME = ".gitignore"
BACKUP_PREFIX = ".env.bak."
BACKUP_PATTERN = ".env.bak.*"
ADDED_HEADER = f"# Added from {EXAMPLE_NAME} by scripts/sync_env.py"

EXIT_OK = 0
EXIT_PENDING = 1
EXIT_ERROR = 2

SECRET_NAME = re.compile(r"PASSWORD|SECRET|TOKEN|KEY|CREDENTIAL", re.IGNORECASE)
ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_.-]*)\s*=(.*)$")
COMMENTED_ASSIGNMENT = re.compile(r"^\s*#\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)\s*=")
BOM = "\ufeff"
YES_ANSWERS = frozenset({"y", "yes", "c", "co", "có"})


@dataclass(frozen=True)
class EnvFile:
    values: dict[str, str]
    duplicates: list[str]
    invalid_lines: list[int]


@dataclass(frozen=True)
class TemplateVariable:
    name: str
    value: str
    block: tuple[str, ...]


@dataclass(frozen=True)
class Template:
    variables: dict[str, TemplateVariable]
    optional: list[str]


@dataclass(frozen=True)
class Comparison:
    missing: list[str]
    extra: list[str]
    optional_absent: list[str]
    differing: list[str]
    empty: list[str]
    placeholder_secrets: list[str]


@dataclass(frozen=True)
class Plan:
    kind: str
    new_env: bytes
    gitignore_patterns: list[str]
    backup_path: Path | None
    reminders: list[str]


def _split_lines(text: str) -> list[str]:
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _read_value(raw: str) -> str:
    raw = raw.strip()
    if raw[:1] in ("'", '"'):
        quote = raw[0]
        index = 1
        while index < len(raw):
            if raw[index] == "\\" and quote == '"':
                index += 2
                continue
            if raw[index] == quote:
                return raw[1:index]
            index += 1
        return raw[1:]
    comment_at = raw.find(" #")
    return (raw if comment_at < 0 else raw[:comment_at]).strip()


def parse_env(text: str) -> EnvFile:
    values: dict[str, str] = {}
    duplicates: list[str] = []
    invalid_lines: list[int] = []
    for number, line in enumerate(_split_lines(text.removeprefix(BOM)), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = ASSIGNMENT.match(line)
        if match is None:
            invalid_lines.append(number)
            continue
        name = match.group(1)
        if name in values and name not in duplicates:
            duplicates.append(name)
        values[name] = _read_value(match.group(2))
    return EnvFile(values, duplicates, invalid_lines)


def parse_template(text: str) -> Template:
    variables: dict[str, TemplateVariable] = {}
    optional: list[str] = []
    comments: list[str] = []
    after_blank = False
    block_after_blank = False
    for line in _split_lines(text.removeprefix(BOM)):
        commented = COMMENTED_ASSIGNMENT.match(line)
        assignment = ASSIGNMENT.match(line)
        is_comment = line.lstrip().startswith("#")
        if (is_comment or assignment) and not comments:
            block_after_blank = after_blank
        if commented:
            optional.append(commented.group(1))
            comments = []
        elif is_comment:
            comments.append(line)
        elif assignment:
            name = assignment.group(1)
            value = _read_value(assignment.group(2))
            lead = ("",) if block_after_blank else ()
            variables[name] = TemplateVariable(name, value, (*lead, *comments, line))
            comments = []
        else:
            comments = []
        after_blank = not line.strip()
    return Template(variables, optional)


def is_secret(name: str) -> bool:
    return SECRET_NAME.search(name) is not None


def compare(template: Template, env: EnvFile) -> Comparison:
    differing: list[str] = []
    empty: list[str] = []
    placeholder_secrets: list[str] = []
    for name, variable in template.variables.items():
        if name not in env.values:
            continue
        mine = env.values[name]
        if mine == "" and variable.value != "":
            empty.append(name)
        elif is_secret(name):
            if mine == variable.value and mine != "":
                placeholder_secrets.append(name)
        elif mine != variable.value:
            differing.append(name)
    known = set(template.variables) | set(template.optional)
    return Comparison(
        missing=[name for name in template.variables if name not in env.values],
        extra=[name for name in env.values if name not in known],
        optional_absent=[
            name
            for name in template.optional
            if name not in env.values and name not in template.variables
        ],
        differing=differing,
        empty=empty,
        placeholder_secrets=placeholder_secrets,
    )


def _newline_of(text: str, fallback: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    if crlf == 0 and lf == 0:
        return fallback
    return "\r\n" if crlf > lf else "\n"


def build_appended_env(original: bytes, template: Template, names: list[str]) -> bytes:
    """The original bytes plus the missing blocks; the original part is never rewritten."""
    text = original.decode("utf-8")
    newline = _newline_of(text, "\n")
    lines = [ADDED_HEADER]
    for name in names:
        lines.extend(template.variables[name].block)
    addition = newline.join(lines) + newline
    separator = ""
    if text and not text.endswith(("\n", "\r")):
        separator = newline
    if text:
        separator += newline
    return original + (separator + addition).encode("utf-8")


def is_git_ignored(root: Path, relative: str) -> bool | None:
    """None when git cannot answer (not installed or not a repository)."""
    try:
        result = subprocess.run(  # noqa: S603
            ["git", "-C", str(root), "check-ignore", "-q", "--", relative],  # noqa: S607
            capture_output=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    return {0: True, 1: False}.get(result.returncode)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def backup_path_for(root: Path) -> Path:
    stamp = _utc_now().strftime("%Y%m%dT%H%M%SZ")
    candidate = root / f"{BACKUP_PREFIX}{stamp}"
    counter = 1
    while candidate.exists():
        candidate = root / f"{BACKUP_PREFIX}{stamp}-{counter}"
        counter += 1
    return candidate


def _missing_ignore_patterns(root: Path, backup: Path | None) -> list[str]:
    patterns: list[str] = []
    if is_git_ignored(root, ENV_NAME) is False:
        patterns.append(ENV_NAME)
    if backup is not None and is_git_ignored(root, backup.name) is False:
        patterns.append(BACKUP_PATTERN)
    return patterns


def make_plan(
    root: Path, template: Template, env_bytes: bytes | None, example_bytes: bytes
) -> Plan:
    secret_names = [name for name in template.variables if is_secret(name)]
    if env_bytes is None:
        return Plan(
            "create", example_bytes, _missing_ignore_patterns(root, None), None, secret_names
        )
    env = parse_env(env_bytes.decode("utf-8"))
    missing = compare(template, env).missing
    backup = backup_path_for(root)
    return Plan(
        "append",
        build_appended_env(env_bytes, template, missing),
        _missing_ignore_patterns(root, backup),
        backup,
        [name for name in missing if is_secret(name)],
    )


def write_atomic(path: Path, data: bytes, copy_mode_from: Path | None = None) -> None:
    handle, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f"{path.name}.", suffix=".tmp")
    temp = Path(temp_name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if copy_mode_from is not None:
            temp.chmod(copy_mode_from.stat().st_mode & 0o777)
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def _write_backup(backup: Path, data: bytes) -> None:
    descriptor = os.open(backup, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)


def _append_gitignore(root: Path, patterns: list[str]) -> None:
    path = root / GITIGNORE_NAME
    original = path.read_bytes() if path.exists() else b""
    text = original.decode("utf-8", errors="replace")
    newline = _newline_of(text, "\n")
    prefix = newline if text and not text.endswith(("\n", "\r")) else ""
    addition = prefix + newline.join(["# Local secrets (scripts/sync_env.py)", *patterns]) + newline
    write_atomic(path, original + addition.encode("utf-8"), path if path.exists() else None)


def apply_plan(root: Path, plan: Plan, original: bytes | None) -> None:
    env_path = root / ENV_NAME
    current = env_path.read_bytes() if env_path.exists() else None
    if current != original:
        # Edited while the question was open: the plan no longer contains those edits.
        raise RuntimeError(
            f"{ENV_NAME} vừa bị sửa trong lúc chờ trả lời; chưa ghi gì, hãy chạy lại"
        )
    if plan.gitignore_patterns:
        _append_gitignore(root, plan.gitignore_patterns)
    if plan.backup_path is not None and original is not None:
        if is_git_ignored(root, plan.backup_path.name) is False:
            raise RuntimeError(f"{plan.backup_path.name} is not ignored by git; nothing written")
        _write_backup(plan.backup_path, original)
    write_atomic(env_path, plan.new_env, env_path if env_path.exists() else None)


def _is_interactive() -> bool:
    return sys.stdin.isatty()


def _ask(prompt: str) -> str:
    return input(prompt)


def _use_utf8_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _names(title: str, names: list[str]) -> None:
    if names:
        print(f"{title}: {', '.join(names)}")


def report(env: EnvFile | None, comparison: Comparison | None, secret_names: list[str]) -> None:
    if env is None or comparison is None:
        print(f"Chưa có {ENV_NAME}; sẽ tạo từ {EXAMPLE_NAME}.")
        _names("Biến bí mật cần tự điền sau khi tạo", secret_names)
        return
    _names(f"Thiếu trong {ENV_NAME} (sẽ thêm xuống cuối file)", comparison.missing)
    _names(f"Có trong {ENV_NAME} nhưng không có trong mẫu (giữ nguyên)", comparison.extra)
    _names("Biến tùy chọn trong mẫu (đang là comment, không tự thêm)", comparison.optional_absent)
    _names("Giá trị khác mẫu, không phải bí mật (giữ nguyên giá trị của bạn)", comparison.differing)
    _names("Để trống trong .env nhưng mẫu có giá trị (giữ nguyên)", comparison.empty)
    _names("Bí mật vẫn là giá trị mẫu, nên đổi trước khi dùng thật", comparison.placeholder_secrets)
    _names("Khai báo trùng trong .env (giữ nguyên, dòng cuối được dùng)", env.duplicates)
    if env.invalid_lines:
        numbers = ", ".join(str(n) for n in env.invalid_lines)
        print(f"Dòng không đọc được trong .env (không in nội dung): {numbers}")


def describe_plan(plan: Plan) -> None:
    if plan.gitignore_patterns:
        print(f"Sẽ thêm vào {GITIGNORE_NAME}: {', '.join(plan.gitignore_patterns)}")
    if plan.backup_path is not None:
        print(f"Sẽ sao lưu {ENV_NAME} hiện tại sang {plan.backup_path.name} (git bỏ qua file này).")
    print(f"Sẽ {'tạo' if plan.kind == 'create' else 'ghi'} {ENV_NAME}.")


def _pending(env: EnvFile | None, comparison: Comparison | None) -> bool:
    return env is None or (comparison is not None and bool(comparison.missing))


def _read_inputs(root: Path) -> tuple[Template, bytes, bytes | None]:
    example_path = root / EXAMPLE_NAME
    if not example_path.is_file():
        raise FileNotFoundError(f"không thấy {EXAMPLE_NAME} trong {root}")
    example_bytes = example_path.read_bytes()
    template = parse_template(example_bytes.decode("utf-8"))
    env_path = root / ENV_NAME
    return template, example_bytes, env_path.read_bytes() if env_path.exists() else None


def _confirm(args: argparse.Namespace) -> bool:
    if args.yes:
        return True
    if not _is_interactive():
        print(
            "Không có terminal tương tác nên không ghi gì. Chạy lại trong terminal "
            "(`make env`) hoặc thêm --yes để đồng ý trước.",
            file=sys.stderr,
        )
        return False
    try:
        answer = _ask("Ghi thay đổi trên? [y/N] ")
    except EOFError:
        print("Không đọc được câu trả lời nên không ghi gì.", file=sys.stderr)
        return False
    return answer.strip().lower() in YES_ANSWERS


def run(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    template, example_bytes, env_bytes = _read_inputs(root)
    env = parse_env(env_bytes.decode("utf-8")) if env_bytes is not None else None
    comparison = compare(template, env) if env is not None else None
    secret_names = [name for name in template.variables if is_secret(name)]
    report(env, comparison, secret_names)

    if not _pending(env, comparison):
        print(f"{ENV_NAME} đã đủ biến của {EXAMPLE_NAME}; không có gì để ghi.")
        return EXIT_OK
    plan = make_plan(root, template, env_bytes, example_bytes)
    describe_plan(plan)
    if args.check:
        print(f"{ENV_NAME} chưa đồng bộ (--check: không ghi).")
        return EXIT_PENDING
    if not _confirm(args):
        return EXIT_PENDING
    apply_plan(root, plan, env_bytes)
    print(f"Đã cập nhật {ENV_NAME}.")
    _names("Hãy tự điền giá trị thật cho các biến bí mật", plan.reminders)
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--check", action="store_true", help="chỉ kiểm tra, không ghi")
    parser.add_argument("--yes", action="store_true", help="đồng ý trước, không hỏi")
    parser.add_argument("--root", default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args(argv)
    _use_utf8_output()
    try:
        return run(args)
    except (OSError, UnicodeDecodeError, RuntimeError) as error:
        # UnicodeDecodeError.__str__ can echo bytes of the file, so it is replaced here.
        message = "file không phải UTF-8" if isinstance(error, UnicodeDecodeError) else str(error)
        print(f"Lỗi: {message}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
