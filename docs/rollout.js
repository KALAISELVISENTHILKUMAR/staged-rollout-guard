"use strict";
function replay(data) {
  const check = (ok, message) => { if (!ok) throw new Error(message); };
  const obj = o => o !== null && typeof o === "object" && !Array.isArray(o);
  const int = (n, min, max, label) => {
    check(Number.isSafeInteger(n) && n >= min && n <= max, label + " must be an integer in " + min + ".." + max);
    return n;
  };
  check(obj(data) && Object.keys(data).sort().join(",") === "observations,policy", "Provide a policy object and observations array.");
  const p = data.policy, raw = data.observations;
  check(obj(p) && Array.isArray(raw) && raw.length <= 2000, "Provide a policy and up to 2,000 observations.");
  check(Array.isArray(p.stages) && p.stages.length > 0 && p.stages.length <= 100, "Provide stages from 1 to 100.");
  const stages = p.stages.map(s => int(s,1,100,"Stage"));
  check(stages.at(-1) === 100 && stages.every((s,i) => !i || s > stages[i-1]), "Stages must strictly increase and finish at 100.");
  const windows = int(p.consecutive_windows,1,100,"Consecutive windows");
  const minimum = int(p.minimum_requests,1,1e9,"Minimum requests");
  const ceiling = int(p.p95_ms_max,1,1e9,"p95 threshold");
  const rate = int(p.max_error_basis_points,0,10000,"Error threshold (basis points)");
  let previous = 0;
  const records = raw.map((row,i) => {
    check(obj(row), "Window " + (i+1) + " must be an object.");
    const minute = int(row.minute,1,1e9,"Minute");
    check(minute > previous,"Minutes must strictly increase.");
    previous = minute;
    const stage = int(row.stage,1,100,"Stage");
    const count = int(row.requests,0,1e9,"Requests");
    const errors = int(row.errors,0,count,"Errors");
    const p95 = int(row.p95_ms,0,1e9,"p95 latency");
    check(stages.includes(stage) && (count > 0 || p95 === 0),"Unlisted stage or latency without traffic.");
    return {minute,stage,count,errors,p95};
  });
  let index = 0, streak = 0, last = null, status = "insufficient-evidence";
  const trace = [];
  for (const {minute,stage,count,errors,p95} of records) {
    check(stage === stages[index], "Minute " + minute + ": expected stage " + stages[index] + ", got " + stage + ".");
    const add = (action, more = {}) => trace.push({minute,stage,action,...more});
    if (last !== null && minute !== last+1) { streak = 0; add("reset",{reason:"telemetry-gap"}); }
    last = minute;
    if (count < minimum) { streak = 0; add("hold",{reason:"low-traffic"}); continue; }
    const reasons = [];
    if (errors * 10000 > count * rate) reasons.push("error-rate");
    if (p95 > ceiling) reasons.push("latency");
    if (reasons.length) { add("rollback",{reasons,stable_traffic_percent:100}); status = "rolled-back"; break; }
    add("observe",{healthy_streak:++streak});
    if (streak !== windows) continue;
    if (stage === 100) { add("complete"); status = "healthy-release"; break; }
    add("promote",{next_stage:stages[++index]});
    streak = 0;
    last = null;
  }
  return {status,candidate_traffic_percent:status==="rolled-back"?0:stages[index],trace};
}

if (typeof module !== "undefined") module.exports = {replay};
if (typeof document !== "undefined") {
  const get = id => document.getElementById(id);
  const input = get("scenario"), body = get("rows"), result = get("result"), report = get("report"), label = get("decision");
  const policy = {stages:[10,50,100],consecutive_windows:2,minimum_requests:100,p95_ms_max:250,max_error_basis_points:100};
  const fixture = bad => ({
    policy,
    observations:(bad?[10,10,50,50]:[10,10,50,50,100,100]).map((stage,i)=>({minute:i+1,stage,requests:200,errors:bad&&i===3?12:1,p95_ms:bad&&i===3?340:160}))
  });
  const decision = {"healthy-release":"Healthy rollout", "rolled-back":"Rollback recommended", "insufficient-evidence":"Hold for more evidence"};
  function run() {
    report.hidden = true;
    body.replaceChildren();
    label.textContent = "No decision";
    result.dataset.state = "";
    get("share").textContent = "";
    try {
      if (input.value.length > 250000) throw Error("Use at most 250,000 characters.");
      const replayed = replay(JSON.parse(input.value));
      label.textContent = decision[replayed.status];
      result.dataset.state = replayed.status;
      get("share").textContent = replayed.candidate_traffic_percent + "% modeled candidate traffic";
      report.hidden = !replayed.trace.length;
      const f = document.createDocumentFragment();
      for (const row of replayed.trace) {
        const tr = document.createElement("tr");
        const detail = row.reasons?.join(", ") ?? row.reason ?? (row.next_stage ? "Advance to " + row.next_stage + "%" : row.healthy_streak ? "Healthy streak: " + row.healthy_streak : "All stages passed");
        for (const value of [row.minute,row.stage+"%",row.action,detail]) {
          const td = document.createElement("td");
          td.textContent = value;
          tr.append(td);
        }
        f.append(tr);
      }
      body.append(f);
    } catch(e) {
      result.dataset.state = "invalid";
      label.textContent = "Invalid scenario";
      get("share").textContent = e.message;
    }
  }
  const sample = bad => { input.value = JSON.stringify(fixture(bad),null,2); run(); };
  get("healthy").addEventListener("click",()=>sample(false));
  get("regression").addEventListener("click",()=>sample(true));
  get("evaluate").addEventListener("click",run);
  get("clear").addEventListener("click",()=>{
    input.value=""; body.replaceChildren(); report.hidden=true; label.textContent="No decision"; result.dataset.state=""; get("share").textContent="Add a scenario to see the recommendation.";
    input.focus();
  });
  input.addEventListener("input",()=>{
    body.replaceChildren(); report.hidden=true; label.textContent="Input changed"; result.dataset.state=""; get("share").textContent="Select Evaluate scenario to rerun the check.";
  });
}
