"""
通用 API 路由模块
照片状态、列表、删除、天气等 API
"""
import json
import logging
import os
import ssl
import threading
import time
import urllib.request
from datetime import datetime

from flask import Blueprint, jsonify, request, session

from config import config
from services.database import AppStateDAO
from services.photo_service import PhotoService
from services.recommendation import get_force_show_state
from services.theme_catalog import public_groups, public_themes, theme_by_id, valid_theme_ids

logger = logging.getLogger(__name__)

api_bp = Blueprint('api', __name__, url_prefix='/api')

# 天气进程内缓存：多台设备同时唤醒时只出网一次，不让每台都占着线程等 Open-Meteo。
# TTL 内直接返回缓存；出网失败时保留上一次成功的值并标记 stale，短时失联不显示"暂无数据"。
WEATHER_TTL_SECONDS = 600
# 出网失败后的冷却时间：期间不再重试，直接返回 stale（有旧值）或错误，避免每个请求都阻塞重试
WEATHER_FAILURE_COOLDOWN_SECONDS = 60
_weather_cache: dict = {"fetched_at": 0.0, "payload": None, "failed_at": 0.0}
_weather_fetch_count = 0
# 多线程同时唤醒时只让一个线程出网，其余等待结果（双重检查加锁）
_weather_lock = threading.Lock()


def reset_weather_cache():
    """清空天气缓存与出网计数（测试与运维手动刷新用）。"""
    global _weather_fetch_count
    with _weather_lock:
        _weather_cache["fetched_at"] = 0.0
        _weather_cache["payload"] = None
        _weather_cache["failed_at"] = 0.0
        _weather_fetch_count = 0


def weather_fetch_count() -> int:
    """进程启动以来的天气出网次数。"""
    return _weather_fetch_count


def _fetch_weather() -> dict:
    """访问 Open-Meteo 取当前天气，返回 {'current': {...}}。"""
    url = f'https://api.open-meteo.com/v1/forecast?latitude={config.WEATHER_LAT}&longitude={config.WEATHER_LON}&current=temperature_2m,weather_code&timezone=auto'
    # 始终使用系统默认证书链进行 SSL 验证（与 _fetch_json 保持一致）
    ssl_context = ssl.create_default_context()
    with urllib.request.urlopen(url, timeout=5, context=ssl_context) as response:
        data = json.loads(response.read().decode())
    return {'current': data.get('current', {})}


def get_photo_index():
    """旧列表接口的读取入口，只从 SQLite 取。"""
    return PhotoService.get_photo_index()


def _legacy_list_response(photos):
    """v2 全表列表接口的统一收口。

    保留数组响应形状以兼容管理页；默认最多返回 500 条（可用 ?limit= 调整，
    上限 5000），并打 Deprecation 头提示迁移到 /api/photos、/api/gallery。
    """
    limit = request.args.get('limit', 500, type=int)
    if limit is None or limit <= 0:
        limit = 500
    limit = min(limit, 5000)
    resp = jsonify(photos[:limit])
    resp.headers['Cache-Control'] = 'no-store'
    resp.headers['Deprecation'] = 'true'
    resp.headers['Link'] = '</api/photos>; rel="successor-version"'
    return resp


DAILY_QUOTE_CACHE = {
    'date': None,
    'payload': None
}

LOCAL_DAILY_QUOTES = [
    ('风来听风，雨来听雨。', '禅语'),
    ('慢一点，万物自有节律。', '禅语'),
    ('行到水穷处，坐看云起时。', '王维'),
    ('山高月小，水落石出。', '苏轼'),
    ('花开有时，心安即归。', '题签'),
    ('一念放下，万般自在。', '禅语'),
]


def _fetch_json(url, timeout=4, headers=None):
    """通用 JSON 拉取（服务端，避免前端跨域问题）"""
    req = urllib.request.Request(url, headers=headers or {})
    # 始终使用系统默认证书链进行 SSL 验证
    ssl_context = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ssl_context) as response:
        return json.loads(response.read().decode('utf-8'))


def _build_quote_payload(text, source, provider, lang='zh'):
    clean_text = str(text or '').strip()
    if not clean_text:
        return None
    return {
        'text': clean_text,
        'source': str(source or '').strip() or '佚名',
        'provider': provider,
        'lang': lang,
        'date': datetime.now().strftime('%Y-%m-%d')
    }


def _quote_from_hitokoto():
    """主源：Hitokoto（一言）"""
    data = _fetch_json('https://v1.hitokoto.cn/?c=i&c=d&c=k&encode=json')
    text = data.get('hitokoto')
    from_who = data.get('from_who')
    from_name = data.get('from')
    if from_who and from_name:
        source = f'{from_who}《{from_name}》'
    elif from_name:
        source = from_name
    else:
        source = '一言'
    return _build_quote_payload(text, source, 'hitokoto', 'zh')


def _quote_from_jinrishici():
    """备用源：古诗词（gushi.ci）"""
    data = _fetch_json('https://v1.jinrishici.com/all.json')
    text = data.get('content')
    author = data.get('author')
    origin = data.get('origin')
    if author and origin:
        source = f'{author}《{origin}》'
    elif origin:
        source = origin
    elif author:
        source = author
    else:
        source = '古诗词'
    return _build_quote_payload(text, source, 'jinrishici', 'zh')


def _quote_from_zenquotes():
    """英文备用源：ZenQuotes"""
    data = _fetch_json('https://zenquotes.io/api/today')
    if isinstance(data, list) and data:
        item = data[0]
        return _build_quote_payload(item.get('q'), item.get('a'), 'zenquotes', 'en')
    return None


def _quote_from_favqs():
    """英文备用源：FavQs QOTD"""
    data = _fetch_json('https://favqs.com/api/qotd')
    quote = data.get('quote', {}) if isinstance(data, dict) else {}
    return _build_quote_payload(quote.get('body'), quote.get('author'), 'favqs', 'en')


def _quote_from_local_fallback():
    """最终兜底：本地静态句库（按日期轮换）"""
    day_of_year = datetime.now().timetuple().tm_yday
    text, source = LOCAL_DAILY_QUOTES[day_of_year % len(LOCAL_DAILY_QUOTES)]
    return _build_quote_payload(text, source, 'local', 'zh')


def _resolve_daily_quote(force_refresh=False):
    """获取每日一言（当天缓存 + 多源回退）"""
    today = datetime.now().strftime('%Y-%m-%d')
    cached = DAILY_QUOTE_CACHE.get('payload')
    if not force_refresh and DAILY_QUOTE_CACHE.get('date') == today and cached:
        return cached, True

    providers = (
        _quote_from_hitokoto,
        _quote_from_jinrishici,
        _quote_from_zenquotes,
        _quote_from_favqs,
    )

    payload = None
    for provider in providers:
        try:
            payload = provider()
            if payload:
                break
        except Exception as exc:
            logger.warning('Daily quote provider failed: %s (%s)', provider.__name__, exc)

    if not payload:
        payload = _quote_from_local_fallback()

    DAILY_QUOTE_CACHE['date'] = today
    DAILY_QUOTE_CACHE['payload'] = payload
    return payload, False


@api_bp.route('/status')
def get_status():
    """
    获取强制展示状态

    Returns:
        JSON: {force_url: str 或 null}
    """
    force_img, force_expiry = get_force_show_state()

    force_url = None
    if force_img and datetime.now().timestamp() < force_expiry:
        force_url = force_img

    resp = jsonify({'force_url': force_url})
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@api_bp.route('/all_photos')
def get_all_photos():
    """
    获取所有照片列表（带日期排序）

    Returns:
        JSON: [{url, date, month, tags, weight}, ...]
    """
    photo_index = get_photo_index()

    dated = [p for p in photo_index if p.get('date')]
    undated = [p for p in photo_index if not p.get('date')]

    dated.sort(key=lambda x: x['date'], reverse=True)
    undated.sort(key=lambda x: x['url'], reverse=True)

    return _legacy_list_response(undated + dated)


@api_bp.route('/update_photo', methods=['POST'])
def update_photo():
    """
    更新照片元数据

    Request JSON:
        - filename: 照片文件名
        - date: 拍摄日期
        - tags: 标签

    Returns:
        JSON: {message: str}
    """
    data = request.get_json()
    if not data:
        return jsonify({'error': '请求体不能为空'}), 400
    filename = data.get('filename')
    new_date = data.get('date')
    new_tags = data.get('tags', '')
    note_title = data.get('note_title')
    note_body = data.get('note_body')

    if not filename:
        return jsonify({'error': 'Missing filename'}), 400

    # 输入长度限制
    if new_tags and len(str(new_tags)) > 500:
        return jsonify({'error': '标签长度不能超过 500 个字符'}), 400
    if note_title and len(str(note_title)) > 200:
        return jsonify({'error': '便签标题长度不能超过 200 个字符'}), 400
    if note_body and len(str(note_body)) > 2000:
        return jsonify({'error': '便签正文长度不能超过 2000 个字符'}), 400

    row = PhotoService.find_by_url(filename)
    if not row or not row.get('id'):
        return jsonify({'error': '照片不存在'}), 404

    if new_date:
        try:
            datetime.strptime(new_date, '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'Invalid date format, expected YYYY-MM-DD'}), 400

    PhotoService.update_metadata(
        row['id'],
        date=new_date,
        tags=new_tags,
        note_title=note_title,
        note_body=note_body,
    )

    return jsonify({'message': 'Updated successfully'})


@api_bp.route('/images')
def get_images():
    """
    获取所有照片列表（用于管理后台）

    Returns:
        JSON: [{url, date, month, tags, weight}, ...]
    """
    photo_index = get_photo_index()
    sorted_index = sorted(
        photo_index,
        key=lambda x: (x['date'] or '0000-00-00', x['url']),
        reverse=True
    )
    return _legacy_list_response(sorted_index)


@api_bp.route('/images/<path:filename>', methods=['DELETE'])
def delete_image(filename):
    """
    删除照片

    Args:
        filename: 照片文件名（相对路径）

    Returns:
        JSON: {message: str} 或 {error: str}
    """
    from services.image import ImageValidator

    if not ImageValidator.is_allowed(filename):
        return jsonify({'error': 'Invalid filename'}), 400

    file_path = os.path.join(config.UPLOAD_FOLDER, filename)

    # Security check: strict path boundary check
    safe_root = os.path.abspath(config.UPLOAD_FOLDER) + os.sep
    target_path = os.path.abspath(file_path)
    if not target_path.startswith(safe_root):
        return jsonify({'error': 'Invalid path'}), 400

    if os.path.exists(file_path):
        try:
            os.remove(file_path)
            PhotoService.remove_by_url(filename)
            return jsonify({'message': 'File deleted successfully'})
        except Exception as e:
            logger.error(f'Failed to delete file: {e}')
            return jsonify({'error': '删除文件失败'}), 500
    else:
        return jsonify({'error': 'File not found'}), 404


@api_bp.route('/weather-config')
def weather_config():
    """
    返回天气配置和当前天气数据

    Returns:
        JSON: {enabled: bool, current?: dict, error?: str, stale?: bool}
    """
    if not config.WEATHER_ENABLED:
        return jsonify({'enabled': False})

    return _weather_response(_resolve_weather())


def _resolve_weather() -> dict:
    """取天气并处理缓存：TTL 内命中直接返回，过期则加锁后只让一个线程出网。

    出网失败进入 60 秒冷却：期间不再重试，有旧值返回 stale，没有则返回错误，
    避免上游故障时每个请求都阻塞 5 秒重试。
    """
    global _weather_fetch_count

    snapshot = dict(_weather_cache)
    if snapshot["payload"] is not None and time.time() - snapshot["fetched_at"] < WEATHER_TTL_SECONDS:
        return {'enabled': True, **snapshot["payload"]}

    with _weather_lock:
        # 双重检查：等锁期间其他线程可能已刷新
        cached = _weather_cache["payload"]
        now = time.time()
        if cached is not None and now - _weather_cache["fetched_at"] < WEATHER_TTL_SECONDS:
            return {'enabled': True, **cached}
        # 失败冷却期内：不再出网
        if now - _weather_cache["failed_at"] < WEATHER_FAILURE_COOLDOWN_SECONDS:
            if cached is not None:
                return {'enabled': True, **cached, 'stale': True}
            return {'enabled': True, 'error': '天气服务暂时不可用'}

        _weather_fetch_count += 1
        try:
            fresh = _fetch_weather()
        except Exception as e:
            logger.error(f'Weather API error: {e}')
            _weather_cache["failed_at"] = now
            # 出网失败：有上次成功的值就降级返回（stale 标记供前端识别），没有才报错
            if cached is not None:
                return {'enabled': True, **cached, 'stale': True}
            return {'enabled': True, 'error': '天气服务暂时不可用'}

        _weather_cache["fetched_at"] = now
        _weather_cache["payload"] = fresh
        _weather_cache["failed_at"] = 0.0
        return {'enabled': True, **fresh}


def _weather_response(payload: dict):
    """天气响应统一 no-store：缓存值与降级值也不允许浏览器或中间层再缓存一层。"""
    resp = jsonify(payload)
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@api_bp.route('/daily-quote')
def get_daily_quote():
    """
    获取每日一言

    Query:
        refresh=1  强制刷新（忽略当天缓存）

    Returns:
        JSON: {text, source, provider, lang, date, cached}
    """
    force_refresh = request.args.get('refresh', '0') == '1'
    payload, cached = _resolve_daily_quote(force_refresh=force_refresh)
    resp = jsonify({**payload, 'cached': cached})
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@api_bp.route('/theme', methods=['POST'])
def set_theme():
    """
    设置用户主题偏好

    Request JSON:
        - theme: 主题名称 (style1...style21|default，style5 已下线会自动转到 style4)

    Returns:
        JSON: {success: bool, theme: str}
    """
    data = request.get_json()
    if not data:
        return jsonify({'error': '请求体不能为空'}), 400
    theme = data.get('theme', 'default')
    resolved = theme_by_id(theme)
    if resolved is None:
        return jsonify({
            'error': 'Invalid theme',
            'valid_themes': valid_theme_ids(),
        }), 400

    session['theme'] = resolved['id']
    return jsonify({'success': True, 'theme': resolved['id']})


def _get_stored_favorites() -> list[str]:
    """读取并返回已校验的收藏主题 ID 列表"""
    raw = AppStateDAO.get_json('favorite_themes')
    if not isinstance(raw, list):
        return []
    valid_ids = set(valid_theme_ids())
    return [t for t in raw if isinstance(t, str) and t in valid_ids]


@api_bp.route('/theme')
def get_theme():
    """
    获取当前主题偏好与可用主题列表
    Returns:
        JSON: {theme: str, available_themes: list, groups: list, favorites: list}
    """
    current = theme_by_id(session.get('theme', 'default'))
    if current is None:
        current_theme = 'default'
    else:
        current_theme = current['id']
        if session.get('theme') != current_theme:
            session['theme'] = current_theme

    return jsonify({
        'theme': current_theme,
        'available_themes': public_themes(),
        'groups': public_groups(),
        'favorites': _get_stored_favorites(),
    })


@api_bp.route('/theme/favorites', methods=['GET'])
def get_favorite_themes():
    """获取当前收藏的主题列表"""
    return jsonify({
        'success': True,
        'favorites': _get_stored_favorites(),
    })


@api_bp.route('/theme/favorites', methods=['POST'])
def set_favorite_themes():
    """
    保存或更新用户收藏的主题列表
    Request JSON:
        - favorites: list[str]  # 全量更新收藏列表
        或者
        - theme: str, action: 'add' | 'remove' | 'toggle' # 单个增删/切换
    Returns:
        JSON: {success: bool, favorites: list[str]}
    """
    data = request.get_json()
    if not isinstance(data, dict):
        return jsonify({'error': '请求体必须是 JSON 对象'}), 400

    valid_ids = set(valid_theme_ids())
    current_favs = _get_stored_favorites()

    if 'favorites' in data and isinstance(data['favorites'], list):
        new_favs = []
        for t in data['favorites']:
            if isinstance(t, str) and t in valid_ids and t not in new_favs:
                new_favs.append(t)
        AppStateDAO.set_json('favorite_themes', new_favs)
        return jsonify({'success': True, 'favorites': new_favs})

    theme = data.get('theme')
    if not theme or theme not in valid_ids:
        return jsonify({
            'error': 'Invalid theme',
            'valid_themes': valid_theme_ids(),
        }), 400

    action = data.get('action', 'toggle')
    if action == 'add':
        if theme not in current_favs:
            current_favs.append(theme)
    elif action == 'remove':
        if theme in current_favs:
            current_favs.remove(theme)
    elif action == 'toggle':
        if theme in current_favs:
            current_favs.remove(theme)
        else:
            current_favs.append(theme)
    else:
        return jsonify({'error': f'Unsupported action: {action}'}), 400

    AppStateDAO.set_json('favorite_themes', current_favs)
    return jsonify({'success': True, 'favorites': current_favs})

