import base64
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from saigen.store import Store
from saigen.story import append
from saigen.html_share import snapshot
from saigen.analysis_groups import replace


class HtmlShareTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root)
        self.store.init("Share test")
        table = self.root / "numbers.tsv"
        table.write_text("label\tcount\nExample\t8\n")
        figure = self.root / "figure.svg"
        figure.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle r="3"/></svg>')
        self.figure = figure.read_bytes()
        self.store.snapshot("Table and figure", [table, figure], ident="a", note="Opt-in note")
        self.store.plan("</script>Result", ["a"], "Expected output", ident="b")
        self.store.snapshot("Excluded title", [], ident="c")
        self.revision = self.store.flow()["revision"]
        replace(self.store, [{"id":"outer","title":"Outer","stateIds":[]},
                             {"id":"inner","title":"Inner","parentId":"outer","stateIds":["a","b"]},
                             {"id":"private","title":"Excluded group","stateIds":["c"]}], self.revision, "Tester")
        self.revision += 1

    def cli(self, *args, ok=True):
        proc = subprocess.run([sys.executable, "-B", "-m", "saigen", "--project", str(self.root),
                               "export", *map(str, args)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0 if ok else 2, proc.stderr)
        return json.loads(proc.stdout if ok else proc.stderr)

    def test_share_is_scoped_offline_and_read_only(self):
        dest = self.root / "analysis.html"
        scope = ["html", "--state", "a", "--state", "b", "--revision", self.revision]
        preview = self.cli(*scope, "--preview")
        self.assertEqual({a["included"] for a in preview["artifacts"]}, {"image","table"})
        self.cli(*scope, "--output", dest)
        page = dest.read_text()
        for private in ("Excluded title", "Excluded group", "Opt-in note", str(self.root), "</script>Result"):
            self.assertNotIn(private, page)
        data = json.loads(page.split('id="snapshot">')[1].split('</script>')[0])
        self.assertEqual(data["states"][1]["title"], "</script>Result")
        self.assertEqual(data["actions"][0]["from"], ["a"])
        self.assertEqual(data["actions"][0]["status"], "planned")
        self.assertEqual([g["id"] for g in data["analysisGroups"]], ["outer", "inner"])
        self.assertIn(base64.b64encode(self.figure).decode(),page)
        self.assertEqual(self.store.flow()["revision"],self.revision)
        self.cli("html","--output",dest,ok=False)
        self.assertEqual(dest.read_text(),page)

    def test_references_travel_only_with_included_explanations(self):
        ref = {'type': 'web', 'id': 'https://example.org/paper', 'location': 'Prior study, Figure 2'}
        append(self.store, {'kind': 'interpretation', 'states': ['a'], 'summary': 'Prior research',
                            'evidence': [ref]}, self.revision)
        flow = self.store.flow()
        state = snapshot(self.store, flow, ['a'], True, False)['states'][0]
        self.assertEqual(state['statements'][0]['references'], [ref])
        self.assertNotIn(ref['id'], json.dumps(snapshot(self.store, flow, ['b'], True, False)))
        self.assertNotIn(ref['id'], json.dumps(snapshot(self.store, flow, ['a'], False, False)))

    def test_missing_or_reference_files_are_marked_without_exporting_their_paths(self):
        reference = self.root / "private.txt"
        reference.write_text("external file content")
        self.store.snapshot("Referenced file", [], ident="reference", references=[reference])
        artifact = next(a for a in self.store.flow()["artifacts"].values() if a["name"] == "figure.svg")
        self.store.artifact_path(artifact).unlink()
        preview = self.cli("html", "--preview")
        modes = {a["name"]: a["included"] for a in preview["artifacts"]}
        self.assertEqual(modes["private.txt"], "Reference only")
        self.assertEqual(modes["figure.svg"], "Preserved content unavailable")
        target = self.root / "subset.html"
        self.cli("html", "--output", target, "--state", "reference", "--state", "b")
        page = target.read_text()
        self.assertNotIn("external file content", page)
        data = json.loads(page.split('id="snapshot">')[1].split('</script>')[0])
        self.assertEqual(data["actions"][0]["omitted"], 1)
        self.assertEqual(data["actions"][0]["from"], [])

    def test_preserved_script_on_root_state_is_opt_in(self):
        path = self.root / "analysis.py"
        path.write_text("print('preserved method')")
        script = self.store.capture(path, role="code")
        def attach(flow):
            flow["artifacts"][script["id"]] = script
            flow["states"][0]["code"] = {"scriptArtifacts": [script["id"]]}
            return {}, None
        self.store.update("fixture", "Tester", attach)
        ordinary = self.cli("html", "--state", "a", "--preview")
        self.assertNotIn("analysis.py", [a["name"] for a in ordinary["artifacts"]])
        dest = self.root / "with-script.html"
        self.cli("html", "--state", "a", "--include-scripts", "--output", dest)
        data = json.loads(dest.read_text().split('id="snapshot">')[1].split('</script>')[0])
        self.assertEqual(data["states"][0]["scripts"], [script["id"]])
        self.assertEqual(data["artifacts"][script["id"]]["script"], path.read_text())

    def test_revision_selection_and_json_compatibility(self):
        dest = self.root / "other.html"
        self.cli("html","--output",dest,"--revision",0,ok=False)
        self.cli("html","--output",dest,"--state","absent",ok=False)
        self.assertFalse(dest.exists())
        self.cli("html","--include-notes","--state","a","--output",dest)
        self.assertIn("Opt-in note",dest.read_text())
        filename = self.root/"legacy.json"
        self.cli(filename)
        self.assertIn("events",json.loads(filename.read_text()))

    def test_static_export_renders_links_and_embedded_outputs_without_scripts(self):
        dest = self.root / "static.html"
        scope = ["html", "--static", "--state", "a", "--state", "b", "--revision", self.revision]
        self.assertTrue(self.cli(*scope, "--preview")["static"])
        self.assertFalse(dest.exists())
        self.cli(*scope, "--output", dest)
        page = dest.read_text()
        self.assertNotRegex(page, r"<script\b|<form\b|contenteditable")
        self.assertIn('href="#state-a"', page)
        self.assertIn('id="state-a"', page)
        self.assertIn('marker-end="url(#arrow)"', page)
        self.assertIn("&lt;/script&gt;Result", page)
        self.assertIn("Outer / Inner", page)
        self.assertIn("<td>Example</td>", page)
        self.assertIn(base64.b64encode(self.figure).decode(), page)
        self.assertNotIn("Opt-in note", page)
        self.assertNotIn("Excluded title", page)
        self.assertEqual(self.store.flow()["revision"], self.revision)

    def test_static_subset_discloses_omitted_inputs_and_opted_in_material(self):
        url = "https://example.org/study"
        append(self.store, {"kind":"interpretation", "summary":"A cited interpretation", "states":["b"],
                            "evidence":[{"type":"web", "id":url, "location":"Figure 2"}]}, self.revision)
        script = self.root / "example.py"
        script.write_text('print("<example>")')
        record = self.store.capture(script, role="code")
        def attach(flow):
            flow["artifacts"][record["id"]] = record
            node = next(n for n in flow["states"] if n["id"] == "b")
            node["code"] = {"scriptArtifacts": [record["id"]]}
            return {}, None
        self.store.update("fixture", "Tester", attach)
        dest = self.root / "subset.html"
        self.cli("html", "--static", "--state", "b", "--include-notes", "--include-scripts", "--output", dest)
        page = dest.read_text()
        self.assertIn("1 input(s) outside this snapshot", page)
        self.assertIn(f'href="{url}"', page)
        self.assertIn('<details><summary>example.py</summary>', page)
        self.assertIn("&lt;example&gt;", page)
        self.assertNotIn('href="#state-a"', page)
