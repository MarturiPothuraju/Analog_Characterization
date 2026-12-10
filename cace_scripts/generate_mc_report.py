#!/usr/bin/env python3
import argparse
import glob
import json
import math
import os
import sys
import numpy as np
import yaml

UNIT_SCALE = {
    "A": 1.0, "mA": 1e3, "uA": 1e6, "µA": 1e6, "nA": 1e9, "pA": 1e12,
    "V": 1.0, "mV": 1e3, "uV": 1e6, "µV": 1e6,
    "Ohm": 1.0, "ohm": 1.0, "Ω": 1.0,
    "kOhm": 1e-3, "kohm": 1e-3, "kΩ": 1e-3,
    "MOhm": 1e-6, "Mohm": 1e-6, "MΩ": 1e-6,
    "Hz": 1.0, "kHz": 1e-3, "MHz": 1e-6, "GHz": 1e-9,
    "s": 1.0, "ms": 1e3, "us": 1e6, "µs": 1e6, "ns": 1e9, "ps": 1e12,
    "F": 1.0, "pF": 1e12, "fF": 1e15,
    "%": 1.0, "dB": 1.0, "": 1.0,
}

def parse_limit(entry):
    if entry is None:
        return None
    if isinstance(entry, dict):
        entry = entry.get("value", entry.get("limit"))
    if isinstance(entry, (list, tuple)):
        entry = entry[0] if entry else None
    if entry is None or str(entry).lower() in ("any", "none", "null"):
        return None
    try:
        return float(entry)
    except (ValueError, TypeError):
        return None

def find_yaml_file(explicit_yaml=None):
    if explicit_yaml:
        return explicit_yaml
    candidates = sorted(glob.glob("cace/*.yaml")) + sorted(glob.glob("*.yaml"))
    if not candidates:
        print("Error: No CACE .yaml file found. Pass --yaml <path>.")
        sys.exit(1)
    return candidates[0]

def find_mc_parameter(doc, param_override=None):
    params = doc.get("parameters", {})
    if param_override and param_override in params:
        return param_override, params[param_override]
    for pname, pcfg in params.items():
        if not isinstance(pcfg, dict):
            continue
        ng_cfg = pcfg.get("tool", {}).get("ngspice", {})
        if ng_cfg.get("collate") == "iterations" or "mc" in pname.lower():
            return pname, pcfg
    print("Error: Could not find a Monte Carlo parameter in YAML. Pass --param <name>.")
    sys.exit(1)

def locate_latest_run(doc, param_name, run_root_override=None):
    search_roots = []
    if run_root_override:
        search_roots.append(run_root_override)
    yaml_run_path = doc.get("paths", {}).get("run")
    if yaml_run_path:
        search_roots.append(yaml_run_path)
    search_roots.extend(["run_mc_NE", "run_mc_NH", "run_mc", "runs"])

    seen = set()
    for root in search_roots:
        if root in seen or not os.path.isdir(root):
            continue
        seen.add(root)
        run_dirs = sorted(glob.glob(os.path.join(root, "RUN_*")))
        for rdir in reversed(run_dirs):
            pdir = os.path.join(rdir, "parameters", param_name)
            if os.path.isdir(pdir):
                return rdir, pdir
    print(f"Error: No RUN_* directory containing parameter '{param_name}' found in {search_roots}.")
    sys.exit(1)

def scale_to_yaml_unit(raw_arr, unit, lsl, usl, typ):
    scale = UNIT_SCALE.get(unit, 1.0)
    scaled = raw_arr * scale
    if unit == "%":
        refs = [v for v in (lsl, usl, typ) if v is not None and abs(v) > 0]
        if refs and np.max(np.abs(scaled)) < 0.5 and max(abs(v) for v in refs) >= 1.0:
            scaled = scaled * 100.0
        elif not refs and np.max(np.abs(scaled)) < 0.5:
            scaled = scaled * 100.0
    return scaled

def choose_decimals(sigma, mu):
    ref = sigma if sigma > 0 else abs(mu)
    if ref == 0:
        return 3
    if ref >= 100:
        return 1
    if ref >= 1:
        return 2
    if ref >= 0.01:
        return 3
    return max(4, min(8, -int(math.floor(math.log10(ref))) + 2))

def compute_metric_stats(var_name, arr, spec_cfg, n_samples):
    disp = spec_cfg.get("display", var_name)
    desc = spec_cfg.get("description", "")
    unit = str(spec_cfg.get("unit", ""))
    lsl = parse_limit(spec_cfg.get("minimum"))
    usl = parse_limit(spec_cfg.get("maximum"))
    typ = parse_limit(spec_cfg.get("typical"))

    scaled = scale_to_yaml_unit(arr, unit, lsl, usl, typ)
    mu = float(np.mean(scaled))
    sigma = float(np.std(scaled, ddof=1)) if n_samples > 1 else 0.0
    rel_sigma = (sigma / abs(mu)) * 100.0 if abs(mu) > 1e-18 else 0.0
    lo_3s, hi_3s = mu - 3 * sigma, mu + 3 * sigma
    vmin, vmax = float(np.min(scaled)), float(np.max(scaled))
    decimals = choose_decimals(sigma, mu)

    cpk_parts = []
    if usl is not None and sigma > 0:
        cpk_parts.append((usl - mu) / (3 * sigma))
    if lsl is not None and sigma > 0:
        cpk_parts.append((mu - lsl) / (3 * sigma))
    cpk = min(cpk_parts) if cpk_parts else None

    passed = True
    if lsl is not None and vmin < lsl:
        passed = False
    if usl is not None and vmax > usl:
        passed = False

    return {
        "var": var_name,
        "display": disp,
        "description": desc,
        "unit": unit,
        "decimals": decimals,
        "mu": round(mu, decimals),
        "sigma": round(sigma, decimals),
        "rel_sigma": round(rel_sigma, 2),
        "lo_3s": round(lo_3s, decimals),
        "hi_3s": round(hi_3s, decimals),
        "vmin": round(vmin, decimals),
        "vmax": round(vmax, decimals),
        "lsl": lsl,
        "usl": usl,
        "typ": typ,
        "cpk": round(cpk, 2) if cpk is not None else None,
        "passed": passed,
        "values": [round(float(v), decimals + 3) for v in scaled],
    }

def main():
    parser = argparse.ArgumentParser(description="Generate interactive HTML report with linked Scatter controller.")
    parser.add_argument("--yaml", default=None, help="Path to CACE YAML file")
    parser.add_argument("--param", default=None, help="Monte Carlo parameter name in YAML")
    parser.add_argument("--run-dir", default=None, help="Root run folder (e.g. run_mc_NE)")
    args = parser.parse_args()

    yaml_path = find_yaml_file(args.yaml)
    with open(yaml_path, "r", encoding="utf-8") as f:
        doc = yaml.safe_load(f)

    circuit_name = doc.get("name", os.path.splitext(os.path.basename(yaml_path))[0])
    pdk_name = doc.get("PDK", "sky130A")
    param_name, pcfg = find_mc_parameter(doc, args.param)
    param_title = pcfg.get("display", param_name)

    ng_cfg = pcfg.get("tool", {}).get("ngspice", {})
    variables = ng_cfg.get("variables", [])
    suffix = ng_cfg.get("suffix", ".data")
    template_base = os.path.splitext(ng_cfg.get("template", "tb_mc"))[0]

    latest_tag, param_dir = locate_latest_run(doc, param_name, args.run_dir)

    data_files = sorted(glob.glob(os.path.join(param_dir, "run_*", "run_*", f"{template_base}_*{suffix}")))
    if not data_files:
        data_files = sorted(glob.glob(os.path.join(param_dir, "run_*", f"{template_base}_*{suffix}")))
    if not data_files:
        data_files = sorted(glob.glob(os.path.join(param_dir, "**", f"*{suffix}"), recursive=True))

    if not data_files:
        print(f"Error: No simulation '{suffix}' files found under {param_dir}")
        sys.exit(1)

    raw_rows = []
    for df in data_files:
        try:
            arr = np.loadtxt(df)
            if arr.size > 0:
                raw_rows.append(arr)
        except Exception:
            pass

    if not raw_rows:
        print(f"Error: All data files in {param_dir} were empty or unreadable.")
        sys.exit(1)

    data = np.vstack(raw_rows) if raw_rows[0].ndim == 1 else np.vstack([r for r in raw_rows if r.ndim == 2])
    n_samples = data.shape[0]

    var_to_col = {}
    for idx, vname in enumerate(variables):
        if vname is not None and str(vname).lower() != "null" and idx < data.shape[1]:
            var_to_col[str(vname)] = idx

    spec_block = pcfg.get("spec") or pcfg.get("results") or {}
    metrics_by_var = {}
    ordered_specs = []

    for vname, scfg in spec_block.items():
        if vname in var_to_col and isinstance(scfg, dict):
            m = compute_metric_stats(vname, data[:, var_to_col[vname]], scfg, n_samples)
            metrics_by_var[vname] = m
            ordered_specs.append(m)

    plot_block = pcfg.get("plot", {})
    if not plot_block:
        print(f"Warning: No 'plot:' section defined under '{param_name}' in {yaml_path}.")
        sys.exit(1)

    specified_plots = []
    for plot_id, pspec in plot_block.items():
        if not isinstance(pspec, dict):
            continue
        ptype = str(pspec.get("type", "histogram")).lower()
        xaxis_var = str(pspec.get("xaxis", ""))
        yaxis_var = str(pspec.get("yaxis", ""))
        target_var = xaxis_var if xaxis_var in var_to_col else yaxis_var

        if target_var not in var_to_col:
            print(f"Warning: Plot '{plot_id}' references unknown variable '{target_var}', skipping.")
            continue

        if target_var not in metrics_by_var:
            metrics_by_var[target_var] = compute_metric_stats(
                target_var, data[:, var_to_col[target_var]], {}, n_samples
            )

        m = metrics_by_var[target_var]
        specified_plots.append({
            "plotId": plot_id,
            "type": ptype,
            "title": pspec.get("title", f"{m['display']} ({plot_id})"),
            "xlabel": pspec.get("xlabel", f"{m['display']} ({m['unit']})"),
            "ylabel": pspec.get("ylabel", "Sample Count"),
            "metric": m,
        })

    if not specified_plots:
        print("Error: No valid plots could be built from the YAML 'plot:' section.")
        sys.exit(1)

    cond_parts = []
    for cname, ccfg in pcfg.get("conditions", {}).items():
        if cname == "iterations" or not isinstance(ccfg, dict):
            continue
        val = ccfg.get("enumerate", ccfg.get("typical"))
        if isinstance(val, list) and len(val) == 1:
            val = val[0]
        if val is not None:
            cond_parts.append(f"{cname}: <b>{val}</b>")
    cond_str = " &bull; ".join(cond_parts)

    all_passed = all(m["passed"] for m in ordered_specs) if ordered_specs else True
    status_badge = "PASS" if all_passed else "CHECK SPEC"
    badge_color = "#107c41" if all_passed else "#ca5010"

    kpi_html = ""
    for m in ordered_specs:
        cpk_tag = f" &bull; C<sub>pk</sub> = {m['cpk']}" if m["cpk"] is not None else ""
        kpi_html += f"""
      <div class="kpi">
        <div class="kpi-label">{m['display']} (<code>{m['var']}</code>)</div>
        <div class="kpi-val">{m['mu']} &plusmn; {m['sigma']} {m['unit']}</div>
        <div class="kpi-sub">&plusmn;3&sigma;: [{m['lo_3s']}, {m['hi_3s']}] {m['unit']}{cpk_tag}</div>
      </div>"""

    table_rows_html = ""
    for m in ordered_specs:
        cpk_str = f" (C<sub>pk</sub> = {m['cpk']:.2f})" if m["cpk"] is not None else ""
        if m["lsl"] is not None and m["usl"] is not None:
            spec_str = f"[{m['lsl']}, {m['usl']}] {m['unit']}{cpk_str}"
        elif m["lsl"] is not None:
            spec_str = f"&ge; {m['lsl']} {m['unit']}{cpk_str}"
        elif m["usl"] is not None:
            spec_str = f"&le; {m['usl']} {m['unit']}{cpk_str}"
        else:
            spec_str = "&mdash;"

        rel_str = f"{m['rel_sigma']:.2f}%" if m["unit"] != "%" else "&mdash;"
        row_status = '<span style="color:#107c41;font-weight:600;">PASS</span>' if m["passed"] else '<span style="color:#ca5010;font-weight:600;">FAIL</span>'

        table_rows_html += f"""
        <tr>
          <td><b>{m['display']}</b> (<code>{m['var']}</code>)</td>
          <td>{m['mu']} {m['unit']}</td>
          <td>{m['sigma']} {m['unit']}</td>
          <td>{rel_str}</td>
          <td>{m['lo_3s']} to {m['hi_3s']} {m['unit']}</td>
          <td>{m['vmin']} / {m['vmax']} {m['unit']}</td>
          <td>{spec_str}</td>
          <td>{row_status}</td>
        </tr>"""

    plots_html = ""
    for idx, p in enumerate(specified_plots):
        m = p["metric"]
        hist_id = f"spec_hist_{idx}"
        scat_id = f"spec_scat_{idx}"
        plots_html += f"""
  <div class="card">
    <div class="section-header">
      <div>
        <h2>{p['title']}</h2>
        <div class="plot-meta" id="meta_{idx}">Plot ID: <code>{p['plotId']}</code> &bull; Active Samples: <b>{n_samples}/{n_samples}</b> &bull; &mu; = {m['mu']} {m['unit']} &bull; &sigma; = {m['sigma']} {m['unit']} &bull; &plusmn;3&sigma; = [{m['lo_3s']}, {m['hi_3s']}] {m['unit']}</div>
      </div>
      <div class="inspector-pill" id="inspector_{idx}">Click any Scatter point to inspect run &bull; Drag on Scatter to filter Histogram</div>
    </div>
    <div class="charts-grid">
      <div class="chart-wrapper">
        <div class="toolbar">
          <span class="chart-label">Histogram &amp; Gaussian Fit (Linked to Scatter)</span>
          <div class="btn-group">
            <button onclick="zoomChart('{hist_id}', 1.25)">Zoom In (+)</button>
            <button onclick="zoomChart('{hist_id}', 0.8)">Zoom Out (&minus;)</button>
            <button onclick="resetHist('{idx}')">Reset</button>
          </div>
        </div>
        <div class="chart-box"><canvas id="{hist_id}"></canvas></div>
      </div>
      <div class="chart-wrapper">
        <div class="toolbar">
          <span class="chart-label">Scatter Controller (Click Point / Drag-Select Range / Ctrl+Drag Pan)</span>
          <div class="btn-group">
            <button onclick="zoomScatter({idx}, 1.25)">Zoom In (+)</button>
            <button onclick="zoomScatter({idx}, 0.8)">Zoom Out (&minus;)</button>
            <button onclick="resetAll({idx})">Reset Filter</button>
          </div>
        </div>
        <div class="chart-box"><canvas id="{scat_id}"></canvas></div>
      </div>
    </div>
  </div>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{circuit_name} — {param_title}</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.3/dist/chart.umd.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/hammerjs@2.0.8/hammer.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-plugin-zoom@2.0.1/dist/chartjs-plugin-zoom.min.js"></script>
<style>
  body {{
    font-family: "Segoe UI", Calibri, -apple-system, BlinkMacSystemFont, sans-serif;
    margin: 22px auto; max-width: 1260px; color: #242424; background: #f3f2f1; padding: 0 16px;
  }}
  .card {{
    background: #ffffff; border: 1px solid #d2d0ce; border-radius: 6px;
    padding: 18px 22px; margin-bottom: 18px; box-shadow: 0 1.6px 3.6px rgba(0,0,0,0.06);
  }}
  h1 {{ margin: 0 0 6px 0; font-size: 21px; font-weight: 600; color: #1b1a19; }}
  h2 {{ margin: 0; font-size: 16.5px; font-weight: 600; color: #1b1a19; }}
  .sub {{ color: #605e5c; font-size: 13.5px; margin-bottom: 14px; }}
  .plot-meta {{ color: #605e5c; font-size: 12.5px; margin-top: 3px; }}
  .inspector-pill {{
    background: #eff6fc; border: 1px solid #c7e0f4; color: #004578;
    border-radius: 4px; padding: 5px 10px; font-size: 12px; font-weight: 500;
  }}
  .badge {{
    display: inline-block; padding: 2px 10px; border-radius: 4px; color: #fff;
    font-weight: 600; font-size: 12px; background: {badge_color}; margin-left: 8px;
  }}
  .section-header {{
    display: flex; justify-content: space-between; align-items: center;
    flex-wrap: wrap; gap: 10px; margin-bottom: 12px; padding-bottom: 8px;
    border-bottom: 1px solid #edebe9;
  }}
  .charts-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }}
  @media (max-width: 960px) {{ .charts-grid {{ grid-template-columns: 1fr; }} }}
  .chart-wrapper {{ border: 1px solid #e1dfdd; border-radius: 4px; padding: 10px 12px; background: #ffffff; }}
  .toolbar {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; gap: 8px; }}
  .chart-label {{ font-size: 12px; font-weight: 600; color: #323130; }}
  .btn-group {{ display: flex; gap: 4px; }}
  .btn-group button {{
    background: #faf9f8; border: 1px solid #c8c6c4; border-radius: 3px;
    padding: 4px 8px; font-size: 11.5px; font-family: inherit; color: #242424; cursor: pointer;
  }}
  .btn-group button:hover {{ background: #e1dfdd; }}
  .chart-box {{ height: 350px; position: relative; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
  th, td {{ text-align: left; padding: 9px 12px; border: 1px solid #e1dfdd; }}
  th {{ background: #f3f2f1; font-weight: 600; color: #323130; }}
  tr:nth-child(even) td {{ background: #faf9f8; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; margin-bottom: 14px; }}
  .kpi {{
    background: #faf9f8; border: 1px solid #e1dfdd; border-left: 4px solid #0f6cbd;
    border-radius: 4px; padding: 10px 14px;
  }}
  .kpi-label {{ font-size: 12px; color: #605e5c; }}
  .kpi-val {{ font-size: 17px; font-weight: 600; color: #242424; margin-top: 2px; }}
  .kpi-sub {{ font-size: 12px; color: #605e5c; margin-top: 2px; }}
</style>
</head>
<body>
  <div class="card">
    <h1>{circuit_name} &mdash; {param_title} <span class="badge">{status_badge}</span></h1>
    <div class="sub">
      PDK: <b>{pdk_name}</b> &bull; {cond_str} &bull; Samples: <b>N = {n_samples}</b> &bull;
      Run Tag: <code>{os.path.basename(latest_tag)}</code>
    </div>

    <div class="kpi-row">{kpi_html}
    </div>

    <table>
      <thead>
        <tr>
          <th>Spec Parameter</th>
          <th>Mean (&mu;)</th>
          <th>Std Dev (&sigma;)</th>
          <th>Relative &sigma;/&mu;</th>
          <th>&minus;3&sigma; to +3&sigma;</th>
          <th>Min / Max</th>
          <th>Spec Limits (C<sub>pk</sub>)</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>{table_rows_html}
      </tbody>
    </table>
  </div>

  {plots_html}

<script>
  const plots = {json.dumps(specified_plots)};
  const nSamples = {n_samples};
  const chartRegistry = {{}};
  const selectedPointIdx = {{}};

  function computeHistogramAndGaussian(vals, decimals) {{
    const n = vals.length;
    if (n === 0) return {{ labels: [], counts: [], gaussian: [], edges: [], mu: 0, sigma: 0, lo3: 0, hi3: 0 }};
    const mu = vals.reduce((a, b) => a + b, 0) / n;
    const variance = n > 1 ? vals.reduce((acc, v) => acc + Math.pow(v - mu, 2), 0) / (n - 1) : 0;
    const sigma = Math.sqrt(variance);
    const vmin = Math.min(...vals);
    const vmax = Math.max(...vals);
    const numBins = Math.max(6, Math.min(25, Math.round(Math.sqrt(n) * 1.4)));
    const span = vmax > vmin ? (vmax - vmin) : (Math.abs(mu) * 0.01 || 1e-6);
    const step = span / numBins;

    const edges = [];
    for (let i = 0; i <= numBins; i++) edges.push(vmin + i * step);
    const counts = new Array(numBins).fill(0);
    vals.forEach(v => {{
      let b = Math.floor((v - vmin) / step);
      if (b >= numBins) b = numBins - 1;
      if (b < 0) b = 0;
      counts[b]++;
    }});

    const centers = [];
    const gaussian = [];
    for (let i = 0; i < numBins; i++) {{
      const c = 0.5 * (edges[i] + edges[i + 1]);
      centers.push(c.toFixed(decimals));
      if (sigma > 0) {{
        const pdf = (1.0 / (sigma * Math.sqrt(2 * Math.PI))) * Math.exp(-0.5 * Math.pow((c - mu) / sigma, 2));
        gaussian.push(Number((n * step * pdf).toFixed(2)));
      }} else {{
        gaussian.push(0);
      }}
    }}
    return {{
      labels: centers,
      counts,
      gaussian,
      edges,
      mu: Number(mu.toFixed(decimals)),
      sigma: Number(sigma.toFixed(decimals)),
      lo3: Number((mu - 3 * sigma).toFixed(decimals)),
      hi3: Number((mu + 3 * sigma).toFixed(decimals))
    }};
  }}

  function syncHistogramFromScatter(idx) {{
    const p = plots[idx];
    const m = p.metric;
    const scatChart = chartRegistry[`spec_scat_${{idx}}`];
    const histChart = chartRegistry[`spec_hist_${{idx}}`];
    if (!scatChart || !histChart) return;

    const xScale = scatChart.scales.x;
    const yScale = scatChart.scales.y;
    const visibleVals = [];
    m.values.forEach((val, i) => {{
      const runNum = i + 1;
      if (runNum >= xScale.min && runNum <= xScale.max && val >= yScale.min && val <= yScale.max) {{
        visibleVals.push(val);
      }}
    }});

    const subset = visibleVals.length > 0 ? visibleVals : m.values;
    const stats = computeHistogramAndGaussian(subset, m.decimals);

    histChart.data.labels = stats.labels;
    histChart.data.datasets[0].data = stats.gaussian;
    histChart.data.datasets[0].label = `Gaussian Fit (μ=${{stats.mu}} ${{m.unit}}, σ=${{stats.sigma}} ${{m.unit}})`;
    histChart.data.datasets[1].data = stats.counts;
    histChart.data.datasets[1].label = `${{p.ylabel}} (N=${{subset.length}})`;
    histChart.data.datasets[1].backgroundColor = stats.labels.map(() => 'rgba(15, 108, 189, 0.74)');
    histChart.update('none');

    // Update Scatter Mean and +/-3sigma lines for active subset
    scatChart.data.datasets[1].data = [{{x: xScale.min, y: stats.mu}}, {{x: xScale.max, y: stats.mu}}];
    scatChart.data.datasets[1].label = `Mean (${{stats.mu}} ${{m.unit}})`;
    scatChart.data.datasets[2].data = [{{x: xScale.min, y: stats.hi3}}, {{x: xScale.max, y: stats.hi3}}];
    scatChart.data.datasets[2].label = `+3σ (${{stats.hi3}} ${{m.unit}})`;
    scatChart.data.datasets[3].data = [{{x: xScale.min, y: stats.lo3}}, {{x: xScale.max, y: stats.lo3}}];
    scatChart.data.datasets[3].label = `-3σ (${{stats.lo3}} ${{m.unit}})`;
    scatChart.update('none');

    const metaEl = document.getElementById(`meta_${{idx}}`);
    if (metaEl) {{
      metaEl.innerHTML = `Plot ID: <code>${{p.plotId}}</code> &bull; Active Samples: <b>${{subset.length}}/${{nSamples}}</b> &bull; &mu; = ${{stats.mu}} ${{m.unit}} &bull; &sigma; = ${{stats.sigma}} ${{m.unit}} &bull; &plusmn;3&sigma; = [${{stats.lo3}}, ${{stats.hi3}}] ${{m.unit}}`;
    }}
  }}

  function highlightSingleRun(idx, pointIndex) {{
    const p = plots[idx];
    const m = p.metric;
    const scatChart = chartRegistry[`spec_scat_${{idx}}`];
    const histChart = chartRegistry[`spec_hist_${{idx}}`];
    selectedPointIdx[idx] = pointIndex;

    const val = m.values[pointIndex];
    const runNum = pointIndex + 1;
    const zScore = m.sigma > 0 ? ((val - m.mu) / m.sigma).toFixed(2) : '0.00';

    // Highlight selected dot on Scatter
    scatChart.data.datasets[0].pointBackgroundColor = m.values.map((_, i) => i === pointIndex ? '#d83b01' : '#0f6cbd');
    scatChart.data.datasets[0].pointRadius = m.values.map((_, i) => i === pointIndex ? 7.5 : 3.5);
    scatChart.update('none');

    // Highlight matching bin on Histogram
    const stats = computeHistogramAndGaussian(m.values, m.decimals);
    histChart.data.datasets[1].backgroundColor = stats.edges.slice(0, -1).map((edge, bIdx) => {{
      const nextEdge = stats.edges[bIdx + 1];
      const inBin = (val >= edge && (val < nextEdge || (bIdx === stats.edges.length - 2 && val <= nextEdge)));
      return inBin ? '#d83b01' : 'rgba(15, 108, 189, 0.74)';
    }});
    histChart.update('none');

    const insp = document.getElementById(`inspector_${{idx}}`);
    if (insp) {{
      insp.innerHTML = `Selected <b>Run #${{runNum}}</b>: <b>${{val.toFixed(m.decimals)}} ${{m.unit}}</b> (${{zScore >= 0 ? '+' : ''}}${{zScore}}&sigma; from &mu;)`;
    }}
  }}

  function zoomChart(id, factor) {{ if (chartRegistry[id]) chartRegistry[id].zoom(factor); }}
  function resetHist(idx) {{ if (chartRegistry[`spec_hist_${{idx}}`]) chartRegistry[`spec_hist_${{idx}}`].resetZoom(); }}

  function zoomScatter(idx, factor) {{
    const sc = chartRegistry[`spec_scat_${{idx}}`];
    if (sc) {{
      sc.zoom(factor);
      syncHistogramFromScatter(idx);
    }}
  }}

  function resetAll(idx) {{
    const p = plots[idx];
    const m = p.metric;
    const sc = chartRegistry[`spec_scat_${{idx}}`];
    const hc = chartRegistry[`spec_hist_${{idx}}`];
    if (sc) {{
      sc.data.datasets[0].pointBackgroundColor = '#0f6cbd';
      sc.data.datasets[0].pointRadius = 3.5;
      sc.resetZoom();
    }}
    if (hc) hc.resetZoom();
    syncHistogramFromScatter(idx);
    const insp = document.getElementById(`inspector_${{idx}}`);
    if (insp) insp.innerHTML = `Click any Scatter point to inspect run &bull; Drag on Scatter to filter Histogram`;
  }}

  plots.forEach((p, idx) => {{
    const m = p.metric;
    const histId = `spec_hist_${{idx}}`;
    const scatId = `spec_scat_${{idx}}`;
    const initStats = computeHistogramAndGaussian(m.values, m.decimals);
    const scatterPoints = m.values.map((v, i) => ({{ x: i + 1, y: v }}));

    // 1. Linked Histogram + Gaussian Chart
    chartRegistry[histId] = new Chart(document.getElementById(histId), {{
      data: {{
        labels: initStats.labels,
        datasets: [
          {{
            type: 'line',
            label: `Gaussian Fit (μ=${{initStats.mu}} ${{m.unit}}, σ=${{initStats.sigma}} ${{m.unit}})`,
            data: initStats.gaussian,
            borderColor: '#d83b01',
            backgroundColor: '#d83b01',
            borderWidth: 2.5,
            tension: 0.42,
            pointRadius: 3.5,
            pointHoverRadius: 5.5,
            order: 1
          }},
          {{
            type: 'bar',
            label: `${{p.ylabel}} (N=${{nSamples}})`,
            data: initStats.counts,
            backgroundColor: 'rgba(15, 108, 189, 0.74)',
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
          legend: {{ position: 'bottom', labels: {{ boxWidth: 14, font: {{ size: 12 }} }} }},
          tooltip: {{ callbacks: {{ title: (items) => `${{p.xlabel}}: ${{items[0].label}} ${{m.unit}}` }} }},
          zoom: {{
            pan: {{ enabled: true, mode: 'xy', modifierKey: 'ctrl' }},
            zoom: {{
              wheel: {{ enabled: true }},
              drag: {{ enabled: true, backgroundColor: 'rgba(15, 108, 189, 0.15)', borderColor: '#0f6cbd', borderWidth: 1 }},
              mode: 'xy'
            }}
          }}
        }},
        scales: {{
          x: {{ title: {{ display: true, text: p.xlabel, font: {{ size: 12, weight: '600' }} }}, grid: {{ display: false }} }},
          y: {{ beginAtZero: true, title: {{ display: true, text: p.ylabel, font: {{ size: 12, weight: '600' }} }}, grid: {{ color: '#edebe9' }} }}
        }}
      }}
    }});

    // 2. Interactive Scatter Controller
    const datasets = [
      {{
        label: `${{m.display}} (${{m.unit}})`,
        data: scatterPoints,
        backgroundColor: '#0f6cbd',
        borderColor: '#0f6cbd',
        pointRadius: 3.5,
        pointHoverRadius: 6.5
      }},
      {{
        type: 'line',
        label: `Mean (${{initStats.mu}} ${{m.unit}})`,
        data: [{{x: 1, y: initStats.mu}}, {{x: nSamples, y: initStats.mu}}],
        borderColor: '#107c41',
        borderWidth: 2,
        pointRadius: 0
      }},
      {{
        type: 'line',
        label: `+3σ (${{initStats.hi3}} ${{m.unit}})`,
        data: [{{x: 1, y: initStats.hi3}}, {{x: nSamples, y: initStats.hi3}}],
        borderColor: '#d83b01',
        borderDash: [5, 4],
        borderWidth: 1.5,
        pointRadius: 0
      }},
      {{
        type: 'line',
        label: `-3σ (${{initStats.lo3}} ${{m.unit}})`,
        data: [{{x: 1, y: initStats.lo3}}, {{x: nSamples, y: initStats.lo3}}],
        borderColor: '#d83b01',
        borderDash: [5, 4],
        borderWidth: 1.5,
        pointRadius: 0
      }}
    ];
    if (m.usl !== null) {{
      datasets.push({{
        type: 'line',
        label: `Max Spec (${{m.usl}} ${{m.unit}})`,
        data: [{{x: 1, y: m.usl}}, {{x: nSamples, y: m.usl}}],
        borderColor: '#a4262c',
        borderDash: [2, 2],
        borderWidth: 1.5,
        pointRadius: 0
      }});
    }}
    if (m.lsl !== null) {{
      datasets.push({{
        type: 'line',
        label: `Min Spec (${{m.lsl}} ${{m.unit}})`,
        data: [{{x: 1, y: m.lsl}}, {{x: nSamples, y: m.lsl}}],
        borderColor: '#a4262c',
        borderDash: [2, 2],
        borderWidth: 1.5,
        pointRadius: 0
      }});
    }}

    chartRegistry[scatId] = new Chart(document.getElementById(scatId), {{
      type: 'scatter',
      data: {{ datasets }},
      options: {{
        responsive: true,
        maintainAspectRatio: false,
        onClick: (evt, elements) => {{
          if (elements && elements.length > 0 && elements[0].datasetIndex === 0) {{
            highlightSingleRun(idx, elements[0].index);
          }}
        }},
        plugins: {{
          legend: {{ position: 'bottom', labels: {{ boxWidth: 14, font: {{ size: 12 }} }} }},
          tooltip: {{
            callbacks: {{
              label: (ctx) => `${{ctx.dataset.label}}: Run #${{ctx.parsed.x}} → ${{ctx.parsed.y}} ${{m.unit}}`
            }}
          }},
          zoom: {{
            pan: {{
              enabled: true,
              mode: 'xy',
              modifierKey: 'ctrl',
              onPanComplete: () => syncHistogramFromScatter(idx)
            }},
            zoom: {{
              wheel: {{ enabled: true }},
              drag: {{ enabled: true, backgroundColor: 'rgba(15, 108, 189, 0.15)', borderColor: '#0f6cbd', borderWidth: 1 }},
              mode: 'xy',
              onZoomComplete: () => syncHistogramFromScatter(idx)
            }}
          }}
        }},
        scales: {{
          x: {{
            type: 'linear',
            min: 1,
            max: nSamples,
            title: {{ display: true, text: 'Monte Carlo Iteration (#)', font: {{ size: 12, weight: '600' }} }},
            grid: {{ color: '#edebe9' }}
          }},
          y: {{
            title: {{ display: true, text: p.xlabel, font: {{ size: 12, weight: '600' }} }},
            grid: {{ color: '#edebe9' }}
          }}
        }}
      }}
    }});
  }});
</script>
</body>
</html>
"""

    html_path = os.path.join(latest_tag, f"{param_name}_report.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"Generated interactive HTML report with Scatter controller (N={n_samples}): {html_path}")

if __name__ == "__main__":
    main()
