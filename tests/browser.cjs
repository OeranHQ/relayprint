/* Optional reproducible browser check. Uses an installed Playwright and Chromium. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const { createInterface } = require("node:readline");
const { chromium } = require("playwright");
const root = path.resolve(__dirname, "..");

async function run() {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), "agent-forensics-browser-"));
  const proc = spawn(process.env.PYTHON || "python3", ["-m", "forensics", "serve", "--port", "0", "--data-dir", temp],
    { cwd: root, stdio: ["ignore", "pipe", "inherit"] });
  const stopped = once(proc, "exit");
  let browser;
  try {
    const read = createInterface({ input: proc.stdout });
    const first = await Promise.race([once(read, "line").then(([line]) => line), stopped.then(() => { throw Error("Server exited during startup"); })]);
    const url = first.match(/http:\/\/127\.0\.0\.1:\d+/)[0];
    browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined });
    const page = await browser.newPage({viewport:{width:1440,height:1000}});
    const errors = [];
    page.on("pageerror", error => errors.push(String(error)));
    page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
    await page.goto(url);
    await page.getByRole("heading", { name: "Delivery note update" }).waitFor();
    assert.equal(await page.locator(".map .node").count(), 6);
    if (process.env.SCREENSHOT_DIR) await page.screenshot({path:path.join(process.env.SCREENSHOT_DIR, "forensics-desktop.png")});
    await page.getByRole("button",{name:"Inspect e3, Lookup result, retriever",exact:true}).click();
    await page.getByRole("heading",{name:"Event e3"}).waitFor();
    assert.match(await page.locator("#dialog-body").innerText(), /ORD-2047/);
    await page.keyboard.press("Escape");
    await page.locator(".citation").filter({hasText:"e3 · data.entity"}).first().click();
    assert.match(await page.locator("#dialog-body").innerText(), /Cited field/);
    await page.getByRole("button",{name:"Close dialog"}).click();
    await page.getByRole("button",{name:"Human review",exact:true}).click();
    await page.getByLabel("Review note").fill("Reviewed the receipt in the test case.");
    await page.getByRole("button",{name:"Save review",exact:true}).click();
    await page.getByText("Reviewed the receipt in the test case.",{exact:true}).waitFor();
    await page.getByLabel("Evidence profile").selectOption("P1");
    await page.getByText("This diagnosis is awaiting its first review.").waitFor();
    await page.getByRole("button",{name:"Overview",exact:true}).click();
    await page.getByText("Insufficient evidence",{exact:true}).waitFor();
    assert.equal(await page.locator(".map .node").count(), 2);
    await page.getByRole("button",{name:"Export report"}).click();
    const event = page.waitForEvent("download");
    await page.getByRole("link",{name:"Download investigation JSON"}).click();
    const download = await event;
    const result = JSON.parse(fs.readFileSync(await download.path(), "utf8"));
    assert.equal(result.view.profile, "P1"); assert.equal(result.reviews.length,0);
    await page.keyboard.press("Escape");
    await page.getByLabel("Evidence profile").selectOption("P0");
    await page.locator(".map .node").nth(5).waitFor();
    await page.getByLabel("Service visibility").selectOption("order_lookup");
    await page.getByRole("heading",{name:"Service boundary case"}).waitFor();
    assert.equal(await page.locator(".map .node").count(), 4);
    await page.getByRole("button",{name:"Evidence timeline",exact:true}).click();
    await page.getByLabel("Find a visible event").fill("planner");
    assert.equal(await page.locator("tbody tr").count(),1);
    await page.getByRole("button",{name:"Import trace",exact:true}).click();
    await page.getByLabel("Evidence file").setInputFiles(path.join(root, "examples/request-selection.json"));
    await page.getByRole("button",{name:"Import and investigate"}).click();
    await page.getByText("Imported case",{exact:true}).waitFor();
    assert.equal(await page.locator("#case-count").textContent(),"4");
    await page.getByRole("navigation",{name:"Cases"}).getByRole("button",{name:/run-101/}).click();
    await page.getByRole("heading",{name:"Delivery note update"}).waitFor();
    await page.setViewportSize({width:390,height:844});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true);
    if (process.env.SCREENSHOT_DIR) await page.screenshot({path:path.join(process.env.SCREENSHOT_DIR, "forensics-mobile.png")});
    assert.deepEqual(errors,[]);
    console.log("Browser checks passed for desktop, mobile, case import, graph navigation, citation inspection, masks, review isolation and report download.");
  } finally {
    if (browser) await browser.close();
    proc.kill();
    await stopped;
    fs.rmSync(temp,{recursive:true,force:true});
  }
}
run().catch(error => {console.error(error); process.exitCode = 1;});
