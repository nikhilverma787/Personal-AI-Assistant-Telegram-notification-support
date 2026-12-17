# Phase 3 — AI Provider Integration

## Summary

Phase 3 decouples all business and agent logic from AI vendor APIs using a single `AIProvider` protocol with normalised `ChatMessage`, `ToolDefinition`, `ToolCall`, `TokenUsage`, and `AIResponse` models.

## Key Components

- **Provider Protocol**: [ai_provider.py](../../backend/app/application/interfaces/ai_provider.py)
- **Model Allowlist & Capability Checks**: [base.py](../../backend/app/infrastructure/ai/base.py)
- **Gemini Adapter**: [gemini.py](../../backend/app/infrastructure/ai/gemini.py)
- **Groq Adapter**: [groq.py](../../backend/app/infrastructure/ai/groq.py)
- **Mock Provider**: [mock.py](../../backend/app/infrastructure/ai/mock.py)
- **Provider Factory & Startup Validation**: [factory.py](../../backend/app/infrastructure/ai/factory.py), [main.py](../../backend/app/main.py)

## Provider Switching

Switch providers exclusively via environment configuration without touching application code:

```dotenv
AI_PROVIDER=gemini
AI_MODEL=gemini-2.5-flash
GEMINI_API_KEY=...
```

or

```dotenv
AI_PROVIDER=groq
AI_MODEL=llama-3.3-70b-versatile
GROQ_API_KEY=...
```

Missing credentials fail immediately at startup and never silently fall back to another provider.
