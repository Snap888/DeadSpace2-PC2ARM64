"""Rehearse a forward and reverse application on scratch copies of the pre-fix look-control templates."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent


def checked(path, expected):
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected bytes in {path.name}")
    return data


def verify(platform, source):
    manifest = json.loads((ROOT / "source-sha256.json").read_bytes())
    names = [p for p in manifest["patches"] if p.startswith(platform + "-")]
    if not names:
        raise ValueError(platform)
    with TemporaryDirectory(prefix="ds2-check-") as tmp:
        scratch = Path(tmp)
        for name in names:
            spec = manifest["patches"][name]
            patch = ROOT / name
            checked(patch, spec["sha256"])
            for rel, values in spec["files"].items():
                target = (scratch / rel).resolve()
                if not target.is_relative_to(scratch.resolve()) or target.exists():
                    raise ValueError(rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                if values["before"] is None:
                    if (source / rel).exists():
                        raise ValueError(f"New path already exists: {rel}")
                    continue
                data = checked(source / rel, values["before"])
                if "beforeLF" in values:
                    data = data.replace(b"\r\n", b"\n")
                target.write_bytes(data)
                checked(target, values.get("beforeLF", values["before"]))
            for flags, which in [([], "after"), (["--reverse"], "before")]:
                cmd = ["git", "-c", "core.autocrlf=false", "apply", "--no-index",
                       "--whitespace=nowarn", *flags, str(patch)]
                subprocess.run(cmd, cwd=scratch, check=True)
                for rel, values in spec["files"].items():
                    target = scratch / rel
                    expected = values.get("beforeLF", values[which]) if which == "before" else values[which]
                    if expected is None:
                        if target.exists():
                            raise ValueError(f"Reverse left a new file: {rel}")
                    else:
                        checked(target, expected)
            print(f"Verified {name} in both directions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("android", "ios"))
    parser.add_argument("source", type=Path, help="R1.0.3 Android build root (with src/) or iOS build root")
    args = parser.parse_args()
    verify(args.platform, args.source.resolve())
