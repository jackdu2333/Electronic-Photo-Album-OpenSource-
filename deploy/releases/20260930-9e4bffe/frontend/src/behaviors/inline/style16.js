function getPhotoDisplayUrl(photo) {
            if (photo && photo.display_url) return photo.display_url;
            return '/static/photos/' + String(photo ? photo.url || '' : '')
                .split('/').map(p => encodeURIComponent(p)).join('/');
        }

        document.addEventListener('DOMContentLoaded', function () {
            const gallery = document.getElementById('gallery');
            const template = document.getElementById('artworkTemplate');
            const loadMoreBtn = document.getElementById('loadMoreBtn');
            const fitToggleBtn = document.getElementById('fitToggleBtn');
            const autoToggleBtn = document.getElementById('autoToggleBtn');
            const photoCount = document.getElementById('photoCount');
            const emptyState = document.getElementById('emptyState');
            const spotlightCursor = document.querySelector('.spotlight-cursor');

            const supportsHover = window.matchMedia('(hover: hover)').matches;
            const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
            const motionEnabled = supportsHover && !prefersReducedMotion;
            if (!motionEnabled) {
                document.body.classList.add('reduce-motion');
            }

            const fallbackNarratives = [
                '光与影在这一刻交织，留下了时间最温柔的纹理。',
                '细节被安静收藏，远看是风景，近看是当下。',
                '这一帧记录了情绪与空间的呼吸，适合慢慢观看。',
                '画面中的留白让故事继续生长，像一段未写完的诗。',
                '镜头把日常抬升为展品，平凡因此有了仪式感。'
            ];

            let photos = [];
            let renderedCount = 0;
            let fitMode = 'contain';
            let autoExpandEnabled = true;
            let autoExpandTimer = null;
            let autoFocusTimer = null;
            let focusedCardIndex = -1;
            let lazyLoadObserver = null;
            if ('IntersectionObserver' in window) {
                lazyLoadObserver = new IntersectionObserver(function(entries) {
                    entries.forEach(function(entry) {
                        if (entry.isIntersecting) {
                            var img = entry.target;
                            if (img.dataset.src) {
                                img.src = img.dataset.src;
                                delete img.dataset.src;
                            }
                            lazyLoadObserver.unobserve(img);
                        }
                    });
                }, { rootMargin: '200px' });
            }

            function getBatchSize() {
                const w = window.innerWidth;
                if (w >= 3200) return 18;
                if (w >= 2400) return 14;
                if (w >= 1500) return 10;
                return 8;
            }

            function parseTags(raw) {
                if (!raw) return [];
                return String(raw)
                    .split(/[,\uFF0C\u3001;|\s]+/)
                    .map(function (tag) { return tag.trim(); })
                    .filter(Boolean);
            }

            function formatDate(rawDate) {
                if (!rawDate) return '拍摄日期未设置';
                const match = String(rawDate).match(/^(\d{4})-(\d{2})-(\d{2})$/);
                if (!match) return String(rawDate);
                return match[1] + '年' + Number(match[2]) + '月' + Number(match[3]) + '日';
            }

            function extractNameFromUrl(url) {
                if (!url) return '';
                try {
                    const decoded = decodeURIComponent(String(url));
                    const name = decoded.split('/').pop() || decoded;
                    return name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim();
                } catch (_) {
                    return String(url).split('/').pop().replace(/\.[^.]+$/, '');
                }
            }

            function buildTitle(photo, index) {
                const noteTitle = String(photo.note_title || '').trim();
                if (noteTitle) return noteTitle;

                const tags = parseTags(photo.tags);
                if (tags.length > 0) {
                    return tags.slice(0, 3).join(' · ');
                }

                return '未分类影像 ' + String(index + 1).padStart(2, '0');
            }

            function buildYear(photo) {
                if (photo.date) {
                    const yearMatch = String(photo.date).match(/^(\d{4})/);
                    if (yearMatch) return yearMatch[1] + '年拍摄';
                    return String(photo.date);
                }
                return '日期待补充';
            }

            function buildDescription(photo, index) {
                const noteBody = String(photo.note_body || '').trim();
                if (noteBody) return noteBody;

                return fallbackNarratives[index % fallbackNarratives.length];
            }

            function setCardSpotlight(card) {
                if (!motionEnabled) return;
                card.addEventListener('mousemove', function (event) {
                    const rect = card.getBoundingClientRect();
                    const mouseX = ((event.clientX - rect.left) / rect.width) * 100;
                    const mouseY = ((event.clientY - rect.top) / rect.height) * 100;
                    card.style.setProperty('--mouse-x', mouseX + '%');
                    card.style.setProperty('--mouse-y', mouseY + '%');
                });
            }

            function createTag(tagText, muted) {
                const span = document.createElement('span');
                span.className = muted ? 'tag muted' : 'tag';
                span.textContent = tagText;
                return span;
            }

            function createArtworkCard(photo, index) {
                const card = template.content.firstElementChild.cloneNode(true);
                const imageWrap = card.querySelector('.artwork-image-container');
                const image = card.querySelector('img');
                const titleEl = card.querySelector('.artwork-title');
                const artistEl = card.querySelector('.artwork-artist');
                const yearEl = card.querySelector('.artwork-year');
                const tagsEl = card.querySelector('.artwork-tags');
                const descEl = card.querySelector('.artwork-description');

                const safeUrl = String(photo.url || '').trim();
                const photoSrc = getPhotoDisplayUrl(photo);
                const title = buildTitle(photo, index);
                const tags = parseTags(photo.tags);

                image.alt = title;
                if (index < getBatchSize()) {
                    image.src = photoSrc;
                } else {
                    image.dataset.src = photoSrc;
                    if (lazyLoadObserver) lazyLoadObserver.observe(image);
                }
                titleEl.textContent = title;
                artistEl.textContent = '私人收藏';
                yearEl.textContent = buildYear(photo);
                descEl.textContent = buildDescription(photo, index);

                if (tags.length > 0) {
                    tags.slice(0, 4).forEach(function (tag) {
                        tagsEl.appendChild(createTag(tag, false));
                    });
                } else {
                    tagsEl.appendChild(createTag('未分类', true));
                }

                image.dataset.fullDate = formatDate(photo.date);
                image.title = title + '\n' + image.dataset.fullDate;
                setCardSpotlight(card);
                return card;
            }

            function refreshPhotoCounter() {
                photoCount.textContent = renderedCount + ' / ' + photos.length;
            }

            function refreshLoadMoreButton() {
                if (renderedCount >= photos.length) {
                    loadMoreBtn.disabled = true;
                    loadMoreBtn.textContent = '已显示全部作品';
                    return;
                }
                loadMoreBtn.disabled = false;
                loadMoreBtn.textContent = '加载更多作品';
            }

            function renderBatch(batchSize) {
                const remaining = photos.length - renderedCount;
                const take = Math.min(batchSize, remaining);
                if (take <= 0) return 0;

                const fragment = document.createDocumentFragment();
                for (let i = 0; i < take; i += 1) {
                    const photo = photos[renderedCount + i];
                    fragment.appendChild(createArtworkCard(photo, renderedCount + i));
                }
                gallery.appendChild(fragment);
                renderedCount += take;
                refreshPhotoCounter();
                refreshLoadMoreButton();
                return take;
            }

            function updateFitModeButton() {
                fitToggleBtn.textContent = fitMode === 'contain' ? '画面模式：完整显示' : '画面模式：填充画幅';
            }

            function setFitMode(nextMode) {
                fitMode = nextMode;
                document.body.setAttribute('data-photo-fit', fitMode);
                updateFitModeButton();
            }

            function stopAutoExpand() {
                if (autoExpandTimer) {
                    clearInterval(autoExpandTimer);
                    autoExpandTimer = null;
                }
            }

            function startAutoExpand() {
                stopAutoExpand();
                if (!autoExpandEnabled) return;
                autoExpandTimer = setInterval(function () {
                    if (renderedCount < photos.length) {
                        renderBatch(Math.max(2, Math.floor(getBatchSize() / 2)));
                    } else {
                        stopAutoExpand();
                    }
                }, 12000);
            }

            function updateAutoToggleButton() {
                autoToggleBtn.textContent = autoExpandEnabled ? '自动扩展：开启' : '自动扩展：关闭';
            }

            function stopAutoFocus() {
                if (autoFocusTimer) {
                    clearInterval(autoFocusTimer);
                    autoFocusTimer = null;
                }
            }

            function startAutoFocus() {
                stopAutoFocus();
                if (!motionEnabled) return;
                autoFocusTimer = setInterval(function () {
                    const cards = gallery.querySelectorAll('.artwork');
                    if (cards.length === 0) return;

                    if (focusedCardIndex >= 0 && focusedCardIndex < cards.length) {
                        cards[focusedCardIndex].classList.remove('is-focus');
                    }
                    focusedCardIndex = (focusedCardIndex + 1) % cards.length;
                    cards[focusedCardIndex].classList.add('is-focus');
                }, 6800);
            }

            function initGlobalCursor() {
                if (!motionEnabled || !spotlightCursor) return;

                document.addEventListener('mousemove', function (event) {
                    spotlightCursor.style.left = event.clientX + 'px';
                    spotlightCursor.style.top = event.clientY + 'px';
                });

                document.addEventListener('mouseenter', function () {
                    spotlightCursor.style.opacity = '1';
                });
                document.addEventListener('mouseleave', function () {
                    spotlightCursor.style.opacity = '0';
                });
            }

            function renderInitialGallery(list) {
                photos = Array.isArray(list) ? list.filter(function (item) {
                    return item && item.url;
                }) : [];

                if (photos.length === 0) {
                    emptyState.style.display = 'block';
                    loadMoreBtn.disabled = true;
                    loadMoreBtn.textContent = '暂无作品';
                    refreshPhotoCounter();
                    return;
                }

                emptyState.style.display = 'none';
                renderBatch(getBatchSize() * 2);
                startAutoExpand();
                startAutoFocus();

                // Pause auto-focus during user interaction, resume after 10s idle
                let focusIdleTimer = null;
                function pauseAndScheduleResume() {
                    stopAutoFocus();
                    clearTimeout(focusIdleTimer);
                    focusIdleTimer = setTimeout(startAutoFocus, 10000);
                }
                gallery.addEventListener('mouseenter', pauseAndScheduleResume);
                gallery.addEventListener('touchstart', pauseAndScheduleResume, { passive: true });
            }

            loadMoreBtn.addEventListener('click', function () {
                renderBatch(getBatchSize());
                if (autoExpandEnabled && renderedCount >= photos.length) {
                    stopAutoExpand();
                }
            });

            fitToggleBtn.addEventListener('click', function () {
                const next = fitMode === 'contain' ? 'cover' : 'contain';
                setFitMode(next);
            });

            autoToggleBtn.addEventListener('click', function () {
                autoExpandEnabled = !autoExpandEnabled;
                updateAutoToggleButton();
                if (autoExpandEnabled) {
                    startAutoExpand();
                } else {
                    stopAutoExpand();
                }
            });

            window.addEventListener('resize', function () {
                if (autoExpandEnabled) {
                    startAutoExpand();
                }
            });

            setFitMode('contain');
            updateAutoToggleButton();
            initGlobalCursor();

            fetch('/api/images', { credentials: 'same-origin' })
                .then(function (response) {
                    return response.ok ? response.json() : [];
                })
                .then(function (list) {
                    renderInitialGallery(list);
                })
                .catch(function () {
                    renderInitialGallery([]);
                });
        });
