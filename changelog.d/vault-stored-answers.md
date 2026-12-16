### Fixed

- `vault` 0.4.0: an answer that `vault_ask` had stored could quote a note for up to 24 hours after the note was deleted or changed. The stored answers now go as soon as the index sees a note change or disappear, and they are not used after an edit of `.vsearchignore` until the next index run.
- `vault` 0.4.0: a build of search by meaning that another session left unfinished is taken over by a session that is still open. `vsearch.py watch` ends with an error when the thread that watches the files has ended, so that a supervisor can start it again.
