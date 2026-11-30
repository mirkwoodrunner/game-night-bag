(async () => {
  const APP = {{ app_origin|tojson }};
  const KEY = {{ import_key|tojson }};
  const USER = {{ username|tojson }};
  const GAP_MS = 500;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  if (!/(^|\.)moxfield\.com$/.test(location.hostname)) { alert("Open moxfield.com first, then click this bookmark."); return; }
  if (window.__gnbSyncRunning) { alert("Sync is already running."); return; }
  window.__gnbSyncRunning = true;

  const box = document.createElement("div");
  box.style.cssText = "position:fixed;z-index:2147483647;right:12px;bottom:12px;width:min(420px,calc(100vw - 24px));max-height:60vh;overflow:auto;background:#1b1d23;color:#eceff4;font:14px/1.4 system-ui,sans-serif;padding:12px;border-radius:8px;box-shadow:0 4px 24px rgba(0,0,0,.5);white-space:pre-wrap";
  document.body.appendChild(box);
  const log = (msg) => { box.textContent += msg + "\n"; box.scrollTop = box.scrollHeight; };

  async function api(path, body) {
    const r = await fetch(APP + "/api/import/moxfield/" + path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Import-Key": KEY },
      body: JSON.stringify(body),
    });
    let data = {};
    try { data = await r.json(); } catch (e) { /* not JSON */ }
    if (!r.ok) throw new Error(data.error || ("Game Night Bag returned " + r.status));
    return data;
  }

  async function moxfield(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error("Moxfield returned " + r.status + " for " + url);
    return r.json();
  }

  try {
    log("Waking up Game Night Bag. This can take a minute.");
    let awake = false;
    for (let i = 0; i < 24 && !awake; i++) {
      try { await api("ping", {}); awake = true; }
      catch (e) {
        if (/import key|IMPORT_KEY/.test(e.message)) throw e;
        await sleep(5000);
      }
    }
    if (!awake) throw new Error("Game Night Bag didn't answer after 2 minutes.");

    log("Reading public decks for " + USER + ".");
    const items = [];
    let page = 1, totalPages = 1;
    do {
      const j = await moxfield("https://api2.moxfield.com/v2/decks/search-sfw?showIllegal=true&authorUserNames=" +
        encodeURIComponent(USER) + "&pageNumber=" + page + "&pageSize=12&sortType=updated&sortDirection=descending&board=mainboard");
      if (!Array.isArray(j.data)) throw new Error("Moxfield's deck list changed shape. Pasting decklists still works.");
      items.push(...j.data);
      totalPages = j.totalPages || 1;
      page++;
      await sleep(GAP_MS);
    } while (page <= totalPages);

    const check = await api("check", { items });
    log(check.all.length + " Commander decks. " + check.fetch.length + " new or changed, " + check.unchanged.length + " unchanged.");

    const counts = { added: 0, linked: 0, updated: 0 };
    const failed = [];
    for (let i = 0; i < check.fetch.length; i++) {
      const id = check.fetch[i];
      if (i > 0) await sleep(GAP_MS);
      try {
        const deck = await moxfield("https://api2.moxfield.com/v3/decks/all/" + encodeURIComponent(id));
        const res = await api("deck", deck);
        counts[res.status] = (counts[res.status] || 0) + 1;
        let line = (i + 1) + "/" + check.fetch.length + " " + res.status + ": " + res.name;
        if (res.unresolved && res.unresolved.length) line += "\n   Not found on Scryfall: " + res.unresolved.join(", ");
        if (res.warning) line += "\n   " + res.warning;
        log(line);
      } catch (e) {
        failed.push(id);
        log((i + 1) + "/" + check.fetch.length + " failed: " + id + ". " + e.message);
      }
    }

    const fin = await api("finish", { seen: check.all });
    log("\nDone. " + counts.added + " added, " + counts.linked + " linked, " + counts.updated + " updated, " +
      check.unchanged.length + " unchanged, " + failed.length + " failed.");
    if (fin.missing.length) log("No longer on Moxfield, check these in the app: " + fin.missing.join(", "));
  } catch (e) {
    log("\nStopped. " + e.message);
  } finally {
    window.__gnbSyncRunning = false;
    const close = document.createElement("button");
    close.textContent = "Close";
    close.style.cssText = "display:block;margin-top:8px;min-height:44px;padding:8px 16px;border:0;border-radius:6px;background:#e0a63a;color:#111;font-size:16px";
    close.onclick = () => box.remove();
    box.appendChild(close);
  }
})();
