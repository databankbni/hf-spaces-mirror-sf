"""
Gradio App for EMRI Degradation Analysis
Reproduces the interactive widgets from degradation_analysis.ipynb

Two main visualizations:
1. Redshift vs m1 at fixed SNR threshold with EM observations overlay
2. Measurement precision vs m1 for parameter estimation analysis
"""

from flask import json

import gradio as gr
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from scipy.interpolate import interp1d
import h5py
import glob
import os
import re

# Change to pipeline directory for data access
PIPELINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), './')

# ============================================================================
# Data Loading Functions
# ============================================================================

def load_detection_data():
    """Load all detection.h5 files from snr_* directories"""
    detection_files = sorted(glob.glob(os.path.join(PIPELINE_DIR, 'snr_*/detection.h5')))
    
    source_metadata = {}
    source_snr_data = {}
    
    for det_file in detection_files:
        # Extract source ID from directory name
        source_id = int(os.path.basename(os.path.dirname(det_file)).split('_')[1])
        
        with h5py.File(det_file, 'r') as f:
            source_metadata[source_id] = {
                'm1': float(np.round(f['m1'][()], decimals=5)),
                'm2': float(np.round(f['m2'][()], decimals=5)),
                'a': float(np.round(f['a'][()], decimals=5)),
                'p0': float(f['p0'][()]),
                'e0': float(f['e0'][()]),
                'T': float(np.round(f['Tpl'][()], decimals=5)),
            }
            
            snr_data = f['snr'][()]
            redshifts = f['redshift'][()]
            
            source_snr_data[source_id] = {}
            for z_idx, z_val in enumerate(redshifts):
                source_snr_data[source_id][float(z_val)] = snr_data[z_idx, :]
    
    return source_metadata, source_snr_data


def load_inference_data():
    """Load all inference.h5 files from inference_* directories"""
    inference_files = sorted(glob.glob(os.path.join(PIPELINE_DIR, 'inference_*/inference.h5')))
    
    inference_metadata = {}
    inference_precision_data = {}
    
    for inf_file in inference_files:
        source_id = int(os.path.basename(os.path.dirname(inf_file)).split('_')[1])
        
        with h5py.File(inf_file, 'r') as f:
            for run_type in ['circular', 'eccentric']:
                if run_type not in f.keys():
                    continue
                
                run_group = f[run_type]
                source_key = (source_id, run_type)
                
                inference_metadata[source_key] = {
                    'm1': float(np.round(run_group['m1'][()], decimals=5)),
                    'm2': float(np.round(run_group['m2'][()], decimals=5)),
                    'a': float(run_group['a'][()]),
                    'p0': float(run_group['p0'][()]),
                    'e0': float(run_group['e0'][()]),
                    'e_f': float(run_group['e_f'][()]),
                    'dist': float(run_group['dist'][()]),
                    'T': float(np.round(run_group['Tpl'][()], decimals=5)),
                    'redshift': float(run_group['redshift'][()]),
                    'snr': run_group['snr'][()],
                    'run_type': run_type,
                }
                
                param_names = run_group['param_names'][()]
                param_names = np.array(param_names, dtype=str).tolist()
                inference_metadata[source_key]['param_names'] = param_names
                
                detector_precision = run_group['detector_measurement_precision'][()]
                source_precision = run_group['source_measurement_precision'][()]
                
                inference_precision_data[source_key] = {}
                
                for ii, name in enumerate(param_names):
                    if name == 'M':
                        inference_precision_data[source_key].update({
                            "relative_precision_m1_det": detector_precision[:, ii] / 
                                                          (inference_metadata[source_key]['m1'] * 
                                                           (1 + inference_metadata[source_key]['redshift'])),
                            "relative_precision_m1": source_precision[:, ii] / inference_metadata[source_key]['m1']
                        })
                    elif name == 'mu':
                        inference_precision_data[source_key].update({
                            "relative_precision_m2_det": detector_precision[:, ii] / 
                                                          (inference_metadata[source_key]['m2'] * 
                                                           (1 + inference_metadata[source_key]['redshift'])),
                            "relative_precision_m2": source_precision[:, ii] / inference_metadata[source_key]['m2']
                        })
                    elif name == 'e0':
                        inference_precision_data[source_key].update({
                            "relative_precision_e0": detector_precision[:, ii] / inference_metadata[source_key]['e0']
                        })
                    elif name == 'a':
                        inference_precision_data[source_key].update({
                            "absolute_precision_a": detector_precision[:, ii],
                            "relative_precision_a": detector_precision[:, ii] / abs(inference_metadata[source_key]['a']) if inference_metadata[source_key]['a'] != 0 else detector_precision[:, ii]
                        })
                    elif name == 'dist':
                        inference_precision_data[source_key].update({
                            "relative_precision_dist": detector_precision[:, ii] / inference_metadata[source_key]['dist']
                        })
                    else:
                        inference_precision_data[source_key].update({
                            "absolute_precision_" + name: detector_precision[:, ii]
                        })
    
    return inference_metadata, inference_precision_data


def load_em_observations():
    """Load electromagnetic observation data"""
    # QPE and QPO data (https://arxiv.org/pdf/2404.00941)
    masses_qpe = np.asarray([1.2, 0.55, 0.55, 3.1, 42.5, 1.8, 5.5, 0.595, 6.55, 88.0, 5.8]) * 1e6
    z_qpe = np.asarray([0.0181, 0.0505, 0.0175, 0.024, 0.044, 0.0237, 0.042, 0.13, 0.0206, 0.0136, 0.0053])
    
    # AGN data from Table EM_measure arXiv-2501.03252v2
    smbh_data = [
        {"name": "UGC 01032", "mass": 1.1, "redshift": 0.01678},
        {"name": "UGC 12163", "mass": 1.1, "redshift": 0.02468},
        {"name": "Swift J2127.4+5654", "mass": 1.5, "redshift": 0.01400},
        {"name": "NGC 4253", "mass": 1.8, "redshift": 0.01293},
        {"name": "NGC 4051", "mass": 1.91, "redshift": 0.00234},
        {"name": "NGC 1365", "mass": 2.0, "redshift": 0.00545},
        {"name": "1H0707-495", "mass": 2.3, "redshift": 0.04056},
        {"name": "MCG-6-30-15", "mass": 2.9, "redshift": 0.00749},
        {"name": "NGC 5506", "mass": 5.0, "redshift": 0.00608},
        {"name": "IRAS13224-3809", "mass": 6.3, "redshift": 0.06579},
        {"name": "Ton S180", "mass": 8.1, "redshift": 0.06198},
    ]
    smbh_masses = np.array([item['mass'] for item in smbh_data]) * 1e6
    smbh_redshifts = np.array([item['redshift'] for item in smbh_data])
    
    # Try to load SDSS DR16Q Quasars
    sdss_file = os.path.join(PIPELINE_DIR, 'sdss_dr16q_quasars.h5')
    try:
        with h5py.File(sdss_file, 'r') as f:
            redshift_sdss = f['redshift'][:]
            log10massbh_sdss = f['log10massbh'][:]
            log10massbh_err_sdss = f['log10massbh_err'][:]
            relative_error_mass = log10massbh_err_sdss * np.log(10)
            mask = (log10massbh_sdss < 7.05) & (relative_error_mass < 0.5)
            redshift_sdss = redshift_sdss[mask]
            massbh_sdss = 10**log10massbh_sdss[mask]
    except:
        redshift_sdss = np.array([])
        massbh_sdss = np.array([])
    # Load TDEs
    with open(os.path.join(PIPELINE_DIR, "tdes_bh_mass_and_redshift.json"), "r") as f:
        tde_sources = json.load(f)
    tde_mbh = np.array([item["log_M_BH_Msun"] for item in tde_sources])
    tde_z = np.array([item["Redshift"] for item in tde_sources])
    mask = (tde_mbh!=0.0)
    tde_mbh = 10**tde_mbh[mask]
    tde_z = tde_z[mask]

    return {
        'qpe': {'masses': masses_qpe, 'redshifts': z_qpe},
        'agn': {'masses': smbh_masses, 'redshifts': smbh_redshifts},
        'sdss': {'masses': massbh_sdss, 'redshifts': redshift_sdss},
        'tde': {'masses': tde_mbh, 'redshifts': tde_z}
    }


def extract_parameter_values(source_metadata, source_snr_data):
    """Extract unique parameter values for dropdown menus"""
    Tpl_values = sorted(set(source_metadata[src]['T'] for src in source_metadata))
    a_values = sorted(set(source_metadata[src]['a'] for src in source_metadata))
    m1_values = sorted(set(source_metadata[src]['m1'] for src in source_metadata))
    m2_values = sorted(set(source_metadata[src]['m2'] for src in source_metadata))
    
    all_redshifts = set()
    for src_id in source_snr_data:
        all_redshifts.update(source_snr_data[src_id].keys())
    all_redshifts = sorted(all_redshifts)
    
    return Tpl_values, a_values, m1_values, m2_values, all_redshifts


def extract_inference_parameter_values(inference_metadata):
    """Extract unique parameter values from inference data"""
    Tpl_values_inf = sorted(set(inference_metadata[src]['T'] for src in inference_metadata))
    a_values_inf = sorted(set(inference_metadata[src]['a'] for src in inference_metadata))
    m1_values_inf = sorted(set(inference_metadata[src]['m1'] for src in inference_metadata))
    m2_values_inf = sorted(set(inference_metadata[src]['m2'] for src in inference_metadata))
    run_types = sorted(set(src[1] for src in inference_metadata.keys()))
    
    return Tpl_values_inf, a_values_inf, m1_values_inf, m2_values_inf, run_types


# ============================================================================
# Try to load data, use demo data if files not found
# ============================================================================

try:
    source_metadata, source_snr_data = load_detection_data()
    if len(source_metadata) == 0:
        raise FileNotFoundError("No detection files found")
    Tpl_values, a_values, m1_values, m2_values, all_redshifts = extract_parameter_values(
        source_metadata, source_snr_data
    )
    DATA_LOADED = True
    print(f"Loaded SNR data for {len(source_metadata)} sources")
except Exception as e:
    print(f"Could not load detection data: {e}")
    print("Using demo data instead")
    DATA_LOADED = False
    
    # Demo parameter values
    Tpl_values = [0.25, 0.5, 1.0, 2.0, 4.5]
    a_values = [-0.99, -0.5, 0.0, 0.5, 0.99]
    m1_values = [1e5, 5e5, 1e6, 5e6, 1e7]
    m2_values = [1.0, 5.0, 10.0, 50.0, 100.0]
    all_redshifts = [0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0]
    
    # Create demo source data
    source_metadata = {}
    source_snr_data = {}
    src_id = 0
    for tpl in Tpl_values:
        for a in a_values:
            for m1 in m1_values:
                for m2 in m2_values:
                    source_metadata[src_id] = {
                        'm1': m1, 'm2': m2, 'a': a, 'p0': 10.0, 'e0': 0.1, 'T': tpl
                    }
                    source_snr_data[src_id] = {}
                    for z in all_redshifts:
                        base_snr = 100 * (m1/1e6)**0.5 * (m2/10)**0.3 * (1+a)**0.5 * (tpl)**0.3 / (z + 0.1)
                        source_snr_data[src_id][z] = np.random.lognormal(
                            np.log(base_snr), 0.3, 100
                        )
                    src_id += 1

# Load inference data
try:
    inference_metadata, inference_precision_data = load_inference_data()
    if len(inference_metadata) == 0:
        raise FileNotFoundError("No inference files found")
    Tpl_values_inf, a_values_inf, m1_values_inf, m2_values_inf, run_types = extract_inference_parameter_values(
        inference_metadata
    )
    INFERENCE_LOADED = True
    print(f"Loaded inference data for {len(inference_metadata)} source configurations")
except Exception as e:
    print(f"Could not load inference data: {e}")
    INFERENCE_LOADED = False
    Tpl_values_inf = Tpl_values
    a_values_inf = a_values
    m2_values_inf = m2_values
    run_types = ['circular', 'eccentric']
    inference_metadata = {}
    inference_precision_data = {}

# Load EM observations
em_data = load_em_observations()

# Statistical estimator
estimator = np.median

# Mapping from metric keys to LaTeX labels
ylabel_map = {
    "relative_precision_m1_det": r"$\sigma_{m_{1,\mathrm{det}}}/m_{1,\mathrm{det}}$",
    "relative_precision_m1": r"$\sigma_{m_{1}}/m_{1}$",
    "relative_precision_m2_det": r"$\sigma_{m_{2,\mathrm{det}}}/m_{2,\mathrm{det}}$",
    "relative_precision_m2": r"$\sigma_{m_{2}}/m_{2}$",
    "relative_precision_dist": r"$\sigma_{d_L}/d_L$",
    "relative_precision_e0": r"$\sigma_{e_0}/e_0$",
    "absolute_precision_a": r"$\sigma_{a}$",
    "absolute_precision_OmegaS": r"$\Delta \Omega_S$",
    "relative_precision_a": r"$\sigma_{a}/a$",
}

precision_metric_choices = [
    ('Relative m1 (source)', 'relative_precision_m1'),
    ('Relative m1 (detector)', 'relative_precision_m1_det'),
    ('Relative m2 (source)', 'relative_precision_m2'),
    ('Relative m2 (detector)', 'relative_precision_m2_det'),
    ('Relative distance', 'relative_precision_dist'),
    ('Relative e0', 'relative_precision_e0'),
    ('Relative a', 'relative_precision_a'),
    ('Sky localization', 'absolute_precision_OmegaS')
]

# ============================================================================
# Plotting Functions
# ============================================================================

def plot_redshift_at_snr(tpl_val, spin_a, snr_threshold, degradation, m2_filter, show_em):
    """
    Plot redshift reach vs primary mass m1 at fixed SNR threshold.
    Includes overlay of electromagnetic observations (QPE, AGN, SDSS Quasars).
    """
    tolerance = 1e-6
    matching_sources = []
    
    # Convert string inputs to numeric
    tpl_val = float(tpl_val)
    spin_a = float(spin_a)
    
    # Filter sources by Tpl and spin
    for src_idx in sorted(source_metadata.keys()):
        src_a = source_metadata[src_idx]['a']
        src_tpl = source_metadata[src_idx]['T']
        
        if abs(src_a - spin_a) < tolerance and abs(src_tpl - tpl_val) < tolerance:
            matching_sources.append(src_idx)
    
    if not matching_sources:
        fig, ax = plt.subplots(figsize=(10, 7))
        ax.text(0.5, 0.5, f"No sources found for Tpl={tpl_val:.2f}, a={spin_a:.2f}",
                ha='center', va='center', fontsize=14, transform=ax.transAxes)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        return fig
    
    # Extract redshift reach data
    z_data = {}
    for src_idx in matching_sources:
        m1 = source_metadata[src_idx]['m1']
        m2 = source_metadata[src_idx]['m2']
        
        z_snr_dict = source_snr_data[src_idx]
        z_vals_list = sorted(z_snr_dict.keys())
        snr_median_per_z = []
        
        for z in z_vals_list:
            snr_array = z_snr_dict[z]
            snr_median_per_z.append(estimator(snr_array))
        
        snr_median_per_z = np.array(snr_median_per_z)
        z_vals_array = np.array(z_vals_list)
        
        if snr_threshold > np.max(snr_median_per_z):
            continue
        
        try:
            interp_func = interp1d(snr_median_per_z, z_vals_array, kind='linear',
                                   bounds_error=False, fill_value='extrapolate')
            z_at_snr = float(interp_func(snr_threshold))
            
            snr_median_per_z_deg = snr_median_per_z / np.sqrt(degradation)
            interp_func_deg = interp1d(snr_median_per_z_deg, z_vals_array, kind='linear',
                                       bounds_error=False, fill_value='extrapolate')
            z_at_snr_deg = float(interp_func_deg(snr_threshold))
        except:
            continue
        
        if m2 not in z_data:
            z_data[m2] = {'m1': [], 'z_orig': [], 'z_deg': []}
        z_data[m2]['m1'].append(m1)
        z_data[m2]['z_orig'].append(z_at_snr)
        z_data[m2]['z_deg'].append(z_at_snr_deg)
    
    # Create figure
    fig, ax = plt.subplots(figsize=(10, 7))
    
    colors = plt.cm.tab20(np.linspace(0, 1, max(len(z_data), 1)))
    
    # Plot redshift vs m1 with degradation arrows
    for idx, m2 in enumerate(sorted(z_data.keys())):
        if m2_filter != 'All' and m2 != float(m2_filter.replace('m2 = ', '')):
            continue
        
        m1_vals = np.array(z_data[m2]['m1'])
        z_orig = np.array(z_data[m2]['z_orig'])
        z_deg = np.array(z_data[m2]['z_deg'])
        
        sort_idx = np.argsort(m1_vals)
        m1_sorted = m1_vals[sort_idx]
        z_orig_sorted = z_orig[sort_idx]
        z_deg_sorted = z_deg[sort_idx]
        
        ax.plot(m1_sorted, z_orig_sorted, 'o-', color=colors[idx],
                markersize=7, linewidth=1.5, label=f'{m2:.0f}', alpha=0.7)
        
        if degradation != 1.0:
            ax.plot(m1_sorted, z_deg_sorted, 's--', color=colors[idx],
                    markersize=6, linewidth=1.5, alpha=0.5)
            
            for i in range(len(m1_sorted)):
                ax.annotate('', xy=(m1_sorted[i], z_deg_sorted[i]),
                           xytext=(m1_sorted[i], z_orig_sorted[i]),
                           arrowprops=dict(arrowstyle='->', color=colors[idx],
                                         lw=1.5, alpha=0.6))
    
    # Overlay EM observations
    if show_em:
        legend_elements_em = []
        
        # QPE and QPO
        mask_qpe = em_data['qpe']['masses'] <= 1e7
        ax.plot(em_data['qpe']['masses'][mask_qpe], em_data['qpe']['redshifts'][mask_qpe], 
                'D', color='purple', alpha=0.5, markersize=8, label='QPE and QPO')
        legend_elements_em.append(
            Line2D([0], [0], marker='D', label='QPE and QPO', alpha=0.5, 
                   markerfacecolor='purple', markersize=8, linestyle='None', color='purple')
        )
        
        # AGN
        ax.plot(em_data['agn']['masses'], em_data['agn']['redshifts'], 
                'X', color='k', alpha=0.5, markersize=10, label='AGN')
        legend_elements_em.append(
            Line2D([0], [0], marker='X', label='AGN', alpha=0.5, 
                   markerfacecolor='k', markersize=10, linestyle='None', color='k')
        )
        
        # SDSS Quasars
        if len(em_data['sdss']['masses']) > 0:
            ax.plot(em_data['sdss']['masses'], em_data['sdss']['redshifts'], 
                    '.', color='blue', alpha=0.1, markersize=8, label='SDSS DR16Q', zorder=0)
            legend_elements_em.append(
                Line2D([0], [0], marker='.', label='SDSS Quasars', alpha=0.3, 
                       markerfacecolor='blue', markersize=8, linestyle='None', color='blue')
            )
        
        # TDEs
        ax.plot(em_data['tde']['masses'], em_data['tde']['redshifts'], 
                'P', color='green', alpha=0.5, markersize=10, label='TDEs')
        legend_elements_em.append(
            Line2D([0], [0], marker='P', label='TDEs', alpha=0.5, 
                   markerfacecolor='green', markersize=10, linestyle='None', color='green')
        )
        leg_em = ax.legend(handles=legend_elements_em, frameon=True, loc='lower left', 
                           title='EM Observations', framealpha=0.9)
        ax.add_artist(leg_em)
    
    ax.set_xlabel(r'Primary mass $m_1 [M_\odot]$', fontsize=14)
    ax.set_ylabel(f'Redshift at $\\mathrm{{SNR}}={int(snr_threshold):.0f}$', fontsize=14)
    ax.set_xscale('log')
    ax.set_yscale('log')
    ax.grid(True, alpha=0.3)
    ax.set_ylim(1e-3, 5.)
    ax.set_xlim(4e4, 1.1e7)
    
    # Legend for secondary masses
    legend_elements_m2 = [Line2D([0], [0], marker='o', label=f'{m2:.0f}', markersize=7, 
                                  linestyle='-', color=colors[idx]) 
                          for idx, m2 in enumerate(sorted(z_data.keys())) 
                          if (m2_filter == 'All' or m2 == float(m2_filter.replace('m2 = ', '')))]
    
    if degradation != 1.0:
        legend_elements_m2.extend([
            Line2D([0], [0], marker='o', label='Current sensitivity',
                   markerfacecolor='gray', markersize=7, linestyle='-', color='gray'),
            Line2D([0], [0], marker='s', label=f'Degraded by d={degradation:.2f}',
                   markerfacecolor='gray', markersize=6, linestyle='--', color='gray')
        ])
    
    leg_m2 = ax.legend(handles=legend_elements_m2, bbox_to_anchor=(0.95, 1.15),
                       frameon=True, ncols=4, title=r'Secondary Mass $m_2 [M_\odot]$')
    
    plt.tight_layout()
    return fig


def plot_measurement_precision(spin_a, tpl_val, m2_filter, run_type_filter, precision_metric, degradation):
    """
    Plot measurement precision vs m1 for inference analysis.
    Shows effect of detector degradation on parameter estimation precision.
    """
    if not INFERENCE_LOADED:
        fig, ax = plt.subplots(figsize=(10, 7))
        ax.text(0.5, 0.5, "Inference data not available.\nPlease ensure inference_*/inference.h5 files exist.",
                ha='center', va='center', fontsize=14, transform=ax.transAxes)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        return fig
    
    tolerance = 1e-6
    precision_data = {}
    
    # Convert string inputs to numeric
    spin_a = float(spin_a)
    tpl_val = float(tpl_val)
    
    for src_key in sorted(inference_metadata.keys()):
        source_id, run_type = src_key
        
        # Filter by spin and Tpl
        src_a = inference_metadata[src_key]['a']
        src_tpl = inference_metadata[src_key]['T']
        if abs(src_a - spin_a) > tolerance or abs(src_tpl - tpl_val) > tolerance:
            continue
        
        # Filter by run_type if specified
        if run_type_filter != 'All' and run_type != run_type_filter.lower():
            continue
        
        m1 = inference_metadata[src_key]['m1']
        m2 = inference_metadata[src_key]['m2']
        
        # Check if this precision metric exists for this source
        if precision_metric not in inference_precision_data[src_key]:
            continue
        
        # Get precision array and compute median
        precision_array = inference_precision_data[src_key][precision_metric]
        precision_orig = estimator(precision_array)
        precision_deg = precision_orig * np.sqrt(degradation)
        
        data_key = (m2, run_type)
        
        if data_key not in precision_data:
            precision_data[data_key] = {'m1': [], 'precision_orig': [], 'precision_deg': []}
        
        precision_data[data_key]['m1'].append(m1)
        precision_data[data_key]['precision_orig'].append(precision_orig)
        precision_data[data_key]['precision_deg'].append(precision_deg)
    
    # Create figure
    fig, ax = plt.subplots(figsize=(10, 7))
    
    if not precision_data:
        ax.text(0.5, 0.5, f"No data found for spin a={spin_a:.2f}, Tpl={tpl_val:.2f}\nand metric {precision_metric}",
                ha='center', va='center', fontsize=14, transform=ax.transAxes)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        return fig
    
    # Get unique m2 values and create colormap
    all_m2_values_inf = sorted(set(m2 for m2, _ in precision_data.keys()))
    colors_inf = plt.cm.tab20(np.linspace(0, 1, len(all_m2_values_inf)))
    m2_to_color_inf = {m2: colors_inf[idx] for idx, m2 in enumerate(all_m2_values_inf)}
    
    # Plot measurement precision vs m1
    for (m2, run_type) in sorted(precision_data.keys()):
        if m2_filter != 'All' and m2 != float(m2_filter.replace('m2 = ', '')):
            continue
        
        m1_vals = np.array(precision_data[(m2, run_type)]['m1'])
        precision_orig = np.array(precision_data[(m2, run_type)]['precision_orig'])
        precision_deg = np.array(precision_data[(m2, run_type)]['precision_deg'])
        
        sort_idx = np.argsort(m1_vals)
        m1_sorted = m1_vals[sort_idx]
        precision_orig_sorted = precision_orig[sort_idx]
        precision_deg_sorted = precision_deg[sort_idx]
        
        color = m2_to_color_inf[m2]
        
        ax.plot(m1_sorted, precision_orig_sorted, 'o-', color=color,
                markersize=7, linewidth=1.5, label=f'{m2:.0f}', alpha=0.7)
        ax.plot(m1_sorted, precision_deg_sorted, 's--', color=color,
                markersize=6, linewidth=1.5, alpha=0.5)
        
        for i in range(len(m1_sorted)):
            ax.annotate('', xy=(m1_sorted[i], precision_deg_sorted[i]),
                       xytext=(m1_sorted[i], precision_orig_sorted[i]),
                       arrowprops=dict(arrowstyle='->', color=color,
                                     lw=1.5, alpha=0.6))
    
    ax.set_xlabel(r'Primary mass $m_1 [M_\odot]$', fontsize=14)
    ax.set_ylabel(ylabel_map.get(precision_metric, precision_metric), fontsize=14)
    ax.set_xscale('log')
    ax.set_yscale('log')
    ax.grid(True, alpha=0.3)
    
    # First legend for m2 values
    leg1 = ax.legend(loc='upper center', ncols=4, frameon=True, 
                      title=r'Secondary mass $m_2 [M_\odot]$')
    ax.add_artist(leg1)
    
    # Second legend for line styles
    legend_elements = [
        Line2D([0], [0], marker='o', label='Current sensitivity',
               markerfacecolor='gray', markersize=7, linestyle='-', color='gray'),
        Line2D([0], [0], marker='s', label=f'Degraded by d={degradation:.2f}',
               markerfacecolor='gray', markersize=6, linestyle='--', color='gray')
    ]
    leg2 = ax.legend(handles=legend_elements, loc='lower right', frameon=True)
    ax.add_artist(leg2)
    
    plt.tight_layout()
    return fig


def load_powerlaw_data():
    """
    Load powerlaw inference data from production_inference_* directories.
    Returns (config_data, styles) used by plot_powerlaw_constraints.
    """
    from matplotlib.patches import Patch

    snr_thresh = 30.0
    nr_re = re.compile(r"_nr_(-?\d+(?:\.\d+)?)$")

    # Glob patterns for T=4.5 configurations only
    file_patterns = [
        os.path.join(PIPELINE_DIR, 'production_inference_m1=125000.0_m2=12.5_a=0.99_e_f=0_T=4.5_z=0.25_nr_*/inference.h5'),
        os.path.join(PIPELINE_DIR, 'production_inference_m1=1500000.0_m2=150_a=0.99_e_f=0_T=4.5_z=0.5_nr_*/inference.h5'),
    ]

    inference_files = []
    for pat in file_patterns:
        inference_files.extend(sorted(glob.glob(pat)))

    pw_metadata = {}
    pw_precision = {}

    for inf_file in inference_files:
        parent_dir = os.path.basename(os.path.dirname(inf_file))
        m = nr_re.search(parent_dir)
        if not m:
            continue
        nr = float(m.group(1))

        with h5py.File(inf_file, 'r') as f:
            run_type = 'circular'
            if run_type not in f:
                continue
            rg = f[run_type]

            m1 = float(np.round(rg['m1'][()], 5))
            m2 = float(np.round(rg['m2'][()], 5))
            z  = float(rg['redshift'][()])
            T_val = float(np.round(rg['Tpl'][()], 5))
            source_key = (m1, m2, z, T_val, nr)

            pw_metadata[source_key] = {
                'snr': rg['snr'][()],
            }

            detector_precision = rg['detector_measurement_precision'][()] / 0.82
            param_names = np.array(rg['param_names'][()], dtype=str).tolist()

            pw_precision[source_key] = {}
            for ii, name in enumerate(param_names):
                if name not in ('M', 'mu', 'e0', 'dist', 'a'):
                    pw_precision[source_key]['absolute_precision_' + name] = detector_precision[:, ii]

    # Group by (m1, m2, z, T) config
    config_data = {}
    for key in pw_metadata:
        m1, m2, z, T_val, nr = key
        config = (m1, m2, z, T_val)

        if key not in pw_precision:
            continue

        snr = np.asarray(pw_metadata[key]['snr'])
        mask = snr > snr_thresh
        if not np.any(mask):
            continue

        if config not in config_data:
            config_data[config] = {'nr': [], 'median_absA': [], 'p16_absA': [], 'p84_absA': []}

        config_data[config]['nr'].append(nr)

        if 'absolute_precision_A' in pw_precision[key]:
            absA = np.asarray(pw_precision[key]['absolute_precision_A'])
            vals = absA[mask]
            med = np.median(vals)
            p16, p84 = np.percentile(vals, [16, 84])
            config_data[config]['median_absA'].append(med)
            config_data[config]['p16_absA'].append(p16)
            config_data[config]['p84_absA'].append(p84)
        else:
            config_data[config]['median_absA'].append(np.nan)
            config_data[config]['p16_absA'].append(np.nan)
            config_data[config]['p84_absA'].append(np.nan)

    # Build color/style mapping
    unique_systems = sorted(set((c[0], c[1], c[3]) for c in config_data))
    mass_pair_colors = {}
    for m1, m2, T_val in unique_systems:
        if (m1, m2) not in mass_pair_colors:
            mass_pair_colors[(m1, m2)] = '#ff7f0e' if m1 <= 200000 else 'C0'
    styles = {}
    for m1, m2, T_val in unique_systems:
        styles[(m1, m2, T_val)] = {'color': mass_pair_colors[(m1, m2)], 'linestyle': '-', 'alpha': 1.0}

    return config_data, styles


# Load powerlaw data at startup
try:
    _pw_config_data, _pw_styles = load_powerlaw_data()
    POWERLAW_LOADED = len(_pw_config_data) > 0
    if POWERLAW_LOADED:
        print(f"Loaded powerlaw data for {len(_pw_config_data)} configurations")
    else:
        print("No powerlaw data found")
except Exception as e:
    print(f"Could not load powerlaw data: {e}")
    POWERLAW_LOADED = False
    _pw_config_data = {}
    _pw_styles = {}


def get_phi_n(pn_order, m1, m2, M, nu, chi_1, chi_2):
    """Post-Newtonian phasing coefficient phi_n (from literature expressions)."""
    gamma_E = 0.57721566490153286060
    delta = (m1 - m2) / M
    chi_S = (chi_1 + chi_2) / 2
    chi_A = (chi_1 - chi_2) / 2
    if int(2 * pn_order) == 2:
        return 3715 / 756 + 55 * nu / 9
    if int(2 * pn_order) == 3:
        return -16 * np.pi + 113 * delta * chi_A / 3 + (113 / 3 - 76 * nu / 3) * chi_S
    if int(2 * pn_order) == 4:
        return (15293365 / 508032 + 27145 * nu / 504 + 3085 * nu**2 / 72
                + (-405 / 8 + 200 * nu) * chi_A**2 - 405 * delta * chi_A * chi_S / 4
                + (-405 / 8 + 5 * nu / 2) * chi_S**2)
    if int(2 * pn_order) == 5:
        return (38645 * np.pi / 756 - 65 * np.pi * nu / 9
                + (-732985 / 2268 - 140 * nu / 9) * delta * chi_A
                + (-732985 / 2268 + 24260 * nu / 81 + 340 * nu**2 / 9) * chi_S)
    if int(2 * pn_order) == 6:
        return (11583231236531 / 4694215680 - 6848 * np.log(4) / 21 - 640 * np.pi**2 / 3
                + 6848 * gamma_E / 21 + (-15737765635 / 3048192 + 2255 * np.pi**2 / 12) * nu
                + 76055 * nu**2 / 1728 - 127825 * nu**3 / 1296 + 2270 * np.pi * delta * chi_A / 3
                + (2270 * np.pi / 3 - 520 * np.pi * nu) * chi_S
                + (75515 / 288 - 547945 * nu / 504 - 8455 * nu**2 / 24) * chi_A**2
                + (75515 / 144 - 8225 * nu / 18) * delta * chi_A * chi_S
                + (75515 / 288 - 126935 * nu / 252 + 19235 * nu**2 / 72) * chi_S**2)
    if int(2 * pn_order) == 7:
        return (77096675 * np.pi / 254016 + 378515 * np.pi * nu / 1512 - 74045 * np.pi * nu**2 / 756
                + (-25150083775 / 3048192 + 26804935 * nu / 6048 - 1985 * nu**2 / 48) * delta * chi_A
                + (-25150083775 / 3048192 + 10566655595 * nu / 762048 - 1042165 * nu**2 / 3024
                   + 5345 * nu**3 / 36) * chi_S)
    return 1.0


def get_beta_dphi_from_B(B, pn_order, M, mu, a):
    """Map power-law amplitude B to (beta, delta_phi) for the chosen PN order."""
    eta = mu * M / (mu + M)**2
    beta = -15 / 32 * 1 / (4 - pn_order) * 1 / (5 - 2 * pn_order) * B * eta**(-2 * pn_order / 5)
    delta_phi = 128 / 3 * beta * eta**(2 * pn_order / 5) / get_phi_n(pn_order, M, mu, M + mu, eta, a, 0.0)
    return beta, delta_phi


def plot_powerlaw_constraints(degradation, plot_mode='A constraints (sigma_A)'):
    """
    Plot either sigma_A constraints or |delta phi| inferred from those constraints.
    Only T=4.5 configurations. Degradation rescales precision by sqrt(d).
    """
    from matplotlib.patches import Patch

    fig, ax = plt.subplots(figsize=(10, 7))

    if not POWERLAW_LOADED:
        ax.text(0.5, 0.5,
                'No powerlaw data found.\nEnsure production_inference_*_nr_*/inference.h5 files exist.',
                ha='center', va='center', fontsize=14, transform=ax.transAxes)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        return fig

    has_data = False
    is_delta_phi = (plot_mode == 'Phase shift (|delta phi|)')

    for config, data in sorted(_pw_config_data.items()):
        m1, m2, z, T_val = config
        if T_val != 4.5:
            continue

        nr_vals     = np.array(data['nr'])
        median_absA = np.array(data['median_absA'])
        p16_absA    = np.array(data['p16_absA'])
        p84_absA    = np.array(data['p84_absA'])

        # Degraded values
        deg_factor = np.sqrt(float(degradation))
        median_deg = median_absA * deg_factor
        p16_deg    = p16_absA * deg_factor
        p84_deg    = p84_absA * deg_factor

        order = np.argsort(nr_vals)
        nr_vals     = nr_vals[order]
        median_absA = median_absA[order]
        p16_absA    = p16_absA[order]
        p84_absA    = p84_absA[order]
        median_deg  = median_deg[order]
        p16_deg     = p16_deg[order]
        p84_deg     = p84_deg[order]

        # Keep range used by each view.
        if is_delta_phi:
            mask = (nr_vals >= -2) & (nr_vals <= 2)
        else:
            mask = nr_vals >= -2
        nr_vals     = nr_vals[mask]
        median_absA = median_absA[mask]
        p16_absA    = p16_absA[mask]
        p84_absA    = p84_absA[mask]
        median_deg  = median_deg[mask]
        p16_deg     = p16_deg[mask]
        p84_deg     = p84_deg[mask]

        if nr_vals.size == 0:
            continue

        style = _pw_styles[(m1, m2, T_val)]
        color = style['color']

        label_str = f'm1={m1:.0e}, m2={m2:.1f}, z={z:.2f}'

        if is_delta_phi:
            with np.errstate(divide='ignore', invalid='ignore'):
                B_orig = median_absA / (10.0**nr_vals)
                B_deg = median_deg / (10.0**nr_vals)

            x_vals = -nr_vals
            y_orig = np.array([
                np.abs(get_beta_dphi_from_B(B_orig[ii], -nr_vals[ii], m1 * (1 + z), m2 * (1 + z), 0.99)[1])
                if np.isfinite(B_orig[ii]) else np.nan
                for ii in range(len(nr_vals))
            ])
            y_deg = np.array([
                np.abs(get_beta_dphi_from_B(B_deg[ii], -nr_vals[ii], m1 * (1 + z), m2 * (1 + z), 0.99)[1])
                if np.isfinite(B_deg[ii]) else np.nan
                for ii in range(len(nr_vals))
            ])

            ax.plot(x_vals, y_orig, 'o-', color=color, markersize=7, linewidth=1.5, alpha=0.7, label=label_str)
            ax.plot(x_vals, y_deg, 's--', color=color, markersize=6, linewidth=1.5, alpha=0.5)
            for i in range(len(x_vals)):
                if np.isfinite(y_orig[i]) and np.isfinite(y_deg[i]):
                    ax.annotate('', xy=(x_vals[i], y_deg[i]),
                                xytext=(x_vals[i], y_orig[i]),
                                arrowprops=dict(arrowstyle='->', color=color, lw=1.5, alpha=0.6))
        else:
            # Original
            yerr_low = median_absA - p16_absA
            yerr_high = p84_absA - median_absA
            ax.errorbar(
                nr_vals, median_absA, yerr=[yerr_low, yerr_high],
                fmt='o-', color=color, markersize=7, linewidth=1.5,
                elinewidth=0.8, capsize=2, capthick=0.8,
                alpha=0.7, label=label_str,
            )

            # Degraded
            yerr_low_d = median_deg - p16_deg
            yerr_high_d = p84_deg - median_deg
            ax.errorbar(
                nr_vals, median_deg, yerr=[yerr_low_d, yerr_high_d],
                fmt='s--', color=color, markersize=6, linewidth=1.5,
                elinewidth=0.8, capsize=2, capthick=0.8, alpha=0.5,
            )

            # Arrows
            for i in range(len(nr_vals)):
                ax.annotate('', xy=(nr_vals[i], median_deg[i]),
                            xytext=(nr_vals[i], median_absA[i]),
                            arrowprops=dict(arrowstyle='->', color=color, lw=1.5, alpha=0.6))

        has_data = True

    if not has_data:
        ax.text(0.5, 0.5, 'No powerlaw data found for T=4.5',
                ha='center', va='center', fontsize=14, transform=ax.transAxes)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        return fig

    if is_delta_phi:
        ax.set_xlabel(r'PN order', fontsize=14)
        ax.set_ylabel(r'$|\delta \varphi|$', fontsize=14)
        ax.set_xlim(-2.2, 2.2)

        # Ground-based comparison markers (from end-of-script phase-shift figure).
        pn_array = np.array([-1.0, 0.0, 0.5, 1.0, 1.5, 2.0])
        ax.semilogy(
            pn_array,
            np.array([8e-5, 5.0, 0.2, 0.2, 0.3, 3.0]),
            '*',
            alpha=0.5,
            ms=10,
            color='red',
        )
        ax.semilogy(
            pn_array,
            np.array([1e-3, 6e-2, 1.5e-1, 1e-1, 7e-2, 0.4]),
            'D',
            alpha=0.5,
            ms=5,
            color='purple',
        )
        ax.semilogy(
            pn_array,
            np.array([5.5e-7, 0.230612, 0.0161558, 0.166536, 0.127024, 0.845096]),
            'p',
            alpha=0.5,
            ms=10,
            color='C0',
        )
    else:
        # Shaded regions for physical effects
        region_hw = 0.03
        ax.axvspan(-2 - region_hw, -2 + region_hw, alpha=0.2, color='blue', zorder=0)
        ax.axvspan(1 - region_hw, 1 + region_hw, alpha=0.2, color='orange', zorder=0)
        ax.axvspan(5.5 - region_hw, 5.5 + region_hw, alpha=0.2, color='steelblue', zorder=0)
        ax.axvspan(8 - region_hw, 8 + region_hw, alpha=0.2, color='purple', zorder=0)
        ax.set_xticks(range(-2, 9))
        ax.set_xlim(-2.5, 8.5)
        ax.minorticks_off()
        ax.set_xlabel(r'Effect power-law $n_r$', fontsize=14)
        ax.set_ylabel(r'Constraint on effect amplitude $\sigma_A$', fontsize=14)

    ax.set_yscale('log')
    ax.grid(True, alpha=0.3)

    # Legend for configurations
    if is_delta_phi:
        leg1 = ax.legend(
            loc='upper left',
            frameon=True,
            title=r'EMRI constraints: $m_1\,[M_\odot],\; m_2\,[M_\odot],\; z$'
        )
    else:
        leg1 = ax.legend(
            loc='lower left',
            frameon=True,
            title=r'$m_1\,[M_\odot],\; m_2\,[M_\odot],\; z$'
        )
    ax.add_artist(leg1)

    # Legend for line styles
    legend_elements = [
        Line2D([0], [0], marker='o', label='Current sensitivity',
               markerfacecolor='gray', markersize=7, linestyle='-', color='gray'),
        Line2D([0], [0], marker='s', label=f'Degraded by d={float(degradation):.2f}',
               markerfacecolor='gray', markersize=6, linestyle='--', color='gray'),
    ]
    leg2_loc = 'lower left' if is_delta_phi else 'lower right'
    leg2 = ax.legend(handles=legend_elements, loc=leg2_loc, frameon=True)
    ax.add_artist(leg2)

    if is_delta_phi:
        legend_ground = [
            Line2D([0], [0], marker='D', color='w', label='GWTC-3', markerfacecolor='purple', markersize=5, alpha=0.7),
            Line2D([0], [0], marker='*', color='w', label='GW230529', markerfacecolor='red', markersize=10, alpha=0.7),
            Line2D([0], [0], marker='p', color='w', label='ET GW230529', markerfacecolor='C0', markersize=10, alpha=0.7),
        ]
        leg3 = ax.legend(handles=legend_ground, loc='lower right', frameon=True, title='Ground-based constraints')
        ax.add_artist(leg3)
    else:
        # Legend for shaded effect regions
        legend_effects = [
            Patch(facecolor='blue', alpha=0.3, edgecolor='blue', label='Kerr Deviation'),
            Patch(facecolor='orange', alpha=0.3, edgecolor='orange', label='Scalar Charge'),
            Patch(facecolor='steelblue', alpha=0.3, edgecolor='steelblue', label='Dark Matter'),
            Patch(facecolor='purple', alpha=0.3, edgecolor='purple', label='Accretion Disk'),
        ]
        leg3 = ax.legend(handles=legend_effects, loc='upper right', frameon=True, title='Physical effects')
        ax.add_artist(leg3)

    plt.tight_layout()
    return fig


# ============================================================================
# Build Gradio Interface
# ============================================================================

# Create dropdown choices for SNR/redshift plot
tpl_choices = [str(t) for t in Tpl_values]
spin_choices = [str(a) for a in a_values]
m2_filter_choices = ['All'] + [f'm2 = {m2:.0f}' for m2 in sorted(m2_values)]

# Create dropdown choices for inference plot
tpl_choices_inf = [str(t) for t in Tpl_values_inf]
spin_choices_inf = [str(a) for a in a_values_inf]
m2_filter_choices_inf = ['All'] + [f'm2 = {m2:.0f}' for m2 in sorted(m2_values_inf)]
run_type_choices = ['All', 'Circular', 'Eccentric']


# Set default values
default_tpl = tpl_choices[0] if tpl_choices else "0.25"
default_spin = spin_choices[-1] if spin_choices else "0.99"
default_tpl_inf = tpl_choices_inf[0] if tpl_choices_inf else "0.25"
default_spin_inf = spin_choices_inf[-1] if spin_choices_inf else "0.99"

with gr.Blocks(title="EMRI Degradation Analysis", theme=gr.themes.Soft()) as demo:
    gr.Markdown("""
    ## Quantifying the Scientific Potential of Intermediate and Extreme Mass Ratio Inspirals with the LISA
    
    Interactive visualization showing science reach of Intermediate and Extreme Mass Ratio Inspiral (IMRI/EMRI), key sources of gravitational waves from the Laser Interferometer Space Antenna (LISA).
    You can investigate how the detector degradation of LISA affects the science reach of IMRI/EMRI sources, in terms of both redshift reach and measurement precision of source parameters.
    If you use these results please cite our work as explained in the [GitHub repository](https://github.com/lorenzsp/EMRI-FoM) and the [Paper arXiv:2603.17072](https://arxiv.org/abs/2603.17072).
    """)
    
    with gr.Tabs():
        # Tab 1: Redshift Reach
        with gr.TabItem("🔭 Redshift Reach"):
            gr.Markdown("""
            ### LISA Redshift Horizon vs Primary Mass
            
            Shows the maximum redshift at which EMRIs can be detected with a given SNR threshold.
            Includes overlay of electromagnetic observations (QPE, AGN, Quasars, TDEs) for comparison.
            
            **Degradation Model**: Sₙ(f) → d × Sₙ(f), which translates to SNR_degraded = SNR_original / √d
            """)
            
            with gr.Row():
                tpl_dropdown_z = gr.Dropdown(
                    choices=tpl_choices,
                    value=default_tpl,
                    label="Mission Lifetime Tpl (years)"
                )
                spin_dropdown_z = gr.Dropdown(
                    choices=spin_choices,
                    value=spin_choices[-1] if spin_choices else "0.99",
                    label="Spin (a)"
                )
                m2_dropdown_z = gr.Dropdown(
                    choices=m2_filter_choices,
                    value='All',
                    label="Secondary Mass Filter"
                )
            
            with gr.Row():
                snr_slider_z = gr.Slider(
                    minimum=5,
                    maximum=100,
                    step=5,
                    value=30,
                    label="SNR Threshold"
                )
                degradation_slider_z = gr.Slider(
                    minimum=0.5,
                    maximum=3.0,
                    step=0.25,
                    value=1.0,
                    label="Degradation Factor (d)"
                )
                show_em_checkbox = gr.Checkbox(
                    value=True,
                    label="Show EM Observations"
                )
            
            # Generate initial plot with default values
            initial_plot_z = plot_redshift_at_snr(
                default_tpl, default_spin, 30, 1.0, 'All', True
            )
            
            plot_output_z = gr.Plot(label="Redshift Reach Plot", value=initial_plot_z)
            
            # Connect inputs to output
            inputs_z = [tpl_dropdown_z, spin_dropdown_z, snr_slider_z, 
                        degradation_slider_z, m2_dropdown_z, show_em_checkbox]
            
            for inp in inputs_z:
                inp.change(
                    fn=plot_redshift_at_snr,
                    inputs=inputs_z,
                    outputs=plot_output_z
                )
        
        # Tab 2: Measurement Precision
        with gr.TabItem("📐 Measurement Precision"):
            gr.Markdown("""
            ### Parameter Estimation Precision vs Primary Mass
            
            Shows how well LISA can measure EMRI source parameters using Fisher matrix analysis.
            Degradation increases measurement uncertainties as: σ_degraded = σ_original × √d
            
            **Available metrics**:
            - Mass precision (source or detector frame)
            - Distance precision
            - Spin precision
            - Eccentricity precision (eccentric orbits only)
            """)
            
            with gr.Row():
                spin_dropdown_p = gr.Dropdown(
                    choices=spin_choices_inf,
                    value=spin_choices_inf[-1] if spin_choices_inf else "0.99",
                    label="Spin (a)"
                )
                tpl_dropdown_p = gr.Dropdown(
                    choices=tpl_choices_inf,
                    value=tpl_choices_inf[0] if tpl_choices_inf else "0.25",
                    label="Mission Lifetime Tpl (years)"
                )
                m2_dropdown_p = gr.Dropdown(
                    choices=m2_filter_choices_inf,
                    value='All',
                    label="Secondary Mass Filter"
                )
            
            with gr.Row():
                run_type_dropdown = gr.Dropdown(
                    choices=run_type_choices,
                    value='Circular',
                    label="Orbit Type"
                )
                precision_metric_dropdown = gr.Dropdown(
                    choices=[label for label, _ in precision_metric_choices],
                    value='Relative m1 (source)',
                    label="Precision Metric"
                )
                degradation_slider_p = gr.Slider(
                    minimum=0.5,
                    maximum=3.0,
                    step=0.25,
                    value=1.0,
                    label="Degradation Factor (d)"
                )
            
            # Map display names to metric keys
            metric_name_to_key = {label: key for label, key in precision_metric_choices}
            
            # Generate initial plot with default values
            initial_plot_p = plot_measurement_precision(
                default_spin_inf, default_tpl_inf, 'All', 'Circular', 'relative_precision_m1', 1.0
            )
            
            plot_output_p = gr.Plot(label="Measurement Precision Plot", value=initial_plot_p)
            
            def plot_precision_wrapper(spin_a, tpl_val, m2_filter, run_type, metric_name, degradation):
                metric_key = metric_name_to_key.get(metric_name, 'relative_precision_m1')
                return plot_measurement_precision(spin_a, tpl_val, m2_filter, run_type, metric_key, degradation)
            
            inputs_p = [spin_dropdown_p, tpl_dropdown_p, m2_dropdown_p,
                        run_type_dropdown, precision_metric_dropdown, degradation_slider_p]
            
            for inp in inputs_p:
                inp.change(
                    fn=plot_precision_wrapper,
                    inputs=inputs_p,
                    outputs=plot_output_p
                )

        # Tab 3: Powerlaw Constraints
        with gr.TabItem("📊 Beyond vacuum Constraints"):
            gr.Markdown(r"""
            ### Powerlaw Constraints and Phase-Shift Mapping 

            Choose whether to display constraints on effect amplitude $\sigma_A$ vs $n_r$,
            or the mapped phase shift $|\delta \varphi|$ vs PN order.
            Degradation increases uncertainties as $\propto \sqrt{d}$.
            """)

            with gr.Row():
                plot_mode_dropdown_pw = gr.Dropdown(
                    choices=['A constraints (sigma_A)', 'Phase shift (|delta phi|)'],
                    value='A constraints (sigma_A)',
                    label='Plot Mode'
                )
                degradation_slider_pw = gr.Slider(
                    minimum=0.5,
                    maximum=3.0,
                    step=0.25,
                    value=1.0,
                    label="Degradation Factor (d)"
                )

            def plot_powerlaw_wrapper(plot_mode, degradation):
                return plot_powerlaw_constraints(degradation, plot_mode)

            initial_plot_pw = plot_powerlaw_wrapper('A constraints (sigma_A)', 1.0)
            plot_output_pw = gr.Plot(label="Powerlaw Constraints Plot", value=initial_plot_pw)

            plot_mode_dropdown_pw.change(
                fn=plot_powerlaw_wrapper,
                inputs=[plot_mode_dropdown_pw, degradation_slider_pw],
                outputs=plot_output_pw
            )

            degradation_slider_pw.change(
                fn=plot_powerlaw_wrapper,
                inputs=[plot_mode_dropdown_pw, degradation_slider_pw],
                outputs=plot_output_pw
            )

if __name__ == "__main__":
    # Launch with share=True creates a temporary public URL (72 hours)
    # For permanent hosting, deploy to Hugging Face Spaces or a cloud server
    demo.launch(share=True)