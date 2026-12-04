from __future__ import annotations

import argparse
import hashlib
import zipfile
from pathlib import Path

FORBIDDEN_NAMES = {
    "auth.json",
    "step-login.json",
    "device-id",
    "grant-baseline.json",
    "campaign-summary.md",
    "watch.log",
}
FORBIDDEN_SUFFIXES = {".pyc", ".log", ".zip", ".sha256"}


def build(version: str, output_dir: Path) -> tuple[Path, str]:
    root = Path(__file__).resolve().parents[1]
    output_dir.mkdir(parents=True, exist_ok=True)
    output_root = output_dir.resolve()
    root_resolved = root.resolve()
    output_inside_root = output_root == root_resolved or root_resolved in output_root.parents
    zip_path = output_dir / f"stepcode-credit-monitor-v{version}.zip"
    files = [
        path
        for path in sorted(root.rglob("*"))
        if path.is_file()
        and "__pycache__" not in path.parts
        and path.name not in FORBIDDEN_NAMES
        and path.suffix not in FORBIDDEN_SUFFIXES
        and ".git" not in path.parts
        and (not output_inside_root or output_root not in path.parents)
    ]
    if not files:
        raise SystemExit("No files found to package.")

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, Path(root.name) / path.relative_to(root))

    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    checksum = output_dir / f"{zip_path.name}.sha256"
    checksum.write_text(f"{digest}  {zip_path.name}\n", encoding="ascii")
    return zip_path, digest


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a sanitized release ZIP.")
    parser.add_argument("--version", required=True, help="Version without leading v")
    parser.add_argument("--output-dir", type=Path, default=Path("dist"))
    args = parser.parse_args()
    zip_path, digest = build(args.version.removeprefix("v"), args.output_dir)
    print(f"zip={zip_path}")
    print(f"sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
