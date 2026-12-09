const PHOTO_REFRESH_MS = 5 * 60 * 1000;
        const WEATHER_REFRESH_MS = 30 * 60 * 1000;
        const MESSAGE_REFRESH_MS = 60 * 1000;
        const QUOTE_REFRESH_MS = 6 * 60 * 60 * 1000;

        function updateZenTagStatic() {
            const now = new Date();
            const hour = now.getHours();
            let greeting = '晚安';
            if (hour >= 5 && hour < 11) greeting = '早安';
            else if (hour >= 11 && hour < 18) greeting = '午安';

            const greetingEl = document.getElementById('zen-greeting');
            if (greetingEl) greetingEl.textContent = greeting;
        }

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

        const CHINESE_DIGITS = ['〇', '一', '二', '三', '四', '五', '六', '七', '八', '九'];
        const CHINESE_MONTHS = ['正', '二', '三', '四', '五', '六', '七', '八', '九', '十', '十一', '十二'];
        const WEEK_DAYS = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六'];

        const SOLAR_TERMS = [
          { month: 1, day: 5, name: '小寒', phenology: '雁北向' },
          { month: 1, day: 20, name: '大寒', phenology: '征鸟厉疾' },
          { month: 2, day: 4, name: '立春', phenology: '东风解冻' },
          { month: 2, day: 19, name: '雨水', phenology: '獭祭鱼' },
          { month: 3, day: 5, name: '惊蛰', phenology: '桃始华' },
          { month: 3, day: 20, name: '春分', phenology: '玄鸟至' },
          { month: 4, day: 4, name: '清明', phenology: '桐始华' },
          { month: 4, day: 19, name: '谷雨', phenology: '萍始生' },
          { month: 5, day: 5, name: '立夏', phenology: '蝼蝈鸣' },
          { month: 5, day: 20, name: '小满', phenology: '苦菜秀' },
          { month: 6, day: 5, name: '芒种', phenology: '螳螂生' },
          { month: 6, day: 21, name: '夏至', phenology: '鹿角解' },
          { month: 7, day: 7, name: '小暑', phenology: '温风至' },
          { month: 7, day: 22, name: '大暑', phenology: '腐草为萤' },
          { month: 8, day: 7, name: '立秋', phenology: '凉风至' },
          { month: 8, day: 22, name: '处暑', phenology: '鹰乃祭鸟' },
          { month: 9, day: 7, name: '白露', phenology: '鸿雁来' },
          { month: 9, day: 22, name: '秋分', phenology: '候鸟南飞' },
          { month: 10, day: 8, name: '寒露', phenology: '菊有黄华' },
          { month: 10, day: 23, name: '霜降', phenology: '草木黄落' },
          { month: 11, day: 7, name: '立冬', phenology: '水始冰' },
          { month: 11, day: 22, name: '小雪', phenology: '地始冻' },
          { month: 12, day: 7, name: '大雪', phenology: '鹖鴠不鸣' },
          { month: 12, day: 21, name: '冬至', phenology: '蚯蚓结' },
        ];

        function getSolarDateInfo(now) {
          const m = now.getMonth() + 1;
          const d = now.getDate();
          const y = now.getFullYear();
          const w = WEEK_DAYS[now.getDay()];

          let matched = SOLAR_TERMS[SOLAR_TERMS.length - 1];
          for (let i = 0; i < SOLAR_TERMS.length; i++) {
            const t = SOLAR_TERMS[i];
            if (m > t.month || (m === t.month && d >= t.day)) {
              matched = t;
            }
          }

          const yearZh = String(y).split('').map(c => CHINESE_DIGITS[Number(c)] || c).join('') + '年';
          const monthZh = CHINESE_MONTHS[now.getMonth()] + '月';
          let dayZh = '';
          if (d <= 10) dayZh = '初' + (d === 10 ? '十' : CHINESE_DIGITS[d]);
          else if (d < 20) dayZh = '十' + (d === 10 ? '' : CHINESE_DIGITS[d % 10]);
          else if (d === 20) dayZh = '二十';
          else if (d < 30) dayZh = '廿' + CHINESE_DIGITS[d % 10];
          else if (d === 30) dayZh = '三十';
          else dayZh = '三十一';

          return {
            termBadge: `${matched.name} · ${matched.phenology}`,
            traditionalDate: `${yearZh}${monthZh}${dayZh} · ${w}`
          };
        }

        function renderZenQuote(el, rawText) {
          if (!el) return;
          const text = (rawText || '').trim();
          const matches = text.match(/[^，,。;；！!？?]+[，,。;；！!？?]?/g);
          let lines;
          if (!text) {
            lines = ['风来听风，', '雨来听雨。'];
          } else if (matches && matches.length >= 2 && matches.length <= 4) {
            lines = matches.map(s => s.trim());
          } else if (text.length > 10 && text.length <= 22) {
            const mid = Math.ceil(text.length / 2);
            lines = [text.slice(0, mid), text.slice(mid)];
          } else {
            lines = [text];
          }
          el.replaceChildren(...lines.map(line => {
            const span = document.createElement('span');
            span.className = 'zen-quote-line';
            span.textContent = line;
            return span;
          }));
        }

        function renderZenMeta(el, badge, text) {
          const badgeNode = document.createElement('span');
          badgeNode.className = 'zen-meta-badge';
          badgeNode.textContent = badge;
          const textNode = document.createElement('span');
          textNode.className = 'zen-meta-text';
          textNode.textContent = text;
          el.replaceChildren(badgeNode, textNode);
        }

        function getPhotoDisplayUrl(photo) {
            if (photo && photo.display_url) return photo.display_url;
            return photoStaticUrl(photo ? photo.url : '');
        }

        function updateDateTime() {
            const now = new Date();
            const timeEl = document.getElementById('current-time');
            if (timeEl) {
                timeEl.textContent = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
            }
            const solar = getSolarDateInfo(now);
            const solarEl = document.getElementById('solar-term');
            if (solarEl) solarEl.textContent = solar.termBadge;
            const dateEl = document.getElementById('current-date');
            if (dateEl) dateEl.textContent = solar.traditionalDate;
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

                const quoteEl = document.getElementById('zen-quote');
                const quoteSourceTag = document.getElementById('quote-source-tag');
                if (quoteEl) {
                    renderZenQuote(quoteEl, data.text);
                    quoteEl.title = data.text;
                }
                if (quoteSourceTag) {
                    const source = clipText(data.source || data.provider || '每日一言', 14).replace(/^来源[:：\s]*/, '');
                    renderZenMeta(quoteSourceTag, '出处', source);
                }
            } catch (_) {}
        }

        async function fetchLatestMessage() {
            try {
                const response = await fetch('/api/messages?limit=10', { credentials: 'same-origin' });
                if (!response.ok) return;
                const list = await response.json();
                if (!Array.isArray(list) || list.length === 0) return;

                const latest = list[list.length - 1];
                const content = clipText(latest && latest.content, 14);
                if (!content) return;

                const latestMessageTag = document.getElementById('latest-message-tag');
                if (latestMessageTag) {
                    latestMessageTag.style.display = 'flex';
                    renderZenMeta(latestMessageTag, '家书', content);
                }
            } catch (_) {}
        }

        document.addEventListener('DOMContentLoaded', function() {
            updateDateTime();
            updateZenTagStatic();
            setInterval(updateDateTime, 1000);
            fetchMainPhoto();
            fetchWeather();
            fetchDailyQuote();
            fetchLatestMessage();
            setInterval(fetchMainPhoto, PHOTO_REFRESH_MS);
            setInterval(fetchWeather, WEATHER_REFRESH_MS);
            setInterval(fetchDailyQuote, QUOTE_REFRESH_MS);
            setInterval(fetchLatestMessage, MESSAGE_REFRESH_MS);
            setInterval(updateZenTagStatic, 60 * 1000);

            document.addEventListener('visibilitychange', () => {
                if (!document.hidden) {
                    fetchMainPhoto();
                    fetchWeather();
                    fetchDailyQuote();
                    fetchLatestMessage();
                    updateZenTagStatic();
                }
            });
        });
