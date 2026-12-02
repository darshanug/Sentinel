# Sentinel — File Integrity Monitor

Sentinel is a small, command-line Python project that records SHA-256 hashes for files in a folder and compares them later. It reports files that were **modified**, **added**, or **deleted**.

This is an educational starter project. It helps you learn hashing, file handling, baselines, and change detection. It is not antivirus software and does not prevent changes.

## What it does

- Creates a JSON baseline containing each file's relative path and SHA-256 hash.
- Scans the same folder and compares current hashes to the baseline.
- Reports modified, new, and deleted files.
- Uses only Python's standard library; no packages need to be installed.
- Reads files in chunks, so it does not load an entire large file into memory.
- Skips symbolic links and refuses to include the baseline inside the monitored folder.

## Requirements

- Python 3.9 or newer
- Windows, macOS, or Linux terminal

## Quick start in VS Code

1. Unzip the project and open the folder: **File > Open Folder...**
2. Install the **Python** extension if VS Code suggests it.
3. Open the terminal with **Ctrl + `** and run the safe demo:

```powershell
py sentinel.py demo
```

The demo builds a temporary folder, takes a baseline, makes changes, shows the report, and deletes everything afterwards.

Other ways to run from VS Code:

- **Run and Debug** (Ctrl+Shift+D): pick *Sentinel: demo*, *create baseline*, or *scan*, then press F5.
- **Terminal > Run Task...**: *Sentinel: run demo* or *Sentinel: run tests*.
- **Testing** panel (beaker icon): runs the unit tests in `tests/`.

## New in 1.1

- Clean, colour-coded report with a header, summary, and short hash change for modified files.
- `--exclude PATTERN` (repeatable) on `baseline` to ignore things like `*.log` or `.git`. The patterns are saved in the baseline, so every scan uses the same rules.
- `scan --json` prints a machine-readable result; `scan --log FILE` appends one JSON line per scan.
- `--no-color` and `--ascii` for terminals that need plain output (colour is also turned off automatically when output is piped or `NO_COLOR` is set).
- `demo` command and a `tests/` folder with unit tests (`py -m unittest discover -s tests -v`).
- Old v1.0 baselines still work.

## Start on Windows

Open PowerShell in this project folder and check Python:

```powershell
py --version
```

Make a safe practice folder and two sample files:

```powershell
New-Item -ItemType Directory -Force -Path .\practice-files | Out-Null
Set-Content -Path .\practice-files\notes.txt -Value 'Sentinel practice file'
Set-Content -Path .\practice-files\config.txt -Value 'mode=beginner'
```

Create the baseline beside (not inside) the practice folder:

```powershell
py .\sentinel.py baseline .\practice-files --baseline .\practice-baseline.json
```

Scan without changing anything:

```powershell
py .\sentinel.py scan .\practice-files --baseline .\practice-baseline.json
```

You should see `No changes detected.`

## Safely observe all three change types

Use only the disposable `practice-files` folder above. First modify one file and add another:

```powershell
Set-Content -Path .\practice-files\notes.txt -Value 'I changed this for a Sentinel demo'
Set-Content -Path .\practice-files\new.txt -Value 'A newly added practice file'
Remove-Item -LiteralPath .\practice-files\config.txt
```

Then scan again:

```powershell
py .\sentinel.py scan .\practice-files --baseline .\practice-baseline.json
```

Sentinel should report `MODIFIED: notes.txt`, `NEW: new.txt`, and `DELETED: config.txt`. A scan with changes exits with status code 1; no changes exits 0; an error or incomplete scan exits 2. This makes the result usable in scripts while keeping the printed explanation clear.

To return to a clean demo, recreate the practice files and intentionally make a fresh baseline:

```powershell
Set-Content -Path .\practice-files\notes.txt -Value 'Sentinel practice file'
Set-Content -Path .\practice-files\config.txt -Value 'mode=beginner'
Remove-Item -LiteralPath .\practice-files\new.txt
py .\sentinel.py baseline .\practice-files --baseline .\practice-baseline.json --force
```

## macOS or Linux

Use `python3` in place of `py`, and adapt the sample-folder commands to your shell. The monitor itself is cross-platform.

## How the code works

1. `sha256_file()` reads the file as bytes in 1 MiB chunks and feeds each chunk to Python's `hashlib.sha256()`.
2. `collect_files()` walks the chosen folder and maps each relative filename to its hash.
3. `baseline` saves that map as JSON, along with the folder path and format version.
4. `scan` loads the JSON, hashes the current files, and compares the two filename-to-hash maps:
   - A path in both maps with different hashes is **modified**.
   - A path only in the current map is **new**.
   - A path only in the baseline is **deleted**.

The hash is a compact fingerprint of file contents. A changed file will normally have a different SHA-256 digest, even if its filename stays the same. The baseline stores hashes, not copies of the files.

## Example commands

```text
py sentinel.py baseline <folder> --baseline <baseline.json>
py sentinel.py scan <folder> --baseline <baseline.json>
```

The baseline must be outside the monitored folder. Sentinel also checks that a scan uses the same folder path that was used when creating the baseline. To deliberately replace a baseline, pass `--force` to the `baseline` command. Re-baselining accepts the folder's current state as the new reference, so do it only when you intend to trust that state.

## Security notes and limitations

- Keep the baseline somewhere protected. If an attacker can change both a file and its baseline hash, this simple tool may not detect the change.
- Sentinel reports changes after a scan; it does not block or repair them, monitor continuously, or alert in real time.
- SHA-256 helps compare file contents. It does not establish who created a file or whether a file is safe to open.
- Symbolic links are skipped. Files that cannot be read make the scan incomplete; Sentinel returns an error instead of claiming the result is clean.
- This beginner version does not protect against a file changing while it is being read, nor against every filesystem race or permission edge case.
- Scan only folders you own or are authorized to inspect. The included demo uses files created specifically for practice.

## Project structure

```text
Sentinel/
├── sentinel.py          # CLI implementation
├── tests/               # Unit tests
├── .vscode/             # Run, debug, and test setup for VS Code
├── README.md            # Setup, usage, explanation, and limitations
├── SAFE_TESTING.md      # Guided disposable-folder exercise
├── RESUME.md            # Honest resume bullet template
├── LINKEDIN_POST.md     # Draft post to personalize
└── .gitignore           # Keeps local baselines and Python cache out of Git
```

## Next ideas

Timestamps, logging, exclude patterns, and unit tests are now done. Good next steps: protect the baseline with an HMAC or digital signature, add a `watch` mode that re-scans on an interval, or send an email/desktop alert when changes are found. Add one feature at a time and document what you learned.
