# Sentinel — 5-Day Implementation Plan

## Objective

Build a working, local-first Sentinel MVP in five intensive days. Sentinel should connect to a Docker-based application, collect mandatory Docker and Prometheus telemetry, detect incidents, investigate them using a single LLM agent, produce evidence-backed reports, support human-approved remediation, and provide a basic UI and evaluation suite.

The target end-to-end demonstration is:

> A Docker application fails → Sentinel detects the issue → the agent investigates real Docker and Prometheus data → evidence is validated → Sentinel presents a diagnosis → a human approves a recovery action → Sentinel executes and verifies the action.

The MVP should also include the seven deterministic Docker security checks and a repeatable golden evaluation set.

---

# Day 1 — Infrastructure Foundation

**Goal:** Get a sample Docker application running and make Docker and Prometheus data accessible to Sentinel.

## Tasks

### 1. Set up the repository and services
- Create the repository structure for the backend, frontend, Docker Gateway, sample application, and deployment configuration.
- Set up the Python backend with FastAPI.
- Create the initial Docker Compose configuration.
- Add environment-based configuration and a basic health endpoint.

### 2. Build the sample application
- Create a small instrumented application with:
  - `/health`
  - `/metrics`
  - `/api/request`
  - `/api/error`
- Add fault-injection mechanisms for:
  - OOM / memory exhaustion
  - CPU saturation
  - Dependency failure
  - HTTP 500 errors

### 3. Implement the Docker Gateway
The Gateway should be the only component with access to the Docker socket.

Implement endpoints or equivalent service methods for:
- Listing containers
- Inspecting a container
- Fetching container logs
- Reading Docker events
- Listing networks
- Reading redacted container configuration
- Restricted `start_container` and `restart_container` operations

Keep privileged operations separate from the agent's read-only diagnostic interface.

### 4. Set up Prometheus and container metrics
- Add Prometheus to Docker Compose.
- Configure scraping for the sample application.
- Add cAdvisor for historical container metrics.
- Verify that container metrics can be mapped reliably to Docker container identities on Docker Desktop / WSL2.
- If cAdvisor identity mapping is unreliable, use Docker's current stats and application metrics as the fallback rather than blocking the project.

## End-of-day deliverable
- The sample application runs through Docker Compose.
- Sentinel can list and inspect containers and retrieve their logs/events.
- Prometheus can scrape application metrics.
- Sentinel can query Prometheus and retrieve container metrics where available.

**Day 1 acceptance check:** From the backend, successfully retrieve a container's identity/state/logs and query at least one Prometheus metric.

---

# Day 2 — Backend Foundation: Incidents, Jobs, and Security

**Goal:** Build the deterministic backend workflows so core Sentinel functionality works without an LLM.

## Tasks

### 1. Set up SQLite persistence
- Enable SQLite WAL mode and foreign-key enforcement.
- Store the database in a persistent Docker volume.
- Create the initial schema for:
  - Connections
  - Resources
  - Telemetry catalog
  - Incidents
  - Investigations
  - Jobs
  - Events
  - Security scans and findings
  - Audit logs

### 2. Implement the background job system
Use a SQLite-backed queue for the MVP.

Implement:
- Atomic job claiming
- Job leases and lease renewal
- Recovery of expired jobs
- Retry handling
- Idempotency keys
- Persistent job status and progress

Start with one worker. Do not introduce Redis or Kafka for this MVP.

### 3. Implement incident ingestion and deduplication
- Consume Docker events.
- Poll Prometheus alert state / relevant signals.
- Normalize incoming events into Sentinel's incident model.
- Generate stable incident fingerprints.
- Add deduplication and cooldown logic.
- Support manually triggering an investigation.

Alertmanager should not be a universal prerequisite for the MVP.

### 4. Implement the seven deterministic security checks
Build checks for:
1. Privileged containers
2. Root execution, with appropriate qualification
3. Host port exposure
4. Excessive Linux capabilities
5. Sensitive environment-variable indicators, without retaining raw secret values
6. Docker socket mounts
7. Insecure network configuration

Persist scan results and findings.

### 5. Add core backend APIs
Expose APIs for:
- Discovery and connections
- Resources and container details
- Incidents
- Investigations
- Security scans and findings
- Background job status

## End-of-day deliverable
- Incidents can be ingested, normalized, deduplicated, and persisted.
- Background jobs survive backend restarts and recover expired work.
- Security scans run and persist all seven deterministic checks.
- These workflows work without calling an LLM.

**Day 2 acceptance check:** Trigger a sample failure, verify that an incident is created, and run a security scan that returns persisted findings.

---

# Day 3 — Agentic Investigation

**Goal:** Make Sentinel investigate real incidents using a single LLM agent and granular read-only tools.

## Tasks

### 1. Implement the LLM provider abstraction
- Integrate Gemini as the default provider.
- Keep provider-specific code behind a common interface.
- Support tool calling and structured output.
- Handle timeouts, rate limits, quota exhaustion, and malformed responses.
- Track token usage where provider responses expose it.

### 2. Implement granular diagnostic tools
Create Python functions with Pydantic input/output schemas. Keep tools focused and read-only.

Initial tools should cover:
- List containers
- Inspect a container
- Fetch container logs
- Search logs
- List networks
- Read metrics metadata
- Query instant PromQL
- Query range PromQL
- Read telemetry coverage
- Fetch incident context
- Fetch previous incidents

Do not give the agent direct Docker socket access or unrestricted shell access.

### 3. Build a deterministic triage bundle
Before or alongside agent reasoning, collect a standard context bundle containing:
- Container state and inspection details
- OOM-killed status
- Exit code and lifecycle state
- Relevant logs
- CPU and memory metrics
- Restart counts
- Relevant Docker events
- Available telemetry and coverage information

### 4. Implement the single-agent LangGraph workflow
Build a bounded investigation flow with:
1. Context preparation
2. Deterministic triage
3. Agent reasoning
4. Tool execution
5. Agent re-evaluation
6. Final analysis

Set explicit limits:
- Maximum 5 reasoning iterations
- Maximum 12 tool calls per investigation
- Maximum 3 retries per tool
- One concurrent investigation initially

The agent should decide which focused tools to combine; do not build a multi-agent system.

### 5. Test a real failure
- Trigger an OOM or crash in the sample application.
- Start an investigation.
- Confirm that the agent uses actual Docker and Prometheus data.
- Inspect the tool trace and final diagnosis.

## End-of-day deliverable
A real Docker failure can be investigated end-to-end by the single agent using bounded, read-only diagnostic tools.

**Day 3 acceptance check:** Trigger an OOM/crash and obtain an investigation result grounded in actual container state, logs, events, and metrics where available.

---

# Day 4 — Evidence, Reports, SSE, and Remediation

**Goal:** Make investigation results trustworthy and expose progress and safe remediation workflows.

## Tasks

### 1. Define a versioned investigation report
Use a Pydantic schema with fields for:
- Summary
- Root-cause category and explanation
- Confidence: LOW / MEDIUM / HIGH
- Evidence references
- Timeline
- Alternative hypotheses
- Impact
- Recommendations
- Verification plan
- Limitations
- Inconclusive status

### 2. Implement evidence provenance and validation
Each evidence item should capture:
- Evidence ID
- Source
- Resource identity
- Tool execution reference
- Query parameters, where applicable
- Collection and observation timestamps
- Redacted / normalized observation
- Evidence stance
- Known limitations

Validate reports deterministically:
- Every evidence ID must exist and belong to the investigation.
- Evidence must come from successful tool executions.
- Quoted values must be present in the referenced observation.
- Resource identity and timestamps must match.
- The report must pass schema validation.
- Unsupported causal claims should be removed or have their confidence downgraded.

### 3. Add investigation checkpointing and recovery
- Persist LangGraph checkpoints.
- Persist completed tool results.
- Recover interrupted investigations without repeating already completed tool calls unnecessarily.

### 4. Implement Server-Sent Events (SSE)
- Persist investigation event records.
- Assign monotonic event IDs.
- Stream investigation progress to clients.
- Support reconnecting with `Last-Event-ID` so clients can resume after disconnects.

### 5. Implement human-approved remediation
Only support these actions in the MVP:
- `restart_container`
- `start_container`

Required flow:
1. Agent proposes an action and explains why.
2. User explicitly approves or rejects it.
3. Approval is bound to the container ID, container `StartedAt`, action, and expiry.
4. Sentinel revalidates the target before execution.
5. A separate remediation job is created.
6. The job records the `EXECUTING` state before calling the Gateway.
7. The Gateway executes the restricted action.
8. Sentinel waits and verifies the outcome.
9. The action and result are written to the audit log.

Add cooldown and idempotency protections. Never treat “container is running” alone as proof that the incident is resolved; verify application health and relevant telemetry.

## End-of-day deliverable
- Investigation reports are evidence-backed and validated.
- Investigation progress streams over SSE and supports reconnects.
- Remediation requires explicit human approval and is audited.

**Day 4 acceptance check:** Run an investigation through the API, inspect its validated report and live events, approve a recovery action, and verify the application afterward.

---

# Day 5 — Frontend, Evaluation, Integration, and Demo

**Goal:** Bring the system together into a usable, repeatable local MVP.

## Tasks

### 1. Build the basic frontend
Implement these core views:

**Incidents**
- Incident list
- Status and severity
- Resource and timestamps
- Investigation status

**Investigation workspace**
- Live SSE progress
- Triage information
- Tool execution traces
- Evidence
- Hypotheses
- Final report

**Approval interface**
- Proposed action
- Target container
- Reason and expected effect
- Explicit approve / reject controls
- Execution and verification status

**Security Center**
- Scan history
- Findings by check and severity
- Affected containers
- Finding details

Keep the UI functional and readable; avoid spending the day on visual polish.

### 2. Build the golden evaluation set
Include operational cases such as:
- OOM / container crash
- CPU saturation
- Dependency unavailable
- Container running but application unhealthy
- Missing metrics / inconclusive investigation
- Prompt injection embedded in logs

Also include fixtures for all seven deterministic security checks.

### 3. Implement the replay runner
- Create a fake diagnostic-tool layer for deterministic replay.
- Run golden cases through the investigation workflow.
- Validate evidence references and report structure.
- Compare the predicted root-cause category with the expected category.
- Record latency and token usage where available.
- Run each case three times where practical to observe consistency.

### 4. Run integration and failure tests
Test at least:
- OOM investigation
- CPU saturation investigation
- Dependency stop / recovery
- Duplicate Docker events
- Worker crash and recovery
- Duplicate job submission
- Missing telemetry
- Prompt injection in logs
- Secret redaction
- Unauthorized remediation attempt
- Stale approval
- Container running but application still unhealthy

### 5. Finalize local deployment
- Verify the Docker Compose startup path.
- Verify database persistence across restarts.
- Verify Gemini configuration through environment variables.
- Verify Docker socket isolation: only the Gateway has access.
- Verify the Prometheus setup and documented connection requirements.
- Confirm the project works without a paid cloud dependency.

### 6. Write the README and prepare the demo
Document:
- What Sentinel does
- Architecture and component responsibilities
- Prerequisites
- Setup and run instructions
- How to connect a Docker application and Prometheus
- How to trigger sample failures
- How to run investigations and security scans
- How approval-based remediation works
- Known limitations
- Evaluation results

Record a short demo showing the end-to-end incident investigation and security scan.

## End-of-day deliverable
A deployable local MVP with a basic UI, operational investigation, evidence validation, approval-based remediation, seven security checks, and a golden evaluation runner.

**Day 5 acceptance check:** A new user can follow the README, start Sentinel locally, trigger a sample incident, view the investigation, approve a safe remediation, inspect the verification result, and run the security scan and evaluation suite.

---

# Priority Order if the Schedule Slips

Do not sacrifice the core product workflow to polish secondary features.

## P0 — Must work
- Docker and Prometheus connectivity
- Real incident investigation using the single agent
- Evidence-backed and validated reports
- Human-approved remediation for `start_container` and `restart_container`
- Seven deterministic Docker security checks

## P1 — Strongly preferred
- Persistent background queue and recovery
- SSE progress updates
- Basic frontend
- Golden evaluation set and replay runner

## P2 — Defer if necessary
- MCP wrapper around the diagnostic tools
- Ollama provider support
- UI polish
- Advanced telemetry explorer

If time is tight, implement and test the Python diagnostic functions first. Add the MCP wrapper only after the core investigation flow works.

---

# Engineering Rules for All Five Days

1. **Keep the system local-first.** Do not make AWS or another paid cloud service a dependency.
2. **Integrate continuously.** Do not leave integration until Day 5.
3. **Test each component independently.** Verify the Gateway, Prometheus queries, queue, agent tools, and report validator as they are built.
4. **Keep the agent read-only.** The agent must not receive Docker socket access or direct unrestricted execution capabilities.
5. **Keep remediation separate.** Only the explicit approval workflow can invoke the two permitted container actions.
6. **Avoid overengineering.** No Redis, Kafka, Kubernetes, multi-agent architecture, Loki, cloud-provider integrations, or automatic unapproved remediation in this five-day MVP.
7. **Maintain a working version.** At the end of each day, preserve a version that starts and demonstrates that day's deliverable.
8. **Track progress in `BUILD_LOG.md`.** Record what is implemented, what works, what is broken, what remains, and any decisions made.

## Suggested `BUILD_LOG.md` template

```md
# Build Log

## Day 1
- Implemented:
- Verified working:
- Broken / blocked:
- Remaining:
- Decisions:

## Day 2
- Implemented:
- Verified working:
- Broken / blocked:
- Remaining:
- Decisions:

## Day 3
- Implemented:
- Verified working:
- Broken / blocked:
- Remaining:
- Decisions:

## Day 4
- Implemented:
- Verified working:
- Broken / blocked:
- Remaining:
- Decisions:

## Day 5
- Implemented:
- Verified working:
- Broken / blocked:
- Remaining:
- Decisions:
```

---

# Final Definition of Done

Sentinel is ready for the five-day MVP milestone when all of the following are demonstrable:

- [ ] Starts locally through Docker Compose.
- [ ] Connects to Docker and Prometheus.
- [ ] Discovers containers and collects logs, events, and available metrics.
- [ ] Detects and deduplicates incidents.
- [ ] Runs a bounded single-agent investigation using read-only tools.
- [ ] Produces a structured report with validated evidence references.
- [ ] Streams investigation progress over SSE and supports reconnects.
- [ ] Proposes remediation but requires explicit human approval.
- [ ] Executes only approved `start_container` / `restart_container` actions and verifies the result.
- [ ] Runs all seven deterministic Docker security checks.
- [ ] Includes golden cases and a replay/evaluation runner.
- [ ] Has a README that lets another developer run the MVP locally.

**The most important success criterion is the complete incident lifecycle—not the number of features or lines of code.**
