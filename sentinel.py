"""Sentinel - a small, educational file integrity monitor using SHA-256.

Commands
    baseline  record a trusted snapshot of a folder
    scan      compare a folder against a snapshot
    demo      run a safe, self-cleaning walkthrough in a temp folder

Exit codes (scan): 0 = no changes, 1 = changes found, 2 = error / incomplete.
"""

import argparse
import fnmatch
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path


__version__ = "1.1.0"
FORMAT_VERSION = 1          # unchanged: v1.0 baselines still load fine
CHUNK_SIZE = 1024 * 1024


# --------------------------------------------------------------------------
# Terminal output helpers
# --------------------------------------------------------------------------

class UI:
    """Tiny helper for colour + symbols. Falls back to plain ASCII safely."""

    CODES = {"bold": "1", "dim": "2", "red": "31", "green": "32",
             "yellow": "33", "cyan": "36"}

    def __init__(self, color=True, use_unicode=True):
        self.color = color
        self.unicode = use_unicode
        self.rule_char = "\u2500" if use_unicode else "-"
        self.ok = "\u2714" if use_unicode else "OK"
        self.warn = "\u26a0" if use_unicode else "!"
        self.dot = "\u00b7" if use_unicode else "|"
        self.arrow = "\u2192" if use_unicode else "->"

    def paint(self, text, *styles):
        if not self.color or not styles:
            return text
        codes = ";".join(self.CODES[s] for s in styles)
        return f"\033[{codes}m{text}\033[0m"

    def header(self, subtitle):
        title = f"SENTINEL  {self.dot}  {subtitle}"
        print()
        print("  " + self.paint(title, "bold", "cyan"))
        print("  " + self.paint(self.rule_char * len(title), "dim"))

    def field(self, name, value):
        print("  " + self.paint(f"{name:<9}", "dim") + f" {value}")


def make_ui(args):
    """Choose colour/unicode based on the terminal and user flags."""
    if os.name == "nt":
        os.system("")  # switches on ANSI colour support in Windows consoles
    stream = sys.stdout
    is_tty = hasattr(stream, "isatty") and stream.isatty()
    color = is_tty and not getattr(args, "no_color", False) and "NO_COLOR" not in os.environ
    encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
    use_unicode = encoding == "utf8" and not getattr(args, "ascii", False)
    return UI(color=color, use_unicode=use_unicode)


def short_time(iso_text):
    try:
        return datetime.fromisoformat(iso_text).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return "unknown time"


# --------------------------------------------------------------------------
# Hashing and folder walking
# --------------------------------------------------------------------------

def sha256_file(path):
    """Return the SHA-256 digest for a file, reading it in 1 MiB pieces."""
    digest = hashlib.sha256()
    with path.open("rb") as file_handle:
        while True:
            chunk = file_handle.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def is_inside(path, directory):
    """Whether path is directory itself or one of its descendants."""
    try:
        path.relative_to(directory)
        return True
    except ValueError:
        return False


def is_excluded(relative_path, name, patterns):
    """Match a relative path or bare name against glob patterns."""
    for pattern in patterns:
        pattern = pattern.rstrip("/\\")
        if fnmatch.fnmatch(relative_path, pattern) or fnmatch.fnmatch(name, pattern):
            return True
    return False


def collect_files(root, exclude=(), show_progress=False):
    """Map safe, relative file paths to their SHA-256 hashes."""
    results = {}
    errors = []
    show_progress = show_progress and sys.stderr.isatty()
    progress_shown = False

    for current_dir, dir_names, file_names in os.walk(root, followlinks=False):
        current = Path(current_dir)
        # Do not descend into symlinked or excluded directories.
        dir_names[:] = [
            name for name in dir_names
            if not (current / name).is_symlink()
            and not is_excluded((current / name).relative_to(root).as_posix(), name, exclude)
        ]

        for name in file_names:
            path = current / name
            if path.is_symlink():
                continue
            relative_path = path.relative_to(root).as_posix()
            if is_excluded(relative_path, name, exclude):
                continue
            try:
                results[relative_path] = sha256_file(path)
            except OSError as error:
                errors.append(f"{relative_path}: {error}")
            if show_progress and len(results) % 25 == 0:
                print(f"\r  Hashing... {len(results)} files", end="", file=sys.stderr)
                progress_shown = True

    if progress_shown:
        print("\r" + " " * 40 + "\r", end="", file=sys.stderr)
    return results, errors


def prepare_paths(root_argument, baseline_argument):
    root = Path(root_argument).expanduser().resolve()
    baseline = Path(baseline_argument).expanduser().resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError(f"Folder does not exist or is not a folder: {root}")
    if is_inside(baseline, root):
        raise ValueError(
            "Keep the baseline file outside the folder being monitored. "
            "Otherwise Sentinel could include its own baseline."
        )
    return root, baseline


# --------------------------------------------------------------------------
# Baseline file handling
# --------------------------------------------------------------------------

def save_baseline(root, baseline_path, file_hashes, exclude=()):
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "format_version": FORMAT_VERSION,
        "algorithm": "sha256",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "root": str(root),
        "exclude": list(exclude),
        "files": dict(sorted(file_hashes.items())),
    }

    temporary_name = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=baseline_path.parent,
            delete=False, suffix=".tmp"
        ) as temporary_file:
            temporary_name = temporary_file.name
            json.dump(data, temporary_file, indent=2)
            temporary_file.write("\n")
        os.replace(temporary_name, baseline_path)
    finally:
        if temporary_name and os.path.exists(temporary_name):
            os.unlink(temporary_name)


def load_baseline(path):
    try:
        with path.open("r", encoding="utf-8") as baseline_file:
            data = json.load(baseline_file)
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Could not read baseline file: {error}") from error

    if not isinstance(data, dict) or data.get("format_version") != FORMAT_VERSION:
        raise ValueError("Unsupported or invalid baseline format.")
    if data.get("algorithm") != "sha256" or not isinstance(data.get("files"), dict):
        raise ValueError("Baseline is missing valid SHA-256 file data.")
    if not isinstance(data.get("root"), str):
        raise ValueError("Baseline is missing its monitored folder path.")
    exclude = data.get("exclude", [])
    if not isinstance(exclude, list) or not all(isinstance(p, str) for p in exclude):
        raise ValueError("Baseline has an invalid exclude list.")

    for relative_path, file_hash in data["files"].items():
        if (
            not isinstance(relative_path, str)
            or not isinstance(file_hash, str)
            or len(file_hash) != 64
            or any(character not in "0123456789abcdef" for character in file_hash)
        ):
            raise ValueError("Baseline contains an invalid path or SHA-256 hash.")

    return data


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def print_read_errors(message, errors):
    print(message, file=sys.stderr)
    for error in errors:
        print(f"  - {error}", file=sys.stderr)


def create_baseline(args):
    ui = make_ui(args)
    root, baseline_path = prepare_paths(args.folder, args.baseline)
    if baseline_path.exists() and not args.force:
        raise ValueError(
            f"Baseline already exists: {baseline_path}\n"
            "Use --force only when you intentionally want to replace it."
        )

    exclude = list(args.exclude or [])
    started = time.perf_counter()
    file_hashes, errors = collect_files(root, exclude, show_progress=True)
    if errors:
        print_read_errors("Could not read every file; baseline was not created:", errors)
        return 2

    save_baseline(root, baseline_path, file_hashes, exclude)
    elapsed = time.perf_counter() - started

    ui.header("Baseline")
    ui.field("Folder", root)
    ui.field("Baseline", baseline_path)
    ui.field("Files", f"{len(file_hashes)} recorded {ui.dot} {elapsed:.2f}s")
    if exclude:
        ui.field("Excluded", ", ".join(exclude))
    print()
    print("  " + ui.paint(f"{ui.ok} Baseline created", "bold", "green"))
    print()
    return 0


def compare_to_baseline(args):
    ui = make_ui(args)
    root, baseline_path = prepare_paths(args.folder, args.baseline)
    data = load_baseline(baseline_path)
    baseline_root = Path(data["root"]).expanduser().resolve()
    if root != baseline_root:
        raise ValueError(
            "This baseline belongs to a different folder.\n"
            f"Baseline folder: {baseline_root}\nSelected folder: {root}"
        )

    started = time.perf_counter()
    current_files, errors = collect_files(root, data.get("exclude", []), show_progress=True)
    if errors:
        print_read_errors("Could not read every file; comparison is incomplete:", errors)
        return 2
    elapsed = time.perf_counter() - started

    original_files = data["files"]
    added = sorted(current_files.keys() - original_files.keys())
    deleted = sorted(original_files.keys() - current_files.keys())
    modified = sorted(
        path for path in current_files.keys() & original_files.keys()
        if current_files[path] != original_files[path]
    )
    changed = bool(added or deleted or modified)
    exit_code = 1 if changed else 0
    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")

    report = {
        "timestamp": timestamp,
        "status": "changes" if changed else "clean",
        "folder": str(root),
        "baseline": str(baseline_path),
        "files_scanned": len(current_files),
        "modified": modified,
        "new": added,
        "deleted": deleted,
    }

    if args.log:
        with Path(args.log).expanduser().open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(report) + "\n")

    if args.json:
        print(json.dumps(report, indent=2))
        return exit_code

    ui.header("Scan")
    ui.field("Folder", root)
    ui.field("Baseline", f"{baseline_path}  " + ui.paint(
        f"(created {short_time(data.get('created_at'))})", "dim"))
    ui.field("Scanned", f"{len(current_files)} files {ui.dot} {elapsed:.2f}s")
    print()

    if not changed:
        print("  " + ui.paint(f"{ui.ok} No changes detected", "bold", "green"))
        print()
        return 0

    print("  " + ui.paint(f"{ui.warn} CHANGES DETECTED", "bold", "yellow"))
    print()
    rows = (
        ("~", "MODIFIED", "yellow", modified),
        ("+", "NEW", "green", added),
        ("-", "DELETED", "red", deleted),
    )
    for symbol, label, color, paths in rows:
        for path in paths:
            tag = ui.paint(f"{symbol} {label:<8}", "bold", color)
            line = f"    {tag}  {path}"
            if label == "MODIFIED":
                old = original_files[path][:8]
                new = current_files[path][:8]
                line += "  " + ui.paint(f"{old} {ui.arrow} {new}", "dim")
            print(line)
    print()
    summary = (
        f"{len(modified)} modified {ui.dot} {len(added)} new {ui.dot} {len(deleted)} deleted"
    )
    print("  " + ui.paint("Summary", "dim") + f"  {summary}")
    print()
    return 1


def run_demo(args):
    """Walk through every feature inside a throw-away temp folder."""
    ui = make_ui(args)
    sandbox = Path(tempfile.mkdtemp(prefix="sentinel-demo-"))
    folder = sandbox / "practice-files"
    baseline = sandbox / "practice-baseline.json"
    folder.mkdir()

    def step(number, text):
        print()
        print("  " + ui.paint(f"STEP {number}", "bold", "cyan") + f"  {text}")

    def sub_args(**extra):
        values = dict(folder=str(folder), baseline=str(baseline), force=False,
                      exclude=[], json=False, log=None,
                      no_color=args.no_color, ascii=args.ascii)
        values.update(extra)
        return argparse.Namespace(**values)

    try:
        step(1, "Create two harmless practice files")
        (folder / "notes.txt").write_text("Sentinel practice file\n", encoding="utf-8")
        (folder / "config.txt").write_text("mode=beginner\n", encoding="utf-8")

        step(2, "Record the baseline (the trusted starting point)")
        create_baseline(sub_args())

        step(3, "Scan again without touching anything")
        compare_to_baseline(sub_args())

        step(4, "Modify one file, add one, delete one")
        (folder / "notes.txt").write_text("I changed this file\n", encoding="utf-8")
        (folder / "new.txt").write_text("A new practice file\n", encoding="utf-8")
        (folder / "config.txt").unlink()

        step(5, "Scan once more")
        compare_to_baseline(sub_args())

        print("  " + ui.paint("Demo finished. Temporary files were removed.", "dim"))
        print()
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)
    return 0


# --------------------------------------------------------------------------
# Command-line interface
# --------------------------------------------------------------------------

def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--no-color", action="store_true", help="Disable coloured output")
    common.add_argument("--ascii", action="store_true", help="Use plain ASCII symbols only")

    parser = argparse.ArgumentParser(
        prog="sentinel",
        description="Record and compare SHA-256 hashes for files in a folder.",
    )
    parser.add_argument("--version", action="version", version=f"Sentinel {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    baseline_parser = commands.add_parser(
        "baseline", parents=[common],
        help="Create a trusted starting snapshot of a folder.",
    )
    baseline_parser.add_argument("folder", help="Folder to record")
    baseline_parser.add_argument(
        "--baseline", required=True, help="Path for the JSON baseline (outside the folder)"
    )
    baseline_parser.add_argument(
        "--force", action="store_true", help="Replace an existing baseline intentionally"
    )
    baseline_parser.add_argument(
        "--exclude", action="append", metavar="PATTERN",
        help="Glob to ignore, e.g. '*.log' or '.git' (repeatable; saved in the baseline)",
    )
    baseline_parser.set_defaults(action=create_baseline)

    scan_parser = commands.add_parser(
        "scan", parents=[common],
        help="Compare a folder against an existing baseline.",
    )
    scan_parser.add_argument("folder", help="Folder to check")
    scan_parser.add_argument(
        "--baseline", required=True, help="Path to the JSON baseline"
    )
    scan_parser.add_argument(
        "--json", action="store_true", help="Print the result as JSON (for scripts)"
    )
    scan_parser.add_argument(
        "--log", metavar="FILE", help="Append one JSON line per scan to this file"
    )
    scan_parser.set_defaults(action=compare_to_baseline)

    demo_parser = commands.add_parser(
        "demo", parents=[common],
        help="Run a safe walkthrough in a temporary folder.",
    )
    demo_parser.set_defaults(action=run_demo)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.action(args)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
