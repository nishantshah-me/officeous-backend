from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class CreatePolicySchema(BaseModel):
    policy_text: str
    policy_type: Optional[str] = None

class UpdatePolicySchema(BaseModel):
    policy_type: Optional[str]
    policy_text: Optional[str]

class PoliciesListSchema(CreatePolicySchema):
    id: int
    created_at: datetime
    updated_at: datetime
