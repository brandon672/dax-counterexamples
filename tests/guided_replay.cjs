const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright");

async function check(browser, width) {
  const page = await browser.newPage({viewport: {width, height: 900}, offline: true});
  const errors = [];
  const fits = async () => assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
  page.setDefaultTimeout(5000);
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", e => { if (e.type() === "error") errors.push(e.text()); });
  page.on("request", r => { if (r.url().startsWith("http")) errors.push(r.url()); });
  await page.goto(pathToFileURL("docs/index.html").href);
  await fits();
  await page.click("#tab-eligibility");
  await fits();
  await page.click("#tab-witness");
  await page.click('[data-remove="2"]');
  assert.equal(await page.innerText("#ref-total"), "0");
  await page.click("#restore");
  await page.click(".guide-entry");
  await page.waitForSelector("#advance");
  await fits();

  for (const n of [15, 10, 6, 4, 3, 2]) {
    assert.equal(await page.locator(".tour tbody tr").count(), n);
    assert.deepEqual(await page.locator(".score b").allTextContents(), ["1", "0"]);
    if (n > 2) await page.click("#advance");
  }
  for (let n = 0; n < 5; n++) {
    await page.click("#cut-" + n);
    assert.equal(await page.getByRole("heading", {name: /^Sales ·/}).innerText(),
                 n < 2 ? "Sales · 1 row" : "Sales · 2 rows");
    assert.deepEqual(await page.locator(".score b").allTextContents(), n < 2 ? ["0", "0"] : []);
    await fits();
  }
  await page.click("#cut-4");
  await page.click("#inspect-tour");
  assert.equal(await page.locator("details[open]").count(), 2);
  await fits();
  await page.goBack();
  await page.waitForSelector("#advance");
  for (const view of ["budgets", "bounded", "outcomes", "witnesses", "walkthrough"]) {
    await page.click("[data-page=" + view + "]");
    await fits();
  }
  await page.click("#advance");
  assert.equal(await page.locator(".tour tbody tr").count(), 15);
  assert.deepEqual(errors, []);
  await page.close();
}

(async () => {
  const browser = await chromium.launch({executablePath: process.env.DAXLAB_CHROMIUM});
  try {
    for (const width of [1366, 390, 320]) await check(browser, width);
  } finally {
    await browser.close();
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
