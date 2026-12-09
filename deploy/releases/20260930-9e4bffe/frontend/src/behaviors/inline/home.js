(function () {
            const toggleBtn = document.getElementById('admin-toggle-btn');
            const adminEntry = document.getElementById('mobile-admin-entry');
            if (!toggleBtn || !adminEntry) return;
            toggleBtn.addEventListener('click', function (e) {
                e.stopPropagation();
                const isOpen = adminEntry.classList.toggle('visible');
                toggleBtn.classList.toggle('open', isOpen);
            });
            // Click anywhere else to close
            document.addEventListener('click', function () {
                adminEntry.classList.remove('visible');
                toggleBtn.classList.remove('open');
            });
        })();

        (function () {
            const hotspot = document.getElementById('home-style-hotspot');
            const switcher = document.getElementById('home-style-switcher');
            const optionButtons = Array.from(document.querySelectorAll('.style-option'));
            const root = document.documentElement;
            let hideTimer = null;

            if (!hotspot || !switcher || optionButtons.length === 0) return;

            function currentStyle() {
                return root.getAttribute('data-home-style') || 'style-1';
            }

            function syncActiveState() {
                const activeStyle = currentStyle();
                optionButtons.forEach(btn => {
                    btn.classList.toggle('active', btn.dataset.style === activeStyle);
                });
            }

            function showSwitcher() {
                clearTimeout(hideTimer);
                switcher.classList.add('visible');
            }

            function hideSwitcher(delay = 220) {
                clearTimeout(hideTimer);
                hideTimer = setTimeout(() => {
                    switcher.classList.remove('visible');
                }, delay);
            }

            function applyStyle(style) {
                if (style.startsWith('theme-')) {
                    const theme = style.replace('theme-', '');
                    localStorage.setItem('selectedTheme', theme);
                    window.location.href = `/?theme=${encodeURIComponent(theme)}`;
                    return;
                }
                if (style === 'style-5') {
                    style = 'style-4';
                }
                root.setAttribute('data-home-style', style);
                localStorage.setItem('photoFrameHomeStyle', style);
                syncActiveState();
            }

            syncActiveState();

            hotspot.addEventListener('mouseenter', showSwitcher);
            switcher.addEventListener('mouseenter', showSwitcher);
            hotspot.addEventListener('mouseleave', () => hideSwitcher());
            switcher.addEventListener('mouseleave', () => hideSwitcher());

            hotspot.addEventListener('click', function (e) {
                e.stopPropagation();
                switcher.classList.toggle('visible');
            });

            optionButtons.forEach(btn => {
                btn.addEventListener('click', function (e) {
                    e.preventDefault();
                    applyStyle(btn.dataset.style);
                    hideSwitcher(120);
                });
            });

            document.addEventListener('click', function (e) {
                if (!switcher.contains(e.target) && !hotspot.contains(e.target)) {
                    switcher.classList.remove('visible');
                }
            });
        })();

const CURRENT_USER = window.__FRAME_USER__;

/* --- Greeting --- */
        function updateGreeting() {
            const hour = new Date().getHours();
            let timeGreeting = "";
            if (hour >= 5 && hour < 11) {
                timeGreeting = "早上好";
            } else if (hour >= 11 && hour < 13) {
                timeGreeting = "中午好";
            } else if (hour >= 13 && hour < 18) {
                timeGreeting = "下午好";
            } else if (hour >= 18 && hour < 23) {
                timeGreeting = "晚上好";
            } else {
                timeGreeting = "夜深了"; // 23:00 - 05:00
            }

            // 使用当前登录用户的用户名
            let name = CURRENT_USER || "访客";
            // 如果是邮箱或完整用户名，只取第一部分
            if (name.includes('@')) {
                name = name.split('@')[0];
            }

            document.getElementById('greeting').textContent = `${timeGreeting}，${name}`;
        }

        /* --- Clock & Date --- */
        function updateClock() {
            const now = new Date();

            // Time: HH:MM
            const hours = String(now.getHours()).padStart(2, '0');
            const minutes = String(now.getMinutes()).padStart(2, '0');
            document.getElementById('clock-time').textContent = `${hours}:${minutes}`;

            // Date: YYYY年MM月DD日 星期X
            const year = now.getFullYear();
            const month = String(now.getMonth() + 1).padStart(2, '0');
            const day = String(now.getDate()).padStart(2, '0');
            const weekdays = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六'];
            const weekday = weekdays[now.getDay()];
            const dateEl = document.getElementById('clock-date');
            const rawDateText = `${year}年${month}月${day}日 ${weekday}`;

            if (document.documentElement.getAttribute('data-home-style') === 'style-6') {
                dateEl.innerHTML = `
                    <span class="date-line">${year}年${month}月${day}日</span>
                    <span class="date-line">${weekday}</span>
                `;
            } else {
                dateEl.textContent = rawDateText;
            }

            // Update greeting every minute as well
            updateGreeting();
        }

        const clockTimer = setInterval(updateClock, 1000); // Update every second
        updateClock(); // Initial call

        /* --- Weather (Open-Meteo) --- */
        // Coordinates from backend API
        const WEATHER_API = '/api/weather-config';

        // WMO Weather interpretation
        function getWeatherIcon(code) {
            if (code === 0) return '☀️';
            if (code === 1 || code === 2 || code === 3) return '⛅';
            if (code >= 45 && code <= 48) return '🌫️';
            if (code >= 51 && code <= 55) return '🌧️';
            if (code >= 61 && code <= 67) return '🌧️';
            if (code >= 71 && code <= 77) return '❄️';
            if (code >= 80 && code <= 82) return '🌧️';
            if (code >= 95 && code <= 99) return '⛈️';
            return '☁️';
        }

        function getWeatherDesc(code) {
            const map = {
                0: '晴', 1: '多云', 2: '多云', 3: '阴',
                45: '雾', 48: '雾',
                51: '小雨', 53: '中雨', 55: '大雨',
                61: '小雨', 63: '中雨', 65: '大雨',
                71: '小雪', 73: '中雪', 75: '大雪',
                95: '雷雨', 96: '雷雨', 99: '雷雨'
            };
            return map[code] || '未知'; // simplified
        }

        async function fetchWeather() {
            try {
                const response = await fetch(WEATHER_API);
                const data = await response.json();

                if (data.enabled && data.current) {
                    const temp = Math.round(data.current.temperature_2m);
                    const code = data.current.weather_code;

                    document.getElementById('weather-temp').textContent = `${temp}°C`;
                    document.getElementById('weather-icon').textContent = getWeatherIcon(code);
                    document.getElementById('weather-desc').textContent = getWeatherDesc(code);
                } else if (!data.enabled) {
                    // Weather disabled in config
                    document.getElementById('weather-widget').style.display = 'none';
                } else {
                    document.getElementById('weather-desc').textContent = '天气离线';
                }
            } catch (error) {
                console.error('Error fetching weather:', error);
                document.getElementById('weather-desc').textContent = '天气离线';
            }
        }

        // Fetch weather every 30 minutes
        const weatherTimer = setInterval(fetchWeather, 30 * 60 * 1000);
        fetchWeather(); // Initial call
