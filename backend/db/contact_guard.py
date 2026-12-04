"""Règle absolue : acheteur et fournisseur n'échangent JAMAIS leurs coordonnées,
quel que soit le nombre de commandes passées ensemble.

La messagerie bloque déjà tout message qui en contient. Ici, on couvre les autres
textes libres qu'une partie écrit et que l'autre lit (fiche produit, boutique,
appel d'offres, devis, avis, adresse et notes de commande, suivi, litiges) :
tout téléphone, e-mail ou lien y est remplacé au moment où la valeur est
affectée à l'objet ORM, donc quel que soit le chemin d'écriture (API, admin, script).
"""
from __future__ import annotations

from sqlalchemy import event

from db import models as m
from services.bypass_service import mask_contacts

GUARDED = {
    m.Product: ("name", "name_en", "description", "description_en", "norms"),
    m.Storefront: ("headline", "headline_en", "about", "about_en", "employee_count"),
    m.Order: ("shipping_address", "notes", "reception_note", "cancel_reason", "carrier"),
    m.PaymentTransaction: ("shipping_address", "notes"),
    m.OrderTracking: ("description", "location"),
    m.Dispute: ("description",),
    m.DisputeMessage: ("content",),
    m.Review: ("comment", "supplier_reply"),
    m.SupplierRating: ("comment",),
    m.RFQ: ("product_name", "title", "description", "delivery_location", "specifications", "notes"),
    m.RFQLot: ("title", "specifications", "grade"),
    m.User: ("capacity",),
    m.ContentReport: ("details",),
    m.RFQQuestion: ("question", "answer"),
    m.Quotation: ("conditions", "notes", "admin_note"),
    m.QuotationLine: ("note",),
}


def _mask(target, value, oldvalue, initiator):
    return mask_contacts(value)


def install() -> None:
    for model, fields in GUARDED.items():
        for f in fields:
            attr = getattr(model, f)
            if not event.contains(attr, "set", _mask):
                event.listen(attr, "set", _mask, retval=True)


install()
