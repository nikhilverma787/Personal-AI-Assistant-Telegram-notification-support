# Personal AI Assistant — Complete Implementation Blueprint

**Document Type:** Software Architecture & Implementation Specification  
**Project:** Personal AI Assistant  
**Architecture:** Modular Monolith + Clean Architecture  
**Implementation Strategy:** Incremental, test-driven development  
**Initial Deployment Target:** Free-tier / low-cost infrastructure

---

# 1. Project Vision

Build a personal AI assistant that users can interact with through Telegram and a React web dashboard.

The assistant should understand natural-language requests, manage tasks and reminders, remember explicitly authorised user preferences, and execute approved operations through a controlled agentic workflow.

The application must support multiple AI providers without coupling business logic to any specific provider.

## 1.1 Core objectives

1. Build a reliable personal AI assistant.
2. Support Google Gemini and Groq through a common provider abstraction.
3. Use LangGraph for controlled agent orchestration.
4. Expose application capabilities through an authenticated MCP server.
5. Use PostgreSQL as the primary persistent database.
6. Provide a React + TypeScript + MobX dashboard.
7. Support Telegram conversations and reminder notifications.
8. Implement reliable scheduled reminder dispatch.
9. Provide comprehensive automated testing, including Playwright.
10. Deploy using free-tier infrastructure wherever practical.

## 1.2 Engineering standards

Treat this as a production-oriented software project.

Follow these principles:

- Clean Architecture.
- SOLID principles.
- Dependency inversion.
- Domain-driven design where useful.
- Modular monolith architecture.
- Repository pattern.
- Service-layer architecture.
- Dependency injection.
- Explicit transaction management.
- Strong typing and validation.
- Centralised error handling.
- Structured logging.
- Security-first implementation.
- Automated testing.
- Incremental delivery.

Avoid unnecessary abstractions and premature microservices.

---

# 2. Product Scope

## 2.1 MVP features

### Telegram assistant

- Receive natural-language messages.
- Understand user intent.
- Create tasks.
- Update tasks.
- Complete tasks.
- Search tasks.
- Create reminders.
- Cancel reminders.
- Deliver scheduled notifications.
- Maintain conversation history.

### Task management

- Create tasks.
- Update task information.
- Delete tasks.
- Complete tasks.
- Set priority.
- Set due dates.
- Search and filter tasks.
- View pending and completed tasks.

### Reminder management

- Create natural-language reminders.
- Schedule reminders.
- Update reminder schedules.
- Cancel reminders.
- Deliver Telegram notifications.
- Track notification delivery.
- Retry temporary failures safely.

### AI assistant

- Understand natural-language requests.
- Classify user intent.
- Plan actions.
- Select available tools.
- Execute approved operations.
- Validate tool results.
- Ask clarification questions.
- Maintain conversation context.

### Web dashboard

- Authentication.
- Dashboard overview.
- Task management.
- Reminder management.
- Assistant chat.
- Conversation history.
- Agent execution history.
- Tool execution information.
- User settings.

### MCP server

Expose approved application capabilities through MCP.

Initial tools:

- create_task
- update_task
- complete_task
- delete_task
- list_tasks
- create_reminder
- cancel_reminder
- list_reminders
- search_memory
- save_memory

### Post-MVP features

- PDF and document summarisation.
- Voice input.
- Calendar integration.
- Advanced memory retrieval.
- Semantic search.
- Advanced autonomous workflows.

Do not allow post-MVP features to delay a reliable MVP.

---

# 3. Technology Stack

| Layer | Technology | Responsibility |
|---|---|---|
| Backend | Python | Main backend language |
| API | FastAPI | REST APIs and webhooks |
| Frontend | React | Web dashboard |
| Language | TypeScript | Frontend type safety |
| State management | MobX | Frontend state |
| UI | Tailwind CSS | Styling |
| Database | PostgreSQL | Persistent storage |
| ORM | SQLAlchemy 2.x | Database access |
| Migrations | Alembic | Schema management |
| Validation | Pydantic v2 | Data validation |
| Agent framework | LangGraph | Agent orchestration |
| AI provider | Gemini | AI inference |
| AI provider | Groq | AI inference |
| MCP | Official Python MCP SDK | Tool protocol |
| Bot | Telegram Bot API | Chat and notifications |
| Backend testing | pytest | Automated backend tests |
| Browser testing | Playwright | E2E testing |
| Frontend testing | Vitest | Component and unit tests |
| Backend linting | Ruff | Code quality |
| Type checking | mypy | Static type checking |
| Frontend linting | ESLint | Code quality |
| CI/CD | GitHub Actions | Automation |
| Frontend hosting | Cloudflare Pages | Static hosting |
| Backend hosting | Render | FastAPI deployment |
| PostgreSQL hosting | Supabase | Managed PostgreSQL |
| Scheduler | Cloudflare Workers Cron | Reminder triggering |

Pin dependency versions and verify compatibility before implementation.

---

# 4. High-Level Architecture

```text
                       TELEGRAM
                           |
                           v
                    FASTAPI BACKEND
                           |
                           v
                     APPLICATION LAYER
                           |
              +------------+-------------+
              |            |             |
              v            v             v
           LANGGRAPH    TASK SERVICE   REMINDER SERVICE
              |
              v
         AI PROVIDER
          /       \
         /         \
      GEMINI       GROQ

              APPLICATION SERVICES
                       |
                       v
                  POSTGRESQL
                       ^
                       |
                REPOSITORIES

REACT DASHBOARD
       |
       v
FASTAPI REST API
       |
       v
APPLICATION SERVICES

EXTERNAL MCP CLIENT
       |
       v
AUTHENTICATED MCP SERVER
       |
       v
APPLICATION SERVICES

CLOUDFLARE CRON
       |
       v
PROTECTED REMINDER DISPATCH API
       |
       v
POSTGRESQL ATOMIC CLAIM
       |
       v
TELEGRAM NOTIFICATION
```

## 4.1 Architecture rules

- Backend owns business logic.
- Frontend owns presentation and client-side state.
- PostgreSQL owns persistent application data.
- LangGraph owns agent workflow orchestration.
- AI provider adapters own vendor-specific communication.
- MCP exposes application capabilities.
- Telegram is an external communication adapter.
- Reminder dispatch must not depend on the FastAPI process remaining continuously alive.

---

# 5. Clean Architecture

Use four primary architectural layers.

## 5.1 Domain layer

Contains:

- Entities.
- Value objects.
- Domain exceptions.
- Business rules.
- Domain services.

The domain layer must not depend on:

- FastAPI.
- SQLAlchemy.
- Telegram SDK.
- Gemini SDK.
- Groq SDK.
- LangGraph.

## 5.2 Application layer

Contains:

- Use cases.
- Application services.
- Repository interfaces.
- Provider interfaces.
- Integration interfaces.
- Transaction boundaries.

Examples:

- CreateTaskService.
- UpdateTaskService.
- CreateReminderService.
- CompleteTaskService.
- DispatchRemindersService.

## 5.3 Infrastructure layer

Contains:

- SQLAlchemy implementations.
- PostgreSQL repositories.
- Gemini adapter.
- Groq adapter.
- Telegram integration.
- MCP transport.
- External service clients.

## 5.4 Presentation layer

Contains:

- FastAPI routes.
- Telegram webhook handlers.
- MCP tool handlers.
- Request/response schemas.

All presentation adapters must delegate business operations to application services.

---

# 6. Project Structure

Use a modular monolith.

```text
personal-ai-assistant/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   │
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── logging.py
│   │   │   ├── exceptions.py
│   │   │   ├── security.py
│   │   │   └── dependencies.py
│   │   │
│   │   ├── api/
│   │   │   └── v1/
│   │   │       ├── auth.py
│   │   │       ├── tasks.py
│   │   │       ├── reminders.py
│   │   │       ├── chat.py
│   │   │       ├── dashboard.py
│   │   │       └── agent_runs.py
│   │   │
│   │   ├── domain/
│   │   │   ├── users/
│   │   │   ├── tasks/
│   │   │   ├── reminders/
│   │   │   ├── memory/
│   │   │   └── conversations/
│   │   │
│   │   ├── application/
│   │   │   ├── interfaces/
│   │   │   ├── services/
│   │   │   └── dto/
│   │   │
│   │   ├── infrastructure/
│   │   │   ├── database/
│   │   │   ├── repositories/
│   │   │   ├── ai/
│   │   │   │   ├── base.py
│   │   │   │   ├── gemini.py
│   │   │   │   ├── groq.py
│   │   │   │   ├── mock.py
│   │   │   │   └── factory.py
│   │   │   ├── telegram/
│   │   │   └── storage/
│   │   │
│   │   ├── agents/
│   │   │   ├── graph.py
│   │   │   ├── state.py
│   │   │   ├── nodes/
│   │   │   └── prompts/
│   │   │
│   │   ├── mcp/
│   │   │   ├── server.py
│   │   │   └── tools/
│   │   │
│   │   └── workers/
│   │       └── reminder_dispatch.py
│   │
│   ├── migrations/
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   ├── contract/
│   │   └── e2e/
│   │
│   ├── pyproject.toml
│   └── Dockerfile
│
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── features/
│   │   │   ├── auth/
│   │   │   ├── dashboard/
│   │   │   ├── tasks/
│   │   │   ├── reminders/
│   │   │   ├── assistant/
│   │   │   └── settings/
│   │   │
│   │   ├── stores/
│   │   ├── services/
│   │   ├── hooks/
│   │   ├── routes/
│   │   └── types/
│   │
│   ├── tests/
│   │   ├── unit/
│   │   └── e2e/
│   │
│   └── package.json
│
├── deployment/
│   ├── docker-compose.yml
│   ├── render.yaml
│   ├── cloudflare/
│   │   └── reminder-cron/
│   └── github-actions/
│
├── docs/
│   ├── architecture.md
│   ├── database.md
│   ├── api-contracts.md
│   ├── agent-workflows.md
│   ├── mcp-tools.md
│   ├── testing.md
│   └── deployment.md
│
├── .env.example
├── .gitignore
└── README.md
```

---

# 7. PostgreSQL Database Architecture

PostgreSQL must be the primary system of record.

Use:

- PostgreSQL.
- SQLAlchemy 2.x.
- Alembic.
- Async database access where appropriate.
- Pydantic for validation.

## 7.1 Initial database tables

### users

| Column | Type |
|---|---|
| id | UUID |
| telegram_id | BIGINT, nullable |
| timezone | VARCHAR |
| created_at | TIMESTAMPTZ |
| updated_at | TIMESTAMPTZ |

### tasks

| Column | Type |
|---|---|
| id | UUID |
| user_id | UUID |
| title | VARCHAR |
| description | TEXT |
| status | VARCHAR |
| priority | VARCHAR |
| due_at | TIMESTAMPTZ |
| created_at | TIMESTAMPTZ |
| updated_at | TIMESTAMPTZ |

### reminders

| Column | Type |
|---|---|
| id | UUID |
| user_id | UUID |
| task_id | UUID, nullable |
| scheduled_at | TIMESTAMPTZ |
| status | VARCHAR |
| claimed_at | TIMESTAMPTZ, nullable |
| delivered_at | TIMESTAMPTZ, nullable |
| created_at | TIMESTAMPTZ |

### reminder_deliveries

| Column | Type |
|---|---|
| id | UUID |
| reminder_id | UUID |
| idempotency_key | VARCHAR, UNIQUE |
| status | VARCHAR |
| attempt_count | INTEGER |
| last_error_code | VARCHAR, nullable |
| created_at | TIMESTAMPTZ |

### conversations

| Column | Type |
|---|---|
| id | UUID |
| user_id | UUID |
| channel | VARCHAR |
| created_at | TIMESTAMPTZ |

### messages

| Column | Type |
|---|---|
| id | UUID |
| conversation_id | UUID |
| role | VARCHAR |
| content | TEXT |
| created_at | TIMESTAMPTZ |

### memories

| Column | Type |
|---|---|
| id | UUID |
| user_id | UUID |
| category | VARCHAR |
| content | TEXT |
| consent_metadata | JSONB |
| created_at | TIMESTAMPTZ |
| updated_at | TIMESTAMPTZ |

### agent_runs

| Column | Type |
|---|---|
| id | UUID |
| user_id | UUID |
| conversation_id | UUID |
| provider | VARCHAR |
| model | VARCHAR |
| status | VARCHAR |
| started_at | TIMESTAMPTZ |
| finished_at | TIMESTAMPTZ |

### tool_executions

| Column | Type |
|---|---|
| id | UUID |
| agent_run_id | UUID |
| tool_name | VARCHAR |
| status | VARCHAR |
| duration_ms | INTEGER |
| error_code | VARCHAR, nullable |

### documents (post-MVP)

| Column | Type |
|---|---|
| id | UUID |
| user_id | UUID |
| filename | VARCHAR |
| storage_key | VARCHAR |
| status | VARCHAR |
| created_at | TIMESTAMPTZ |

## 7.2 Database requirements

- UUID primary keys.
- Foreign key constraints.
- Appropriate indexes.
- User-level data isolation.
- Database transactions.
- UTC timestamps.
- Alembic migrations.
- Unique idempotency constraints.
- Explicit deletion policies.
- Connection pooling and lifecycle management.

Every user-owned query must be scoped by the authenticated user's identity.

Never rely on a user ID supplied by an LLM as proof of ownership.

Use PostgreSQL full-text search initially. Introduce pgvector only when semantic retrieval becomes necessary.

## 7.3 Local PostgreSQL

Provide Docker Compose for local development.

Requirements:

- Local PostgreSQL container.
- Persistent development volume.
- Health check.
- Backend database connection.
- Documented migration commands.
- Separate test database.

Integration tests must run against PostgreSQL, not exclusively SQLite.

---

# 8. AI Provider Architecture

Support Gemini and Groq using one provider abstraction.

Business logic must never depend directly on a provider SDK.

## 8.1 Provider interface

```python
from typing import Protocol, Sequence

class AIProvider(Protocol):

    async def generate(
        self,
        messages: Sequence["ChatMessage"],
        tools: Sequence["ToolDefinition"] = (),
        model: str | None = None,
    ) -> "AIResponse":
        ...
```

Define provider-independent models for:

- Chat messages.
- Tool definitions.
- Tool calls.
- Model responses.
- Usage information.
- Finish reasons.
- Provider errors.

## 8.2 Provider implementations

```text
AIProvider
    |
    |-- GeminiProvider
    |
    |-- GroqProvider
    |
    |-- MockAIProvider
```

Each adapter must normalise:

- Text responses.
- Tool calls.
- Tool arguments.
- Token usage where available.
- Provider errors.
- Rate limits.
- Timeouts.
- Retry metadata.

Do not assume all models support identical tool-calling capabilities.

Maintain an explicit tested model allowlist and capability checks.

## 8.3 Provider configuration

```dotenv
AI_PROVIDER=gemini
AI_MODEL=your_supported_model

GEMINI_API_KEY=
GROQ_API_KEY=
```

Provider switching must require only:

```dotenv
AI_PROVIDER=gemini
```

or:

```dotenv
AI_PROVIDER=groq
```

Credentials remain separate.

## 8.4 Configuration validation

At application startup:

1. Load application configuration.
2. Validate selected provider.
3. Validate required API credentials.
4. Validate model configuration.
5. Initialise selected provider.
6. Inject provider into the agent.

If the selected key is missing, fail clearly.

Never silently fall back to another provider.

---

# 9. Agentic Architecture with LangGraph

Use an explicit, controlled workflow.

Avoid one unrestricted agent that can access every operation.

## 9.1 Workflow

```text
USER REQUEST
     |
     v
LOAD CONTEXT
     |
     v
CLASSIFY INTENT
     |
     v
PLAN ACTION
     |
     v
CHECK PERMISSIONS
     |
     v
REQUIRES CONFIRMATION?
     |
     +---- YES ----> REQUEST CONFIRMATION
     |                       |
     |                       v
     |                 USER APPROVAL?
     |                       |
     |                 +-----+-----+
     |                 |           |
     |                YES          NO
     |                 |           |
     |                 v           v
     +------------> EXECUTE      SAFE RESPONSE
                    TOOLS
                      |
                      v
                VALIDATE RESULT
                      |
                      v
               COMPOSE RESPONSE
                      |
                      v
                SAVE EXECUTION
                      |
                      v
                     END
```

## 9.2 Workflow nodes

### load_context

Load:

- Authenticated user.
- Conversation history.
- Relevant preferences.
- Relevant authorised memories.

### classify_intent

Identify whether the request is:

- Task-related.
- Reminder-related.
- Memory-related.
- General conversation.
- Document-related.
- A clarification request.

### plan_action

Create a bounded plan using available tools.

### check_permissions

Verify that every proposed operation is permitted for the authenticated user.

### request_confirmation

Pause before destructive or sensitive operations.

### execute_tools

Execute validated tools through application services.

### validate_result

Verify the actual operation result.

Never claim an operation succeeded merely because the model generated a success message.

### compose_response

Generate the final user-facing response based on verified results.

### save_execution

Record agent execution metadata and tool statuses.

## 9.3 Agent reliability

Implement:

- Maximum graph steps.
- Maximum tool calls.
- Tool execution timeouts.
- Provider timeouts.
- Bounded retries.
- Structured agent state.
- Pydantic tool validation.
- Permission checks.
- Confirmation gates.
- Execution audit history.

Never allow arbitrary SQL, shell commands, unrestricted filesystem access, or unrestricted code execution.

For simple read requests, use direct execution paths instead of unnecessary planning loops.

---

# 10. MCP Server Architecture

Implement the MCP server using the official Python MCP SDK / FastMCP.

Use Streamable HTTP for remote MCP clients where supported by the selected SDK version.

## 10.1 Initial MCP tools

| Tool | Description |
|---|---|
| create_task | Create a task |
| update_task | Update task details |
| complete_task | Complete a task |
| delete_task | Delete a task |
| list_tasks | Retrieve tasks |
| create_reminder | Schedule a reminder |
| cancel_reminder | Cancel a reminder |
| list_reminders | Retrieve reminders |
| search_memory | Retrieve authorised memories |
| save_memory | Save user-authorised memories |

## 10.2 Shared application services

```text
                 LANGGRAPH AGENT
                       |
                       |
                       v
                APPLICATION SERVICES
                       ^
                       |
                       |
                  MCP SERVER
                       |
                       |
                       v
                  POSTGRESQL
```

Both the internal agent and external MCP clients must use the same application services.

Do not duplicate business logic in MCP handlers.

## 10.3 MCP security

- Authenticate remote MCP clients.
- Propagate verified user identity.
- Enforce per-user authorisation.
- Validate every tool input.
- Apply rate limits.
- Log tool execution safely.
- Return stable structured outputs.
- Translate exceptions into safe MCP errors.
- Never trust model-supplied user IDs.

Test MCP discovery and invocation through a real MCP client.

---

# 11. Reminder Worker Architecture

## 11.1 Do we need a worker?

Yes, we need an independent scheduling trigger for reliable reminder processing.

However, we do not need Celery or Redis for the initial MVP.

The FastAPI application may sleep on free hosting. An in-process scheduler cannot guarantee that a reminder will be processed while the application is sleeping.

## 11.2 Recommended architecture

```text
FASTAPI
   |
   v
POSTGRESQL
   |
   v
CLOUDFLARE CRON TRIGGER
   |
   v
PROTECTED DISPATCH ENDPOINT
   |
   v
CLAIM DUE REMINDERS
   |
   v
SEND TELEGRAM MESSAGE
   |
   v
SAVE DELIVERY STATUS
```

### Responsibilities

**FastAPI**

- Creates reminders.
- Updates reminders.
- Cancels reminders.
- Exposes protected dispatch endpoint.
- Processes claimed reminders.

**PostgreSQL**

- Stores reminder schedules.
- Stores processing states.
- Tracks delivery attempts.
- Prevents duplicate claims.

**Cloudflare Worker**

- Runs periodically.
- Calls the protected backend endpoint.
- Does not own business logic.
- Does not store authoritative reminder state.

## 11.3 Reminder state machine

```text
SCHEDULED
    |
    v
PROCESSING
    |
    +------> DELIVERED
    |
    +------> RETRYABLE_FAILURE
    |
    +------> PERMANENT_FAILURE
```

## 11.4 Atomic reminder claiming

Use PostgreSQL transactions and row locking.

For example:

```sql
SELECT id
FROM reminders
WHERE status = 'scheduled'
  AND scheduled_at <= NOW()
ORDER BY scheduled_at
FOR UPDATE SKIP LOCKED
LIMIT 50;
```

The selected records must be marked as processing within the same transaction before committing.

Additional requirements:

- Use a processing lease or recovery mechanism.
- Claim only a bounded batch.
- Do not hold database locks while calling Telegram.
- Use a unique idempotency key for each delivery.
- Persist the result after sending.
- Delivery is at-least-once: Telegram and PostgreSQL cannot participate in one atomic
  transaction, so a crash after Telegram accepts a message but before persistence can cause
  a retry and duplicate notification. Database idempotency protects delivery records, not
  the external Telegram side effect.
- Retry transient errors with bounded backoff.
- Mark permanent errors appropriately.
- Recover reminders left in processing after a worker crash.
- Make duplicate cron invocations safe.

## 11.5 Important delivery limitation

A sleeping backend may need to wake before dispatch begins.

Consequently, notification delivery may be delayed.

Cron-based scheduling is not a real-time guarantee.

If strict delivery timing becomes necessary, migrate to always-on worker infrastructure or a dedicated managed queue.

Do not introduce Celery and Redis until the reliability and workload requirements justify them.

---

# 12. Telegram Integration

Implement a dedicated Telegram adapter.

Responsibilities:

- Receive webhook updates.
- Validate webhook secret.
- Identify linked user.
- Deduplicate incoming update IDs.
- Pass messages into the application/agent layer.
- Send assistant responses.
- Send reminders.
- Handle Telegram API errors.

Requirements:

- Use webhooks in hosted environments.
- Store bot credentials only in backend secrets.
- Implement request timeouts.
- Handle rate limits.
- Retry transient failures.
- Persist permanent failures.
- Deduplicate incoming updates and make side effects retry-safe where possible. Telegram
  message sends remain at-least-once across ambiguous network or process failures.

Telegram messages and dashboard messages should use the same application and agent services.

---

# 13. Backend API Design

Keep API routes thin.

Suggested endpoints:

```text
/api/v1/auth/*
/api/v1/tasks
/api/v1/reminders
/api/v1/chat
/api/v1/dashboard
/api/v1/agent-runs

/health/live
/health/ready

/internal/reminders/dispatch

/mcp
```

The exact API contracts must be documented before frontend implementation.

## 13.1 Error hierarchy

```text
ApplicationError
    |
    +-- ValidationError
    |
    +-- ResourceNotFoundError
    |
    +-- PermissionDeniedError
    |
    +-- ConflictError
    |
    +-- ProviderError
    |       |
    |       +-- ProviderTimeoutError
    |       |
    |       +-- ProviderRateLimitError
    |
    +-- DatabaseError
    |
    +-- IntegrationError
            |
            +-- TelegramDeliveryError
```

## 13.2 Error-handling requirements

| Scenario | Expected behaviour |
|---|---|
| AI timeout | Bounded retry and safe error |
| Provider rate limit | Respect retry hints |
| Missing API key | Clear configuration failure |
| Invalid tool arguments | Reject before execution |
| Database error | Rollback and log correlation ID |
| Telegram timeout | Bounded retry |
| Duplicate update | Ignore safely |
| Duplicate reminder | Use database idempotency and bounded retries; Telegram delivery remains at-least-once |
| MCP authentication failure | Return unauthorised |
| Cross-user resource access | Safe not-found/denial |
| Unexpected exception | Log internally, return generic error |

## 13.3 Observability

Implement:

- Structured JSON logs.
- Request IDs.
- Agent-run IDs.
- Tool execution IDs.
- Error codes.
- Execution duration.
- Provider latency.
- Reminder delivery status.
- Health endpoints.

Never log:

- API keys.
- Telegram tokens.
- MCP authentication tokens.
- Passwords.
- Unnecessary sensitive user content.

---

# 14. Frontend Architecture — React + MobX

Use feature-oriented architecture.

## 14.1 Suggested MobX stores

```text
RootStore
    |
    +-- AuthStore
    |
    +-- DashboardStore
    |
    +-- TaskStore
    |
    +-- ReminderStore
    |
    +-- ChatStore
    |
    +-- AgentActivityStore
    |
    +-- SettingsStore
```

## 14.2 MobX rules

- Use focused stores.
- Use actions for mutations.
- Use computed values for derived state.
- Keep network communication in typed API services.
- Avoid direct fetch calls inside React components.
- Handle loading and error states.
- Prevent stale requests from overwriting current state.
- Keep transient UI state separate from server state.

## 14.3 Required frontend screens

1. Login/account linking.
2. Dashboard.
3. Task management.
4. Reminder management.
5. Assistant chat.
6. Conversation history.
7. Agent activity.
8. Settings.

## 14.4 UI requirements

- Responsive layouts.
- Accessible forms.
- Consistent design system.
- Reusable components.
- Loading states.
- Empty states.
- Error states.
- Success feedback.
- Confirmation dialogs.
- Timezone-aware date display.

---

# 15. Environment Configuration

Create `.env.example`.

```dotenv
# Application
APP_ENV=development
APP_NAME=personal-ai-assistant
SECRET_KEY=replace_me
LOG_LEVEL=INFO

# AI
AI_PROVIDER=gemini
AI_MODEL=your_supported_model

GEMINI_API_KEY=
GROQ_API_KEY=

# PostgreSQL
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/personal_ai

# Telegram
TELEGRAM_BOT_TOKEN=
TELEGRAM_WEBHOOK_SECRET=

# Frontend
FRONTEND_URL=http://localhost:5173
CORS_ORIGINS=http://localhost:5173

# MCP
MCP_ENABLED=true
MCP_AUTH_TOKEN=

# Reminder worker
REMINDER_WORKER_SECRET=
REMINDER_BATCH_SIZE=50

# Optional document storage
STORAGE_PROVIDER=
SUPABASE_URL=
SUPABASE_SERVICE_ROLE_KEY=
```

Requirements:

- Centralised Pydantic settings.
- Environment-specific configuration.
- Secret redaction.
- Startup validation.
- No secrets in Git.
- No secrets in frontend environment variables.

---

# 16. Testing Strategy

Testing must happen throughout development.

Do not postpone all testing until the end.

## 16.1 Backend unit tests

Use pytest.

Test:

- Task creation.
- Task updates.
- Task completion.
- Invalid task validation.
- Reminder creation.
- Reminder cancellation.
- Timezone conversion.
- User-level isolation.
- Transaction rollback.
- Duplicate dispatch prevention.
- Memory isolation.

## 16.2 PostgreSQL integration tests

Use a real PostgreSQL test database.

Test:

- Alembic migrations.
- Database constraints.
- Foreign keys.
- Repository methods.
- Transactions.
- Concurrent reminder claims.
- Idempotency constraints.
- User isolation.
- UTC timestamp persistence.

## 16.3 AI provider tests

Use MockAIProvider.

Test:

- Gemini initialisation.
- Groq initialisation.
- Missing selected provider key.
- Unsupported model.
- Timeout.
- Rate limiting.
- Invalid tool arguments.
- Normalised provider responses.
- Provider switching.

Run real-provider smoke tests separately.

## 16.4 Agent tests

Test:

- List tasks selects list_tasks.
- Create task selects create_task.
- Ambiguous requests ask for clarification.
- Destructive actions require confirmation.
- Denied confirmation prevents execution.
- Invalid tool calls are rejected.
- Tool results are validated.
- Maximum graph steps are respected.
- Provider failures produce safe responses.

## 16.5 MCP contract tests

Test:

- Tool registration.
- Tool discovery.
- Input schemas.
- Required arguments.
- Invalid arguments.
- Authentication.
- User identity propagation.
- Cross-user access prevention.
- Service delegation.
- Error translation.
- Stable output schemas.

## 16.6 Frontend tests

Test:

- MobX store behaviour.
- Loading states.
- Error states.
- Task filtering.
- Task creation.
- Reminder forms.
- API failures.
- Duplicate submission prevention.
- Timezone display.

---

# 17. Playwright End-to-End Testing

Use Playwright with TypeScript.

Avoid arbitrary sleeps and brittle CSS selectors.

Prefer:

- `getByRole`
- `getByLabel`
- `getByText`
- Stable `data-testid` attributes when necessary.

## 17.1 Authentication

- User can sign in.
- Invalid credentials show an error.
- Protected routes require authentication.
- Expired sessions redirect correctly.

## 17.2 Dashboard

- Dashboard displays task counts.
- Dashboard displays reminder counts.
- Loading state works.
- Empty state works.
- API errors are recoverable.

## 17.3 Task management

- Create a task.
- Edit a task.
- Change priority.
- Complete a task.
- Search tasks.
- Filter tasks.
- Delete a task after confirmation.
- Cancel deletion.

## 17.4 Reminders

- Create reminder.
- Validate required date/time.
- Edit scheduled time.
- Cancel reminder.
- Display timezone correctly.
- Handle API failures.

## 17.5 Assistant chat

- Send a message.
- Receive an agent response.
- Display tool activity.
- Display provider errors.
- Prevent duplicate submissions.
- Show clarification questions.
- Preserve history after refresh.
- Never show success for a failed operation.

## 17.6 Security

- Prevent access to another user's task.
- Handle expired authentication.
- Do not expose backend stack traces.
- Prevent duplicate destructive operations.
- Preserve data after refresh.

## 17.7 Example Playwright test

```typescript
import { test, expect } from "@playwright/test";

test("user can create and complete a task", async ({ page }) => {

  await page.goto("/login");

  await page.getByLabel(/email/i)
    .fill("test@example.test");

  await page.getByLabel(/password/i)
    .fill("test-password");

  await page.getByRole("button", {
    name: /sign in/i
  }).click();

  await page.goto("/tasks");

  await page.getByRole("button", {
    name: /create task/i
  }).click();

  await page.getByLabel(/title/i)
    .fill("Prepare project documentation");

  await page.getByRole("button", {
    name: /save task/i
  }).click();

  const task = page.getByText(
    "Prepare project documentation"
  );

  await expect(task).toBeVisible();

  await page.getByRole("button", {
    name: /complete task/i
  }).click();

  await expect(
    page.getByText(/completed/i)
  ).toBeVisible();

});
```

Adapt authentication and selectors to the actual implementation. Use isolated seeded test data.

---

# 18. CI/CD Pipeline

Use GitHub Actions.

Every pull request should execute:

1. Backend formatting.
2. Ruff linting.
3. mypy.
4. Backend unit tests.
5. PostgreSQL integration tests.
6. Alembic migration validation.
7. MCP contract tests.
8. Frontend linting.
9. TypeScript checks.
10. Frontend unit tests.
11. Playwright E2E tests.
12. Frontend production build.
13. Backend Docker build.
14. Dependency/security checks.

Deployment must happen only after required checks pass.

Real Gemini/Groq API tests should be separate from normal CI to avoid unnecessary API costs and unstable tests.

---

# 19. Free-First Deployment Architecture

The initial target is a personal MVP with minimal operating cost.

Do not promise permanently free hosting or guaranteed always-on availability.

## 19.1 Recommended infrastructure

| Component | Service |
|---|---|
| Frontend | Cloudflare Pages |
| Backend | Render |
| PostgreSQL | Supabase |
| Reminder scheduler | Cloudflare Workers Cron |
| Git repository | GitHub |
| CI/CD | GitHub Actions |
| AI | Gemini or Groq free allowance, subject to current terms |

## 19.2 Hosting responsibilities

### Cloudflare Pages

Host the React application.

### Render

Host:

- FastAPI.
- Telegram webhook.
- REST API.
- MCP endpoint.

The free service may sleep and have cold starts.

### Supabase

Host PostgreSQL.

Use it as the persistent source of truth.

Check inactivity, storage, connection, and backup limitations.

### Cloudflare Workers

Run scheduled reminder triggers.

The Worker should make a protected request to the backend.

Do not move the entire Python agent into a Cloudflare Worker.

### GitHub Actions

Run CI and deployment workflows.

## 19.3 Deployment sequence

1. Create PostgreSQL project.
2. Configure production database connection.
3. Run Alembic migrations.
4. Deploy FastAPI backend.
5. Configure backend environment variables.
6. Configure health checks.
7. Deploy React frontend.
8. Configure CORS and frontend API URL.
9. Configure Telegram webhook.
10. Deploy Cloudflare Cron Worker.
11. Configure worker secret.
12. Verify reminder delivery.
13. Verify MCP discovery and authentication.
14. Run production Playwright smoke tests.
15. Document recovery and backup procedures.

## 19.4 Free-tier limitations

Free infrastructure may introduce:

- Application sleeping.
- Cold starts.
- Database inactivity pauses.
- Limited storage.
- Request quotas.
- Rate limits.
- Delayed notifications.
- Limited execution time.

Verify current service terms and quotas before deployment.

For a personal MVP, these limitations may be acceptable.

For dependable always-on notifications, use appropriate paid infrastructure.

---

# 20. Implementation Roadmap

Implement the application in eight controlled phases.

Each phase must be independently testable.

## Phase 1 — Project Foundation

Tasks:

- Create Git repository.
- Create backend structure.
- Create frontend structure.
- Configure FastAPI.
- Configure React and TypeScript.
- Configure MobX.
- Configure PostgreSQL Docker Compose.
- Configure Pydantic settings.
- Configure Ruff.
- Configure mypy.
- Configure ESLint.
- Configure Prettier.
- Add central exception handling.
- Add structured logging.
- Add health endpoints.
- Add initial GitHub Actions workflow.

Deliverable:

A running application skeleton with PostgreSQL and CI.

## Phase 2 — PostgreSQL and Domain Layer

Tasks:

- Design database schema.
- Implement SQLAlchemy models.
- Configure Alembic.
- Implement repositories.
- Implement application services.
- Implement user identity and authorisation.
- Implement task APIs.
- Implement reminder APIs.
- Add PostgreSQL integration tests.
- Add user-isolation tests.

Deliverable:

A fully tested task and reminder backend.

## Phase 3 — AI Provider Integration

Tasks:

- Create AIProvider interface.
- Implement Gemini adapter.
- Implement Groq adapter.
- Implement MockAIProvider.
- Implement provider factory.
- Implement configuration validation.
- Implement timeout handling.
- Implement rate-limit handling.
- Normalise responses and tool calls.
- Add provider tests.

Deliverable:

Gemini/Groq switching through environment configuration.

## Phase 4 — LangGraph Agent and MCP

Tasks:

- Define agent state.
- Implement graph.
- Implement context-loading node.
- Implement intent classification.
- Implement planning.
- Implement permission checks.
- Implement confirmation workflow.
- Implement tool execution.
- Implement result validation.
- Implement execution logging.
- Build MCP server.
- Register MCP tools.
- Add MCP authentication.
- Add MCP contract tests.
- Add agent tests.

Deliverable:

A working, controlled AI agent with MCP support.

## Phase 5 — Telegram Integration

Tasks:

- Create Telegram bot.
- Configure webhook.
- Validate webhook secret.
- Implement account linking.
- Implement incoming update idempotency.
- Connect Telegram to agent.
- Implement Telegram responses.
- Handle Telegram failures.
- Add integration tests.

Deliverable:

Assistant available through Telegram.

## Phase 6 — Reminder Dispatch Worker

Tasks:

- Implement atomic reminder claiming.
- Implement delivery idempotency.
- Implement dispatch service.
- Implement protected dispatch endpoint.
- Implement Cloudflare Cron Worker.
- Implement retries.
- Implement expired-claim recovery.
- Test concurrent dispatch.
- Test duplicate triggers.
- Document timing limitations.

Deliverable:

Reliable reminder processing that does not depend on an in-process scheduler.

## Phase 7 — React Dashboard

Tasks:

- Implement authentication UI.
- Implement dashboard.
- Implement task screens.
- Implement reminder screens.
- Implement assistant chat.
- Implement conversation history.
- Implement agent activity.
- Implement settings.
- Add MobX stores.
- Add typed API services.
- Add frontend tests.
- Add Playwright E2E tests.

Deliverable:

Complete web dashboard.

## Phase 8 — Hardening and Deployment

Tasks:

- Complete all tests.
- Verify Gemini.
- Verify Groq.
- Test user isolation.
- Test reminder delivery.
- Review security.
- Review logging.
- Review performance.
- Configure production secrets.
- Deploy PostgreSQL.
- Deploy backend.
- Deploy frontend.
- Deploy reminder trigger.
- Configure Telegram.
- Configure MCP.
- Run smoke tests.
- Document backup and recovery.

Deliverable:

Deployed MVP.

---

# 21. Coding Agent Master Instructions

The following instructions are mandatory for any coding agent implementing this project.

## 21.1 Role

Act as a Principal Software Architect and Senior Full-Stack Engineer with extensive production experience in:

- Python.
- FastAPI.
- React.
- TypeScript.
- MobX.
- PostgreSQL.
- SQLAlchemy.
- LangGraph.
- MCP.
- Distributed systems.
- Security.
- Automated testing.
- Cloud deployment.

Think carefully about architecture before writing code.

## 21.2 Architecture requirements

- Follow Clean Architecture.
- Use a modular monolith.
- Apply SOLID principles.
- Follow dependency inversion.
- Separate domain, application, infrastructure, and presentation.
- Use repositories.
- Use application services.
- Use dependency injection.
- Use Pydantic validation.
- Use explicit transaction boundaries.
- Use UTC timestamps.
- Enforce strict user-level data isolation.
- Avoid premature microservices.

## 21.3 AI requirements

- Implement Gemini and Groq adapters.
- Use one common AIProvider interface.
- Select providers through AI_PROVIDER.
- Keep credentials separate.
- Normalise provider responses.
- Validate tool-call arguments.
- Verify model tool-calling capabilities.
- Use MockAIProvider for automated tests.
- Never silently switch providers.

## 21.4 Agent requirements

- Use LangGraph.
- Use explicit state.
- Implement controlled graph nodes.
- Use bounded execution.
- Validate permissions.
- Require confirmation for sensitive operations.
- Validate tool results.
- Prevent unrestricted tool execution.
- Avoid unnecessary agent loops.

## 21.5 MCP requirements

- Use official Python MCP SDK.
- Use Streamable HTTP for remote clients.
- Add authentication.
- Add authorisation.
- Validate every tool input.
- Share application services.
- Return structured outputs.
- Add MCP contract tests.

## 21.6 Database requirements

- Use PostgreSQL.
- Use SQLAlchemy 2.x.
- Use Alembic.
- Add indexes and constraints.
- Use transactions.
- Use idempotency.
- Test against real PostgreSQL.
- Never trust user IDs from model output.

## 21.7 Frontend requirements

- Use React.
- Use TypeScript.
- Use MobX.
- Use feature-oriented architecture.
- Use typed API clients.
- Keep fetch logic outside components.
- Handle loading, error, empty, and success states.
- Make interfaces responsive and accessible.

## 21.8 Error handling requirements

- Centralised exception hierarchy.
- Structured logs.
- Correlation IDs.
- Agent-run IDs.
- Explicit timeouts.
- Bounded retries.
- Safe API responses.
- Secret redaction.
- Graceful shutdown.

## 21.9 Testing requirements

Every feature must have automated tests.

Use:

- pytest.
- PostgreSQL integration tests.
- MCP contract tests.
- Provider adapter tests.
- LangGraph tests.
- Frontend unit tests.
- Playwright E2E tests.

Do not skip tests simply to get a green build.

## 21.10 Implementation workflow

Before implementing a phase:

1. Inspect the existing repository.
2. Read existing documentation.
3. Understand the current architecture.
4. Identify affected modules.
5. Identify dependencies.
6. Prepare an implementation plan.
7. Identify risks.
8. Implement only the requested phase.

After implementation:

1. Run relevant tests.
2. Run linting.
3. Run type checks.
4. Fix failures.
5. Update documentation.
6. Review architecture boundaries.
7. Report implementation results.

Never:

- Generate the entire project in one response.
- Rewrite unrelated modules.
- Add unnecessary dependencies.
- Leave critical placeholder functions.
- Return fake success responses.
- Hide test failures.
- Hard-code secrets.
- Couple business logic to AI SDKs.

## 21.11 Phase completion report

At the end of each phase, provide:

```text
PHASE COMPLETION REPORT

1. Phase name

2. Files created

3. Files modified

4. Architecture decisions

5. Database changes

6. API changes

7. Tests added

8. Commands executed

9. Test results

10. Lint and type-check results

11. Known limitations

12. Security considerations

13. Next recommended phase
```

**Start with Phase 1 only. Do not proceed to Phase 2 until Phase 1 is reviewed and approved.**

---

# 22. MVP Acceptance Criteria

The application is not MVP-complete until:

- [ ] Telegram communication works.
- [ ] Tasks can be created through natural language.
- [ ] Tasks can be updated and completed.
- [ ] React dashboard works.
- [ ] Reminders persist in PostgreSQL.
- [ ] Reminder dispatch works independently of an in-process scheduler.
- [ ] Reminder retries and delivery records are idempotent; the documented at-least-once
      delivery limitation is accepted.
- [ ] Gemini provider works.
- [ ] Groq provider works.
- [ ] Provider switching uses environment configuration.
- [ ] MCP tools are discoverable.
- [ ] MCP authentication works.
- [ ] MCP user authorisation works.
- [ ] Agent execution history is available.
- [ ] User-level data isolation is tested.
- [ ] Provider failures are handled safely.
- [ ] Telegram duplicate updates are handled.
- [ ] PostgreSQL migrations work.
- [ ] PostgreSQL integration tests pass.
- [ ] Playwright E2E tests pass.
- [ ] CI pipeline passes.
- [ ] Health checks work.
- [ ] Production deployment works.
- [ ] Recovery and backup procedures are documented.

---

# 23. Important Architecture Decisions

The following decisions are fixed for the initial MVP:

| Decision | Choice |
|---|---|
| Backend architecture | Modular monolith |
| Backend framework | FastAPI |
| Frontend | React + TypeScript |
| State management | MobX |
| Primary database | PostgreSQL |
| ORM | SQLAlchemy 2.x |
| Migrations | Alembic |
| Agent framework | LangGraph |
| AI providers | Gemini + Groq |
| Provider switching | Environment configuration |
| MCP | Official Python MCP SDK |
| Telegram integration | Webhooks |
| Reminder scheduling | Cloudflare Cron |
| Reminder state | PostgreSQL |
| Queue infrastructure | Not required initially |
| Celery | Not required initially |
| Redis | Not required initially |
| Backend hosting | Render candidate |
| Frontend hosting | Cloudflare Pages |
| Database hosting | Supabase PostgreSQL |
| Backend tests | pytest |
| Browser tests | Playwright |
| CI/CD | GitHub Actions |

## 23.1 Open product decision

Before finalising authentication and the initial user migrations, decide:

- Single-user personal deployment for the first release.
- Multi-user accounts from the first release.

Regardless of the choice, design ownership boundaries into the database and application services from the beginning.

---

# 24. Final Implementation Instruction

Build this application as a maintainable software product.

Prioritise:

1. Correct architecture.
2. PostgreSQL data integrity.
3. Secure user isolation.
4. Provider independence.
5. Controlled agent execution.
6. Reliable MCP tool exposure.
7. Reliable reminder processing.
8. Good frontend architecture.
9. Comprehensive testing.
10. Deployment and operational documentation.

Do not optimise for generating the maximum amount of code.

Optimise for generating code that can be understood, tested, extended, debugged, and maintained.

**Begin with Phase 1 only. Complete it fully, run the tests, document the results, and stop for review before continuing.**
