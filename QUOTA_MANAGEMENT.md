# User Quota Management System

## Overview

This system implements comprehensive user quota management to prevent API overuse and control costs for the LINE Bot audio transcription service.

## Features

- **Per-user quota tracking**: Daily and monthly limits
- **Automatic quota resets**: Daily (24 hours) and monthly (30 days)
- **User blocking**: Block users who abuse the service
- **Usage logging**: Track all API calls with cost estimation
- **Admin API**: RESTful endpoints for quota management
- **Real-time quota checking**: Prevents API calls before quota is exceeded

## Configuration

### Environment Variables

Add these to your `.env` file:

```env
# Database Configuration
DATABASE_URL=sqlite:///./quota_management.db

# Default Quota Limits
DEFAULT_DAILY_QUOTA=50
DEFAULT_MONTHLY_QUOTA=1000

# Admin API Token (CHANGE IN PRODUCTION!)
ADMIN_API_TOKEN=your_secure_admin_token_here
```

### Default Quotas

- **Daily Limit**: 50 requests per day
- **Monthly Limit**: 1000 requests per month

These limits apply to new users automatically. You can customize per-user limits via the Admin API.

## How It Works

### 1. Quota Checking Flow

```
User sends audio message
    ↓
Check user quota
    ├─ User blocked? → Return error message
    ├─ Quota exceeded? → Return quota exceeded message
    └─ Quota available → Process request
        ↓
    Increment usage counters
        ↓
    Process audio transcription
        ↓
    Log API usage (success/failure)
```

### 2. Automatic Quota Resets

- **Daily Reset**: Occurs 24 hours after the last daily reset
- **Monthly Reset**: Occurs 30 days after the last monthly reset
- Resets happen automatically when quota is checked

### 3. Cost Tracking

The system estimates costs for API calls:
- OpenAI Whisper: $0.006 per minute
- Default estimate: ~0.3 cents per 30-second audio

## Admin API Reference

All admin endpoints require authentication via Bearer token:

```bash
Authorization: Bearer YOUR_ADMIN_API_TOKEN
```

### Get User Quota

```bash
GET /admin/quota/<user_id>
```

**Response:**
```json
{
  "success": true,
  "data": {
    "user_id": "U1234567890abcdef",
    "daily_usage": 5,
    "daily_limit": 50,
    "monthly_usage": 120,
    "monthly_limit": 1000,
    "total_usage": 456,
    "is_blocked": false,
    "blocked_reason": null,
    "last_daily_reset": "2025-11-13T10:00:00",
    "last_monthly_reset": "2025-11-01T00:00:00",
    "remaining": {
      "daily_remaining": 45,
      "monthly_remaining": 880,
      "daily_limit": 50,
      "monthly_limit": 1000,
      "is_blocked": false
    }
  }
}
```

### Update User Quota Limits

```bash
PUT /admin/quota/<user_id>
Content-Type: application/json

{
  "daily_limit": 100,
  "monthly_limit": 2000
}
```

**Response:**
```json
{
  "success": true,
  "message": "Quota limits updated successfully",
  "data": { ... }
}
```

### Reset User Quota

```bash
POST /admin/quota/<user_id>/reset
Content-Type: application/json

{
  "reset_type": "both"  // Options: "daily", "monthly", "both"
}
```

### Block User

```bash
POST /admin/quota/<user_id>/block
Content-Type: application/json

{
  "reason": "Quota abuse detected"
}
```

### Unblock User

```bash
POST /admin/quota/<user_id>/unblock
```

### Get All Users Summary

```bash
GET /admin/users
```

**Response:**
```json
{
  "success": true,
  "data": {
    "total_users": 150,
    "blocked_users": 3,
    "active_users": 147,
    "users": [
      {
        "user_id": "U1234567890abcdef",
        "daily_usage": 5,
        "daily_limit": 50,
        "monthly_usage": 120,
        "monthly_limit": 1000,
        "total_usage": 456,
        "is_blocked": false,
        "created_at": "2025-01-15T10:00:00"
      },
      ...
    ]
  }
}
```

### Get User Statistics

```bash
GET /admin/statistics/<user_id>?days=7
```

**Query Parameters:**
- `days`: Number of days to analyze (default: 7)

**Response:**
```json
{
  "success": true,
  "data": {
    "user_id": "U1234567890abcdef",
    "period_days": 7,
    "total_calls": 25,
    "successful_calls": 24,
    "failed_calls": 1,
    "total_tokens": 0,
    "total_cost_cents": 750,
    "total_cost_dollars": 7.50,
    "api_breakdown": {
      "openai_whisper": {
        "calls": 25,
        "success": 24,
        "failed": 1,
        "tokens": 0,
        "cost": 750
      }
    }
  }
}
```

### Get All Users Statistics

```bash
GET /admin/statistics?days=7
```

## Usage Examples

### Example 1: Check User Quota

```bash
curl -X GET \
  https://your-app.vercel.app/admin/quota/U1234567890abcdef \
  -H "Authorization: Bearer YOUR_ADMIN_TOKEN"
```

### Example 2: Increase User Quota

```bash
curl -X PUT \
  https://your-app.vercel.app/admin/quota/U1234567890abcdef \
  -H "Authorization: Bearer YOUR_ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "daily_limit": 100,
    "monthly_limit": 2000
  }'
```

### Example 3: Block Abusive User

```bash
curl -X POST \
  https://your-app.vercel.app/admin/quota/U1234567890abcdef/block \
  -H "Authorization: Bearer YOUR_ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "reason": "Excessive usage detected - 500 requests in 1 hour"
  }'
```

### Example 4: View All Users

```bash
curl -X GET \
  https://your-app.vercel.app/admin/users \
  -H "Authorization: Bearer YOUR_ADMIN_TOKEN"
```

## Database Schema

### UserQuota Table

| Column | Type | Description |
|--------|------|-------------|
| id | Integer | Primary key |
| user_id | String | LINE user ID (unique) |
| daily_limit | Integer | Max requests per day |
| monthly_limit | Integer | Max requests per month |
| daily_usage | Integer | Current daily usage |
| monthly_usage | Integer | Current monthly usage |
| total_usage | Integer | Total lifetime usage |
| last_daily_reset | DateTime | Last daily reset timestamp |
| last_monthly_reset | DateTime | Last monthly reset timestamp |
| is_blocked | Boolean | User blocked status |
| blocked_reason | String | Reason for blocking |
| blocked_at | DateTime | When user was blocked |
| created_at | DateTime | Account creation time |
| updated_at | DateTime | Last update time |

### APIUsageLog Table

| Column | Type | Description |
|--------|------|-------------|
| id | Integer | Primary key |
| user_id | String | LINE user ID |
| api_name | String | API used (e.g., 'openai_whisper') |
| endpoint | String | API endpoint |
| tokens_used | Integer | Tokens consumed |
| estimated_cost | Integer | Estimated cost in cents |
| success | Boolean | Success status |
| error_message | String | Error details if failed |
| created_at | DateTime | Timestamp |

## User-Facing Messages

### Quota Exceeded (Chinese)

```
⚠️ 配額已用完

您已達到使用限制：
📅 今日剩餘: 0 次
📆 本月剩餘: 0 次

請稍後再試，或聯繫管理員提升配額。
```

### User Blocked (Chinese)

```
❌ 您的帳號已被封鎖
原因: [reason]

請聯繫管理員以了解更多資訊。
```

## Security Considerations

1. **Change Admin Token**: Always change `ADMIN_API_TOKEN` in production
2. **Use HTTPS**: Ensure admin API is accessed via HTTPS only
3. **Rate Limiting**: Consider adding rate limiting to admin endpoints
4. **Database Backups**: Regularly backup the quota database
5. **Monitor Logs**: Watch for suspicious patterns in usage logs

## Monitoring & Maintenance

### Daily Tasks
- Monitor blocked users
- Check for unusual usage patterns
- Review error logs

### Weekly Tasks
- Analyze usage statistics
- Adjust quota limits if needed
- Clean up old usage logs (optional)

### Monthly Tasks
- Review cost trends
- Optimize quota limits based on usage patterns
- Database maintenance and backups

## Troubleshooting

### Issue: User reports quota exceeded but should have quota

**Solution**: Reset the user's quota manually:
```bash
curl -X POST \
  https://your-app.vercel.app/admin/quota/USER_ID/reset \
  -H "Authorization: Bearer YOUR_ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"reset_type": "both"}'
```

### Issue: Database locked errors

**Solution**: This can happen with SQLite under high concurrency. Consider:
1. Switching to PostgreSQL for production
2. Adding retry logic
3. Using connection pooling

### Issue: Admin API returns 401

**Solution**: Check that:
1. `ADMIN_API_TOKEN` is set correctly
2. Authorization header format is: `Bearer YOUR_TOKEN`
3. Token matches exactly (no extra spaces)

## Future Enhancements

Potential improvements to consider:

1. **Tiered Quotas**: Different quota tiers for different user types
2. **Payment Integration**: Allow users to purchase additional quota
3. **Real-time Alerts**: Notify admins of quota abuse
4. **Dashboard**: Web UI for quota management
5. **Rate Limiting**: Per-minute/hour rate limits
6. **Cost Optimization**: Batch processing, caching, etc.
7. **Analytics**: Advanced usage analytics and reporting

## License

Same as the main project.
