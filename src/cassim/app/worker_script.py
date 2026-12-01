"""The script of a device's engine worker (`cassim.app.web`): kept apart from that module, which
only the browser can import, so that a test can read what a device's worker will run."""

ENGINE_JS = """
let py = null;
self.onmessage = async (e) => {
  const m = e.data;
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
import cassim.devices.__ENGINE_DIALECT__.dialect  # registers the dialect
from cassim.core.dialect import dialect_named
core = EngineCore(dialect_named("__ENGINE_DIALECT__"))
def handle(message):
    m = json.loads(message)
    if m["op"] == "run":
        return json.dumps(core.apply(int(m["problem"]), m["ops"]))
    core.reset({int(k): v for k, v in m["journals"].items()})
    return "{}"
`);
      postMessage({id: m.id, ok: true, value: "{}"});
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
