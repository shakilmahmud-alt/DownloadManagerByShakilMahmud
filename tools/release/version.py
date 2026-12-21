"""Download Manager by Shakil Mahmud's version forms from Cargo.toml.

Matches crates/version and tools/release/version-cases.json:
  X.Y.Z        for a release
  X.Y.Z-pre.N  for main between releases (numbers <= 4 digits, no leading zeros, N >= 1)

CLI:
  python tools/release/version.py json   # JSON object of all version forms
  python tools/release/version.py shell  # shell variable assignments (version_*)
  python tools/release/version.py test   # verify against tools/release/version-cases.json
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import shlex
import sys

TOP = 65535
_NUM_RE = re.compile(r"^(0|[1-9][0-9]{0,3})$")


def _parse_num(text: str) -> int | None:
    if not _NUM_RE.fullmatch(text):
        return None
    return int(text)


@dataclass(frozen=True)
class Version:
    display: str
    base: str
    pre: int | None
    tag: str
    win4: str
    apple: str
    deb: str
    rpm: str
    addon: str
    addon_name: str | None


def parse(text: str) -> Version:
    """Parse X.Y.Z or X.Y.Z-pre.N into all derived forms."""
    if not isinstance(text, str):
        raise ValueError(f"invalid version: {text!r}")
    if "-" in text:
        main, rest = text.split("-", 1)
        if not rest.startswith("pre."):
            raise ValueError(f"invalid pre-release version: {text!r}")
        pre = _parse_num(rest[len("pre."):])
        if pre is None or pre == 0:
            raise ValueError(f"invalid pre-release number in {text!r}")
    else:
        main, pre = text, None

    parts = main.split(".")
    if len(parts) != 3:
        raise ValueError(f"expected X.Y.Z version: {text!r}")
    nums = [_parse_num(p) for p in parts]
    if any(n is None for n in nums):
        raise ValueError(f"invalid version numbers in {text!r}")
    major, minor, patch = nums[0], nums[1], nums[2]
    assert major is not None and minor is not None and patch is not None

    if pre is not None and (major, minor, patch) == (0, 0, 0):
        raise ValueError(f"0.0.0 cannot have a pre-release: {text!r}")

    base = f"{major}.{minor}.{patch}"
    display = text
    tag = f"v{display}"
    apple = base

    if pre is None:
        win4_nums = [major, minor, patch, 0]
        addon_nums = [major, minor, patch]
        deb = base
        addon_name = None
    else:
        if patch > 0:
            before = [major, minor, patch - 1]
        elif minor > 0:
            before = [major, minor - 1, TOP]
        else:
            before = [major - 1, TOP, TOP]
        win4_nums = [*before, pre]
        addon_nums = [*before, pre]
        deb = f"{base}~pre.{pre}"
        addon_name = display

    return Version(
        display=display,
        base=base,
        pre=pre,
        tag=tag,
        win4=".".join(str(n) for n in win4_nums),
        apple=apple,
        deb=deb,
        rpm=deb,
        addon=".".join(str(n) for n in addon_nums),
        addon_name=addon_name,
    )


def _cargo_version() -> str:
    root = Path(__file__).resolve().parents[2]
    cargo = root / "Cargo.toml"
    in_pkg = False
    for raw in cargo.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("["):
            in_pkg = line == "[workspace.package]"
            continue
        if in_pkg and line.startswith("version"):
            m = re.match(r'^version\s*=\s*"([^"]+)"', line)
            if m:
                return m.group(1)
    raise RuntimeError(f"no [workspace.package] version found in {cargo}")


def current() -> Version:
    return parse(_cargo_version())


def _self_test() -> None:
    cases_path = Path(__file__).resolve().with_name("version-cases.json")
    data = json.loads(cases_path.read_text(encoding="utf-8"))
    for row in data["rows"]:
        got = asdict(parse(row["v"]))
        for k, want in row.items():
            if k == "v":
                continue
            assert got[k] == want, f"{row['v']}.{k}: got {got[k]!r}, want {want!r}"
    for bad in data["invalid"]:
        try:
            parse(bad)
        except ValueError:
            continue
        raise AssertionError(f"expected ValueError for invalid version {bad!r}")


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else "json"
    if mode == "test":
        _self_test()
        print("version.py: all cases passed")
        return 0
    v = current()
    if mode == "json":
        print(json.dumps(asdict(v)))
        return 0
    if mode == "shell":
        data = asdict(v)
        for k, val in data.items():
            text = "" if val is None else str(val)
            print(f"version_{k}={shlex.quote(text)}")
        return 0
    print(f"usage: {argv[0]} [json|shell|test]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
