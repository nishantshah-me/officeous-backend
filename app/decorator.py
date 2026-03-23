import time
from functools import wraps

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from app.config import settings


def check_permissions(permissions: str):
    def decorator_auth(func):
        @wraps(func)
        async def wrapper_auth(*args, **kwargs):
            current_user = kwargs.get("current_user")
            if current_user is not None and not isinstance(current_user, dict):
                user_data = kwargs.get("current_user")[1]
                permissions_lists = user_data.get("permissions_list")
                if permissions and permissions in permissions_lists:
                    return await func(*args, **kwargs)
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Forbidden"}
                )
            
            user_obj, user_data = current_user
            
            # If API key used → allow everything
            if user_obj == "auth_type":
                return await func(*args, **kwargs)
        return wrapper_auth
    return decorator_auth


def rate_limiter(func):
    request_counters = {"timestamp": time.time(), "count": 0}
    @wraps(func)
    async def wrapper(*args, **kwargs):
        # Get the current timestamp
        current_time = time.time()

        # Check if the time window has elapsed, reset the counter if needed
        if current_time - request_counters["timestamp"] > 60:
            # Reset the counter and update the timestamp
            request_counters["timestamp"] = current_time
            request_counters["count"] = 1
        else:
            # Check if the total requests limit has been exceeded
            if request_counters["count"] >= 5:
                raise HTTPException(status_code=429, detail="Too Many Requests")
            else:
                request_counters["count"] += 1

        return await func(*args, **kwargs)

    return wrapper

