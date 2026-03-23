from typing import Optional

from fastapi import HTTPException, status
from pydantic import BaseModel, validator


class CreatePostSchema(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    image: Optional[list[int]] = None

    @validator('title', 'description', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            return None
        return value
class CreateCommentSchema(BaseModel):
    comment: Optional[str] = None
    comment_image: Optional[list[int]] = None

    @validator('comment', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            return None
        return value
    
class ResponseModelComment(CreateCommentSchema):
    employee_id: str    
    post_id: int

class CreateReactionSchema(BaseModel):
    reactions: Optional[str] = None                #reactions is not being used for now
    likes: Optional[int] = None

    @validator('reactions', pre=True)
    def handle_empty_string(cls, value):
        if value == "":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, 
                                detail='No values are provided')
        return value
    
    @validator('reactions')
    def validate_reactions(cls, value):
        if any(char.isalnum() for char in value):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, 
                                detail='alphabets and numbers values are not allowed')
        return value

class ResponseModelReaction(CreateReactionSchema):
    employee_id: str    
    post_id: int
