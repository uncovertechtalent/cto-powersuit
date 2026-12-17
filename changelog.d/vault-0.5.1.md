### Fixed

- `vault` 0.5.1: `/vault:connect` gave its read-only key also to the program that updates the search: to `uv`, to the packages of the search, and to the process that builds search by meaning after the run. None of them needs it, and now only the connector has it. Nobody with a released version had this, because the connector is new in this release. If you ran it from `main` with a key, replace that key to be safe.
