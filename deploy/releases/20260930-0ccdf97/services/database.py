"""
数据库服务模块
封装 SQLite 数据库操作
"""
import json
import logging
import sqlite3
from typing import Any, Dict, List, Optional, Sequence

from config import config

logger = logging.getLogger(__name__)

# 全局数据库文件路径（由 app.py 设置）
DB_FILE: str = ""


def set_db_file(db_file: str):
    """设置数据库文件路径"""
    global DB_FILE
    DB_FILE = db_file


def init_database(db_file: Optional[str] = None):
    """
    初始化 SQLite 数据库，创建 photos 表（如不存在），并开启 WAL 模式提升并发性能。

    Args:
        db_file: 数据库文件路径，如不传则使用全局 DB_FILE
    """
    file_path = db_file or DB_FILE
    if not file_path:
        raise ValueError("DB_FILE not set. Call set_db_file() first.")

    conn = sqlite3.connect(
        file_path,
        timeout=max(config.SQLITE_BUSY_TIMEOUT_MS / 1000, 1),
        isolation_level=None
    )
    c = conn.cursor()

    # 开启 WAL 模式：读写不互斥，多请求并发时不会相互阻塞
    c.execute("PRAGMA journal_mode=WAL")
    c.execute(f"PRAGMA busy_timeout={config.SQLITE_BUSY_TIMEOUT_MS}")
    c.execute(f"PRAGMA synchronous={config.SQLITE_SYNCHRONOUS}")
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA temp_store=MEMORY")

    # 建表（幂等）
    c.execute("""
        CREATE TABLE IF NOT EXISTS photos (
            url        TEXT PRIMARY KEY,   -- 相对路径，唯一键
            date       TEXT,               -- 拍摄日期 YYYY-MM-DD（可为 NULL）
            month      INTEGER,            -- 拍摄月份（可为 NULL）
            tags       TEXT,               -- 标签字符串
            weight     REAL DEFAULT 1.0,   -- 静态标签权重
            view_count INTEGER DEFAULT 0   -- 展示次数（用于精准打捞排序）
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS app_state (
            key        TEXT PRIMARY KEY,
            value      TEXT NOT NULL,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id         TEXT PRIMARY KEY,
            content    TEXT NOT NULL,
            sender     TEXT NOT NULL,
            timestamp  TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Migration：旧数据库可能没有 view_count 列，安全添加
    try:
        c.execute("ALTER TABLE photos ADD COLUMN view_count INTEGER DEFAULT 0")
    except sqlite3.OperationalError as e:
        if 'duplicate column' not in str(e).lower():
            raise  # 非列重复错误（如磁盘满、权限不足）应上抛

    # ── v3.0 Migration: 新增照片源适配层字段 ──────────────────────
    _v3_columns = [
        ("id",          "TEXT"),           # 稳定 photo id（source_type + source_ref 哈希）
        ("source_type", "TEXT"),           # desktop_folder / imported_copy / ios_photokit
        ("source_ref",  "TEXT"),           # 原始引用（绝对路径 / 相对路径 / PHAsset id）
        ("display_url", "TEXT"),           # 前端展示 URL（/api/photos/{id}/image）
        ("note_title",  "TEXT"),           # 便签标题（从 JSON 迁入）
        ("note_body",   "TEXT"),           # 便签正文（从 JSON 迁入）
        ("width",       "INTEGER"),        # 图片宽度
        ("height",      "INTEGER"),        # 图片高度
        ("missing",     "INTEGER"),        # 原图是否缺失（0=正常，1=缺失）
        ("created_at",  "TEXT"),           # 入库时间
        ("updated_at",  "TEXT"),           # 更新时间
    ]
    for col_name, col_def in _v3_columns:
        try:
            c.execute(f"ALTER TABLE photos ADD COLUMN {col_name} {col_def}")
            logger.info(f"v3.0 migration: added column '{col_name}'")
        except sqlite3.OperationalError as e:
            if 'duplicate column' not in str(e).lower():
                raise

    # 复合索引：加速深海打捞查询（WHERE date <= ? ORDER BY view_count ASC）
    c.execute("CREATE INDEX IF NOT EXISTS idx_photos_date_viewcount ON photos(date, view_count)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_messages_created_at ON messages(created_at, id)")

    # v3.0 索引
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_photos_id ON photos(id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_photos_source_type ON photos(source_type)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_photos_missing ON photos(missing)")

    # ── v3.0 播放历史表（推荐算法冷却池 + 故事连续性） ──────────────
    c.execute("""
        CREATE TABLE IF NOT EXISTS photo_play_history (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            photo_id  TEXT NOT NULL,
            played_at TEXT DEFAULT CURRENT_TIMESTAMP,
            channel   TEXT,
            reason    TEXT
        )
    """)
    c.execute("CREATE INDEX IF NOT EXISTS idx_play_history_played_at ON photo_play_history(played_at)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_play_history_photo_id ON photo_play_history(photo_id)")

    c.execute("""
        CREATE TABLE IF NOT EXISTS photo_ai (
            photo_id TEXT PRIMARY KEY,
            fingerprint TEXT NOT NULL,
            model TEXT NOT NULL,
            tags_json TEXT NOT NULL,
            description TEXT NOT NULL,
            captions_json TEXT NOT NULL,
            reviewed_tags_json TEXT,
            reviewed_description TEXT,
            reviewed_captions_json TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            captions_enabled INTEGER NOT NULL DEFAULT 0,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            analyzed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TEXT
        )
    """)
    # 用户主动移除的照片：扫描时跳过，避免「移除后重新扫描又回来」
    c.execute("""
        CREATE TABLE IF NOT EXISTS removed_photos (
            photo_id TEXT PRIMARY KEY,
            url TEXT,
            removed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # 任务状态（analyzing/done/failed）独立于人工审核状态 status：
    # 二者混用会让人工确认解锁进行中的分析、模型结果覆盖人工审核决定
    try:
        c.execute("ALTER TABLE photo_ai ADD COLUMN task_status TEXT")
    except sqlite3.OperationalError:
        pass  # 列已存在（重复初始化）
    c.execute("UPDATE photo_ai SET task_status = 'done' WHERE task_status IS NULL")
    c.execute("""
        CREATE TABLE IF NOT EXISTS ai_daily_playlists (
            day TEXT NOT NULL,
            preset TEXT NOT NULL,
            photo_ids_json TEXT NOT NULL,
            next_index INTEGER NOT NULL DEFAULT 0,
            model TEXT NOT NULL,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (day, preset)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS ai_daily_attempts (
            day TEXT NOT NULL,
            preset TEXT NOT NULL,
            attempted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (day, preset)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS ai_auto_attempts (
            photo_id TEXT PRIMARY KEY,
            attempt_count INTEGER NOT NULL DEFAULT 0,
            next_attempt_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            last_error TEXT NOT NULL DEFAULT '',
            attempted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()
    logger.info("Database initialized successfully")


def get_db_connection(timeout: int = 10, check_same_thread: bool = False):
    """
    获取数据库连接

    Args:
        timeout: 锁等待超时时间（秒）
        check_same_thread: 是否检查同一线程

    Returns:
        sqlite3.Connection 对象
    """
    if not DB_FILE:
        raise ValueError("DB_FILE not set. Call set_db_file() first.")

    effective_timeout = timeout if timeout else config.SQLITE_BUSY_TIMEOUT_MS / 1000
    conn = sqlite3.connect(
        DB_FILE,
        timeout=effective_timeout,
        check_same_thread=check_same_thread,
        isolation_level=None
    )
    conn.row_factory = sqlite3.Row  # 返回字典风格行
    conn.execute(f"PRAGMA busy_timeout={config.SQLITE_BUSY_TIMEOUT_MS}")
    conn.execute(f"PRAGMA synchronous={config.SQLITE_SYNCHRONOUS}")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def tag_like_pattern(tag: str) -> str:
    """标签 LIKE 匹配模式。tags 存储为「，a，b，」，匹配单个标签需转义通配符。"""
    escaped = tag.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return f"%，{escaped}，%"


# 历史标签分隔符归一为全角逗号（与 photo_service._TAG_SPLIT 的切分口径一致：
# 半角逗号/空白/半角分号/全角分号/竖线/顿号/斜杠），供 SQL 匹配使用。
# 制表符与换行同样按分隔符处理，保证「纯空白标签」与 Python 侧统计口径一致。
_TAG_NORMALIZE_SQL = (
    "REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(COALESCE(tags, ''), "
    "char(9), '，'), char(10), '，'), char(13), '，'), "
    "',', '，'), ' ', '，'), ';', '，'), '；', '，'), '|', '，'), '、', '，'), '/', '，')"
)


class PhotoDAO:
    """
    照片数据访问对象（Data Access Object）
    封装所有数据库 CRUD 操作
    """

    @staticmethod
    def get_by_url(url: str) -> Optional[Dict[str, Any]]:
        """根据 URL 获取照片记录"""
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("SELECT * FROM photos WHERE url = ?", (url,))
            row = c.fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    @staticmethod
    def get_all() -> List[Dict[str, Any]]:
        """获取所有照片记录"""
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("SELECT * FROM photos ORDER BY date DESC, url DESC")
            rows = c.fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    @staticmethod
    def insert_or_ignore(records: List[tuple]) -> int:
        """
        批量插入照片记录（忽略已存在的）

        Args:
            records: [(url, date, month, tags, weight), ...]

        Returns:
            实际插入的记录数
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            c.executemany(
                """
                INSERT OR IGNORE INTO photos (url, date, month, tags, weight, view_count)
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                records
            )
            conn.commit()
            inserted = conn.total_changes
            return inserted
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def update_metadata(url: str, date: Optional[str], month: Optional[int],
                        tags: str, weight: float) -> bool:
        """
        更新照片元数据

        Args:
            url: 照片相对路径
            date: 拍摄日期
            month: 拍摄月份
            tags: 标签字符串
            weight: 权重

        Returns:
            是否更新成功
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                """
                UPDATE photos
                SET date=?, month=?, tags=?, weight=?
                WHERE url=?
                """,
                (date, month, tags, weight, url)
            )
            conn.commit()
            updated = c.rowcount > 0
            return updated
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def bulk_update_metadata(records: List[tuple]) -> int:
        """
        单一事务批量更新照片元数据（P2 修复：替代 N 次独立 update_metadata 调用）

        Args:
            records: [(url, date, month, tags, weight), ...]

        Returns:
            更新的行数合计
        """
        if not records:
            return 0

        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            c.executemany(
                """
                UPDATE photos
                SET date=?, month=?, tags=?, weight=?
                WHERE url=?
                """,
                [(date, month, tags, weight, url) for url, date, month, tags, weight in records]
            )
            conn.commit()
            return c.rowcount
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def delete_missing(current_urls: tuple) -> int:
        """
        删除文件系统中已不存在的照片记录

        Args:
            current_urls: 当前存在的文件 URL 元组

        Returns:
            删除的记录数
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            if current_urls:
                placeholders = ','.join('?' * len(current_urls))
                c.execute(
                    f"DELETE FROM photos WHERE url NOT IN ({placeholders})",
                    current_urls
                )
            else:
                # 相册为空时清空全表
                c.execute("DELETE FROM photos")

            deleted = c.rowcount
            conn.commit()
            return deleted
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def sync_records(records: List[tuple]) -> Dict[str, int]:
        """
        在单一事务中完成照片索引同步，减少 SQLite 写锁持有次数。

        Args:
            records: [(url, date, month, tags, weight), ...]

        Returns:
            包含 inserted/updated/deleted 计数的字典
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")

            inserted = 0
            updated = 0

            if records:
                before_insert = conn.total_changes
                c.executemany(
                    """
                    INSERT OR IGNORE INTO photos (url, date, month, tags, weight, view_count)
                    VALUES (?, ?, ?, ?, ?, 0)
                    """,
                    records
                )
                inserted = conn.total_changes - before_insert

                before_update = conn.total_changes
                c.executemany(
                    """
                    UPDATE photos
                    SET date=?, month=?, tags=?, weight=?
                    WHERE url=?
                    """,
                    [(date, month, tags, weight, url) for url, date, month, tags, weight in records]
                )
                updated = conn.total_changes - before_update

                current_urls = tuple(r[0] for r in records)
                placeholders = ','.join('?' * len(current_urls))
                c.execute(
                    f"""DELETE FROM photos
                        WHERE url NOT IN ({placeholders})
                          AND (source_type = 'imported_copy' OR source_type IS NULL)
                    """,
                    current_urls
                )
            else:
                c.execute(
                    "DELETE FROM photos WHERE source_type = 'imported_copy' OR source_type IS NULL"
                )

            deleted = c.rowcount
            conn.commit()
            return {
                'inserted': inserted,
                'updated': updated,
                'deleted': deleted,
            }
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def increment_view_count(url: str) -> bool:
        """
        增加照片展示次数（按 url，兼容旧调用）

        Args:
            url: 照片相对路径

        Returns:
            是否更新成功
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute(
                "UPDATE photos SET view_count = view_count + 1 WHERE url = ?",
                (url,)
            )
            conn.commit()
            return c.rowcount > 0
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def increment_view_count_by_id(photo_id: str) -> bool:
        """
        增加照片展示次数（按 photo id，v3 推荐）

        Args:
            photo_id: 照片唯一标识

        Returns:
            是否更新成功
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute(
                "UPDATE photos SET view_count = view_count + 1 WHERE id = ?",
                (photo_id,)
            )
            conn.commit()
            return c.rowcount > 0
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def delete_by_url(url: str) -> bool:
        """删除单张照片记录"""
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT id FROM photos WHERE url = ?", (url,)).fetchone()
            c.execute("DELETE FROM photos WHERE url = ?", (url,))
            deleted = c.rowcount > 0
            if deleted and row and row['id']:
                c.execute("DELETE FROM photo_ai WHERE photo_id = ?", (row['id'],))
            conn.commit()
            return deleted
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def migrate_v3_records() -> int:
        """
        v3.0 数据迁移：为旧记录补充 id / source_type / source_ref / display_url。

        幂等操作，已迁移的记录不会重复处理。

        Returns:
            迁移的记录数
        """
        import hashlib

        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")

            # 找出还没有 id 的记录
            c.execute("SELECT url FROM photos WHERE id IS NULL OR id = ''")
            rows = c.fetchall()

            count = 0
            for row in rows:
                url = row['url']
                source_type = 'imported_copy'
                source_ref = url  # 旧记录的 source_ref 就是相对路径
                raw = f"{source_type}::{source_ref}"
                digest = hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]
                photo_id = f"{source_type}_{digest}"
                display_url = f"/api/photos/{photo_id}/image"

                c.execute(
                    """
                    UPDATE photos
                    SET id=?, source_type=?, source_ref=?, display_url=?
                    WHERE url=?
                    """,
                    (photo_id, source_type, source_ref, display_url, url)
                )
                count += 1

            conn.commit()
            if count > 0:
                logger.info(f"v3.0 migration: backfilled {count} records")
            return count
        except Exception as e:
            conn.rollback()
            logger.error(f"v3.0 migration error: {e}")
            raise
        finally:
            conn.close()

    @staticmethod
    def get_by_id(photo_id: str) -> Optional[Dict[str, Any]]:
        """根据 photo id 获取照片记录"""
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("SELECT * FROM photos WHERE id = ?", (photo_id,))
            row = c.fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    @staticmethod
    def get_all_v3(source_type: Optional[str] = None, include_missing: bool = False,
                   limit: Optional[int] = None, offset: int = 0) -> List[Dict[str, Any]]:
        """
        v3.0 照片列表查询。

        Args:
            source_type: 可选，按源类型过滤
            include_missing: 是否包含缺失照片
            limit: 分页大小（None 表示不限制）
            offset: 分页偏移量

        Returns:
            照片记录列表
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            conditions = []
            params: list = []

            if not include_missing:
                conditions.append("(missing = 0 OR missing IS NULL)")
            if source_type:
                conditions.append("source_type = ?")
                params.append(source_type)

            where = ""
            if conditions:
                where = "WHERE " + " AND ".join(conditions)

            sql = f"SELECT * FROM photos {where} ORDER BY date DESC, url DESC"
            if limit is not None:
                sql += " LIMIT ? OFFSET ?"
                params.extend([limit, offset])

            c.execute(sql, params)
            return [dict(row) for row in c.fetchall()]
        finally:
            conn.close()

    @staticmethod
    def count_visible() -> int:
        """可见照片数量。给策展分页用，不取出整表。"""
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COUNT(*) AS total FROM photos WHERE (missing = 0 OR missing IS NULL)"
            )
            row = cursor.fetchone()
            return int(row["total"] if row else 0)
        finally:
            conn.close()

    @staticmethod
    def page_by_tag(tag: str, limit: int, offset: int) -> tuple:
        """按标签筛选的策展分页：匹配与计数都在 SQL 完成，不把整表交给调用方。

        历史数据的 tags 可能用半角逗号/空格/分号/斜杠等分隔，先在 SQL 内归一为
        全角逗号再 LIKE 精确匹配单个标签（转义通配符）。连续分隔符归一后产生
        连续「，」，不影响子串命中。__untagged__ 对应「无任何标签」的未分类集合。
        排序与 get_all_v3 保持一致（date DESC, url DESC）。

        Returns:
            (total, rows)
        """
        visible = "(missing = 0 OR missing IS NULL)"
        if tag == '__untagged__':
            # 未分类：分隔符归一并去掉全角逗号后为空
            match_sql = f"TRIM(REPLACE({_TAG_NORMALIZE_SQL}, '，', '')) = ''"
            count_params: list = []
            page_params: list = [limit, offset]
        else:
            pattern = tag_like_pattern(tag)
            match_sql = f"('，' || {_TAG_NORMALIZE_SQL} || '，') LIKE ? ESCAPE '\\'"
            count_params = [pattern]
            page_params = [pattern, limit, offset]
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute(
                f"SELECT COUNT(*) AS total FROM photos WHERE {visible} AND {match_sql}",
                count_params,
            )
            row = c.fetchone()
            total = int(row["total"] if row else 0)
            c.execute(
                f"SELECT * FROM photos WHERE {visible} AND {match_sql} "
                "ORDER BY date DESC, url DESC LIMIT ? OFFSET ?",
                page_params,
            )
            rows = [dict(item) for item in c.fetchall()]
            return total, rows
        finally:
            conn.close()

    @staticmethod
    def list_id_tags() -> List[Dict[str, Any]]:
        """只取 id 和标签，供筛选和标签统计，不取出整行。"""
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, tags FROM photos WHERE (missing = 0 OR missing IS NULL) "
                "ORDER BY date DESC, url DESC"
            )
            return [{"id": row["id"], "tags": row["tags"] or ""} for row in cursor.fetchall()]
        finally:
            conn.close()

    @staticmethod
    def get_many_v3(photo_ids: List[str]) -> List[Dict[str, Any]]:
        """按给定顺序取回一页照片。"""
        if not photo_ids:
            return []
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            marks = ",".join("?" for _ in photo_ids)
            cursor.execute(f"SELECT * FROM photos WHERE id IN ({marks})", photo_ids)
            by_id = {row["id"]: dict(row) for row in cursor.fetchall()}
            return [by_id[photo_id] for photo_id in photo_ids if photo_id in by_id]
        finally:
            conn.close()

    @staticmethod
    def upsert_v3(photo: Dict[str, Any]) -> bool:
        """
        v3.0 插入或更新照片记录。

        以 id 为唯一键，存在则更新，不存在则插入。

        Args:
            photo: 照片字典，必须包含 id, url, source_type, source_ref, display_url

        Returns:
            是否为新增记录
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                """
                INSERT INTO photos (id, url, source_type, source_ref, display_url,
                                   date, month, tags, weight, view_count,
                                   note_title, note_body, width, height, missing,
                                   created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                ON CONFLICT(url) DO UPDATE SET
                    id = CASE WHEN photos.id IS NULL OR photos.id = '' THEN excluded.id ELSE photos.id END,
                    source_type = COALESCE(excluded.source_type, photos.source_type),
                    source_ref = COALESCE(excluded.source_ref, photos.source_ref),
                    display_url = COALESCE(excluded.display_url, photos.display_url),
                    date = excluded.date,
                    month = excluded.month,
                    tags = excluded.tags,
                    weight = excluded.weight,
                    note_title = excluded.note_title,
                    note_body = excluded.note_body,
                    width = excluded.width,
                    height = excluded.height,
                    missing = excluded.missing,
                    updated_at = CURRENT_TIMESTAMP
                    -- 不覆盖 view_count，保留推荐算法累计值
                """,
                (
                    photo.get('id'), photo.get('url'), photo.get('source_type'),
                    photo.get('source_ref'), photo.get('display_url'),
                    photo.get('date'), photo.get('month'), photo.get('tags', ''),
                    photo.get('weight', 1.0), photo.get('view_count', 0),
                    photo.get('note_title', ''), photo.get('note_body', ''),
                    photo.get('width'), photo.get('height'),
                    1 if photo.get('missing') else 0,
                )
            )
            conn.commit()
            # rowcount: INSERT=1, UPDATE=1, 但用 total_changes 判断更可靠
            return True
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def bulk_upsert_v3(photos: List[Dict[str, Any]], batch_size: int = 200) -> int:
        """
        v3.0 批量插入或更新照片记录（单事务 executemany）。

        替代逐条 upsert_v3 调用，大幅减少连接创建/销毁开销。
        ON CONFLICT 不覆盖 view_count，保留推荐算法累计值。

        Args:
            photos: 照片字典列表
            batch_size: 每批大小

        Returns:
            处理的记录总数
        """
        if not photos:
            return 0

        conn = get_db_connection()
        total = 0
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")

            sql = """
                INSERT INTO photos (id, url, source_type, source_ref, display_url,
                                   date, month, tags, weight, view_count,
                                   note_title, note_body, width, height, missing,
                                   created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                ON CONFLICT(url) DO UPDATE SET
                    id = CASE WHEN photos.id IS NULL OR photos.id = '' THEN excluded.id ELSE photos.id END,
                    source_type = COALESCE(excluded.source_type, photos.source_type),
                    source_ref = COALESCE(excluded.source_ref, photos.source_ref),
                    display_url = COALESCE(excluded.display_url, photos.display_url),
                    date = excluded.date,
                    month = excluded.month,
                    tags = excluded.tags,
                    weight = excluded.weight,
                    note_title = excluded.note_title,
                    note_body = excluded.note_body,
                    width = excluded.width,
                    height = excluded.height,
                    missing = excluded.missing,
                    updated_at = CURRENT_TIMESTAMP
            """

            for i in range(0, len(photos), batch_size):
                batch = photos[i:i + batch_size]
                rows = [
                    (
                        p.get('id'), p.get('url'), p.get('source_type'),
                        p.get('source_ref'), p.get('display_url'),
                        p.get('date'), p.get('month'), p.get('tags', ''),
                        p.get('weight', 1.0), p.get('view_count', 0),
                        p.get('note_title', ''), p.get('note_body', ''),
                        p.get('width'), p.get('height'),
                        1 if p.get('missing') else 0,
                    )
                    for p in batch
                ]
                c.executemany(sql, rows)
                total += len(batch)

            # 同事务内清理用户已移除的照片：扫描开始后发生的移除也最终获胜，
            # 消除「扫描读取移除集合 → 并发移除 → 扫描写回复活」的竞态
            c.execute(
                "DELETE FROM photos WHERE id IN (SELECT photo_id FROM removed_photos)"
            )

            conn.commit()
            return total
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def mark_missing_by_source(source_type: str, valid_source_refs: set) -> int:
        """
        标记指定源中不在 valid_source_refs 中的照片为 missing=1。

        Args:
            source_type: 源类型
            valid_source_refs: 当前有效的 source_ref 集合

        Returns:
            标记为缺失的记录数
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")

            if valid_source_refs:
                placeholders = ','.join('?' * len(valid_source_refs))
                params = [source_type] + list(valid_source_refs)
                c.execute(
                    f"""
                    UPDATE photos SET missing = 1, updated_at = CURRENT_TIMESTAMP
                    WHERE source_type = ? AND source_ref NOT IN ({placeholders})
                      AND (missing = 0 OR missing IS NULL)
                    """,
                    params
                )
            else:
                c.execute(
                    """
                    UPDATE photos SET missing = 1, updated_at = CURRENT_TIMESTAMP
                    WHERE source_type = ? AND (missing = 0 OR missing IS NULL)
                    """,
                    (source_type,)
                )

            count = c.rowcount
            conn.commit()
            return count
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def delete_by_id(photo_id: str) -> bool:
        """根据 photo id 删除照片记录（只删索引，不删原图）"""
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
            deleted = c.rowcount > 0
            if deleted:
                c.execute("DELETE FROM photo_ai WHERE photo_id = ?", (photo_id,))
            conn.commit()
            return deleted
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def update_note(photo_id: str, note_title: str, note_body: str) -> bool:
        """更新便签字段（不修改原图）"""
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                """
                UPDATE photos
                SET note_title=?, note_body=?, updated_at=CURRENT_TIMESTAMP
                WHERE id=?
                """,
                (note_title, note_body, photo_id)
            )
            conn.commit()
            return c.rowcount > 0
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def update_metadata_and_note(photo_id: str, url: str,
                                  date: Optional[str], month: Optional[int],
                                  tags: str, weight: float,
                                  note_title: str, note_body: str) -> bool:
        """
        在单个事务中更新照片元数据 + 便签（原子操作）。

        Args:
            photo_id: 照片 id
            url: 照片 url（用于旧 metadata 兼容）
            date, month, tags, weight: 元数据字段
            note_title, note_body: 便签字段

        Returns:
            是否更新成功
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            # 更新元数据
            c.execute(
                """UPDATE photos SET date=?, month=?, tags=?, weight=? WHERE url=?""",
                (date, month, tags, weight, url)
            )
            # 更新便签
            c.execute(
                """UPDATE photos SET note_title=?, note_body=?, updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                (note_title, note_body, photo_id)
            )
            conn.commit()
            return c.rowcount > 0
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    _PICK_COLUMNS = (
        "id, url, display_url, source_type, date, month, tags, "
        "weight, view_count, missing, note_title, note_body"
    )

    @staticmethod
    def _photo_key_sql() -> str:
        """与推荐里的 id 优先、空 id 回退 url 保持一致。"""
        return "CASE WHEN id IS NOT NULL AND id != '' THEN id ELSE IFNULL(url, '') END"

    @staticmethod
    def _exclude_sql(exclude_keys: Optional[Sequence[str]]) -> tuple:
        if not exclude_keys:
            return "1 = 1", []
        marks = ",".join("?" for _ in exclude_keys)
        sql = f"{PhotoDAO._photo_key_sql()} NOT IN ({marks})"
        return sql, list(exclude_keys)

    @staticmethod
    def count_available(exclude_keys: Optional[Sequence[str]] = None) -> int:
        """可用照片数量。missing 为空视为未缺失，和列表查询一致。"""
        exclude_sql, exclude_params = PhotoDAO._exclude_sql(exclude_keys)
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute(
                f"""
                SELECT COUNT(*)
                FROM photos
                WHERE (missing = 0 OR missing IS NULL)
                  AND {exclude_sql}
                """,
                exclude_params,
            )
            return int(c.fetchone()[0])
        finally:
            conn.close()

    @staticmethod
    def sample_weighted(
        where_sql: str,
        where_params: Sequence[Any],
        weight_sql: str,
        weight_params: Sequence[Any],
        exclude_keys: Optional[Sequence[str]] = None,
        point: Optional[float] = None,
    ) -> Optional[Dict[str, Any]]:
        """按权重抽一张可用照片，只把这一行返回给 Python。

        weight_sql 的占位符在前，where_sql 的占位符在后。
        采样点落在累计权重右侧，和 random.choices 的 bisect_right 同一侧。
        浮点把采样点推过总权重时，退回累计权重最大的那一张，避免空结果。
        """
        import random

        if point is None:
            point = random.random()
        exclude_sql, exclude_params = PhotoDAO._exclude_sql(exclude_keys)
        params = list(weight_params) + list(where_params) + list(exclude_params) + [point, point]
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute(
                f"""
                WITH pool AS (
                    SELECT {PhotoDAO._PICK_COLUMNS},
                           ({weight_sql}) AS sample_weight
                    FROM photos
                    WHERE (missing = 0 OR missing IS NULL)
                      AND ({where_sql})
                      AND {exclude_sql}
                ),
                picked AS (
                    SELECT *,
                           SUM(sample_weight) OVER (ORDER BY url, id) AS cum_w,
                           SUM(sample_weight) OVER () AS total_w
                    FROM pool
                    WHERE sample_weight > 0
                )
                SELECT * FROM picked
                ORDER BY
                    CASE WHEN cum_w > (? * total_w) THEN 0 ELSE 1 END,
                    CASE WHEN cum_w > (? * total_w) THEN cum_w ELSE -cum_w END
                LIMIT 1
                """,
                params,
            )
            row = c.fetchone()
            if not row:
                return None
            data = dict(row)
            data.pop("sample_weight", None)
            data.pop("cum_w", None)
            data.pop("total_w", None)
            return data
        finally:
            conn.close()

    @staticmethod
    def _long_unseen_query(cutoff_date: str, exclude_keys: Optional[Sequence[str]]) -> tuple:
        exclude_sql, exclude_params = PhotoDAO._exclude_sql(exclude_keys)
        sql = f"""
            WITH eligible AS (
                SELECT {PhotoDAO._PICK_COLUMNS},
                       COALESCE(view_count, 0) AS vc
                FROM photos INDEXED BY idx_photos_date_viewcount
                WHERE (missing = 0 OR missing IS NULL)
                  AND date IS NOT NULL
                  AND date != ''
                  AND date <= ?
                  AND {exclude_sql}
            ),
            bounds AS (
                SELECT MIN(vc) AS min_vc FROM eligible
            )
            SELECT eligible.id, eligible.url, eligible.display_url, eligible.source_type,
                   eligible.date, eligible.month, eligible.tags, eligible.weight,
                   eligible.view_count, eligible.missing,
                   eligible.note_title, eligible.note_body
            FROM eligible, bounds
            WHERE bounds.min_vc IS NOT NULL
              AND eligible.vc <= bounds.min_vc + 1
            ORDER BY RANDOM()
            LIMIT 1
        """
        return sql, [cutoff_date] + exclude_params

    @staticmethod
    def pick_long_unseen(
        cutoff_date: str,
        exclude_keys: Optional[Sequence[str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """老照片里 view_count 最低（含 +1 的并列）均匀抽一张。不增加 view_count。"""
        sql, params = PhotoDAO._long_unseen_query(cutoff_date, exclude_keys)
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute(sql, params)
            row = c.fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    @staticmethod
    def explain_long_unseen(cutoff_date: str) -> str:
        """返回好久不见查询的执行计划，用来确认走日期索引。"""
        sql, params = PhotoDAO._long_unseen_query(cutoff_date, None)
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("EXPLAIN QUERY PLAN " + sql, params)
            return "\n".join(" ".join(str(col) for col in row) for row in c.fetchall())
        finally:
            conn.close()

    @staticmethod
    def sample_random_roam(
        exclude_keys: Optional[Sequence[str]] = None,
        point: Optional[float] = None,
    ) -> Optional[Dict[str, Any]]:
        """随缘漫游：view_count 低于上中位数的照片权重乘 1.3，只返回抽中的一行。

        结果里带 median_vc，供推荐理由使用。
        """
        import random

        if point is None:
            point = random.random()
        exclude_sql, exclude_params = PhotoDAO._exclude_sql(exclude_keys)
        params = list(exclude_params) + [point, point]
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute(
                f"""
                WITH eligible AS (
                    SELECT {PhotoDAO._PICK_COLUMNS},
                           COALESCE(view_count, 0) AS vc,
                           COALESCE(weight, 1.0) AS base_weight
                    FROM photos
                    WHERE (missing = 0 OR missing IS NULL)
                      AND {exclude_sql}
                ),
                med AS (
                    SELECT vc AS median_vc
                    FROM eligible
                    ORDER BY vc
                    LIMIT 1
                    OFFSET (SELECT COUNT(*) / 2 FROM eligible)
                ),
                pool AS (
                    SELECT eligible.id, eligible.url, eligible.display_url, eligible.source_type,
                           eligible.date, eligible.month, eligible.tags, eligible.weight,
                           eligible.view_count, eligible.missing,
                           eligible.note_title, eligible.note_body,
                           med.median_vc,
                           MAX(
                               eligible.base_weight * CASE
                                   WHEN eligible.vc < med.median_vc THEN 1.3
                                   ELSE 1.0
                               END,
                               0.01
                           ) AS sample_weight
                    FROM eligible, med
                ),
                picked AS (
                    SELECT *,
                           SUM(sample_weight) OVER (ORDER BY url, id) AS cum_w,
                           SUM(sample_weight) OVER () AS total_w
                    FROM pool
                )
                SELECT * FROM picked
                ORDER BY
                    CASE WHEN cum_w > (? * total_w) THEN 0 ELSE 1 END,
                    CASE WHEN cum_w > (? * total_w) THEN cum_w ELSE -cum_w END
                LIMIT 1
                """,
                params,
            )
            row = c.fetchone()
            if not row:
                return None
            data = dict(row)
            data.pop("sample_weight", None)
            data.pop("cum_w", None)
            data.pop("total_w", None)
            return data
        finally:
            conn.close()

    @staticmethod
    def pick_low_view_uniform(
        exclude_keys: Optional[Sequence[str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """从 view_count 小于等于上中位数的照片里均匀抽一张。不增加 view_count。"""
        exclude_sql, exclude_params = PhotoDAO._exclude_sql(exclude_keys)
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute(
                f"""
                WITH eligible AS (
                    SELECT {PhotoDAO._PICK_COLUMNS},
                           COALESCE(view_count, 0) AS vc
                    FROM photos
                    WHERE (missing = 0 OR missing IS NULL)
                      AND {exclude_sql}
                ),
                med AS (
                    SELECT vc AS median_vc
                    FROM eligible
                    ORDER BY vc
                    LIMIT 1
                    OFFSET (SELECT COUNT(*) / 2 FROM eligible)
                )
                SELECT eligible.id, eligible.url, eligible.display_url, eligible.source_type,
                       eligible.date, eligible.month, eligible.tags, eligible.weight,
                       eligible.view_count, eligible.missing,
                       eligible.note_title, eligible.note_body
                FROM eligible, med
                WHERE med.median_vc IS NOT NULL
                  AND eligible.vc <= med.median_vc
                ORDER BY RANDOM()
                LIMIT 1
                """,
                exclude_params,
            )
            row = c.fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    @staticmethod
    def get_deep_sea_candidate(cutoff_date: str) -> Optional[Dict[str, Any]]:
        """
        获取深海打捞候选照片（冷数据）

        SELECT + UPDATE 在 BEGIN IMMEDIATE 事务内执行，避免并发竞态。

        Args:
            cutoff_date: 截止日期，早于此日期的为冷数据

        Returns:
            照片记录字典，包含 view_count+1 后的值
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")

            # 精准打捞：优先取 view_count 最小（最少被看到）的冷照片
            c.execute("""
                SELECT url, date, month, tags, weight, view_count
                FROM photos
                WHERE date IS NOT NULL
                  AND date <= ?            -- 拍摄日期早于截止线
                ORDER BY view_count ASC,   -- 首选展示次数最少的
                         RANDOM()          -- 同频次间随机打破平局
                LIMIT 1
            """, (cutoff_date,))

            row = c.fetchone()

            if row:
                # 先自增 view_count（在同一事务内，避免 TOCTOU 竞态）
                c.execute(
                    "UPDATE photos SET view_count = view_count + 1 WHERE url = ?",
                    (row["url"],)
                )
                conn.commit()

                result = dict(row)
                result["view_count"] = row["view_count"] + 1
                return result

            conn.commit()
            return None
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def get_count() -> int:
        """获取照片总数"""
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("SELECT COUNT(*) FROM photos")
            return c.fetchone()[0]
        finally:
            conn.close()

    # ── 播放历史（推荐算法冷却池） ────────────────────────

    @staticmethod
    def record_play(photo_id: str, channel: str = '', reason: str = '') -> None:
        """
        记录一次照片播放（用于冷却池和故事连续性判断）

        Args:
            photo_id: 照片标识（优先用 id，无 id 时用 url）
            channel: 推荐频道
            reason: 推荐理由
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute(
                "INSERT INTO photo_play_history (photo_id, channel, reason) VALUES (?, ?, ?)",
                (photo_id, channel, reason)
            )
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.warning(f"record_play failed (non-fatal): {e}")
        finally:
            conn.close()

    @staticmethod
    def get_recent_played_ids(limit: int = 30) -> List[str]:
        """
        获取最近播放过的照片 ID 列表（用于冷却池过滤）

        Args:
            limit: 返回最近 N 条

        Returns:
            photo_id 列表，按播放时间倒序
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute(
                "SELECT photo_id, MAX(played_at) AS last_played "
                "FROM photo_play_history "
                "GROUP BY photo_id "
                "ORDER BY last_played DESC LIMIT ?",
                (limit,)
            )
            return [row['photo_id'] for row in c.fetchall()]
        except Exception:
            return []
        finally:
            conn.close()

    @staticmethod
    def get_last_played() -> Optional[Dict[str, Any]]:
        """
        获取最近一次播放记录（用于故事连续性判断）

        Returns:
            {photo_id, channel, reason} 或 None
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute(
                "SELECT photo_id, channel, reason FROM photo_play_history "
                "ORDER BY played_at DESC LIMIT 1"
            )
            row = c.fetchone()
            return dict(row) if row else None
        except Exception:
            return None
        finally:
            conn.close()

    @staticmethod
    def cleanup_play_history(keep_days: int = 30) -> int:
        """
        清理超过 keep_days 天的旧播放记录

        Args:
            keep_days: 保留天数

        Returns:
            删除的记录数
        """
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                "DELETE FROM photo_play_history "
                "WHERE played_at < datetime('now', ? || ' days')",
                (f"-{keep_days}",)
            )
            deleted = c.rowcount
            conn.commit()
            return deleted
        except Exception as e:
            conn.rollback()
            logger.warning(f"cleanup_play_history failed: {e}")
            return 0
        finally:
            conn.close()


class AppStateDAO:
    """应用状态存储，用于跨 worker 持久化轻量级运行时状态"""

    @staticmethod
    def set_json(key: str, value: Dict[str, Any]) -> None:
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                """
                INSERT INTO app_state (key, value, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (key, json.dumps(value, ensure_ascii=False))
            )
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def get_json(key: str) -> Optional[Dict[str, Any]]:
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("SELECT value FROM app_state WHERE key = ?", (key,))
            row = c.fetchone()
            if not row:
                return None
            return json.loads(row["value"])
        finally:
            conn.close()

    @staticmethod
    def delete(key: str) -> None:
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM app_state WHERE key = ?", (key,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()


class MessageDAO:
    """留言数据访问对象，替代 JSON 文件存储以支持并发安全"""

    @staticmethod
    def get_recent(limit: int = 50) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(limit, 200))
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute(
                """
                SELECT id, content, sender, timestamp
                FROM (
                    SELECT id, content, sender, timestamp, created_at
                    FROM messages
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                ) recent
                ORDER BY created_at ASC, id ASC
                """,
                (safe_limit,)
            )
            return [dict(row) for row in c.fetchall()]
        finally:
            conn.close()

    @staticmethod
    def insert_message(message: Dict[str, Any], keep_last: int = 200) -> None:
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            c.execute(
                """
                INSERT INTO messages (id, content, sender, timestamp)
                VALUES (?, ?, ?, ?)
                """,
                (
                    message["id"],
                    message["content"],
                    message["sender"],
                    message["timestamp"],
                )
            )
            c.execute(
                """
                DELETE FROM messages
                WHERE id NOT IN (
                    SELECT id
                    FROM messages
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                )
                """,
                (keep_last,)
            )
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def insert_many(messages: List[Dict[str, Any]]) -> int:
        if not messages:
            return 0

        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("BEGIN IMMEDIATE")
            c.executemany(
                """
                INSERT OR IGNORE INTO messages (id, content, sender, timestamp)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        message["id"],
                        message["content"],
                        message["sender"],
                        message["timestamp"],
                    )
                    for message in messages
                ]
            )
            conn.commit()
            return conn.total_changes
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @staticmethod
    def get_count() -> int:
        conn = get_db_connection()
        try:
            c = conn.cursor()
            c.execute("SELECT COUNT(*) FROM messages")
            return c.fetchone()[0]
        finally:
            conn.close()
