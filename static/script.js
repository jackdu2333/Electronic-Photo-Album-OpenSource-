document.addEventListener('DOMContentLoaded', () => {
    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || '';

    function getCsrfHeaders(extraHeaders = {}) {
        return csrfToken ? { ...extraHeaders, 'X-CSRFToken': csrfToken } : extraHeaders;
    }

    // ==========================================
    // SHARED UTILITIES
    // ==========================================
    const toastContainer = document.getElementById('toast-container');

    // Create container if missing (Main page might not have it in HTML)
    if (!toastContainer && document.body) {
        const div = document.createElement('div');
        div.id = 'toast-container';
        document.body.appendChild(div);
    }

    function showToast(message, type = 'info') {
        const container = document.getElementById('toast-container');
        if (!container) return;

        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        toast.textContent = message;

        container.appendChild(toast);

        // Trigger reflow for animation
        void toast.offsetWidth;
        toast.classList.add('show');

        setTimeout(() => {
            toast.classList.remove('show');
            setTimeout(() => {
                toast.remove();
            }, 300);
        }, 3000);
    }

    function photoStaticUrl(filename) {
        return '/static/photos/' + String(filename || '')
            .split('/')
            .map(part => encodeURIComponent(part))
            .join('/');
    }

    function photoApiPath(filename) {
        return '/api/images/' + String(filename || '')
            .split('/')
            .map(part => encodeURIComponent(part))
            .join('/');
    }

    // v3.0: 统一 display_url 入口。优先使用后端返回的 display_url，
    // 旧接口没有该字段时回退到 /static/photos/ 拼接。
    function getPhotoDisplayUrl(photo) {
        if (photo && photo.display_url) return photo.display_url;
        return photoStaticUrl(photo ? photo.url : '');
    }

    // ==========================================
    // PAGE DETECTION
    // ==========================================
    const isMainPage = !!document.getElementById('slideshow-container');
    const isAdminPage = !!document.getElementById('drop-zone');
    const currentHomeStyle = document.documentElement.getAttribute('data-home-style') || 'style-1';

    // ==========================================
    // MAIN PAGE LOGIC (Slideshow & Chat)
    // ==========================================
    if (isMainPage) {
        initSlideshow();
        // style-4 为极简信息卡，不启用留言轮询与发送逻辑
        if (currentHomeStyle !== 'style-4') {
            initChat();
        }
    }

    function clampChannel(value, min = 0, max = 255) {
        return Math.max(min, Math.min(max, Math.round(value)));
    }

    function mixColor(base, target, weight) {
        return [
            clampChannel(base[0] * (1 - weight) + target[0] * weight),
            clampChannel(base[1] * (1 - weight) + target[1] * weight),
            clampChannel(base[2] * (1 - weight) + target[2] * weight)
        ];
    }

    function colorToCss(color) {
        return color.map(channel => clampChannel(channel)).join(', ');
    }

    function applyAmbientPanelTheme(sourceImage) {
        const root = document.documentElement;
        const activeStyle = root.getAttribute('data-home-style');
        if (!['style-2', 'style-4', 'style-6'].includes(activeStyle) || !sourceImage || !sourceImage.naturalWidth) {
            return;
        }

        try {
            const canvas = document.createElement('canvas');
            const context = canvas.getContext('2d', { willReadFrequently: true });
            if (!context) return;

            const sampleWidth = 40;
            const sampleHeight = 40;
            canvas.width = sampleWidth;
            canvas.height = sampleHeight;
            context.drawImage(sourceImage, 0, 0, sampleWidth, sampleHeight);

            const { data } = context.getImageData(0, 0, sampleWidth, sampleHeight);
            let totalWeight = 0;
            let avgR = 0;
            let avgG = 0;
            let avgB = 0;
            let brightestScore = -1;
            let darkestScore = 1000;
            let brightColor = [82, 119, 186];
            let darkColor = [26, 34, 46];

            for (let i = 0; i < data.length; i += 4) {
                const alpha = data[i + 3] / 255;
                if (alpha < 0.35) continue;

                const r = data[i];
                const g = data[i + 1];
                const b = data[i + 2];
                const luma = (r * 0.299) + (g * 0.587) + (b * 0.114);
                const saturation = Math.max(r, g, b) - Math.min(r, g, b);
                const weight = alpha * (0.8 + saturation / 255);

                avgR += r * weight;
                avgG += g * weight;
                avgB += b * weight;
                totalWeight += weight;

                if (luma > brightestScore) {
                    brightestScore = luma;
                    brightColor = [r, g, b];
                }
                if (luma < darkestScore) {
                    darkestScore = luma;
                    darkColor = [r, g, b];
                }
            }

            if (!totalWeight) return;

            const averageColor = [
                avgR / totalWeight,
                avgG / totalWeight,
                avgB / totalWeight
            ];

            const primary = mixColor(averageColor, [255, 255, 255], 0.12);
            const secondary = mixColor(brightColor, [120, 164, 220], 0.22);
            const tertiary = mixColor(darkColor, [12, 18, 28], 0.36);
            const ambientAccent = mixColor(averageColor, [255, 234, 228], 0.24);

            root.style.setProperty('--style2-panel-color-a', colorToCss(primary));
            root.style.setProperty('--style2-panel-color-b', colorToCss(secondary));
            root.style.setProperty('--style2-panel-color-c', colorToCss(tertiary));
            root.style.setProperty('--style2-ambient-rgb', colorToCss(ambientAccent));

            const glassA = mixColor(averageColor, [255, 214, 165], 0.16);
            const glassB = mixColor(brightColor, [255, 238, 192], 0.18);
            const glassC = mixColor(darkColor, [70, 110, 140], 0.28);

            root.style.setProperty('--style4-card-color-a', colorToCss(glassA));
            root.style.setProperty('--style4-card-color-b', colorToCss(glassB));
            root.style.setProperty('--style4-card-color-c', colorToCss(glassC));

            const posterA = mixColor(averageColor, [245, 241, 236], 0.72);
            const posterB = mixColor(averageColor, [231, 234, 237], 0.58);
            const posterC = mixColor(brightColor, [201, 209, 218], 0.44);
            root.style.setProperty('--style6-surface-a', colorToCss(posterA));
            root.style.setProperty('--style6-surface-b', colorToCss(posterB));
            root.style.setProperty('--style6-surface-c', colorToCss(posterC));
        } catch (error) {
            console.warn('Ambient panel theme extraction failed:', error);
        }
    }

    function initSlideshow() {
        const container = document.getElementById('slideshow-container');
        const prevBtn = document.getElementById('prev-btn');
        const nextBtn = document.getElementById('next-btn');

        // History stack for "Previous" button
        // Store full image objects: {url: '...', date: '...'}
        let history = [];
        let currentPhoto = null; // Current photo object
        let slideshowInterval = null;
        const SLIDE_DURATION = 300000; // 5 Minutes
        let isNavigating = false; // Debounce flag for remote control

        // Preload cache: fetch the next photo in advance
        let preloadedPhoto = null;
        let preloadedImgEl = null; // Keep an Image() reference to hold browser cache

        const STYLE2_CHANNEL_LABELS = {
            today_memory: '今日回忆',
            long_time_no_see: '好久不见',
            story: '小故事',
            highlight: '高光时刻',
            serendipity: '随缘漫游'
        };

        function restartStyle2Progress() {
            const fill = document.getElementById('style2-progress-fill');
            if (!fill) return;
            fill.style.transition = 'none';
            fill.style.width = '0%';
            void fill.offsetWidth;
            fill.style.transition = `width ${SLIDE_DURATION}ms linear`;
            fill.style.width = '100%';
        }

        function updateStyle2Subtitle(photoData) {
            const dateEl = document.getElementById('style2-subtitle-date');
            const dotEl = document.getElementById('style2-subtitle-dot');
            const ageEl = document.getElementById('style2-subtitle-age');
            const pillEl = document.getElementById('style2-curator-pill');
            if (!dateEl || !dotEl || !ageEl || !pillEl) return;

            const rawDate = photoData && photoData.date ? String(photoData.date).trim() : '';
            dateEl.textContent = rawDate ? rawDate.replace(/-/g, ' · ') : '';

            let photoAgeText = '';
            if (rawDate && BABY_CONFIG.birthday) {
                const rawAge = getBabyAge(rawDate);
                if (rawAge) {
                    photoAgeText = `拍这张时${rawAge.replace(/了$/, '').trim()}`;
                }
            }
            ageEl.textContent = photoAgeText;
            dotEl.hidden = !(rawDate && photoAgeText);

            if (photoData && photoData.is_salvaged === true) {
                pillEl.textContent = '✦ 深海打捞 · 记忆重现';
                pillEl.classList.add('is-salvaged');
                pillEl.hidden = false;
            } else {
                pillEl.classList.remove('is-salvaged');
                const channelKey = photoData && photoData.recommend_channel ? String(photoData.recommend_channel) : '';
                const channelLabel = STYLE2_CHANNEL_LABELS[channelKey] || '';
                const reason = photoData && photoData.recommend_reason ? String(photoData.recommend_reason).trim() : '';
                if (channelLabel && reason && reason !== channelLabel && reason.length <= 14) {
                    pillEl.textContent = `✦ ${channelLabel} · ${reason}`;
                    pillEl.hidden = false;
                } else if (channelLabel || reason) {
                    pillEl.textContent = `✦ ${channelLabel || reason}`;
                    pillEl.hidden = false;
                } else {
                    pillEl.textContent = '';
                    pillEl.hidden = true;
                }
            }
        }

        // Start slideshow immediately using server logic
        nextImage();
        startSlideshowTimer();

        // Force Show Polling
        let isForceMode = false;
        let currentDisplayedUrl = null;

        const forceShowTimer = setInterval(checkForceShow, 10000); // Check every 10s

        function checkForceShow() {
            fetch('/api/status', { credentials: 'same-origin' })
                .then(res => {
                    if (!res.ok) throw new Error('status auth/network error');
                    return res.json();
                })
                .then(data => {
                    const forceUrl = data.force_url;

                    if (forceUrl) {
                        if (currentDisplayedUrl !== forceUrl) {
                            console.log("Force inserting:", forceUrl);
                            isForceMode = true;
                            if (slideshowInterval) clearInterval(slideshowInterval);
                            nextImage();
                        }
                    } else {
                        if (isForceMode) {
                            isForceMode = false;
                            console.log("Resuming slideshow");
                            startSlideshowTimer();
                            nextImage();
                        }
                    }
                })
                .catch(err => console.error("Poll error", err));
        }

        function formatRecommendChannelLabel(photoData) {
            if (!photoData) return '';
            if (photoData.is_salvaged === true) return '深海打捞';
            const rawChannel = String(photoData.recommend_channel || '').trim();
            if (!rawChannel) return '';
            const extraAliases = {
                mini_story: '小故事',
                highlights: '高光时刻'
            };
            return STYLE2_CHANNEL_LABELS[rawChannel] || extraAliases[rawChannel] || rawChannel;
        }

        // Functions
        function showImage(photoData, direction = 'next') {
            if (!photoData || !photoData.url) return;

            currentDisplayedUrl = photoData.url;

            const url = getPhotoDisplayUrl(photoData);
            const date = photoData.date;

            updateStyle2Subtitle(photoData);
            restartStyle2Progress();

            // Create Slide Group (starts invisible, opacity:0 via CSS)
            const group = document.createElement('div');
            group.className = 'slide-group';

            // Background (Blurred) — hint GPU this will animate
            const bg = document.createElement('img');
            bg.className = 'slide-bg';
            bg.style.willChange = 'opacity';

            // Foreground (Contain)
            const fg = document.createElement('img');
            fg.className = 'slide';
            fg.alt = photoData.tags || '照片';  // 无障碍 alt 属性
            fg.onload = () => {
                const isPortrait = fg.naturalHeight > fg.naturalWidth;
                fg.classList.toggle('is-portrait', isPortrait);
                fg.classList.toggle('is-landscape', !isPortrait);
                group.classList.toggle('is-portrait', isPortrait);
                group.classList.toggle('is-landscape', !isPortrait);
                applyAmbientPanelTheme(fg);
            };
            fg.onerror = () => {
                // 前景图加载失败时跳过当前照片
                console.warn('Foreground image load failed:', url);
                setTimeout(() => { if (!isNavigating) nextImage(); }, 3000);
            };
            fg.src = url;
            if (fg.complete && fg.naturalWidth > 0) {
                const isPortrait = fg.naturalHeight > fg.naturalWidth;
                fg.classList.toggle('is-portrait', isPortrait);
                fg.classList.toggle('is-landscape', !isPortrait);
                group.classList.toggle('is-portrait', isPortrait);
                group.classList.toggle('is-landscape', !isPortrait);
                applyAmbientPanelTheme(fg);
            }

            // Date Overlay
            if (date) {
                const dateEl = document.createElement('div');
                dateEl.className = 'slide-date';

                const primaryLine = document.createElement('div');
                primaryLine.className = 'slide-date-primary';

                const channelDot = document.createElement('span');
                channelDot.className = 'slide-channel-dot';
                channelDot.setAttribute('aria-hidden', 'true');
                primaryLine.appendChild(channelDot);

                const channelLabel = formatRecommendChannelLabel(photoData);
                if (channelLabel) {
                    const channelSpan = document.createElement('span');
                    channelSpan.className = 'slide-channel-prefix';
                    channelSpan.textContent = `${channelLabel} · `;
                    primaryLine.appendChild(channelSpan);
                }

                const prefixSpan = document.createElement('span');
                prefixSpan.className = 'slide-date-prefix';
                prefixSpan.textContent = '拍摄于: ';
                primaryLine.appendChild(prefixSpan);

                const valueSpan = document.createElement('span');
                valueSpan.className = 'slide-date-value';
                valueSpan.textContent = date;
                primaryLine.appendChild(valueSpan);

                dateEl.appendChild(primaryLine);

                // Baby Age Logic (Only if name matches or any tag exists if name is generic)
                const targetName = window.BABY_CONFIG.name || "宝宝";
                if (photoData.tags && (photoData.tags.indexOf(targetName) !== -1)) {
                    const ageText = getBabyAge(date);
                    if (ageText) {
                        const ageLine = document.createElement('div');
                        ageLine.className = 'slide-age-line';
                        ageLine.textContent = ageText;
                        dateEl.appendChild(ageLine);
                    }
                }

                group.appendChild(dateEl);
            }

            group.appendChild(bg);
            group.appendChild(fg);

            // ── 深海打捞彩蛋：is_salvaged 视觉注入 ──────────────────────
            if (photoData.is_salvaged === true) {
                // 给前景图加复古滤镜（transition 由 CSS 控制，2s 平滑过渡）
                fg.classList.add('salvage-filter');

                // 动态创建「记忆偶然被打捞」浮字
                const salvageText = document.createElement('div');
                salvageText.className = 'salvage-text';
                salvageText.textContent = '记忆偶然被打捞';
                group.appendChild(salvageText);
            } else {
                // 常规照片：清除残留状态
                fg.classList.remove('salvage-filter');
                // salvage-text 随 group 新建，不会有残留，无需额外清除
            }
            // ──────────────────────────────────────────────────────────────

            container.appendChild(group);

            // ✅ Wait for background image to fully load before fading in
            // This prevents the "blank → blurry jump" artifact
            const triggerFadeIn = () => {
                requestAnimationFrame(() => {
                    group.classList.add('active');
                });
            };

            if (bg.complete && bg.naturalWidth > 0) {
                // Already cached by browser (e.g. preloaded)
                triggerFadeIn();
            } else {
                bg.onload = triggerFadeIn;
                bg.onerror = triggerFadeIn; // Fail gracefully
            }
            // Assign src after registering onload to avoid race condition
            bg.src = url;

            // Preload the next photo after a short delay so it doesn't compete
            // with the current transition's network/render budget
            setTimeout(preloadNext, 1500);

            // Clean up old slides — actively release image memory
            const allGroups = container.querySelectorAll('.slide-group');
            if (allGroups.length > 2) {
                for (let i = 0; i < allGroups.length - 2; i++) {
                    const oldGroup = allGroups[i];
                    const imgs = oldGroup.querySelectorAll('img');
                    imgs.forEach(img => { img.src = ''; img.removeAttribute('src'); });
                    oldGroup.remove();
                }
            }
            // Remove the second-to-last after transition completes
            if (allGroups.length >= 2) {
                const fadeOutGroup = allGroups[allGroups.length - 2];
                setTimeout(() => {
                    if (fadeOutGroup && fadeOutGroup.parentNode) {
                        const imgs = fadeOutGroup.querySelectorAll('img');
                        imgs.forEach(img => { img.src = ''; img.removeAttribute('src'); });
                        fadeOutGroup.remove();
                    }
                    isNavigating = false;
                }, 2500);
            } else {
                isNavigating = false;
            }

            const loading = document.getElementById('loading');
            if (loading) loading.remove();
        }

        // ✅ Preload next photo from server into browser cache
        function preloadNext() {
            fetch('/api/get_photo', { credentials: 'same-origin' })
                .then(res => {
                    if (!res.ok) throw new Error('Preload failed');
                    return res.json();
                })
                .then(photo => {
                    preloadedPhoto = photo;
                    // Pre-fetch both bg and fg into browser cache
                    const url = getPhotoDisplayUrl(photo);
                    preloadedImgEl = new Image();
                    preloadedImgEl.src = url;
                })
                .catch(err => console.warn('Preload error (non-critical):', err));
        }

        // Get baby config from backend
        const BABY_CONFIG = window.BABY_CONFIG || { name: '', birthday: '' };

        function updateStyle2BabyCurrentAge() {
            const ageEl = document.getElementById('style2-baby-age');
            if (!ageEl || !BABY_CONFIG.birthday) return;
            const now = new Date();
            const todayStr = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
            const rawAge = getBabyAge(todayStr);
            if (!rawAge) {
                ageEl.textContent = '';
                return;
            }
            const cleanAge = rawAge.replace(/了$/, '').trim();
            if (BABY_CONFIG.name && cleanAge.startsWith(BABY_CONFIG.name)) {
                const agePart = cleanAge.slice(BABY_CONFIG.name.length).trim();
                ageEl.textContent = agePart ? `${BABY_CONFIG.name} · ${agePart}` : BABY_CONFIG.name;
            } else {
                ageEl.textContent = cleanAge;
            }
        }

        function getBabyAge(dateStr) {
            if (!dateStr) return null;

            // Parse birthday from config (format: YYYY-MM-DD)
            const birthday = BABY_CONFIG.birthday;
            if (!birthday) return null;

            const birthParts = birthday.split('-');
            const birthYear = parseInt(birthParts[0], 10);
            const birthMonth = parseInt(birthParts[1], 10);
            const birthDay = parseInt(birthParts[2], 10);

            const photoParts = dateStr.split('-');
            const photoYear = parseInt(photoParts[0], 10);
            const photoMonth = parseInt(photoParts[1], 10);
            const photoDay = parseInt(photoParts[2], 10);

            if ([birthYear, birthMonth, birthDay, photoYear, photoMonth, photoDay].some(Number.isNaN)) {
                return null;
            }

            let ageYears = photoYear - birthYear;
            let ageMonths = photoMonth - birthMonth;
            let ageDays = photoDay - birthDay;

            if (ageDays < 0) {
                ageMonths--;
            }
            if (ageMonths < 0) {
                ageYears--;
                ageMonths += 12;
            }

            if (ageYears < 0) return null;

            let result = BABY_CONFIG.name || "宝宝 ";
            if (ageYears > 0) {
                result += `${ageYears} 岁`;
            }
            if (ageMonths > 0) {
                if (ageYears > 0) result += " ";
                result += `${ageMonths} 个月`;
            } else if (ageYears === 0 && ageMonths === 0) {
                return BABY_CONFIG.name ? `${BABY_CONFIG.name} 满月了` : "宝宝满月了";
            }
            return result + "了";
        }

        updateStyle2BabyCurrentAge();

        function nextImage() {
            // ✅ Use preloaded photo if available for instant display
            if (preloadedPhoto) {
                const photo = preloadedPhoto;
                preloadedPhoto = null;
                preloadedImgEl = null;
                if (currentPhoto) {
                    history.push(currentPhoto);
                    if (history.length > 50) history.shift();
                }
                currentPhoto = photo;
                showImage(photo, 'next');
                return;
            }

            // Fallback: fetch from server if no preloaded photo ready
            fetch('/api/get_photo', { credentials: 'same-origin' })
                .then(res => {
                    if (!res.ok) throw new Error('Failed to load photo');
                    return res.json();
                })
                .then(photo => {
                    if (currentPhoto) {
                        history.push(currentPhoto);
                        if (history.length > 50) history.shift();
                    }
                    currentPhoto = photo;
                    showImage(photo, 'next');
                })
                .catch(err => {
                    console.error("Slideshow error:", err);
                    isNavigating = false; // Fix: release the lock on error
                    setTimeout(nextImage, 10000);
                });
        }

        function prevImage() {
            if (history.length > 0) {
                // If we go back, the current photo is lost to future "next" logic (it will be random again)
                // But we can just pop from history.
                const photo = history.pop();
                currentPhoto = photo; // Update current
                showImage(photo, 'prev');
            } else {
                // Fallback if no history
                nextImage();
            }
        }

        function startSlideshowTimer() {
            if (slideshowInterval) clearInterval(slideshowInterval);
            slideshowInterval = setInterval(() => {
                nextImage();
            }, SLIDE_DURATION);
        }

        function resetTimer() {
            startSlideshowTimer();
            restartStyle2Progress();
        }

        // Event Listeners (Override inline onclicks logic)
        // Note: Inline onclick="prevImage()" expects global function. 
        // We will attach listeners directly to elements and expose globals as fallback.

        if (prevBtn) {
            prevBtn.onclick = (e) => {
                e.preventDefault();
                prevImage();
                resetTimer();
            };
        }
        if (nextBtn) {
            nextBtn.onclick = (e) => {
                e.preventDefault();
                nextImage();
                resetTimer();
            };
        }
        // Expose functions globally for Android TV remote control (use namespace)
        window.PhotoFrame = window.PhotoFrame || {};
        window.PhotoFrame.prevImage = function () {
            if (isNavigating) return;
            isNavigating = true;
            prevImage();
            resetTimer();
        };
        window.PhotoFrame.nextImage = function () {
            if (isNavigating) return;
            isNavigating = true;
            nextImage();
            resetTimer();
        };
        // 向后兼容：保留全局引用
        window.prevImage = window.PhotoFrame.prevImage;
        window.nextImage = window.PhotoFrame.nextImage;

        // Keyboard event listener for TV remote D-Pad keys (with debounce)
        document.addEventListener('keydown', function (e) {
            if (isNavigating) return; // Debounce: ignore if still transitioning
            switch (e.key) {
                case 'ArrowLeft':
                    isNavigating = true;
                    prevImage();
                    resetTimer();
                    e.preventDefault();
                    break;
                case 'ArrowRight':
                case 'Enter':
                    isNavigating = true;
                    nextImage();
                    resetTimer();
                    e.preventDefault();
                    break;
            }
        });
    }

    function initChat() {
        const messagesContainer = document.getElementById('chat-messages');
        const chatContainer = document.getElementById('chat-container');
        const input = document.getElementById('chat-input');
        const sendBtn = document.getElementById('chat-send-btn');
        let lastMessageId = null;

        // Fetch Messages
        function fetchMessages() {
            fetch('/api/messages?limit=50', { credentials: 'same-origin' })
                .then(res => {
                    if (!res.ok) throw new Error('messages auth/network error');
                    return res.json();
                })
                .then(data => {
                    renderMessages(data);
                })
                .catch(err => console.error('Chat error:', err));
        }

        function escapeHtml(str) {
            return String(str)
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;')
                .replace(/'/g, '&#39;');
        }

        function formatMessageTime(ts) {
            if (!ts) return '';
            const parsed = new Date(typeof ts === 'string' ? ts.replace(' ', 'T') : ts);
            if (Number.isNaN(parsed.getTime())) return '';
            const now = new Date();
            const hh = String(parsed.getHours()).padStart(2, '0');
            const mm = String(parsed.getMinutes()).padStart(2, '0');
            const isSameDay =
                parsed.getFullYear() === now.getFullYear() &&
                parsed.getMonth() === now.getMonth() &&
                parsed.getDate() === now.getDate();
            if (isSameDay) {
                return ` · ${hh}:${mm}`;
            }
            const m = String(parsed.getMonth() + 1).padStart(2, '0');
            const d = String(parsed.getDate()).padStart(2, '0');
            return ` · ${m}-${d} ${hh}:${mm}`;
        }

        function renderMessages(messages) {
            // 只有当用户本来就在底部附近时，刷新后才自动吸附到底部；
            // 否则保留当前位置，避免用户向上翻历史留言时被强制拉回底部。
            const isNearBottom =
                chatContainer.scrollTop + chatContainer.clientHeight >= chatContainer.scrollHeight - 50;

            messagesContainer.innerHTML = '';

            messages.forEach(msg => {
                const row = document.createElement('div');
                const isMine = msg.sender === CURRENT_USER;
                row.className = `message-row ${isMine ? 'my-message' : 'their-message'}`;

                const timeSuffix = formatMessageTime(msg.timestamp);
                const senderText = `${escapeHtml(msg.sender || '家人')}${escapeHtml(timeSuffix)}`;
                const nameHtml = `<div class="sender-name${isMine ? ' my-sender-name' : ''}">${senderText}</div>`;

                row.innerHTML = `
                    ${nameHtml}
                    <div class="message-bubble">${escapeHtml(msg.content)}</div>
                `;
                messagesContainer.appendChild(row);
                lastMessageId = msg.id;
            });

            if (isNearBottom || messages.length <= 3) {
                chatContainer.scrollTop = chatContainer.scrollHeight;
            }
        }

        function sendMessage() {
            const content = input.value.trim();
            if (!content) return;

            fetch('/api/send', {
                method: 'POST',
                credentials: 'same-origin',
                headers: getCsrfHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ content: content })
            })
                .then(res => {
                    if (!res.ok) throw new Error('send auth/network error');
                    return res.json();
                })
                .then(msg => {
                    input.value = '';
                    fetchMessages(); // Refresh immediately
                })
                .catch(err => {
                    console.error('Send error:', err);
                    showToast('发送失败', 'error');
                });
        }

        if (sendBtn) {
            sendBtn.addEventListener('click', sendMessage);
        }

        if (input) {
            input.addEventListener('keypress', (e) => {
                if (e.key === 'Enter') sendMessage();
            });
        }

        // Poll for messages (with exponential backoff on failure)
        let pollInterval = 30000;
        let pollFailures = 0;
        let messageTimer = null;

        function schedulePoll() {
            messageTimer = setTimeout(() => {
                fetch('/api/messages?limit=50', { credentials: 'same-origin' })
                    .then(res => {
                        if (!res.ok) throw new Error('messages auth/network error');
                        pollFailures = 0;
                        pollInterval = 30000;  // 成功后重置间隔
                        return res.json();
                    })
                    .then(data => renderMessages(data))
                    .catch(err => {
                        console.error('Chat error:', err);
                        pollFailures++;
                        // 指数退避：30s → 60s → 120s → 240s → 最大 300s
                        pollInterval = Math.min(30000 * Math.pow(2, pollFailures), 300000);
                    })
                    .finally(() => schedulePoll());
            }, pollInterval);
        }
        schedulePoll();
        fetchMessages();
    }


    // ==========================================
    // ADMIN PAGE LOGIC
    // ==========================================
    if (isAdminPage) {
        initAdmin();
    }

    function initAdmin() {
        const dropZone = document.getElementById('drop-zone');
        const fileInput = document.getElementById('file-input');
        const previewArea = document.getElementById('upload-preview-area');
        const previewGrid = document.getElementById('preview-grid');
        const selectedCountSpan = document.getElementById('selected-count');
        const clearBtn = document.getElementById('clear-selection-btn');
        const uploadBtn = document.getElementById('upload-btn');
        const uploadForceBtn = document.getElementById('upload-force-btn');
        const progressContainer = document.getElementById('progress-container');
        const progressBar = document.getElementById('progress-bar');
        const progressText = document.getElementById('progress-text');

        // Gallery
        const galleryGrid = document.getElementById('gallery-grid');
        const refreshBtn = document.getElementById('refresh-gallery-btn');

        let selectedFiles = [];

        // --- Upload Logic ---
        // dropZone is now a <label>, so click triggers input natively. 
        // No JS listener needed for click.

        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropZone.classList.add('drag-over');
        });

        dropZone.addEventListener('dragleave', () => {
            dropZone.classList.remove('drag-over');
        });

        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('drag-over');
            handleFiles(e.dataTransfer.files);
        });

        fileInput.addEventListener('change', (e) => {
            handleFiles(e.target.files);
            fileInput.value = '';
        });

        function handleFiles(files) {
            const newFiles = Array.from(files).filter(file => file.type.startsWith('image/'));
            if (newFiles.length === 0) return;

            selectedFiles = [...selectedFiles, ...newFiles];
            updatePreviewUI();
        }

        function updatePreviewUI() {
            previewGrid.innerHTML = '';
            selectedCountSpan.textContent = `已选择 ${selectedFiles.length} 个文件`;

            if (selectedFiles.length > 0) {
                previewArea.classList.remove('hidden');
            } else {
                previewArea.classList.add('hidden');
                return;
            }

            selectedFiles.forEach((file, index) => {
                const reader = new FileReader();
                reader.onload = (e) => {
                    const card = document.createElement('div');
                    card.className = 'preview-card';

                    // 使用 textContent 防止文件名 XSS
                    const previewImage = document.createElement('div');
                    previewImage.className = 'preview-image';
                    previewImage.style.backgroundImage = `url('${e.target.result}')`;

                    const previewInfo = document.createElement('div');
                    previewInfo.className = 'preview-info';

                    const fileNameSpan = document.createElement('span');
                    fileNameSpan.className = 'file-name';
                    fileNameSpan.textContent = file.name;  // textContent 防 XSS

                    const removeBtn = document.createElement('button');
                    removeBtn.className = 'remove-btn';
                    removeBtn.dataset.index = index;
                    removeBtn.innerHTML = '&times;';

                    previewInfo.appendChild(fileNameSpan);
                    previewInfo.appendChild(removeBtn);
                    card.appendChild(previewImage);
                    card.appendChild(previewInfo);

                    card.querySelector('.remove-btn').addEventListener('click', (ev) => {
                        ev.stopPropagation();
                        removeFile(index);
                    });
                    previewGrid.appendChild(card);
                };
                reader.readAsDataURL(file);
            });
        }

        function removeFile(index) {
            selectedFiles.splice(index, 1);
            updatePreviewUI();
        }

        clearBtn.addEventListener('click', () => {
            selectedFiles = [];
            updatePreviewUI();
        });

        uploadBtn.addEventListener('click', () => {
            if (selectedFiles.length === 0) {
                showToast('请先选择文件', 'error');
                return;
            }

            const formData = new FormData();
            selectedFiles.forEach(file => {
                formData.append('files', file);
            });

            uploadBtn.disabled = true;
            uploadBtn.textContent = '上传中...';
            progressContainer.classList.remove('hidden');
            progressBar.style.width = '0%';
            progressText.textContent = '准备上传...';

            const xhr = new XMLHttpRequest();
            xhr.open('POST', '/upload', true);
            if (csrfToken) xhr.setRequestHeader('X-CSRFToken', csrfToken);

            xhr.upload.onprogress = (e) => {
                if (e.lengthComputable) {
                    const percentComplete = (e.loaded / e.total) * 100;
                    progressBar.style.width = percentComplete + '%';
                    progressText.textContent = `上传进度: ${Math.round(percentComplete)}%`;
                }
            };

            xhr.onload = function () {
                if (xhr.status === 200) {
                    showToast(`成功上传 ${selectedFiles.length} 张图片`, 'success');
                    selectedFiles = [];
                    updatePreviewUI();
                    loadGallery();
                } else {
                    showToast('上传失败: ' + xhr.statusText, 'error');
                }
                uploadBtn.disabled = false;
                uploadBtn.textContent = '开始上传';
                progressContainer.classList.add('hidden');
            };

            xhr.onerror = function () {
                showToast('网络错误', 'error');
                uploadBtn.disabled = false;
                uploadBtn.textContent = '开始上传';
                progressContainer.classList.add('hidden');
            };

            xhr.send(formData);
        });

        // Force Upload Logic
        if (uploadForceBtn) {
            uploadForceBtn.addEventListener('click', () => {
                if (selectedFiles.length === 0) {
                    showToast('请先选择文件', 'error');
                    return;
                }
                if (selectedFiles.length !== 1) {
                    showToast('“立即展示”功能仅支持单张照片', 'error');
                    return;
                }

                const formData = new FormData();
                formData.append('files', selectedFiles[0]);

                uploadForceBtn.disabled = true;
                uploadForceBtn.textContent = '处理中...';
                progressContainer.classList.remove('hidden');
                progressBar.style.width = '0%';
                progressText.textContent = '正在上传并设置优先展示...';

                const xhr = new XMLHttpRequest();
                xhr.open('POST', '/upload?force=true', true);
                if (csrfToken) xhr.setRequestHeader('X-CSRFToken', csrfToken);

                xhr.upload.onprogress = (e) => {
                    if (e.lengthComputable) {
                        const percentComplete = (e.loaded / e.total) * 100;
                        progressBar.style.width = percentComplete + '%';
                        progressText.textContent = `上传进度: ${Math.round(percentComplete)}%`;
                    }
                };

                xhr.onload = function () {
                    if (xhr.status === 200) {
                        showToast(`已成功上传并将在几秒内展示`, 'success');
                        selectedFiles = [];
                        updatePreviewUI();
                        loadGallery();
                    } else {
                        showToast('上传失败 (可能非单张或服务器错误)', 'error');
                    }
                    uploadForceBtn.disabled = false;
                    uploadForceBtn.textContent = '上传并立即展示 (10分钟)';
                    progressContainer.classList.add('hidden');
                };

                xhr.onerror = function () {
                    showToast('网络错误', 'error');
                    uploadForceBtn.disabled = false;
                    uploadForceBtn.textContent = '上传并立即展示 (10分钟)';
                    progressContainer.classList.add('hidden');
                };

                xhr.send(formData);
            });
        }

        // --- Gallery Logic ---
        function loadGallery() {
            galleryGrid.innerHTML = '<div class="loading-spinner">正在加载照片库...</div>';

            fetch('/api/images', { credentials: 'same-origin' })
                .then(response => {
                    if (!response.ok) throw new Error('Network error');
                    const contentType = response.headers.get("content-type");
                    if (!contentType || !contentType.includes("application/json")) {
                        throw new TypeError("No JSON");
                    }
                    return response.json();
                })
                .then(data => {
                    // Update: data is now list of objects {url, date}
                    renderGallery(data);
                })
                .catch(error => {
                    console.error('Error loading gallery:', error);
                    galleryGrid.innerHTML = '<div class="error-msg">加载照片失败，请刷新重试</div>';
                });
        }

        function renderGallery(imageObjects) {
            galleryGrid.innerHTML = '';

            if (imageObjects.length === 0) {
                galleryGrid.innerHTML = '<div class="empty-state">相册是空的，快去上传吧！</div>';
                return;
            }

            imageObjects.forEach(img => {
                const card = document.createElement('div');
                card.className = 'gallery-card-item';
                const filename = img.url; // Relative path from backend
                const url = getPhotoDisplayUrl(img);
                const dateInfo = img.date ? `\n拍摄时间: ${img.date}` : '';

                const imageDiv = document.createElement('div');
                imageDiv.className = 'gallery-image';
                imageDiv.style.backgroundImage = `url("${url}")`;
                imageDiv.title = `${filename}${dateInfo}`;
                // P1-11：预加载探测，加载失败给出占位背景而不是无提示灰块
                const probe = new Image();
                probe.onerror = () => imageDiv.classList.add('gallery-image-error');
                probe.src = url;

                const overlay = document.createElement('div');
                overlay.className = 'gallery-overlay';

                const deleteBtn = document.createElement('button');
                deleteBtn.type = 'button';
                deleteBtn.className = 'delete-btn';
                deleteBtn.title = '删除图片';
                deleteBtn.innerHTML = '<svg class="icon" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"></path></svg>';
                deleteBtn.addEventListener('click', () => {
                    if (confirm('确定要删除这张照片吗？')) {
                        deleteImage(filename, card);
                    }
                });

                const viewLink = document.createElement('a');
                viewLink.href = url;
                viewLink.target = '_blank';
                viewLink.rel = 'noopener noreferrer';
                viewLink.className = 'view-btn';
                viewLink.title = '查看大图';
                viewLink.innerHTML = '<svg class="icon" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"></path></svg>';

                overlay.appendChild(deleteBtn);
                overlay.appendChild(viewLink);
                card.appendChild(imageDiv);
                card.appendChild(overlay);
                galleryGrid.appendChild(card);
            });
        }

        function deleteImage(filename, cardElement) {
            fetch(photoApiPath(filename), {
                method: 'DELETE',
                credentials: 'same-origin',
                headers: getCsrfHeaders()
            })
                .then(response => {
                    if (response.ok) {
                        showToast('照片已删除', 'success');
                        cardElement.remove();
                        if (galleryGrid.children.length === 0) {
                            galleryGrid.innerHTML = '<div class="empty-state">相册是空的，快去上传吧！</div>';
                        }
                    } else {
                        showToast('删除失败', 'error');
                    }
                })
                .catch(error => {
                    console.error('Delete error:', error);
                    showToast('删除出错', 'error');
                });
        }

        if (refreshBtn) {
            refreshBtn.addEventListener('click', loadGallery);
        }

        loadGallery();
    }
});


// ========== 样式 4: 照片比例检测（已整合进 initSlideshow 的 fg.onload） ==========
// 保留 updateSlideClass 供外部主题页调用
function updateSlideClass(img) {
    if (!img || !img.naturalWidth) return;
    
    const ratio = img.naturalWidth / img.naturalHeight;
    img.classList.remove('is-landscape', 'is-portrait', 'is-square');
    
    if (ratio > 1.2) {
        img.classList.add('is-landscape');
    } else if (ratio < 0.8) {
        img.classList.add('is-portrait');
    } else {
        img.classList.add('is-square');
    }
}
