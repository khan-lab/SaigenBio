"""Build a portable canvas from a single recorder revision and preserved objects."""
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile

from .analysis_groups import group_archived_states, remove_missing_members
from .lineage import legacy_actions
from .records import RecordError
from .ui_assets import UI
from .store import table_preview

IMAGES = {"image/png", "image/jpeg", "image/webp", "image/gif", "image/svg+xml"}


def attachment(store, record, script):
    name = Path(record["name"]).name
    item = {"name": name}
    if record.get("storage") != "preserved":
        return {**item, "available": "Reference only"}
    mime = record.get("mime")
    try:
        if script:
            item["script"] = store.artifact_path(record).read_text(encoding="utf-8")
        elif mime in IMAGES:
            data = store.artifact_path(record).read_bytes()
            item["image"] = f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
        elif Path(name).suffix.lower() in {".csv", ".tsv"}:
            preview = table_preview(store.artifact_path(record), name)
            if preview:
                item["table"] = preview
            else:
                item["available"] = "Table preview unavailable"
        else:
            item["available"] = "Filename only"
    except (RecordError, OSError, UnicodeError):
        item["available"] = "Preserved content unavailable"
    return item


def snapshot(store, flow, selected, notes, scripts):
    all_ids = {n["id"] for n in flow["states"]}
    archived = set(flow.get("stateArchives", {})) | group_archived_states(flow).keys()
    chosen = set(selected) if selected else all_ids - archived
    if chosen - all_ids:
        raise RecordError("Unknown state IDs: " + ", ".join(sorted(chosen - all_ids)))
    result = {"project": flow["project"], "revision": flow["revision"], "states": [],
              "actions": [], "artifacts": {}, "analysisGroups": [
                  {k: g[k] for k in ("id", "title", "stateIds", "parentId") if k in g}
                  for g in flow.get("analysisGroups", [])]}
    remove_missing_members(result, all_ids - chosen)

    def attach(aid, script=False):
        previous = result["artifacts"].get(aid)
        if previous is None or (script and previous.get("available") == "Filename only"):
            record = flow["artifacts"].get(aid)
            result["artifacts"][aid] = (attachment(store, record, script) if record else
                                         {"name": aid, "available": "Artifact unavailable"})

    statements = {}
    if notes:
        entries = flow.get("explanations", {}).values()
        corrected = {entry.get("supersedes") for entry in entries}
        for entry in entries:
            if entry["id"] not in corrected and set(entry["states"]) <= chosen:
                statement = {k: entry[k] for k in ("kind", "summary", "evidenceKind") if k in entry}
                references = [ref for ref in entry.get("evidence", []) if ref["type"] == "web"]
                if references:
                    statement["references"] = references
                for sid in entry["states"]:
                    statements.setdefault(sid, []).append(statement)
    for n in flow["states"]:
        if n["id"] not in chosen:
            continue
        state = {k: n[k] for k in ("id", "title", "x", "y", "status", "origin", "createdAt",
                                    "finishedAt", "expectedSummary", "artifactIds") if k in n}
        state["review"] = n.get("reconstruction", {}).get("review")
        if n["id"] in archived:
            state["archived"] = True
        if scripts:
            state["scripts"] = n.get("code", {}).get("scriptArtifacts", [])
            for aid in state["scripts"]:
                attach(aid, script=True)
        if notes:
            state["note"] = n.get("note", "")
            state["statements"] = statements.get(n["id"], [])
        for aid in state.get("artifactIds", []):
            attach(aid)
        result["states"].append(state)

    actions = legacy_actions(flow)
    for n in flow["states"]:
        if n["status"] in {"planned", "running"} and n.get("planParents"):
            recorded = {sid for a in actions if a["to"] == n["id"] for sid in a["from"]}
            parents = [sid for sid in n["planParents"] if sid not in recorded]
            if parents:
                actions.append({"to": n["id"], "from": parents, "label": "Planned input", "status": "planned"})
    for action in actions:
        if action["to"] not in chosen:
            continue
        parents = [sid for sid in action["from"] if sid in chosen]
        row = {"to": action["to"], "from": parents, "omitted": len(action["from"]) - len(parents),
               "label": action.get("label", ""), "status": action.get("status", "")}
        if scripts:
            row["scripts"] = action.get("code", {}).get("scriptArtifacts", [])
            for aid in row["scripts"]:
                attach(aid, script=True)
        result["actions"].append(row)
    return result


def interactive_page(data):
    assets = UI / "share"
    script = "\n".join(p.read_text(encoding="utf-8") for p in
                       (UI / "geometry.js", UI / "analysis-groups.js", UI / "output-gallery.js", assets / "canvas.js"))
    policy_hash = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    page = (assets / "canvas.html").read_text(encoding="utf-8").replace("SCRIPT_HASH", policy_hash)
    page = page.replace("/*STYLE*/", (assets / "canvas.css").read_text(encoding="utf-8") + "\n" + (UI / "output-gallery.css").read_text(encoding="utf-8"))
    return page.replace("/*VIEWER*/", script).replace("/*SNAPSHOT*/", json.dumps(data).replace("<", r"\u003c"))


def export_html(store, args):
    flow = store.flow()
    if args.revision is not None and args.revision != flow["revision"]:
        raise RecordError("The project revision changed. Preview the current selection again.")
    data = snapshot(store, flow, args.state, args.include_notes, args.include_scripts)
    contents = []
    for artifact in data["artifacts"].values():
        included = next((key for key in ("image", "script", "table") if key in artifact), artifact.get("available"))
        contents.append({"name": artifact["name"], "included": included})
    summary = {"project": data["project"], "revision": data["revision"],
               "states": [{"id": n["id"], "title": n["title"]} for n in data["states"]],
               "includeNotes": args.include_notes, "includeScripts": args.include_scripts,
               "artifacts": contents}
    if args.static:
        summary["static"] = True
    if args.preview:
        return summary
    output = Path(args.output).expanduser()
    if output.suffix.lower() != ".html":
        raise RecordError("Choose an output filename ending in .html")
    if args.static:
        from .static_html import render
        page = render(data)
    else:
        page = interactive_page(data)
    # Publish a complete new file; never overwrite a colleague's existing export.
    with tempfile.NamedTemporaryFile(dir=output.parent, mode="w", encoding="utf-8") as tmp:
        tmp.write(page)
        tmp.flush()
        try:
            os.link(tmp.name, output)
        except FileExistsError:
            raise RecordError("That file already exists. Choose a new output filename.") from None
    return {**summary, "output": str(output.resolve())}
