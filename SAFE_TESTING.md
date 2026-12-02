# Sentinel safe practice checklist

This exercise uses only the disposable `practice-files` folder in this project. Do not point the demo commands at Windows, application, or personal folders.

## 1. Create two harmless files

In PowerShell, from the Sentinel project folder:

```powershell
New-Item -ItemType Directory -Force -Path .\practice-files | Out-Null
Set-Content -Path .\practice-files\notes.txt -Value 'Sentinel practice file'
Set-Content -Path .\practice-files\config.txt -Value 'mode=beginner'
```

## 2. Record the starting point

```powershell
py .\sentinel.py baseline .\practice-files --baseline .\practice-baseline.json
```

The baseline JSON is outside `practice-files`. It records hashes and relative paths, not copies of the sample file contents.

## 3. Confirm no changes

```powershell
py .\sentinel.py scan .\practice-files --baseline .\practice-baseline.json
```

Expected: `No changes detected.`

## 4. Modify, add, and delete sample files

```powershell
Set-Content -Path .\practice-files\notes.txt -Value 'I changed this for a Sentinel demo'
Set-Content -Path .\practice-files\new.txt -Value 'A newly added practice file'
Remove-Item -LiteralPath .\practice-files\config.txt
```

Run the scan again. Expected categories: `MODIFIED`, `NEW`, and `DELETED`.

## 5. Learn by inspecting

- Open `practice-baseline.json` and find one filename and its 64-character digest.
- Change one character in `notes.txt`, scan, then change it back and scan again.
- Try scanning with a misspelled baseline path and observe the error message.
- Try creating a baseline twice without `--force`; Sentinel should protect the old baseline from accidental replacement.

## Cleanup

When you are finished, you can remove only the practice folder and practice baseline you created:

```powershell
Remove-Item -LiteralPath .\practice-files -Recurse
Remove-Item -LiteralPath .\practice-baseline.json
```

The cleanup commands target the disposable demo artifacts in this project. Check the paths before running them if you changed the exercise location.
