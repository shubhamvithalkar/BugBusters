const $ = id => document.getElementById(id);
const J = { "content-type": "application/json" };
async function call(path, opts) {
  const r = await fetch(path, opts); let body = null;
  try { body = await r.json(); } catch (e) { /* not json */ }
  return { ok: r.ok, status: r.status, body, server: r.headers.get("x-served-by") };
}
function say(el, text, good) { el.textContent = text; el.className = "result " + (good === undefined ? "" : good ? "good" : "bad"); }
const detail = b => (b && b.detail && (b.detail.error ? b.detail.error + " (" + b.detail.state + ")" : b.detail)) || "";

async function liveTick() {
  try {
    const r = await call("/health");
    $("live").textContent = r.ok ? "Answered by " + r.server + " · " + r.body.customers.toLocaleString("en-IN") + " customers in the database" : "No answer (" + r.status + ")";
  } catch (e) { $("live").textContent = "No answer: the front door is not reachable"; }
}
setInterval(liveTick, 2000); liveTick();

$("ping9").onclick = async () => {
  const seen = {};
  for (let i = 0; i < 9; i++) { try { const r = await call("/health"); const s = r.server || ("error " + r.status); seen[s] = (seen[s] || 0) + 1; } catch (e) { seen.unreachable = (seen.unreachable || 0) + 1; } }
  $("spread").innerHTML = Object.entries(seen).map(([k, v]) => '<span class="chip">' + k + " × " + v + "</span>").join("");
};

async function consent(action) {
  const r = await call("/api/consent/" + $("cid1").value.trim(), { method: "POST", headers: J, body: JSON.stringify({ purpose: "marketing_sms", action }) });
  say($("out1"), r.ok ? (action === "grant" ? "Allowed" : "Stopped") + ". Recorded by " + r.server + "." : "Could not record: " + (detail(r.body) || r.status), r.ok);
}
$("allow").onclick = () => consent("grant"); $("stop").onclick = () => consent("withdraw");
$("send").onclick = async () => {
  const r = await call("/api/marketing/send/" + $("cid1").value.trim(), { method: "POST" });
  say($("out1"), r.ok ? "Text sent (checked by " + r.server + ")." : "Blocked: " + (detail(r.body) || r.status) + (r.body && r.body.detail && r.body.detail.served_by ? ". Checked by " + r.body.detail.served_by + "." : ""), r.ok);
};

async function showRecord() {
  const r = await call("/api/customer/" + $("cid2").value.trim());
  if (!r.ok) { $("rec").innerHTML = ""; say($("out2"), "No such customer.", false); return null; }
  const c = r.body, e = v => v === "[erased]" ? '<span class="erased">[erased]</span>' : (v || "-");
  $("rec").innerHTML = "<b>Name</b><span>" + e(c.name) + "</span><b>Email</b><span>" + e(c.email) + "</span><b>Phone</b><span>" + e(c.phone) + "</span><b>Address</b><span>" + e(c.address) +
    "</span><b>Orders</b><span>" + (c.orders ? c.orders + " kept, total ₹" + (c.order_total || 0).toLocaleString("en-IN") + ", delivery details " + (c.orders_with_details ? "still present" : "cleared") : "none") + "</span>";
  return c;
}
$("show").onclick = async () => { await showRecord(); };
$("erase").onclick = async () => {
  const id = $("cid2").value.trim(); $("erase").disabled = true;
  try {
    const q = await call("/api/erasure/" + id, { method: "POST" });
    if (!q.ok) { say($("out2"), q.status === 409 ? "Already requested for this person." : "Could not queue: " + (detail(q.body) || q.status), false); return; }
    say($("out2"), "Queued in Kafka by " + q.server + ". Waiting for a worker...");
    for (let i = 0; i < 20; i++) {
      await new Promise(r => setTimeout(r, 700));
      const s = await call("/api/erasure/status/" + q.body.request_id);
      if (s.body && s.body.status !== "queued") {
        say($("out2"), s.body.status === "done" ? "Done by " + s.body.handled_by + ": " + Object.entries(s.body.details).map(([k, v]) => v + " " + k).join(", ") + "." : "Failed: " + JSON.stringify(s.body.details), s.body.status === "done");
        await showRecord(); return;
      }
    }
    say($("out2"), "Still queued after 14 seconds. Is the worker running?", false);
  } finally { $("erase").disabled = false; }
};
$("verify").onclick = async () => { const r = await call("/api/ledger/verify"); say($("out3"), r.ok && r.body.ok ? "Intact: " + r.body.entries + " entries, none altered." : "BROKEN at entry " + (r.body && r.body.broken_at), r.ok && r.body.ok); };
