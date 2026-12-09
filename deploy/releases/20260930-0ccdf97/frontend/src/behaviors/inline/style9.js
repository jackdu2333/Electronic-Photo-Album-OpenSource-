function getPhotoDisplayUrl(photo) {
            if (photo && photo.display_url) return photo.display_url;
            return '/static/photos/' + String(photo ? photo.url || '' : '')
                .split('/').map(p => encodeURIComponent(p)).join('/');
        }

        // 时间日期更新
        function updateDateTime() {
            const now = new Date();
            
            // 更新时间
            const timeElement = document.getElementById('current-time');
            const hours = String(now.getHours()).padStart(2, '0');
            const minutes = String(now.getMinutes()).padStart(2, '0');
            const seconds = String(now.getSeconds()).padStart(2, '0');
            timeElement.textContent = `${hours}:${minutes}:${seconds}`;
            
            // 更新日期
            const dateElement = document.getElementById('current-date');
            const year = now.getFullYear();
            const month = now.getMonth() + 1;
            const day = now.getDate();
            const weekDays = ['日', '一', '二', '三', '四', '五', '六'];
            const weekDay = weekDays[now.getDay()];
            dateElement.textContent = `${year}年${month}月${day}日 星期${weekDay}`;
        }

        function weatherIconFromCode(code) {
            if (code <= 3) return '☀️';
            if (code <= 48) return '🌫️';
            if (code <= 67) return '🌧️';
            if (code <= 77) return '❄️';
            if (code <= 86) return '🌨️';
            return '⛈️';
        }

        async function fetchMainPhoto() {
            try {
                const response = await fetch('/api/get_photo', { credentials: 'same-origin' });
                if (!response.ok) return;
                const photo = await response.json();
                if (!photo || !photo.url) return;
                const img = document.getElementById('main-photo');
                const bg = document.getElementById('main-photo-bg');
                const photoUrl = getPhotoDisplayUrl(photo);
                const needsSwitch = img.src !== window.location.origin + photoUrl;

                img.classList.remove('is-landscape', 'is-portrait', 'is-square');
                if (needsSwitch) {
                    img.classList.add('photo-refreshing');
                }
                img.onload = () => {
                    const ratio = img.naturalWidth / img.naturalHeight;
                    if (ratio > 1.28) {
                        img.classList.add('is-landscape');
                    } else if (ratio < 0.78) {
                        img.classList.add('is-portrait');
                    } else {
                        img.classList.add('is-square');
                    }
                    img.classList.remove('photo-refreshing');
                };

                img.src = photoUrl;
                img.alt = photo.url;
                if (bg) bg.src = photoUrl;
                if (typeof window.__applyUnifiedPhotoMeta === 'function') {
                    window.__applyUnifiedPhotoMeta(photo);
                }
            } catch (error) {
                console.log('照片获取失败', error);
            }
        }

        function initSakuraPetals() {
            const layer = document.getElementById('sakura-layer');
            if (!layer) return;
            // P2 评审：花瓣从「下雪」减到「偶尔飘落」——更少、更慢、更透明
            const count = window.innerWidth >= 2400 ? 7 : 5;
            // 清理旧花瓣，防止 DOM 累积
            while (layer.children.length > 7) {
                layer.removeChild(layer.firstChild);
            }
            for (let i = 0; i < count; i++) {
                const petal = document.createElement('span');
                petal.className = 'petal';
                petal.style.left = `${Math.random() * 100}%`;
                petal.style.opacity = '0.6';
                petal.style.animationDuration = `${25 + Math.random() * 15}s`;
                petal.style.animationDelay = `${-Math.random() * 20}s`;
                petal.style.setProperty('--drift-x', `${(Math.random() * 180 - 90).toFixed(0)}px`);
                layer.appendChild(petal);
            }
        }

        // 获取天气信息（统一走后端配置）
        async function fetchWeather() {
            try {
                const response = await fetch('/api/weather-config', { credentials: 'same-origin' });
                if (!response.ok) throw new Error('weather failed');
                const data = await response.json();

                if (!data.enabled || !data.current) {
                    document.getElementById('weather-temp').textContent = '--°C';
                    document.getElementById('weather-location').textContent = '天气已关闭';
                    document.getElementById('weather-icon').textContent = '🌤️';
                    return;
                }

                const weather = data.current;
                const temp = Math.round(weather.temperature_2m);
                const weatherCode = Number(weather.weather_code ?? 0);

                if (!Number.isNaN(temp)) {
                    document.getElementById('weather-temp').textContent = `${temp}°C`;
                }
                document.getElementById('weather-location').textContent = '本地天气';
                document.getElementById('weather-icon').textContent = weatherIconFromCode(weatherCode);
            } catch (error) {
                console.log('天气获取失败，使用默认值');
                document.getElementById('weather-temp').textContent = '--°C';
                document.getElementById('weather-location').textContent = '本地天气';
                document.getElementById('weather-icon').textContent = '🌤️';
            }
        }

        // 主题切换
        function switchTheme(theme) {
            localStorage.setItem('selectedTheme', theme);
            window.location.href = `/?theme=${encodeURIComponent(theme)}`;
        }

        // 初始化
        document.addEventListener('DOMContentLoaded', function() {
            updateDateTime();
            setInterval(updateDateTime, 1000);
            initSakuraPetals();
            fetchMainPhoto();
            setInterval(fetchMainPhoto, 300000);
            fetchWeather();
            
            // 检查当前主题
            const currentTheme = localStorage.getItem('selectedTheme') || 'style9';
            document.querySelectorAll('.theme-btn').forEach(btn => {
                btn.classList.remove('active');
                if (btn.textContent.includes('和风') && currentTheme === 'style9') {
                    btn.classList.add('active');
                } else if (btn.textContent.includes('北欧') && currentTheme === 'style10') {
                    btn.classList.add('active');
                } else if (btn.textContent.includes('复古') && currentTheme === 'style11') {
                    btn.classList.add('active');
                }
            });
        });
