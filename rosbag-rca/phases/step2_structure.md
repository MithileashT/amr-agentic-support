# Step 2: Understand Message Structure

> **Previous:** [Steps 1+1b](steps1_orient.md) | **Next:** [Step 3](step3_frequency.md)

```bash
python3 scripts/msg_inspect.py <bag> --topic /robot/estimated_state
```

Prints full field tree with types, constants, and sample values. Essential before writing field paths for other scripts.

### Step 2 Reasoning Requirements

**When to run:** Only when you don't already know the field paths needed for your crucial experiments. If you've investigated this message type before and know the field paths, skip to the step that uses them.

**Before running, state:** "I need the field paths for [topic] to test hypothesis [Hx] by checking [what specific data]." Don't run msg_inspect on every topic — run it on the ones your crucial experiments require.

**After running:** Map discovered fields to hypotheses:
```
FIELD MAPPING — [topic name]
  Field: twist.twist.linear.y → needed for: Ha (velocity divergence check)
  Field: pose_covariance[1] → needed for: Ha (covariance collapse detection)
  Field: status → needed for: all (state transition tracking)
  Diagnostic fields found: [any fields like 'rejected', 'innovation', 'residual' that reveal internal state]
```

**Watch for diagnostic fields.** Message structures often contain fields like `innovation`, `residual`, `rejected`, `measurement_count`, `confidence` that reveal the component's internal reasoning. These are goldmines — note them for Step 6b (zoom-in).

### Step 2 Reasoning Checkpoint

```
REASONING CHECKPOINT — Step 2: Message Structure

Topics inspected: [list]
Field paths discovered:
  [topic]:[field] → needed for [hypothesis] — [what it tests]
  [topic]:[field] → needed for [hypothesis] — [what it tests]
Diagnostic fields found: [list any internal-state fields like rejected, innovation, residual]
  → Plan to use in Step 6b: [which diagnostic fields to track]
Field paths still unknown: [any topic you still need to inspect]
Ready to proceed: [YES — have all field paths for crucial experiments / NO — need to inspect more topics]
```
