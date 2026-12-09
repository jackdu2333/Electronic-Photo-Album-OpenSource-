(function () {
            'use strict';

            const viewfinder = document.getElementById('viewfinder');
            const mainImg = document.getElementById('main-img');
            const tapeDateEl = document.getElementById('tape-date');
            const memoLine = document.getElementById('memo-line');
            const MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];

            let photos = [];
            let currentIndex = 0;
            let photoFailStreak = 0; // 连续加载失败熔断，避免全部失败时无限跳片
            let jitterTimer = null;

            function pad(n) { return String(n).padStart(2, '0'); }

            /* ---------- 时钟与 REC 走带计数 ---------- */
            function tickClock() {
                const now = new Date();
                document.getElementById('clock-time').textContent =
                    pad(now.getHours()) + ':' + pad(now.getMinutes());
            }

            const recStart = Date.now();
            function tickCounter() {
                const s = Math.floor((Date.now() - recStart) / 1000);
                document.getElementById('rec-counter').textContent =
                    pad(Math.floor(s / 3600)) + ':' + pad(Math.floor(s / 60) % 60) + ':' + pad(s % 60);
            }

            /* ---------- 磁带日期：真实拍摄日期优先，缺省回落当前 ---------- */
            function formatTapeDate(dateStr) {
                const m = /(\d{4})\D+(\d{1,2})\D+(\d{1,2})/.exec(String(dateStr || ''));
                if (m) {
                    return MONTHS[Number(m[2]) - 1] + ' ' + pad(Number(m[3])) + ' ' + m[1];
                }
                const now = new Date();
                return MONTHS[now.getMonth()] + ' ' + pad(now.getDate()) + ' ' + now.getFullYear();
            }

            function showTapeDate(photo) {
                tapeDateEl.textContent = 'PLAY ▸ ' + formatTapeDate(photo && photo.date);
            }

            /* ---------- 换带抖动 ---------- */
            function playJitter() {
                viewfinder.classList.add('jitter');
                document.querySelectorAll('.tracking').forEach(t => t.style.opacity = '1');
                clearTimeout(jitterTimer);
                jitterTimer = setTimeout(() => {
                    viewfinder.classList.remove('jitter');
                    document.querySelectorAll('.tracking').forEach(t => t.style.opacity = '0');
                }, 280);
            }

            /* ---------- 照片轮播 ---------- */
            function showPhoto(index) {
                if (!photos.length) return;
                currentIndex = (index + photos.length) % photos.length;
                const p = photos[currentIndex];
                const url = p.display_url || '/api/photos/' + p.id + '/image';
                // 终帧/失败态：失败自动跳下一张，连续失败超过相册数量则停下
                mainImg.onload = function () { photoFailStreak = 0; };
                mainImg.onerror = function () {
                    mainImg.onerror = null;
                    photoFailStreak += 1;
                    if (photoFailStreak < photos.length) {
                        showPhoto(currentIndex + 1);
                    }
                };
                mainImg.classList.remove('loaded');
                mainImg.src = url;
                // 等照片真正可显示再淡入，避免半载黑屏
                mainImg.addEventListener('load', function onLoaded() {
                    mainImg.removeEventListener('load', onLoaded);
                    mainImg.classList.add('loaded');
                });
                showTapeDate(p);
                playJitter();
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
                        showPhoto(0);
                        setInterval(() => showPhoto(currentIndex + 1), 8000);
                    }
                } catch (e) { console.error(e); }
            }

            /* ---------- 留言字幕（复用 /api/messages，60s 轮询） ---------- */
            function clip(text, n) {
                text = String(text || '');
                return text.length > n ? text.slice(0, n) + '…' : text;
            }

            async function fetchLatestMessage() {
                try {
                    const res = await fetch('/api/messages?limit=10', { credentials: 'same-origin' });
                    if (!res.ok) return;
                    const list = await res.json();
                    if (!Array.isArray(list) || list.length === 0) return;
                    const latest = list[list.length - 1];
                    memoLine.textContent = latest && latest.content ? 'MEMO ▸ ' + clip(latest.content, 42) : '';
                } catch (_) { /* 静默：字幕缺失不影响取景器 */ }
            }

            /* ---------- 启动 ---------- */
            document.addEventListener('DOMContentLoaded', function () {
                tickClock();
                tickCounter();
                setInterval(tickClock, 1000);
                setInterval(tickCounter, 1000);
                fetchPhotos();
                fetchLatestMessage();
                setInterval(fetchLatestMessage, 60000);
                document.addEventListener('visibilitychange', () => {
                    if (!document.hidden) {
                        tickClock();
                        fetchLatestMessage();
                    }
                });
            });
        })();
