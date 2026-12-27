"""Windows game library and measured benchmarks, stored only in SkyTune AppData.

Games are selected explicitly. Discovery reads launcher metadata; it never executes
install scripts, follows launch commands or edits another game's configuration.
"""
from datetime import datetime, timezone
from hashlib import sha256
import csv
import ctypes
import io
import json
import os
from pathlib import Path
import re
import subprocess
from uuid import uuid4

import msfs_tweaker as sim
from trimline_workspace import write_json


def process_name(value):
    if (not isinstance(value, str) or not 5 <= len(value) <= 240 or
            value != value.strip() or not value.lower().endswith('.exe') or
            any(ord(c) < 32 or c in '<>:"/\\|?*' for c in value) or value.startswith('-')):
        raise ValueError('Choose a Windows game executable (.exe).')
    return value


def executable_path(value):
    if not isinstance(value, str) or not os.path.isabs(value) or len(value) > 16000:
        raise ValueError('Choose the game executable with Browse.')
    file = Path(value)
    process_name(file.name)
    if not file.is_file():
        raise ValueError('The game executable is missing. Choose its new location.')
    if file.is_symlink() or file.stat().st_size < 2:
        raise ValueError('Choose the game executable directly.')
    with file.open('rb') as stream:
        if stream.read(2) != b'MZ':
            raise ValueError('This file is not a Windows executable.')
    return str(file.resolve())


def clean_text(value, length, label, required=False):
    if not isinstance(value, str) or len(value) > length or any(ord(c) < 32 and c not in '\n\t' for c in value):
        raise ValueError(f'Enter a valid {label} (up to {length} characters).')
    value = value.strip()
    if required and not value:
        raise ValueError(f'Enter a {label}.')
    return value


def game_id(file):
    return sha256(os.fsencode(os.path.normcase(os.path.realpath(file)))).hexdigest()[:24]


def read_store(file, default, limit=2 * 1024 * 1024):
    if not file.exists():
        return default
    try:
        if file.is_symlink() or file.stat().st_size > limit:
            raise ValueError()
        return json.loads(file.read_text(encoding='utf-8'))
    except (OSError, ValueError, RecursionError) as error:
        raise ValueError('SkyTune could not read the game library. Keep the AppData files for recovery; they have not been replaced.') from error


def running(process):
    process_name(process)
    if os.name != 'nt':
        return None
    try:
        result = subprocess.run(['tasklist', '/FI', f'IMAGENAME eq {process}', '/FO', 'CSV', '/NH'],
                                capture_output=True, text=True, errors='replace', timeout=8,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            return None
        return any(row and row[0].casefold() == process.casefold() for row in csv.reader(io.StringIO(result.stdout)))
    except (OSError, subprocess.TimeoutExpired):
        return None


def process_image(pid):
    """Query only the image path; never request injection or process-write rights."""
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]; kernel.OpenProcess.restype = w.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    kernel.QueryFullProcessImageNameW.restype = w.BOOL
    kernel.CloseHandle.argtypes = [w.HANDLE]; kernel.CloseHandle.restype = w.BOOL
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        value = ctypes.create_unicode_buffer(32768); size = w.DWORD(len(value))
        return value.value if kernel.QueryFullProcessImageNameW(handle, 0, value, ctypes.byref(size)) else None
    finally:
        kernel.CloseHandle(handle)


def game_process_id(executable):
    if os.name != 'nt':
        return None
    name = process_name(Path(executable).name)
    try:
        result = subprocess.run(['tasklist', '/FI', f'IMAGENAME eq {name}', '/FO', 'CSV', '/NH'],
                                capture_output=True, text=True, errors='replace', timeout=8,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            return None
        found, unknown = [], False
        for row in csv.reader(io.StringIO(result.stdout)):
            if len(row) < 2 or row[0].casefold() != name.casefold() or not row[1].isdecimal():
                continue
            image = process_image(int(row[1]))
            if image is None:
                unknown = True
            elif os.path.normcase(os.path.realpath(image)) == os.path.normcase(os.path.realpath(executable)):
                found.append(int(row[1]))
        if len(found) > 1:
            raise ValueError('More than one copy of this game is running. Close the extra copy before recording.')
        return found[0] if found else (None if unknown else 0)
    except (OSError, subprocess.TimeoutExpired):
        return None


def vdf(text):
    """Read the small quoted key/value subset used by Steam library manifests."""
    tokens = re.findall(r'"((?:\\.|[^"\\])*)"|([{}])', text)
    root, stack, key = {}, [], None
    current = root
    for string, brace in tokens:
        if brace == '{':
            if key is None or len(stack) >= 12:
                raise ValueError('Invalid Steam manifest.')
            child = {}; current[key] = child; stack.append(current); current = child; key = None
        elif brace == '}':
            if key is not None or not stack:
                raise ValueError('Invalid Steam manifest.')
            current = stack.pop()
        else:
            value = string.replace('\\\\', '\\').replace('\\"', '"')
            if key is None:
                key = value
            else:
                current[key] = value; key = None
    if stack or key is not None:
        raise ValueError('Invalid Steam manifest.')
    return root


def steam_roots():
    roots = []
    if os.name == 'nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as key:
                roots.append(Path(winreg.QueryValueEx(key, 'SteamPath')[0]))
        except OSError:
            pass
    for variable in ('ProgramFiles(x86)', 'ProgramFiles'):
        if os.environ.get(variable):
            roots.append(Path(os.environ[variable]) / 'Steam')
    return list(dict.fromkeys(roots))


def epic_installs(directories=None):
    """Read standard Epic .item metadata; newer/unknown formats use manual EXE selection."""
    if directories is None:
        base = os.environ.get('ProgramData')
        directories = [Path(base) / 'Epic/EpicGamesLauncher/Data/Manifests'] if base else []
    found = []
    for directory in directories:
        for file in sorted(Path(directory).glob('*.item'))[:1000]:
            try:
                data = read_store(file, {}, 262144)
                if not isinstance(data, dict) or data.get('bIsIncompleteInstall') is True:
                    continue
                appid = data['AppName']
                if not isinstance(appid, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,180}', appid):
                    continue
                # This is metadata only. LaunchExecutable/LaunchCommand are never executed.
                found.append({'id': 'epic:' + appid, 'name': data['DisplayName'],
                              'folder': data['InstallLocation'], 'store': 'Epic Games'})
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                continue
    return found


def gog_installs():
    """Read GOG's installed-game registry keys, without invoking a launcher or uninstaller."""
    if os.name != 'nt':
        return []
    import winreg
    found = []
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(hive, r'SOFTWARE\GOG.com\Games', 0, winreg.KEY_READ | view) as games:
                    for index in range(min(winreg.QueryInfoKey(games)[0], 1000)):
                        try:
                            appid = winreg.EnumKey(games, index)
                            if not re.fullmatch(r'[0-9]{1,30}', appid):
                                continue
                            with winreg.OpenKey(games, appid) as game:
                                try:
                                    if winreg.QueryValueEx(game, 'dependsOn')[0]:
                                        continue
                                except OSError:
                                    pass
                                found.append({'id': 'gog:' + appid, 'name': winreg.QueryValueEx(game, 'gameName')[0],
                                              'folder': winreg.QueryValueEx(game, 'path')[0], 'store': 'GOG'})
                        except OSError:
                            continue
            except OSError:
                continue
    return found


def performance_insights(metrics):
    """Describe a measured sample without guessing CPU/GPU bottlenecks or promised gains."""
    fps, low, tail = metrics['present_fps'], metrics['low_1_fps'], metrics['p99_ms']
    notes = []
    if low < fps * 0.65:
        notes.append('Frame delivery varies: the 1% low is well below the average. Repeat a warmed-up scene, then compare one change at a time.')
    else:
        notes.append('The average and 1% low are relatively close in this sample. Repeat the scene to check whether that consistency holds.')
    if fps < 60:
        notes.append('For a higher frame rate, compare the in-game graphics preset or render scale first. Use the next test to see whether the change helps.')
    else:
        notes.append('For steadier motion, compare a sensible in-game frame cap with your uncapped baseline. Measure the effect on 1% lows too.')
    notes.append(f'The slowest 1% of presented intervals start near {tail:g} ms. This sample alone cannot identify a CPU or GPU limit.')
    return notes


class GameLibrary:
    def __init__(self):
        self.root = Path(sim.skytune_data_dir()) / 'games'
        self.file = self.root / 'library.json'
        self.discovered = {}

    def _items(self):
        data = read_store(self.file, {'version': 1, 'items': []})
        if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('items'), list) or len(data['items']) > 500:
            raise ValueError('The game library has an unsupported format. It has not been changed.')
        for row in data['items']:
            if (not isinstance(row, dict) or not isinstance(row.get('exe'), str) or not os.path.isabs(row['exe']) or
                    row.get('id') != game_id(row['exe']) or not isinstance(row.get('name'), str)):
                raise ValueError('A game library entry is invalid. The library has not been changed.')
            process_name(Path(row['exe']).name)
        return data['items']

    def _save(self, items):
        write_json(self.file, {'version': 1, 'items': items})

    def list(self):
        return {'items': sorted([{**row, 'process': Path(row['exe']).name, 'available': Path(row['exe']).is_file()}
                                 for row in self._items()], key=lambda row: (not row.get('favourite'), row['name'].casefold()))}

    def get(self, item_id, available=True):
        row = next((row for row in self._items() if row['id'] == item_id), None)
        if row is None:
            raise ValueError('Choose a game from the library first.')
        if available:
            executable_path(row['exe'])
        return {**row, 'process': Path(row['exe']).name}

    def add(self, exe, name='', steam_id=''):
        file = executable_path(exe)
        if steam_id and steam_id not in self.discovered:
            raise ValueError('Scan installed games again before adding this game.')
        if steam_id:
            folder = Path(self.discovered[steam_id]['folder']).resolve()
            if not Path(file).is_relative_to(folder):
                raise ValueError('Choose the executable inside the selected game installation folder.')
        name = clean_text(name or (self.discovered.get(steam_id) or {}).get('name') or Path(file).stem, 80, 'game name', True)
        items = self._items()
        identifier = game_id(file)
        existing = next((row for row in items if row['id'] == identifier), None)
        if existing is not None and steam_id:
            existing.update(steam_id=steam_id, store=self.discovered[steam_id].get('store', 'Steam'))
            self._save(items)
        elif existing is None:
            if len(items) >= 500:
                raise ValueError('The library holds up to 500 games. Remove an entry before adding another.')
            items.append({'id': identifier, 'name': name, 'exe': file, 'favourite': False, 'notes': '', 'steam_id': steam_id,
                          'store': (self.discovered.get(steam_id) or {}).get('store', 'Windows')})
            self._save(items)
        return self.get(identifier)

    def update(self, item_id, name, notes='', favourite=False):
        self.get(item_id, False)
        if type(favourite) is not bool:
            raise ValueError('Choose a favourite setting.')
        name = clean_text(name, 80, 'game name', True)
        notes = clean_text(notes, 2000, 'settings note')
        items = self._items()
        for row in items:
            if row['id'] == item_id:
                row.update(name=name, notes=notes, favourite=favourite)
        self._save(items)
        return self.get(item_id, False)

    def remove(self, item_id):
        self.get(item_id, False)
        self._save([row for row in self._items() if row['id'] != item_id])
        return {'removed': True}

    def discover(self, roots=None, extra=None):
        libraries = set()
        for root in steam_roots() if roots is None else roots:
            root = Path(root)
            if (root / 'steamapps').is_dir():
                libraries.add(root)
            file = root / 'steamapps' / 'libraryfolders.vdf'
            try:
                if not file.is_symlink() and file.stat().st_size <= 262144:
                    values = vdf(file.read_text(encoding='utf-8-sig')).get('libraryfolders', {})
                    for row in values.values():
                        value = row.get('path') if isinstance(row, dict) else row
                        if isinstance(value, str) and os.path.isabs(value):
                            libraries.add(Path(value))
            except (OSError, ValueError, AttributeError):
                continue
        found = {}
        for library in sorted(libraries)[:32]:
            for file in sorted((library / 'steamapps').glob('appmanifest_*.acf'))[:1000]:
                try:
                    if file.is_symlink() or file.stat().st_size > 262144:
                        continue
                    data = vdf(file.read_text(encoding='utf-8-sig'))['AppState']
                    appid, install = data['appid'], data['installdir']
                    if not isinstance(appid, str) or not appid.isascii() or not appid.isdecimal():
                        continue
                    if not isinstance(install, str) or not install or any(c in install for c in '/\\:') or install in ('.', '..'):
                        continue
                    folder = (library / 'steamapps' / 'common' / install).resolve()
                    if not folder.is_dir() or not folder.is_relative_to((library / 'steamapps' / 'common').resolve()):
                        continue
                    found[appid] = {'id': appid, 'name': clean_text(data['name'], 80, 'game name', True), 'folder': str(folder), 'store': 'Steam'}
                except (OSError, ValueError, TypeError, KeyError):
                    continue
        additions = epic_installs() + gog_installs() if extra is None and roots is None else (extra or [])
        for row in additions[:2000]:
            try:
                if not isinstance(row, dict) or row.get('store') not in ('Epic Games', 'GOG'):
                    continue
                identifier = row['id']
                if not isinstance(identifier, str) or not re.fullmatch(r'(?:epic:[A-Za-z0-9_.-]{1,180}|gog:[0-9]{1,30})', identifier):
                    continue
                folder = Path(row['folder'])
                if not folder.is_absolute() or not folder.is_dir():
                    continue
                found[identifier] = {'id': identifier, 'name': clean_text(row['name'], 80, 'game name', True),
                                     'folder': str(folder.resolve()), 'store': row['store']}
            except (ValueError, OSError, TypeError, KeyError):
                continue
        self.discovered = found
        return {'items': sorted(found.values(), key=lambda row: row['name'].casefold())}

    def benchmarks(self, item_id):
        self.get(item_id, False)
        data = read_store(self.root / item_id / 'benchmarks.json', [], 4 * 1024 * 1024)
        if not isinstance(data, list) or any(not isinstance(row, dict) or row.get('game_id') != item_id for row in data):
            raise ValueError('The saved benchmarks could not be read. They have not been replaced.')
        return {'items': data}

    def save_benchmark(self, item_id, name, scene, settings, metrics):
        game = self.get(item_id)
        rows = self.benchmarks(item_id)['items']
        row = {'id': uuid4().hex, 'game_id': item_id, 'game': game['name'],
               'created': datetime.now(timezone.utc).isoformat(), 'name': clean_text(name, 80, 'test name', True),
               'scene': clean_text(scene, 300, 'test conditions'), 'settings': clean_text(settings, 1000, 'settings summary'),
               'metrics': metrics}
        write_json(self.root / item_id / 'benchmarks.json', [row, *rows][:100])
        return row

    def compare(self, item_id, first_id, second_id):
        rows = self.benchmarks(item_id)['items']
        first = next((row for row in rows if row['id'] == first_id), None)
        second = next((row for row in rows if row['id'] == second_id), None)
        if not first or not second or first_id == second_id:
            raise ValueError('Choose two different tests from this game.')
        changes = [{'label': label, 'before': first['metrics'][key], 'after': second['metrics'][key],
                    'delta': round(second['metrics'][key] - first['metrics'][key], 2)}
                   for key, label in (('present_fps', 'Presented FPS'), ('low_1_fps', '1% low FPS'), ('p99_ms', '99th percentile interval (ms)'))]
        warnings = []
        if not first['scene'] or first['scene'].casefold() != second['scene'].casefold():
            warnings.append('Test conditions differ or are missing. Repeat the same scene for a useful comparison.')
        if first['metrics']['duration'] != second['metrics']['duration']:
            warnings.append('Recording lengths differ.')
        return {'first': first, 'second': second, 'changes': changes, 'warnings': warnings}


READINESS_STATES = {'ready': 'Ready to test', 'attention': 'Needs attention', 'unavailable': 'Unavailable'}

STAGES = ('Baseline', 'Changed one option', 'Compared', 'Repeat to confirm')


def next_step(runs, first_id=None, second_id=None):
    """Describe the next useful test in the measure-change-compare loop."""
    if not runs:
        return {'stage': STAGES[0], 'text': 'Record a baseline of a repeatable scene and save it.',
                'done': False, 'index': 0}
    if len(runs) == 1:
        return {'stage': STAGES[1], 'text': 'Change one option in the game, then record the same scene again.',
                'done': False, 'index': 1}
    if not first_id or not second_id or first_id == second_id:
        return {'stage': STAGES[1], 'text': 'Change one option in the game, then record the same scene again.',
                'done': False, 'index': 1}
    return {'stage': STAGES[3], 'text': 'Repeat the same change once more to confirm it holds.',
            'done': False, 'index': 3}


def workflow(runs, first_id=None, second_id=None):
    step = next_step(runs, first_id, second_id)
    return {'stage': step['stage'], 'next': step['text'], 'index': step['index'],
            'steps': [{'name': name, 'current': index == step['index'], 'done': index < step['index']}
                      for index, name in enumerate(STAGES)]}


def graphics_api(folder):
    """Read a graphics API hint from the game's own folder. Nothing is launched or written."""
    try:
        names = {entry.name.casefold() for entry in Path(folder).iterdir()}
    except OSError:
        return ''
    if {'dxvk.conf', 'd3d12.dll', 'd3d12core.dll'} & names:
        return 'DirectX 12'
    if 'vulkan-1.dll' in names:
        return 'Vulkan'
    if 'dxgi.dll' in names or 'd3d11.dll' in names:
        return 'DirectX 11'
    return ''


def readiness_checks(game, driver, available, runs, last_test):
    """Describe what can be checked for a library entry without claiming a feature is installed."""
    folder = os.path.dirname(game['exe'])
    api = graphics_api(folder)
    recording = driver.get('recording') or {}
    supported = recording.get('supported') is True
    driver_ready = supported and not recording.get('needs_attention')
    checks = [
        {'id': 'game_files', 'label': 'Game files', 'state': 'ready' if available else 'unavailable',
         'detail': 'Executable found in its folder.' if available else 'The executable is missing. Choose its new location.'},
        {'id': 'recording', 'label': 'Performance recorder',
         'state': 'ready' if supported else ('attention' if recording else 'unavailable'),
         'detail': ('Recording is ready for this game.' if supported else
                    ('The recorder needs attention before a new recording.' if recording else
                     'Run a driver check to see whether recording is supported here.'))},
        {'id': 'driver', 'label': 'Driver settings', 'state': 'ready' if driver_ready else 'unavailable',
         'detail': 'Supported driver controls are available.' if driver_ready else
                   'Not checked yet. Run a driver check in this game to see its profile.'},
        {'id': 'benchmarks', 'label': 'Saved tests', 'state': 'ready' if runs else 'attention',
         'detail': f'{runs} saved test{"s" if runs != 1 else ""}.' if runs else
                   'No saved test yet. Record a baseline before changing settings.'},
    ]
    if api:
        checks.append({'id': 'graphics_api', 'label': 'Graphics API', 'state': 'ready',
                       'detail': f'Looks like {api}, read from the game folder.'})
    warnings = []
    if not available:
        warnings.append('The game executable is missing. Restore it before recording.')
    if not runs:
        warnings.append('Record a baseline of the same scene before changing settings.')
    if not last_test:
        warnings.append('No saved test has a comparison yet. Save a baseline, change one option and record again.')
    if any(check['state'] == 'unavailable' for check in checks if check['id'] in ('recording', 'driver')):
        warnings.append('A supported recorder or driver profile is needed for some checks. Other games still work in the library.')
    states = [check['state'] for check in checks]
    # A driver check that has not been run needs attention; only a missing game file makes the game unavailable.
    state = 'unavailable' if not available else ('ready' if set(states) == {'ready'} else 'attention')
    return {'id': game['id'], 'name': game['name'], 'state': state, 'label': READINESS_STATES[state],
            'api': api, 'checks': checks, 'warnings': warnings}
