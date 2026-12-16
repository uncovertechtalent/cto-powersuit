### Changed

- `vault` 0.4.0: the first index no longer keeps anybody waiting. Keyword search answers as soon as the index is written, and search by meaning is built in the background, the owner's notes first. Until it is complete, the first hit carries `semantic` with the state. `vault_reindex` returns at once with the progress, and `vsearch.py index --background` does the same on the command line. A build that was cut short goes on at the next session or index run. Sections are embedded in batches, on half of the processor cores (`VSEARCH_EMBED_THREADS`), and the database stays free for searches and reindexing meanwhile.
- `vault` 0.4.0: the default embedding model is `intfloat/multilingual-e5-small`, fetched at one fixed commit: about 135 MB where the old one was 547 MB, and it reads about 100 languages where the old one read English. After the update, the first index run drops the old vectors and builds new ones. To keep the old model, set `VSEARCH_EMBED_MODEL=nomic-ai/nomic-embed-text-v1.5`. `VSEARCH_OLLAMA_URL` works as before.

### Fixed

- `vault` 0.4.0: the READMEs named a download of about 130 MB, and the default model was a 547 MB file. A search on an index without vectors also started that download; it now answers from keywords. `--mode vec` without vectors answered with nothing; it now falls back to keywords like the default mode.
