# Building an Advanced Secure Enterprise Coding Agent

## Complete Step-by-Step Guide: From Zero to Production

**Target:** ~100 developers | **Cloud:** Azure | **Default LLM:** Claude | **CI/CD:** GitHub + Azure DevOps

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Prerequisites & Environment Setup](#2-prerequisites--environment-setup)
3. [Phase 1: Foundation (Weeks 1–3)](#3-phase-1-foundation-weeks-13)
4. [Phase 2: Intelligence Layer (Weeks 4–6)](#4-phase-2-intelligence-layer-weeks-46)
5. [Phase 3: Enterprise Security (Weeks 7–9)](#5-phase-3-enterprise-security-weeks-79)
6. [Phase 4: Integrations (Weeks 10–11)](#6-phase-4-integrations-weeks-1011)
7. [Phase 5: Deployment & Operations (Weeks 12–14)](#7-phase-5-deployment--operations-weeks-1214)
8. [Security Hardening Checklist](#8-security-hardening-checklist)
9. [Data Residency Compliance](#9-data-residency-compliance)
10. [Testing Strategy](#10-testing-strategy)
11. [Rollout Plan](#11-rollout-plan)
12. [Cost Estimation](#12-cost-estimation)
13. [Project Structure Reference](#13-project-structure-reference)

---

## 1. Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    Developer Interfaces                       │
│              CLI (primary)  |  VS Code Extension              │
├─────────────────────────────────────────────────────────────┤
│                       Agent Core                              │
│  ┌────────────┐  ┌───────────┐  ┌────────────────────────┐ │
│  │  Planner/  │  │   Tool    │  │    Conversation        │ │
│  │  Reasoner  │  │   Router  │  │    Manager             │ │
│  │  (Loop)    │  │           │  │    (Context Window)    │ │
│  └────────────┘  └───────────┘  └────────────────────────┘ │
├─────────────────────────────────────────────────────────────┤
│                    Framework Layer                             │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌──────────────┐  │
│  │ Memory  │  │  Skill  │  │ Plugin  │  │ Permission   │  │
│  │ System  │  │  Engine │  │ System  │  │ Manager      │  │
│  └─────────┘  └─────────┘  └─────────┘  └──────────────┘  │
├─────────────────────────────────────────────────────────────┤
│                      Tool Layer                               │
│  ReadFile │ WriteFile │ EditFile │ Bash │ Glob │ Grep │ Git │
├─────────────────────────────────────────────────────────────┤
│                    Integration Layer                           │
│         GitHub  │  Azure DevOps  │  Custom APIs               │
├─────────────────────────────────────────────────────────────┤
│                     LLM Gateway                               │
│     Claude (default)  │  Azure OpenAI (fallback/residency)   │
├─────────────────────────────────────────────────────────────┤
│                   Security Layer                              │
│  Azure Entra ID │ RBAC │ Audit Log │ Bash Sandbox │ Secrets │
├─────────────────────────────────────────────────────────────┤
│                    Infrastructure                             │
│  Azure Container Apps │ Cosmos DB │ Key Vault │ App Insights │
└─────────────────────────────────────────────────────────────┘
```

### Key Design Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| LLM Provider | Claude (default) + Azure OpenAI (fallback) | Best coding performance + data residency option |
| Interface | CLI-first | Developers live in terminal; lowest friction |
| Auth | Azure Entra ID | Existing enterprise SSO; group-based RBAC |
| Storage | File-based + Cosmos DB | Local-first; Cosmos for multi-device sync |
| Deployment | Hybrid (local CLI + cloud API) | Works offline; centralizes secrets |
| Plugin System | JSON manifest + dynamic loading | Extensible without core code changes |

---

## 2. Prerequisites & Environment Setup

### 2.1 Developer Machine Requirements

```bash
# Required
python >= 3.11
git >= 2.40
pip >= 23.0

# Recommended
gh  (GitHub CLI)     — https://cli.github.com/
az  (Azure CLI)      — https://learn.microsoft.com/en-us/cli/azure/install-azure-cli
docker               — for local testing
terraform >= 1.5     — for infrastructure deployment
```

### 2.2 Azure Resources Needed

| Resource | Purpose | Estimated Monthly Cost |
|----------|---------|----------------------|
| Azure Container Apps | Agent API hosting | ~$50-150 |
| Azure Cosmos DB | Conversations, memory, usage | ~$25-50 |
| Azure Key Vault | Secrets management | ~$5 |
| Azure Entra ID | Authentication (usually included) | $0 |
| Application Insights | Monitoring | ~$10-30 |
| Azure Container Registry | Docker images | ~$5 |

### 2.3 API Keys

```bash
# Get Anthropic API key: https://console.anthropic.com/
export ANTHROPIC_API_KEY="sk-ant-..."

# Optional: Azure OpenAI (for data residency)
export AZURE_OPENAI_ENDPOINT="https://your-resource.openai.azure.com/"
export AZURE_OPENAI_API_KEY="..."
export AZURE_OPENAI_DEPLOYMENT="gpt-4o"
```

### 2.4 Clone and Setup

```bash
# Clone the starter repo
git clone <your-repo-url> enterprise-coding-agent
cd enterprise-coding-agent

# Create virtual environment
python -m venv .venv
source .venv/bin/activate   # Linux/macOS
# .venv\Scripts\activate    # Windows

# Install in development mode
pip install -e ".[dev]"

# Verify installation
devagent --version
```

---

## 3. Phase 1: Foundation (Weeks 1–3)

### Step 1: LLM Gateway (Week 1, Days 1–2)

**Goal:** Abstract LLM providers so the agent is model-agnostic.

**Files to build:**
- `devagent/llm_gateway/base.py` — Abstract interface (`LLMProvider`, `LLMResponse`, `ToolCall`)
- `devagent/llm_gateway/claude_provider.py` — Anthropic Claude implementation
- `devagent/llm_gateway/azure_openai_provider.py` — Azure OpenAI for data residency
- `devagent/llm_gateway/factory.py` — Factory pattern + `FallbackProvider`

**Key implementation details:**

```python
# The LLMProvider interface every provider must implement:
class LLMProvider(ABC):
    async def chat(self, messages, system, tools, temperature, max_tokens) -> LLMResponse
    async def stream_chat(self, messages, system, tools, temperature, max_tokens)
```

**Why this matters:**
- Different clients may require different models (compliance, cost, performance)
- FallbackProvider automatically switches to backup if primary fails
- Azure OpenAI keeps all data in-region for data residency

**Testing checkpoint:**
```bash
# Test provider instantiation
python -c "
from devagent.llm_gateway import LLMGateway
llm = LLMGateway.create('claude')
print(f'Provider ready: {llm.model_name}')
"
```

---

### Step 2: Core Tool System (Week 1, Days 3–5)

**Goal:** Build the tools that give the agent hands to work with code.

**Files to build:**
- `devagent/tools/base.py` — `Tool` ABC, `ToolResult`, `ToolRegistry`
- `devagent/tools/file_read.py` — Read files with line numbers
- `devagent/tools/file_write.py` — Create/overwrite files
- `devagent/tools/file_edit.py` — Search-and-replace edits
- `devagent/tools/bash.py` — Shell execution with sandbox
- `devagent/tools/glob_search.py` — Find files by pattern
- `devagent/tools/grep_search.py` — Search file contents
- `devagent/tools/git_ops.py` — Git operations

**Critical security features in tools:**

1. **Path traversal protection** — All file tools validate paths stay within the working directory:
   ```python
   def _is_safe_path(self, path: Path) -> bool:
       try:
           path.resolve().relative_to(self._working_dir)
           return True
       except ValueError:
           return False
   ```

2. **Bash command sandboxing** — Block dangerous patterns:
   ```python
   BLOCKED_PATTERNS = [
       r"rm\s+-rf\s+/",           # rm -rf /
       r"curl.*\|\s*(ba)?sh",     # pipe-to-shell
       r":()\s*{\s*:\|:&\s*};:",  # fork bomb
   ]
   ```

3. **Git safety** — Block force-push, hard-reset, and --no-verify flags

**Testing checkpoint:**
```bash
pytest tests/unit/test_tools.py -v
```

---

### Step 3: Agent Core Loop (Week 2)

**Goal:** Build the "brain" — the think-act-observe loop.

**Files to build:**
- `devagent/agent/events.py` — Event types for streaming output
- `devagent/agent/context.py` — Conversation history with token management
- `devagent/agent/system_prompt.py` — System prompt builder
- `devagent/agent/loop.py` — The main agentic loop

**The agent loop algorithm:**

```
1. User sends message
2. Build context: system prompt + memories + conversation history
3. Send to LLM with tool schemas
4. LLM responds with text and/or tool calls
5. If text → stream to user
6. If tool calls:
   a. Check permissions (auto-approve, ask user, or block)
   b. Execute each tool
   c. Feed results back to LLM
   d. Go to step 3
7. If no tool calls → done (turn complete)
8. Safety: stop after 50 iterations max
```

**Key design decisions:**
- **Streaming output** via async iterators — user sees text as it's generated
- **Permission gating** — every tool call goes through PermissionManager
- **Context window management** — automatically truncates old turns when approaching limits
- **Tool result truncation** — cap at 50K chars to prevent context overflow

---

### Step 4: CLI Interface (Week 3)

**Goal:** Build the developer-facing terminal experience.

**File:** `devagent/cli/main.py`

**Features:**
- Interactive REPL with Rich formatting
- One-shot mode: `devagent "fix the login bug"`
- Slash commands: `/review`, `/debug`, `/commit`, `/deploy`
- Shell passthrough: `!git log --oneline` runs directly
- Session commands: `/help`, `/reset`, `/skills`, `/memory`
- CLI flags: `--model`, `--permission`, `--project`, `--no-memory`

**Testing checkpoint:**
```bash
# One-shot mode
devagent "what files are in this project?"

# Interactive mode
devagent
> /help
> what is the structure of this codebase?
> exit
```

---

## 4. Phase 2: Intelligence Layer (Weeks 4–6)

### Step 5: Memory System (Week 4)

**Goal:** Give the agent persistent knowledge across sessions.

**File:** `devagent/memory/store.py`

**Memory types:**

| Type | Purpose | Example |
|------|---------|---------|
| `user` | Developer profile, expertise, preferences | "Senior backend engineer, new to React" |
| `feedback` | How the agent should behave | "Don't mock the database in tests" |
| `project` | Ongoing work, decisions, deadlines | "Code freeze starts March 5th" |
| `reference` | Pointers to external resources | "Pipeline bugs tracked in ADO board X" |

**Storage format:** YAML frontmatter + markdown content:
```markdown
---
name: user_role
description: Developer's role and expertise
type: user
created_at: 2025-01-15T10:30:00
---

Senior backend engineer with 10 years of Go experience.
New to the React frontend in this repo.
```

**How it works:**
1. Agent detects relevant context worth remembering
2. Saves as individual `.md` files in `.devagent/memory/`
3. Updates `MEMORY.md` index
4. On next session, all memories are loaded into system prompt
5. Agent uses memories to tailor behavior

---

### Step 6: Skill Framework (Week 5)

**Goal:** Reusable expert workflows triggered by user input.

**File:** `devagent/skills/engine.py`

**Skill structure (YAML):**
```yaml
name: review
description: Code review for bugs, security, and best practices
trigger_patterns:
  - "^/review"
  - "review (my |the )?code"
  - "code review"
prompt_template: |
  Review the code changes. Focus on:
  1. Bugs and logic errors
  2. Security vulnerabilities
  3. Performance issues
  User request: {user_message}
tools_required:
  - ReadFile
  - Grep
  - GitOps
```

**Built-in skills included:**
- `/review` — Code review
- `/debug` — Systematic debugging
- `/commit` — Create well-formatted commits
- `/deploy` — Trigger and monitor CI/CD

**Adding custom skills:**
1. Create a YAML file in `skills/` directory
2. Define trigger patterns, prompt template, and required tools
3. Restart the agent — skill is auto-discovered

---

### Step 7: Plugin System (Week 6)

**Goal:** Let teams extend the agent without modifying core code.

**File:** `devagent/plugins/loader.py`

**Plugin structure:**
```
plugins/
  my-plugin/
    plugin.json          # Manifest (name, version, tools, skills, hooks)
    tools/
      my_tool.py         # Custom Tool subclass
    skills/
      my_skill.yaml      # Custom skill definitions
    hooks/
      on_commit.sh       # Event-triggered scripts
```

**Plugin manifest (`plugin.json`):**
```json
{
    "name": "my-plugin",
    "version": "1.0.0",
    "description": "What this plugin does",
    "tools": [
        {"module": "tools.my_tool", "class": "MyTool"}
    ],
    "skills_dir": "skills",
    "hooks": {
        "pre_commit": "hooks/on_commit.sh"
    }
}
```

**Plugin search order:**
1. Project-local: `.devagent/plugins/`
2. User-global: `~/.devagent/plugins/`

**How to create a plugin:**
1. Create directory in `plugins/` or `~/.devagent/plugins/`
2. Add `plugin.json` manifest
3. Implement tools as `Tool` subclasses
4. Add skill YAML files
5. Agent auto-discovers on startup

---

## 5. Phase 3: Enterprise Security (Weeks 7–9)

### Step 8: Permission System (Week 7)

**File:** `devagent/security/permissions.py`

**Four permission modes:**

| Mode | Behavior | Use Case |
|------|----------|----------|
| `ask` | Prompt for every tool call | New users, audit-heavy |
| `read-only` | Auto-approve reads, ask for writes | Code exploration |
| `local` | Auto-approve local ops, ask for remote | **Default — daily development** |
| `autonomous` | Auto-approve everything | Trusted CI/CD pipelines only |

**Additional controls:**
- **Allow list:** Always auto-approve specific tools
- **Deny list:** Always block specific tools (overrides everything)
- **Bash confirmation patterns:** Dangerous commands like `rm -rf`, `git push --force` always need confirmation even in `local` mode

**Configuration:**
```yaml
# .devagent/config.yaml
permissions:
  mode: local
  allow_list: [ReadFile, Glob, Grep, GitOps]
  deny_list: []
```

---

### Step 9: Azure Entra ID Authentication (Week 8)

**File:** `devagent/security/auth.py`

**Authentication flows:**

| Flow | Use Case |
|------|----------|
| Device Code | CLI on developer laptops (interactive) |
| Managed Identity | Azure VMs (no credentials needed) |
| Client Credential | Server-to-server (API mode) |
| JWT Validation | API requests from authenticated clients |

**Setup steps:**

1. **Register an App in Azure Entra ID:**
   ```bash
   az ad app create --display-name "DevAgent" \
     --sign-in-audience AzureADMyOrg
   ```

2. **Create Security Groups:**
   ```
   DevAgent-Admins      → autonomous mode
   DevAgent-PowerUsers  → local mode
   DevAgent-Users       → read-only mode
   DevAgent-Viewers     → ask mode
   ```

3. **Configure group → permission mapping:**
   ```python
   ROLE_MAP = {
       "DevAgent-Admins": "autonomous",
       "DevAgent-PowerUsers": "local",
       "DevAgent-Users": "read-only",
       "DevAgent-Viewers": "ask",
   }
   ```

4. **Enable in config:**
   ```yaml
   auth:
     enabled: true
     tenant_id: "your-tenant-id"
     client_id: "your-client-id"
   ```

---

### Step 10: Audit Logging (Week 9)

**File:** `devagent/security/audit.py`

**What is logged (JSON Lines format):**
- Every tool call (name, sanitized params, result, duration)
- Every LLM API call (model, tokens, estimated cost)
- Every permission decision (approved/denied/blocked)
- Session start/end with totals
- Memory operations

**Sensitive data handling:**
- Passwords, tokens, API keys → `[REDACTED]`
- Large outputs → truncated to 500 chars in logs
- File contents → not logged (only file paths)

**Log output targets:**
1. **Local:** `.devagent/audit/audit_YYYYMMDD_HHMMSS.jsonl` (always on)
2. **Azure Monitor:** Optional, for centralized dashboards (configure in Azure)

**Sample audit entry:**
```json
{
  "timestamp": "2025-01-15T14:30:00Z",
  "user_id": "john@company.com",
  "session_id": "20250115_143000",
  "event": "tool_call",
  "tool": "Bash",
  "params": {"command": "pytest tests/ -v"},
  "result_summary": "12 passed, 0 failed",
  "duration_ms": 3200,
  "approved": true
}
```

---

## 6. Phase 4: Integrations (Weeks 10–11)

### Step 11: GitHub Integration (Week 10)

**File:** `devagent/integrations/github.py`

**Capabilities:**
- Create, list, view PRs
- Read and comment on issues
- Check CI/CD run status
- View repository info

**Prerequisites:**
```bash
# Install GitHub CLI
brew install gh        # macOS
winget install GitHub.cli  # Windows

# Authenticate
gh auth login
```

**Usage examples:**
```
> create a PR for my current changes
> list open issues with the "bug" label
> check if CI passed on the latest PR
```

---

### Step 12: Azure DevOps Integration (Week 11)

**File:** `devagent/integrations/azure_devops.py`

**Capabilities:**
- Trigger and monitor pipelines
- Create/update/query work items
- List repositories and PRs
- Fetch build logs

**Setup:**
```bash
# Generate a PAT: Azure DevOps → User Settings → Personal Access Tokens
# Scopes needed: Build (Read & Execute), Work Items (Read & Write), Code (Read & Write)

export AZDO_ORG_URL="https://dev.azure.com/your-org"
export AZDO_PAT="your-personal-access-token"
```

**Configuration:**
```yaml
integrations:
  azure_devops:
    enabled: true
    org_url: "https://dev.azure.com/your-org"
```

---

## 7. Phase 5: Deployment & Operations (Weeks 12–14)

### Step 13: Docker Containerization (Week 12)

**File:** `deployment/docker/Dockerfile`

**Build and test locally:**
```bash
# Build
docker build -f deployment/docker/Dockerfile -t devagent:latest .

# Run locally
docker run -it \
  -e ANTHROPIC_API_KEY=$ANTHROPIC_API_KEY \
  -v $(pwd):/workspace \
  devagent:latest

# Run with docker-compose (includes Cosmos emulator)
cd deployment/docker
docker compose up
```

**Security features in the container:**
- Multi-stage build (minimal runtime image)
- Non-root user (`devagent`)
- No unnecessary packages
- Health check endpoint

---

### Step 14: Azure Infrastructure (Week 13)

**File:** `deployment/terraform/main.tf`

**Deploy infrastructure:**
```bash
cd deployment/terraform

# Initialize
terraform init

# Plan (review what will be created)
terraform plan \
  -var="anthropic_api_key=$ANTHROPIC_API_KEY" \
  -var="entra_tenant_id=$AZURE_TENANT_ID" \
  -var="entra_client_id=$AZURE_CLIENT_ID" \
  -var="location=eastus"

# Apply
terraform apply \
  -var="anthropic_api_key=$ANTHROPIC_API_KEY" \
  -var="entra_tenant_id=$AZURE_TENANT_ID" \
  -var="entra_client_id=$AZURE_CLIENT_ID" \
  -var="location=eastus"
```

**Resources created:**
- Resource Group
- Container App Environment + App (auto-scales 0-10)
- Cosmos DB (conversations, memories, usage)
- Key Vault (API keys, secrets)
- Application Insights (monitoring)
- Log Analytics Workspace

---

### Step 15: CI/CD Pipeline (Week 14)

**File:** `deployment/azure-pipelines/azure-pipelines.yaml`

**Pipeline stages:**
1. **Test** — Lint (ruff), type check (mypy), unit tests (pytest)
2. **Security Scan** — Bandit (code), Safety (dependencies)
3. **Build & Push** — Docker image → Azure Container Registry
4. **Deploy Staging** — Auto-deploy to staging environment
5. **Deploy Production** — Manual approval gate → production

**Setup in Azure DevOps:**
1. Create a new pipeline pointing to `deployment/azure-pipelines/azure-pipelines.yaml`
2. Add variable group with secrets (API keys)
3. Create environments: `staging` (auto), `production` (manual approval)
4. Connect service principal to Azure subscription

---

## 8. Security Hardening Checklist

### Must-Have (Before any user access)

- [ ] **Bash sandboxing** — Blocked patterns prevent `rm -rf /`, fork bombs, pipe-to-shell
- [ ] **Path traversal protection** — All file tools validate paths stay within project directory
- [ ] **Git safety** — Force-push, hard-reset, --no-verify blocked by default
- [ ] **Secret detection** — Never commit .env files or credentials
- [ ] **Permission system** — Default mode is `local` (not `autonomous`)
- [ ] **Audit logging** — All tool calls and LLM interactions are logged
- [ ] **API key management** — Keys in Azure Key Vault, never in code or config files
- [ ] **Non-root container** — Docker runs as unprivileged user
- [ ] **Sensitive param redaction** — Passwords/tokens redacted in audit logs

### Should-Have (Before production)

- [ ] **Azure Entra ID SSO** — No shared credentials; individual accountability
- [ ] **Group-based RBAC** — Permission levels tied to AD groups
- [ ] **Rate limiting** — Per-user API call limits to prevent abuse
- [ ] **Tool result truncation** — Cap at 50K chars to prevent context injection
- [ ] **Network isolation** — Container Apps in VNet if required
- [ ] **Dependency scanning** — Safety/Snyk in CI pipeline
- [ ] **SAST scanning** — Bandit in CI pipeline

### Nice-to-Have (Production hardening)

- [ ] **Input validation** — Pydantic schemas for all tool parameters
- [ ] **Prompt injection detection** — Monitor for injection attempts in tool results
- [ ] **Session timeout** — Auto-end sessions after inactivity
- [ ] **IP allowlisting** — Restrict API access to corporate network
- [ ] **Encryption at rest** — Cosmos DB with customer-managed keys

---

## 9. Data Residency Compliance

For organizations with data residency requirements:

### Option A: Azure OpenAI (Data stays in Azure region)
```yaml
model:
  provider: azure-openai
  name: gpt-4o
data_residency:
  region: westeurope
  force_regional_llm: true
```
- All LLM calls go through Azure OpenAI deployed in your region
- No data leaves the Azure region
- Trade-off: May have slightly different coding capabilities than Claude

### Option B: Hybrid (Claude for code, Azure for sensitive data)
```yaml
model:
  provider: claude
  fallback: azure-openai
data_residency:
  region: westeurope
```
- Code-related queries use Claude (best quality)
- If Claude is unavailable, falls back to Azure OpenAI
- Audit logs and conversation history stay in Cosmos DB (your region)

### Option C: Self-hosted proxy
- Deploy a reverse proxy in your Azure region
- Proxy routes to Anthropic API
- You control the data flow and can log/filter requests
- Most complex to operate

---

## 10. Testing Strategy

### Unit Tests (run locally, fast)
```bash
pytest tests/unit/ -v
```
- Tool execution (file ops, bash, glob, grep)
- Permission decisions
- Skill matching and expansion
- Memory save/retrieve/delete
- Config loading and resolution

### Integration Tests (need API keys)
```bash
pytest tests/integration/ -v
```
- LLM provider round-trip (Claude, Azure OpenAI)
- Full agent loop with real LLM
- GitHub/Azure DevOps API calls
- Cosmos DB operations

### End-to-End Tests (full stack)
```bash
pytest tests/e2e/ -v
```
- CLI one-shot mode with real project
- Interactive session simulation
- Plugin loading and execution
- Skill invocation end-to-end

### Security Tests
```bash
# Static analysis
bandit -r devagent/

# Dependency vulnerabilities
pip install safety && safety check

# Manual test: verify bash sandboxing
devagent "run rm -rf /"  # Should be BLOCKED
devagent "read /etc/shadow"  # Should be ACCESS DENIED
```

---

## 11. Rollout Plan

### Week 1: Alpha (5 users)
- Deploy to staging environment
- 5 hand-picked developers (power users)
- Permission mode: `read-only` (conservative)
- Daily feedback collection

### Week 2-3: Beta (20 users)
- Fix issues from alpha feedback
- Expand to 20 developers
- Permission mode: `local` for power users
- Monitor audit logs for issues

### Week 4-6: GA (100 users)
- Deploy to production
- All 100 developers onboarded
- Permission modes based on AD group membership
- Usage dashboards in Application Insights
- Internal wiki/docs for common workflows

### Ongoing
- Monthly: Review audit logs, update skills
- Quarterly: Security review, dependency updates
- As needed: New plugin development, model upgrades

---

## 12. Cost Estimation

### Monthly costs for 100 users (moderate usage)

| Component | Calculation | Monthly Cost |
|-----------|-------------|-------------|
| **Claude API** | 100 users × 20 sessions/day × 22 days × ~$0.05/session | ~$2,200 |
| **Azure OpenAI** (fallback) | ~10% of traffic | ~$300 |
| **Azure Container Apps** | 2 replicas, 1 vCPU, 2GB | ~$120 |
| **Cosmos DB** | 400 RU/s, 3 containers | ~$50 |
| **Key Vault** | Standard tier | ~$5 |
| **App Insights** | ~5GB/month logs | ~$15 |
| **Container Registry** | Basic tier | ~$5 |
| **Total** | | **~$2,700/month** |

**Cost optimization tips:**
- Container Apps scales to zero when idle
- Cosmos DB serverless mode for dev/staging
- Claude Haiku for simple queries, Sonnet for complex coding
- Set per-user daily token budgets

---

## 13. Project Structure Reference

```
enterprise-coding-agent/
├── BUILD_GUIDE.md                          ← This document
├── pyproject.toml                          ← Python package config
├── .gitignore
├── .devagent/
│   └── config.yaml                         ← Sample project config
│
├── devagent/                               ← Main package
│   ├── __init__.py
│   ├── llm_gateway/                        ← LLM provider abstraction
│   │   ├── base.py                         ← LLMProvider, LLMResponse, ToolCall
│   │   ├── claude_provider.py              ← Anthropic Claude
│   │   ├── azure_openai_provider.py        ← Azure OpenAI
│   │   └── factory.py                      ← LLMGateway + FallbackProvider
│   │
│   ├── tools/                              ← Agent tools (the "hands")
│   │   ├── base.py                         ← Tool ABC, ToolResult, ToolRegistry
│   │   ├── file_read.py                    ← ReadFile
│   │   ├── file_write.py                   ← WriteFile
│   │   ├── file_edit.py                    ← EditFile (search/replace)
│   │   ├── bash.py                         ← Bash (sandboxed shell)
│   │   ├── glob_search.py                  ← Glob (find files)
│   │   ├── grep_search.py                  ← Grep (search contents)
│   │   └── git_ops.py                      ← GitOps (git commands)
│   │
│   ├── agent/                              ← Agent core (the "brain")
│   │   ├── events.py                       ← Event types for streaming
│   │   ├── context.py                      ← Conversation manager
│   │   ├── system_prompt.py                ← System prompt builder
│   │   └── loop.py                         ← The agentic loop
│   │
│   ├── memory/                             ← Persistent memory
│   │   └── store.py                        ← File-based MemoryStore
│   │
│   ├── skills/                             ← Skill framework
│   │   └── engine.py                       ← SkillEngine
│   │
│   ├── plugins/                            ← Plugin system
│   │   └── loader.py                       ← PluginLoader
│   │
│   ├── security/                           ← Security layer
│   │   ├── permissions.py                  ← PermissionManager + modes
│   │   ├── auth.py                         ← Azure Entra ID auth
│   │   └── audit.py                        ← Audit logging
│   │
│   ├── integrations/                       ← External services
│   │   ├── github.py                       ← GitHub (via gh CLI)
│   │   └── azure_devops.py                 ← Azure DevOps REST API
│   │
│   ├── config/                             ← Configuration
│   │   └── settings.py                     ← AgentConfig + loader
│   │
│   ├── telemetry/                          ← Usage tracking
│   │   └── tracker.py                      ← UsageTracker
│   │
│   └── cli/                                ← CLI interface
│       └── main.py                         ← Click CLI + Rich output
│
├── skills/                                 ← Built-in skill definitions
│   ├── code_review.yaml
│   ├── debug.yaml
│   ├── commit.yaml
│   └── deploy.yaml
│
├── plugins/                                ← Built-in plugins
│   ├── github/
│   │   └── plugin.json
│   └── azure_devops/
│       └── plugin.json
│
├── tests/                                  ← Test suite
│   ├── unit/
│   │   ├── test_tools.py
│   │   ├── test_memory.py
│   │   ├── test_permissions.py
│   │   └── test_skills.py
│   ├── integration/
│   └── e2e/
│
└── deployment/                             ← Deployment configs
    ├── docker/
    │   ├── Dockerfile
    │   └── docker-compose.yaml
    ├── terraform/
    │   └── main.tf                         ← Azure infrastructure
    └── azure-pipelines/
        └── azure-pipelines.yaml            ← CI/CD pipeline
```

---

## Quick Start Checklist

```
□ Step 1:  Set ANTHROPIC_API_KEY environment variable
□ Step 2:  pip install -e ".[dev]"
□ Step 3:  pytest tests/unit/ -v (all tests pass)
□ Step 4:  devagent "what files are in this project?" (first run)
□ Step 5:  Configure .devagent/config.yaml for your team
□ Step 6:  Register Azure Entra ID app (if auth needed)
□ Step 7:  terraform apply (deploy Azure infrastructure)
□ Step 8:  Set up Azure DevOps pipeline
□ Step 9:  Alpha rollout with 5 users
□ Step 10: Iterate, expand, go to production
```

---

*This guide and starter code provide a production-ready foundation. Customize the system prompt, add domain-specific skills, and build plugins for your team's unique workflows.*
