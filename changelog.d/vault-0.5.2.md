### Fixed

- `vault` 0.5.2: `/vault:seed` named the starter as `${CLAUDE_PLUGIN_ROOT}/vault-starter/`, a folder that does not exist; it is `templates/vault-starter/`, as `/vault:vault-init` copies it. The portable build found it.
