// Code-Änderungen als Diff im Verlauf (Logik: difflogic.ts).
//   <lm-diff mode="step">   unter einem Werkzeugschritt: je Datei eine Zeile „Pfad +3 −1“, aufklappbar
//   <lm-diff mode="answer"> an der Antwort: „3 Dateien geändert +12 −4“, alle Dateien der Antwort, aufklappbar
// Nur in der Expertenansicht (chat.ts entscheidet). Farben nur über die Variablen des Themas (hell und dunkel).
import { LitElement, css, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import { base, icon, safeElement } from "./ui";
import { lang, t } from "./i18n";
import { type DiffFile, type DiffSet, fileKey, numberRows, opensItself, showFolder, sizeText, splitPath } from "./difflogic";

const STATUS_LABEL: Record<string, string> = { neu: "neu", geloescht: "gelöscht", verschoben: "verschoben" };

@safeElement("lm-diff")
export class DiffView extends LitElement {
  @property({ attribute: false }) set: DiffSet | null = null;
  @property() mode: "step" | "answer" = "step";
  @state() private open = new Set<string>();
  private seeded = false;

  static styles = [base, css`
    :host { display: block; min-width: 0; container-type: inline-size; }
    .box { border: 1px solid var(--lm-line); border-radius: 10px; background: var(--lm-panel); overflow: hidden; }
    .head { display: flex; align-items: center; gap: 8px; padding: 8px 12px; font-size: 13px; border-bottom: 1px solid var(--lm-line); }
    .head .grow { flex: 1; min-width: 0; }
    .head button { font: inherit; font-size: 12px; color: var(--lm-muted); background: none; border: 0; cursor: pointer; padding: 2px 4px; border-radius: 5px; }
    .head button:hover { color: var(--lm-text); background: var(--lm-hover); }
    .warn { display: flex; gap: 8px; align-items: center; padding: 8px 12px; font-size: 12px; color: var(--lm-warn); border-bottom: 1px solid var(--lm-line); }
    .file + .file { border-top: 1px solid var(--lm-line); }
    .frow { display: flex; align-items: center; gap: 8px; width: 100%; padding: 6px 12px; font: inherit; font-size: 13px;
      color: var(--lm-text); background: none; border: 0; text-align: left; cursor: pointer; min-width: 0; }
    .frow:hover { background: var(--lm-hover); }
    .frow .i { flex: none; color: var(--lm-faint); }
    .path { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: var(--lm-mono); font-size: 12px; }
    .path .dir, .path .from { color: var(--lm-muted); }
    .tag { flex: none; font-size: 11px; color: var(--lm-muted); border: 1px solid var(--lm-line); border-radius: 4px; padding: 0 4px; }
    .tag.neu { color: var(--lm-ok); } .tag.geloescht { color: var(--lm-err); }
    .n { flex: none; font-family: var(--lm-mono); font-size: 12px; font-variant-numeric: tabular-nums; }
    .add { color: var(--lm-ok); } .del { color: var(--lm-err); }
    .step { border: 1px solid var(--lm-line); border-radius: 8px; overflow: hidden; }
    .diff { font-family: var(--lm-mono); font-size: 12px; line-height: 1.55; border-top: 1px solid var(--lm-line);
      max-height: 360px; overflow-y: auto; }
    .l { display: grid; grid-template-columns: 3.2em 3.2em 1.4em minmax(0, 1fr); }
    .l > span { padding: 0 4px; }
    .l .no { text-align: right; color: var(--lm-faint); user-select: none; font-variant-numeric: tabular-nums; }
    .l .op { text-align: center; user-select: none; }
    .l .tx { white-space: pre-wrap; word-break: break-word; padding-right: 10px; }
    .l.a { background: color-mix(in srgb, var(--lm-ok) 12%, transparent); } .l.a .op { color: var(--lm-ok); }
    .l.d { background: color-mix(in srgb, var(--lm-err) 10%, transparent); } .l.d .op { color: var(--lm-err); }
    .skip { padding: 2px 12px; color: var(--lm-faint); background: var(--lm-side); font-size: 12px; }
    .note { padding: 8px 12px; font-size: 12px; color: var(--lm-muted); border-top: 1px solid var(--lm-line); }
    .more { padding: 8px 12px; font-size: 12px; color: var(--lm-muted); border-top: 1px solid var(--lm-line); }
    @container (max-width: 480px) {
      .l { grid-template-columns: 1.4em minmax(0, 1fr); }
      .l .no { display: none; }
    }
  `];

  protected willUpdate() {
    // ein kleiner Schritt zeigt seinen Diff gleich offen; danach entscheidet nur noch der Klick
    if (!this.seeded && this.set) {
      this.seeded = true;
      if (this.mode === "step" && opensItself(this.set)) this.open = new Set([fileKey(this.set.dateien[0])]);
    }
  }

  private toggle(f: DiffFile, e: Event) {
    e.stopPropagation();   // der Werkzeugschritt darüber klappt sonst mit
    const s = new Set(this.open), k = fileKey(f);
    s.has(k) ? s.delete(k) : s.add(k);
    this.open = s;
  }

  private toggleAll(e: Event) {
    e.stopPropagation();
    const all = this.set?.dateien || [];
    this.open = this.open.size >= all.length ? new Set() : new Set(all.map(fileKey));
  }

  private counts(plus: number, minus: number) {
    return html`${plus ? html`<span class="n add">+${plus}</span>` : nothing}${minus ? html`<span class="n del">−${minus}</span>` : nothing}`;
  }

  private body(f: DiffFile) {
    const de = lang() === "de";
    if (f.grund === "bin") {
      const [a, b] = f.groesse || [];
      return html`<div class="note">${t("Binärdatei")}${a != null || b != null ? ` · ${[a, b].map(x => (x == null ? "–" : sizeText(x, de))).join(" → ")}` : ""}</div>`;
    }
    if (f.grund === "gross") return html`<div class="note">${t("Zu groß für einen Zeilenvergleich")}</div>`;
    if (!f.rows?.length) {
      if (f.status === "verschoben") return html`<div class="note">${t("Nur verschoben, Inhalt unverändert")}</div>`;
      return f.gekuerzt ? html`<div class="note">${t("Diff nicht gespeichert – diese Antwort hat zu viele Änderungen.")}</div>` : nothing;
    }
    return html`<div class="diff">${numberRows(f.rows).map(r => r.op === "…"
      ? html`<div class="skip">⋯ ${t(r.skip === 1 ? "{n} unveränderte Zeile" : "{n} unveränderte Zeilen", { n: r.skip })}</div>`
      : html`<div class="l ${r.op === "+" ? "a" : r.op === "-" ? "d" : ""}"><span class="no">${r.a ?? ""}</span><span class="no">${r.b ?? ""}</span><span class="op">${r.op === "-" ? "−" : r.op}</span><span class="tx">${r.text || " "}</span></div>`)}</div>
      ${f.gekuerzt ? html`<div class="note">${t("Gekürzt – längere Diffs werden nicht ganz gespeichert.")}</div>` : nothing}`;
  }

  private file(f: DiffFile, folder: boolean) {
    const open = this.open.has(fileKey(f));
    const { dir, name } = splitPath(f.pfad);
    return html`<div class="file">
      <button class="frow" aria-expanded=${open ? "true" : "false"} @click=${(e: Event) => this.toggle(f, e)}>
        ${icon(open ? "down" : "right", 15)}
        <span class="path" title=${f.von ? `${f.von} → ${f.pfad}` : f.pfad}>${folder ? html`<span class="dir">${f.ordner} › </span>` : nothing}${f.von ? html`<span class="from">${f.von} → </span>` : nothing}<span class="dir">${dir}</span>${name}</span>
        ${STATUS_LABEL[f.status] ? html`<span class="tag ${f.status}">${t(STATUS_LABEL[f.status])}</span>` : nothing}
        ${this.counts(f.plus, f.minus)}
      </button>
      ${open ? this.body(f) : nothing}
    </div>`;
  }

  render() {
    const s = this.set;
    if (!s) return nothing;
    const folder = showFolder(s);
    const files = s.dateien.map(f => this.file(f, folder));
    const more = s.mehr ? html`<div class="more">${s.mehr === 1 ? t("1 weitere Datei, nicht einzeln gespeichert") : t("{n} weitere Dateien, nicht einzeln gespeichert", { n: s.mehr })}</div>` : nothing;
    if (this.mode === "step") return html`<div class="step">${files}${more}</div>`;
    const n = s.dateien.length + (s.mehr || 0);
    return html`<div class="box">
      <div class="head">${icon("mdi:file-edit-outline", 16)}
        <span class="grow">${n === 1 ? t("1 Datei geändert") : t("{n} Dateien geändert", { n })}</span>
        ${this.counts(s.plus, s.minus)}
        ${s.dateien.length > 1 ? html`<button @click=${(e: Event) => this.toggleAll(e)}>${this.open.size >= s.dateien.length ? t("Alle zuklappen") : t("Alle aufklappen")}</button>` : nothing}
      </div>
      ${s.commit_fehler ? html`<div class="warn">${icon("alert", 15)} ${t("Der Commit ist fehlgeschlagen – diese Änderungen sind nicht in GitLab.")}</div>` : nothing}
      ${files}${more}
    </div>`;
  }
}
