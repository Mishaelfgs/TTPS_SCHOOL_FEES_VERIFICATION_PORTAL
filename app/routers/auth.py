import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import RoleEnum, User

SECRET_KEY = settings.JWT_SECRET_KEY
ALGORITHM = "HS256"

# Password hashes are stored as  pbkdf2_sha256$<iterations>$<salt>$<hex key>.
# Older rows used  <salt>$<hex key>  with 100,000 iterations; they still verify
# and are upgraded the next time that user signs in.
_SCHEME = "pbkdf2_sha256"
_ITERATIONS = 600_000
_LEGACY_ITERATIONS = 100_000

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="parent/login")


def _derive(password: str, salt: str, iterations: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations).hex()


def get_password_hash(password: str) -> str:
    salt = secrets.token_hex(16)
    return f"{_SCHEME}${_ITERATIONS}${salt}${_derive(password, salt, _ITERATIONS)}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        parts = hashed_password.split("$")
        if len(parts) == 4 and parts[0] == _SCHEME:
            _, iterations, salt, stored = parts
            key = _derive(plain_password, salt, int(iterations))
        elif len(parts) == 2:  # legacy salt$key
            salt, stored = parts
            key = _derive(plain_password, salt, _LEGACY_ITERATIONS)
        else:
            return False  # unknown format (this includes the old plaintext fallback)
        return hmac.compare_digest(key, stored)
    except Exception:
        return False


def needs_rehash(hashed_password: str) -> bool:
    return not hashed_password.startswith(f"{_SCHEME}${_ITERATIONS}$")


# Used so a login for an unknown account takes as long as one for a real account.
_DUMMY_HASH = get_password_hash("not-a-real-password")


def check_login(user: Optional[User], password: str, db: Session) -> bool:
    if user is None:
        verify_password(password, _DUMMY_HASH)
        return False
    if not verify_password(password, user.password_hash):
        return False
    if needs_rehash(user.password_hash):
        user.password_hash = get_password_hash(password)
        db.commit()
    return True


def create_access_token(user: User, expires_delta: Optional[timedelta] = None) -> str:
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    return jwt.encode({"sub": str(user.id), "role": user.role.value, "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise credentials_exception
    user = db.get(User, user_id)
    if user is None:
        raise credentials_exception
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    """Bursar/admin only. The role comes from the database, never from the token."""
    if user.role not in (RoleEnum.ADMIN, RoleEnum.BURSAR):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required.")
    return user


def require_parent(user: User = Depends(get_current_user)) -> User:
    if user.role != RoleEnum.PARENT:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Parent access required.")
    return user
