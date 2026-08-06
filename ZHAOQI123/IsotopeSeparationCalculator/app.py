import os
import tempfile
import importlib.metadata as importlib_metadata
import platform
import sys

# Reproducible single-thread numerical execution. These variables are set
# before NumPy is imported so linked numerical libraries inherit the limit.
NUMERICAL_THREAD_SETTINGS = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
    "VECLIB_MAXIMUM_THREADS": "1",
}
for _thread_var, _thread_value in NUMERICAL_THREAD_SETTINGS.items():
    os.environ[_thread_var] = _thread_value

import numpy as np
import pandas as pd

# ============================================================
# 0. Use the thread-safe non-interactive Matplotlib backend for server deployment.
# ============================================================
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

import gradio as gr

MIN_STAGE_COUNT = 1
MAX_STAGE_COUNT = 500
EPS = 1e-30

# One canonical set of nonlinear-solver controls is used by both the forward
# simulator and every reverse-design candidate evaluation.
SOLVER_MAX_TOTAL_ITER = 8000
SOLVER_MAX_ISOTOPE_ITER = 8000
SOLVER_UPDATE_TOL = 1e-12
SOLVER_MASS_BALANCE_TOL = 1e-8
SOLVER_THERMODYNAMIC_TOL = 1e-12
SOLVER_CLOSURE_TOL = 1e-8
SOLVER_STALL_WINDOW = 500
SOLVER_STALL_MIN_REDUCTION = 0.01
SOLVER_NEGATIVE_TOL = 1e-12
SOLVER_PIVOT_TOL = 1e-15

# Reproducible design-screen settings. The screen is a deterministic
# bounded-grid heuristic, not a proof of global optimality.
REVISED_SOLVER_VERSION = "2026-08-03-nce-revision-v1"
DESIGN_OBJECTIVE_WEIGHTS = {
    "purity": 0.30,
    "recovery": 0.70,
    "feed_throughput": 0.00,  # F_vol is fixed within one design run.
    "stage_penalty": 0.02,
}
WINDOW_BOUNDARY_TOL = 1e-12

# ============================================================
# 1. Global plotting style
# ============================================================
plt.rcParams.update({
    "figure.dpi": 135,
    "savefig.dpi": 300,
    "font.family": "DejaVu Sans",
    "axes.titlesize": 10.5,
    "axes.labelsize": 9.5,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "legend.fontsize": 8,
    "axes.linewidth": 0.8,
    "grid.linewidth": 0.6,
})

# ============================================================
# 2. Global CSS
# ============================================================
custom_css = """
:root {
    --ink: #172033;
    --muted: #64748b;
    --line: #dbe3ef;
    --panel: #ffffff;
    --panel-soft: #f8fafc;
    --blue: #2563eb;
    --blue-soft: #eff6ff;
    --green: #16a34a;
    --green-soft: #ecfdf5;
    --amber: #d97706;
    --amber-soft: #fff7ed;
    --red: #dc2626;
    --red-soft: #fef2f2;
    --purple: #7c3aed;
    --purple-soft: #f5f3ff;
}

.gradio-container {
    max-width: 1760px !important;
    margin: 0 auto !important;
    padding: 14px 20px 24px 20px !important;
    color: var(--ink) !important;
    font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif !important;
    background: linear-gradient(180deg, #ffffff 0%, #f8fafc 100%) !important;
}

.center-title {
    text-align: center !important;
    margin: 4px auto 18px auto !important;
}

.center-title h1 {
    font-size: 29px !important;
    font-weight: 760 !important;
    letter-spacing: -0.35px !important;
    margin-bottom: 5px !important;
    color: #0f172a !important;
}

.center-title p {
    font-size: 14.5px !important;
    color: var(--muted) !important;
    margin-top: 2px !important;
}

.panel-card {
    background: rgba(255,255,255,0.96) !important;
    border: 1px solid var(--line) !important;
    border-radius: 12px !important;
    padding: 15px 16px !important;
    box-shadow: 0 1px 3px rgba(15,23,42,0.05) !important;
    margin-bottom: 14px !important;
    text-align: center !important;
}

.section-heading {
    text-align: center !important;
    font-size: 16px !important;
    font-weight: 740 !important;
    margin: 0 auto 13px auto !important;
    color: #0f172a !important;
    padding: 10px 8px !important;
    border-radius: 8px !important;
    background: linear-gradient(90deg, #f1f5f9, #f8fafc) !important;
    border: 1px solid #e2e8f0 !important;
}

.field-label {
    text-align: center !important;
    font-size: 13.5px !important;
    font-weight: 650 !important;
    color: #334155 !important;
    margin-top: 10px !important;
    margin-bottom: 4px !important;
    line-height: 1.45 !important;
}

.field-note {
    text-align: center !important;
    font-size: 11.5px !important;
    color: #64748b !important;
    margin-top: -1px !important;
    margin-bottom: 6px !important;
    line-height: 1.55 !important;
}

.left-panel input[type='number'],
.left-panel input[type='text'] {
    text-align: center !important;
    font-size: 15px !important;
    height: 42px !important;
    border-radius: 8px !important;
    border: 1px solid #dbe3ef !important;
    background: #fbfdff !important;
    color: #0f172a !important;
}

.left-panel input[type='number']:focus,
.left-panel input[type='text']:focus {
    border-color: #93c5fd !important;
    box-shadow: 0 0 0 3px rgba(37,99,235,0.12) !important;
}

.left-panel .wrap,
.left-panel label,
.left-panel label span {
    text-align: center !important;
    justify-content: center !important;
}

.big-btn {
    width: 100% !important;
    min-height: 58px !important;
    font-size: 18px !important;
    font-weight: 720 !important;
    margin-top: 18px !important;
    border-radius: 10px !important;
    letter-spacing: 0.15px !important;
    box-shadow: 0 6px 14px rgba(37,99,235,0.18) !important;
}

.output-label {
    text-align: center !important;
}

.schematic-box {
    text-align: center !important;
    background: #ffffff !important;
    padding: 14px 16px 16px 16px !important;
    border-radius: 12px !important;
    box-shadow: 0 1px 3px rgba(15,23,42,0.05) !important;
    border: 1px solid var(--line) !important;
    margin-bottom: 16px !important;
}

.schematic-title {
    margin: 0 0 12px 0 !important;
    color: #0f172a !important;
    font-size: 16px !important;
    font-weight: 740 !important;
}

.status-card {
    text-align: center !important;
}

table {
    margin-left: auto !important;
    margin-right: auto !important;
    text-align: center !important;
}

.gr-button {
    margin-left: auto !important;
    margin-right: auto !important;
}

.plot-container, .gradio-plot {
    border-radius: 10px !important;
}

.file-preview, .file-preview-holder {
    text-align: center !important;
}

.app-footer {
    margin: 18px auto 0 auto !important;
    padding: 14px 18px !important;
    max-width: 1320px !important;
    border-top: 1px solid var(--line) !important;
    color: var(--muted) !important;
    font-size: 12.5px !important;
    line-height: 1.7 !important;
    text-align: center !important;
}

.app-footer b {
    color: #334155 !important;
    font-weight: 700 !important;
}

.app-footer a {
    color: var(--blue) !important;
    text-decoration: none !important;
    font-weight: 650 !important;
}

.app-footer a:hover {
    text-decoration: underline !important;
}

@media (max-width: 1100px) {
    .gradio-container {
        padding-left: 12px !important;
        padding-right: 12px !important;
    }
    .center-title h1 {
        font-size: 24px !important;
    }
}
"""

# ============================================================
# 3. HTML helpers
# ============================================================
def var(symbol, sub=None):
    if sub is None:
        return f"<i>{symbol}</i>"
    return f"<i>{symbol}</i><sub>{sub}</sub>"

def make_field_label(label_html, note_html=None):
    html = f"<div class='field-label'>{label_html}</div>"
    if note_html:
        html += f"<div class='field-note'>{note_html}</div>"
    return html

def get_schematic_html():
    return f"""
    <div class="schematic-box">
        <h3 class="schematic-title">Center-fed counter-current fractional extraction cascade</h3>
        <div style="display:flex; justify-content:center; align-items:stretch; gap:14px; width:100%; margin:0 auto;">
            <div style="flex:1; background:linear-gradient(180deg,#eff6ff,#dbeafe); border:1px solid #bfdbfe; border-radius:10px; padding:15px; min-height:112px;">
                <div style="font-weight:740; color:#1d4ed8; font-size:15.5px;">Scrubbing section</div>
                <div style="margin-top:10px; line-height:1.65; color:#1e293b; font-size:13.5px;">
                    Fresh scrubbing phase: {var("W", "vol")}<br>
                    Loaded organic outlet: x-enriched product
                </div>
            </div>
            <div style="width:220px; background:linear-gradient(180deg,#fff7ed,#ffedd5); border:1px solid #fed7aa; border-radius:10px; padding:15px; min-height:112px;">
                <div style="font-weight:740; color:#c2410c; font-size:15.5px;">Feed stage</div>
                <div style="margin-top:10px; line-height:1.65; color:#1e293b; font-size:13.5px;">
                    Stage {var("M")}<br>
                    Feed stream: {var("F", "vol")}
                </div>
            </div>
            <div style="flex:1; background:linear-gradient(180deg,#ecfdf5,#dcfce7); border:1px solid #bbf7d0; border-radius:10px; padding:15px; min-height:112px;">
                <div style="font-weight:740; color:#15803d; font-size:15.5px;">Extraction section</div>
                <div style="margin-top:10px; line-height:1.65; color:#1e293b; font-size:13.5px;">
                    Fresh organic phase: {var("S", "vol")}<br>
                    Aqueous raffinate outlet: y-enriched product
                </div>
            </div>
        </div>
        <div style="margin-top:11px; color:#64748b; font-size:12.3px;">
            Convention: isotope x is the preferentially extracted isotope, whereas isotope y is the less extractable isotope.
        </div>
    </div>
    """

# ============================================================
# 4. Numerical utilities
# ============================================================
class SolverConvergenceError(RuntimeError):
    """Raised when the canonical cascade solver fails its acceptance tests."""


def thomas_solve(lower, diag, upper, rhs):
    """Solve a tridiagonal system with the Thomas algorithm (TDMA)."""
    lower = np.asarray(lower, dtype=float)
    diag = np.asarray(diag, dtype=float)
    upper = np.asarray(upper, dtype=float)
    rhs = np.asarray(rhs, dtype=float)
    n = diag.size

    if n < 1 or lower.size != max(n - 1, 0) or upper.size != max(n - 1, 0) or rhs.size != n:
        raise ValueError("Invalid tridiagonal-system dimensions.")
    if not all(np.all(np.isfinite(arr)) for arr in (lower, diag, upper, rhs)):
        raise FloatingPointError("The tridiagonal system contains NaN or Inf.")

    matrix_scale = max(
        1.0,
        float(np.max(np.abs(diag))),
        float(np.max(np.abs(lower))) if lower.size else 0.0,
        float(np.max(np.abs(upper))) if upper.size else 0.0,
    )
    pivot_floor = SOLVER_PIVOT_TOL * matrix_scale
    c_prime = np.zeros(max(n - 1, 0), dtype=float)
    d_prime = np.zeros(n, dtype=float)

    pivot = diag[0]
    if abs(pivot) <= pivot_floor:
        raise np.linalg.LinAlgError("Near-zero TDMA pivot at row 1.")
    if n > 1:
        c_prime[0] = upper[0] / pivot
    d_prime[0] = rhs[0] / pivot

    for i in range(1, n):
        pivot = diag[i] - lower[i - 1] * c_prime[i - 1]
        if abs(pivot) <= pivot_floor:
            raise np.linalg.LinAlgError(f"Near-zero TDMA pivot at row {i + 1}.")
        if i < n - 1:
            c_prime[i] = upper[i] / pivot
        d_prime[i] = (rhs[i] - lower[i - 1] * d_prime[i - 1]) / pivot

    x = np.zeros(n, dtype=float)
    x[-1] = d_prime[-1]
    for i in range(n - 2, -1, -1):
        x[i] = d_prime[i] - c_prime[i] * x[i + 1]

    if not np.all(np.isfinite(x)):
        raise FloatingPointError("TDMA returned NaN or Inf.")
    concentration_scale = max(1.0, float(np.max(np.abs(x))))
    if float(np.min(x)) < -SOLVER_NEGATIVE_TOL * concentration_scale:
        raise FloatingPointError("TDMA returned a materially negative concentration.")
    return np.maximum(x, 0.0)

def validate_common_inputs(N=None, M=None, W_vol=None, F_vol=None, S_vol=None,
                           F_conc=None, alpha_feed=None, beta=None,
                           D_Sc=None, D_Ex=None, C_max=None):
    if N is not None:
        N = int(N)
        if N < MIN_STAGE_COUNT or N > MAX_STAGE_COUNT:
            raise ValueError(f"N must be between {MIN_STAGE_COUNT} and {MAX_STAGE_COUNT}.")
    if M is not None:
        M = int(M)
        if N is not None and not (1 <= M <= N):
            raise ValueError("Feed stage M must satisfy 1 <= M <= N.")
    checks = [
        ("W_vol", W_vol, 0.0, False),
        ("F_vol", F_vol, 0.0, True),
        ("S_vol", S_vol, 0.0, False),
        ("F_conc", F_conc, 0.0, False),
        ("alpha_feed", alpha_feed, 0.0, False),
        ("beta", beta, 1.0, False),
        ("D_Sc", D_Sc, 0.0, False),
        ("D_Ex", D_Ex, 0.0, False),
        ("C_max", C_max, 0.0, False),
    ]
    for name, value, bound, allow_equal in checks:
        if value is None:
            continue
        value = float(value)
        if not np.isfinite(value):
            raise ValueError(f"{name} must be finite.")
        if allow_equal:
            valid = value >= bound
        else:
            valid = value > bound
        if not valid:
            op = ">=" if allow_equal else ">"
            raise ValueError(f"{name} must be {op} {bound}.")

def build_tridiagonal_system(W, S, D, feed_index, feed_flux):
    n = len(W)
    lower = -W[:-1]
    diag = W + S * D
    upper = -S[1:] * D[1:]
    rhs = np.zeros(n)
    rhs[feed_index] = feed_flux
    return lower, diag, upper, rhs


def adaptive_under_relaxation(error):
    """The error-dependent under-relaxation rule used in the original code."""
    if error > 1.0:
        return 0.005
    if error > 0.1:
        return 0.02
    if error > 0.01:
        return 0.05
    return 0.15


def convergence_has_stalled(history, tolerance):
    if len(history) < SOLVER_STALL_WINDOW:
        return False
    window = np.asarray(history[-SOLVER_STALL_WINDOW:], dtype=float)
    start = float(window[0])
    best = float(np.min(window))
    if not np.all(np.isfinite(window)):
        return True
    if start <= tolerance or best <= tolerance:
        return False
    fractional_reduction = (start - best) / max(abs(start), EPS)
    return fractional_reduction < SOLVER_STALL_MIN_REDUCTION


def compute_solver_diagnostics(W, S, feed_index, F_vol, z_x, z_y,
                               a, b, c, d, D_x, D_y, beta):
    n = len(W)
    mb_x = np.zeros(n, dtype=float)
    mb_y = np.zeros(n, dtype=float)
    for i in range(n):
        in_x = (
            (W[i - 1] * a[i - 1] if i > 0 else 0.0)
            + (S[i + 1] * b[i + 1] if i < n - 1 else 0.0)
            + (F_vol * z_x if i == feed_index else 0.0)
        )
        in_y = (
            (W[i - 1] * c[i - 1] if i > 0 else 0.0)
            + (S[i + 1] * d[i + 1] if i < n - 1 else 0.0)
            + (F_vol * z_y if i == feed_index else 0.0)
        )
        out_x = W[i] * a[i] + S[i] * b[i]
        out_y = W[i] * c[i] + S[i] * d[i]
        mb_x[i] = abs(in_x - out_x) / (abs(in_x) + EPS)
        mb_y[i] = abs(in_y - out_y) / (abs(in_y) + EPS)

    eq_x = np.abs(b - D_x * a) / (np.abs(b) + np.abs(D_x * a) + EPS)
    eq_y = np.abs(d - D_y * c) / (np.abs(d) + np.abs(D_y * c) + EPS)
    beta_residual = np.zeros(n, dtype=float)
    active = (np.abs(D_x) + np.abs(D_y)) > EPS
    beta_residual[active] = np.abs(D_x[active] / D_y[active] - beta) / (beta + EPS)

    feed_x_flux = F_vol * z_x
    feed_y_flux = F_vol * z_y
    outlet_x_flux = S[0] * b[0] + W[-1] * a[-1]
    outlet_y_flux = S[0] * d[0] + W[-1] * c[-1]
    closure_x = abs(outlet_x_flux - feed_x_flux) / (abs(feed_x_flux) + EPS)
    closure_y = abs(outlet_y_flux - feed_y_flux) / (abs(feed_y_flux) + EPS)

    max_mass = float(max(np.max(mb_x), np.max(mb_y)))
    max_thermo = float(max(np.max(eq_x), np.max(eq_y), np.max(beta_residual)))
    max_closure = float(max(closure_x, closure_y))
    return {
        "mb_x": mb_x,
        "mb_y": mb_y,
        "eq_x": eq_x,
        "eq_y": eq_y,
        "beta_residual": beta_residual,
        "closure_x": float(closure_x),
        "closure_y": float(closure_y),
        "max_mass_residual": max_mass,
        "max_thermodynamic_residual": max_thermo,
        "max_closure_residual": max_closure,
    }


def runtime_metadata_dataframe():
    def package_version(package_name):
        try:
            return importlib_metadata.version(package_name)
        except importlib_metadata.PackageNotFoundError:
            return "not installed"

    rows = [
        ("Revised solver version", REVISED_SOLVER_VERSION),
        ("Python version", sys.version.replace("\n", " ")),
        ("NumPy version", np.__version__),
        ("pandas version", pd.__version__),
        ("Matplotlib version", matplotlib.__version__),
        ("Gradio version", package_version("gradio")),
        ("Operating system", platform.platform()),
        ("Machine architecture", platform.machine()),
        ("Processor", platform.processor() or "not reported by operating system"),
        ("Logical CPU count", os.cpu_count()),
        ("Numerical worker threads", 1),
        ("Gradio solver concurrency limit", 1),
        ("Linear-system algorithm", "Thomas algorithm (TDMA), explicit implementation"),
    ]
    for name, value in NUMERICAL_THREAD_SETTINGS.items():
        rows.append((name, value))
    return pd.DataFrame(rows, columns=["Runtime item", "Recorded value"])


def solver_settings_dataframe():
    return pd.DataFrame({
        "Solver setting": [
            "Revised solver version",
            "Canonical kernel",
            "Linear-system algorithm",
            "Maximum total-concentration iterations",
            "Maximum isotope iterations",
            "Relative-update tolerance",
            "Mass-balance residual tolerance",
            "Thermodynamic residual tolerance",
            "Global outlet-closure tolerance",
            "Stagnation window",
            "Minimum fractional error reduction per stagnation window",
            "Negative-concentration tolerance",
            "Near-zero pivot tolerance",
            "Numerical worker threads",
        ],
        "Value": [
            REVISED_SOLVER_VERSION,
            "solve_cascade_core (shared by forward and reverse modes)",
            "Thomas algorithm (TDMA)",
            SOLVER_MAX_TOTAL_ITER,
            SOLVER_MAX_ISOTOPE_ITER,
            SOLVER_UPDATE_TOL,
            SOLVER_MASS_BALANCE_TOL,
            SOLVER_THERMODYNAMIC_TOL,
            SOLVER_CLOSURE_TOL,
            SOLVER_STALL_WINDOW,
            SOLVER_STALL_MIN_REDUCTION,
            SOLVER_NEGATIVE_TOL,
            SOLVER_PIVOT_TOL,
            1,
        ],
    })

def isotope_specific_distribution_from_total(D_total, beta, alpha_ref):
    """
    Convert a measurable bulk distribution ratio into isotope-specific
    distribution ratios using the local isotope ratio alpha = C_x/C_y.

    D_total = (D_x*C_x + D_y*C_y)/(C_x + C_y), and beta = D_x/D_y.
    Therefore:
        D_x = beta*(1+alpha)/(1+beta*alpha)*D_total
        D_y =       (1+alpha)/(1+beta*alpha)*D_total

    In the operating-window pre-screen, alpha_ref is taken as the feed
    isotope ratio. The full TDMA solver still recalculates stage-specific
    D_x,i and D_y,i from the solved concentration profiles.
    """
    D_total = float(D_total)
    beta = float(beta)
    alpha_ref = float(alpha_ref)
    denom = 1.0 + beta * alpha_ref
    D_x = beta * (1.0 + alpha_ref) / denom * D_total
    D_y = (1.0 + alpha_ref) / denom * D_total
    return D_x, D_y

def compute_window(W, F, S, alpha_ref, beta, D_Sc, D_Ex):
    if any(val is None for val in [W, F, S, alpha_ref, beta, D_Sc, D_Ex]):
        raise ValueError("Please provide all hydrodynamic, isotopic, and thermodynamic parameters.")
    W, F, S, alpha_ref, beta, D_Sc, D_Ex = map(float, [W, F, S, alpha_ref, beta, D_Sc, D_Ex])
    if W <= 0 or F < 0 or S <= 0 or alpha_ref <= 0 or beta <= 1.0 or D_Sc <= 0 or D_Ex <= 0:
        raise ValueError("Use W_vol > 0, F_vol ≥ 0, S_vol > 0, alpha_F > 0, β > 1, and positive distribution ratios.")

    # Feed-referenced analytical screening boundaries. The full nonlinear
    # TDMA solution remains authoritative for stagewise composition and
    # capacity effects.
    # Lower bound: isotope x must be extractively transported in the extraction section.
    # Upper bound: isotope y must not be excessively carried by the organic phase in the scrubbing section.
    D_x_Ex, _ = isotope_specific_distribution_from_total(D_Ex, beta, alpha_ref)
    _, D_y_Sc = isotope_specific_distribution_from_total(D_Sc, beta, alpha_ref)

    S_min = (W + F) / D_x_Ex
    S_max = W / D_y_Sc
    width = S_max - S_min

    E_x_ext = (S * D_x_Ex) / (W + F)
    E_y_scrub = (S * D_y_Sc) / W

    if width <= 0:
        regime = "No feasible operating window"
    elif S <= S_min + WINDOW_BOUNDARY_TOL * max(1.0, abs(S_min)):
        regime = "Total Stripping region"
    elif S >= S_max - WINDOW_BOUNDARY_TOL * max(1.0, abs(S_max)):
        regime = "Total Extraction region"
    else:
        regime = "Effective operating window"
    return S_min, S_max, width, E_x_ext, E_y_scrub, regime

# ============================================================
# 5. Canonical TDMA process-simulation kernel
# ============================================================
def solve_cascade_core(N, M, W_vol, F_vol, S_vol, F_conc, alpha_feed,
                       beta, D_Sc, D_Ex, C_max_val):
    """
    Solve one steady-state cascade condition.

    This is the sole numerical kernel used by both the forward simulator and
    reverse designer. Search resolution may differ between Fast and Thorough
    modes, but no candidate is evaluated with a looser nonlinear solve.
    """
    validate_common_inputs(
        N=N, M=M, W_vol=W_vol, F_vol=F_vol, S_vol=S_vol, F_conc=F_conc,
        alpha_feed=alpha_feed, beta=beta, D_Sc=D_Sc, D_Ex=D_Ex, C_max=C_max_val
    )
    N, M = int(N), int(M)
    W_vol, F_vol, S_vol = map(float, [W_vol, F_vol, S_vol])
    F_conc, alpha_feed, beta = map(float, [F_conc, alpha_feed, beta])
    D_Sc, D_Ex, C_max_val = map(float, [D_Sc, D_Ex, C_max_val])
    if F_vol <= 0.0:
        raise ValueError("F_vol must be > 0 for isotope-separation simulation.")

    feed_index = M - 1
    W = np.empty(N, dtype=float)
    W[:feed_index] = W_vol
    W[feed_index:] = W_vol + F_vol
    S = np.full(N, S_vol, dtype=float)
    D_ideal = np.empty(N, dtype=float)
    D_ideal[:feed_index] = D_Sc
    D_ideal[feed_index:] = D_Ex

    with np.errstate(over="raise", divide="raise", invalid="raise"):
        # Capacity-inactive solution used as the outer Picard initial value.
        lower, diag, upper, rhs = build_tridiagonal_system(
            W, S, D_ideal, feed_index, F_vol * F_conc
        )
        A_total = thomas_solve(lower, diag, upper, rhs)

        saturation_errors = []
        total_converged = False
        for _iteration in range(1, SOLVER_MAX_TOTAL_ITER + 1):
            O_theoretical = D_ideal * A_total
            D_eff = np.where(
                O_theoretical > C_max_val,
                C_max_val / (A_total + EPS),
                D_ideal,
            )
            lower, diag, upper, rhs = build_tridiagonal_system(
                W, S, D_eff, feed_index, F_vol * F_conc
            )
            A_predictor = thomas_solve(lower, diag, upper, rhs)
            update_error = float(np.max(
                np.abs(A_predictor - A_total) / (np.abs(A_total) + EPS)
            ))
            if not np.isfinite(update_error):
                raise FloatingPointError("Non-finite total-concentration update error.")
            saturation_errors.append(update_error)

            relaxation = adaptive_under_relaxation(update_error)
            A_total = relaxation * A_predictor + (1.0 - relaxation) * A_total
            A_total = np.maximum(A_total, 0.0)

            if update_error < SOLVER_UPDATE_TOL:
                total_converged = True
                break
            if convergence_has_stalled(saturation_errors, SOLVER_UPDATE_TOL):
                raise SolverConvergenceError(
                    "Total-concentration Picard iteration stagnated: "
                    f"final relative update = {update_error:.3e}."
                )

        if not total_converged:
            raise SolverConvergenceError(
                "Total-concentration Picard iteration reached "
                f"{SOLVER_MAX_TOTAL_ITER} iterations; final relative update = "
                f"{saturation_errors[-1]:.3e}."
            )

        O_theoretical = D_ideal * A_total
        D_eff = np.where(
            O_theoretical > C_max_val,
            C_max_val / (A_total + EPS),
            D_ideal,
        )
        O_total = D_eff * A_total

        z_x = F_conc * alpha_feed / (1.0 + alpha_feed)
        z_y = F_conc - z_x
        a = A_total * alpha_feed / (1.0 + alpha_feed)

        isotope_errors = []
        isotope_converged = False
        diagnostics = None
        for _iteration in range(1, SOLVER_MAX_ISOTOPE_ITER + 1):
            D_x = (beta * O_total) / (A_total + a * (beta - 1.0) + EPS)
            lower_x, diag_x, upper_x, rhs_x = build_tridiagonal_system(
                W, S, D_x, feed_index, F_vol * z_x
            )
            a_predictor = np.clip(
                thomas_solve(lower_x, diag_x, upper_x, rhs_x),
                0.0,
                A_total,
            )
            update_error = float(np.max(
                np.abs(a_predictor - a) / (np.abs(a) + EPS)
            ))
            if not np.isfinite(update_error):
                raise FloatingPointError("Non-finite isotope-concentration update error.")
            isotope_errors.append(update_error)

            relaxation = adaptive_under_relaxation(update_error)
            a = relaxation * a_predictor + (1.0 - relaxation) * a
            a = np.clip(a, 0.0, A_total)

            D_x = (beta * O_total) / (A_total + a * (beta - 1.0) + EPS)
            D_y = D_x / beta
            b = np.clip(D_x * a, 0.0, O_total)
            c = np.maximum(A_total - a, 0.0)
            d = np.maximum(O_total - b, 0.0)
            diagnostics = compute_solver_diagnostics(
                W, S, feed_index, F_vol, z_x, z_y,
                a, b, c, d, D_x, D_y, beta,
            )

            all_acceptance_tests_pass = (
                update_error < SOLVER_UPDATE_TOL
                and diagnostics["max_mass_residual"] < SOLVER_MASS_BALANCE_TOL
                and diagnostics["max_thermodynamic_residual"] < SOLVER_THERMODYNAMIC_TOL
                and diagnostics["max_closure_residual"] < SOLVER_CLOSURE_TOL
            )
            if all_acceptance_tests_pass:
                isotope_converged = True
                break
            if convergence_has_stalled(isotope_errors, SOLVER_UPDATE_TOL):
                raise SolverConvergenceError(
                    "Isotope Picard iteration stagnated: "
                    f"update = {update_error:.3e}, mass residual = "
                    f"{diagnostics['max_mass_residual']:.3e}, thermodynamic residual = "
                    f"{diagnostics['max_thermodynamic_residual']:.3e}, closure residual = "
                    f"{diagnostics['max_closure_residual']:.3e}."
                )

        if not isotope_converged:
            raise SolverConvergenceError(
                "Isotope Picard iteration reached "
                f"{SOLVER_MAX_ISOTOPE_ITER} iterations; update = "
                f"{isotope_errors[-1]:.3e}, mass residual = "
                f"{diagnostics['max_mass_residual']:.3e}, thermodynamic residual = "
                f"{diagnostics['max_thermodynamic_residual']:.3e}, closure residual = "
                f"{diagnostics['max_closure_residual']:.3e}."
            )

    arrays_to_check = (A_total, O_total, D_eff, D_x, D_y, a, b, c, d)
    if not all(np.all(np.isfinite(arr)) for arr in arrays_to_check):
        raise FloatingPointError("The converged solution contains NaN or Inf.")

    x_abundance_org = b / (b + d + EPS)
    y_abundance_aq = c / (a + c + EPS)
    x_recovery_org = (S_vol * b) / (F_vol * z_x + EPS)
    y_recovery_aq = ((W_vol + F_vol) * c) / (F_vol * z_y + EPS)
    E_x = S * D_x / (W + EPS)
    E_y = S * D_y / (W + EPS)

    return {
        "N": N,
        "M": M,
        "feed_index": feed_index,
        "W_vol": W_vol,
        "F_vol": F_vol,
        "S_vol": S_vol,
        "F_conc": F_conc,
        "alpha_feed": alpha_feed,
        "beta": beta,
        "D_Sc": D_Sc,
        "D_Ex": D_Ex,
        "C_max": C_max_val,
        "W": W,
        "S": S,
        "D_ideal": D_ideal,
        "D_eff": D_eff,
        "A_total": A_total,
        "O_total": O_total,
        "z_x": z_x,
        "z_y": z_y,
        "a": a,
        "b": b,
        "c": c,
        "d": d,
        "D_x": D_x,
        "D_y": D_y,
        "x_abundance_org": x_abundance_org,
        "y_abundance_aq": y_abundance_aq,
        "x_recovery_org": x_recovery_org,
        "y_recovery_aq": y_recovery_aq,
        "E_x": E_x,
        "E_y": E_y,
        "saturation_errors": np.asarray(saturation_errors, dtype=float),
        "isotope_errors": np.asarray(isotope_errors, dtype=float),
        **diagnostics,
    }

# ============================================================
# 6. Reverse designer: coarse grid -> local refinement -> canonical verification
# ============================================================
def make_fast_m_candidates(N):
    fracs = [0.12, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.88]
    vals = {1, N}
    vals.update(max(1, min(N, int(round(N * f)))) for f in fracs)
    return sorted(vals)

def score_design(x_pur, y_pur, x_rec, y_rec, F_vol, N):
    """Rank feasible candidates within a fixed-N, fixed-feed search.

    Purity and recovery are expressed in percentage points. Throughput is
    intentionally not a ranking term because F_vol is fixed by the caller;
    it is retained in the signature for a stable public interface and is
    exported in the candidate audit.
    """
    purity_term = DESIGN_OBJECTIVE_WEIGHTS["purity"] * (x_pur + y_pur)
    recovery_term = DESIGN_OBJECTIVE_WEIGHTS["recovery"] * (x_rec + y_rec)
    stage_term = DESIGN_OBJECTIVE_WEIGHTS["stage_penalty"] * N
    return purity_term + recovery_term - stage_term

def candidate_passes(req_x, req_y, target_x, target_y, x_pur, y_pur):
    pass_x = (x_pur >= target_x) if req_x else True
    pass_y = (y_pur >= target_y) if req_y else True
    return pass_x and pass_y

def run_optimizer(req_x, req_y, target_x, target_y, fixed_N, design_F_vol, search_mode, F_conc, alpha_feed, beta, D_Sc, D_Ex, C_max, progress=gr.Progress()):
    empty_file = gr.update()
    try:
        if not req_x and not req_y:
            return "<div class='panel-card' style='color:#b91c1c;'>Please select at least one purity target.</div>", empty_file

        target_x = float(target_x)
        target_y = float(target_y)
        fixed_N = int(fixed_N)
        design_F_vol = float(design_F_vol)
        F_conc = float(F_conc)
        alpha_feed = float(alpha_feed)
        beta = float(beta)
        D_Sc = float(D_Sc)
        D_Ex = float(D_Ex)
        C_max = float(C_max)
        validate_common_inputs(
            N=fixed_N, F_vol=design_F_vol, F_conc=F_conc, alpha_feed=alpha_feed,
            beta=beta, D_Sc=D_Sc, D_Ex=D_Ex, C_max=C_max
        )
        if fixed_N < 10:
            return "<div class='panel-card' style='color:#b91c1c;'>The fixed total stage number must be at least 10.</div>", empty_file
        if design_F_vol <= 0:
            return "<div class='panel-card' style='color:#b91c1c;'>Preset feed flow rate must be greater than 0.</div>", empty_file

        N = fixed_N
        F_vol = design_F_vol
        mode = str(search_mode or "Fast")
        if mode == "Thorough":
            W_to_F_ratios = np.array([0.40, 0.50, 0.60, 0.75, 0.90, 1.05, 1.20, 1.40, 1.65, 1.90, 2.20, 2.60, 3.10, 3.70, 4.40, 5.20], dtype=float)
            s_fracs = np.array([0.05, 0.10, 0.16, 0.23, 0.31, 0.40, 0.50, 0.60, 0.69, 0.77, 0.84, 0.90, 0.95], dtype=float)
            refine_limit = 80
            m_offsets = [-6, -4, -2, 0, 2, 4, 6]
            polish_offsets = range(-8, 9)
            polish_frac_offsets = np.array([-0.10, -0.07, -0.04, -0.02, 0.0, 0.02, 0.04, 0.07, 0.10])
        else:
            W_to_F_ratios = np.array([0.45, 0.60, 0.75, 0.90, 1.10, 1.35, 1.65, 2.00, 2.50, 3.20, 4.00, 5.00], dtype=float)
            s_fracs = np.array([0.08, 0.16, 0.26, 0.38, 0.50, 0.62, 0.74, 0.84, 0.92], dtype=float)
            refine_limit = 45
            m_offsets = [-4, -2, 0, 2, 4]
            polish_offsets = range(-6, 7)
            polish_frac_offsets = np.array([-0.08, -0.04, -0.02, 0.0, 0.02, 0.04, 0.08])

        macro_points = []
        for wf in W_to_F_ratios:
            W_vol = F_vol * wf
            # Strict isotope-specific operating-window pre-screen.
            # D_Ex and D_Sc are measurable bulk distribution ratios; they are
            # converted to D_x,Ex and D_y,Sc using the feed isotope ratio.
            D_x_Ex_ref, _ = isotope_specific_distribution_from_total(D_Ex, beta, alpha_feed)
            _, D_y_Sc_ref = isotope_specific_distribution_from_total(D_Sc, beta, alpha_feed)
            F_crit = W_vol * (D_x_Ex_ref / D_y_Sc_ref - 1.0)
            if F_crit <= 0 or F_vol >= F_crit:
                continue
            S_min = (W_vol + F_vol) / D_x_Ex_ref
            S_max = W_vol / D_y_Sc_ref
            width = S_max - S_min
            if width <= 0:
                continue
            for frac in s_fracs:
                macro_points.append((W_vol, S_min + frac * width, S_min, S_max, width, frac))

        if not macro_points:
            return """
            <div class="panel-card" style="background:#fef2f2; border-color:#f87171;">
                <h3 style="color:#b91c1c; margin:0 0 10px 0;">No feasible operating window found</h3>
                <p style="font-size:13.5px; color:#1e293b;">At the fixed feed flow rate, the hydrodynamic operating window closes for all scanned scrubbing-flow candidates.</p>
            </div>
            """, empty_file

        solve_cache = {}
        solve_failures = {}

        def eval_candidate(M, W_vol, S_vol):
            key = (int(M), round(float(W_vol), 10), round(float(S_vol), 10))
            if key not in solve_cache:
                try:
                    solve_cache[key] = solve_cascade_core(
                        N, M, W_vol, F_vol, S_vol, F_conc,
                        alpha_feed, beta, D_Sc, D_Ex, C_max,
                    )
                except (ValueError, FloatingPointError, np.linalg.LinAlgError, SolverConvergenceError) as exc:
                    solve_cache[key] = None
                    solve_failures[key] = str(exc)
            return solve_cache[key]

        coarse_keep = []
        checked_coarse = 0
        mids = make_fast_m_candidates(N)
        total_coarse = max(len(mids) * len(macro_points), 1)
        for M in mids:
            for W_vol, S_vol, S_min, S_max, width, frac in macro_points:
                checked_coarse += 1
                if checked_coarse % 40 == 0:
                    progress(min(0.52 * checked_coarse / total_coarse, 0.52), desc="Coarse-grid search with canonical solver...")
                result = eval_candidate(M, W_vol, S_vol)
                if result is None:
                    continue
                x_pur = result["x_abundance_org"][0] * 100.0
                y_pur = result["y_abundance_aq"][-1] * 100.0
                x_rec = min(result["x_recovery_org"][0] * 100.0, 100.0)
                y_rec = min(result["y_recovery_aq"][-1] * 100.0, 100.0)
                miss_x = max((target_x - x_pur) if req_x else 0.0, 0.0)
                miss_y = max((target_y - y_pur) if req_y else 0.0, 0.0)
                near_miss_penalty = 6.0 * (miss_x + miss_y)
                coarse_score = score_design(x_pur, y_pur, x_rec, y_rec, F_vol, N) - near_miss_penalty
                if coarse_score > -120:
                    coarse_keep.append((coarse_score, M, W_vol, S_vol, S_min, S_max, width, frac))

        if not coarse_keep:
            return """
            <div class="panel-card" style="background:#fef2f2; border-color:#f87171;">
                <h3 style="color:#b91c1c; margin:0 0 10px 0;">No promising configuration found</h3>
                <p style="font-size:13.5px; color:#1e293b;">The fast screen did not find any candidate close to the selected purity targets.</p>
            </div>
            """, empty_file

        coarse_keep.sort(key=lambda x: x[0], reverse=True)
        refine_seed_count = min(refine_limit, len(coarse_keep))
        refine_seeds = coarse_keep[:refine_seed_count]

        best_config = None
        best_score = -np.inf
        feasible_count = 0
        checked_fine = 0
        fine_jobs = refine_seed_count * 5
        seen = set()
        for _, M, W_vol, S_vol, S_min, S_max, width, frac in refine_seeds:
            local_Ms = sorted({max(1, min(N, M + d)) for d in m_offsets})
            for M2 in local_Ms:
                key = (M2, round(W_vol, 8), round(S_vol, 8))
                if key in seen:
                    continue
                seen.add(key)
                checked_fine += 1
                if checked_fine % 20 == 0:
                    progress(0.55 + min(0.30 * checked_fine / fine_jobs, 0.30), desc="Refining top candidates...")
                result = eval_candidate(M2, W_vol, S_vol)
                if result is None:
                    continue
                x_pur = result["x_abundance_org"][0] * 100.0
                y_pur = result["y_abundance_aq"][-1] * 100.0
                x_rec = min(result["x_recovery_org"][0] * 100.0, 100.0)
                y_rec = min(result["y_recovery_aq"][-1] * 100.0, 100.0)
                if not candidate_passes(req_x, req_y, target_x, target_y, x_pur, y_pur):
                    continue
                feasible_count += 1
                fine_score = score_design(x_pur, y_pur, x_rec, y_rec, F_vol, N)
                if fine_score > best_score:
                    best_score = fine_score
                    best_config = {
                        "N": N, "M": M2, "W": W_vol, "F": F_vol, "S": S_vol,
                        "S_min": S_min, "S_max": S_max, "width": width,
                        "x_pur": x_pur, "y_pur": y_pur, "x_rec": x_rec, "y_rec": y_rec,
                        "score": fine_score,
                    }

        if best_config is not None:
            N = best_config["N"]
            F_vol = best_config["F"]
            W_vol = best_config["W"]
            S_min = best_config["S_min"]
            S_max = best_config["S_max"]
            width = best_config["width"]
            base_frac = (best_config["S"] - S_min) / max(width, 1e-30)
            local_fracs = np.clip(base_frac + polish_frac_offsets, 0.03, 0.97)
            local_Ms = sorted({max(1, min(N, best_config["M"] + d)) for d in polish_offsets})
            polish_jobs = len(local_fracs) * len(local_Ms)
            polish_done = 0
            for frac in local_fracs:
                S_vol = S_min + frac * width
                for M in local_Ms:
                    polish_done += 1
                    if polish_done % 20 == 0:
                        progress(0.85 + min(0.14 * polish_done / polish_jobs, 0.14), desc="Local polishing...")
                    result = eval_candidate(M, W_vol, S_vol)
                    if result is None:
                        continue
                    x_pur = result["x_abundance_org"][0] * 100.0
                    y_pur = result["y_abundance_aq"][-1] * 100.0
                    x_rec = min(result["x_recovery_org"][0] * 100.0, 100.0)
                    y_rec = min(result["y_recovery_aq"][-1] * 100.0, 100.0)
                    if not candidate_passes(req_x, req_y, target_x, target_y, x_pur, y_pur):
                        continue
                    feasible_count += 1
                    fine_score = score_design(x_pur, y_pur, x_rec, y_rec, F_vol, N)
                    if fine_score > best_score:
                        best_score = fine_score
                        best_config.update({
                            "M": M, "S": S_vol, "x_pur": x_pur, "y_pur": y_pur,
                            "x_rec": x_rec, "y_rec": y_rec, "score": fine_score,
                        })

        progress(1.0, desc="Done")

        if best_config is None:
            return f"""
            <div class="panel-card" style="background:#fef2f2; border-color:#f87171;">
                <h3 style="color:#b91c1c; margin:0 0 10px 0;">No feasible configuration found</h3>
                <p style="font-size:13.5px; color:#1e293b;">The fixed-N, fixed-feed search screened <b>{checked_coarse}</b> coarse candidates and refined <b>{checked_fine}</b> top candidates, but none reached the selected purity constraints. Try relaxing the targets, increasing the fixed stage number, or expanding the flow grid.</p>
            </div>
            """, empty_file

        final_result = eval_candidate(
            best_config["M"], best_config["W"], best_config["S"]
        )
        if final_result is None:
            raise SolverConvergenceError(
                "The selected design failed canonical forward-solver verification."
            )

        s_pos = np.clip((best_config["S"] - best_config["S_min"]) / max(best_config["S_max"] - best_config["S_min"], 1e-30) * 100, 0, 100)
        window_bar = f"""
            <div style="margin:16px auto 14px auto; max-width:900px;">
                <div style="display:flex; justify-content:space-between; color:#64748b; font-size:12px; margin-bottom:5px;">
                    <span>S_min = {best_config['S_min']:.4f}</span>
                    <span>S_vol = {best_config['S']:.4f}</span>
                    <span>S_max = {best_config['S_max']:.4f}</span>
                </div>
                <div style="height:18px; position:relative; border-radius:9px; background:linear-gradient(90deg,#dcfce7,#bbf7d0); border:1px solid #86efac;">
                    <div style="position:absolute; left:{s_pos:.2f}%; top:-6px; width:4px; height:30px; background:#0f172a; border-radius:2px; transform:translateX(-50%);"></div>
                </div>
                <div style="font-size:12px; color:#64748b; margin-top:6px;">Recommended organic flow position within the effective operating window: <b>{s_pos:.1f}%</b> from lower to upper bound.</div>
            </div>
        """

        input_df = pd.DataFrame({
            "Parameter": [
                "Require target x abundance",
                "Target x abundance (%)",
                "Require target y abundance",
                "Target y abundance (%)",
                "Fixed total stages, N",
                "Preset feed flow rate, F_vol",
                "Total feed concentration, C_F",
                "Feed isotopic ratio, alpha_F",
                "Separation factor, beta",
                "Distribution ratio in scrubbing section, D_Sc",
                "Distribution ratio in extraction section, D_Ex",
                "Capacity limit, C_max",
                "Search mode",
            ],
            "Value": [
                bool(req_x),
                target_x,
                bool(req_y),
                target_y,
                fixed_N,
                design_F_vol,
                F_conc,
                alpha_feed,
                beta,
                D_Sc,
                D_Ex,
                C_max,
                mode,
            ],
        })
        design_df = pd.DataFrame({
            "Parameter": [
                "Total stages, N",
                "Feed stage, M",
                "Scrubbing phase flow rate, W_vol",
                "Feed flow rate, F_vol",
                "Organic phase flow rate, S_vol",
                "S_min",
                "S_max",
                "Operating-window position from lower bound (%)",
                "Objective score",
            ],
            "Value": [
                best_config["N"],
                best_config["M"],
                best_config["W"],
                best_config["F"],
                best_config["S"],
                best_config["S_min"],
                best_config["S_max"],
                s_pos,
                best_config["score"],
            ],
        })
        performance_df = pd.DataFrame({
            "Metric": [
                "Predicted x abundance at organic outlet (%)",
                "Expected x recovery (%)",
                "Predicted y abundance at aqueous outlet (%)",
                "Expected y recovery (%)",
                "Coarse candidates screened",
                "Top candidates refined",
                "Feasible refined candidates",
                "Unique candidate solves rejected numerically",
                "Total-concentration iterations",
                "Isotope iterations",
                "Final total-concentration relative update",
                "Final isotope relative update",
                "Maximum stagewise mass-balance residual",
                "Maximum thermodynamic residual",
                "Maximum global outlet-closure residual",
            ],
            "Value": [
                best_config["x_pur"],
                best_config["x_rec"],
                best_config["y_pur"],
                best_config["y_rec"],
                checked_coarse,
                checked_fine,
                feasible_count,
                len(solve_failures),
                len(final_result["saturation_errors"]),
                len(final_result["isotope_errors"]),
                final_result["saturation_errors"][-1],
                final_result["isotope_errors"][-1],
                final_result["max_mass_residual"],
                final_result["max_thermodynamic_residual"],
                final_result["max_closure_residual"],
            ],
        })
        solver_settings_df = solver_settings_dataframe()
        stagewise_df = pd.DataFrame({
            "Stage": np.arange(1, best_config["N"] + 1),
            "Aqueous x, a_i": final_result["a"],
            "Organic x, b_i": final_result["b"],
            "Aqueous y, c_i": final_result["c"],
            "Organic y, d_i": final_result["d"],
            "Total aqueous, A_i": final_result["A_total"],
            "Total organic, O_i": final_result["O_total"],
            "Effective D_eff,i": final_result["D_eff"],
            "D_x,i": final_result["D_x"],
            "D_y,i": final_result["D_y"],
            "Mass-balance residual, isotope x": final_result["mb_x"],
            "Mass-balance residual, isotope y": final_result["mb_y"],
            "Equilibrium residual, isotope x": final_result["eq_x"],
            "Equilibrium residual, isotope y": final_result["eq_y"],
            "Separation-factor residual": final_result["beta_residual"],
        })
        reverse_excel_path = os.path.join(tempfile.gettempdir(), f"reverse_design_N{best_config['N']}_M{best_config['M']}.xlsx")
        units_df = pd.DataFrame({
            "Quantity group": ["Volumetric flow rates", "Concentrations", "Dimensionless quantities"],
            "Requirement": [
                "W_vol, F_vol, S_vol, S_min, and S_max must use one common unit.",
                "C_F, C_max, and all calculated concentrations must use one common unit.",
                "alpha_F, beta, D_Sc, D_Ex, abundances, recoveries, and transport factors are dimensionless."
            ]
        })
        with pd.ExcelWriter(reverse_excel_path, engine="openpyxl") as writer:
            units_df.to_excel(writer, sheet_name="Unit convention", index=False)
            input_df.to_excel(writer, sheet_name="Input constraints", index=False)
            design_df.to_excel(writer, sheet_name="Optimized design", index=False)
            performance_df.to_excel(writer, sheet_name="Performance", index=False)
            solver_settings_df.to_excel(writer, sheet_name="Solver settings", index=False)
            stagewise_df.to_excel(writer, sheet_name="Verified stage profiles", index=False)
            runtime_metadata_dataframe().to_excel(writer, sheet_name="Runtime metadata", index=False)

        summary_html = f"""
        <div class="panel-card" style="background:#f0fdf4; border-color:#86efac; border-top: 5px solid #16a34a;">
            <h3 style="color:#15803d; font-size:18px; margin:0 0 15px 0;">Reverse Design Successful</h3>
            <p style="font-size:12.8px; color:#334155; margin-top:-6px;">Fixed-N, fixed-feed <b>{mode}</b> heuristic search: screened <b>{checked_coarse}</b> coarse-grid candidates, refined <b>{checked_fine}</b> top candidates, feasible refined candidates: <b>{feasible_count}</b>. Every reported candidate was evaluated and accepted by the same canonical forward TDMA kernel and solver tolerances used in the forward simulator.</p>
            <p style="font-size:12.2px; color:#475569;">Verified residual maxima: mass balance = <b>{final_result['max_mass_residual']:.2e}</b>, thermodynamic consistency = <b>{final_result['max_thermodynamic_residual']:.2e}</b>, global outlet closure = <b>{final_result['max_closure_residual']:.2e}</b>.</p>
            <table style="width:100%; border-collapse: collapse; font-size:13.5px; text-align:center; margin-bottom:15px;">
                <tr style="background:#dcfce7; color:#166534; font-weight:bold;">
                    <td style="padding:10px; border:1px solid #bbf7d0;">Total Stages (N)</td>
                    <td style="padding:10px; border:1px solid #bbf7d0;">Feed Stage (M)</td>
                </tr>
                <tr>
                    <td style="padding:10px; border:1px solid #bbf7d0; font-size:22px; font-weight:700; color:#1e293b;">{best_config['N']}</td>
                    <td style="padding:10px; border:1px solid #bbf7d0; font-size:22px; font-weight:700; color:#1e293b;">{best_config['M']}</td>
                </tr>
            </table>
            <table style="width:100%; border-collapse: collapse; font-size:13.5px; text-align:center;">
                <tr style="background:#e0e7ff; color:#1e40af; font-weight:bold;">
                    <td style="padding:10px; border:1px solid #bfdbfe;">Scrubbing, {var("W", "vol")}</td>
                    <td style="padding:10px; border:1px solid #bfdbfe;">Feed, {var("F", "vol")}</td>
                    <td style="padding:10px; border:1px solid #bfdbfe;">Organic, {var("S", "vol")}</td>
                </tr>
                <tr>
                    <td style="padding:10px; border:1px solid #bfdbfe; font-size:20px; font-weight:700; color:#1e293b;">{best_config['W']:.4f}</td>
                    <td style="padding:10px; border:1px solid #bfdbfe; font-size:20px; font-weight:700; color:#1e293b;">{best_config['F']:.4f}</td>
                    <td style="padding:10px; border:1px solid #bfdbfe; font-size:20px; font-weight:700; color:#1e293b;">{best_config['S']:.4f}</td>
                </tr>
            </table>
            <div style="font-size:12.8px; color:#334155; margin:10px auto 14px auto;">
                Operating window: S_min = <b>{best_config['S_min']:.4f}</b>, S_max = <b>{best_config['S_max']:.4f}</b>; objective score = <b>{best_config['score']:.3f}</b>.
            </div>
            {window_bar}
            <div style="display:flex; gap:10px; justify-content:center; margin-top:15px;">
                <div style="flex:1; background:#ffffff; border:1px solid #fecaca; border-radius:8px; padding:12px;">
                    <b style="color:#b91c1c;">Target x (Organic Outlet)</b><br>
                    Predicted Abundance: <b>{best_config['x_pur']:.2f}%</b><br>
                    Expected Recovery: <b>{best_config['x_rec']:.2f}%</b>
                </div>
                <div style="flex:1; background:#ffffff; border:1px solid #bfdbfe; border-radius:8px; padding:12px;">
                    <b style="color:#1d4ed8;">Target y (Aqueous Outlet)</b><br>
                    Predicted Abundance: <b>{best_config['y_pur']:.2f}%</b><br>
                    Expected Recovery: <b>{best_config['y_rec']:.2f}%</b>
                </div>
            </div>
        </div>
        """
        return summary_html, reverse_excel_path
    except Exception as e:
        return f"<div class='panel-card' style='color:#b91c1c;'>Optimization Error: {str(e)}</div>", empty_file

# ============================================================
# 7. Operability-window display and map
# ============================================================
def make_operability_map(W, F, S, alpha_ref, beta, D_Sc, D_Ex):
    fig, ax = plt.subplots(figsize=(8.2, 3.75))
    try:
        if any(val is None for val in [W, F, S, beta, D_Sc, D_Ex]):
            raise ValueError("Incomplete inputs")

        W, F, S, alpha_ref, beta, D_Sc, D_Ex = map(float, [W, F, S, alpha_ref, beta, D_Sc, D_Ex])
        S_min, S_max, width, _, _, _ = compute_window(W, F, S, alpha_ref, beta, D_Sc, D_Ex)

        D_x_Ex_ref, _ = isotope_specific_distribution_from_total(D_Ex, beta, alpha_ref)
        _, D_y_Sc_ref = isotope_specific_distribution_from_total(D_Sc, beta, alpha_ref)

        # Strict critical feed flow mapping: window closes when S_min >= S_max.
        F_crit = W * (D_x_Ex_ref / D_y_Sc_ref - 1.0)

        if F_crit > 0: F_upper = max(2.5 * F, 1.15 * F_crit, 0.1)
        else: F_upper = max(2.5 * F, W, 0.1)

        S_upper = max(1.6 * S, 1.35 * S_max, 0.1)
        F_grid = np.linspace(0, F_upper, 260)
        S_grid = np.linspace(0, S_upper, 260)
        F_mesh, S_mesh = np.meshgrid(F_grid, S_grid)
        
        # Strict isotope-specific boundary logic.
        S_min_grid = (W + F_mesh) / D_x_Ex_ref
        S_max_grid = W / D_y_Sc_ref

        region = np.where(F_mesh >= F_crit, 3, np.where(S_mesh <= S_min_grid, 0, np.where(S_mesh >= S_max_grid, 2, 1)))

        cmap = ListedColormap(["#fee2e2", "#dcfce7", "#ede9fe", "#e2e8f0"])
        norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], cmap.N)
        ax.contourf(F_mesh, S_mesh, region, levels=[-0.5, 0.5, 1.5, 2.5, 3.5], cmap=cmap, norm=norm, alpha=0.92)

        if F_crit > 0:
            F_line_grid = np.linspace(0, F_crit, 100)
            S_min_line = (W + F_line_grid) / D_x_Ex_ref
            ax.plot(F_line_grid, S_min_line, color="#b91c1c", linewidth=2.2, zorder=4)
            ax.plot([0, F_crit], [S_max, S_max], color="#6d28d9", linewidth=2.2, zorder=4)

        if 0 < F_crit < F_upper:
            ax.axvline(F_crit, color="#475569", linestyle="--", linewidth=1.5, zorder=4)

        ax.scatter([F], [S], color="#0f172a", edgecolor="white", linewidth=0.8, s=58, zorder=5, label="Current point")
        ax.annotate("Current point", xy=(F, S), xytext=(8, 8), textcoords="offset points", fontsize=8.5, ha="left", color="#0f172a")

        ax.set_xlim(0, F_upper)
        ax.set_ylim(0, S_upper)
        ax.set_xlabel(r"$F_{\mathrm{vol}}$ (consistent flow units)")
        ax.set_ylabel(r"$S_{\mathrm{vol}}$ (consistent flow units)")
        ax.set_title(r"$F_{\mathrm{vol}}$–$S_{\mathrm{vol}}$ operability map", pad=8)

        legend_elements = [
            Line2D([0], [0], color="#6d28d9", lw=2.2, label=r"$S_{\max}$"),
            Line2D([0], [0], color="#b91c1c", lw=2.2, label=r"$S_{\min}$"),
            Patch(facecolor="#fee2e2", edgecolor="none", label="Total stripping"),
            Patch(facecolor="#dcfce7", edgecolor="none", label="Effective operating window"),
            Patch(facecolor="#ede9fe", edgecolor="none", label="Total extraction"),
            Patch(facecolor="#e2e8f0", edgecolor="none", label="Infeasible domain"),
        ]
        
        if 0 < F_crit < F_upper:
             legend_elements.append(Line2D([0], [0], color="#475569", linestyle="--", lw=1.5, label=r"Critical feed ($F_{\max}$)"))

        ax.legend(handles=legend_elements, loc="upper right", fontsize=7.6, frameon=True, framealpha=0.92)
        ax.grid(True, alpha=0.22)
        for spine in ax.spines.values(): spine.set_color("#94a3b8")
        fig.tight_layout()

    except Exception as e:
        ax.text(0.5, 0.5, f"Waiting for valid inputs...\n{str(e)}", ha="center", va="center", fontsize=10.5, color="#64748b")
        ax.set_axis_off()
    return fig

def update_window_outputs(W, F, S, alpha_ref, beta, D_Sc, D_Ex):
    try:
        if any(x is None for x in [W, F, S, alpha_ref, beta, D_Sc, D_Ex]):
            raise ValueError("Please provide all numerical parameters.")

        S_min, S_max, width, E_x_ext, E_y_scrub, regime = compute_window(W, F, S, alpha_ref, beta, D_Sc, D_Ex)
        W, F, S, alpha_ref, beta, D_Sc, D_Ex = map(float, [W, F, S, alpha_ref, beta, D_Sc, D_Ex])
        D_x_Ex_ref, _ = isotope_specific_distribution_from_total(D_Ex, beta, alpha_ref)
        _, D_y_Sc_ref = isotope_specific_distribution_from_total(D_Sc, beta, alpha_ref)

        if width <= 0:
            status_color, status_bg = "#b91c1c", "#fef2f2"
            status_text = "No feasible window is available. Under the current distribution ratios and flow rates, the lower bound is not smaller than the upper bound."
            bar_html, lower_margin, upper_margin = "", np.nan, np.nan
        else:
            if S <= S_min + WINDOW_BOUNDARY_TOL * max(1.0, abs(S_min)):
                status_color, status_bg = "#b91c1c", "#fef2f2"
                status_text = "Infeasible: the organic-phase flow rate is below the lower bound, so x cannot be sufficiently transported into the organic phase in the extraction section."
            elif S >= S_max - WINDOW_BOUNDARY_TOL * max(1.0, abs(S_max)):
                status_color, status_bg = "#6d28d9", "#f5f3ff"
                status_text = "Infeasible: the organic-phase flow rate exceeds the upper bound, so y is excessively extracted in the scrubbing section."
            else:
                status_color, status_bg = "#15803d", "#ecfdf5"
                status_text = "Feasible: the current organic-phase flow rate lies inside the effective operating window."

            lower_margin = (S - S_min) / S_min * 100 if S_min > 0 else np.nan
            upper_margin = (S_max - S) / S_max * 100 if S_max > 0 else np.nan

            display_min = min(S_min - 0.8 * width, S)
            display_max = max(S_max + 0.8 * width, S)
            display_range = max(display_max - display_min, 1e-12)

            left_pct = np.clip(((S_min - display_min) / display_range) * 100, 0, 100)
            right_pct = np.clip(((S_max - display_min) / display_range) * 100, 0, 100)
            s_pct = np.clip(((S - display_min) / display_range) * 100, 0, 100)

            bar_html = f"""
            <div style="margin:40px auto 72px auto; position:relative; height:50px; background:#e2e8f0; border-radius:9px; overflow:visible; width:96%; border:1px solid #dbe3ef;">
                <div style="position:absolute; left:0; top:0; width:{left_pct:.2f}%; height:100%; background:#fecaca; border-radius:9px 0 0 9px; display:flex; align-items:center; justify-content:center;">
                    <span style="font-size:11.5px; color:#991b1b; font-weight:740;">Total stripping</span>
                </div>
                <div style="position:absolute; left:{left_pct:.2f}%; top:0; width:{max(right_pct - left_pct, 0):.2f}%; height:100%; background:#bbf7d0; border-left:2px dashed #16a34a; border-right:2px dashed #16a34a; display:flex; align-items:center; justify-content:center;">
                    <span style="font-size:11.5px; color:#166534; font-weight:740;">Effective operating</span>
                </div>
                <div style="position:absolute; left:{right_pct:.2f}%; top:0; width:{max(100 - right_pct, 0):.2f}%; height:100%; background:#ddd6fe; border-radius:0 9px 9px 0; display:flex; align-items:center; justify-content:center;">
                    <span style="font-size:11.5px; color:#5b21b6; font-weight:740;">Total extraction</span>
                </div>
                <div style="position:absolute; left:{s_pct:.2f}%; top:-16px; width:4px; height:82px; background:#0f172a; transform:translateX(-50%); box-shadow:0 0 5px rgba(15,23,42,0.35);"></div>
                <div style="position:absolute; left:{s_pct:.2f}%; top:-42px; transform:translateX(-50%); background:#ffffff; border:2px solid #0f172a; padding:3px 10px; border-radius:14px; font-weight:740; font-size:12.5px; color:#0f172a; white-space:nowrap;">Current {var("S", "vol")} = {S:.4f}</div>
                <div style="position:absolute; left:{left_pct:.2f}%; top:60px; transform:translateX(-50%); font-size:12.5px; color:#334155; font-weight:740; white-space:nowrap;">{var("S", "min")} = {S_min:.4f}</div>
                <div style="position:absolute; left:{right_pct:.2f}%; top:60px; transform:translateX(-50%); font-size:12.5px; color:#334155; font-weight:740; white-space:nowrap;">{var("S", "max")} = {S_max:.4f}</div>
            </div>
            """

        margin_html = ""
        if width > 0:
            margin_html = f"""
            <div style="display:flex; justify-content:center; gap:12px; flex-wrap:wrap; margin-top:8px;">
                <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:9px 15px; color:#334155; min-width:138px;">Lower-bound margin<br><b>{lower_margin:.2f}%</b></div>
                <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:9px 15px; color:#334155; min-width:138px;">Upper-bound margin<br><b>{upper_margin:.2f}%</b></div>
            </div>
            """

        html_content = f"""
        <div class="panel-card status-card">
            <h3 style="margin:0 0 8px 0; color:#0f172a; font-size:16px; font-weight:760;">Operating-window analyzer</h3>
            <div style="font-size:12.5px; color:#64748b; margin-bottom:10px; line-height:1.65;">
                Strict isotope-specific feasibility criterion: {var("S", "min")} &lt; {var("S", "vol")} &lt; {var("S", "max")},
                where
                {var("S", "min")} = ({var("W", "vol")} + {var("F", "vol")}) / <i>D</i><sub>x,Ex</sub>
                and
                {var("S", "max")} = {var("W", "vol")} / <i>D</i><sub>y,Sc</sub>.
                The bulk ratios are converted using {var("α", "F")}:
                <i>D</i><sub>x,Ex</sub> = {var("β")}(1+{var("α", "F")})<i>D</i><sub>Ex</sub>/(1+{var("β")}{var("α", "F")});
                <i>D</i><sub>y,Sc</sub> = (1+{var("α", "F")})<i>D</i><sub>Sc</sub>/(1+{var("β")}{var("α", "F")}).
            </div>
            <div style="display:flex; justify-content:center; gap:12px; flex-wrap:wrap; margin-bottom:11px;">
                <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:9px 15px; min-width:105px;">{var("S", "min")}<br><b>{S_min:.4f}</b></div>
                <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:9px 15px; min-width:105px;">{var("S", "max")}<br><b>{S_max:.4f}</b></div>
                <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:9px 15px; min-width:118px;">Window width<br><b>{width:.4f}</b></div>
                <div style="background:{status_bg}; border:1px solid {status_color}; border-radius:8px; padding:9px 15px; min-width:190px;">Predicted regime<br><b style="color:{status_color};">{regime}</b></div>
            </div>
            <div style="background:{status_bg}; color:{status_color}; border:1px solid {status_color}; border-radius:8px; padding:8px 12px; font-weight:720; margin:10px auto; max-width:1000px; font-size:12.8px;">{status_text}</div>
            {bar_html}
            <div style="display:flex; justify-content:center; gap:16px; flex-wrap:wrap; margin-top:10px;">
                <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:11px 16px; min-width:285px;">Extraction-section transport factor for isotope x<br>{var("E", "x,ext")} &gt; 1 required<br><b style="font-size:19px; color:{'#15803d' if E_x_ext > 1 else '#b91c1c'};">{E_x_ext:.4f}</b></div>
                <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:11px 16px; min-width:285px;">Scrubbing-section transport factor for isotope y<br>{var("E", "y,scrub")} &lt; 1 required<br><b style="font-size:19px; color:{'#15803d' if E_y_scrub < 1 else '#b91c1c'};">{E_y_scrub:.4f}</b></div>
            </div>
            {margin_html}
        </div>
        """
        fig_map = make_operability_map(W, F, S, alpha_ref, beta, D_Sc, D_Ex)
        return html_content, fig_map
    except Exception as e:
        error_html = f"""
        <div class="panel-card status-card">
            <h3 style="margin-top:0; color:#991b1b;">Operating-window analyzer</h3>
            <div style="background:#fef2f2; color:#991b1b; border:1px solid #ef4444;
                        border-radius:8px; padding:12px; font-weight:720;">
                Invalid input: {str(e)}
            </div>
        </div>
        """
        fig = make_operability_map(1.0, 0.1, 0.8, 1.0, 1.02, 0.5, 1.6)
        return error_html, fig

# ============================================================
# 8. Main TDMA Solver 
# ============================================================
def solve_fractional_extraction(N, M, W_vol, F_vol, S_vol, F_conc, alpha_feed, beta, D_Sc, D_Ex, C_max):
    try:
        result = solve_cascade_core(
            N, M, W_vol, F_vol, S_vol, F_conc,
            alpha_feed, beta, D_Sc, D_Ex, C_max,
        )
        N = result["N"]
        M = result["M"]
        W_vol = result["W_vol"]
        F_vol = result["F_vol"]
        S_vol = result["S_vol"]
        F_conc = result["F_conc"]
        alpha_feed = result["alpha_feed"]
        beta = result["beta"]
        D_Sc = result["D_Sc"]
        D_Ex = result["D_Ex"]
        C_max_val = result["C_max"]
        stages = np.arange(1, N + 1)
        W = result["W"]
        S = result["S"]
        D_eff = result["D_eff"]
        A_total = result["A_total"]
        O_total = result["O_total"]
        z_x = result["z_x"]
        z_y = result["z_y"]
        a = result["a"]
        b = result["b"]
        c = result["c"]
        d = result["d"]
        D_x = result["D_x"]
        D_y = result["D_y"]
        x_abundance_org = result["x_abundance_org"]
        y_abundance_aq = result["y_abundance_aq"]
        x_recovery_org = result["x_recovery_org"]
        y_recovery_aq = result["y_recovery_aq"]
        E_x = result["E_x"]
        E_y = result["E_y"]
        sat_errors = np.maximum(result["saturation_errors"], 1e-16)
        errors_history = np.maximum(result["isotope_errors"], 1e-16)
        mb_x = np.maximum(result["mb_x"], 1e-16)
        mb_y = np.maximum(result["mb_y"], 1e-16)
        eq_x = np.maximum(result["eq_x"], 1e-16)
        eq_y = np.maximum(result["eq_y"], 1e-16)
        beta_residual = np.maximum(result["beta_residual"], 1e-16)
        closure_x = result["closure_x"]
        closure_y = result["closure_y"]

        S_min, S_max, width, E_x_ext, E_y_scrub, regime = compute_window(W_vol, F_vol, S_vol, alpha_feed, beta, D_Sc, D_Ex)

        peak_O = np.max(O_total)
        is_saturated = (peak_O >= C_max_val * 0.999)
        cap_text = f"{C_max_val:.4g}"

        sat_color = "#c2410c" if is_saturated else "#15803d"
        sat_bg = "#fff7ed" if is_saturated else "#ecfdf5"
        sat_border = "#fed7aa" if is_saturated else "#bbf7d0"
        sat_icon = "⚠️ Capacity limit active" if is_saturated else "✅ Capacity limit inactive"

        saturation_html = f"""
        <div style="margin-top:12px; padding:8px 12px; border-radius:8px; background:{sat_bg}; border:1px solid {sat_border}; color:{sat_color}; font-size:12.8px; text-align:center;">
            <b style="font-size:13.5px;">{sat_icon}</b>: peak organic-phase concentration is <b>{peak_O:.4e}</b> concentration units
            (capacity limit: <b>{cap_text}</b> concentration units).
        </div>
        """

        closure_color = "#15803d" if max(closure_x, closure_y) < SOLVER_CLOSURE_TOL else "#c2410c"
        closure_bg = "#ecfdf5" if max(closure_x, closure_y) < SOLVER_CLOSURE_TOL else "#fff7ed"
        closure_html = f"""
        <div style="margin-top:10px; padding:8px 12px; border-radius:8px; background:{closure_bg}; border:1px solid #e2e8f0; color:{closure_color}; font-size:12.8px; text-align:center;">
            Global outlet mass closure: isotope x = <b>{closure_x:.2e}</b>, isotope y = <b>{closure_y:.2e}</b>.
        </div>
        """

        summary_html = f"""
        <div class="panel-card">
            <h3 style="margin:0 0 10px 0; color:#0f172a; font-size:16px; font-weight:760;">Separation performance summary</h3>
            <div style="margin:0 auto 15px auto; color:#334155; line-height:1.7; font-size:12.8px;">
                Feed composition:
                {var("C", "F")} = <b>{F_conc:.4g}</b> concentration units;
                {var("C", "x,F")} = <b>{z_x:.4e}</b> concentration units;
                {var("C", "y,F")} = <b>{z_y:.4e}</b> concentration units;
                {var("α", "F")} = {var("C", "x,F")}/{var("C", "y,F")} = <b>{alpha_feed:.4g}</b>.
            </div>
            <div style="display:flex; justify-content:center; gap:18px; flex-wrap:wrap;">
                <div style="flex:1; min-width:320px; max-width:520px; background:#ffffff;
                            border:1px solid #fecaca; border-top:4px solid #dc2626;
                            border-radius:9px; padding:15px; text-align:center;">
                    <h4 style="margin:0 0 8px 0; color:#b91c1c; font-size:14px;">Loaded organic outlet, Stage 1</h4>
                    <div style="line-height:1.9; color:#1e293b; font-size:12.8px;">
                        Isotope x concentration:
                        <b>{b[0]:.4e}</b> concentration units<br>
                        Isotope x abundance:
                        <b style="color:#b91c1c;">{x_abundance_org[0] * 100:.4f}%</b><br>
                        Isotope x recovery:
                        <b style="color:#b91c1c;">{x_recovery_org[0] * 100:.4f}%</b>
                    </div>
                </div>
                <div style="flex:1; min-width:320px; max-width:520px; background:#ffffff;
                            border:1px solid #bfdbfe; border-top:4px solid #2563eb;
                            border-radius:9px; padding:15px; text-align:center;">
                    <h4 style="margin:0 0 8px 0; color:#1d4ed8; font-size:14px;">Aqueous raffinate outlet, Stage N</h4>
                    <div style="line-height:1.9; color:#1e293b; font-size:12.8px;">
                        Isotope y concentration:
                        <b>{c[-1]:.4e}</b> concentration units<br>
                        Isotope y abundance:
                        <b style="color:#1d4ed8;">{y_abundance_aq[-1] * 100:.4f}%</b><br>
                        Isotope y recovery:
                        <b style="color:#1d4ed8;">{y_recovery_aq[-1] * 100:.4f}%</b>
                    </div>
                </div>
            </div>
            <div style="margin-top:15px; color:#64748b; font-size:12.5px; line-height:1.7;">
                Predicted operating regime: <b>{regime}</b>. Calculated bounds: {var("S", "min")} = <b>{S_min:.4f}</b>, {var("S", "max")} = <b>{S_max:.4f}</b>.
            </div>
            {saturation_html}
            {closure_html}
        </div>
        """

        fig_prof, ax_prof = plt.subplots(3, 1, figsize=(7.2, 9.4))
        ax_prof = np.ravel(ax_prof)
        ax_prof[0].plot(stages, x_abundance_org, linewidth=2.0, label=r"Organic-phase x abundance")
        ax_prof[0].plot(stages, y_abundance_aq, linewidth=2.0, label=r"Aqueous-phase y abundance")
        ax_prof[0].axvline(M, linestyle="--", linewidth=1.1, color="#64748b")
        ax_prof[0].set_xlabel("Stage number")
        ax_prof[0].set_ylabel("Isotope abundance")
        ax_prof[0].set_title("Isotope abundance profiles")
        ax_prof[0].legend(fontsize=7.5)
        ax_prof[0].grid(True, alpha=0.25)
        ax_prof[0].xaxis.set_major_locator(MaxNLocator(integer=True))

        ax_prof[1].plot(stages, a, linewidth=1.8, label=r"Aqueous x, $a_i$")
        ax_prof[1].plot(stages, b, linewidth=1.8, label=r"Organic x, $b_i$")
        ax_prof[1].plot(stages, c, linewidth=1.8, label=r"Aqueous y, $c_i$")
        ax_prof[1].plot(stages, d, linewidth=1.8, label=r"Organic y, $d_i$")
        ax_prof[1].axvline(M, linestyle="--", linewidth=1.1, color="#64748b")
        ax_prof[1].set_xlabel("Stage number")
        ax_prof[1].set_ylabel(r"Concentration (consistent units)")
        ax_prof[1].set_title("Absolute concentration profiles")
        ax_prof[1].legend(fontsize=7.2)
        ax_prof[1].grid(True, alpha=0.25)
        ax_prof[1].xaxis.set_major_locator(MaxNLocator(integer=True))

        ax_prof[2].plot(stages, E_x, linewidth=2.0, label=r"$E_{x,i}=S_iD_{x,i}/W_i$")
        ax_prof[2].plot(stages, E_y, linewidth=2.0, label=r"$E_{y,i}=S_iD_{y,i}/W_i$")
        ax_prof[2].axhline(1.0, linestyle="--", linewidth=1.1, color="#64748b", label=r"$E=1$")
        ax_prof[2].axvline(M, linestyle="--", linewidth=1.1, color="#64748b")
        ax_prof[2].set_xlabel("Stage number")
        ax_prof[2].set_ylabel("Local extraction factor")
        ax_prof[2].set_title("Local transport criterion")
        ax_prof[2].legend(fontsize=7.2)
        ax_prof[2].grid(True, alpha=0.25)
        ax_prof[2].xaxis.set_major_locator(MaxNLocator(integer=True))

        for ax in ax_prof:
            for spine in ax.spines.values():
                spine.set_color("#94a3b8")
        fig_prof.tight_layout(pad=2.0)

        fig_val, ax_val = plt.subplots(3, 1, figsize=(7.2, 9.4))
        ax_val = np.ravel(ax_val)
        ax_val[0].semilogy(np.arange(1, len(errors_history) + 1), errors_history, linewidth=1.8)
        ax_val[0].set_xlabel("Iteration number")
        ax_val[0].set_ylabel("Maximum relative update")
        ax_val[0].set_title("Convergence history")
        ax_val[0].grid(True, alpha=0.25)
        ax_val[0].xaxis.set_major_locator(MaxNLocator(integer=True))

        ax_val[1].plot(stages, np.log10(mb_x), linewidth=1.8, label="Isotope x")
        ax_val[1].plot(stages, np.log10(mb_y), linewidth=1.8, label="Isotope y")
        ax_val[1].axvline(M, linestyle="--", linewidth=1.1, color="#64748b")
        ax_val[1].set_xlabel("Stage number")
        ax_val[1].set_ylabel(r"$\log_{10}$(relative residual)")
        ax_val[1].set_title("Stage-wise mass-balance residual")
        ax_val[1].legend(fontsize=7.5)
        ax_val[1].grid(True, alpha=0.25)
        ax_val[1].xaxis.set_major_locator(MaxNLocator(integer=True))

        ax_val[2].plot(stages, np.log10(eq_x), linewidth=1.8, label=r"$b_i-D_{x,i}a_i$")
        ax_val[2].plot(stages, np.log10(eq_y), linewidth=1.8, label=r"$d_i-D_{y,i}c_i$")
        ax_val[2].plot(stages, np.log10(beta_residual), linewidth=1.5, label=r"$D_{x,i}/D_{y,i}-\beta$")
        ax_val[2].axvline(M, linestyle="--", linewidth=1.1, color="#64748b")
        ax_val[2].set_xlabel("Stage number")
        ax_val[2].set_ylabel(r"$\log_{10}$(relative residual)")
        ax_val[2].set_title("Thermodynamic consistency residuals")
        ax_val[2].legend(fontsize=6.8)
        ax_val[2].grid(True, alpha=0.25)
        ax_val[2].xaxis.set_major_locator(MaxNLocator(integer=True))

        for ax in ax_val:
            for spine in ax.spines.values():
                spine.set_color("#94a3b8")
        fig_val.tight_layout(pad=2.0)

        stage_df = pd.DataFrame({
            "Stage": stages,
            "Aqueous x, a_i": a,
            "Organic x, b_i": b,
            "Aqueous y, c_i": c,
            "Organic y, d_i": d,
            "Total Aqueous, A_i": A_total,
            "Total Organic, O_i": O_total,
            "Effective D_eff,i": D_eff,
            "D_x,i": D_x,
            "D_y,i": D_y,
            "E_x,i": E_x,
            "E_y,i": E_y,
            "Organic-phase x abundance": x_abundance_org,
            "Aqueous-phase y abundance": y_abundance_aq,
            "Mass-balance residual, isotope x": mb_x,
            "Mass-balance residual, isotope y": mb_y,
            "Equilibrium residual, isotope x": eq_x,
            "Equilibrium residual, isotope y": eq_y,
            "Separation-factor residual": beta_residual,
        })

        input_df = pd.DataFrame({
            "Parameter": [
                "Total number of theoretical stages, N",
                "Feed stage, M",
                "Total feed concentration, C_F",
                "Initial isotope ratio, alpha_F",
                "Extractant saturation capacity, C_max",
                "Single-stage separation factor, beta",
                "Distribution ratio in scrubbing section, D_Sc",
                "Distribution ratio in extraction section, D_Ex",
                "Scrubbing-phase flow rate, W_vol",
                "Feed flow rate, F_vol",
                "Organic-phase flow rate, S_vol",
            ],
            "Value": [
                N, M, F_conc, alpha_feed, C_max_val,
                beta, D_Sc, D_Ex, W_vol, F_vol, S_vol
            ]
        })

        window_df = pd.DataFrame({
            "Metric": [
                "S_min",
                "S_max",
                "Window width",
                "Extraction-section transport factor for isotope x",
                "Scrubbing-section transport factor for isotope y",
                "Predicted operating regime",
                "Global outlet closure, isotope x",
                "Global outlet closure, isotope y",
                "Number of isotope iterations",
                "Final maximum relative update",
                "Number of saturation iterations",
                "Final saturation relative update",
                "Maximum stagewise mass-balance residual",
                "Maximum thermodynamic residual",
                "Maximum global outlet-closure residual",
            ],
            "Value": [
                S_min,
                S_max,
                width,
                E_x_ext,
                E_y_scrub,
                regime,
                closure_x,
                closure_y,
                len(errors_history),
                errors_history[-1] if len(errors_history) > 0 else np.nan,
                len(sat_errors),
                sat_errors[-1] if len(sat_errors) > 0 else np.nan,
                result["max_mass_residual"],
                result["max_thermodynamic_residual"],
                result["max_closure_residual"],
            ]
        })

        isotope_iteration_df = pd.DataFrame({
            "Iteration Number": np.arange(1, len(errors_history) + 1),
            "Max Relative Update": errors_history
        })
        saturation_iteration_df = pd.DataFrame({
            "Iteration Number": np.arange(1, len(sat_errors) + 1),
            "Max Relative Update": sat_errors
        })

        temp_path = os.path.join(tempfile.gettempdir(), f"fractional_extraction_cascade_N{N}.xlsx")

        units_df = pd.DataFrame({
            "Quantity group": ["Volumetric flow rates", "Concentrations", "Dimensionless quantities"],
            "Requirement": [
                "W_vol, F_vol, S_vol, S_min, and S_max must use one common unit.",
                "C_F, C_max, and all calculated concentrations must use one common unit.",
                "alpha_F, beta, D_Sc, D_Ex, abundances, recoveries, and transport factors are dimensionless."
            ]
        })
        with pd.ExcelWriter(temp_path, engine="openpyxl") as writer:
            units_df.to_excel(writer, sheet_name="Unit convention", index=False)
            input_df.to_excel(writer, sheet_name="Inputs", index=False)
            window_df.to_excel(writer, sheet_name="Operating window", index=False)
            stage_df.to_excel(writer, sheet_name="Stagewise profiles", index=False)
            saturation_iteration_df.to_excel(writer, sheet_name="Total convergence", index=False)
            isotope_iteration_df.to_excel(writer, sheet_name="Isotope convergence", index=False)
            solver_settings_dataframe().to_excel(writer, sheet_name="Solver settings", index=False)
            runtime_metadata_dataframe().to_excel(writer, sheet_name="Runtime metadata", index=False)

        return summary_html, fig_prof, fig_val, temp_path

    except Exception as e:
        error_html = f"""
        <div class="panel-card">
            <h3 style="margin-top:0; color:#991b1b;">Simulation failed</h3>
            <div style="background:#fef2f2; color:#991b1b; border:1px solid #ef4444;
                        border-radius:8px; padding:12px; font-weight:720;">
                {str(e)}
            </div>
        </div>
        """
        return error_html, gr.update(), gr.update(), gr.update()

# ============================================================
# 9. Gradio UI Interface
# ============================================================
def clamp_m_value(n, m):
    try:
        n, m = int(n), int(m)
        if m > n: return gr.update(value=n)
        if m < 1: return gr.update(value=1)
        return gr.update()
    except Exception:
        return gr.update()

with gr.Blocks() as demo:
    gr.HTML(f"""
    <div class="center-title">
        <h1>Fractional Extraction Cascade Platform</h1>
        <p></p>
    </div>
    """)

    with gr.Tabs():
        # TAB 1: Forward Simulator
        with gr.TabItem("1. Steady-State Simulator (Forward)"):
            gr.HTML(get_schematic_html())
            with gr.Row():
                with gr.Column(scale=1, elem_classes="left-panel"):
                    gr.HTML("""
                    <div class='panel-card' style='background:#f8fafc; padding:10px 12px !important;'>
                        <div style='font-size:12.5px; color:#475569; line-height:1.55;'>
                            <b>Unit convention:</b> W<sub>vol</sub>, F<sub>vol</sub>, and S<sub>vol</sub> must use the same volumetric-flow unit.
                            C<sub>F</sub> and C<sub>max</sub> must use the same concentration unit.
                            The distribution ratios and separation factor are dimensionless.
                        </div>
                    </div>
                    """)
                    with gr.Group(elem_classes="panel-card"):
                        gr.HTML('<div class="section-heading">1. Cascade configuration</div>')
                        gr.HTML(make_field_label(f"Total number of theoretical stages, {var('N')}"))
                        N_input = gr.Number(value=50, show_label=False, precision=0)
                        gr.HTML(make_field_label(f"Feed stage, {var('M')}"))
                        M_input = gr.Number(value=30, show_label=False, precision=0)

                    with gr.Group(elem_classes="panel-card"):
                        gr.HTML('<div class="section-heading">2. Feed Parameters</div>')
                        gr.HTML(make_field_label(f"Total feed conc, {var('C', 'F')}"))
                        C_F_1 = gr.Number(value=0.1, show_label=False)
                        gr.HTML(make_field_label(f"Feed ratio, {var('α', 'F')} = {var('C', 'x,F')} / {var('C', 'y,F')}"))
                        alpha_F_1 = gr.Number(value=1.0, show_label=False)

                    with gr.Group(elem_classes="panel-card"):
                        gr.HTML('<div class="section-heading">3. Thermodynamic Parameters</div>')
                        gr.HTML(make_field_label(f"Separation factor, {var('β')}"))
                        beta_1 = gr.Number(value=1.02, show_label=False)
                        gr.HTML(make_field_label(f"Distribution ratio in scrubbing section, <i>D</i><sub>Sc</sub>"))
                        D_Sc_1 = gr.Number(value=0.8, show_label=False)
                        gr.HTML(make_field_label(f"Distribution ratio in extraction section, <i>D</i><sub>Ex</sub>"))
                        D_Ex_1 = gr.Number(value=1.3, show_label=False)

                    with gr.Group(elem_classes="panel-card"):
                        gr.HTML('<div class="section-heading">4. Hydrodynamic parameters</div>')
                        gr.HTML(make_field_label(f"Scrubbing phase flow rate, {var('W', 'vol')}"))
                        W_vol_input = gr.Number(value=0.7, show_label=False)
                        gr.HTML(make_field_label(f"Feed flow rate, {var('F', 'vol')}"))
                        F_vol_input = gr.Number(value=0.4, show_label=False)
                        gr.HTML(make_field_label(f"Organic phase flow rate, {var('S', 'vol')}"))
                        S_vol_input = gr.Number(value=1.1, show_label=False)

                    with gr.Group(elem_classes="panel-card"):
                        gr.HTML('<div class="section-heading">5. Saturated load of organic phase</div>')
                        gr.HTML(make_field_label(f"Capacity limit, {var('C', 'max')}"))
                        C_max_1 = gr.Number(value=1.0, show_label=False)

                    run_btn = gr.Button("Run steady-state simulation", variant="primary", elem_classes="big-btn")

                with gr.Column(scale=2):
                    window_display = gr.HTML()
                    map_plot = gr.Plot(label="Operability map")
                    res_summary = gr.HTML("<div class='panel-card'>Click Run to simulate.</div>")
                    with gr.Row():
                        with gr.Column(scale=1):
                            prof_plot = gr.Plot(label="Steady-state cascade profiles")
                        with gr.Column(scale=1):
                            val_plot = gr.Plot(label="Numerical diagnostics")
                    file_dl = gr.File(label="Download Excel report")

        # TAB 2: Reverse Optimizer
        with gr.TabItem("2. Cascade Auto-Designer (Reverse)"):
            with gr.Row():
                with gr.Column(scale=1, elem_classes="left-panel"):
                    gr.HTML("""
                    <div class='panel-card' style='background:#f8fafc; padding:10px 12px !important;'>
                        <div style='font-size:12.5px; color:#475569; line-height:1.55;'>
                            <b>Unit convention:</b> all volumetric flow rates must share one unit, and C<sub>F</sub> and C<sub>max</sub> must share one concentration unit.
                            The optimized values are returned in the same units entered by the user.
                        </div>
                    </div>
                    """)
                    with gr.Group(elem_classes="panel-card"):
                        gr.HTML('<div class="section-heading">1. Optimization Target</div>')
                        gr.HTML("<p style='font-size:12px; color:#64748b;'>Select which isotopic abundance constraints the cascade must satisfy.</p>")
                        req_x_chk = gr.Checkbox(label="Target x Abundance (Organic Outlet)", value=True)
                        gr.HTML(make_field_label("x Abundance (%)"))
                        target_x_num = gr.Number(value=70.0, show_label=False)
                        req_y_chk = gr.Checkbox(label="Target y Abundance (Aqueous Outlet)", value=False)
                        gr.HTML(make_field_label("y Abundance (%)"))
                        target_y_num = gr.Number(value=80.0, show_label=False)

                    with gr.Group(elem_classes="panel-card"):
                        gr.HTML('<div class="section-heading">2. Feed Parameters</div>')
                        gr.HTML(make_field_label(f"Total feed conc, {var('C', 'F')}"))
                        C_F_2 = gr.Number(value=0.1, show_label=False)
                        gr.HTML(make_field_label(f"Feed ratio, {var('α', 'F')} = {var('C', 'x,F')} / {var('C', 'y,F')}"))
                        alpha_F_2 = gr.Number(value=1.0, show_label=False)

                    with gr.Group(elem_classes="panel-card"):
                        gr.HTML('<div class="section-heading">3. Thermodynamic Parameters</div>')
                        gr.HTML(make_field_label(f"Separation factor, {var('β')}"))
                        beta_2 = gr.Number(value=1.02, show_label=False)
                        gr.HTML(make_field_label(f"Distribution ratio in scrubbing section, <i>D</i><sub>Sc</sub>"))
                        D_Sc_2 = gr.Number(value=0.8, show_label=False)
                        gr.HTML(make_field_label(f"Distribution ratio in extraction section, <i>D</i><sub>Ex</sub>"))
                        D_Ex_2 = gr.Number(value=1.3, show_label=False)

                    with gr.Group(elem_classes="panel-card"):
                        gr.HTML('<div class="section-heading">4. Industrial Constraints</div>')
                        gr.HTML("<p style='font-size:12px; color:#64748b;'>Set the maximum allowable total stages based on your plant capacity.</p>")
                        gr.HTML(make_field_label(f"Maximum allowed total stages, {var('N', 'max')}"))
                        max_n_limit_input = gr.Number(value=50, show_label=False, precision=0)
                        gr.HTML(make_field_label(f"Preset feed flow rate, {var('F', 'vol')}"))
                        design_F_vol_input = gr.Number(value=0.4, show_label=False)

                    with gr.Group(elem_classes="panel-card"):
                        gr.HTML('<div class="section-heading">5. Saturated load of organic phase</div>')
                        gr.HTML(make_field_label(f"Capacity limit, {var('C', 'max')}"))
                        C_max_2 = gr.Number(value=1.0, show_label=False)
                        
                    with gr.Group(elem_classes="panel-card"):
                        gr.HTML('<div class="section-heading">Launch Architect</div>')
                        gr.HTML(f"""<p style='font-size:12px; color:#64748b;'>The program keeps {var('N')} and {var('F', 'vol')} fixed, then searches {var('M')}, {var('W', 'vol')}, and {var('S', 'vol')}.</p>""")
                        gr.HTML(make_field_label("Search mode"))
                        search_mode_input = gr.Radio(choices=["Fast", "Thorough"], value="Fast", show_label=False)
                        opt_btn = gr.Button("Find Best-ranked Architecture", variant="primary", elem_classes="big-btn")

                with gr.Column(scale=2):
                    opt_summary = gr.HTML("""
                    <div class="panel-card">
                        <h3 style="color:#64748b; font-size:16px;">
                            Click 'Find Best-ranked Architecture' to launch the deterministic bounded grid search. <br><br>
                            <span style="font-size:13px; font-weight:normal;">
                            The engine uses a <b>coarse-to-fine heuristic grid search</b> over the feed stage and phase-flow rates.
                            Every candidate is evaluated with the same converged forward TDMA process model; Fast and Thorough modes differ only in search-grid density.
                            </span>
                        </h3>
                    </div>
                    """)
                    opt_file_dl = gr.File(label="Download Excel report for optimized condition")

    gr.HTML("""
    <div class="app-footer">
        <div>
            <b>Developed by:</b>
            Dr. Qi ZHAO (HKU), Dr. Wei SHEN (LUH), Prof. Kaimin SHIH (HKU),
            Prof. Zheng Li (CAS), Mr. Junyi Wang (HKU), Mr. Aung Thit Htun (HKU), Mr. Seonghyun Park (HKU)
        </div>
        <div>
            For inquiries or suggestions regarding this project, please feel free to contact
            <a href="mailto:zhaoqi22@hku.hk">zhaoqi22@hku.hk</a> (Q. ZHAO) or
            <a href="mailto:kshih@hku.hk">kshih@hku.hk</a> (K. SHIH).
        </div>
    </div>
    """)

    # Events
    N_input.change(fn=clamp_m_value, inputs=[N_input, M_input], outputs=[M_input])
    dynamic_inputs = [W_vol_input, F_vol_input, S_vol_input, alpha_F_1, beta_1, D_Sc_1, D_Ex_1]
    
    for inp in dynamic_inputs:
        inp.change(fn=update_window_outputs, inputs=dynamic_inputs, outputs=[window_display, map_plot])
    demo.load(fn=update_window_outputs, inputs=dynamic_inputs, outputs=[window_display, map_plot])

    run_btn.click(
        fn=solve_fractional_extraction,
        inputs=[N_input, M_input, W_vol_input, F_vol_input, S_vol_input, C_F_1, alpha_F_1, beta_1, D_Sc_1, D_Ex_1, C_max_1],
        outputs=[res_summary, prof_plot, val_plot, file_dl],
        concurrency_limit=1,
        concurrency_id="cascade_solver",
    )

    opt_btn.click(
        fn=run_optimizer,
        inputs=[req_x_chk, req_y_chk, target_x_num, target_y_num, max_n_limit_input, design_F_vol_input, search_mode_input, C_F_2, alpha_F_2, beta_2, D_Sc_2, D_Ex_2, C_max_2],
        outputs=[opt_summary, opt_file_dl],
        concurrency_limit=1,
        concurrency_id="cascade_solver",
    )

# Serialize solver requests so the recorded numerical thread/concurrency setting
# is reproducible for both forward and reverse workflows.
demo.queue(default_concurrency_limit=1)

if __name__ == "__main__":
    demo.launch(
        theme=gr.themes.Base(),
        css=custom_css,
        server_name=os.getenv("GRADIO_SERVER_NAME", "0.0.0.0"),
        server_port=int(os.getenv("PORT", "7860")),
        show_error=True,
        inbrowser=False,
    )
