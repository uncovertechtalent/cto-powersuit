"""Which embedding model the vault search uses, and how a first index is built without keeping anybody waiting.

vsearch.py imports this file. It uses the standard library only, so plugins/vault/tests/test_vsearch_embed.py runs
without the packages of the search script.

The default model is multilingual-e5-small from its authors (MIT), in the compressed ONNX file they publish: about
135 MB to download, about 100 languages, 384 dimensions. It is fetched at one fixed commit, so the file cannot change
under a user. It reads the first 512 tokens of a section (about 2,000 characters); keyword search covers the rest.
"""
from __future__ import annotations

DEFAULT_MODEL = "intfloat/multilingual-e5-small"
PINNED = {
    DEFAULT_MODEL: {
        "revision": "614241f622f53c4eeff9890bdc4f31cfecc418b3",
        "model_file": "onnx/model_qint8_avx512_vnni.onnx",  # the authors' int8 file; it runs on ARM too
        "files": ["config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json",
                  "onnx/model_qint8_avx512_vnni.onnx"],
        "dim": 384,
    },
}
NOMIC = "nomic-embed-text-v1.5"  # the default before vault 0.4.0, and the model behind VSEARCH_OLLAMA_URL
NOMIC_DIM = 768
BATCH = 32            # sections per batch
BATCH_CHARS = 64_000  # and at most this much text, counted as the longest section times the batch, so memory stays flat
MAX_CHARS = 8000      # of one section, the cap of vsearch.py's chunks


def space_of(model: str, ollama_url: str = "", ollama_model: str = "nomic-embed-text") -> str:
    """The vector space a model writes into. Vectors of one space can be compared; vectors of two cannot. nomic through
    Ollama, nomic in process, and its -Q file share one space. Another model behind Ollama has its own."""
    if ollama_url and ollama_model.split(":")[0] != "nomic-embed-text":
        return "ollama/" + ollama_model
    if ollama_url or model.startswith("nomic-ai/" + NOMIC):
        return NOMIC
    return model


def known_dim(model: str, ollama_url: str = "") -> int | None:
    """The vector length, or None for a model that only fastembed knows."""
    if space_of(model, ollama_url) == NOMIC:
        return NOMIC_DIM
    return PINNED[model]["dim"] if model in PINNED else None


def prefix(model: str, is_query: bool, ollama_url: str = "") -> str:
    """The words a model expects before a text. fastembed does not add them. A model not named here gets none."""
    if space_of(model, ollama_url) == NOMIC:
        return "search_query: " if is_query else "search_document: "
    if "/multilingual-e5" in model:
        return "query: " if is_query else "passage: "
    return ""


def text_of(title: str, body: str) -> str:
    return f"{title}\n\n{body}".strip()[:MAX_CHARS]


def order(rows: list[tuple]) -> list[tuple]:
    """(rowid, title, body, tags, ...) rows in the order to embed: the owner's notes before third-party reference, and short
    before long, so that search by meaning covers the owner's notes first and the first batches are quick."""
    return sorted(rows, key=lambda r: ("trust/third-party" in (r[3] or "").split(), len(text_of(r[1], r[2]))))


def batches(rows: list[tuple], size: int = BATCH, chars: int = BATCH_CHARS):
    """Split ordered rows into batches. A batch is padded to its longest text, so a long one makes the batch smaller."""
    batch: list[tuple] = []
    longest = 0
    for r in rows:
        n = max(longest, len(text_of(r[1], r[2])), 1)
        if batch and (len(batch) >= size or n * (len(batch) + 1) > chars):
            yield batch
            batch, n = [], max(len(text_of(r[1], r[2])), 1)
        batch.append(r)
        longest = n
    if batch:
        yield batch


def state_note(have: int, want: int) -> str | None:
    """What a search result says while search by meaning is incomplete, or None once it covers the vault. A few sections
    without a vector are normal after an edit or a failed section, so the note stops at 95%."""
    if not want or have >= want * 0.95:
        return None
    if not have:
        return "keyword search only: the index for search by meaning is not built yet"
    return f"search by meaning covers {have * 100 // want}% of the sections so far; the rest is being built"
