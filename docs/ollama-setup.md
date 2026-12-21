# Running the CV agent on a local Ollama model

The API talks to a local [Ollama](https://ollama.com) server by default (`LLM_PROVIDER=ollama`).
No API key or internet connection is needed once the model is downloaded.

## Which model

| Machine | Model | Why |
|---|---|---|
| Laptop, 8 GB RAM, no GPU | `qwen3.5:4b` (default) | About 4 GB download. Qwen 3.5 is trained on 201 languages, Arabic included, and follows a JSON schema reliably. |
| 16 GB RAM, or a GPU with 8 GB+ VRAM | `qwen3.5:9b` | Same family, noticeably better Arabic writing and judgement, roughly twice the size and time. |

DeepSeek R1 distills were considered and rejected: they always "think" first, writing hundreds to
thousands of `<think>` tokens before the answer. Across nine calls per analysis that multiplies the
run time on a laptop, eats the output budget, and the reasoning text breaks JSON parsing. Qwen 3.5
can think too, so the app sends `think: false` (`OLLAMA_REASONING=false`) and the model answers
with JSON straight away.

## Step by step

1. **Install Ollama** from https://ollama.com/download (Windows, macOS or Linux). Use the latest
   release: some 0.30.x versions ignored the JSON schema for Qwen 3.5 when thinking was off
   (ollama/ollama#14645, reported fixed in 0.31.2). Check with `ollama --version`.
2. **Download the model** (once):
   ```bash
   ollama pull qwen3.5:4b
   ```
3. **Try it**:
   ```bash
   ollama run qwen3.5:4b "لخّص في جملة واحدة: مهندس برمجيات بخبرة خمس سنوات في بايثون"
   ```
   Ollama now runs in the background on http://localhost:11434.
4. **Point the app at it** in `.env` (these are also the defaults):
   ```dotenv
   LLM_PROVIDER=ollama
   OLLAMA_BASE_URL=http://localhost:11434
   OLLAMA_MODEL=qwen3.5:4b
   OLLAMA_REASONING=false
   LLM_TIMEOUT_S=300
   ```
5. **Check the wiring**:
   ```bash
   uv run cv-agent doctor                                # "ollama ok (qwen3.5:4b)"
   LIVE_PROVIDER=ollama uv run pytest tests/live -s      # one real structured call
   ```
6. **Analyse a CV** without the API, then with it:
   ```bash
   uv run cv-agent analyze tests/fixtures/cv_en.txt --sections professional_summary
   uv run cv-agent analyze tests/fixtures/cv_ar.txt --language ar
   uv run cv-agent serve --reload                        # http://localhost:8000/docs
   ```

## Speed

A full analysis is eleven model calls: the profile, then ten sections. How long it takes depends
mostly on whether Ollama runs on a graphics card. While an analysis runs, open a terminal and type:

```bash
ollama ps
```

The `PROCESSOR` column says `100% GPU`, `100% CPU`, or a split such as `30%/70% CPU/GPU`.

**On CPU only (most laptops)**

- Keep `LLM_MAX_CONCURRENCY=1` (the default). A CPU does one call at a time; sending more only
  makes them wait inside Ollama, where their timeout keeps running.
- Keep `qwen3.5:4b`. `qwen3.5:9b` is roughly twice as slow on a CPU. `qwen3.5:2b` is faster but
  makes more mistakes, and its Arabic is weaker.
- Close other heavy programs, and keep the laptop plugged in: on battery Windows slows the CPU.
- To test one thing, tick only the sections you need.

**With a GPU**

If `ollama ps` shows `GPU`, you can try `qwen3.5:9b` for better answers, and run calls in
parallel: start Ollama with `OLLAMA_NUM_PARALLEL=4` and set `LLM_MAX_CONCURRENCY=4`.

**With a small GPU (4 GB, e.g. RTX 3050 Laptop)**

`qwen3.5:4b` includes an image reader (about 0.7 GB) that this app never uses. Without it the
model fits on a 4 GB card, which is much faster than half on the CPU:

```bash
cv-agent ollama-text-model                         # makes qwen3.5-4b-text, same weights
cv-agent ollama-check --model qwen3.5:4b --model qwen3.5-4b-text
```

Then set `OLLAMA_MODEL=qwen3.5-4b-text` in `.env`. Set the Windows variables
`OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0` for the Ollama app, and keep
`OLLAMA_NUM_CTX=8192` in `.env`. With 8192 the app sends up to about 9,000 characters of an
English CV (6,500 of an Arabic one) so the answer always fits; raise it to 12288 for very long
CVs if `ollama ps` still shows `100% GPU`.

**What the app does to keep it fast**

- Every call starts with the same text (the rules, the CV, the key facts), and only the last part
  changes per section, so Ollama can reuse what it has already read.
- Sections get a short list of key facts from the profile, not the whole profile again.
- The profile step only reads the key facts (roles, dates, education, skill names), and answers
  have fixed, small list sizes written as compact JSON. `LLM_MAX_TOKENS` (4096) stops a runaway
  reply.
- The CV is cut to fit `OLLAMA_NUM_CTX`, so a long CV never pushes the rules out of the window.
- `OLLAMA_KEEP_ALIVE` (default `30m`) keeps the model in memory between analyses, so only the
  first request pays the loading time.

## How the app keeps small models on the rails

- The JSON schema of each section goes to Ollama's `format` field, so generation is constrained
  to valid JSON, and is also written at the end of the prompt so the model knows what each field
  means.
- The rules tell the model to leave a field empty rather than guess, and to prefer a few
  well-supported items over many weak ones.
- If a reply still arrives wrapped in `<think>` text or markdown fences, the JSON is recovered
  before validation; otherwise one repair round asks the model to fix the listed errors.
- A failed section marks the analysis `partial` instead of failing the whole run.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `doctor`: model is not pulled | `ollama pull <OLLAMA_MODEL>`; the name must match `ollama list` |
| `llm_timeout` errors | set `LLM_MAX_CONCURRENCY=1`, raise `LLM_TIMEOUT_S`, or use the 4b model |
| `llm_invalid_output` on many sections | update Ollama; try `qwen3.5:9b` |
| Connection refused | start Ollama (`ollama serve`, or open the desktop app) |
| API in Docker, Ollama on the host | `OLLAMA_BASE_URL=http://host.docker.internal:11434` |
