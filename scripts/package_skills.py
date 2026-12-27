"""Build the two single-file skill archives and SHA256SUMS in dist/."""

import argparse
import hashlib
import io
import json
import re
import stat
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile, ZipInfo

SKILLS = ("conversation-handoff", "resume-handoff")


def check_path(path: Path, *, directory: bool = False) -> None:
    """Reject links (including Windows junctions) and special files."""
    info = path.lstat()
    reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    if directory:
        valid = stat.S_ISDIR(info.st_mode)
    else:
        valid = stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    if reparse or not valid:
        raise ValueError(
            f"Expected a plain {'directory' if directory else 'file'}: {path}"
        )


def check_contents(directory: Path, expected: tuple[str, ...]) -> None:
    check_path(directory, directory=True)
    if {entry.name for entry in directory.iterdir()} != set(expected):
        raise ValueError(f"{directory} must contain only {', '.join(expected)}")


def scalar(value: str) -> str:
    """Accept a single plain, single-quoted, or JSON-quoted string."""
    value = value.strip()
    if value.startswith('"'):
        value = json.loads(value)
    elif re.fullmatch(r"'(?:[^']|'')*'", value):
        value = value[1:-1].replace("''", "'")
    elif (
        value.startswith(tuple("'#!&*|>[]{}%@`"))
        or value.lower() in {"~", "null", "false", "true"}
        or ": " in value
        or " #" in value
    ):
        raise ValueError("Quote the front matter value as a string")
    if not value.strip() or "\x00" in value:
        raise ValueError("Empty or invalid front matter value")
    return value


def read_skill(directory: Path) -> bytes:
    check_contents(directory, ("SKILL.md",))
    source = directory / "SKILL.md"
    check_path(source)
    data = source.read_bytes()
    lines = data.decode("utf-8").splitlines()
    if (
        len(lines) < 5
        or lines[0] != "---"
        or lines[3] != "---"
        or not any(line.strip() for line in lines[4:])
        or b"\x00" in data
    ):
        raise ValueError(f"Expected two front matter fields and a body in {source}")
    fields = {}
    for line in lines[1:3]:
        key, separator, value = line.partition(": ")
        if not separator or key not in {"name", "description"} or key in fields:
            raise ValueError(f"Expected one name and one description in {source}")
        fields[key] = scalar(value)
    if fields["name"] != directory.name:
        raise ValueError(f"Skill name must match {directory.name}")
    return data


def archive(data: bytes) -> bytes:
    # Fix all metadata and store the exact bytes independently of the host and zlib.
    entry = ZipInfo("SKILL.md", (2000, 1, 1, 0, 0, 0))
    entry.create_system = 0
    entry.external_attr = 0x20  # DOS archive bit
    output = io.BytesIO()
    with ZipFile(output, "w") as package:
        package.writestr(entry, data, compress_type=ZIP_STORED)
    return output.getvalue()


def build(root: Path) -> None:
    skills = root / "skills"
    check_contents(skills, SKILLS)
    outputs = {f"{name}.zip": archive(read_skill(skills / name)) for name in SKILLS}
    outputs["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {filename}\n"
        for filename, data in outputs.items()
    ).encode("ascii")

    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    check_path(dist, directory=True)
    for entry in dist.iterdir():
        if entry.name not in outputs:
            raise ValueError(f"Unexpected file in dist: {entry.name}")
        check_path(entry)

    # Replace complete files only after both skills have passed validation.
    with TemporaryDirectory(dir=dist) as staging:
        for filename, data in outputs.items():
            (Path(staging) / filename).write_bytes(data)
        for filename in outputs:
            (Path(staging) / filename).replace(dist / filename)


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        build(Path(__file__).resolve().parents[1])
    except (OSError, ValueError) as error:
        raise SystemExit(f"Cannot package skills: {error}") from None
