"""Persist an agreed Canvas organization alongside the analysis graph."""
from .records import ID, Conflict, RecordError, now, text


def group_archive_owners(groups, archived):
    """Map groups hidden by an archive to their nearest explicitly archived ancestor."""
    by_id = {group["id"]: group for group in groups}
    owners = {}
    for ident in by_id:
        current = ident
        while current is not None:
            if current in archived:
                owners[ident] = current
                break
            current = by_id[current].get("parentId")
    return owners


def group_archived_states(flow, owners=None):
    groups = flow.get("analysisGroups", [])
    if owners is None:
        owners = group_archive_owners(groups, flow.get("groupArchives", {}))
    return {sid: owners[group["id"]] for group in groups if group["id"] in owners
            for sid in group["stateIds"]}


def edit_group_archive(flow, operation, actor, internal=False):
    ident = operation.get("groupId")
    groups = {group["id"]: group for group in flow.get("analysisGroups", [])}
    if not isinstance(ident, str) or ident not in groups:
        raise RecordError("Unknown analysis group")
    archive = flow.setdefault("groupArchives", {})
    archiving = operation["op"] == "archive_group"
    if (ident in archive) == archiving:
        raise Conflict("The group's archive status has changed")
    if archiving:
        members = {sid for group in groups.values()
                   if ident in _ancestors(groups, [group["id"]]) for sid in group["stateIds"]}
        running = [state["title"] for state in flow["states"]
                   if state["id"] in members and state["status"] == "running"]
        if running:
            raise RecordError("Cannot archive this group while running: " + ", ".join(running))
        archive[ident] = (operation.get("previous") if internal else None) or {"at": now(), "actor": actor}
        return {"op": "restore_archived_group", "groupId": ident, "expected": archive[ident]}
    if internal and archive[ident] != operation["expected"]:
        raise Conflict("The group has been archived again")
    previous = archive.pop(ident)
    if not archive:
        flow.pop("groupArchives", None)
    return {"op": "archive_group", "groupId": ident, "previous": previous}


def show(store):
    return _organization(store.flow())


def _organization(flow):
    result = {"revision": flow["revision"], "groups": flow.get("analysisGroups", [])}
    if flow.get("groupArchives"):
        result["archivedGroupIds"] = list(group_archive_owners(result["groups"], flow["groupArchives"]))
    if "groupGuidance" in flow:
        result["guidance"] = flow["groupGuidance"]
    return result


def _ancestors(groups, seeds):
    """Collect seed groups and all their ancestors."""
    included = set()
    for ident in seeds:
        while ident is not None and ident not in included:
            included.add(ident)
            ident = groups[ident].get("parentId")
    return included


def _validate_hierarchy(groups):
    by_id = {group["id"]: group for group in groups}
    for group in groups:
        parent = group.get("parentId")
        if parent is not None and parent not in by_id:
            raise RecordError(f"Unknown parent group: {parent}")
    checked = set()
    for group in groups:
        path = set()
        ident = group["id"]
        while ident is not None and ident not in checked:
            if ident in path:
                raise RecordError("Groups cannot contain themselves or an ancestor")
            path.add(ident)
            ident = by_id[ident].get("parentId")
        checked.update(path)
    if len(_ancestors(by_id, (g["id"] for g in groups if g["stateIds"]))) != len(groups):
        raise RecordError("Every group needs a state or a subgroup containing states")


def _normalize(flow, groups):
    if not isinstance(groups, list):
        raise RecordError("Supply a JSON list of analysis groups")
    known_states = {state["id"] for state in flow["states"]}
    group_ids, titles, assigned = set(), set(), set()
    normalized = []
    for group in groups:
        if (not isinstance(group, dict) or not {"id", "title", "stateIds"} <= group.keys()
                or group.keys() - {"id", "title", "stateIds", "reason", "parentId"}):
            raise RecordError("Each group needs id, title and stateIds, with optional reason and parentId")
        ident, members = group["id"], group["stateIds"]
        title = text(group["title"], "group title", 120, True).strip()
        if not isinstance(ident, str) or not ID.fullmatch(ident) or ident in group_ids:
            raise RecordError("Use unique, valid group IDs")
        parent = group.get("parentId")
        if parent is not None and (not isinstance(parent, str) or not ID.fullmatch(parent)):
            raise RecordError(f"Invalid parent ID for {title}")
        title_key = (parent, title.casefold())
        if title_key in titles:
            raise RecordError("Use distinct titles for groups with the same parent")
        if not isinstance(members, list):
            raise RecordError(f"{title} needs a list of direct states")
        for state in members:
            if not isinstance(state, str) or state not in known_states:
                raise RecordError(f"{title} contains an unknown state")
            if state in assigned:
                raise RecordError(f"State {state} can only be assigned directly to one group")
            assigned.add(state)
        group_ids.add(ident)
        titles.add(title_key)
        reason = text(group.get("reason", ""), "group reason", 2000).strip()
        record = {"id": ident, "title": title, "stateIds": members, "reason": reason}
        if parent is not None:
            record["parentId"] = parent
        normalized.append(record)
    _validate_hierarchy(normalized)
    return normalized


def _additions(previous, groups):
    if not previous:
        raise RecordError("Agree on an initial organization before extending it")
    by_id = {g["id"]: g for g in groups}
    ordered = []
    for old in previous:
        new = by_id.pop(old["id"], None)
        if (new is None or {**new, "stateIds": old["stateIds"]} != old
                or not set(old["stateIds"]).issubset(new["stateIds"])):
            raise RecordError("An additions-only save must keep existing groups and memberships")
        members = set(old["stateIds"])
        new["stateIds"] = old["stateIds"] + [sid for sid in new["stateIds"] if sid not in members]
        ordered.append(new)
    return ordered + list(by_id.values())


def restore_groups(flow, operation):
    current = flow.get("analysisGroups", [])
    if current != operation["expected"]:
        raise Conflict("The groups changed after this edit. Review the current organization before undoing.")
    restored = _normalize(flow, operation["groups"])
    _require_archived_groups(flow, restored)
    flow["analysisGroups"] = restored
    return {"op": "restore_groups", "groups": current, "expected": restored}


def replace(store, groups, revision, actor, *, guidance=None, extend_only=False):
    if type(revision) is not int:
        raise RecordError("A project revision is required")
    if extend_only and guidance is not None:
        raise RecordError("Change grouping guidance through an agreed organization edit")

    flow = store.flow()
    if flow["revision"] != revision:
        raise Conflict("The project changed. Review the latest state and save again.")
    previous = flow.get("analysisGroups", [])
    normalized = _normalize(flow, groups)
    _require_archived_groups(flow, normalized)
    if extend_only:
        normalized = _additions(previous, normalized)
        owners = group_archive_owners(normalized, flow.get("groupArchives", {}))
        old = {group["id"]: group for group in previous}
        if any(group["id"] in owners and group != old.get(group["id"]) for group in normalized):
            raise RecordError("An additions-only save cannot add to an archived branch")
    rule = flow.get("groupGuidance", "") if guidance is None else text(guidance, "group guidance", 4000).strip()
    if not normalized:
        rule = ""
    if normalized == previous and rule == flow.get("groupGuidance", ""):
        return _organization(flow)

    def change(current):
        current["analysisGroups"] = normalized
        if rule:
            current["groupGuidance"] = rule
        else:
            current.pop("groupGuidance", None)
        inverse = [{"op": "restore_groups", "groups": previous, "expected": normalized}] if extend_only else None
        payload = {"groups": normalized}
        if rule:
            payload["guidance"] = rule
        return payload, inverse

    return _organization(store.update("canvas.groups.updated", actor, change, revision))


def _require_archived_groups(flow, groups):
    if flow.get("groupArchives", {}).keys() - {group["id"] for group in groups}:
        raise RecordError("Restore archived groups before removing them from the organization")


def remove_missing_members(flow, removed_ids):
    """Retire references when existing graph operations remove their states."""
    groups = flow.get("analysisGroups")
    if not groups or not removed_ids:
        return
    for group in groups:
        group["stateIds"] = [sid for sid in group["stateIds"] if sid not in removed_ids]
    by_id = {group["id"]: group for group in groups}
    retained = _ancestors(by_id, (group["id"] for group in groups if group["stateIds"]))
    flow["analysisGroups"] = [group for group in groups if group["id"] in retained]
    archives = flow.get("groupArchives", {})
    for ident in archives.keys() - retained:
        del archives[ident]
    if not archives:
        flow.pop("groupArchives", None)
    if not retained:
        flow.pop("groupGuidance", None)
