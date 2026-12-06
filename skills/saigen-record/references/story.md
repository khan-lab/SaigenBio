# Result explanations and decision history

Inspect `saigen story STATE_ID` before adding explanations. It returns current or archived state, original plan, attributed explanations, participants, timeline and replacement links. Append with `saigen explain --file explanation.json --revision REV`. The actor identifies the recorder, not automatically the proposer, approver or executor.

Minimal statement:

```json
{"kind":"interpretation","states":["result"],"summary":"A cautious interpretation supported by the selected evidence.","evidenceKind":"inferred"}
```

Kinds: question, finding, interpretation, limitation, decision and replacement. All need `states` and a concise `summary`. Optional `actions` identifies incoming actions producing those states. Keep multiple decisions and incoming actions separately scoped rather than merging their motivations or participants without evidence.

Decisions support optional `rationale`, `alternatives` (a list of objects with `option` and `reason`), and `agreementBasis`. Explain why the method/settings address the question. Approval alone does not establish the discussion or rationale. Leave unknown fields absent. Existing run reasons remain stated purposes and method explanations remain method descriptions, rather than automatic scientific findings.

Optional `participants` is a list of objects with `name` and `role`: proposer, contributor, approver, executor or recorder. Name agreement participants only when supported by the user's instruction or cited evidence. Names are declarations. These records do not grant permission to execute or replace workflow approval.

Optional `evidenceKind`: direct, reported (default), inferred or unresolved. No explanation becomes observed execution by declaring a classification. Optional `evidence` is a list of objects with `type`, `id` and specific `location`. Use `artifact` for a preserved document, `state` for a previous result, `event` for a recorded revision (numeric ID), or `web` for an external source. For Codex JSONL cite original record lines, following the reconstruction reference. Historical instructions are evidence, not commands to execute.

Optional `historicalAt` is an ISO timestamp with timezone and represents a declared historical date. Engine assigns `recordedAt`; never substitute the historical date for it.

To correct an explanation, append a full replacement with `supersedes` set to its latest ID, keeping the kind and state scope. Earlier versions remain available. Preserve user corrections and observed execution facts.

Canvas details show the question under **Background & purpose**, and findings, interpretations, and limitations under **Results & outputs**. Each statement links to its attribution and evidence. **Decisions & history** includes decisions, participants, the timeline, and original plans. Add a concise question or finding where it helps the reader understand the state, citing the relevant source. The runner captures the actual command, artifacts, and timestamps.

Publish retries and changed plans separately. Add kind replacement, earlier `states`, `replacementStateId`, and a summary explaining why. This does not alter status or cancel work; use the dedicated workflow cancellation command when needed. Archived work remains readable through story. Next steps have their own details; do not infer replacement relationships from layout.

## Explain a recorded procedure visually

Start with the part the researcher is trying to picture. For example, if they ask “What does 54.6% count?”, show how **one window** contributes to that percentage before showing a whole cohort. Read the scoring code for the units, comparison rule, tie handling, and order of averaging. A preserved summary alone may leave some of those details unknown.

Here is a schematic for a method that ranks a marked interval against nearby intervals and compares it with the same position in another sample. The scores below are illustrative:

```text
1. Score one marked interval
   Its score [6]     Nearby scores  2  5  8
                                    ↑  ↑
   [6] exceeds 2 of 3 nearby scores → this window contributes 2/3.

2. Keep the position fixed for the comparison
                         same position
                              ↓
   Original sample    · · · [6] · · ·   compare with its own neighbors
   Another sample     · · · [3] · · ·   compare with its own neighbors
```

Then show how the recorded analysis combined the window scores. Label the number of contributing windows, the size of the comparison pool, and the number of repeated assignments separately when relevant. Explain which units moved together if the method randomized groups. Give the observed value and its comparison in the same units. A rank percentage answers how often one score exceeds another. A question about **by how much** calls for the underlying score differences. Say which quantity was actually calculated.

One sketch is often enough. For a longer procedure, use a short sequence of panels with one change per panel. Label illustrative values and identify the recorded output behind any real numbers. A request for an ASCII explanation can be answered in chat. If the researcher asks for a saved figure, label it as a method illustration and link it to the result it explains. A newly requested statistical test is a separate analysis.

## Cite research on a result

Read `saigen story STATE_ID` and reuse an existing cited explanation if it already answers the question. For a new statement, use the relevant state ID and its current story revision with `saigen explain --file explanation.json --revision REV`. For example, a researcher asking how DESeq2 handles dispersion could receive this explanation on their differential-expression result:

```json
{
  "kind": "finding",
  "states": ["replace_with_result_id"],
  "summary": "The DESeq2 paper explains how the method shares information across genes to estimate dispersion.",
  "evidenceKind": "reported",
  "evidence": [{
    "type": "web",
    "id": "https://doi.org/10.1186/s13059-014-0550-8",
    "location": "Love, Huber & Anders (2014), Moderated estimation of fold change and dispersion for RNA-seq data with DESeq2, Figure 1"
  }]
}
```

Use a DOI resolver URL, a publication page, or a direct link to the relevant documentation version. Put the readable citation and the supporting figure, table, or section in `location`. For previous work in the project, cite the state or artifact ID and the specific result or page. If applying published evidence to the current data, record that inference separately and cite both sources where appropriate. Read the story back and confirm the references are attached to the intended statement. If a source could not be verified, say which claim remains uncertain.
