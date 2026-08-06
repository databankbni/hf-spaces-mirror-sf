"""
exporter.py — Génération Word (.docx) au format AfriAI Solutions premium.

Aucun PDF. Le PV est construit DIRECTEMENT à partir de l'objet PV (Pydantic),
sans intermédiaire Markdown, ce qui élimine toute ambiguïté de formatage.

Mise en forme :
- En-tête de page : logo miniature à gauche + bandeau bleu fin + titre à droite
- Bloc-titre intégré en première page (logo centré + titre principal)
- Bloc d'identification : tableau à étiquettes sur fond bleu clair
- Sections : titres bleus avec puce carrée + ligne décorative
- Tableaux : header bleu #372CB8, lignes alternées zébrées, bordures fines
- Pied de page : ligne fine + texte gris (signature + pagination)
- Typographie : Calibri (universellement disponible)
"""
import os
import tempfile
from datetime import datetime

from docx import Document
from docx.shared import Pt, RGBColor, Cm, Emu
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from config  import BRAND, FONT_FAMILY, get_logo_path
from schemas import PV

LOGO = get_logo_path()


# ══════════════════════════════════════════════════════════════════
# HELPERS XML BAS NIVEAU
# ══════════════════════════════════════════════════════════════════
def _set_cell_bg(cell, hex_color: str) -> None:
    """Pose une couleur de fond sur une cellule de tableau."""
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'),   'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'),  hex_color)
    tc_pr.append(shd)


def _set_cell_borders(cell, color_hex: str = "D5D8E8", size: int = 4) -> None:
    """Bordures fines uniformes sur une cellule."""
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_borders = OxmlElement('w:tcBorders')
    for edge in ('top', 'left', 'bottom', 'right'):
        b = OxmlElement(f'w:{edge}')
        b.set(qn('w:val'),   'single')
        b.set(qn('w:sz'),    str(size))
        b.set(qn('w:space'), '0')
        b.set(qn('w:color'), color_hex)
        tc_borders.append(b)
    tc_pr.append(tc_borders)


def _set_cell_margins(cell, top=80, bottom=80, left=120, right=120) -> None:
    """Padding interne d'une cellule (en twips ; 20 twips = 1pt)."""
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement('w:tcMar')
    for side, val in (('top', top), ('left', left),
                      ('bottom', bottom), ('right', right)):
        node = OxmlElement(f'w:{side}')
        node.set(qn('w:w'),    str(val))
        node.set(qn('w:type'), 'dxa')
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _add_horizontal_line(paragraph, color_hex: str = "372CB8", size: int = 12) -> None:
    """Pose une bordure inférieure colorée sous un paragraphe (ligne déco)."""
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'),   'single')
    bottom.set(qn('w:sz'),    str(size))
    bottom.set(qn('w:space'), '1')
    bottom.set(qn('w:color'), color_hex)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def _append_field(run, instruction: str, cached: str = "1") -> None:
    """Ajoute un champ Word complet (begin / instrText / separate / valeur
    en cache / end) dans un run. Le « separate » + la valeur en cache sont
    indispensables pour que les visionneuses qui ne recalculent pas les
    champs (aperçus, certains lecteurs) affichent quand même un nombre."""
    fld_begin = OxmlElement('w:fldChar')
    fld_begin.set(qn('w:fldCharType'), 'begin')
    instr = OxmlElement('w:instrText')
    instr.set(qn('xml:space'), 'preserve')
    instr.text = f' {instruction} '
    fld_sep = OxmlElement('w:fldChar')
    fld_sep.set(qn('w:fldCharType'), 'separate')
    txt = OxmlElement('w:t')
    txt.text = cached
    fld_end = OxmlElement('w:fldChar')
    fld_end.set(qn('w:fldCharType'), 'end')
    for node in (fld_begin, instr, fld_sep, txt, fld_end):
        run._r.append(node)


def _add_page_number_field(paragraph) -> None:
    """Insère le champ Word « Page X / Y »."""
    _append_field(paragraph.add_run(), 'PAGE')
    paragraph.add_run(' / ')
    _append_field(paragraph.add_run(), 'NUMPAGES')


def _set_table_borders_uniform(table, color_hex: str = "D5D8E8") -> None:
    """Pose des bordures fines uniformes sur tout un tableau."""
    tbl_pr = table._tbl.tblPr
    tbl_borders = OxmlElement('w:tblBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        b = OxmlElement(f'w:{edge}')
        b.set(qn('w:val'),   'single')
        b.set(qn('w:sz'),    '4')
        b.set(qn('w:space'), '0')
        b.set(qn('w:color'), color_hex)
        tbl_borders.append(b)
    # Remplace l'éventuel élément existant
    existing = tbl_pr.find(qn('w:tblBorders'))
    if existing is not None:
        tbl_pr.remove(existing)
    tbl_pr.append(tbl_borders)


def _set_table_fixed_layout(table) -> None:
    """
    Force un layout fixe sur le tableau : les largeurs de colonnes
    déclarées sont respectées strictement (au lieu d'être ajustées
    au contenu par Word). Indispensable pour un rendu cohérent.
    """
    tbl_pr = table._tbl.tblPr
    # Supprime l'éventuel layout existant
    existing = tbl_pr.find(qn('w:tblLayout'))
    if existing is not None:
        tbl_pr.remove(existing)
    tbl_layout = OxmlElement('w:tblLayout')
    tbl_layout.set(qn('w:type'), 'fixed')
    tbl_pr.append(tbl_layout)


def _set_column_widths_strict(table, widths_cm: list[float]) -> None:
    """
    Pose des largeurs de colonnes strictes sur la grille du tableau (`w:tblGrid`)
    ET sur chaque cellule. C'est le SEUL moyen fiable de garantir des
    largeurs respectées dans Word et LibreOffice.

    Unité interne : DXA (1 cm ≈ 567 DXA).
    """
    # 1. tblGrid (la grille structurelle du tableau)
    grid = table._tbl.find(qn('w:tblGrid'))
    if grid is None:
        # w:tblGrid doit venir APRÈS w:tblPr (ordre imposé par le schéma OOXML)
        grid = OxmlElement('w:tblGrid')
        table._tbl.tblPr.addnext(grid)
    # Reset
    for child in list(grid):
        grid.remove(child)
    for cm in widths_cm:
        col = OxmlElement('w:gridCol')
        col.set(qn('w:w'), str(int(cm * 567)))
        grid.append(col)

    # 2. Largeurs sur chaque cellule (DXA explicit)
    for row in table.rows:
        for ci, cell in enumerate(row.cells):
            if ci >= len(widths_cm):
                break
            tc_pr = cell._tc.get_or_add_tcPr()
            # Retire l'éventuelle largeur existante
            existing = tc_pr.find(qn('w:tcW'))
            if existing is not None:
                tc_pr.remove(existing)
            tc_w = OxmlElement('w:tcW')
            tc_w.set(qn('w:w'),    str(int(widths_cm[ci] * 567)))
            tc_w.set(qn('w:type'), 'dxa')
            tc_pr.append(tc_w)


def _row_cant_split(row) -> None:
    """Empêche une ligne de tableau d'être coupée sur deux pages."""
    tr_pr = row._tr.get_or_add_trPr()
    cant = OxmlElement('w:cantSplit')
    tr_pr.append(cant)


# ══════════════════════════════════════════════════════════════════
# HELPERS DE HAUT NIVEAU
# ══════════════════════════════════════════════════════════════════
def _write_cell(cell, text: str, *, bold: bool = False,
                rgb: tuple | None = None, size_pt: int = 10,
                align=WD_ALIGN_PARAGRAPH.LEFT,
                font: str = FONT_FAMILY) -> None:
    """Écrit du texte dans une cellule avec mise en forme typographique."""
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after  = Pt(0)
    run = p.add_run(str(text) if text else "—")
    run.font.name = font
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    if rgb:
        run.font.color.rgb = RGBColor(*rgb)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def _add_section_heading(doc: Document, title: str) -> None:
    """Titre de section avec puce carrée bleue + ligne décorative."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after  = Pt(6)
    p.paragraph_format.keep_with_next = True

    # Puce carrée bleue (caractère ■ U+25A0)
    bullet = p.add_run("■  ")
    bullet.font.name = FONT_FAMILY
    bullet.font.size = Pt(13)
    bullet.font.bold = True
    bullet.font.color.rgb = RGBColor(*BRAND["blue_rgb"])

    # Titre
    title_run = p.add_run(title)
    title_run.font.name = FONT_FAMILY
    title_run.font.size = Pt(13)
    title_run.font.bold = True
    title_run.font.color.rgb = RGBColor(*BRAND["blue_dark_rgb"])

    # Ligne fine décorative sous le titre
    _add_horizontal_line(p, color_hex=BRAND["blue_hex"], size=8)


def _build_data_table(doc: Document,
                      headers: list[str],
                      rows: list[list[str]],
                      col_widths_cm: list[float]) -> None:
    """
    Tableau de données stylé AfriAI :
      - header bleu #372CB8 / texte blanc bold centré
      - lignes alternées blanc / #F5F6FC (zebra)
      - bordures fines #D5D8E8
      - colonnes à largeurs fixes
    """
    n_cols = len(headers)
    if not rows:
        rows = [["—"] * n_cols]

    table = doc.add_table(rows=len(rows) + 1, cols=n_cols)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    # Largeurs strictes (tblGrid + tcW DXA)
    _set_column_widths_strict(table, col_widths_cm[:n_cols])

    _set_table_borders_uniform(table, color_hex=BRAND["border_hex"])
    _set_table_fixed_layout(table)        # largeurs strictes
    for row in table.rows:
        _row_cant_split(row)              # pas de coupe au milieu d'une ligne

    # Header
    header_row = table.rows[0]
    for ci, header_text in enumerate(headers):
        cell = header_row.cells[ci]
        _set_cell_bg(cell, BRAND["blue_hex"])
        _set_cell_margins(cell, top=120, bottom=120, left=140, right=140)
        _write_cell(
            cell, header_text,
            bold=True,
            rgb=BRAND["white"],
            size_pt=10,
            align=WD_ALIGN_PARAGRAPH.CENTER,
        )

    # Data rows (zebra)
    for ri, row_data in enumerate(rows):
        row = table.rows[ri + 1]
        is_alt = (ri % 2 == 1)
        bg = BRAND["zebra_hex"] if is_alt else "FFFFFF"
        for ci in range(n_cols):
            cell = row.cells[ci]
            _set_cell_bg(cell, bg)
            _set_cell_margins(cell, top=80, bottom=80, left=120, right=120)
            value = row_data[ci] if ci < len(row_data) else "—"
            # Centrage de la 1ère colonne uniquement si elle est numérique
            align = WD_ALIGN_PARAGRAPH.LEFT
            if ci == 0 and headers[0].lower().startswith("num"):
                align = WD_ALIGN_PARAGRAPH.CENTER
            _write_cell(cell, value, size_pt=9.5,
                        rgb=BRAND["dark"], align=align)


# ══════════════════════════════════════════════════════════════════
# EN-TÊTE & PIED DE PAGE
# ══════════════════════════════════════════════════════════════════
def _build_page_header(doc: Document) -> None:
    """En-tête : logo miniature à gauche + texte aligné à droite + ligne bleue."""
    section = doc.sections[0]
    header  = section.header

    # Premier paragraphe avec tab stop pour aligner le texte à droite
    p = header.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after  = Pt(0)

    # Tab stop à droite (à la limite de la zone d'impression)
    usable = section.page_width - section.left_margin - section.right_margin
    tab_stops = p.paragraph_format.tab_stops
    tab_stops.add_tab_stop(Emu(int(usable)), WD_TAB_ALIGNMENT.RIGHT)

    # Logo (gauche) — largeur explicite pour un rendu net
    if LOGO and os.path.exists(LOGO):
        run_logo = p.add_run()
        run_logo.add_picture(LOGO, width=Cm(2.2))

    # Texte (droite, après tab)
    run_txt = p.add_run("\tAfriAI Solutions  |  Procès-Verbal de réunion")
    run_txt.font.name = FONT_FAMILY
    run_txt.font.size = Pt(8.5)
    run_txt.font.color.rgb = RGBColor(*BRAND["gray"])
    run_txt.font.italic = True

    # Ligne bleue fine sous l'en-tête
    _add_horizontal_line(p, color_hex=BRAND["blue_hex"], size=8)


def _build_page_footer(doc: Document) -> None:
    """Pied : ligne fine + signature + pagination."""
    section = doc.sections[0]
    footer  = section.footer
    p = footer.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after  = Pt(0)

    # Ligne décorative au-dessus du pied (bordure top sur le paragraphe)
    p_pr = p._p.get_or_add_pPr()
    p_bdr = OxmlElement('w:pBdr')
    top = OxmlElement('w:top')
    top.set(qn('w:val'),   'single')
    top.set(qn('w:sz'),    '6')
    top.set(qn('w:space'), '4')
    top.set(qn('w:color'), BRAND["border_hex"])
    p_bdr.append(top)
    p_pr.append(p_bdr)

    # Tab stops : centre + droite (positions en EMU, doivent être des int)
    section_width = section.page_width - section.left_margin - section.right_margin
    p.paragraph_format.tab_stops.add_tab_stop(
        Emu(int(section_width // 2)), WD_TAB_ALIGNMENT.CENTER
    )
    p.paragraph_format.tab_stops.add_tab_stop(
        Emu(int(section_width)), WD_TAB_ALIGNMENT.RIGHT
    )

    # Texte gauche : signature
    today = datetime.now().strftime("%d/%m/%Y")
    left = p.add_run(f"Édité le {today}")
    left.font.name = FONT_FAMILY
    left.font.size = Pt(8)
    left.font.color.rgb = RGBColor(*BRAND["gray"])

    # Tab → centre : tagline
    center = p.add_run("\tAfriAI Solutions · Transform data into solutions")
    center.font.name = FONT_FAMILY
    center.font.size = Pt(8)
    center.font.italic = True
    center.font.color.rgb = RGBColor(*BRAND["gray"])

    # Tab → droite : pagination
    p.add_run("\t")
    page_run_label = p.add_run("Page ")
    page_run_label.font.name = FONT_FAMILY
    page_run_label.font.size = Pt(8)
    page_run_label.font.color.rgb = RGBColor(*BRAND["gray"])
    _add_page_number_field(p)
    # Style des champs PAGE / NUMPAGES
    for r in p.runs[-3:]:
        r.font.name = FONT_FAMILY
        r.font.size = Pt(8)
        r.font.color.rgb = RGBColor(*BRAND["gray"])


# ══════════════════════════════════════════════════════════════════
# BLOC-TITRE INTÉGRÉ + IDENTIFICATION
# ══════════════════════════════════════════════════════════════════
def _build_title_block(doc: Document, pv: PV) -> None:
    """
    Bloc-titre en haut de la première page :
      - Logo centré (taille moyenne)
      - Titre principal sur deux lignes
      - Ligne déco bleue
      - Sous-titre avec n° de réunion
    """
    # Logo centré
    if LOGO and os.path.exists(LOGO):
        p_logo = doc.add_paragraph()
        p_logo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_logo.paragraph_format.space_before = Pt(0)
        p_logo.paragraph_format.space_after  = Pt(2)
        p_logo.add_run().add_picture(LOGO, width=Cm(4.5))

    # Titre principal (ligne 1)
    p_t1 = doc.add_paragraph()
    p_t1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_t1.paragraph_format.space_before = Pt(4)
    p_t1.paragraph_format.space_after  = Pt(0)
    r1 = p_t1.add_run("PROCÈS-VERBAL")
    r1.font.name = FONT_FAMILY
    r1.font.size = Pt(22)
    r1.font.bold = True
    r1.font.color.rgb = RGBColor(*BRAND["blue_rgb"])

    # Titre principal (ligne 2)
    p_t2 = doc.add_paragraph()
    p_t2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_t2.paragraph_format.space_before = Pt(0)
    p_t2.paragraph_format.space_after  = Pt(4)
    r2 = p_t2.add_run("Réunion hebdomadaire — AfriAI Solutions")
    r2.font.name = FONT_FAMILY
    r2.font.size = Pt(13)
    r2.font.color.rgb = RGBColor(*BRAND["accent_rgb"])
    r2.font.italic = True
    _add_horizontal_line(p_t2, color_hex=BRAND["blue_hex"], size=12)

    # Sous-titre avec n° de réunion
    if pv.numero_reunion and pv.numero_reunion != "—":
        p_sub = doc.add_paragraph()
        p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_sub.paragraph_format.space_before = Pt(8)
        p_sub.paragraph_format.space_after  = Pt(8)
        sr = p_sub.add_run(f"Réunion n° {pv.numero_reunion}")
        sr.font.name = FONT_FAMILY
        sr.font.size = Pt(11)
        sr.font.color.rgb = RGBColor(*BRAND["gray"])
        sr.font.bold = True


def _build_identification_block(doc: Document, pv: PV) -> None:
    """
    Tableau d'identification 2 colonnes :
      - étiquettes (col gauche) sur fond bleu clair, bleu foncé, bold
      - valeurs (col droite) sur fond blanc
    """
    fields = [
        ("Numéro de la réunion",          pv.numero_reunion),
        ("Date et heure",                 pv.date_heure),
        ("Ordre du jour",                 " · ".join(pv.ordre_du_jour) if pv.ordre_du_jour else "—"),
        ("Participants présents",         ", ".join(pv.participants_presents) if pv.participants_presents else "—"),
        ("Participants absents",          ", ".join(pv.participants_absents)  if pv.participants_absents  else "—"),
        ("Responsable du PV",             pv.responsable_pv),
    ]

    table = doc.add_table(rows=len(fields), cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _set_table_borders_uniform(table, color_hex=BRAND["border_hex"])
    _set_table_fixed_layout(table)
    _set_column_widths_strict(table, [4.8, 11.4])
    for row in table.rows:
        _row_cant_split(row)

    for i, (label, value) in enumerate(fields):
        # Cellule étiquette
        c_lbl = table.rows[i].cells[0]
        _set_cell_bg(c_lbl, BRAND["blue_light_hex"])
        _set_cell_margins(c_lbl, top=100, bottom=100, left=140, right=140)
        _write_cell(c_lbl, label,
                    bold=True,
                    rgb=BRAND["blue_dark_rgb"],
                    size_pt=10,
                    align=WD_ALIGN_PARAGRAPH.LEFT)
        # Cellule valeur
        c_val = table.rows[i].cells[1]
        _set_cell_margins(c_val, top=100, bottom=100, left=140, right=140)
        _write_cell(c_val, value,
                    bold=False,
                    rgb=BRAND["dark"],
                    size_pt=10,
                    align=WD_ALIGN_PARAGRAPH.LEFT)


# ══════════════════════════════════════════════════════════════════
# EXPORT WORD — POINT D'ENTRÉE PUBLIC
# ══════════════════════════════════════════════════════════════════
def export_word(pv: PV) -> str:
    """
    Génère le PV au format .docx à partir d'un objet PV validé.
    Retourne le chemin du fichier produit.
    """
    if pv is None:
        pv = PV().normalize()

    doc = Document()

    # Marges (style consulting compact)
    for section in doc.sections:
        section.top_margin    = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.left_margin   = Cm(2.2)
        section.right_margin  = Cm(2.2)
        section.header_distance = Cm(0.8)
        section.footer_distance = Cm(0.8)

    # Style par défaut du document : Calibri 10
    style = doc.styles['Normal']
    style.font.name = FONT_FAMILY
    style.font.size = Pt(10)
    style.font.color.rgb = RGBColor(*BRAND["dark"])

    # En-tête + pied de page
    _build_page_header(doc)
    _build_page_footer(doc)

    # 1. Bloc-titre
    _build_title_block(doc, pv)

    # 2. Bloc d'identification
    _build_identification_block(doc, pv)

    # 3. Section Bilan des activités
    _add_section_heading(doc, "Bilan des activités")
    bilan_rows = [
        [str(i + 1), b.activite, b.responsable, b.statut, b.commentaires]
        for i, b in enumerate(pv.bilan or [])
    ] or [["1", "—", "—", "—", "—"]]
    _build_data_table(
        doc,
        headers=["N°", "Activité prévue", "Responsable",
                 "Statut", "Commentaires"],
        rows=bilan_rows,
        col_widths_cm=[1.2, 5.5, 3.5, 2.5, 3.5],
    )

    # 4. Section Difficultés rencontrées
    _add_section_heading(doc, "Difficultés rencontrées")
    diff_rows = [
        [d.probleme, d.impact, d.solution]
        for d in (pv.difficultes or [])
    ] or [["—", "—", "—"]]
    _build_data_table(
        doc,
        headers=["Problème rencontré", "Impact", "Proposition de solution"],
        rows=diff_rows,
        col_widths_cm=[5.6, 4.3, 6.3],
    )

    # 5. Section Activités prévues pour la semaine à venir
    _add_section_heading(doc, "Activités prévues pour la semaine à venir")
    prev_rows = [
        [str(i + 1), a.activite, a.responsable, a.deadline, a.remarques]
        for i, a in enumerate(pv.activites_prevues or [])
    ] or [["1", "—", "—", "—", "—"]]
    _build_data_table(
        doc,
        headers=["N°", "Activité à réaliser", "Responsable",
                 "Deadline", "Remarques"],
        rows=prev_rows,
        col_widths_cm=[1.2, 5.5, 3.5, 2.5, 3.5],
    )

    # 6. Section Décisions prises
    _add_section_heading(doc, "Décisions prises lors de la réunion")
    dec_rows = [
        [d.decision, d.responsable, d.date_mise_en_oeuvre]
        for d in (pv.decisions or [])
    ] or [["—", "—", "—"]]
    _build_data_table(
        doc,
        headers=["Décision", "Responsable", "Date de mise en œuvre"],
        rows=dec_rows,
        col_widths_cm=[7.5, 4.3, 4.4],
    )

    # 7. Section Prochaine réunion
    _add_section_heading(doc, "Prochaine réunion")
    pr = pv.prochaine_reunion
    _build_data_table(
        doc,
        headers=["Date prévue", "Heure", "Lien Google Meet"],
        rows=[[pr.date, pr.heure, pr.lien]],
        col_widths_cm=[3.6, 2.4, 10.2],
    )

    # Sauvegarde
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path  = os.path.join(tempfile.gettempdir(),
                             f"PV_AfriAI_{timestamp}.docx")
    doc.save(out_path)
    return out_path
