# Optional: vector search

Cairn's search works without this. Keyword search finds notes that share words with the question; vector search also finds notes that say the same thing in different words ("what should I eat?" finds a note called *Nutrition*). Once it's set up, `okf_search.py` blends the two automatically. Searches with quotes, `OR` or `NOT` lean on keywords; plain questions lean on vectors. Why and how well it works: [`specs/vector-search.md`](../specs/vector-search.md) and its results in [`specs/search.md`](../specs/search.md).

Everything runs on the hub computer. Nothing is sent anywhere, and there's no cost per search.

## What it needs

- Python 3.10 or newer (on an Intel Mac, 3.10–3.13: ONNX Runtime's last Intel-Mac builds are 1.23.x; Homebrew no longer has ready-built Python for Intel Macs, so use python.org's installer or an existing Homebrew Python) with three libraries: `numpy`, `onnxruntime` and `tokenizers` (about 60 MB installed).
- The `all-MiniLM-L6-v2` model in ONNX form (about 90 MB; Apache 2.0, from the sentence-transformers project).
- A few minutes for the first build. After that, a build takes seconds, because only changed notes are embedded again.

## Set it up

1. Install the libraries for the Python you'll use:

   ```bash
   .venv/bin/python -m pip install -r requirements-vectors.txt
   ```

2. Download the model once. Cairn never downloads anything itself. This is the archive ChromaDB publishes:

   ```bash
   curl -LO https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz
   ```

   Check it before unpacking. The SHA-256 must be `913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3`:

   ```bash
   shasum -a 256 onnx.tar.gz
   ```

3. Unpack it into Cairn's data folder as `models/all-MiniLM-L6-v2/`. The folder must hold `model.onnx` and `tokenizer.json` directly. On a Mac:

   ```bash
   mkdir -p "$HOME/Library/Application Support/okf/models" && tar -xzf onnx.tar.gz -C "$HOME/Library/Application Support/okf/models" && mv "$HOME/Library/Application Support/okf/models/onnx" "$HOME/Library/Application Support/okf/models/all-MiniLM-L6-v2"
   ```

   If you already have the model somewhere else, set `search.vector_model` in `okf.config.json` to that folder instead. Either way, Cairn checks the two files against these hashes and refuses to use files that differ:
   - `model.onnx`: `4f148ba8ae9c2c7fbee4af2b132db8d06c6a6545b47fc83bbb98c3d22b8393e6`
   - `tokenizer.json`: `da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0`

4. Build the vector store:

   ```bash
   .venv/bin/python cairn/okf_vectors.py
   ```

5. Keep it fresh. Add a cron line that runs after the indexer, with the Python that has the libraries. For example, 15 minutes after each 6-hourly index run:

   ```text
   15 */6 * * * /path/to/python3 /path/to/vault/AI/Scripts/okf_vectors.py >> /tmp/okf_vectors.log 2>&1
   ```

That's all. Search as before; the first line of the output says `(keyword + vector)`. Blended search shows the best 8 notes; when more match, the last line says how many. For a broad question, ask for more with `--limit 20`.

## Checking on it

- The health line at the top of `AI/System/log.md` shows `vectors 3h old`, plus `N notes behind` when notes changed since the last build. If the age keeps growing, the cron line isn't running.
- `okf_search.py "<query>" --json` reports `mode` and, when vectors weren't used, the `reason`.
- If vectors are more than 7 days behind the index, or the model or a library is missing, search uses keywords only and says why. Notes changed since the last build are always found by keywords; their old vectors are ignored.

## Turning it off

Set `"search": {"vectors": "off"}` in `okf.config.json`, or pass `--no-vectors` for one search. To remove it completely, delete `okf_vectors.db` from the data folder and remove the cron line.
