/* R1-24: User Account Summary (U20), Wallet History (U24), Operation Detail (U25),
 * Profile Metadata (U26), Unavailable Screen (U35), Information / Legal / Help (U36-U38),
 * plus FlowBridgeArt & USER-UI-REDESIGN-01 Home (01), Info (05), Account (06) presentation.
 */
'use strict';
(() => {
  const ACCOUNT_DENIED_CODES = new Set([
    'AUTH_REQUIRED',
    'SESSION_EXPIRED',
    'ADMISSION_DENIED',
    'ADMISSION_REVOKED',
    'CONSENT_REQUIRED',
  ]);

  const KIND_LABELS = {
    paid: 'Пополнение',
    payment: 'Пополнение',
    topup: 'Пополнение',
    manual_credit: 'Ручное промо-начисление',
    referral_reward: 'Реферальное вознаграждение',
    referral_topup_reward: 'Реферальное вознаграждение (V2)',
    referral_reversal: 'Реферальное сторно',
    referral_topup_reversal: 'Реферальное сторно (V2)',
    referral_debt_repay: 'Погашение реферального долга',
    referral_topup_debt_repay: 'Погашение реферального долга (V2)',
    demo_grant: 'Демо-грант',
    task_reserve: 'Резерв задания',
    task_capture: 'Списание задания',
    task_release: 'Возврат резерва',
    task_refund: 'Возврат по заданию',
  };

  const LEGAL_TITLES = {
    terms: 'Пользовательское соглашение',
    privacy: 'Политика конфиденциальности',
  };

  const UNAVAILABLE_MESSAGES = {
    ADMISSION_DENIED: 'Доступ к этой операции временно ограничен.',
    ADMISSION_REVOKED: 'Допуск к аккаунту отозван. Проверьте статус в боте.',
    CONSENT_REQUIRED: 'Необходимо ознакомиться с актуальными документами и принять согласие.',
    SESSION_EXPIRED: 'Сессия истекла. Откройте приложение заново из Telegram.',
    AUTH_REQUIRED: 'Требуется вход через бота Telegram.',
    STUDIO_DISABLED: 'Студия временно отключена администратором.',
    MODEL_DISABLED: 'Выбранная модель временно отключена.',
    GATEWAY_DISABLED: 'Способ пополнения временно отключён.',
    DISPATCH_UNAVAILABLE: 'Отправка задания сейчас недоступна. Повторное подтверждение не выполнялось.',
    DISPATCH_UNCERTAIN: 'Исход запуска уточняется сервером. Не повторяйте операцию автоматически.',
    REPORT_BANNED: 'Создание новых обращений временно ограничено.',
    WORKSHOP_UNAVAILABLE: 'Мастерская монтажа ещё не реализована на текущем этапе (FUNCTIONAL_TEST).',
    LINKS_UNAVAILABLE: 'Внешние ссылки раздела «Полезные ссылки» пока не настроены на сервере.',
  };

  const HERO_SLIDES = [
    {
      title: 'Флоу Брич — личная карманная студия',
      subtitle: 'Ваш помощник в творчестве на каждый день!',
    },
    {
      title: 'Воплощай идеи в жизнь',
      subtitle: 'Превращай свои истории в яркое видео.',
    },
    {
      title: 'Твой звук. Твои правила.',
      subtitle: 'Озвучивай идеи и создавай свою музыку.',
    },
  ];

  const DEFAULT_UNIT = 'darkflow_token';
  const HISTORY_PAGE_SIZE = 10;

  /* ---------------- Shared Vector Art Kit (MASTER 00) ---------------- */
  let artUid = 0;

  function makeSvgNode(viewBox, innerXml, className) {
    const uid = 'fb' + (++artUid);
    const normalized = innerXml.replace(/__ID__/g, uid);
    const wrapped = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${viewBox}" fill="none">${normalized}</svg>`;
    let svg = null;
    if (typeof DOMParser === 'function') {
      const doc = new DOMParser().parseFromString(wrapped, 'image/svg+xml');
      if (doc && doc.documentElement && doc.documentElement.nodeName === 'svg') {
        svg = document.importNode(doc.documentElement, true);
      }
    }
    if (!svg) {
      svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', viewBox);
    }
    svg.setAttribute('aria-hidden', 'true');
    if (className) svg.setAttribute('class', className);
    return svg;
  }

  const ART_TEMPLATES = {
    photo3d: {
      vb: '0 0 180 140',
      body: `
        <defs>
          <radialGradient id="__ID__bg" cx="50%" cy="50%" r="52%">
            <stop offset="0%" stop-color="#8A63FF" stop-opacity="0.48"/>
            <stop offset="100%" stop-color="#6946D3" stop-opacity="0"/>
          </radialGradient>
          <linearGradient id="__ID__card1" x1="20" y1="26" x2="150" y2="120" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stop-color="#7B55EA" stop-opacity="0.72"/>
            <stop offset="100%" stop-color="#29245A" stop-opacity="0.9"/>
          </linearGradient>
          <linearGradient id="__ID__card2" x1="40" y1="20" x2="145" y2="115" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stop-color="#B093FF" stop-opacity="0.86"/>
            <stop offset="100%" stop-color="#483096" stop-opacity="0.92"/>
          </linearGradient>
        </defs>
        <ellipse cx="92" cy="74" rx="74" ry="52" fill="url(#__ID__bg)"/>
        <rect x="46" y="18" width="96" height="78" rx="14" transform="rotate(8 94 57)" fill="url(#__ID__card1)" stroke="#9B7CFF" stroke-opacity="0.55" stroke-width="1.5"/>
        <rect x="28" y="34" width="98" height="80" rx="15" transform="rotate(-7 77 74)" fill="url(#__ID__card2)" stroke="#E3D7FF" stroke-opacity="0.75" stroke-width="1.6"/>
        <circle cx="96" cy="56" r="9" fill="#F5F3FC" fill-opacity="0.88"/>
        <path d="M40 96L64 67L82 84L96 71L116 96Z" fill="#21184B" fill-opacity="0.68" stroke="#E3D7FF" stroke-opacity="0.65" stroke-width="1.2"/>
        <path d="M35 20L39 30L49 34L39 38L35 48L31 38L21 34L31 30Z" fill="#EFE9FF" stroke="#B093FF" stroke-width="1.2"/>
      `,
    },
    video3d: {
      vb: '0 0 180 140',
      body: `
        <defs>
          <radialGradient id="__ID__bg" cx="50%" cy="50%" r="52%">
            <stop offset="0%" stop-color="#8A63FF" stop-opacity="0.5"/>
            <stop offset="100%" stop-color="#6946D3" stop-opacity="0"/>
          </radialGradient>
          <linearGradient id="__ID__slate" x1="36" y1="40" x2="144" y2="124" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stop-color="#9A78FF" stop-opacity="0.86"/>
            <stop offset="100%" stop-color="#38257A" stop-opacity="0.95"/>
          </linearGradient>
        </defs>
        <ellipse cx="90" cy="74" rx="76" ry="52" fill="url(#__ID__bg)"/>
        <path d="M20 78C36 62 56 64 72 78C90 94 128 94 160 68" stroke="#A486FF" stroke-opacity="0.5" stroke-width="10" stroke-linecap="round"/>
        <rect x="42" y="46" width="96" height="72" rx="14" fill="url(#__ID__slate)" stroke="#E3D7FF" stroke-opacity="0.72" stroke-width="1.6"/>
        <path d="M42 46L138 46L132 24L38 30Z" transform="rotate(-8 88 38)" fill="#5837B8" stroke="#E3D7FF" stroke-opacity="0.75" stroke-width="1.5"/>
        <path d="M56 30L67 44M78 28L89 42M100 26L111 40" stroke="#F5F3FC" stroke-opacity="0.82" stroke-width="4" stroke-linecap="round"/>
        <polygon points="81,68 81,98 108,83" fill="#F5F3FC" fill-opacity="0.92"/>
      `,
    },
    speech3d: {
      vb: '0 0 180 140',
      body: `
        <defs>
          <radialGradient id="__ID__bg" cx="50%" cy="50%" r="52%">
            <stop offset="0%" stop-color="#8A63FF" stop-opacity="0.5"/>
            <stop offset="100%" stop-color="#6946D3" stop-opacity="0"/>
          </radialGradient>
          <linearGradient id="__ID__mic" x1="70" y1="22" x2="112" y2="96" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stop-color="#C9B6FF"/>
            <stop offset="100%" stop-color="#5836B6"/>
          </linearGradient>
        </defs>
        <ellipse cx="90" cy="72" rx="76" ry="52" fill="url(#__ID__bg)"/>
        <g stroke="#B79BFF" stroke-width="5" stroke-linecap="round">
          <line x1="26" y1="62" x2="26" y2="78"/><line x1="38" y1="50" x2="38" y2="90"/><line x1="50" y1="42" x2="50" y2="98"/>
          <line x1="130" y1="42" x2="130" y2="98"/><line x1="142" y1="50" x2="142" y2="90"/><line x1="154" y1="62" x2="154" y2="78"/>
        </g>
        <rect x="68" y="22" width="44" height="68" rx="22" fill="url(#__ID__mic)" stroke="#F5F3FC" stroke-opacity="0.78" stroke-width="1.6"/>
        <line x1="78" y1="42" x2="102" y2="42" stroke="#2D1A69" stroke-opacity="0.55" stroke-width="3" stroke-linecap="round"/>
        <line x1="78" y1="54" x2="102" y2="54" stroke="#2D1A69" stroke-opacity="0.55" stroke-width="3" stroke-linecap="round"/>
        <path d="M56 66C56 88 71 102 90 102C109 102 124 88 124 66" stroke="#E3D7FF" stroke-width="4" stroke-linecap="round"/>
        <line x1="90" y1="102" x2="90" y2="120" stroke="#E3D7FF" stroke-width="4" stroke-linecap="round"/>
        <line x1="68" y1="120" x2="112" y2="120" stroke="#E3D7FF" stroke-width="4" stroke-linecap="round"/>
      `,
    },
    music3d: {
      vb: '0 0 180 140',
      body: `
        <defs>
          <radialGradient id="__ID__bg" cx="50%" cy="50%" r="52%">
            <stop offset="0%" stop-color="#8A63FF" stop-opacity="0.5"/>
            <stop offset="100%" stop-color="#6946D3" stop-opacity="0"/>
          </radialGradient>
          <linearGradient id="__ID__hp" x1="40" y1="22" x2="140" y2="118" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stop-color="#C4B0FF"/>
            <stop offset="100%" stop-color="#4A2CA6"/>
          </linearGradient>
        </defs>
        <ellipse cx="90" cy="72" rx="76" ry="52" fill="url(#__ID__bg)"/>
        <path d="M24 82C46 58 64 102 84 68C104 34 118 104 156 76" stroke="#DDD6FE" stroke-opacity="0.82" stroke-width="3.2" stroke-linecap="round"/>
        <path d="M44 74V66C44 40 64 22 90 22C116 22 136 40 136 66V74" stroke="url(#__ID__hp)" stroke-width="11" stroke-linecap="round"/>
        <rect x="30" y="64" width="26" height="48" rx="13" fill="url(#__ID__hp)" stroke="#F5F3FC" stroke-opacity="0.72" stroke-width="1.5"/>
        <rect x="124" y="64" width="26" height="48" rx="13" fill="url(#__ID__hp)" stroke="#F5F3FC" stroke-opacity="0.72" stroke-width="1.5"/>
      `,
    },
    coins3d: {
      vb: '0 0 160 124',
      body: `
        <defs>
          <radialGradient id="__ID__bg" cx="50%" cy="50%" r="52%">
            <stop offset="0%" stop-color="#8E6AFF" stop-opacity="0.52"/>
            <stop offset="100%" stop-color="#6946D3" stop-opacity="0"/>
          </radialGradient>
          <linearGradient id="__ID__c" x1="25" y1="18" x2="130" y2="108" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stop-color="#C9B5FF"/>
            <stop offset="55%" stop-color="#7A52EB"/>
            <stop offset="100%" stop-color="#352078"/>
          </linearGradient>
        </defs>
        <ellipse cx="82" cy="68" rx="68" ry="44" fill="url(#__ID__bg)"/>
        <ellipse cx="102" cy="90" rx="34" ry="15" fill="#422896" stroke="#C4B5FD" stroke-width="1.4"/>
        <ellipse cx="102" cy="76" rx="34" ry="15" fill="#5938BC" stroke="#DDD6FE" stroke-width="1.4"/>
        <ellipse cx="102" cy="62" rx="34" ry="15" fill="#704BE0" stroke="#EDE9FE" stroke-width="1.4"/>
        <ellipse cx="102" cy="48" rx="34" ry="15" fill="#8D69FF" stroke="#F5F3FC" stroke-width="1.5"/>
        <circle cx="58" cy="72" r="34" fill="url(#__ID__c)" stroke="#F5F3FC" stroke-opacity="0.85" stroke-width="2"/>
        <circle cx="58" cy="72" r="25" stroke="#EDE9FE" stroke-opacity="0.45" stroke-width="1.4"/>
        <path d="M40 66C46 58 56 58 63 64C70 70 76 68 80 62" stroke="#F5F3FC" stroke-width="4.5" stroke-linecap="round"/>
        <path d="M38 79C44 71 54 71 61 77C68 83 74 81 78 75" stroke="#EDE9FE" stroke-opacity="0.88" stroke-width="4.5" stroke-linecap="round"/>
      `,
    },
    workshop3d: {
      vb: '0 0 180 120',
      body: `
        <defs>
          <linearGradient id="__ID__w" x1="20" y1="20" x2="155" y2="105" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stop-color="#9A78FF" stop-opacity="0.82"/>
            <stop offset="100%" stop-color="#352473" stop-opacity="0.95"/>
          </linearGradient>
        </defs>
        <rect x="24" y="28" width="110" height="72" rx="14" fill="url(#__ID__w)" stroke="#E3D7FF" stroke-opacity="0.7" stroke-width="1.5"/>
        <rect x="34" y="72" width="22" height="14" rx="4" fill="#B79BFF" fill-opacity="0.55"/>
        <rect x="60" y="72" width="28" height="14" rx="4" fill="#DDD6FE" fill-opacity="0.72"/>
        <rect x="92" y="72" width="28" height="14" rx="4" fill="#B79BFF" fill-opacity="0.55"/>
        <line x1="78" y1="62" x2="78" y2="96" stroke="#F5F3FC" stroke-width="2.5" stroke-linecap="round"/>
        <circle cx="78" cy="62" r="4" fill="#F5F3FC"/>
        <polygon points="62,42 62,60 80,51" fill="#F5F3FC"/>
        <rect x="114" y="42" width="42" height="42" rx="11" fill="#6946D3" stroke="#F5F3FC" stroke-opacity="0.8" stroke-width="1.5"/>
        <circle cx="127" cy="70" r="4.5" stroke="#F5F3FC" stroke-width="2"/>
        <circle cx="143" cy="70" r="4.5" stroke="#F5F3FC" stroke-width="2"/>
        <path d="M129 66L144 50M141 66L126 50" stroke="#F5F3FC" stroke-width="2" stroke-linecap="round"/>
      `,
    },
    infoBanner: {
      vb: '0 0 240 130',
      body: `
        <defs>
          <linearGradient id="__ID__sky" x1="0" y1="0" x2="240" y2="130" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stop-color="#3C1E78"/>
            <stop offset="100%" stop-color="#171934"/>
          </linearGradient>
          <radialGradient id="__ID__sun" cx="55%" cy="48%" r="44%">
            <stop offset="0%" stop-color="#F59E0B" stop-opacity="0.9"/>
            <stop offset="48%" stop-color="#A855F7" stop-opacity="0.72"/>
            <stop offset="100%" stop-color="#6946D3" stop-opacity="0"/>
          </radialGradient>
        </defs>
        <rect width="240" height="130" rx="14" fill="url(#__ID__sky)"/>
        <circle cx="136" cy="64" r="56" fill="url(#__ID__sun)"/>
        <path d="M136 96V24H152V96M156 96V42H172V96M178 96V30H194V96M198 96V54H212V96" fill="#1F1949" stroke="#C4B5FD" stroke-opacity="0.45" stroke-width="1.2"/>
        <path d="M0 96H240V130H0Z" fill="#12142B"/>
        <ellipse cx="64" cy="72" rx="22" ry="6" fill="#C4B5FD" stroke="#F5F3FC" stroke-width="1.2"/>
        <ellipse cx="64" cy="69" rx="10" ry="4" fill="#8A63FF"/>
      `,
    },
    waveAccent: {
      vb: '0 0 120 34',
      body: `
        <defs>
          <linearGradient id="__ID__g" x1="0" y1="17" x2="120" y2="17" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stop-color="#6946D3" stop-opacity="0"/>
            <stop offset="55%" stop-color="#A486FF" stop-opacity="0.95"/>
            <stop offset="100%" stop-color="#EDE9FE" stop-opacity="0.9"/>
          </linearGradient>
        </defs>
        <path d="M4 26C32 26 48 10 78 14C96 16 106 8 117 6" stroke="url(#__ID__g)" stroke-width="3" stroke-linecap="round"/>
        <path d="M22 30C46 28 62 18 92 20C106 21 112 16 118 14" stroke="#8267CE" stroke-opacity="0.45" stroke-width="1.6" stroke-linecap="round"/>
      `,
    },
    waveform: {
      vb: '0 0 220 48',
      body: `
        <g stroke="#A486FF" stroke-width="4" stroke-linecap="round">
          <line x1="14" y1="20" x2="14" y2="28"/><line x1="26" y1="14" x2="26" y2="34"/>
          <line x1="38" y1="10" x2="38" y2="38"/><line x1="50" y1="16" x2="50" y2="32"/>
          <line x1="62" y1="6" x2="62" y2="42"/><line x1="74" y1="14" x2="74" y2="34"/>
          <line x1="86" y1="18" x2="86" y2="30"/><line x1="98" y1="10" x2="98" y2="38"/>
          <line x1="122" y1="12" x2="122" y2="36"/><line x1="134" y1="6" x2="134" y2="42"/>
          <line x1="146" y1="15" x2="146" y2="33"/><line x1="158" y1="9" x2="158" y2="39"/>
          <line x1="170" y1="16" x2="170" y2="32"/><line x1="182" y1="12" x2="182" y2="36"/>
          <line x1="194" y1="18" x2="194" y2="30"/><line x1="206" y1="21" x2="206" y2="27"/>
        </g>
      `,
    },
  };

  function artSvg(name, className) {
    const spec = ART_TEMPLATES[name] || ART_TEMPLATES.photo3d;
    const isNum = typeof className === 'number' && Number.isFinite(className);
    const svg = makeSvgNode(spec.vb, spec.body, isNum ? undefined : className);
    if (isNum) {
      const parts = String(spec.vb).trim().split(/\s+/).map(Number);
      const vbW = parts[2] || 100;
      const vbH = parts[3] || 100;
      const h = Math.max(16, Math.round((className * vbH) / vbW));
      svg.setAttribute('width', String(className));
      svg.setAttribute('height', String(h));
    }
    return svg;
  }

  function decorateStaticShell() {
    for (const host of document.querySelectorAll('.fb-wave-accent')) {
      if (!host.childElementCount) host.replaceChildren(artSvg('waveAccent'));
    }
    // Existing artwork remains provisional until approved MASTER assets arrive.
    for (const host of document.querySelectorAll('.fb-wave-accent, #fb-home-hero-art')) {
      host.dataset.artwork = 'provisional';
    }
    const heroArt = el('fb-home-hero-art');
    if (heroArt && !heroArt.childElementCount) {
      heroArt.replaceChildren(artSvg('photo3d'));
    }
  }

  window.FlowBridgeArt = {
    svg: artSvg,
    makeSvgNode,
    decorateStaticShell,
  };

  /* ---------------- Core State ---------------- */
  let cfg = {
    request: null,
    getToken: null,
    isAuthenticated: null,
    navigate: null,
    selectPanel: null,
    offerConsent: null,
    clearAccess: null,
    applyTheme: null,
    getTheme: null,
    showError: null,
    syncHeaderBalance: null,
    refreshTopup: null,
  };

  let accessSeq = 0;
  let accountSeq = 0;
  let recentSeq = 0;
  let accountHistSeq = 0;
  let historySeq = 0;
  let detailSeq = 0;
  let legalSeq = 0;
  let helpSeq = 0;

  let lastWallet = null;
  let walletFailed = false;
  let lastProfile = null;
  let profileFailed = false;
  let currentTheme = 'dark';
  let localThemeMode = 'dark'; // 'system' resolves once locally; API stores only dark/light
  let themePending = false;
  let themeFeedback = '';
  let themeSaveFailed = false;
  let heroSlideIndex = 0;
  let recentProjects = [];

  let historyState = createInitialHistoryState();
  let currentDetailId = null;
  let currentLegalKind = 'terms';
  let legalSource = 'information';
  let unavailableState = null;

  function createInitialHistoryState() {
    return {
      mode: '',
      kind: '',
      cursor: null,
      cursorStack: [],
      items: [],
      nextCursor: null,
      hasMore: false,
      loaded: false,
    };
  }

  const el = id => document.getElementById(id);

  function node(tag, text, className) {
    const elNode = document.createElement(tag);
    if (text !== undefined && text !== null) elNode.textContent = String(text);
    if (className) elNode.className = className;
    return elNode;
  }

  function readToken() {
    if (typeof cfg.getToken === 'function') return cfg.getToken();
    const h = window.__r122UserHost;
    if (h && typeof h.getToken === 'function') return h.getToken();
    try {
      const saved = JSON.parse(sessionStorage.getItem('miniapp.user.session') || 'null');
      return saved?.token || null;
    } catch {
      return null;
    }
  }

  function isAuthed() {
    if (typeof cfg.isAuthenticated === 'function') return cfg.isAuthenticated();
    const h = window.__r122UserHost;
    if (h && typeof h.isAuthenticated === 'function') return h.isAuthenticated();
    return Boolean(readToken());
  }

  function safeErrorCode(error) {
    const raw = error?.code ? String(error.code).trim() : '';
    if (raw && /^[A-Z0-9_.:-]+$/i.test(raw)) return raw;
    if (error?.status) return `HTTP_${error.status}`;
    if (error?.networkError) return 'NETWORK_ERROR';
    return 'OPERATION_UNAVAILABLE';
  }

  function formatSignedValue(raw) {
    if (raw === null || raw === undefined || raw === '') return null;
    const str = String(raw).trim();
    if (/^[+-]?\d+$/.test(str)) {
      if (str.startsWith('+') || str.startsWith('-')) return str;
      try {
        const val = BigInt(str);
        return val > 0n ? `+${str}` : str;
      } catch {
        return str;
      }
    }
    return str;
  }

  function formatKindLabel(kind) {
    if (!kind) return 'Операция';
    if (KIND_LABELS[kind]) return `${KIND_LABELS[kind]} (${kind})`;
    if (String(kind).startsWith('task_')) return `Операция задания (${kind})`;
    return String(kind);
  }

  function formatTimestamp(ts) {
    if (!ts) return '';
    const d = new Date(ts);
    if (Number.isNaN(d.getTime())) return String(ts);
    return d.toLocaleString('ru-RU');
  }

  function formatRelativeStamp(ts) {
    if (!ts) return '';
    const d = new Date(ts);
    if (Number.isNaN(d.getTime())) return String(ts);
    const now = new Date();
    const sameDay = (a, b) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
    const yesterday = new Date(now);
    yesterday.setDate(now.getDate() - 1);
    const hhmm = d.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
    if (sameDay(d, now)) return `Сегодня, ${hhmm}`;
    if (sameDay(d, yesterday)) return `Вчера, ${hhmm}`;
    return d.toLocaleDateString('ru-RU', { day: '2-digit', month: 'short' }) + `, ${hhmm}`;
  }

  async function apiFetchJson(path, { allowPublic = false } = {}) {
    if (!allowPublic && !isAuthed()) {
      throw Object.assign(Error('Откройте приложение заново из Telegram.'), { status: 401, code: 'AUTH_REQUIRED' });
    }
    const seqAtStart = accessSeq;
    const tok = readToken();
    const headers = {
      'X-Contract-Version': 'r1',
      'X-Request-ID': (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function')
        ? crypto.randomUUID()
        : String(Date.now()),
      ...(!allowPublic && tok ? { Authorization: 'Bearer ' + tok } : {}),
    };
    let response;
    try {
      response = await fetch(path, { method: 'GET', headers });
    } catch (error) {
      if (!(error instanceof TypeError)) throw error;
      throw Object.assign(Error('Нет связи с сервером. Проверьте подключение.'), { networkError: true, code: 'NETWORK_ERROR' });
    }
    if (!allowPublic && seqAtStart !== accessSeq) {
      throw Object.assign(Error('Сессия сброшена.'), { status: 401, code: 'SESSION_EXPIRED' });
    }
    const raw = await response.text();
    if (!allowPublic && seqAtStart !== accessSeq) {
      throw Object.assign(Error('Сессия сброшена.'), { status: 401, code: 'SESSION_EXPIRED' });
    }
    let body = null;
    if (raw) {
      try { body = JSON.parse(raw); } catch { body = null; }
    }
    if (response.status === 428) {
      let docs = body?.data ?? body;
      if (!docs?.documents) {
        const res = await fetch('/api/v1/legal');
        if (!res.ok) throw Error('Актуальные документы недоступны.');
        const val = await res.json();
        docs = val.data ?? val;
      }
      const offer = cfg.offerConsent || window.__r122UserHost?.offerConsent;
      offer?.(docs);
      throw Object.assign(Error('Прочитайте документы и подтвердите согласие.'), { status: 428, code: 'CONSENT_REQUIRED', documents: docs });
    }
    const code = body?.error?.code ?? body?.code ?? (raw && /^[A-Z0-9_]+$/.test(raw.trim()) ? raw.trim() : undefined);
    if (!allowPublic && (response.status === 401 || (response.status === 403 && ACCOUNT_DENIED_CODES.has(code)))) {
      const err = Object.assign(Error(response.status === 401
        ? 'Откройте приложение заново из Telegram.'
        : 'Откройте бот и проверьте доступ к аккаунту.'), { status: response.status, code: code || (response.status === 401 ? 'AUTH_REQUIRED' : 'ADMISSION_DENIED') });
      const clearFn = cfg.clearAccess || window.__r122UserHost?.clearAccess;
      clearFn?.(err);
      throw err;
    }
    if (!response.ok) {
      const msg = body?.error?.message ?? body?.message ?? 'Не удалось загрузить';
      throw Object.assign(Error(msg), { status: response.status, code: code || `HTTP_${response.status}` });
    }
    return body?.data ?? body;
  }

  function syncHeaderWalletDisplay() {
    const span = el('fb-header-balance');
    if (!span) return;
    if (!isAuthed()) {
      span.textContent = '—';
      return;
    }
    if (walletFailed || !lastWallet || lastWallet.available === undefined || lastWallet.available === null) {
      span.textContent = 'н/д';
      return;
    }
    const val = String(lastWallet.available);
    const unit = lastWallet.unit || DEFAULT_UNIT;
    span.textContent = `${val} ${lastWallet.mode === 'demo' ? 'DEMO' : unit === DEFAULT_UNIT ? 'ток.' : unit === 'RUB' ? '₽' : unit}`;
  }

  function formatDebtText(wallet, unit) {
    if (!wallet || typeof wallet !== 'object') return null;
    const hasPay = wallet.payment_debt !== undefined && wallet.payment_debt !== null;
    const hasRef = wallet.referral_debt !== undefined && wallet.referral_debt !== null;
    const hasDebt = wallet.debt !== undefined && wallet.debt !== null;
    if (!hasPay && !hasRef && !hasDebt) return null;
    if (hasPay || hasRef) {
      const parts = [];
      if (hasPay && String(wallet.payment_debt) !== '0') parts.push(`Платёжный долг: ${String(wallet.payment_debt)} ${unit}`);
      if (hasRef && String(wallet.referral_debt) !== '0') parts.push(`Реферальный долг: ${String(wallet.referral_debt)} ${unit}`);
      return parts.length ? parts.join(' · ') : `Платёжный долг: 0 ${unit} · Реферальный долг: 0 ${unit}`;
    }
    return `Долг: ${String(wallet.debt)} ${unit}`;
  }

  function renderHomeWallet() {
    syncHeaderWalletDisplay();
    const box = el('r124-home-wallet');
    if (!box) return;
    if (!isAuthed() && !walletFailed) {
      box.replaceChildren();
      box.hidden = true;
      return;
    }
    box.replaceChildren();

    if (walletFailed || !lastWallet || lastWallet.available === undefined || lastWallet.available === null) {
      if (!walletFailed && !lastWallet) {
        box.hidden = true;
        return;
      }
      box.hidden = false;
      const errWrap = node('div', undefined, 'fb-wallet-top');
      const left = node('div');
      left.append(node('h2', 'Пополнение баланса'));
      const p = node('p', 'Баланс: Не удалось загрузить', 'notice');
      p.dataset.error = 'true';
      left.append(p);
      const art = node('div', undefined, 'fb-wallet-art');
      art.append(homeCoinArt());
      errWrap.append(left, art);
      const topupBtn = node('button', '+ Пополнить баланс ›', 'fb-cta-btn fb-full-cta');
      topupBtn.type = 'button';
      topupBtn.onclick = () => { cfg.navigate?.('account'); };
      box.append(errWrap, topupBtn);
      return;
    }

    const serverUnit = lastWallet.unit || DEFAULT_UNIT;
    const unit = lastWallet.mode === 'demo' ? 'DEMO' : serverUnit === DEFAULT_UNIT ? 'ток.' : serverUnit === 'RUB' ? '₽' : serverUnit;
    box.title = `Единица учёта: ${serverUnit}${lastWallet.mode === 'demo' ? ' · DEMO — тестовые средства' : ''}`;
    const avail = String(lastWallet.available);
    const res = lastWallet.reserved !== undefined && lastWallet.reserved !== null ? String(lastWallet.reserved) : 'н/д';
    const isDemo = lastWallet.mode === 'demo';
    box.hidden = false;

    const top = node('div', undefined, 'fb-wallet-top');
    const infoCol = node('div');
    const titleRow = node('div', undefined, 'actions');
    titleRow.append(node('h2', 'Пополнение баланса'));
    if (isDemo) titleRow.append(node('span', 'DEMO', 'fb-demo-badge'));
    infoCol.append(
      titleRow,
      node('p', 'Ожидаем ваших денежек :)', 'muted'),
      node('p', 'Творчество требует оплаты', 'muted'),
    );
    const art = node('div', undefined, 'fb-wallet-art');
    art.append(homeCoinArt());
    top.append(infoCol, art);

    const grid = node('div', undefined, 'fb-balance-box');

    const cellAvail = node('div', undefined, 'fb-balance-cell');
    const coinBadge = node('span', undefined, 'fb-header-coins');
    coinBadge.append(homeCoinArt());
    const availText = node('div');
    availText.append(
      node('span', 'Ваш баланс', 'fb-balance-label'),
      node('strong', `${avail} ${unit}`, 'fb-balance-value'),
    );
    cellAvail.append(coinBadge, availText);

    const midSep = node('div', undefined, 'fb-hero-divider');
    midSep.setAttribute('aria-hidden', 'true');

    const cellRes = node('div', undefined, 'fb-balance-cell');
    const resText = node('div');
    resText.append(
      node('span', 'В резерве', 'fb-balance-label'),
      node('strong', `${res} ${unit}`, 'fb-balance-value'),
    );
    cellRes.append(resText);

    grid.append(cellAvail, midSep, cellRes);

    const debtStr = formatDebtText(lastWallet, unit);
    const isZeroDebt = lastWallet.debt === '0' || lastWallet.debt === 0;
    if (debtStr && !isZeroDebt) {
      box.append(top, grid, node('p', debtStr, 'muted r124-home-wallet-debt'));
    } else {
      box.append(top, grid);
    }

    const cta = node('button', undefined, 'fb-cta-btn fb-full-cta');
    cta.type = 'button';
    cta.append(node('span', '+ Пополнить баланс'), node('span', '›'));
    cta.onclick = () => { cfg.navigate?.('account'); };
    box.append(cta);
  }

  function homeCoinArt() {
    const spec = ART_TEMPLATES.coins3d;
    const body = spec.body.replace(/<path[^>]+\/>/g, '');
    const art = makeSvgNode(spec.vb, body);
    const mark = document.querySelector('.fb-brand-logo path');
    if (mark) {
      const emblem = mark.cloneNode(true);
      emblem.setAttribute('fill', '#DEC8FF');
      emblem.setAttribute('transform', 'translate(36 53) scale(.63)');
      art.append(emblem);
    }
    return art;
  }

  /* ---------------- Home Recent Projects (01) ---------------- */
  function bindHeroCarousel() {
    const banner = el('fb-home-banner-col');
    if (!banner || banner.dataset.carouselBound === 'true') return;
    banner.dataset.carouselBound = 'true';
    const titleEl = el('home-title');
    const subEl = el('fb-home-hero-sub');
    const dots = banner.querySelectorAll('.fb-carousel-dot');
    const heroArt = el('fb-home-hero-art');
    const artNames = ['photo3d', 'video3d', 'speech3d'];
    const applySlide = idx => {
      heroSlideIndex = (idx + HERO_SLIDES.length) % HERO_SLIDES.length;
      const slide = HERO_SLIDES[heroSlideIndex];
      if (titleEl) titleEl.textContent = slide.title;
      if (subEl) subEl.textContent = slide.subtitle;
      if (heroArt) {
        const spec = ART_TEMPLATES[artNames[heroSlideIndex]];
        const body = spec.body.replace('#21184B', '#6B2BD1').replace('#F5F3FC', '#DBBBFF').replace('#B093FF', '#B46AFF').replace('#483096', '#53259B');
        const art = makeSvgNode(spec.vb, body);
        if (heroSlideIndex === 1) {
          const frames = makeSvgNode(spec.vb, '<g transform="rotate(9 90 70)" stroke="#AD73F7" stroke-width="1.5"><rect x="22" y="51" width="133" height="65" rx="9" fill="#4D228A"/><path d="M25 62H153M25 105H153"/><path d="M35 54V60M50 54V60M130 54V60M145 54V60M35 107V113M50 107V113M130 107V113M145 107V113" stroke-width="4"/></g>');
          art.insertBefore(frames.firstElementChild, art.children[2] || null);
        }
        // Home artwork can evolve without changing Studio or Account artwork.
        if (heroSlideIndex === 2) {
          const headphones = makeSvgNode('0 0 180 140', '<path d="M24 79V61C24 26 49 9 90 9C131 9 156 26 156 61V79" stroke="#A16CFF" stroke-width="7"/><rect x="17" y="60" width="17" height="39" rx="8" fill="#8147DA" stroke="#D6BDFF"/><rect x="146" y="60" width="17" height="39" rx="8" fill="#8147DA" stroke="#D6BDFF"/>');
          for (const child of [...headphones.children]) art.append(child);
        }
        art.dataset.theme = ['photo', 'video', 'sound'][heroSlideIndex];
        heroArt.replaceChildren(art);
      }
      dots.forEach((dot, i) => {
        dot.setAttribute('aria-selected', i === heroSlideIndex ? 'true' : 'false');
        dot.tabIndex = i === heroSlideIndex ? 0 : -1;
      });
    };
    dots.forEach((dot, idx) => {
      dot.onclick = () => applySlide(idx);
      dot.onkeydown = event => {
        if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
        event.preventDefault();
        applySlide(event.key === 'Home' ? 0 : event.key === 'End' ? 2 : heroSlideIndex + (event.key === 'ArrowRight' ? 1 : -1));
        dots[heroSlideIndex].focus();
      };
    });
    let touchStart = null;
    banner.addEventListener('touchstart', event => {
      touchStart = event.touches.length === 1 ? { x: event.touches[0].clientX, y: event.touches[0].clientY } : null;
    }, { passive: true });
    banner.addEventListener('touchend', event => {
      if (!touchStart || event.touches.length || !event.changedTouches.length) { touchStart = null; return; }
      const dx = event.changedTouches[0].clientX - touchStart.x;
      const dy = event.changedTouches[0].clientY - touchStart.y;
      touchStart = null;
      if (Math.abs(dx) >= 35 && Math.abs(dx) > Math.abs(dy) * 1.4) applySlide(heroSlideIndex + (dx < 0 ? 1 : -1));
    }, { passive: true });
    banner.addEventListener('touchcancel', () => { touchStart = null; }, { passive: true });
    const workshop = el('fb-home-workshop');
    if (workshop) workshop.onclick = () => showUnavailable({ code: 'WORKSHOP_UNAVAILABLE', origin: 'home' });
    applySlide(heroSlideIndex);
  }

  function renderRecentItemsList(targetEl, items, { compact = false } = {}) {
    if (!targetEl) return;
    targetEl.replaceChildren();
    if (!isAuthed()) {
      targetEl.append(node('p', 'Войдите через Telegram, чтобы увидеть недавние проекты.', 'muted'));
      return;
    }
    if (!items || !items.length) {
      targetEl.append(node('p', 'Проектов пока нет — создайте первую генерацию в Студии.', 'muted'));
      return;
    }
    for (const item of items.slice(0, 3)) {
      const row = node('div', undefined, 'fb-recent-item');
      const openBtn = node('button', undefined, 'fb-recent-open');
      openBtn.type = 'button';

      const thumb = node('span', undefined, 'fb-recent-thumb');
      thumb.setAttribute('role', 'img');
      thumb.setAttribute('aria-label', 'Превью недоступно');
      thumb.title = 'Превью недоступно';
      const kind = item.kind || 'image';
      const miniMap = { image: 'photo3d', video: 'video3d', audio: 'speech3d', music: 'music3d' };
      thumb.append(artSvg(miniMap[kind] || 'photo3d'));

      const meta = node('span', undefined, 'fb-recent-meta');
      const titleText = item.excerpt || item.prompt || (item.model?.title) || `Работа (${kind})`;
      meta.append(
        node('span', String(titleText).slice(0, 42), 'fb-recent-title'),
        node('span', targetEl.id === 'fb-home-recent-list' && item.created_at && !Number.isNaN(Date.parse(item.created_at))
          ? new Date(item.created_at).toLocaleDateString('ru-RU', { day: 'numeric', month: 'short' })
          : formatRelativeStamp(item.created_at) || kind, 'fb-recent-date'),
      );
      openBtn.title = `${titleText}${item.created_at ? ' · ' + formatRelativeStamp(item.created_at) : ''}`;
      openBtn.append(thumb, meta);

      const openTarget = () => {
        if (window.R117StudiosUser?.openWorkDirect) {
          const sourceScroll = window.scrollY;
          void window.R117StudiosUser.openWorkDirect(kind, item.id, { returnTo: () => {
            if (!isAuthed()) return;
            if (typeof cfg.selectPanel === 'function') cfg.selectPanel('home');
            else cfg.navigate?.('home');
            window.requestAnimationFrame(() => {
              window.scrollTo(0, sourceScroll);
              if (openBtn.isConnected) openBtn.focus({ preventScroll: true });
            });
          } });
        } else {
          cfg.navigate?.('work-library');
        }
      };
      openBtn.onclick = openTarget;
      row.append(openBtn);

      if (!compact) {
        const menuWrap = node('div', undefined, 'fb-kebab-menu');
        menuWrap.hidden = true;
        const openItem = node('button', 'Открыть', 'fb-utility-btn');
        openItem.type = 'button';
        openItem.onclick = openTarget;
        menuWrap.append(openItem);

        const kebab = node('button', '⋮', 'fb-kebab-btn');
        kebab.type = 'button';
        kebab.setAttribute('aria-label', 'Действия проекта');
        kebab.setAttribute('aria-expanded', 'false');
        kebab.onclick = ev => {
          ev.stopPropagation();
          const next = menuWrap.hidden;
          menuWrap.hidden = !next;
          kebab.setAttribute('aria-expanded', next ? 'true' : 'false');
        };
        row.append(kebab);
        const outer = node('div');
        outer.append(row, menuWrap);
        targetEl.append(outer);
      } else {
        targetEl.append(row);
      }
    }
  }

  async function loadHomeRecent() {
    bindHeroCarousel();
    decorateStaticShell();
    const listEl = el('fb-home-recent-list');
    if (!isAuthed()) {
      renderRecentItemsList(listEl, []);
      return [];
    }
    const seq = ++recentSeq;
    try {
      const results = await Promise.allSettled(
        ['image', 'video', 'audio', 'music'].map(kind => apiFetchJson(`/api/v1/works?kind=${kind}&limit=3`)),
      );
      if (seq !== recentSeq || !isAuthed()) return [];
      if (results.every(result => result.status === 'rejected')) {
        recentProjects = [];
        const errorMessage = node('p', 'Не удалось загрузить последние проекты.', 'notice');
        errorMessage.dataset.error = 'true';
        if (listEl) listEl.replaceChildren(errorMessage);
        return [];
      }
      const merged = [];
      results.forEach((res, idx) => {
        const kind = ['image', 'video', 'audio', 'music'][idx];
        if (res.status === 'fulfilled' && Array.isArray(res.value?.items)) {
          for (const w of res.value.items) {
            merged.push({ ...w, kind: w.kind || kind });
          }
        }
      });
      merged.sort((a, b) => new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime());
      recentProjects = merged.slice(0, 6);
      renderRecentItemsList(listEl, recentProjects, { compact: false });
      if (results.some(result => result.status === 'rejected') && listEl) {
        listEl.append(node('p', 'Часть последних проектов временно недоступна.', 'muted'));
      }
      return recentProjects;
    } catch {
      if (seq === recentSeq) renderRecentItemsList(listEl, []);
      return [];
    }
  }

  function getRecentProjects() {
    return recentProjects.slice();
  }

  /* ---------------- Account Overview (06) ---------------- */
  function renderAccountThemeCard() {
    const host = el('fb-account-theme-card');
    if (!host) return;
    host.replaceChildren();
    if (!isAuthed()) return;

    const activeTheme = (typeof cfg.getTheme === 'function' ? cfg.getTheme() : document.documentElement.dataset.theme) || currentTheme;
    const shownMode = localThemeMode === 'system' ? 'system' : activeTheme;

    host.append(
      node('h2', 'Тема интерфейса'),
      node('p', 'Выберите оформление, которое вам удобнее', 'muted'),
    );

    const seg = node('div', undefined, 'fb-theme-segmented');
    const lightBtn = node('button', 'Светлая', 'fb-pill-btn');
    lightBtn.type = 'button';
    lightBtn.dataset.active = shownMode === 'light' ? 'true' : 'false';
    lightBtn.onclick = () => {
      localThemeMode = 'light';
      void switchTheme('light');
    };

    const darkBtn = node('button', 'Тёмная', 'fb-pill-btn');
    darkBtn.type = 'button';
    darkBtn.dataset.active = shownMode === 'dark' ? 'true' : 'false';
    darkBtn.onclick = () => {
      localThemeMode = 'dark';
      void switchTheme('dark');
    };

    const sysBtn = node('button', 'Системная', 'fb-pill-btn');
    sysBtn.type = 'button';
    sysBtn.dataset.active = shownMode === 'system' ? 'true' : 'false';
    sysBtn.onclick = () => {
      localThemeMode = 'system';
      const tgScheme = window.Telegram?.WebApp?.colorScheme;
      const mqDark = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-color-scheme: dark)').matches;
      const resolved = tgScheme === 'light' ? 'light' : (tgScheme === 'dark' ? 'dark' : (mqDark ? 'dark' : 'light'));
      void switchTheme(resolved);
    };

    for (const button of [lightBtn, darkBtn, sysBtn]) {
      button.disabled = themePending;
      button.setAttribute('aria-pressed', button.dataset.active);
    }
    seg.append(lightBtn, darkBtn, sysBtn);
    host.append(seg);
    if (themeFeedback) {
      const feedback = node('p', themeFeedback, 'notice');
      feedback.setAttribute('role', 'status');
      feedback.dataset.error = themeSaveFailed ? 'true' : 'false';
      host.append(feedback);
    }
    if (localThemeMode === 'system') {
      host.append(node('p', `Системная тема определена локально как ${activeTheme === 'light' ? 'светлая' : 'тёмная'}. Сервер хранит этот явный режим; автоматическое переключение вслед за системой не поддерживается.`, 'muted'));
    }
  }

  function renderAccountHistoryPreview(items) {
    const host = el('fb-account-history-preview');
    if (!host) return;
    host.replaceChildren();
    if (!isAuthed()) {
      host.hidden = true;
      return;
    }
    host.hidden = false;
    const head = node('div', undefined, 'r124-history-top');
    head.append(node('h2', 'История пополнений'));
    const allBtn = node('button', 'Вся история ›', 'fb-pill-btn');
    allBtn.type = 'button';
    allBtn.onclick = () => { cfg.navigate?.('history'); };
    head.append(allBtn);
    host.append(head);

    if (items === null) {
      const message = node('p', 'Не удалось загрузить историю пополнений.', 'notice');
      message.dataset.error = 'true';
      host.append(message);
      return;
    }
    if (!items || !items.length) {
      host.append(node('p', 'Операций пополнения пока нет.', 'muted'));
      return;
    }
    const ul = node('ul', undefined, 'cards');
    for (const item of items.slice(0, 3)) {
      const li = node('li', undefined, 'r124-history-row');
      const btn = node('button', undefined, 'r124-history-item');
      btn.type = 'button';
      const topRow = node('span', undefined, 'r124-history-top');
      topRow.append(node('strong', item.label || formatKindLabel(item.kind), 'r124-kind-badge'));
      const amt = formatSignedValue(item.signed_amount ?? item.da);
      if (amt) topRow.append(node('span', `${amt} ${item.unit || DEFAULT_UNIT}`, 'r124-history-amount'));
      btn.append(topRow);
      if (item.created_at) btn.append(node('small', formatRelativeStamp(item.created_at), 'muted'));
      const lid = item.ledger_id ?? item.id;
      btn.onclick = () => {
        if (lid) void openHistoryDetail(String(lid));
        else cfg.navigate?.('history');
      };
      li.append(btn);
      ul.append(li);
    }
    host.append(ul);
  }

  function renderAccountCard() {
    const card = el('r124-account-card');
    if (!card) return;
    card.replaceChildren();
    if (!isAuthed()) return;

    const headerRow = node('div', undefined, 'r124-history-top');
    headerRow.append(node('h2', 'Баланс'));
    if (lastWallet?.mode === 'demo') headerRow.append(node('span', 'DEMO', 'fb-demo-badge'));
    const overview = node('div', undefined, 'fb-account-overview');
    const profileCard = node('div', undefined, 'fb-account-profile');
    profileCard.append(node('h2', 'Профиль'));
    const profileName = node('strong', profileFailed ? 'Не удалось загрузить' : (lastProfile ? extractObservedName(lastProfile) : 'Загружаем профиль…'), 'fb-account-name');
    profileName.dataset.error = profileFailed ? 'true' : 'false';
    profileCard.append(profileName);
    if (lastProfile?.username) {
      profileCard.append(node('p', '@' + String(lastProfile.username).replace(/^@/, ''), 'muted'));
    }
    const profileBtn = node('button', 'Профиль и документы', 'fb-pill-btn');
    profileBtn.type = 'button';
    profileBtn.onclick = () => cfg.navigate?.('profile');
    profileCard.append(profileBtn);
    const balanceCard = node('div', undefined, 'fb-account-balance');
    balanceCard.append(headerRow);
    overview.append(profileCard, balanceCard);
    card.append(overview);

    // Wallet section inside U20 (available / reserved / debt separately)
    const walletGrid = node('dl', undefined, 'wallet r124-wallet-grid');

    const availWrap = node('div');
    availWrap.append(node('dt', 'Доступно'));
    const availDd = node('dd');
    availDd.id = 'r124-account-available';
    if (walletFailed || !lastWallet || lastWallet.available === undefined || lastWallet.available === null) {
      availDd.textContent = 'Не удалось загрузить';
      availDd.dataset.error = 'true';
    } else {
      availDd.textContent = `${String(lastWallet.available)} ${lastWallet.unit || DEFAULT_UNIT}`;
    }
    availWrap.append(availDd);

    const resWrap = node('div');
    resWrap.append(node('dt', 'В резерве'));
    const resDd = node('dd');
    resDd.id = 'r124-account-reserved';
    if (walletFailed || !lastWallet || lastWallet.reserved === undefined || lastWallet.reserved === null) {
      resDd.textContent = 'Не удалось загрузить';
      resDd.dataset.error = 'true';
    } else {
      resDd.textContent = `${String(lastWallet.reserved)} ${lastWallet.unit || DEFAULT_UNIT}`;
    }
    resWrap.append(resDd);

    const debtWrap = node('div');
    debtWrap.append(node('dt', 'Долг'));
    const debtDd = node('dd');
    debtDd.id = 'r124-account-debt';
    if (walletFailed || !lastWallet) {
      debtDd.textContent = 'Не удалось загрузить';
      debtDd.dataset.error = 'true';
    } else {
      const unit = lastWallet.unit || DEFAULT_UNIT;
      const debtText = formatDebtText(lastWallet, unit);
      debtDd.textContent = debtText ? debtText.replace(/^Долг:\s*/, '') : `н/д (${unit})`;
    }
    debtWrap.append(debtDd);

    walletGrid.append(availWrap, resWrap, debtWrap);
    balanceCard.append(walletGrid);

    const metaBox = node('div', undefined, 'r124-account-meta');
    if (profileFailed) {
      const errP = node('p', 'Профиль и согласие: Не удалось загрузить', 'notice');
      errP.dataset.error = 'true';
      metaBox.append(errP);
    } else if (!lastProfile) {
      metaBox.append(node('p', 'Профиль и согласие: ожидают загрузки', 'muted'));
    } else {
      const tgId = lastProfile.telegram_id !== undefined && lastProfile.telegram_id !== null
        ? String(lastProfile.telegram_id)
        : 'н/д';
      const consentOk = lastProfile.terms_accepted !== false && lastProfile.consent_current !== false;
      const ver = lastProfile.documents?.version ? ` (версия ${lastProfile.documents.version})` : '';
      metaBox.append(
        node('p', `Telegram ID: ${tgId}`),
        node('p', `Согласие: ${consentOk ? 'актуально' : 'требуется подтверждение'}${ver}`, consentOk ? 'muted' : 'notice'),
      );
    }
    profileCard.append(metaBox);

    const actions = node('div', undefined, 'actions');
    const refreshBtn = node('button', 'Обновить данные');
    refreshBtn.id = 'r124-account-refresh';
    refreshBtn.type = 'button';
    refreshBtn.onclick = () => { void loadAccount(); };
    actions.append(refreshBtn);
    card.append(actions);

    renderAccountThemeCard();
  }

  function extractObservedName(profile) {
    if (!profile || typeof profile !== 'object') return 'Имя не указано';
    const raw = profile.display_name ?? profile.full_name ?? profile.name ?? profile.first_name ?? '';
    const trimmed = String(raw).trim();
    return trimmed || 'Имя не указано';
  }

  async function loadWalletWithSummary() {
    try {
      const sum = await apiFetchJson('/api/v1/wallet/summary');
      if (sum && sum.available !== undefined && sum.available !== null) return sum;
    } catch (err) {
      if (err?.status === 401 || ACCOUNT_DENIED_CODES.has(err?.code)) throw err;
    }
    return await apiFetchJson('/api/v1/wallet');
  }

  async function loadAccount() {
    if (!isAuthed()) return;
    const seq = ++accountSeq;
    const card = el('r124-account-card');
    if (card) {
      card.replaceChildren(node('h2', 'Сводка кабинета'), node('p', 'Загружаем данные кабинета…', 'notice'));
    }
    const [walletRes, profileRes] = await Promise.allSettled([
      loadWalletWithSummary(),
      apiFetchJson('/api/v1/profile'),
    ]);
    if (seq !== accountSeq || !isAuthed()) return;

    if (walletRes.status === 'fulfilled') {
      const w = walletRes.value;
      if (w && w.available !== undefined && w.available !== null && w.reserved !== undefined && w.reserved !== null) {
        lastWallet = w;
        walletFailed = false;
        const av = el('available');
        const rs = el('reserved');
        if (av) av.textContent = w.available;
        if (rs) rs.textContent = w.reserved;
      } else {
        lastWallet = null;
        walletFailed = true;
      }
    } else {
      lastWallet = null;
      walletFailed = true;
    }

    if (profileRes.status === 'fulfilled' && profileRes.value) {
      lastProfile = profileRes.value;
      profileFailed = false;
    } else {
      lastProfile = null;
      profileFailed = true;
    }

    renderHomeWallet();
    renderAccountCard();
    if (typeof cfg.refreshTopup === 'function') {
      void cfg.refreshTopup();
    }
    const histSeq = ++accountHistSeq;
    try {
      const histData = await apiFetchJson('/api/v1/wallet/history?kind=paid&limit=3');
      if (histSeq === accountHistSeq && isAuthed()) {
        renderAccountHistoryPreview(histData?.items ?? histData?.entries ?? []);
      }
    } catch {
      if (histSeq === accountHistSeq && isAuthed()) renderAccountHistoryPreview(null);
    }
  }

  function updateWallet(wallet) {
    if (wallet && wallet.available !== undefined && wallet.available !== null && wallet.reserved !== undefined && wallet.reserved !== null) {
      lastWallet = wallet;
      walletFailed = false;
    } else {
      lastWallet = null;
      walletFailed = true;
    }
    renderHomeWallet();
    renderAccountCard();
  }

  function updateWalletError() {
    lastWallet = null;
    walletFailed = true;
    renderHomeWallet();
    renderAccountCard();
  }

  function updateThemeState(theme) {
    if (theme === 'dark' || theme === 'light') {
      currentTheme = theme;
      if (lastProfile) renderProfileMeta(lastProfile);
      renderAccountThemeCard();
    }
  }

  /* ---------------- U24 Wallet History & U25 Operation Detail ---------------- */
  function ensureHistoryMounted() {
    const container = el('r124-history-section');
    if (!container) return null;
    if (el('r124-history-list')) return container;

    const filterForm = node('div', undefined, 'card fb-card r124-filter-bar');

    const modeWrap = node('div', undefined, 'form-field');
    const modeLabel = node('label', 'Режим');
    modeLabel.htmlFor = 'r124-history-mode';
    const modeSelect = node('select');
    modeSelect.id = 'r124-history-mode';
    for (const [val, text] of [['', 'Все режимы'], ['live', 'Основной (live)'], ['demo', 'Демо (demo)']]) {
      modeSelect.add(new Option(text, val));
    }
    modeWrap.append(modeLabel, modeSelect);

    const kindWrap = node('div', undefined, 'form-field');
    const kindLabel = node('label', 'Тип операции');
    kindLabel.htmlFor = 'r124-history-kind';
    const kindSelect = node('select');
    kindSelect.id = 'r124-history-kind';
    for (const [val, text] of [
      ['', 'Все операции'],
      ['payment', 'Пополнение (payment)'],
      ['topup', 'Пополнение (topup)'],
      ['manual_credit', 'Ручное промо-начисление (manual_credit)'],
      ['referral_reward', 'Реферальное вознаграждение (referral_reward)'],
      ['demo_grant', 'Демо-грант (demo_grant)'],
      ['task_reserve', 'Резерв задания (task_reserve)'],
      ['task_capture', 'Списание задания (task_capture)'],
      ['task_release', 'Возврат резерва (task_release)'],
    ]) {
      kindSelect.add(new Option(text, val));
    }
    kindWrap.append(kindLabel, kindSelect);

    const filterActions = node('div', undefined, 'actions');
    const refreshBtn = node('button', 'Обновить');
    refreshBtn.id = 'r124-history-refresh';
    refreshBtn.type = 'button';
    filterActions.append(refreshBtn);

    filterForm.append(modeWrap, kindWrap, filterActions);

    const statusP = node('p', '', 'notice');
    statusP.id = 'r124-history-status';
    statusP.setAttribute('role', 'status');
    statusP.setAttribute('aria-live', 'polite');

    const retryBtn = node('button', 'Повторить чтение');
    retryBtn.id = 'r124-history-retry';
    retryBtn.type = 'button';
    retryBtn.hidden = true;

    const list = node('ul', undefined, 'cards');
    list.id = 'r124-history-list';

    const paging = node('div', undefined, 'paging r124-paging');
    const prevBtn = node('button', 'Предыдущая');
    prevBtn.id = 'r124-history-prev';
    prevBtn.type = 'button';
    prevBtn.hidden = true;
    const nextBtn = node('button', 'Следующая');
    nextBtn.id = 'r124-history-next';
    nextBtn.type = 'button';
    nextBtn.hidden = true;
    paging.append(prevBtn, nextBtn);

    modeSelect.onchange = () => {
      historyState.mode = modeSelect.value;
      historyState.cursor = null;
      historyState.cursorStack = [];
      void fetchHistoryPage();
    };
    kindSelect.onchange = () => {
      historyState.kind = kindSelect.value;
      historyState.cursor = null;
      historyState.cursorStack = [];
      void fetchHistoryPage();
    };
    refreshBtn.onclick = () => { void fetchHistoryPage(); };
    retryBtn.onclick = () => { void fetchHistoryPage(); };
    prevBtn.onclick = () => {
      if (!historyState.cursorStack.length) return;
      historyState.cursor = historyState.cursorStack.pop();
      void fetchHistoryPage();
    };
    nextBtn.onclick = () => {
      if (!historyState.nextCursor) return;
      historyState.cursorStack.push(historyState.cursor);
      historyState.cursor = historyState.nextCursor;
      void fetchHistoryPage();
    };

    container.replaceChildren(filterForm, statusP, retryBtn, list, paging);
    return container;
  }

  function renderHistoryList() {
    ensureHistoryMounted();
    const modeSelect = el('r124-history-mode');
    const kindSelect = el('r124-history-kind');
    if (modeSelect) modeSelect.value = historyState.mode;
    if (kindSelect) kindSelect.value = historyState.kind;

    const list = el('r124-history-list');
    const statusP = el('r124-history-status');
    const retryBtn = el('r124-history-retry');
    const prevBtn = el('r124-history-prev');
    const nextBtn = el('r124-history-next');
    if (!list) return;

    list.replaceChildren();
    if (retryBtn) retryBtn.hidden = true;

    const items = historyState.items || [];
    if (!items.length) {
      if (statusP) {
        statusP.dataset.error = 'false';
        statusP.textContent = 'Операций пока нет.';
      }
    } else if (statusP) {
      statusP.dataset.error = 'false';
      statusP.textContent = '';
    }

    for (const item of items) {
      const li = node('li', undefined, 'r124-history-row');
      const ledgerId = item.ledger_id ?? item.id;
      const btn = node('button', undefined, 'r124-history-item');
      btn.type = 'button';
      if (ledgerId) btn.dataset.ledgerId = String(ledgerId);

      const topRow = node('span', undefined, 'r124-history-top');
      const kindBadge = node('strong', item.label || formatKindLabel(item.kind), 'r124-kind-badge');
      topRow.append(kindBadge);

      const unit = item.unit || DEFAULT_UNIT;
      let amountText = '';
      if (item.signed_amount !== undefined && item.signed_amount !== null) {
        amountText = `${formatSignedValue(item.signed_amount)} ${unit}`;
      } else {
        const parts = [];
        if (item.da !== undefined && item.da !== null && String(item.da) !== '0') {
          parts.push(`Δ доступно: ${formatSignedValue(item.da)} ${unit}`);
        }
        if (item.dr !== undefined && item.dr !== null && String(item.dr) !== '0') {
          parts.push(`Δ резерв: ${formatSignedValue(item.dr)} ${unit}`);
        }
        if (!parts.length && item.da !== undefined && item.da !== null) {
          parts.push(`${String(item.da)} ${unit}`);
        }
        amountText = parts.join(' · ');
      }
      if (amountText) {
        topRow.append(node('span', amountText, 'r124-history-amount'));
      }
      btn.append(topRow);

      const metaParts = [];
      if (item.kind) metaParts.push(`тип: ${item.kind}`);
      if (item.mode) metaParts.push(`режим: ${item.mode}`);
      if (item.source_ref) metaParts.push(`источник: ${item.source_ref}`);
      if (item.created_at) metaParts.push(formatTimestamp(item.created_at));
      if (metaParts.length) {
        btn.append(node('small', metaParts.join(' · '), 'muted'));
      }

      btn.onclick = () => {
        if (ledgerId) void openHistoryDetail(String(ledgerId));
      };
      li.append(btn);
      list.append(li);
    }

    if (prevBtn) prevBtn.hidden = historyState.cursorStack.length === 0;
    if (nextBtn) nextBtn.hidden = !historyState.nextCursor;
  }

  async function fetchHistoryPage() {
    ensureHistoryMounted();
    if (!isAuthed()) return;
    const seq = ++historySeq;
    const statusP = el('r124-history-status');
    const retryBtn = el('r124-history-retry');
    const list = el('r124-history-list');
    const prevBtn = el('r124-history-prev');
    const nextBtn = el('r124-history-next');

    if (statusP) {
      statusP.dataset.error = 'false';
      statusP.textContent = 'Загружаем историю операций…';
    }
    if (retryBtn) retryBtn.hidden = true;
    if (prevBtn) prevBtn.hidden = true;
    if (nextBtn) nextBtn.hidden = true;
    if (list) list.replaceChildren();

    try {
      const qs = new URLSearchParams({ limit: String(HISTORY_PAGE_SIZE) });
      if (historyState.mode) qs.set('mode', historyState.mode);
      if (historyState.kind) qs.set('kind', historyState.kind);
      if (historyState.cursor) qs.set('cursor', historyState.cursor);

      const data = await apiFetchJson('/api/v1/wallet/history?' + qs.toString());
      if (seq !== historySeq || !isAuthed()) return;

      const items = data.items ?? data.entries ?? data.history ?? [];
      historyState.items = Array.isArray(items) ? items : [];
      historyState.nextCursor = data.next_cursor ?? null;
      historyState.hasMore = Boolean(data.next_cursor || data.has_more);
      historyState.loaded = true;
      renderHistoryList();
    } catch (error) {
      if (seq !== historySeq || !isAuthed()) return;
      if (statusP) {
        statusP.dataset.error = 'true';
        statusP.textContent = `Не удалось загрузить историю операций (${safeErrorCode(error)}).`;
      }
      if (retryBtn) retryBtn.hidden = false;
    }
  }

  function loadHistory({ preserveState = false } = {}) {
    ensureHistoryMounted();
    if (!isAuthed()) return;
    if (preserveState && historyState.loaded) {
      renderHistoryList();
      return;
    }
    if (!preserveState) {
      historyState = createInitialHistoryState();
    }
    void fetchHistoryPage();
  }

  function renderHistoryDetailCard(detail) {
    const box = el('r124-history-detail');
    if (!box) return;
    box.replaceChildren();

    const card = node('article', undefined, 'card fb-card r124-detail-card');
    card.append(node('h2', 'Сведения об операции'));

    const fieldSpecs = [
      ['ledger_id', 'ID операции (ledger_id)'],
      ['label', 'Операция'],
      ['signed_amount', 'Сумма'],
      ['unit', 'Единица'],
      ['source_ref', 'Источник (source_ref)'],
      ['created_at', 'Дата и время'],
    ];

    const list = node('dl', undefined, 'r124-kv-list');
    let renderedCount = 0;
    for (const [key, title] of fieldSpecs) {
      if (!Object.hasOwn(detail, key)) continue;
      const val = detail[key];
      if (val === undefined || val === null || val === '') continue;
      const dt = node('dt', title);
      const dd = node('dd', key === 'created_at' ? formatTimestamp(val) : String(val));
      dd.dataset.field = key;
      list.append(dt, dd);
      renderedCount++;
    }

    if (!renderedCount) {
      card.append(node('p', 'Сервер не вернул отображаемых полей.', 'muted'));
    } else {
      card.append(list);
    }

    const actions = node('div', undefined, 'actions');
    const backBtn = node('button', 'Назад');
    backBtn.id = 'r124-history-detail-back';
    backBtn.type = 'button';
    backBtn.onclick = () => { returnFromHistoryDetail(); };
    actions.append(backBtn);
    card.append(actions);
    box.append(card);
  }

  function returnFromHistoryDetail() {
    currentDetailId = null;
    cfg.selectPanel?.('history');
    renderHistoryList();
  }

  async function openHistoryDetail(ledgerId) {
    if (!isAuthed() || !ledgerId) return;
    currentDetailId = String(ledgerId);
    cfg.selectPanel?.('history-detail');

    const box = el('r124-history-detail');
    if (!box) return;
    box.replaceChildren(node('p', 'Загружаем детали операции…', 'notice'));

    const seq = ++detailSeq;
    try {
      const detail = await apiFetchJson('/api/v1/wallet/history/' + encodeURIComponent(currentDetailId));
      if (seq !== detailSeq || !isAuthed()) return;
      renderHistoryDetailCard(detail || {});
    } catch (error) {
      if (seq !== detailSeq || !isAuthed()) return;
      box.replaceChildren();
      const errCard = node('div', undefined, 'card fb-card');
      const errP = node('p', `Не удалось загрузить детали операции (${safeErrorCode(error)}).`, 'notice');
      errP.dataset.error = 'true';
      const actions = node('div', undefined, 'actions');
      const retryBtn = node('button', 'Повторить чтение');
      retryBtn.id = 'r124-history-detail-retry';
      retryBtn.type = 'button';
      retryBtn.onclick = () => { void openHistoryDetail(ledgerId); };
      const backBtn = node('button', 'Назад');
      backBtn.id = 'r124-history-detail-back';
      backBtn.type = 'button';
      backBtn.onclick = () => { returnFromHistoryDetail(); };
      actions.append(retryBtn, backBtn);
      errCard.append(errP, actions);
      box.append(errCard);
    }
  }

  /* ---------------- U26 Profile Metadata & Theme Integration ---------------- */
  function renderProfileMeta(profile) {
    lastProfile = profile || null;
    profileFailed = !profile;
    const box = el('r124-profile-meta');
    if (!box) return;
    box.replaceChildren();
    if (!isAuthed()) return;

    box.append(node('h2', 'Сведения профиля'));
    if (!profile) {
      const errP = node('p', 'Не удалось загрузить профиль.', 'notice');
      errP.dataset.error = 'true';
      box.append(errP);
      return;
    }

    const tgWrap = node('div', undefined, 'form-field');
    const tgLabel = node('label', 'Telegram ID (только чтение)');
    tgLabel.htmlFor = 'r124-profile-telegram-id';
    const tgInput = node('input');
    tgInput.id = 'r124-profile-telegram-id';
    tgInput.type = 'text';
    tgInput.readOnly = true;
    tgInput.value = profile.telegram_id !== undefined && profile.telegram_id !== null ? String(profile.telegram_id) : 'н/д';
    tgWrap.append(tgLabel, tgInput);

    const nameP = node('p', `Имя: ${extractObservedName(profile)}`);
    nameP.id = 'r124-profile-name';

    const consentOk = profile.terms_accepted !== false && profile.consent_current !== false;
    const ver = profile.documents?.version ? ` · Версия ${profile.documents.version}` : '';
    const consentP = node('p', `Согласие: ${consentOk ? 'Условия приняты' : 'Требуется подтверждение'}${ver}`, consentOk ? 'muted' : 'notice');
    consentP.id = 'r124-profile-consent';

    const themeBar = node('div', undefined, 'r124-profile-theme');
    const activeTheme = (typeof cfg.getTheme === 'function' ? cfg.getTheme() : document.documentElement.dataset.theme) || currentTheme;
    themeBar.append(node('p', `Текущая тема: ${activeTheme === 'light' ? 'Светлая' : 'Тёмная'}`, 'muted'));

    const actions = node('div', undefined, 'actions');
    const darkBtn = node('button', 'Тёмная тема');
    darkBtn.type = 'button';
    darkBtn.id = 'r124-profile-theme-dark';
    darkBtn.setAttribute('aria-pressed', activeTheme === 'dark' ? 'true' : 'false');
    darkBtn.onclick = () => {
      localThemeMode = 'dark';
      void switchTheme('dark');
    };

    const lightBtn = node('button', 'Светлая тема');
    lightBtn.type = 'button';
    lightBtn.id = 'r124-profile-theme-light';
    lightBtn.setAttribute('aria-pressed', activeTheme === 'light' ? 'true' : 'false');
    lightBtn.onclick = () => {
      localThemeMode = 'light';
      void switchTheme('light');
    };

    const settingsBtn = node('button', 'Настройки темы');
    settingsBtn.type = 'button';
    settingsBtn.onclick = () => { cfg.navigate?.('settings'); };

    const termsBtn = node('button', 'Пользовательское соглашение');
    termsBtn.type = 'button';
    termsBtn.onclick = () => { void openLegal('terms', 'profile'); };

    const privacyBtn = node('button', 'Политика конфиденциальности');
    privacyBtn.type = 'button';
    privacyBtn.onclick = () => { void openLegal('privacy', 'profile'); };

    actions.append(darkBtn, lightBtn, settingsBtn, termsBtn, privacyBtn);
    box.append(tgWrap, nameP, consentP, themeBar, actions);
  }

  async function switchTheme(theme) {
    if (themePending || !['dark', 'light'].includes(theme)) return;
    const requestAccessSeq = accessSeq;
    themePending = true;
    themeSaveFailed = false;
    themeFeedback = 'Сохраняем тему…';
    renderAccountThemeCard();
    try {
      if (typeof cfg.applyTheme !== 'function') throw Error('Настройка темы недоступна.');
      const saved = await cfg.applyTheme(theme);
      if (requestAccessSeq !== accessSeq || !isAuthed()) return;
      // Host also reports failures through the existing settings status seam.
      const status = el('theme-status');
      themeSaveFailed = saved === false || status?.dataset.error === 'true';
      themeFeedback = themeSaveFailed
        ? (status?.textContent || 'Не удалось сохранить тему. Повторите выбор.')
        : 'Тема сохранена.';
      if (!themeSaveFailed) currentTheme = theme;
    } catch (error) {
      if (requestAccessSeq !== accessSeq || !isAuthed()) return;
      themeSaveFailed = true;
      themeFeedback = 'Не удалось сохранить тему. ' + error.message;
    } finally {
      if (requestAccessSeq === accessSeq) {
        themePending = false;
        if (lastProfile) renderProfileMeta(lastProfile);
        renderAccountThemeCard();
      }
    }
  }

  function renderProfileError() {
    lastProfile = null;
    profileFailed = true;
    const box = el('r124-profile-meta');
    if (!box) return;
    box.replaceChildren();
    box.append(node('h2', 'Сведения профиля'));
    const errP = node('p', 'Не удалось загрузить', 'notice');
    errP.dataset.error = 'true';
    box.append(errP);
  }

  /* ---------------- U35 Unavailable Operation Card ---------------- */
  function showUnavailable({ code = 'OPERATION_UNAVAILABLE', message = '', origin = 'home', onRetryRead = null } = {}) {
    const safeCode = String(code || 'OPERATION_UNAVAILABLE').replace(/[^A-Za-z0-9_.:-]/g, '') || 'OPERATION_UNAVAILABLE';
    unavailableState = { code: safeCode, message, origin: origin || 'home', onRetryRead };
    cfg.selectPanel?.('unavailable');

    const card = el('r124-unavailable-card');
    if (!card) return;
    card.replaceChildren();

    const explanation = UNAVAILABLE_MESSAGES[safeCode] || message || 'Операция сейчас недоступна.';
    card.append(
      node('h2', 'Операция недоступна'),
      node('p', explanation, 'notice'),
      node('p', `Код: ${safeCode}`, 'muted'),
      node('p', 'Повторное подтверждение или списание автоматически не выполняется.', 'muted'),
    );

    const actions = node('div', undefined, 'actions');
    if (typeof onRetryRead === 'function') {
      const retryBtn = node('button', 'Повторить чтение', 'primary');
      retryBtn.id = 'r124-unavailable-retry';
      retryBtn.type = 'button';
      retryBtn.onclick = () => { void onRetryRead(); };
      actions.append(retryBtn);
    }
    if (isAuthed()) {
      const homeBtn = node('button', 'На главную');
      homeBtn.id = 'r124-unavailable-home';
      homeBtn.type = 'button';
      homeBtn.onclick = () => {
        unavailableState = null;
        cfg.navigate?.('home');
      };
      actions.append(homeBtn);
    } else {
      const backBtn = node('button', 'Повторить вход');
      backBtn.id = 'r124-unavailable-home';
      backBtn.type = 'button';
      backBtn.onclick = () => { location.reload(); };
      actions.append(backBtn);
    }
    card.append(actions);
  }

  /* ---------------- Screen 05 INFO / U36–U38 ---------------- */
  function renderInformation() {
    const sec = el('information');
    if (!sec) return;

    let subhead = sec.querySelector('.fb-subhead');
    if (!subhead) {
      subhead = node('div', undefined, 'fb-subhead');
      const backBtn = node('button', '‹', 'fb-back-btn');
      backBtn.type = 'button';
      backBtn.setAttribute('aria-label', 'Назад');
      const sep = node('span', undefined, 'fb-subhead-sep');
      const h1 = node('h1', 'INFO');
      h1.tabIndex = -1;
      const wave = node('span', undefined, 'fb-wave-accent');
      subhead.append(backBtn, sep, h1, wave);
    }

    const tabs = node('div', undefined, 'fb-info-tabs');
    const guideTab = node('button', 'Краткий экскурс для новичков', 'fb-pill-btn');
    guideTab.type = 'button';
    guideTab.dataset.active = 'true';

    const termsBtn = node('button', 'Соглашение', 'fb-pill-btn');
    termsBtn.id = 'r124-info-terms-btn';
    termsBtn.type = 'button';
    termsBtn.onclick = () => { void openLegal('terms', 'information'); };

    const privacyBtn = node('button', 'Политика', 'fb-pill-btn');
    privacyBtn.id = 'r124-info-privacy-btn';
    privacyBtn.type = 'button';
    privacyBtn.onclick = () => { void openLegal('privacy', 'information'); };

    tabs.append(guideTab, termsBtn, privacyBtn);

    const banner = node('div', undefined, 'fb-info-banner');
    const bannerCopy = node('div');
    bannerCopy.append(
      node('h2', 'Краткий экскурс для новичков'),
      node('p', 'Быстрый гид по возможностям платформы Flow Bridge Gen. Узнайте, с чего начать и как использовать основные разделы.', 'muted'),
    );
    const bannerArtWrap = node('div');
    bannerArtWrap.className = 'fb-info-banner-art';
    bannerArtWrap.dataset.artwork = 'provisional';
    bannerArtWrap.append(artSvg('infoBanner'));
    banner.append(bannerCopy, bannerArtWrap);

    const stepsCard = node('div', undefined, 'fb-card');
    stepsCard.append(node('h2', 'С чего начать?'));
    const stepsList = node('div', undefined, 'fb-recent-items');
    const stepSpecs = [
      ['1', 'Пополните баланс', 'Добавьте средства на свой счёт, чтобы использовать все возможности платформы.', () => cfg.navigate?.('account'), null],
      ['2', 'Зайдите в студию и творите контент', 'Создавайте изображения, видео и другой уникальный контент с помощью ИИ.', () => cfg.navigate?.('studio'), null],
      ['3', 'Используй «Мастерскую» для лёгкого монтажа', 'Быстро редактируйте, объединяйте и улучшайте свой контент в удобном редакторе.', () => showUnavailable({ code: 'WORKSHOP_UNAVAILABLE', origin: 'information' }), 'Недоступно'],
      ['4', 'Обратитесь в поддержку', 'Если возникнут вопросы — мы всегда готовы помочь в разделе «Поддержка».', () => cfg.navigate?.('support'), null],
    ];
    for (const [num, title, desc, onClick, badgeText] of stepSpecs) {
      const rowBtn = node('button', undefined, 'fb-step-row');
      rowBtn.type = 'button';
      const numEl = node('span', num, 'fb-step-num');
      const copyEl = node('div', undefined, 'fb-recent-meta');
      const topLine = node('div', undefined, 'actions');
      topLine.append(node('strong', title));
      if (badgeText) topLine.append(node('span', badgeText, 'fb-status-pill'));
      copyEl.append(topLine, node('small', desc, 'muted'));
      rowBtn.append(numEl, copyEl, node('span', '›'));
      rowBtn.onclick = onClick;
      stepsList.append(rowBtn);
    }
    stepsCard.append(stepsList);

    const linksCard = node('div', undefined, 'fb-card');
    const linksHead = node('div', undefined, 'r124-history-top');
    linksHead.append(node('h2', 'Полезные ссылки'));
    const helpBtn = node('button', 'Правила теста (API)', 'fb-pill-btn');
    helpBtn.id = 'r124-info-help-btn';
    helpBtn.type = 'button';
    helpBtn.onclick = () => { void loadHelp(); };
    linksHead.append(helpBtn);
    linksCard.append(linksHead);

    const linksGrid = node('div', undefined, 'fb-links-grid');
    for (const [title, desc] of [
      ['Видео-гайды', 'Короткие инструкции по основным функциям'],
      ['База знаний', 'Подробные статьи и ответы на частые вопросы'],
      ['Наш канал', 'Официальный канал Flow Bridge Gen'],
    ]) {
      const tile = node('button', undefined, 'fb-lib-tile');
      tile.type = 'button';
      const head = node('div', undefined, 'r124-history-top');
      head.append(node('strong', title), node('span', 'Недоступно', 'fb-status-pill'));
      tile.append(head, node('small', desc, 'muted'));
      tile.onclick = () => {
        showUnavailable({ code: 'LINKS_UNAVAILABLE', origin: 'information' });
      };
      linksGrid.append(tile);
    }
    linksCard.append(linksGrid);

    // Keep the focused heading connected while refreshing only INFO content.
    // Re-inserting the same subhead via replaceChildren still blurs its h1.
    for (const child of Array.from(sec.children)) {
      if (child !== subhead) child.remove();
    }
    if (subhead.parentNode !== sec) sec.append(subhead);
    sec.append(tabs, banner, stepsCard, linksCard);
    decorateStaticShell();
  }

  async function openLegal(kind, sourcePanel = 'information') {
    const safeKind = kind === 'privacy' ? 'privacy' : 'terms';
    currentLegalKind = safeKind;
    legalSource = sourcePanel || 'information';
    cfg.selectPanel?.('legal-doc');

    const titleEl = el('legal-doc-title');
    if (titleEl) titleEl.textContent = LEGAL_TITLES[safeKind];

    const box = el('r124-legal-doc');
    if (!box) return;
    box.replaceChildren(node('p', 'Загружаем документ…', 'notice'));

    const seq = ++legalSeq;
    try {
      const doc = await apiFetchJson('/api/v1/legal/' + encodeURIComponent(safeKind), { allowPublic: true });
      if (seq !== legalSeq) return;
      renderLegalDocumentCard(safeKind, doc || {});
    } catch (error) {
      if (seq !== legalSeq) return;
      box.replaceChildren();
      const card = node('div', undefined, 'card fb-card');
      const errP = node('p', `Не удалось загрузить документ (${safeErrorCode(error)}).`, 'notice');
      errP.dataset.error = 'true';
      const actions = node('div', undefined, 'actions');
      const retryBtn = node('button', 'Повторить чтение');
      retryBtn.id = 'r124-legal-retry';
      retryBtn.type = 'button';
      retryBtn.onclick = () => { void openLegal(safeKind, legalSource); };
      const backBtn = node('button', 'Назад');
      backBtn.id = 'r124-legal-back';
      backBtn.type = 'button';
      backBtn.onclick = () => { returnFromLegal(); };
      actions.append(retryBtn, backBtn);
      card.append(errP, actions);
      box.append(card);
    }
  }

  function renderLegalDocumentCard(kind, doc) {
    const box = el('r124-legal-doc');
    if (!box) return;
    box.replaceChildren();

    const card = node('article', undefined, 'card fb-card r124-legal-card');
    card.append(node('h2', doc.title || LEGAL_TITLES[kind]));

    const metaParts = [`Вид: ${kind}`];
    if (doc.version_id || doc.version) metaParts.push(`Версия: ${doc.version_id ?? doc.version}`);
    if (doc.effective_at || doc.published_at || doc.effective_date) {
      metaParts.push(`Дата: ${formatTimestamp(doc.effective_at ?? doc.published_at ?? doc.effective_date)}`);
    }
    card.append(node('p', metaParts.join(' · '), 'muted'));

    if (doc.hash || doc.sha256) {
      card.append(node('p', `SHA-256: ${doc.hash ?? doc.sha256}`, 'muted r124-hash-line'));
    }

    const bodyContainer = node('div', undefined, 'legal-copy r124-legal-body');
    if (typeof window.renderLegal === 'function') {
      window.renderLegal(bodyContainer, doc);
    } else {
      const pre = node('pre', doc.markdown ?? doc.text ?? '');
      bodyContainer.append(pre);
    }
    card.append(bodyContainer);

    const actions = node('div', undefined, 'actions');
    const backBtn = node('button', 'Назад');
    backBtn.id = 'r124-legal-back';
    backBtn.type = 'button';
    backBtn.onclick = () => { returnFromLegal(); };
    actions.append(backBtn);
    card.append(actions);

    box.append(card);
  }

  function returnFromLegal() {
    const target = legalSource || 'information';
    if (target === 'consent') {
      cfg.selectPanel?.('consent');
      const nav = document.querySelector('nav');
      if (nav) nav.hidden = true;
      return;
    }
    cfg.navigate?.(target);
  }

  async function loadHelp() {
    cfg.selectPanel?.('help');
    const box = el('r124-help-section');
    if (!box) return;
    box.replaceChildren(node('p', 'Загружаем справку и правила теста…', 'notice'));

    const seq = ++helpSeq;
    try {
      const data = await apiFetchJson('/api/v1/help', { allowPublic: !isAuthed() });
      if (seq !== helpSeq) return;
      renderHelpCard(data || {});
    } catch (error) {
      if (seq !== helpSeq) return;
      box.replaceChildren();
      const card = node('div', undefined, 'card fb-card');
      const errP = node('p', `Не удалось загрузить справку (${safeErrorCode(error)}).`, 'notice');
      errP.dataset.error = 'true';
      const actions = node('div', undefined, 'actions');
      const retryBtn = node('button', 'Повторить чтение');
      retryBtn.id = 'r124-help-retry';
      retryBtn.type = 'button';
      retryBtn.onclick = () => { void loadHelp(); };
      if (isAuthed()) {
        const supportBtn = node('button', 'Поддержка', 'primary');
        supportBtn.id = 'r124-help-support-btn';
        supportBtn.type = 'button';
        supportBtn.onclick = () => { cfg.navigate?.('support'); };
        actions.append(supportBtn);
      }
      const backBtn = node('button', 'Назад');
      backBtn.id = 'r124-help-back';
      backBtn.type = 'button';
      backBtn.onclick = () => { cfg.navigate?.('information'); };
      actions.append(retryBtn, backBtn);
      card.append(errP, actions);
      box.append(card);
    }
  }

  function renderHelpCard(data) {
    const box = el('r124-help-section');
    if (!box) return;
    box.replaceChildren();

    const card = node('article', undefined, 'card fb-card r124-help-card');
    card.append(node('h2', data.title || 'Помощь и правила тестового режима'));

    const stage = data.stage || data.level || data.environment || 'FUNCTIONAL_TEST';
    const stageBadge = node('p', `Режим проверки: ${stage}`, 'notice');
    stageBadge.id = 'r124-help-stage';
    card.append(stageBadge);

    if (data.version || data.updated_at) {
      const meta = [data.version ? `Версия: ${data.version}` : null, data.updated_at ? `Обновлено: ${formatTimestamp(data.updated_at)}` : null]
        .filter(Boolean).join(' · ');
      if (meta) card.append(node('p', meta, 'muted'));
    }

    const intro = data.summary || data.description || data.text || data.body || data.markdown;
    if (intro) card.append(node('p', String(intro)));

    const boundaries = Array.isArray(data.boundaries) ? data.boundaries : (Array.isArray(data.rules) ? data.rules : null);
    if (boundaries && boundaries.length) {
      card.append(node('h3', 'Границы тестового уровня'));
      const ul = node('ul', undefined, 'r124-help-list');
      for (const item of boundaries) {
        if (typeof item === 'string') ul.append(node('li', item));
        else if (item && typeof item === 'object') {
          const text = [item.title, item.description || item.text].filter(Boolean).join(': ');
          if (text) ul.append(node('li', text));
        }
      }
      card.append(ul);
    }

    if (Array.isArray(data.sections)) {
      for (const secItem of data.sections) {
        if (!secItem || typeof secItem !== 'object') continue;
        const sub = node('div', undefined, 'r114-subpanel');
        if (secItem.title) sub.append(node('h3', secItem.title));
        if (secItem.body || secItem.text) sub.append(node('p', secItem.body ?? secItem.text));
        if (Array.isArray(secItem.items)) {
          const ul = node('ul', undefined, 'r124-help-list');
          for (const line of secItem.items) ul.append(node('li', String(line)));
          sub.append(ul);
        }
        card.append(sub);
      }
    }

    const actions = node('div', undefined, 'actions');
    const supportBtn = node('button', 'Поддержка', 'primary');
    supportBtn.id = 'r124-help-support-btn';
    supportBtn.type = 'button';
    supportBtn.disabled = !isAuthed();
    supportBtn.onclick = () => { cfg.navigate?.('support'); };

    const backBtn = node('button', 'Назад');
    backBtn.id = 'r124-help-back';
    backBtn.type = 'button';
    backBtn.onclick = () => { cfg.navigate?.('information'); };

    actions.append(supportBtn, backBtn);
    card.append(actions);
    box.append(card);
  }

  function handleBack(activePanel) {
    if (activePanel === 'history-detail') {
      returnFromHistoryDetail();
      return true;
    }
    if (activePanel === 'legal-doc') {
      if (legalSource === 'consent') {
        returnFromLegal();
        return true;
      }
      return legalSource || 'information';
    }
    if (activePanel === 'unavailable') {
      const origin = unavailableState?.origin;
      unavailableState = null;
      return origin || 'home';
    }
    return null;
  }

  function init(hostConfig = {}) {
    cfg = { ...cfg, ...hostConfig };
    decorateStaticShell();
    bindHeroCarousel();
    renderInformation();
  }

  function reset() {
    accessSeq++;
    accountSeq++;
    recentSeq++;
    accountHistSeq++;
    historySeq++;
    detailSeq++;
    legalSeq++;
    helpSeq++;
    lastWallet = null;
    walletFailed = false;
    lastProfile = null;
    profileFailed = false;
    recentProjects = [];
    historyState = createInitialHistoryState();
    currentDetailId = null;
    unavailableState = null;
    localThemeMode = 'dark';
    themeFeedback = '';
    themeSaveFailed = false;
    themePending = false;

    syncHeaderWalletDisplay();
    renderRecentItemsList(el('fb-home-recent-list'), []);
    const accTheme = el('fb-account-theme-card');
    if (accTheme) accTheme.replaceChildren();
    const accHist = el('fb-account-history-preview');
    if (accHist) {
      accHist.replaceChildren();
      accHist.hidden = true;
    }

    for (const id of [
      'r124-home-wallet',
      'r124-account-card',
      'r124-history-section',
      'r124-history-detail',
      'r124-profile-meta',
      'r124-unavailable-card',
      'r124-legal-doc',
      'r124-help-section',
    ]) {
      const target = el(id);
      if (target) target.replaceChildren();
    }
    const homeWallet = el('r124-home-wallet');
    if (homeWallet) homeWallet.hidden = true;
  }

  window.R124UserSections = {
    init,
    reset,
    updateWallet,
    updateWalletError,
    updateThemeState,
    loadAccount,
    loadHomeRecent,
    getRecentProjects,
    loadHistory,
    openHistoryDetail,
    renderProfileMeta,
    renderProfileError,
    showUnavailable,
    renderInformation,
    openLegal,
    loadHelp,
    handleBack,
  };
})();
