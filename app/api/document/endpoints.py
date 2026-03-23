from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.api.document.schemas import GetDocumentType, CreateDocumentType, UpdateDocumentType
from app.db.models import DocumentTypes
from app.dependencies import get_db

router = APIRouter()


# Document Code Starts Here

@router.get('/', response_model=GetDocumentType)
async def get_document_types(db: Session = Depends(get_db)):
    all_documents = db.query(DocumentTypes).all()

    data = {
        "all_documents": [],
        "categories": {}
    }

    for doc in all_documents:
        doc_dict = {
            "id": doc.id,
            "name": doc.type.replace('_', ' ').title()
        }
        data["all_documents"].append(doc_dict)

        if doc.category not in data["categories"]:
            data["categories"][doc.category] = []
        data["categories"][doc.category].append({
            "id": doc.id,
            "name": doc.type.replace('_', ' ').title()
        })

    return data


@router.post('/')
async def create_document_type(create: CreateDocumentType, db: Session = Depends(get_db)):
    document = DocumentTypes(**create.dict())
    db.add(document)
    db.commit()
    db.refresh(document)
    return {
        'message': "Document type created."
    }


@router.delete('/{document_id}')
async def delete_document_type(document_id: int, db: Session = Depends(get_db)):
    document_type = db.query(DocumentTypes).filter(DocumentTypes.id == document_id).first()
    if document_type is None:
        raise HTTPException(status_code=404, detail="Document ID not found")

    db.delete(document_type)
    db.commit()
    return {"message": f"Document ID - {document_id} deleted."}


@router.put('/{document_id}')
async def update_document_type(document_id: int, update_payload: UpdateDocumentType, db: Session = Depends(get_db)):
    document_type = db.query(DocumentTypes).filter(DocumentTypes.id == document_id).first()
    if document_type is None:
        raise HTTPException(status_code=404, detail="Document ID not found")
    update_query = update(DocumentTypes).where(DocumentTypes.id == document_id).values(update_payload.model_dump())
    db.execute(update_query)
    db.commit()
    return {"message": f"Document ID - {document_id} updated successfully."}
