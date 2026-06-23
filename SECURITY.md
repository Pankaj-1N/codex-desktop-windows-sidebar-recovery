# Security and Privacy

This utility processes sensitive local Codex metadata. Real databases and backups must remain private.

## Never Share

- `state_5.sqlite` or its WAL/SHM files;
- `.codex-global-state.json`;
- session JSONL files;
- recovery backup folders;
- API keys, tokens, passwords, cookies, private keys, or `.env` files;
- chat screenshots, previews, thread IDs, private project names, or source paths;
- private source code.

## Safe Diagnostics

Usually safe after review:

- Codex Desktop version;
- Windows version;
- whether SQLite integrity returned `ok`;
- total and active thread counts;
- number of recoverable projects;
- whether the failure occurred during dry-run, backup, validation, or atomic replacement.

Even project folder names can be sensitive. Replace them with labels such as `Project A` before posting.

## Reporting a Vulnerability

Open a minimal GitHub security advisory or contact the maintainer privately. Describe the vulnerability class and reproduction using synthetic data. Do not attach real Codex files.

## Scope

The tool intentionally refuses to repair a corrupt SQLite database. Database forensics and credential recovery are outside scope.
