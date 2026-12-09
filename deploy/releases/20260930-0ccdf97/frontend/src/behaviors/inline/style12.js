function getPhotoDisplayUrl(photo) {
            if (photo && photo.display_url) return photo.display_url;
            return '/static/photos/' + String(photo ? photo.url || '' : '')
                .split('/').map(p => encodeURIComponent(p)).join('/');
        }

        const PHOTO_REFRESH_MS = 5 * 60 * 1000;

        async function fetchMainPhoto() {
            try {
                const response = await fetch('/api/get_photo', { credentials: 'same-origin' });
                if (!response.ok) return;
                const photo = await response.json();
                if (!photo || !photo.url) return;
                const img = document.querySelector('.photo-frame img');
                const frame = document.querySelector('.photo-frame');
                frame.style.setProperty('--photo-bg', `url("${getPhotoDisplayUrl(photo)}")`);
                img.onerror = null;
                img.src = getPhotoDisplayUrl(photo);
                img.alt = photo.url;
                img.loading = 'eager';
                if (typeof window.__applyUnifiedPhotoMeta === 'function') {
                    window.__applyUnifiedPhotoMeta(photo);
                }
                img.onerror = () => {
                    setTimeout(fetchMainPhoto, 1200);
                };
            } catch (_) {}
        }

        // 添加随机延迟，使浮动动画不同步
        document.addEventListener('DOMContentLoaded', function() {
            const frame = document.querySelector('.photo-frame');
            const randomDelay = Math.random() * 2;
            frame.style.animationDelay = `${randomDelay}s`;

            fetchMainPhoto();
            setInterval(fetchMainPhoto, PHOTO_REFRESH_MS);

            // P1-10：补上极简时钟 chip（此前该风格连时间都没有）；右下角——左下已被 meta chip 占用
            const clockChip = document.createElement('div');
            clockChip.style.cssText = 'position:fixed;right:24px;bottom:22px;z-index:30;padding:10px 16px;border-radius:999px;background:rgba(17,22,40,0.58);border:1px solid rgba(255,255,255,0.16);color:rgba(244,247,255,0.92);font-size:13px;letter-spacing:0.12em;font-variant-numeric:tabular-nums;';
            clockChip.setAttribute('aria-hidden', 'true');
            document.body.appendChild(clockChip);
            const tick = () => {
                const now = new Date();
                clockChip.textContent = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
            };
            tick();
            setInterval(tick, 1000);

            // 添加鼠标移动视差效果（使用 rAF 节流）
            let parallaxRafId = null;
            frame.addEventListener('mousemove', (e) => {
                if (parallaxRafId) return;
                parallaxRafId = requestAnimationFrame(function() {
                    const rect = frame.getBoundingClientRect();
                    const x = e.clientX - rect.left;
                    const y = e.clientY - rect.top;

                    const centerX = rect.width / 2;
                    const centerY = rect.height / 2;

                    const rotateX = (y - centerY) / 12;
                    const rotateY = (centerX - x) / 12;

                    frame.style.transform = `translateY(-15px) scale(1.02) rotateX(${rotateX}deg) rotateY(${rotateY}deg)`;
                    parallaxRafId = null;
                });
            });
            
            frame.addEventListener('mouseleave', () => {
                frame.style.transform = '';
            });

            document.addEventListener('visibilitychange', () => {
                if (!document.hidden) {
                    fetchMainPhoto();
                }
            });
        });
