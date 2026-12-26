// The Python test supplies a temporary Studio instance with the native worker disabled.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const files = JSON.parse(fs.readFileSync(0, "utf8"));
const base = process.argv[2];

async function exercise(browser, width, height) {
  const page = await browser.newPage({viewport:{width,height}});
  page.setDefaultTimeout(6000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", msg => {
    if (["error", "warning"].includes(msg.type())) errors.push(msg.text());
  });
  page.on("request", req => {
    if (!req.url().startsWith(base + "/")) errors.push(req.url());
  });
  const capture = async name => {
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    const folder = process.env.DAXLAB_SCREENSHOTS;
    if (folder) await page.screenshot({path:path.join(folder, "probe-"+width+"-"+name+".png")});
  };
  await page.goto(base+"/probe");
  assert.match(await page.title(), /Context Probe/);
  await page.click('[data-template="inventory"]');
  const model = async () => JSON.parse(await page.inputValue("#schema"));
  const stock = await model();
  const additive = "#axis-additive_partition";
  assert.equal(await page.inputValue(additive), "entity");
  await page.selectOption(additive, "date");
  assert.deepEqual((await model()).axioms, ["idle_member_invariance","additive_partition@date"]);
  await page.uncheck("#rule-idle_member_invariance");
  assert.deepEqual((await model()).axioms, ["additive_partition@date"]);
  await page.fill("#schema", "{");
  assert(await page.isDisabled(additive));
  await page.fill("#schema", JSON.stringify(stock,null,2));
  assert.equal(await page.inputValue(additive), "entity");
  assert(await page.isChecked("#rule-idle_member_invariance"));
  await page.waitForSelector("#measureName:text('Closing Units')");
  assert(await page.isDisabled("#run"));
  await page.locator("#schema").evaluate(el => { el.blur(); el.scrollTop = 0; });
  await page.evaluate(() => scrollTo(0,0));
  await capture("inventory");

  for (const [name,buffer] of [["model.json",Buffer.from(files.schema)],
                              ["model.bim",Buffer.from("\uFEFF"+files.bim)],
                              ["shop.pbit",Buffer.from(files.pbit,"base64")]]) {
    await page.setInputFiles("#upload", {name,mimeType:"application/octet-stream",buffer});
    await page.locator("#fileStatus").filter({hasText:name+" · "}).waitFor();
    if (name.endsWith("json")) {
      assert.deepEqual(await model(), JSON.parse(files.schema));
      assert(await page.isHidden("#measurePicker"));
      continue;
    }
    assert.equal(await page.locator("#measures option").count(),3);
    await page.selectOption("#measures","1");
    await page.waitForSelector("#measureName:text('Cash Received')");
    assert.match(await page.inputValue("#formula"), /^Cash Received = .*[\s\S]*USERELATIONSHIP/);
    assert((await model()).relationships.some(r => r.fromColumn === "PaidOn" && !r.active));
  }
  await page.locator("#browse").evaluate(e => e.scrollIntoView({block:"center"}));
  await capture("import");
  const edit = await page.inputValue("#formula");
  await page.click("#preview");
  const report = page.frameLocator("#report");
  for (const part of ["a","b","union"]) {
    await report.locator('label[for="pick-'+part+'"]').click();
    assert(await report.locator("#view-"+part).isVisible());
  }
  await page.locator("#outcome").evaluate(el => el.scrollIntoView({block:"start"}));
  // The report runs in a script-free sandbox. Keep the viewport under
  // browser control while exercising the radio buttons and details element.
  await capture("preview");
  await report.locator("#proof summary").click();
  assert.equal(await report.locator("#proof tbody tr").count(),8);
  assert(await report.locator("html").evaluate(el => el.scrollWidth <= innerWidth));
  await report.locator("#proof summary").scrollIntoViewIfNeeded();
  await capture("certificate");
  for (const [link,ext] of [["#archive","zip"],["#html","html"]]) {
    const download = page.waitForEvent("download");
    await page.click(link);
    const file = await download;
    assert(file.suggestedFilename().endsWith("."+ext));
    assert.equal(await file.failure(),null);
  }
  assert.equal(await page.inputValue("#formula"),edit);
  await page.click('[data-template="inventory"]');
  assert(await page.isHidden("#outcome"));
  assert.deepEqual(await model(),stock);
  assert.deepEqual(errors,[]);
  await page.close();
}

(async () => {
  const browser = await chromium.launch({executablePath:process.env.DAXLAB_CHROMIUM});
  try {
    await exercise(browser,1366,900);
    await exercise(browser,390,844);
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
