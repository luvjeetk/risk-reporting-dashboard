const SEGMENT_COLORS = {
  "Debt Consolidation": "#BF2155",
  "Medical": "#D56B01",
  "Home Improvement": "#6D28D9",
  "Personal": "#0060F0",
  "Education": "#128842",
  "Venture": "#0F766E",
};

const STATUS_COLOR = {
  BREACH: "#BF2155",
  WATCH: "#D56B01",
  NORMAL: "#128842",
};

const state = {
  segment: "ALL",
  grade: "ALL",
  vintage: "ALL",
  homeOwnership: "ALL",
  breachesOnly: false,
};

const $ = (id) => document.getElementById(id);

function fmtMoney(v) {
  if (v >= 1_000_000) return `$${(v / 1_000_000).toFixed(2)}M`;
  if (v >= 1_000) return `$${(v / 1_000).toFixed(1)}K`;
  return `$${Number(v || 0).toFixed(0)}`;
}

function fmtMoneyExact(v) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(v || 0);
}

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 3200);
}

function populateSelect(el, options, current) {
  const prev = current || "ALL";
  el.innerHTML = `<option value="ALL">All</option>` +
    options.map((opt) => `<option value="${opt}">${opt}</option>`).join("");
  el.value = options.includes(prev) ? prev : "ALL";
}

async function fetchDashboard() {
  const params = new URLSearchParams({
    segment: state.segment,
    grade: state.grade,
    vintage: state.vintage,
    home_ownership: state.homeOwnership,
    breaches_only: String(state.breachesOnly),
  });
  const res = await fetch(`/api/dashboard?${params.toString()}`);
  if (!res.ok) throw new Error(`Dashboard load failed (${res.status})`);
  return res.json();
}

function renderKPIs(data) {
  const { kpis, metadata } = data;
  const dq = metadata.dq_summary;

  $("dataset-badge").textContent = metadata.dataset_label || "Active Dataset";
  $("kpi-exposure").textContent = fmtMoney(kpis.total_exposure);
  $("kpi-loans").textContent = `${kpis.total_clean_loans.toLocaleString()} clean loans`;
  $("kpi-default").textContent = `${kpis.portfolio_default_rate_pct.toFixed(2)}%`;
  $("kpi-prior-def").textContent = `Prior Default Flag: ${kpis.portfolio_prior_default_pct.toFixed(1)}%`;
  $("kpi-rate").textContent = `${kpis.portfolio_avg_int_rate.toFixed(2)}% Rate`;
  $("kpi-dti").textContent = `Weighted Avg DTI: ${kpis.portfolio_avg_dti.toFixed(1)}%`;
  $("kpi-alerts").textContent = `${kpis.breach_count} Breach / ${kpis.watch_count} Watch`;
  $("kpi-alert-detail").textContent = kpis.breach_count > 0
    ? `Breach in ${data.segments.filter((s) => s.threshold_status === "BREACH").map((s) => s.segment).join(", ")}`
    : "All filtered segments within policy limits";

  $("dq-raw").textContent = dq.raw_rows.toLocaleString();
  $("dq-dups").textContent = dq.duplicate_rows.toLocaleString();
  $("dq-fails").textContent = dq.validation_fail_rows.toLocaleString();
  $("dq-clean").textContent = dq.clean_rows.toLocaleString();
  $("dq-pass-rate").textContent = `${dq.pass_rate_pct.toFixed(2)}%`;
  $("dq-conservation").textContent = dq.conservation_ok ? "Conservation 100% Verified" : "Conservation Error";

  const reasonPills = Object.entries(dq.reason_breakdown || {})
    .slice(0, 5)
    .map(([k, v]) => `<span class="badge badge-reason">${k}: ${v}</span>`)
    .join("");
  $("dq-reason-pills").innerHTML = reasonPills;
}

function renderExposureBars(segments) {
  const host = $("chart-exposure");
  if (!segments.length) {
    host.innerHTML = `<p class="section-sub">No segments match the current filters.</p>`;
    return;
  }
  const maxExp = Math.max(...segments.map((s) => s.total_exposure), 1);

  host.innerHTML = segments.map((s) => {
    const pctWidth = Math.max((s.total_exposure / maxExp) * 100, 4);
    const barColor = STATUS_COLOR[s.threshold_status] || "#0060F0";
    const activeCls = state.segment === s.segment ? "active" : "";
    return `
      <div class="seg-bar-row ${activeCls}" data-seg="${s.segment}" tabindex="0" role="button" aria-label="Filter by ${s.segment}">
        <div class="seg-bar-top">
          <strong>${s.segment}</strong>
          <span class="tabular-nums">${fmtMoneyExact(s.total_exposure)} (${s.exposure_share_pct.toFixed(1)}%)</span>
        </div>
        <div class="seg-bar-track">
          <div class="seg-bar-fill" style="width:${pctWidth.toFixed(1)}%;background:${barColor};"></div>
        </div>
        <div class="seg-bar-sub">
          <span>Default: <strong class="tabular-nums">${s.default_rate_pct.toFixed(2)}%</strong> (Limit ${s.max_default_rate_pct.toFixed(2)}%)</span>
          <span class="badge badge-${s.threshold_status}">${s.threshold_status}</span>
        </div>
      </div>
    `;
  }).join("");

  host.querySelectorAll(".seg-bar-row").forEach((row) => {
    const toggleSeg = () => {
      const clicked = row.dataset.seg;
      state.segment = state.segment === clicked ? "ALL" : clicked;
      $("filter-segment").value = state.segment;
      loadAndRender();
    };
    row.addEventListener("click", toggleSeg);
    row.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        toggleSeg();
      }
    });
  });
}

function renderTrendChart(vintageTrends, segments) {
  const host = $("chart-trend");
  const legendHost = $("trend-legend");
  if (!vintageTrends.length) {
    host.innerHTML = `<p class="section-sub">No cohort trend points for active filters.</p>`;
    legendHost.innerHTML = "";
    return;
  }

  const months = [...new Set(vintageTrends.map((d) => d.vintage_month))].sort();
  const activeSegs = [...new Set(vintageTrends.map((d) => d.segment))];
  const maxRate = Math.max(
    ...vintageTrends.map((d) => d.default_rate_pct),
    ...(state.segment !== "ALL" ? segments.map((s) => s.max_default_rate_pct) : [25]),
    10,
  );
  const yCeiling = Math.ceil(maxRate / 5) * 5 + 3;

  const W = 640;
  const H = 260;
  const pad = { top: 18, right: 20, bottom: 38, left: 42 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;

  const xPos = (mIdx) => (months.length === 1 ? pad.left + plotW / 2 : pad.left + (mIdx / (months.length - 1)) * plotW);
  const yPos = (val) => pad.top + plotH - (val / yCeiling) * plotH;

  let gridLines = "";
  for (let i = 0; i <= 4; i++) {
    const val = (yCeiling / 4) * i;
    const y = yPos(val);
    gridLines += `<line x1="${pad.left}" y1="${y}" x2="${W - pad.right}" y2="${y}" stroke="var(--border)" stroke-dasharray="2,3" />`;
    gridLines += `<text x="${pad.left - 8}" y="${y + 4}" text-anchor="end" font-size="10" fill="var(--muted)">${val.toFixed(0)}%</text>`;
  }

  let xLabels = months.map((m, idx) => (
    `<text x="${xPos(idx)}" y="${H - 12}" text-anchor="middle" font-size="10" fill="var(--muted)">${m.slice(2)}</text>`
  )).join("");

  let limitLine = "";
  if (state.segment !== "ALL" && segments.length === 1) {
    const lim = segments[0].max_default_rate_pct;
    const ly = yPos(lim);
    limitLine = `
      <line x1="${pad.left}" y1="${ly}" x2="${W - pad.right}" y2="${ly}" stroke="#BF2155" stroke-width="1.5" stroke-dasharray="6,4" />
      <text x="${W - pad.right - 4}" y="${ly - 5}" text-anchor="end" font-size="10" font-weight="700" fill="#BF2155">Policy Limit ${lim.toFixed(2)}%</text>
    `;
  }

  let seriesPaths = "";
  let pointsSvg = "";
  activeSegs.forEach((seg) => {
    const color = SEGMENT_COLORS[seg] || "#0060F0";
    const pts = months.map((m, idx) => {
      const rec = vintageTrends.find((r) => r.vintage_month === m && r.segment === seg);
      return rec ? { x: xPos(idx), y: yPos(rec.default_rate_pct), rec } : null;
    }).filter(Boolean);

    if (pts.length > 1) {
      const dAttr = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
      seriesPaths += `<path d="${dAttr}" fill="none" stroke="${color}" stroke-width="2.2" />`;
    }
    pts.forEach((p) => {
      pointsSvg += `<circle class="trend-pt" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="4" fill="${color}" stroke="var(--surface)" stroke-width="1.5" data-seg="${seg}" data-month="${p.rec.vintage_month}" data-rate="${p.rec.default_rate_pct}" data-loans="${p.rec.loan_count}" />`;
    });
  });

  legendHost.innerHTML = activeSegs.map((seg) => (
    `<span><span class="dot" style="background:${SEGMENT_COLORS[seg] || "#0060F0"}"></span>${seg}</span>`
  )).join("");

  host.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" height="260" role="img" aria-label="Default Rate Trend Chart">
      ${gridLines}
      ${limitLine}
      ${xLabels}
      ${seriesPaths}
      ${pointsSvg}
    </svg>
    <div id="svg-tooltip" class="svg-tooltip" style="display:none;"></div>
  `;

  const tip = $("svg-tooltip");
  host.querySelectorAll(".trend-pt").forEach((circle) => {
    circle.addEventListener("mouseenter", (e) => {
      const d = e.target.dataset;
      tip.innerHTML = `<strong>${d.seg}</strong> (${d.month})<br/>Default Rate: ${Number(d.rate).toFixed(2)}% &bull; Loans: ${d.loans}`;
      tip.style.display = "block";
      const rect = host.getBoundingClientRect();
      const cRect = e.target.getBoundingClientRect();
      tip.style.left = `${Math.min(cRect.left - rect.left + 10, rect.width - 190)}px`;
      tip.style.top = `${Math.max(cRect.top - rect.top - 44, 4)}px`;
    });
    circle.addEventListener("mouseleave", () => {
      tip.style.display = "none";
    });
  });
}

function renderCommentaryAndTables(data) {
  const { segments, quarantine_sample } = data;
  $("commentary-grid").innerHTML = segments.map((s) => `
    <article class="commentary-card status-${s.threshold_status}">
      <div class="commentary-head">
        <span class="commentary-title">${s.segment}</span>
        <span class="badge badge-${s.threshold_status}">${s.threshold_status}</span>
      </div>
      <p class="commentary-text">${s.commentary}</p>
      <div class="commentary-owner">Owner: ${s.risk_owner} &bull; Breaches: ${s.breached_metrics}</div>
    </article>
  `).join("");

  $("segment-table-body").innerHTML = segments.map((s) => `
    <tr>
      <td><strong>${s.segment}</strong></td>
      <td><span class="badge badge-${s.threshold_status}">${s.threshold_status}</span></td>
      <td class="num">${s.loan_count.toLocaleString()}</td>
      <td class="num">${fmtMoneyExact(s.total_exposure)}</td>
      <td class="num">${s.exposure_share_pct.toFixed(2)}%</td>
      <td class="num">${s.default_rate_pct.toFixed(2)}%</td>
      <td class="num">${s.max_default_rate_pct.toFixed(2)}%</td>
      <td class="num">${s.avg_int_rate.toFixed(2)}%</td>
      <td class="num">${s.avg_dti.toFixed(1)}%</td>
      <td class="num">${s.high_risk_grade_pct.toFixed(1)}%</td>
      <td>${s.risk_owner}</td>
    </tr>
  `).join("");

  $("quarantine-table-body").innerHTML = quarantine_sample.slice(0, 20).map((q) => `
    <tr>
      <td class="tabular-nums">${q.loan_id || "(blank)"}</td>
      <td>${q.segment || "--"}</td>
      <td>${q.grade || "--"}</td>
      <td class="num">${q.loan_amnt !== "" ? q.loan_amnt : "--"}</td>
      <td class="num">${q.int_rate !== "" ? q.int_rate : "--"}</td>
      <td class="num">${q.person_age !== "" ? q.person_age : "--"}</td>
      <td class="num">${q.emp_length_yrs !== "" ? q.emp_length_yrs : "--"}</td>
      <td><span class="badge badge-reason">${q.dq_reason}</span></td>
    </tr>
  `).join("");
}

let initializedFilters = false;
async function loadAndRender() {
  const data = await fetchDashboard();
  if (!initializedFilters) {
    populateSelect($("filter-segment"), data.filter_options.segments, state.segment);
    populateSelect($("filter-grade"), data.filter_options.grades, state.grade);
    populateSelect($("filter-vintage"), data.filter_options.vintages, state.vintage);
    populateSelect($("filter-home"), data.filter_options.home_ownerships, state.homeOwnership);
    initializedFilters = true;
  }
  renderKPIs(data);
  renderExposureBars(data.segments);
  renderTrendChart(data.vintage_trends, data.segments);
  renderCommentaryAndTables(data);
}

async function triggerRefresh(dataset) {
  showToast(`Running Alteryx-mirror ETL on ${dataset === "q1" ? "24k Q1 slice" : "full 32.5k real dataset"}...`);
  const res = await fetch(`/api/refresh?dataset=${dataset}`, { method: "POST" });
  if (!res.ok) {
    showToast("Refresh failed");
    return;
  }
  initializedFilters = false;
  await loadAndRender();
  showToast(`Refreshed successfully on ${dataset === "q1" ? "Q1 24k real slice" : "full 32,581 real loans"}.`);
}

document.addEventListener("DOMContentLoaded", () => {
  $("filter-segment").addEventListener("change", (e) => { state.segment = e.target.value; loadAndRender(); });
  $("filter-grade").addEventListener("change", (e) => { state.grade = e.target.value; loadAndRender(); });
  $("filter-vintage").addEventListener("change", (e) => { state.vintage = e.target.value; loadAndRender(); });
  $("filter-home").addEventListener("change", (e) => { state.homeOwnership = e.target.value; loadAndRender(); });
  $("filter-breaches").addEventListener("change", (e) => { state.breachesOnly = e.target.checked; loadAndRender(); });
  $("btn-reset-filters").addEventListener("click", () => {
    state.segment = "ALL";
    state.grade = "ALL";
    state.vintage = "ALL";
    state.homeOwnership = "ALL";
    state.breachesOnly = false;
    $("filter-segment").value = "ALL";
    $("filter-grade").value = "ALL";
    $("filter-vintage").value = "ALL";
    $("filter-home").value = "ALL";
    $("filter-breaches").checked = false;
    loadAndRender();
  });

  $("btn-refresh-q1").addEventListener("click", () => triggerRefresh("q1"));
  $("btn-refresh-q2").addEventListener("click", () => triggerRefresh("q2"));
  $("btn-theme").addEventListener("click", () => document.body.classList.toggle("dark"));

  loadAndRender().catch((err) => showToast(err.message));
});
