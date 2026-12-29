# Contributing

Bug reports, test results from other computers, templates and fixes are welcome.

## Before you start
Open an issue first for a larger change. Small fixes can go straight to a pull request.

## Set up
```
git clone https://github.com/<your name>/PromptFrame.git
studio setup --minimal
studio test --unit --functional
```
Unit tests need only Python (`python tests/run.py --unit`). Functional tests make a short real video.

## Rules
- **No personal data.** No names, home folders, drive paths, keys or private projects. A test searches for them.
- **No large files.** Videos, models and tools are downloaded, never committed.
- **Licences.** Add only work that is yours or whose licence allows redistribution, and record it in `THIRD_PARTY_NOTICES.md` or `assets/sfx/LICENSES.md`. "Free to use" is not enough if passing the file on is forbidden.
- **Pinned downloads.** A component needs a fixed version, an HTTPS address, size, SHA-256 value and licence in `installer/components.json`.
- **No silent costs.** Nothing may contact a paid or hosted service without the user's decision.
- **Honest claims.** Write that something works only where you tried it.
- **Small context.** Keep skill descriptions short and put details in reference files.
- Python uses the standard library where practical. Text files are UTF-8 with LF line ends; `.cmd` files use CRLF.

By contributing you agree that your work is licensed under Apache-2.0, as described in section 5 of the [licence](LICENSE).

Be kind and factual. Maintainers may close issues or remove comments that are abusive.
