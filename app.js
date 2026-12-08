/* K-World Timeline — 한국사·세계사 동시 연대기
   데이터: data/timeline.json (scripts/build_data.py 가 생성)
   외부 라이브러리 없음. 모든 상태는 이 브라우저의 localStorage 에만 남는다. */
(() => {
    'use strict';

    const STORE = {
        bookmarks: 'kwt.bookmarks.v1',
        learned: 'kwt.learned.v1',
        filter: 'kwt.filter.v1',
        view: 'kwt.view.v1',
        memorize: 'kwt.memorize.v1'
    };

    const SIDE_LABEL = { kr: '한국사', world: '세계사' };
    const VIEW_SHORT = { both: '동시', kr: '한국사', world: '세계사' };
    const VIEW_ORDER = ['both', 'kr', 'world'];
    const FILTER_LABEL = {
        all: '전체',
        suneung: '수능',
        gongmuwon: '공무원',
        core: '핵심빈출'
    };

    const state = {
        doc: null,
        events: [],
        eras: [],
        eraMap: new Map(),
        eventMap: new Map(),
        filter: 'all',
        view: 'both',
        query: '',
        memorize: false,
        bookmarkOnly: false,
        revealed: new Set(),
        bookmarks: new Set(readSet(STORE.bookmarks)),
        learned: new Set(readSet(STORE.learned)),
        rowPartners: new Map(),
        lastFocus: null,
        activeModalId: null
    };

    const el = {};

    /* ---------------- storage ---------------- */
    function readSet(key) {
        try {
            const raw = localStorage.getItem(key);
            if (!raw) return [];
            const arr = JSON.parse(raw);
            return Array.isArray(arr) ? arr.filter((x) => typeof x === 'string') : [];
        } catch (e) {
            return [];
        }
    }

    function writeSet(key, set) {
        try {
            localStorage.setItem(key, JSON.stringify(Array.from(set)));
        } catch (e) {
            /* 저장 공간이 없거나 사생활 보호 모드면 조용히 넘어간다. */
        }
    }

    function readString(key, fallback) {
        try {
            return localStorage.getItem(key) || fallback;
        } catch (e) {
            return fallback;
        }
    }

    function writeString(key, value) {
        try {
            localStorage.setItem(key, value);
        } catch (e) {
            /* noop */
        }
    }

    /* ---------------- helpers ---------------- */
    function esc(value) {
        return String(value == null ? '' : value)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function shortYear(ev) {
        if (ev.axisYear) return ev.axisYear;
        const y = ev.year;
        if (y < 0) return 'BC ' + Math.abs(y).toLocaleString('en-US');
        return String(y);
    }

    function tagHtml(ev) {
        const parts = [];
        if (ev.frequency === '핵심빈출') parts.push('<span class="tag tag-core">핵심빈출</span>');
        else if (ev.frequency === '기출') parts.push('<span class="tag tag-freq">기출</span>');
        (ev.examTags || []).forEach((t) => {
            parts.push('<span class="tag tag-exam">' + esc(t) + '</span>');
        });
        return parts.join('');
    }

    function eraOf(ev) {
        return state.eraMap.get(ev.era);
    }

    function countOf(predicate) {
        return state.events.filter(predicate).length;
    }

    function haystack(ev) {
        return [
            ev.title,
            ev.summary,
            ev.examPoint,
            ev.period,
            ev.displayYear,
            ev.axisYear,
            (ev.keywords || []).join(' '),
            (ev.people || []).join(' '),
            (ev.examTags || []).join(' '),
            ev.frequency
        ]
            .join(' ')
            .toLowerCase();
    }

    /* ---------------- filtering ---------------- */
    function matchesFilter(ev) {
        if (state.bookmarkOnly && !state.bookmarks.has(ev.id)) return false;
        if (state.filter === 'core' && ev.frequency !== '핵심빈출') return false;
        if ((state.filter === 'suneung' || state.filter === 'gongmuwon') && !(ev.examTags || []).includes(FILTER_LABEL[state.filter])) {
            return false;
        }
        return true;
    }

    function matchesQuery(ev) {
        if (!state.query) return true;
        const hay = haystack(ev);
        return state.query
            .split(/\s+/)
            .filter(Boolean)
            .every((token) => hay.includes(token));
    }

    /* ---------------- alignment ----------------
       두 시간축을 겹쳐 '같은 무렵'의 사건을 한 줄에 놓는다.
       단조 정렬을 유지하는 DP(시퀀스 정렬)로, 가까운 사건은 짝짓고
       먼 사건은 각자 줄을 차지하게 한다. 빈 줄은 연도 순서를 지켜야
       하므로, 한쪽만 내보내는 이동은 그 사건이 반대편보다 이르거나
       같은 때일 때만 허용한다. */
    function buildRows(krs, worlds) {
        krs = Array.isArray(krs) ? krs : [];
        worlds = Array.isArray(worlds) ? worlds : [];
        const n = krs.length;
        const m = worlds.length;
        if (!n) return worlds.map((w) => ({ kr: null, world: w }));
        if (!m) return krs.map((k) => ({ kr: k, world: null }));

        const GAP = 40;
        const MAX_GAP_YEARS = 80;
        const INF = 1e9;
        const dp = [];
        for (let i = 0; i <= n; i += 1) {
            const row = new Int32Array(m + 1);
            row.fill(INF);
            dp.push(row);
        }
        dp[0][0] = 0;

        for (let i = 0; i <= n; i += 1) {
            for (let j = 0; j <= m; j += 1) {
                const base = dp[i][j];
                if (base >= INF) continue;
                if (i < n && j < m) {
                    const d = Math.abs(krs[i].year - worlds[j].year);
                    if (d <= MAX_GAP_YEARS && base + d < dp[i + 1][j + 1]) dp[i + 1][j + 1] = base + d;
                }
                if (i < n && (j >= m || krs[i].year <= worlds[j].year) && base + GAP < dp[i + 1][j]) {
                    dp[i + 1][j] = base + GAP;
                }
                if (j < m && (i >= n || worlds[j].year <= krs[i].year) && base + GAP < dp[i][j + 1]) {
                    dp[i][j + 1] = base + GAP;
                }
            }
        }

        const rows = [];
        let i = n;
        let j = m;
        while (i > 0 || j > 0) {
            const cur = dp[i][j];
            if (i > 0 && j > 0) {
                const d = Math.abs(krs[i - 1].year - worlds[j - 1].year);
                if (d <= MAX_GAP_YEARS && cur === dp[i - 1][j - 1] + d) {
                    rows.push({ kr: krs[i - 1], world: worlds[j - 1] });
                    i -= 1;
                    j -= 1;
                    continue;
                }
            }
            if (i > 0 && cur === dp[i - 1][j] + GAP) {
                rows.push({ kr: krs[i - 1], world: null });
                i -= 1;
                continue;
            }
            rows.push({ kr: null, world: worlds[j - 1] });
            j -= 1;
        }
        return rows.reverse();
    }

    /* ---------------- rendering ---------------- */
    function render() {
        const timeline = el.timeline;
        const visible = (state.events || []).filter((ev) => matchesFilter(ev) && matchesQuery(ev));

        state.rowPartners = new Map();

        if (!visible.length) {
            timeline.innerHTML = '';
            el.empty.hidden = false;
            el.searchCount.textContent = '';
            updateIntroStats(0);
            return;
        }
        el.empty.hidden = true;

        const byEra = new Map();
        visible.forEach((ev) => {
            if (!byEra.has(ev.era)) byEra.set(ev.era, { kr: [], world: [] });
            const bucket = byEra.get(ev.era);
            // side 가 kr/world 가 아닌 사건은 칸이 없어 push 하다 죽는다 — 건넌다.
            if (bucket[ev.side]) bucket[ev.side].push(ev);
        });

        // era 목록에 없는 era id 를 가진 사건도 사라지지 않게 뒤에 붙인다.
        const eraList = state.eras.slice();
        byEra.forEach((bucket, id) => {
            if (state.eraMap.has(id)) return;
            const hasAny = bucket.kr.length || bucket.world.length;
            if (!hasAny) return;
            eraList.push({
                id: id,
                name: '기타 연대 (미분류)',
                range: '',
                summary: '연대 정보가 없는 사건입니다.',
                color: '#8a93a6',
                soft: '#e6e9ef',
                ink: '#39404f'
            });
        });

        const parts = [];
        eraList.forEach((era) => {
            const bucket = byEra.get(era.id);
            if (!bucket) return;
            const krs = state.view === 'world' ? [] : bucket.kr;
            const worlds = state.view === 'kr' ? [] : bucket.world;
            if (!krs.length && !worlds.length) return;

            const rows = buildRows(krs, worlds);
            const rowHtml = rows.map((row) => renderRow(row, era)).join('');

            parts.push(
                '<section class="era" id="era-' + era.id + '" data-era="' + era.id + '"' +
                ' style="--era:' + esc(era.color || '#8a93a6') + ';--era-soft:' + esc(era.soft || '#e6e9ef') + ';--era-ink:' + esc(era.ink || '#39404f') + '">' +
                '<header class="era-head">' +
                '<h2>' + esc(era.name) + '</h2>' +
                '<span class="era-range">' + esc(era.range) + '</span>' +
                '<p class="era-summary">' + esc(era.summary) + '</p>' +
                '<span class="era-counts" data-rows="' + rows.length + '">' +
                (krs.length ? '한국사 ' + krs.length : '') +
                (krs.length && worlds.length ? ' · ' : '') +
                (worlds.length ? '세계사 ' + worlds.length : '') +
                '</span>' +
                '</header>' +
                '<div class="era-body">' + rowHtml + '</div>' +
                '</section>'
            );
        });

        timeline.innerHTML = parts.join('');
        updateIntroStats(visible.length);
        observeEras();
    }

    function renderRow(row, era) {
        const kr = row.kr;
        const world = row.world;
        if (kr && world) {
            state.rowPartners.set(kr.id, [world]);
            state.rowPartners.set(world.id, [kr]);
        }

        const axisYear = kr ? shortYear(kr) : shortYear(world);
        const partnerYear = kr && world && Math.abs(kr.year - world.year) > 0 ? shortYear(world) : '';

        return (
            '<div class="row">' +
            '<div class="cell kr' + (kr ? '' : ' is-empty') + '">' + (kr ? cardHtml(kr, era) : '') + '</div>' +
            '<div class="axis">' +
            '<span class="axis-year">' + esc(axisYear) + '</span>' +
            '<span class="axis-dot"></span>' +
            (partnerYear ? '<span class="axis-year axis-year-world">' + esc(partnerYear) + '</span>' : '') +
            '</div>' +
            '<div class="cell world' + (world ? '' : ' is-empty') + '">' + (world ? cardHtml(world, era) : '') + '</div>' +
            '</div>'
        );
    }

    function cardHtml(ev, era) {
        const bookmarked = state.bookmarks.has(ev.id);
        const learned = state.learned.has(ev.id);
        const cls = [
            'card',
            ev.side === 'kr' ? 'card-kr' : 'card-world',
            bookmarked ? 'is-bookmarked' : '',
            learned ? 'is-learned' : '',
            state.revealed.has(ev.id) ? 'is-revealed' : ''
        ]
            .filter(Boolean)
            .join(' ');

        return (
            '<article class="' + cls + '" data-id="' + esc(ev.id) + '" data-side="' + esc(ev.side) + '"' +
            ' tabindex="0" role="button" aria-label="' + esc((SIDE_LABEL[ev.side] || '') + ' ' + ev.displayYear + ' ' + ev.title) + '">' +
            '<div class="card-top">' +
            '<span class="card-year maskable">' + esc(ev.displayYear) + '</span>' +
            '<span class="card-period">' + esc(ev.period || '') + '</span>' +
            '<span class="card-tools">' +
            '<button type="button" class="mini-btn learn' + (learned ? ' is-on' : '') + '" data-act="learn"' +
            ' aria-label="외운 사건으로 표시" aria-pressed="' + (learned ? 'true' : 'false') + '"' +
            ' title="외운 사건">' + (learned ? '✓' : '○') + '</button>' +
            '<button type="button" class="mini-btn star' + (bookmarked ? ' is-on' : '') + '" data-act="bookmark"' +
            ' aria-label="북마크" aria-pressed="' + (bookmarked ? 'true' : 'false') + '"' +
            ' title="북마크">' + (bookmarked ? '★' : '☆') + '</button>' +
            '</span>' +
            '</div>' +
            '<h3 class="card-title maskable">' + esc(ev.title) + '</h3>' +
            '<p class="card-summary">' + esc(ev.summary) + '</p>' +
            '<div class="card-tags">' + tagHtml(ev) + '</div>' +
            '</article>'
        );
    }

    function updateIntroStats(visibleCount) {
        if (!state.doc) return;
        const c = counts();
        el.introStats.textContent =
            '한국사 ' + c.kr + ' · 세계사 ' + c.world + ' · 수능 ' + c.suneung + ' · 공무원 ' + c.gongmuwon;
        if (state.query || state.filter !== 'all' || state.bookmarkOnly) {
            el.introStats.textContent = '지금 보이는 사건 ' + visibleCount + '건 · ' + el.introStats.textContent;
        }
        el.searchCount.textContent = state.query ? visibleCount + '건' : '';
    }

    let eraObserver = null;
    function observeEras() {
        if (!('IntersectionObserver' in window)) return;
        if (eraObserver) eraObserver.disconnect();
        const links = Array.from(el.eraBar.querySelectorAll('a'));
        const map = new Map(links.map((a) => [a.dataset.era, a]));
        eraObserver = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (!entry.isIntersecting) return;
                    const id = entry.target.dataset.era;
                    links.forEach((a) => a.classList.toggle('is-active', a.dataset.era === id));
                });
            },
            { rootMargin: '-45% 0px -50% 0px', threshold: 0 }
        );
        el.timeline.querySelectorAll('.era').forEach((sec) => eraObserver.observe(sec));
        if (!links.some((a) => a.classList.contains('is-active')) && links.length) {
            links[0].classList.add('is-active');
        }
        void map;
    }

    /* ---------------- card state ---------------- */
    function syncCard(ev) {
        const nodes = document.querySelectorAll('.card[data-id="' + cssEscape(ev.id) + '"]');
        nodes.forEach((node) => {
            node.classList.toggle('is-bookmarked', state.bookmarks.has(ev.id));
            node.classList.toggle('is-learned', state.learned.has(ev.id));
            if (state.revealed.has(ev.id)) node.classList.add('is-revealed');
            const star = node.querySelector('[data-act="bookmark"]');
            if (star) {
                star.textContent = state.bookmarks.has(ev.id) ? '★' : '☆';
                star.classList.toggle('is-on', state.bookmarks.has(ev.id));
                star.setAttribute('aria-pressed', state.bookmarks.has(ev.id) ? 'true' : 'false');
            }
            const learn = node.querySelector('[data-act="learn"]');
            if (learn) {
                learn.textContent = state.learned.has(ev.id) ? '✓' : '○';
                learn.classList.toggle('is-on', state.learned.has(ev.id));
                learn.setAttribute('aria-pressed', state.learned.has(ev.id) ? 'true' : 'false');
            }
        });
        updateBadges();
    }

    function cssEscape(value) {
        if (window.CSS && CSS.escape) return CSS.escape(value);
        return String(value).replace(/["\\]/g, '\\$&');
    }

    function updateBadges() {
        el.bookmarkCount.textContent = String(state.bookmarks.size);
        el.bookmarkCount.hidden = state.bookmarks.size === 0;
    }

    function toggleBookmark(ev) {
        if (!ev) return;
        if (state.bookmarks.has(ev.id)) state.bookmarks.delete(ev.id);
        else state.bookmarks.add(ev.id);
        writeSet(STORE.bookmarks, state.bookmarks);
        syncCard(ev);
        if (state.bookmarkOnly) render();
        if (state.activeModalId === ev.id) paintModalActions(ev);
    }

    function toggleLearned(ev) {
        if (!ev) return;
        if (state.learned.has(ev.id)) state.learned.delete(ev.id);
        else state.learned.add(ev.id);
        writeSet(STORE.learned, state.learned);
        syncCard(ev);
        if (state.activeModalId === ev.id) paintModalActions(ev);
    }

    /* ---------------- modal ---------------- */
    function partnerEvents(ev) {
        const paired = state.rowPartners.get(ev.id);
        if (paired && paired.length) return paired;
        // 같은 줄에 짝이 없으면 가까운 연도의 반대편 사건을 찾아 준다.
        const otherSide = ev.side === 'kr' ? 'world' : 'kr';
        let best = null;
        let bestDiff = Infinity;
        state.events.forEach((cand) => {
            if (cand.side !== otherSide) return;
            if (!matchesFilter(cand) || !matchesQuery(cand)) return;
            const diff = Math.abs(cand.year - ev.year);
            if (diff < bestDiff) {
                bestDiff = diff;
                best = cand;
            }
        });
        return best && bestDiff <= 120 ? [best] : [];
    }

    function openModal(id) {
        const ev = state.eventMap.get(id);
        if (!ev) return;
        const era = eraOf(ev);
        const partners = partnerEvents(ev);
        state.lastFocus = document.activeElement;
        state.activeModalId = id;

        const tags = tagHtml(ev);
        const keywords = (ev.keywords || [])
            .map((k) => '<span class="keyword">' + esc(k) + '</span>')
            .join('');

        const pairHtml = partners.length
            ? partners
                .map(
                    (p) =>
                        '<button type="button" class="pair-item ' + p.side + '" data-goto="' + esc(p.id) + '">' +
                        '<span class="pair-year">' + esc(p.displayYear) + '</span>' +
                        '<span class="pair-title">' + esc(p.title) + '</span>' +
                        '<span class="pair-flag">' + SIDE_LABEL[p.side] + '</span>' +
                        '</button>'
                )
                .join('')
            : '<p class="pair-empty">같은 시기의 반대편 사건이 없습니다. ‘한국사/세계사’ 보기를 바꾸면 더 넓게 볼 수 있습니다.</p>';

        el.modalBody.innerHTML =
            '<div class="modal-eyebrow">' +
            '<span class="modal-side ' + ev.side + '">' + SIDE_LABEL[ev.side] + '</span>' +
            '<span>' + esc(era ? era.name : '') + '</span>' +
            '<span>·</span><span>' + esc(ev.period || '') + '</span>' +
            '<span class="modal-year">' + esc(ev.displayYear) + '</span>' +
            '</div>' +
            '<h2 id="modal-title">' + esc(ev.title) + '</h2>' +
            '<div class="modal-tags">' + tags + '</div>' +
            '<p class="modal-summary">' + esc(ev.summary) + '</p>' +
            (ev.examPoint
                ? '<div class="modal-block exam"><h3>📌 출제 포인트</h3><p>' + esc(ev.examPoint) + '</p></div>'
                : '') +
            (keywords ? '<div class="modal-block"><h3>🔑 사료·키워드</h3><div class="modal-keywords">' + keywords + '</div></div>' : '') +
            '<div class="modal-block"><h3>↔ 동시대 연결</h3><div class="modal-pair">' + pairHtml + '</div></div>';

        el.modal.hidden = false;
        document.body.style.overflow = 'hidden';
        paintModalActions(ev);
        el.modalPanel.focus({ preventScroll: true });
    }

    function paintModalActions(ev) {
        const bookmarked = state.bookmarks.has(ev.id);
        el.modalBookmark.textContent = bookmarked ? '★ 북마크됨' : '☆ 북마크';
        el.modalBookmark.setAttribute('aria-pressed', bookmarked ? 'true' : 'false');
        const learned = state.learned.has(ev.id);
        el.modalLearn.textContent = learned ? '✓ 외운 사건' : '○ 외운 사건으로 표시';
        el.modalLearn.setAttribute('aria-pressed', learned ? 'true' : 'false');
    }

    function closeModal() {
        if (el.modal.hidden) return;
        el.modal.hidden = true;
        document.body.style.overflow = '';
        state.activeModalId = null;
        el.modalBody.innerHTML = '';
        if (state.lastFocus && typeof state.lastFocus.focus === 'function') {
            state.lastFocus.focus({ preventScroll: true });
        }
    }

    /* ---------------- events ---------------- */
    function bindEvents() {
        // 카드 클릭 / 키보드
        el.timeline.addEventListener('click', (event) => {
            const actionBtn = event.target.closest('[data-act]');
            const card = event.target.closest('.card');
            if (!card) return;
            const ev = state.eventMap.get(card.dataset.id);
            if (!ev) return;

            if (actionBtn) {
                event.stopPropagation();
                if (actionBtn.dataset.act === 'bookmark') toggleBookmark(ev);
                if (actionBtn.dataset.act === 'learn') toggleLearned(ev);
                return;
            }

            if (state.memorize && !state.revealed.has(ev.id)) {
                state.revealed.add(ev.id);
                card.classList.add('is-revealed');
                return;
            }
            openModal(ev.id);
        });

        el.timeline.addEventListener('keydown', (event) => {
            if (event.key !== 'Enter' && event.key !== ' ') return;
            const card = event.target.closest('.card');
            if (!card) return;
            event.preventDefault();
            card.click();
        });

        // 필터
        el.examFilters.addEventListener('click', (event) => {
            const btn = event.target.closest('[data-filter]');
            if (!btn) return;
            state.filter = btn.dataset.filter;
            writeString(STORE.filter, state.filter);
            paintChips();
            render();
        });

        el.viewModes.addEventListener('click', (event) => {
            const btn = event.target.closest('[data-view]');
            if (!btn) return;
            setView(btn.dataset.view);
        });

        el.viewCycle.addEventListener('click', () => {
            const next = VIEW_ORDER[(VIEW_ORDER.indexOf(state.view) + 1) % VIEW_ORDER.length];
            setView(next);
        });

        // 검색
        let searchTimer = null;
        el.searchInput.addEventListener('input', () => {
            const value = el.searchInput.value.trim();
            clearTimeout(searchTimer);
            searchTimer = setTimeout(() => {
                state.query = value.toLowerCase();
                render();
            }, 120);
        });

        el.searchInput.addEventListener('keydown', (event) => {
            if (event.key !== 'Enter') return;
            event.preventDefault();
            state.query = el.searchInput.value.trim().toLowerCase();
            render();
            const first = document.querySelector('.card');
            if (first) {
                first.scrollIntoView({ behavior: 'smooth', block: 'center' });
                first.classList.add('is-flash');
                setTimeout(() => first.classList.remove('is-flash'), 1400);
            }
        });

        // 암기 모드
        el.memorizeToggle.addEventListener('click', () => {
            state.memorize = !state.memorize;
            document.body.classList.toggle('memorize', state.memorize);
            el.memorizeToggle.setAttribute('aria-pressed', state.memorize ? 'true' : 'false');
            writeString(STORE.memorize, state.memorize ? '1' : '0');
            if (!state.memorize) {
                state.revealed.clear();
                document.querySelectorAll('.card.is-revealed').forEach((c) => c.classList.remove('is-revealed'));
            }
        });

        // 북마크만 보기
        el.bookmarkFilter.addEventListener('click', () => {
            state.bookmarkOnly = !state.bookmarkOnly;
            el.bookmarkFilter.setAttribute('aria-pressed', state.bookmarkOnly ? 'true' : 'false');
            render();
        });

        // 초기화
        el.resetFilters.addEventListener('click', () => {
            state.filter = 'all';
            state.view = 'both';
            state.query = '';
            state.bookmarkOnly = false;
            el.searchInput.value = '';
            el.bookmarkFilter.setAttribute('aria-pressed', 'false');
            paintChips();
            render();
        });

        // 모달
        el.modalClose.addEventListener('click', closeModal);
        el.modal.addEventListener('click', (event) => {
            if (event.target.dataset.close) closeModal();
        });
        el.modalBody.addEventListener('click', (event) => {
            const go = event.target.closest('[data-goto]');
            if (go) openModal(go.dataset.goto);
        });
        el.modalLearn.addEventListener('click', () => {
            const ev = state.eventMap.get(state.activeModalId);
            if (ev) toggleLearned(ev);
        });
        el.modalBookmark.addEventListener('click', () => {
            const ev = state.eventMap.get(state.activeModalId);
            if (ev) toggleBookmark(ev);
        });

        document.addEventListener('keydown', (event) => {
            if (event.key === 'Escape') closeModal();
            if (event.key === 'Tab' && !el.modal.hidden) {
                const focusables = el.modal.querySelectorAll('button, [href], input, [tabindex]:not([tabindex="-1"])');
                if (!focusables.length) return;
                const first = focusables[0];
                const last = focusables[focusables.length - 1];
                if (event.shiftKey && document.activeElement === first) {
                    event.preventDefault();
                    last.focus();
                } else if (!event.shiftKey && document.activeElement === last) {
                    event.preventDefault();
                    first.focus();
                }
            }
        });

        // 시대 바로가기 — 부드럽게 이동
        el.eraBar.addEventListener('click', (event) => {
            const link = event.target.closest('a[data-era]');
            if (!link) return;
            const target = document.getElementById('era-' + link.dataset.era);
            if (!target) return;
            event.preventDefault();
            target.scrollIntoView({ behavior: 'smooth', block: 'start' });
            history.replaceState(null, '', '#' + target.id);
        });
    }

    function setView(view) {
        if (!VIEW_ORDER.includes(view)) return;
        state.view = view;
        writeString(STORE.view, state.view);
        paintChips();
        render();
    }

    function paintChips() {
        el.examFilters.querySelectorAll('[data-filter]').forEach((btn) => {
            const on = btn.dataset.filter === state.filter;
            btn.classList.toggle('is-on', on);
            btn.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        el.viewModes.querySelectorAll('[data-view]').forEach((btn) => {
            const on = btn.dataset.view === state.view;
            btn.classList.toggle('is-on', on);
            btn.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        if (el.viewCycle) {
            el.viewCycleLabel.textContent = VIEW_SHORT[state.view];
            el.viewCycle.setAttribute('aria-label', '보기 방식 바꾸기: ' + VIEW_SHORT[state.view]);
        }
    }

    function paintCounts() {
        const c = counts();
        const values = { all: c.events, suneung: c.suneung, gongmuwon: c.gongmuwon, core: c.core };
        el.examFilters.querySelectorAll('[data-count]').forEach((node) => {
            const key = node.dataset.count;
            node.textContent = String(values[key] || 0);
        });
    }

    /* data/timeline.json 의 counts 가 없거나 일부만 와도 화면이 죽지 않도록
       실제 사건 목록에서 다시 센다. 파일에 적힌 값이 있으면 그 값을 우선한다. */
    function counts() {
        const events = state.events || [];
        const computed = {
            events: events.length,
            kr: events.filter((ev) => ev.side === 'kr').length,
            world: events.filter((ev) => ev.side === 'world').length,
            suneung: events.filter((ev) => (ev.examTags || []).includes(FILTER_LABEL.suneung)).length,
            gongmuwon: events.filter((ev) => (ev.examTags || []).includes(FILTER_LABEL.gongmuwon)).length,
            core: events.filter((ev) => ev.frequency === FILTER_LABEL.core).length
        };
        const given = (state.doc && state.doc.counts) || {};
        const out = {};
        Object.keys(computed).forEach((key) => {
            const value = Number(given[key]);
            out[key] = Number.isFinite(value) ? value : computed[key];
        });
        return out;
    }

    function restorePrefs() {
        const filter = readString(STORE.filter, 'all');
        if (['all', 'suneung', 'gongmuwon', 'core'].includes(filter)) state.filter = filter;
        const view = readString(STORE.view, 'both');
        if (['both', 'kr', 'world'].includes(view)) state.view = view;
        state.memorize = readString(STORE.memorize, '0') === '1';
        document.body.classList.toggle('memorize', state.memorize);
        el.memorizeToggle.setAttribute('aria-pressed', state.memorize ? 'true' : 'false');
        paintChips();
        updateBadges();
    }

    /* ---------------- 앱 설치 ----------------
       설치 안내는 브라우저에 맡긴다. beforeinstallprompt 를 가로채 preventDefault() 를
       부르면 안드로이드 크롬의 기본 '앱 설치' 안내가 뜨지 않으므로, 이 이벤트에는
       손대지 않는다(별도 설치 버튼도 두지 않는다). */

    /* ---------------- boot ---------------- */
    function cacheEls() {
        el.timeline = document.getElementById('timeline');
        el.empty = document.getElementById('empty-state');
        el.searchInput = document.getElementById('search-input');
        el.searchCount = document.getElementById('search-count');
        el.examFilters = document.getElementById('exam-filters');
        el.viewModes = document.getElementById('view-modes');
        el.viewCycle = document.getElementById('view-cycle');
        el.viewCycleLabel = document.getElementById('view-cycle-label');
        el.memorizeToggle = document.getElementById('memorize-toggle');
        el.bookmarkFilter = document.getElementById('bookmark-filter');
        el.bookmarkCount = document.getElementById('bookmark-count');
        el.eraBar = document.getElementById('era-bar');
        el.introStats = document.getElementById('intro-stats');
        el.resetFilters = document.getElementById('reset-filters');
        el.modal = document.getElementById('modal');
        el.modalBody = document.getElementById('modal-body');
        el.modalClose = document.getElementById('modal-close');
        el.modalPanel = document.querySelector('.modal-panel');
        el.modalLearn = document.getElementById('modal-learn');
        el.modalBookmark = document.getElementById('modal-bookmark');
    }

    async function boot() {
        cacheEls();
        bindEvents();
        try {
            const res = await fetch('data/timeline.json', { cache: 'no-cache' });
            if (!res.ok) throw new Error('HTTP ' + res.status);
            const doc = await res.json();
            state.doc = doc;
            // 데이터 일부가 빠져도 앱 전체가 죽지 않도록 기본값을 둔다.
            state.events = (doc.events || []).slice().sort((a, b) => a.year - b.year || a.seq - b.seq);
            state.eras = (doc.eras || []).slice().sort((a, b) => a.order - b.order);
            state.eras.forEach((era) => state.eraMap.set(era.id, era));
            state.events.forEach((ev) => state.eventMap.set(ev.id, ev));
            paintCounts();
            restorePrefs();
            render();
            document.documentElement.dataset.ready = 'true';
        } catch (error) {
            el.timeline.innerHTML =
                '<div class="empty"><p class="empty-title">연대기를 불러오지 못했습니다.</p>' +
                '<p class="empty-sub">네트워크 연결을 확인한 뒤 새로 고침해 주세요.</p></div>';
            console.error('[k-world-timeline]', error);
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }

    // 테스트에서 핵심 정렬 함수를 직접 검사할 수 있도록 노출한다(읽기 전용 훅).
    window.__KWT_BUILD_ROWS__ = buildRows;

    if ('serviceWorker' in navigator && location.protocol === 'https:') {
        window.addEventListener('load', () => {
            navigator.serviceWorker.register('sw.js').catch(() => {});
        });
    }
})();
