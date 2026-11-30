// Auto-Modus: Freigabe je Person (Admin) wie in automode.py – ohne Browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { allowedFor, cleanCfg, withUser } from "../src/automodecfg";

test("ohne Einstellung darf niemand, Standard und Ausnahme je Person", () => {
  assert.equal(allowedFor(cleanCfg(undefined), "u1"), false);
  const c = cleanCfg({ default: false, users: { u1: true } });
  assert.equal(allowedFor(c, "u1"), true);
  assert.equal(allowedFor(c, "u2"), false);
  assert.equal(allowedFor(cleanCfg({ default: true, users: { u2: false } }), "u2"), false);
});

test("Hauptschalter aus schlägt jede Ausnahme", () => {
  assert.equal(allowedFor(cleanCfg({ enabled: false, default: true, users: { u1: true } }), "u1"), false);
});

test("Ausnahme setzen und wieder auf „wie für alle“", () => {
  let c = cleanCfg({});
  c = withUser(c, "u1", "on");
  assert.deepEqual(c.users, { u1: true });
  c = withUser(c, "u1", "off");
  assert.deepEqual(c.users, { u1: false });
  c = withUser(c, "u1", "");
  assert.deepEqual(c.users, {});
  assert.deepEqual(cleanCfg({ users: { u1: "ja", u2: true } }).users, { u2: true });
});
