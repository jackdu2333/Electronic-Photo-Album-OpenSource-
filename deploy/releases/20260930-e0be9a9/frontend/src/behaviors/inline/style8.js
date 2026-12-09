const PHOTO_REFRESH_MS = 5 * 60 * 1000;
        const WEATHER_REFRESH_MS = 30 * 60 * 1000;
        const QUOTE_REFRESH_MS = 6 * 60 * 60 * 1000;

        function clipText(input, maxLen) {
            const text = String(input || '').trim();
            if (!text) return '';
            return text.length > maxLen ? `${text.slice(0, maxLen)}…` : text;
        }

        function photoStaticUrl(filename) {
            return '/static/photos/' + String(filename || '')
                .split('/')
                .map(part => encodeURIComponent(part))
                .join('/');
        }

        function getPhotoDisplayUrl(photo) {
            if (photo && photo.display_url) return photo.display_url;
            return photoStaticUrl(photo ? photo.url : '');
        }

        function updateDateTime() {
            const now = new Date();
            document.getElementById('current-time').textContent =
                `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
            document.getElementById('current-date').textContent =
                `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
        }

        async function fetchMainPhoto() {
            try {
                const response = await fetch('/api/get_photo', { credentials: 'same-origin' });
                if (!response.ok) return;
                const photo = await response.json();
                if (!photo || !photo.url) return;

                const img = document.getElementById('main-photo');
                img.onerror = null;
                img.src = getPhotoDisplayUrl(photo);
                img.alt = photo.url;
                if (typeof window.__applyUnifiedPhotoMeta === 'function') {
                    window.__applyUnifiedPhotoMeta(photo);
                }
                img.onerror = () => {
                    setTimeout(fetchMainPhoto, 1200);
                };
            } catch (_) {}
        }

        async function fetchWeather() {
            try {
                const response = await fetch('/api/weather-config', { credentials: 'same-origin' });
                if (!response.ok) return;
                const data = await response.json();
                if (data && data.enabled && data.current && Number.isFinite(data.current.temperature_2m)) {
                    document.getElementById('weather-temp').textContent = `${Math.round(data.current.temperature_2m)}°C`;
                }
            } catch (_) {}
        }

        async function fetchDailyQuote() {
            try {
                const response = await fetch('/api/daily-quote', { credentials: 'same-origin' });
                if (!response.ok) return;
                const data = await response.json();
                if (!data || !data.text) return;

                const quoteText = document.getElementById('daily-quote-text');
                const quoteSource = document.getElementById('daily-quote-source');

                if (quoteText) {
                    quoteText.textContent = clipText(data.text, 46);
                }
                if (quoteSource) {
                    const source = clipText(data.source || data.provider || '每日一言', 22);
                    quoteSource.textContent = `来源：${source}`;
                }
            } catch (_) {}
        }

        document.addEventListener('DOMContentLoaded', function() {
            updateDateTime();
            setInterval(updateDateTime, 1000);
            fetchMainPhoto();
            fetchWeather();
            fetchDailyQuote();
            setInterval(fetchMainPhoto, PHOTO_REFRESH_MS);
            setInterval(fetchWeather, WEATHER_REFRESH_MS);
            setInterval(fetchDailyQuote, QUOTE_REFRESH_MS);

            document.addEventListener('visibilitychange', () => {
                if (!document.hidden) {
                    fetchMainPhoto();
                    fetchWeather();
                    fetchDailyQuote();
                }
            });
        });
