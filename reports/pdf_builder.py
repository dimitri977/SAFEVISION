# ============================================================
#  SafeVision — reports/pdf_builder.py
#  Constructeur PDF bas-niveau (ReportLab)
# ============================================================
import os
from datetime import datetime

class PDFBuilder:
    """Construit des PDF avec ReportLab."""

    def __init__(self, chemin):
        self.chemin = chemin
        self.elements = []
        self._init_styles()

    def _init_styles(self):
        try:
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib import colors
            from reportlab.lib.units import cm
            self.styles    = getSampleStyleSheet()
            self.colors    = colors
            self.cm        = cm
            self.disponible = True
        except ImportError:
            self.disponible = False

    def ajouter_titre(self, texte, niveau=1):
        if not self.disponible: return
        from reportlab.platypus import Paragraph
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib import colors
        tailles = {1: 18, 2: 14, 3: 12}
        style = ParagraphStyle(f"titre{niveau}",
            fontSize=tailles.get(niveau, 12),
            textColor=colors.HexColor("#f59e0b"),
            spaceAfter=8, spaceBefore=12, fontName="Helvetica-Bold")
        self.elements.append(Paragraph(texte, style))

    def ajouter_paragraphe(self, texte):
        if not self.disponible: return
        from reportlab.platypus import Paragraph
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib import colors
        style = ParagraphStyle("para",
            fontSize=10, textColor=colors.HexColor("#1e293b"),  # lisible sur page blanche
            spaceAfter=6, fontName="Helvetica")
        self.elements.append(Paragraph(texte, style))

    def ajouter_tableau(self, entetes, donnees, largeurs=None):
        if not self.disponible: return
        from reportlab.platypus import Table, TableStyle
        from reportlab.lib import colors
        data = [entetes] + donnees
        t = Table(data, colWidths=largeurs)
        t.setStyle(TableStyle([
            ("BACKGROUND",   (0, 0), (-1, 0), colors.HexColor("#0f1217")),
            ("TEXTCOLOR",    (0, 0), (-1, 0), colors.HexColor("#f59e0b")),
            ("FONTNAME",     (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",     (0, 0), (-1, 0), 9),
            ("BACKGROUND",   (0, 1), (-1, -1), colors.HexColor("#0a0c0f")),
            ("TEXTCOLOR",    (0, 1), (-1, -1), colors.HexColor("#94a3b8")),
            ("FONTSIZE",     (0, 1), (-1, -1), 9),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),
             [colors.HexColor("#0a0c0f"), colors.HexColor("#0f1217")]),
            ("GRID",         (0, 0), (-1, -1), 0.5, colors.HexColor("#1e2d3d")),
            ("TOPPADDING",   (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING",(0, 0), (-1, -1), 6),
        ]))
        self.elements.append(t)

    def ajouter_saut(self):
        if not self.disponible: return
        from reportlab.platypus import Spacer
        self.elements.append(Spacer(1, 0.4 * self.cm))

    def generer(self):
        if not self.disponible:
            print("⚠ ReportLab non disponible — pip install reportlab")
            return False
        try:
            from reportlab.platypus import SimpleDocTemplate
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4
            doc = SimpleDocTemplate(
                self.chemin,
                pagesize=A4,
                leftMargin=1.5*self.cm, rightMargin=1.5*self.cm,
                topMargin=1.5*self.cm,  bottomMargin=1.5*self.cm)
            doc.build(self.elements)
            print(f"✅ PDF généré : {self.chemin}")
            return True
        except Exception as e:
            print(f"❌ Erreur PDF : {e}")
            return False