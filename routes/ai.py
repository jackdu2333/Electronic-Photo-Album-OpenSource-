"""经过认证的 AI 整理与片单管理接口。"""

import ipaddress

from flask import Blueprint, jsonify, request

from auth import auth
from services.ai_service import (
    AIError,
    analyze_photo,
    automation_status,
    generate_playlist,
    get_analysis,
    get_playlist,
    list_models,
    model_status,
    playlist_settings,
    review_photo,
    save_model_settings,
    set_automation_settings,
    set_playlist_settings,
)
from services.database import PhotoDAO

ai_bp = Blueprint('ai', __name__, url_prefix='/api/ai')


def _key_transport_allowed() -> bool:
    """仅信任直连 HTTPS 或本机 SSH 隧道；代理设置的真实公网 IP 不能伪装成本机。"""
    if request.is_secure:
        return True
    try:
        peer = ipaddress.ip_address(request.remote_addr or '')
        real = request.headers.get('X-Real-IP')
        return peer.is_loopback and (not real or ipaddress.ip_address(real).is_loopback)
    except ValueError:
        return False


@ai_bp.before_request
def require_auth():
    if not auth.authenticate():
        return auth.challenge()


@ai_bp.after_request
def no_store(response):
    response.headers['Cache-Control'] = 'no-store'
    return response


@ai_bp.errorhandler(AIError)
def bad_ai_request(exc):
    return jsonify({'error': str(exc)}), 400


@ai_bp.route('/config')
def get_config():
    return jsonify(model_status())


@ai_bp.route('/config', methods=['POST'])
def save_config():
    if not _key_transport_allowed():
        return jsonify({'error': '请通过 HTTPS 或 SSH 本地隧道提交 API Key'}), 403
    data = request.get_json(silent=True) or {}
    return jsonify(save_model_settings(
        str(data.get('provider', 'deepseek')),
        str(data.get('api_key') or ''),
        str(data.get('analysis_model') or ''),
        str(data.get('playlist_model') or ''),
    ))


@ai_bp.route('/automation', methods=['GET', 'POST'])
def automation():
    if request.method == 'GET':
        return jsonify(automation_status())
    data = request.get_json(silent=True) or {}
    return jsonify(set_automation_settings(
        data.get('auto_analyze') is True,
        data.get('auto_approve') is True,
        data.get('include_existing') is True,
    ))


@ai_bp.route('/models', methods=['POST'])
def get_models():
    data = request.get_json(silent=True) or {}
    if data.get('api_key') and not _key_transport_allowed():
        return jsonify({'error': '请通过 HTTPS 或 SSH 本地隧道提交 API Key'}), 403
    return jsonify({'models': list_models(str(data.get('provider', 'deepseek')), str(data.get('api_key') or ''))})


@ai_bp.route('/photos')
def get_photos():
    limit = min(max(request.args.get('limit', 24, type=int) or 24, 1), 60)
    offset = max(request.args.get('offset', 0, type=int) or 0, 0)
    rows = PhotoDAO.get_all_v3(limit=limit, offset=offset)
    photos = []
    for row in rows:
        photo_id = row.get('id')
        if not photo_id:
            continue
        analysis = get_analysis(photo_id)
        photos.append({
            'id': photo_id,
            'date': row.get('date'),
            'tags': row.get('tags') or '',
            'thumb_url': '/api/photos/' + photo_id + '/thumb?w=320',
            'ai_status': analysis['status'] if analysis else None,
            'captions_enabled': analysis['captions_enabled'] if analysis else False,
        })
    return jsonify({'items': photos, 'offset': offset, 'limit': limit})


@ai_bp.route('/photos/<photo_id>')
def get_photo_analysis(photo_id):
    if not PhotoDAO.get_by_id(photo_id):
        return jsonify({'error': '照片不存在'}), 404
    return jsonify({'analysis': get_analysis(photo_id)})


@ai_bp.route('/photos/<photo_id>/analyze', methods=['POST'])
def analyze(photo_id):
    data = request.get_json(silent=True) or {}
    return jsonify(analyze_photo(photo_id, force=data.get('force') is True))


@ai_bp.route('/photos/<photo_id>/review', methods=['POST'])
def review(photo_id):
    data = request.get_json(silent=True) or {}
    return jsonify({'analysis': review_photo(photo_id, str(data.get('action') or ''), data)})


@ai_bp.route('/playlist')
def playlist():
    settings = playlist_settings()
    return jsonify({'settings': settings, 'playlist': get_playlist(preset=settings['preset'])})


@ai_bp.route('/playlist/settings', methods=['POST'])
def playlist_set():
    data = request.get_json(silent=True) or {}
    return jsonify(set_playlist_settings(data.get('enabled') is True, str(data.get('preset') or 'today')))


@ai_bp.route('/playlist/generate', methods=['POST'])
def playlist_generate():
    data = request.get_json(silent=True) or {}
    preset = str(data.get('preset') or playlist_settings()['preset'])
    return jsonify(generate_playlist(preset, force=data.get('force') is True))
