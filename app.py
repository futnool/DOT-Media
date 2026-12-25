import os, sys, hashlib, urllib.request, urllib.error, threading, uuid, shutil, subprocess, re, datetime, time, tempfile, mimetypes, secrets, json, traceback, logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import webview
from yt_dlp import YoutubeDL
import instaloader

ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).parent))
OUTPUT = Path.home() / 'Downloads' / 'DOT'
OUTPUT.mkdir(parents=True, exist_ok=True)
APP_VERSION = '2.1.1'
ALLOWED = ('youtube.com','youtu.be','instagram.com','tiktok.com','x.com','twitter.com','xiaohongshu.com','xhslink.com','rednote.com','pinterest.com','pin.it')

def ffmpeg_path():
    for p in [ROOT/'ffmpeg.exe', ROOT/'bin'/'ffmpeg.exe', Path(sys.executable).parent/'ffmpeg.exe']:
        if p.exists(): return str(p.parent)
    return shutil.which('ffmpeg') and str(Path(shutil.which('ffmpeg')).parent)

LOG_FILE = OUTPUT / 'dot_media.log'
logging.basicConfig(filename=str(LOG_FILE), level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s', encoding='utf-8')

# Persistent user-owned state is deliberately independent of the temporary WebView profile.
DATA_HOME = Path(os.environ.get('APPDATA') or (Path.home() / '.config')) / 'DOT Media'
PROFILE_FILE = DATA_HOME / 'instagram_profiles.json'
PROFILE_BACKUP = DATA_HOME / 'instagram_profiles.backup.json'
PROFILE_LOCK = threading.RLock()
UI_STATE_LOCK = threading.RLock()

def _profile_names(values):
    if not isinstance(values, list):
        raise ValueError('Profil listesi JSON dizisi olmalı.')
    result = []
    seen = set()
    for value in values:
        if not isinstance(value, str):
            continue
        name = value.strip().lstrip('@')
        if re.fullmatch(r'[A-Za-z0-9._]{1,30}', name) and name.lower() not in seen:
            result.append(name)
            seen.add(name.lower())
    if len(result) > 1000:
        raise ValueError('En fazla 1000 profil saklanabilir.')
    return result

def _read_profile_file(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    return _profile_names(data['profiles'] if isinstance(data, dict) else data)

def _atomic_json(path, profiles):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('w', encoding='utf-8') as handle:
            json.dump({'schema': 1, 'profiles': profiles, 'updated_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)

class API:
    def ui_state_load(self):
        with UI_STATE_LOCK:
            path = DATA_HOME / 'ui_state.json'
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
                if not isinstance(data, dict):
                    raise ValueError('Invalid UI state')
                return {'ok': True, 'values': {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}}
            except FileNotFoundError:
                return {'ok': True, 'values': {}}
            except Exception as exc:
                return {'error': 'Arayüz kayıtları okunamadı: ' + str(exc)[:160]}

    def ui_state_save(self, values):
        with UI_STATE_LOCK:
            if not isinstance(values, dict) or len(values) > 100:
                return {'error': 'Geçersiz arayüz verisi.'}
            filtered = {k: v for k, v in values.items() if isinstance(k, str) and k.startswith(('dot_', 'nebula_')) and isinstance(v, str) and len(v) < 100000}
            if sum(map(len, filtered.values())) > 300000:
                return {'error': 'Arayüz verisi çok büyük.'}
            try:
                path = DATA_HOME / 'ui_state.json'
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
                try:
                    with tmp.open('w', encoding='utf-8') as file:
                        json.dump(filtered, file, ensure_ascii=False)
                        file.flush()
                        os.fsync(file.fileno())
                    os.replace(tmp, path)
                finally:
                    tmp.unlink(missing_ok=True)
                return {'ok': True}
            except Exception as exc:
                return {'error': 'Arayüz verisi kaydedilemedi: ' + str(exc)[:160]}

    def profiles_load(self):
        with PROFILE_LOCK:
            try:
                if PROFILE_FILE.exists():
                    return {'ok': True, 'profiles': _read_profile_file(PROFILE_FILE), 'source': 'primary'}
                if PROFILE_BACKUP.exists():
                    return {'ok': True, 'profiles': _read_profile_file(PROFILE_BACKUP), 'source': 'backup', 'warning': 'Ana dosya bulunamadı; yedekten okundu.'}
                return {'ok': True, 'profiles': [], 'source': 'new'}
            except Exception as exc:
                # Do not silently replace a damaged database with an empty list.
                logging.exception('Instagram profile read failure')
                try:
                    if PROFILE_BACKUP.exists():
                        return {'ok': True, 'profiles': _read_profile_file(PROFILE_BACKUP), 'source': 'backup', 'warning': 'Ana kayıt okunamadı; yedek yüklendi. Ana dosya değiştirilmedi.'}
                except Exception:
                    logging.exception('Instagram backup read failure')
                return {'ok': False, 'error': 'Kayıt dosyası okunamadı: ' + str(exc)[:160]}

    def profiles_save(self, values):
        with PROFILE_LOCK:
            try:
                profiles = _profile_names(values)
                old = None
                if PROFILE_FILE.exists():
                    try:
                        old = _read_profile_file(PROFILE_FILE)
                    except (ValueError, OSError, KeyError, TypeError):
                        logging.exception('Primary profile file damaged; preserving for recovery')
                        if PROFILE_BACKUP.exists():
                            old = _read_profile_file(PROFILE_BACKUP)
                        damaged = PROFILE_FILE.with_name('instagram_profiles.damaged.' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.json')
                        shutil.copy2(PROFILE_FILE, damaged)
                elif PROFILE_BACKUP.exists():
                    old = _read_profile_file(PROFILE_BACKUP)
                _atomic_json(PROFILE_FILE, profiles)
                if old is not None:
                    _atomic_json(PROFILE_BACKUP, old)
                elif not PROFILE_BACKUP.exists():
                    _atomic_json(PROFILE_BACKUP, profiles)
                return {'ok': True, 'profiles': profiles, 'path': str(PROFILE_FILE)}
            except Exception as exc:
                logging.exception('Instagram profile save failure')
                return {'ok': False, 'error': 'Profil kaydedilemedi: ' + str(exc)[:160]}

    def profiles_export(self):
        with PROFILE_LOCK:
            loaded = self.profiles_load()
            if not loaded.get('ok'):
                return loaded
            try:
                target = OUTPUT / ('DOT_Instagram_Profilleri_' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S') + '.json')
                _atomic_json(target, loaded['profiles'])
                return {'ok': True, 'path': str(target), 'count': len(loaded['profiles'])}
            except Exception as exc:
                return {'ok': False, 'error': str(exc)[:160]}

    def profiles_import(self, json_text):
        try:
            if not isinstance(json_text, str) or len(json_text) > 200000:
                raise ValueError('Geçersiz veya çok büyük JSON dosyası.')
            data = json.loads(json_text)
            names = _profile_names(data['profiles'] if isinstance(data, dict) else data)
            loaded = self.profiles_load()
            if not loaded.get('ok'):
                return loaded
            merged = _profile_names(loaded['profiles'] + names)
            return self.profiles_save(merged)
        except Exception as exc:
            return {'ok': False, 'error': 'İçe aktarma başarısız: ' + str(exc)[:160]}

    def window_minimize(self):
        webview.windows[0].minimize()
        return True

    def _windows_hwnd(self):
        """Find this process's visible DOT Media top-level window."""
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        process_id = os.getpid()
        found = []
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def callback(hwnd, unused):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == process_id and user32.IsWindowVisible(hwnd):
                title_buffer = ctypes.create_unicode_buffer(512)
                user32.GetWindowTextW(hwnd, title_buffer, 512)
                if 'DOT Media' in title_buffer.value:
                    found.append(hwnd)
                    return False
            return True
        user32.EnumWindows(callback_type(callback), 0)
        return found[0] if found else None

    def window_toggle_maximize(self):
        window = webview.windows[0]
        if os.name != 'nt':
            if getattr(self, '_dot_is_maximized', False):
                window.restore()
                self._dot_is_maximized = False
            else:
                window.maximize()
                self._dot_is_maximized = True
            return {'maximized': self._dot_is_maximized}

        # Frameless pywebview windows can cover the Windows taskbar when using
        # native maximize(). Fit the window to the MONITOR WORK AREA instead.
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        hwnd = self._windows_hwnd()
        if not hwnd:
            return {'error': 'DOT Media pencere taniticisi bulunamadi.'}

        class MONITORINFO(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT),
                        ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD)]
        monitor_from_window = user32.MonitorFromWindow
        monitor_from_window.argtypes = [wintypes.HWND, wintypes.DWORD]
        monitor_from_window.restype = wintypes.HANDLE
        get_monitor_info = user32.GetMonitorInfoW
        get_monitor_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
        get_monitor_info.restype = wintypes.BOOL
        set_window_pos = user32.SetWindowPos
        set_window_pos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        set_window_pos.restype = wintypes.BOOL
        SWP_NOZORDER = 0x0004
        SWP_NOACTIVATE = 0x0010
        if getattr(self, '_dot_is_maximized', False):
            old = getattr(self, '_dot_restore_rect', None)
            if old:
                # A monitor configuration change may make saved coordinates invalid;
                # native restore still gives a usable fallback.
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                if not set_window_pos(hwnd, None, old[0], old[1], old[2], old[3],
                                      SWP_NOZORDER | SWP_NOACTIVATE):
                    window.restore()
            else:
                window.restore()
            self._dot_is_maximized = False
        else:
            rect = wintypes.RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return {'error': 'Pencere boyutu okunamadi.'}
            self._dot_restore_rect = (rect.left, rect.top,
                                      rect.right - rect.left, rect.bottom - rect.top)
            monitor = monitor_from_window(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(MONITORINFO)
            if not monitor or not get_monitor_info(monitor, ctypes.byref(info)):
                return {'error': 'Windows calisma alani okunamadi.'}
            work = info.rcWork
            user32.ShowWindow(hwnd, 9)  # Remove native maximized state if any
            if not set_window_pos(hwnd, None, work.left, work.top,
                                  work.right - work.left, work.bottom - work.top,
                                  SWP_NOZORDER):
                return {'error': 'Pencere calisma alanina yerlestirilemedi.'}
            self._dot_is_maximized = True
        return {'maximized': self._dot_is_maximized}

    def window_set_size(self, width, height):
        width = max(820, min(2560, int(width)))
        height = max(650, min(1600, int(height)))
        window = webview.windows[0]
        window.restore()
        self._dot_is_maximized = False
        window.resize(width, height)
        return {'width': width, 'height': height}

    def window_close(self):
        if self.preferences.get('tray', False) and self.tray_icon is not None:
            try: webview.windows[0].hide(); return True
            except Exception: pass
        webview.windows[0].destroy()
        return True


    def __init__(self):
        self.preferences_path = OUTPUT / '.dot_preferences.json'
        try: self.preferences = json.loads(self.preferences_path.read_text(encoding='utf-8'))
        except (OSError, ValueError): self.preferences = {}
        self.tray_icon = None
        self.notifications = []
        self.jobs = {}
        self.lock = threading.Lock()
        self.ig_lock = threading.RLock()
        self.ig_loader = None
        self.ig_user = None
        self.ig_pending = None
        self.ig_stories = {}
        self.public_stories = {}
        self.story_lock = threading.RLock()
        self.preview_dir = Path(tempfile.mkdtemp(prefix="dot_story_preview_"))
        self.preview_token = secrets.token_urlsafe(24)
        self.preview_server = None
        self.preview_port = None
        self.batch_lock = threading.Lock()
        self.batch_queue = []
        self.batch_running = False
        self.batch_paused = threading.Event()
        self.batch_paused.set()
        self.batch_active = None
        self.profile_lock = threading.Lock()
        self.profile_results = {}
        self.known_downloads_path = OUTPUT / '.dot_download_index.json'
        try: self.known_downloads = json.loads(self.known_downloads_path.read_text(encoding='utf-8'))
        except (OSError, ValueError): self.known_downloads = {}
        self._start_tray_if_enabled()

    def gallery_favorites(self):
        path = OUTPUT / '.dot_favorites.json'
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def gallery_toggle_favorite(self, relative):
        path = (OUTPUT / str(relative)).resolve()
        if not path.is_relative_to(OUTPUT.resolve()) or not path.is_file():
            return {'error': 'Geçersiz dosya.'}
        favorites = set(self.gallery_favorites())
        key = str(path.relative_to(OUTPUT.resolve()))
        if key in favorites: favorites.remove(key)
        else: favorites.add(key)
        (OUTPUT / '.dot_favorites.json').write_text(json.dumps(sorted(favorites), ensure_ascii=False), encoding='utf-8')
        return {'ok': True, 'favorite': key in favorites}

    def engine_status(self):
        import yt_dlp
        return {'app_version': APP_VERSION, 'yt_dlp': getattr(getattr(yt_dlp, 'version', None), '__version__', 'bilinmiyor'),
                'ffmpeg': bool(ffmpeg_path()), 'download_dir': str(OUTPUT)}

    # GitHub Releases updater. Only the configured owner/repository is queried.
    # Downloads require a SHA-256 digest published in GitHub's release asset metadata
    # or a matching .sha256 sidecar. No arbitrary URLs are executed.
    def update_get_config(self):
        return {'version': APP_VERSION, 'repo': self.preferences.get('update_repo', 'futnool/DOT-Media')}

    def update_set_repo(self, repo):
        repo = str(repo or '').strip().removeprefix('https://github.com/').strip('/')
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
            return {'error': 'GitHub adresi owner/repo biçiminde olmalı.'}
        self.preferences['update_repo'] = repo
        self.preferences_path.write_text(json.dumps(self.preferences, ensure_ascii=False, indent=2), encoding='utf-8')
        return {'ok': True, 'repo': repo}

    @staticmethod
    def _version_tuple(value):
        nums = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', str(value or '').strip())
        return tuple(map(int, nums.groups())) if nums else None

    def update_check(self):
        repo = self.preferences.get('update_repo', 'futnool/DOT-Media')
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
            return {'error': 'Önce GitHub depo adresini kaydet.'}
        try:
            req = urllib.request.Request('https://api.github.com/repos/' + repo + '/releases/latest',
                headers={'User-Agent': 'DOT-Media-Updater/2.0.0', 'Accept': 'application/vnd.github+json'})
            with urllib.request.urlopen(req, timeout=12) as res:
                data = json.load(res)
            tag = str(data.get('tag_name', ''))
            version = self._version_tuple(tag)
            if version is None: return {'error': 'GitHub sürüm etiketi v2.0.0 biçiminde olmalı.'}
            assets = data.get('assets', [])
            installer = next((a for a in assets if a.get('name') == f'DOT-Media-Setup-v{version[0]}.{version[1]}.{version[2]}.exe'), None)
            digest = (installer or {}).get('digest', '')
            digest = digest[7:] if digest.startswith('sha256:') else ''
            sidecar = next((a for a in assets if installer and a.get('name') == installer['name']+'.sha256'), None)
            if installer and not re.fullmatch(r'[0-9a-fA-F]{64}', digest):
                if sidecar:
                    url = sidecar.get('browser_download_url', '')
                    if not url.startswith('https://github.com/' + repo + '/releases/download/'):
                        return {'error': 'Doğrulama dosyası bağlantısı güvenilir değil.'}
                    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'DOT-Media-Updater'}), timeout=12) as res:
                        raw = res.read(256).decode('ascii', errors='replace')
                    match = re.match(r'^([a-fA-F0-9]{64})(?:\s|$)', raw)
                    if match: digest = match.group(1)
            newer = version > self._version_tuple(APP_VERSION)
            return {'ok':True,'current':APP_VERSION,'latest':'.'.join(map(str,version)),
                'newer':newer,'notes':str(data.get('body') or '')[:1800],
                'can_install':bool(installer and re.fullmatch(r'[0-9a-fA-F]{64}', digest)),
                'error': 'Kurulum EXE dosyası veya SHA-256 doğrulaması eksik.' if newer and not (installer and re.fullmatch(r'[0-9a-fA-F]{64}', digest)) else '',
                'asset_url': installer.get('browser_download_url') if installer else '', 'sha256':digest}
        except urllib.error.HTTPError as exc:
            return {'error': 'GitHub sürümü bulunamadı (HTTP %s). Depo herkese açık mı ve Release yayımlandı mı?' % exc.code}
        except Exception as exc:
            logging.exception('Güncelleme kontrolü')
            return {'error': 'GitHub kontrolü başarısız: ' + str(exc)[:180]}

    def update_busy(self):
        with self.lock:
            active = [j for j in self.jobs.values() if j.get('status') in ('queued', 'processing', 'downloading', 'converting')]
        with self.batch_lock:
            pending = len(self.batch_queue)
            running = self.batch_running
        return {'busy': bool(active or pending or running), 'active': len(active), 'pending': pending}

    def update_install(self, latest, url, sha256):
        busy = self.update_busy()
        if busy['busy']:
            return {'error': 'Aktif veya bekleyen indirmeler var. Güncellemeden önce tamamlanmalarını bekle.', **busy}
        # Check again on server side; JS arguments are untrusted.
        checked = self.update_check()
        if not checked.get('newer') or not checked.get('can_install'):
            return {'error': checked.get('error') or 'Kurulabilir yeni sürüm bulunamadı.'}
        if latest != checked['latest'] or url != checked['asset_url'] or sha256.lower() != checked['sha256'].lower():
            return {'error': 'Güncelleme bilgileri değişmiş; tekrar kontrol et.'}
        repo = self.preferences.get('update_repo') or 'futnool/DOT-Media'
        if not url.startswith('https://github.com/' + repo + '/releases/download/'):
            return {'error': 'Güvenilir olmayan indirme bağlantısı.'}
        target = OUTPUT / ('DOT-Media-Setup-v' + latest + '.exe')
        partial = target.with_suffix('.exe.part')
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'DOT-Media-Updater/2.0.0'})
            hasher = hashlib.sha256()
            size = 0
            with urllib.request.urlopen(req, timeout=30) as response, partial.open('wb') as file:
                while True:
                    chunk = response.read(1024*1024)
                    if not chunk: break
                    size += len(chunk)
                    if size > 800*1024*1024: raise ValueError('Kurulum dosyası 800 MB sınırını aşıyor.')
                    hasher.update(chunk); file.write(chunk)
            if hasher.hexdigest().lower() != sha256.lower():
                raise ValueError('SHA-256 uyuşmuyor. Kurulum başlatılmadı.')
            partial.replace(target)
            if os.name != 'nt':
                return {'ok':True,'path':str(target),'message':'Windows dışında otomatik kurulum başlatılmaz.'}
            busy = self.update_busy()
            if busy['busy']:
                return {'error':'İndirme başladı; kurulum ertelendi. İndirmeler bitince yeniden dene.', **busy}
            # Inno Setup preserves the existing AppId and install directory. The installer
            # is verified above and runs quietly after DOT Media closes.
            subprocess.Popen([str(target), '/VERYSILENT', '/SUPPRESSMSGBOXES',
                              '/NORESTART', '/CLOSEAPPLICATIONS'],
                             creationflags=getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0))
            def close_for_update():
                time.sleep(1.0)  # Allow the JS bridge to receive the response.
                try:
                    if self.tray_icon is not None: self.tray_icon.stop()
                except Exception: logging.exception('Tray kapanisi')
                try: webview.windows[0].destroy()
                except Exception: logging.exception('Guncelleme kapanisi')
            threading.Thread(target=close_for_update, daemon=True).start()
            return {'ok':True,'path':str(target),'message':'Güncelleme doğrulandı. DOT Media kapanacak ve mevcut kurulum güncellenecek.'}
        except Exception as exc:
            logging.exception('Güncelleme indirilemedi')
            return {'error': 'Güncelleme indirilemedi: '+str(exc)[:220]}
        finally:
            try: partial.unlink(missing_ok=True)
            except OSError: pass

    def live_theme_get(self):
        path = OUTPUT / '.dot_live_theme'
        enabled = path.exists() and path.is_file()
        if enabled:
            self._start_preview_server()
        return {'ok': True, 'enabled': enabled,
                'url': f'http://127.0.0.1:{self.preview_port}/theme?token={self.preview_token}' if enabled else '',
                'animated': enabled and path.read_bytes()[:6] in (b'GIF87a', b'GIF89a')}

    def live_theme_choose(self):
        try:
            files = webview.windows[0].create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False)
            if not files: return {'cancelled': True}
            source = Path(files[0]); suffix = source.suffix.lower()
            if suffix not in ('.png','.jpg','.jpeg','.webp','.gif'):
                return {'error':'PNG, JPG, WEBP veya GIF dosyası seç.'}
            if not source.is_file() or source.stat().st_size > 35*1024*1024:
                return {'error':'Dosya bulunamadı veya 35 MB sınırını aşıyor.'}
            # Check actual content rather than trusting extension.
            from PIL import Image
            with Image.open(source) as im:
                im.verify()
            with Image.open(source) as im:
                if im.width * im.height > 25000000:
                    return {'error':'Görsel çözünürlüğü çok büyük (en fazla 25 MP).'}
                is_animated = bool(getattr(im,'is_animated',False))
                if is_animated:
                    im.seek(0)
                    im.convert('RGB').save(OUTPUT/'.dot_live_theme_still.png',format='PNG')
            target = OUTPUT/'.dot_live_theme'
            temp = OUTPUT/'.dot_live_theme.tmp'
            shutil.copyfile(source,temp)
            temp.replace(target)
            (OUTPUT/'.dot_live_theme_type').write_text(suffix,encoding='utf-8')
            self._start_preview_server()
            return self.live_theme_get()
        except Exception as exc:
            logging.exception('Tema dosyası seçilemedi')
            return {'error':'Görsel yüklenemedi: '+str(exc)}

    def live_theme_clear(self):
        for name in ('.dot_live_theme','.dot_live_theme_type','.dot_live_theme_still.png'):
            (OUTPUT/name).unlink(missing_ok=True)
        return {'ok':True}

    def _set(self, jid, **kw):
        with self.lock:
            if jid not in self.jobs: return
            old = self.jobs[jid].get('status')
            self.jobs[jid].update(kw)
            status = self.jobs[jid].get('status')
            if status in ('done','error','cancelled') and status != old:
                title = str(self.jobs[jid].get('title','Medya'))[:100]
                detail = str(self.jobs[jid].get('error',''))[:500]
                self.notifications.insert(0, {'id':uuid.uuid4().hex[:10], 'time':time.time(), 'status':status,'title':title,'detail':detail})
                self.notifications = self.notifications[:100]
                logging.info('Job %s: %s %s %s',jid,status,title,detail)

    def jobs_snapshot(self):
        with self.lock: return list(self.jobs.values())
    def _unique_path(self, path):
        path = Path(path)
        if not path.exists(): return path
        for i in range(2,10000):
            candidate=path.with_name(f'{path.stem}_{i}{path.suffix}')
            if not candidate.exists(): return candidate
        raise RuntimeError('Benzersiz dosya adı oluşturulamadı.')
    def _safe_name(self, name):
        return re.sub(r'[^\w.-]+','_',str(name),flags=re.UNICODE).strip('._')[:65] or 'medya'
    def _remember(self, url, path):
        with self.batch_lock:
            self.known_downloads[url] = str(path)
            try: self.known_downloads_path.write_text(json.dumps(self.known_downloads,ensure_ascii=False,indent=2),encoding='utf-8')
            except OSError: pass
    def get_preferences(self):
        return dict(self.preferences)

    def set_preferences(self, changes):
        allowed={'performance','profile','clipboard','tray','notifications'}
        if not isinstance(changes,dict): return {'error':'Geçersiz ayarlar.'}
        for key,value in changes.items():
            if key not in allowed: continue
            if key=='performance' and value not in ('light','balanced','turbo'): continue
            if key=='profile' and value not in ('best','small','audio'): continue
            if key in ('clipboard','tray','notifications') and not isinstance(value,bool): continue
            self.preferences[key]=value
        self.preferences_path.write_text(json.dumps(self.preferences,ensure_ascii=False,indent=2),encoding='utf-8')
        if self.preferences.get('tray'): self._start_tray_if_enabled()
        elif self.tray_icon is not None:
            try: self.tray_icon.stop()
            except Exception: pass
            self.tray_icon=None
        return {'ok':True,'preferences':dict(self.preferences)}

    def _start_tray_if_enabled(self):
        if not self.preferences.get('tray') or self.tray_icon is not None or os.name!='nt': return
        try:
            import pystray
            from PIL import Image
            icon_path=ROOT/'dot-icon.png'
            if not icon_path.exists(): return
            icon=pystray.Icon('dot-media',Image.open(icon_path),'DOT Media',menu=pystray.Menu(
                pystray.MenuItem('DOT Media Aç',lambda icon,item: webview.windows[0].show()),
                pystray.MenuItem('Çıkış',lambda icon,item: (icon.stop(),webview.windows[0].destroy()))))
            self.tray_icon=icon
            threading.Thread(target=icon.run,daemon=True).start()
        except Exception as exc: logging.warning('Tray unavailable: %s',exc)

    def get_notifications(self):
        with self.lock: return list(self.notifications[:60])

    def clipboard_link(self):
        if not self.preferences.get('clipboard',False) or os.name!='nt': return {'url':''}
        try:
            import ctypes
            u=ctypes.windll.user32; k=ctypes.windll.kernel32
            if not u.IsClipboardFormatAvailable(13) or not u.OpenClipboard(None): return {'url':''}
            try:
                h=u.GetClipboardData(13)
                if not h: return {'url':''}
                k.GlobalLock.restype=ctypes.c_void_p
                ptr=k.GlobalLock(h)
                if not ptr:return {'url':''}
                try: content=ctypes.wstring_at(ptr)[:10000]
                finally: k.GlobalUnlock(h)
            finally: u.CloseClipboard()
            m=re.search(r'https?://[^\s<>\"\']+',content)
            if not m:return {'url':''}
            url=m.group(0).rstrip('.,;)]}')
            host=(urlparse(url).hostname or '').lower()
            return {'url':url if any(host==x or host.endswith('.'+x) for x in ALLOWED) else ''}
        except Exception as exc:
            logging.warning('Clipboard: %s',exc)
            return {'url':''}

    def diagnose_error(self, error):
        e=str(error).lower()
        if any(x in e for x in ('403','forbidden','login required','private','unauthorized')):
            return {'cause':'Erişim kısıtlaması','advice':'Gönderi herkese açık mı kontrol et. Platform oturum veya doğrulama isteyebilir; erişim engelini aşmayı garanti edemeyiz.'}
        if any(x in e for x in ('429','rate limit','too many requests')):
            return {'cause':'İstek sınırı','advice':'Bir süre bekle; toplu indirme gecikmesini artır.'}
        if any(x in e for x in ('timeout','timed out','connection','network','dns')):
            return {'cause':'Ağ bağlantısı','advice':'Bağlantını kontrol et, birkaç dakika sonra yeniden dene.'}
        if 'ffmpeg' in e:
            return {'cause':'FFmpeg eksik veya başarısız','advice':'FFmpeg kurulumu ve PATH ayarını kontrol et.'}
        if any(x in e for x in ('unsupported','desteklenmeyen','no suitable')):
            return {'cause':'Desteklenmeyen bağlantı','advice':'Paylaşım bağlantısını yeniden kopyala; platform desteği değişmiş olabilir.'}
        return {'cause':'İndirme hatası','advice':'Tekrar dene. Sürerse hata raporunu dışa aktar ve yt-dlp / gallery-dl sürümlerini kontrol et.'}

    def export_diagnostics(self):
        report=OUTPUT/('DOT_Hata_Raporu_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.txt')
        with self.lock:
            jobs=[{k:v for k,v in j.items() if k not in ('url',)} for j in self.jobs.values() if j.get('status')=='error'][-30:]
        logs=''
        try: logs=LOG_FILE.read_text(encoding='utf-8')[-15000:]
        except OSError: pass
        report.write_text('DOT Media v1.9 | Hata raporu\nKişisel bağlantılar rapora dahil edilmez.\n\n'+json.dumps(jobs,ensure_ascii=False,indent=2)+'\n\nLOG\n'+logs,encoding='utf-8')
        return {'path':str(report)}

    def gallery_files(self, platform='all', limit=240):
        extensions={'.mp4','.m4v','.mov','.webm','.jpg','.jpeg','.png','.webp','.gif','.mp3','.m4a','.wav','.flac','.ogg'}
        files=[]
        for root,dirs,names in os.walk(OUTPUT):
            dirs[:]=[d for d in dirs if not d.startswith('.')]
            for name in names:
                path=Path(root)/name
                if path.suffix.lower() not in extensions: continue
                relative=path.relative_to(OUTPUT)
                group='instagram' if 'instagram' in str(relative).lower() else 'tiktok' if 'tiktok' in str(relative).lower() else 'rednote' if any(x in str(relative).lower() for x in ('rednote','xiaohongshu')) else 'pinterest' if 'pinterest' in str(relative).lower() else 'other'
                if platform not in ('all',group): continue
                try: stat=path.stat()
                except OSError: continue
                files.append({'name':name,'relative':str(relative),'size':stat.st_size,'modified':stat.st_mtime,'platform':group,'video':path.suffix.lower() in ('.mp4','.m4v','.mov','.webm'),'image':path.suffix.lower() in ('.jpg','.jpeg','.png','.webp','.gif'), 'kind': ('video' if path.suffix.lower() in ('.mp4','.m4v','.mov','.webm') else 'image' if path.suffix.lower() in ('.jpg','.jpeg','.png','.webp','.gif') else 'audio')})
        files.sort(key=lambda f:f['modified'],reverse=True)
        return files[:min(max(int(limit),1),500)]
    def open_gallery_file(self, relative):
        try:
            path=(OUTPUT / relative).resolve()
            if not path.is_file() or not path.is_relative_to(OUTPUT.resolve()): return {'error':'Geçersiz dosya.'}
            if os.name=='nt': os.startfile(path)
            else: subprocess.Popen(['xdg-open',str(path)])
            return {'ok':True}
        except Exception as exc: return {'error':str(exc)}
    def reveal_gallery_file(self, relative):
        try:
            path=(OUTPUT / relative).resolve()
            if not path.is_file() or not path.is_relative_to(OUTPUT.resolve()): return {'error':'Geçersiz dosya.'}
            if os.name=='nt': subprocess.Popen(['explorer','/select,',str(path)])
            else: subprocess.Popen(['xdg-open',str(path.parent)])
            return {'ok':True}
        except Exception as exc: return {'error':str(exc)}
    def delete_gallery_file(self, relative):
        try:
            path=(OUTPUT / relative).resolve()
            if not path.is_file() or not path.is_relative_to(OUTPUT.resolve()): return {'error':'Geçersiz dosya.'}
            path.unlink()
            return {'ok':True}
        except Exception as exc: return {'error':str(exc)}
    def pause_batch(self, paused=True):
        if paused: self.batch_paused.clear()
        else: self.batch_paused.set()
        return {'paused':not self.batch_paused.is_set(),'note':'Etkin indirme tamamlanır; sıradaki iş bekletilir.'}
    def move_batch(self, jid, direction):
        with self.batch_lock:
            idx=next((i for i,item in enumerate(self.batch_queue) if item[0]==jid),-1)
            if idx<0:return {'error':'Bekleyen iş bulunamadı.'}
            next_idx=idx+(-1 if direction=='up' else 1)
            if not 0<=next_idx<len(self.batch_queue):return {'error':'Daha fazla taşınamaz.'}
            self.batch_queue[idx],self.batch_queue[next_idx]=self.batch_queue[next_idx],self.batch_queue[idx]
        return {'ok':True}
    def retry_job(self,jid):
        with self.lock:
            old=self.jobs.get(jid)
            if not old or old.get('status') not in ('error','cancelled'):return {'error':'Yalnızca başarısız/iptal edilen işler yeniden denenebilir.'}
            url=old.get('url')
        if not url:return {'error':'Bu iş için kaynak bağlantısı kayıtlı değil.'}
        return self.download(url,old.get('kind','video'),old.get('quality','En İyi'),old.get('gallery_mode','all'))

    def _ig_post(self, url):
        parsed = urlparse(url)
        match = re.fullmatch(r'/(?:p|reel|reels)/([A-Za-z0-9_-]+)/?', parsed.path)
        if not match:
            raise ValueError('Instagram gönderi veya Reels bağlantısı gir.')
        loader = self.ig_loader if self.ig_loader else self._ig_loader()
        post = instaloader.Post.from_shortcode(loader.context, match.group(1))
        if post.typename == 'GraphSidecar':
            nodes = list(post.get_sidecar_nodes())
            items = [{'index':i, 'type':'video' if n.is_video else 'image',
                      'url':n.video_url if n.is_video else n.display_url,
                      'thumbnail':n.display_url} for i,n in enumerate(nodes,1)]
        else:
            items = [{'index':1, 'type':'video' if post.is_video else 'image',
                      'url':post.video_url if post.is_video else post.url,
                      'thumbnail':post.url}]
        return post, items

    def analyze(self, url):
        try:
            host=(urlparse(url).hostname or '').lower()
            if not any(host==x or host.endswith('.'+x) for x in ALLOWED):
                return {'error':'Desteklenmeyen bağlantı.'}
            if host == 'instagram.com' or host.endswith('.instagram.com'):
                with self.ig_lock:
                    post,items=self._ig_post(url)
                selected=parse_qs(urlparse(url).query).get('img_index',['1'])[0]
                try: selected=max(1,min(len(items),int(selected)))
                except ValueError: selected=1
                return {'title':f'Instagram • {len(items)} medya',
                        'thumbnail':items[selected-1]['thumbnail'],
                        'media_type':'gallery' if len(items)>1 else items[0]['type'],
                        'count':len(items),'selected_index':selected,'platform':'Instagram','uploader':getattr(post,'owner_username',''),
                        'items':[{'index':i['index'],'type':i['type']} for i in items]}
            if 'xiaohongshu.com' in host or 'xhslink.com' in host or 'rednote.com' in host:
                return {'title':'RedNote / Xiaohongshu gönderisi','thumbnail':'','platform':'RedNote','uploader':'','formats':[], 'note':'Medya türü ve dosya sayısı indirme sırasında belirlenir. Herkese açık gönderiler desteklenebilir.'}
            if host == 'pin.it' or host.endswith('.pin.it') or host == 'pinterest.com' or host.endswith('.pinterest.com'):
                return {'title':'Pinterest Pin','thumbnail':'','platform':'Pinterest','uploader':'','formats':[], 'note':'Görsel veya video erişimi indirme sırasında doğrulanır.'}
            with YoutubeDL({'quiet':True,'no_warnings':True,'skip_download':True,'noplaylist':True,'socket_timeout':15}) as ydl:
                info=ydl.extract_info(url, download=False)
            return {'title':info.get('title') or 'Medya', 'thumbnail':info.get('thumbnail') or '', 'duration':info.get('duration'), 'platform':info.get('extractor_key',''), 'uploader':info.get('uploader',''), 'filesize':info.get('filesize') or info.get('filesize_approx'), 'formats':[{'height':f.get('height'),'ext':f.get('ext')} for f in info.get('formats',[]) if f.get('height') and f.get('ext') in ('mp4','webm')][-20:]}
        except Exception as e:
            return {'error':'Instagram içeriğine erişilemedi. Oturum açman veya daha sonra denemen gerekebilir: '+str(e) if 'instagram.com' in host else str(e)}
    def download(self, url, kind, quality, gallery_mode="all"):
        host=(urlparse(url).hostname or '').lower()
        if not any(host==x or host.endswith('.'+x) for x in ALLOWED): return {'error':'Desteklenmeyen bağlantı.'}
        jid=uuid.uuid4().hex[:12]
        with self.lock: self.jobs[jid]={'id':jid,'title':'Hazırlanıyor','progress':0,'status':'queued','error':'','path':'','url':url,'kind':kind,'quality':quality,'gallery_mode':gallery_mode}
        threading.Thread(target=self._download, args=(jid,url,kind,quality,gallery_mode), daemon=True).start()
        return {'id':jid}
    def add_batch(self, text, delay=2):
        """Queue supported social links in original order; process sequentially."""
        if not isinstance(text, str) or len(text) > 100000:
            return {'error': 'Bağlantı listesi çok uzun.'}
        try: delay = max(0, min(15, float(delay)))
        except (TypeError, ValueError): delay = 2
        candidates = re.findall(r"https?://[^\s<>\"']+", text)
        accepted, seen, rejected = [], set(), 0
        for raw in candidates:
            url = raw.rstrip('.,;)]}')
            parsed = urlparse(url)
            host = (parsed.hostname or '').lower()
            if parsed.scheme not in ('http', 'https') or not any(host == h or host.endswith('.'+h) for h in ALLOWED):
                rejected += 1
                continue
            if url in seen: continue
            seen.add(url)
            if self.known_downloads.get(url) and Path(self.known_downloads[url]).exists():
                continue
            accepted.append(url)
        if len(accepted) > 200:
            return {'error': 'Bir seferde en fazla 200 farklı bağlantı ekleyebilirsin.'}
        if not accepted:
            return {'error': 'Desteklenen Instagram, TikTok, YouTube, X veya RedNote bağlantısı bulunamadı.'}
        profile = self.preferences.get('profile', 'best')
        batch_kind = 'audio' if profile == 'audio' else 'video'
        batch_quality = '720p' if profile == 'small' else 'En İyi'
        with self.batch_lock:
            if len(self.batch_queue) + len(accepted) > 300:
                return {'error': 'Kuyruk dolu. Önce mevcut işlemlerin tamamlanmasını bekle.'}
            ids = []
            for url in accepted:
                jid = uuid.uuid4().hex[:12]
                host = (urlparse(url).hostname or '').lower()
                platform = 'Instagram' if 'instagram.com' in host else 'TikTok' if 'tiktok.com' in host else 'YouTube' if ('youtube.com' in host or host == 'youtu.be') else 'RedNote' if any(x in host for x in ('xiaohongshu.com','xhslink.com','rednote.com')) else 'Pinterest' if ('pinterest.com' in host or 'pin.it' in host) else 'Diğer'
                with self.lock:
                    self.jobs[jid] = {'id':jid,'title':platform + ' • ' + url.split('?')[0][-45:],
                                      'progress':0,'status':'queued','error':'','path':'','platform':platform,'url':url,'speed':'','eta':'','kind':batch_kind,'quality':batch_quality,'gallery_mode':'all'}
                self.batch_queue.append((jid, url, delay))
                ids.append(jid)
            if not self.batch_running:
                self.batch_running = True
                threading.Thread(target=self._batch_worker, daemon=True).start()
        return {'added':len(ids), 'rejected':rejected, 'ids':ids}

    def _batch_worker(self):
        while True:
            self.batch_paused.wait()
            with self.batch_lock:
                if not self.batch_queue:
                    self.batch_running=False
                    return
                jid, url, delay = self.batch_queue.pop(0)
            with self.lock:
                if self.jobs[jid]['status'] == 'cancelled':
                    continue
            self._set(jid, status='processing', progress=1)
            # Each job is processed before the next one starts.
            with self.lock:
                job = self.jobs[jid]
                kind, quality, gallery_mode = job['kind'], job['quality'], job['gallery_mode']
            self._download(jid, url, kind, quality, gallery_mode)
            if delay: time.sleep(delay)

    def cancel_queued(self, jid):
        with self.batch_lock:
            self.batch_queue = [x for x in self.batch_queue if x[0] != jid]
        with self.lock:
            job = self.jobs.get(jid)
            if not job: return {'error':'İş bulunamadı.'}
            if job['status'] == 'queued':
                job.update(status='cancelled', error='Kullanıcı tarafından iptal edildi.')
                return {'cancelled':True}
        return {'error':'Yalnızca bekleyen işlemler iptal edilebilir.'}

    def _download(self,jid,url,kind,quality,gallery_mode="all"):
        try:
            host=(urlparse(url).hostname or '').lower()
            if host == 'instagram.com' or host.endswith('.instagram.com'):
                self._download_instagram(jid,url,gallery_mode)
                return
            if 'xiaohongshu.com' in host or 'xhslink.com' in host or 'rednote.com' in host:
                self._download_rednote(jid,url,kind)
                return
            if 'pinterest.com' in host or 'pin.it' in host:
                self._download_pinterest(jid,url,kind)
                return
            if kind=='image':
                raise ValueError('Bu platform için görsel indirme desteklenmiyor.')
            ff=ffmpeg_path()
            if kind=='audio' and not ff: raise ValueError('MP3 dönüşümü için FFmpeg gerekli. README dosyasına bak.')
            def hook(d):
                if d.get('status')=='downloading':
                    total=d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                    pct=round(100*d.get('downloaded_bytes',0)/total,1) if total else 0
                    self._set(jid,progress=min(99,pct),status='downloading',speed=d.get('_speed_str') or (f"{d.get('speed',0)/1048576:.2f} MB/sn" if d.get('speed') else ''),eta=f"{int(d['eta'])} sn" if d.get('eta') is not None else '')
                elif d.get('status')=='finished': self._set(jid,progress=99,status='processing')
            opts={'continuedl':True,'retries':3,'fragment_retries':3,'file_access_retries':2,'outtmpl':str(OUTPUT/'%(uploader).65B_%(upload_date)s_%(id)s.%(ext)s'), 'quiet':True,'no_warnings':True,'noplaylist':True,'progress_hooks':[hook], 'restrictfilenames':True,'overwrites':False}
            if ff: opts['ffmpeg_location']=ff
            if kind=='audio':
                bitrate={'320 kbps':'320','192 kbps':'192','128 kbps':'128'}.get(quality,'192')
                opts.update({'format':'bestaudio/best','postprocessors':[{'key':'FFmpegExtractAudio','preferredcodec':'mp3','preferredquality':bitrate}]})
            else:
                h={'1080p':1080,'720p':720}.get(quality)
                # YouTube may not expose the requested resolution or a separate
                # video/audio pair. Fall back to a playable lower/higher format
                # instead of aborting with 'Requested format is not available'.
                if ff:
                    opts['format'] = (f'bestvideo[height<={h}]+bestaudio/'
                                      f'best[height<={h}]/bestvideo+bestaudio/best') if h else 'bestvideo+bestaudio/best'
                    opts['merge_output_format'] = 'mp4'
                else:
                    opts['format'] = f'best[height<={h}]/best' if h else 'best'
            try:
                with YoutubeDL(opts) as ydl:
                    info=ydl.extract_info(url,download=True)
                    target=ydl.prepare_filename(info)
            except Exception as first_error:
                # Do not retry authentication, network, or permission failures.
                message=str(first_error).lower()
                if kind != 'video' or 'requested format is not available' not in message:
                    raise
                logging.warning('Requested format unavailable; retrying best format for %s', jid)
                fallback_opts=dict(opts, format='best', merge_output_format='mp4')
                with YoutubeDL(fallback_opts) as ydl:
                    info=ydl.extract_info(url,download=True)
                    target=ydl.prepare_filename(info)
            self._set(jid,title=info.get('title') or 'İndirilen medya')
            if kind=='audio': target=str(Path(target).with_suffix('.mp3'))
            elif ff and info.get('requested_downloads') and len(info['requested_downloads'])>1:
                target=str(Path(target).with_suffix('.mp4'))
            self._set(jid,progress=100,status='done',path=target)
            self._remember(url,target)
        except Exception as e:
            logging.error('Download failed (%s): %s\n%s',jid,str(e),traceback.format_exc()[-3500:])
            self._set(jid,status='error',error=str(e))
    def _download_rednote(self,jid,url,kind):
        """Use gallery-dl for publicly accessible RedNote notes (photos and videos)."""
        if kind == 'audio':
            raise ValueError('RedNote için MP3 yerine video veya görsel indirmeyi seç.')
        from gallery_dl import config, job
        folder=OUTPUT/'RedNote'
        folder.mkdir(parents=True,exist_ok=True)
        before={str(p.resolve()) for p in folder.rglob('*') if p.is_file()}
        self._set(jid,status='downloading',title='RedNote • içerik alınıyor',progress=10)
        # Gallery-dl keeps the note's media (including multi-image notes) together.
        config.set(('extractor',),'base-directory',str(folder))
        config.set(('extractor',),'directory',[])
        if (urlparse(url).hostname or '').lower().endswith('rednote.com'):
            from urllib.request import Request, urlopen
            try:
                req=Request(url,headers={'User-Agent':'Mozilla/5.0'})
                with urlopen(req,timeout=18) as response:
                    final=response.geturl()
                final_host=(urlparse(final).hostname or '').lower()
                if final_host == 'xiaohongshu.com' or final_host.endswith('.xiaohongshu.com') or final_host == 'xhslink.com' or final_host.endswith('.xhslink.com'):
                    url=final
                elif final_host != 'rednote.com' and not final_host.endswith('.rednote.com'):
                    raise RuntimeError('RedNote bağlantısı beklenmeyen bir adrese yönlendirdi.')
            except Exception as exc:
                raise RuntimeError('RedNote kısa bağlantısı çözümlenemedi: '+str(exc)) from exc
        extractor_job=job.DownloadJob(url)
        result=extractor_job.run()
        after=[p for p in folder.rglob('*') if p.is_file() and str(p.resolve()) not in before]
        if not after:
            raise RuntimeError('RedNote medyası alınamadı. Paylaşım özel olabilir, bağlantı süresi dolmuş olabilir veya platform erişimi engelliyor olabilir.')
        self._set(jid,status='done',progress=100,title=f'RedNote • {len(after)} dosya',path=str(folder))
        self._remember(url,str(folder))

    def _download_pinterest(self,jid,url,kind):
        if kind == 'audio':
            raise ValueError('Pinterest için MP3 yerine video veya görsel indirmeyi seç.')
        from gallery_dl import config, job
        folder=OUTPUT/'Pinterest'
        folder.mkdir(parents=True,exist_ok=True)
        before={str(p.resolve()) for p in folder.rglob('*') if p.is_file()}
        self._set(jid,status='downloading',title='Pinterest • içerik alınıyor',progress=10)
        config.set(('extractor',),'base-directory',str(folder))
        config.set(('extractor',),'directory',[])
        job.DownloadJob(url).run()
        after=[p for p in folder.rglob('*') if p.is_file() and str(p.resolve()) not in before]
        if not after:
            raise RuntimeError('Pinterest medyası alınamadı. Pin özel olabilir veya platform erişimi kısıtlıyor olabilir.')
        self._set(jid,status='done',progress=100,title=f'Pinterest • {len(after)} dosya',path=str(folder))
        self._remember(url,str(folder))

    def _download_instagram(self,jid,url,gallery_mode):
        with self.ig_lock:
            post,items=self._ig_post(url)
            if gallery_mode == 'selected':
                index=int(parse_qs(urlparse(url).query).get('img_index',['1'])[0])
                if index < 1 or index > len(items):
                    raise ValueError('Seçilen galeri görseli bulunamadı.')
                items=[items[index-1]]
            folder=OUTPUT/'Instagram_Galeri'  # Her gönderi için ayrı rastgele klasör açma
            folder.mkdir(parents=True,exist_ok=True)
            self._set(jid,status='downloading',title=f'Instagram • {len(items)} medya')
            loader=self.ig_loader if self.ig_loader else self._ig_loader()
            for count,item in enumerate(items,1):
                if not item['url']:
                    raise RuntimeError(f'{item["index"]}. medyanın adresine erişilemiyor.')
                ext='mp4' if item['type']=='video' else 'jpg'
                target=folder/f'{self._safe_name(getattr(post, "owner_username", "instagram"))}_{datetime.date.today():%Y-%m-%d}_{post.shortcode}_{item["index"]:02d}.{ext}'
                if not target.exists():
                    response=loader.context._session.get(item['url'],stream=True,timeout=35)
                    response.raise_for_status()
                    temp=target.with_suffix(target.suffix+'.part')
                    try:
                        with temp.open('wb') as f:
                            for chunk in response.iter_content(256*1024):
                                if chunk:f.write(chunk)
                        temp.replace(target)
                    finally:
                        response.close()
                        if temp.exists():temp.unlink()
                self._set(jid,progress=round(count/len(items)*100,1))
            self._set(jid,status='done',progress=100,path=str(folder),title=f'Instagram • {len(items)} medya indirildi')
            self._remember(url,folder)

    # Instagram hikayeleri yalnızca Instagram'ın izin verdiği, oturumun erişebildiği içeriklerdir.
    def _ig_loader(self):
        loader = instaloader.Instaloader(
            quiet=True, download_comments=False, save_metadata=False,
            download_video_thumbnails=False, compress_json=False)
        return loader

    def instagram_login(self, username, password):
        username = (username or '').strip().lstrip('@')
        if not re.fullmatch(r'[A-Za-z0-9._]{1,30}', username):
            return {'error': 'Geçerli bir Instagram kullanıcı adı gir.'}
        if not password:
            return {'error': 'Instagram şifren gerekli.'}
        try:
            with self.ig_lock:
                loader = self._ig_loader()
                try:
                    loader.login(username, password)
                except instaloader.TwoFactorAuthRequiredException:
                    self.ig_pending = (username, loader)
                    return {'two_factor': True, 'message': 'İki aşamalı doğrulama kodunu gir.'}
                self.ig_loader = loader
                self.ig_user = username
                self.ig_pending = None
            return {'ok': True, 'username': username}
        except Exception as e:
            return {'error': 'Instagram giriş hatası: ' + str(e)}

    def instagram_2fa(self, code):
        try:
            with self.ig_lock:
                if not self.ig_pending:
                    return {'error': 'Önce Instagram hesabına giriş yap.'}
                username, loader = self.ig_pending
                loader.two_factor_login((code or '').strip())
                self.ig_loader = loader
                self.ig_user = username
                self.ig_pending = None
            return {'ok': True, 'username': username}
        except Exception as e:
            return {'error': 'Doğrulama başarısız: ' + str(e)}

    def instagram_logout(self):
        with self.ig_lock:
            self.ig_loader = None
            self.ig_user = None
            self.ig_pending = None
            self.ig_stories = {}
        return {'ok': True}

    def instagram_stories(self, username):
        username = (username or '').strip().lstrip('@')
        if not re.fullmatch(r'[A-Za-z0-9._]{1,30}', username):
            return {'error': 'Geçerli bir Instagram kullanıcı adı gir.'}
        try:
            with self.ig_lock:
                if self.ig_loader is None:
                    return {'error': 'Hikayeleri görmek için önce Instagram hesabınla giriş yap.'}
                profile = instaloader.Profile.from_username(self.ig_loader.context, username)
                found = []
                self.ig_stories = {}
                for story in self.ig_loader.get_stories(userids=[profile.userid]):
                    for item in story.get_items():
                        key = str(item.mediaid)
                        self.ig_stories[key] = item
                        found.append({
                            'id': key,
                            'type': 'Video' if item.is_video else 'Fotoğraf',
                            'time': item.date_local.strftime('%d.%m.%Y %H:%M'),
                            'thumbnail': item.url if not item.is_video else '',
                        })
                return {'ok': True, 'username': username, 'stories': found}
        except Exception as e:
            return {'error': 'Hikayeler alınamadı. Hesap gizli, erişim kısıtlı veya Instagram isteği engellemiş olabilir: ' + str(e)}

    def instagram_download_story(self, story_id):
        with self.ig_lock:
            if self.ig_loader is None or str(story_id) not in self.ig_stories:
                return {'error': 'Hikaye bulunamadı; listeyi yenile.'}
        jid = uuid.uuid4().hex[:12]
        with self.lock:
            self.jobs[jid] = {'id': jid, 'title': 'Instagram hikayesi', 'progress': 0,
                              'status': 'queued', 'error': '', 'path': ''}
        threading.Thread(target=self._ig_download, args=(jid, str(story_id)), daemon=True).start()
        return {'id': jid}

    def _ig_download(self, jid, story_id):
        try:
            with self.ig_lock:
                item = self.ig_stories.get(story_id)
                if item is None or self.ig_loader is None:
                    raise RuntimeError('Oturum veya hikaye artık mevcut değil.')
                self._set(jid, status='downloading', progress=15)
                folder = OUTPUT / 'Instagram_Hikayeler'
                folder.mkdir(exist_ok=True)
                # Instaloader kendi dosya adı ve uzantısını belirler.
                result = self.ig_loader.download_storyitem(item, target=str(folder))
                if result is False:
                    raise RuntimeError('Hikaye indirilemedi.')
                self._set(jid, status='done', progress=100, path=str(folder),
                          title='Instagram hikayesi ' + story_id)
        except Exception as e:
            self._set(jid, status='error', error=str(e))

    def public_story_search(self, platform, username):
        """Guest-only discovery using gallery-dl extractors. No password requested."""
        from gallery_dl import extractor
        from gallery_dl.extractor.common import Message
        platform = (platform or '').lower().strip()
        username = (username or '').strip().lstrip('@')
        if platform not in ('instagram', 'tiktok'):
            return {'error': 'Instagram veya TikTok seç.'}
        if not re.fullmatch(r'[A-Za-z0-9._]{1,30}', username):
            return {'error': 'Geçerli bir kullanıcı adı gir.'}
        url = ('https://www.tiktok.com/@' + username + '/stories') if platform == 'tiktok' else ('https://www.instagram.com/stories/' + username + '/')
        try:
            source = extractor.find(url)
            if source is None:
                return {'error': 'Bu platformun hikâye adresi mevcut gallery-dl sürümünde desteklenmiyor.'}
            found, cache = [], {}
            for message in source:
                if not message or message[0] != Message.Url or not isinstance(message[1], str):
                    continue
                media_url = message[1]
                if not media_url.startswith('https://'):
                    continue
                metadata = message[2] if len(message) > 2 and isinstance(message[2], dict) else {}
                ext = str(metadata.get('extension') or Path(urlparse(media_url).path).suffix.lstrip('.')).lower()
                is_video = ext in ('mp4','webm','mov','m3u8') or bool(metadata.get('duration'))
                key = uuid.uuid4().hex[:14]
                cache[key] = {'url': media_url, 'source': source, 'platform':platform,
                              'username':username, 'ext':ext, 'video':is_video}
                found.append({'id':key,'type':'Video' if is_video else 'Fotoğraf',
                              'time':str(metadata.get('date') or '')[:20]})
                if len(found) >= 40: break
            with self.story_lock:
                self.public_stories = cache
            return {'ok':True,'username':username,'platform':platform,'stories':found}
        except Exception as exc:
            return {'error':platform.title() + ' hikâyelerine girişsiz erişim sağlanamadı. Platform erişimi sınırlamış olabilir: ' + str(exc)[:220]}

    def _preview_file(self, story_id):
        with self.story_lock:
            entry = self.public_stories.get(story_id)
            if not entry: raise RuntimeError('Hikâye bulunamadı; yeniden ara.')
            entry = dict(entry)
        ext = entry['ext'] if entry['ext'] in ('mp4','webm','mov','jpg','jpeg','png','webp') else ('mp4' if entry['video'] else 'jpg')
        target = self.preview_dir / (story_id + '.' + ext)
        if target.is_file() and target.stat().st_size:
            return target
        # Fetch only on user click; reuse the exact bytes when user later saves.
        tmp = target.with_suffix('.partial')
        try:
            with entry['source'].request(entry['url'], stream=True, timeout=45) as response:
                response.raise_for_status()
                if 'text/html' in response.headers.get('Content-Type','').lower():
                    raise RuntimeError('Platform video yerine erişim engeli döndürdü.')
                with tmp.open('wb') as out:
                    size = 0
                    for chunk in response.iter_content(chunk_size=131072):
                        if chunk:
                            size += len(chunk)
                            if size > 150 * 1024 * 1024:
                                raise RuntimeError('Ön izleme 150 MB sınırını aştı.')
                            out.write(chunk)
            if not tmp.stat().st_size: raise RuntimeError('Boş medya dosyası.')
            tmp.replace(target)
            return target
        finally:
            if tmp.exists(): tmp.unlink()

    def _start_preview_server(self):
        if self.preview_server: return
        api = self
        class PreviewHandler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                from urllib.parse import urlsplit, parse_qs
                parts = urlsplit(self.path)
                if parts.path == '/theme' and parse_qs(parts.query).get('token',[''])[0] == api.preview_token:
                    animated = parse_qs(parts.query).get('still',['0'])[0] == '1'
                    path = OUTPUT / ('.dot_live_theme_still.png' if animated else '.dot_live_theme')
                    if not path.is_file(): self.send_error(404); return
                    content_type = 'image/png' if animated else mimetypes.guess_type('image'+(OUTPUT/'.dot_live_theme_type').read_text(encoding='utf-8'))[0]
                    data = path.read_bytes()
                    self.send_response(200)
                    self.send_header('Content-Type',content_type or 'application/octet-stream')
                    self.send_header('Content-Length',str(len(data)))
                    self.send_header('Cache-Control','no-store')
                    self.send_header('Access-Control-Allow-Origin','null')
                    self.end_headers(); self.wfile.write(data); return
                if parts.path != '/preview' or parse_qs(parts.query).get('token',[''])[0] != api.preview_token:
                    self.send_error(403); return
                sid = parse_qs(parts.query).get('id',[''])[0]
                if not re.fullmatch(r'[a-f0-9]{14}', sid):
                    self.send_error(404); return
                matches = list(api.preview_dir.glob(sid + '.*'))
                matches = [f for f in matches if f.suffix.lower() in ('.mp4','.webm','.mov','.jpg','.jpeg','.png','.webp')]
                if not matches: self.send_error(404); return
                path = matches[0]; size = path.stat().st_size
                start, end = 0, size-1
                range_header = self.headers.get('Range','')
                if range_header.startswith('bytes='):
                    try:
                        bounds = range_header[6:].split('-',1)
                        start = int(bounds[0]) if bounds[0] else 0
                        end = min(int(bounds[1]),size-1) if bounds[1] else size-1
                        if start > end or start >= size: raise ValueError()
                    except ValueError:
                        self.send_response(416); self.send_header('Content-Range',f'bytes */{size}');self.end_headers();return
                self.send_response(206 if range_header else 200)
                self.send_header('Content-Type',mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
                self.send_header('Content-Length',str(end-start+1))
                self.send_header('Accept-Ranges','bytes')
                self.send_header('Cache-Control','no-store')
                if range_header: self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
                self.end_headers()
                try:
                    with path.open('rb') as f:
                        f.seek(start); remaining=end-start+1
                        while remaining>0:
                            data=f.read(min(131072,remaining))
                            if not data:break
                            self.wfile.write(data);remaining-=len(data)
                except (BrokenPipeError,ConnectionResetError): pass
        self.preview_server = ThreadingHTTPServer(('127.0.0.1',0),PreviewHandler)
        self.preview_port = self.preview_server.server_address[1]
        threading.Thread(target=self.preview_server.serve_forever,daemon=True).start()

    def public_story_preview(self, story_id):
        try:
            path = self._preview_file(story_id)
            self._start_preview_server()
            return {'ok':True,'url':f'http://127.0.0.1:{self.preview_port}/preview?id={story_id}&token={self.preview_token}',
                    'video':path.suffix.lower() in ('.mp4','.webm','.mov'), 'bytes':path.stat().st_size}
        except Exception as exc:
            return {'error':'Ön izleme açılamadı: '+str(exc)[:220]}

    def public_story_download(self, story_id):
        with self.story_lock:
            if story_id not in self.public_stories:
                return {'error':'Hikâye bulunamadı, yeniden ara.'}
        jid=uuid.uuid4().hex[:12]
        with self.lock:
            self.jobs[jid]={'id':jid,'title':'Hikâye indiriliyor','progress':0,
                            'status':'queued','error':'','path':''}
        threading.Thread(target=self._public_story_download_worker,args=(jid,story_id),daemon=True).start()
        return {'id':jid}

    def _public_story_download_worker(self, jid, story_id):
        from gallery_dl import extractor
        from gallery_dl.extractor.common import Message
        try:
            with self.story_lock:
                entry=self.public_stories.get(story_id)
                if not entry: raise RuntimeError('Hikâye listesi değişti, yeniden ara.')
                entry=dict(entry)
            source=entry['source']
            url=entry['url']
            ext=entry['ext'] if entry['ext'] in ('mp4','mov','webm','jpg','jpeg','png','webp') else ('mp4' if entry['video'] else 'jpg')
            folder=OUTPUT/('TikTok_Hikayeler' if entry['platform']=='tiktok' else 'Instagram_Hikayeler')
            folder.mkdir(parents=True,exist_ok=True)
            target=self._unique_path(folder/(self._safe_name(entry['username'])+'_'+datetime.date.today().isoformat()+'_Story_'+uuid.uuid4().hex[:6]+'.'+ext))
            self._set(jid,status='downloading',progress=5)
            cached = next((f for f in self.preview_dir.glob(story_id + '.*') if f.suffix.lower() in ('.mp4','.webm','.mov','.jpg','.jpeg','.png','.webp') and f.stat().st_size), None)
            if cached is not None:
                target = target.with_suffix(cached.suffix)
                shutil.copy2(cached, target)
                self._set(jid,status='done',progress=100,path=str(target),title=target.name)
                return
            for attempt in range(2):
                try:
                    with source.request(url,stream=True,timeout=45) as response:
                        response.raise_for_status()
                        if 'text/html' in response.headers.get('Content-Type','').lower():
                            raise RuntimeError('Video yerine erişim engeli döndü.')
                        total=int(response.headers.get('Content-Length') or 0)
                        got=0
                        with target.open('wb') as f:
                            for chunk in response.iter_content(chunk_size=131072):
                                if chunk:
                                    f.write(chunk)
                                    got+=len(chunk)
                                    if total: self._set(jid,progress=min(99,int(got*100/total)))
                    if not target.stat().st_size: raise RuntimeError('Boş dosya indirildi.')
                    self._set(jid,status='done',progress=100,path=str(target),title=target.name)
                    return
                except Exception as exc:
                    if target.exists(): target.unlink()
                    status=getattr(getattr(exc,'response',None),'status_code',None)
                    if attempt or status not in (401,403): raise
                    # Refresh expiring media URLs; preserve extractor request session.
                    fresh_url=('https://www.tiktok.com/@'+entry['username']+'/stories') if entry['platform']=='tiktok' else ('https://www.instagram.com/stories/'+entry['username']+'/')
                    refreshed=extractor.find(fresh_url)
                    if refreshed is None: raise RuntimeError('Hikâye bağlantısı yenilenemedi.')
                    index=0
                    with self.story_lock:
                        original_ids=list(self.public_stories)
                    desired=original_ids.index(story_id) if story_id in original_ids else -1
                    for message in refreshed:
                        if message and message[0]==Message.Url and isinstance(message[1],str) and message[1].startswith('https://'):
                            if index==desired:
                                source=refreshed
                                url=message[1]
                                break
                            index+=1
                    else: raise RuntimeError('Hikâye artık erişilebilir değil.')
        except Exception as exc:
            self._set(jid,status='error',error=('Video erişimi reddedildi (403). ' if '403' in str(exc) else '')+str(exc)[:220])

    def instagram_profile_scan(self, username, limit=4):
        username=str(username).strip().lstrip('@')
        if not re.fullmatch(r'[A-Za-z0-9._]{1,30}',username): return {'error':'Geçerli Instagram kullanıcı adı gir.'}
        try: limit=int(limit)
        except (ValueError,TypeError):limit=4
        if limit < 1 or limit > 100 or limit % 4: return {'error':'Gönderi sayısı 4’ün katı olmalı (en fazla 100).'}
        try:
            with self.ig_lock:
                loader=self.ig_loader if self.ig_loader else self._ig_loader()
                profile=instaloader.Profile.from_username(loader.context,username)
                if profile.is_private and self.ig_loader is None: return {'error':'Gizli profillere girişsiz erişilemez.'}
                posts=[]
                for post in profile.get_posts():
                    if len(posts)>=limit: break
                    posts.append({'shortcode':post.shortcode,'date':post.date_utc.strftime('%Y-%m-%d'),'type':'Reels / Video' if post.is_video else 'Fotoğraf / Galeri','thumbnail':str(post.url or ''),'url':f'https://www.instagram.com/p/{post.shortcode}/'})
            with self.profile_lock:self.profile_results[username]=posts
            return {'ok':True,'username':username,'posts':posts,'count':len(posts),'note':'Instagram erişimi sınırlayabilir; yalnızca erişilebilir gönderiler gösterilir.'}
        except Exception as exc:return {'error':'Profil okunamadı. Instagram erişimi sınırlamış olabilir: '+str(exc)[:180]}

    def instagram_profile_download(self, username, shortcodes=None):
        username=str(username).strip().lstrip('@')
        with self.profile_lock: available=list(self.profile_results.get(username,[]))
        if not available:return {'error':'Önce profili tara.'}
        allowed={p['shortcode']:p for p in available}
        if shortcodes is None: shortcodes=list(allowed)
        if not isinstance(shortcodes,list) or len(shortcodes)>100:return {'error':'En fazla 100 gönderi seç.'}
        selected=[allowed[code]['url'] for code in shortcodes if code in allowed]
        if not selected:return {'error':'İndirilecek gönderi seçilmedi.'}
        return self.add_batch('\n'.join(selected),2)

    def choose_and_convert(self, extension):
        extension = str(extension).lower().strip()
        image_exts = ('png', 'jpg', 'webp', 'bmp', 'gif', 'tiff')
        media_exts = ('mp3', 'mp4', 'wav', 'm4a', 'webm')
        if extension not in image_exts + media_exts:
            return {'error': 'Desteklenmeyen hedef format.'}
        if extension in media_exts and not ffmpeg_path():
            return {'error': 'Video/ses dönüşümü için FFmpeg gerekli. ffmpeg.exe dosyasını uygulama klasörüne koy veya PATH üzerinden kur.'}
        try:
            paths = webview.windows[0].create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False)
        except Exception as exc:
            return {'error': 'Dosya seçme penceresi açılamadı: ' + str(exc)}
        if not paths: return {'cancelled': True}
        source = Path(paths[0])
        if not source.is_file(): return {'error': 'Seçilen dosya bulunamadı.'}
        image_sources = {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif', '.tif', '.tiff'}
        media_sources = {'.mp4', '.m4v', '.mov', '.webm', '.mkv', '.avi', '.mp3', '.wav', '.m4a', '.flac', '.ogg'}
        if source.suffix.lower() in image_sources and extension in media_exts:
            return {'error': 'Resimden ses/video dönüştürme desteklenmiyor. PNG, JPG, WEBP, BMP, GIF veya TIFF seç.'}
        if source.suffix.lower() in media_sources and extension in image_exts and not ffmpeg_path():
            return {'error': 'Videodan kare çıkarmak için FFmpeg gerekli.'}
        if source.suffix.lower() not in image_sources | media_sources:
            return {'error': 'Bu kaynak dosya türü desteklenmiyor.'}
        jid = uuid.uuid4().hex[:12]
        with self.lock:
            self.jobs[jid] = {'id': jid, 'title': source.name, 'progress': 0, 'status': 'queued', 'error': '', 'path': ''}
        threading.Thread(target=self._convert, args=(jid, source, extension), daemon=True).start()
        return {'id': jid, 'source': source.name, 'target_format': extension.upper()}

    def _convert(self, jid, source, ext):
        image_sources = {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif', '.tif', '.tiff'}
        image_targets = {'png', 'jpg', 'webp', 'bmp', 'gif', 'tiff'}
        target = self._unique_path(OUTPUT / (self._safe_name(source.stem) + '_DOT.' + ext))
        try:
            self._set(jid, status='processing', progress=10)
            if source.suffix.lower() in image_sources and ext in image_targets:
                from PIL import Image, ImageOps
                with Image.open(source) as opened:
                    frame = ImageOps.exif_transpose(opened)
                    frame.seek(0)
                    frame.load()
                    if ext in ('jpg', 'bmp'):
                        if frame.mode in ('RGBA', 'LA') or 'transparency' in frame.info:
                            rgba = frame.convert('RGBA')
                            background = Image.new('RGB', rgba.size, (255, 255, 255))
                            background.paste(rgba, mask=rgba.getchannel('A'))
                            frame = background
                        else: frame = frame.convert('RGB')
                    elif ext in ('png', 'webp'):
                        frame = frame.convert('RGBA' if ('A' in frame.getbands() or 'transparency' in frame.info) else 'RGB')
                    frame.save(target, format={'jpg': 'JPEG', 'tiff': 'TIFF'}.get(ext, ext.upper()), **({'quality': 92} if ext in ('jpg', 'webp') else {}))
            else:
                ffdir = ffmpeg_path()
                if not ffdir: raise RuntimeError('FFmpeg bulunamadı.')
                executable = str(Path(ffdir) / ('ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'))
                cmd = [executable, '-hide_banner', '-loglevel', 'error', '-nostdin', '-i', str(source)]
                if ext == 'mp4': cmd += ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac']
                elif ext == 'webm': cmd += ['-c:v', 'libvpx-vp9', '-c:a', 'libopus']
                elif ext == 'mp3': cmd += ['-vn', '-c:a', 'libmp3lame', '-q:a', '2']
                elif ext == 'm4a': cmd += ['-vn', '-c:a', 'aac', '-b:a', '192k']
                elif ext == 'wav': cmd += ['-vn', '-c:a', 'pcm_s16le']
                elif ext in image_targets: cmd += ['-frames:v', '1', '-update', '1']
                cmd += [str(target)]
                result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=3600)
                if result.returncode: raise RuntimeError(result.stderr[-450:] or 'FFmpeg dönüşüm hatası.')
            if not target.is_file() or target.stat().st_size == 0:
                raise RuntimeError('Çıktı dosyası oluşturulamadı.')
            self._set(jid, status='done', progress=100, path=str(target), title=target.name)
        except Exception as exc:
            try: target.unlink(missing_ok=True)
            except OSError: pass
            self._set(jid, status='error', error=str(exc)[:500])

    def read_clipboard_text(self):
        """Read Unicode clipboard text on Windows, only on explicit user action."""
        if os.name != 'nt': return {'error': 'Pano okuma yalnızca Windows üzerinde kullanılabilir.'}
        try:
            import ctypes
            from ctypes import wintypes
            user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
            CF_UNICODETEXT = 13
            if not user32.OpenClipboard(None): return {'error': 'Pano şu anda kullanılıyor. Tekrar dene.'}
            try:
                handle = user32.GetClipboardData(CF_UNICODETEXT)
                if not handle: return {'text': ''}
                kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
                kernel32.GlobalLock.restype = ctypes.c_void_p
                ptr = kernel32.GlobalLock(handle)
                if not ptr: return {'text': ''}
                try: return {'text': ctypes.wstring_at(ptr)[:8192]}
                finally: kernel32.GlobalUnlock(handle)
            finally: user32.CloseClipboard()
        except Exception as exc: return {'error': 'Pano okunamadı: ' + str(exc)[:160]}

    def _job_output_path(self, jid):
        with self.lock:
            job = self.jobs.get(str(jid))
            if not job or job.get('status') != 'done': return None
            raw = job.get('path')
        if not raw: return None
        path = Path(raw).resolve()
        if not path.exists() or not path.is_relative_to(OUTPUT.resolve()): return None
        return path

    def open_job_output(self, jid):
        path = self._job_output_path(jid)
        if path is None: return {'error': 'Tamamlanan indirme dosyası bulunamadı.'}
        try:
            if os.name == 'nt': os.startfile(str(path))
            else: subprocess.Popen(['xdg-open', str(path)])
            return {'ok': True}
        except Exception as exc: return {'error': str(exc)[:200]}

    def reveal_job_output(self, jid):
        path = self._job_output_path(jid)
        if path is None: return {'error': 'Tamamlanan indirme dosyası bulunamadı.'}
        try:
            if os.name == 'nt':
                if path.is_dir(): os.startfile(str(path))
                else: subprocess.Popen(['explorer.exe', '/select,', str(path)])
            else: subprocess.Popen(['xdg-open', str(path if path.is_dir() else path.parent)])
            return {'ok': True}
        except Exception as exc: return {'error': str(exc)[:200]}

    def open_folder(self):
        if os.name=='nt':os.startfile(OUTPUT)
        else:subprocess.Popen(['xdg-open',str(OUTPUT)])
        return True

if __name__=='__main__':
    api = API()
    window = webview.create_window('DOT Media • Medya Merkezi',str(ROOT/'index.html'),js_api=api,width=1150,height=850,min_size=(820,650),background_color='#09090b',frameless=True,easy_drag=False)
    # Sync when users maximize/restore using Windows keyboard shortcuts too.
    webview.start(debug=False)
