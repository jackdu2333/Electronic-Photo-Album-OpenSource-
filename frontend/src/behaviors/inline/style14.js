function getPhotoDisplayUrl(photo) {
            if (photo && photo.display_url) return photo.display_url;
            return '/static/photos/' + String(photo ? photo.url || '' : '')
                .split('/').map(p => encodeURIComponent(p)).join('/');
        }

        document.addEventListener('DOMContentLoaded', function() {
            const photoStrip = document.getElementById('photoStrip');
            const scrollContainer = document.getElementById('scrollContainer');
            const progressBar = document.getElementById('progress');
            const batchChip = document.getElementById('batchChip');
            const scrollHint = document.querySelector('.scroll-hint');
            let allPhotos = [];
            let renderedCount = 0;
            let loadingMore = false;

            const lazyLoadObserver = new IntersectionObserver((entries) => {
                entries.forEach(entry => {
                    if (entry.isIntersecting) {
                        const img = entry.target;
                        if (img.dataset.src) {
                            img.src = img.dataset.src;
                            delete img.dataset.src;
                            lazyLoadObserver.unobserve(img);
                        }
                    }
                });
            }, { root: scrollContainer, rootMargin: '200px' });

            function getBatchSize() {
                const width = window.innerWidth;
                if (width >= 3200) return 14;
                if (width >= 2400) return 12;
                if (width >= 1600) return 10;
                return 8;
            }
            
            function updateBatchChip() {
                if (batchChip) {
                    batchChip.textContent = `已展开 ${renderedCount} / ${allPhotos.length}`;
                }
                if (scrollHint) {
                    scrollHint.textContent = renderedCount < allPhotos.length
                        ? '继续向右滑动，自动展开下一组照片'
                        : '全部照片都已经展开，可以继续回看';
                }
            }

            function appendPhotos(list) {
                list.forEach((photo, index) => {
                    const item = document.createElement('div');
                    item.className = 'panoramic-item';

                    const img = document.createElement('img');
                    img.dataset.src = photo.url;
                    img.alt = photo.title;
                    lazyLoadObserver.observe(img);

                    const label = document.createElement('div');
                    label.className = 'photo-label';
                    label.textContent = photo.title;

                    item.appendChild(img);
                    item.appendChild(label);
                    photoStrip.appendChild(item);

                    item.style.opacity = '0';
                    item.style.transform = 'translateY(20px)';
                    setTimeout(() => {
                        item.style.transition = 'opacity 0.6s ease, transform 0.6s ease';
                        item.style.opacity = '1';
                        item.style.transform = 'translateY(0)';
                    }, index * 80);
                });
                updateProgress();
            }

            function renderNextBatch(batchSize) {
                if (loadingMore) return;
                loadingMore = true;
                const take = Math.min(batchSize, allPhotos.length - renderedCount);
                if (take <= 0) {
                    loadingMore = false;
                    updateBatchChip();
                    return;
                }
                const list = allPhotos.slice(renderedCount, renderedCount + take);
                appendPhotos(list);
                renderedCount += take;
                updateBatchChip();
                loadingMore = false;
            }

            function loadPhotos() {
                fetch('/api/images', { credentials: 'same-origin' })
                    .then(response => response.ok ? response.json() : [])
                    .then(data => {
                        const source = Array.isArray(data) ? data.filter(item => item && item.url) : [];
                        if (!source.length) {
                            updateBatchChip();
                            return;
                        }

                        allPhotos = source.map((item, index) => ({
                            title: item.date ? `拍摄于 ${item.date}` : `作品 ${index + 1}`,
                            url: getPhotoDisplayUrl(item)
                        }));
                        photoStrip.innerHTML = '';
                        renderedCount = 0;
                        renderNextBatch(getBatchSize() * 2);
                    })
                    .catch(() => {
                        updateBatchChip();
                    });
            }

            loadPhotos();

            // 更新进度条
            function updateProgress() {
                const scrollLeft = scrollContainer.scrollLeft;
                const scrollWidth = scrollContainer.scrollWidth - scrollContainer.clientWidth;
                const progress = scrollWidth > 0 ? (scrollLeft / scrollWidth) * 100 : 0;
                progressBar.style.width = `${progress}%`;
            }

            scrollContainer.addEventListener('scroll', updateProgress);
            let scrollRaf = false;
            scrollContainer.addEventListener('scroll', () => {
                if (!scrollRaf) {
                    scrollRaf = true;
                    requestAnimationFrame(() => {
                        const remaining = scrollContainer.scrollWidth - scrollContainer.clientWidth - scrollContainer.scrollLeft;
                        if (remaining < Math.max(520, window.innerWidth * 0.3)) {
                            renderNextBatch(getBatchSize());
                        }
                        scrollRaf = false;
                    });
                }
            });
            
            // 鼠标拖拽滚动
            let isDown = false;
            let startX;
            let startY;
            let scrollLeft;
            let wasDragged = false;
            const DRAG_THRESHOLD = 5;
            
            scrollContainer.addEventListener('mousedown', (e) => {
                isDown = true;
                wasDragged = false;
                startX = e.pageX - scrollContainer.offsetLeft;
                startY = e.pageY;
                scrollLeft = scrollContainer.scrollLeft;
                scrollContainer.style.cursor = 'grabbing';
            });

            scrollContainer.addEventListener('mouseleave', () => {
                isDown = false;
                wasDragged = false;
                scrollContainer.style.cursor = 'grab';
            });

            scrollContainer.addEventListener('mouseup', () => {
                isDown = false;
                scrollContainer.style.cursor = 'grab';
            });

            scrollContainer.addEventListener('mousemove', (e) => {
                if (!isDown) return;
                e.preventDefault();
                const x = e.pageX - scrollContainer.offsetLeft;
                const walk = (x - startX) * 2;
                if (Math.abs(walk) > DRAG_THRESHOLD) wasDragged = true;
                scrollContainer.scrollLeft = scrollLeft - walk;
            });

            // Prevent click events after drag
            photoStrip.addEventListener('click', (e) => {
                if (wasDragged) {
                    e.stopPropagation();
                    e.preventDefault();
                }
            }, true);

            // 鼠标滚轮横向滚动
            scrollContainer.addEventListener('wheel', (e) => {
                if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
                    e.preventDefault();
                    scrollContainer.scrollLeft += e.deltaX;
                } else if (Math.abs(e.deltaY) > 0) {
                    e.preventDefault();
                    scrollContainer.scrollLeft += e.deltaY * 2;
                }
            }, { passive: false });

            // 触摸设备支持
            let touchStartX = 0;
            let touchScrollLeft = 0;
            
            scrollContainer.addEventListener('touchstart', (e) => {
                touchStartX = e.touches[0].clientX;
                touchScrollLeft = scrollContainer.scrollLeft;
            });
            
            scrollContainer.addEventListener('touchmove', (e) => {
                if (!touchStartX) return;
                const touchX = e.touches[0].clientX;
                const walk = (touchStartX - touchX) * 1.5;
                scrollContainer.scrollLeft = touchScrollLeft + walk;
            });
            
            scrollContainer.addEventListener('touchend', () => {
                touchStartX = 0;
            });
            
            // P1-10：键盘左右键滚动（此前焦点样式存在却无任何可聚焦滚动通道）
            document.addEventListener('keydown', (e) => {
                if (e.key === 'ArrowRight') {
                    scrollContainer.scrollBy({ left: Math.max(420, scrollContainer.clientWidth * 0.8), behavior: 'smooth' });
                } else if (e.key === 'ArrowLeft') {
                    scrollContainer.scrollBy({ left: -Math.max(420, scrollContainer.clientWidth * 0.8), behavior: 'smooth' });
                }
            });

            // 初始化进度条
            updateProgress();
            updateBatchChip();
        });
