"""The script of a device's engine worker (`cassim.app.web`): kept apart from that module, which
only the browser can import, so that a test can read what a device's worker will run."""

ENGINE_JS = """
let py = null;
let said = [];     // what the person did in the live run going on, not yet handed to it
let wake = null;   // ends that run's rest early
let work = Promise.resolve();
const turn = new MessageChannel();  // lets messages in without setTimeout's least wait
const rest = (seconds) => new Promise((done) => {
  if (said.length) { done(); return; }
  if (seconds === 0) { turn.port1.onmessage = done; turn.port2.postMessage(0); return; }
  const timer = seconds === null ? null : setTimeout(done, seconds * 1000);
  wake = () => { clearTimeout(timer); done(); };
});
const live = async (m) => {
  py.globals.get("start_live")(m.message);
  const advance = py.globals.get("advance_live");
  while (true) {
    const update = JSON.parse(advance(JSON.stringify(said.splice(0))));
    if (update.reply !== null) return JSON.stringify(update.reply);
    if (update.news !== null) {
      postMessage({id: m.id, news: true, value: JSON.stringify(update.news)});
    }
    await rest(update.wait);
    wake = null;
  }
};
self.onmessage = (e) => {
  if (e.data.op === "said") {  // heard between two slices of the live run
    said.push(JSON.parse(e.data.message));
    if (wake) wake();
  } else {
    work = work.then(() => handleMessage(e.data));  // the others one at a time, in order
  }
};
const handleMessage = async (m) => {
  try {
    if (m.op === "boot") {
      // cassim.zip holds the engine and SymPy as bytecode (tools/publish.py), so nothing is
      // installed here; it downloads while Pyodide starts.
      const zip = fetch(m.zipUrl).then((r) => r.arrayBuffer());
      const mod = await import(m.pyodideUrl);
      py = await mod.loadPyodide();
      py.unpackArchive(await zip, "zip", {extractDir: "/cassim_lib"});
      py.runPython(`
import sys, json
sys.path.insert(0, "/cassim_lib")
from __ENGINE_MODULE__ import EngineCore
from cassim.device.live import LiveRun
import cassim.devices.__ENGINE_DIALECT__.dialect  # registers the dialect
from cassim.core.dialect import dialect_named
core = EngineCore(dialect_named("__ENGINE_DIALECT__"))
def handle(message):
    m = json.loads(message)
    if m["op"] == "run":
        return json.dumps(core.apply(int(m["problem"]), m["ops"]))
    core.reset({int(k): v for k, v in m["journals"].items()})
    return "{}"
run = None
def start_live(message):
    global run
    m = json.loads(message)
    run = LiveRun(core, int(m["problem"]), m["ops"])
def advance_live(said):
    return json.dumps(run.advance(json.loads(said)))
`);
      postMessage({id: m.id, ok: true, value: "{}"});
    } else if (m.op === "live") {
      said = [];
      postMessage({id: m.id, ok: true, value: await live(m)});
    } else {
      postMessage({id: m.id, ok: true, value: py.globals.get("handle")(m.message)});
    }
  } catch (err) {
    postMessage({id: m.id, ok: false, value: String(err)});
  }
};
"""


def worker_source(module: str, dialect: str) -> str:
    """The worker's script for a device: its engine module, and the dialect its sessions use."""
    return ENGINE_JS.replace("__ENGINE_MODULE__", module).replace("__ENGINE_DIALECT__", dialect)
