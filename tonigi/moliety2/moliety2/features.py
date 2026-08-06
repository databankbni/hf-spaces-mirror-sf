"""Molecular feature handlers used by the Gradio app."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import dimorphite_dl
from rdkit import Chem, rdBase
from rdkit.Chem import AllChem
from rdkit.Chem.Scaffolds import MurckoScaffold

from .patterns import (
    daylight_smarts_patterns,
    functional_group_patterns,
    interligand_patterns,
    rotatable_patterns,
    smartsrx_patterns,
    uni_pka_patterns,
)
from .rendering import IMAGE_SIZE, highlight_by_patterns, matching_bond_indices, mol_to_svg

GalleryResult = tuple[list[tuple[str, str]], str]
FeatureHandler = Callable[[Chem.Mol, str, float, float], GalleryResult]
FOCUSED_ATOM_HIGHLIGHT_COLOR = (0.95, 0.18, 0.18)


@dataclass(frozen=True)
class FeatureMode:
    name: str
    handler: FeatureHandler
    source: str
    needs_ph: bool = False


def _mol_from_smiles(smiles: str) -> Chem.Mol | None:
    with rdBase.BlockLogs():
        return Chem.MolFromSmiles(smiles or "")


def depict_input_smiles(smiles: str) -> str | None:
    mol = _mol_from_smiles(smiles)
    if mol is None:
        return None
    return mol_to_svg(mol, legend="Input molecule")


def _pattern_mode(
    mol: Chem.Mol,
    patterns: dict[str, Chem.Mol | None],
    not_found_message: str,
) -> GalleryResult:
    images = highlight_by_patterns(mol, patterns)
    if not images:
        return [], not_found_message
    return images, f"Found {len(images)} match(es)."


def functional_groups(mol: Chem.Mol, _smiles: str, _min_ph: float, _max_ph: float) -> GalleryResult:
    return _pattern_mode(mol, functional_group_patterns(), "No functional groups recognized.")


def interligand_moieties(mol: Chem.Mol, _smiles: str, _min_ph: float, _max_ph: float) -> GalleryResult:
    return _pattern_mode(
        mol,
        interligand_patterns(),
        "No interligand moieties recognized.",
    )


def daylight_smarts_examples(mol: Chem.Mol, _smiles: str, _min_ph: float, _max_ph: float) -> GalleryResult:
    return _pattern_mode(
        mol,
        daylight_smarts_patterns(),
        "No SMARTS examples recognized.",
    )


def smartsrx_moieties(mol: Chem.Mol, _smiles: str, _min_ph: float, _max_ph: float) -> GalleryResult:
    return _pattern_mode(
        mol,
        smartsrx_patterns(),
        "No SMARTS-RX moieties recognized.",
    )


def uni_pka_sites(mol: Chem.Mol, _smiles: str, _min_ph: float, _max_ph: float) -> GalleryResult:
    mol_with_hydrogens = Chem.AddHs(mol)
    heavy_atom_count = mol.GetNumAtoms()
    images: list[tuple[str, str]] = []

    for pattern in uni_pka_patterns():
        matches = mol_with_hydrogens.GetSubstructMatches(pattern.mol)
        if not matches:
            continue

        highlight_atoms: set[int] = set()
        highlight_bonds: set[int] = set()
        target_atoms: set[int] = set()
        for match in matches:
            heavy_atoms = {atom_idx for atom_idx in match if atom_idx < heavy_atom_count}
            highlight_atoms.update(heavy_atoms)
            highlight_bonds.update(matching_bond_indices(mol, heavy_atoms))
            target_atoms.update(
                match[idx]
                for idx in pattern.target_query_atom_indices
                if match[idx] < heavy_atom_count
            )

        atom_labels = {atom_idx: "pKa" for atom_idx in target_atoms}
        highlight_atom_colors = {
            atom_idx: FOCUSED_ATOM_HIGHLIGHT_COLOR
            for atom_idx in target_atoms
        }
        images.append(
            (
                mol_to_svg(
                    mol,
                    highlight_atoms=sorted(highlight_atoms),
                    highlight_bonds=sorted(highlight_bonds),
                    highlight_atom_colors=highlight_atom_colors,
                    legend=pattern.name,
                    atom_labels=atom_labels,
                ),
                pattern.name,
            )
        )

    if not images:
        return [], "No Uni-pKa ionizable sites recognized."
    return images, f"Found {len(images)} Uni-pKa site pattern match(es)."


def get_rotatable_bond_indices(mol: Chem.Mol) -> list[int]:
    rotatable_bonds: list[int] = []
    for bond in mol.GetBonds():
        if bond.GetBondType() != Chem.BondType.SINGLE:
            continue
        if bond.IsInRing():
            continue

        begin_atom = bond.GetBeginAtom()
        end_atom = bond.GetEndAtom()
        if begin_atom.GetAtomicNum() == 1 or end_atom.GetAtomicNum() == 1:
            continue
        if begin_atom.GetDegree() < 2 or end_atom.GetDegree() < 2:
            continue

        rotatable_bonds.append(bond.GetIdx())
    return rotatable_bonds


def rotatable_bonds(mol: Chem.Mol, _smiles: str, _min_ph: float, _max_ph: float) -> GalleryResult:
    images: list[tuple[str, str]] = []
    bond_indices = get_rotatable_bond_indices(mol)
    if bond_indices:
        images.append(
            (
                mol_to_svg(
                    mol,
                    highlight_bonds=bond_indices,
                    legend="Rotatable Bonds",
                ),
                "Local algorithm",
            )
        )

    images.extend(highlight_by_patterns(mol, rotatable_patterns()))
    if not images:
        return [], "No rotatable bonds found."
    return images, "Rotatable bonds highlighted."


def chiral_centers(mol: Chem.Mol, _smiles: str, _min_ph: float, _max_ph: float) -> GalleryResult:
    centers = Chem.FindMolChiralCenters(mol, includeUnassigned=True)
    if not centers:
        return [], "No chiral centers recognized."

    atom_labels = {idx: chirality for idx, chirality in centers}
    highlight_atoms = list(atom_labels)
    legend = "Chiral Centers: " + ", ".join(f"{idx} ({ch})" for idx, ch in centers)
    return [
        (
            mol_to_svg(
                mol,
                highlight_atoms=highlight_atoms,
                legend=legend,
                atom_labels=atom_labels,
            ),
            "Chiral centers",
        )
    ], "Chiral centers highlighted."


def stereocenters(mol: Chem.Mol, _smiles: str, _min_ph: float, _max_ph: float) -> GalleryResult:
    centers = Chem.FindPotentialStereo(mol)
    if not centers:
        return [], "No potential stereo centers found."

    highlight_atoms = [center.centeredOn for center in centers]
    atom_labels = {center.centeredOn: center.type.name for center in centers}
    return [
        (
            mol_to_svg(
                mol,
                highlight_atoms=highlight_atoms,
                legend="Potential Stereogenic Centers",
                atom_labels=atom_labels,
            ),
            "Potential Stereogenic Centers",
        )
    ], f"Found {len(centers)} potential stereogenic center(s)."


def scaffold(mol: Chem.Mol, _smiles: str, _min_ph: float, _max_ph: float) -> GalleryResult:
    scaffold_mol = MurckoScaffold.GetScaffoldForMol(mol)
    if scaffold_mol is None:
        return [], "No scaffold found."

    match = mol.GetSubstructMatch(scaffold_mol)
    if not match:
        return [], "Scaffold not found as substructure."

    return [
        (
            mol_to_svg(
                mol,
                highlight_atoms=list(match),
                highlight_bonds=matching_bond_indices(mol, match),
                legend="Murcko Scaffold",
            ),
            "Murcko Scaffold",
        )
    ], "Scaffold highlighted."


def hybridization(mol: Chem.Mol, _smiles: str, _min_ph: float, _max_ph: float) -> GalleryResult:
    atom_labels: dict[int, str] = {}
    for atom in mol.GetAtoms():
        hybridization_type = atom.GetHybridization()
        if hybridization_type != Chem.HybridizationType.UNSPECIFIED:
            atom_labels[atom.GetIdx()] = hybridization_type.name

    if not atom_labels:
        return [], "No hybridization states to display."

    return [
        (
            mol_to_svg(
                mol,
                highlight_atoms=list(atom_labels),
                legend="Hybridization States",
                atom_labels=atom_labels,
            ),
            "Hybridization States",
        )
    ], "Hybridization states highlighted."


def gasteiger_charges(mol: Chem.Mol, _smiles: str, _min_ph: float, _max_ph: float) -> GalleryResult:
    mol_with_hydrogens = Chem.AddHs(mol)
    AllChem.ComputeGasteigerCharges(mol_with_hydrogens)

    atom_labels = {
        atom.GetIdx(): f"{atom.GetDoubleProp('_GasteigerCharge'):.3f}"
        for atom in mol_with_hydrogens.GetAtoms()
    }
    if not atom_labels:
        return [], "Could not compute Gasteiger charges."

    return [
        (
            mol_to_svg(
                mol_with_hydrogens,
                highlight_atoms=list(atom_labels),
                legend="Gasteiger Charges (including H)",
                atom_labels=atom_labels,
            ),
            "Gasteiger Charges",
        )
    ], "Gasteiger charges computed and displayed (including hydrogens)."


def protonate_ph(_mol: Chem.Mol, smiles: str, min_ph: float, max_ph: float) -> GalleryResult:
    if min_ph > max_ph:
        return [], "Minimum pH must be less than or equal to maximum pH."

    try:
        protonated_smiles = dimorphite_dl.protonate_smiles(
            smiles,
            ph_min=min_ph,
            ph_max=max_ph,
            precision=1.0,
        )
    except Exception as exc:
        return [], f"Error during protonation: {exc}"

    if not protonated_smiles:
        return [], "No protonation variants found."

    images: list[tuple[str, str]] = []
    for index, variant_smiles in enumerate(protonated_smiles, start=1):
        variant_mol = _mol_from_smiles(variant_smiles)
        if variant_mol is None:
            continue

        images.append(
            (
                mol_to_svg(
                    variant_mol,
                    IMAGE_SIZE,
                    legend=f"Protonated variant {index} at pH {min_ph}-{max_ph}",
                ),
                f"Variant {index}",
            )
        )

    if not images:
        return [], "No valid protonation variants found."
    return images, f"Found {len(images)} protonation variant(s) at pH {min_ph}-{max_ph}."


FEATURE_MODES = [
    FeatureMode(
        "Functional Groups",
        functional_groups,
        "Built-in SMARTS patterns maintained in this repository.",
    ),
    FeatureMode(
        "Rotatable Bonds",
        rotatable_bonds,
        "Local rule-based implementation plus DAYLIGHT and RDKit rotatable bond SMARTS definitions.",
    ),
    FeatureMode(
        "Interligand Moieties",
        interligand_moieties,
        "SMARTS patterns from OpenBabel SMARTS_InteLigand.txt.",
    ),
    FeatureMode(
        "SMARTS-RX Moieties",
        smartsrx_moieties,
        "Kogej, T., Kannas, C., Genheden, S. et al. [SMARTS-RX](https://doi.org/10.1186/s13321-025-01136-8). J Cheminform 17, 177 (2025).",
    ),
    FeatureMode(
        "Uni-pKa Ionizable Sites",
        uni_pka_sites,
        "Uni-pKa SMARTS patterns from [10.1021/acs.jcim.1c00075](https://doi.org/10.1021/acs.jcim.1c00075) and [10.1021/jacsau.4c00271](https://doi.org/10.1021/jacsau.4c00271).",
    ),
    FeatureMode(
        "Chiral Centers",
        chiral_centers,
        "RDKit FindMolChiralCenters.",
    ),
    FeatureMode(
        "Potential Stereogenic Centers",
        stereocenters,
        "RDKit FindPotentialStereo.",
    ),
    FeatureMode(
        "DAYLIGHT SMARTS Examples",
        daylight_smarts_examples,
        "DAYLIGHT SMARTS examples.",
    ),
    FeatureMode(
        "Murcko Scaffold",
        scaffold,
        "RDKit MurckoScaffold.",
    ),
    FeatureMode(
        "Hybridization",
        hybridization,
        "RDKit atom hybridization annotations.",
    ),
    FeatureMode(
        "Gasteiger Charges",
        gasteiger_charges,
        "RDKit ComputeGasteigerCharges.",
    ),
    FeatureMode(
        "Protonation",
        protonate_ph,
        "Durrant Lab dimorphite_dl library.",
        needs_ph=True,
    ),
]
FEATURE_MODE_BY_NAME = {mode.name: mode for mode in FEATURE_MODES}


def feature_mode_source(mode: str) -> str:
    feature_mode = FEATURE_MODE_BY_NAME.get(mode)
    if feature_mode is None:
        return "Source: unknown highlight mode."
    return f"Source: {feature_mode.source}"


def process_smiles_main(
    smiles: str,
    mode: str,
    min_ph: float = 7.0,
    max_ph: float = 7.0,
) -> GalleryResult:
    mol = _mol_from_smiles(smiles)
    if mol is None:
        return [], "Invalid SMILES."

    feature_mode = FEATURE_MODE_BY_NAME.get(mode)
    if feature_mode is None:
        return [], "Invalid mode selected."

    return feature_mode.handler(mol, smiles, min_ph, max_ph)
