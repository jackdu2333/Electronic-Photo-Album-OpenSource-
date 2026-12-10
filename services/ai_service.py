"""可选的照片 AI 整理与每日策展服务。"""

import base64
import hashlib
import io
import json
import logging
import os
import re
import stat
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PIL import Image, ImageOps

from config import config
from services.database import AppStateDAO, PhotoDAO, get_db_connection
from services.photo_service import PhotoService

logger = logging.getLogger(__name__)
ANALYSIS_VERSION = 'photo-v1'
PLAYLIST_VERSION = 'playlist-v1'
PRESETS = {
    'today': '此刻相宜',
    'memory': '旧日重逢',
    'story': '连成故事',
    'discovery': '随心漫游',
}
PRESET_GOALS = {
    'today': '用今天的季节、日期、节假日和可用天气作为轻微线索，优先呼应当下，不要仅凭天气编造照片背景。',
    'memory': '先看往年同期和久未展示的照片，在年代之间留有节奏，不要连续堆砌同一年。',
    'story': '把已确认标签或场景相近的照片编成短段落，再自然过渡到下一段；不要假定照片人物身份。',
    'discovery': '让相邻照片在题材、年代或场景上有变化，穿插少见照片，避免连续相似。',
}
PLAYLIST_STATE_KEY = 'ai_playlist_settings'
AUTOMATION_STATE_KEY = 'ai_automation_settings'
PROVIDERS = {
    'deepseek': {
        'name': 'DeepSeek', 'base': 'https://api.deepseek.com',
        'default_image': 'deepseek-flash', 'default_text': 'deepseek-flash',
    },
    'opencode_go': {
        'name': 'OpenCode Go', 'base': 'https://opencode.ai/zen/go/v1',
        'default_image': 'deepseek-v4-flash-vision-exp', 'default_text': 'glm-5.3-flash',
    },
}
GO_CHAT_MODELS = {
    'glm-5.3-flash', 'glm-5.3', 'glm-5.2', 'kimi-k3', 'kimi-k2.7-code',
    'kimi-k2.6', 'longcat-2.0', 'deepseek-v4.1-flash', 'deepseek-v4-pro',
    'deepseek-v4-flash', 'deepseek-v4-flash-vision-exp', 'mimo-v2.6-flash',
    'mimo-v2.6-pro', 'mimo-v2.5', 'mimo-v2.5-pro', 'hy4-preview', 'hy3',
    'space-bunny-free', 'longcat-2.5-preview-free',
}
GO_IMAGE_MODELS = {'deepseek-v4.1-flash', 'deepseek-v4-flash-vision-exp'}


class AIError(Exception):
    pass


def _credentials_file() -> Path:
    configured = os.environ.get('AI_CREDENTIALS_FILE', '').strip()
    if configured:
        path = Path(configured).expanduser()
        if not path.is_absolute():
            raise AIError('AI_CREDENTIALS_FILE 必须是绝对路径')
        return path
    if os.name == 'posix':
        import pwd
        home = Path(pwd.getpwuid(os.geteuid()).pw_dir)
    else:
        home = Path.home()
    return home / '.local' / 'share' / 'photo-frame' / 'ai_credentials.json'


def _settings() -> Dict[str, Any]:
    path = _credentials_file()
    if path.exists():
        try:
            saved = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(saved, dict):
                return saved
        except (OSError, ValueError):
            logger.warning('AI settings file is unreadable')
    return {'provider': 'deepseek', 'api_key': os.environ.get('DEEPSEEK_API_KEY', '').strip()}


def model_status() -> Dict[str, Any]:
    settings = _settings()
    provider = settings.get('provider', 'deepseek')
    if provider not in PROVIDERS:
        provider = 'deepseek'
    provider_info = PROVIDERS[provider]
    return {
        'configured': bool(settings.get('api_key')),
        'provider': provider,
        'analysis_model': settings.get('analysis_model') or provider_info['default_image'],
        'playlist_model': settings.get('playlist_model') or provider_info['default_text'],
        'providers': {key: value['name'] for key, value in PROVIDERS.items()},
        'presets': PRESETS,
    }


def automation_settings() -> Dict[str, Any]:
    state = AppStateDAO.get_json(AUTOMATION_STATE_KEY) or {}
    try:
        after_rowid = max(0, int(state.get('after_rowid', 0)))
    except (TypeError, ValueError):
        after_rowid = 0
    return {
        'auto_analyze': state.get('auto_analyze') is True,
        'auto_approve': state.get('auto_approve') is True,
        'include_existing': state.get('include_existing') is True,
        'after_rowid': after_rowid,
    }


def automation_status() -> Dict[str, Any]:
    settings = automation_settings()
    queued = failed = 0
    if settings['auto_analyze']:
        conn = get_db_connection()
        try:
            row = conn.execute('''
                SELECT
                    SUM(CASE WHEN COALESCE(t.attempt_count, 0) < 3 THEN 1 ELSE 0 END) AS queued,
                    SUM(CASE WHEN COALESCE(t.attempt_count, 0) >= 3 THEN 1 ELSE 0 END) AS failed
                FROM photos p
                LEFT JOIN photo_ai a ON a.photo_id = p.id
                LEFT JOIN ai_auto_attempts t ON t.photo_id = p.id
                WHERE p.rowid > ? AND p.id IS NOT NULL
                    AND (p.missing = 0 OR p.missing IS NULL) AND a.photo_id IS NULL
            ''', (settings['after_rowid'],)).fetchone()
            queued = int(row['queued'] or 0)
            failed = int(row['failed'] or 0)
        finally:
            conn.close()
    return {**settings, 'queued': queued, 'failed': failed}


def set_automation_settings(auto_analyze: bool, auto_approve: bool,
                            include_existing: bool = False) -> Dict[str, Any]:
    current = automation_settings()
    enabled = bool(auto_analyze)
    if enabled and not model_status()['configured']:
        raise AIError('请先配置 API Key')
    include_existing = bool(include_existing)
    after_rowid = 0 if include_existing else current['after_rowid']
    if enabled and not include_existing and (
        not current['auto_analyze'] or current['include_existing']
    ):
        conn = get_db_connection()
        try:
            row = conn.execute('SELECT COALESCE(MAX(rowid), 0) AS rowid FROM photos').fetchone()
            after_rowid = int(row['rowid'] if row else 0)
        finally:
            conn.close()
    AppStateDAO.set_json(AUTOMATION_STATE_KEY, {
        'auto_analyze': enabled,
        'auto_approve': bool(auto_approve),
        'include_existing': include_existing,
        'after_rowid': after_rowid,
    })

    # 开启自动通过时，把此前停在 pending 的存量分析一并启用。
    # 这些照片在旧设置下已分析完成，只差批准；不升级则永远无法上屏
    # （自动分析候选集只取无 photo_ai 记录的照片，pending 不会被重跑）。
    # reviewed_at 非空的 pending 记录曾有人工决定（如主动停用短句），自动化不得覆盖。
    if bool(auto_approve):
        conn = get_db_connection()
        try:
            cursor = conn.execute(
                "UPDATE photo_ai SET status='approved', captions_enabled=1 "
                "WHERE status='pending' AND reviewed_at IS NULL"
            )
            upgraded = cursor.rowcount
            conn.commit()
        finally:
            conn.close()
        if upgraded:
            logger.info('auto_approve enabled: upgraded %d pending analyses', upgraded)
    return automation_status()


def save_model_settings(provider: str, api_key: str = '', analysis_model: str = '', playlist_model: str = '') -> Dict[str, Any]:
    if provider not in PROVIDERS:
        raise AIError('未知模型服务商')
    current = _settings()
    if provider != current.get('provider') and not api_key:
        raise AIError('切换服务商时请提供新的 API Key')
    key = api_key.strip() or current.get('api_key', '')
    if not key:
        raise AIError('API Key 不能为空')
    if len(key) > 512 or '\n' in key or '\r' in key:
        raise AIError('API Key 格式无效')
    models = list_models(provider, api_key=key)
    image_ids = {item['id'] for item in models if item['image']}
    text_ids = {item['id'] for item in models if item['text']}
    image = analysis_model or PROVIDERS[provider]['default_image']
    text_model = playlist_model or PROVIDERS[provider]['default_text']
    if image not in image_ids:
        raise AIError('当前服务商没有可用的照片理解模型')
    if text_model not in text_ids:
        raise AIError('当前服务商没有可用的片单模型')
    data = {'provider': provider, 'api_key': key, 'analysis_model': image, 'playlist_model': text_model}
    path = _credentials_file()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not os.environ.get('AI_CREDENTIALS_FILE', '').strip():
        os.chmod(path.parent, 0o700)
    temp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        descriptor = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
            json.dump(data, handle, ensure_ascii=False)
        os.replace(temp, path)
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    finally:
        if temp.exists():
            temp.unlink()
    return model_status()


def list_models(provider: str, api_key: str = '') -> List[Dict[str, Any]]:
    if provider not in PROVIDERS:
        raise AIError('未知模型服务商')
    key = api_key or (_settings().get('api_key', '') if _settings().get('provider') == provider else '')
    headers = {'User-Agent': 'photo-frame-curator/1.0'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    request = urllib.request.Request(PROVIDERS[provider]['base'] + '/models', headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise AIError('模型列表过大')
        rows = json.loads(raw)['data']
        if not isinstance(rows, list):
            raise ValueError('invalid models')
    except urllib.error.HTTPError as exc:
        raise AIError(f'模型列表获取失败（HTTP {exc.code}）') from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
        raise AIError('无法获取模型列表') from exc
    result = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('id'), str):
            continue
        model_id = row['id']
        if provider == 'opencode_go':
            text_capable = model_id in GO_CHAT_MODELS
            image_capable = model_id in GO_IMAGE_MODELS
        else:
            modalities = row.get('input_modalities') or ['text']
            text_capable = 'text' in modalities
            image_capable = 'image' in modalities
        if text_capable or image_capable:
            result.append({'id': model_id, 'name': row.get('name') or model_id,
                           'text': text_capable, 'image': image_capable})
    return sorted(result, key=lambda item: item['name'].lower())


def _json_object_from_text(content: str) -> Dict[str, Any]:
    """兼容模型在 JSON 前后附带的简短说明或 Markdown 围栏。"""
    content = content.strip()
    if content.startswith('```'):
        content = re.sub(r'^```(?:json)?\s*|\s*```$', '', content).strip()
    decoder = json.JSONDecoder()
    for index, char in enumerate(content):
        if char != '{':
            continue
        try:
            result, _end = decoder.raw_decode(content, index)
        except json.JSONDecodeError:
            continue
        if isinstance(result, dict):
            return result
    raise ValueError('no JSON object')


def _ask_model(messages: List[Dict[str, Any]], purpose: str, timeout: int = 20) -> tuple[Dict[str, Any], Dict[str, int]]:
    if not model_status()['configured']:
        raise AIError('请先在 AI 管理页配置 API Key')
    settings = _settings()
    provider = settings['provider']
    model = settings['analysis_model'] if purpose == 'analysis' else settings['playlist_model']
    # 关闭思考模式：推理会占用输出额度，导致 JSON 被截断，也会白白消耗 token。
    payload = json.dumps({
        'model': model,
        'messages': messages,
        'temperature': 0,
        'max_tokens': 1600,
        'response_format': {'type': 'json_object'},
        'thinking': {'type': 'disabled'},
    }, ensure_ascii=False).encode('utf-8')
    headers = {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + settings['api_key'],
            'User-Agent': 'photo-frame-curator/1.0',
    }
    if provider == 'opencode_go':
        headers['x-opencode-session'] = str(uuid.uuid4())
    req = urllib.request.Request(
        PROVIDERS[provider]['base'] + '/chat/completions', data=payload, method='POST', headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read(1024 * 1024 + 1)
    except urllib.error.HTTPError as exc:
        raise AIError(f'模型服务返回 HTTP {exc.code}') from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AIError('模型服务连接失败或超时') from exc
    if len(raw) > 1024 * 1024:
        raise AIError('模型响应过大')
    body = None
    content = None
    try:
        body = json.loads(raw)
        message = body['choices'][0]['message']
        content = message.get('content') if isinstance(message, dict) else None
        if isinstance(content, str) and content.strip():
            result = _json_object_from_text(content)
        else:
            reasoning = message.get('reasoning_content') if isinstance(message, dict) else None
            if not isinstance(reasoning, str) or not reasoning.strip():
                raise ValueError('non-text response')
            result = _json_object_from_text(reasoning)
        usage = body.get('usage') or {}
        return result, {
            'input_tokens': int(usage.get('prompt_tokens') or 0),
            'output_tokens': int(usage.get('completion_tokens') or 0),
        }
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        choice = body.get('choices', [{}])[0] if isinstance(body, dict) else {}
        message = choice.get('message') if isinstance(choice, dict) else {}
        reasoning = message.get('reasoning_content') if isinstance(message, dict) else None
        usage = body.get('usage') if isinstance(body, dict) else {}
        logger.warning(
            'AI JSON response invalid: provider=%s model=%s finish=%s content_type=%s '
            'content_chars=%s reasoning_chars=%s output_tokens=%s',
            provider, model, choice.get('finish_reason') if isinstance(choice, dict) else None,
            type(content).__name__, len(content) if isinstance(content, str) else 0,
            len(reasoning) if isinstance(reasoning, str) else 0,
            usage.get('completion_tokens') if isinstance(usage, dict) else None,
        )
        raise AIError('模型未返回有效 JSON') from exc


def _clean_strings(value: Any, minimum: int, maximum: int, max_length: int) -> List[str]:
    if not isinstance(value, list):
        raise AIError('模型结果数量不符合要求')
    cleaned = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            continue
        text = item.strip()[:max_length]
        if text not in cleaned:
            cleaned.append(text)
        if len(cleaned) == maximum:
            break
    if len(cleaned) < minimum:
        raise AIError('模型结果数量不符合要求')
    return cleaned


def _analysis_record(row: Any) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    item = dict(row)
    for key in ('tags_json', 'captions_json', 'reviewed_tags_json', 'reviewed_captions_json'):
        value = item.pop(key)
        item[key.removesuffix('_json')] = json.loads(value) if value else None
    item['captions_enabled'] = bool(item['captions_enabled'])
    return item


def get_analysis(photo_id: str) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        return _analysis_record(conn.execute('SELECT * FROM photo_ai WHERE photo_id = ?', (photo_id,)).fetchone())
    finally:
        conn.close()


def final_content(photo_id: str) -> Dict[str, Any]:
    analysis = get_analysis(photo_id)
    if not analysis:
        return {
            'tags': [], 'description': '', 'captions': [], 'captions_enabled': False,
            'source': 'none', 'model': '', 'status': 'unprocessed',
        }
    reviewed = any(analysis[key] is not None for key in (
        'reviewed_tags', 'reviewed_description', 'reviewed_captions',
    ))
    return {
        'tags': analysis['reviewed_tags'] if analysis['reviewed_tags'] is not None else analysis['tags'],
        'description': analysis['reviewed_description']
        if analysis['reviewed_description'] is not None else analysis['description'],
        'captions': analysis['reviewed_captions']
        if analysis['reviewed_captions'] is not None else analysis['captions'],
        'captions_enabled': analysis['captions_enabled'],
        'source': 'manual' if analysis['model'] == 'manual' else ('reviewed' if reviewed else 'ai'),
        'model': analysis['model'],
        'status': analysis['status'],
    }


def save_final_content(photo_id: str, tags: Any, description: Any, captions: Any,
                       captions_enabled: bool) -> Dict[str, Any]:
    if not PhotoDAO.get_by_id(photo_id):
        raise AIError('照片不存在')
    if not isinstance(tags, list) or len(tags) > 8:
        raise AIError('画面标签最多8个')
    clean_tags = []
    for item in tags:
        if not isinstance(item, str) or len(item.strip()) > 24:
            raise AIError('画面标签长度应为1到24字')
        if item.strip() and item.strip() not in clean_tags:
            clean_tags.append(item.strip())
    if not isinstance(description, str) or len(description.strip()) > 120:
        raise AIError('场景描述不能超过120字')
    if not isinstance(captions, list) or len(captions) > 5:
        raise AIError('短句最多5条')
    clean_captions = []
    for item in captions:
        if not isinstance(item, str) or len(item.strip()) > 40:
            raise AIError('每条短句不能超过40字')
        if item.strip() and item.strip() not in clean_captions:
            clean_captions.append(item.strip())
    enabled = bool(captions_enabled and clean_captions)
    conn = get_db_connection()
    try:
        existing = conn.execute('SELECT photo_id FROM photo_ai WHERE photo_id=?', (photo_id,)).fetchone()
        if existing:
            conn.execute('''UPDATE photo_ai SET reviewed_tags_json=?, reviewed_description=?,
                reviewed_captions_json=?, status='approved', captions_enabled=?,
                reviewed_at=CURRENT_TIMESTAMP WHERE photo_id=?''', (
                json.dumps(clean_tags, ensure_ascii=False), description.strip(),
                json.dumps(clean_captions, ensure_ascii=False), int(enabled), photo_id,
            ))
        else:
            conn.execute('''INSERT INTO photo_ai (
                photo_id, fingerprint, model, tags_json, description, captions_json,
                reviewed_tags_json, reviewed_description, reviewed_captions_json,
                status, captions_enabled, reviewed_at
            ) VALUES (?, 'manual', 'manual', '[]', '', '[]', ?, ?, ?, 'approved', ?, CURRENT_TIMESTAMP)''', (
                photo_id, json.dumps(clean_tags, ensure_ascii=False), description.strip(),
                json.dumps(clean_captions, ensure_ascii=False), int(enabled),
            ))
        conn.commit()
    finally:
        conn.close()
    return final_content(photo_id)


def _claim_analysis(photo_id: str, fingerprint: str) -> bool:
    """原子领取分析任务：成功返回 True；已有 10 分钟内的进行中领取则返回 False。

    领取状态记录在 task_status（独立于人工审核的 status，人工确认不会解锁任务），
    崩溃遗留的占位在锁窗口过期后可被重新领取。
    """
    conn = get_db_connection()
    try:
        cursor = conn.execute('''
            INSERT INTO photo_ai (photo_id, fingerprint, model, tags_json, description,
                captions_json, status, captions_enabled, task_status, analyzed_at)
            VALUES (?, ?, 'analyzing', '[]', '', '[]', 'pending', 0, 'analyzing', CURRENT_TIMESTAMP)
            ON CONFLICT(photo_id) DO UPDATE SET
                task_status='analyzing', fingerprint=excluded.fingerprint,
                analyzed_at=CURRENT_TIMESTAMP
            WHERE COALESCE(photo_ai.task_status, 'done') != 'analyzing'
                OR photo_ai.analyzed_at <= datetime('now', '-600 seconds')
        ''', (photo_id, fingerprint))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def _mark_analysis_failed(photo_id: str) -> None:
    """模型调用失败：任务标记为 failed，等待自动队列按退避策略重试。"""
    conn = get_db_connection()
    try:
        conn.execute(
            "UPDATE photo_ai SET task_status='failed' "
            "WHERE photo_id=? AND task_status='analyzing'",
            (photo_id,),
        )
        conn.commit()
    finally:
        conn.close()


def _persist_analysis(photo_id: str, fingerprint: str, tags: list, description: str,
                      captions: list, status: str, captions_enabled: int,
                      usage: Dict[str, Any]) -> None:
    """写入分析结果。

    UPSERT 不触碰 reviewed_* 与 reviewed_at：模型等待期间产生的人工确认内容必须保留。
    status 与 captions_enabled 在同一语句内按当前行的人工标记合并：
    曾有人工决定（reviewed_at 非空）的记录保留现有审核与展示状态——
    人工操作可能发生在模型等待期间，不能只依赖调用前的读取；
    从未有人工决定的新照片继续使用自动批准规则。
    """
    conn = get_db_connection()
    try:
        conn.execute('''
            INSERT INTO photo_ai (photo_id, fingerprint, model, tags_json, description, captions_json,
                status, captions_enabled, task_status, input_tokens, output_tokens)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'done', ?, ?)
            ON CONFLICT(photo_id) DO UPDATE SET fingerprint=excluded.fingerprint, model=excluded.model,
                tags_json=excluded.tags_json, description=excluded.description, captions_json=excluded.captions_json,
                status=CASE WHEN photo_ai.reviewed_at IS NULL THEN excluded.status ELSE photo_ai.status END,
                captions_enabled=CASE WHEN photo_ai.reviewed_at IS NULL THEN excluded.captions_enabled
                                      ELSE photo_ai.captions_enabled END,
                task_status='done', input_tokens=excluded.input_tokens,
                output_tokens=excluded.output_tokens, analyzed_at=CURRENT_TIMESTAMP
        ''', (photo_id, fingerprint, model_status()['analysis_model'], json.dumps(tags, ensure_ascii=False),
              description.strip(), json.dumps(captions, ensure_ascii=False), status, captions_enabled,
              usage['input_tokens'], usage['output_tokens']))
        conn.commit()
    finally:
        conn.close()


def analyze_photo(photo_id: str, force: bool = False) -> Dict[str, Any]:
    photo = PhotoDAO.get_by_id(photo_id)
    path = PhotoService.get_image_path(photo_id) if photo else None
    if not photo or photo.get('missing') or not path or not os.path.isfile(path):
        raise AIError('照片不存在或原图不可用')
    try:
        with Image.open(path) as source:
            # JPEG 可先在解码阶段降采样；其他格式超出上限时拒绝分析，避免小内存服务器瞬时 OOM。
            source.draft('RGB', (1024, 1024))
            if source.width * source.height > 32_000_000:
                raise AIError('照片像素过高，请先压缩副本再分析')
            source.thumbnail((1024, 1024))
            image = ImageOps.exif_transpose(source)
            output = io.BytesIO()
            image.convert('RGB').save(output, 'JPEG', quality=78, optimize=True)
            image_bytes = output.getvalue()
    except (OSError, ValueError) as exc:
        raise AIError('无法读取照片') from exc
    context = {'date': photo.get('date') or '', 'tags': (photo.get('tags') or '')[:160]}
    fingerprint = hashlib.sha256(
        image_bytes + json.dumps(context, ensure_ascii=False, sort_keys=True).encode() + ANALYSIS_VERSION.encode()
    ).hexdigest()
    existing = get_analysis(photo_id)
    if (
        existing and existing['fingerprint'] == fingerprint and not force
        # 进行中/失败的任务占位不是成功缓存：analyzing 等待或重新领取，failed 走重试
        and existing.get('task_status') not in ('analyzing', 'failed')
    ):
        return {**existing, 'reused': True}
    if not _claim_analysis(photo_id, fingerprint):
        # 另一个执行者正在分析同一照片：不重复调用模型，返回现有内容
        current = get_analysis(photo_id) or {}
        return {**current, 'reused': True, 'in_progress': True}
    try:
        result, usage = _ask_model([
            {'role': 'system', 'content': (
                '你是家庭相册整理助手。只根据可见事实和给定元数据推断，避免编造人物身份、地点、事件。'
                '不要输出思考过程或说明，只返回 JSON 对象：'
                '{"tags":[恰好4个简短标签],"description":"不超过120字的客观场景描述",'
                '"captions":[恰好4句各不超过40字的优美中文短句]}。短句贴合画面，避免虚构具体关系。'
            )},
            {'role': 'user', 'content': [
                {'type': 'text', 'text': '已确认元数据：' + json.dumps(context, ensure_ascii=False)},
                {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(image_bytes).decode()}},
            ]},
        ], purpose='analysis', timeout=25)
    except Exception:
        _mark_analysis_failed(photo_id)
        raise
    logger.info(
        'AI photo response shape: tag_count=%s caption_count=%s',
        len(result.get('tags')) if isinstance(result.get('tags'), list) else None,
        len(result.get('captions')) if isinstance(result.get('captions'), list) else None,
    )
    tags = _clean_strings(result.get('tags'), 2, 6, 24)
    captions = _clean_strings(result.get('captions'), 3, 5, 40)
    description = result.get('description')
    if not isinstance(description, str) or not 1 <= len(description.strip()) <= 120:
        raise AIError('模型描述不符合要求')
    auto_approve = automation_settings()['auto_approve']
    status = 'approved' if auto_approve else 'pending'
    captions_enabled = 1 if auto_approve else 0
    _persist_analysis(photo_id, fingerprint, tags, description, captions,
                      status, captions_enabled, usage)
    return {**get_analysis(photo_id), 'reused': False}


def review_photo(photo_id: str, action: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if action not in ('approve', 'reject', 'disable', 'delete'):
        raise AIError('审核操作无效')
    existing = get_analysis(photo_id)
    if not existing:
        raise AIError('尚无 AI 分析结果')
    conn = get_db_connection()
    try:
        if action == 'delete':
            conn.execute('DELETE FROM photo_ai WHERE photo_id = ?', (photo_id,))
            conn.commit()
            return None
        if action == 'approve':
            tags = _clean_strings(data.get('tags', existing['reviewed_tags'] or existing['tags']), 1, 8, 24)
            captions = _clean_strings(data.get('captions', existing['reviewed_captions'] or existing['captions']), 1, 5, 40)
            description = data.get('description', existing['reviewed_description'] or existing['description'])
            if not isinstance(description, str) or not 1 <= len(description.strip()) <= 120:
                raise AIError('描述长度应为 1 到 120 字')
            conn.execute('''UPDATE photo_ai SET reviewed_tags_json=?, reviewed_description=?,
                reviewed_captions_json=?, status='approved', captions_enabled=?, reviewed_at=CURRENT_TIMESTAMP
                WHERE photo_id=?''', (json.dumps(tags, ensure_ascii=False), description.strip(),
                json.dumps(captions, ensure_ascii=False), int(bool(data.get('captions_enabled', True))), photo_id))
        elif action == 'reject':
            conn.execute("UPDATE photo_ai SET status='rejected', captions_enabled=0, reviewed_at=CURRENT_TIMESTAMP WHERE photo_id=?", (photo_id,))
        else:
            # 停用是人工决定：写 reviewed_at 让模型写回的合并逻辑识别并保留该决定
            # （否则无法区分「系统默认未启用」与「用户主动停用」，分析返回会重新启用）
            conn.execute('UPDATE photo_ai SET captions_enabled=0, reviewed_at=CURRENT_TIMESTAMP WHERE photo_id=?', (photo_id,))
        conn.commit()
    finally:
        conn.close()
    return get_analysis(photo_id)


def approved_captions(photo_id: str) -> List[str]:
    conn = get_db_connection()
    try:
        row = conn.execute("""SELECT COALESCE(reviewed_captions_json, captions_json) AS captions_json
            FROM photo_ai WHERE photo_id=? AND status='approved' AND captions_enabled=1""", (photo_id,)).fetchone()
        return json.loads(row['captions_json']) if row and row['captions_json'] else []
    finally:
        conn.close()


def auto_analysis_queue_depth() -> Dict[str, Any]:
    """待自动分析的照片数量（只读，供健康检查与运维观测）。

    口径与 process_auto_analysis 的挑选条件一致：可见、尚未成功分析、重试未超限的照片。
    另给出其中因失败次数达上限而被搁置的数量。
    """
    conn = get_db_connection()
    try:
        base = '''
            FROM photos p
            LEFT JOIN photo_ai a ON a.photo_id = p.id
            LEFT JOIN ai_auto_attempts t ON t.photo_id = p.id
            WHERE p.id IS NOT NULL
                AND (p.missing = 0 OR p.missing IS NULL)
        '''
        eligible = conn.execute(
            f'''SELECT COUNT(*) {base}
                AND (a.photo_id IS NULL OR a.task_status = 'failed')
                AND COALESCE(t.attempt_count, 0) < 3'''
        ).fetchone()[0]
        exhausted = conn.execute(
            f'''SELECT COUNT(*) {base}
                AND (a.photo_id IS NULL OR a.task_status = 'failed')
                AND COALESCE(t.attempt_count, 0) >= 3'''
        ).fetchone()[0]
        in_progress = conn.execute(
            "SELECT COUNT(*) FROM photo_ai WHERE task_status = 'analyzing'"
        ).fetchone()[0]
    finally:
        conn.close()
    return {'pending': int(eligible), 'exhausted': int(exhausted), 'analyzing': int(in_progress)}


def process_auto_analysis(limit: int = 3) -> Dict[str, Any]:
    settings = automation_settings()
    if not settings['auto_analyze']:
        return {'processed': 0, 'failed': 0, 'skipped': 'disabled'}
    if not model_status()['configured']:
        return {'processed': 0, 'failed': 0, 'skipped': 'not_configured'}
    limit = min(max(int(limit), 1), 10)
    conn = get_db_connection()
    try:
        rows = conn.execute('''
            SELECT p.id
            FROM photos p
            LEFT JOIN photo_ai a ON a.photo_id = p.id
            LEFT JOIN ai_auto_attempts t ON t.photo_id = p.id
            WHERE p.rowid > ? AND p.id IS NOT NULL
                AND (p.missing = 0 OR p.missing IS NULL)
                AND (a.photo_id IS NULL OR a.task_status = 'failed')
                AND COALESCE(t.attempt_count, 0) < 3
                AND (t.next_attempt_at IS NULL OR t.next_attempt_at <= CURRENT_TIMESTAMP)
            ORDER BY p.rowid ASC
            LIMIT ?
        ''', (settings['after_rowid'], limit)).fetchall()
    finally:
        conn.close()

    processed = failed = 0
    for row in rows:
        photo_id = row['id']
        try:
            outcome = analyze_photo(photo_id)
            conn = get_db_connection()
            try:
                conn.execute('DELETE FROM ai_auto_attempts WHERE photo_id=?', (photo_id,))
                conn.commit()
            finally:
                conn.close()
            # 领取失败（其他执行者分析中）不计为本轮成果
            if not outcome.get('in_progress'):
                processed += 1
        except Exception as exc:
            failed += 1
            message = str(exc).strip()[:200] or type(exc).__name__
            conn = get_db_connection()
            try:
                previous = conn.execute(
                    'SELECT attempt_count FROM ai_auto_attempts WHERE photo_id=?', (photo_id,)
                ).fetchone()
                attempt_count = int(previous['attempt_count'] if previous else 0) + 1
                retry_minutes = (15, 60, 240)[min(attempt_count, 3) - 1]
                conn.execute('''
                    INSERT INTO ai_auto_attempts
                        (photo_id, attempt_count, next_attempt_at, last_error, attempted_at)
                    VALUES (?, ?, datetime('now', ?), ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(photo_id) DO UPDATE SET
                        attempt_count=excluded.attempt_count,
                        next_attempt_at=excluded.next_attempt_at,
                        last_error=excluded.last_error,
                        attempted_at=CURRENT_TIMESTAMP
                ''', (photo_id, attempt_count, f'+{retry_minutes} minutes', message))
                conn.commit()
            finally:
                conn.close()
            logger.warning('Automatic photo analysis failed for %s: %s', photo_id, message)
    return {'processed': processed, 'failed': failed, 'skipped': None}


def playlist_settings() -> Dict[str, Any]:
    state = AppStateDAO.get_json(PLAYLIST_STATE_KEY) or {}
    preset = state.get('preset', 'today')
    return {'enabled': state.get('enabled') is True, 'preset': preset if preset in PRESETS else 'today'}


def set_playlist_settings(enabled: bool, preset: str) -> Dict[str, Any]:
    if preset not in PRESETS:
        raise AIError('未知片单风格')
    state = {'enabled': bool(enabled), 'preset': preset}
    AppStateDAO.set_json(PLAYLIST_STATE_KEY, state)
    return state


def _local_today() -> date:
    try:
        return datetime.now(ZoneInfo(config.AI_TIMEZONE)).date()
    except ZoneInfoNotFoundError:
        logger.warning('Unknown AI timezone; using server local date')
        return date.today()


def _today_context() -> Dict[str, str]:
    today = _local_today()
    festivals = {'01-01': '元旦', '05-01': '劳动节', '10-01': '国庆节'}
    context = {'date': today.isoformat(), 'weekday': '一二三四五六日'[today.weekday()]}
    holiday = festivals.get(today.strftime('%m-%d'))
    if holiday:
        context['holiday'] = holiday
    if config.WEATHER_ENABLED:
        url = (
            'https://api.open-meteo.com/v1/forecast?latitude=' + str(config.WEATHER_LAT)
            + '&longitude=' + str(config.WEATHER_LON)
            + '&current=temperature_2m,weather_code&timezone=auto'
        )
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                weather = json.loads(response.read(65536)).get('current') or {}
            if isinstance(weather.get('temperature_2m'), (int, float)):
                context['temperature_c'] = str(round(weather['temperature_2m']))
            if isinstance(weather.get('weather_code'), int):
                context['weather_code'] = str(weather['weather_code'])
        except (OSError, ValueError):
            pass
    return context


def _playlist_candidates(day: str, preset: str) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        select = '''
            SELECT p.id, p.date, p.tags, p.view_count,
                COALESCE(a.reviewed_description, a.description) AS scene
            FROM photos p LEFT JOIN photo_ai a ON a.photo_id=p.id AND a.status='approved'
            WHERE p.id IS NOT NULL AND (p.missing=0 OR p.missing IS NULL)
        '''
        if preset == 'story':
            anchor = conn.execute('''SELECT tags FROM photos WHERE tags IS NOT NULL AND tags != ''
                AND (missing=0 OR missing IS NULL) ORDER BY RANDOM() LIMIT 1''').fetchone()
            tag = re.split(r'[\s,，;；|、/]+', anchor['tags'].strip())[0] if anchor else ''
            if tag:
                escaped = tag.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
                rows = conn.execute(select + " AND p.tags LIKE ? ESCAPE '\\' ORDER BY COALESCE(p.view_count,0), RANDOM() LIMIT 18", ('%' + escaped + '%',)).fetchall()
                found = [dict(row) for row in rows]
                if found:
                    placeholders = ','.join('?' for _ in found)
                    more = conn.execute(select + f' AND p.id NOT IN ({placeholders}) ORDER BY RANDOM() LIMIT ?',
                                        [item['id'] for item in found] + [30 - len(found)]).fetchall()
                    return found + [dict(row) for row in more]
        if preset == 'today':
            order = '''CASE WHEN substr(p.date,6,5)=substr(?,6,5) THEN 0 ELSE 1 END,
                CASE WHEN p.month=CAST(substr(?,6,2) AS INTEGER) THEN 0 ELSE 1 END,
                COALESCE(p.view_count,0), RANDOM()'''
            params = (day, day)
        elif preset == 'memory':
            order = '''CASE WHEN substr(p.date,6,5)=substr(?,6,5) THEN 0 ELSE 1 END,
                COALESCE(p.view_count,0), p.date ASC, RANDOM()'''
            params = (day,)
        elif preset == 'discovery':
            order = 'RANDOM()'
            params = ()
        else:
            order = 'COALESCE(p.view_count,0), RANDOM()'
            params = ()
        rows = conn.execute(select + ' ORDER BY ' + order + ' LIMIT 30', params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_playlist(day: Optional[str] = None, preset: Optional[str] = None) -> Optional[Dict[str, Any]]:
    day = day or _local_today().isoformat()
    preset = preset or playlist_settings()['preset']
    conn = get_db_connection()
    try:
        row = conn.execute('SELECT * FROM ai_daily_playlists WHERE day=? AND preset=?', (day, preset)).fetchone()
        if not row:
            return None
        item = dict(row)
        item['photo_ids'] = json.loads(item.pop('photo_ids_json'))
        return item
    finally:
        conn.close()


def generate_playlist(preset: str, force: bool = False) -> Dict[str, Any]:
    if preset not in PRESETS:
        raise AIError('未知片单风格')
    day = _local_today().isoformat()
    cached = get_playlist(day, preset)
    if cached and not force:
        return {**cached, 'reused': True}
    if cached and force:
        conn = get_db_connection()
        try:
            recent = conn.execute('''SELECT (julianday('now') - julianday(created_at)) * 1440 < 10 AS recent
                FROM ai_daily_playlists WHERE day=? AND preset=?''', (day, preset)).fetchone()
        finally:
            conn.close()
        if recent and recent['recent']:
            raise AIError('同一风格每 10 分钟最多重新生成一次')
    candidates = _playlist_candidates(day, preset)
    if len(candidates) < 2:
        raise AIError('可用照片不足，至少需要两张')
    ids = [item['id'] for item in candidates]
    result, usage = _ask_model([
        {'role': 'system', 'content': (
            '你是家庭相框的策展助手。仅对候选照片 ID 排序，不要创造或删除 ID。'
            '严格按照指定策展目标排序；不要补造人物、事件或地点。'
            '只返回 JSON：{"photo_ids":[所有候选 ID，恰好一次]}。'
        )},
        {'role': 'user', 'content': json.dumps({
            'version': PLAYLIST_VERSION, 'preset': PRESETS[preset], 'goal': PRESET_GOALS[preset],
            'context': _today_context(),
            'candidates': candidates,
        }, ensure_ascii=False)},
    ], purpose='playlist', timeout=20)
    ordered = result.get('photo_ids')
    if (not isinstance(ordered, list) or len(ordered) != len(ids)
            or not all(isinstance(item, str) for item in ordered)
            or set(ordered) != set(ids) or len(set(ordered)) != len(ids)):
        raise AIError('模型片单包含缺失、重复或未知照片 ID')
    conn = get_db_connection()
    try:
        conn.execute('''
            INSERT INTO ai_daily_playlists (day, preset, photo_ids_json, model, input_tokens, output_tokens)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(day, preset) DO UPDATE SET photo_ids_json=excluded.photo_ids_json,
                next_index=0, model=excluded.model, input_tokens=excluded.input_tokens,
                output_tokens=excluded.output_tokens, created_at=CURRENT_TIMESTAMP
        ''', (day, preset, json.dumps(ordered), model_status()['playlist_model'],
              usage['input_tokens'], usage['output_tokens']))
        conn.execute("DELETE FROM ai_daily_playlists WHERE day < date('now', '-90 day')")
        conn.execute("DELETE FROM ai_daily_attempts WHERE day < date('now', '-90 day')")
        conn.commit()
    finally:
        conn.close()
    return {**get_playlist(day, preset), 'reused': False}


def _claim_daily_attempt(day: str, preset: str) -> bool:
    conn = get_db_connection()
    try:
        cursor = conn.execute('INSERT OR IGNORE INTO ai_daily_attempts (day, preset) VALUES (?, ?)', (day, preset))
        conn.commit()
        return cursor.rowcount == 1
    finally:
        conn.close()


def next_playlist_photo() -> Optional[Dict[str, Any]]:
    settings = playlist_settings()
    if not settings['enabled']:
        return None
    day, preset = _local_today().isoformat(), settings['preset']
    if not get_playlist(day, preset) and _claim_daily_attempt(day, preset):
        try:
            generate_playlist(preset)
        except Exception as exc:
            logger.warning('AI daily playlist unavailable: %s', type(exc).__name__)
    conn = get_db_connection()
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT photo_ids_json, next_index FROM ai_daily_playlists WHERE day=? AND preset=?', (day, preset)).fetchone()
        if not row:
            conn.rollback()
            return None
        ids = json.loads(row['photo_ids_json'])
        if not ids:
            conn.rollback()
            return None
        index = row['next_index'] % len(ids)
        conn.execute('UPDATE ai_daily_playlists SET next_index=? WHERE day=? AND preset=?', (index + 1, day, preset))
        conn.commit()
    finally:
        conn.close()
    # 删除或缺失的照片不应打断播放；下一请求会继续前进。
    photo = PhotoDAO.get_by_id(ids[index])
    if not photo or photo.get('missing'):
        return None
    from services.recommendation import RecommendationService, record_play
    record_play(photo['id'], 'ai_playlist', PRESETS[preset])
    try:
        PhotoDAO.increment_view_count_by_id(photo['id'])
    except Exception as exc:
        logger.warning('AI playlist view count failed: %s', type(exc).__name__)
    return RecommendationService._format_result(photo, 'ai_playlist', PRESETS[preset])
