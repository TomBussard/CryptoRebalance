// On récupère les séries calculées en Python pour les afficher dans la page.
const $ = selector => document.querySelector(selector);
const {chart, rebals, journal, assets, weights, filterInfo} = JSON.parse($("#data").textContent);
const {dates, main, ref, labels} = chart;
const num = x => x.toLocaleString("fr-FR", {minimumFractionDigits: 2, maximumFractionDigits: 2});
const fmtDate = (d, short=false) => new Date(d + "T12:00:00").toLocaleDateString("fr-FR",
  short ? {month: "short", day: "numeric"} : {day: "numeric", month: "short", year: "numeric"});

const ratioText = x => x.toLocaleString("fr-FR", {minimumFractionDigits: 6, maximumFractionDigits: 6});
const form = $("#controls");
if (form) {
  const toggle = $(".toggle");
  toggle.onclick = () => toggle.setAttribute("aria-expanded", toggle.getAttribute("aria-expanded") !== "true");
  const f = form.elements;
  const counts = JSON.parse(form.dataset.counts);
  const isSplit = rule => ["rotation", "fomc", "calendar_mix"].includes(rule);
  // Le taux est un réglage de la simulation. On le garde quand on change de stratégie.
  f.preset.onchange = () => {
    if (!f.fee_pct.reportValidity()) {
      f.preset.value = f.preset.querySelector("[selected]").value;
      return;
    }
    const query = new URLSearchParams({preset: f.preset.value, fee_pct: f.fee_pct.value});
    if (f.fees.checked) query.set("fees", "on");
    if (f.ref.value === "fees") query.set("ref", "fees");
    location.assign("/?" + query);
  };
  f.ref.onchange = () => form.requestSubmit();
  const updateInputs = event => {
    if (!f.fees.checked && !f.fee_pct.validity.valid) f.fee_pct.value = f.fee_pct.defaultValue;
    f.fee_pct.readOnly = !f.fees.checked;
    f.ref.querySelector("[value=fees]").text = f.fees.checked ? "Même stratégie sans frais" : "Même stratégie avec frais";
    const custom = f.space.value === "custom";
    $("#coins").hidden = !custom;
    document.querySelectorAll("[name=asset]").forEach(box => box.disabled = !custom);
    const caps = f.signal.value === "market_cap" || f.weighting.value === "market_cap";
    // La référence peut aussi avoir besoin des capitalisations, même si on classe sur les prix.
    const capRef = ["marche","marche_libre","marche_egal","layer1","egal"].includes(f.ref.value);
    $("#cap-hint").hidden = !((caps || capRef) && f.start.value < form.dataset.caps);
    const unused = f.signal.value === "market_cap" && f.weighting.value !== "inverse_vol";
    f.window.readOnly = unused;
    const rule = f.exposure.value;
    const mvrv = ["mvrv_trend", "mvrv_zscore"].includes(rule);
    f.trend_days.disabled = rule !== "btc_trend";
    f.trend_days.closest("div").hidden = f.trend_days.disabled;
    f.mvrv_lag.disabled = !mvrv;
    f.mvrv_lag.closest("div").hidden = !mvrv;
    const split = isSplit(rule);
    const hint = $(".rule-hint");
    hint.hidden = !(split || mvrv);
    hint.textContent = split ? "Inclure BTC et au moins un autre actif. Choisir Tous, équipondération et plafond de 100 %."
      : "Délai de publication du MVRV.";
    f.window.min = f.signal.value === "low_vol" || f.weighting.value === "inverse_vol" ? 2 : 1;
    if (event?.target === f.space && !custom && +f.n.value > counts[f.space.value])
      f.n.value = counts[f.space.value];
    if (event) $(".alert").hidden = true;
  };
  form.addEventListener("change", updateInputs);
  $("#short-dates").onclick = () => {
    f.start.value = "2026-01-01";
    f.end.value = f.end.max;
    $(".alert").hidden = true;
    updateInputs();
  };
  updateInputs();
  form.onsubmit = event => {
    const message = $(".alert");
    const available = counts[f.space.value] ?? document.querySelectorAll("[name=asset]:checked").length;
    const split = isSplit(f.exposure.value);
    const bitcoin = f.space.value === "custom" ? form.querySelector("[value=bitcoin]").checked
      : f.space.value !== "decentralized-finance-defi";
    let error = "";
    updateInputs();
    if (!$("#cap-hint").hidden) error = "Adaptez les dates ou choisissez des règles fondées sur les prix.";
    else if (f.start.value >= f.end.value) error = "La fin doit être postérieure au début.";
    else if (!available) error = "Sélectionnez au moins un actif.";
    else if (split && (!bitcoin || available < 2)) error = "Le panier doit inclure BTC et au moins un autre actif.";
    else if (split && (f.n.value !== "all" || f.weighting.value !== "equal" || +f.limit.value !== 100))
      error = "Pour ce panier, choisir Tous, équipondération et plafond de 100 %.";
    else if (+f.n.value > available) error = `Seulement ${available} actif(s) dans cet univers.`;
    else if ((f.n.value === "all" ? available : +f.n.value) * f.limit.value < 100 - 1e-8) error = "Plafond trop bas pour répartir 100 % du portefeuille.";
    message.textContent = error;
    message.hidden = !error;
    if (error) {
      event.preventDefault();
      toggle.setAttribute("aria-expanded", "true");
    }
    else $(".run").textContent = "Calcul en cours…";
  };
  $("#year").onchange = event => {
    for (const row of document.querySelectorAll("[data-year]")) row.hidden = row.dataset.year !== event.target.value;
  };
  const period = $("#contribution-year");
  if (period) period.onchange = () => {
    for (const row of document.querySelectorAll("[data-period]")) row.hidden = row.dataset.period !== period.value;
  };
}

// On garde la même échelle pour comparer le portefeuille et sa référence.
const plot = $("#plot"), svg = $("#plot svg"), tip = $("#tip");
const decisions = rebals.map(day => dates.indexOf(day));
const reserve = journal.invested.map(share => 1 - share);
let view = "base", index = dates.length - 1;
function draw() {
  const w = plot.clientWidth, h = plot.clientHeight, last = dates.length - 1;
  const left = 9, right = w - 56, bottom = h - 30;
  const all = main[view].concat(ref ? ref[view] : []);
  const min = Math.min(...all), max = Math.max(...all);
  const approx = (max - min || 1) / 5;
  const power = 10 ** Math.floor(Math.log10(approx));
  const step = [1, 2, 2.5, 5, 10].find(v => v * power >= approx) * power;
  const log = view === "base" && $("#logscale").checked && max > min;
  const scale = v => log ? Math.log(v) : v;
  let low = Math.floor(min / step) * step, high = Math.ceil(max / step) * step;
  let levels = [];
  if (log) {
    // On espace les graduations en logarithme, mais on affiche les valeurs en base 100.
    low = min * .95;
    high = max * 1.05;
    for (let p = Math.floor(Math.log10(low)); p <= Math.ceil(Math.log10(high)); p++) {
      for (const v of [1,2,5]) if (v * 10**p >= low && v * 10**p <= high) levels.push(v * 10**p);
    }
    if (levels.length < 3) levels = [min, Math.sqrt(min*max), max];
    if (levels.length > 9) levels = levels.filter((_,i) => i%2 === 0);
  } else {
    if (high === low) { low -= step; high += step; }
    for (let v = low; v <= high + step / 10; v += step) levels.push(v);
  }
  const x = i => left + i / last * (right - left);
  const y = v => 12 + (scale(high) - scale(v)) / (scale(high) - scale(low)) * (bottom - 12);
  let html = "";
  // On grise selon la part gardée en USDT jusqu'à la prochaine décision.
  reserve.forEach((cash, j) => {
    if (!cash) return;
    const start = x(decisions[j]), end = x(decisions[j + 1] ?? last);
    html += `<rect class="reserve-band" fill-opacity="${cash}" x="${start}" y="7" width="${end-start}" height="${bottom-7}"/>`;
  });
  for (const v of levels) {
    const label = +(v.toPrecision(5));
    html += `<path class="grid" d="M${left} ${y(v)} H${right}"/>
      <text x="${w - 2}" y="${y(v)+4}" text-anchor="end">${label.toLocaleString("fr-FR")}${view === "dd" ? " %" : ""}</text>`;
  }
  const yearly = last > 550, monthly = last >= 100;
  const ticks = dates.map((d,i) => !monthly || d.endsWith(yearly ? "-01-01" : "-01") ? i : -1).filter(i => i>=0);
  let previous = -100;
  for (const i of ticks) {
    if (x(i)-previous < (monthly ? 52 : 75) || right-x(i)<(monthly ? 22 : 66)) continue;
    const month = new Date(dates[i]+"T12:00:00").toLocaleString("fr-FR",{month:"short"});
    const label = yearly ? dates[i].slice(0,4) : monthly ? month : fmtDate(dates[i],true);
    html += `<text x="${x(i)}" y="${h-5}" text-anchor="${x(i)<36 ? "start":"middle"}">${label}</text>`;
    previous = x(i);
  }
  if (!monthly) html += `<text x="${right}" y="${h-5}" text-anchor="end">${fmtDate(dates[last],true)}</text>`;
  const line = data => data[view].map((v,i) => `${x(i).toFixed(2)},${y(v).toFixed(2)}`).join(" ");
  const baseline = view === "dd" ? y(0) : bottom;
  html += `<polygon class="area" points="${left},${baseline} ${line(main)} ${right},${baseline}"/>`;
  if (ref) html += `<polyline class="curve contrast" points="${line(ref)}"/>`;
  html += `<polyline class="curve" points="${line(main)}"/>
           <circle class="dot" cx="${right}" cy="${y(main[view][last])}" r="4"/>
           <g id="hover"></g>`;
  svg.innerHTML = html;
  const hide = () => { $("#hover").innerHTML = ""; tip.hidden = true; };
  function show(i) {
    index = Math.max(0, Math.min(last, i));
    const pos = x(index);
    const series = ref ? [main,ref] : [main];
    $("#hover").innerHTML = `<path class="cursor" d="M${pos} 7V${bottom}"/>` +
      series.map((s,k) => `<circle class="dot ${k?'contrast':''}" cx="${pos}" cy="${y(s[view][index])}" r="4.5"/>`).join("");
    tip.hidden = false;
    tip.innerHTML = `<strong>${fmtDate(dates[index])}</strong>` +
      series.map((s,k) => `<div><i class="swatch ${k?'secondary':''}"></i>${labels[k]}<b>${num(s[view][index])}${view==="dd"?" %":""}</b></div>`).join("");
    tip.style.left = Math.max(0, Math.min(w-tip.offsetWidth, pos > w/2 ? pos-tip.offsetWidth-12 : pos+12))+"px";
  }
  plot.onpointermove = event => show(Math.round((event.clientX - plot.getBoundingClientRect().left - left) * last / (right - left)));
  function chooseDate() {
    const field = $("#weight-date");
    field.value = dates[index];
    field.onchange();
  }
  plot.onclick = chooseDate;
  plot.onkeydown = event => {
    if (["ArrowLeft","ArrowRight"].includes(event.key)) show(index + (event.key==="ArrowLeft" ? -1 : 1));
    if (event.key === "Enter") chooseDate();
    if (event.key === "Escape") hide();
  };
  plot.onpointerleave = plot.onblur = hide;
  hide();
}
new ResizeObserver(draw).observe(plot);
$("#logscale").onchange = draw;
document.querySelectorAll("[data-view]").forEach(btn => btn.onclick = () => {
  view = btn.dataset.view;
  $(".logscale").hidden = view === "dd";
  document.querySelectorAll("[data-view]").forEach(b => b.setAttribute("aria-pressed", b===btn));
  draw();
});

// On compare les poids du jour à la dernière cible connue à cette date.
const table = $("#positions");
{
  const field = $("#weight-date");
  function holdings() {
    const i = dates.indexOf(field.value);
    if (i < 0) {
      $("#asof").textContent = "Choisissez une date de la simulation.";
      table.innerHTML = "";
      return;
    }
    const last = rebals.filter(d => d <= field.value).at(-1);
    const target = weights[dates.indexOf(last)];
    showDecision(last, target);
    $("#asof").textContent = "Dernière cible du " + fmtDate(last);
    if (journal.rule === "btc_trend") {
      const [btc, mean] = filterInfo[rebals.indexOf(last)];
      $("#asof").textContent += ` · BTC de la veille ${num(btc)}, moyenne ${num(mean)}. ` +
        (btc > mean ? "Portefeuille investi." : "Réserve en USDT.");
    } else if (journal.rule) {
      $("#asof").textContent += ` · Part investie ${num(100*journal.invested[rebals.indexOf(last)])} %.`;
    }
    table.innerHTML = assets.map((ticker,j) => ({ticker, w: weights[i][j], t: target[j]}))
      .filter(row => row.w > 0 || row.t > 0).sort((a,b) => b.w-a.w)
      .map(({ticker,w,t}) => `<tr><td><strong>${ticker}</strong><span class="meter" style="--pct:${w*100}%"></span></td>
        <td>${num(100*t)} %</td><td>${num(100*w)} %</td><td>${w>t?"+":""}${num(100*(w-t))}</td></tr>`).join("");
  }
  field.onchange = holdings;
  $("#open-decision").onclick = () => { $("#decision").open = true; };
  $("#decision-date").onchange = event => {
    field.value = event.target.value;
    holdings();
  };
  holdings();
}

function showDecision(day, target) {
  const k = rebals.indexOf(day);
  $("#decision-date").value = day;
  $("#asof-day").textContent = fmtDate(day);
  const selection = journal.selection[k];
  const ago = (d, n) => fmtDate(new Date(Date.parse(d) - n*86400000).toISOString().slice(0,10));
  const steps = ["Classement du " + fmtDate(selection), "Cours jusqu’au " + ago(selection, 1)];
  if (journal.usesCaps) steps.push("Capitalisations du " + ago(selection, 2));
  if (selection !== day) steps.push("Ajustement de l’exposition sans nouveau classement");
  if (["mvrv_zscore","mvrv_trend"].includes(journal.rule)) steps.push("MVRV du " + ago(day, journal.lag));
  else if (journal.rule && !["days_only","rotation","fomc"].includes(journal.rule))
    steps.push("BTC jusqu’au " + ago(day, 1));
  steps.push("Exécution à la clôture du " + fmtDate(day));
  $("#chronology").textContent = steps.join(" · ") + ".";
  let detail = "";
  if (journal.rule === "mvrv_trend") {
    const [ratio, short, long] = filterInfo[k];
    detail = "MVRV " + ratioText(ratio) + " · Votes favorables " + short + "/2 et " + long + "/3.";
  } else if (journal.rule === "mvrv_zscore") {
    const [ratio, z] = filterInfo[k];
    detail = "MVRV " + ratioText(ratio) + " · Score standardisé " + num(z) + " sur 365 jours.";
  }
  if (detail) detail += " Part investie " + num(100*journal.invested[k]) + " %.";
  $("#signal-detail").textContent = detail;
  $("#signal-detail").hidden = !detail;
  const cash = journal.invested[k] === 0;
  $("#turnover").textContent = (cash ? "Portefeuille en USDT. " : "") +
    (k === 0 ? "Portefeuille initial déjà constitué. Aucun frais d’entrée." :
    "Achats et ventes pour " + num(journal.traded[k]) + " USDT · Frais de " +
    journal.fees[k].toLocaleString("fr-FR", {maximumFractionDigits: 5}) + " USDT.");
  const rows = journal.scores[k].map((score,j) => {
    const rank = journal.ranks[k][j];
    const order = journal.orders[k][j];
    let label = "—";
    if (rank) {
      // On affiche la volatilité positive, même si on a changé son signe pour le classement.
      if (journal.signal === "market_cap") label = num(score / 1e9);
      else label = num((journal.signal === "low_vol" ? -score : score) * 100) + " %";
    }
    const action = !rank ? "Historique court" : !k ? (target[j] ? "Initial" : "Non retenu") :
      order > 0 ? "Achat" : order < 0 ? (target[j] ? "Allègement" : "Vente") :
      cash ? "Réserve" : target[j] ? "Conservation" : "Non retenu";
    const sign = order > 0 ? "positive" : order < 0 ? "negative" : "";
    const amount = order ? order.toLocaleString("fr-FR", {minimumFractionDigits:2, maximumFractionDigits:5}) : "—";
    return {rank: rank || Infinity, html: `<tr><td><strong>${assets[j]}</strong><small>${action}</small></td>
      <td>${rank || "—"}</td><td>${label}</td><td>${num(100*target[j])} %</td>
      <td class="${sign}">${amount}</td><td>${action}</td></tr>`};
  });
  $("#ranking").innerHTML = rows.sort((a,b) => a.rank-b.rank).map(r => r.html).join("");
}
