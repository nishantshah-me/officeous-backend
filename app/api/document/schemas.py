from typing import List, Dict

from pydantic import BaseModel


class CategoryItem(BaseModel):
    id: int
    name: str

class CreateDocumentType(BaseModel):
    category: str
    type: str
    
class GetDocumentType(BaseModel):
    all_documents: List[CategoryItem]
    categories: Dict[str, List[CategoryItem]]
    
class UpdateDocumentType(CreateDocumentType):
    pass