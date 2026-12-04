"""Identifiants légaux camerounais : NIU (numéro d'identifiant unique, DGI) et RCCM.

Contrôles de forme seulement : la vérification réelle reste humaine (logigramme A1.3)."""
import re
from typing import Optional

# NIU : une lettre (M personne morale, P personne physique…), 12 chiffres, une lettre de contrôle
NIU_RE = re.compile(r"^[A-Z]\d{12}[A-Z]$")
# RCCM : RC/<ville>/<année>/<forme>/<numéro>, ex. RC/DLA/2019/B/1234 (variantes avec tirets acceptées)
RCCM_RE = re.compile(r"^RC[/\-]?[A-Z]{2,4}[/\-]\d{4}[/\-][A-Z][/\-]?\d{1,6}$")


def normalize_nui(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    v = re.sub(r"[\s.\-]", "", str(raw)).upper()
    return v or None


def normalize_rccm(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    return re.sub(r"\s+", "", str(raw)).upper() or None


def checklist(user) -> list[dict]:
    """Liste de contrôle du dossier fournisseur (A1.3) : contrôles automatiques + points à vérifier à la main."""
    nui, rc = normalize_nui(user.nui), normalize_rccm(user.rc_number)
    docs = list(user.company_documents or [])
    return [
        {"key": "nui_present", "label": "NIU renseigné", "auto": True, "ok": bool(nui)},
        {"key": "nui_format", "label": "NIU au bon format (lettre + 12 chiffres + lettre)", "auto": True,
         "ok": bool(nui and NIU_RE.match(nui))},
        {"key": "rccm_present", "label": "RCCM renseigné", "auto": True, "ok": bool(rc)},
        {"key": "rccm_format", "label": "RCCM au bon format (RC/VILLE/ANNÉE/FORME/NUMÉRO)", "auto": True,
         "ok": bool(rc and RCCM_RE.match(rc))},
        {"key": "documents", "label": "Pièces justificatives déposées", "auto": True, "ok": len(docs) > 0},
        {"key": "phone", "label": "Téléphone vérifié par SMS", "auto": True, "ok": bool(user.phone_verified)},
        {"key": "doc_matches_nui", "label": "L'attestation fiscale porte bien ce NIU et cette raison sociale",
         "auto": False, "ok": None},
        {"key": "doc_matches_rccm", "label": "L'extrait RCCM porte bien ce numéro et ce dirigeant", "auto": False, "ok": None},
        {"key": "doc_valid", "label": "Pièces lisibles et en cours de validité", "auto": False, "ok": None},
    ]
