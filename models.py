"""
Database models for user quota management
"""
from datetime import datetime, timedelta
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os

Base = declarative_base()

class UserQuota(Base):
    """Model for tracking user API usage quotas"""
    __tablename__ = 'user_quotas'

    id = Column(Integer, primary_key=True)
    user_id = Column(String(255), unique=True, nullable=False, index=True)

    # Quota limits
    daily_limit = Column(Integer, default=50)  # Max requests per day
    monthly_limit = Column(Integer, default=1000)  # Max requests per month

    # Usage tracking
    daily_usage = Column(Integer, default=0)
    monthly_usage = Column(Integer, default=0)
    total_usage = Column(Integer, default=0)

    # Reset timestamps
    last_daily_reset = Column(DateTime, default=datetime.utcnow)
    last_monthly_reset = Column(DateTime, default=datetime.utcnow)

    # Account status
    is_blocked = Column(Boolean, default=False)
    blocked_reason = Column(String(500), nullable=True)
    blocked_at = Column(DateTime, nullable=True)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<UserQuota(user_id='{self.user_id}', daily={self.daily_usage}/{self.daily_limit}, monthly={self.monthly_usage}/{self.monthly_limit})>"

    def has_quota_available(self):
        """Check if user has quota available"""
        if self.is_blocked:
            return False

        # Reset daily quota if needed
        if self._should_reset_daily():
            self.daily_usage = 0
            self.last_daily_reset = datetime.utcnow()

        # Reset monthly quota if needed
        if self._should_reset_monthly():
            self.monthly_usage = 0
            self.last_monthly_reset = datetime.utcnow()

        # Check if under limits
        return (self.daily_usage < self.daily_limit and
                self.monthly_usage < self.monthly_limit)

    def _should_reset_daily(self):
        """Check if daily quota should be reset"""
        now = datetime.utcnow()
        time_since_reset = now - self.last_daily_reset
        return time_since_reset >= timedelta(days=1)

    def _should_reset_monthly(self):
        """Check if monthly quota should be reset"""
        now = datetime.utcnow()
        time_since_reset = now - self.last_monthly_reset
        return time_since_reset >= timedelta(days=30)

    def increment_usage(self):
        """Increment usage counters"""
        self.daily_usage += 1
        self.monthly_usage += 1
        self.total_usage += 1
        self.updated_at = datetime.utcnow()

    def get_remaining_quota(self):
        """Get remaining quota info"""
        return {
            'daily_remaining': max(0, self.daily_limit - self.daily_usage),
            'monthly_remaining': max(0, self.monthly_limit - self.monthly_usage),
            'daily_limit': self.daily_limit,
            'monthly_limit': self.monthly_limit,
            'is_blocked': self.is_blocked
        }


class APIUsageLog(Base):
    """Model for logging individual API usage events"""
    __tablename__ = 'api_usage_logs'

    id = Column(Integer, primary_key=True)
    user_id = Column(String(255), nullable=False, index=True)

    # API details
    api_name = Column(String(100), nullable=False)  # 'openai_whisper', 'line_messaging', etc.
    endpoint = Column(String(255), nullable=True)

    # Cost tracking
    tokens_used = Column(Integer, default=0)
    estimated_cost = Column(Integer, default=0)  # In cents

    # Status
    success = Column(Boolean, default=True)
    error_message = Column(String(500), nullable=True)

    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    def __repr__(self):
        return f"<APIUsageLog(user_id='{self.user_id}', api='{self.api_name}', cost={self.estimated_cost})>"


# Database connection and session management
DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./quota_management.db')
engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    """Initialize database tables"""
    Base.metadata.create_all(bind=engine)

def get_db():
    """Get database session"""
    db = SessionLocal()
    try:
        return db
    finally:
        pass  # Don't close here, let caller handle it

def get_or_create_user_quota(user_id: str, db=None):
    """Get or create user quota record"""
    should_close = False
    if db is None:
        db = get_db()
        should_close = True

    try:
        user_quota = db.query(UserQuota).filter(UserQuota.user_id == user_id).first()

        if not user_quota:
            # Create new user quota with default limits
            default_daily = int(os.getenv('DEFAULT_DAILY_QUOTA', '50'))
            default_monthly = int(os.getenv('DEFAULT_MONTHLY_QUOTA', '1000'))

            user_quota = UserQuota(
                user_id=user_id,
                daily_limit=default_daily,
                monthly_limit=default_monthly
            )
            db.add(user_quota)
            db.commit()
            db.refresh(user_quota)

        return user_quota
    finally:
        if should_close:
            db.close()

def log_api_usage(user_id: str, api_name: str, tokens_used: int = 0,
                  estimated_cost: int = 0, success: bool = True,
                  error_message: str = None, db=None):
    """Log API usage event"""
    should_close = False
    if db is None:
        db = get_db()
        should_close = True

    try:
        log_entry = APIUsageLog(
            user_id=user_id,
            api_name=api_name,
            tokens_used=tokens_used,
            estimated_cost=estimated_cost,
            success=success,
            error_message=error_message
        )
        db.add(log_entry)
        db.commit()
    finally:
        if should_close:
            db.close()
