// Функция для обновления даты и дня недели
function updateDate() {
    const now = new Date();
    const options = { year: 'numeric', month: 'long', day: 'numeric' };
    const dateString = now.toLocaleDateString('ru-RU', options);
    const dayString = now.toLocaleDateString('ru-RU', { weekday: 'long' });

    const dateEl = document.querySelector('.date');
    const dayEl = document.querySelector('.day');
    if (dateEl) {
        dateEl.textContent = dateString;
    }
    if (dayEl) {
        dayEl.textContent = dayString.charAt(0).toUpperCase() + dayString.slice(1);
    }
}

// Интерактивное выделение пар (клик и клавиатура)
function selectLesson(lesson) {
    document.querySelectorAll('.lesson').forEach(l => {
        l.classList.remove('active');
    });
    lesson.classList.add('active');

    const key = lesson.getAttribute('data-key');
    if (key) {
        localStorage.setItem('selectedLessonKey', key);
    }
}

function setupLessonInteractions() {
    document.querySelectorAll('.lesson').forEach(lesson => {
        lesson.addEventListener('click', () => selectLesson(lesson));
        lesson.addEventListener('keydown', e => {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                selectLesson(lesson);
            }
        });
    });
}

// Фильтр дней недели
function setupDayFilter() {
    const tabs = document.querySelectorAll('.day-chip');
    const blocks = document.querySelectorAll('.day-block');
    if (!tabs.length || !blocks.length) {
        return;
    }

    tabs.forEach(tab => {
        tab.addEventListener('click', () => {
            const targetDay = tab.getAttribute('data-day');

            tabs.forEach(t => {
                const selected = t === tab;
                t.classList.toggle('is-selected', selected);
                t.setAttribute('aria-selected', selected ? 'true' : 'false');
            });

            blocks.forEach(block => {
                const blockDay = block.getAttribute('data-day-block');
                block.hidden = targetDay !== 'all' && blockDay !== targetDay;
            });
        });
    });
}

// Переключение цветовой схемы Wayfind (platform / night)
function toggleTheme() {
    const currentTheme = document.documentElement.getAttribute('data-theme');
    const newTheme = currentTheme === 'dark' ? 'light' : 'dark';

    document.documentElement.setAttribute('data-theme', newTheme);
    localStorage.setItem('theme', newTheme);
    updateThemeButtonText();
}

function updateThemeButtonText() {
    const themeToggle = document.getElementById('theme-toggle');
    if (!themeToggle) {
        return;
    }
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    const label = themeToggle.querySelector('.theme-label');
    const moon = themeToggle.querySelector('.icon-moon');
    const sun = themeToggle.querySelector('.icon-sun');
    if (label) {
        label.textContent = isDark ? 'Светлая' : 'Тёмная';
    }
    if (moon) {
        moon.hidden = isDark;
    }
    if (sun) {
        sun.hidden = !isDark;
    }
    themeToggle.setAttribute('aria-pressed', isDark ? 'true' : 'false');
}

function setupThemeToggle() {
    const themeToggle = document.getElementById('theme-toggle');
    if (themeToggle) {
        themeToggle.addEventListener('click', toggleTheme);
    }
}

// Восстанавливаем настройки из localStorage
function restoreSettings() {
    const savedTheme = localStorage.getItem('theme');
    if (savedTheme) {
        document.documentElement.setAttribute('data-theme', savedTheme);
    } else if (window.matchMedia('(prefers-color-scheme: dark)').matches) {
        document.documentElement.setAttribute('data-theme', 'dark');
    }

    updateThemeButtonText();

    const selectedKey = localStorage.getItem('selectedLessonKey');
    if (selectedKey) {
        document.querySelectorAll('.lesson').forEach(lesson => {
            if (lesson.getAttribute('data-key') === selectedKey) {
                lesson.classList.add('active');
            }
        });
    }
}

document.addEventListener('DOMContentLoaded', function() {
    updateDate();
    setupLessonInteractions();
    setupDayFilter();
    setupThemeToggle();
    restoreSettings();

    setInterval(updateDate, 60000);

    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', e => {
        if (!localStorage.getItem('theme')) {
            document.documentElement.setAttribute('data-theme', e.matches ? 'dark' : 'light');
            updateThemeButtonText();
        }
    });
});
