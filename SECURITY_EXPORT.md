# SECURITY_EXPORT

This repository is a clean export intended for external sharing and testing.

## Never commit

- Real `.env` files or any secrets/tokens/passwords.
- `knowledge_base/`, `source/`, `source_updates/`, `others/`, `pre_light/`.
- Local benchmark outputs and reports.
- Local database dumps or runtime logs.

## Pre-push checklist

1. Run `git ls-files` and confirm excluded paths are absent.
2. Run a secret scan over tracked files.
3. Verify `.env.example` is the only env file in git.