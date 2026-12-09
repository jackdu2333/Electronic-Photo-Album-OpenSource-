(function () {
    if (window.__UNIFIED_STYLE_MENU_INIT__) return;
    window.__UNIFIED_STYLE_MENU_INIT__ = true;

    // 序号、分组与文案统一来自后端单一数据源（shared/themes.json，经 /api/theme 下发）。
    // 本文件只负责渲染，不再维护独立的主题清单。
    let MENU_THEMES = [];
    let MENU_GROUPS = [];
    let FAVORITE_THEMES = [];
    const FAVORITES_STORAGE_KEY = 'photoFrameFavoriteThemes';
    const lastCaptionIndex = new Map();
    let captionRequest = 0;
    let captionNode = null;

    function getLocalFavorites() {
        try {
            const raw = localStorage.getItem(FAVORITES_STORAGE_KEY);
            if (raw) {
                const parsed = JSON.parse(raw);
                if (Array.isArray(parsed)) return parsed.filter(function (x) { return typeof x === 'string'; });
            }
        } catch (_) {}
        return [];
    }

    function saveLocalFavorites(list) {
        try {
            localStorage.setItem(FAVORITES_STORAGE_KEY, JSON.stringify(list));
        } catch (_) {}
    }

    function getCsrfToken() {
        const meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? (meta.getAttribute('content') || '') : '';
    }

    function syncFavoritesToServer(list, previousList) {
        const headers = { 'Content-Type': 'application/json' };
        const csrfToken = getCsrfToken();
        if (csrfToken) {
            headers['X-CSRFToken'] = csrfToken;
        }
        fetch('/api/theme/favorites', {
            method: 'POST',
            headers: headers,
            credentials: 'same-origin',
            body: JSON.stringify({ favorites: list })
        }).then(function (response) {
            if (!response.ok) {
                console.warn('Sync favorites to server failed with status:', response.status);
                if (Array.isArray(previousList)) {
                    FAVORITE_THEMES = previousList;
                    saveLocalFavorites(FAVORITE_THEMES);
                    if (window.__refreshFavoritesUI) window.__refreshFavoritesUI();
                }
                return null;
            }
            return response.json();
        }).then(function (data) {
            if (data && Array.isArray(data.favorites)) {
                FAVORITE_THEMES = data.favorites;
                saveLocalFavorites(FAVORITE_THEMES);
                if (window.__refreshFavoritesUI) window.__refreshFavoritesUI();
            }
        }).catch(function (err) {
            console.warn('Sync favorites to server failed:', err);
            if (Array.isArray(previousList)) {
                FAVORITE_THEMES = previousList;
                saveLocalFavorites(FAVORITE_THEMES);
                if (window.__refreshFavoritesUI) window.__refreshFavoritesUI();
            }
        });
    }




    function positionCaption() {
        if (!captionNode || captionNode.hidden) return;
        const image = document.querySelector('.slide-group.active .slide, #main-photo, #main-img, #photo-display');
        if (!image) { captionNode.style.visibility = 'hidden'; return; }
        const rect = image.getBoundingClientRect();
        if (rect.width < 180 || rect.height < 150) { captionNode.style.visibility = 'hidden'; return; }
        const width = Math.min(rect.width - 24, 560);
        captionNode.style.width = width + 'px';
        captionNode.style.left = (rect.left + (rect.width - width) / 2) + 'px';
        captionNode.style.top = Math.max(rect.top + 16, rect.bottom - 76) + 'px';
        captionNode.style.visibility = 'visible';
    }

    function ensureCaptionNode() {
        const reactNode = document.querySelector('#ai-photo-caption[data-managed="react"]');
        if (reactNode) return reactNode;
        if (captionNode) return captionNode;
        const style = document.createElement('style');
        style.textContent = '#ai-photo-caption{position:fixed;z-index:60;pointer-events:none;text-align:center;color:#fff;font:500 17px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;text-shadow:0 1px 5px #000,0 2px 12px #000;overflow-wrap:anywhere;max-height:3em;overflow:hidden}#ai-photo-caption[hidden]{display:none}@media(max-width:640px){#ai-photo-caption{font-size:14px}}';
        document.head.appendChild(style);
        captionNode = document.createElement('div');
        captionNode.id = 'ai-photo-caption';
        captionNode.hidden = true;
        document.body.appendChild(captionNode);
        window.addEventListener('resize', positionCaption);
        return captionNode;
    }

    function showCaption(photo) {
        if (document.querySelector('[data-managed="react"]') || document.getElementById('frame-root')) {
            if (captionNode && !captionNode.hasAttribute('data-managed')) {
                captionNode.hidden = true;
                captionNode.style.visibility = 'hidden';
            }
            return;
        }
        const node = ensureCaptionNode();
        const requestId = ++captionRequest;
        node.hidden = true;
        node.style.visibility = 'hidden';
        const apply = function (captions) {
            if (requestId !== captionRequest || !Array.isArray(captions) || !captions.length) return;
            const key = photo.id || photo.url;
            const previous = lastCaptionIndex.get(key);
            const options = captions.map(function (_, index) { return index; }).filter(function (index) { return index !== previous; });
            const index = options.length ? options[Math.floor(Math.random() * options.length)] : 0;
            lastCaptionIndex.set(key, index);
            node.textContent = captions[index];
            node.hidden = false;
            window.requestAnimationFrame(positionCaption);
            window.setTimeout(positionCaption, 250);
            window.setTimeout(positionCaption, 1000);
        };
        if (Array.isArray(photo.ai_captions)) { apply(photo.ai_captions); return; }
        if (!photo.id) return;
        fetch('/api/photos/' + encodeURIComponent(photo.id) + '/captions', { credentials: 'same-origin' })
            .then(function (response) { return response.ok ? response.json() : null; })
            .then(function (data) { if (data) apply(data.captions); })
            .catch(function () { /* 短句不可用不影响照片。 */ });
    }

    function formatDisplayOrder(value) {
        return 'No.' + String(value).padStart(2, '0');
    }

    function detectCurrentStyle() {
        const url = new URL(window.location.href);
        const theme = url.searchParams.get('theme');
        if (theme === 'style5') {
            return 'style4';
        }
        if (/^style\d+$/.test(theme || '')) {
            return theme;
        }

        const homeStyle = document.documentElement.getAttribute('data-home-style') || '';
        const match = homeStyle.match(/^style-(\d+)$/);
        if (match) {
            if (match[1] === '5') {
                return 'style4';
            }
            return 'style' + match[1];
        }
        return 'style2';
    }

    function getStyleItem(themeId) {
        return MENU_THEMES.find(function (item) {
            return item.id === themeId;
        }) || null;
    }

    function loadCatalog() {
        // 带一次重试；两次都失败则放弃渲染菜单，不影响页面本身
        return fetch('/api/theme', { credentials: 'same-origin' })
            .then(function (response) {
                if (!response.ok) throw new Error('status ' + response.status);
                return response.json();
            })
            .then(function (data) {
                MENU_THEMES = (data.available_themes || [])
                    .filter(function (item) { return item.group && item.group !== 'system'; })
                    .sort(function (a, b) { return (a.display_order || 0) - (b.display_order || 0); });
                MENU_GROUPS = data.groups || [];
                if (Array.isArray(data.favorites)) {
                    FAVORITE_THEMES = data.favorites;
                    saveLocalFavorites(FAVORITE_THEMES);
                } else {
                    FAVORITE_THEMES = getLocalFavorites();
                }
                if (!MENU_THEMES.length) throw new Error('empty catalog');
                return data;
            });
    }

    function canOpenAndroidServerSetup() {
        try {
            return !!window.AndroidApp && typeof window.AndroidApp.openServerSetup !== 'undefined';
        } catch (_) {
            return false;
        }
    }

    function openAndroidServerSetup() {
        if (!canOpenAndroidServerSetup()) {
            return false;
        }
        try {
            window.AndroidApp.openServerSetup();
            return true;
        } catch (_) {
            return false;
        }
    }

    function syncAndroidServerEntry() {
        const adminEntry = document.getElementById('mobile-admin-entry');
        if (!adminEntry) return;

        const existingEntry = adminEntry.querySelector('[data-android-server-entry="true"]');
        if (!canOpenAndroidServerSetup()) {
            if (existingEntry) existingEntry.remove();
            return;
        }
        if (existingEntry) return;

        const entry = document.createElement('a');
        entry.href = '#';
        entry.className = 'admin-btn';
        entry.dataset.androidServerEntry = 'true';
        entry.textContent = '⚙︎ 更换地址';
        entry.addEventListener('click', function (event) {
            event.preventDefault();
            if (!openAndroidServerSetup()) return;
            adminEntry.classList.remove('visible');
            const toggle = document.getElementById('admin-toggle-btn');
            if (toggle) {
                toggle.classList.remove('open');
            }
        });
        adminEntry.appendChild(entry);
    }

    function injectStyles() {
        if (document.getElementById('unified-style-menu-css')) return;

        const style = document.createElement('style');
        style.id = 'unified-style-menu-css';
        style.textContent = `
            #unified-style-menu {
                position: fixed;
                top: 14px;
                right: 14px;
                z-index: var(--z-switcher-menu, 500);
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Microsoft YaHei", sans-serif;
                opacity: 0;
                transform: translate3d(14px, -8px, 0) scale(0.98);
                transform-origin: top right;
                transition: opacity 0.22s ease, transform 0.22s ease;
                pointer-events: none;
            }

            #unified-style-menu.usm-visible,
            #unified-style-menu.usm-open {
                opacity: 1;
                transform: translate3d(0, 0, 0) scale(1);
            }

            .usm-hotspot {
                position: absolute;
                top: -14px;
                right: -14px;
                width: 210px;
                height: 124px;
                pointer-events: auto;
                background: transparent;
            }

            .usm-toggle {
                position: relative;
                display: inline-flex;
                align-items: center;
                gap: 10px;
                max-width: min(72vw, 320px);
                border: 1px solid rgba(255, 255, 255, 0.18);
                background: linear-gradient(135deg, rgba(14, 18, 28, 0.88), rgba(28, 34, 48, 0.94));
                color: #fff;
                border-radius: 999px;
                padding: 9px 14px;
                font-size: 13px;
                font-weight: 600;
                cursor: pointer;
                backdrop-filter: blur(14px);
                box-shadow: 0 10px 24px rgba(0, 0, 0, 0.22);
                pointer-events: auto;
            }

            /* P0-5：视觉尺寸不变，命中区扩大至 >=44px */
            .usm-toggle::after {
                content: "";
                position: absolute;
                inset: -5px;
                border-radius: 999px;
            }

            .usm-toggle-badge {
                flex: 0 0 auto;
                padding: 4px 9px;
                border-radius: 999px;
                border: 1px solid rgba(255, 214, 146, 0.24);
                background: rgba(255, 214, 146, 0.10);
                color: #ffdca0;
                font-size: 11px;
                letter-spacing: 0.10em;
            }

            .usm-toggle-text {
                min-width: 0;
                overflow: hidden;
                text-overflow: ellipsis;
                white-space: nowrap;
            }

            .usm-panel {
                margin-top: 10px;
                width: min(460px, calc(100vw - 28px));
                max-height: min(84vh, 820px);
                overflow-y: auto;
                border-radius: 20px;
                border: 1px solid rgba(255, 255, 255, 0.14);
                background:
                    radial-gradient(circle at top right, rgba(84, 132, 255, 0.16), transparent 28%),
                    linear-gradient(180deg, rgba(7, 10, 18, 0.96), rgba(10, 16, 28, 0.94));
                box-shadow: 0 24px 70px rgba(0, 0, 0, 0.42);
                padding: 14px;
                backdrop-filter: blur(16px);
                pointer-events: auto;
            }

            .usm-panel::-webkit-scrollbar { width: 6px; }
            .usm-panel::-webkit-scrollbar-track { background: transparent; }
            .usm-panel::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.3); border-radius: 3px; }

            .usm-panel[hidden] {
                display: none;
            }

            .usm-panel-top {
                display: grid;
                gap: 12px;
                margin-bottom: 14px;
            }

            .usm-hero {
                padding: 14px;
                border-radius: 16px;
                border: 1px solid rgba(255, 255, 255, 0.10);
                background:
                    radial-gradient(circle at top right, rgba(255, 214, 146, 0.12), transparent 32%),
                    linear-gradient(135deg, rgba(255, 255, 255, 0.06), rgba(255, 255, 255, 0.02));
            }

            .usm-hero-kicker {
                font-size: 11px;
                letter-spacing: 0.14em;
                text-transform: uppercase;
                color: rgba(220, 229, 243, 0.68);
            }

            .usm-hero-title {
                margin-top: 6px;
                font-size: 16px;
                font-weight: 700;
                line-height: 1.4;
                color: #f9fbff;
            }

            .usm-hero-meta {
                margin-top: 8px;
                font-size: 12px;
                line-height: 1.55;
                color: rgba(210, 220, 235, 0.74);
            }

            .usm-home-link {
                text-decoration: none;
                color: #e5edff;
                font-size: 12px;
                font-weight: 600;
                padding: 8px 12px;
                border-radius: 999px;
                border: 1px solid rgba(255, 255, 255, 0.12);
                background: rgba(255, 255, 255, 0.04);
            }

            .usm-top-actions {
                display: flex;
                flex-wrap: wrap;
                gap: 10px;
            }

            .usm-logout-link {
                text-decoration: none;
                color: #ffd6d6;
                font-size: 12px;
                font-weight: 600;
                padding: 8px 12px;
                border-radius: 999px;
                border: 1px solid rgba(255, 128, 128, 0.22);
                background: rgba(255, 96, 96, 0.08);
            }

            .usm-device-link {
                appearance: none;
                text-decoration: none;
                color: #d8ecff;
                font-size: 12px;
                font-weight: 600;
                padding: 8px 12px;
                border-radius: 999px;
                border: 1px solid rgba(137, 189, 255, 0.24);
                background: rgba(71, 122, 255, 0.10);
                cursor: pointer;
            }

            .usm-group {
                margin-top: 14px;
            }

            .usm-group-head {
                margin: 0 2px 10px;
            }

            .usm-group-head h3 {
                font-size: 13px;
                font-weight: 700;
                color: #f1f5ff;
            }

            .usm-group-head p {
                margin-top: 4px;
                font-size: 11px;
                line-height: 1.45;
                color: rgba(202, 213, 231, 0.62);
            }

            .usm-grid {
                display: grid;
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 10px;
            }

            .usm-item {
                position: relative;
                display: grid;
                gap: 6px;
                min-height: 108px;
                width: 100%;
                padding: 12px 12px 14px;
                text-align: left;
                border-radius: 16px;
                border: 1px solid rgba(255, 255, 255, 0.08);
                background: linear-gradient(180deg, rgba(255, 255, 255, 0.045), rgba(255, 255, 255, 0.02));
                color: #f7faff;
                cursor: pointer;
                transition: transform 0.16s ease, border-color 0.2s ease, background 0.2s ease, box-shadow 0.2s ease;
            }

            .usm-item:hover {
                transform: translateY(-1px);
                border-color: rgba(255, 255, 255, 0.14);
                background: linear-gradient(180deg, rgba(255, 255, 255, 0.09), rgba(255, 255, 255, 0.04));
                box-shadow: 0 12px 28px rgba(0, 0, 0, 0.2);
            }

            .usm-item.active {
                border-color: rgba(255, 214, 146, 0.38);
                background:
                    radial-gradient(circle at top right, rgba(255, 214, 146, 0.14), transparent 30%),
                    linear-gradient(180deg, rgba(255, 255, 255, 0.09), rgba(255, 255, 255, 0.03));
                box-shadow: inset 0 0 0 1px rgba(255, 214, 146, 0.10), 0 14px 30px rgba(0, 0, 0, 0.24);
            }

            .usm-favorites-group {
                margin-top: 4px;
                margin-bottom: 16px;
                padding: 12px;
                border-radius: 18px;
                background: linear-gradient(135deg, rgba(255, 214, 146, 0.08), rgba(255, 255, 255, 0.02));
                border: 1px solid rgba(255, 214, 146, 0.22);
                box-shadow: 0 8px 24px rgba(0, 0, 0, 0.25);
            }

            .usm-favorites-group .usm-group-head {
                margin: 0 2px 10px;
            }

            .usm-fav-head-row {
                display: flex;
                align-items: center;
                gap: 8px;
            }

            .usm-fav-badge {
                padding: 2px 7px;
                border-radius: 999px;
                background: rgba(255, 214, 146, 0.2);
                color: #ffdca0;
                font-size: 11px;
                font-weight: 700;
            }

            .usm-item-index {
                font-size: 11px;
                letter-spacing: 0.12em;
                text-transform: uppercase;
                color: #ffdca0;
                padding-right: 76px;
            }

            .usm-item strong {
                font-size: 15px;
                line-height: 1.35;
                font-weight: 700;
            }

            .usm-item small {
                font-size: 12px;
                line-height: 1.5;
                color: rgba(215, 225, 240, 0.72);
            }

            .usm-item-code {
                position: absolute;
                right: 12px;
                bottom: 12px;
                padding: 3px 8px;
                border-radius: 999px;
                background: rgba(255, 255, 255, 0.06);
                color: rgba(215, 225, 240, 0.66);
                font-size: 11px;
                letter-spacing: 0.04em;
            }

            .usm-item-actions {
                position: absolute;
                top: 10px;
                right: 10px;
                display: flex;
                align-items: center;
                gap: 6px;
                z-index: 2;
            }

            .usm-item-state {
                padding: 3px 7px;
                border-radius: 999px;
                border: 1px solid rgba(255, 214, 146, 0.2);
                background: rgba(255, 214, 146, 0.08);
                color: #ffe3ae;
                font-size: 10px;
                letter-spacing: 0.08em;
                line-height: 1.2;
                white-space: nowrap;
            }

            .usm-fav-btn {
                appearance: none;
                border: 1px solid rgba(255, 255, 255, 0.12);
                background: rgba(255, 255, 255, 0.05);
                color: rgba(255, 255, 255, 0.38);
                width: 28px;
                height: 28px;
                border-radius: 999px;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                cursor: pointer;
                padding: 0;
                transition: all 0.2s ease;
                position: relative;
            }

            .usm-fav-btn::before {
                content: "";
                position: absolute;
                inset: -6px;
                border-radius: 999px;
            }

            .usm-fav-btn:hover {
                background: rgba(255, 255, 255, 0.14);
                color: #ffffff;
                border-color: rgba(255, 255, 255, 0.25);
                transform: scale(1.08);
            }

            .usm-fav-btn svg {
                width: 14px;
                height: 14px;
                fill: none;
                stroke: currentColor;
                stroke-width: 2;
                stroke-linecap: round;
                stroke-linejoin: round;
                pointer-events: none;
                transition: transform 0.18s ease, fill 0.18s ease;
            }

            .usm-fav-btn.is-favorite {
                background: rgba(255, 214, 146, 0.16);
                border-color: rgba(255, 214, 146, 0.42);
                color: #ffdca0;
                box-shadow: 0 0 10px rgba(255, 214, 146, 0.22);
            }

            .usm-fav-btn.is-favorite svg {
                fill: #ffdca0;
                stroke: #ffdca0;
                transform: scale(1.05);
            }

            .usm-fav-btn.is-favorite:hover {
                background: rgba(255, 214, 146, 0.26);
                border-color: rgba(255, 214, 146, 0.65);
                box-shadow: 0 0 14px rgba(255, 214, 146, 0.45);
            }

            #unified-photo-nav {
                position: fixed;
                right: 16px;
                bottom: 16px;
                z-index: var(--z-controls, 100);
                display: flex;
                gap: 10px;
            }

            #unified-photo-nav button {
                width: 46px;
                height: 46px;
                border-radius: 999px;
                border: 1px solid rgba(255, 255, 255, 0.24);
                background: rgba(10, 12, 20, 0.55);
                color: #fff;
                font-size: 22px;
                cursor: pointer;
                backdrop-filter: blur(10px);
            }

            #unified-photo-nav button:hover:not(:disabled) {
                background: rgba(255, 255, 255, 0.24);
            }

            #unified-photo-nav button:disabled {
                opacity: 0.45;
                cursor: not-allowed;
            }

            @media (max-width: 900px) {
                #unified-style-menu.usm-has-mobile-admin {
                    left: 14px;
                    right: auto;
                    transform-origin: top left;
                }

                #unified-style-menu.usm-has-mobile-admin .usm-hotspot {
                    left: -14px;
                    right: auto;
                }
            }

            @media (max-width: 600px) {
                #unified-style-menu {
                    opacity: 1;
                    transform: none;
                    pointer-events: auto;
                }

                .usm-hotspot {
                    display: none;
                }

                .usm-panel {
                    padding: 12px;
                    border-radius: 18px;
                }

                .usm-grid {
                    grid-template-columns: minmax(0, 1fr);
                }

                .usm-item {
                    min-height: 96px;
                }
            }
        `;
        document.head.appendChild(style);
    }

    function parsePhotoUrlFromSrc(rawSrc) {
        if (!rawSrc) return null;
        const marker = '/static/photos/';
        const idx = rawSrc.indexOf(marker);
        if (idx >= 0) {
            let path = rawSrc.slice(idx + marker.length);
            path = path.split('?')[0].split('#')[0];
            if (!path) return null;
            try {
                return decodeURIComponent(path);
            } catch (_) {
                return path;
            }
        }
        // v3 显示地址：/api/photos/<id>/image（或 /thumb），直接返回照片 id
        const apiMarker = '/api/photos/';
        const apiIdx = rawSrc.indexOf(apiMarker);
        if (apiIdx >= 0) {
            let apiPath = rawSrc.slice(apiIdx + apiMarker.length).split('?')[0].split('#')[0];
            apiPath = apiPath.replace(/\/(image|thumb)$/, '');
            if (!apiPath) return null;
            try {
                return decodeURIComponent(apiPath);
            } catch (_) {
                return apiPath;
            }
        }
        return null;
    }

    function normalizePhotoEntry(input) {
        if (!input) return null;
        if (typeof input === 'string') {
            return { url: input };
        }

        const url = typeof input.url === 'string' ? input.url.trim() : '';
        if (!url && !input.display_url) return null;

        return {
            id: input.id || '',
            url: url,
            display_url: input.display_url || '',  // v3.0: 保留 display_url
            ai_captions: input.ai_captions,
            date: input.date || '',
            tags: input.tags || '',
            note_title: input.note_title || '',
            note_body: input.note_body || '',
            is_salvaged: input.is_salvaged === true
        };
    }

    function formatCaptureMeta(date) {
        return date ? '拍摄于 ' + date : '拍摄日期未记录';
    }

    function photoStaticUrl(filename) {
        return '/static/photos/' + String(filename || '')
            .split('/')
            .map(function (part) {
                return encodeURIComponent(part);
            })
            .join('/');
    }

    // v3.0: 统一 display_url 入口
    function getPhotoDisplayUrl(photo) {
        if (photo && photo.display_url) return photo.display_url;
        return photoStaticUrl(photo ? photo.url : '');
    }

    function applyPhotoMetaToDom(input) {
        const photo = normalizePhotoEntry(input);
        if (!photo) return null;

        window.__currentPhotoMeta = photo;
        showCaption(photo);
        document.body.classList.toggle('has-salvaged-photo', photo.is_salvaged === true);

        document.querySelectorAll('[data-photo-date-target]').forEach(function (node) {
            node.textContent = formatCaptureMeta(photo.date);
            node.title = photo.date || '';
        });

        document.querySelectorAll('[data-salvage-target]').forEach(function (node) {
            node.hidden = photo.is_salvaged !== true;
        });

        document.dispatchEvent(new CustomEvent('unified:photo-meta-applied', {
            detail: { photo: photo }
        }));

        return photo;
    }

    window.__applyUnifiedPhotoMeta = applyPhotoMetaToDom;

    function getCurrentPhotoEntryFromDom() {
        const mainPhoto = document.getElementById('main-photo') || document.getElementById('main-img');
        const knownMeta = normalizePhotoEntry(window.__currentPhotoMeta);

        if (mainPhoto && mainPhoto.src) {
            const parsed = parsePhotoUrlFromSrc(mainPhoto.src);
            if (parsed) {
                if (knownMeta) {
                    const parsedStr = String(parsed);
                    const matchId = Boolean(knownMeta.id && (knownMeta.id === parsedStr || (knownMeta.display_url && knownMeta.display_url.indexOf(parsedStr) >= 0)));
                    const matchUrl = Boolean(knownMeta.url && (knownMeta.url === parsedStr || (knownMeta.display_url && knownMeta.display_url.indexOf(parsedStr) >= 0)));
                    if (matchId || matchUrl) {
                        return knownMeta;
                    }
                    window.__currentPhotoMeta = null;
                }
                // v3 显示地址解析出的是照片 id（无斜杠），captions 接口按 id 查询
                return parsed.indexOf('/') >= 0 ? { url: parsed } : { id: parsed };
            }
        }

        if (knownMeta) {
            return knownMeta;
        }

        const framePhoto = document.querySelector('.photo-frame img');
        if (framePhoto && framePhoto.src) {
            const parsed = parsePhotoUrlFromSrc(framePhoto.src);
            if (parsed) return { url: parsed };
        }

        const display = document.getElementById('photo-display');
        if (display) {
            const bg = display.style.backgroundImage || '';
            const match = bg.match(/\/static\/photos\/([^"')?]+)/);
            if (match && match[1]) {
                try {
                    return { url: decodeURIComponent(match[1]) };
                } catch (_) {
                    return { url: match[1] };
                }
            }
        }

        return null;
    }

    function applyPhotoUrlToDom(input) {
        const photo = normalizePhotoEntry(input);
        if (!photo || !photo.url) return;
        const targetUrl = getPhotoDisplayUrl(photo);

        const display = document.getElementById('photo-display');
        if (display) {
            display.style.backgroundImage = "url('" + targetUrl + "')";
            display.classList.add('loaded');
        }

        const mainPhoto = document.getElementById('main-photo');
        if (mainPhoto) {
            mainPhoto.src = targetUrl;
            mainPhoto.alt = photo.url;
        }

        const mainPhotoBg = document.getElementById('main-photo-bg');
        if (mainPhotoBg) {
            mainPhotoBg.src = targetUrl;
        }

        const framePhoto = document.querySelector('.photo-frame img');
        if (framePhoto && framePhoto !== mainPhoto) {
            framePhoto.src = targetUrl;
            framePhoto.alt = photo.url;
        }

        applyPhotoMetaToDom(photo);
    }

    // React 引擎换图只更新内部状态绑定的 <img src>，不经过 applyPhotoUrlToDom。
    // 监听主图 src 变化，让 AI 字幕（showCaption）在 React 主题上同样生效。
    let lastCaptionSrc = null;
    let captionSrcTimer = null;

    function onMainImageSrcMaybeChanged(target) {
        if (!target || (target.id !== 'main-photo' && target.id !== 'main-img')) return;
        const src = target.getAttribute('src');
        if (!src || src === lastCaptionSrc) return;
        lastCaptionSrc = src;
        if (captionSrcTimer) clearTimeout(captionSrcTimer);
        // 等 React 把最终地址写稳（加载器可能连续改写 src）
        captionSrcTimer = setTimeout(function () {
            const entry = getCurrentPhotoEntryFromDom();
            if (entry && (entry.id || entry.url)) showCaption(entry);
        }, 350);
    }

    function installCaptionObserver() {
        if (window.__captionSrcObserver__) return;
        const observer = new MutationObserver(function (mutations) {
            for (let i = 0; i < mutations.length; i++) {
                onMainImageSrcMaybeChanged(mutations[i].target);
            }
        });
        observer.observe(document.body, { subtree: true, attributes: true, attributeFilter: ['src'] });
        window.__captionSrcObserver__ = observer;
    }

    function initPhotoNavForTheme(themeId) {
        if (!/^style(7|8|9|10|11|12)$/.test(themeId || '')) return;
        if (document.getElementById('unified-photo-nav')) return;

        const wrap = document.createElement('div');
        wrap.id = 'unified-photo-nav';
        wrap.innerHTML = `
            <button type="button" id="unified-prev-btn" aria-label="上一张">&#10094;</button>
            <button type="button" id="unified-next-btn" aria-label="下一张">&#10095;</button>
        `;
        document.body.appendChild(wrap);

        const prevBtn = wrap.querySelector('#unified-prev-btn');
        const nextBtn = wrap.querySelector('#unified-next-btn');
        const history = [];
        let index = -1;

        function syncButtons() {
            prevBtn.disabled = index <= 0;
        }

        function pushHistory(input) {
            const photo = normalizePhotoEntry(input);
            if (!photo || !photo.url) return;
            if (history[index] && history[index].url === photo.url) {
                history[index] = Object.assign({}, history[index], photo);
                return;
            }

            if (index < history.length - 1) {
                history.splice(index + 1);
            }
            history.push(photo);
            index = history.length - 1;
            syncButtons();
        }

        async function fetchAndApplyNext() {
            try {
                const response = await fetch('/api/get_photo', { credentials: 'same-origin' });
                if (!response.ok) return;
                const photo = await response.json();
                if (!photo || !photo.url) return;
                applyPhotoUrlToDom(photo);
                pushHistory(photo);
            } catch (_) {}
        }

        prevBtn.addEventListener('click', function () {
            if (index <= 0) return;
            index -= 1;
            applyPhotoUrlToDom(history[index]);
            syncButtons();
        });

        nextBtn.addEventListener('click', function () {
            fetchAndApplyNext();
        });

        syncButtons();

        setInterval(function () {
            const currentPhoto = getCurrentPhotoEntryFromDom();
            if (currentPhoto) {
                pushHistory(currentPhoto);
            }
        }, 1200);

        setTimeout(function () {
            const currentPhoto = getCurrentPhotoEntryFromDom();
            if (currentPhoto) {
                pushHistory(currentPhoto);
            }
        }, 800);
    }

    function renderMenu() {
        syncAndroidServerEntry();

        const legacyQuick = document.getElementById('quick-theme-nav');
        if (legacyQuick) legacyQuick.remove();

        const legacyHotspot = document.getElementById('home-style-hotspot');
        if (legacyHotspot) legacyHotspot.style.display = 'none';
        const legacySwitcher = document.getElementById('home-style-switcher');
        if (legacySwitcher) legacySwitcher.style.display = 'none';

        injectStyles();

        const activeTheme = detectCurrentStyle();
        const currentItem = getStyleItem(activeTheme) || getStyleItem('style2') || MENU_THEMES[0];

        const wrap = document.createElement('div');
        wrap.id = 'unified-style-menu';
        if (document.getElementById('admin-toggle-btn')) {
            wrap.classList.add('usm-has-mobile-admin');
        }
        wrap.innerHTML = `
            <div class="usm-hotspot" aria-hidden="true"></div>
            <button type="button" class="usm-toggle" aria-expanded="false">
                <span class="usm-toggle-badge">${formatDisplayOrder(currentItem.display_order)}</span>
                <span class="usm-toggle-text">${currentItem.name}</span>
            </button>
            <div class="usm-panel" hidden>
                <div class="usm-panel-top">
                    <div class="usm-hero">
                        <div class="usm-hero-kicker">Style Menu</div>
                        <div class="usm-hero-title">共 ${MENU_THEMES.length} 套样式，按展示顺序排列</div>
                        <div class="usm-hero-meta">序号为展示排序；为兼容现有链接和已保存偏好，内部主题编号保留原 style id。</div>
                    </div>
                    <div class="usm-top-actions">
                        <a class="usm-home-link" href="/">返回首页</a>
                        ${canOpenAndroidServerSetup() ? '<button type="button" class="usm-device-link">更换地址</button>' : ''}
                        <a class="usm-logout-link" href="/logout">退出登录</a>
                    </div>
                </div>
            </div>
        `;

        document.body.appendChild(wrap);

        const panel = wrap.querySelector('.usm-panel');
        const toggle = wrap.querySelector('.usm-toggle');
        const hotspot = wrap.querySelector('.usm-hotspot');
        const deviceLink = wrap.querySelector('.usm-device-link');
        const prefersTouchReveal = window.matchMedia && window.matchMedia('(hover: none)').matches;
        let hideTimer = null;

        if (deviceLink) {
            deviceLink.addEventListener('click', function (event) {
                event.preventDefault();
                if (!openAndroidServerSetup()) return;
                panel.hidden = true;
                toggle.setAttribute('aria-expanded', 'false');
                wrap.classList.remove('usm-open');
            });
        }

        function clearHideTimer() {
            if (hideTimer) {
                clearTimeout(hideTimer);
                hideTimer = null;
            }
        }

        function showMenu() {
            clearHideTimer();
            wrap.classList.add('usm-visible');
        }

        function scheduleHide(delay) {
            if (prefersTouchReveal || !panel.hidden) return;
            clearHideTimer();
            hideTimer = setTimeout(function () {
                wrap.classList.remove('usm-visible');
            }, delay || 420);
        }

        const favoritesContainer = document.createElement('div');
        favoritesContainer.className = 'usm-favorites-container';
        panel.appendChild(favoritesContainer);

        function createThemeCard(item, activeTheme) {
            const isFav = FAVORITE_THEMES.indexOf(item.id) >= 0;
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'usm-item' + (item.id === activeTheme ? ' active' : '');
            button.dataset.theme = item.id;
            button.innerHTML = `
                <div class="usm-item-actions">
                    ${item.id === activeTheme ? '<span class="usm-item-state">当前</span>' : ''}
                    <button type="button" class="usm-fav-btn${isFav ? ' is-favorite' : ''}"
                        data-theme-fav="${item.id}"
                        aria-label="${isFav ? '取消收藏' : '收藏此样式'}"
                        title="${isFav ? '取消收藏' : '收藏此样式'}">
                        <svg viewBox="0 0 24 24" aria-hidden="true">
                            <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon>
                        </svg>
                    </button>
                </div>
                <span class="usm-item-index">${formatDisplayOrder(item.display_order)}</span>
                <strong>${item.name}</strong>
                <small>${item.desc || ''}</small>
                <span class="usm-item-code">${item.id}</span>
            `;

            const favBtn = button.querySelector('.usm-fav-btn');
            if (favBtn) {
                favBtn.addEventListener('click', function (e) {
                    e.stopPropagation();
                    e.preventDefault();
                    toggleFavorite(item.id);
                });
            }

            button.addEventListener('click', function () {
                const target = '/?theme=' + encodeURIComponent(item.id);
                if (window.location.pathname + window.location.search === target) {
                    panel.hidden = true;
                    toggle.setAttribute('aria-expanded', 'false');
                    wrap.classList.remove('usm-open');
                    scheduleHide(220);
                    return;
                }
                window.location.href = target;
            });

            return button;
        }

        function renderFavoritesSection() {
            favoritesContainer.innerHTML = '';
            const favItems = FAVORITE_THEMES
                .map(function (id) { return getStyleItem(id); })
                .filter(Boolean)
                .sort(function (a, b) { return (a.display_order || 0) - (b.display_order || 0); });

            if (!favItems.length) {
                favoritesContainer.style.display = 'none';
                return;
            }
            favoritesContainer.style.display = '';

            const section = document.createElement('section');
            section.className = 'usm-group usm-favorites-group';
            section.innerHTML = `
                <div class="usm-group-head">
                    <div class="usm-fav-head-row">
                        <h3>⭐ 我的收藏</h3>
                        <span class="usm-fav-badge">${favItems.length}</span>
                    </div>
                    <p>已收藏的常用样式，置顶快捷切换</p>
                </div>
                <div class="usm-grid"></div>
            `;
            const grid = section.querySelector('.usm-grid');
            favItems.forEach(function (item) {
                grid.appendChild(createThemeCard(item, activeTheme));
            });
            favoritesContainer.appendChild(section);
        }

        function updateAllFavButtons() {
            panel.querySelectorAll('.usm-fav-btn[data-theme-fav]').forEach(function (btn) {
                const themeId = btn.getAttribute('data-theme-fav');
                const isFav = FAVORITE_THEMES.indexOf(themeId) >= 0;
                btn.classList.toggle('is-favorite', isFav);
                btn.setAttribute('aria-label', isFav ? '取消收藏' : '收藏此样式');
                btn.title = isFav ? '取消收藏' : '收藏此样式';
            });
        }

        window.__refreshFavoritesUI = function () {
            updateAllFavButtons();
            renderFavoritesSection();
        };

        function toggleFavorite(themeId) {
            const previousList = FAVORITE_THEMES.slice();
            const idx = FAVORITE_THEMES.indexOf(themeId);
            if (idx >= 0) {
                FAVORITE_THEMES.splice(idx, 1);
            } else {
                FAVORITE_THEMES.push(themeId);
            }
            saveLocalFavorites(FAVORITE_THEMES);
            window.__refreshFavoritesUI();
            syncFavoritesToServer(FAVORITE_THEMES, previousList);
        }


        renderFavoritesSection();

        MENU_GROUPS.forEach(function (group) {
            const section = document.createElement('section');
            section.className = 'usm-group';
            section.innerHTML = `
                <div class="usm-group-head">
                    <h3>${group.title}</h3>
                    <p>${group.desc}</p>
                </div>
                <div class="usm-grid"></div>
            `;

            const grid = section.querySelector('.usm-grid');
            MENU_THEMES.filter(function (item) {
                return item.group === group.id;
            }).forEach(function (item) {
                grid.appendChild(createThemeCard(item, activeTheme));
            });

            panel.appendChild(section);
        });


        toggle.addEventListener('click', function (event) {
            event.stopPropagation();
            showMenu();
            panel.hidden = !panel.hidden;
            toggle.setAttribute('aria-expanded', String(!panel.hidden));
            wrap.classList.toggle('usm-open', !panel.hidden);
            if (panel.hidden) {
                scheduleHide(520);
            }
        });

        document.addEventListener('click', function (event) {
            if (!wrap.contains(event.target)) {
                panel.hidden = true;
                toggle.setAttribute('aria-expanded', 'false');
                wrap.classList.remove('usm-open');
                scheduleHide(220);
            }
        });

        document.addEventListener('keydown', function (event) {
            if (event.key === 'Escape') {
                panel.hidden = true;
                toggle.setAttribute('aria-expanded', 'false');
                wrap.classList.remove('usm-open');
                scheduleHide(220);
            }
        });

        if (prefersTouchReveal) {
            wrap.classList.add('usm-visible');
        } else {
            scheduleHide(0);
            hotspot.addEventListener('mouseenter', showMenu);
            hotspot.addEventListener('mousemove', showMenu);
            hotspot.addEventListener('mouseleave', function () {
                scheduleHide(500);
            });
            wrap.addEventListener('mouseenter', showMenu);
            wrap.addEventListener('mouseleave', function () {
                scheduleHide(500);
            });
        }

        initPhotoNavForTheme(activeTheme);
        installCaptionObserver();
    }

    function manageEditorModalZIndex() {
        var modal = document.getElementById('editor-modal');
        var menu = document.getElementById('unified-style-menu');
        if (!modal || !menu) return;
        function sync() {
            menu.style.zIndex = modal.hidden ? '' : '99999';
        }
        sync();
        new MutationObserver(sync).observe(modal, { attributes: true, attributeFilter: ['hidden'] });
    }

    function renderMenuWithRetry(attempt) {
        loadCatalog().then(function () {
            renderMenu();
        }).catch(function (error) {
            if (attempt < 1) {
                setTimeout(function () { renderMenuWithRetry(attempt + 1); }, 800);
                return;
            }
            console.error('[unified-style-menu] 主题目录加载失败：', error);
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function () { renderMenuWithRetry(0); }, { once: true });
    } else {
        renderMenuWithRetry(0);
    }
    manageEditorModalZIndex();
})();
