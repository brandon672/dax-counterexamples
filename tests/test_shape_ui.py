"""Matrix opt-in and side-by-side evidence in the script-free probe report."""
import os
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

if not __package__:
    import _checkout

from probe_report import render
from probe_templates import templates
from studio import Studio, listener


def fixture():
    spec = next(t["schema"] for t in templates() if t["id"] == "retail")
    spec["query_axioms"] = ["grouping_invariance"]
    choice = dict(entities=["Cedar"], dates=["2025-01-01"])
    groups = [dict(table="Stores", column="Store", rolled=False, value="Cedar")]
    plan = dict(schema=spec, measure_name="Revenue", strategy="adaptive",
                expression="IF(ISINSCOPE(Stores[Store]),2,1) * SUM(Sales[Amount])", budget=4)

    def cell(scoped):
        return dict(actual=50 if scoped else 25, error=False, visible_by_table={"Sales": [7]},
                    members=choice, selection=choice, scope=[scoped, False], one=[True, True],
                    fields=[["Stores", "Store"], ["Calendar", "Date"]], rolled=[False, False],
                    shape="Entity group" if scoped else "Slicer only")

    result = dict(operator="matrix_shape", state="metamorphic_violation", axiom="grouping_invariance",
                  cells=[cell(False), cell(True)], groups=groups)
    case = dict(groups=groups, axiom=result["axiom"], selection=choice,
                tables={"Sales": [dict(LineID=7, Store="Cedar", SoldOn="2025-01-01", Amount=25)]})
    keys = ["row Sales [LineID]=7", "entities Cedar", "dates 2025-01-01", "group Stores[Store]"]
    trace = dict(one_minimal=True, minimal=keys,
                 certificate=[dict(removed=k, matches=False, evaluation=i) for i, k in enumerate(keys)],
                 evaluations=[dict(verdict=dict(matches=False, reason="contract_precondition_lost")) for _ in keys])
    return dict(plan=plan, steps=[result], receipts={}, ranking=[], scope=None,
                reduction=dict(case=case, trace=trace, after=result))


class ShapeReportTests(unittest.TestCase):
    def test_flags_rows_and_proof_in_offline_report(self):
        data = fixture()
        page = render(data)
        self.assertNotIn("<script", page)
        for text in ("Slicer only", "Entity group", "Sales · visible IDs", "ISINSCOPE", "HASONEVALUE",
                     "Rolled up", "Effective entities", "group Stores[Store]", "1-minimal certificate · 4 checks"):
            self.assertIn(text, page)
        self.assertIn('class="reading"><th scope="row">Output</th><td>25</td><td>50</td>', page)
        self.assertIn('class="delta"><th scope="row">ISINSCOPE</th><td>False</td><td>True</td>', page)
        data["reduction"]["trace"]["certificate"][-1]["matches"] = True
        with self.assertRaises(ValueError):
            render(data)

    def test_shape_history_survives_errors_and_no_hit(self):
        data = fixture()
        data["reduction"] = None
        step = data["steps"][0]
        step["groups"][0]["value"] = "<img src=x>"
        for cell in step["cells"]:
            cell["actual"] = None
        step["state"] = "self_consistent"
        page = render(data)
        self.assertIn("No violation observed", page)
        self.assertIn("BLANK", page)
        self.assertNotIn("<img", page)
        self.assertIn("&lt;img src=x&gt;", page)
        step["state"] = "runtime_error"
        step["cells"][0]["error"] = True
        self.assertIn("<td>Error</td><td>BLANK</td>", render(data))
        step.update(state="inapplicable", cells=[])
        self.assertIn("No comparable pair", render(data))

    @unittest.skipUnless(os.environ.get("DAXLAB_TEST_BROWSER") == "1", "opt in with Node and Playwright")
    def test_matrix_selectors_and_sandbox_comparison(self):
        # The runner stands in for Tabular. Model validation and the iframe
        # are the real Studio paths, including its restrictive sandbox.
        submitted = []

        def run(plan, output):
            submitted.append(plan["schema"]["query_axioms"])
            output.mkdir()
            (output / "report.html").write_text(render(fixture()), encoding="utf-8")
            (output / "evidence.zip").write_bytes(b"stub")
            return dict(status="violation", axiom="grouping_invariance", steps=1, checks=4)

        app = Studio(self.enterContext(TemporaryDirectory()), enabled=True, probe_runner=run)
        server = self.enterContext(listener(app))
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .03}, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        script = """
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const url = process.argv[1];
(async () => {
  const browser = await chromium.launch({executablePath:process.env.DAXLAB_CHROMIUM});
  try {
    for (const width of [1366,390]) {
      const page = await browser.newPage({viewport:{width,height:840}});
      const errors = [];
      page.setDefaultTimeout(7000);
      page.on('pageerror', e=>errors.push(e.message));
      page.on('console', m=>{if (m.type()==='error') errors.push(m.text());});
      page.on('request', r=>{if (!r.url().startsWith(url+'/')) errors.push(r.url());});
      await page.goto(url+'/probe');
      await page.click('[data-template="retail"]');
      const schema = async ()=>JSON.parse(await page.inputValue('#schema'));
      const grouping = '#matrix-grouping_invariance', levels = '#matrix-hierarchy_rollup_consistency';
      assert(await page.isDisabled(levels));
      assert.equal(await page.isChecked(grouping),false);
      const before = await schema();
      await page.check(grouping);
      assert.deepEqual((await schema()).axioms, before.axioms);
      assert.deepEqual((await schema()).query_axioms, ['grouping_invariance']);
      const model = await schema();
      model.schema.Stores.Region = "string";
      model.hierarchy = [["Stores","Region"],["Stores","Store"]];
      model.query_axioms = ["subtotal_consistency","hierarchy_rollup_consistency"];
      await page.fill('#schema', JSON.stringify(model));
      assert(await page.isChecked(levels));
      assert(await page.isChecked('#matrix-subtotal_consistency'));
      assert.equal(await page.isChecked(grouping),false);
      await page.uncheck(levels);
      await page.uncheck('#matrix-subtotal_consistency');
      assert.equal((await schema()).query_axioms,undefined);
      await page.check(grouping);
      await page.fill('#formula','IF(ISINSCOPE(Stores[Store]),2,1) * SUM(Sales[Amount])');
      await page.click('#run');
      const report = page.frameLocator('#report');
      await report.locator('#proof summary').click();
      await report.locator('#matrix-1 summary').click();
      const pair = report.locator('#matrix-1 table.matrix');
      assert.match(await pair.innerText(), /HASONEVALUE/);
      assert(await pair.evaluate(e=>e.scrollWidth<=e.clientWidth+1));
      assert(await report.locator('html').evaluate(e=>e.scrollWidth<=innerWidth));
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
        url = f"http://127.0.0.1:{server.server_port}"
        subprocess.run(["node", "-e", script, url], check=True, timeout=45)
        self.assertEqual(submitted, [["grouping_invariance"]] * 2)
