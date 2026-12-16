### Added

- `vault` 0.5.0: `/vault:connect`, the first connector. It copies the issues, pull requests, and Markdown documents of a GitHub repository into `reference/github/` as notes marked `trust: third-party`, read-only. It runs only with a scope file that a person approved. A public repository needs no key. A second run writes only what changed, and an issue that was deleted or transferred on GitHub leaves the notes, the links, and the search. Account names, text from outsiders and bots, hidden text, and texts that hold something shaped like a key stay out.
