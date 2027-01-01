(function () {
    const THEME_KEY = 'theme';
    const GROUP_KEY = 'selectedGroup';
    const LESSON_KEY = 'selectedLessonKey';

    let payload = null;
    let selectedDay = 'all';

    function escapeHtml(value) {
        return String(value || '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function formatDDMMYYYY(date) {
        const dd = String(date.getDate()).padStart(2, '0');
        const mm = String(date.getMonth() + 1).padStart(2, '0');
        const yyyy = date.getFullYear();
        return `${dd}.${mm}.${yyyy}`;
    }

    function parseDDMMYYYY(str) {
        const parts = String(str || '').trim().split('.');
        if (parts.length !== 3) return null;
        const d = Number(parts[0]);
        const m = Number(parts[1]) - 1;
        const y = Number(parts[2]);
        if (!d || !y || m < 0 || m > 11) return null;
        return new Date(y, m, d);
    }

    function updateThemeUI() {
        const btn = document.getElementById('theme-toggle');
        if (!btn) return;
        const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
        const moon = btn.querySelector('.icon-moon');
        const sun = btn.querySelector('.icon-sun');
        if (moon) moon.hidden = isDark;
        if (sun) sun.hidden = !isDark;
        btn.setAttribute('aria-pressed', isDark ? 'true' : 'false');
    }

    function initTheme() {
        const saved = localStorage.getItem(THEME_KEY);
        if (saved) {
            document.documentElement.setAttribute('data-theme', saved);
        } else if (window.matchMedia('(prefers-color-scheme: dark)').matches) {
            document.documentElement.setAttribute('data-theme', 'dark');
        }
        updateThemeUI();

        const btn = document.getElementById('theme-toggle');
        if (btn) {
            btn.addEventListener('click', () => {
                const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
                document.documentElement.setAttribute('data-theme', next);
                localStorage.setItem(THEME_KEY, next);
                updateThemeUI();
            });
        }

        window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', e => {
            if (!localStorage.getItem(THEME_KEY)) {
                document.documentElement.setAttribute('data-theme', e.matches ? 'dark' : 'light');
                updateThemeUI();
            }
        });
    }

    function bindLessonSelection(root) {
        const savedKey = localStorage.getItem(LESSON_KEY);
        root.querySelectorAll('.lesson').forEach(el => {
            if (savedKey && el.getAttribute('data-key') === savedKey) {
                el.classList.add('active');
            }
            const pick = () => {
                document.querySelectorAll('.lesson').forEach(l => l.classList.remove('active'));
                el.classList.add('active');
                const key = el.getAttribute('data-key');
                if (key) localStorage.setItem(LESSON_KEY, key);
            };
            el.addEventListener('click', pick);
            el.addEventListener('keydown', e => {
                if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    pick();
                }
            });
        });
    }

    function renderLessonList(container, lessons, prefix) {
        if (!lessons || !lessons.length) {
            container.innerHTML = '<p class="empty-line">Нет пар, выходной день.</p>';
            return;
        }
        const rows = lessons.map((lesson, idx) => {
            const key = `${prefix}-${idx + 1}-${lesson.time || ''}-${lesson.subject || ''}`;
            const room = lesson.classroom ? `<span class="lesson-room">ауд. ${escapeHtml(lesson.classroom)}</span>` : '';
            const teacher = lesson.teacher ? `<span class="lesson-teacher">${escapeHtml(lesson.teacher)}</span>` : '';
            return `
                <div class="lesson lesson-row" tabindex="0" data-key="${escapeHtml(key)}">
                    <span class="lesson-time">${escapeHtml(lesson.time)}</span>
                    <div class="lesson-main">
                        <span class="lesson-subject">${escapeHtml(lesson.subject)}</span>
                        ${teacher}
                    </div>
                    ${room}
                </div>
            `;
        }).join('');
        container.innerHTML = `<div class="lesson-list">${rows}</div>`;
    }

    function renderDayFilter(days) {
        const strip = document.getElementById('day-strip');
        if (!strip) return;
        const buttons = [
            `<button type="button" class="day-chip${selectedDay === 'all' ? ' is-selected' : ''}" role="tab" aria-selected="${selectedDay === 'all'}" data-day="all">Все дни</button>`,
            ...days.map(day => {
                const isSel = selectedDay === day.date;
                return `<button type="button" class="day-chip${isSel ? ' is-selected' : ''}" role="tab" aria-selected="${isSel}" data-day="${escapeHtml(day.date)}">${escapeHtml(day.day_of_week)}</button>`;
            })
        ];
        strip.innerHTML = buttons.join('');

        strip.querySelectorAll('.day-chip').forEach(btn => {
            btn.addEventListener('click', () => {
                selectedDay = btn.getAttribute('data-day');
                strip.querySelectorAll('.day-chip').forEach(b => {
                    const sel = b === btn;
                    b.classList.toggle('is-selected', sel);
                    b.setAttribute('aria-selected', sel ? 'true' : 'false');
                });
                document.querySelectorAll('.day-block').forEach(block => {
                    block.hidden = selectedDay !== 'all' && block.getAttribute('data-day-block') !== selectedDay;
                });
            });
        });
    }

    function renderSchedule(group) {
        const schedule = payload.schedules[group];
        if (!schedule) return;

        document.title = `Расписание занятий, группа ${group}`;

        const now = new Date();
        const tomorrow = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
        const todayStr = formatDDMMYYYY(now);
        const tomorrowStr = formatDDMMYYYY(tomorrow);
        const weekday = now.toLocaleDateString('ru-RU', { weekday: 'long' });
        const dateLong = now.toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' });
        const range = schedule.week_range ? ` (${schedule.week_range})` : '';
        document.getElementById('site-meta').textContent = `${dateLong}, ${weekday.charAt(0).toUpperCase() + weekday.slice(1)}${range}`;

        const sortedDays = [...(schedule.days || [])].sort((a, b) => {
            const da = parseDDMMYYYY(a.date);
            const db = parseDDMMYYYY(b.date);
            return (da ? da.getTime() : Infinity) - (db ? db.getTime() : Infinity);
        });

        const todayDay = sortedDays.find(d => d.date === todayStr);
        const tomorrowDay = sortedDays.find(d => d.date === tomorrowStr);
        const todayLessons = todayDay ? todayDay.lessons : [];
        const tomorrowLessons = tomorrowDay ? tomorrowDay.lessons : [];

        document.getElementById('today-title').textContent = `Пары сегодня (${todayStr})`;
        document.getElementById('today-count').textContent = `${todayLessons.length} пар`;
        document.getElementById('tomorrow-title').textContent = `Пары завтра (${tomorrowStr})`;
        document.getElementById('tomorrow-count').textContent = `${tomorrowLessons.length} пар`;

        renderLessonList(document.getElementById('today-body'), todayLessons, 'today');
        renderLessonList(document.getElementById('tomorrow-body'), tomorrowLessons, 'tomorrow');

        if (selectedDay !== 'all' && !sortedDays.some(d => d.date === selectedDay)) {
            selectedDay = 'all';
        }
        renderDayFilter(sortedDays);

        const weekContainer = document.getElementById('week-days');
        if (!sortedDays.length) {
            weekContainer.innerHTML = '<p class="empty-line">Информация о расписании на неделю отсутствует.</p>';
        } else {
            weekContainer.innerHTML = sortedDays.map(day => {
                const hiddenAttr = selectedDay !== 'all' && selectedDay !== day.date ? ' hidden' : '';
                const body = day.lessons && day.lessons.length
                    ? `<table class="week-table">
                        <thead>
                            <tr>
                                <th class="col-time">Время</th>
                                <th class="col-subject">Дисциплина</th>
                                <th class="col-teacher">Преподаватель</th>
                                <th class="col-room">Ауд.</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${day.lessons.map((lesson, idx) => {
                                const key = `${day.date}-${idx + 1}-${lesson.time || ''}-${lesson.subject || ''}`;
                                return `<tr class="lesson" tabindex="0" data-key="${escapeHtml(key)}">
                                    <td class="col-time">${escapeHtml(lesson.time)}</td>
                                    <td class="col-subject">${escapeHtml(lesson.subject)}</td>
                                    <td class="col-teacher">${escapeHtml(lesson.teacher)}</td>
                                    <td class="col-room">${escapeHtml(lesson.classroom || '—')}</td>
                                </tr>`;
                            }).join('')}
                        </tbody>
                    </table>`
                    : '<p class="empty-line">Нет пар в этот день.</p>';

                return `<div class="sheet day-block" data-day-block="${escapeHtml(day.date)}"${hiddenAttr}>
                    <div class="day-block-head">
                        <h3 class="day-block-title">${escapeHtml(day.day_of_week)}</h3>
                        <span class="day-block-date">${escapeHtml(day.date)}</span>
                    </div>
                    ${body}
                </div>`;
            }).join('');
        }

        bindLessonSelection(document.getElementById('app-main'));
    }

    function showError(message) {
        const box = document.getElementById('error-box');
        if (!box) return;
        box.textContent = message;
        box.hidden = false;
    }

    function resolveInitialGroup() {
        const params = new URLSearchParams(window.location.search);
        const fromUrl = (params.get('group') || '').trim();
        if (fromUrl && payload.schedules[fromUrl]) return fromUrl;

        const saved = localStorage.getItem(GROUP_KEY);
        if (saved && payload.schedules[saved]) return saved;

        return payload.default_group || payload.groups[0];
    }

    async function boot() {
        initTheme();

        const yearEl = document.getElementById('footer-year');
        if (yearEl) yearEl.textContent = `Расписание занятий © ${new Date().getFullYear()}`;

        try {
            const res = await fetch('./data/schedule.json', { cache: 'no-store' });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            payload = await res.json();

            const select = document.getElementById('group-select');
            const initial = resolveInitialGroup();

            select.innerHTML = payload.groups.map(grp =>
                `<option value="${escapeHtml(grp)}"${grp === initial ? ' selected' : ''}>Гр. ${escapeHtml(grp)}</option>`
            ).join('');
            select.disabled = false;

            select.addEventListener('change', () => {
                const chosen = select.value;
                localStorage.setItem(GROUP_KEY, chosen);
                const url = new URL(window.location.href);
                url.searchParams.set('group', chosen);
                window.history.replaceState({}, '', url);
                renderSchedule(chosen);
            });

            if (payload.updated_at) {
                const updated = new Date(payload.updated_at);
                const formatted = updated.toLocaleString('ru-RU', {
                    day: '2-digit',
                    month: '2-digit',
                    hour: '2-digit',
                    minute: '2-digit'
                });
                const updatedEl = document.getElementById('footer-updated');
                if (updatedEl) updatedEl.textContent = `Обновлено ${formatted}`;
            }

            renderSchedule(initial);
        } catch (err) {
            console.error(err);
            showError('Не удалось загрузить данные расписания. Попробуйте обновить страницу позже.');
            document.getElementById('today-body').innerHTML = '';
            document.getElementById('tomorrow-body').innerHTML = '';
            document.getElementById('week-days').innerHTML = '';
        }
    }

    document.addEventListener('DOMContentLoaded', boot);
})();
