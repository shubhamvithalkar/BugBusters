import React, { useCallback, useEffect, useRef, useState } from "react";
import { FIXTURES, USER, api, assetUrl, fixtureUrl, getActiveUser, getVerifiedBy, post } from "./api.js";
import LineageMap, { Legend, nodeState } from "./LineageMap.jsx";
import BeforeAfterDiorama3D from "./components/BeforeAfterDiorama3D.jsx";
import { ACTION_LABELS, SINKS, fieldLabel, niceTime, placeLabel, sinkOf, sortBySink } from "./labels.js";
import { Badge, Card, Details, Icon, Modal, Notice, Spinner, Table, Tile, ToggleSwitch } from "./ui.jsx";

const STATE_TONE = { holds: "warn", kept: "info", cleared: "ok", none: "neutral" };
const SUMMARY_LANGS = [["en", "English"], ["hi", "हिन्दी"], ["kn", "ಕನ್ನಡ"]];

const secs = ms => (ms < 950 ? "under 1 second" : (ms / 1000).toFixed(1) + " seconds");
const duration = r => {
  if (!r.completed_at || !r.requested_at) return "-";
  const d = (new Date(r.completed_at) - new Date(r.requested_at)) / 1000;
  return d < 1 ? "under 1 s" : Math.round(d) + " s";
};

function readBefore(uid) {
  try {
    return JSON.parse(sessionStorage.getItem("cm_before_" + uid) || "null");
  } catch {
    return null;
  }
}

function sinkStatus(rows, before, vendor) {
  return SINKS.map(name => {
    const mine = rows.filter(r => sinkOf(r.location) === name);
    if (!mine.length) return null;
    const holds = mine.filter(r => r.found > 0 && r.action !== "retain").length;
    const kept = mine.filter(r => r.found > 0 && r.action === "retain").length;
    const cleared = mine.filter(r => r.found === 0 && before && before[r.location] > 0).length;
    let tone = "neutral";
    let text = "Nothing found";
    if (holds) { tone = "warn"; text = holds + (holds === 1 ? " holds data" : " hold data"); }
    else if (cleared) { tone = "ok"; text = "Cleared"; }
    else if (kept) { tone = "info"; text = "Kept on purpose"; }
    if (name === "Third party" && vendor && vendor.status === "pending") {
      tone = "warn";
      text = "Pending acknowledgement";
    }
    return { name, places: mine.length, tone, text };
  }).filter(Boolean);
}

function LockedStore({ st, onAdvance, onReset, onPurge, fixtures, msg }) {
  const r = st.rule_8_3;
  const badge = r.active ? (r.override === "on" ? "On (demo switch)" : "In force") : "Starts " + r.effective_from;
  return (
    <Card
      title="Locked store (DPDP Rule 8(3))"
      subtitle={`Encrypted holdbox retaining required transaction data & logs for at least ${r.min_days} days from ${r.effective_from}`}
      aside={<Badge tone={r.active ? "ok" : "neutral"}>{badge}</Badge>}
    >
      <p className="muted" style={{ fontSize: 13, marginBottom: 10 }}>
        When active, erasure removes personal data from every working system at once and seals an encrypted copy here (key kept apart). Each item is deleted automatically on its own date; no screen or service can read it.
      </p>
      {st.holds.length === 0 ? (
        <p className="muted" style={{ fontSize: 13 }}>Nothing is sealed in the locked store for this person.</p>
      ) : (
        <Table
          caption="Locked store items"
          head={["Sealed", "What", "Items left", "Deleted between", "Status", "Intact"]}
          rows={st.holds.map(h => [
            <span className="num muted">{niceTime(h.sealed_at)}</span>,
            Object.entries(h.categories).map(([k, n]) => n + (k === "db" ? " DB rows" : " log lines")).join(", "),
            <span className="mono num">{h.items_remaining} / {h.items_total}</span>,
            h.status === "purged" ? "All deleted " + h.purged_at : (h.next_delete_after || "-") + " to " + (h.last_delete_after || "-"),
            <Badge tone={h.status === "held" ? "warn" : "ok"}>{h.status === "held" ? "Locked" : "Deleted"}</Badge>,
            h.integrity_ok === null ? "-" : h.integrity_ok ? <Badge tone="ok">Yes</Badge> : <Badge tone="bad">NO</Badge>,
          ])}
        />
      )}
      <div className="row tight" style={{ marginTop: 12 }}>
        <button type="button" className="btn small" onClick={onPurge}>Run deletion check now</button>
        <button type="button" className="btn small" onClick={onAdvance}>Demo: advance clock +400 days</button>
        <button type="button" className="btn small" onClick={onReset}>Demo: reset clock</button>
      </div>
      {msg && <p role="status" className="muted" style={{ marginTop: 8, fontSize: 12.5 }}>{msg}</p>}
    </Card>
  );
}

export default function Data({ session }) {
  const activeUser = getActiveUser(session) || USER;
  const verifiedBy = getVerifiedBy(session);
  const beforeKey = "cm_before_" + activeUser;

  const [lin, setLin] = useState(null);
  const [hist, setHist] = useState(null);
  const [scan, setScan] = useState(null);
  const [hold, setHold] = useState(null);
  const [vendor, setVendor] = useState(null);
  const [holdSt, setHoldSt] = useState(null);
  const [holdMsg, setHoldMsg] = useState(null);
  const [err, setErr] = useState(null);
  const [checkedAt, setCheckedAt] = useState("");
  const [live, setLive] = useState(false);
  const [mapMode, setMapMode] = useState("2d");
  const [piiOpen, setPiiOpen] = useState(null);   // which at-rest PII chip is expanded

  const [step, setStep] = useState(null); // null | "review" | "code"
  const [code, setCode] = useState(null);
  const [typed, setTyped] = useState("");
  const [codeErr, setCodeErr] = useState(null);
  const [working, setWorking] = useState(false);
  const [result, setResult] = useState(null);
  const [outage, setOutage] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [before, setBefore] = useState(() => readBefore(activeUser));
  const [summaryLang, setSummaryLang] = useState("en");
  const [summaryText, setSummaryText] = useState(null);
  const [verifyingId, setVerifyingId] = useState(null);
  const [verifyMap, setVerifyMap] = useState({});
  const linRef = useRef(null);

  const rescan = useCallback(async () => {
    try {
      const [l, v, hs] = await Promise.all([
        api("/gov/api/lineage/" + activeUser),
        api("/gov/api/vendor/" + activeUser),
        api("/gov/api/hold/" + activeUser),
      ]);
      linRef.current = l;
      setLin(l);
      setVendor(v);
      setHoldSt(hs);
      setBefore(readBefore(activeUser));
      setCheckedAt(new Date().toLocaleTimeString());
      setErr(null);
    } catch (e) {
      setErr(e.message);
    }
  }, [activeUser]);

  const loadRest = useCallback(async () => {
    try {
      const [h, s, lh] = await Promise.all([
        api("/gov/api/erasure"),
        api("/gov/api/at-rest-scan"),
        api("/gov/api/legal-hold/" + activeUser),
      ]);
      setHist(h.requests || []);
      setScan(s);
      setHold(lh);
    } catch (e) {
      setErr(e.message);
    }
  }, [activeUser]);

  useEffect(() => { rescan(); loadRest(); }, [rescan, loadRest]);

  useEffect(() => {
    if (!live) return undefined;
    const id = setInterval(() => { if (!document.hidden) rescan(); }, 5000);
    return () => clearInterval(id);
  }, [live, rescan]);

  const doneReq = hist && hist.find(r => r.status === "completed");
  const done = !!doneReq;

  useEffect(() => {
    if (!doneReq) { setSummaryText(null); return undefined; }
    let alive = true;
    api("/gov/api/erasure/" + doneReq.request_id + "/summary?lang=" + summaryLang)
      .then(s => { if (alive) setSummaryText(s.text); })
      .catch(e => { if (alive) setSummaryText("Could not load summary: " + e.message); });
    return () => { alive = false; };
  }, [doneReq && doneReq.request_id, summaryLang, vendor && vendor.status]); // eslint-disable-line react-hooks/exhaustive-deps

  const startReview = () => { setStep("review"); setCode(null); setTyped(""); setCodeErr(null); };

  const requestCode = async () => {
    try {
      const res = await post("/gov/api/otp/request", { user_id: activeUser });
      setCode(res);
      setStep("code");
      setCodeErr(null);
    } catch (e) {
      setCodeErr(e.message);
    }
  };

  const toggle83 = async on => {
    try {
      const st = await post("/gov/api/demo/rule-8-3", { mode: on ? "on" : "auto", verified_by: verifiedBy });
      setHoldSt(prev => (prev ? { ...prev, rule_8_3: st } : prev));
    } catch (e) {
      setErr(e.message);
    }
  };

  const toggleOutage = async on => {
    setOutage(on);
    try {
      await post("/gov/api/demo/vendor-fault", { fail_next: on ? 1 : 0, verified_by: verifiedBy });
    } catch (e) {
      setErr(e.message);
      setOutage(false);
    }
  };

  const holdAction = async (path, body, okText) => {
    try {
      const r = await post(path, { ...body, verified_by: verifiedBy });
      setHoldMsg(okText(r));
      rescan();
      loadRest();
    } catch (e) {
      setHoldMsg("Could not run action: " + e.message);
    }
  };

  const erase = async () => {
    setWorking(true);
    setResult(null);
    setCodeErr(null);
    const currentRows = linRef.current.summary;
    const snapshot = Object.fromEntries(currentRows.map(r => [r.location, r.found]));
    try { sessionStorage.setItem(beforeKey, JSON.stringify(snapshot)); } catch { /* private mode */ }
    setBefore(snapshot);
    try {
      const r = await post("/gov/api/erasure/" + activeUser, {
        trigger: "on_demand",
        dry_run: false,
        otp: typed,
      });
      setStep(null);
      setOutage(false);
      const changed = currentRows.filter(x => x.found > 0 && x.action !== "retain" && x.layer !== "third_party");
      const n = changed.reduce((a, x) => a + x.found, 0);
      const hd = r.hold;
      const kept = currentRows.filter(x => x.found > 0 && x.action === "retain").reduce((a, x) => a + x.found, 0);
      setResult({
        tone: "ok",
        title: `Completed in ${secs(r.duration_ms)}. ${n} records ${hd ? "removed from every working system" : "erased"} across ${changed.length} places.`,
        body: [
          hd ? `${hd.items} item(s) holding transaction details under DPDP Rule 8(3) were sealed in the locked store and will be deleted automatically between ${hd.first_delete_after} and ${hd.last_delete_after}.` : "",
          kept ? `${kept} traffic-log line was retained on purpose (IDs only, no name or phone).` : "",
          `Certificate ${r.cert_id} issued. Checks passed: zero PII remaining on re-scan, zero orphaned orders or tickets, order totals unchanged.`,
        ].filter(Boolean),
      });
    } catch (e) {
      try { sessionStorage.removeItem(beforeKey); } catch { /* private mode */ }
      if (e.status === 403) {
        setCodeErr("That one-time code was not accepted. Request a new code.");
      } else {
        setStep(null);
        setResult({ tone: "bad", title: "Erasure did not complete; nothing was changed", body: [e.message] });
      }
    } finally {
      setWorking(false);
      rescan();
      loadRest();
    }
  };

  const retryVendor = async () => {
    setRetrying(true);
    try {
      setVendor(await post("/gov/api/erasure/" + activeUser + "/vendor-retry", { verified_by: verifiedBy }));
    } catch (e) {
      setErr(e.message);
    } finally {
      setRetrying(false);
      rescan();
      loadRest();
    }
  };

  const verifyCert = async certId => {
    setVerifyingId(certId);
    try {
      const r = await api("/gov/api/certificates/" + certId + "/verify");
      setVerifyMap(prev => ({ ...prev, [certId]: r }));
    } catch (e) {
      setResult({ tone: "bad", title: "Verification failed for " + certId, body: [e.message] });
    } finally {
      setVerifyingId(null);
    }
  };

  if (err && !lin) return <Notice tone="bad" role="alert">Could not load data footprint: {err}</Notice>;
  if (!lin || !hist || !scan || !hold || !vendor || !holdSt) {
    return <p className="row muted"><Spinner /> Scanning storage locations…</p>;
  }

  const rows = sortBySink(lin.summary);
  const holding = rows.filter(r => r.found > 0 && r.action !== "retain");
  const retained = rows.filter(r => r.found > 0 && r.action === "retain");
  const pending = vendor.status === "pending";
  const sinks = sinkStatus(rows, done ? before : null, vendor);
  const cleanPct = scan.total_rows > 0 ? Math.round((scan.rows_without_pii / scan.total_rows) * 100) : 100;

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Data Footprint · {activeUser}</h1>
          <p>Live lineage scan across all sinks, OTP-gated atomic erasure, Rule 8(3) locked store, and Ed25519 receipts.</p>
        </div>
        <div className="row">
          <div className="row" style={{ marginRight: 4 }}>
            <ToggleSwitch checked={live} label="Auto-refresh every 5 seconds" onChange={() => setLive(v => !v)} />
            <span className="muted" style={{ fontSize: 12.5 }}>Live (5s)</span>
          </div>
          <button type="button" className="btn" onClick={() => { rescan(); loadRest(); }}>
            <Icon name="refresh" size={14} /> Refresh
          </button>
        </div>
      </div>

      {result && (
        <Notice tone={result.tone} role="status">
          <button type="button" className="x" onClick={() => setResult(null)} aria-label="Dismiss">×</button>
          <strong>{result.title}</strong>
          {result.body.map((b, i) => <div key={i} style={{ marginTop: 3 }}>{b}</div>)}
        </Notice>
      )}

      {err && <Notice tone="bad" role="alert">{err}</Notice>}

      <div className="sinks" aria-label="Status by sink group">
        {sinks.map(s => (
          <div className={"sink " + s.tone} key={s.name}>
            <b>{s.name}</b>
            <span>{s.places} {s.places === 1 ? "place" : "places"}</span>
            <em>{s.text}</em>
          </div>
        ))}
      </div>

      <div className="tiles">
        <Tile value={rows.length} label="Stores scanned" />
        <Tile value={holding.length} label="Holding personal data" tone={holding.length > 0 ? "warn" : "ok"} />
        <Tile value={retained.length} label="Retained (tax/audit)" />
        <Tile value={hist.length} label="Erasure certificates" tone={hist.length > 0 ? "ok" : ""} />
      </div>

      <Card
        title="Storage Architecture Flow"
        subtitle="Discovery status across SQLite tables, logs, exports, caches, backups, and third-party hooks"
        aside={
          <div className="row">
            <div className="seg" role="group" aria-label="Visualization mode">
              <button type="button" className={mapMode === "2d" ? "on" : ""} onClick={() => setMapMode("2d")}>
                2D Architecture Map
              </button>
              <button type="button" className={mapMode === "3d" ? "on" : ""} onClick={() => setMapMode("3d")}>
                3D Live Topology
              </button>
            </div>
            <span className="muted num" style={{ fontSize: 12 }}>Last scan {checkedAt}</span>
          </div>
        }
      >
        {mapMode === "2d" ? (
          <>
            <LineageMap summary={rows} before={done ? before : null} subjectId={activeUser} />
            <Legend />
          </>
        ) : (
          <BeforeAfterDiorama3D
            initialMode="after"
            liveSummary={rows}
            liveBefore={done ? before : null}
            compact
          />
        )}

        <Details summary={"Store inventory (" + rows.length + " locations)"}>
          <div style={{ marginTop: 8 }}>
            <Table
              caption="Storage locations scanned for this principal"
              head={["Sink", "Store", "Status", "Matched Records", "Policy Action"]}
              rows={rows.map(r => {
                const st = nodeState(r, done ? before : null);
                return [
                  sinkOf(r.location),
                  <div>
                    <div style={{ fontWeight: 500 }}>{placeLabel(r.location)}</div>
                    <div className="mono muted" style={{ fontSize: 11.5 }}>{r.location}</div>
                  </div>,
                  <Badge tone={STATE_TONE[st.key] || "neutral"}>{st.label}</Badge>,
                  <span className="num mono">{r.found}</span>,
                  ACTION_LABELS[r.action] || r.action,
                ];
              })}
            />
          </div>
        </Details>

        {(lin.possible_matches || []).length > 0 && (
          <Details summary={"Possible unverified matches (" + lin.possible_matches.length + ")"}>
            <div style={{ marginTop: 8 }}>
              <Notice tone="warn">
                Matched by display name only — never erased automatically to prevent false positives.
              </Notice>
            </div>
          </Details>
        )}
      </Card>

      <Card
        title={"Delete " + activeUser + "'s personal data"}
        subtitle="Target under 60 seconds across internal sinks with rollback safety and a single-use 6-digit OTP"
        tone={done ? undefined : "danger"}
      >
        <p style={{ fontSize: 13.5, color: "var(--ink-2)" }}>
          Erasing removes or blanks personal fields in every matching place above. Order amounts and totals remain unchanged so accounting records stay intact.
        </p>

        {!done && (
          <div className="stack" style={{ gap: 8, marginTop: 12 }}>
            <label className="check demo-ctl">
              <input
                type="checkbox"
                checked={holdSt.rule_8_3.override === "on"}
                onChange={e => toggle83(e.target.checked)}
              />
              <span>
                Demo control: apply <strong>DPDP Rule 8(3)</strong> now, as it applies from {holdSt.rule_8_3.effective_from} (seal transaction details for 1 year instead of deleting immediately)
              </span>
            </label>
            <label className="check demo-ctl">
              <input
                type="checkbox"
                checked={outage}
                onChange={e => toggleOutage(e.target.checked)}
              />
              <span>
                Demo control: simulate a <strong>503 outage</strong> on the mock SMS provider (to demonstrate retry queue handling)
              </span>
            </label>
          </div>
        )}

        <div className="row" style={{ marginTop: 14 }}>
          <button
            type="button"
            className="btn danger"
            disabled={done || working}
            onClick={startReview}
          >
            {working ? <><Spinner /> Erasing…</> : done ? "Already Erased" : <><Icon name="trash" size={14} /> Erase {activeUser}&apos;s Data</>}
          </button>
        </div>

        {working && (
          <div style={{ marginTop: 12 }}>
            <Notice role="status">
              <Spinner /> Atomic pass running: scan → snapshot → apply → re-scan → verify totals → sign Ed25519 receipt → notify SMS provider.
            </Notice>
          </div>
        )}
      </Card>

      {(done || pending) && (
        <Card title="Did every place confirm?" tone={pending ? "warnbox" : undefined}>
          <ul className="gate">
            <li><Badge tone="ok">Confirmed</Badge> Internal stores: re-scan found zero remaining PII, and a signed Ed25519 certificate was issued.</li>
            <li>
              {vendor.status === "acknowledged" && <><Badge tone="ok">Confirmed</Badge> SMS provider (mock): acknowledged the deletion.</>}
              {vendor.status === "none" && <><Badge>Not needed</Badge> SMS provider (mock): this person&apos;s number was never shared with it.</>}
              {pending && (
                <>
                  <Badge tone="warn">Pending acknowledgement</Badge> SMS provider (mock) returned <code>503 Service Unavailable</code> (attempt {vendor.attempts}). Local erasure was not blocked.
                </>
              )}
            </li>
          </ul>
          {pending && (
            <div className="row" style={{ marginTop: 10 }}>
              <span className="muted" style={{ fontSize: 12.5 }}>
                Simulated retry queue next due: {niceTime(vendor.next_retry_at)}
              </span>
              <button type="button" className="btn primary small" onClick={retryVendor} disabled={retrying}>
                {retrying ? <><Spinner /> Retrying…</> : "Retry provider now"}
              </button>
            </div>
          )}
        </Card>
      )}

      {done && summaryText !== null && (
        <Card
          title="Plain-language summary for the customer"
          subtitle="Draft only — Hindi and Kannada templates are first drafts for fluent review."
          aside={
            <div className="seg" role="tablist" aria-label="Message language">
              {SUMMARY_LANGS.map(([k, name]) => (
                <button
                  key={k}
                  type="button"
                  role="tab"
                  aria-selected={summaryLang === k}
                  className={summaryLang === k ? "on" : ""}
                  onClick={() => setSummaryLang(k)}
                >
                  {name}
                </button>
              ))}
            </div>
          }
        >
          <pre lang={summaryLang}>{summaryText}</pre>
        </Card>
      )}

      <LockedStore
        st={holdSt}
        fixtures={FIXTURES}
        msg={holdMsg}
        onAdvance={() => holdAction("/gov/api/clock", { advance_days: 400 }, r => "Demo clock moved forward to " + String(r.sim_now).slice(0, 10) + ". Run deletion check now.")}
        onReset={() => holdAction("/gov/api/clock", { reset: true }, () => "Demo clock reset to real time.")}
        onPurge={() => holdAction("/gov/api/hold/purge", {}, r => r.purged_items + " sealed item(s) deleted as of " + r.as_of + ".")}
      />

      <Card
        title="Kept for tax and accounting records"
        subtitle={hold.basis}
      >
        <div className="tiles">
          <Tile value={hold.count} label="Orders kept" />
          <Tile value={"₹" + hold.total.toLocaleString("en-IN")} label="Total order value" />
          <Tile value={hold.years + " years"} label="Retained from order date" />
        </div>
        {hold.logs && <p className="muted" style={{ fontSize: 12.8, marginTop: 10 }}><strong>Logs:</strong> {hold.logs.text}</p>}
        {hold.orders.length > 0 && (
          <Details summary={"Show the " + hold.count + " kept orders"}>
            <div style={{ marginTop: 8 }}>
              <Table
                caption="Kept tax and accounting orders"
                head={["Order", "Item", "Amount", "Status", "Order Date", "GST Minimum", "Kept Until", "Rule 8(3) Personal Data Until"]}
                rows={hold.orders.map(o => [
                  <span className="mono">{o.id}</span>,
                  o.item,
                  "₹" + (o.amount ?? 0).toLocaleString("en-IN"),
                  o.status,
                  niceTime(o.created_at).slice(0, 10),
                  o.gst_minimum_until || "-",
                  o.keep_until || "-",
                  o.rule_8_3_personal_data_until || "-",
                ])}
              />
            </div>
          </Details>
        )}
      </Card>

      <div className="grid-2">
        <Card
          title="Erasure History & Signed Receipts"
          subtitle="Ed25519 certificates anchored to the audit ledger"
        >
          {hist.length === 0 ? (
            <p className="muted">No erasure requests executed yet.</p>
          ) : (
            <Table
              caption="Erasure requests and cryptographic receipts"
              head={["Request", "Status", "Took", "Provider", "Certificate"]}
              rows={hist.map(r => {
                const vr = verifyMap[r.cert_id];
                const vrOk = vr && vr.valid && vr.ledger_ok;
                return [
                  <span className="mono">{r.request_id}</span>,
                  <Badge tone={r.status === "completed" ? "ok" : "warn"}>{r.status}</Badge>,
                  <span className="num muted">{duration(r)}</span>,
                  r.vendor_status === "pending" ? <Badge tone="warn">pending</Badge> : (r.vendor_status || "-"),
                  r.cert_id ? (
                    <div className="row">
                      <a
                        className="btn small"
                        href={FIXTURES ? fixtureUrl("certificate.json") : assetUrl("/gov/api/certificates/" + r.cert_id + ".html")}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        <Icon name="external" size={12} /> View
                      </a>
                      <button
                        type="button"
                        className="btn small"
                        disabled={verifyingId === r.cert_id}
                        onClick={() => verifyCert(r.cert_id)}
                      >
                        {verifyingId === r.cert_id ? <Spinner /> : <Icon name="check" size={12} />}
                        Verify
                      </button>
                      {vr && (
                        <Badge tone={vrOk ? "ok" : "bad"}>
                          {vrOk ? (vr.ledger_anchored ? "Ed25519 + Anchored" : "Ed25519 Valid") : "Invalid"}
                        </Badge>
                      )}
                    </div>
                  ) : "-",
                ];
              })}
            />
          )}
        </Card>

        <Card
          title="At-Rest Export Monitor"
          subtitle={scan.location || "Export artifact scanner"}
          aside={scan.exists && (
            <Badge tone={scan.rows_with_pii > 0 ? "warn" : "ok"}>
              {scan.rows_with_pii > 0 ? scan.rows_with_pii + " rows hold PII" : "Zero PII exposed"}
            </Badge>
          )}
        >
          {!scan.exists ? (
            <p className="muted">No export artifact found at rest.</p>
          ) : (
            <div className="stack" style={{ gap: 12 }}>
              <div>
                <div className="row" style={{ justifyContent: "space-between", fontSize: 12.5, marginBottom: 6 }}>
                  <span>Anonymised row coverage</span>
                  <span className="mono num">{scan.rows_without_pii} / {scan.total_rows} rows clean ({cleanPct}%)</span>
                </div>
                <div className="meter-track">
                  <div className={"meter-fill " + (scan.rows_with_pii === 0 ? "ok" : "")} style={{ width: cleanPct + "%" }} />
                </div>
              </div>
              {(scan.pii_fields || []).length > 0 && (
                <div>
                  <div className="muted" style={{ fontSize: 12, marginBottom: 4 }}>Detected PII fields in remaining rows</div>
                  <div className="chips">
                    {scan.pii_fields.map(f => (
                      <button type="button" key={f} className={"chip chip-btn" + (piiOpen === f ? " on" : "")}
                        aria-expanded={piiOpen === f} onClick={() => setPiiOpen(piiOpen === f ? null : f)}>
                        {fieldLabel(f)}
                      </button>
                    ))}
                  </div>
                  {piiOpen && (
                    <div className="muted" role="status" style={{ fontSize: 12.5, marginTop: 6 }}>
                      <p><strong>{fieldLabel(piiOpen)}</strong> <code>{piiOpen}</code></p>
                      <p>These rows belong to customers who have not asked for deletion, so their details stay.</p>
                      <p>When a customer is erased, this field is blanked in all of their rows in this export file.</p>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </Card>
      </div>

      {step && (
        <Modal
          title={step === "review" ? "Erase all personal data for " + activeUser + "?" : "Confirm it is you"}
          onClose={() => { if (!working) setStep(null); }}
          actions={
            step === "review" ? (
              <>
                <button type="button" className="btn" onClick={() => setStep(null)}>Cancel</button>
                <button type="button" className="btn danger" onClick={requestCode}>Send me a one-time code</button>
              </>
            ) : (
              <>
                <button type="button" className="btn" onClick={() => setStep(null)} disabled={working}>Cancel</button>
                <button type="button" className="btn danger" onClick={erase} disabled={working || !/^\d{6}$/.test(typed)}>
                  {working ? <><Spinner /> Erasing…</> : "Confirm and erase"}
                </button>
              </>
            )
          }
        >
          {step === "review" ? (
            <div className="stack" style={{ gap: 10 }}>
              <p className="muted" style={{ fontSize: 13 }}>
                This changes {holding.length} place(s) ({holding.reduce((a, r) => a + r.found, 0)} matched records):
              </p>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
                {holding.map(r => (
                  <li key={r.location}>
                    <strong>{placeLabel(r.location)}</strong>: {ACTION_LABELS[r.action] || r.action} ({r.found})
                  </li>
                ))}
              </ul>
              {retained.length > 0 && (
                <p className="muted" style={{ fontSize: 12.5 }}>
                  Kept on purpose: {retained.map(r => placeLabel(r.location)).join(", ")} (IDs only). Order totals stay for tax and accounting.
                </p>
              )}
              {holdSt.rule_8_3.active && (
                <Notice tone="warn">
                  <strong>DPDP Rule 8(3) active.</strong> Personal details in the shop DB and application log are removed from working systems now and sealed in the locked store for 1 year before automatic deletion.
                </Notice>
              )}
              <p className="muted" style={{ fontSize: 12.5 }}>
                Expected time: under 60 seconds. If anything fails mid-way, working files roll back and no certificate is issued. Next you will enter a single-use 6-digit code.
              </p>
              {codeErr && <Notice tone="bad" role="alert">{codeErr}</Notice>}
            </div>
          ) : (
            <div className="stack" style={{ gap: 10 }}>
              <Notice tone="warn">
                Demo mode: no SMS is sent, so the single-use code is shown here: <strong className="code">{code && code.demo_code}</strong> (valid for 5 minutes).
              </Notice>
              <label htmlFor="otp-erase" style={{ fontSize: 13, fontWeight: 600 }}>Enter the 6-digit code</label>
              <input
                id="otp-erase"
                className="otp"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                value={typed}
                onChange={e => setTyped(e.target.value.replace(/\D/g, ""))}
                autoFocus
              />
              {codeErr && <Notice tone="bad" role="alert">{codeErr}</Notice>}
              <div>
                <button type="button" className="btn small" onClick={() => { setTyped(""); requestCode(); }} disabled={working}>
                  Send a new code
                </button>
              </div>
            </div>
          )}
        </Modal>
      )}
    </div>
  );
}
