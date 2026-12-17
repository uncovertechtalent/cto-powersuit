### Fixed

- `vault` 0.5.1: `/vault:connect` gave its read-only key also to the program that updates the search: to `uv`, to the packages of the search, and to the process that builds search by meaning after the run. None of them needs it, and the connector no longer passes it on. The skill now also says that a key set in a shell is visible to everything started from that shell, and how to set it without leaving it in the shell history. Nobody with a released version had this, because the connector is new in this release. If you ran it from `main` with a key, replace that key to be safe.
