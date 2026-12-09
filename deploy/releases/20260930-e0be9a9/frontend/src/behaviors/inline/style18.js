let photos = [];
        let currentIndex = 0;

        function updateClock() {
            const now = new Date();
            document.getElementById('clock-time').textContent = 
                String(now.getHours()).padStart(2, '0') + ':' + String(now.getMinutes()).padStart(2, '0');
            const weekdays = ['星期日','星期一','星期二','星期三','星期四','星期五','星期六'];
            document.getElementById('clock-date').textContent = 
                `${now.getFullYear()}年${now.getMonth()+1}月${now.getDate()}日 ${weekdays[now.getDay()]}`;
        }

        async function fetchPhotos() {
            try {
                const res = await fetch('/api/photos');
                const data = await res.json();
                if (Array.isArray(data) && data.length > 0) {
                    photos = data;
                    showPhoto(0);
                }
            } catch (e) { console.error(e); }
        }

        let photoFailStreak = 0; // 连续加载失败计数，避免全部失败时无限跳片

        function showPhoto(index) {
            if (!photos.length) return;
            currentIndex = (index + photos.length) % photos.length;
            const p = photos[currentIndex];
            const url = p.display_url || `/api/photos/${p.id}/image`;
            const mainImg = document.getElementById('main-img');
            // P1-11：加载失败自动跳下一张，连续失败超过相册数量则停下
            mainImg.onload = function () { photoFailStreak = 0; };
            mainImg.onerror = function () {
                mainImg.onerror = null;
                photoFailStreak += 1;
                if (photoFailStreak < photos.length) {
                    showPhoto(currentIndex + 1);
                }
            };
            mainImg.src = url;
            document.getElementById('bg-img').src = url;
        }

        function nextImage() { showPhoto(currentIndex + 1); }
        function prevImage() { showPhoto(currentIndex - 1); }

        // 微 3D 视差效果
        const card = document.querySelector('.prism-photo-card');
        window.addEventListener('mousemove', (e) => {
            if (!card) return;
            const x = (window.innerWidth / 2 - e.clientX) / 40;
            const y = (window.innerHeight / 2 - e.clientY) / 40;
            card.style.transform = `rotateY(${-x}deg) rotateX(${y}deg)`;
        });

        setInterval(updateClock, 1000);
        setInterval(nextImage, 8000);
        updateClock();
        fetchPhotos();
