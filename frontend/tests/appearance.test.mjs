import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const bootstrap = readFileSync(new URL("../public/appearance.js", import.meta.url), "utf8");
const key = "rolelens.appearance";

function initialize(storage, { blockAccess = false } = {}) {
  const window = new EventTarget();
  Object.defineProperty(window, "localStorage", {
    get() {
      if (blockAccess) throw new Error("Storage access blocked");
      return storage;
    },
  });
  const document = { documentElement: { dataset: {} } };
  runInNewContext(bootstrap, { window, document, Event });
  return {
    window,
    get appearance() { return document.documentElement.dataset.appearance; },
    select(value) { window.dispatchEvent(new CustomEvent("rolelens:set-appearance", { detail: value })); },
    notifyStorage(changedKey, area = storage) {
      window.dispatchEvent(Object.assign(new Event("storage"), { key: changedKey, storageArea: area }));
    },
  };
}

function memoryStorage(initialValue) {
  const values = new Map(initialValue === undefined ? [] : [[key, initialValue]]);
  return {
    getItem: (name) => values.get(name) ?? null,
    setItem: (name, value) => values.set(name, value),
    clear: () => values.clear(),
  };
}

test("appearance defaults to System for missing or invalid stored values", () => {
  for (const value of [undefined, "auto", "DARK", "", "__proto__"]) {
    assert.equal(initialize(memoryStorage(value)).appearance, "system");
  }
});

test("all three choices apply, notify subscribers and survive a new initialization", () => {
  const storage = memoryStorage();
  const tab = initialize(storage);
  const changes = [];
  tab.window.addEventListener("rolelens:appearance-changed", () => changes.push(tab.appearance));
  for (const value of ["light", "dark", "system"]) {
    tab.select(value);
    assert.equal(tab.appearance, value);
    assert.equal(storage.getItem(key), value);
    assert.equal(initialize(storage).appearance, value);
  }
  tab.select("invalid");
  assert.equal(storage.getItem(key), "system");
  assert.deepEqual(changes, ["light", "dark", "system"]);
});

test("storage notifications synchronize the latest preference and handle clearing storage", () => {
  const storage = memoryStorage("light");
  const tab = initialize(storage);
  storage.setItem(key, "dark");
  tab.notifyStorage("unrelated");
  tab.notifyStorage(key, memoryStorage());
  assert.equal(tab.appearance, "light");
  tab.notifyStorage(key);
  assert.equal(tab.appearance, "dark");
  storage.clear();
  tab.notifyStorage(null);
  assert.equal(tab.appearance, "system");
});

test("appearance remains usable in the current document when access to storage is blocked", () => {
  const tab = initialize(undefined, { blockAccess: true });
  assert.equal(tab.appearance, "system");
  tab.select("dark");
  assert.equal(tab.appearance, "dark");
});

test("failed storage reads and writes still allow appearance changes", () => {
  const fail = () => { throw new Error("Storage operation blocked"); };
  const tab = initialize({ getItem: fail, setItem: fail });
  assert.equal(tab.appearance, "system");
  tab.select("light");
  assert.equal(tab.appearance, "light");
});
