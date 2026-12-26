# One changelog file per pull request

A pull request that a user of the suite will notice adds one file here and leaves [CHANGELOG.md](../CHANGELOG.md) alone. Every pull request used to add its lines at the same place in `CHANGELOG.md`, so each merge put every other open pull request in conflict and cost it its approval.

- **Name:** lower case, ending in `.md`. Use the plugin and its new version (`vault-0.3.2.md`) or the topic (`roadmap.md`).
- **Content:** one or more of the headings `### Added`, `### Changed`, `### Fixed`, `### Removed` and `### Security`, each with entries that start with `- `. A longer entry continues on lines indented by two spaces.
- **Links:** write them as they have to work in `CHANGELOG.md`, so a path starts at the top of the repository.

```markdown
### Fixed

- `vault` 0.3.2: what was wrong, and what happens now.
```

`python3 scripts/changelog.py show` prints what the next release would say. At the release, `python3 scripts/changelog.py assemble --version x.y.z` moves every entry into `CHANGELOG.md` and deletes the files. After `metadata.version` changes, `python3 scripts/build_portable.py` rebuilds the portable copies in `skills/`, which name the version. Push the tag right after the release is merged: between the two, CI fails every pull request that has a file here. CI ([`scripts/check_release.py`](../scripts/check_release.py)) fails a file in another form, entries under `## Unreleased` in `CHANGELOG.md`, and a release that leaves files here.
