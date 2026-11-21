# CV Intelligence API

A uv-managed FastAPI service with a LangGraph agent that turns a CV into eight analysis sections
(professional summary, career field suggestions, improvement tips, career trajectory, skill
half-life, interview questions, AI automation risk, cognitive style). LLM provider is switchable
between Anthropic and Ollama. PostgreSQL stores CVs, analyses and LangGraph checkpoints.

Full documentation is written in Phase 8 of `PLAN.md`.
