from datetime import datetime, timedelta
import random
from typing import Optional, Union
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.api.employee.endpoints import get_current_user, create_jwt_token, send_otp_to_email, verify_otp_value
from app.db.models import Company, CompanyGeolocation, CompanyLeaders, CompanyRule, CompanySocialAccount, Employee, EmployeeDocuments, OtpVerification, Owner, Permission, Resource, Roles, SalaryCalculationType
from app.dependencies import get_db
from app.service.email_service import EmailSender
from app.service.s3 import S3ClientManager
from .constants import HexaFoldSocialAccount
from .schemas import CompanyGeolocationListResponse, CompanyGeolocationPostSchema, CompanyGeolocationResponseSchema, CompanyGeolocationUpdateSchema, CompanyInfoSchema, CompanyInfoUpdateSchema, CompanyRolePostScehma, CompanyRulePostSchema, CompanyRuleResponseSchema, CompanyRuleSchema, CompanyRuleUpdateSchema, CompanylistResponse, CompanyPostSchema, \
    CompanyLeadersPostSchema, \
    CompanyOwnerPostSchema, CompanyOwnerLoginPayload, CreateOwnerSchema, OwnerPasswordUpdateSchema, PaginatedCompanyResponse, SendEmailOtp, SocialAccountPostSchema, SocialAccountResponseSchema, SocialAccountUpdateSchema
from app.config import settings

router = APIRouter()


@router.get("/info/{company_id}", response_model=CompanyInfoSchema)
async def get_company_info(company_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    return company


@router.get("/company_list", response_model=list[CompanylistResponse])
async def get_company_list(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    companies = db.query(Company).filter(
        or_(Company.is_deleted.is_(False), Company.is_deleted.is_(None))
    ).all()
    return companies


@router.get("/company-list", response_model=PaginatedCompanyResponse)
async def get_paginated_company_list(
    db: Session = Depends(get_db),
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(10, ge=1, description="Max number of records to return")
):
    total = db.query(Company).filter(or_(Company.is_deleted.is_(False), Company.is_deleted.is_(None))).count()
    companies = (
        db.query(Company)
        .filter(or_(Company.is_deleted.is_(False), Company.is_deleted.is_(None)))
        .order_by(Company.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": [
            {
                "id": c.id,
                "name": c.name,
                "registered_name": c.registered_name,
                "website":c.website,
                "email": c.email,
                "phone": c.phone,
                "pan": c.PAN,
                "gst": c.GST,
                "office_address":c.office_address,
                "about": c.about,
                "founding_date": c.founding_date,
                "industry_type": c.industry_type,
                "employee_count": c.employee_count,
                "no_of_employees": db.query(Employee).filter(Employee.company == c.id, Employee.is_deleted == False).count(),
                "owner_id": c.owner_id  
            }
            for c in companies
        ]
    }


@router.post('/info', response_model=CompanylistResponse)
async def post_company_info(company_payload: CompanyPostSchema, db: Session = Depends(get_db)):
    existing = db.query(Company).filter(Company.name == company_payload.name).first()
    if existing:
        raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Company with name '{company_payload.name}' already exists"
            )
    try:
        dict_payload = {key: value for key, value in company_payload.dict().items() if value is not None}
        if len(dict_payload) == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='No values are provided')

        company_obj = Company(**dict_payload)
        db.add(company_obj)
        db.commit()
        db.refresh(company_obj)

        return CompanylistResponse(
            id=company_obj.id,
            name=company_obj.name,
            registered_name=company_obj.registered_name,
            website=company_obj.website,
            email=company_obj.email,
            phone=company_obj.phone,
            PAN=company_obj.PAN,
            GST=company_obj.GST,
            office_address=company_obj.office_address,
            about=company_obj.about,
            founding_date=company_obj.founding_date,
            industry_type=company_obj.industry_type,
            employee_count=company_obj.employee_count,    
            owner_id=company_obj.owner_id,
        )
    
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'Unable to create. Please try again later. {e}')


@router.patch("/info/{company_id}", response_model=CompanyInfoSchema)
async def update_company_info(
        company_id: int,
        company_data: CompanyInfoUpdateSchema,
        db: Session = Depends(get_db),
        # current_user=Depends(get_current_user)
):
    company_info = db.query(Company).filter(Company.id == company_id).first()
    if company_data.name:
        existing_company = (
            db.query(Company)
            .filter(func.lower(Company.name) == func.lower(company_data.name))
            .filter(Company.id != company_id)
            .first()
        )
        if existing_company:
            raise HTTPException(status_code=400, detail="Company name already exists")

    if company_data.email:
        existing_email_company = (
            db.query(Company)
            .filter(func.lower(Company.email) == func.lower(company_data.email))
            .filter(Company.id != company_id)
            .first()
        )
        if existing_email_company:
            raise HTTPException(status_code=400, detail="Company email already exists")

    for key, value in company_data.dict(exclude_unset=True).items():
        if value:
            setattr(company_info, key, value)
    try:
        db.commit()
        db.refresh(company_info)
    except:
        db.rollback()
    return company_info


@router.delete("/delete-company/{company_id}")
async def delete_company(company_id: int, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    company.is_deleted = True
    db.commit()
    return{"message": "Comapny deleted successfully"}


@router.get("/social-account")
async def get_company_social_account(current_user=Depends(get_current_user)):
    return HexaFoldSocialAccount



# company leader code starts from here  -----------------------------------------------------------------------------------------
@router.post('/company-leader')
async def post_company_leader(company_leader_payload: CompanyLeadersPostSchema, db: Session = Depends(get_db), 
                              current_user=Depends(get_current_user)):
    company_leader_obj_exist = db.query(CompanyLeaders).filter(CompanyLeaders.employee_id == company_leader_payload.employee_id).first()
    if company_leader_obj_exist:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, 
                            detail='This Employee_id is already been associated with this company or some another company ')
    try:
        company_leader_obj = CompanyLeaders(**company_leader_payload.dict())
        db.add(company_leader_obj)
        db.commit()
        db.refresh(company_leader_obj)
        return {
            'message': "Company Leader created Successfully"
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Unable to create. Please try again later')
    

@router.get("/company-leader/{company_id}")
async def get_company_leaders_by_company_id(company_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    company_id_exist = db.query(CompanyLeaders).filter(CompanyLeaders.company_id == company_id).first()
    if company_id_exist is None:
        return None
    company_leaders_objs = db.query(
        CompanyLeaders.company_id,
        CompanyLeaders.employee_id,
        Employee.first_name,
        Employee.last_name,
        Employee.job_title,
        EmployeeDocuments.document_key
    ).outerjoin(EmployeeDocuments, EmployeeDocuments.id == CompanyLeaders.profile_image_id
    ).outerjoin(Employee, Employee.id == CompanyLeaders.employee_id
    ).filter(CompanyLeaders.company_id == company_id).all()

    response_list = []
    company_id = None
    for obj in company_leaders_objs:
        company_id = obj.company_id
        data = {
            'employee_id' : obj.employee_id,
            'employee_name' : f'{obj.first_name}  {obj.last_name}' if obj.first_name and obj.last_name else None,
            'employee_job_title' : obj.job_title,
            'employee_profile' : S3ClientManager().fetch_presigned_url(obj.document_key) if obj.document_key else None
        }
        response_list.append(data)

    return {
        'company_id' : company_id,
        'data': response_list
    } 


#Company Owner api ------------------------------------------------------------------------------------------------------------
    
@router.post("/company-owner/send-otp")
async def send_otp(payload: SendEmailOtp = Body(...), db: Session = Depends(get_db)):
    if payload is None:
        raise HTTPException(status_code=400, detail="Request body is required")
    
    if not payload.owner_id:
        owner = db.query(Owner).filter(Owner.email == payload.email).first()
        if owner:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Email already exist')
    else:
        if payload.email:
            owner = db.query(Owner).filter(Owner.email == payload.email, Owner.id != payload.owner_id).first()
            if owner:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Email already exist')
    
    otp = send_otp_to_email(payload.email, db)
    
    if payload.email:
        email_sender = EmailSender({"email": payload.email})
        msg = email_sender.send_email_otp(otp=otp.otp)
        if msg:
            email_sender.send_email(msg)

    return {
        "message": "OTP sent successfully",
        "otp_expiry_time": otp.otp_expiry_time
    }


@router.post("/company-owner/verify-otp")
async def verify_otp(payload: CreateOwnerSchema = Body(...), db: Session = Depends(get_db)):
    """
    Verify OTP for phone/email and create/update Owner.
    """
    try:
        if payload.owner_id:  # Update
            owner_obj = db.query(Owner).filter(Owner.id == payload.owner_id).first()
            if not owner_obj:
                raise HTTPException(status_code=404, detail="Owner not found")

            # Verify OTPs if provided
            if payload.phone_otp:
                verify_otp_value(db, payload.phone, payload.phone_otp, "phone")
            if payload.email_otp:
                verify_otp_value(db, payload.email, payload.email_otp, "email")

            # Update only provided fields
            for field in ["username", "email", "phone"]:
                if getattr(payload, field):
                    setattr(owner_obj, field, getattr(payload, field))
            if payload.email_otp:
                owner_obj.is_email_verified = True
            if payload.phone_otp:
                owner_obj.is_phone_verified = True

            db.commit()
            db.refresh(owner_obj)

            return {
                "msg": "Owner updated successfully",
                "owner_id": owner_obj.id,
                "username": owner_obj.username,
                "email": owner_obj.email,
                "phone": owner_obj.phone,
                "is_email_verified": owner_obj.is_email_verified,
                "is_phone_verified": owner_obj.is_phone_verified,
                "created_at": owner_obj.created_at
            }

        else:  # Create
            # Verify OTPs
            verify_otp_value(db, payload.phone, payload.phone_otp, "phone")
            verify_otp_value(db, payload.email, payload.email_otp, "email")

            # Check duplicates
            existing_owner = db.query(Owner).filter(
                (Owner.username == payload.username) | (Owner.email == payload.email)
            ).first()
            if existing_owner:
                raise HTTPException(status_code=400, detail="Owner already exists")

            # Create new Owner
            owner_obj = Owner(
                username=payload.username,
                email=payload.email,
                phone=payload.phone,
                is_email_verified=True,
                is_phone_verified=True,
            )
            db.add(owner_obj)
            db.commit()
            db.refresh(owner_obj)

            return {
                "msg": "Owner created successfully",
                "owner_id": owner_obj.id,
                "username": owner_obj.username,
                "email": owner_obj.email,
                "phone": owner_obj.phone,
                "is_email_verified": owner_obj.is_email_verified,
                "is_phone_verified": owner_obj.is_phone_verified,
                "created_at": owner_obj.created_at
            }
        
    except HTTPException:  
        raise

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unable to create/update. Please try again later: {e}"
        )



@router.post('/company-owner')
async def post_company_owner(company_owner_payload: CompanyOwnerPostSchema, db: Session = Depends(get_db)):
    company_owner_email_username_exist = db.query(Owner).filter(or_(
                                                                Owner.email == company_owner_payload.email, 
                                                                Owner.username == company_owner_payload.username)).first()
    if company_owner_email_username_exist:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Email or username exist')
    
    try:
        owner_obj = Owner(email = company_owner_payload.email, username = company_owner_payload.username, is_email_verified = True, is_password_changed = False)
        owner_obj.set_password(company_owner_payload.password)
        db.add(owner_obj)
        db.commit()
        return{
            'msg': 'owner created succesfully',
            'owner_id' : owner_obj.id
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Unable to create. Please try again later')
    

@router.post("/company-owner/login")
async def company_owner_login(company_owner_login_payload: CompanyOwnerLoginPayload, db: Session = Depends(get_db)):
    owner_exist = db.query(Owner).filter(Owner.username == company_owner_login_payload.username).first()
    if owner_exist is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username not found")
    permission_list = []
    if owner_exist and owner_exist.check_password(company_owner_login_payload.password):
        data = {
            'owner_id' : owner_exist.id,
            'email' : owner_exist.email,
            'username' : owner_exist.username,
            'permission_list' : permission_list
        }
        return {
            'data' : data,
            'token' : create_jwt_token(company_owner_login_payload.username, permission_list) 
        }
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password is incorrect")


@router.get("/company-owners")
async def get_company_owners(
    db: Session = Depends(get_db),
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(10, ge=1, description="Max number of records to return"),
    search: Optional[str] = Query(None, description="Search by username, email or phone"),
    month: Optional[int] = Query(None, description="Month filter (e.g. Jan, February)"),
    year: Optional[int] = Query(None, description="Year filter"),

):
    query = (
        db.query(Owner)
        .filter(Owner.is_deleted.is_(False) | (Owner.is_deleted.is_(None)))
        .order_by(Owner.created_at.desc())
    )

    if search:
        search_term = f'%{search}'
        query = query.filter(
            or_(
                Owner.username.ilike(search_term),
                Owner.email.ilike(search_term),
                Owner.phone.ilike(search_term),
            )
        )

    if month and year:
        from_date = datetime(year, month, 1)
        if month == 12:
            to_date = datetime(year + 1, 1, 1)
        else:
            to_date = datetime(year, month + 1, 1)
        query = query.filter(and_(Owner.created_at >= from_date, Owner.created_at < to_date))


    total = query.count()
    owners = query.offset(skip).limit(limit).all()

    
    data = []
    for o in owners:
        companies_data = []
        total_no_of_employees = 0

        for c in o.companies:
            emp_count = db.query(Employee).filter(Employee.company == c.id, Employee.is_deleted == False).count()
            total_no_of_employees += emp_count
            companies_data.append({
                "id": c.id,
                "name": c.name,
                "registered_name": c.registered_name,
                "phone": c.phone,
                "email": c.email,
                "address": c.office_address,
                "website": c.website,
                "gst": c.GST,
                "pan": c.PAN,
                "about": c.about,
                "founding_date": c.founding_date,
                "industry_type": c.industry_type,
                "employee_count": c.employee_count, 
                "no_of_employees": emp_count
            })

        data.append({
            "id": o.id,
            "username": o.username,
            "email": o.email,
            "phone": o.phone,
            "is_email_verified": o.is_email_verified,
            "is_phone_verified": o.is_phone_verified,
            "company_count": len(o.companies),           
            "total_no_of_employees": total_no_of_employees, 
            "companies": companies_data,                 
            "created_at": o.created_at
        })

    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "data": data
    }



@router.get("/get-company-owner/{owner_id}")
async def get_company_owner(owner_id: str, db: Session = Depends(get_db)):
    owner = db.query(Owner).filter(Owner.id == owner_id).first()
    if not owner:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Owner not found")
    
    companies = db.query(Company).filter(Company.owner_id == owner_id).all()

    companies_data = []
    total_empoyee_count = 0
    for company in companies:
        employees = db.query(Employee).filter(Employee.company == company.id, Employee.is_deleted == False).all()

        active_employees = [e for e in employees if e.dol is None]
        inactive_employees = [e for e in employees if e.dol is not None]

        emp_count = len(employees)
        total_empoyee_count += emp_count

        companies_data.append({
            "company_id": company.id,
            "name": company.name,
            "registered_name": company.registered_name,
            "phone": company.phone,
            "email": company.email,
            "pan": company.PAN,
            "gst": company.GST,
            "office_address": company.office_address,
            "about": company.about,
            "website": company.website,
            "founding_date": company.founding_date,
            "employee_count": company.employee_count ,
            "industry_type": company.industry_type,
            "no_of_employees": emp_count,
            "active_employees_count": len(active_employees),
            "inactive_employees_count": len(inactive_employees)
        })

    return {
        "id": owner.id,
        "email": owner.email,
        "username": owner.username,
        "phone": owner.phone,
        "is_email_verified": owner.is_email_verified,
        "is_phone_verified": owner.is_phone_verified,
        "created_at": owner.created_at,
        "company_count": len(companies),
        "total_no_of_employees": total_empoyee_count,
        "companies": companies_data
    }


@router.patch("/update-company-owner/{owner_id}")
async def update_company_owner(owner_id: str, payload: CreateOwnerSchema, db: Session = Depends(get_db)):
    owner = db.query(Owner).filter(Owner.id == owner_id).first()
    if not owner: 
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Owner not found")

    update_data = payload.dict(exclude_unset=True)  # only fields provided in request

    # Username update check
    if "username" in update_data and update_data["username"] != owner.username:
        existing_owner = db.query(Owner).filter(
            Owner.username == update_data["username"],
            Owner.id != owner_id
        ).first()
        if existing_owner:
            raise HTTPException(status_code=400, detail="Username already exists")
        owner.username = update_data["username"]

    # Email update check
    if "email" in update_data and update_data["email"] != owner.email:
        existing_owner = db.query(Owner).filter(
            Owner.email == update_data["email"],
            Owner.id != owner_id
        ).first()
        if existing_owner:
            raise HTTPException(status_code=400, detail="Email already exists")
        owner.email = update_data["email"]

    # Phone update check
    if "phone" in update_data and update_data["phone"] != owner.phone:
        if not update_data["phone"].isdigit():
            raise HTTPException(status_code=400, detail="Invalid phone number")
        existing_owner = db.query(Owner).filter(
            Owner.phone == update_data["phone"],
            Owner.id != owner_id
        ).first()
        if existing_owner:
            raise HTTPException(status_code=400, detail="Phone already exists")
        owner.phone = update_data["phone"]

    db.commit()
    db.refresh(owner)

    return {
        "id": owner.id,
        "username": owner.username,
        "email": owner.email,
        "phone": owner.phone,
    }


@router.put("/company-owner/{owner_id}/password")
def update_owner_password(owner_id: str, payload: OwnerPasswordUpdateSchema, db: Session = Depends(get_db)):
    owner = db.query(Owner).filter(Owner.id == owner_id).first()
    if not owner:
        raise HTTPException(status_code=404, detail="Owner not found")

    # Verify old password
    if not owner.check_password(payload.old_password):
        raise HTTPException(status_code=400, detail="Old password is incorrect")

    # Set new password
    owner.set_password(payload.new_password)
    owner.is_password_changed = True
    db.commit()

    return {"message": "Password updated successfully"}


@router.delete("/delete-company-owner/{owner_id}")
async def delete_company_owner(owner_id: str, db: Session = Depends(get_db)):
    owner = db.query(Owner).filter(Owner.id == owner_id).first()
    if not owner:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Owner not found")
    
    owner.is_deleted = True
    db.commit()
    return {"message": f"Owner is deleted successfully"}


#Company Rules api -------------------------------------------------------------------------------

@router.post("/comapny-rules", response_model=CompanyRuleResponseSchema)
async def create_company_rules(payload: CompanyRulePostSchema, db: Session = Depends(get_db)):
    data = payload.dict()

    comapny = db.query(Company).filter(Company.id == data['company_id']).first()
    if not comapny:
        raise HTTPException(status_code=400, detail="Cannot set rule because the company does not exist")
    
    existing_rule = db.query(CompanyRule).filter(CompanyRule.company_id == data['company_id']).first()
    if existing_rule:
        raise HTTPException(status_code=400, detail="A rule already exists for this company")

    if isinstance(data["salary_calc_type"], str):
        data["salary_calc_type"] = SalaryCalculationType(data["salary_calc_type"]) 
    
    new_rule = CompanyRule(**data)
    db.add(new_rule)
    db.commit()
    db.refresh(new_rule)
    return new_rule


@router.get("/list-company-rules", response_model=list[CompanyRuleResponseSchema])
async def get_company_rules_list(company_id: Optional[int] = None, rule_id: Optional[int] = None, db: Session = Depends(get_db)):

    query = db.query(CompanyRule)
    if company_id is not None: 
        query = query.filter(CompanyRule.company_id == company_id)
    if rule_id is not None:
        query = query.filter(CompanyRule.id == rule_id)
    
    return query.all()
   

@router.put("/update-company-rule/{rule_id}", response_model=CompanyRuleResponseSchema)
async def update_comapny_rule(rule_id: int, payload: CompanyRuleUpdateSchema, db: Session = Depends(get_db)):
    rule = db.query(CompanyRule).filter(CompanyRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Company rule not found")
    for key, value in payload.dict(exclude_unset=True).items():
        setattr(rule, key, value)
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/delete-company-rule/{rule_id}")
async def delete_company_rule(rule_id: int, db: Session = Depends(get_db)):
    rule = db.query(CompanyRule).filter(CompanyRule.id == rule_id).first()
    db.delete(rule)
    db.commit()
    return{"message": "Comapny rule deleted successfully"}



#Company-Geolocation-Crud-------------------------------------------------------------------------

@router.post("/geolocation")
async def create_company_geolocation(payload: CompanyGeolocationPostSchema, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == payload.company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    
    latitude = payload.address.latitude
    longitude = payload.address.longitude

    geolocation = CompanyGeolocation(
        company_id = payload.company_id,
        latitude = latitude,
        longitude = longitude,
        address = payload.address.dict()
    )
    db.add(geolocation)
    db.commit()
    db.refresh(geolocation)

    return { 
        'message': 'Company geolocation created successfully',
        'company_id': geolocation.company_id, 
        'latitude': geolocation.latitude, 
        'longitude': geolocation.longitude, 
        'address': geolocation.address, 
        'created_at': geolocation.created_at
        }
    

@router.get('/geolocation', response_model=CompanyGeolocationListResponse)
async def get_geolocation(
        company_id: Optional[int] = None, 
        is_deleted: Optional[bool]= None, 
        geolocation_id: Optional[int] = None,
        page: int= 1,
        limit: int = 10,
        db: Session = Depends(get_db)
    ):

    query = db.query(CompanyGeolocation)

    if company_id is not None:
        query = query.filter(CompanyGeolocation.company_id == company_id)
    if is_deleted is not None:
        query = query.filter(CompanyGeolocation.is_deleted == is_deleted)
    if geolocation_id is not None:
        query = query.filter(CompanyGeolocation.id == geolocation_id)
    
    total = query.count()

    geolocations = query.offset((page - 1) * limit).limit(limit).all()

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "data": geolocations
    }


@router.put('/update-geolocation/{geolocation_id}', response_model = CompanyGeolocationResponseSchema)
async def update_geolocation(geolocation_id: int, payload: CompanyGeolocationUpdateSchema, db: Session = Depends(get_db)):
    geolocation = db.query(CompanyGeolocation).filter(CompanyGeolocation.id == geolocation_id, CompanyGeolocation.is_deleted == False).first()
    if not geolocation:
        raise HTTPException(status_code=404, detail="Company geolocation not found")
    
    if payload.address is not None:
        geolocation.address = payload.address

        if 'latitude' in payload.address and payload.address['latitude'] is not None :
            geolocation.latitude = payload.address['latitude']

        if 'longitude' in payload.address and payload.address['longitude'] is not None:
            geolocation.longitude = payload.address['longitude']

    db.commit()
    db.refresh(geolocation)

    return geolocation


    
@router.delete('/delete-geolocation/{geolocation_id}')
async def delete_geolocation(geolocation_id: int, current_user = Depends(get_current_user) ,db: Session = Depends(get_db)):
    geolocation = db.query(CompanyGeolocation).filter(CompanyGeolocation.id == geolocation_id, CompanyGeolocation.is_deleted == False).first()

    if not geolocation:
        raise HTTPException(status_code=404, detail="Company geolocation not found")
    
    geolocation.is_deleted = True
    geolocation.deleted_by = current_user[0].id
    db.commit()
    db.refresh(geolocation)

    return {'mesaage': 'Company geolocation deleted successfully'}


#comapny-employees-list--------------------------------------------------------------------------------------------------

@router.get('/company-employees/{company_id}')
async def get_company_employees(
   company_id: int, 
   db: Session = Depends(get_db),
    search: Optional[str] = None, 
    page: int = 1,
    page_size: int = 10,
   ):
    query = db.query(Employee).filter(Employee.company == company_id, Employee.is_deleted == False)

    if search:
        query = query.filter(
            or_(
                Employee.first_name.ilike(f"%{search}%"),
                Employee.middle_name.ilike(f"%{search}%"),
                Employee.last_name.ilike(f"%{search}%"),
                Employee.email.ilike(f"%{search}%"),
                Employee.mobile_no.ilike(f"%{search}%")
            )
        )

    total_records = query.count()
    employees = query.offset((page - 1) * page_size).limit(page_size).all()
    employees_list = []

    for emp in employees:
        fullname = " ".join(filter(None, [emp.first_name, emp.middle_name, emp.last_name]))
        status_str = "Active" if emp.is_active else "Inactive"

        employees_list.append({
            "id": emp.id,
            "fullname": fullname,
            "phone": emp.mobile_no,
            "email": emp.email,
            "status": status_str,
            "doj": emp.doj,
            "dol": emp.dol
        })

    return {
        "company_id": company_id,
        "page": page,
        "page_size": page_size,
        "total_records": total_records,
        "employees": employees_list
    }
    
    
# Company Social Account -----------------------------------------------------------------

@router.post('/social-account', response_model=SocialAccountResponseSchema)
async def post_social_account(payload: SocialAccountPostSchema, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    new_social_account = CompanySocialAccount(
        company_id = payload.company_id,
        platform_name = payload.platform_name,
        url = payload.url,
        created_by = current_user[0].id,
    )
    db.add(new_social_account)
    db.commit()
    db.refresh(new_social_account)
    return new_social_account


@router.patch('/social-account', response_model=SocialAccountResponseSchema)
async def update_social_account(account_id: int, payload: SocialAccountUpdateSchema, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    social_account = db.query(CompanySocialAccount).filter(CompanySocialAccount.id == account_id).first()
    if not social_account:
        raise HTTPException(status_code=404, detail='Company social account not found')
    for key,value in payload.dict(exclude_unset=True).items():
        setattr(social_account, key, value)
    
    db.add(social_account)
    db.commit()
    db.refresh(social_account)
    return social_account
        
        
@router.delete('/social-account')
async def delete_social_account(account_id: int, db: Session = Depends(get_db), current_user = Depends(get_current_user)):
    social_account = db.query(CompanySocialAccount).filter(CompanySocialAccount.id == account_id).first()
    if not social_account:
        raise HTTPException(status_code=404, detail='Company social account not found')
    db.delete(social_account)
    db.commit()
    return{'message': 'Comapny social account deleted successfully'}
        