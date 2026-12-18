import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from saigen.agent_shortcuts import ORGANIZATION_PATHS
from saigen.analysis_groups import replace, show
from saigen.bookmarks import canvas_status, set_saved
from saigen.records import Conflict, RecordError
from saigen.state_archive import set_archived
from saigen.store import Store
from saigen.story import archive_index, read
from saigen.views import CanvasView
from saigen.workspace import setup


class AnalysisGroupsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = Store(self.root)
        self.store.init("Group test")
        source = self.root / "source.tsv"
        source.write_text("sample\tvalue\na\t1\n")
        self.store.snapshot("Shared input", [source], ident="input")
        self.before = self.store.edit([
            {"op": "add_state", "id": "counts", "value": {"title": "Counts", "x": 340}},
            {"op": "add_state", "id": "model", "value": {"title": "Model", "x": 680}},
            {"op": "add_action", "id": "fit", "value": {
                "from": ["input", "counts"], "to": "model", "label": "Fit model", "command": "fit.py",
            }},
        ], self.store.flow()["revision"])
        self.group = {"id": "analysis", "title": "One analysis", "stateIds": ["counts", "model"],
                      "reason": "These results belong to the same dataset."}

    def cli(self, *arguments):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "saigen", "--project", str(self.root), *arguments],
            text=True, capture_output=True, timeout=10, check=True,
        )
        return json.loads(result.stdout)

    def test_nested_archive_restore_and_undo_preserve_records(self):
        layout = [
            {**self.group, "stateIds": []},
            {"id": "qc", "parentId": "analysis", "title": "QC", "stateIds": ["input"]},
            {"id": "counting", "parentId": "analysis", "title": "Counting", "stateIds": ["counts"]},
        ]
        saved = replace(self.store, layout, self.before["revision"], "Human")
        set_saved(self.store, "counts", True)
        individually = set_archived(self.store, "input", True, saved["revision"], "Human")
        def group_edit(op, ident, current):
            return self.store.edit([{"op": op, "groupId": ident}], current["revision"])

        child = group_edit("archive_group", "qc", individually)
        parent = group_edit("archive_group", "analysis", child)
        self.assertEqual(set(show(Store(self.root))["archivedGroupIds"]), {"analysis", "qc", "counting"})
        self.assertEqual(CanvasView(Store(self.root)).flow()["groupArchivedStates"],
                         {"input": "qc", "counts": "analysis"})
        self.assertEqual([entry["id"] for entry in archive_index(self.store)], ["input"])
        self.assertEqual(read(self.store, "model")["actions"][0]["from"], ["input", "counts"])

        changed = [*layout[:2], {**layout[2], "stateIds": ["counts", "model"]}]
        with self.assertRaisesRegex(RecordError, "archived branch"):
            replace(self.store, changed, parent["revision"], "AI agent", extend_only=True)
        restored = group_edit("restore_archived_group", "analysis", parent)
        self.assertEqual(restored["groupArchives"], child["groupArchives"])
        self.assertEqual(restored["stateArchives"], individually["stateArchives"])
        self.assertEqual(canvas_status(self.store)["bookmarks"], ["counts"])
        undone = self.store.undo(restored["revision"], restored["revision"])
        self.assertEqual(undone["groupArchives"], parent["groupArchives"])
        for key in ("analysisGroups", "states", "actions", "artifacts", "stateArchives"):
            self.assertEqual(undone[key], individually[key])

    def test_group_archive_blocks_running_descendant(self):
        self.store.begin("Running QC", ["input"], ["qc"], "Human", "", [], [], {}, {}, ident="running")
        saved = replace(self.store, [
            {**self.group, "stateIds": []},
            {"id": "qc", "parentId": "analysis", "title": "QC", "stateIds": ["running"]},
        ], self.store.flow()["revision"], "Human")
        with self.assertRaisesRegex(RecordError, "Running QC"):
            self.store.edit([{"op": "archive_group", "groupId": "analysis"}], saved["revision"])
        self.assertEqual(show(self.store), saved)

    def test_save_and_revise_through_cli_without_changing_analysis(self):
        before_events = self.store.events()
        old = self.cli("groups", "show")
        self.assertEqual(old["groups"], [])
        path = self.root / "groups.json"
        path.write_text(json.dumps([self.group]))
        saved = self.cli("groups", "save", "--file", str(path), "--revision", str(old["revision"]))
        self.assertEqual(saved, self.cli("groups", "show"))
        self.assertEqual(saved["groups"], [self.group])
        after = self.store.flow()
        for key in ("states", "actions", "artifacts"):
            self.assertEqual(after[key], self.before[key])
        self.assertEqual(self.store.events()[:-1], before_events)
        self.assertEqual(self.store.events()[-1]["kind"], "canvas.groups.updated")
        edited = {**self.group, "title": "Renamed", "stateIds": ["model"]}
        again = replace(self.store, [edited], saved["revision"], "AI agent")
        self.assertEqual(again["groups"], [edited])
        self.assertEqual(replace(self.store, [], again["revision"], "AI agent")["groups"], [])

    def test_reject_overlaps_missing_states_and_stale_saves_atomically(self):
        rev = self.before["revision"]
        for groups in (
            [self.group, {**self.group, "id": "other", "title": "Other"}],
            [{**self.group, "stateIds": ["missing"]}],
            [{**self.group, "stateIds": ["model", "model"]}],
            [{**self.group, "stateIds": []}],
        ):
            with self.assertRaises(RecordError):
                replace(self.store, groups, rev, "AI agent")
            self.assertEqual(show(self.store), {"revision": rev, "groups": []})
        replace(self.store, [self.group], rev, "AI agent")
        with self.assertRaises(Conflict):
            replace(self.store, [], rev, "AI agent")

    def test_maintain_agreed_phases_through_cli_and_undo(self):
        path = self.root / "groups.json"
        def save(groups, *options):
            path.write_text(json.dumps(groups))
            return self.cli("groups", "save", "--revision", str(self.store.flow()["revision"]),
                            "--file", str(path), *options)

        rule = "Group by phase. Leave shared input and cross-phase QC outside."
        fit, de_state = self.store.begin("Differential expression", ["input"], ["example", "fit"],
                                         "Tester", "", [], [], {}, {}, ident="de_result")
        self.store.finish(fit, "completed", 0, [], [])
        de = {"id": "de", "title": "Differential expression", "stateIds": [de_state]}
        agreed = save([de], "--guidance", rule)
        for key, title in [("go", "GO enrichment"), ("hallmark", "Hallmark enrichment"), ("qc", "Shared QC")]:
            aid, _ = self.store.begin(title, [de_state], ["example", key], "Tester", "", [], [], {}, {}, ident=key)
            self.store.finish(aid, "completed", 0, [], [])
        analysis = self.store.flow()
        pathway = {"id": "pathways", "title": "Pathway enrichment", "stateIds": ["go"]}
        first = save([de, pathway], "--extend-only")
        pathway["stateIds"].append("hallmark")
        added = save([de, pathway], "--extend-only")
        self.assertEqual(added["guidance"], rule)
        self.assertEqual(added["groups"][-1]["stateIds"], ["go", "hallmark"])
        self.assertEqual(save([{**pathway, "stateIds": ["hallmark", "go"]}, de], "--extend-only"), added)
        self.assertEqual(self.cli("groups", "show"), added)
        self.assertTrue(self.store.events()[-1]["undoable"])
        for key in ("states", "actions", "artifacts"):
            self.assertEqual(self.store.flow()[key], analysis[key])
        with self.assertRaises(Conflict):
            self.store.undo(first["revision"], added["revision"])
        undone = self.store.undo(added["revision"], added["revision"])
        self.assertEqual(undone["analysisGroups"], first["groups"])
        undone = self.store.undo(first["revision"], undone["revision"])
        self.assertEqual(undone["analysisGroups"], agreed["groups"])
        self.assertEqual(undone["groupGuidance"], rule)
        for key in ("states", "actions", "artifacts"):
            self.assertEqual(undone[key], analysis[key])

    def test_additions_cannot_reorganize_existing_results(self):
        rev = self.before["revision"]
        with self.assertRaises(RecordError):
            replace(self.store, [self.group], rev, "Agent", extend_only=True)
        saved = replace(self.store, [self.group], rev, "Human")
        for groups in ([], [{**self.group, "title": "Other"}], [{**self.group, "stateIds": ["model"]}]):
            with self.subTest(groups=groups), self.assertRaises(RecordError):
                replace(self.store, groups, saved["revision"], "Agent", extend_only=True)
            self.assertEqual(show(self.store), saved)

    def test_removed_members_do_not_reattach_to_a_reused_state_id(self):
        saved = replace(self.store, [self.group], self.before["revision"], "AI agent")
        after = self.store.edit([{"op": "delete_state", "id": "model"}], saved["revision"])
        self.assertEqual(after["analysisGroups"][0]["stateIds"], ["counts"])
        after = self.store.edit([{"op": "delete_state", "id": "counts"}], after["revision"])
        self.assertEqual(after["analysisGroups"], [])
        restored = self.store.undo(after["revision"], after["revision"])
        self.assertIn("counts", [state["id"] for state in restored["states"]])
        self.assertEqual(restored["analysisGroups"], [])

    def test_nested_groups_allow_variable_depth_and_retire_empty_ancestors(self):
        groups = [
            {"id": "inner", "parentId": "stage", "title": "Modeling", "stateIds": ["model"]},
            {"id": "stage", "parentId": "big", "title": "Phase", "stateIds": []},
            {"id": "big", "title": "Cell analysis", "stateIds": ["counts"]},
            {"id": "shared", "title": "Modeling", "stateIds": ["input"]},
        ]
        rev = self.before["revision"]
        for bad_parent in ("inner", "unknown", "stage"):
            invalid = [{**groups[0], "parentId": bad_parent}, groups[1],
                       {**groups[2], "parentId": "inner"}, groups[3]]
            with self.assertRaises(RecordError):
                replace(self.store, invalid, rev, "AI agent")
        saved = replace(self.store, groups, rev, "AI agent")
        self.assertEqual([g.get("parentId") for g in saved["groups"]], ["stage", "big", None, None])
        after = self.store.edit([{"op": "delete_state", "id": "model"}], saved["revision"])
        self.assertEqual([g["id"] for g in after["analysisGroups"]], ["big", "shared"])

    def test_setup_generates_organization_shortcuts(self):
        workspace = self.root / "agent"
        setup(workspace, list(ORGANIZATION_PATHS), ".", [])
        for agent, path in ORGANIZATION_PATHS.items():
            skill = (workspace / path).read_text()
            self.assertIn("refine the proposal", skill)
            self.assertIn("save it after agreement", skill)
            self.assertIn("saigen-record/SKILL.md", skill)
            self.assertIn("description:", skill)
            if agent == "codex":
                self.assertIn("name: saigen-organize", skill)

    def test_overview_layout_is_saved_and_undone_without_moving_states(self):
        groups = [{"id": "results", "title": "Results", "stateIds": ["model"]}]
        revision = replace(self.store, groups, self.before["revision"], "Agent")["revision"]
        layout = {"scale": .5, "cards": [
            {"id": "input", "x": 64, "y": 65},
            {"id": "group:results", "x": 560, "y": 67},
        ]}
        saved = self.store.edit([{"op": "edit_overview", "layout": layout}], revision)
        self.assertEqual(saved["states"], self.before["states"])
        self.assertEqual(saved["actions"], self.before["actions"])
        self.assertEqual(set(saved["overviewLayouts"]), {"group:results|input"})
        self.assertEqual(self.store.flow()["overviewLayouts"], saved["overviewLayouts"])
        with self.assertRaises(RecordError):
            self.store.edit([{"op": "edit_overview", "layout": {**layout, "cards": [
                {"id": "group:unknown", "x": 12, "y": 40},
            ]}}], saved["revision"])
        undone = self.store.undo(saved["revision"], saved["revision"])
        self.assertNotIn("overviewLayouts", undone)
        self.assertEqual(undone["states"], self.before["states"])
