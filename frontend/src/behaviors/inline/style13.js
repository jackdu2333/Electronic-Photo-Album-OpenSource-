function getPhotoDisplayUrl(photo) {
            if (photo && photo.display_url) return photo.display_url;
            return '/static/photos/' + String(photo ? photo.url || '' : '')
                .split('/').map(p => encodeURIComponent(p)).join('/');
        }

        const UNTAGGED_KEY = '__untagged__';
        let activeFilter = 'all';
        let allPhotos = [];
        let filteredPhotos = [];
        let renderedCount = 0;
        let observer = null;

        function normalizeTags(rawTags) {
            if (!rawTags) return [];
            if (Array.isArray(rawTags)) {
                return rawTags.map(t => String(t).trim()).filter(Boolean);
            }
            return String(rawTags)
                .split(/[\s,，;；|、/]+/)
                .map(t => t.trim())
                .filter(Boolean);
        }

        function tagModelFromPhoto(photo) {
            const tags = normalizeTags(photo.tags);
            if (tags.length === 0) {
                return [{ key: UNTAGGED_KEY, label: '未分类' }];
            }
            const seen = new Set();
            const result = [];
            tags.forEach(tag => {
                const key = tag.toLowerCase();
                if (!seen.has(key)) {
                    seen.add(key);
                    result.push({ key, label: tag });
                }
            });
            return result;
        }

        function getBatchSize() {
            const width = window.innerWidth;
            if (width >= 3200) return 36;
            if (width >= 2400) return 28;
            if (width >= 1600) return 20;
            return 12;
        }

        function createPhotoCard(photo) {
            const tagModels = tagModelFromPhoto(photo);
            const card = document.createElement('div');
            card.className = 'photo-card';
            card.dataset.tagKeys = tagModels.map(t => t.key).join(',');

            const img = document.createElement('img');
            img.src = getPhotoDisplayUrl(photo);
            img.alt = photo.url || '照片';
            img.loading = 'lazy';
            img.decoding = 'async';

            const badge = document.createElement('div');
            badge.className = 'card-tag';
            badge.textContent = tagModels[0].label;

            const meta = document.createElement('div');
            meta.className = 'card-meta';
            meta.textContent = photo.date || '未标注日期';

            card.appendChild(img);
            card.appendChild(badge);
            card.appendChild(meta);
            return card;
        }

        function updateStatus() {
            const countEl = document.getElementById('visible-count');
            const tipEl = document.getElementById('waterfall-tip');
            const loadBtn = document.getElementById('load-more-btn');
            if (countEl) {
                countEl.textContent = `${renderedCount} / ${filteredPhotos.length}`;
            }
            if (tipEl) {
                tipEl.textContent = renderedCount < filteredPhotos.length
                    ? '向下滚动可继续加载更多照片'
                    : '这一组照片已经全部展开';
            }
            if (loadBtn) {
                loadBtn.disabled = renderedCount >= filteredPhotos.length;
                loadBtn.textContent = renderedCount >= filteredPhotos.length ? '已展示全部' : '加载更多照片';
            }
        }

        function renderNextBatch(batchSize) {
            const container = document.getElementById('waterfall-container');
            if (!container) return 0;
            const take = Math.min(batchSize, filteredPhotos.length - renderedCount);
            if (take <= 0) {
                updateStatus();
                return 0;
            }
            const fragment = document.createDocumentFragment();
            for (let i = 0; i < take; i += 1) {
                fragment.appendChild(createPhotoCard(filteredPhotos[renderedCount + i]));
            }
            container.appendChild(fragment);
            renderedCount += take;
            updateStatus();
            return take;
        }

        function resetGridAndRender() {
            const container = document.getElementById('waterfall-container');
            if (!container) return;
            container.innerHTML = '';
            renderedCount = 0;
            renderNextBatch(Math.max(getBatchSize(), 1));
        }

        function renderFilterButtons(tagStats) {
            const filterWrap = document.getElementById('filter-buttons');
            if (!filterWrap) return;

            filterWrap.innerHTML = '';

            const allBtn = document.createElement('button');
            allBtn.className = 'filter-btn';
            allBtn.dataset.filter = 'all';
            allBtn.textContent = '全部';
            filterWrap.appendChild(allBtn);

            tagStats.forEach(tag => {
                const btn = document.createElement('button');
                btn.className = 'filter-btn';
                btn.dataset.filter = tag.key;
                btn.textContent = `${tag.label} (${tag.count})`;
                filterWrap.appendChild(btn);
            });

            filterWrap.querySelectorAll('.filter-btn').forEach(btn => {
                btn.addEventListener('click', () => {
                    activeFilter = btn.dataset.filter;
                    applyFilter(activeFilter);
                });
            });
        }

        function applyFilter(filter) {
            document.querySelectorAll('.filter-btn').forEach(btn => {
                btn.classList.toggle('active', btn.dataset.filter === filter);
            });
            filteredPhotos = allPhotos.filter(photo => {
                if (filter === 'all') return true;
                const keys = tagModelFromPhoto(photo).map(tag => tag.key);
                return keys.includes(filter);
            });
            resetGridAndRender();
        }

        async function hydratePhotos() {
            try {
                const response = await fetch('/api/images', { credentials: 'same-origin' });
                if (!response.ok) return;
                const photos = await response.json();
                if (!Array.isArray(photos) || photos.length === 0) {
                    const container = document.getElementById('waterfall-container');
                    if (container) {
                        container.innerHTML = '<div class="curation-empty-state">暂无照片，请先上传并添加标签。</div>';
                    }
                    return;
                }

                const container = document.getElementById('waterfall-container');
                if (!container) return;

                const statsMap = new Map();
                allPhotos = photos;
                photos.forEach(photo => {
                    tagModelFromPhoto(photo).forEach(tag => {
                        if (!statsMap.has(tag.key)) {
                            statsMap.set(tag.key, { key: tag.key, label: tag.label, count: 0 });
                        }
                        statsMap.get(tag.key).count += 1;
                    });
                });

                const sortedTags = Array.from(statsMap.values())
                    .sort((a, b) => b.count - a.count)
                    .slice(0, 12);

                renderFilterButtons(sortedTags);
                applyFilter(activeFilter);
            } catch (error) {
                console.log('照片加载失败', error);
            }
        }

        function initLoadMore() {
            const anchor = document.getElementById('load-anchor');
            const loadBtn = document.getElementById('load-more-btn');
            if (loadBtn) {
                loadBtn.addEventListener('click', () => {
                    renderNextBatch(getBatchSize());
                });
            }
            if (!anchor || typeof IntersectionObserver === 'undefined') return;
            observer = new IntersectionObserver(entries => {
                entries.forEach(entry => {
                    if (entry.isIntersecting) {
                        renderNextBatch(Math.max(8, Math.floor(getBatchSize() * 0.8)));
                    }
                });
            }, { rootMargin: '320px 0px' });
            observer.observe(anchor);
        }

        window.addEventListener('resize', () => {
            updateStatus();
        });

        initLoadMore();
        hydratePhotos();
