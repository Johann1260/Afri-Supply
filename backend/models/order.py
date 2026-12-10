from pydantic import BaseModel, ConfigDict, Field
from typing import Optional, List, Dict, Any

class OrderItem(BaseModel):
    product_id: str; product_name: str; product_name_en: Optional[str] = None
    quantity: int; price: float; unit: str; subtotal: float

class OrderCreate(BaseModel):
    payment_method: str = "stripe"
    notes: Optional[str]=None
    shipping_address: Optional[str]=None
    shipping_city: Optional[str]=None
    shipping_country: Optional[str]=None

class OrderOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str; order_number: str
    buyer_id: str; buyer_name: str
    supplier_id: str; supplier_name: str
    items: List[Dict[str,Any]]
    subtotal: float; delivery_fee: float = 0.0; total: float
    status: str; payment_status: str
    payment_method: Optional[str]=None
    notes: Optional[str]=None
    shipping_address: Optional[str]=None
    shipping_city: Optional[str]=None
    shipping_country: Optional[str]=None
    trade_assurance: Optional[bool]=False
    ta_status: Optional[str]=None
    created_at: str
    updated_at: Optional[str]=None
    shipped_at: Optional[str]=None
    delivered_at: Optional[str]=None
    completed_at: Optional[str]=None
    # Chaîne de commande (migration 0005)
    commission_rate: Optional[float]=None      # visibles du fournisseur seulement
    commission_amount: Optional[float]=None
    supplier_net: Optional[float]=None
    accepted_at: Optional[str]=None
    ship_by: Optional[str]=None
    carrier: Optional[str]=None
    tracking_number: Optional[str]=None
    delivery_code: Optional[str]=None          # visible de l'acheteur seulement
    delivery_proof: Optional[str]=None
    reception_status: Optional[str]=None
    reception_note: Optional[str]=None
    received_at: Optional[str]=None
    cancel_reason: Optional[str]=None
    cancelled_by: Optional[str]=None
    cancelled_at: Optional[str]=None
    refunded_amount: float = 0.0
    delivery_date: Optional[str]=None          # créneau souhaité (migration 0013)
    delivery_window: Optional[str]=None
    prepared_at: Optional[str]=None
    is_late: bool = False
    actions: List[str] = []                    # actions possibles pour le lecteur

class OrderCancel(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)

class OrderShip(BaseModel):
    carrier: str = Field(..., min_length=2, max_length=120)
    tracking_number: Optional[str] = Field(None, max_length=120)

class OrderDeliver(BaseModel):
    code: str = Field(..., pattern=r"^[0-9]{6}$")
    proof_url: Optional[str] = Field(None, max_length=500)

class OrderReceive(BaseModel):
    status: str = Field(..., pattern="^(conforming|partial|non_conforming)$")
    note: Optional[str] = Field(None, max_length=2000)

class StockoutLine(BaseModel):
    product_id: str
    available_quantity: int = Field(..., ge=0)

class OrderStockout(BaseModel):
    lines: List[StockoutLine] = Field(..., min_length=1, max_length=100)

class DeliveryFeeUpdate(BaseModel):
    delivery_fee: float

class OrderTrackingEvent(BaseModel):
    status: str; description: str
    location: Optional[str]=None