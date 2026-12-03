/* WAVE03 presentation candidate. Not imported by production shells.
 * State inputs are display instructions, never authentication/role authority.
 * No transport, SDK, device credentials, persistence or automatic transitions.
 */
const states = Object.freeze({
  'first-device': {title:'Подтверждение нового устройства',
    message:'Для первого входа на этом устройстве потребуется отдельное подтверждение. Продолжайте, только если вы сами начали подключение.',
    action:['confirm','Продолжить подтверждение'], cancel:true},
  loading: {title:'Подготовка подтверждения',
    message:'Дождитесь результата проверки. Повторное действие не требуется.', busy:true, cancel:true},
  waiting: {title:'Ожидание подтверждения',
    message:'Подтвердите только своё подключение согласованным способом. Ожидание само по себе не предоставляет доступ.', busy:true, cancel:true},
  'verified-return': {title:'Вернитесь в приложение',
    message:'Можно вернуться к нужной панели. Вход и текущие права она проверит отдельно.',
    action:['return','Вернуться к панели']},
  expired: {title:'Время подтверждения истекло',
    message:'Это подтверждение больше нельзя использовать. Вернитесь к началу подключения; повторная отправка автоматически не выполняется.'},
  cancelled: {title:'Подключение остановлено',
    message:'Вы вышли из подтверждения. Это сообщение не подтверждает отзыв ранее выданного доступа или завершение серверной отмены.'},
  denied: {title:'Подключение недоступно',
    message:'Продолжить подключение не удалось. Не повторяйте подтверждение чужого запроса. Проверьте доступ установленным способом.'},
  unsupported: {title:'Подтверждение недоступно в этом клиенте',
    message:'Безопасно продолжить здесь нельзя. Вернитесь назад; упрощённый вход или обход проверки не предлагается.'},
  'lost-device': {title:'Устройство потеряно или недоступно',
    message:'Для восстановления нужен отдельный проверяемый процесс. Он не должен автоматически возвращать доступ потерянному устройству.',
    action:['recover','Перейти к восстановлению']},
  recovery: {title:'Восстановление доступа',
    message:'Восстановление потребует отдельного подтверждения. Не передавайте секреты и не подтверждайте запрос, который вы не начинали.',
    action:['confirm-recovery','Продолжить восстановление'], cancel:true},
  error: {title:'Результат проверки неизвестен',
    message:'Не удалось получить подтверждённый результат. Вернитесь назад для сверки; повторная отправка автоматически не выполняется.'},
});
export const enrollmentStates = Object.freeze(Object.keys(states));

/** Caller supplies presentation only, then handles intent outside this module.
 * render(sameState) preserves the intent latch; only a different explicit state
 * unlocks another action. back() is an adapter hook, not a Telegram SDK binding.
 */
export function createEnrollmentView({container, scope, onIntent = () => {}}) {
  if (!container?.ownerDocument || !['user','admin'].includes(scope) || typeof onIntent !== 'function') {
    throw new TypeError('Enrollment presentation requires a container, user/admin scope and intent handler');
  }
  const doc = container.ownerDocument;
  const opener = doc.activeElement;
  const panel = doc.createElement('section');
  panel.className = 'card';
  panel.setAttribute('aria-label',scope === 'admin' ? 'Подключение административной панели' : 'Подключение личного приложения');
  let current, generation = 0, continued = false, leaving = false, destroyed = false;
  let heading, status;
  container.append(panel);
  function emit(intent, ticket = generation) {
    const exit = intent === 'back' || intent === 'cancel';
    if (destroyed || leaving || (!exit && continued) || current === undefined || ticket !== generation) return;
    if (exit) leaving = true; else continued = true;
    for (const button of panel.querySelectorAll('button')) {
      button.disabled = leaving || !['back','cancel'].includes(button.dataset.intent);
    }
    status.textContent = intent === 'cancel'
      ? 'Запрошена отмена. Серверный результат не подтверждён.'
      : intent === 'back' ? 'Запрошен возврат. Вход не подтверждён.'
      : 'Действие передано приложению. Результат ещё не подтверждён.';
    heading.focus({preventScroll:true});
    try { onIntent(Object.freeze({intent, state:current, scope})); }
    catch { status.textContent = 'Результат действия неизвестен. Автоматического повтора нет.'; }
  }
  const back = () => emit('back');
  panel.addEventListener('keydown',event => {
    if (event.key !== 'Escape' || event.defaultPrevented) return;
    event.preventDefault();event.stopPropagation();
    emit(states[current]?.cancel ? 'cancel' : 'back');
  });
  return Object.freeze({
    render(state) {
      if (destroyed) return;
      const next = typeof state === 'string' && Object.hasOwn(states,state) ? state : 'unsupported';
      if (next === current) return;
      current = next;generation++;continued = false;leaving = false;
      const model = states[current], ticket = generation;
      const label = doc.createElement('p');label.className = 'eyebrow';
      label.textContent = scope === 'admin' ? 'Административная панель' : 'Личное приложение';
      heading = doc.createElement('h2');heading.tabIndex = -1;heading.textContent = model.title;
      const message = doc.createElement('p');message.textContent = model.message;
      const boundary = doc.createElement('p');boundary.className = 'muted';
      boundary.textContent = scope === 'admin'
        ? 'Подключение устройства не назначает ADMIN. Текущие права проверяет сервер. Ежедневный вход на подключённом устройстве — одним нажатием reply-кнопки «Админ панель».'
        : 'Подключение устройства не заменяет проверку доступа. Ежедневный вход на подключённом устройстве — одним нажатием reply-кнопки «Приложение».';
      status = doc.createElement('p');status.className = 'notice';status.setAttribute('role','status');status.setAttribute('aria-live','polite');status.setAttribute('aria-atomic','true');
      status.textContent = model.busy ? 'Ожидание результата. Вход не подтверждён.' : 'Вход и права проверяются отдельно.';
      const progress = doc.createElement('div');progress.setAttribute('aria-busy',String(!!model.busy));progress.append(message);
      const actions = doc.createElement('div');actions.className = 'actions';
      function button(text, intent, primary = false) {
        const node = doc.createElement('button');node.type = 'button';node.textContent = text;node.dataset.intent = intent;
        if (primary) node.className = 'primary';
        node.addEventListener('click',() => emit(intent,ticket));actions.append(node);
      }
      button('Назад','back');
      if (model.cancel) button('Отменить подключение','cancel');
      if (model.action) button(model.action[1],model.action[0],true);
      panel.replaceChildren(label,heading,progress,boundary,status,actions);
      heading.focus({preventScroll:true});
    },
    back,
    destroy() {
      if (destroyed) return;
      const restore = panel.contains(doc.activeElement);
      destroyed = true;generation++;panel.remove();
      if (restore && opener?.isConnected) opener.focus({preventScroll:true});
    },
  });
}
