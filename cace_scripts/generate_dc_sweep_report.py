#!/usr/bin/env python3
import argparse
import glob
import json
import math
import os
import re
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

AUTO_UNIT_BY_VAR = {
    "vout_swp": "V", "vin_swp": "V", "vdd_swp": "V",
    "iout_swp": "uA", "iref_swp": "uA", "idd_swp": "uA",
    "zout_swp": "kOhm", "zin_swp": "kOhm", "rout_swp": "kOhm",
}

PALETTE = [
    "#0f6cbd", "#d83b01", "#107c41", "#8764b8", "#008272",
    "#c239b3", "#ca5010", "#004e8c", "#498205", "#986f0b",
    "#e3008c", "#038387", "#7a7574", "#4f6bed", "#a4262c"
]


def base_signal_name(name):
    s = str(name).lower().strip()
    return re.sub(r"_(swp|sweep|min|max|typ|nom|lim|limit)$", "", s)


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


def find_yaml_file(explicit_yaml=None, run_dir=None):
    if explicit_yaml:
        return os.path.abspath(explicit_yaml)
    candidates = sorted(glob.glob("cace/*.yaml")) + sorted(glob.glob("*.yaml"))
    if not candidates and run_dir:
        base = os.path.abspath(run_dir)
        for parent in (base, os.path.dirname(base), os.path.dirname(os.path.dirname(base))):
            candidates = sorted(glob.glob(os.path.join(parent, "cace", "*.yaml"))) + sorted(glob.glob(os.path.join(parent, "*.yaml")))
            if candidates:
                break
    if not candidates:
        print("Error: No CACE .yaml file found. Pass --yaml <path>.")
        sys.exit(1)
    return candidates[0]


def find_sweep_parameter(doc, param_override=None):
    params = doc.get("parameters", {})
    if param_override and param_override in params:
        return param_override, params[param_override]
    for pname, pcfg in params.items():
        if not isinstance(pcfg, dict):
            continue
        ng_cfg = pcfg.get("tool", {}).get("ngspice", {})
        if ng_cfg.get("collate") == "iterations":
            continue
        if "sweep" in pname.lower() or "dc" in pname.lower():
            return pname, pcfg
        for pspec in pcfg.get("plot", {}).values():
            if isinstance(pspec, dict) and str(pspec.get("type", "")).lower() in ("xyplot", "2d", "line"):
                return pname, pcfg
    print("Error: Could not find a sweep parameter in YAML. Pass --param <name>.")
    sys.exit(1)


def locate_latest_run(doc, param_name, run_path_arg):
    direct_pdir = os.path.join(run_path_arg, "parameters", param_name)
    if os.path.isdir(direct_pdir):
        return run_path_arg, direct_pdir

    if os.path.isdir(run_path_arg):
        run_dirs = sorted(glob.glob(os.path.join(run_path_arg, "RUN_*")))
        for rdir in reversed(run_dirs):
            pdir = os.path.join(rdir, "parameters", param_name)
            if os.path.isdir(pdir):
                return rdir, pdir

    print(f"Error: No simulation data for parameter '{param_name}' found under '{run_path_arg}'.")
    sys.exit(1)


def extract_corner_label(run_subdir, template_base, fallback_idx):
    spice_files = glob.glob(os.path.join(run_subdir, f"{template_base}*.spice")) + glob.glob(os.path.join(run_subdir, "*.spice"))
    corner = None
    temp = None
    supplies = []

    for sf in spice_files:
        try:
            with open(sf, "r", encoding="utf-8", errors="replace") as f:
                txt = f.read()
            m_lib = re.search(r"\.lib\s+\S+\s+([a-zA-Z0-9_]+)", txt)
            if m_lib:
                corner = m_lib.group(1)
            m_temp = re.search(r"\.temp\s+([-+0-9.eE]+)", txt, re.IGNORECASE)
            if m_temp:
                temp = f"{float(m_temp.group(1)):g}°C"
            for m_sup in re.finditer(r"^(V[A-Za-z0-9_]+)\s+\S+\s+\S+\s+(?:dc\s+)?([-+0-9.eE]+)\s*$", txt, re.IGNORECASE | re.MULTILINE):
                vname, vval = m_sup.group(1), float(m_sup.group(2))
                if vname.upper() not in ("VSS", "GND", "VGND", "V0") and vval != 0.0:
                    supplies.append(f"{vname}={vval:g}V")
            if corner or temp or supplies:
                break
        except Exception:
            pass

    parts = [p for p in ([corner, temp] + supplies) if p]
    return " | ".join(parts) if parts else f"Corner #{fallback_idx + 1} ({os.path.basename(run_subdir)})"


def resolve_unit(var_name, spec_block):
    u = str(spec_block.get(var_name, {}).get("unit", ""))
    if u:
        return u
    base = base_signal_name(var_name)
    for skey, scfg in spec_block.items():
        if isinstance(scfg, dict) and base_signal_name(skey) == base and scfg.get("unit"):
            return str(scfg["unit"])
    return AUTO_UNIT_BY_VAR.get(var_name.lower(), "")


def scale_to_unit(raw_arr, unit):
    return raw_arr * UNIT_SCALE.get(unit, 1.0)


def choose_decimals(arr):
    span = float(np.max(arr) - np.min(arr)) if len(arr) > 0 else 0.0
    ref = span if span > 0 else (float(np.max(np.abs(arr))) if len(arr) > 0 else 1.0)
    if ref >= 100:
        return 1
    if ref >= 1:
        return 2
    if ref >= 0.01:
        return 3
    return max(4, min(6, -int(math.floor(math.log10(ref))) + 2)) if ref > 0 else 3


def main():
    parser = argparse.ArgumentParser(description="Interactive HTML report with single/pair markers & editable V/H crossing lines.")
    parser.add_argument("--yaml", default=None, help="Path to CACE YAML file")
    parser.add_argument("--param", default=None, help="Sweep parameter name in YAML (e.g. pvt_dc_sweep)")
    parser.add_argument("--run-dir", "--run-path", dest="run_dir", required=True, help="Run directory or RUN_* folder")
    parser.add_argument("--out", default=None, help="Optional explicit output HTML path")
    args = parser.parse_args()

    yaml_path = find_yaml_file(args.yaml, args.run_dir)
    with open(yaml_path, "r", encoding="utf-8") as f:
        doc = yaml.safe_load(f)

    circuit_name = doc.get("name", os.path.splitext(os.path.basename(yaml_path))[0])
    pdk_name = doc.get("PDK", "sky130A")
    param_name, pcfg = find_sweep_parameter(doc, args.param)
    param_title = pcfg.get("display", param_name)

    ng_cfg = pcfg.get("tool", {}).get("ngspice", {})
    variables = ng_cfg.get("variables", [])
    suffix = ng_cfg.get("suffix", ".data")
    template_base = os.path.splitext(ng_cfg.get("template", "tb_dc_sweep"))[0]

    latest_tag, param_dir = locate_latest_run(doc, param_name, args.run_dir)

    run_subdirs = sorted(
        glob.glob(os.path.join(param_dir, "run_*")),
        key=lambda p: int(re.search(r"run_(\d+)$", p).group(1)) if re.search(r"run_(\d+)$", p) else 0
    )

    curves = []
    for idx, rsub in enumerate(run_subdirs):
        dfiles = sorted(glob.glob(os.path.join(rsub, "**", f"*{suffix}"), recursive=True))
        if not dfiles:
            continue
        try:
            mat = np.loadtxt(dfiles[0])
            if mat.ndim == 1:
                mat = mat.reshape(1, -1)
            if mat.size == 0:
                continue
            label = extract_corner_label(rsub, template_base, idx)
            curves.append({"label": label, "dir": os.path.basename(rsub), "data": mat})
        except Exception:
            pass

    if not curves:
        print(f"Error: No valid '{suffix}' sweep files found under {param_dir}.")
        sys.exit(1)

    var_to_col = {}
    ncols = curves[0]["data"].shape[1]
    for idx, vname in enumerate(variables):
        if vname is not None and str(vname).lower() != "null" and idx < ncols:
            var_to_col[str(vname)] = idx

    spec_block = pcfg.get("spec") or pcfg.get("results") or {}
    plot_block = pcfg.get("plot", {})
    non_null_vars = [str(v) for v in variables if v is not None and str(v).lower() != "null" and str(v) in var_to_col]

    specified_plots = []
    if plot_block:
        for plot_id, pspec in plot_block.items():
            if not isinstance(pspec, dict):
                continue
            xvar = str(pspec.get("xaxis", non_null_vars[0] if non_null_vars else ""))
            yvar = str(pspec.get("yaxis", non_null_vars[1] if len(non_null_vars) > 1 else xvar))
            if xvar not in var_to_col or yvar not in var_to_col:
                continue
            xunit = resolve_unit(xvar, spec_block)
            yunit = resolve_unit(yvar, spec_block)
            specified_plots.append({
                "plotId": plot_id,
                "title": pspec.get("title", f"{yvar} vs. {xvar}"),
                "xlabel": pspec.get("xlabel", f"{xvar} ({xunit})" if xunit else xvar),
                "ylabel": pspec.get("ylabel", f"{yvar} ({yunit})" if yunit else yvar),
                "xvar": xvar,
                "yvar": yvar,
                "xunit": xunit,
                "yunit": yunit,
            })
    elif len(non_null_vars) >= 2:
        xvar = non_null_vars[0]
        xunit = resolve_unit(xvar, spec_block)
        for yvar in non_null_vars[1:]:
            yunit = resolve_unit(yvar, spec_block)
            specified_plots.append({
                "plotId": f"{yvar}_vs_{xvar}",
                "title": f"{yvar} vs. {xvar}",
                "xlabel": f"{xvar} ({xunit})" if xunit else xvar,
                "ylabel": f"{yvar} ({yunit})" if yunit else yvar,
                "xvar": xvar,
                "yvar": yvar,
                "xunit": xunit,
                "yunit": yunit,
            })

    if not specified_plots:
        print("Error: Could not resolve X/Y sweep columns from YAML.")
        sys.exit(1)

    primary = specified_plots[0]
    x_col = var_to_col[primary["xvar"]]
    y_col = var_to_col[primary["yvar"]]
    z_col = var_to_col.get("zout_swp")

    all_x_scaled = np.concatenate([scale_to_unit(c["data"][:, x_col], primary["xunit"]) for c in curves])
    all_y_scaled = np.concatenate([scale_to_unit(c["data"][:, y_col], primary["yunit"]) for c in curves])
    x_dec = choose_decimals(all_x_scaled)
    y_dec = choose_decimals(all_y_scaled)
    x_all_min, x_all_max = float(np.min(all_x_scaled)), float(np.max(all_x_scaled))

    # Keep Vout,min evaluation in summary table & KPI cards (without drawing static lines on the graph)
    vout_spec_key = next((k for k in spec_block if base_signal_name(k) == "vout"), None)
    vout_spec_cfg = spec_block.get(vout_spec_key, {}) if vout_spec_key else {}
    vout_max_lim = parse_limit(vout_spec_cfg.get("maximum"))
    vout_min_lim = parse_limit(vout_spec_cfg.get("minimum"))
    vout_unit = str(vout_spec_cfg.get("unit", primary["xunit"] or "V"))

    y_spec_cfg = spec_block.get(primary["yvar"], {})
    y_lsl = parse_limit(y_spec_cfg.get("minimum"))
    y_usl = parse_limit(y_spec_cfg.get("maximum"))

    corner_rows = []
    vcomp_list = []
    ynom_list = []

    for idx, c in enumerate(curves):
        xv = scale_to_unit(c["data"][:, x_col], primary["xunit"])
        yv = scale_to_unit(c["data"][:, y_col], primary["yunit"])

        x_nom_target = 0.9 if primary["xunit"] == "V" and np.min(xv) <= 0.9 <= np.max(xv) else float(np.median(xv))
        nom_idx = int(np.argmin(np.abs(xv - x_nom_target)))
        y_nom = float(yv[nom_idx])
        ynom_list.append(y_nom)

        sat_indices = np.where(yv >= 0.95 * y_nom)[0]
        v_comp = float(xv[sat_indices[0]]) if len(sat_indices) > 0 else float(xv[-1])
        vcomp_list.append(v_comp)

        if z_col is not None:
            zv = scale_to_unit(c["data"][:, z_col], resolve_unit("zout_swp", spec_block))
            z_str = f"{float(zv[nom_idx]):.1f} k&Omega;"
        elif primary["xunit"] == "V" and primary["yunit"] == "uA" and np.sum(xv >= x_nom_target) >= 2:
            mask = xv >= x_nom_target
            dv = float(xv[mask][-1] - xv[mask][0])
            di = float(yv[mask][-1] - yv[mask][0]) * 1e-6
            z_str = f"{(dv / di) / 1e3:.1f} k&Omega;" if abs(di) > 1e-12 else "&infin;"
        else:
            z_str = "&mdash;"

        checks = []
        if vout_max_lim is not None:
            checks.append(v_comp <= vout_max_lim)
        if vout_min_lim is not None:
            checks.append(v_comp >= vout_min_lim)
        if y_lsl is not None:
            checks.append(y_nom >= y_lsl)
        if y_usl is not None:
            checks.append(y_nom <= y_usl)

        row_ok = all(checks) if checks else True
        status_html = (
            '<span style="color:#107c41;font-weight:600;">PASS</span>'
            if row_ok else
            '<span style="color:#ca5010;font-weight:600;">FAIL</span>'
        ) if checks else '<span style="color:#605e5c;">INFO</span>'

        color_dot = f'<span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:{PALETTE[idx % len(PALETTE)]};margin-right:7px;"></span>'
        corner_rows.append({
            "ok": row_ok,
            "html": f"""
        <tr>
          <td>{color_dot}<b>{c['label']}</b></td>
          <td>{y_nom:.{y_dec}f} {primary['yunit']}</td>
          <td>{float(np.min(yv)):.{y_dec}f} / {float(np.max(yv)):.{y_dec}f} {primary['yunit']}</td>
          <td><b>{v_comp:.3f} {vout_unit}</b></td>
          <td>{z_str}</td>
          <td>{status_html}</td>
        </tr>"""
        })

    all_passed = all(r["ok"] for r in corner_rows)
    status_badge = "PASS" if all_passed else "CHECK SPEC"
    badge_color = "#107c41" if all_passed else "#ca5010"

    # Plot ONLY the simulation curves on the graph (no static threshold lines)
    chart_payloads = []
    for p in specified_plots:
        xc = var_to_col[p["xvar"]]
        yc = var_to_col[p["yvar"]]
        p_x_all = np.concatenate([scale_to_unit(c["data"][:, xc], p["xunit"]) for c in curves])
        p_y_all = np.concatenate([scale_to_unit(c["data"][:, yc], p["yunit"]) for c in curves])
        p_y_dec = choose_decimals(p_y_all)
        datasets = []

        for idx, c in enumerate(curves):
            xv = scale_to_unit(c["data"][:, xc], p["xunit"])
            yv = scale_to_unit(c["data"][:, yc], p["yunit"])
            pts = [{"x": round(float(x), x_dec + 2), "y": round(float(y), p_y_dec + 2)} for x, y in zip(xv, yv)]
            color = PALETTE[idx % len(PALETTE)]
            datasets.append({
                "label": c["label"],
                "data": pts,
                "borderColor": color,
                "backgroundColor": color,
                "borderWidth": 2.1,
                "pointRadius": 0,
                "pointHoverRadius": 5,
                "tension": 0.12,
                "showLine": True,
                "isDataCurve": True
            })

        x_lo, x_hi = float(np.min(p_x_all)), float(np.max(p_x_all))
        y_lo, y_hi = float(np.min(p_y_all)), float(np.max(p_y_all))

        chart_payloads.append({
            "plotId": p["plotId"],
            "title": p["title"],
            "xlabel": p["xlabel"],
            "ylabel": p["ylabel"],
            "xvar": p["xvar"],
            "yvar": p["yvar"],
            "xunit": p["xunit"],
            "yunit": p["yunit"],
            "xMin": round(x_lo, 6),
            "xMax": round(x_hi, 6),
            "yMin": round(y_lo, 6),
            "yMax": round(y_hi, 6),
            "datasets": datasets
        })

    plots_html = ""
    for idx, cp in enumerate(chart_payloads):
        cid = f"sweep_plot_{idx}"
        plots_html += f"""
  <div class="card">
    <div class="section-header">
      <div>
        <h2>{cp['title']}</h2>
        <div class="plot-meta">Plot ID: <code>{cp['plotId']}</code> &bull; Add unlimited <b>Vertical (X)</b> &amp; <b>Horizontal (Y)</b> cursor lines, edit their values directly, or drag any label box on the chart</div>
      </div>
      <div class="btn-group">
        <button id="mbtn_single_{idx}" onclick="setMarkerMode({idx}, 'single')">Single Marker</button>
        <button id="mbtn_pair_{idx}" onclick="setMarkerMode({idx}, 'pair')">Slope Pair (A&rarr;B)</button>
        <button onclick="addCursorLine({idx}, 'v')">+ Vertical Line ({cp['xvar']})</button>
        <button onclick="addCursorLine({idx}, 'h')">+ Horizontal Line ({cp['yvar']})</button>
        <button onclick="resetLabelPositions({idx})">Reset Labels</button>
        <button onclick="clearMarkers({idx})">Clear All</button>
        <button onclick="zoomChart('{cid}', 1.25)">Zoom In (+)</button>
        <button onclick="zoomChart('{cid}', 0.8)">Zoom Out (&minus;)</button>
        <button onclick="resetChart('{cid}')">Reset</button>
      </div>
    </div>
    <div class="slope-bar" id="slope_bar_{idx}">
      <b>Interactive Cursors &amp; Markers:</b> Click <b>+ Vertical Line</b> or <b>+ Horizontal Line</b> to add cursor lines that show all curve crossings (and edit their exact position below), or use <b>Single Marker</b> / <b>Slope Pair (A&rarr;B)</b>.
    </div>

    <div id="cursor_table_wrap_{idx}" style="display:none; margin-bottom:12px;">
      <table class="marker-table">
        <thead>
          <tr>
            <th>Cursor Line</th>
            <th>Orientation</th>
            <th>Position Value (Editable)</th>
            <th>All Curve Crossings</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody id="cursor_tbody_{idx}"></tbody>
      </table>
    </div>

    <div id="slope_table_wrap_{idx}" style="display:none; margin-bottom:12px;">
      <table class="marker-table">
        <thead>
          <tr>
            <th>Marker</th>
            <th>Point 1</th>
            <th>Point 2</th>
            <th>&Delta;X</th>
            <th>&Delta;Y</th>
            <th>Slope (&Delta;Y/&Delta;X)</th>
            <th>&Delta;X/&Delta;Y</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody id="slope_tbody_{idx}"></tbody>
      </table>
    </div>
    <div class="chart-box"><canvas id="{cid}"></canvas></div>
  </div>"""

    table_html = "".join(r["html"] for r in corner_rows)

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
  .badge {{
    display: inline-block; padding: 2px 10px; border-radius: 4px; color: #fff;
    font-weight: 600; font-size: 12px; background: {badge_color}; margin-left: 8px;
  }}
  .section-header {{
    display: flex; justify-content: space-between; align-items: center;
    flex-wrap: wrap; gap: 10px; margin-bottom: 10px; padding-bottom: 8px;
    border-bottom: 1px solid #edebe9;
  }}
  .slope-bar {{
    background: #f8f9fa; border: 1px solid #e1dfdd; border-left: 4px solid #0f6cbd;
    border-radius: 4px; padding: 8px 12px; margin-bottom: 10px; font-size: 13px; color: #242424;
  }}
  .btn-group {{ display: flex; gap: 6px; flex-wrap: wrap; }}
  .btn-group button, .del-btn {{
    background: #faf9f8; border: 1px solid #c8c6c4; border-radius: 3px;
    padding: 5px 10px; font-size: 12px; font-family: inherit; color: #242424; cursor: pointer;
  }}
  .btn-group button:hover, .del-btn:hover {{ background: #e1dfdd; }}
  .del-btn {{ padding: 2px 7px; font-size: 11px; color: #a4262c; }}
  .btn-group button.active-marker {{
    background: #0f6cbd; color: #ffffff; border-color: #0f6cbd; font-weight: 600;
  }}
  .cursor-input {{
    width: 96px; padding: 3px 6px; font-size: 12.5px; font-family: inherit;
    border: 1px solid #8a8886; border-radius: 3px; background: #ffffff; color: #1b1a19; font-weight: 600;
  }}
  .cursor-input:focus {{ outline: none; border-color: #0f6cbd; box-shadow: 0 0 0 2px rgba(15,108,189,0.2); }}
  .cross-chip {{
    display: inline-block; background: #f3f2f1; border: 1px solid #e1dfdd;
    border-radius: 3px; padding: 1px 6px; margin: 2px 4px 2px 0; font-size: 11.5px;
  }}
  .chart-box {{ height: 440px; position: relative; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
  th, td {{ text-align: left; padding: 9px 12px; border: 1px solid #e1dfdd; }}
  th {{ background: #f3f2f1; font-weight: 600; color: #323130; }}
  tr:nth-child(even) td {{ background: #faf9f8; }}
  .marker-table th, .marker-table td {{ padding: 6px 10px; font-size: 12.5px; vertical-align: middle; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-bottom: 14px; }}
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
      PDK: <b>{pdk_name}</b> &bull; Corners Evaluated: <b>{len(curves)}</b> &bull;
      Run Tag: <code>{os.path.basename(latest_tag)}</code>
    </div>

    <div class="kpi-row">
      <div class="kpi">
        <div class="kpi-label">Nominal {primary['yvar']} Range</div>
        <div class="kpi-val">{min(ynom_list):.{y_dec}f} – {max(ynom_list):.{y_dec}f} {primary['yunit']}</div>
        <div class="kpi-sub">Across all {len(curves)} PVT corners</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Compliance Voltage (V<sub>out,min</sub> at 95%)</div>
        <div class="kpi-val">{min(vcomp_list):.3f} – {max(vcomp_list):.3f} {vout_unit}</div>
        <div class="kpi-sub">{f"YAML Max Limit: &le; {vout_max_lim} {vout_unit}" if vout_max_lim is not None else "95% nominal saturation knee"}</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Sweep Range ({primary['xlabel']})</div>
        <div class="kpi-val">{x_all_min:.{x_dec}f} to {x_all_max:.{x_dec}f} {primary['xunit']}</div>
        <div class="kpi-sub">{curves[0]['data'].shape[0]} sweep points per corner</div>
      </div>
    </div>

    <table>
      <thead>
        <tr>
          <th>PVT Corner Condition</th>
          <th>Nominal {primary['yvar']}</th>
          <th>Sweep Min / Max</th>
          <th>V<sub>out,min</sub> (95% Nom.)</th>
          <th>Nominal Z<sub>out</sub></th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>{table_html}
      </tbody>
    </table>
  </div>

  {plots_html}

<script>
  const chartPayloads = {json.dumps(chart_payloads)};
  const chartRegistry = {{}};
  const markerState = {{}};
  const MARKER_COLORS = ['#d83b01', '#107c41', '#8764b8', '#008272', '#c239b3', '#ca5010', '#004e8c', '#498205'];
  const CURSOR_COLORS = ['#004e8c', '#c239b3', '#008272', '#ca5010', '#498205', '#8764b8', '#a4262c', '#0f6cbd'];

  function nextLetter(st) {{
    let used = 0;
    st.items.forEach(it => used += (it.type === 'single' ? 1 : 2));
    if (st.pending) used += 1;
    const code = 65 + used;
    return code <= 90 ? String.fromCharCode(code) : `M${{used + 1}}`;
  }}

  function reassignLabels(st) {{
    let idx = 0;
    const lbl = (i) => (65 + i <= 90 ? String.fromCharCode(65 + i) : `M${{i + 1}}`);
    st.items.forEach(it => {{
      if (it.type === 'single') {{
        it.labelA = lbl(idx++);
      }} else {{
        it.labelA = lbl(idx++);
        it.labelB = lbl(idx++);
      }}
    }});
    if (st.pending) st.pending.label = lbl(idx++);
  }}

  function reassignCursorNames(st) {{
    let vCount = 1;
    let hCount = 1;
    st.cursors.forEach(cur => {{
      cur.name = (cur.axis === 'v') ? `V${{vCount++}}` : `H${{hCount++}}`;
    }});
  }}

  function zoomChart(id, factor) {{ if (chartRegistry[id]) chartRegistry[id].zoom(factor); }}
  function resetChart(id) {{ if (chartRegistry[id]) chartRegistry[id].resetZoom(); }}

  function computeCursorCrossings(chart, cp, cur) {{
    const results = [];
    chart.data.datasets.forEach((ds, dsIdx) => {{
      if (!ds.isDataCurve || !chart.isDatasetVisible(dsIdx)) return;
      const pts = ds.data;
      if (!pts || pts.length === 0) return;

      if (cur.axis === 'v') {{
        const x0 = cur.value;
        for (let i = 0; i < pts.length - 1; i++) {{
          const p1 = pts[i], p2 = pts[i + 1];
          if ((p1.x <= x0 && x0 <= p2.x) || (p2.x <= x0 && x0 <= p1.x)) {{
            const dx = p2.x - p1.x;
            const yCross = Math.abs(dx) < 1e-15 ? p1.y : p1.y + ((x0 - p1.x) / dx) * (p2.y - p1.y);
            results.push({{
              curve: ds.label,
              color: ds.borderColor,
              x: x0,
              y: Number(yCross.toPrecision(5)),
              text: `${{yCross.toPrecision(4)}} ${{cp.yunit}}`
            }});
            break;
          }}
        }}
      }} else {{
        const y0 = cur.value;
        for (let i = 0; i < pts.length - 1; i++) {{
          const p1 = pts[i], p2 = pts[i + 1];
          if ((p1.y <= y0 && y0 <= p2.y) || (p2.y <= y0 && y0 <= p1.y)) {{
            const dy = p2.y - p1.y;
            const xCross = Math.abs(dy) < 1e-15 ? p1.x : p1.x + ((y0 - p1.y) / dy) * (p2.x - p1.x);
            results.push({{
              curve: ds.label,
              color: ds.borderColor,
              x: Number(xCross.toPrecision(5)),
              y: y0,
              text: `${{xCross.toPrecision(4)}} ${{cp.xunit}}`
            }});
          }}
        }}
      }}
    }});
    return results;
  }}

  function addCursorLine(plotIdx, axis, customVal = null) {{
    const cp = chartPayloads[plotIdx];
    const st = markerState[plotIdx];
    const sameAxisCount = st.cursors.filter(c => c.axis === axis).length;

    let initVal;
    if (customVal !== null) {{
      initVal = customVal;
    }} else if (axis === 'v') {{
      const span = cp.xMax - cp.xMin;
      const frac = 0.25 + ((sameAxisCount * 0.17) % 0.65);
      initVal = Number((cp.xMin + frac * span).toPrecision(4));
    }} else {{
      const span = cp.yMax - cp.yMin;
      const frac = 0.35 + ((sameAxisCount * 0.17) % 0.55);
      initVal = Number((cp.yMin + frac * span).toPrecision(4));
    }}

    const color = CURSOR_COLORS[st.cursors.length % CURSOR_COLORS.length];
    st.cursors.push({{
      axis,
      name: '',
      value: initVal,
      color,
      off: axis === 'v'
        ? {{ dx: 0, dy: 18 + (sameAxisCount % 4) * 26 }}
        : {{ dx: 85 + (sameAxisCount % 3) * 35, dy: -16 }}
    }});
    reassignCursorNames(st);
    updateMarkerOverlay(plotIdx);
  }}

  function updateCursorValue(plotIdx, curIdx, rawStr) {{
    const val = parseFloat(rawStr);
    if (!Number.isFinite(val)) return;
    const st = markerState[plotIdx];
    if (!st.cursors[curIdx]) return;
    st.cursors[curIdx].value = val;
    updateMarkerOverlay(plotIdx, false);
  }}

  function removeCursorLine(plotIdx, curIdx) {{
    const st = markerState[plotIdx];
    st.cursors.splice(curIdx, 1);
    reassignCursorNames(st);
    updateMarkerOverlay(plotIdx);
  }}

  function setMarkerMode(idx, mode) {{
    const st = markerState[idx];
    st.mode = (st.mode === mode) ? 'off' : mode;
    if (st.mode !== 'pair') st.pending = null;

    const btnS = document.getElementById(`mbtn_single_${{idx}}`);
    const btnP = document.getElementById(`mbtn_pair_${{idx}}`);
    const chart = chartRegistry[`sweep_plot_${{idx}}`];

    btnS.classList.toggle('active-marker', st.mode === 'single');
    btnP.classList.toggle('active-marker', st.mode === 'pair');
    btnS.textContent = st.mode === 'single' ? 'Single Marker: ON' : 'Single Marker';
    btnP.textContent = st.mode === 'pair' ? 'Slope Pair: ON' : 'Slope Pair (A→B)';

    chart.options.plugins.zoom.zoom.drag.enabled = (st.mode === 'off');

    const bar = document.getElementById(`slope_bar_${{idx}}`);
    if (st.mode === 'single') {{
      bar.innerHTML = `<b>Single Marker Mode ON:</b> Click any point on a curve to drop marker <b>${{nextLetter(st)}}</b>. Drag any label box to arrange it.`;
    }} else if (st.mode === 'pair') {{
      bar.innerHTML = `<b>Slope Pair Mode ON:</b> Click first point <b>${{nextLetter(st)}}</b>, then click a second point to measure slope.`;
    }} else {{
      bar.innerHTML = `<b>Interactive Cursors &amp; Markers:</b> Click <b>+ Vertical Line</b> or <b>+ Horizontal Line</b> to add cursor lines (and edit their exact values below), or use <b>Single Marker</b> / <b>Slope Pair</b>.`;
    }}
    updateMarkerOverlay(idx);
  }}

  function resetLabelPositions(idx) {{
    const st = markerState[idx];
    st.items.forEach((it, i) => {{
      if (it.type === 'single') {{
        it.offA = {{ dx: 12, dy: -32 - (i % 4) * 24 }};
      }} else {{
        it.offA = {{ dx: -15, dy: -36 - (i % 3) * 24 }};
        it.offB = {{ dx: 15, dy: 26 + (i % 3) * 24 }};
        it.offS = {{ dx: 0, dy: -34 - (i % 3) * 24 }};
      }}
    }});
    st.cursors.forEach((cur, i) => {{
      cur.off = cur.axis === 'v'
        ? {{ dx: 0, dy: 18 + (i % 4) * 26 }}
        : {{ dx: 85 + (i % 3) * 35, dy: -16 }};
    }});
    if (st.pending) st.pending.off = {{ dx: 10, dy: -32 }};
    const chart = chartRegistry[`sweep_plot_${{idx}}`];
    if (chart) chart.update('none');
  }}

  function removeMarkerItem(plotIdx, itemIdx) {{
    const st = markerState[plotIdx];
    st.items.splice(itemIdx, 1);
    reassignLabels(st);
    updateMarkerOverlay(plotIdx);
  }}

  function clearMarkers(idx) {{
    const st = markerState[idx];
    st.items = [];
    st.cursors = [];
    st.pending = null;
    st.boxes = [];
    st.dragging = null;
    updateMarkerOverlay(idx);
  }}

  function formatInverseSlope(dx, dy, xunit, yunit) {{
    if (Math.abs(dy) < 1e-15) return '∞';
    const inv = dx / dy;
    if (xunit === 'V' && yunit === 'uA') return `${{(inv * 1000).toFixed(2)}} kΩ`;
    if (xunit === 'V' && yunit === 'mA') return `${{(inv * 1000).toFixed(2)}} Ω`;
    return `${{inv.toPrecision(4)}} ${{xunit}}/${{yunit}}`;
  }}

  function drawDraggableBox(ctx, text, anchorX, anchorY, off, style, area) {{
    ctx.save();
    ctx.font = style.font;
    const padX = 8;
    const boxH = 22;
    const textW = ctx.measureText(text).width;
    const boxW = textW + padX * 2;

    let bx = anchorX + off.dx - boxW / 2;
    let by = anchorY + off.dy - boxH / 2;

    bx = Math.max(area.left + 3, Math.min(area.right - boxW - 3, bx));
    by = Math.max(area.top + 3, Math.min(area.bottom - boxH - 3, by));

    const cx = bx + boxW / 2;
    const cy = by + boxH / 2;

    ctx.strokeStyle = style.borderColor;
    ctx.lineWidth = 1.1;
    ctx.setLineDash([2, 2]);
    ctx.beginPath();
    ctx.moveTo(anchorX, anchorY);
    ctx.lineTo(cx, cy);
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.fillStyle = style.bgColor;
    ctx.strokeStyle = style.borderColor;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(bx, by, boxW, boxH, 4);
    else ctx.rect(bx, by, boxW, boxH);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = style.textColor;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, bx + padX, by + boxH / 2);
    ctx.restore();

    return {{ x: bx, y: by, w: boxW, h: boxH }};
  }}

  const markerLabelsPlugin = {{
    id: 'markerLabelsPlugin',
    afterDatasetsDraw(chart) {{
      const plotIdx = chart.options.plotIdx;
      const st = markerState[plotIdx];
      const cp = chartPayloads[plotIdx];
      if (!st || !cp) return;

      const xScale = chart.scales.x;
      const yScale = chart.scales.y;
      const area = chart.chartArea;
      const ctx = chart.ctx;
      const hitBoxes = [];

      st.cursors.forEach((cur, curIdx) => {{
        const crossings = computeCursorCrossings(chart, cp, cur);
        ctx.save();
        ctx.beginPath();
        ctx.rect(area.left, area.top, area.right - area.left, area.bottom - area.top);
        ctx.clip();

        ctx.strokeStyle = cur.color;
        ctx.lineWidth = 1.9;
        ctx.setLineDash([6, 4]);

        let anchorX, anchorY;
        if (cur.axis === 'v') {{
          const px = xScale.getPixelForValue(cur.value);
          ctx.beginPath();
          ctx.moveTo(px, area.top);
          ctx.lineTo(px, area.bottom);
          ctx.stroke();
          anchorX = px;
          anchorY = area.top + 14;
        }} else {{
          const py = yScale.getPixelForValue(cur.value);
          ctx.beginPath();
          ctx.moveTo(area.left, py);
          ctx.lineTo(area.right, py);
          ctx.stroke();
          anchorX = area.left + 16;
          anchorY = py;
        }}
        ctx.setLineDash([]);

        crossings.forEach(cr => {{
          const cx = xScale.getPixelForValue(cr.x);
          const cy = yScale.getPixelForValue(cr.y);
          ctx.fillStyle = cr.color || cur.color;
          ctx.strokeStyle = '#ffffff';
          ctx.lineWidth = 1.6;
          ctx.beginPath();
          ctx.arc(cx, cy, 4.8, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
        }});
        ctx.restore();

        const unit = cur.axis === 'v' ? cp.xunit : cp.yunit;
        const axisVar = cur.axis === 'v' ? cp.xvar : cp.yvar;
        const crossSummary = crossings.length > 0
          ? crossings.map(c => `${{c.curve.split('|')[0].trim()}}=${{c.text}}`).join(', ')
          : 'No curve crossing';
        const badgeText = `${{cur.name}} (${{axisVar}}=${{cur.value}} ${{unit}}): ${{crossSummary}}`;

        const rectC = drawDraggableBox(ctx, badgeText, anchorX, anchorY, cur.off, {{
          font: '600 11px "Segoe UI", Calibri, sans-serif',
          bgColor: 'rgba(255, 255, 255, 0.96)',
          borderColor: cur.color,
          textColor: '#1b1a19'
        }}, area);
        hitBoxes.push({{ ...rectC, curIdx, kind: 'C' }});
      }});

      st.items.forEach((it, itemIdx) => {{
        const color = it.color;
        const ax = xScale.getPixelForValue(it.a.x);
        const ay = yScale.getPixelForValue(it.a.y);

        const labelA = `${{it.labelA}} [${{it.a.curve}}]: (${{it.a.x}} ${{cp.xunit}}, ${{it.a.y}} ${{cp.yunit}})`;
        const rectA = drawDraggableBox(ctx, labelA, ax, ay, it.offA, {{
          font: '600 11.5px "Segoe UI", Calibri, sans-serif',
          bgColor: 'rgba(255, 255, 255, 0.96)',
          borderColor: color,
          textColor: '#1b1a19'
        }}, area);
        hitBoxes.push({{ ...rectA, itemIdx, kind: 'A' }});

        if (it.type === 'pair') {{
          const bx = xScale.getPixelForValue(it.b.x);
          const by = yScale.getPixelForValue(it.b.y);
          const mx = (ax + bx) / 2;
          const my = (ay + by) / 2;

          const labelB = `${{it.labelB}} [${{it.b.curve}}]: (${{it.b.x}} ${{cp.xunit}}, ${{it.b.y}} ${{cp.yunit}})`;
          const rectB = drawDraggableBox(ctx, labelB, bx, by, it.offB, {{
            font: '600 11.5px "Segoe UI", Calibri, sans-serif',
            bgColor: 'rgba(255, 255, 255, 0.96)',
            borderColor: color,
            textColor: '#1b1a19'
          }}, area);
          hitBoxes.push({{ ...rectB, itemIdx, kind: 'B' }});

          const dx = it.b.x - it.a.x;
          const dy = it.b.y - it.a.y;
          const slope = Math.abs(dx) > 1e-15 ? (dy / dx) : Infinity;
          const slopeStr = Number.isFinite(slope) ? `${{slope.toPrecision(3)}} ${{cp.yunit}}/${{cp.xunit}}` : '∞';
          const invStr = formatInverseSlope(dx, dy, cp.xunit, cp.yunit);
          const lineText = `${{it.labelA}}→${{it.labelB}}: Slope=${{slopeStr}} | ${{invStr}}`;

          const rectS = drawDraggableBox(ctx, lineText, mx, my, it.offS, {{
            font: '700 11.5px "Segoe UI", Calibri, sans-serif',
            bgColor: color,
            borderColor: color,
            textColor: '#ffffff'
          }}, area);
          hitBoxes.push({{ ...rectS, itemIdx, kind: 'S' }});
        }}
      }});

      if (st.pending) {{
        const px = xScale.getPixelForValue(st.pending.x);
        const py = yScale.getPixelForValue(st.pending.y);
        const labelP = `${{st.pending.label}} [${{st.pending.curve}}]: (${{st.pending.x}} ${{cp.xunit}}, ${{st.pending.y}} ${{cp.yunit}})`;
        const rectP = drawDraggableBox(ctx, labelP, px, py, st.pending.off, {{
          font: '600 11.5px "Segoe UI", Calibri, sans-serif',
          bgColor: 'rgba(255, 255, 255, 0.96)',
          borderColor: st.pending.color,
          textColor: '#1b1a19'
        }}, area);
        hitBoxes.push({{ ...rectP, itemIdx: -1, kind: 'P' }});
      }}

      st.boxes = hitBoxes;
    }}
  }};

  function renderCursorTable(idx, rebuildInputs = true) {{
    const cp = chartPayloads[idx];
    const st = markerState[idx];
    const chart = chartRegistry[`sweep_plot_${{idx}}`];
    const wrap = document.getElementById(`cursor_table_wrap_${{idx}}`);
    const tbody = document.getElementById(`cursor_tbody_${{idx}}`);

    if (st.cursors.length === 0) {{
      wrap.style.display = 'none';
      tbody.innerHTML = '';
      return;
    }}
    wrap.style.display = 'block';

    if (rebuildInputs) {{
      tbody.innerHTML = st.cursors.map((cur, curIdx) => {{
        const isV = cur.axis === 'v';
        const unit = isV ? cp.xunit : cp.yunit;
        const axisVar = isV ? cp.xvar : cp.yvar;
        const step = isV ? Math.max((cp.xMax - cp.xMin) / 200, 0.001) : Math.max((cp.yMax - cp.yMin) / 200, 0.001);
        const dot = `<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${{cur.color}};margin-right:6px;"></span>`;
        const crossings = computeCursorCrossings(chart, cp, cur);
        const chips = crossings.length > 0
          ? crossings.map(c => `<span class="cross-chip" style="border-left:3px solid ${{c.color}};"><b>${{c.curve}}</b>: ${{c.text}}</span>`).join('')
          : '<span style="color:#605e5c;">Outside visible curve range</span>';

        return `
          <tr>
            <td>${{dot}}<b>${{cur.name}}</b></td>
            <td>${{isV ? 'Vertical (X)' : 'Horizontal (Y)'}}</td>
            <td>
              <code>${{axisVar}}</code> =
              <input type="number" step="${{step.toPrecision(2)}}" class="cursor-input" value="${{cur.value}}"
                     oninput="updateCursorValue(${{idx}}, ${{curIdx}}, this.value)">
              <span>${{unit}}</span>
            </td>
            <td id="cursor_cross_${{idx}}_${{curIdx}}">${{chips}}</td>
            <td><button class="del-btn" onclick="removeCursorLine(${{idx}}, ${{curIdx}})">Remove</button></td>
          </tr>`;
      }}).join('');
    }} else {{
      st.cursors.forEach((cur, curIdx) => {{
        const cell = document.getElementById(`cursor_cross_${{idx}}_${{curIdx}}`);
        if (!cell) return;
        const crossings = computeCursorCrossings(chart, cp, cur);
        cell.innerHTML = crossings.length > 0
          ? crossings.map(c => `<span class="cross-chip" style="border-left:3px solid ${{c.color}};"><b>${{c.curve}}</b>: ${{c.text}}</span>`).join('')
          : '<span style="color:#605e5c;">Outside visible curve range</span>';
      }});
    }}
  }}

  function updateMarkerOverlay(idx, rebuildCursorInputs = true) {{
    const cp = chartPayloads[idx];
    const st = markerState[idx];
    const chart = chartRegistry[`sweep_plot_${{idx}}`];

    chart.data.datasets = chart.data.datasets.filter(ds => !ds.isMarkerOverlay);

    st.items.forEach((it) => {{
      if (it.type === 'single') {{
        chart.data.datasets.push({{
          label: `Marker ${{it.labelA}}`,
          data: [{{ x: it.a.x, y: it.a.y }}],
          borderColor: it.color,
          backgroundColor: it.color,
          pointRadius: 7,
          pointHoverRadius: 8.5,
          pointStyle: 'circle',
          showLine: false,
          isMarkerOverlay: true
        }});
      }} else {{
        chart.data.datasets.push({{
          label: `Pair ${{it.labelA}}–${{it.labelB}}`,
          data: [{{ x: it.a.x, y: it.a.y }}, {{ x: it.b.x, y: it.b.y }}],
          borderColor: it.color,
          backgroundColor: it.color,
          borderDash: [5, 3],
          borderWidth: 2.2,
          pointRadius: 6.5,
          pointHoverRadius: 8,
          pointStyle: 'rectRot',
          showLine: true,
          isMarkerOverlay: true
        }});
      }}
    }});

    if (st.pending) {{
      chart.data.datasets.push({{
        label: `Marker ${{st.pending.label}} (pending)`,
        data: [{{ x: st.pending.x, y: st.pending.y }}],
        borderColor: st.pending.color,
        backgroundColor: st.pending.color,
        pointRadius: 7,
        pointStyle: 'triangle',
        showLine: false,
        isMarkerOverlay: true
      }});
    }}

    chart.update('none');
    renderCursorTable(idx, rebuildCursorInputs);

    const bar = document.getElementById(`slope_bar_${{idx}}`);
    const wrap = document.getElementById(`slope_table_wrap_${{idx}}`);
    const tbody = document.getElementById(`slope_tbody_${{idx}}`);

    if (st.pending) {{
      bar.innerHTML =
        `<b>Marker ${{st.pending.label}}</b> [<code>${{st.pending.curve}}</code>]: (<b>${{st.pending.x}} ${{cp.xunit}}</b>, <b>${{st.pending.y}} ${{cp.yunit}}</b>) &mdash; <i>Click a second point to complete Slope Pair</i>`;
    }} else if (st.mode === 'single') {{
      bar.innerHTML = `<b>Single Marker Mode ON:</b> Click any point on a curve to place <b>${{nextLetter(st)}}</b>. Drag any label box to reposition it.`;
    }} else if (st.mode === 'pair') {{
      bar.innerHTML = `<b>Slope Pair Mode ON:</b> Click first point <b>${{nextLetter(st)}}</b>, then click a second point to measure slope.`;
    }}

    if (st.items.length === 0) {{
      wrap.style.display = 'none';
      tbody.innerHTML = '';
    }} else {{
      wrap.style.display = 'block';
      tbody.innerHTML = st.items.map((it, itemIdx) => {{
        const dot = `<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${{it.color}};margin-right:6px;"></span>`;
        if (it.type === 'single') {{
          return `
            <tr>
              <td>${{dot}}<b>${{it.labelA}}</b> (Point)</td>
              <td><b>${{it.labelA}}</b>: (${{it.a.x}} ${{cp.xunit}}, ${{it.a.y}} ${{cp.yunit}}) <br><small style="color:#605e5c;">${{it.a.curve}}</small></td>
              <td>&mdash;</td>
              <td>&mdash;</td>
              <td>&mdash;</td>
              <td>&mdash;</td>
              <td>&mdash;</td>
              <td><button class="del-btn" onclick="removeMarkerItem(${{idx}}, ${{itemIdx}})">Remove</button></td>
            </tr>`;
        }}
        const dx = it.b.x - it.a.x;
        const dy = it.b.y - it.a.y;
        const slope = Math.abs(dx) > 1e-15 ? (dy / dx) : Infinity;
        const slopeStr = Number.isFinite(slope) ? `${{slope.toPrecision(4)}} ${{cp.yunit}}/${{cp.xunit}}` : '∞';
        const invStr = formatInverseSlope(dx, dy, cp.xunit, cp.yunit);
        return `
          <tr>
            <td>${{dot}}<b>${{it.labelA}} &rarr; ${{it.labelB}}</b></td>
            <td><b>${{it.labelA}}</b>: (${{it.a.x}} ${{cp.xunit}}, ${{it.a.y}} ${{cp.yunit}}) <br><small style="color:#605e5c;">${{it.a.curve}}</small></td>
            <td><b>${{it.labelB}}</b>: (${{it.b.x}} ${{cp.xunit}}, ${{it.b.y}} ${{cp.yunit}}) <br><small style="color:#605e5c;">${{it.b.curve}}</small></td>
            <td>${{dx.toPrecision(4)}} ${{cp.xunit}}</td>
            <td>${{dy.toPrecision(4)}} ${{cp.yunit}}</td>
            <td style="color:#0f6cbd;font-weight:600;">${{slopeStr}}</td>
            <td style="color:#107c41;font-weight:600;">${{invStr}}</td>
            <td><button class="del-btn" onclick="removeMarkerItem(${{idx}}, ${{itemIdx}})">Remove</button></td>
          </tr>`;
      }}).join('');
    }}
  }}

  function findHitBox(st, mx, my) {{
    for (let i = st.boxes.length - 1; i >= 0; i--) {{
      const b = st.boxes[i];
      if (mx >= b.x && mx <= b.x + b.w && my >= b.y && my <= b.y + b.h) return b;
    }}
    return null;
  }}

  chartPayloads.forEach((cp, idx) => {{
    const cid = `sweep_plot_${{idx}}`;
    const canvas = document.getElementById(cid);
    markerState[idx] = {{ mode: 'off', items: [], cursors: [], pending: null, boxes: [], dragging: null, justDragged: false }};

    const chart = new Chart(canvas, {{
      type: 'scatter',
      data: {{ datasets: cp.datasets }},
      plugins: [markerLabelsPlugin],
      options: {{
        plotIdx: idx,
        responsive: true,
        maintainAspectRatio: false,
        interaction: {{ mode: 'nearest', axis: 'xy', intersect: false }},
        onClick: (evt, elements, ch) => {{
          const st = markerState[idx];
          if (st.justDragged) {{
            st.justDragged = false;
            return;
          }}
          if (st.mode === 'off' || !elements || elements.length === 0) return;
          const hit = elements.find(el => ch.data.datasets[el.datasetIndex].isDataCurve && ch.isDatasetVisible(el.datasetIndex));
          if (!hit) return;
          const ds = ch.data.datasets[hit.datasetIndex];
          const pt = ds.data[hit.index];
          const color = MARKER_COLORS[st.items.length % MARKER_COLORS.length];

          if (st.mode === 'single') {{
            const i = st.items.length;
            st.items.push({{
              type: 'single',
              labelA: nextLetter(st),
              color,
              a: {{ x: pt.x, y: pt.y, curve: ds.label }},
              offA: {{ dx: 12, dy: -32 - (i % 4) * 24 }}
            }});
          }} else if (st.mode === 'pair') {{
            if (!st.pending) {{
              st.pending = {{
                label: nextLetter(st),
                color,
                x: pt.x,
                y: pt.y,
                curve: ds.label,
                off: {{ dx: 0, dy: -32 }}
              }};
            }} else {{
              const i = st.items.length;
              st.items.push({{
                type: 'pair',
                labelA: st.pending.label,
                labelB: nextLetter(st),
                color: st.pending.color,
                a: {{ x: st.pending.x, y: st.pending.y, curve: st.pending.curve }},
                b: {{ x: pt.x, y: pt.y, curve: ds.label }},
                offA: {{ dx: -15, dy: -36 - (i % 3) * 24 }},
                offB: {{ dx: 15, dy: 26 + (i % 3) * 24 }},
                offS: {{ dx: 0, dy: -34 - (i % 3) * 24 }}
              }});
              st.pending = null;
            }}
          }}
          updateMarkerOverlay(idx);
        }},
        plugins: {{
          legend: {{
            position: 'bottom',
            labels: {{ boxWidth: 14, font: {{ size: 12 }} }},
            onClick: (e, legendItem, legend) => {{
              Chart.defaults.plugins.legend.onClick(e, legendItem, legend);
              renderCursorTable(idx, true);
            }}
          }},
          tooltip: {{
            callbacks: {{
              label: (ctx) => `${{ctx.dataset.label}}: (${{ctx.parsed.x}} ${{cp.xunit}}, ${{ctx.parsed.y}} ${{cp.yunit}})`
            }}
          }},
          zoom: {{
            pan: {{ enabled: true, mode: 'xy', modifierKey: 'ctrl' }},
            zoom: {{
              wheel: {{ enabled: true }},
              pinch: {{ enabled: true }},
              drag: {{
                enabled: true,
                backgroundColor: 'rgba(15, 108, 189, 0.15)',
                borderColor: '#0f6cbd',
                borderWidth: 1
              }},
              mode: 'xy'
            }}
          }}
        }},
        scales: {{
          x: {{
            type: 'linear',
            title: {{ display: true, text: cp.xlabel, font: {{ size: 12.5, weight: '600' }} }},
            grid: {{ color: '#edebe9' }}
          }},
          y: {{
            title: {{ display: true, text: cp.ylabel, font: {{ size: 12.5, weight: '600' }} }},
            grid: {{ color: '#edebe9' }}
          }}
        }}
      }}
    }});

    canvas.addEventListener('mousedown', (e) => {{
      const st = markerState[idx];
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;
      const hit = findHitBox(st, mx, my);
      if (hit) {{
        e.stopImmediatePropagation();
        e.preventDefault();
        let targetOff;
        if (hit.kind === 'C') {{
          targetOff = st.cursors[hit.curIdx].off;
        }} else if (hit.kind === 'P' && st.pending) {{
          targetOff = st.pending.off;
        }} else {{
          const it = st.items[hit.itemIdx];
          targetOff = hit.kind === 'A' ? it.offA : (hit.kind === 'B' ? it.offB : it.offS);
        }}
        st.dragging = {{
          startX: mx,
          startY: my,
          origDx: targetOff.dx,
          origDy: targetOff.dy,
          targetOff
        }};
        canvas.style.cursor = 'grabbing';
      }}
    }}, true);

    window.addEventListener('mousemove', (e) => {{
      const st = markerState[idx];
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;
      if (st.dragging) {{
        st.dragging.targetOff.dx = st.dragging.origDx + (mx - st.dragging.startX);
        st.dragging.targetOff.dy = st.dragging.origDy + (my - st.dragging.startY);
        st.justDragged = true;
        chart.update('none');
      }} else if (mx >= 0 && mx <= rect.width && my >= 0 && my <= rect.height) {{
        const hoverBox = findHitBox(st, mx, my);
        if (hoverBox) canvas.style.cursor = 'grab';
        else canvas.style.cursor = st.mode !== 'off' ? 'crosshair' : 'default';
      }}
    }});

    window.addEventListener('mouseup', () => {{
      const st = markerState[idx];
      if (st.dragging) {{
        st.dragging = null;
        canvas.style.cursor = st.mode !== 'off' ? 'crosshair' : 'default';
      }}
    }});

    chartRegistry[cid] = chart;
  }});
</script>
</body>
</html>
"""

    html_path = args.out or os.path.join(latest_tag, f"{param_name}_report.html")
    try:
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html)
    except PermissionError:
        fallback_path = os.path.abspath(f"{param_name}_report.html")
        print(f"Warning: '{html_path}' is not writable; saving report to '{fallback_path}' instead.")
        html_path = fallback_path
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html)

    print(f"Generated interactive DC sweep HTML report: {html_path}")


if __name__ == "__main__":
    main()
