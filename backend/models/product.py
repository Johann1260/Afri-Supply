from pydantic import BaseModel, ConfigDict, Field
from typing import Optional, Dict, Any, List

class ProductCreate(BaseModel):
    name: str; description: str = ""
    name_en: Optional[str]=None; description_en: Optional[str]=None
    price: float; unit: str = "unité"
    min_order_quantity: int = 1; stock_quantity: int = 0
    category_id: str; specifications: Optional[Dict[str,Any]]=None
    is_available: bool = True
    lead_time_days: int = Field(3, ge=0, le=90)   # délai d'expédition après acceptation

class ProductUpdate(BaseModel):
    name: Optional[str]=None; description: Optional[str]=None
    name_en: Optional[str]=None; description_en: Optional[str]=None
    price: Optional[float]=None; unit: Optional[str]=None
    min_order_quantity: Optional[int]=None; stock_quantity: Optional[int]=None
    category_id: Optional[str]=None; specifications: Optional[Dict[str,Any]]=None
    is_available: Optional[bool]=None
    lead_time_days: Optional[int] = Field(None, ge=0, le=90)

class ProductOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str; name: str; description: str = ""
    name_en: Optional[str]=None; description_en: Optional[str]=None
    category_id: Optional[str]=None; category_name: Optional[str]=None; category_name_en: Optional[str]=None
    supplier_id: str; supplier_name: Optional[str]=None
    supplier_company: Optional[str]=None
    supplier_vat_registered: bool = False
    price: float; unit: str; min_order_quantity: int; stock_quantity: int
    specifications: Optional[Dict[str,Any]]=None
    images: List[str] = []
    videos: List[Dict[str, Any]] = []
    is_available: bool; rating: float = 0.0; review_count: int = 0
    lead_time_days: int = 3
    price_tiers: List[Dict[str, Any]] = []
    norms: Optional[str] = None
    documents: List[str] = []
    promo_price: Optional[float] = None
    promo_starts_at: Optional[str] = None
    promo_ends_at: Optional[str] = None
    on_promo: bool = False
    effective_price: Optional[float] = None
    # Prix livré (B1.1), présent quand l'acheteur a choisi sa ville
    delivery_city: Optional[str] = None
    delivers_to_city: Optional[bool] = None
    delivery_fee: Optional[float] = None
    delivery_lead_days: Optional[int] = None
    delivered_total_moq: Optional[float] = None
    delivered_unit_price: Optional[float] = None
    is_approved: bool = False
    is_hidden: bool = False
    reject_reason: Optional[str] = None
    created_at: str

class CategoryOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str; name: str; name_en: Optional[str]=None
    icon: Optional[str]=None; description: Optional[str]=None; description_en: Optional[str]=None
    image_url: Optional[str]=None