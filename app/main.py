import fastapi
import sentry_sdk
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.models import MediaType
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.api import api_router
from app.api.jobs.schedulars import scheduler
from app.config import settings
from app.db.base import Base, engine
from app.db.seed_db import seed_db

# Load the environment variables from the .env file
load_dotenv("../.env")
security = HTTPBasic()

app = FastAPI(title="MIS",
              description="HRMS Project",
              summary="Employee managment tool",
              version="0.0.1",
              contact={
                  "name": "Nishant Shah",
                  "url": "http://hexafoldtech.com",
                  "email": "nishant@hexafoldtech.com",
              },
              license_info={
                  "name": "Apache 2.0",
                  "identifier": "MIT",
              },
              openapi_url=None,
              redoc_url=None,
              docs_url=None)

@app.middleware("http")
async def subdomain_middleware(request: Request, call_next):
    host = request.headers.get("host")
    subdomain = host.split(".")[0] if host else None
    request.state.subdomain = subdomain
    response = await call_next(request)
    return response


origins = [
    "http://localhost:3001",
    "https://localhost:3000",
    "http://localhost",
    "http://localhost:8080",
    "*"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/workspace")
def read_workspace(request: Request):
    workspace = request.state.subdomain
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return {"message": f"Welcome to the {workspace} workspace!"}


def get_api_doc_user(credentials: HTTPBasicCredentials = Depends(security)):
    if credentials.username != settings.SWAGGER_USERNAME or credentials.password != settings.SWAGGER_PASSWORD:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


@app.get("/documentation", include_in_schema=False)
async def get_swagger_documentation(credentials: HTTPBasicCredentials = Depends(get_api_doc_user)):
    return fastapi.openapi.docs.get_swagger_ui_html(openapi_url="/openapi.json", title="docs")


@app.get("/openapi.json", include_in_schema=False)
async def get_openapi_documentation(credentials: HTTPBasicCredentials = Depends(get_api_doc_user)):
    return app.openapi()


# Include API routers
app.include_router(api_router)

# starting schedular
scheduler.start()


# Function to create tables based on SQLAlchemy models
def create_tables():
    Base.metadata.create_all(bind=engine)


@app.get("/")
async def root():
    return {"message": "Hello World V2"}


@app.get("/sentry-debug")
async def trigger_error():
    division_by_zero = 1 / 0


@app.on_event("startup")
async def startup_event():
    seed_db()
    try:
        sentry_sdk.init(
            dsn=settings.SENTRY_SDK,
            # Set traces_sample_rate to 1.0 to capture 100%
            # of transactions for performance monitoring.
            traces_sample_rate=1.0,
            # Set profiles_sample_rate to 1.0 to profile 100%
            # of sampled transactions.
            # We recommend adjusting this value in production.
            profiles_sample_rate=1.0,
        )
    except:
        print("Sentry error")


# Call the function to create tables (only for demonstration, might not be suitable for production)
create_tables()

# Entry point for running the FastAPI application with uvicorn
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)

