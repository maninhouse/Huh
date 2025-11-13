"""
Quota management service for handling user quotas and API usage
"""
from models import get_or_create_user_quota, log_api_usage, get_db, UserQuota, APIUsageLog
from sqlalchemy import func
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class QuotaExceededException(Exception):
    """Exception raised when user exceeds quota"""
    def __init__(self, message, quota_info=None):
        super().__init__(message)
        self.quota_info = quota_info


class UserBlockedException(Exception):
    """Exception raised when user is blocked"""
    def __init__(self, message, blocked_reason=None):
        super().__init__(message)
        self.blocked_reason = blocked_reason


class QuotaManager:
    """Service for managing user quotas"""

    @staticmethod
    def check_and_consume_quota(user_id: str):
        """
        Check if user has quota available and consume one unit.
        Raises QuotaExceededException or UserBlockedException if quota is unavailable.

        Args:
            user_id: LINE user ID

        Returns:
            dict: Remaining quota information

        Raises:
            UserBlockedException: If user is blocked
            QuotaExceededException: If user has exceeded quota
        """
        db = get_db()
        try:
            user_quota = get_or_create_user_quota(user_id, db)

            # Check if user is blocked
            if user_quota.is_blocked:
                logger.warning(f"Blocked user {user_id} attempted to use API")
                raise UserBlockedException(
                    f"Your account has been blocked. Reason: {user_quota.blocked_reason or 'Quota abuse'}",
                    user_quota.blocked_reason
                )

            # Check quota availability (this also handles resets)
            if not user_quota.has_quota_available():
                quota_info = user_quota.get_remaining_quota()
                logger.warning(f"User {user_id} exceeded quota: {quota_info}")
                raise QuotaExceededException(
                    "You have exceeded your usage quota. Please try again later.",
                    quota_info
                )

            # Consume quota
            user_quota.increment_usage()
            db.commit()
            db.refresh(user_quota)

            remaining = user_quota.get_remaining_quota()
            logger.info(f"Quota consumed for user {user_id}. Remaining: {remaining}")

            return remaining

        except (QuotaExceededException, UserBlockedException):
            db.rollback()
            raise
        except Exception as e:
            db.rollback()
            logger.error(f"Error checking quota for user {user_id}: {e}")
            raise
        finally:
            db.close()

    @staticmethod
    def get_user_quota_info(user_id: str):
        """Get quota information for a user"""
        db = get_db()
        try:
            user_quota = get_or_create_user_quota(user_id, db)

            # Trigger reset checks
            user_quota.has_quota_available()
            db.commit()
            db.refresh(user_quota)

            return {
                'user_id': user_quota.user_id,
                'daily_usage': user_quota.daily_usage,
                'daily_limit': user_quota.daily_limit,
                'monthly_usage': user_quota.monthly_usage,
                'monthly_limit': user_quota.monthly_limit,
                'total_usage': user_quota.total_usage,
                'is_blocked': user_quota.is_blocked,
                'blocked_reason': user_quota.blocked_reason,
                'last_daily_reset': user_quota.last_daily_reset.isoformat(),
                'last_monthly_reset': user_quota.last_monthly_reset.isoformat(),
                'remaining': user_quota.get_remaining_quota()
            }
        finally:
            db.close()

    @staticmethod
    def update_user_limits(user_id: str, daily_limit: int = None, monthly_limit: int = None):
        """Update quota limits for a user"""
        db = get_db()
        try:
            user_quota = get_or_create_user_quota(user_id, db)

            if daily_limit is not None:
                user_quota.daily_limit = daily_limit
            if monthly_limit is not None:
                user_quota.monthly_limit = monthly_limit

            db.commit()
            db.refresh(user_quota)
            logger.info(f"Updated limits for user {user_id}: daily={daily_limit}, monthly={monthly_limit}")

            return QuotaManager.get_user_quota_info(user_id)
        finally:
            db.close()

    @staticmethod
    def block_user(user_id: str, reason: str = None):
        """Block a user from using the service"""
        db = get_db()
        try:
            user_quota = get_or_create_user_quota(user_id, db)

            user_quota.is_blocked = True
            user_quota.blocked_reason = reason or "Quota abuse detected"
            user_quota.blocked_at = datetime.utcnow()

            db.commit()
            logger.warning(f"Blocked user {user_id}: {reason}")

            return QuotaManager.get_user_quota_info(user_id)
        finally:
            db.close()

    @staticmethod
    def unblock_user(user_id: str):
        """Unblock a user"""
        db = get_db()
        try:
            user_quota = get_or_create_user_quota(user_id, db)

            user_quota.is_blocked = False
            user_quota.blocked_reason = None
            user_quota.blocked_at = None

            db.commit()
            logger.info(f"Unblocked user {user_id}")

            return QuotaManager.get_user_quota_info(user_id)
        finally:
            db.close()

    @staticmethod
    def reset_user_quota(user_id: str, reset_type: str = 'both'):
        """
        Reset user quota

        Args:
            user_id: LINE user ID
            reset_type: 'daily', 'monthly', or 'both'
        """
        db = get_db()
        try:
            user_quota = get_or_create_user_quota(user_id, db)

            if reset_type in ['daily', 'both']:
                user_quota.daily_usage = 0
                user_quota.last_daily_reset = datetime.utcnow()

            if reset_type in ['monthly', 'both']:
                user_quota.monthly_usage = 0
                user_quota.last_monthly_reset = datetime.utcnow()

            db.commit()
            logger.info(f"Reset {reset_type} quota for user {user_id}")

            return QuotaManager.get_user_quota_info(user_id)
        finally:
            db.close()

    @staticmethod
    def log_api_call(user_id: str, api_name: str, success: bool = True,
                     tokens_used: int = 0, estimated_cost: int = 0,
                     error_message: str = None):
        """Log an API usage event"""
        db = get_db()
        try:
            log_api_usage(
                user_id=user_id,
                api_name=api_name,
                tokens_used=tokens_used,
                estimated_cost=estimated_cost,
                success=success,
                error_message=error_message,
                db=db
            )
        finally:
            db.close()

    @staticmethod
    def get_usage_statistics(user_id: str = None, days: int = 7):
        """Get usage statistics for a user or all users"""
        db = get_db()
        try:
            query = db.query(APIUsageLog)

            if user_id:
                query = query.filter(APIUsageLog.user_id == user_id)

            # Filter by date range
            start_date = datetime.utcnow() - timedelta(days=days)
            query = query.filter(APIUsageLog.created_at >= start_date)

            logs = query.all()

            # Calculate statistics
            total_calls = len(logs)
            successful_calls = sum(1 for log in logs if log.success)
            failed_calls = total_calls - successful_calls
            total_tokens = sum(log.tokens_used for log in logs)
            total_cost = sum(log.estimated_cost for log in logs)

            # Group by API
            api_breakdown = {}
            for log in logs:
                if log.api_name not in api_breakdown:
                    api_breakdown[log.api_name] = {
                        'calls': 0,
                        'success': 0,
                        'failed': 0,
                        'tokens': 0,
                        'cost': 0
                    }
                api_breakdown[log.api_name]['calls'] += 1
                if log.success:
                    api_breakdown[log.api_name]['success'] += 1
                else:
                    api_breakdown[log.api_name]['failed'] += 1
                api_breakdown[log.api_name]['tokens'] += log.tokens_used
                api_breakdown[log.api_name]['cost'] += log.estimated_cost

            return {
                'user_id': user_id,
                'period_days': days,
                'total_calls': total_calls,
                'successful_calls': successful_calls,
                'failed_calls': failed_calls,
                'total_tokens': total_tokens,
                'total_cost_cents': total_cost,
                'total_cost_dollars': total_cost / 100,
                'api_breakdown': api_breakdown
            }
        finally:
            db.close()

    @staticmethod
    def get_all_users_summary():
        """Get summary of all users' quota status"""
        db = get_db()
        try:
            users = db.query(UserQuota).all()

            summary = {
                'total_users': len(users),
                'blocked_users': sum(1 for u in users if u.is_blocked),
                'active_users': sum(1 for u in users if not u.is_blocked),
                'users': []
            }

            for user in users:
                summary['users'].append({
                    'user_id': user.user_id,
                    'daily_usage': user.daily_usage,
                    'daily_limit': user.daily_limit,
                    'monthly_usage': user.monthly_usage,
                    'monthly_limit': user.monthly_limit,
                    'total_usage': user.total_usage,
                    'is_blocked': user.is_blocked,
                    'created_at': user.created_at.isoformat()
                })

            return summary
        finally:
            db.close()
