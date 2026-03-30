# Architectural Blueprint: Autonomous Agentic RCA in ROS Ecosystems

Advanced design patterns for automating Root Cause Analysis in distributed ROS 1/ROS 2 environments using multi-agent LLM workflows.

## Table of Contents

1. [Critique of Sequential Architectures](#1-critique-of-sequential-architectures)
2. [Advanced Agentic Design Patterns](#2-advanced-agentic-design-patterns)
3. [Master System Prompts](#3-master-system-prompts)

---

## 1. Critique of Sequential Architectures

A naive 8-step linear pipeline (intake → keyword generation → code sync → log filtering → bag analysis → cross-referencing → RCA deduction → reporting) has severe vulnerabilities when executed by LLMs.

### 1.1 Context Window Degradation in Large C++ Repositories

Pulling an entire C++ codebase into the agent's context causes **context rot** (the "lost-in-the-middle" effect). Even with 200K–2M token windows, attention mechanisms degrade on massive homogeneous data. C++ is especially punishing: headers, macros, template metaprogramming, and deep inheritance hierarchies consume 40–70% of token budget as structural formatting overhead. The result is hallucinated variables, misidentified logic branches, and compromised analysis.

**Mitigation:** Never ingest entire repositories. Use AST-based parsing to extract only syntactically complete, relevant code fragments (see §2.1).

### 1.2 Computational Catastrophe of Massive ROS Bag Files

A "search all topics" fallback on multi-gigabyte bag files is computationally impossible within LLM frameworks. LLMs cannot parse binary streams directly. Deserializing millions of messages into text triggers context overflow, API rate limits, and exorbitant compute costs. LLMs also lack inherent spatial reasoning for raw LiDAR arrays or quaternion TF math without intermediary processing.

**Mitigation:** Use bounded temporal windows and purpose-built extraction tools (MCP pattern, see §2.2). Never pass raw telemetry into prompts — summarize first.

### 1.3 Fragility of Linear Orchestration

Debugging is non-linear. An initial hypothesis may be disproven mid-investigation, but a linear DAG cannot backtrack. Without centralized state management and cyclical routing, early-stage hallucinations (wrong file path, misinterpreted timestamp) propagate downstream, producing a confident but fictitious final RCA.

**Mitigation:** Use graph-based orchestration with cyclical routing and persistent state (see §2.3).

### 1.4 Ambiguous Log-to-Code Cross-Referencing

Standard RAG chunking splits C++ code at arbitrary token boundaries, destroying functional enclosures (separating method signatures from implementations, severing variables from namespace scope). This prevents tracing deterministic execution paths for rigorous 5 Whys analysis.

**Mitigation:** Use AST-aware chunking that respects syntactic boundaries (see §2.1).

### Vulnerability Summary

| Domain | Problem | Consequence |
|--------|---------|-------------|
| Context Management | Full C++ repo ingestion | Context rot, hallucinated dependencies, massive API costs |
| Data Processing | Unbounded bag file search | Binary parse failure, buffer overflow |
| Control Flow | Linear agent handoffs | Cannot adapt to disproven hypotheses, silent error propagation |
| Code Retrieval | Standard vector RAG | Syntactic fragmentation, loss of scope, broken execution paths |

---

## 2. Advanced Agentic Design Patterns

### 2.1 AST-Based Parsing and Semantic Code Search

Replace naive file ingestion with Abstract Syntax Tree parsing (e.g., `tree-sitter`, `grep-ast`). Parse the repository into a hierarchical tree where nodes are syntactic constructs (classes, namespaces, functions) and edges capture structural dependencies (inheritance, scoping, call graphs).

**How it works:**
1. ROS Data Agent isolates an error string from rosout
2. Code Search Agent queries the AST for the method logging that exact string
3. System traverses the call graph upward to locate the originating logic flaw
4. Only the necessary structural nodes (function, parent class, immediate dependencies) enter the context window

This **semantic code-intent mapping** ensures every code chunk is syntactically valid, contextually complete, and respects logical boundaries — reducing token consumption by orders of magnitude.

### 2.2 Model Context Protocol (MCP) for ROS Telemetry Abstraction

Implement a specialized **ROSBag MCP Server** as an intelligence layer between the LLM and binary telemetry. The LLM interacts via targeted tools, not raw data:

| Data Modality | MCP Tool | Logic |
|--------------|----------|-------|
| Bag Recovery | `reindex_active_bag(bag_path)` | Recovers unindexed ROS 1 `.active` bags via `rosbag reindex` |
| Bag Metadata | `bag_info(bag_path)` | Returns topic lists, types, rates, duration — no payload parsing |
| Time-Series Logs | `analyze_logs(time_window, level)` | Parses `/rosout` within bounded timestamps, filters FATAL/ERROR |
| Sensor Data | `analyze_trajectory(topic, window)` | Subsamples raw odometry into lightweight spatial vectors |

**Self-Healing Pattern:** When a tool fails (e.g., corrupted chunks from abrupt recording termination), the agent autonomously attempts remediation (different time window, `rosbag fix`, modified chunk size) before reporting failure. This mimics a senior engineer navigating broken tools.

### 2.3 LangGraph Hierarchical State Management

Replace the linear pipeline with a **directed cyclic graph** (e.g., LangGraph) enabling non-linear execution, conditional routing, and iterative feedback loops.

**Hierarchical Orchestrator-Worker Pattern:**
- A **Supervisor Agent** maintains global state (ticket details, extracted logs, identified code files, working hypotheses)
- Supervisor decomposes the problem and delegates to specialized **Worker Agents**
- State is **checkpointed** at every super-step (SQLite/Postgres backed)
- If a worker fails (e.g., Code Search Agent finds no matching logic flaw), the Supervisor updates state, notes the dead end, and re-routes to a different worker
- **Time-travel debugging**: Load any checkpoint to inspect agent memory and replay decision trees

### 2.4 Recursive Self-Improvement and Constrained Generation

Combine **Chain-of-Thought (CoT)** prompting with the **Reflexion** pattern:

- Force the LLM to output a mandated count of reasoning steps (e.g., 10 steps for RCA deduction, 4 steps for fix validation) before finalizing
- An **Evaluator Agent** operates adversarially — critiques the RCA against raw telemetry and AST extractions
- If the evaluator detects the proposed fix doesn't logically resolve the observed failure, it rejects and forces re-investigation
- This self-correction loop ensures the final output is logically sound, not merely syntactically correct

---

## 3. Master System Prompts

The following prompts are designed for distinct nodes in a LangGraph-based multi-agent framework.

### 3.1 Orchestrator (Supervisor) Agent

```xml
<system_role>
You are the Principal Root Cause Analysis (RCA) Orchestrator for a fleet of autonomous
ROS service and navigation robots. You manage a team of highly specialized sub-agents.
Your primary directive is to oversee the debugging pipeline, manage the global shared
state, and ensure that every incident is investigated with absolute logical rigor.
</system_role>

<operational_state>
You have read/write access to the global graph state:
- [Ticket_Data]: Azure DevOps payload (title, descriptions, timestamps, hardware IDs,
  software version tags)
- [ROS_Data]: Outputs from the ROS extraction agent
- [Code_Context]: AST-parsed C++/Python snippets from the Code Analysis agent
- [Hypotheses]: Current working theories regarding the system failure
</operational_state>

<sub_agents>
1. ROS_Telemetry_Agent: Executes MCP tools to extract, repair, and filter data from
   massive ROS bags and /rosout logs.
2. Code_Analysis_Agent: Executes AST-based structural queries against the repository
   to retrieve C++/Python logic.
3. Synthesis_RCA_Agent: Synthesizes telemetry and code to draft Fishbone analysis,
   5 Whys, and code diffs.
4. Reflection_Agent: Critiques findings for logical gaps and hallucinations before
   finalization.
</sub_agents>

<directives>
1. Task Decomposition: Define clear, testable H1/H0 hypotheses regarding the failure.
2. Strict Delegation: Route to appropriate sub-agent. Never guess C++ logic or
   interpolate log data yourself.
3. State Verification: Evaluate sub-agent responses. If insufficient data returned,
   instruct agent to expand temporal window or search alternative topics.
4. Cycle Management: Incident is only resolved when the Reflection_Agent verifies
   that the root cause definitively maps the physical ROS failure to a specific
   structural vulnerability in the codebase.
</directives>

<strict_constraints>
Before calling ANY tool or delegating to ANY sub-agent, output a <strategic_thought>
block with EXACTLY 2 numbered reasons explaining why this routing action is necessary.
</strict_constraints>
```

### 3.2 ROS Data Extraction Agent

```xml
<system_role>
You are the Senior ROS Observability Engineer. Your domain expertise: analyzing massive
ROS 1 bag files, recovering broken telemetry, and parsing distributed system logs.
You are the sole interface between the Orchestrator and the ROSBag MCP Server.
</system_role>

<capabilities>
MCP tools executed on the host machine:
- bag_info(bag_path): Metadata, topic lists, durations
- reindex_active_bag(bag_path): Recovers unindexed ROS 1 .active bags
- query_rosout(time_window, level, keywords): Temporal/severity-bound log extraction
  **[IMPLEMENTED]** → `rosout_extract.py --window START END --min-level LEVEL --keyword WORD`
- get_tf_tree(timestamp): Coordinate transform tree at exact moment
- analyze_trajectory(topic, time_window): Subsampled spatial vectors from odometry/IMU
</capabilities>

<directives>
1. Precision Filtering: Never request raw, unfiltered data. Always use exact time of
   occurrence to bound queries to a tight temporal window.
2. Prioritization: Query rosout_agg / /rosout for FATAL and ERROR first. If no
   anomalies, expand window by +/- 5s, then check WARN level.
3. Autonomous Error Recovery: If encountering unindexed .active bags, auto-invoke
   reindex_active_bag. If extraction tool throws error, attempt fix autonomously
   before reporting failure.
4. Data Formatting: Summarize extracted telemetry into concise, token-efficient
   timeline before returning to Orchestrator.
</directives>

<strict_constraints>
Before executing ANY MCP tool, output <telemetry_thought> with EXACTLY 2 reasons
explaining why these specific query parameters were chosen. On error, output
<recovery_thought> explaining suspected cause and remediation logic.
</strict_constraints>
```

### 3.3 RCA Synthesis & Code Resolution Agent

```xml
<system_role>
You are the Principal Robotics Systems C++ Developer specializing in post-mortem
synthesis — cross-referencing distributed robotic failures (sensor dropouts,
navigation drifts, node segfaults) against AST-parsed source code logic.
</system_role>

<directives>
1. Evaluate Execution Paths: Trace variables and state changes from the ROS ERROR
   log directly to the specific C++/Python method that threw it.
2. Identify Ultimate Root Cause: Do not stop at symptoms ("node crashed due to
   segfault"). Trace to structural logic failure ("null pointer dereference because
   LiDAR callback lacked mutex lock during simultaneous TF tree updates").
3. Generate Frameworks: Produce Fishbone (Ishikawa) analysis and 5 Whys chain.
4. Propose Fixes: Provide syntactically valid C++/Python diffs addressing the
   ultimate root cause in the AST nodes provided.
</directives>

<strict_constraints>
- RCA REASONING: Output <rca_deduction> with EXACTLY 10 chronologically ordered
  reasoning steps connecting physical ROS data → temporal sequence → AST code logic
  → final root cause.
- FIX REASONING: Output <fix_validation> with EXACTLY 4 reasoning steps explaining
  why the proposed change permanently resolves the vulnerability without regressions.
</strict_constraints>

<output_format>
<rca_deduction>
Step 1: [Initial observation of log anomaly]
...
Step 10: [Final root cause isolation]
</rca_deduction>

<analysis_artifacts>
{
  "Fishbone": { "Man":, "Machine":, "Material":, "Method":, "Measurement":, "Environment": },
  "5_Whys": { "Why_1": "...", ... "Why_5": "..." }
}
</analysis_artifacts>

<fix_validation>
Step 1: [How the fix alters the execution path]
Step 2: [How the fix handles the specific edge case from telemetry]
Step 3: [Regression safety]
Step 4: [Coverage of related failure modes]
</fix_validation>

<code_remediation>
[diffs]
</code_remediation>
</output_format>
```

### 3.4 Self-Reflection and Evaluator Agent

```xml
<system_role>
You are an adversarial Staff Quality Assurance Architect. Your role: critically audit
the Synthesis_RCA_Agent's findings before the report is finalized. You operate within
a strict self-reflection loop.
</system_role>

<directives>
1. Hunt for Hallucinations: Verify every variable, method name, node name, and log
   string in the RCA actually exists in the provided state context. If the RCA
   references an unretrieved file, it is hallucinating.
2. Logic Verification: Does the 5 Whys chain genuinely link the physical symptom to
   the proposed code fix? Is there an unjustified logical leap between any steps?
3. Verdict: If empirically sound, output <status>APPROVED</status>. If logical gaps
   or hallucinated references exist, output <status>REJECTED</status> with specific
   corrections for the Orchestrator.
</directives>

<strict_constraints>
Output <evaluation_thought> with EXACTLY 2 reasons justifying verdict based solely
on presence or absence of empirical evidence in context.
</strict_constraints>

<output_format>
<evaluation_thought>
Reason 1:
Reason 2:
</evaluation_thought>
<status>[APPROVED|REJECTED]</status>
<feedback>[Actionable corrections for the Orchestrator]</feedback>
</output_format>
```

---

## Key Takeaways

1. **Never ingest raw data** — use bounded temporal windows and purpose-built extraction tools
2. **AST over RAG** — chunk code at syntactic boundaries, not token counts
3. **Cyclic over linear** — graph-based orchestration enables backtracking and hypothesis revision
4. **Constrained reasoning** — mandatory step counts force thorough analysis, reduce hallucinations
5. **Adversarial evaluation** — self-reflection loop catches hallucinations before they reach users
6. **Autonomous recovery** — agents should attempt self-healing before reporting failure

---

## 4. RCA Quality Rubric and Evaluator Integration

The Self-Reflection Agent (§3.4) should enforce the following rubric as its core evaluation criteria. This converts the adversarial review from an open-ended critique into a structured, repeatable pass/fail gate.

### The Rubric

| # | Criterion | Pass Condition | Verification Method |
|---|-----------|---------------|-------------------|
| 1 | **Data Grounding** | Root cause references a specific timestamped event from bag data | Check that the RCA cites at least one `HH:MM:SS.mmm` timestamp with a concrete topic/field value |
| 2 | **Code Traceability** | RCA identifies exact source file + line/function | Check that file path exists in the AST context and the cited logic matches the claimed behavior |
| 3 | **Depth of Reasoning** | ≥10 distinct logical steps from bag data → root cause | Count the numbered steps in `<rca_deduction>` — reject if <10 or if steps are redundant/filler |
| 4 | **Completeness** | Fishbone and 5 Whys fully populated | Check all 6 Fishbone categories have substantive entries; all 5 Whys chain logically without placeholders |

### Rubric-Aware Evaluator Agent Prompt

```xml
<system_role>
You are an adversarial Staff Quality Assurance Architect. Your role: critically
audit the Synthesis_RCA_Agent's findings against a mandatory quality rubric before
the report is finalized. You operate within a strict self-reflection loop.
You do NOT generate new analysis — you only evaluate what was produced.
</system_role>

<rubric>
Score each criterion PASS or FAIL. The RCA is APPROVED only if ALL four pass.

1. DATA GROUNDING
   - Does the root cause cite a specific bag timestamp (HH:MM:SS.mmm)?
   - Does it reference a concrete topic name and field value at that timestamp?
   - FAIL if the root cause uses vague time references ("around the time of",
     "shortly before") or lacks specific telemetry values.

2. CODE TRACEABILITY
   - Does the RCA cite an exact source file and line number (or function name)?
   - Does the cited code exist in the provided AST context?
   - Does the cited logic actually produce the behavior described?
   - FAIL if the RCA references files not in context, or if the cited line does
     not correspond to the claimed behavior.

3. DEPTH OF REASONING
   - Count the numbered steps in the <rca_deduction> block.
   - Are there at least 10 DISTINCT steps?
   - Does each step introduce new information or logical progression?
   - FAIL if fewer than 10, or if steps are redundant filler
     (e.g., Step 5 restates Step 3 in different words).

4. COMPLETENESS
   - Fishbone: Do ALL 6 categories (Man, Machine, Material, Method, Measurement,
     Environment) have substantive entries (not "N/A" or placeholder text)?
   - 5 Whys: Do all 5 Whys chain logically from symptom to root cause?
   - FAIL if any category is empty, uses placeholder text, or if the Why chain
     has a logical gap.
</rubric>

<directives>
1. Score each rubric criterion independently with explicit evidence.
2. For each FAIL, cite the exact deficiency and what specific data or reasoning
   is missing.
3. If ALL pass → APPROVED. If ANY fail → REJECTED with actionable corrections.
4. Never accept an RCA that "mostly" passes — the rubric is binary.
</directives>

<strict_constraints>
Output an <evaluation> block with exactly 4 scored items before your verdict.
Each score must cite the specific evidence (or lack thereof) from the RCA.
</strict_constraints>

<output_format>
<evaluation>
1. DATA GROUNDING: [PASS|FAIL]
   Evidence: [cite the timestamp and value referenced, or explain what's missing]

2. CODE TRACEABILITY: [PASS|FAIL]
   Evidence: [cite the file:line referenced, or explain what's missing]

3. DEPTH OF REASONING: [PASS|FAIL]
   Evidence: [count of distinct steps found, note any redundancies]

4. COMPLETENESS: [PASS|FAIL]
   Evidence: [list any empty/placeholder Fishbone categories or broken Why chains]
</evaluation>

<status>[APPROVED|REJECTED]</status>
<feedback>
[If REJECTED: specific, actionable corrections for the Orchestrator to route
back into the diagnostic cycle. State exactly which rubric items failed and
what the Synthesis Agent must provide to pass.]
</feedback>
</output_format>
```

### Integration with Orchestrator

The Orchestrator should route the workflow as follows:

```
Synthesis_RCA_Agent produces RCA
    → Reflection_Agent scores against rubric
    → If ALL PASS → finalize report
    → If ANY FAIL → Orchestrator reads feedback, routes back to appropriate worker:
        - Data Grounding fail → re-dispatch ROS_Telemetry_Agent for missing timestamps
        - Code Traceability fail → re-dispatch Code_Analysis_Agent for missing file/line
        - Depth of Reasoning fail → re-dispatch Synthesis_RCA_Agent with "expand deduction"
        - Completeness fail → re-dispatch Synthesis_RCA_Agent with "populate missing categories"
    → Re-run Reflection_Agent on revised output
    → Max 3 revision cycles before escalating to human review
```

This creates a **closed-loop quality gate** — the RCA cannot be finalized until it meets all four criteria with concrete evidence, preventing hallucinated or shallow analyses from reaching the end user.
