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

A full analysis is nine model calls (profile, then eight sections). The app sends two at a time to
Ollama by default (`LLM_MAX_CONCURRENCY=2`). On a GPU you can run more in parallel: start Ollama
with `OLLAMA_NUM_PARALLEL=4` (or 8) and set `LLM_MAX_CONCURRENCY` to the same number. On CPU only,
keep it at 1 or 2 and expect several minutes per full analysis; use `--sections` to run only what
you are testing. If calls time out, raise `LLM_TIMEOUT_S`.

`OLLAMA_KEEP_ALIVE` (default `30m`) keeps the model in memory between analyses, so only the first
request pays the loading time.

## How the app keeps small models on the rails

- The JSON schema of each section goes to Ollama's `format` field, so generation is constrained
  to valid JSON, and is also written into the system prompt so the model knows what each field means.
- If a reply still arrives wrapped in `<think>` text or markdown fences, the JSON is recovered
  before validation; otherwise one repair round asks the model to fix the listed errors.
- A failed section marks the analysis `partial` instead of failing the whole run.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `doctor`: model is not pulled | `ollama pull <OLLAMA_MODEL>`; the name must match `ollama list` |
| `llm_timeout` errors | raise `LLM_TIMEOUT_S`, lower `LLM_MAX_CONCURRENCY`, or use the 4b model |
| `llm_invalid_output` on many sections | update Ollama; try `qwen3.5:9b` |
| Connection refused | start Ollama (`ollama serve`, or open the desktop app) |
| API in Docker, Ollama on the host | `OLLAMA_BASE_URL=http://host.docker.internal:11434` |
