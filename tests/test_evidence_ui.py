"""Exercise the custom run summary and the offline Studio condition preview."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import Mock, patch

if not __package__:
    import _checkout

import probe
import probe_report
from probe_templates import templates
from studio import Handler, Studio, listener


def sample():
    schema = next(t["schema"] for t in templates() if t["id"] == "retail")
    formula = "High sales = CALCULATE(SUM(Sales[Amount]), Sales[Amount] > 10000)"
    quality = dict(level="Low", generator="baseline-v2", eligible=0, contexts=2, nonempty=2,
                   selections=2, states=2, distinct_outputs=1,
                   conditions=[dict(text="Sales[Amount] > 10000", yes=0, no=4, unknown=0)],
                   boundaries=[dict(text="10000", below=4, equal=0, above=0)],
                   unsupported=[], reasons=["No generated row satisfies Sales[Amount] > 10000."])
    plan = probe.probe_plan(schema=schema, expression=formula, generator="baseline-v2")
    step = dict(state="self_consistent", axiom="idle_member_invariance", operator="F1_idle_entity",
                cells=[dict(actual=0, error=False), dict(actual=0, error=False)])
    return dict(plan=plan, steps=[step], receipts={}, reduction=None, ranking=[], scope=None, quality=quality)


class QualityTests(unittest.TestCase):
    def test_constant_output_warning_does_not_change_verdict(self):
        data = sample()
        with redirect_stdout(StringIO()) as stream:
            probe._show_custom(data)
        terminal = stream.getvalue()
        self.assertIn("below 4, equal 0, above 0", terminal)
        html = probe_report.render(data)
        for output in (terminal, html):
            self.assertIn("No violation observed", output)
            self.assertIn("Evidence quality: Low", output)
            self.assertIn("Contexts with a matching row: 0/2", output)
            self.assertIn("Distinct outputs: 1", output)
            self.assertIn("do not establish which DAX branches ran", output)
        with TemporaryDirectory() as d, patch("probe._live", return_value=data):
            summary = probe.execute_plan(data["plan"], Path(d) / "job")
            self.assertEqual(summary["status"], "no_violation")
            self.assertEqual(summary["quality"], dict(level="Low", reasons=data["quality"]["reasons"]))

    def test_unresolved_is_distinct_from_no_match_and_every_field_is_escaped(self):
        data = sample()
        q = data["quality"]
        payload = "</td><script>1</script>"
        q.update(eligible=None, unsupported=[payload], reasons=[payload])
        q["conditions"][0]["text"] = payload
        q["boundaries"][0]["text"] = payload
        html = probe_report.render(data)
        self.assertIn("Contexts with a matching row: unknown", html)
        self.assertEqual(html.count("&lt;script&gt;"), 4)
        self.assertNotIn("<script", html)
        data["steps"][0]["state"] = "runtime_error"
        error = probe_report.render(data)
        self.assertIn("<h1>Execution errors</h1>", error)
        self.assertNotIn("No violation observed", error)
        data.pop("quality")
        self.assertNotIn('id="quality"', probe_report.render(data))

    def test_local_preview_and_generator_choice(self):
        plan = sample()["plan"]
        payload = dict(schema=plan["schema"], formula=plan["expression"], generator="baseline-v2")
        request = Mock(path="/api/probe/risks")
        with patch("probe._live", side_effect=AssertionError("Started engine")):
            Handler._probe_post(request, "owner", json.dumps(payload).encode())
        result = request._reply.call_args.args[1]
        self.assertEqual(result["conditions"], ["Sales[Amount] > 10000"])
        self.assertEqual(result["unsupported"], [])
        request.app.start.assert_not_called()
        request.path = "/api/probe/run"
        request.app.start.return_value = 202, {}
        for generator in ("baseline-v2", "conditioned-v1"):
            data = dict(payload, generator=generator)
            Handler._probe_post(request, "owner", json.dumps(data).encode())
            self.assertEqual(request.app.start.call_args.args[2]["generator"], generator)
        for data in (dict(payload, generator="other"), dict(task="04", formula="1", generator="baseline-v2")):
            Handler._probe_post(request, "owner", json.dumps(data).encode())
            self.assertEqual(request._error.call_args.args[0], 400)
        self.assertEqual(request.app.start.call_count, 2)

    @unittest.skipUnless(os.environ.get("DAXLAB_TEST_BROWSER") == "1", "opt in with Node and Playwright")
    def test_generator_and_no_match_in_browser(self):
        # Exercise the full local HTTP path. The worker returns a prepared
        # constant result so this test can run without a Tabular installation.
        submitted = []

        def run(plan, output):
            submitted.append(plan["generator"])
            with patch("probe._live", return_value=sample()):
                return probe.execute_plan(plan, output)

        temp = self.enterContext(TemporaryDirectory())
        app = Studio(temp, enabled=True, probe_runner=run)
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
    for (const width of [1366, 390]) {
      const page = await browser.newPage({viewport:{width,height:844}});
      const errors = [];
      page.setDefaultTimeout(6000);
      page.on('pageerror', e => errors.push(e.message));
      page.on('console', m => { if (m.type()==='error') errors.push(m.text()); });
      page.on('request', r => { if (!r.url().startsWith(url+'/')) errors.push(r.url()); });
      await page.goto(url+'/probe');
      await page.click('[data-template="retail"]');
      assert.equal(await page.inputValue('#generator'), 'conditioned-v1');
      await page.fill('#formula','CALCULATE(SUM(Sales[Amount]),Sales[Amount]>[Target])');
      await page.locator('#conditionPreview .attention').waitFor();
      await page.fill('#formula','High sales = CALCULATE(SUM(Sales[Amount]), Sales[Amount] > 10000)');
      await page.getByText('Sales[Amount] > 10000', {exact:true}).waitFor();
      await page.selectOption('#generator','baseline-v2');
      await page.locator('#conditionHint').filter({hasText:'Random rows'}).waitFor();
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.click('#run');
      await page.locator('#resultTitle').filter({hasText:'No violation observed'}).waitFor();
      assert.match(await page.innerText('#resultText'), /Evidence quality: Low/);
      const frame = page.frameLocator('#report');
      await frame.locator('#conditions summary').click();
      assert((await frame.locator('#quality').innerText()).includes('matching row: 0/2'));
      assert(await frame.locator('html').evaluate(e => e.scrollWidth <= innerWidth));
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.selectOption('#task','03');
      assert(await page.isHidden('#conditionPreview') && await page.isHidden('#generator'));
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(e => {console.error(e); process.exitCode=1;});
"""
        url = f"http://127.0.0.1:{server.server_port}"
        subprocess.run(["node", "-e", script, url], check=True, timeout=50)
        self.assertEqual(submitted, ["baseline-v2", "baseline-v2"])
