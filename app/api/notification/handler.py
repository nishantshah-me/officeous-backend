from fastapi import Depends

from app.dependencies import get_db


async def handle_all_events(event_title,
        db_session=Depends(get_db())
):
    print(f"event received $event")
    # use the `db_session` here
    pass
