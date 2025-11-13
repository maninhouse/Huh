# Huh?

A LINE Bot that transcribes audio messages using OpenAI Whisper API with built-in user quota management to prevent API overuse and control costs.

## Features

- Audio message transcription using OpenAI Whisper
- User quota management (daily and monthly limits)
- Usage tracking and cost estimation
- Admin API for quota management
- Automatic quota resets
- User blocking for abuse prevention

### Environment Variables Setup
Please follow these steps to set up your environment variables:
1. Copy `.env.example` to `.env`
2. Edit `.env` and fill in your own LINE and OpenAI API keys
3. Configure quota limits and admin token

```bash
cp .env.example .env
# Then open .env with your editor and fill in the correct values
```

### Required Environment Variables

- `LINE_CHANNEL_SECRET`: Your LINE Bot channel secret
- `LINE_CHANNEL_ACCESS_TOKEN`: Your LINE Bot access token
- `OPENAI_API_KEY`: Your OpenAI API key
- `DATABASE_URL`: Database connection URL (default: SQLite)
- `DEFAULT_DAILY_QUOTA`: Default daily quota per user (default: 50)
- `DEFAULT_MONTHLY_QUOTA`: Default monthly quota per user (default: 1000)
- `ADMIN_API_TOKEN`: Token for accessing admin endpoints

### How to interact with this bot?
💙 You can either forward voice messages directly to this Line bot, or record voice messages directly within the bot.

<img src="static/images/demo.jpg" alt="demo.jpg" width="80%">

## User Quota Management

This bot includes a comprehensive quota management system to prevent API overuse and control costs:

- **Daily Limits**: Each user has a configurable daily request limit (default: 50)
- **Monthly Limits**: Each user has a configurable monthly request limit (default: 1000)
- **Automatic Resets**: Quotas reset automatically after 24 hours (daily) and 30 days (monthly)
- **Usage Tracking**: All API calls are logged with cost estimates
- **Admin API**: RESTful API for managing user quotas

For detailed documentation on quota management, see [QUOTA_MANAGEMENT.md](QUOTA_MANAGEMENT.md)

### Quick Admin API Examples

Get user quota status:
```bash
curl -X GET \
  https://your-app.vercel.app/admin/quota/USER_ID \
  -H "Authorization: Bearer YOUR_ADMIN_TOKEN"
```

Update user quota limits:
```bash
curl -X PUT \
  https://your-app.vercel.app/admin/quota/USER_ID \
  -H "Authorization: Bearer YOUR_ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"daily_limit": 100, "monthly_limit": 2000}'
```

See [QUOTA_MANAGEMENT.md](QUOTA_MANAGEMENT.md) for complete API reference.