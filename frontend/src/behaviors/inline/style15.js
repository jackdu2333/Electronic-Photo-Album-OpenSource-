function getPhotoDisplayUrl(photo) {
            if (photo && photo.display_url) return photo.display_url;
            return '/static/photos/' + String(photo ? photo.url || '' : '')
                .split('/').map(p => encodeURIComponent(p)).join('/');
        }

        const csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || '';

        function getCsrfHeaders(extraHeaders = {}) {
            return csrfToken ? { ...extraHeaders, 'X-CSRFToken': csrfToken } : extraHeaders;
        }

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

        const fallbackMemoBodies = [
            '镜头把日常抬升为展品，平凡因此有了仪式感。',
            '画面中的留白让故事继续生长，像一段未写完的诗。',
            '光线经过这一刻时放慢了脚步，把温柔留在了画面里。',
            '日常被安静收藏下来，于是平凡也拥有了被纪念的理由。',
            '这一瞬没有大声喧哗，却把情绪轻轻留在了镜头深处。',
            '时间在这里停了一下，让普通的一天多了一点值得回望的光。',
            '照片替我们记住了当时的空气、神情和那些没说出口的心意。',
            '有些时刻不必隆重，也值得被认真放进回忆里珍藏。',
            '当下被温柔定格，后来回看时，连沉默都会发亮。',
            '生活的细节被悄悄显影，于是这一刻有了故事感。'
        ];

        function pickFallbackMemoBody(photo) {
            const seedSource = String((photo && (photo.url || photo.date || photo.tags)) || 'memo');
            let seed = 0;
            for (let i = 0; i < seedSource.length; i += 1) {
                seed = (seed * 31 + seedSource.charCodeAt(i)) >>> 0;
            }
            return fallbackMemoBodies[seed % fallbackMemoBodies.length];
        }

        function defaultTitle(photo) {
            if (photo && photo.date) return photo.date;
            const tags = normalizeTags(photo && photo.tags);
            if (tags.length > 0) return tags[0];
            return '回忆瞬间';
        }

        function defaultBody(photo) {
            return pickFallbackMemoBody(photo);
        }

        function applyCardMemo(card, photo) {
            const title = String(photo.note_title || defaultTitle(photo)).trim();
            const body = String(photo.note_body || defaultBody(photo)).trim();
            const titleEl = card.querySelector('.polaroid-back h3');
            const bodyEl = card.querySelector('.polaroid-back p');
            if (titleEl) titleEl.textContent = title;
            if (bodyEl) bodyEl.textContent = body;
            card.dataset.filename = photo.url || '';
            card.dataset.date = photo.date || '';
            card.dataset.tags = Array.isArray(photo.tags) ? photo.tags.join(',') : (photo.tags || '');
            card.dataset.memoTitle = title;
            card.dataset.memoBody = body;
        }

        // 随机化胶带和图钉的位置 + 点击编辑
        document.addEventListener('DOMContentLoaded', function() {
            const wall = document.getElementById('polaroid-wall');
            const templateCard = wall.querySelector('.polaroid').cloneNode(true);
            const cardPhotoMap = new Map();
            const wallCount = document.getElementById('wall-count');
            const wallTip = document.getElementById('wall-tip');
            const wallLoadMoreBtn = document.getElementById('wall-load-more');
            const wallAnchor = document.getElementById('wall-anchor');
            let allPhotos = [];
            let renderedCount = 0;
            let autoSaveTimer = null;
            let isSaving = false;
            let lastSavedSnapshot = '';
            let isHydratingEditor = false;

            const editorModal = document.getElementById('editor-modal');
            const editorBackdrop = document.getElementById('editor-backdrop');
            const editorPhoto = document.getElementById('editor-photo');
            const editorForm = document.getElementById('editor-form');
            const editorCloseBtn = document.getElementById('editor-close-btn');
            const editorCancelBtn = document.getElementById('editor-cancel-btn');
            const editorSaveBtn = document.getElementById('editor-save-btn');
            const editorStatus = document.getElementById('editor-status');
            const editorNoteTitle = document.getElementById('editor-note-title');
            const editorNoteBody = document.getElementById('editor-note-body');
            const editorDate = document.getElementById('editor-date');
            const editorTags = document.getElementById('editor-tags');
            let activeCard = null;

            function getBatchSize() {
                const width = window.innerWidth;
                if (width >= 3200) return 24;
                if (width >= 2400) return 18;
                if (width >= 1600) return 15;
                return 12;
            }

            function getInitialBatchSize() {
                return Math.max(getBatchSize() + 6, Math.floor(getBatchSize() * 1.6));
            }

            function updateWallStatus() {
                if (wallCount) {
                    wallCount.textContent = `${renderedCount} / ${allPhotos.length}`;
                }
                if (wallTip) {
                    wallTip.textContent = renderedCount < allPhotos.length
                        ? '向下滚动可继续展开剩余拍立得'
                        : '全部拍立得都已经铺开了';
                }
                if (wallLoadMoreBtn) {
                    wallLoadMoreBtn.disabled = renderedCount >= allPhotos.length;
                    wallLoadMoreBtn.textContent = renderedCount >= allPhotos.length ? '已展示全部拍立得' : '加载更多拍立得';
                }
            }

            function decoratePolaroid(polaroid) {
                const tape = polaroid.querySelector('.tape');
                const pin = polaroid.querySelector('.pin');
                const randomPolaroidRotation = (Math.random() * 4 - 2).toFixed(2);
                polaroid.style.transform = `rotate(${randomPolaroidRotation}deg)`;

                if (tape) {
                    const randomRotation = (Math.random() * 6 - 3).toFixed(2);
                    const randomLeft = (Math.random() * 40 + 30).toFixed(2);
                    tape.style.transform = `translateX(-50%) rotate(${randomRotation}deg)`;
                    tape.style.left = `${randomLeft}%`;
                }

                if (pin) {
                    const randomRight = (Math.random() * 40 + 10).toFixed(2);
                    pin.style.right = `${randomRight}px`;
                }
            }

            function createPolaroidCard(photo) {
                const polaroid = templateCard.cloneNode(true);
                const img = polaroid.querySelector('.polaroid-front img');
                if (img) {
                    img.src = getPhotoDisplayUrl(photo);
                    img.alt = photo.url;
                    // 评审 ④：墙卡片加载失败给斜纹占位，不留静默空白
                    img.addEventListener('error', () => {
                        img.style.opacity = '0';
                        img.parentElement.style.background = 'repeating-linear-gradient(45deg, #f5f7fa, #f5f7fa 8px, #e2e8f0 8px, #e2e8f0 16px)';
                    });
                }
                cardPhotoMap.set(polaroid, photo);
                applyCardMemo(polaroid, photo);
                decoratePolaroid(polaroid);
                polaroid.tabIndex = 0;
                polaroid.setAttribute('role', 'button');
                polaroid.setAttribute('aria-label', `编辑照片 ${photo.url}`);
                polaroid.addEventListener('click', () => {
                    openEditor(polaroid);
                });
                polaroid.addEventListener('keydown', (event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                        event.preventDefault();
                        openEditor(polaroid);
                    }
                });
                // TODO: implement drag-to-reorder photos (e.g., SortableJS)
                return polaroid;
            }

            function renderNextBatch(batchSize) {
                const take = Math.min(batchSize, allPhotos.length - renderedCount);
                if (take <= 0) {
                    updateWallStatus();
                    return 0;
                }
                const fragment = document.createDocumentFragment();
                for (let i = 0; i < take; i += 1) {
                    fragment.appendChild(createPolaroidCard(allPhotos[renderedCount + i]));
                }
                wall.appendChild(fragment);
                renderedCount += take;
                updateWallStatus();
                return take;
            }

            function setStatus(message, isError = false) {
                if (!editorStatus) return;
                editorStatus.textContent = message || '';
                editorStatus.style.color = isError ? '#b71c1c' : 'rgba(93, 64, 55, 0.72)';
            }

            function collectEditorPayload(photo) {
                return {
                    filename: photo.url,
                    date: (editorDate && editorDate.value) ? editorDate.value : '',
                    tags: editorTags ? editorTags.value.trim() : '',
                    note_title: editorNoteTitle ? editorNoteTitle.value.trim() : '',
                    note_body: editorNoteBody ? editorNoteBody.value.trim() : ''
                };
            }

            function payloadSnapshot(payload) {
                return JSON.stringify({
                    filename: payload.filename || '',
                    date: payload.date || '',
                    tags: payload.tags || '',
                    note_title: payload.note_title || '',
                    note_body: payload.note_body || ''
                });
            }

            async function saveActiveCard(options = {}) {
                if (!activeCard || isSaving) return false;

                const photo = cardPhotoMap.get(activeCard);
                if (!photo || !photo.url) {
                    setStatus('未找到照片信息，无法保存', true);
                    return false;
                }

                const payload = collectEditorPayload(photo);
                const snapshot = payloadSnapshot(payload);
                if (!options.force && snapshot === lastSavedSnapshot) {
                    return true;
                }

                isSaving = true;
                if (editorSaveBtn) {
                    editorSaveBtn.disabled = true;
                    editorSaveBtn.classList.add('is-saving');
                    editorSaveBtn.textContent = '保存便签';
                }
                setStatus(options.auto ? '正在自动保存...' : '保存中...');

                try {
                    const controller = new AbortController();
                    const timeoutId = setTimeout(() => controller.abort(), 8000);
                    const resp = await fetch('/api/update_photo', {
                        method: 'POST',
                        credentials: 'same-origin',
                        headers: getCsrfHeaders({ 'Content-Type': 'application/json' }),
                        body: JSON.stringify(payload),
                        signal: controller.signal
                    });
                    clearTimeout(timeoutId);
                    const result = await resp.json().catch(() => ({}));
                    if (!resp.ok) {
                        throw new Error(result.error || '保存失败');
                    }

                    cardPhotoMap.forEach((cardPhoto, cardEl) => {
                        if (cardPhoto.url !== photo.url) return;
                        cardPhoto.date = payload.date || '';
                        cardPhoto.tags = payload.tags || '';
                        cardPhoto.note_title = payload.note_title || '';
                        cardPhoto.note_body = payload.note_body || '';
                        applyCardMemo(cardEl, cardPhoto);
                    });

                    lastSavedSnapshot = snapshot;
                    setStatus(options.auto ? '已自动保存' : '已保存');
                    if (options.closeAfterSave) {
                        setTimeout(closeEditor, 220);
                    }
                    return true;
                } catch (error) {
                    const message = error && error.name === 'AbortError'
                        ? '保存超时，请检查网络或稍后重试'
                        : (error && error.message ? error.message : '保存失败');
                    setStatus(message, true);
                    return false;
                } finally {
                    isSaving = false;
                    if (editorSaveBtn) {
                        editorSaveBtn.disabled = false;
                        editorSaveBtn.classList.remove('is-saving');
                        editorSaveBtn.textContent = '保存便签';
                    }
                }
            }

            function scheduleAutoSave() {
                if (!activeCard || isHydratingEditor) return;
                if (autoSaveTimer) {
                    clearTimeout(autoSaveTimer);
                }
                setStatus('检测到修改，将自动保存...');
                autoSaveTimer = setTimeout(() => {
                    saveActiveCard({ auto: true });
                }, 900);
            }

            function openEditor(card) {
                if (!card || !editorModal) return;
                const photo = cardPhotoMap.get(card);
                if (!photo || !photo.url) {
                    setStatus('该卡片暂未绑定照片', true);
                    return;
                }

                activeCard = card;
                card.classList.add('is-editing');
                const photoUrl = getPhotoDisplayUrl(photo);
                if (editorPhoto) {
                    editorPhoto.removeAttribute('src');
                    editorPhoto.onerror = () => {
                        setStatus('预览图加载失败，请检查文件名或网络', true);
                    };
                    editorPhoto.src = photoUrl;
                    editorPhoto.alt = photo.url;
                }
                isHydratingEditor = true;
                if (editorNoteTitle) editorNoteTitle.value = card.dataset.memoTitle || '';
                if (editorNoteBody) editorNoteBody.value = card.dataset.memoBody || '';
                if (editorDate) editorDate.value = card.dataset.date || '';
                if (editorTags) editorTags.value = card.dataset.tags || '';
                lastSavedSnapshot = payloadSnapshot(collectEditorPayload(photo));
                setStatus('');
                requestAnimationFrame(() => {
                    isHydratingEditor = false;
                });

                editorModal.hidden = false;
                requestAnimationFrame(() => {
                    editorModal.classList.add('active');
                });
                document.body.classList.add('modal-open');
            }

            function closeEditor() {
                if (autoSaveTimer) {
                    clearTimeout(autoSaveTimer);
                    autoSaveTimer = null;
                }
                if (activeCard) {
                    activeCard.classList.remove('is-editing');
                }
                activeCard = null;
                if (editorModal) {
                    editorModal.classList.remove('active');
                    setTimeout(() => {
                        if (editorModal && !editorModal.classList.contains('active')) {
                            editorModal.hidden = true;
                        }
                    }, 200);
                }
                document.body.classList.remove('modal-open');
            }

            wall.innerHTML = '';
            cardPhotoMap.clear();

            fetch('/api/images', { credentials: 'same-origin' })
                .then(response => response.ok ? response.json() : [])
                .then(photos => {
                    if (!Array.isArray(photos) || photos.length === 0) return;
                    allPhotos = photos.filter(photo => photo && photo.url);
                    renderNextBatch(getInitialBatchSize());
                    updateWallStatus();
                })
                .catch(() => {});

            if (wallLoadMoreBtn) {
                wallLoadMoreBtn.addEventListener('click', () => {
                    renderNextBatch(getBatchSize());
                });
            }

            if (wallAnchor && typeof IntersectionObserver !== 'undefined') {
                const observer = new IntersectionObserver(entries => {
                    entries.forEach(entry => {
                        if (entry.isIntersecting) {
                            renderNextBatch(Math.max(8, Math.floor(getBatchSize() * 0.7)));
                        }
                    });
                }, { rootMargin: '300px 0px' });
                observer.observe(wallAnchor);
            }

            if (editorBackdrop) {
                editorBackdrop.addEventListener('click', closeEditor);
            }
            if (editorCloseBtn) {
                editorCloseBtn.addEventListener('click', closeEditor);
            }
            if (editorCancelBtn) {
                editorCancelBtn.addEventListener('click', closeEditor);
            }

            document.addEventListener('keydown', (event) => {
                if (event.key === 'Escape' && editorModal && !editorModal.hidden) {
                    closeEditor();
                }
            });

            [editorNoteTitle, editorNoteBody, editorDate, editorTags].forEach((field) => {
                if (!field) return;
                field.addEventListener('input', scheduleAutoSave);
                field.addEventListener('change', scheduleAutoSave);
            });

            if (editorForm) {
                editorForm.addEventListener('submit', async (event) => {
                    event.preventDefault();
                    if (autoSaveTimer) {
                        clearTimeout(autoSaveTimer);
                        autoSaveTimer = null;
                    }
                    await saveActiveCard({ force: true, closeAfterSave: true });
                });
            }
        });
