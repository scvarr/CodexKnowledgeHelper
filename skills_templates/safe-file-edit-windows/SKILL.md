---
name: safe-file-edit-windows
description: Use for safe Windows file editing when encoding or line-ending mismatches break patch context (BOM/CRLF/mangled text).
---

# Safe File Edit (Windows)

Use this skill when standard patch-based edits are unstable because of encoding or EOL issues.

## Trigger conditions

- `apply_patch` fails due to context mismatch on files with suspicious text encoding.
- Logs contain mojibake artifacts (`Р…`, `Ð…`) or mixed line endings.
- You need deterministic UTF-8 without BOM output.

## Workflow

1. Inspect file encoding/EOL first.
2. If context is stable, use normal `apply_patch`.
3. If context is unstable, stop retrying patch and switch to full-file rewrite.
4. Write with UTF-8 without BOM.
5. Validate with `git diff -- <file>` and a readback sanity check.

## Rules

- Avoid PowerShell `Set-Content` for files where BOM matters.
- Use:
  - `[System.IO.File]::WriteAllText(path, text, [System.Text.UTF8Encoding]::new($false))`
- Do not perform repeated patch retries on broken context.
