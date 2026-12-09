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
            const month = String(now.getMonth() + 1).padStart(2, '0');
            const day = String(now.getDate()).padStart(2, '0');
            const weekDays = ['日', '一', '二', '三', '四', '五', '六'];
            const weekDay = weekDays[now.getDay()];
            dateElement.textContent = `${year}/${month}/${day} 星期${weekDay}`;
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

                const display = document.getElementById('photo-display');
                const nextUrl = `url('${getPhotoDisplayUrl(photo)}')`;
                const isNewPhoto = display.style.backgroundImage !== nextUrl;
                if (isNewPhoto) {
                    display.classList.add('photo-switching');
                }
                display.style.backgroundImage = nextUrl;
                // P2：预加载探测，失败显式占位而不是静默灰底
                const probe = new Image();
                probe.onerror = () => display.classList.add('photo-load-error');
                probe.onload = () => display.classList.remove('photo-load-error');
                probe.src = nextUrl.replace(/^url\(["']?/, '').replace(/["']?\)$/, '');
                display.classList.add('loaded');
                if (typeof window.__applyUnifiedPhotoMeta === 'function') {
                    window.__applyUnifiedPhotoMeta(photo);
                }
                setTimeout(() => {
                    display.classList.remove('photo-switching');
                }, 420);
            } catch (error) {
                console.log('照片获取失败', error);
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
            fetchMainPhoto();
            setInterval(fetchMainPhoto, 300000);
            fetchWeather();
            document.getElementById('photo-display').classList.add('motion-active');
            
            // 检查当前主题
            const currentTheme = localStorage.getItem('selectedTheme') || 'style10';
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
