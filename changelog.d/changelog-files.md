### Changed

- The changelog: a pull request adds one file to `changelog.d/` and no longer edits `CHANGELOG.md`, so two open pull requests no longer conflict there. `scripts/changelog.py` puts the files together at the release, and `scripts/check_release.py` checks them.
