"""iPhones and iOS simulators: list them, pick one, install, launch, remove.

Phones come from `xcrun devicectl`, simulators from `xcrun simctl`. A device
is named by its UDID, the id `flutter run -d` takes too. Only a paired phone
that is reachable (by cable or the network) and a booted simulator count as
ready: those are the ones an install can reach without someone at the device.
"""
import json
import os
import sys
import tempfile

from . import output, proc, toolchain
from .errors import MkitError, UsageError


def _xcrun(*args, timeout=120, check=True):
    return proc.run([toolchain.tool('xcrun'), *args], check=check, timeout=timeout)


def phones():
    """[{"id", "type": "iphone", "state", "model"}] for paired iPhones and iPads."""
    fd, path = tempfile.mkstemp(suffix='.json', prefix='mkit-devicectl-')
    os.close(fd)
    try:
        _xcrun('devicectl', 'list', 'devices', '--json-output', path, '--quiet', check=False)
        with open(path, encoding='utf-8') as f:
            listed = (json.load(f).get('result') or {}).get('devices', [])
    except (OSError, ValueError):
        listed = []
    finally:
        os.unlink(path)
    found = []
    for d in listed:
        hw, conn = d.get('hardwareProperties') or {}, d.get('connectionProperties') or {}
        if hw.get('platform') != 'iOS' or hw.get('reality') != 'physical':
            continue
        reachable = conn.get('pairingState') == 'paired' and bool(conn.get('transportType')) \
            and conn.get('tunnelState') != 'unavailable'
        found.append({'id': hw.get('udid') or d.get('identifier'), 'type': 'iphone',
                      'state': 'device' if reachable else 'unavailable',
                      'model': (d.get('deviceProperties') or {}).get('name') or hw.get('marketingName') or ''})
    return found


def simulators():
    """[{"id", "type": "simulator", "state", "model"}] for booted simulators."""
    try:
        listed = json.loads(_xcrun('simctl', 'list', 'devices', 'booted', '-j', check=False) or '{}')
    except ValueError:
        return []
    return [{'id': s['udid'], 'type': 'simulator', 'state': 'device', 'model': s.get('name', '')}
            for group in (listed.get('devices') or {}).values() for s in group
            if s.get('state') == 'Booted']


def devices():
    return phones() + simulators()


def pick(want=None, udid=None):
    """One ready iOS device. want: 'phone' | 'simulator' | None. Asks at a
    terminal when several match; anywhere else that is an error naming --device."""
    listed = devices()
    if udid:
        match = next((d for d in listed if d['id'] == udid and d['state'] == 'device'), None)
        if not match:
            raise MkitError(f'iOS device {udid} is not connected and ready', code='NO_DEVICE')
        return match
    ready = [d for d in listed if d['state'] == 'device']
    if want:
        ready = [d for d in ready if (d['type'] == 'simulator') == (want == 'simulator')]
    if not ready:
        what = {'phone': 'iPhone', 'simulator': 'booted simulator'}.get(want, 'iPhone or booted simulator')
        raise MkitError(f'no {what} connected', code='NO_DEVICE',
                        hint='Plug in an iPhone you have trusted this Mac on (Developer Mode on), or '
                             'boot a simulator: open -a Simulator.')
    if len(ready) == 1:
        return ready[0]
    out = output.out
    if out.json or not sys.stdin.isatty():
        raise UsageError(f'{len(ready)} iOS devices ({", ".join(d["id"] for d in ready)}); pass --device UDID',
                         code='SEVERAL_DEVICES')
    out.line()
    for i, d in enumerate(ready, 1):
        out.line(f'  {i}) {d["model"]}  ({d["id"]}, {d["type"]})')
    choice = input(f'\nWhich one? (1-{len(ready)}, Enter for 1) ').strip() or '1'
    try:
        return ready[int(choice) - 1]
    except (ValueError, IndexError):
        raise UsageError(f'not one of the choices: {choice}') from None


def install(device, app):
    if device['type'] == 'simulator':
        _xcrun('simctl', 'install', device['id'], str(app), timeout=600)
    else:
        _xcrun('devicectl', 'device', 'install', 'app', '--device', device['id'], str(app), timeout=600)


def launch(device, bundle):
    if device['type'] == 'simulator':
        _xcrun('simctl', 'launch', '--terminate-running-process', device['id'], bundle)
    else:
        _xcrun('devicectl', 'device', 'process', 'launch', '--terminate-existing',
               '--device', device['id'], bundle)


def uninstall(device, bundle):
    """Remove the app and its data, so the next install is a first run.
    True if something was removed."""
    if device['type'] == 'simulator':
        text = _xcrun('simctl', 'uninstall', device['id'], bundle, check=False)
    else:
        text = _xcrun('devicectl', 'device', 'uninstall', 'app', '--device', device['id'], bundle, check=False)
    return 'error' not in text.lower()
