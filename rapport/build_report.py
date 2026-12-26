"""Génère Rapport_PFA_UrbanFlow.docx à partir de contenu/ et figures/.
    pip install python-docx pillow ; python build_report.py   puis, dans Word : Ctrl+A, F9
"""
import re, sys
from pathlib import Path
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL, WD_COLOR_INDEX, WD_LINE_SPACING
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls
from docx.shared import Cm, Pt, RGBColor, Emu
R = Path(__file__).parent; sys.path.insert(0, str(R/"contenu"))
from bibliographie import REFS
from dictionnaire import DICO
TITRE = "UrbanFlow : prévision en temps réel de la demande de taxis et VTC par quartier"
BLEU, VERT, OR, GRIS = RGBColor(0x1F,0x38,0x64), RGBColor(0x0D,0x4C,0x2D), RGBColor(0x8A,0x6A,0x33), RGBColor(0xA6,0xA6,0xA6)
NB = "\u00a0"
doc = Document(); body = doc.element.body
cited, labels, used, todos, bm = [], {"fig":{}, "tab":{}}, set(), [], [100]

# ---------------------------------------------------------------- outils XML
def el(tag, **a):
    e = OxmlElement(tag)
    for k, v in a.items(): e.set(qn("w:"+k), str(v))
    return e
def typo(t):
    t = t.replace("'", "’")
    t = re.sub(r" ([;?!»%])", NB+r"\1", t); t = re.sub(r" :", NB+":", t); t = t.replace("« ", "«"+NB)
    return re.sub(r"(?<=\d) (?=\d{3}\b)", NB, t)
def field(p, code, text="1", style=None, dirty=False):
    out = []
    for kind in ("begin", "code", "separate", "text", "end"):
        r = p.add_run()
        if style: style(r)
        if kind == "code":
            i = el("w:instrText"); i.set(qn("xml:space"), "preserve"); i.text = f" {code} "; r._r.append(i)
        elif kind == "text": r.text = text
        else: r._r.append(el("w:fldChar", fldCharType=kind))
        out.append(r)
    return out
def bookmark(first, last, name):
    bm[0] += 1
    first._r.addprevious(el("w:bookmarkStart", id=bm[0], name=name)); last._r.addnext(el("w:bookmarkEnd", id=bm[0]))
def border(p, side, sz=6, space=4):
    b = el("w:pBdr"); b.append(el("w:"+side, val="single", sz=sz, space=space, color="808080")); p._p.get_or_add_pPr().append(b)
def shade(c, fill): c._tc.get_or_add_tcPr().append(el("w:shd", val="clear", color="auto", fill=fill))

# ---------------------------------------------------------------- styles
st = doc.styles
def font(s, size, bold=None, color=None, italic=False, name="Times New Roman"):
    f = s.font; f.name = name; f.size = Pt(size); f.bold = bold; f.italic = italic
    if color is not None: f.color.rgb = color
    rp = s.element.get_or_add_rPr(); rf = rp.find(qn("w:rFonts"))
    for k in ("ascii","hAnsi","cs","eastAsia"): rf.set(qn("w:"+k), name)
    for k in ("asciiTheme","hAnsiTheme","cstheme","eastAsiaTheme"): rf.attrib.pop(qn("w:"+k), None)
def para(s, before=6, after=6, line=1.5, align=None, first=None, keep=None):
    f = s.paragraph_format; f.space_before, f.space_after, f.line_spacing = Pt(before), Pt(after), line
    if align is not None: f.alignment = align
    f.first_line_indent = Cm(first) if first is not None else None
    if keep is not None: f.keep_with_next = keep
n = st["Normal"]; font(n, 12); para(n, 0, 0, 1.0); n.paragraph_format.widow_control = True
n.element.get_or_add_rPr().append(el("w:lang", val="fr-FR"))
def new(name, base="Normal"):
    s = st.add_style(name, 1); s.base_style = st[base]; s.quick_style = True; return s
c = new("Corps"); font(c, 12); para(c, align=AL.JUSTIFY, first=0.8)
def h(name, size, color, before, after, align=None):
    s = st[name]; font(s, size, True, color); para(s, before, after, 1.15, align, None, True); s.paragraph_format.keep_together = True
h("Heading 1", 18, RGBColor(0,0,0), 0, 18, AL.CENTER); h("Heading 2", 15, BLEU, 16, 6); h("Heading 3", 13, RGBColor(0,0,0), 12, 4); h("Heading 4", 12, RGBColor(0x40,0x40,0x40), 8, 2)
s = st["Caption"]; font(s, 11, True, RGBColor(0,0,0)); para(s, 4, 10, 1.0, AL.CENTER)
s = new("Légende tableau", "Caption"); font(s, 11, True, RGBColor(0,0,0)); para(s, 10, 4, 1.0, AL.CENTER, None, True)
s = new("Figure"); para(s, 8, 2, 1.0, AL.CENTER, None, True)
s = new("Cellule"); font(s, 10.5); para(s, 2, 2, 1.0, AL.LEFT)
s = new("Code"); font(s, 9, name="Courier New"); para(s, 0, 0, 1.0, AL.LEFT); s.paragraph_format.left_indent = Cm(0.4)
s = new("Titre liminaire"); font(s, 18, True); para(s, 0, 18, 1.15, AL.CENTER, None, True)
s = new("Puce"); font(s, 12); para(s, 2, 2, 1.5, AL.JUSTIFY)
for i, (ind, b) in enumerate(((0, True), (0.6, False), (1.2, False)), 1):
    s = st.add_style(f"toc {i}", 1, True) if f"toc {i}" not in [x.name for x in st] else st[f"toc {i}"]
    s.element.set(qn("w:styleId"), f"TOC{i}"); s.base_style = st["Normal"]; font(s, 12 if i == 1 else 11, b); para(s, 4 if i == 1 else 0.5, 0.5, 1.0); s.paragraph_format.left_indent = Cm(ind)
    s.paragraph_format.tab_stops.add_tab_stop(Cm(16), 2, 1)
s = st.add_style("table of figures", 1, True); s.element.set(qn("w:styleId"), "TableofFigures"); s.base_style = st["Normal"]; font(s, 11.5); para(s, 3, 3, 1.0); s.paragraph_format.tab_stops.add_tab_stop(Cm(16), 2, 1); s.paragraph_format.right_indent = Cm(0.8)

# ---------------------------------------------------------------- numérotation
num = doc.part.numbering_part.element
def abstract(i, levels):
    a = el("w:abstractNum", abstractNumId=i); a.append(el("w:multiLevelType", val="multilevel"))
    for k, (fmt, txt, left, hang, fnt) in enumerate(levels):
        l = el("w:lvl", ilvl=k); l.append(el("w:start", val=1)); l.append(el("w:numFmt", val=fmt)); l.append(el("w:lvlText", val=txt)); l.append(el("w:lvlJc", val="left"))
        p = el("w:pPr"); p.append(el("w:ind", left=left, hanging=hang)); l.append(p)
        if fnt: rp = el("w:rPr"); rp.append(el("w:rFonts", ascii=fnt, hAnsi=fnt)); l.append(rp)
        a.append(l)
    first = num.find(qn("w:num")); first.addprevious(a) if first is not None else num.append(a)
abstract(90, [("decimal","%1.",454,454,None),("decimal","%1.%2.",624,624,None),("decimal","%1.%2.%3.",794,794,None)]); abstract(91, [("bullet","–",794,340,"Times New Roman")])
def numinst(i, abs_, restart=False):
    e = el("w:num", numId=i); e.append(el("w:abstractNumId", val=abs_))
    if restart:
        for k in range(3): o = el("w:lvlOverride", ilvl=k); o.append(el("w:startOverride", val=1)); e.append(o)
    num.append(e)
numinst(910, 91)
def setnum(p, i, lvl):
    pr = p._p.get_or_add_pPr(); e = el("w:numPr"); e.append(el("w:ilvl", val=lvl)); e.append(el("w:numId", val=i)); pr.append(e)

# ---------------------------------------------------------------- texte enrichi
TOK = re.compile(r"(\[\[.+?\]\]|\*\*.+?\*\*|`.+?`|\[@\w+\]|\{(?:fig|tab):\w+\}(?:, \{tab:\w+\})*(?: et \{tab:\w+\})?)")
def rich(p, text, size=None):
    # accord : « Le {tab:x} » / « La {fig:x} » donne « Le tableau 3 » / « La figure 2 »
    def run(t, **k):
        r = p.add_run(typo(t) if not k.get("code") else t)
        if size: r.font.size = Pt(size)
        if k.get("b"): r.bold = True
        if k.get("code"):
            r.font.name = "Courier New"; r.font.size = Pt((size or 12)-1.5); r._r.get_or_add_rPr().append(el("w:noProof"))
        if k.get("hl"): r.font.highlight_color = WD_COLOR_INDEX.YELLOW
        return r
    for t in TOK.split(text):
        if not t: continue
        if t.startswith("[["): run("["+t[2:-2]+"]", hl=True); todos.append(t[2:-2])
        elif t.startswith("**"): run(t[2:-2], b=True)
        elif t.startswith("`"): run(t[1:-1], code=True)
        elif t.startswith("[@"):
            k = t[2:-1]; REFS[k]
            if k not in cited: cited.append(k)
            run(f"[{cited.index(k)+1}]")
        elif t.startswith("{"):
            keys = re.findall(r"\{(fig|tab):(\w+)\}", t); plural = len(keys) > 1
            run(("figure" if keys[0][0] == "fig" else "tableaux" if plural else "tableau")+NB)
            for j, (kind, k) in enumerate(keys):
                if j: run(" et " if j == len(keys)-1 else ", ")
                used.add((kind, k)); field(p, f"REF n_{kind}_{k} \\h", "0")
        else: run(t)
def P(text, style="Corps"): p = doc.add_paragraph(style=style); rich(p, text); return p
def caption(kind, key, text):
    lab = "Figure" if kind == "fig" else "Tableau"
    p = doc.add_paragraph(style="Caption" if kind == "fig" else "Légende tableau")
    if key in labels[kind]: raise SystemExit("doublon "+key)
    labels[kind][key] = len(labels[kind])+1
    p.add_run(lab+NB); f = field(p, f"SEQ {lab} \\* ARABIC", str(labels[kind][key])); bookmark(f[0], f[-1], f"n_{kind}_{key}")
    p.add_run(typo(" : "+text)); return p
def table(rows, widths, size=10.5, header=True, firstbold=False):
    t = doc.add_table(rows=0, cols=len(widths)); t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
    for i, row in enumerate(rows):
        cells = t.add_row().cells; tr = t.rows[-1]._tr.get_or_add_trPr(); tr.append(el("w:cantSplit"))
        if i == 0 and header: tr.append(el("w:tblHeader"))
        for j, (c, v) in enumerate(zip(cells, row)):
            c.width = Cm(widths[j]); c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            parts = re.split(r" (?=\d\. )", v) if firstbold and j else [v]
            for q, part in enumerate(parts):
                p = c.paragraphs[0] if q == 0 else c.add_paragraph(); p.style = "Cellule"
                head = (i == 0 and header) or (firstbold and j == 0)
                rich(p, f"**{part}**" if head and part else part, size)
                if len(rows) <= 9 and i < len(rows)-1: p.paragraph_format.keep_with_next = True
                if header and j and re.fullmatch(r"[\d ,]+", v): p.alignment = AL.RIGHT
            if (i == 0 and header) or (firstbold and j == 0): shade(c, "E7E6E6")
    for k, g in enumerate(t._tbl.tblGrid.findall(qn("w:gridCol"))): g.set(qn("w:w"), str(int(widths[k]*567)))
    spacer(); return t
def spacer(pt=6):
    p = doc.add_paragraph(); p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY; p.paragraph_format.line_spacing = Pt(pt)
def figure(key, text, width):
    p = doc.add_paragraph(style="Figure"); pic = p.add_run().add_picture(str(R/"figures"/f"{key}.png"), width=Cm(width))
    if pic.height > Cm(18.5): pic.width = int(pic.width*Cm(18.5)/pic.height); pic.height = Cm(18.5)
    pic._inline.docPr.set("descr", text); caption("fig", key, text)
def planning():
    caption("tab", "planning", "Planning prévisionnel")
    mois = ["Novembre 2026", "Décembre 2026", "Janvier 2027"]
    plan = [("Étude préalable", 0, 2), ("Conception", 2, 5), ("Réalisation : pipeline et supervision", 3, 7), ("Réalisation : modèle et tableau de bord", 7, 10), ("Test et validation", 6, 12), ("Rédaction du rapport", 7, 12)]
    t = doc.add_table(rows=2+len(plan), cols=13); t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
    def put(c, v, b=False, al=AL.CENTER): p = c.paragraphs[0]; p.style = "Cellule"; p.alignment = al; r = p.add_run(typo(v)); r.bold = b; p.paragraph_format.keep_with_next = True
    a = t.cell(0,0).merge(t.cell(1,0)); put(a, "Étape / Semaine", True)
    for m in range(3): put(t.cell(0,1+4*m).merge(t.cell(0,4+4*m)), mois[m], True)
    for k in range(12): put(t.cell(1,1+k), str(k%4+1), True)
    for i, (nom, d, f) in enumerate(plan):
        put(t.cell(2+i,0), nom, False, AL.LEFT)
        for k in range(d, f): shade(t.cell(2+i,1+k), "7F7F7F")
    for r in t.rows[:-1]:
        for c in r.cells: c.paragraphs[0].paragraph_format.keep_with_next = True
    for r in t.rows:
        for k, c in enumerate(r.cells): c.width = Cm(5.2 if k == 0 else 0.9); c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    for k, g in enumerate(t._tbl.tblGrid.findall(qn("w:gridCol"))): g.set(qn("w:w"), str(int((5.2 if k == 0 else 0.9)*567)))
    spacer()
def dictionnaire():
    caption("tab", "dictionnaire", "Dictionnaire de données")
    head = ["Nom de la colonne","Type","Taille","Obli-gatoire","Défaut","Valeurs autorisées","Clé primaire","Clé étrangère","Table"]
    table([head]+[list(d) for d in DICO], [2.5,1.75,1.4,1.4,1.15,1.9,1.5,1.5,3.7], 7.5)
    P("(*) Ces deux valeurs sont documentées dans le schéma et produites par le traitement, mais elles ne font pas l'objet d'une contrainte dans la base.")

# ---------------------------------------------------------------- sections
def section(header=None, footer=False, start=None, first=False):
    s = doc.sections[0] if first else doc.add_section(WD_SECTION.NEW_PAGE)
    s.page_width, s.page_height = Cm(21), Cm(29.7)
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Cm(2.5); s.header_distance = s.footer_distance = Cm(1.25)
    s.header.is_linked_to_previous = s.footer.is_linked_to_previous = False
    old = s._sectPr.find(qn("w:pgNumType"))
    if old is not None: s._sectPr.remove(old)
    if start: s._sectPr.append(el("w:pgNumType", start=start))
    if header:
        p = s.header.paragraphs[0]; p.style = st["Normal"]; r = p.add_run(typo(header)); r.font.size = Pt(10); border(p, "bottom")
    if footer:
        p = s.footer.paragraphs[0]; p.style = st["Normal"]; border(p, "top"); p.paragraph_format.tab_stops.add_tab_stop(Cm(16), 2)
        r = p.add_run(typo("UrbanFlow : prévision de la demande de taxis et VTC")+"\t"); r.font.size = Pt(10); field(p, "PAGE", "1", lambda r: setattr(r.font, "size", Pt(10)))
    return s
def tc(p, text): # entrée de table des matières pour les pages de titre de chapitre
    for kind in ("begin","code","end"):
        r = p.add_run()
        if kind == "code": i = el("w:instrText"); i.set(qn("xml:space"),"preserve"); i.text = f' TC "{text}" \\f C \\l 1 '; r._r.append(i)
        else: r._r.append(el("w:fldChar", fldCharType=kind))
def titre_chapitre(k, titre, objectifs):
    for _ in range(5): spacer(28)
    t = doc.add_table(rows=1, cols=2); t.autofit = False; a, b = t.rows[0].cells; a.width, b.width = Cm(7), Cm(9)
    p = a.paragraphs[0]; tc(p, typo(f"Chapitre {k} : {titre}"))
    for ch, sz in (("C", 90), ("hapitre", 30)): r = p.add_run(ch); r.font.size = Pt(sz); r.bold = True; r.font.color.rgb = GRIS
    p = a.add_paragraph(); p.alignment = AL.CENTER; r = p.add_run(str(k)); r.font.size = Pt(90); r.bold = True; r.font.color.rgb = GRIS
    b.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER; p = b.paragraphs[0]; p.alignment = AL.CENTER; r = p.add_run(titre); r.bold = True; r.font.size = Pt(30)
    p._p.get_or_add_pPr().append(el("w:outlineLvl", val=0))
    for _ in range(2): spacer(28)
    p = doc.add_paragraph(); r = p.add_run("Objectifs du chapitre"); r.font.size = Pt(16); r.bold = True; r.font.color.rgb = BLEU; p.paragraph_format.space_after = Pt(8)
    p = doc.add_paragraph(); r = p.add_run(typo(objectifs)); r.font.size = Pt(15); r.italic = True; r.font.color.rgb = BLEU; p.alignment = AL.JUSTIFY; p.paragraph_format.line_spacing = 1.2

# ---------------------------------------------------------------- lecture du contenu
def rows_from(lines, i):
    rows = []
    while i < len(lines) and lines[i].startswith("|"): rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")]); i += 1
    return rows, i
def render(name, numid=None):
    L = (R/"contenu"/name).read_text(encoding="utf-8").split("\n"); i = 0; pend = None; widths = None; fiche = False; annexes = 0
    while i < len(L):
        l = L[i].rstrip()
        if not l or l.startswith(("@chapitre","@objectifs")): i += 1; continue
        m = re.match(r"(#{2,4}) (.+)", l)
        if m: p = doc.add_paragraph(typo(m[2]), style=f"Heading {len(m[1])}"); setnum(p, numid, len(m[1])-2)
        elif l.startswith("@annexe "):
            t = l[8:]; section(t.split(" :")[0], True); doc.add_paragraph(typo(t), style="Heading 1")
        elif l.startswith("@figure "):
            m = re.match(r"@figure (\w+) (.+) ([\d.]+)$", l); figure(m[1], m[2], float(m[3]))
        elif l.startswith("@tableau "): k, t = l[9:].split(" ", 1); caption("tab", k, t)
        elif l.startswith("@largeurs"): widths = [float(x) for x in l.split()[1:]]
        elif l == "@fiche": fiche = True; widths = [3.8, 12.2]
        elif l == "@planning": planning()
        elif l == "@dictionnaire": dictionnaire()
        elif l == "@relations":
            i += 1
            while L[i] != "@fin":
                t, pk, rest = L[i].split("|"); p = doc.add_paragraph(style="Puce"); p.alignment = AL.LEFT; setnum(p, 910, 0)
                p.add_run(t+" ("); r = p.add_run(pk); r.bold = True; p.add_run(", "+rest+")"+("." if L[i+1] == "@fin" else ",")); i += 1
        elif l.startswith("|"):
            rows, i = rows_from(L, i); table(rows, widths, header=not fiche, firstbold=fiche); fiche = False; continue
        elif l.startswith("- "):
            last = i+1 >= len(L) or not L[i+1].startswith("- ")
            if not l.endswith("." if last else ","): print("PUCE", name, i+1, l[:50])
            p = P(l[2:], "Puce"); setnum(p, 910, 0)
            if not last and not (i and L[i-1].startswith("- ")): p.paragraph_format.keep_with_next = True
        elif l.startswith("```"):
            i += 1; code = []
            while not L[i].startswith("```"): code.append(L[i]); i += 1
            t = doc.add_table(rows=1, cols=1); t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER; c = t.rows[0].cells[0]; shade(c, "F7F7F7"); t.rows[0]._tr.get_or_add_trPr().append(el("w:cantSplit"))
            for q, x in enumerate(code):
                p = c.paragraphs[0] if q == 0 else c.add_paragraph(); p.style = "Code"; r = p.add_run(x); r._r.get_or_add_rPr().append(el("w:noProof"))
            spacer(8)
        else:
            p = P(l)
            nx = next((x for x in L[i+1:] if x.strip()), "")
            if nx.startswith(("- ", "```")): p.paragraph_format.keep_with_next = True
        i += 1

# ================================================================ document
# --- couverture
s = section(first=True); p = doc.paragraphs[0] if doc.paragraphs else doc.add_paragraph()
def anchor(p, img, w, hgt, x, y, behind=1):
    r = p.add_run(); pic = r.add_picture(str(R/"figures"/img), width=Cm(w), height=Cm(hgt)); inl = pic._inline
    a = parse_xml(f'<wp:anchor {nsdecls("wp")} distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="{1 if behind else 5}" behindDoc="{behind}" locked="0" layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/><wp:positionH relativeFrom="page"><wp:posOffset>{Cm(x)}</wp:posOffset></wp:positionH><wp:positionV relativeFrom="page"><wp:posOffset>{Cm(y)}</wp:posOffset></wp:positionV></wp:anchor>')
    for c in list(inl): a.append(c)
    a.insert(list(a).index(a.find(qn("wp:extent")))+1, parse_xml(f'<wp:wrapNone {nsdecls("wp")}/>')); inl.getparent().replace(inl, a)
anchor(p, "couverture_fond.png", 21, 29.7, 0, 0); anchor(p, "logo_emsi.png", 8.2, 1.79, 11, 2.2, 0)
def cov(text, size, color=None, bold=False, before=0, after=4, name="Times New Roman"):
    p = doc.add_paragraph(); p.paragraph_format.left_indent = Cm(1.6); p.paragraph_format.space_before = Pt(before); p.paragraph_format.space_after = Pt(after)
    r = p.add_run(typo(text)); r.font.size = Pt(size); r.bold = bold; r.font.name = name
    if color is not None: r.font.color.rgb = color
cov("PROJET DE FIN D'ANNÉE", 15, OR, True, 120, 6); cov("5ème Année en Ingénierie Informatique et Réseaux", 13); cov("Option : IADATA", 13, VERT, True); cov("Intelligence Artificielle et Science des Données", 13, VERT, True)
cov("UrbanFlow", 38, VERT, False, 56, 6, "Georgia"); cov("Prévision en temps réel de la demande de taxis et VTC par quartier", 20, VERT, False, 0, 0, "Georgia")
cov("RÉALISÉ PAR", 10.5, OR, True, 62, 4); cov("Anas WARDI", 17, None, False, 0, 2, "Georgia"); cov("Ilham FANDI", 17, None, False, 0, 0, "Georgia")
cov("TUTEUR · ENCADRANT PÉDAGOGIQUE", 10.5, OR, True, 30, 4); cov("Nassim BOUT", 14); cov("Année universitaire : 2026 / 2027", 12, VERT, True, 90, 0)
# --- pages liminaires
section(); doc.add_paragraph("Dédicaces", style="Titre liminaire")
for t in ("À nos familles, pour leur patience, leur confiance et leur soutien tout au long de nos études.", "À nos amis et à nos camarades de promotion, pour les moments de travail et d'entraide partagés.", "Nous leur dédions ce travail."):
    p = P(t); p.alignment = AL.CENTER; p.paragraph_format.first_line_indent = Cm(0); p.runs[0].italic = True
P("[[À COMPLÉTER : dédicaces personnelles de chaque étudiant, puis supprimer cette ligne.]]").alignment = AL.CENTER
def liminaire(t): p = doc.add_paragraph(t, style="Titre liminaire"); p.paragraph_format.page_break_before = True
liminaire("Remerciements")
P("Nous adressons nos sincères remerciements à Nassim BOUT, notre encadrant pédagogique, pour son accompagnement et ses conseils pendant la réalisation de ce projet.")
P("Nous remercions également l'équipe pédagogique de l'École Marocaine des Sciences de l'Ingénieur pour les connaissances transmises au cours de notre formation, sur lesquelles ce travail s'appuie.")
P("Nous remercions enfin nos familles et nos proches pour leur soutien constant.")
liminaire("Table des matières"); field(doc.add_paragraph(), 'TOC \\o "1-3" \\f C \\h \\z', "Table à mettre à jour (F9)")
liminaire("Liste des figures"); field(doc.add_paragraph(), 'TOC \\h \\z \\c "Figure"', "Liste à mettre à jour (F9)")
liminaire("Liste des tableaux"); field(doc.add_paragraph(), 'TOC \\h \\z \\c "Tableau"', "Liste à mettre à jour (F9)")
# --- corps
section("Introduction générale", True, start=1); doc.add_paragraph("Introduction générale", style="Heading 1"); render("00_introduction.md")
for k, f in enumerate(("01_cadre.md","02_besoins.md","03_conception.md","04_realisation.md"), 1):
    txt = (R/"contenu"/f).read_text(encoding="utf-8"); titre = re.search(r"@chapitre (.+)", txt)[1]
    section(); titre_chapitre(k, titre, re.search(r"@objectifs (.+)", txt)[1])
    section(f"Chapitre {k} : {titre}", True); numinst(900+k, 90, True); render(f, 900+k)
section("Conclusion générale", True); doc.add_paragraph("Conclusion générale", style="Heading 1"); render("05_conclusion.md")
section("Bibliographie et Nétographie", True); doc.add_paragraph("Bibliographie et Nétographie", style="Heading 1")
for kind, t in (("B","Bibliographie"),("N","Nétographie")):
    p = doc.add_paragraph(); r = p.add_run(t); r.bold = True; r.font.size = Pt(14); r.font.color.rgb = BLEU; p.paragraph_format.space_before = Pt(12); p.paragraph_format.space_after = Pt(6); p.paragraph_format.keep_with_next = True
    for i, k in enumerate(cited, 1):
        if REFS[k][0] == kind:
            p = doc.add_paragraph(); p.paragraph_format.left_indent = Cm(1); p.paragraph_format.first_line_indent = Cm(-1); p.paragraph_format.space_after = Pt(6); p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.tab_stops.add_tab_stop(Cm(1)); x = REFS[k][1]; p.add_run(f"[{i}]\t"+(x.replace("'", "’") if x.startswith("http") else typo(x)).replace(" : ", NB+": "))
render("06_annexes.md")
# --- contrôles
for k in REFS:
    if k not in cited: print("REF NON CITÉE", k)
for kind in labels:
    for k in labels[kind]:
        if (kind, k) not in used: print("NON CITÉ DANS LE TEXTE", kind, k)
for kind, k in used:
    if k not in labels[kind]: print("LIEN SANS CIBLE", kind, k)
cp = doc.core_properties; cp.title = TITRE; cp.author = "Anas WARDI, Ilham FANDI"; cp.subject = "Projet de fin d'année, option IADATA"; cp.language = "fr-FR"; cp.comments = ""
doc.save(R/"Rapport_PFA_UrbanFlow.docx")
print(len(labels["fig"]), "figures,", len(labels["tab"]), "tableaux,", len(cited), "références,", len(todos), "champs à compléter")
