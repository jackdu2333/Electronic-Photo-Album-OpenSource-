(function () {
            'use strict';

            const mainImg = document.getElementById('main-img');
            const photoTile = document.getElementById('photo-tile');
            const photoDateEl = document.getElementById('photo-date');
            const memoContent = document.getElementById('memo-content');
            const memoSender = document.getElementById('memo-sender');

            let photos = [];
            let currentIndex = 0;
            let photoFailStreak = 0; // 连续加载失败熔断

            function pad(n) { return String(n).padStart(2, '0'); }
            function clip(text, n) {
                text = String(text || '');
                return text.length > n ? text.slice(0, n) + '…' : text;
            }

            /* ---------- 时钟与日期 ---------- */
            const WEEKDAYS = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六'];
            function tickClock() {
                const now = new Date();
                document.getElementById('clock-time').textContent = pad(now.getHours()) + ':' + pad(now.getMinutes());
                document.getElementById('clock-date').textContent =
                    (now.getMonth() + 1) + '月' + now.getDate() + '日 · ' + WEEKDAYS[now.getDay()];
            }

            /* ---------- 照片日期戳 ---------- */
            function formatPhotoDate(dateStr) {
                const m = /(\d{4})\D+(\d{1,2})\D+(\d{1,2})/.exec(String(dateStr || ''));
                if (!m) return '';
                return m[1] + '.' + pad(Number(m[2])) + '.' + pad(Number(m[3]));
            }

            /* ---------- 照片轮播（交叉淡入，便当式温柔换片） ---------- */
            function showPhoto(index) {
                if (!photos.length) return;
                currentIndex = (index + photos.length) % photos.length;
                const p = photos[currentIndex];
                const url = p.display_url || '/api/photos/' + p.id + '/image';
                mainImg.onload = function () { photoFailStreak = 0; };
                mainImg.onerror = function () {
                    mainImg.onerror = null;
                    photoFailStreak += 1;
                    photoTile.classList.add('photo-load-error');
                    if (photoFailStreak < photos.length) showPhoto(currentIndex + 1);
                };
                mainImg.classList.remove('loaded');
                mainImg.src = url;
                mainImg.addEventListener('load', function onLoaded() {
                    mainImg.removeEventListener('load', onLoaded);
                    photoTile.classList.remove('photo-load-error');
                    mainImg.classList.add('loaded');
                });
                const d = formatPhotoDate(p.date);
                photoDateEl.textContent = d;
                photoDateEl.style.display = d ? '' : 'none';
            }

            function nextImage() { showPhoto(currentIndex + 1); }
            function prevImage() { showPhoto(currentIndex - 1); }
            window.nextImage = nextImage;
            window.prevImage = prevImage;

            async function fetchPhotos() {
                try {
                    const res = await fetch('/api/photos', { credentials: 'same-origin' });
                    const data = await res.json();
                    if (Array.isArray(data) && data.length > 0) {
                        photos = data;
                        document.getElementById('stat-count').textContent = photos.length;
                        showPhoto(0);
                        setInterval(() => showPhoto(currentIndex + 1), 8000);
                    }
                } catch (e) { console.error(e); }
            }

            /* ---------- 最新留言（含留言人） ---------- */
            async function fetchLatestMessage() {
                try {
                    const res = await fetch('/api/messages?limit=10', { credentials: 'same-origin' });
                    if (!res.ok) return;
                    const list = await res.json();
                    if (!Array.isArray(list) || list.length === 0) return;
                    const latest = list[list.length - 1];
                    if (!latest || !latest.content) return;
                    memoContent.textContent = clip(latest.content, 60);
                    memoSender.textContent = latest.sender ? '—— ' + clip(latest.sender, 12) : '';
                } catch (_) { /* 静默 */ }
            }

            /* ---------- 启动 ---------- */
            document.addEventListener('DOMContentLoaded', function () {
                tickClock();
                setInterval(tickClock, 1000);
                fetchPhotos();
                fetchLatestMessage();
                setInterval(fetchLatestMessage, 60000);
                photoTile.addEventListener('click', nextImage);
                document.addEventListener('visibilitychange', () => {
                    if (!document.hidden) {
                        tickClock();
                        fetchLatestMessage();
                    }
                });
            });
        })();
