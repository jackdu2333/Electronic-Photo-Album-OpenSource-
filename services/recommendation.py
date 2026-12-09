"""
推荐算法服务模块
V3.0 Memory Curator 多频道推荐引擎

频道配比（默认）：
  今日回忆 20% | 好久不见 20% | 小故事 20% | 高光时刻 25% | 随缘漫游 15%

播放路径按频道做索引查询，不把整本相册载入 Python，也不逐张 strptime。
下面按照片池计算的频道函数只留给既有统计测试，播放不再调用。
"""
import logging
import random
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from .database import AppStateDAO, PhotoDAO

logger = logging.getLogger(__name__)

# ── 全局配置 ──────────────────────────────────────────────
_seasonal_weights: Dict[str, float] = {}
_deep_sea_probability: float = 0.05
_deep_sea_years_threshold: int = 2
_FORCE_SHOW_STATE_KEY = "force_show"

# ── 频道配比（默认） ──────────────────────────────────────
CHANNEL_TODAY_MEMORY = "today_memory"
CHANNEL_LONG_TIME_NO_SEE = "long_time_no_see"
CHANNEL_STORY = "story"
CHANNEL_HIGHLIGHTS = "highlights"
CHANNEL_RANDOM = "random"

_CHANNEL_RATIOS = [
    (CHANNEL_TODAY_MEMORY, 20),
    (CHANNEL_LONG_TIME_NO_SEE, 20),
    (CHANNEL_STORY, 20),
    (CHANNEL_HIGHLIGHTS, 25),
    (CHANNEL_RANDOM, 15),
]

# ── 冷却池与播放控制 ──────────────────────────────────────
COOLDOWN_SIZE = 30
ANNIVERSARY_WINDOW_DAYS = 3
STORY_MAX_LENGTH = 4
PLAY_HISTORY_KEEP_DAYS = 30


def set_recommendation_config(seasonal_weights: Dict[str, float],
                               deep_sea_probability: float,
                               deep_sea_years_threshold: int):
    """
    设置推荐算法配置

    Args:
        seasonal_weights: 季节权重配置 {"current": 2.0, "adjacent": 1.5, "other": 1.0, "none": 0.5}
        deep_sea_probability: 深海打捞概率 (0.0-1.0)
        deep_sea_years_threshold: 深海打捞年份阈值
    """
    global _seasonal_weights, _deep_sea_probability, _deep_sea_years_threshold
    _seasonal_weights = seasonal_weights
    _deep_sea_probability = deep_sea_probability
    _deep_sea_years_threshold = deep_sea_years_threshold


def set_force_show(img_url: str, expiry_timestamp: float):
    """
    设置强制展示照片

    Args:
        img_url: 照片 URL
        expiry_timestamp: 过期时间戳
    """
    AppStateDAO.set_json(
        _FORCE_SHOW_STATE_KEY,
        {"img_url": img_url, "expiry_timestamp": expiry_timestamp}
    )


def clear_force_show():
    """清除强制展示状态"""
    AppStateDAO.delete(_FORCE_SHOW_STATE_KEY)


def get_force_show_state() -> tuple:
    """获取强制展示状态"""
    state = AppStateDAO.get_json(_FORCE_SHOW_STATE_KEY)
    if not state:
        return None, 0

    return state.get("img_url"), float(state.get("expiry_timestamp", 0))


def record_play(photo_id: str, channel: str = '', reason: str = ''):
    """记录播放历史（冷却池 + 故事连续性）"""
    PhotoDAO.record_play(photo_id, channel, reason)


def get_recent_played_ids(limit: int = COOLDOWN_SIZE) -> List[str]:
    """获取最近播放过的照片标识列表"""
    try:
        return PhotoDAO.get_recent_played_ids(limit)
    except Exception:
        return []


class RecommendationService:
    """
    V3.0 Memory Curator 推荐服务

    核心逻辑：
    1. 强制展示优先（管理端上传时触发）
    2. 多频道路由分发（今日回忆 / 好久不见 / 小故事 / 高光时刻 / 随缘漫游）
    3. 冷却池过滤（最近 N 张不重复）
    4. 返回 v3 兼容字段 + 推荐理由
    """

    @staticmethod
    def get_next_photo() -> Optional[Dict[str, Any]]:
        """
        获取下一张推荐照片（V3.0 Memory Curator）

        强制展示按 url 点查。其余频道各自查询，不读取全表到 Python。

        Returns:
            照片字典（含 v3 字段 + recommend_channel + recommend_reason）
            或 None（无可用照片）
        """
        import time

        cur_force_img, cur_force_expiry = get_force_show_state()
        if cur_force_img and time.time() < cur_force_expiry:
            forced = PhotoDAO.get_by_url(cur_force_img)
            if forced and not forced.get('missing'):
                logger.info(f"[强制展示] 命中：{cur_force_img}")
                return RecommendationService._format_result(forced, 'forced', '强制展示')
            clear_force_show()
        elif cur_force_img:
            clear_force_show()

        cooled_ids = get_recent_played_ids(COOLDOWN_SIZE)
        try:
            available = PhotoDAO.count_available()
        except Exception as e:
            logger.warning(f"推荐候选计数失败: {e}")
            return None
        if available <= 0:
            logger.warning("Photo index is empty")
            return None

        exclude = cooled_ids
        if exclude and PhotoDAO.count_available(exclude) <= 0:
            logger.info("[冷却池] 全量冷却，回退到完整照片池")
            exclude = []

        channel = RecommendationService._pick_channel()
        photo, reason = RecommendationService._select_channel(channel, exclude)
        if not photo:
            photo, reason = RecommendationService._select_channel(CHANNEL_RANDOM, exclude)
            channel = CHANNEL_RANDOM

        if not photo:
            logger.warning("All channels failed to select a photo")
            return None

        record_play(RecommendationService._photo_key(photo), channel, reason)
        try:
            if photo.get('id'):
                PhotoDAO.increment_view_count_by_id(photo['id'])
            elif photo.get('url'):
                PhotoDAO.increment_view_count(photo['url'])
        except Exception as e:
            logger.warning(f"view_count 更新失败（非致命）: {e}")

        if random.randint(1, 100) == 1:
            try:
                PhotoDAO.cleanup_play_history(PLAY_HISTORY_KEEP_DAYS)
            except Exception:
                pass

        photo.pop('median_vc', None)
        return RecommendationService._format_result(photo, channel, reason)

    @staticmethod
    def _select_channel(channel: str, exclude_keys: List[str]) -> tuple:
        try:
            if channel == CHANNEL_TODAY_MEMORY:
                return RecommendationService._today_memory_sql(exclude_keys)
            if channel == CHANNEL_LONG_TIME_NO_SEE:
                return RecommendationService._long_time_sql(exclude_keys)
            if channel == CHANNEL_STORY:
                return RecommendationService._story_sql(exclude_keys)
            if channel == CHANNEL_HIGHLIGHTS:
                return RecommendationService._highlights_sql(exclude_keys)
            return RecommendationService._random_sql(exclude_keys)
        except Exception as e:
            logger.warning(f"频道 {channel} 查询失败: {e}")
            return None, ''

    @staticmethod
    def anniversary_factor_sql(today: datetime) -> tuple:
        """同一年的月日距离。非法日期（含非闰年 2 月 29 日）不加权。

        口径与旧实现一致：把月日换到今年的零点，再和带时刻的现在相减，
        取 timedelta.days 的绝对值。负数向下取整，所以不是单纯的日历日差。
        """
        today_text = today.strftime('%Y-%m-%d %H:%M:%S')
        year = today.year
        sql = """
            CASE
                WHEN date IS NULL OR length(date) != 10 THEN 1.0
                WHEN substr(date, 5, 1) != '-' OR substr(date, 8, 1) != '-' THEN 1.0
                WHEN printf('%04d-', ?) || substr(date, 6, 5)
                     != date(printf('%04d-', ?) || substr(date, 6, 5)) THEN 1.0
                WHEN abs(
                    CAST((julianday(printf('%04d-', ?) || substr(date, 6, 5)) - julianday(?)) AS INT)
                    - (
                        (julianday(printf('%04d-', ?) || substr(date, 6, 5)) - julianday(?))
                        < CAST((julianday(printf('%04d-', ?) || substr(date, 6, 5)) - julianday(?)) AS INT)
                    )
                ) <= ?
                THEN 3.0
                ELSE 1.0
            END
        """
        params = [
            year, year,
            year, today_text,
            year, today_text,
            year, today_text,
            ANNIVERSARY_WINDOW_DAYS,
        ]
        return sql, params

    @staticmethod
    def _today_weight_sql(today: datetime) -> tuple:
        factor_sql, factor_params = RecommendationService.anniversary_factor_sql(today)
        current_month = today.month
        prev_month = 12 if current_month == 1 else current_month - 1
        next_month = 1 if current_month == 12 else current_month + 1
        sql = f"""
            MAX(
                COALESCE(weight, 1.0)
                * CASE
                    WHEN month IS NULL THEN ?
                    WHEN month = ? THEN ?
                    WHEN month = ? OR month = ? THEN ?
                    ELSE ?
                  END
                * ({factor_sql}),
                0.01
            )
        """
        params = [
            _seasonal_weights.get('none', 0.5),
            current_month,
            _seasonal_weights.get('current', 2.0),
            prev_month,
            next_month,
            _seasonal_weights.get('adjacent', 1.5),
            _seasonal_weights.get('other', 1.0),
            *factor_params,
        ]
        return sql, params

    @staticmethod
    def _is_anniversary(date_str: Optional[str], today: datetime) -> bool:
        if not date_str:
            return False
        try:
            photographed = datetime.strptime(date_str, '%Y-%m-%d')
            day_diff = abs((photographed.replace(year=today.year) - today).days)
        except (ValueError, OverflowError):
            return False
        return day_diff <= ANNIVERSARY_WINDOW_DAYS

    @staticmethod
    def _today_memory_sql(exclude_keys: List[str]) -> tuple:
        today = datetime.now()
        weight_sql, weight_params = RecommendationService._today_weight_sql(today)
        selected = PhotoDAO.sample_weighted(
            "date IS NOT NULL AND date != ''",
            [],
            weight_sql,
            weight_params,
            exclude_keys,
        )
        if not selected:
            return None, ''
        reason = '往年今天' if RecommendationService._is_anniversary(selected.get('date'), today) else '这个季节的回忆'
        return selected, reason

    @staticmethod
    def _long_time_sql(exclude_keys: List[str]) -> tuple:
        cutoff = (datetime.now() - timedelta(days=_deep_sea_years_threshold * 365)).strftime('%Y-%m-%d')
        selected = PhotoDAO.pick_long_unseen(cutoff, exclude_keys)
        if selected:
            return selected, '好久不见'
        selected = PhotoDAO.pick_low_view_uniform(exclude_keys)
        if not selected:
            return None, ''
        return selected, '很久没看到这张了'

    @staticmethod
    def _like_tag(tag: str) -> str:
        from services.database import tag_like_pattern
        return tag_like_pattern(tag)

    @staticmethod
    def _story_reason(last_tags: str, last_month: Optional[int], selected: Dict[str, Any]) -> str:
        reason = '同一组回忆'
        selected_tags = selected.get('tags') or ''
        if last_tags and selected_tags:
            shared = set(last_tags.split('，')) & set(selected_tags.split('，'))
            shared.discard('')
            if shared:
                return '同一段旅行'
        elif last_month and selected.get('month') == last_month:
            return '同一个季节'
        return reason

    @staticmethod
    def _story_sql(exclude_keys: List[str]) -> tuple:
        try:
            last_play = PhotoDAO.get_last_played()
        except Exception:
            last_play = None
        if not last_play:
            return None, ''

        last_id = last_play.get('photo_id') or ''
        last_photo = PhotoDAO.get_by_id(last_id) if last_id else None
        if last_photo is None and last_id:
            last_photo = PhotoDAO.get_by_url(last_id)
        # 旧播放索引已经排除 missing，锚点缺失时小故事直接放弃。
        if not last_photo or last_photo.get('missing'):
            return None, ''

        last_tags = last_photo.get('tags') or ''
        last_month = last_photo.get('month')
        tags = [tag for tag in last_tags.split('，') if tag]
        if not tags and not last_month:
            return None, ''

        match_clauses = []
        match_params: List[Any] = []
        if last_month:
            match_clauses.append("month = ?")
            match_params.append(last_month)
        for tag in tags:
            match_clauses.append("('，' || COALESCE(tags, '') || '，') LIKE ? ESCAPE '\\'")
            match_params.append(RecommendationService._like_tag(tag))

        where_sql = "(" + " OR ".join(match_clauses) + f") AND {PhotoDAO._photo_key_sql()} != ?"
        where_params = match_params + [last_id]

        if tags:
            tag_sql = "(" + " OR ".join(
                ["('，' || COALESCE(tags, '') || '，') LIKE ? ESCAPE '\\'"] * len(tags)
            ) + ")"
            tag_params = [RecommendationService._like_tag(tag) for tag in tags]
        else:
            tag_sql = "0"
            tag_params = []
        if last_month:
            month_sql = "(month = ?)"
            month_params = [last_month]
        else:
            month_sql = "0"
            month_params = []
        weight_sql = f"""
            MAX(
                COALESCE(weight, 1.0)
                * CASE WHEN {tag_sql} THEN 2.0 ELSE 1.0 END
                * CASE WHEN {month_sql} THEN 1.5 ELSE 1.0 END,
                0.01
            )
        """
        selected = PhotoDAO.sample_weighted(
            where_sql,
            where_params,
            weight_sql,
            tag_params + month_params,
            exclude_keys,
        )
        if not selected:
            return None, ''
        return selected, RecommendationService._story_reason(last_tags, last_month, selected)

    @staticmethod
    def _highlights_sql(exclude_keys: List[str]) -> tuple:
        selected = PhotoDAO.sample_weighted(
            "1 = 1",
            [],
            "MAX(COALESCE(weight, 1.0) * COALESCE(weight, 1.0), 0.01)",
            [],
            exclude_keys,
        )
        if not selected:
            return None, ''
        weight = selected.get('weight')
        if weight is None:
            weight = 1.0
        reason = '高光时刻' if weight > 1.5 else '温馨瞬间'
        return selected, reason

    @staticmethod
    def _random_sql(exclude_keys: List[str]) -> tuple:
        selected = PhotoDAO.sample_random_roam(exclude_keys)
        if not selected:
            return None, ''
        median_vc = selected.pop('median_vc', 0) or 0
        view_count = selected.get('view_count')
        if view_count is None:
            view_count = 0
        reason = '随机惊喜' if view_count < max(median_vc, 3) else '随缘漫游'
        return selected, reason

    # ══════════════════════════════════════════════════════
    #  频道路由
    # ══════════════════════════════════════════════════════

    @staticmethod
    def _pick_channel() -> str:
        """
        按比例随机选择一个推荐频道

        Returns:
            频道标识字符串
        """
        channels = [c for c, _ in _CHANNEL_RATIOS]
        ratios = [r for _, r in _CHANNEL_RATIOS]
        return random.choices(channels, weights=ratios, k=1)[0]

    # ══════════════════════════════════════════════════════
    #  频道实现
    # ══════════════════════════════════════════════════════

    #  辅助方法
    # ══════════════════════════════════════════════════════

    @staticmethod
    def _photo_key(photo: Dict) -> str:
        """获取照片唯一标识（优先 id，回退 url）"""
        return photo.get('id') or photo.get('url', '')

    @staticmethod
    def _format_result(photo: Dict, channel: str, reason: str) -> Dict[str, Any]:
        """
        格式化 v3 推荐结果

        Args:
            photo: 照片字典
            channel: 推荐频道标识
            reason: 推荐理由文本

        Returns:
            完整推荐结果字典
        """
        return {
            'id': photo.get('id', ''),
            'url': photo.get('url', ''),
            'display_url': photo.get('display_url', ''),
            'source_type': photo.get('source_type', 'imported_copy'),
            'date': photo.get('date'),
            'month': photo.get('month'),
            'tags': photo.get('tags', ''),
            'weight': photo.get('weight', 1.0),
            'view_count': photo.get('view_count', 0),
            'is_salvaged': channel == CHANNEL_LONG_TIME_NO_SEE,
            'recommend_channel': channel,
            'recommend_reason': reason,
        }

