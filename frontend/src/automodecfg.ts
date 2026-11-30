// Auto-Modus (ADR 0012): Freigabe je Person wie automode.allowed – ohne Browser, getestet in test/automode.test.ts.

export type AutomodeCfg = { enabled: boolean; default: boolean; users: Record<string, boolean> };

export const cleanCfg = (c: any): AutomodeCfg => ({
  enabled: c?.enabled !== false, default: c?.default === true,
  users: Object.fromEntries(Object.entries(c?.users || {}).filter(([, v]) => typeof v === "boolean")) as Record<string, boolean>,
});

/** Darf diese Person den Auto-Modus nutzen? (wie automode.allowed) */
export function allowedFor(c: AutomodeCfg, uid: string): boolean {
  if (!c.enabled) return false;
  return uid in c.users ? c.users[uid] : c.default;
}

/** Eine Ausnahme für eine Person setzen ("" = wie für alle). */
export function withUser(c: AutomodeCfg, uid: string, v: "" | "on" | "off"): AutomodeCfg {
  const users = { ...c.users };
  if (v === "") delete users[uid]; else users[uid] = v === "on";
  return { ...c, users };
}
