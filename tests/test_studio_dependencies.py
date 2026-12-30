"""Import and select real model targets through the local Studio boundary."""
from base64 import b64encode
from http.client import HTTPConnection
import json
import os
import re
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

if not __package__:
    import _checkout
    from test_pbi_import import fixture, pbit
else:
    from .test_pbi_import import fixture, pbit

from studio import Studio, listener


def store_model():
    doc = fixture()
    date, _, sales = doc["model"]["tables"]
    date.pop("partitions")
    date["columns"][0].pop("type")
    sales["columns"][3]["dataType"] = "double"
    sales["measures"] = [
        dict(name="Revenue", expression="SUM(Sales[Amount])"),
        dict(name="Receipts", expression="CALCULATE([Revenue], USERELATIONSHIP(Sales[PaidOn], 'Date'[Date]))"),
        dict(name="Per store", expression="SUMX(VALUES(Stores[Store]), [Receipts])"),
        dict(name="Missing", expression="[Unknown revenue]"),
    ]
    return doc


class StudioDependencies(unittest.TestCase):
    def setUp(self):
        self.plans = []

        def record(plan, output):
            self.plans.append(plan)
            output.mkdir()
            (output / "report.html").write_text("<h1>Done</h1>", "utf-8")
            (output / "evidence.zip").write_bytes(b"stub")
            return dict(status="no_violation", steps=1, checks=0, evaluated=1, errors=0)

        self.app = Studio(self.enterContext(TemporaryDirectory()), enabled=True, probe_runner=record)
        server = self.enterContext(listener(self.app))
        self.url = "http://127.0.0.1:" + str(server.server_port)
        self.port = server.server_port
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .03}, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def post_model(self, fmt, payload):
        client = HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(client.close)
        client.request("GET", "/probe")
        page = client.getresponse()
        token = re.search(rb'name="dax-token" content="([^"]+)"', page.read())[1].decode()
        headers = {"Origin": self.url, "Content-Type": "application/octet-stream", "X-DAX-Token": token,
                   "Cookie": page.headers["Set-Cookie"].split(";")[0]}
        client.request("POST", "/api/probe/import?format=" + fmt, body=payload, headers=headers)
        response = client.getresponse()
        result = json.loads(response.read())
        self.assertEqual(response.status, 200, result)
        return result

    def test_metadata_does_not_count_as_execution(self):
        doc = store_model()
        for fmt, payload in (("bim", json.dumps(doc).encode()), ("pbit", pbit(doc))):
            with self.subTest(fmt=fmt):
                result = self.post_model(fmt, payload)
                self.assertNotIn("private-", json.dumps(result))
                f = result["fidelity"]
                self.assertEqual((f["total"], f["extracted"], f["reconstructable"]), (4, 4, 3))
                self.assertTrue(all(f[key] is None for key in ("executed", "eligible", "tested")))
                measures = {m["name"]: m for m in result["measures"]}
                target = measures["Per store"]
                self.assertEqual(target["direct"], ["Receipts"])
                self.assertEqual([m["name"] for m in target["schema"]["measures"]], ["Revenue", "Receipts"])
                self.assertNotIn("private-", target["definition"])
                self.assertIsNone(measures["Missing"]["schema"])
                self.assertTrue(measures["Missing"]["issues"])
        self.assertFalse(self.app.jobs)
        self.assertFalse(list(self.app.workspace.iterdir()))

    @unittest.skipUnless(os.environ.get("DAXLAB_TEST_BROWSER") == "1", "opt in with Node and Playwright")
    def test_target_drafts_and_unsupported_measure(self):
        script = r"""
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const [url,encoded]=process.argv.slice(1);
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.DAXLAB_CHROMIUM});
  try {
    for (const width of [1366,390]) {
      const page=await browser.newPage({viewport:{width,height:870}});
      const errors=[];
      page.on("request",r=>{ if (!r.url().startsWith(url+"/")) errors.push(r.url()); });
      page.on("console",m=>{ if(m.type()==="error") errors.push(m.text()); });
      page.on("pageerror",e=>errors.push(e.message));
      page.setDefaultTimeout(7500);
      await page.goto(url+"/probe");
      await page.waitForSelector("#browse:enabled");
      const upload=()=>page.setInputFiles("#upload",{
        name:"sales.pbit",mimeType:"application/octet-stream",buffer:Buffer.from(encoded,"base64")
      });
      await upload();
      await page.waitForSelector("#measurePicker:not([hidden])");
      await page.click("#fidelity summary");
      assert.match(await page.innerText("#fidelity"),/3 of 4.*reconstructed/);
      assert.match(await page.innerText("#fidelity"),/Not assessed/);
      const choose=name=>page.selectOption("#measures",{label:"Sales · "+name});
      const schema=async()=>JSON.parse(await page.inputValue("#schema"));
      await choose("Per store");
      await page.click("#dependencies summary");
      const detail=await page.innerText("#dependencies");
      for(const value of ["Revenue","Receipts","Sales[Amount]","inactive"]) assert(detail.includes(value),detail);
      assert.deepEqual((await schema()).measures.map(m=>m.name),["Revenue","Receipts"]);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      await page.check("#rule-additive_partition");
      await choose("Revenue");
      assert.equal(((await schema()).measures||[]).length,0);
      assert.equal(await page.isChecked("#rule-additive_partition"),false);
      await choose("Missing · Unsupported");
      assert.equal(await page.isEnabled("#run"),false);
      assert.equal(await page.inputValue("#schema"),"");
      assert.match(await page.innerText("#dependencies"),/Unsupported/);
      assert.equal(await page.locator("#formula").isEditable(),false);
      await choose("Per store");
      assert.equal(await page.isChecked("#rule-additive_partition"),true);
      await page.click("[data-template=retail]");
      assert.equal(await page.isVisible("#dependencies"),false);
      await page.click("[data-template=imported]");
      assert.match(await page.inputValue("#formula"),/Per store = SUMX/);
      await page.click("#run");
      await page.waitForSelector("#archive:visible");
      assert.match(await page.innerText("#fidelity"),/1 executed without errors/);
      assert.match(await page.innerText("#dependencies"),/1 applicable/);
      await upload();
      await page.waitForSelector("#dependencies[hidden]",{state:"attached"});
      await choose("Per store");
      assert.equal(await page.isChecked("#rule-additive_partition"),false);
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
        encoded = b64encode(pbit(store_model())).decode()
        subprocess.run(["node", "-e", script, self.url, encoded], check=True, timeout=60)
        self.assertEqual(len(self.plans), 2)
        for plan in self.plans:
            self.assertEqual(plan["measure_name"], "Per store")
            self.assertEqual([m["name"] for m in plan["schema"]["measures"]], ["Revenue", "Receipts"])
