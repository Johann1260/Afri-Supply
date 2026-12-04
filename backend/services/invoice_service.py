"""Factures et relevés en PDF.

Facture d'une commande : vendeur (raison sociale, NIU, RCCM), acheteur, lignes, livraison.
Les prix affichés sur AfriSupply sont TTC. Si le fournisseur est assujetti à la TVA, la facture
détaille HT, TVA 19,25 % et TTC ; sinon elle l'indique (« TVA non applicable »).

Relevé de reversements : ce qui est dû et versé au fournisseur, commission détaillée.
"""
from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

VAT_RATE = Decimal("19.25")        # TVA 17,5 % + centimes additionnels communaux (10 %) = 19,25 %
PRIMARY = colors.HexColor("#034168")
LIGHT = colors.HexColor("#F0F4F8")
CENT = Decimal("1")


def _xaf(v) -> str:
    return f"{Decimal(v):,.0f} XAF".replace(",", " ")


def split_vat(ttc: Decimal) -> tuple[Decimal, Decimal]:
    """TTC → (HT, TVA), arrondis au franc."""
    ht = (ttc * 100 / (100 + VAT_RATE)).quantize(CENT, ROUND_HALF_UP)
    return ht, ttc - ht


def _styles():
    s = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=s["Title"], textColor=PRIMARY, fontSize=18),
        "h": ParagraphStyle("h", parent=s["Normal"], fontName="Helvetica-Bold", textColor=PRIMARY, fontSize=9),
        "n": ParagraphStyle("n", parent=s["Normal"], fontSize=9, leading=12),
        "small": ParagraphStyle("s", parent=s["Normal"], fontSize=7.5, textColor=colors.HexColor("#666")),
    }


def _party(st, title: str, p: dict) -> list:
    lines = [Paragraph(title, st["h"]), Paragraph(f"<b>{p.get('company_name') or p.get('full_name') or '—'}</b>", st["n"])]
    if p.get("city"):
        lines.append(Paragraph(p["city"] + (f", {p['country']}" if p.get("country") else ""), st["n"]))
    if p.get("nui"):
        lines.append(Paragraph(f"NIU : {p['nui']}", st["n"]))
    if p.get("rc_number"):
        lines.append(Paragraph(f"RCCM : {p['rc_number']}", st["n"]))
    return lines


def _table(data, widths, total_rows=1):
    t = Table(data, colWidths=widths)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PRIMARY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
        ("FONTNAME", (0, -total_rows), (-1, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, -total_rows), (-1, -1), LIGHT),
    ]))
    return t


def build_invoice(order: dict, seller: dict, buyer: dict) -> bytes:
    st = _styles()
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title=f"Facture {order['order_number']}")
    vat = bool(seller.get("vat_registered"))
    story = [Paragraph("FACTURE", st["title"]),
             Paragraph(f"N° {order['order_number']} — émise le {str(order['created_at'])[:10]}", st["n"]),
             Paragraph("Commande passée et payée sur AfriSupply (paiement séquestré jusqu'à la réception).", st["small"]),
             Spacer(1, 5 * mm)]
    parties = Table([[_party(st, "VENDEUR", seller), _party(st, "ACHETEUR", buyer)]], colWidths=[87 * mm, 87 * mm])
    parties.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [parties, Spacer(1, 6 * mm)]

    data = [["Désignation", "Qté", "Prix unit. TTC", "Total TTC"]]
    for it in order["items"]:
        data.append([Paragraph(f"{it['product_name']}" + (f" ({it['unit']})" if it.get("unit") else ""), st["n"]),
                     str(it["quantity"]), _xaf(it["price"]), _xaf(Decimal(str(it["price"])) * it["quantity"])])
    fee = Decimal(str(order.get("delivery_fee") or 0))
    if fee:
        data.append(["Livraison" + (f" — {order['shipping_city']}" if order.get("shipping_city") else ""), "", "", _xaf(fee)])
    ttc = Decimal(str(order["total"]))
    if vat:
        ht, tva = split_vat(ttc)
        data += [["", "", "Total HT", _xaf(ht)], ["", "", f"TVA {VAT_RATE} %", _xaf(tva)], ["", "", "Total TTC", _xaf(ttc)]]
        totals = 3
    else:
        data.append(["", "", "Total", _xaf(ttc)])
        totals = 1
    story.append(_table(data, [88 * mm, 16 * mm, 35 * mm, 35 * mm], totals))
    story.append(Spacer(1, 4 * mm))
    if not vat:
        story.append(Paragraph("TVA non applicable : vendeur non assujetti (déclaré sur AfriSupply).", st["small"]))
    if Decimal(str(order.get("refunded_amount") or 0)):
        story.append(Paragraph(f"Montant remboursé à l'acheteur sur cette commande : {_xaf(order['refunded_amount'])}.",
                               st["small"]))
    story.append(Paragraph("Facture établie par AfriSupply pour le compte du vendeur.", st["small"]))
    doc.build(story)
    return buf.getvalue()


def build_payout_statement(supplier: dict, rows: list[dict], period: str) -> bytes:
    """rows : [{order_number, created_at, gross, commission, net, status, paid_at}]."""
    st = _styles()
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title=f"Relevé {period}")
    status_fr = {"due": "À verser", "batched": "En cours de virement", "paid": "Versé"}
    story = [Paragraph("RELEVÉ DE REVERSEMENTS", st["title"]),
             Paragraph(f"Période : {period} — édité le {datetime.now():%d/%m/%Y}", st["n"]), Spacer(1, 4 * mm)]
    story += _party(st, "FOURNISSEUR", supplier)
    story.append(Spacer(1, 5 * mm))
    data = [["Commande", "Libérée le", "Brut", "Commission", "Net", "Statut"]]
    tot = {"gross": Decimal(0), "commission": Decimal(0), "net": Decimal(0)}
    for r in rows:
        for k in tot:
            tot[k] += Decimal(str(r[k]))
        data.append([r["order_number"], str(r["created_at"])[:10], _xaf(r["gross"]), _xaf(r["commission"]),
                     _xaf(r["net"]), status_fr.get(r["status"], r["status"])])
    data.append(["Total", "", _xaf(tot["gross"]), _xaf(tot["commission"]), _xaf(tot["net"]), ""])
    story.append(_table(data, [38 * mm, 24 * mm, 29 * mm, 29 * mm, 29 * mm, 25 * mm]))
    story.append(Spacer(1, 4 * mm))
    ht, tva = split_vat(tot["commission"])
    story.append(Paragraph(f"Commission AfriSupply de la période : {_xaf(tot['commission'])} TTC "
                           f"(HT {_xaf(ht)}, TVA {VAT_RATE} % {_xaf(tva)}).", st["small"]))
    story.append(Paragraph("La commission ne porte que sur la marchandise ; la livraison vous revient entièrement.",
                           st["small"]))
    doc.build(story)
    return buf.getvalue()
