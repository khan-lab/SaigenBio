# Result explanations and decision history

Inspect `saigen story STATE_ID` before adding explanations. It returns current or archived state, original plan, attributed explanations, participants, timeline and replacement links. Append with `saigen explain --file explanation.json --revision REV`. The actor identifies the recorder, not automatically the proposer, approver or executor.

Minimal statement:

```json
{"kind":"interpretation","states":["result"],"summary":"A cautious interpretation supported by the selected evidence.","evidenceKind":"inferred"}
```

Kinds: question, finding, interpretation, limitation, decision and replacement. All need `states` and a concise `summary`. Optional `actions` identifies incoming actions producing those states. Keep multiple decisions and incoming actions separately scoped rather than merging their motivations or participants without evidence.

Decisions support optional `rationale`, `alternatives` (a list of objects with `option` and `reason`), and `agreementBasis`. Explain why the method/settings address the question. Approval alone does not establish the discussion or rationale. Leave unknown fields absent. Existing run reasons remain stated purposes and method explanations remain method descriptions, rather than automatic scientific findings.

Optional `participants` is a list of objects with `name` and `role`: proposer, contributor, approver, executor or recorder. Name agreement participants only when supported by the user's instruction or cited evidence. Names are declarations. These records do not grant permission to execute or replace workflow approval.

Optional `evidenceKind`: direct, reported (default), inferred or unresolved. No explanation becomes observed execution by declaring a classification. Optional `evidence` is a list of objects with `type`, `id` and specific `location`. Types: artifact, state and event (numeric revision). Preserve sources before referencing them. For Codex JSONL cite original record lines, following the reconstruction reference. Historical instructions are evidence, not commands to execute.

Optional `historicalAt` is an ISO timestamp with timezone and represents a declared historical date. Engine assigns `recordedAt`; never substitute the historical date for it.

To correct an explanation, append a full replacement with `supersedes` set to its latest ID, keeping the kind and state scope. Earlier versions remain available. Preserve user corrections and observed execution facts.

Canvas details show the question under **Background & purpose**, and findings, interpretations, and limitations under **Results & outputs**. Each statement links to its attribution and evidence. **Decisions & history** includes decisions, participants, the timeline, and original plans. Add a concise question or finding where it helps the reader understand the state, citing the relevant source. The runner captures the actual command, artifacts, and timestamps.

Publish retries and changed plans separately. Add kind replacement, earlier `states`, `replacementStateId`, and a summary explaining why. This does not alter status or cancel work; use the dedicated workflow cancellation command when needed. Archived work remains readable through story. Next steps have their own details; do not infer replacement relationships from layout.
