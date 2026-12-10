"""
文件上传路由模块
处理照片上传，支持批量上传和强制展示模式
"""
import logging
import os
import time
import uuid
from datetime import datetime

from flask import Blueprint, current_app, jsonify, request

from services.image import ImageProcessor, ImageValidator
from services.metadata import PhotoMetadataService
from services.photo_service import PhotoService
from services.recommendation import set_force_show

logger = logging.getLogger(__name__)

upload_bp = Blueprint('upload', __name__, url_prefix='/')


@upload_bp.route('/upload', methods=['POST'])
def upload_file():
    """
    文件上传接口

    支持：
    - 批量上传
    - 强制展示模式（force=true）

    Returns:
        JSON: {message, files: [str], failed: [{name, reason}]}。
        批量上传逐张处理，单张失败不影响其余；全部失败才返回 400。
    """
    if 'files' not in request.files:
        return jsonify({'error': 'No file part'}), 400

    files = request.files.getlist('files')

    # Check force flag
    is_force = request.args.get('force') == 'true'

    if is_force and len(files) > 1:
        return jsonify({'error': '仅支持单张照片的立即展示'}), 400

    saved_files = []
    failed = []

    for index, file in enumerate(files):
        name = file.filename if file else ''
        if not file or not ImageValidator.is_allowed(name):
            failed.append({'name': name, 'reason': '不支持的文件类型'})
            continue

        # MIME 类型验证（魔数验证 + Pillow 兜底）；单张失败只记录，不中断整批
        is_valid, mime_result = ImageValidator.validate_mime(file)
        if not is_valid:
            failed.append({'name': name, 'reason': f'无效的文件格式：{mime_result}'})
            continue

        ext = name.rsplit('.', 1)[1].lower()

        # Force HEIC to be saved as JPG
        if ext in ('heic', 'heif'):
            ext = 'jpg'

        # 使用 UUID 避免并发上传时文件名碰撞
        unique_id = uuid.uuid4().hex[:8]
        filename = f"{unique_id}_{index}.{ext}"
        upload_folder = current_app.config.get('UPLOAD_FOLDER', 'static/photos')
        saved_path = os.path.join(upload_folder, filename)
        # 目录可能尚未创建（新部署、数据目录被清理），落盘前确保存在
        os.makedirs(upload_folder, exist_ok=True)

        # Smart Compress Logic
        try:
            compressed_io = ImageProcessor.smart_compress(file)
            with open(saved_path, 'wb') as f_out:
                f_out.write(compressed_io.read())
        except Exception as e:
            logger.error(f"Save Error {filename}: {e}")
            # Fallback save
            try:
                file.seek(0)
                file.save(saved_path)
            except Exception as save_exc:
                logger.error(f"Fallback save failed {filename}: {save_exc}")
                failed.append({'name': name, 'reason': '文件保存失败'})
                continue

        saved_files.append(filename)

        # 增量更新索引，避免每次上传后全量扫描整个相册目录
        date_str = None
        month = None
        try:
            date_str = PhotoMetadataService.extract_date(saved_path)
            if date_str:
                month = datetime.strptime(date_str, '%Y-%m-%d').month
        except Exception as e:
            logger.warning(f"Metadata extraction failed for {filename}: {e}")

        PhotoService.add_imported_photo(filename, date_str, month, '', 1.0)

        if is_force:
            # 设置强制展示 10 分钟
            set_force_show(filename, time.time() + 600)
            logger.info(f"[强制展示] 设置：{filename}, 过期时间：{time.time() + 600}")

    if not saved_files:
        return jsonify({
            'error': '没有可上传的有效图片文件',
            'files': [],
            'failed': failed,
        }), 400

    message = f'Successfully uploaded {len(saved_files)} files'
    if failed:
        message += f'（{len(failed)} 个失败）'
    return jsonify({
        'message': message,
        'files': saved_files,
        'failed': failed,
    })
