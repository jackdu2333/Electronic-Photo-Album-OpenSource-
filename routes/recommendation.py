"""
推荐算法路由模块
V3.0 Memory Curator 多频道推荐引擎
"""
import logging
import time

from flask import Blueprint, jsonify

from services.ai_service import approved_captions, next_playlist_photo
from services.recommendation import RecommendationService, get_force_show_state

logger = logging.getLogger(__name__)

recommendation_bp = Blueprint('recommendation', __name__, url_prefix='/api')


@recommendation_bp.route('/get_photo')
def get_photo():
    """
    V3.0 Memory Curator 推荐路由

    返回下一张推荐照片，包含：
    - v3 字段：id, display_url, source_type
    - 推荐元数据：recommend_channel, recommend_reason
    - 兼容字段：url, date, month, tags, weight, view_count, is_salvaged

    Returns:
        JSON: 推荐照片或 404
    """
    force_img, force_expiry = get_force_show_state()
    if force_img and time.time() < force_expiry:
        photo = RecommendationService.get_next_photo()
    else:
        try:
            photo = next_playlist_photo()
        except Exception as exc:
            logger.warning('AI playlist playback failed; using rules: %s', type(exc).__name__)
            photo = None
    photo = photo or RecommendationService.get_next_photo()

    if not photo:
        return jsonify({'error': 'No photos available'}), 404

    if photo.get('id'):
        photo['ai_captions'] = approved_captions(photo['id'])

    resp = jsonify(photo)
    resp.headers['Cache-Control'] = 'no-store'
    return resp
