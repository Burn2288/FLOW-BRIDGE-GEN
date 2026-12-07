from dataclasses import dataclass, field
import os
from pathlib import Path
from urllib.parse import urlsplit

@dataclass(frozen=True)
class Config:
    brand: str = 'DarkFlow | Gen'
    dsn: str = 'postgresql://elevenbot:localtest@localhost:55432/elevenbot'
    mode: str = 'mock'
    access_mode: str = 'public'
    migration_dsn: str = ''
    generation_enabled: bool = False
    payments_enabled: bool = False
    public_image_models: tuple[str, ...] = ()
    payment_backend: str = 'platega'
    telegram_api_base: str = ''
    catalogue_enabled: bool = False
    catalogue_path: str = 'data/catalogue/models.json'
    catalogue_profile: str = ''
    budget: int | None = 0
    cost_per_char: int = 0
    retail_per_char: int = 1
    concurrency: int = 2
    queue_max_pending: int = 100
    token: str = ''
    miniapp_url: str = ''
    bot_username: str = ''
    storage: Path = Path('data/audio')
    support: str = 'Поддержка пока не настроена.'
    terms: str = 'Условия коммерческого сервиса пока не опубликованы.'
    privacy: str = 'Политика обработки данных пока не опубликована.'
    Global_admin: int = 0  # Exact bootstrap configuration key; never runtime authority.
    admin_ids: tuple[int, ...] = ()
    pilot_user_ids: tuple[int, ...] = ()
    admin_password: str = field(default='', repr=False)
    clodex_key: str = ''
    clodex_music_owner: int = 0
    fixture_music_owners: tuple[int, ...] = ()  # Programmatic disposable profile only.
    clodex_music_live: bool = False
    anymodel_key: str = ''
    anymodel_test_enabled: bool = False
    anymodel_chat_live: bool = False
    anymodel_image_live: bool = False
    anymodel_video_live: bool = False
    anymodel_speech_live: bool = False
    interaction_mode: str = 'off'
    video_pilot: bool = False
    interaction_limit: int = 0
    interaction_pairs: tuple[str, ...] = ()
    public_catalogue_models: tuple[str, ...] = ()
    clodex_model: str = ''
    voices_file: str = ''
    speech_pilot: bool = False
    economy_verified: bool = False
    demo_studios_enabled: bool = False

    fal_key: str = ''
    fal_music_owner: int = 0
    fal_music_live: bool = False

    topup_mode: str = 'off'
    platega_enabled: bool = False
    platega_merchant: str = ''
    platega_secret: str = field(default='',repr=False)
    platega_return: str = ''
    platega_failed: str = ''
    platega_method: int = 2

    def allows_public_image(self, provider, model, operation):
        return (operation == 'images.generate' and f'{provider}:{model}' in self.public_image_models)

    def mock_image_enabled(self, provider, model, operation):
        return (self.mode == 'mock' and self.access_mode == 'private'
                and self.interaction_mode == 'mock'
                and self.generation_enabled and not self.payments_enabled
                and self.allows_public_image(provider, model, operation))

    @property
    def wallet_mode(self): return 'demo' if self.mode == 'mock' else 'live'

    @property
    def balance_wallet_mode(self):
        if self.demo_studios_enabled:
            return 'demo'
        return 'live' if self.access_mode=='private' else self.wallet_mode

    @property
    def voice_catalogue_path(self):
        if self.speech_pilot:
            return Path(self.catalogue_path).with_name('elevenlabs-api-voices.json')
        return Path(self.voices_file) if self.voices_file else None

    @classmethod
    def env(cls,env_file=None):
        from .runtime_config import load_env_file
        root=load_env_file(env_file) if env_file else Path.cwd()
        def local(value):return str((root/Path(value).expanduser()).resolve()) if value else ""
        def flag(k): return os.getenv(k,'false').lower()=='true'
        budget = os.getenv('DAILY_PROVIDER_BUDGET_UNITS','0').strip()
        c=cls(dsn=os.getenv('DATABASE_URL',cls.dsn),mode=os.getenv('PROVIDER_MODE','mock'),
              access_mode=os.getenv('ACCESS_MODE','public'),migration_dsn=os.getenv('DATABASE_MIGRATION_URL',''),
              generation_enabled=flag('GENERATION_ENABLED'),payments_enabled=flag('PAYMENTS_ENABLED'),
              public_image_models=tuple(filter(None, (item.strip() for item in
                  os.getenv('PUBLIC_IMAGE_MODELS', '').split(',')))),
              payment_backend=os.getenv('PAYMENT_BACKEND','platega'),telegram_api_base=os.getenv('TELEGRAM_API_BASE',''),
              catalogue_enabled=flag('CATALOGUE_ENABLED'),catalogue_path=local(os.getenv('CATALOGUE_PATH','data/catalogue/models.json')),catalogue_profile=local(os.getenv('CATALOGUE_PROFILE','')),
              budget=int(budget) if budget else None,
              cost_per_char=int(os.getenv('PROVIDER_COST_BOUND_PER_CHAR','0')),
              retail_per_char=int(os.getenv('RETAIL_CREDITS_PER_CHAR','1')),
              concurrency=int(os.getenv('PROVIDER_CONCURRENCY','2')),queue_max_pending=int(os.getenv('QUEUE_MAX_PENDING','100')),token=os.getenv('TELEGRAM_BOT_TOKEN',''),
              miniapp_url=os.getenv('MINIAPP_URL','').strip(),
              bot_username=os.getenv('TELEGRAM_BOT_USERNAME','').strip(),
              storage=Path(local(os.getenv('AUDIO_STORAGE_DIR','data/audio'))),
              support=os.getenv('SUPPORT_CONTACT',cls.support),terms=os.getenv('TERMS_TEXT',cls.terms),
              privacy=os.getenv('PRIVACY_TEXT',cls.privacy),
              Global_admin=int(os.getenv('Global_admin','0')),
              admin_ids=tuple(int(x) for x in os.getenv('ADMIN_TELEGRAM_IDS','').split(',') if x.strip()),
              pilot_user_ids=tuple(int(x.strip()) for x in os.getenv('PILOT_TELEGRAM_USER_IDS','').split(',') if x.strip()),
              admin_password=os.getenv('ADMIN_PASSWORD',''),
              interaction_mode=os.getenv('CLODEX_INTERACTION_MODE','off'),
              video_pilot=flag('CLODEX_VIDEO_PILOT'),
              interaction_limit=int(os.getenv('CLODEX_INTERACTION_LIMIT','0')),
              interaction_pairs=tuple(x.strip() for x in os.getenv('CLODEX_INTERACTION_PAIRS','').split(',') if x.strip()),
              public_catalogue_models=tuple(x.strip() for x in os.getenv('PUBLIC_CATALOGUE_MODELS','').split(',') if x.strip()),
              anymodel_key=os.getenv('ANYMODEL_API_KEY',''),
              anymodel_test_enabled=flag('ANYMODEL_TEST_ENABLED'),
              anymodel_chat_live=flag('ANYMODEL_TEST_CHAT_LIVE'),
              anymodel_image_live=flag('ANYMODEL_TEST_IMAGE_LIVE'),
              anymodel_video_live=flag('ANYMODEL_TEST_VIDEO_LIVE'),
              anymodel_speech_live=flag('ANYMODEL_TEST_SPEECH_LIVE'),
              clodex_key=os.getenv('CLODEX_API_KEY',''),clodex_model=os.getenv('CLODEX_TTS_MODEL',''),
              clodex_music_owner=int(os.getenv('CLODEX_MUSIC_OWNER','0') or 0),
              clodex_music_live=flag('CLODEX_MUSIC_LIVE'),
              fal_key=os.getenv('FAL_KEY','').strip(),
              fal_music_owner=int(os.getenv('FAL_MUSIC_OWNER','0') or 0),
              fal_music_live=flag('FAL_MUSIC_LIVE'),
              topup_mode=os.getenv('TOPUP_MODE','off'),
              platega_enabled=flag('PLATEGA_ENABLED'),
              platega_merchant=os.getenv('PLATEGA_MERCHANT_ID','').strip(),
              platega_secret=os.getenv('PLATEGA_SECRET','').strip(),
              platega_return=os.getenv('PLATEGA_RETURN_URL',''),
              platega_failed=os.getenv('PLATEGA_FAILED_URL',''),
              platega_method=int(os.getenv('PLATEGA_PAYMENT_METHOD','2')),
              voices_file=local(os.getenv('VOICES_FILE','')),speech_pilot=flag('CLODEX_SPEECH_PILOT'),economy_verified=flag('ECONOMY_VERIFIED'),
              demo_studios_enabled=flag('DEMO_STUDIOS_ENABLED'))
        if c.bot_username:
            from .referrals import valid_bot_username
            if not valid_bot_username(c.bot_username):
                raise ValueError('Invalid TELEGRAM_BOT_USERNAME')
        if c.miniapp_url:
            url = urlsplit(c.miniapp_url)
            if (url.scheme != 'https' or not url.hostname or url.username is not None
                    or url.password is not None or url.fragment
                    or any(char.isspace() for char in c.miniapp_url)):
                raise ValueError('MINIAPP_URL must be an HTTPS URL')
        if c.access_mode not in ('private','public'):raise ValueError('Invalid access mode')
        if c.Global_admin and not 0 < c.Global_admin < 2**52:raise ValueError('Invalid Global_admin')
        if any(x <= 0 or x >= 2**52 for x in c.pilot_user_ids):raise ValueError('Invalid PILOT_TELEGRAM_USER_IDS')
        if c.clodex_music_owner and (c.access_mode!='private' or c.clodex_music_owner not in c.admin_ids
                                    or not c.admin_password or c.payments_enabled or not c.clodex_key):
            raise ValueError('Music pilot requires one listed administrator, a password and a CLODEX key without payments')
        if c.clodex_music_live and not c.clodex_music_owner:
            raise ValueError('Music pilot requires CLODEX_MUSIC_OWNER')
        if c.fal_music_live and (not c.fal_key or not c.admin_password or c.payments_enabled
                                 or c.access_mode!='private' or c.fal_music_owner not in c.admin_ids):
            raise ValueError('fal music pilot requires a key and one listed administrator in private mode')
        if c.speech_pilot and (c.access_mode!='private' or c.payments_enabled):
            raise ValueError('Speech pilot requires private access without payments')
        if c.speech_pilot and c.generation_enabled and (c.mode!='clodex' or c.clodex_model!='eleven_v4'):
            raise ValueError('Live speech pilot requires CLODEX_TTS_MODEL=eleven_v4')
        if c.interaction_mode not in ('off','mock','live'):
            raise ValueError('Invalid CLODEX_INTERACTION_MODE')
        if c.interaction_mode=='live' and not (
            c.access_mode=='private' and c.clodex_key and c.catalogue_enabled and
            c.interaction_pairs and 0<=c.interaction_limit<=100 and not c.payments_enabled
            and (c.interaction_limit>0 or set(c.interaction_pairs)=={'images.generate:nano-banana-2'})
        ):
            raise ValueError('Live interaction pilot requires private access, key, catalogue, explicit pairs and a positive request limit for models other than Nano Banana 2 image generation')
        if c.anymodel_test_enabled and c.access_mode!='private':
            raise ValueError('AnyModel pilot requires private access')
        if (c.anymodel_chat_live or c.anymodel_image_live or c.anymodel_video_live or c.anymodel_speech_live) and not (
            c.anymodel_test_enabled and c.anymodel_key and not c.payments_enabled and 1<=c.interaction_limit<=100
        ):
            raise ValueError('Live AnyModel requests require a test key and positive request limit')
        if c.video_pilot and (c.interaction_mode!='live' or not 1<=c.interaction_limit<=100):
            raise ValueError('Video pilot requires private live interaction and a positive request limit')
        if c.mode=='catalogue' and (c.generation_enabled or c.payments_enabled):raise ValueError('Catalogue mode cannot generate or charge')
        if c.catalogue_enabled:
            from .discovery import SchemaProfile
            SchemaProfile.load(c.catalogue_profile)
        if c.topup_mode not in ('off','test','live'):
            raise ValueError('Invalid TOPUP_MODE')
        if c.topup_mode=='test' and (c.payments_enabled or c.access_mode!='private'):
            raise ValueError('Test top-ups require private mode and payments disabled')
        if c.topup_mode=='live' and not (c.payments_enabled and c.payment_backend=='platega' and c.platega_enabled
                                        and c.platega_merchant and c.platega_secret):
            raise ValueError('Live top-ups require enabled Platega credentials')
        if c.payment_backend not in ('stars','platega'):raise ValueError('Invalid payment backend')
        if c.telegram_api_base:
            from urllib.parse import urlparse
            parsed=urlparse(c.telegram_api_base)
            if not(flag('ALLOW_LOCAL_TELEGRAM_STUB') and c.mode=='mock' and not c.payments_enabled and parsed.hostname=='127.0.0.1' and parsed.scheme=='http' and not parsed.username and not parsed.password):
                raise ValueError('Local Telegram stub allowed only in explicit unpaid mock mode')
        if c.mode not in ('mock','clodex','catalogue') or c.concurrency<1 or c.queue_max_pending<1 or c.retail_per_char<1: raise ValueError('Invalid configuration')
        if c.mode=='mock' and c.payments_enabled: raise ValueError('Real payments forbidden in mock')
        if c.demo_studios_enabled and not (
            c.mode == 'mock' and c.generation_enabled and not c.payments_enabled and c.topup_mode != 'live'
        ):
            raise ValueError('DEMO_STUDIOS_ENABLED requires PROVIDER_MODE=mock, GENERATION_ENABLED=true, PAYMENTS_ENABLED=false, and non-live TOPUP_MODE')
        if c.mode=='clodex' and (c.generation_enabled or c.payments_enabled):
            if not(c.economy_verified and c.clodex_key and c.clodex_model and c.voice_catalogue_path and c.cost_per_char>0 and (c.budget is None or c.budget>0)):
                raise ValueError('Verified contract/economy/key/catalog required')
        if c.payments_enabled and (c.support==cls.support or c.terms==cls.terms or c.privacy==cls.privacy):
            raise ValueError('Published terms, privacy and support required')
        return c
