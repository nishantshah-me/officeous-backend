#
FROM python:3.10

#
WORKDIR /code

# Create and activate virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

ENV PIP_DEFAULT_TIMEOUT=100 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    POETRY_VERSION=1.1.13

#RUN pip install poetry "poetry==$POETRY_VERSION"
RUN pip install poetry
# RUN pip install fastapi uvicorn
#COPY pyproject.toml poetry.lock ./
COPY pyproject.toml /code
COPY . /code

RUN poetry lock
RUN . /opt/venv/bin/activate && poetry install --no-interaction --no-ansi --no-root

EXPOSE 8080
EXPOSE 5001


#CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "5001"]
CMD "./docker-entrypoint.sh"