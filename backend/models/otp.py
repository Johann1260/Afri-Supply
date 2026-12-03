from pydantic import BaseModel
from typing import Optional

class OTPSend(BaseModel):
    purpose: str  # verify_email, login_2fa, order_confirm (change_email/reset_password : flux dédiés)
    channel: str = "email"  # email, sms, whatsapp — la cible est toujours celle du compte

class OTPVerify(BaseModel):
    purpose: str
    code: str
    target: Optional[str] = None

class EmailChangeRequest(BaseModel):
    new_email: str
    otp_code: str  # OTP sent to OLD email