from pydantic import BaseModel, EmailStr, ConfigDict, Field
from typing import Optional, Literal
from datetime import datetime

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    company_name: Optional[str]=None
    phone: str = Field(min_length=8, max_length=20)   # vérifié par code SMS à l'inscription
    country: Optional[str]=None; city: Optional[str]=None
    user_type: Literal["buyer", "supplier"] = "buyer"
    nui: Optional[str] = Field(None, max_length=30)   # facultatif : détecte une entreprise déjà inscrite (C2.3)

class UserLogin(BaseModel):
    email: str = Field(min_length=3, max_length=254)   # email OU numéro de téléphone vérifié
    password: str

class UserUpdate(BaseModel):
    full_name: Optional[str]=None; company_name: Optional[str]=None
    phone: Optional[str]=None; city: Optional[str]=None; country: Optional[str]=None

class PasswordChange(BaseModel):
    current_password: str; new_password: str

class UserOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str; email: str; full_name: str
    company_name: Optional[str]=None; phone: Optional[str]=None
    country: Optional[str]=None; city: Optional[str]=None
    user_type: str; account_status: Optional[str]="active"
    email_verified: Optional[bool]=True; created_at: str
    phone_verified: Optional[bool]=False
    kyc_note: Optional[str]=None

class TokenOut(BaseModel):
    access_token: str; refresh_token: Optional[str]=None
    token_type: str = "bearer"; user: UserOut

class PhoneCode(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")

class PhoneResetRequest(BaseModel):
    phone: str = Field(min_length=8, max_length=20)

class PhoneResetConfirm(BaseModel):
    phone: str = Field(min_length=8, max_length=20)
    code: str = Field(pattern=r"^[0-9]{6}$")
    password: str = Field(min_length=8, max_length=128)
