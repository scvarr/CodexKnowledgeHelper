# SECURITY_EXPORT

This repository is prepared for public sharing.

Do not commit:
- Any `.env` file with real credentials.
- `knowledge_base/`, `source/`, `source_updates/`, `others/`, `pre_light/` runtime data.
- Benchmark outputs and private reports.

Before publishing:
1. Run `git ls-files` and ensure forbidden paths above are absent.
2. Run a secret scan for `API_KEY`, `PASSWORD`, `DSN`, and private key markers.
3. Run tests and docker smoke checks in isolated clean profile/ports.