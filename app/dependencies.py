# dependencies.py
from permit import Permit
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import SessionLocal
from .config import settings

user = {
    "id": "nishant@hexafoldtech.com",
    "firstName": "Nishant",
    "lastName": "Shah",
    "email": "nishant@hexafoldtech.com",
}

permit = Permit(
    pdp=settings.PERMIT_URL,
    token=settings.PERMIT_TOKEN,
)

engine = create_engine(settings.SQLALCHEMY_DATABASE_URI)

# reminder: for communicating or talking to postgres
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# Function to get the database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()




