"use strict";
const labels = {
  en: {
    brand:"Production monitor", title:"Equipment effectiveness", subtitle:"Latest session per station",
    refresh:"Refresh", export:"Export CSV", aggregate:"Weighted OEE", stations:"Stations", state:"State",
    machine:"Station", order:"Work order", operator:"Operator", run:"Run time", parts:"Parts", good:"Good",
    rejects:"Rejects", total:"Total", idle:"Idle time", cycle:"Ideal cycle", plan:"Planned time", shift:"Session OEE",
    availability:"Availability", performance:"Performance", quality:"Quality", offline:"Offline", unknown:"Unknown",
    all:"All", running:"Running", stopped:"Stopped", stale:"Stale", fault:"Fault", attention:"Needs review",
    demo:"Sample data", synthetic:"Synthetic telemetry", database:"Local telemetry", empty:"No matching stations",
    filter:"Station or work order", active:"In progress", closed:"Closed", last:"Last signal", ref:"Last counter",
    coverage:"stations included", counts:"Production", started:"Opened", close:"Close", unavailable:"Data unavailable",
    error:"Could not refresh. Check the B1 database and production plan.", gap:"Gap or conflicting record. Reconcile the station history.",
    inconsistent:"Inconsistent counters, clock or session history. Check the event log.",
    no_session:"No session recorded.", no_plan:"No plan for this station and work order.",
    check_plan:"Check the planned time and run counter.", check_counts:"Rejects exceed total production.",
    no_output:"OEE requires measured run time and production.", check_cycle:"Performance exceeds 100%. Check ideal cycle and pulse counts.",
    ago:"ago", details:"Inspect station", now:"Updated", progress:"Provisional", language:"Português"
  },
  pt: {
    brand:"Monitor de produção", title:"Eficiência dos equipamentos", subtitle:"Última sessão por estação",
    refresh:"Atualizar", export:"Exportar CSV", aggregate:"OEE ponderado", stations:"Estações", state:"Estado",
    machine:"Estação", order:"Ordem", operator:"Operador", run:"Tempo em operação", parts:"Peças", good:"Boas",
    rejects:"Refugos", total:"Total", idle:"Tempo parado", cycle:"Ciclo ideal", plan:"Tempo planejado", shift:"OEE da sessão",
    availability:"Disponibilidade", performance:"Desempenho", quality:"Qualidade", offline:"Sem conexão", unknown:"Desconhecido",
    all:"Todas", running:"Em operação", stopped:"Paradas", stale:"Sinal atrasado", fault:"Falha", attention:"Revisar",
    demo:"Demonstração", synthetic:"Telemetria simulada", database:"Telemetria local", empty:"Nenhuma estação encontrada",
    filter:"Estação ou ordem", active:"Em andamento", closed:"Encerrada", last:"Último sinal", ref:"Última contagem",
    coverage:"estações incluídas", counts:"Produção", started:"Abertura", close:"Fechar", unavailable:"Dados indisponíveis",
    error:"Não foi possível atualizar. Verifique o banco B1 e o plano de produção.", gap:"Lacuna ou conflito nos dados. Confira o histórico da estação.",
    inconsistent:"Confira contagens, relógio e histórico da sessão.",
    no_session:"Sem sessão registrada.", no_plan:"Falta o plano dessa estação e ordem.",
    check_plan:"Confira o tempo planejado e o contador de operação.", check_counts:"Os refugos excedem a produção.",
    no_output:"O OEE exige tempo em operação e peças produzidas.", check_cycle:"Desempenho acima de 100%. Confira o ciclo ideal e os pulsos.",
    ago:"atrás", details:"Ver estação", now:"Atualizado", progress:"Provisório", language:"English"
  }
};
const find = id => document.getElementById(id);
const narrow = matchMedia("(max-width:1040px)");
const metrics = ["availability","performance","quality"];
const groups = ["all","running","stopped","attention"];
let locale = new URLSearchParams(location.search).get("lang") || navigator.language;
let lang = locale.toLowerCase().startsWith("pt") ? "pt" : "en";
let data = null;
let selected = "M01";
let tab = "all";
let busy = false;
const t = key => labels[lang][key];
const pct = value => value == null ? "—" : value.toLocaleString(locale, {style:"percent", minimumFractionDigits:1, maximumFractionDigits:1});
const pad = val => String(val).padStart(2,"0");
const duration = seconds => seconds == null ? "—" : [Math.floor(seconds/3600), Math.floor(seconds/60)%60, seconds%60].map(pad).join(":");
const when = (ts, full=false) => new Date(ts*1000).toLocaleString(locale, {hour12:false, hour:"2-digit",minute:"2-digit",second:"2-digit", ...(full?{month:"short",day:"numeric"}:{})});
const meter = value => '<svg class="track" aria-hidden="true"><rect class="fill" width="'+ (value*100||0) +'%" height="100%" rx="3"/></svg>';
const pair = (name, value) => '<div class="split"><span>'+t(name)+'</span><b>'+value+'</b></div>';
const status = row => {
  const state = row.link === "online" ? row.state : row.link;
  const title = lang === "pt" && state === "stopped" ? "Parada" : t(state);
  return '<span class="status '+state+'">'+title+'</span>';
};
const attention = r => !!r.reason || r.link!=="online" || ["fault","unknown"].includes(r.state);

function localize() {
  locale = lang === "pt" ? "pt-BR" : "en-US";
  document.documentElement.lang = locale;
  document.querySelectorAll("[data-text]").forEach(node=>node.textContent=t(node.dataset.text));
  find("locale").textContent = lang === "pt" ? "EN" : "PT";
  find("locale").setAttribute("aria-label",t("language"));
  find("filter").placeholder = t("filter");
  find("filter").setAttribute("aria-label", t("filter"));
  find("close").setAttribute("aria-label",t("close"));
  find("error").textContent = t("error");
  find("modal").setAttribute("aria-label",t("details"));
  if (data) render();
}

function render() {
  const s = data.summary;
  find("source").textContent = t(data.source);
  find("source").className = data.source;
  find("updated").textContent = t("now")+" "+when(data.now);
  find("score").textContent = pct(s.oee);
  find("arc").setAttribute("stroke-dasharray", (100*s.oee||0)+" 100");
  find("coverage").textContent = s.eligible+" / "+data.stations.length+" "+t("coverage");
  find("factors").innerHTML = metrics.map(key => '<div class="factor '+key+'"><div class="label">'+t(key)+'</div><strong>'+pct(s[key])+'</strong>'+meter(s[key])+'</div>').join("");
  list();
}

function list() {
  if (!data) return;
  const text = find("filter").value.trim().toLowerCase().replace(/^#/,"");
  const matches = data.stations.filter(row=>row.station.toLowerCase().includes(text) || String(row.order??"").includes(text));
  const grouped = {all:matches, running:matches.filter(r=>r.state==="running"), stopped:matches.filter(r=>r.state==="stopped"), attention:matches.filter(attention)};
  for (const key of groups) {
    const button = find("tab-"+key);
    button.setAttribute("aria-pressed", String(tab===key));
    button.innerHTML=t(key)+"<span>"+grouped[key].length+"</span>";
  }
  const rows = grouped[tab];
  if (rows.length && !rows.some(r=>r.station===selected)) selected=rows[0].station;
  const body = find("list");
  const focus = body.contains(document.activeElement);
  body.replaceChildren();
  for (const row of rows) {
    const tr = body.insertRow();
    tr.dataset.station = row.station;
    tr.innerHTML = '<td><button type="button" aria-label="'+t("details")+' '+row.station+'">'+row.station+'</button></td><td>'+status(row)+'</td>'+
      '<td class="order">'+(row.order||"—")+'</td><td class="runtime">'+duration(row.run_s)+'</td><td class="parts">'+(row.total??"—")+'</td>'+
      '<td><div class="numbers">'+meter(row.oee)+pct(row.oee)+'</div></td>';
    tr.addEventListener("click",()=>{
      selected = row.station;
      detail(row);
      if (narrow.matches) find("modal").showModal();
    });
  }
  find("empty").hidden = rows.length!==0;
  if (!rows.length && find("modal").open) find("modal").close();
  detail(rows.find(r=>r.station===selected));
  if (focus) body.querySelector(".selected button")?.focus({preventScroll:true});
}

function detail(row) {
  document.querySelectorAll("#list tr").forEach(tr=>{
    tr.classList.toggle("selected",tr.dataset.station===selected);
    tr.querySelector("button").setAttribute("aria-pressed",String(tr.dataset.station===selected));
  });
  find("side").hidden = !row;
  if (!row) return;
  const age = row.age_s==null ? "—" : duration(row.age_s)+" "+t("ago");
  let html='<div class="details"><div class="duo"><h2>'+row.station+'</h2>'+status(row)+'</div>'+
    '<div class="tag">'+t("last")+' · '+age+'</div>';
  if (row.order) {
    html += '<div class="section">'+pair("order",row.order)+pair("operator",row.operator)+pair("started",when(row.start,true))+pair("ref",when(row.as_of,true))+'</div>';
  }
  if (row.reason) html+='<div class="warn">'+t(row.reason)+'</div>';
  if (row.order) {
    html+='<div class="section"><div class="duo"><h3>'+t("shift")+'</h3><strong>'+pct(row.oee)+'</strong></div>'+
      '<div class="helper">'+(row.active?t("active")+" · "+t("progress"):t("closed"))+'</div>';
    if (!row.reason) html+=metrics.map(k=>'<div class="'+k+'">'+pair(k,pct(row[k]))+meter(row[k])+'</div>').join("");
    html+='</div><div class="section"><h3>'+t("counts")+'</h3><div class="production">'+
      ["total","good","rejects"].map(k=>'<div><span>'+t(k)+'</span><b>'+row[k]+'</b></div>').join("")+'</div>'+
      pair("run",duration(row.run_s))+pair("idle",duration(row.idle_s))+pair("plan",duration(row.planned_s))+
      pair("cycle",row.ideal_cycle_s ? row.ideal_cycle_s.toLocaleString(locale,{maximumFractionDigits:6})+" s" : "—")+'</div>';
  }
  const target = narrow.matches ? "sheet" : "side";
  find(target).innerHTML=html+"</div>";
}

async function refresh() {
  if (busy) return;
  busy=true;
  find("refresh").disabled=true;
  try {
    const response = await fetch("/api/oee");
    if (!response.ok) throw new Error("Unavailable");
    data=await response.json();
    render();
    find("error").hidden=true;
    find("data").hidden=false;
    find("export").hidden=false;
  } catch {
    data=null;
    find("error").hidden=false;
    find("data").hidden=true;
    find("export").hidden=true;
    find("source").textContent=t("unavailable");
    find("updated").textContent="—";
    if (find("modal").open) find("modal").close();
  } finally {
    busy=false;
    find("refresh").disabled=false;
  }
}

for (const key of groups) {
  const button=document.createElement("button");
  button.id="tab-"+key;
  button.type="button";
  button.addEventListener("click",()=>{tab=key; list();});
  find("tabs").append(button);
}
find("locale").addEventListener("click",()=>{
  lang=lang==="pt" ? "en":"pt";
  history.replaceState(null,"","?lang="+lang);
  localize();
});
find("refresh").addEventListener("click",refresh);
find("filter").addEventListener("input",list);
narrow.addEventListener("change",()=>{
  if (find("modal").open) find("modal").close();
  list();
});
localize();
refresh();
setInterval(refresh,30000);
