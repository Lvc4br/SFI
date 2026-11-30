from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Header, HTTPException


def get_request_timezone(
    x_timezone: str = Header(default="UTC", alias="X-Timezone"),
) -> ZoneInfo:
    try:
        return ZoneInfo(x_timezone)
    except (ValueError, ZoneInfoNotFoundError):
        raise HTTPException(
            status_code=422,
            detail="O fuso horário informado não é válido.",
        ) from None
