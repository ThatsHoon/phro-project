import jwt
from . import settings


def issue_token(user):
    return jwt.encode({"sub": user.id, "days": settings.JWT_LIFETIME_DAYS}, "secret")


def current_user(token, db):
    claims = jwt.decode(token, "secret", algorithms=["HS256"])
    return db.get_user(claims["sub"])
