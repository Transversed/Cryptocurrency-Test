/* ============================================================
   CryptoCoin Dashboard — frontend JS
   ============================================================ */

let API_BASE = "http://localhost:8000";

// ----------------------------------------------------------------
// Utilities
// ----------------------------------------------------------------

async function apiFetch(path, options = {}) {
  const url = API_BASE + path;
  try {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || res.statusText);
    }
    return await res.json();
  } catch (e) {
    throw e;
  }
}

function showToast(msg, type = "success") {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.className = `toast ${type}`;
  t.classList.remove("hidden");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.add("hidden"), 3500);
}

function setResult(id, html, type = "success") {
  const el = document.getElementById(id);
  el.innerHTML = html;
  el.className = `result ${type}`;
  el.classList.remove("hidden");
}

function showTab(name) {
  document.querySelectorAll(".tab-content").forEach((el) =>
    el.classList.remove("active")
  );
  document.querySelectorAll(".tab").forEach((el) =>
    el.classList.remove("active")
  );
  document.getElementById("tab-" + name).classList.add("active");
  event.currentTarget.classList.add("active");

  if (name === "chain") refreshChain();
  if (name === "chain-visual") refreshChainVisual();
  if (name === "state") refreshState();
  if (name === "peers") refreshPeers();
  if (name === "transaction") refreshMempool();
}

function copyField(id) {
  const el = document.getElementById(id);
  navigator.clipboard.writeText(el.value);
  showToast("Copié dans le presse-papier !");
}

function ts(unix) {
  return new Date(unix * 1000).toLocaleString("fr-FR");
}

function shortHash(h) {
  return h ? h.slice(0, 10) + "…" + h.slice(-6) : "–";
}

// ----------------------------------------------------------------
// Node connection
// ----------------------------------------------------------------

async function setNode() {
  API_BASE = document.getElementById("apiBase").value.replace(/\/$/, "");
  try {
    const data = await apiFetch("/");
    document.getElementById("nodeUrl").textContent = data.node || API_BASE;
    document.getElementById("heightBadge").textContent = `Block #${data.height}`;
    document.getElementById("peersBadge").textContent = `${data.peers} pair(s)`;
    showToast(`Connecté à ${API_BASE}`);
  } catch (e) {
    showToast(`Connexion échouée : ${e.message}`, "error");
  }
}

// Auto-connect on load
window.addEventListener("load", () => setNode());

// ----------------------------------------------------------------
// Wallet
// ----------------------------------------------------------------

async function generateWallet() {
  try {
    const data = await apiFetch("/wallet/new", { method: "POST" });
    document.getElementById("wPriv").value = data.private_key;
    document.getElementById("wPub").value = data.public_key;
    document.getElementById("wAddr").value = data.address;
    document.getElementById("walletResult").classList.remove("hidden");
    showToast("Wallet généré avec succès !");
  } catch (e) {
    showToast(`Erreur : ${e.message}`, "error");
  }
}

async function checkBalance() {
  const address = document.getElementById("balAddr").value.trim();
  if (!address) return showToast("Entrez une adresse", "error");
  try {
    const data = await apiFetch(`/balance/${address}`);
    setResult(
      "balResult",
      `<strong>Adresse :</strong> <code>${data.address}</code><br>
       <strong>Solde :</strong> <span style="color:var(--accent2);font-weight:700">${data.balance} CC</span><br>
       <strong>Nonce :</strong> ${data.nonce}`,
      "success"
    );
  } catch (e) {
    setResult("balResult", `Erreur : ${e.message}`, "error");
  }
}

// ----------------------------------------------------------------
// Transactions
// ----------------------------------------------------------------

async function sendTransaction() {
  const private_key = document.getElementById("txPriv").value.trim();
  const receiver = document.getElementById("txReceiver").value.trim();
  const amount = parseFloat(document.getElementById("txAmount").value);

  if (!private_key || !receiver || isNaN(amount) || amount <= 0) {
    return showToast("Tous les champs sont requis", "error");
  }

  try {
    const data = await apiFetch("/transaction", {
      method: "POST",
      body: JSON.stringify({ private_key, receiver, amount }),
    });
    setResult(
      "txResult",
      `✅ Transaction envoyée !<br>
       <strong>ID :</strong> <code>${data.tx_id}</code><br>
       <strong>Expéditeur :</strong> <code>${data.sender}</code>`,
      "success"
    );
    showToast("Transaction propagée au réseau !");
    refreshMempool();
  } catch (e) {
    setResult("txResult", `❌ Erreur : ${e.message}`, "error");
  }
}

async function refreshMempool() {
  try {
    const data = await apiFetch("/mempool");
    document.getElementById("mempoolCount").textContent = data.count;
    const list = document.getElementById("mempoolList");
    if (!data.transactions.length) {
      list.innerHTML = '<p style="color:var(--muted);font-size:13px">Mempool vide</p>';
      return;
    }
    list.innerHTML = data.transactions
      .map(
        (tx) => `
      <div class="tx-item">
        <span class="tx-id">${shortHash(tx.tx_id)}</span>
        <span class="tx-from">${tx.sender === "COINBASE" ? "⛏ COINBASE" : shortHash(tx.sender)}</span>
        → <code>${shortHash(tx.receiver)}</code>
        <span class="tx-amount">${tx.amount} CC</span>
        <span style="color:var(--muted)">${ts(tx.timestamp)}</span>
      </div>`
      )
      .join("");
  } catch (e) {
    console.error(e);
  }
}

// ----------------------------------------------------------------
// Mining
// ----------------------------------------------------------------

function renderMineBlockCard(b, isGenesis) {
  const label = isGenesis ? "🌱 Genesis" : ts(b.header.timestamp);
  return `
    <div class="mine-block-field"><span>Index</span><strong>#${b.header.index}</strong></div>
    <div class="mine-block-field"><span>Hash</span><code>${shortHash(b.hash)}</code></div>
    <div class="mine-block-field"><span>Prev hash</span><code>${shortHash(b.header.previous_hash)}</code></div>
    <div class="mine-block-field"><span>Nonce</span><strong>${b.header.nonce}</strong></div>
    <div class="mine-block-field"><span>Merkle root</span><code>${shortHash(b.header.merkle_root)}</code></div>
    <div class="mine-block-field"><span>Transactions</span><strong>${b.transactions.length}</strong></div>
    <div class="mine-block-field"><span>Heure</span><strong>${label}</strong></div>`;
}

async function mineBlock() {
  const miner_address = document.getElementById("minerAddr").value.trim();
  if (!miner_address) return showToast("Entrez une adresse de mineur", "error");

  const btn = document.getElementById("mineBtn");
  btn.disabled = true;
  btn.textContent = "⛏ Calcul PoW en cours…";
  setResult("mineResult", "Résolution du puzzle Proof-of-Work…", "success");
  document.getElementById("mineBlocksView").classList.add("hidden");

  // Récupérer le dernier bloc avant de miner
  let prevBlock = null;
  try {
    const chainData = await apiFetch("/chain");
    if (chainData.chain.length > 0) {
      prevBlock = chainData.chain[chainData.chain.length - 1];
    }
  } catch (_) {}

  try {
    const data = await apiFetch("/mine", {
      method: "POST",
      body: JSON.stringify({ miner_address }),
    });
    const b = data.block;
    setResult(
      "mineResult",
      `✅ Bloc #${b.header.index} miné !<br>
       <strong>Hash :</strong> <code>${b.hash}</code><br>
       <strong>Nonce :</strong> ${b.header.nonce}<br>
       <strong>Transactions :</strong> ${b.transactions.length}<br>
       <strong>Merkle root :</strong> <code>${shortHash(b.header.merkle_root)}</code>`,
      "success"
    );
    showToast(`Bloc #${b.header.index} miné et diffusé !`);
    document.getElementById("heightBadge").textContent = `Block #${data.height}`;

    // Afficher la comparaison bloc précédent / nouveau bloc
    const view = document.getElementById("mineBlocksView");
    const prevEl = document.getElementById("minePrevBlock");
    const newEl = document.getElementById("mineNewBlock");

    if (prevBlock) {
      prevEl.innerHTML = renderMineBlockCard(prevBlock, prevBlock.header.index === 0);
    } else {
      prevEl.innerHTML = '<em style="color:var(--muted)">Aucun bloc précédent</em>';
    }
    newEl.innerHTML = renderMineBlockCard(b, false);
    view.classList.remove("hidden");
  } catch (e) {
    setResult("mineResult", `❌ Erreur : ${e.message}`, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Miner (PoW)";
  }
}

// ----------------------------------------------------------------
// Chain
// ----------------------------------------------------------------

async function refreshChain() {
  try {
    const data = await apiFetch("/chain");
    const list = document.getElementById("chainList");

    list.innerHTML = [...data.chain].reverse().map((b) => {
      const isGenesis = b.header.index === 0;
      const txRows = b.transactions
        .map(
          (tx) => `
          <div class="block-tx-row">
            <span class="tx-id">${shortHash(tx.tx_id)}</span>
            <span>${tx.sender === "COINBASE" ? "⛏ COINBASE" : shortHash(tx.sender)}</span>
            <span>→</span>
            <span>${shortHash(tx.receiver)}</span>
            <span class="tx-amount">${tx.amount} CC</span>
          </div>`
        )
        .join("");

      return `
        <div class="block-card ${isGenesis ? "genesis" : ""}">
          <div class="block-header">
            <span class="block-index">#${b.header.index}</span>
            <span class="block-hash">Hash : ${shortHash(b.hash)}</span>
            <span class="block-meta">Prev : ${shortHash(b.header.previous_hash)}</span>
            <span class="block-meta">${isGenesis ? "🌱 Genesis" : ts(b.header.timestamp)}</span>
            <span class="block-meta">Nonce : ${b.header.nonce}</span>
          </div>
          <details class="block-txs">
            <summary>${b.transactions.length} transaction(s)</summary>
            <div style="margin-top:8px">${txRows || '<em>aucune</em>'}</div>
          </details>
        </div>`;
    }).join("");

    document.getElementById("heightBadge").textContent = `Block #${data.length - 1}`;
  } catch (e) {
    document.getElementById("chainList").innerHTML =
      `<p style="color:var(--danger)">${e.message}</p>`;
  }
}

// ----------------------------------------------------------------
// Chain Visual
// ----------------------------------------------------------------

async function refreshChainVisual() {
  const container = document.getElementById("chainVisual");
  container.innerHTML = '<span style="color:var(--muted)">Chargement…</span>';
  try {
    const data = await apiFetch("/chain");
    const chain = data.chain;

    if (!chain.length) {
      container.innerHTML = '<p style="color:var(--muted)">Aucun bloc</p>';
      return;
    }

    container.innerHTML = chain.map((b, i) => {
      const isGenesis = b.header.index === 0;
      const coinbaseTx = b.transactions.find(tx => tx.sender === "COINBASE");
      const miner = coinbaseTx ? shortHash(coinbaseTx.receiver) : "–";

      const blockHtml = `
        <div class="cv-block ${isGenesis ? "cv-genesis" : ""}">
          <div class="cv-block-index">#${b.header.index}</div>
          <div class="cv-block-body">
            <div class="cv-row"><span class="cv-label">Hash</span><code class="cv-hash">${shortHash(b.hash)}</code></div>
            <div class="cv-row"><span class="cv-label">Prev</span><code class="cv-hash cv-prev">${shortHash(b.header.previous_hash)}</code></div>
            <div class="cv-row"><span class="cv-label">Nonce</span><span>${b.header.nonce}</span></div>
            <div class="cv-row"><span class="cv-label">Txs</span><span>${b.transactions.length}</span></div>
            <div class="cv-row"><span class="cv-label">Mineur</span><span>${miner}</span></div>
            <div class="cv-row"><span class="cv-label">${isGenesis ? "🌱 Genesis" : ts(b.header.timestamp)}</span></div>
          </div>
        </div>`;

      const connectorHtml = i < chain.length - 1 ? `
        <div class="cv-connector">
          <div class="cv-link-line"></div>
          <div class="cv-link-arrow">▶</div>
        </div>` : "";

      return blockHtml + connectorHtml;
    }).join("");
  } catch (e) {
    container.innerHTML = `<p style="color:var(--danger)">${e.message}</p>`;
  }
}

// ----------------------------------------------------------------
// State
// ----------------------------------------------------------------

async function refreshState() {
  try {
    const data = await apiFetch("/state");
    const balances = data.balances;
    const entries = Object.entries(balances);
    const el = document.getElementById("stateTable");

    if (!entries.length) {
      el.innerHTML = '<p style="color:var(--muted)">Aucun compte (minez un bloc pour commencer)</p>';
      return;
    }

    const rows = entries
      .sort((a, b) => b[1].balance - a[1].balance)
      .map(
        ([addr, acc]) => `
        <tr>
          <td><code>${addr}</code></td>
          <td class="balance-value">${acc.balance} CC</td>
          <td>${acc.nonce}</td>
        </tr>`
      )
      .join("");

    el.innerHTML = `
      <table>
        <thead><tr><th>Adresse</th><th>Solde</th><th>Nonce</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>`;
  } catch (e) {
    document.getElementById("stateTable").innerHTML =
      `<p style="color:var(--danger)">${e.message}</p>`;
  }
}

// ----------------------------------------------------------------
// Peers
// ----------------------------------------------------------------

async function connectPeer() {
  const peer_url = document.getElementById("peerUrl").value.trim();
  if (!peer_url) return showToast("Entrez une URL WebSocket", "error");
  try {
    await apiFetch("/peers/connect", {
      method: "POST",
      body: JSON.stringify({ peer_url }),
    });
    setResult("peerResult", `✅ Connexion initiée vers ${peer_url}`, "success");
    showToast("Pair connecté !");
    setTimeout(refreshPeers, 1000);
  } catch (e) {
    setResult("peerResult", `❌ ${e.message}`, "error");
  }
}

async function refreshPeers() {
  try {
    const data = await apiFetch("/peers");
    const el = document.getElementById("peersList");
    document.getElementById("peersBadge").textContent = `${data.peers.length} pair(s)`;

    if (!data.peers.length) {
      el.innerHTML =
        '<p style="color:var(--muted)">Aucun pair connu. Ce nœud est isolé.</p>';
      return;
    }

    const outSet = new Set(data.outbound);
    el.innerHTML = data.peers
      .map((p) => {
        const type = outSet.has(p) ? "out" : "in";
        const label = outSet.has(p) ? "sortant" : "entrant";
        return `
          <div class="peer-item">
            <span class="peer-dot ${type}"></span>
            <span>${p}</span>
            <span class="peer-label">${label}</span>
          </div>`;
      })
      .join("");
  } catch (e) {
    console.error(e);
  }
}

// ----------------------------------------------------------------
// Auto-refresh node info every 10 seconds
// ----------------------------------------------------------------

setInterval(async () => {
  try {
    const data = await apiFetch("/");
    document.getElementById("nodeUrl").textContent = data.node || API_BASE;
    document.getElementById("heightBadge").textContent = `Block #${data.height}`;
    document.getElementById("peersBadge").textContent = `${data.peers} pair(s)`;
  } catch (_) {}
}, 10_000);
