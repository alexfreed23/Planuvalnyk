/* Мова інтерфейсу: українська (типово) або англійська. Ключ — англійський текст.
   t('Due {date}', {date}) — підстановка; plural(n, 'задача', 'задачі', 'задач') — форми числа.
   Статичний текст сторінки — атрибути data-i18n / data-i18n-title / data-i18n-ph. */
'use strict';

const LANG = (localStorage.getItem('planuvalnyk.lang') || 'uk') === 'en' ? 'en' : 'uk';
const LOCALE = LANG === 'uk' ? 'uk-UA' : 'en-GB';

const UK = {
  // ── сторінка ──
  'Planuvalnyk – Tasks & Notes': 'Planuvalnyk — завдання й нотатки',
  'Toggle theme': 'Світла / темна тема',
  'Search all collections (Ctrl+K)': 'Пошук у всіх колекціях (Ctrl+K)',
  'Search & filters': 'Пошук і фільтри',
  'Due today': 'На сьогодні',
  'Collections': 'Колекції',
  'Show archived': 'Показати архів',
  'New collection': 'Нова колекція',
  'Import from Markdown': 'Імпорт з Markdown',
  'Welcome to Planuvalnyk': 'Вітаємо в Planuvalnyk',
  'Create your first collection of tasks or notes to get started.': 'Створіть першу колекцію завдань чи нотаток, щоб почати.',
  'Search tasks and notes in all collections…': 'Пошук завдань і нотаток у всіх колекціях…',
  'Close (Esc)': 'Закрити (Esc)',
  'Close': 'Закрити',
  'All': 'Усі',
  'Open': 'Відкриті',
  'Today': 'Сьогодні',
  'Overdue': 'Прострочені',
  'No date': 'Без дати',
  'Done': 'Виконані',
  'Archive collection': 'Перенести колекцію в архів',
  'Archive': 'В архів',
  'Delete collection': 'Видалити колекцію',
  'Export to Markdown': 'Експорт у Markdown (.md)',
  'Print or save as PDF': 'Друк або збереження в PDF',
  'Name': 'Назва',
  'e.g. Shopping list': 'наприклад, Покупки',
  'Type': 'Тип',
  'Tasks': 'Завдання',
  'Notes': 'Нотатки',
  'Mixed': 'Змішана',
  'Icon': 'Іконка',
  'Accent': 'Колір',
  'Cancel': 'Скасувати',
  'Create collection': 'Створити колекцію',
  'Format item': 'Оформлення',
  'Font family': 'Шрифт',
  'Inter (default)': 'Inter (типовий)',
  'Crimson Pro (serif)': 'Crimson Pro (із засічками)',
  'Fraunces (display)': 'Fraunces (заголовковий)',
  'Weight': 'Товщина',
  'Light': 'Тонкий',
  'Regular': 'Звичайний',
  'Medium': 'Середній',
  'Bold': 'Жирний',
  'Size': 'Розмір',
  'Style': 'Накреслення',
  'Normal': 'Пряме',
  'Italic': 'Курсив',
  'Text color': 'Колір тексту',
  'Background': 'Тло',
  'Left tag': 'Смужка ліворуч',
  'Apply': 'Застосувати',
  'Move to collection': 'Перенести в колекцію',
  'Select a destination:': 'Оберіть, куди перенести:',
  'Preview': 'Перегляд',
  'Confirm': 'Підтвердження',
  'Delete': 'Видалити',
  'Language: Ukrainian / English': 'Мова: українська / англійська',

  // ── дати ──
  'Tomorrow': 'Завтра',
  'Today {time}': 'Сьогодні {time}',
  'Overdue · {date}': 'Прострочено · {date}',
  'Overdue + Today': 'Прострочені й на сьогодні',

  // ── бічна панель і колекції ──
  'Could not load collections': 'Не вдалося завантажити колекції',
  'Archived': 'Архів',
  'No archived collections': 'В архіві порожньо',
  'No collections yet': 'Колекцій ще немає',
  'Empty': 'Порожня',
  '(Untitled)': '(без назви)',
  'Untitled': 'Без назви',
  'Task list': 'Список завдань',
  'Mixed (tasks + notes)': 'Змішана (завдання й нотатки)',
  '📦 Archived': '📦 В архіві',
  'Unarchive': 'З архіву',
  '+ Task': '+ Завдання',
  '# Heading': '# Заголовок',
  '+ Note': '+ Нотатка',
  'Show in search →': 'Показати в пошуку →',

  // ── елементи ──
  'Could not load items': 'Не вдалося завантажити елементи',
  'No items yet — use the buttons above to add tasks or notes.': 'Тут поки порожньо — додайте завдання чи нотатку кнопками вище.',
  "Can't nest the task there": 'Сюди вкласти задачу не можна',
  'Could not change nesting': 'Не вдалося змінити вкладення',
  'No task above to nest under': 'Вище немає задачі, під яку можна вкласти',
  'Heading…': 'Заголовок…',
  'Note title…': 'Назва нотатки…',
  'New task…': 'Нове завдання…',
  'Note content…': 'Текст нотатки…',
  'Description…': 'Опис…',
  'Add subtask': 'Додати підзадачу',
  'Format': 'Оформлення',
  'Move to…': 'Перенести…',
  'Attach file': 'Прикріпити файл',
  'Record audio': 'Записати аудіо',
  'Show subtasks': 'Показати підзадачі',
  'Hide subtasks': 'Сховати підзадачі',
  'Add date': 'Дата',
  'Change due date': 'Змінити дату',
  'Set due date': 'Призначити дату',
  'Remove due date': 'Прибрати дату',
  'Completed · {when}': 'Виконано · {when}',
  'Due {date}': 'Термін: {date}',
  'Due date removed': 'Дату прибрано',
  'Could not update date': 'Не вдалося змінити дату',
  'Uploaded: {name}': 'Завантажено: {name}',
  'Failed: {name}': 'Не вдалося: {name}',
  'Attachment removed': 'Вкладення видалено',
  'Could not delete attachment': 'Не вдалося видалити вкладення',
  'No preview available for this file type.': 'Для цього типу файлу перегляду немає.',
  '⬇ Download': '⬇ Завантажити',
  '🔴 Recording… click mic to stop': '🔴 Запис… натисніть мікрофон, щоб зупинити',
  'Recording saved': 'Запис збережено',
  'Could not save recording': 'Не вдалося зберегти запис',
  'Microphone access denied': 'Немає доступу до мікрофона',
  'Could not create subtask': 'Не вдалося створити підзадачу',
  'Could not create item': 'Не вдалося створити елемент',
  'Complete subtasks too?': 'Виконати й підзадачі?',
  'Complete all': 'Виконати всі',
  'Could not save change': 'Не вдалося зберегти зміну',
  'Delete item?': 'Видалити елемент?',
  'This action cannot be undone.': 'Цю дію не можна скасувати.',
  'Item deleted': 'Елемент видалено',
  'Could not delete': 'Не вдалося видалити',
  'No compatible collections': 'Немає відповідних колекцій',
  'Moved to "{title}"': 'Перенесено в «{title}»',
  'collection': 'колекцію',
  'Could not move item': 'Не вдалося перенести',

  // ── дії з колекцією ──
  'Delete collection?': 'Видалити колекцію?',
  '"{title}" and all its items will be permanently deleted.': '«{title}» і всі її елементи буде видалено назавжди.',
  'Collection deleted': 'Колекцію видалено',
  'Archived "{title}"': '«{title}» перенесено в архів',
  'Unarchived "{title}"': '«{title}» повернуто з архіву',
  'Could not archive: {msg}': 'Не вдалося перенести в архів: {msg}',
  'Could not rename': 'Не вдалося перейменувати',
  'Collection created': 'Колекцію створено',
  'Could not create collection': 'Не вдалося створити колекцію',
  'Imported "{title}": {n}': 'Імпортовано «{title}»: {n}',
  'Could not import: {msg}': 'Не вдалося імпортувати: {msg}',
  'Nothing to import: no tasks, headings or notes found': 'Нема що імпортувати: у файлі немає задач, заголовків чи нотаток',

  // ── оформлення ──
  'None': 'Немає',
  'Default': 'Типовий',
  'Style applied': 'Оформлення застосовано',
  'Could not save style': 'Не вдалося зберегти оформлення',

  // ── теги ──
  'Show everything tagged #{tag}': 'Показати все з тегом #{tag}',
  'Remove tag': 'Прибрати тег',
  'tag…': 'тег…',
  'Add tag': 'Додати тег',
  'Tag': 'Тег',
  'Too many tags (20 at most)': 'Забагато тегів (щонайбільше 20)',
  'Could not save tags': 'Не вдалося зберегти теги',

  // ── пошук ──
  'No tags yet — add one with the tag button on any task or note.': 'Тегів ще немає — додайте кнопкою «Тег» на будь-якому завданні чи нотатці.',
  'Search failed': 'Пошук не вдався',
  'open tasks': 'відкриті завдання',
  'tasks due today': 'завдання на сьогодні',
  'overdue tasks': 'прострочені завдання',
  'tasks without a date': 'завдання без дати',
  'done tasks': 'виконані завдання',
  'tasks due today or overdue': 'на сьогодні й прострочені',
  ' (showing first {n})': ' (показано перші {n})',
  'Nothing found. Try other words, another filter or remove the tag.': 'Нічого не знайдено. Спробуйте інші слова, інший фільтр або приберіть тег.',
  'Nothing here yet.': 'Тут поки нічого немає.',
};

function t(key, vars) {
  let s = LANG === 'uk' && Object.prototype.hasOwnProperty.call(UK, key) ? UK[key] : key;
  if (vars) s = s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m));
  return s;
}

/** Українські форми числа: 1 задача, 2 задачі, 5 задач. */
function plural(n, one, few, many) {
  const a = Math.abs(n) % 100, b = a % 10;
  if (a > 10 && a < 20) return many;
  if (b === 1) return one;
  if (b >= 2 && b <= 4) return few;
  return many;
}

/** Тексти з числами, які в двох мовах будуються по-різному. */
const TX = {
  openSubtasks: n => LANG === 'uk'
    ? `${n} ${plural(n, 'підзадачу', 'підзадачі', 'підзадач')} ще не виконано. Задачу можна закрити лише тоді, коли виконано всі підзадачі. Позначити ${n === 1 ? 'її' : 'їх усі'} виконаними?`
    : `${n} subtask${n === 1 ? ' is' : 's are'} not done yet. A task can be completed only when all its subtasks are done. Mark ${n === 1 ? 'it' : 'them all'} as done?`,
  deleteWithSubtasks: n => LANG === 'uk'
    ? `Задачу і ${n} ${plural(n, 'підзадачу', 'підзадачі', 'підзадач')} буде видалено. Цю дію не можна скасувати.`
    : `The task and its ${n} subtask${n === 1 ? '' : 's'} will be deleted. This action cannot be undone.`,
  found: n => LANG === 'uk' ? `Знайдено: ${n}` : `${n} found`,
  items: n => LANG === 'uk' ? `${n} ${plural(n, 'елемент', 'елементи', 'елементів')}` : `${n} item${n === 1 ? '' : 's'}`,
};

function applyI18n(root = document) {
  document.documentElement.lang = LANG;
  for (const el of root.querySelectorAll('[data-i18n]')) el.textContent = t(el.dataset.i18n);
  for (const el of root.querySelectorAll('[data-i18n-title]')) el.title = t(el.dataset.i18nTitle);
  for (const el of root.querySelectorAll('[data-i18n-ph]')) el.placeholder = t(el.dataset.i18nPh);
  for (const el of root.querySelectorAll('[data-i18n-aria]')) el.setAttribute('aria-label', t(el.dataset.i18nAria));
  if (document.title) document.title = t('Planuvalnyk – Tasks & Notes');
}

function setLang(lang) {
  localStorage.setItem('planuvalnyk.lang', lang);
  location.reload();
}
