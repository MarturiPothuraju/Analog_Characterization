#!/usr/bin/env python3
import glob
import json
import os
import sys
import numpy as np

# 1. Locate newest run folder (checks run_mc_NH first, then run_mc)
run_dirs = sorted(glob.glob("run_mc_NE/RUN_*")) or sorted(glob.glob("run_mc/RUN_*"))
if not run_dirs:
    print("Error: No RUN_* folders found under run_mc_NH/ or run_mc/")
    sys.exit(1)

latest_tag = run_dirs[-1]
data_files = sorted(glob.glob(f"{latest_tag}/parameters/mc_mismatch/run_0/run_*/tb_mc_*.data"))
if not data_files:
    data_files = sorted(glob.glob(f"{latest_tag}/parameters/mc_mismatch/run_*/tb_mc_*.data"))

if not data_files:
    print(f"Error: No tb_mc_*.data files found inside {latest_tag}")
    sys.exit(1)

raw_rows = [np.loadtxt(f) for f in data_files]
data = np.vstack(raw_rows) if raw_rows[0].ndim == 1 else raw_rows[0]

iout_ua = data[:, 1] * 1e6         # A -> uA
gain_err = data[:, 2] * 100.0      # fraction -> %
zout_kohm = data[:, 3] / 1e3       # Ohm -> kOhm
zin_kohm = data[:, 4] / 1e3        # Ohm -> kOhm

n = len(iout_ua)
mu = float(np.mean(iout_ua))
sigma = float(np.std(iout_ua, ddof=1))
rel_sigma = (sigma / mu) * 100.0
lo_3s, hi_3s = mu - 3 * sigma, mu + 3 * sigma
vmin, vmax = float(np.min(iout_ua)), float(np.max(iout_ua))

# Spec limits from simple_current_mirror.yaml (23.5 uA to 26.5 uA)
lsl, usl = 23.5, 26.5
cpk = min((usl - mu) / (3 * sigma), (mu - lsl) / (3 * sigma))

# 2. Compute histogram bins and matching Gaussian bell-curve counts (Excel Combo Chart style)
num_bins = max(8, int(np.sqrt(n) * 1.4))
counts, bin_edges = np.histogram(iout_ua, bins=num_bins)
bin_centers = 0.5 * (bin_edges[:-1] + bin_edges[1:])
bin_width = float(bin_edges[1] - bin_edges[0])

# Scale Gaussian PDF to expected sample counts per bin so bar height & bell curve share the same Y-axis
gaussian_counts = (
    n * bin_width * (1.0 / (sigma * np.sqrt(2 * np.pi)))
    * np.exp(-0.5 * ((bin_centers - mu) / sigma) ** 2)
)

bin_labels = [f"{c:.2f}" for c in bin_centers]
hist_vals = [int(c) for c in counts]
gauss_vals = [round(float(g), 2) for g in gaussian_counts]
scatter_points = [{"x": i + 1, "y": round(float(val), 4)} for i, val in enumerate(iout_ua)]

# 3. Generate interactive Excel-style HTML report (no PNG images)
status_badge = "PASS" if (vmin >= lsl and vmax <= usl) else "CHECK SPEC"
badge_color = "#107c41" if status_badge == "PASS" else "#ca5010"

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Monte Carlo Report — Simple Current Mirror (N={n})</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.3/dist/chart.umd.min.js"></script>
<style>
  body {{
    font-family: "Segoe UI", Calibri, -apple-system, BlinkMacSystemFont, sans-serif;
    margin: 24px auto; max-width: 1180px; color: #242424; background: #f3f2f1; padding: 0 16px;
  }}
  .card {{
    background: #ffffff; border: 1px solid #d2d0ce; border-radius: 6px;
    padding: 20px 24px; margin-bottom: 20px; box-shadow: 0 1.6px 3.6px rgba(0,0,0,0.06);
  }}
  h1 {{ margin: 0 0 6px 0; font-size: 21px; font-weight: 600; color: #1b1a19; }}
  .sub {{ color: #605e5c; font-size: 13.5px; margin-bottom: 18px; }}
  .badge {{
    display: inline-block; padding: 2px 10px; border-radius: 4px; color: #fff;
    font-weight: 600; font-size: 12px; background: {badge_color}; margin-left: 8px;
  }}
  .charts-grid {{
    display: grid; grid-template-columns: 1fr 1fr; gap: 20px;
  }}
  @media (max-width: 900px) {{
    .charts-grid {{ grid-template-columns: 1fr; }}
  }}
  .chart-box {{
    border: 1px solid #e1dfdd; border-radius: 4px; padding: 14px; background: #ffffff;
    height: 360px; position: relative;
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
  th, td {{ text-align: left; padding: 9px 12px; border: 1px solid #e1dfdd; }}
  th {{ background: #f3f2f1; font-weight: 600; color: #323130; }}
  tr:nth-child(even) td {{ background: #faf9f8; }}
  .kpi-row {{
    display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin-bottom: 18px;
  }}
  .kpi {{
    background: #faf9f8; border: 1px solid #e1dfdd; border-left: 4px solid #0f6cbd;
    border-radius: 4px; padding: 10px 12px;
  }}
  .kpi-label {{ font-size: 12px; color: #605e5c; }}
  .kpi-val {{ font-size: 18px; font-weight: 600; color: #242424; margin-top: 2px; }}
</style>
</head>
<body>
  <div class="card">
    <h1>Simple 2T NMOS Current Mirror — Monte Carlo Mismatch Report <span class="badge">{status_badge}</span></h1>
    <div class="sub">
      PDK: <b>SkyWater 130nm (sky130A)</b> &bull; Corner: <b>tt_mm</b> &bull; Temp: <b>27 &deg;C</b> &bull;
      Vout: <b>0.9 V</b> &bull; Samples: <b>N = {n}</b> &bull; Run Tag: <code>{os.path.basename(latest_tag)}</code>
    </div>

    <div class="kpi-row">
      <div class="kpi"><div class="kpi-label">Mean (&mu;)</div><div class="kpi-val">{mu:.3f} &mu;A</div></div>
      <div class="kpi"><div class="kpi-label">Std Dev (&sigma;)</div><div class="kpi-val">{sigma:.3f} &mu;A ({rel_sigma:.2f}%)</div></div>
      <div class="kpi"><div class="kpi-label">&minus;3&sigma; / +3&sigma; Spread</div><div class="kpi-val">{lo_3s:.2f} – {hi_3s:.2f} &mu;A</div></div>
      <div class="kpi"><div class="kpi-label">Observed Min / Max</div><div class="kpi-val">{vmin:.2f} – {vmax:.2f} &mu;A</div></div>
      <div class="kpi"><div class="kpi-label">Process Capability (C<sub>pk</sub>)</div><div class="kpi-val">{cpk:.2f}</div></div>
    </div>

    <div class="charts-grid">
      <div class="chart-box">
        <canvas id="gaussianChart"></canvas>
      </div>
      <div class="chart-box">
        <canvas id="scatterChart"></canvas>
      </div>
    </div>
  </div>

  <div class="card">
    <h2 style="margin-top:0; font-size:16px; font-weight:600;">Statistical Summary Table</h2>
    <table>
      <thead>
        <tr>
          <th>Parameter</th>
          <th>Mean (&mu;)</th>
          <th>Std Dev (&sigma;)</th>
          <th>Relative &sigma;/&mu;</th>
          <th>&minus;3&sigma; to +3&sigma;</th>
          <th>Min / Max</th>
          <th>Spec Limits (C<sub>pk</sub>)</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><b>Output Current (I<sub>out</sub>)</b></td>
          <td>{mu:.3f} &mu;A</td>
          <td>{sigma:.3f} &mu;A</td>
          <td>{rel_sigma:.2f}%</td>
          <td>{lo_3s:.3f} &mu;A to {hi_3s:.3f} &mu;A</td>
          <td>{vmin:.3f} &mu;A / {vmax:.3f} &mu;A</td>
          <td>[{lsl}, {usl}] &mu;A (C<sub>pk</sub> = {cpk:.2f})</td>
        </tr>
        <tr>
          <td><b>Gain Error (%)</b></td>
          <td>{np.mean(gain_err):.2f}%</td>
          <td>{np.std(gain_err, ddof=1):.2f}%</td>
          <td>&mdash;</td>
          <td>{np.mean(gain_err)-3*np.std(gain_err, ddof=1):.2f}% to {np.mean(gain_err)+3*np.std(gain_err, ddof=1):.2f}%</td>
          <td>{np.min(gain_err):.2f}% / {np.max(gain_err):.2f}%</td>
          <td>[&minus;5.0%, +5.0%]</td>
        </tr>
        <tr>
          <td><b>Output Impedance (Z<sub>out</sub>)</b></td>
          <td>{np.mean(zout_kohm):.1f} k&Omega;</td>
          <td>{np.std(zout_kohm, ddof=1):.1f} k&Omega;</td>
          <td>{(np.std(zout_kohm, ddof=1)/np.mean(zout_kohm))*100:.2f}%</td>
          <td>&mdash;</td>
          <td>{np.min(zout_kohm):.1f} k&Omega; / {np.max(zout_kohm):.1f} k&Omega;</td>
          <td>&ge; 250.0 k&Omega;</td>
        </tr>
        <tr>
          <td><b>Input Impedance (Z<sub>in</sub>)</b></td>
          <td>{np.mean(zin_kohm):.2f} k&Omega;</td>
          <td>{np.std(zin_kohm, ddof=1):.2f} k&Omega;</td>
          <td>{(np.std(zin_kohm, ddof=1)/np.mean(zin_kohm))*100:.2f}%</td>
          <td>&mdash;</td>
          <td>{np.min(zin_kohm):.2f} k&Omega; / {np.max(zin_kohm):.2f} k&Omega;</td>
          <td>&le; 10.0 k&Omega;</td>
        </tr>
      </tbody>
    </table>
  </div>

<script>
  const binLabels = {json.dumps(bin_labels)};
  const histCounts = {json.dumps(hist_vals)};
  const gaussianCurve = {json.dumps(gauss_vals)};
  const scatterData = {json.dumps(scatter_points)};
  const meanVal = {mu:.4f};
  const plus3s = {hi_3s:.4f};
  const minus3s = {lo_3s:.4f};

  // Excel-style Combo Chart: Column Histogram + Smooth Gaussian Curve
  new Chart(document.getElementById('gaussianChart'), {{
    data: {{
      labels: binLabels,
      datasets: [
        {{
          type: 'line',
          label: 'Gaussian Fit (μ={mu:.2f} μA, σ={sigma:.2f} μA)',
          data: gaussianCurve,
          borderColor: '#d83b01',
          backgroundColor: '#d83b01',
          borderWidth: 2.5,
          tension: 0.42,
          pointRadius: 3,
          pointHoverRadius: 5,
          order: 1
        }},
        {{
          type: 'bar',
          label: 'Sample Count (N={n})',
          data: histCounts,
          backgroundColor: 'rgba(15, 108, 189, 0.72)',
          borderColor: '#0f6cbd',
          borderWidth: 1,
          barPercentage: 0.92,
          categoryPercentage: 0.95,
          order: 2
        }}
      ]
    }},
    options: {{
      responsive: true,
      maintainAspectRatio: false,
      interaction: {{ mode: 'index', intersect: false }},
      plugins: {{
        title: {{
          display: true,
          text: 'Output Current Histogram & Gaussian Distribution',
          font: {{ size: 14, weight: '600' }},
          color: '#242424'
        }},
        legend: {{ position: 'bottom', labels: {{ boxWidth: 14, font: {{ size: 12 }} }} }},
        tooltip: {{
          callbacks: {{
            title: (items) => `Bin Center: ${{items[0].label}} μA`
          }}
        }}
      }},
      scales: {{
        x: {{
          title: {{ display: true, text: 'Output Current Iout (μA)', font: {{ size: 12, weight: '600' }} }},
          grid: {{ display: false }}
        }},
        y: {{
          beginAtZero: true,
          title: {{ display: true, text: 'Frequency (Samples)', font: {{ size: 12, weight: '600' }} }},
          grid: {{ color: '#edebe9' }}
        }}
      }}
    }}
  }});

  // Excel-style XY Scatter Chart with Mean & +/- 3-Sigma Lines
  new Chart(document.getElementById('scatterChart'), {{
    type: 'scatter',
    data: {{
      datasets: [
        {{
          label: 'MC Sample Iout (μA)',
          data: scatterData,
          backgroundColor: '#0f6cbd',
          borderColor: '#0f6cbd',
          pointRadius: 3.5,
          pointHoverRadius: 6
        }},
        {{
          type: 'line',
          label: 'Mean ({mu:.2f} μA)',
          data: [{{x: 1, y: meanVal}}, {{x: {n}, y: meanVal}}],
          borderColor: '#107c41',
          borderWidth: 2,
          pointRadius: 0
        }},
        {{
          type: 'line',
          label: '+3σ ({hi_3s:.2f} μA)',
          data: [{{x: 1, y: plus3s}}, {{x: {n}, y: plus3s}}],
          borderColor: '#d83b01',
          borderDash: [6, 4],
          borderWidth: 1.6,
          pointRadius: 0
        }},
        {{
          type: 'line',
          label: '-3σ ({lo_3s:.2f} μA)',
          data: [{{x: 1, y: minus3s}}, {{x: {n}, y: minus3s}}],
          borderColor: '#d83b01',
          borderDash: [6, 4],
          borderWidth: 1.6,
          pointRadius: 0
        }}
      ]
    }},
    options: {{
      responsive: true,
      maintainAspectRatio: false,
      plugins: {{
        title: {{
          display: true,
          text: 'Iteration-by-Iteration Output Current Spread',
          font: {{ size: 14, weight: '600' }},
          color: '#242424'
        }},
        legend: {{ position: 'bottom', labels: {{ boxWidth: 14, font: {{ size: 12 }} }} }},
        tooltip: {{
          callbacks: {{
            label: (ctx) => `${{ctx.dataset.label}}: Run #${{ctx.parsed.x}} → ${{ctx.parsed.y}} μA`
          }}
        }}
      }},
      scales: {{
        x: {{
          type: 'linear',
          min: 1,
          max: {n},
          title: {{ display: true, text: 'Monte Carlo Iteration (#)', font: {{ size: 12, weight: '600' }} }},
          grid: {{ color: '#edebe9' }}
        }},
        y: {{
          title: {{ display: true, text: 'Output Current Iout (μA)', font: {{ size: 12, weight: '600' }} }},
          grid: {{ color: '#edebe9' }}
        }}
      }}
    }}
  }});
</script>
</body>
</html>
"""

html_path = os.path.join(latest_tag, "mc_report.html")
with open(html_path, "w", encoding="utf-8") as f:
    f.write(html)

print(f"Generated interactive Excel-style HTML report: {html_path}")
