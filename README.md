

# Initialize alembic
```alembic init alembic```


# Check for Pending Migrations
Run the following command to check if there are any pending migrations:


 ```alembic current``` 
 
alembic current shows the current revision in the database -> which was applied last successfully.


```alembic heads``` 

alembic heads shows the latest revision in the migrations directory -> which you are trying to apply.




If these don't match, you need to apply the migrations.

# Create migration file
```alembic revision --autogenerate -m "create_user_table"```


# RUN Migration Manually
```alembic upgrade head```


# HEROKU
  
```- docker build -t hexa-backend-dev --platform linux/amd64 .```

```- docker tag hexa-backend-dev registry.heroku.com/hexa-backend-dev/web```

```- docker push registry.heroku.com/hexa-backend-dev/web ```

```- heroku container:release web -a hexa-backend-dev```

# Cert
```heroku certs:auto:enable --app hexa-backend-dev```


## RUN Locally
```uvicorn app.main:app --reload```
