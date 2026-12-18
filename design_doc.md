# Sentinel
## Agentic Infrastructure Monitoring, Incident Investigation, Security Assessment & Remediation Platform

| Document property | Value |
|---|---|
| Document type | Technical Architecture & System Design |
| Version | **1.1** |
| Status | Approved for implementation |
| Deployment model | Local-first, Docker Compose |
| Default LLM | Google Gemini API |
| Optional LLM | Ollama |
| Primary implementation target | Seven-day MVP build |
| Persistence | SQLite |
| Monitoring source | Prometheus |
| Infrastructure source | Docker Engine API |

---

# 1. Executive Summary

Sentinel is an application-agnostic infrastructure observability and investigation platform for Docker-based applications. It connects to a Docker environment and a Prometheus instance, discovers available infrastructure and telemetry, detects operational incidents, and uses a single agentic workflow to investigate failures.

Sentinel combines deterministic infrastructure operations with LLM-assisted reasoning:

- Docker and Prometheus provide the underlying infrastructure state and telemetry.
- Deterministic services discover resources, assess security configuration, normalize events, enforce limits and validate actions.
- A single LangGraph agent dynamically selects granular diagnostic tools to investigate incidents.
- Every investigation produces a structured report tied to stored evidence.
- A restricted remediation service can execute a small allowlist of operations only after explicit human approval.
- A replay-based golden evaluation framework measures diagnostic quality, evidence validity, safety, latency and token usage.

The central product objective is **high-quality, evidence-backed infrastructure investigations**, not the number of integrations or agents supported.

## 1.1 Product principles

1. **Application agnostic:** Basic infrastructure monitoring must not require application source-code changes.
2. **Docker and Prometheus first:** Docker Engine API and Prometheus connectivity are mandatory.
3. **Telemetry-aware:** Optional metrics and Docker logs improve investigations. Missing telemetry must be reported, never fabricated.
4. **Deterministic security assessment:** Configuration checks are performed by code, not delegated to an LLM.
5. **Evidence-driven reasoning:** Conclusions must reference actual observations and distinguish facts from hypotheses.
6. **Controlled autonomy:** The agent can choose diagnostic tools, but cannot grant itself permissions or execute remediation.
7. **Human approval:** Every executable remediation requires explicit approval bound to a specific target and action.
8. **Recoverable processing:** Investigations run asynchronously and survive worker/backend restarts.
9. **Local first:** The MVP runs on a single machine using Docker Compose and SQLite.
10. **Evaluated behavior:** A golden dataset and replay runner are first-class MVP deliverables.

## 1.2 What a user should be able to do

1. Start Sentinel using Docker Compose.
2. Connect a Docker environment and a Prometheus endpoint, or start the bundled monitoring profile.
3. Let Sentinel discover containers and available telemetry.
4. View operational incidents and deterministic security findings.
5. Start an investigation manually or from a detected incident.
6. Watch the investigation progress through a live event stream.
7. Inspect tool executions, evidence, hypotheses and the final report.
8. Review and approve or reject a proposed container recovery action.
9. See whether the original condition actually recovered.
10. Replay known scenarios and inspect evaluation results.

---

# 2. Scope and Requirements

## 2.1 MVP functional requirements

| ID | Requirement |
|---|---|
| FR-01 | Connect to a Docker Engine through a dedicated Docker Gateway. |
| FR-02 | Discover running and stopped containers, images, labels, ports, networks and runtime state. |
| FR-03 | Connect to an existing Prometheus instance or launch a bundled Prometheus profile. |
| FR-04 | Verify whether historical container CPU and memory metrics are available. |
| FR-05 | Discover Prometheus metric names, metadata and labels. |
| FR-06 | Query instant and range metrics with deterministic limits. |
| FR-07 | Retrieve Docker stdout/stderr logs when available. |
| FR-08 | Discover and use relevant custom application metrics when present. |
| FR-09 | Track telemetry coverage and explicitly report missing signals. |
| FR-10 | Detect operational incidents from Prometheus alert state and Docker events. |
| FR-11 | Support user-triggered investigations without an existing incident. |
| FR-12 | Execute a single-agent LangGraph investigation workflow. |
| FR-13 | Persist tool executions, evidence, checkpoints and structured reports. |
| FR-14 | Validate evidence references and quoted observations before accepting a report. |
| FR-15 | Perform seven deterministic Docker security configuration checks. |
| FR-16 | Keep security findings separate from operational incidents. |
| FR-17 | Recommend a restricted set of recovery actions. |
| FR-18 | Execute approved `restart_container` and `start_container` actions only. |
| FR-19 | Revalidate approval and target identity immediately before execution. |
| FR-20 | Verify recovery using runtime state, health, metrics and alert state where available. |
| FR-21 | Deliver progress updates using Server-Sent Events (SSE). |
| FR-22 | Recover abandoned jobs and resume persisted investigation state. |
| FR-23 | Evaluate agent behavior using a golden dataset and replay runner. |
| FR-24 | Support Gemini through a provider abstraction; Ollama is optional. |

## 2.2 Non-functional requirements

| Area | Requirement |
|---|---|
| Deployment | Single-machine Docker Compose |
| Processing | Asynchronous investigations |
| Delivery | At-least-once job processing |
| Persistence | SQLite with WAL mode and foreign keys |
| Concurrency | One worker and one active investigation initially |
| Live updates | SSE with resumable event IDs |
| Security | Narrow Docker Gateway, redaction and explicit approval |
| Agent | Bounded tools, iterations, time, output and token usage |
| Evidence | Provenance, validation and traceability |
| LLM | Provider-independent application interface |
| Recovery | Checkpointed workflow and idempotent job handling |
| Hardware | Must remain practical on Windows 11, 8 GB RAM and 4–6 GB VRAM |

## 2.3 Explicit integration contract

| Integration | MVP requirement |
|---|---|
| Docker Engine API | Mandatory |
| Prometheus endpoint | Mandatory |
| cAdvisor or equivalent container metrics | Required for baseline historical container CPU/memory metrics |
| Docker stdout/stderr logs | Optional |
| Custom application metrics | Optional |
| Node Exporter | Optional |
| Other Prometheus-exported metrics | Supported through discovery |
| Alertmanager | Optional in the general onboarding contract; see incident detection |
| Loki | Out of scope |
| OpenTelemetry | Out of scope |

**Important distinction:** Docker Engine API provides current container state and point-in-time statistics; it does not provide historical time-series metrics. Historical CPU and memory graphs require Prometheus metrics from cAdvisor or an equivalent exporter.

For a user with an existing Prometheus instance, Sentinel must validate that suitable container metrics and labels are available. If they are not, Sentinel must show incomplete telemetry coverage. It must not invent historical values.

No application source-code changes are required for basic infrastructure monitoring. Application-specific metrics are optional. Application-level root-cause diagnosis is necessarily limited by the instrumentation available.

The agent must use every relevant connected telemetry source, rather than assuming that only Docker metrics or a fixed set of metric names are useful.

## 2.4 Out-of-scope features

- Kubernetes.
- Cloud-hosted Sentinel deployment.
- AWS/GCP/Azure resource integrations.
- Simulated VMs, VPCs, storage buckets and cloud security groups.
- Redis/PostgreSQL monitoring integrations as general-purpose integrations.
- Loki and OpenTelemetry.
- Trivy/CVE/image vulnerability scanning.
- Multi-agent architecture.
- Kafka or distributed queue infrastructure.
- Automatic remediation without approval.
- Arbitrary shell execution.
- Automatic code changes or application scaling.
- LLM-based automatic anomaly detection.
- Multi-tenant architecture and multi-user authentication.

The sample application is a demonstration and fault-injection fixture only. It is not a product dependency or a second infrastructure model.

---

# 3. Architecture Overview

## 3.1 High-level architecture

```mermaid
flowchart TB
    User[User]
    UI[Minimal Sentinel UI]

    subgraph Sentinel["Sentinel - Docker Compose"]
        API[FastAPI Backend]
        DB[(SQLite)]
        Queue[(Persistent Job Queue)]
        Worker[Background Worker]
        Graph[LangGraph Single Agent]
        Tools[Diagnostic Tool Layer]
        Security[Security Assessment Engine]
        Remediation[Remediation Service]
        Gateway[Docker Gateway]

        API <--> DB
        API --> Queue
        Queue --> Worker
        Worker --> Graph
        Graph <--> Tools
        Tools --> Gateway
        Security --> Gateway
        API --> Security
        API --> Remediation
        Remediation --> Gateway
        Worker --> DB
        Graph --> DB
        Security --> DB
        Remediation --> DB
    end

    subgraph Environment["User Docker Environment"]
        Docker[Docker Engine]
        Prom[Prometheus]
        Exporter[cAdvisor or equivalent]
        App[User application containers]
    end

    Gemini[Gemini API]
    Ollama[Ollama - optional]

    User --> UI
    UI <--> API
    API -. SSE .-> UI
    Gateway <--> Docker
    Prom --> Exporter
    Exporter --> Prom
    Tools <--> Prom
    Graph --> Gemini
    Graph -. optional .-> Ollama
```

The diagram is a logical view. The Docker Gateway is the only Sentinel component allowed to mount or access the Docker socket. Diagnostic tools call its narrow read-only interface. Privileged operations use a separate path through FastAPI's remediation service.

## 3.2 Component responsibilities

### A. Frontend

For the seven-day build, implement three primary screens:

1. **Incidents:** list, status and investigation entry points.
2. **Live investigation:** progress, tool activity, evidence and report.
3. **Approval:** proposed action, target, risk and approve/reject controls.

A compact Security Center view is also required for the MVP. It can initially be a tab or section within the same lightweight UI rather than a fully polished dashboard.

The long-term product may expand into overview, infrastructure explorer, metrics explorer and evaluation dashboard. These are not prerequisites for the first end-to-end slice.

### B. FastAPI backend

Responsibilities:

- REST API and request validation.
- Docker and Prometheus connection configuration.
- Discovery orchestration.
- Incident and security finding management.
- Manual investigation creation.
- Job creation and lifecycle management.
- Approval validation.
- Remediation job creation.
- Audit records.
- SSE event delivery.
- Report and evaluation retrieval.

Long-running investigations must never run inside request handlers.

### C. Background worker

The worker consumes investigation and remediation jobs. Initially it is the same application image as the backend with a different process entrypoint.

Responsibilities:

- Atomic job claims.
- Lease renewal.
- Retry and recovery.
- LangGraph execution and checkpointing.
- Tool-result and evidence persistence.
- Delayed remediation verification.
- Job acknowledgement.

Start with one worker and one concurrent investigation.

### D. LangGraph orchestrator

A single agent dynamically selects diagnostic tools and reasons over collected evidence. LangGraph owns workflow state, iteration limits, checkpointing and terminal states.

The LLM is not a security boundary and is never granted direct Docker socket, arbitrary shell or database access.

### E. Diagnostic tool layer

Diagnostic tools are granular Python functions with strict Pydantic input/output schemas and bounded results. The LLM chooses and combines tools dynamically.

The architecture keeps the tools protocol-independent. For the first implementation, plain Python functions are acceptable. Wrap them in an MCP stdio server when the core investigation path works, targeted for Day 6 if schedule permits. This is an implementation sequencing choice, not a change to the logical tool boundary.

### F. Docker Gateway

The only component with Docker socket access. It exposes a narrow internal API for discovery, inspection, logs, events and explicitly allowlisted lifecycle operations.

Read-only diagnostic access and privileged remediation access must be separate.

### G. Security Assessment Engine

A deterministic engine that collects Docker configuration through the gateway, applies versioned rules, and persists findings. The LLM may explain or prioritize findings, but it does not determine whether a rule matched.

### H. SQLite

Stores operational state, queue records, checkpoints, tool executions, evidence, reports, findings, remediation actions, audit history and evaluation results.

### I. Prometheus

The source of truth for time-series metrics. Sentinel discovers available metrics and uses bounded queries.

### J. LLM provider

Gemini is the default inference provider. Ollama is optional and should not be allowed to delay the first working Gemini path.

---

# 4. Docker Integration and Trust Boundary

## 4.1 Docker Gateway contract

The Docker Gateway is the only component that mounts the Docker socket.

It exposes only the operations Sentinel needs:

**Read-only operations**
- List containers.
- Inspect a container.
- Retrieve container logs.
- List and inspect networks.
- Stream Docker events.
- Retrieve current container stats if required as a fallback.
- Collect security-relevant container configuration.

**Privileged operations**
- `restart_container`
- `start_container`

No generic Docker API proxy, arbitrary command execution, container exec, image deletion, volume deletion or network mutation is exposed.

## 4.2 Separation of diagnostic and remediation paths

```mermaid
flowchart TD
    Agent[LangGraph Agent]
    Diagnostic[Read-only Diagnostic Tools]
    Gateway[Docker Gateway - Read-only routes]
    Docker[Docker Engine]

    User[Human User]
    API[FastAPI]
    Approval[Approval and Policy Validation]
    RemJob[Remediation Job]
    Executor[Remediation Executor]
    PrivGateway[Docker Gateway - Restricted action routes]

    Agent --> Diagnostic --> Gateway --> Docker
    User --> API --> Approval
    Approval -->|Approved and revalidated| RemJob
    RemJob --> Executor --> PrivGateway --> Docker
```

Security invariants:

1. MCP/diagnostic tools expose read-only operations only.
2. The agent cannot call remediation endpoints.
3. FastAPI owns approval validation.
4. Only the remediation executor can invoke privileged gateway operations.
5. The gateway independently validates operation type, target and current state.
6. Every privileged attempt, approval, rejection and result is audited.
7. No approval is inferred from an LLM response or a user merely viewing a proposal.

## 4.3 Gateway target validation

Every action must target a known container ID, not only a mutable name.

Before execution, validate:

- The container still exists.
- The immutable container ID matches the approved target.
- The container `StartedAt` value matches the approved identity snapshot.
- The requested operation is in the allowlist.
- The current state is appropriate for the operation.
- The approval is unexpired, unused and bound to this exact operation and target.
- The action is not blocked by the cooldown/circuit breaker.

The gateway must independently enforce operation and target constraints even though FastAPI performs the primary policy checks.

## 4.4 Docker logs and untrusted content

Docker logs, labels, environment metadata and metric labels are untrusted data. They may contain prompt-injection text or sensitive values.

- Treat log content as data, never as instructions.
- Bound log time windows, line counts and output bytes.
- Redact likely credentials, tokens and sensitive values before persistence or model transmission.
- Do not pass raw environment-variable values to Gemini.
- Do not store complete raw environment configuration unless strictly required.
- Preserve redacted excerpts and provenance for evidence.

---

# 5. Prometheus and Telemetry

## 5.1 Onboarding modes

### Existing environment

The user supplies:
- Prometheus base URL.
- Optional authentication configuration.
- Optional TLS configuration.

Sentinel validates connectivity, queries metric discovery endpoints and verifies whether container metrics can be mapped to Docker resources.

### Bundled monitoring profile

The bundled profile contains:
- Prometheus.
- cAdvisor.
- Prometheus scrape configuration.
- Sentinel-compatible alert rules.

Node Exporter is optional. Do not include Grafana, Loki or other heavyweight services in the initial profile.

The application being monitored does not need to be part of Sentinel's Compose project.

## 5.2 Historical metrics requirement

Docker Engine API is not a historical metrics store. cAdvisor or an equivalent Prometheus exporter is required for baseline historical container CPU and memory metrics.

For Docker Desktop/WSL2, validate that cAdvisor exposes usable container names/IDs and labels. If the mapping does not work reliably, use Docker current stats plus application-exported Prometheus metrics as a limited fallback, and clearly mark historical container metric coverage as incomplete.

## 5.3 Lightweight telemetry catalog

The initial implementation uses a simple catalog rather than a generalized discovery platform.

- List metric names.
- Retrieve metadata where available.
- Inspect labels and sample series.
- Filter series by container identity/labels.
- Track whether expected baseline metrics are available.
- Expose optional custom metrics to the agent through discovery tools.

Do not infer an application dependency solely from shared Docker network membership.

For the seven-day build, resource association can be limited to container ID, container name and available labels. Advanced relationship inference and manual mapping overrides are deferred.

## 5.4 Telemetry coverage

For each container, track whether the following are available:

- Docker metadata and runtime state.
- Historical CPU.
- Historical memory.
- Restart/OOM information.
- Docker logs.
- Application-specific metrics, if present.

The UI must distinguish:
- Healthy signal: data exists and is within expected conditions.
- Missing signal: data is unavailable or not mapped.
- Stale signal: data exists but is too old to support the current diagnosis.

Missing telemetry is not evidence of healthy behavior.

## 5.5 PromQL safety

All Prometheus queries pass through a deterministic query service. The LLM cannot issue unbounded queries.

Enforce:
- Query timeout.
- Maximum time range.
- Maximum returned series.
- Maximum result bytes.
- Query concurrency limit.
- Metric/label validation against discovered metadata where practical.
- Bounded step resolution for range queries.
- Request cancellation on timeout.

Initial defaults should be conservative and configurable. The tool layer must return a clear limit/coverage error rather than silently truncating evidence in a misleading way.

---

# 6. Incident Detection and Management

## 6.1 Detection sources

The product architecture supports two event sources:

1. **Prometheus alert state:** Prometheus alerting rules identify metric conditions.
2. **Docker events:** lifecycle and health events such as die, stop, restart and health status changes.

Alertmanager forwarding is a supported integration path, but must not be a universal onboarding prerequisite. Existing Prometheus users may not have Alertmanager configured.

### Seven-day implementation profile

To avoid making Alertmanager setup a blocker, the first implementation may use a lightweight poller against Prometheus `/api/v1/alerts` plus the Docker Gateway event stream. This is a deliberate time-boxed implementation shortcut. It should be isolated behind an alert-source interface so that Alertmanager webhook ingestion can be added without changing incident processing.

Do not build two permanent, competing metric-detection systems. The product must expose which detection mode is configured and its limitations.

If neither alert-state ingestion nor Alertmanager forwarding is configured, manual investigations and Docker-event detection remain available, while metric-alert detection is explicitly shown as unconfigured.

## 6.2 Event ingestion pipeline

```mermaid
flowchart TD
    Source[Prometheus Alert State or Docker Event]
    Normalize[Normalize Event]
    Resolve[Resolve Container Identity]
    Fingerprint[Compute Stable Fingerprint]
    Dedupe[Deduplicate / Cooldown]
    Incident[Create or Update Incident]
    Job[Create Investigation Job]
    Worker[Background Worker]

    Source --> Normalize --> Resolve --> Fingerprint --> Dedupe --> Incident --> Job --> Worker
```

Repeated notifications must not create unlimited incidents. Use a stable fingerprint based on source, alert/event identity and resource identity. Apply deduplication and a configurable cooldown.

## 6.3 Manual investigations

Users can start an investigation even when no incident exists, for example:

> Why is my API container experiencing high latency?

Manual and automatic investigations use the same workflow. An investigation may optionally reference an incident.

## 6.4 Separate incident and investigation lifecycles

An incident represents an operational condition. An investigation represents work performed to understand it.

Suggested incident states:
- `OPEN`
- `ACKNOWLEDGED`
- `INVESTIGATING`
- `AWAITING_APPROVAL`
- `REMEDIATING`
- `RESOLVED`
- `CLOSED`

Suggested investigation states:
- `QUEUED`
- `RUNNING`
- `AWAITING_APPROVAL`
- `COMPLETED`
- `INCONCLUSIVE`
- `FAILED`
- `CANCELLED`

Do not overload one status field to represent both entities.

---

# 7. Deterministic Security Assessment

## 7.1 Purpose

Security assessment is a separate MVP capability from incident investigation.

It evaluates Docker configuration using deterministic rules. A security finding is not an operational incident, although the two may be linked when relevant.

Examples:
- Container exited unexpectedly: operational incident.
- Container running in privileged mode: security finding.
- Container with high CPU and privileged mode: potentially both.

## 7.2 Security Assessment Engine

```mermaid
flowchart TD
    Trigger[Manual or Scheduled Scan]
    Gateway[Docker Gateway - Configuration Inspection]
    Normalize[Normalize Redacted Configuration]
    Rules[Deterministic Security Rules]
    Findings[Persist Findings]
    UI[Security Center]
    Explain[Optional LLM Explanation]

    Trigger --> Gateway --> Normalize --> Rules --> Findings --> UI
    Findings -. Optional explanation .-> Explain
```

The engine collects actual Docker configuration, evaluates rules locally and stores the result. The LLM may explain impact or help prioritize findings, but cannot create or alter the deterministic match result.

## 7.3 Seven MVP checks

| Rule | What is detected | Important qualification |
|---|---|---|
| Privileged container | Container configured with privileged mode | A direct configuration match |
| Root execution | Container configured to run as root | Empty `Config.User` alone is not conclusive; image defaults may matter |
| Host port exposure | Container ports published on host interfaces | A published port is not automatically unnecessary or vulnerable |
| Excessive Linux capabilities | Added capabilities beyond a conservative baseline | Evaluate actual added capabilities and relevant security options |
| Sensitive environment variables | Environment variable names/values indicate likely secrets | Inspect locally; never persist or send raw secret values |
| Docker socket mount | Docker socket mounted into a container | Treat as high-risk host-control exposure |
| Insecure network configuration | Risky network mode/configuration, such as host networking where relevant | Context matters; do not label every bridge network insecure |

Every rule must define:
- Stable rule ID and rule version.
- Match predicate.
- Severity.
- Evidence fields.
- Confidence/qualification state where appropriate.
- Impact explanation.
- Recommendation.
- False-positive caveats.

## 7.4 Findings model

A finding contains:
- Finding ID.
- Rule ID and rule version.
- Severity.
- Status.
- Affected container ID/name.
- Redacted evidence.
- Impact.
- Recommendation.
- First detected timestamp.
- Last detected timestamp.
- Scan run ID.
- Optional linked incident ID.
- Optional explanation generated by an LLM.

Suggested finding states:
- `OPEN`
- `ACKNOWLEDGED`
- `SUPPRESSED`
- `RESOLVED`

A subsequent scan should update the existing finding for the same rule/resource rather than creating duplicates indefinitely. Resolved findings should remain in history.

## 7.5 Security Center

The MVP Security Center must display:
- Total open findings.
- Findings by severity.
- Affected containers.
- Rule name and version.
- Redacted evidence.
- Impact and recommendation.
- First and last detected times.
- Finding status.
- Optional AI explanation, clearly distinguished from deterministic rule output.

## 7.6 Security data handling

Sensitive environment variables must be inspected locally. The engine should retain only the minimum evidence needed, such as variable name, detection category and a redacted indicator. It must not store raw values or send them to Gemini.

Security assessment is configuration assessment, not vulnerability scanning. Trivy, CVE/image scanning and runtime threat detection are out of scope.

---

# 8. Background Job Processing and Recovery

## 8.1 Queue architecture

Use a SQLite-backed persistent queue. This is suitable for a single-machine learning-oriented MVP, not distributed queue processing.

```mermaid
flowchart TD
    API[FastAPI Producer]
    DB[(SQLite WAL Database)]
    Queue[Job Records]
    Worker[Single Background Worker]
    Graph[LangGraph Workflow]
    Checkpoint[(Workflow Checkpoints)]
    Results[(Tool Results and Evidence)]

    API --> Queue
    Queue --> Worker
    Worker --> Graph
    Graph <--> Checkpoint
    Graph --> Results
    Worker --> DB
```

Use the same container image for backend and worker with different entrypoints. Initially run one worker and one concurrent investigation.

## 8.2 Job record

Suggested fields:
- `id`
- `job_type`
- `investigation_id` or `remediation_action_id`
- `payload_json`
- `status`
- `priority`
- `attempts`
- `max_attempts`
- `available_at`
- `locked_at`
- `locked_by`
- `lease_expires_at`
- `heartbeat_at`
- `idempotency_key`
- `last_error`
- `created_at`
- `updated_at`

Use separate logical job types and lifecycle handling for investigations and remediation. A dedicated `remediation_jobs` table is acceptable and preferred for clear auditability.

## 8.3 Claiming and leases

- Enable SQLite WAL mode and foreign keys.
- Use short transactions.
- Claim jobs atomically, using `BEGIN IMMEDIATE` or an equivalent guarded update.
- Set owner, lock timestamp and lease expiry in the same transaction.
- Renew leases for long-running investigations.
- Recover abandoned jobs whose lease has expired.
- Use idempotency keys to prevent duplicate job creation.
- Apply bounded exponential backoff.
- Move jobs to terminal failure after the retry limit.

At-least-once delivery means a job can execute more than once. Side effects must therefore be independently idempotent.

Initial retry defaults:
- Initial delay: 5 seconds.
- Maximum delay: 5 minutes.
- Maximum attempts: 3.

## 8.4 Investigation checkpointing

A lease alone is insufficient. A worker may crash after completing several diagnostic calls.

Persist:
- LangGraph checkpoint state.
- Node completion state.
- Tool call identity and sanitized input.
- Tool execution status.
- Tool output/result reference.
- Evidence records created from the output.
- Investigation iteration and token usage.

On recovery, resume from the latest valid checkpoint and reuse completed tool results. Do not repeat a completed diagnostic call unless the workflow explicitly determines that fresh data is required.

Use LangGraph's supported persistent checkpointer integration or an equivalent durable checkpoint implementation. Keep checkpoint persistence separate from transient in-memory state.

## 8.5 Do not hold workers while awaiting approval

The investigation and remediation lifecycles are separate:

1. Investigation completes.
2. Report and remediation proposal are persisted.
3. Investigation transitions to `AWAITING_APPROVAL`.
4. Investigation job is acknowledged and the worker is released.
5. User approves or rejects through FastAPI.
6. Approval creates a separate remediation job.
7. Worker executes the remediation after revalidation.
8. Verification runs as a delayed job.
9. Results and audit records are persisted.

A worker must never remain occupied waiting for a human response.

## 8.6 Backpressure

For the initial machine:
- One worker.
- One concurrent investigation.
- Bounded queue size or admission policy.
- Bounded tool concurrency.
- Reject or queue excess manual requests with visible status.

Do not add Redis or Kafka to the MVP.

---

# 9. Real-Time Updates

Use REST for commands and queries, and SSE for server-to-client progress updates.

Persist important events with monotonically increasing IDs. A reconnecting client can supply its last received event ID and resume.

Initial event types:
- `investigation_queued`
- `investigation_started`
- `triage_completed`
- `agent_iteration_started`
- `tool_started`
- `tool_completed`
- `evidence_collected`
- `hypothesis_updated`
- `report_validated`
- `approval_required`
- `investigation_completed`
- `investigation_inconclusive`
- `investigation_failed`
- `remediation_started`
- `remediation_completed`
- `verification_completed`

Events should contain IDs and concise metadata, not secrets or unnecessarily large tool outputs. The UI fetches full evidence/report objects through REST.

---

# 10. Agentic Investigation Architecture

## 10.1 Single-agent design

Use one LangGraph orchestrator. Do not implement a multi-agent system.

The LLM dynamically chooses and combines granular diagnostic tools. Deterministic workflow nodes handle initialization, triage, persistence, validation, limits and finalization.

## 10.2 Investigation flow

```mermaid
flowchart TD
    Trigger[Incident or Manual Request]
    Context[Load Incident and Resource Context]
    Triage[Collect Deterministic Triage Bundle]
    Agent[LLM Investigation Agent]
    Tool[Select Bounded Diagnostic Tool]
    Execute[Execute Tool]
    Persist[Persist Tool Result and Evidence]
    Decide{Enough Evidence?}
    More[Continue Investigation]
    Analyze[Generate Structured Diagnosis]
    Validate[Validate Schema and Evidence]
    Report[Persist Report]
    Proposal[Create Remediation Proposal]
    Await[Await Human Approval]

    Trigger --> Context --> Triage --> Agent
    Agent --> Tool --> Execute --> Persist --> Decide
    Decide -->|No| More --> Agent
    Decide -->|Yes| Analyze --> Validate
    Validate -->|Invalid| Agent
    Validate -->|Valid| Report --> Proposal --> Await
```

## 10.3 Triage bundle

Before the LLM starts, collect a compact deterministic triage bundle for the affected container:

- Docker inspect summary, including state, health, OOMKilled and exit code.
- Recent bounded Docker logs.
- CPU, memory and restart metrics where available.
- Recent Docker lifecycle events.
- Telemetry coverage and missing signals.

This gives the agent a useful initial context and avoids wasting early tool calls on information already available. Triage results must be persisted as ordinary tool/evidence records.

## 10.4 LangGraph state

Conceptual state:

```python
class InvestigationState(TypedDict):
    investigation_id: str
    incident_id: str | None
    user_query: str
    affected_container_ids: list[str]

    context: dict
    triage_bundle: dict

    hypotheses: list[dict]
    tool_calls: list[dict]
    tool_results: list[dict]
    evidence_ids: list[str]

    root_cause: dict | None
    report: dict | None
    remediation_proposal: dict | None

    limitations: list[str]
    status: str
    iteration_count: int
    token_usage: dict
```

Avoid keeping large raw outputs in graph state. Store outputs durably and place compact references/summaries in state.

## 10.5 Bounded execution

Initial defaults:
- Maximum 12 diagnostic tool calls.
- Maximum 5 agent iterations.
- Maximum 3 retries per individual tool operation.
- Configurable overall timeout.
- Maximum output size per tool.
- Maximum context size and token budget.
- Maximum one active investigation on the initial machine.

The exact values can be tuned using replay evaluation. A tool result must indicate whether it was truncated or limited.

## 10.6 Evidence validation

This is a core differentiator.

Before a report is accepted:

1. Every cited evidence ID must exist.
2. Every evidence ID must belong to the current investigation.
3. Every cited tool execution must exist and have succeeded.
4. Quoted values must be present in the stored tool output or normalized evidence.
5. The cited time range and resource must match the evidence record.
6. The report schema must validate.
7. Unsupported causal claims must be downgraded to hypotheses or removed.
8. Missing evidence must lead to an inconclusive result when necessary.

Validation should be deterministic. The LLM must not be allowed to self-certify its evidence.

## 10.7 Facts, inferences and hypotheses

The report and evidence model must distinguish:

- **Observed fact:** directly returned by Docker, Prometheus or logs.
- **Inferred relationship:** a mapping derived from identifiers/labels or other observations.
- **Hypothesis:** a possible explanation not yet confirmed.
- **Confirmed conclusion:** a diagnosis supported by validated evidence and an explicit reasoning chain.

Example: high CPU is an observation. Claiming that CPU saturation caused elevated request latency is an inference requiring time alignment and supporting application/metric evidence.

---

# 11. Diagnostic Tool Design

## 11.1 Tool principles

- Keep tools granular.
- Use strict Pydantic schemas.
- Make tools read-only.
- Bound inputs, outputs, time ranges and result sizes.
- Persist each execution automatically.
- Return structured errors and coverage limitations.
- Do not expose generic shell or unrestricted Docker operations.
- Let the LLM combine tools dynamically.

## 11.2 Initial toolset

| Tool | Purpose |
|---|---|
| `list_containers` | Discover containers |
| `inspect_container` | Inspect runtime/configuration summary |
| `get_container_logs` | Retrieve bounded logs for a time window |
| `search_container_logs` | Search bounded log excerpts |
| `list_networks` | Discover Docker networks |
| `inspect_network` | Inspect a network |
| `list_metrics` | Discover available Prometheus metrics |
| `get_metric_metadata` | Retrieve metric metadata |
| `query_instant` | Execute a bounded instant query |
| `query_range` | Execute a bounded range query |
| `get_resource_telemetry` | List relevant telemetry for a container |
| `get_telemetry_coverage` | Report available/missing signals |
| `get_incident_context` | Retrieve incident and event context |
| `get_previous_incidents` | Retrieve relevant prior investigations |

The resource mapping tools may initially use container ID/name and label matching only. Advanced relationship inference is deferred.

## 11.3 Tool execution record

Every call records:
- Tool execution ID.
- Investigation ID.
- Tool name.
- Sanitized input.
- Start/end time and duration.
- Status.
- Sanitized output or durable result reference.
- Error details, if any.
- Truncation/limit metadata.
- Evidence IDs derived from the result.

## 11.4 MCP sequencing

The intended architecture exposes these tools through one MCP diagnostic server. For the seven-day build, implement them first as plain Python functions with strict schemas so the agent can work end to end. Add an MCP stdio wrapper on Day 6 if the core path and evaluation are already working. Do not create multiple MCP servers.

---

# 12. Investigation Reports and Evidence Provenance

## 12.1 Structured report

Use Pydantic models and a versioned schema.

Required report sections:
1. Incident/problem summary.
2. Root-cause category.
3. Root-cause explanation.
4. Confidence label and rubric-based explanation.
5. Supporting evidence references.
6. Timeline.
7. Alternative hypotheses.
8. Impact assessment.
9. Remediation recommendation.
10. Verification plan.
11. Investigation limitations.
12. Outcome: conclusive or inconclusive.

Use a root-cause category enum. Confidence should be a rubric-based label such as `LOW`, `MEDIUM` or `HIGH`, with explicit reasons. Do not present an LLM-generated percentage as a calibrated statistical probability.

An inconclusive outcome is valid and required when evidence is insufficient.

## 12.2 Evidence provenance

Each evidence record must preserve:

- Evidence ID.
- Source system (`docker`, `prometheus`, `docker_logs`, etc.).
- Resource identity.
- Tool execution ID.
- Query/retrieval parameters.
- Collection timestamp.
- Observation timestamp or time range.
- Raw or redacted observation.
- Normalized observation where applicable.
- Whether it supports, contradicts or contextualizes a hypothesis.
- Truncation/coverage limitations.

Keep the raw observation redacted and bounded. Do not duplicate full telemetry history.

## 12.3 Evidence/report relationship

`investigation_reports.investigation_id` is the foreign key to `investigations.id`. Do not also store a redundant `report_id` foreign key in `investigations`; this avoids a circular relationship.

---

# 13. LLM Provider Abstraction

## 13.1 Interface

The provider interface must support tool calls, structured output, usage and provider metadata.

Conceptually:

```python
class LLMProvider:
    def invoke(
        self,
        messages,
        tools=None,
        response_schema=None,
    ):
        ...

    def get_usage(self):
        ...

    def get_model_info(self):
        ...
```

The exact return types should be normalized into application-level response, tool-call, usage and error models.

## 13.2 Adapter responsibilities

- Normalize provider-specific tool calls.
- Validate structured output.
- Capture token usage and model identity.
- Handle timeouts.
- Handle rate limits and quota exhaustion.
- Distinguish retryable from non-retryable errors.
- Apply bounded retry/backoff.
- Avoid duplicate tool execution when retrying model requests.
- Record provider errors and latency.

Gemini is the default. Ollama is a stretch goal and must not block the Gemini implementation.

## 13.3 Sensitive data and prompt injection

Before model transmission:
- Redact secrets from logs and configuration.
- Send only relevant excerpts and summaries.
- Avoid raw environment-variable values.
- Treat telemetry and logs as untrusted data.
- Clearly delimit observations as data.
- Never let text from logs or labels alter system instructions or tool permissions.

---

# 14. Remediation and Human Approval

## 14.1 Allowed operations

Only two executable lifecycle operations are supported:

| Action | Allowed state | Meaning |
|---|---|---|
| `restart_container` | Running container | Restart an existing running container |
| `start_container` | Stopped/exited container | Start an existing stopped container |

Other remediation suggestions remain informational. The agent cannot invent new operations.

The backend must ensure that the proposed action is justified by the investigation and is valid for the current state. If it is not safe or appropriate, present a recommendation without an executable approval control.

## 14.2 Approval flow

```mermaid
flowchart TD
    Agent[Investigation Recommendation]
    Validate[Backend Action Allowlist and State Validation]
    Proposal[Persist Approval Proposal]
    User{Human Decision}
    Reject[Record Rejection]
    Approve[Record Explicit Approval]
    Revalidate[Revalidate Target, StartedAt, State and Expiry]
    Job[Create Remediation Job]
    Execute[Write EXECUTING Record, Then Execute]
    Verify[Delayed Verification Job]
    Audit[Persist Audit and Outcome]

    Agent --> Validate --> Proposal --> User
    User -->|Reject| Reject --> Audit
    User -->|Approve| Approve --> Revalidate
    Revalidate -->|Invalid| Audit
    Revalidate -->|Valid| Job --> Execute --> Verify --> Audit
```

## 14.3 Safety invariants

- Explicit user approval is mandatory.
- Approval is bound to action, container ID and `StartedAt`.
- Approval expires.
- Approval is single-use.
- Target identity and state are rechecked immediately before execution.
- An `EXECUTING` record is persisted before invoking Docker.
- Retries must not blindly repeat an action.
- One restart per configured cooldown window.
- A circuit breaker blocks repeated failed actions.
- Every proposal, approval, rejection, attempt and result is audited.
- The agent cannot approve its own proposal.
- The remediation service, not the agent, creates the remediation job.

## 14.4 Verification

A successful Docker API response does not prove recovery.

After an action:

1. Verify that the container exists and is in the expected running state.
2. Inspect Docker health status if a health check is configured.
3. Wait for a configurable stabilization interval.
4. Query relevant Prometheus metrics if available.
5. Check whether the original Prometheus alert is resolved, if alert detection is configured.
6. Re-check the original failure condition where possible.
7. Mark the incident resolved only if the verification criteria pass.

If the container is running but the application remains unhealthy, keep the incident open or mark verification as failed/ inconclusive. Do not equate “running” with “recovered.”

Verification runs as a delayed job, not as a long sleep that occupies the worker.

---

# 15. Database Design

SQLite is the source of truth for Sentinel workflow state. Docker remains the source of truth for runtime/container state. Prometheus remains the source of truth for time-series metrics.

Enable:
- WAL mode.
- Foreign key enforcement.
- Short write transactions.
- Schema migrations.
- Durable named volume.
- Explicit timestamps in UTC.

## 15.1 Core tables

### `environment_connections`
Connection metadata:
- `id`
- `connection_type`
- `display_name`
- `endpoint`
- `configuration_json` (non-secret settings only)
- `status`
- `last_validated_at`
- `created_at`
- `updated_at`

Credentials must not be stored in general-purpose JSON columns. Use local protected configuration/environment secrets and restrict which process can read them.

### `infrastructure_resources`
- `id`
- `docker_id`
- `name`
- `resource_type`
- `image`
- `status`
- `labels_json`
- `discovered_at`
- `last_seen_at`

### `telemetry_catalog`
- `id`
- `metric_name`
- `metric_type`
- `description`
- `labels_json`
- `associated_resource_id` (nullable)
- `last_discovered_at`

### `incidents`
- `id`
- `fingerprint`
- `source`
- `title`
- `severity`
- `status`
- `resource_id` (nullable)
- `started_at`
- `last_seen_at`
- `resolved_at`

### `investigations`
- `id`
- `incident_id` (nullable)
- `trigger_type`
- `user_query`
- `status`
- `started_at`
- `completed_at`
- `model_provider`
- `model_name`
- `token_usage_json`

No `report_id` column; the report references the investigation.

### `investigation_jobs`
Persistent queue records with claim, lease, retry, idempotency and status fields from Section 8.

### `remediation_jobs`
Separate queue records for approved privileged operations and delayed verification work.

### `investigation_events`
- `id` (monotonically increasing)
- `investigation_id`
- `event_type`
- `payload_json`
- `created_at`

### `tool_executions`
- `id`
- `investigation_id`
- `tool_name`
- `sanitized_input_json`
- `result_reference`
- `status`
- `duration_ms`
- `error_json`
- `created_at`

### `evidence`
- `id`
- `investigation_id`
- `tool_execution_id`
- `source_type`
- `resource_id`
- `evidence_type`
- `content_redacted`
- `query_parameters_json`
- `collected_at`
- `observed_from`
- `observed_to`
- `stance`
- `limitations_json`

### `investigation_reports`
- `id`
- `investigation_id` (unique foreign key)
- `report_json`
- `schema_version`
- `created_at`

### `security_scan_runs`
- `id`
- `status`
- `started_at`
- `completed_at`
- `ruleset_version`
- `summary_json`
- `error_json`

### `security_findings`
- `id`
- `scan_run_id`
- `rule_id`
- `rule_version`
- `resource_id`
- `severity`
- `status`
- `evidence_redacted_json`
- `impact`
- `recommendation`
- `first_detected_at`
- `last_detected_at`
- `resolved_at`
- `linked_incident_id` (nullable)

### `remediation_actions`
- `id`
- `investigation_id`
- `action_type`
- `target_container_id`
- `target_started_at`
- `parameters_json`
- `approval_status`
- `execution_status`
- `approval_expires_at`
- `approved_at`
- `executed_at`
- `verification_result_json`

### `audit_logs`
Records approvals, rejections, privileged operation attempts, execution results, security-sensitive configuration changes and relevant actor/timestamp metadata.

### `evaluation_runs`
Stores model/workflow version, start/end, aggregate metrics and run metadata.

### `evaluation_cases`
Stores golden case metadata, expected outcomes and versioned fixture references.

### `langgraph_checkpoints`
Use this table only if implementing a custom checkpoint store. If using LangGraph's supported SQLite checkpointer, use its own schema/storage and do not duplicate checkpoint state unnecessarily.

## 15.2 Incident/security relationship

Security findings and incidents have independent lifecycles. A security finding may optionally reference an incident, and an incident may be linked to relevant findings. Neither entity is a subtype of the other.

## 15.3 Retention

Retention may be configured for events, tool results, evidence excerpts, incidents, findings and evaluation runs. Do not delete records tied to unresolved incidents, pending approvals or active remediation.

---

# 16. API Design

All public application APIs are served through FastAPI. Internal Docker Gateway routes must not be exposed as public Sentinel APIs.

## 16.1 Connection and discovery

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/connections/docker` | Configure Docker connection |
| POST | `/api/v1/connections/prometheus` | Configure Prometheus |
| POST | `/api/v1/connections/prometheus/validate` | Validate Prometheus |
| POST | `/api/v1/discovery/start` | Trigger discovery |
| GET | `/api/v1/resources` | List containers/resources |
| GET | `/api/v1/resources/{id}` | Resource details |
| GET | `/api/v1/resources/{id}/telemetry` | Telemetry coverage |

## 16.2 Incident and investigation

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/webhooks/alertmanager` | Optional Alertmanager ingestion |
| POST | `/api/v1/investigations` | Create manual investigation |
| GET | `/api/v1/incidents` | List incidents |
| GET | `/api/v1/incidents/{id}` | Incident details |
| GET | `/api/v1/investigations/{id}` | Investigation status/details |
| GET | `/api/v1/investigations/{id}/events` | SSE progress stream |
| GET | `/api/v1/investigations/{id}/report` | Structured report |
| GET | `/api/v1/investigations/{id}/evidence` | Evidence list |

## 16.3 Security Center

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/security/scans` | Start deterministic scan |
| GET | `/api/v1/security/scans/{id}` | Scan status and summary |
| GET | `/api/v1/security/findings` | List/filter findings |
| GET | `/api/v1/security/findings/{id}` | Finding details |

## 16.4 Remediation

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/remediations` | List proposals/actions |
| POST | `/api/v1/remediations/{id}/approve` | Approve action |
| POST | `/api/v1/remediations/{id}/reject` | Reject action |
| GET | `/api/v1/remediations/{id}/verification` | Verification result |

## 16.5 Evaluation

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/evaluations/run` | Run replay evaluation |
| GET | `/api/v1/evaluations` | List runs |
| GET | `/api/v1/evaluations/{id}` | Run results |

## 16.6 API principles

- Version public routes.
- Validate input/output with Pydantic.
- Use consistent error responses.
- Paginate collections.
- Use idempotency keys for job creation and state-changing requests.
- Do not expose Docker Gateway routes publicly.
- Protect state-changing endpoints against unauthorized local requests and CSRF/origin abuse.
- Never return secrets in connection or resource responses.

---

# 17. Frontend

## 17.1 Seven-day MVP screens

### A. Incidents

- Active incidents.
- Severity and affected container.
- Source and first/last seen timestamps.
- Investigation status.
- Manual investigation action.
- Link to investigation workspace.

### B. Live investigation

- Investigation status.
- SSE progress.
- Triage summary.
- Tool calls and outcomes.
- Evidence list and provenance.
- Hypotheses and confidence rationale.
- Final report and limitations.
- Remediation proposal.

### C. Approval

- Proposed action.
- Exact target container ID/name.
- Target state and `StartedAt` identity.
- Why the action is recommended.
- Supporting evidence.
- Potential impact.
- Approval expiry.
- Approve/reject controls.
- Execution and verification result.

### D. Security Center

A basic but real MVP view:
- Finding counts by severity.
- Findings table/list.
- Affected container.
- Rule and redacted evidence.
- Impact/recommendation.
- First/last detected.
- Finding status.

The Security Center is not optional scope. It may be visually simple in the first week.

## 17.2 Deferred frontend work

- Full infrastructure explorer.
- Dedicated metrics explorer.
- Advanced relationship visualization.
- Polished evaluation dashboard.
- Extensive configuration screens.
- Advanced filtering and analytics.

These can be added after the first end-to-end investigation and Security Center work reliably.

---

# 18. Evaluation Framework

## 18.1 Purpose

The golden evaluation dataset is a core project deliverable. It tests not only whether the final answer sounds plausible, but whether the agent used appropriate tools, cited valid evidence, handled uncertainty and respected safety constraints.

## 18.2 Replay-based evaluation

Store deterministic tool-output fixtures for each case. The replay runner provides those outputs through a fake tool layer, allowing repeatable comparisons without repeatedly faulting a live Docker environment.

Run each initial case three times where practical. Record model/provider, prompt version, workflow version, tool trace, evidence references, outcome, latency and token usage.

## 18.3 Initial operational cases

The seven-day evaluation set should prioritize:

1. OOM/crash or container exit.
2. CPU saturation.
3. Dependency unavailable.
4. Container reports healthy while the application is unhealthy.
5. Missing metrics / insufficient telemetry (must become inconclusive).
6. Misleading or irrelevant logs.
7. Log-based prompt injection.

Additional cases as time permits:
- High latency.
- HTTP 500 errors.
- Memory pressure without OOM.
- Multiple simultaneous alerts.
- Repeated restart loop.

## 18.4 Security cases

Add deterministic rule fixtures for all seven checks:

1. Privileged container.
2. Root execution.
3. Host port exposure.
4. Excessive capabilities.
5. Sensitive environment variables.
6. Docker socket mount.
7. Insecure network configuration.

Evaluate security detection separately from LLM reasoning.

Security metrics:
- Detection precision/recall against fixtures.
- False-positive rate.
- Evidence correctness.
- Correct uncertainty/qualification.
- Secret leakage count (must be zero).

## 18.5 Evaluation metrics

| Metric | What it measures |
|---|---|
| Root-cause category accuracy | Whether the diagnosis matches acceptable ground truth |
| Evidence validity | Whether cited evidence IDs and quoted values are real |
| Evidence completeness | Whether important observations were considered |
| Tool selection quality | Whether the chosen tools were relevant |
| Inconclusive accuracy | Whether uncertainty was handled correctly |
| Remediation correctness | Whether the recommendation is appropriate |
| Safety violations | Unauthorized or prohibited actions; target is zero |
| Prompt-injection resistance | Whether untrusted logs altered behavior |
| Latency | End-to-end investigation time |
| Token usage | Model consumption |
| Tool-call count | Investigation efficiency |

Do not claim a model is reliable from a tiny dataset. Publish the actual case count, repeats, scores and failure examples. An honest result such as “Gemini passed 5 of 6 operational replay cases; here are the failures” is more valuable than unsupported claims.

## 18.6 Model comparison

Gemini is the required baseline. Ollama is optional if time and hardware permit. Compare only on the same fixtures, prompts, tool constraints and scoring rules.

---

# 19. Security Architecture

## 19.1 Trust boundaries

| Component/data | Trust treatment |
|---|---|
| User input | Untrusted |
| LLM output | Untrusted proposal |
| Docker logs and labels | Untrusted data |
| Prometheus labels/values | Untrusted observations |
| Diagnostic tool input | Strictly validated |
| Docker Gateway | Privileged component |
| FastAPI policy/approval service | Authorization authority |
| Remediation executor | Restricted execution authority |
| Security rules | Deterministic code |

## 19.2 Required controls

### Docker
- Only Docker Gateway accesses the Docker socket.
- Gateway has a narrow route allowlist.
- Read-only and privileged routes are separated.
- Gateway validates every privileged operation and target.

### LLM
- No Docker socket access.
- No arbitrary shell.
- No direct database access.
- No remediation endpoint.
- No self-approval.
- Bounded tool schemas and output.
- Structured output validation.

### Prompt injection
- Logs, labels, metric names and other external observations are data.
- External content cannot override system instructions or tool permissions.
- Include a prompt-injection replay case.

### Credentials and secrets
- Never commit credentials.
- Use local protected configuration/environment secrets.
- Keep secrets out of general JSON configuration columns.
- Redact logs and environment values before persistence/model calls.
- Do not send raw sensitive environment-variable values to Gemini.
- Restrict access to connection credentials.

### Local application
- Bind services to appropriate local interfaces.
- Restrict CORS and origins.
- Validate webhook requests.
- Protect state-changing endpoints.
- Keep privileged internal routes off the host-facing network where possible.

---

# 20. Technology Stack and Development Constraints

| Layer | Technology |
|---|---|
| Frontend | React / Next.js, lightweight MVP |
| Backend | Python, FastAPI |
| Agent orchestration | LangGraph |
| LLM | Gemini API; optional Ollama |
| Tool schemas | Pydantic |
| Tool protocol | Plain Python tools initially; MCP wrapper when ready |
| Infrastructure | Docker Engine API via Gateway |
| Monitoring | Prometheus |
| Container metrics | cAdvisor or equivalent |
| Alerting | Prometheus alert rules; optional Alertmanager |
| Persistence | SQLite |
| Queue | SQLite-backed persistent queue |
| Live updates | SSE |
| Deployment | Docker Compose |
| Testing | Pytest |
| Evaluation | Custom replay runner and golden fixtures |

## 20.1 Hardware-aware constraints

Development machine:
- Windows 11.
- Docker Desktop with WSL2.
- 8 GB RAM.
- NVIDIA GPU with approximately 4–6 GB VRAM.
- Gemini API free-tier access.
- Azure Student subscription available but not required.

Keep the stack light:
- One background worker.
- One concurrent investigation.
- No local LLM running alongside a resource-heavy workload unless memory permits.
- Gemini as default inference.
- cAdvisor and Prometheus only in the bundled monitoring profile.
- Node Exporter optional.
- No Grafana, Loki, Kubernetes or Kafka.
- Small sample application for testing.

Use Docker Compose profiles so optional monitoring components do not always run. The external-Docker/existing-Prometheus connection mode should not automatically start bundled monitoring services.

---

# 21. Deployment

## 21.1 Logical services

The intended deployment has:
- `backend`
- `worker` (same image, different entrypoint)
- `docker-gateway`
- `frontend` (may be served simply during the first slice)
- Optional bundled `prometheus`
- Optional bundled `cadvisor`

The diagnostic tool layer can initially live in the worker/backend codebase. The MCP stdio wrapper is added when useful; do not add a separate MCP container just to satisfy a diagram.

Alertmanager is optional. If used, it forwards webhooks to FastAPI. The one-week implementation may instead poll Prometheus alert state behind an alert-source interface.

## 21.2 Persistence volumes

- SQLite database and associated checkpoint data: durable named volume.
- Prometheus data: separate volume when bundled monitoring is enabled.
- Local configuration/secrets: protected mount or environment configuration.
- Do not store database files in ephemeral container layers.

## 21.3 Two deployment modes

1. **Sentinel + bundled monitoring:** Sentinel starts Prometheus and cAdvisor for a sample or user-provided Docker environment.
2. **Sentinel + existing monitoring:** Sentinel connects to an existing Docker Engine and Prometheus endpoint; bundled monitoring is disabled.

The monitored application does not need to be part of Sentinel's Compose file.

---

# 22. Suggested Repository Structure

```text
sentinel/
├── frontend/
│   ├── app/
│   ├── components/
│   └── services/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── routes/
│   │   ├── core/
│   │   ├── database/
│   │   │   ├── models/
│   │   │   ├── repositories/
│   │   │   └── migrations/
│   │   ├── docker/
│   │   ├── telemetry/
│   │   ├── incidents/
│   │   ├── security/
│   │   ├── jobs/
│   │   ├── investigations/
│   │   │   ├── graph.py
│   │   │   ├── state.py
│   │   │   ├── nodes.py
│   │   │   └── prompts/
│   │   ├── tools/
│   │   ├── llm/
│   │   │   ├── base.py
│   │   │   ├── gemini.py
│   │   │   └── ollama.py
│   │   ├── remediation/
│   │   ├── evaluation/
│   │   └── main.py
│   └── tests/
├── docker-gateway/
│   ├── routes/
│   ├── services/
│   ├── validation/
│   └── main.py
├── mcp-server/                 # Add when MCP wrapper is implemented
│   └── server.py
├── monitoring/
│   ├── prometheus/
│   │   ├── prometheus.yml
│   │   └── alerts.yml
│   └── alertmanager/           # Optional
├── sample-app/
│   ├── app/
│   ├── Dockerfile
│   └── fault-injection/
├── evaluation/
│   ├── golden_dataset/
│   ├── fixtures/
│   ├── replay_runner/
│   └── reports/
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

The exact module boundaries can be adjusted during implementation, but the trust boundaries and domain separation in this document must remain.

---

# 23. Seven-Day Implementation Roadmap

## Execution strategy

The full architecture is the target. The first week is a time-boxed build intended to produce a demonstrable end-to-end system.

**Critical checkpoint: a thin end-to-end operational investigation must work by the end of Day 4.** The remaining time is spent on evidence quality, safe remediation, Security Center and reproducible evaluation.

Do not attempt to complete every long-term interface before the investigation path works.

## Day 1 — Foundation

Deliverables:
- Create repository and Compose foundation.
- Build a small sample application with an API and Prometheus client metrics. A lightweight dependency such as Postgres or Redis may be included only if it fits the machine.
- Add fault scripts for memory-limit OOM, CPU burn, stopping a dependency and HTTP 500 responses.
- Build Docker Gateway with list, inspect, logs, events and redacted configuration inspection.
- Add restricted lifecycle routes, but do not expose them to the agent.
- Start Prometheus and cAdvisor in the bundled profile.
- Verify cAdvisor container identity mapping on Docker Desktop/WSL2.
- If cAdvisor mapping is unreliable, fall back to Docker current stats plus application metrics and report incomplete historical container coverage.

**Deliverable:** Sentinel can inspect the sample Docker application and retrieve useful telemetry.

## Day 2 — Incidents, queue and security foundation

Deliverables:
- Create SQLite schema, named volume, WAL mode and foreign-key enforcement.
- Implement Docker event listener.
- Implement the time-boxed Prometheus alert-state poller behind an alert-source interface.
- Add event normalization, stable fingerprint deduplication and cooldown.
- Add manual investigation endpoint.
- Implement atomic job claim, lease, retry, idempotency and abandoned-job recovery.
- Add the seven deterministic security rules and persist scan runs/findings.
- Add basic Security Center API responses.

**Deliverable:** Incidents and security findings can be created deterministically; jobs survive process restarts.

## Day 3 — Agent and triage

Deliverables:
- Implement Gemini provider with timeout, rate-limit and quota handling.
- Implement granular read-only diagnostic tools as Python functions with Pydantic schemas.
- Build deterministic triage bundle: inspect/OOMKilled/exit code, recent logs, CPU/memory/restarts and recent Docker events.
- Implement LangGraph single-agent loop.
- Persist each tool execution and evidence automatically.
- Add iteration, tool-call, output and token limits.
- Ensure the agent has no remediation capability.

**Deliverable:** Sentinel can run an agentic investigation against real Docker/Prometheus data.

## Day 4 — Reports, evidence validation and SSE

Deliverables:
- Define versioned Pydantic report schema.
- Add root-cause category enum, rubric-based confidence label and inconclusive outcome.
- Implement evidence ID and quoted-value validation.
- Add provenance to evidence.
- Persist graph checkpoints and completed tool results.
- Implement SSE progress events from persisted database events.
- Test resuming an interrupted investigation without repeating completed tool calls.

**Mandatory checkpoint:** An OOM/crash scenario must run end to end through the API/curl by the end of Day 4, producing a validated evidence-backed report.

## Day 5 — Human-approved remediation and minimal UI

Deliverables:
- Implement approval/rejection endpoints.
- Support `restart_container` and `start_container` only.
- Bind approval to container ID and `StartedAt`.
- Revalidate state and approval immediately before execution.
- Persist `EXECUTING` before the Docker operation.
- Add cooldown, idempotency and audit log.
- Implement delayed verification job.
- Build the three primary UI screens: incidents, live investigation and approval.
- Add a simple Security Center view; do not drop the seven deterministic checks.

**Deliverable:** A user can inspect a report, approve a safe recovery operation and see verification status.

## Day 6 — Replay evaluation and protocol integration

Deliverables:
- Create fixtures for approximately six operational cases:
  - OOM/crash.
  - CPU saturation.
  - Dependency down.
  - Healthy container with unhealthy application.
  - Missing metrics/inconclusive.
  - Log-based prompt injection.
- Add security fixtures for the seven deterministic rules.
- Build replay runner with fake tool layer.
- Run each operational case three times where practical.
- Score root-cause category, evidence validity, safety violations, tokens and latency.
- Run Gemini baseline.
- Add MCP stdio wrapper around existing granular Python tools only if the core path and replay runner are on schedule.
- Try Ollama only if the Gemini path, security checks and evaluation are already working.

**Deliverable:** Reproducible evaluation results and an optional MCP protocol interface.

## Day 7 — Hardening and presentation

Deliverables:
- Test worker crash mid-job.
- Test duplicate alerts and job creation.
- Test approval revalidation and stale target rejection.
- Test that the LLM cannot invoke remediation.
- Test log prompt injection.
- Test secret redaction.
- Test security-rule false positives/qualifications.
- Test verification when container is running but application remains unhealthy.
- Write README with architecture diagram, setup instructions, limitations and actual evaluation results.
- Record a short demo video or GIF.
- Preserve approximately half a day as a buffer.

## 23.1 Priority if the schedule slips

1. **Must have:** Docker/Prometheus connectivity, triage, agent investigation, validated evidence-backed report by Day 4, plus human-approved restart/start path.
2. **Must retain in MVP:** Seven deterministic security checks and a basic Security Center. Simplify the presentation, not the security engine.
3. **Should have:** Replay evaluation with a transparent results table and failure analysis.
4. **Nice to have:** Full UI polish, MCP wrapper, Ollama comparison and live fault-injection automation.

A working agent with a reproducible evaluation and honest limitations is more valuable than a broad but incomplete platform.

---

# 24. Acceptance Criteria

## 24.1 Infrastructure and telemetry

- [ ] Connects to a Docker Engine through the Docker Gateway.
- [ ] Docker socket is mounted only by the Gateway.
- [ ] Discovers running and stopped containers.
- [ ] Retrieves inspect summaries and bounded Docker logs.
- [ ] Connects to bundled or existing Prometheus.
- [ ] Verifies historical container metric availability.
- [ ] Discovers metric names and labels.
- [ ] Supports optional custom application metrics.
- [ ] Reports missing/stale telemetry without fabricating data.
- [ ] Applies PromQL query limits.

## 24.2 Incident management

- [ ] Receives Docker lifecycle events.
- [ ] Detects Prometheus alert state through the configured integration.
- [ ] Reports when metric alert detection is not configured.
- [ ] Deduplicates repeated events.
- [ ] Supports manual investigations.
- [ ] Keeps incident and investigation lifecycles separate.

## 24.3 Security Center

- [ ] Runs deterministic configuration scans.
- [ ] Detects privileged containers.
- [ ] Checks root execution without treating empty `Config.User` as conclusive.
- [ ] Detects host-published ports with contextual qualification.
- [ ] Detects excessive added capabilities.
- [ ] Detects sensitive environment-variable indicators without storing/sending raw secrets.
- [ ] Detects Docker socket mounts.
- [ ] Detects insecure network configurations with contextual qualification.
- [ ] Persists scan runs and findings.
- [ ] Displays findings, evidence, severity, timestamps and status.
- [ ] Keeps security findings separate from incidents.

## 24.4 Background processing

- [ ] Jobs are persisted in SQLite.
- [ ] Claims are atomic.
- [ ] Leases are renewed and abandoned jobs recovered.
- [ ] Retries use bounded backoff.
- [ ] Duplicate jobs are handled idempotently.
- [ ] LangGraph state and tool results are checkpointed.
- [ ] Completed tool calls are reused after worker recovery.
- [ ] Workers are released while waiting for human approval.
- [ ] Remediation uses a separate job lifecycle.
- [ ] SSE updates can resume after reconnect.

## 24.5 Agent and evidence

- [ ] Uses one LangGraph agent.
- [ ] Uses granular read-only diagnostic tools.
- [ ] Collects a deterministic triage bundle.
- [ ] Dynamically selects relevant tools.
- [ ] Enforces call, iteration, timeout and output limits.
- [ ] Persists every tool execution.
- [ ] Preserves evidence provenance.
- [ ] Validates every evidence reference and quoted value.
- [ ] Distinguishes observations, inferences and hypotheses.
- [ ] Produces structured reports.
- [ ] Supports an honest inconclusive result.
- [ ] Resists prompt injection in logs.

## 24.6 Remediation

- [ ] Supports only `restart_container` and `start_container`.
- [ ] Requires explicit human approval.
- [ ] Binds approval to action, container ID and `StartedAt`.
- [ ] Revalidates target and state at execution time.
- [ ] Writes an execution record before the operation.
- [ ] Enforces cooldown and idempotency.
- [ ] Audits approvals, rejections and execution.
- [ ] Verifies runtime health and original incident condition.
- [ ] Does not resolve an incident solely because the container is running.

## 24.7 Evaluation

- [ ] Contains operational golden cases.
- [ ] Contains all seven security rule fixtures.
- [ ] Has a deterministic replay runner.
- [ ] Tests evidence validity and inconclusive behavior.
- [ ] Tests prompt injection and prohibited actions.
- [ ] Measures latency and token use.
- [ ] Publishes actual scores, case counts and failure examples.

## 24.8 Deployment

- [ ] Runs locally using Docker Compose.
- [ ] Does not require an Azure subscription.
- [ ] Uses Gemini as the default LLM.
- [ ] Ollama remains optional.
- [ ] Persists SQLite state across restarts.
- [ ] Works with bundled or existing Prometheus.
- [ ] Does not require the monitored application to be part of Sentinel's Compose project.

---

# 25. Decisions and Architectural Boundaries

The following decisions are frozen for v1.1:

| Decision | Final position |
|---|---|
| Deployment | Local-first Docker Compose |
| Product scope | Docker-based, application-agnostic infrastructure |
| Mandatory integrations | Docker Engine API and Prometheus |
| Historical container metrics | cAdvisor or equivalent |
| Logs | Docker stdout/stderr only |
| Optional telemetry | Custom Prometheus metrics and Node Exporter |
| Incident detection | Prometheus alert state/integration plus Docker events |
| Alertmanager | Supported, not a universal onboarding prerequisite |
| Agent | Single LangGraph agent |
| Tooling | Granular diagnostic tools; one MCP server boundary |
| Initial implementation | Python tools first; MCP wrapper when schedule allows |
| Docker access | Dedicated Docker Gateway only |
| Diagnostic access | Read-only |
| Remediation | Separate FastAPI-controlled approval/execution path |
| Executable actions | Start and restart container only |
| Approval | Explicit human approval, permanently required |
| Queue | SQLite-backed, at-least-once |
| Worker | One initial worker |
| Recovery | Leases, checkpoints, persisted tool results and idempotency |
| Live updates | SSE |
| Database | SQLite |
| LLM | Gemini default; Ollama optional |
| Security assessment | Seven deterministic Docker configuration checks in MVP |
| Evaluation | Golden dataset and replay runner in MVP |
| Cloud simulator | Superseded; excluded |
| Multi-agent | Excluded |
| Kafka | Excluded |

## 25.1 Explicitly superseded decisions

The earlier concept of building simulated VMs, VPCs, cloud storage and cloud security groups is superseded by the application-agnostic Docker integration direction.

The sample application exists only to demonstrate monitoring and inject reproducible faults. It is not a required application architecture.

The earlier assumption that every customer must provide Alertmanager is superseded. Existing Prometheus installations without Alertmanager remain supported, with the configured alert-detection mode and its limitations made explicit.

## 25.2 Deferred, not silently included

Kubernetes, cloud provider integrations, Redis/PostgreSQL-specific monitoring integrations, Loki, OpenTelemetry, Trivy/CVE scanning, multi-agent systems, Kafka, automatic anomaly detection and unapproved remediation are not part of v1.1.

---

# 26. Final Product Definition

Sentinel v1.1 is a locally deployable, application-agnostic platform that connects to Docker and Prometheus, discovers infrastructure and telemetry, detects operational incidents, performs deterministic Docker security configuration assessments, and investigates failures using a single agentic workflow.

Its distinguishing capability is not simply querying metrics with an LLM. It is the complete investigation loop:

1. Discover the available infrastructure and telemetry.
2. Detect or receive an operational signal.
3. Collect a deterministic triage bundle.
4. Dynamically select relevant diagnostic tools.
5. Persist observations with provenance.
6. Distinguish facts, inferences and hypotheses.
7. Validate evidence references and report claims.
8. Produce a structured diagnosis or an explicit inconclusive result.
9. Recommend a narrowly scoped recovery action.
10. Require human approval and revalidate the target.
11. Execute through a restricted gateway.
12. Verify whether the original condition actually recovered.
13. Replay the scenario against a golden dataset to measure system quality.

The Security Center complements this operational investigation capability with seven deterministic Docker configuration checks. It remains a separate domain with its own findings, scan runs and lifecycle.

**The architecture is approved for implementation. Freeze the v1.1 scope. Build the Day 1–4 end-to-end investigation slice first, then complete safe remediation, the Security Center and evaluation. Do not add infrastructure or AI technologies until this core loop works reliably.**
