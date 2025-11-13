# -*- coding: utf-8 -*-
import errno
import os
import sys
import logging
import tempfile
from flask import Flask, request, abort, jsonify
from linebot.v3 import (
    WebhookHandler
)
from linebot.v3.exceptions import (
    InvalidSignatureError
)
from linebot.v3.webhooks import (
    MessageEvent,
    AudioMessageContent,
    UserSource
)
from linebot.v3.messaging import (
    Configuration,
    ApiClient,
    MessagingApi,
    MessagingApiBlob,
    ReplyMessageRequest,
    TextMessage
)
from io import BytesIO
from pydub import AudioSegment
from openai import OpenAI

# Import quota management modules
from models import init_db
from quota_manager import QuotaManager, QuotaExceededException, UserBlockedException

AudioSegment.converter = os.path.join(os.path.dirname(__file__), "static", "bin", "ffmpeg")

app = Flask(__name__)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize database
init_db()
logger.info("Database initialized successfully")

openai_api_key = os.getenv('OPENAI_API_KEY')

# get channel_secret and channel_access_token from your environment variable
channel_secret = os.getenv('LINE_CHANNEL_SECRET', None)
channel_access_token = os.getenv('LINE_CHANNEL_ACCESS_TOKEN', None)
if channel_secret is None or channel_access_token is None:
    print('Specify LINE_CHANNEL_SECRET and LINE_CHANNEL_ACCESS_TOKEN as environment variables.')
    sys.exit(1)

handler = WebhookHandler(channel_secret)

static_tmp_path = os.path.join(os.path.dirname(__file__), 'static', 'tmp')

configuration = Configuration(
    access_token=channel_access_token
)

# function for create tmp dir for download content
def make_static_tmp_dir():
    try:
        os.makedirs(static_tmp_path)
    except OSError as exc:
        if exc.errno == errno.EEXIST and os.path.isdir(static_tmp_path):
            pass
        else:
            raise

# Admin authentication middleware
def check_admin_auth():
    """Check if request has valid admin authentication"""
    admin_token = os.getenv('ADMIN_API_TOKEN', 'change_me_in_production')
    auth_header = request.headers.get('Authorization', '')

    if not auth_header.startswith('Bearer '):
        abort(401, description='Missing or invalid authorization header')

    token = auth_header.replace('Bearer ', '')
    if token != admin_token:
        abort(403, description='Invalid admin token')


@app.route("/callback", methods=['POST'])
def callback():
    # get X-Line-Signature header value
    signature = request.headers['X-Line-Signature']

    # get request body as text
    body = request.get_data(as_text=True)
    app.logger.info("Request body: " + body)

    # handle webhook body
    try:
        handler.handle(body, signature)
    except ApiException as e:
        app.logger.warn("Got exception from LINE Messaging API: %s\n" % e.body)
    except InvalidSignatureError:
        abort(400)

    return 'OK'


# Admin endpoints for quota management
@app.route("/admin/quota/<user_id>", methods=['GET'])
def get_user_quota(user_id):
    """Get quota information for a specific user"""
    check_admin_auth()

    try:
        quota_info = QuotaManager.get_user_quota_info(user_id)
        return jsonify({
            'success': True,
            'data': quota_info
        }), 200
    except Exception as e:
        logger.error(f"Error getting quota for user {user_id}: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route("/admin/quota/<user_id>", methods=['PUT'])
def update_user_quota(user_id):
    """Update quota limits for a specific user"""
    check_admin_auth()

    try:
        data = request.get_json()
        daily_limit = data.get('daily_limit')
        monthly_limit = data.get('monthly_limit')

        quota_info = QuotaManager.update_user_limits(
            user_id,
            daily_limit=daily_limit,
            monthly_limit=monthly_limit
        )

        return jsonify({
            'success': True,
            'message': 'Quota limits updated successfully',
            'data': quota_info
        }), 200
    except Exception as e:
        logger.error(f"Error updating quota for user {user_id}: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route("/admin/quota/<user_id>/reset", methods=['POST'])
def reset_user_quota(user_id):
    """Reset quota for a specific user"""
    check_admin_auth()

    try:
        data = request.get_json() or {}
        reset_type = data.get('reset_type', 'both')  # 'daily', 'monthly', or 'both'

        quota_info = QuotaManager.reset_user_quota(user_id, reset_type)

        return jsonify({
            'success': True,
            'message': f'{reset_type.capitalize()} quota reset successfully',
            'data': quota_info
        }), 200
    except Exception as e:
        logger.error(f"Error resetting quota for user {user_id}: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route("/admin/quota/<user_id>/block", methods=['POST'])
def block_user(user_id):
    """Block a user from using the service"""
    check_admin_auth()

    try:
        data = request.get_json() or {}
        reason = data.get('reason', 'Quota abuse detected')

        quota_info = QuotaManager.block_user(user_id, reason)

        return jsonify({
            'success': True,
            'message': 'User blocked successfully',
            'data': quota_info
        }), 200
    except Exception as e:
        logger.error(f"Error blocking user {user_id}: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route("/admin/quota/<user_id>/unblock", methods=['POST'])
def unblock_user(user_id):
    """Unblock a user"""
    check_admin_auth()

    try:
        quota_info = QuotaManager.unblock_user(user_id)

        return jsonify({
            'success': True,
            'message': 'User unblocked successfully',
            'data': quota_info
        }), 200
    except Exception as e:
        logger.error(f"Error unblocking user {user_id}: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route("/admin/users", methods=['GET'])
def get_all_users():
    """Get summary of all users' quota status"""
    check_admin_auth()

    try:
        summary = QuotaManager.get_all_users_summary()
        return jsonify({
            'success': True,
            'data': summary
        }), 200
    except Exception as e:
        logger.error(f"Error getting users summary: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route("/admin/statistics/<user_id>", methods=['GET'])
def get_user_statistics(user_id):
    """Get usage statistics for a specific user"""
    check_admin_auth()

    try:
        days = request.args.get('days', 7, type=int)
        stats = QuotaManager.get_usage_statistics(user_id, days)

        return jsonify({
            'success': True,
            'data': stats
        }), 200
    except Exception as e:
        logger.error(f"Error getting statistics for user {user_id}: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route("/admin/statistics", methods=['GET'])
def get_all_statistics():
    """Get usage statistics for all users"""
    check_admin_auth()

    try:
        days = request.args.get('days', 7, type=int)
        stats = QuotaManager.get_usage_statistics(user_id=None, days=days)

        return jsonify({
            'success': True,
            'data': stats
        }), 200
    except Exception as e:
        logger.error(f"Error getting statistics: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@handler.add(MessageEvent, message=AudioMessageContent)
def handle_content_message(event):
    if isinstance(event.message, AudioMessageContent):
        ext = 'm4a'
    else:
        return

    user_id = event.source.user_id

    result_content = ''
    try:
        # Check and consume quota BEFORE processing
        try:
            remaining_quota = QuotaManager.check_and_consume_quota(user_id)
            logger.info(f"User {user_id} quota check passed. Remaining: {remaining_quota}")
        except UserBlockedException as e:
            logger.warning(f"Blocked user {user_id} attempted to use service")
            result_content = f'❌ 您的帳號已被封鎖\n原因: {e.blocked_reason or "濫用配額"}\n\n請聯繫管理員以了解更多資訊。'
            # Log the blocked attempt
            QuotaManager.log_api_call(user_id, 'openai_whisper', success=False, error_message='User blocked')
            raise  # Re-raise to skip processing
        except QuotaExceededException as e:
            logger.warning(f"User {user_id} exceeded quota")
            quota_info = e.quota_info or {}
            daily_remaining = quota_info.get('daily_remaining', 0)
            monthly_remaining = quota_info.get('monthly_remaining', 0)
            result_content = (
                f'⚠️ 配額已用完\n\n'
                f'您已達到使用限制：\n'
                f'📅 今日剩餘: {daily_remaining} 次\n'
                f'📆 本月剩餘: {monthly_remaining} 次\n\n'
                f'請稍後再試，或聯繫管理員提升配額。'
            )
            # Log the quota exceeded attempt
            QuotaManager.log_api_call(user_id, 'openai_whisper', success=False, error_message='Quota exceeded')
            raise  # Re-raise to skip processing

        with ApiClient(configuration) as api_client:
            line_bot_blob_api = MessagingApiBlob(api_client)
            message_content = line_bot_blob_api.get_message_content(message_id=event.message.id)

            # 讀取 M4A 檔案
            audio = AudioSegment.from_file(BytesIO(message_content), format="m4a")

            client = OpenAI(api_key=openai_api_key)

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as temp:
                audio.export(temp.name, format="wav")
                temp.seek(0)
                audio_file = open(temp.name, "rb")
                transcript = client.audio.transcriptions.create(
                  model="whisper-1",
                  file=audio_file,
                  response_format="text",
                )
                result_content = f'{transcript}'

                # Log successful API usage
                # Estimate cost: Whisper is $0.006 per minute
                # Assume average 30 seconds = 0.5 minutes = 0.3 cents
                QuotaManager.log_api_call(
                    user_id=user_id,
                    api_name='openai_whisper',
                    success=True,
                    estimated_cost=30  # 0.3 cents = 30 hundredths of a cent
                )
                logger.info(f"Successfully transcribed audio for user {user_id}")

    except (QuotaExceededException, UserBlockedException):
        # Already handled above, just pass the error message to user
        pass
    except Exception as e:
        logger.error(f"Error processing audio for user {user_id}: {e}")
        result_content = f'出現了一些錯誤，請稍後再試\n【{e}】'
        # Log failed API usage
        QuotaManager.log_api_call(
            user_id=user_id,
            api_name='openai_whisper',
            success=False,
            error_message=str(e)
        )


    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        line_bot_api.reply_message(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[
                    TextMessage(text=result_content.strip('\n').strip(' '))
                ]
            )
        )

if __name__ == "__main__":
    app.run()