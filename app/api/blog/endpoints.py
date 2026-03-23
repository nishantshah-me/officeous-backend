from datetime import datetime
from typing import Optional

import pytz
from fastapi import APIRouter, Depends, HTTPException, status, Query

from app.api.blog.schemas import CreatePostSchema, CreateCommentSchema, CreateReactionSchema, \
    ResponseModelReaction
from app.api.employee.endpoints import get_current_user

indian_timezone = pytz.timezone('Asia/Kolkata')
from app.dependencies import get_db
from app.db.models import Posts, PostComments, PostReactions, Employee, PostImage, EmployeeDocuments
from sqlalchemy.orm import Session
from sqlalchemy import func, ARRAY, String, or_
from app.service.s3 import S3ClientManager
from loguru import logger

router = APIRouter()

#-------------------------------------------------------------------------------------------------------
# Crud Apis for Posts 

@router.get('/posts/')
async def get_all_posts(
    limit: Optional[int] = Query(None, description="Limit the number of records returned"),
    offset: Optional[int] = Query(None, description="Offset the starting point for records"),
    current_user = Depends(get_current_user), 
    db: Session = Depends(get_db)):
    # Subquery for comment counts
    comment_counts = db.query(
        PostComments.post_id,
        func.count().label('comment_count')
        ).filter(PostComments.is_deleted == False).group_by(PostComments.post_id).subquery()

    # Subquery for reaction counts
    likes_counts = db.query(
        PostReactions.post_id,
        func.count().label('likes_count')
        ).filter(PostReactions.likes == 1).group_by(PostReactions.post_id).subquery()

    # Subquery for logged in user reaction in all post
    logged_in_user_likes = db.query(
        PostReactions.post_id,
        PostReactions.likes
        ).filter(PostReactions.employee_id == current_user[0].id, or_(PostReactions.likes == 1, PostReactions.likes == 0)).subquery()

    # Subquery for image ids
    image_lists = db.query(
        PostImage.post_id,
        func.array_agg(EmployeeDocuments.document_key).label('image_ids_document_keys')
        ).outerjoin(EmployeeDocuments, EmployeeDocuments.id == PostImage.img_id
        ).group_by(PostImage.post_id).subquery()

    # Main query
    posts_objs = db.query(
        Posts.id,
        Posts.title,
        Posts.created_at,
        Posts.description,
        Posts.employee_id,
        Employee.first_name,
        Employee.last_name,
        Employee.job_title,
        db.query(EmployeeDocuments.document_key)
            .filter( EmployeeDocuments.document_type == 'profile_picture', 
                    EmployeeDocuments.employee_id == Employee.id)
            .order_by(EmployeeDocuments.created_at.desc())
            .limit(1).label("document_key"),
        func.coalesce(comment_counts.c.comment_count, 0).label('comment_count'),
        func.coalesce(likes_counts.c.likes_count, 0).label('like_count'),
        func.coalesce(image_lists.c.image_ids_document_keys, func.cast([], ARRAY(String))).label('image_ids'),
        logged_in_user_likes.c.likes
        ).outerjoin(
        comment_counts, Posts.id == comment_counts.c.post_id
        ).outerjoin(
        likes_counts, Posts.id == likes_counts.c.post_id
        ).outerjoin(
        image_lists, Posts.id == image_lists.c.post_id
        ).outerjoin(
            logged_in_user_likes, Posts.id == logged_in_user_likes.c.post_id
        ).outerjoin(
        Employee, Employee.id == Posts.employee_id
        ).filter(Posts.is_deleted == False).order_by(Posts.created_at.desc())
    
    posts_objs = posts_objs.offset(offset).limit(limit).all()
    response_list = []
    for posts in posts_objs:
        response = {
            'logged_in_user_like': True if posts.likes == 1 else False if posts.likes == 0 else None,
            'post_id': posts.id,
            'posts_title': posts.title,
            'posts_created_at': posts.created_at,
            'posts_description': posts.description,
            'posts_uploaded_by_id': posts.employee_id,
            'posts_uploaded_by': f'{posts.first_name} {posts.last_name}', 
            'posts_uploaded_by_designation': posts.job_title,
            'posts_uploaded_by_profile_pic':S3ClientManager().fetch_presigned_url(posts.document_key) if posts.document_key else None,
            'posts_comment_count': posts.comment_count,
            'posts_like_count': posts.like_count,
            'posts_image': [S3ClientManager().fetch_presigned_url(i) for i in posts.image_ids]
        }
        response_list.append(response)
    return response_list


@router.get('/posts/{post_id}')
async def get_post_by_id(post_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    post_obj =  db.query(
            Posts.id,
            Posts.title,
            Posts.description,
            Posts.employee_id,
            Posts.created_at,
            func.jsonb_agg(func.jsonb_build_object(
                    'id', PostImage.img_id,
                    'document_key', EmployeeDocuments.document_key
                )).label('images')
            ).outerjoin(
                PostImage, Posts.id == PostImage.post_id,
            ).outerjoin(
                EmployeeDocuments, PostImage.img_id == EmployeeDocuments.id
            ).group_by(
                Posts.id
            ).filter(Posts.id == post_id, Posts.is_deleted == False).all()
    
    if len(post_obj) == 0:
        return{'message':  f'No Post exists with that Post_id = {post_id} or is deleted'}

    response_list = []
    response_dict = {}
    images = post_obj[0][5]
    images_list = []
    for image in images:
        img_dict = {
            'id': image.get('id'),
            'image_url': None if images[0].get('id') == None else S3ClientManager().fetch_presigned_url(image.get('document_key'))
        }
        images_list.append(img_dict)

    for obj in post_obj:
        data = {
            'post_id': obj.id,
            'post_title': obj.title,
            'post_description': obj.description,
            'post_employee_id': obj.employee_id,
            'post_created_at': obj.created_at,
        }
        response_list.append(data)

    response_dict.update({'data':response_list})
    if images_list[0].get('id') is not None:
        response_dict.update({'post_images': images_list})
        
    return response_dict


@router.get('/posts/employee-posts')
async def get_post_by_employee(current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    employee_id = current_user[0].id
    post_obj =  db.query(Posts).filter(Posts.employee_id == employee_id, Posts.is_deleted == False).all()
    if post_obj is None:
        return{'message':  f'No Post exists with that Employee_id = {employee_id} or post is deleted'}
    return post_obj


@router.post('/posts/')
async def create_post(create_payload: CreatePostSchema, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    employee_id = current_user[0].id
    dict_payload = {key: value for key, value in create_payload.dict().items() if value is not None}
    if len(dict_payload) == 0:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='No values provided')  
    image_exist = False 
    if 'image' in dict_payload:
        image_id_list = dict_payload.pop('image')
        image_exist = True
    try:
        blogpost_obj = Posts(**dict_payload, employee_id=employee_id)
        db.add(blogpost_obj)
        db.flush()
        if image_exist:
            for i in image_id_list:
                postimage_obj = PostImage(post_id = blogpost_obj.id, img_id = i)
                db.add(postimage_obj)
        db.commit()
        db.refresh(blogpost_obj)
        return {'message': "Posts created Successfully"}
    except Exception as e:
        logger.info(str(e))
        db.rollback()
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='Unable to create, plesae try again later')

@router.put('/posts/{post_id}')
async def update_post(post_id: int, update_payload: CreatePostSchema, 
                          current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    employee_id = current_user[0].id
    post_obj = db.query(Posts).filter(Posts.id == post_id, Posts.employee_id == employee_id, Posts.is_deleted == False).first()
    if not post_obj:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='Post does not exist with that id or the current user has not uploaded this post')
    
    set_payload = {key: value for key, value in update_payload.dict().items() if value is not None}
    if len(set_payload) == 0:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='Unable to update, plesae try again later')
    set_payload.update({"updated_at":datetime.now()})
    try:
        for field, value in set_payload.items():
            setattr(post_obj, field, value) 
            
        update_generated_presigned_urls = []
        if update_payload.image:
            for i in update_payload.image:
                post_image_obj = db.query(PostImage).filter(PostImage.post_id == post_id, PostImage.img_id == i).first()
                if post_image_obj: 
                    obj = db.query(EmployeeDocuments).filter(EmployeeDocuments.id == i).first()
                    if obj:
                        update_generated_presigned_urls.append(S3ClientManager().update_presigned_url(obj.document_key))
                else:
                    post_image_create = PostImage(post_id = post_id, img_id = i)
                    db.add(post_image_create)
        db.commit()
        db.refresh(post_obj)
        return {"message": "Post updated successfully", 'update_presigned_urls':update_generated_presigned_urls}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='Unable to update, plesae try again later')
 


@router.delete('/posts/{post_id}')
async def delete_post(post_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    current_user_id = current_user[0].id
    post_obj = db.query(Posts).filter(Posts.id == post_id, Posts.is_deleted == False).first()
    if not post_obj:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='No data found')
    if post_obj.employee_id != current_user_id:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='You cannot delete This post, not authorized')
    try:
        post_obj.is_deleted = True
        post_obj.updated_at = datetime.now()
        db.commit()
        db.refresh(post_obj)
        return{'message': 'Post Deleted Succesfully'}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='Unable to delete, plesae try again later')

@router.delete('/post/post-image/{post_id}')
async def delete_image_post(post_id: int, delete_image_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    post_obj = db.query(Posts).filter(Posts.id == post_id, Posts.is_deleted == False).first()
    if not post_obj:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='No Post found with that post_id')
    post_img_obj = db.query(PostImage).filter(PostImage.post_id == post_id, PostImage.img_id == delete_image_id).first()
    if not post_img_obj:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='No image found with that image_id and post_id')
    try:
        db.delete(post_img_obj)
        db.commit()
        employee_document_obj = db.query(EmployeeDocuments).filter(EmployeeDocuments.id == delete_image_id).first()
        employee_document_key = employee_document_obj.document_key
        db.delete(employee_document_obj)

        delete_obj = S3ClientManager().delete_obj(employee_document_key)
        db.commit()
        return {
            'msg': 'Image deleted Succesfully'
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='Unable to delete, plesae try again later')

#-------------------------------------------------------------------------------------------------------
#crud apis for comments
    
@router.get('/comments/{post_id}')
async def get_comments_by_post_id(post_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    comment_objs =  db.query(PostComments.id,
                             PostComments.comment,
                             PostComments.post_id,
                             PostComments.created_at.label('created_at'),
                             PostComments.employee_id,
                             PostComments.comment_image,
                             Employee.first_name,
                             Employee.last_name,
                             db.query(EmployeeDocuments.document_key)
                            .filter(EmployeeDocuments.document_type == 'profile_picture',
                                    EmployeeDocuments.employee_id == Employee.id)
                            .order_by(EmployeeDocuments.created_at.desc())
                            .limit(1).label("document_key")
                        ).outerjoin(Employee, PostComments.employee_id == Employee.id
                        ).filter(PostComments.post_id == post_id, PostComments.is_deleted==False).all()
    if not comment_objs:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='Comments does not exist for that post_id')
    response_list = []
    for obj in comment_objs:
        image_list = []
        if obj.comment_image is not None:
            for i in obj.comment_image:
                image_document_key = db.query(EmployeeDocuments).filter(EmployeeDocuments.id == i).first()
                image_list.append(S3ClientManager().fetch_presigned_url(image_document_key.document_key))
        data = {
            'comment_id': obj.id,
            'comment': obj.comment,
            'comment_created_at': obj.created_at,
            'post_id': obj.post_id,
            'employee_id': obj.employee_id,
            'emp_name': obj.first_name + ' ' + obj.last_name if obj.first_name and obj.last_name else None,
            'profile_pic': S3ClientManager().fetch_presigned_url(obj.document_key) if obj.document_key else None
        }
        if len(image_list) > 0:
            data.update({'comment_images': image_list})
        response_list.append(data)
    return{
        'data': response_list
    }

@router.post('/comments/{post_id}')
async def create_comment(post_id: int, create_payload: CreateCommentSchema, 
                         current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    employee_id = current_user[0].id
    post_obj = db.query(Posts).filter(Posts.id == post_id, Posts.is_deleted == False).first()
    if post_obj:
        dict_payload = {key: value for key, value in create_payload.dict().items() if value is not None}
        if len(dict_payload) == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No values are provided")
        try:
            if create_payload.comment_image:
                for i in create_payload.comment_image:
                    check_id = db.query(EmployeeDocuments).filter(EmployeeDocuments.id == i).first()
                    if check_id:
                        pass
                    else:
                        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Image id is incorrect, its not present in Employee Documens table') 
            comment_obj = PostComments(**create_payload.dict(), employee_id = employee_id, post_id = post_id)
            db.add(comment_obj)
            db.commit()
            db.refresh(comment_obj)
            return {'message': "Comment created Successfully"}
        except Exception as e:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unable to add comment, try again later")
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Post_id does not exist")
    

@router.put('/comments/{comment_id}')
async def update_comment(comment_id: int, update_payload: CreateCommentSchema, 
                          current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    employee_id = current_user[0].id
    comment_obj = db.query(PostComments).filter(PostComments.id == comment_id,
                                             PostComments.employee_id == employee_id,
                                             PostComments.is_deleted == False).first()
    if not comment_obj:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, 
                            detail= "No comment found with that id or current user has not commented it comment")
    dict_payload = {key: value for key, value in update_payload.dict().items() if value is not None}
    if len(dict_payload) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail= "No values are provided")
    try:
        dict_payload.update({'updated_at': datetime.now()})
        for field, value in dict_payload.items():
            setattr(comment_obj, field, value)
        db.commit()
        db.refresh(comment_obj)
        return{'message':'Comment updated successfuly'}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail= 'Unable to update, please try again later')
    

@router.delete('/posts/delete-comment/{comment_id}')
async def delete_comment(comment_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    current_user_id = current_user[0].id
    comment_obj = db.query(PostComments).filter(PostComments.id == comment_id, 
                                                PostComments.employee_id == current_user_id,
                                                PostComments.is_deleted==False).first()
    if not comment_obj:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail= 'No comment found with that id or current user has not commented this coomment')
    try:
        comment_obj.is_deleted = True
        comment_obj.updated_at = datetime.now()
        db.commit()
        db.refresh(comment_obj)   
        return{'message':"Comment deleted succsfully"}
    except Exception as e:
        db.rollback() 
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail= 'Unable to delete, please try again later')
    
#-------------------------------------------------------------------------------------------------------
#crud apis for Reactions
    
@router.get('/reactions/{post_id}', response_model=list[ResponseModelReaction])
async def get_reactions_by_post_id(post_id: int, current_user = Depends(get_current_user), 
                                   db: Session = Depends(get_db)):
    reaction_objs =  db.query(PostReactions).filter(PostReactions.post_id == post_id).all()
    if not reaction_objs:
        raise HTTPException(status_code = status.HTTP_400_BAD_REQUEST, detail='Reaction does not exist')
    return reaction_objs
 

@router.post('/reactions/{post_id}')
async def create_reactions(post_id: int, create_payload: CreateReactionSchema, 
                           current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    employee_id = current_user[0].id
    post_obj = db.query(Posts).filter(Posts.id == post_id, Posts.is_deleted == False).first()
    if post_obj is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Post_id does not exist")
    dict_payload = {key: value for key, value in create_payload.dict().items() if value is not None}
    if len(dict_payload) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No values are provided")
    
    employee_post_likes = db.query(PostReactions).filter(PostReactions.post_id == post_id, PostReactions.likes == 1, 
                                                         PostReactions.employee_id == employee_id).first()
    if create_payload.likes is not None and create_payload.likes != 1 or employee_post_likes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="employee has already liked that post or like value should be 1")

    try:
        comment = PostReactions(**create_payload.dict(), employee_id = employee_id, post_id = post_id)
        db.add(comment)
        db.commit()
        db.refresh(comment)
        return {'message': "Likes created Successfully"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, 
                            detail="Unable to add Likes, try again later")

@router.put('/reactions/{post_id}')
async def update_reactions(post_id: int, update_payload: CreateReactionSchema, 
                          current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    employee_id = current_user[0].id
    post_obj = db.query(Posts).filter(Posts.id == post_id, Posts.is_deleted == False).first()
    if not post_obj:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail= "No Post found with that id or post is deleted")
    dict_payload = {key: value for key, value in update_payload.dict().items() if value is not None}
    if len(dict_payload) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail= "No values are provided")
    employee_like_on_post_id_exist = db.query(PostReactions).filter(PostReactions.post_id == post_id, PostReactions.employee_id == employee_id,
                                                                    or_(PostReactions.likes == 1, PostReactions.likes == 0)).first()
    if not employee_like_on_post_id_exist:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail= "employee has not yet liked or unliked ths post")
    try:
        dict_payload.update({'updated_at': datetime.now()})
        for field, value in dict_payload.items():
            setattr(employee_like_on_post_id_exist, field, value)
        db.commit()
        db.refresh(employee_like_on_post_id_exist)
        return{'message':'like has been removed succesfully'}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail= 'Unable to update, please try again later')


@router.get('/likes/{post_id}')
async def get_employees_likes_by_post_id(post_id: int, current_user = Depends(get_current_user), db: Session = Depends(get_db)):
    post_obj = db.query(Posts).filter(Posts.id == post_id, Posts.is_deleted == False).first()
    if not post_obj:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail= "No Post found with that id or post is deleted")
    post_likes_objs = db.query(
        PostReactions.id,
        PostReactions.post_id,
        PostReactions.employee_id,
        Employee.first_name,
        Employee.last_name,
        db.query(EmployeeDocuments.document_key
        ).filter(EmployeeDocuments.employee_id == PostReactions.employee_id, 
                 EmployeeDocuments.document_type == 'profile_picture'
        ).order_by(EmployeeDocuments.created_at.desc()).limit(1).label('document_key')  
    ).outerjoin(Employee, Employee.id == PostReactions.employee_id
    ).filter(PostReactions.post_id == post_id, PostReactions.likes == 1).all()
    response_list = []
    for obj in post_likes_objs:
        data = {
            'post_id': obj.post_id,
            'employee_name': obj.first_name + ' ' + obj.last_name if obj.first_name and obj.last_name else None,
            'employee_profile_image': S3ClientManager().fetch_presigned_url(obj.document_key) if obj.document_key else None
        }
        response_list.append(data)
    
    return{
        'data': response_list
    }









