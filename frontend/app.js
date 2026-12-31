"use strict";
// Demo tokenomics planner - mirrors src/tokenomics.py vesting maths.
function unlockedFraction(a, month) {
  const tge = (a.tgeUnlockPct || 0) / 100;
  if (!a.vestingMonths) return month >= (a.cliffMonths || 0) ? 1 : tge;
  if (month < (a.cliffMonths || 0)) return tge;
  return tge + (1 - tge) * Math.min(month / a.vestingMonths, 1);
}
function circulating(supply, allocations, month) {
  return allocations.reduce((sum, a) => sum + supply * a.pct / 100 * unlockedFraction(a, month), 0);
}
function healthWarnings(allocations) {
  const warnings = [];
  const team = allocations.filter(a => /team|founder/i.test(a.name)).reduce((s, a) => s + a.pct, 0);
  const liquidity = allocations.filter(a => /liquidity/i.test(a.name)).reduce((s, a) => s + a.pct, 0);
  if (team > 20) warnings.push("Team allocation above 20% comfort level.");
  if (liquidity < 5) warnings.push("Liquidity allocation looks thin (<5%).");
  return warnings;
}
function fmt(n) { return n.toLocaleString("en-US", { maximumFractionDigits: 0 }); }
function calculate() {
  const supply = Number(document.getElementById("supply").value);
  const price = Number(document.getElementById("price").value);
  const team = Number(document.getElementById("team").value);
  const investors = Number(document.getElementById("investors").value);
  const liquidity = Number(document.getElementById("liquidity").value);
  const ecosystem = Number(document.getElementById("ecosystem").value);
  const pub = 100 - team - investors - liquidity - ecosystem;
  const summary = document.getElementById("summary");
  const allocs = [team, investors, liquidity, ecosystem];
  if (!(supply > 0) || !(price >= 0) || pub < 0 ||
      allocs.some(v => !(v >= 0 && v <= 100))) {
    summary.textContent = "Check inputs: supply must be positive and allocations must not exceed 100%.";
    return;
  }
  const allocations = [
    { name: "Public sale", pct: pub, tgeUnlockPct: 100 },
    { name: "Liquidity", pct: liquidity, tgeUnlockPct: 100 },
    { name: "Team", pct: team, cliffMonths: 12, vestingMonths: 36 },
    { name: "Investors", pct: investors, cliffMonths: 6, vestingMonths: 24, tgeUnlockPct: 10 },
    { name: "Ecosystem", pct: ecosystem, vestingMonths: 48 },
  ];
  const warnings = healthWarnings(allocations);
  summary.textContent = "Public sale " + pub + "%. FDV $" + fmt(supply * price) + "." +
    (warnings.length ? " Warnings: " + warnings.join(" ") : " No heuristic warnings.");
  const rows = document.getElementById("rows");
  rows.innerHTML = "";
  const points = [];
  for (let m = 0; m <= 48; m += 6) {
    const circ = circulating(supply, allocations, m);
    points.push([m, circ / supply]);
    const tr = document.createElement("tr");
    tr.innerHTML = "<td>" + m + "</td><td>" + fmt(circ) + "</td><td>" +
      (circ / supply * 100).toFixed(1) + "%</td><td>$" + fmt(circ * price) +
      "</td><td>$" + fmt(supply * price) + "</td>";
    rows.appendChild(tr);
  }
  drawChart(points);
}
function drawChart(points) {
  const canvas = document.getElementById("chart");
  if (!canvas || !canvas.getContext) return;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.strokeStyle = "#888"; ctx.strokeRect(40, 10, canvas.width - 60, canvas.height - 50);
  ctx.strokeStyle = "#2563eb"; ctx.lineWidth = 2; ctx.beginPath();
  points.forEach(function (p, i) {
    const x = 40 + (p[0] / 48) * (canvas.width - 60);
    const y = 10 + (1 - p[1]) * (canvas.height - 50);
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();
  ctx.fillStyle = "#333"; ctx.fillText("Circulating % over 48 months", 44, canvas.height - 12);
}
if (typeof document !== "undefined") {
  document.getElementById("run").addEventListener("click", calculate);
  calculate();
}
if (typeof module !== "undefined") module.exports = { unlockedFraction, circulating, healthWarnings };
