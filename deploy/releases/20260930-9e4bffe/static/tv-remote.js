/* tv-remote.js — Android TV 遥控器支持：为 style7-16 补充 window.prevImage / window.nextImage。
   仅在页面未定义这两个全局函数时注入，不覆盖页面已有实现。 */
(function () {
    'use strict';

    var HISTORY_LIMIT = 50;
    var frameHistory = [];
    var focusStyleAdded = false;

    /* ═══ 单图页（style7-12）：快照/恢复当前画面 ═══ */

    function captureFrame() {
        var snap = {
            mainSrc: null, mainAlt: null,       // #main-photo
            bgSrc: null,                        // #main-photo-bg（style9）
            displayBg: null,                    // #photo-display backgroundImage（style10）
            frameImgSrc: null, frameImgAlt: null, // .photo-frame img（style12）
            frameBgVar: null                    // .photo-frame --photo-bg（style12）
        };
        var main = document.getElementById('main-photo');
        if (main) {
            snap.mainSrc = main.getAttribute('src');
            snap.mainAlt = main.alt;
        }
        var bg = document.getElementById('main-photo-bg');
        if (bg) snap.bgSrc = bg.getAttribute('src');
        var display = document.getElementById('photo-display');
        if (display) snap.displayBg = display.style.backgroundImage;
        var frame = document.querySelector('.photo-frame');
        if (frame) {
            var img = frame.querySelector('img');
            if (img) {
                snap.frameImgSrc = img.getAttribute('src');
                snap.frameImgAlt = img.alt;
            }
            snap.frameBgVar = frame.style.getPropertyValue('--photo-bg');
        }
        return snap;
    }

    function restoreFrame(snap) {
        var main = document.getElementById('main-photo');
        if (main && snap.mainSrc) {
            main.setAttribute('src', snap.mainSrc);
            main.alt = snap.mainAlt || '';
        }
        var bg = document.getElementById('main-photo-bg');
        if (bg && snap.bgSrc) bg.setAttribute('src', snap.bgSrc);
        var display = document.getElementById('photo-display');
        if (display && snap.displayBg) display.style.backgroundImage = snap.displayBg;
        var frame = document.querySelector('.photo-frame');
        if (frame) {
            var img = frame.querySelector('img');
            if (img && snap.frameImgSrc) {
                img.setAttribute('src', snap.frameImgSrc);
                img.alt = snap.frameImgAlt || '';
            }
            if (snap.frameBgVar) frame.style.setProperty('--photo-bg', snap.frameBgVar);
        }
    }

    function nextSinglePhoto() {
        frameHistory.push(captureFrame());
        if (frameHistory.length > HISTORY_LIMIT) frameHistory.shift();
        window.fetchMainPhoto();
    }

    function prevSinglePhoto() {
        var snap = frameHistory.pop();
        if (snap) restoreFrame(snap); // 无历史时不请求新照片
    }

    /* ═══ style14：全景卷轴横向滚动 ═══ */

    function scrollPanoramic(direction) {
        var scroller = document.getElementById('scrollContainer');
        var distance = Math.max(420, scroller.clientWidth * 0.8);
        scroller.scrollBy({ left: direction * distance, behavior: 'smooth' });
    }

    /* ═══ style13/15/16：卡片焦点移动 ═══ */

    function ensureFocusStyle() {
        if (focusStyleAdded) return;
        focusStyleAdded = true;
        var style = document.createElement('style');
        style.textContent = '.is-tv-focus{outline:3px solid #007AFF;outline-offset:3px;}';
        document.head.appendChild(style);
    }

    function moveFocus(container, selector, focusClass, step, loadMoreBtn) {
        var cards = Array.prototype.slice.call(container.querySelectorAll(selector));
        if (cards.length === 0) return;
        var index = -1;
        for (var i = 0; i < cards.length; i++) {
            if (cards[i].classList.contains(focusClass)) { index = i; break; }
        }
        var next = index + step;
        if (next < 0) return;
        if (next >= cards.length) {
            if (!loadMoreBtn || loadMoreBtn.disabled) return;
            loadMoreBtn.click();
            cards = Array.prototype.slice.call(container.querySelectorAll(selector));
            if (cards.length <= index + 1) return; // 点击后没有新增卡片
            next = index + 1;
        }
        if (index >= 0) cards[index].classList.remove(focusClass);
        cards[next].classList.add(focusClass);
        cards[next].scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }

    function moveCardFocus(step) {
        var gallery = document.getElementById('gallery'); // style16：页面已有 is-focus
        if (gallery) return moveFocus(gallery, '.artwork', 'is-focus', step, null);
        var wall = document.getElementById('polaroid-wall'); // style15
        if (wall) {
            ensureFocusStyle();
            return moveFocus(wall, '.polaroid', 'is-tv-focus', step, document.getElementById('wall-load-more'));
        }
        var waterfall = document.getElementById('waterfall-container'); // style13
        if (waterfall) {
            ensureFocusStyle();
            return moveFocus(waterfall, '.photo-card', 'is-tv-focus', step, document.getElementById('load-more-btn'));
        }
    }

    /* ═══ 对外入口：按页面类型分派，一次只执行一种动作 ═══ */

    function nextImage() {
        if (typeof window.fetchMainPhoto === 'function') return nextSinglePhoto();
        if (document.getElementById('scrollContainer')) return scrollPanoramic(1);
        moveCardFocus(1);
    }

    function prevImage() {
        if (typeof window.fetchMainPhoto === 'function') return prevSinglePhoto();
        if (document.getElementById('scrollContainer')) return scrollPanoramic(-1);
        moveCardFocus(-1);
    }

    if (typeof window.nextImage !== 'function') window.nextImage = nextImage;
    if (typeof window.prevImage !== 'function') window.prevImage = prevImage;
})();
