#!/usr/bin/env python
#
# Checks the listener Apply transaction (bin/core/listeners.py) on the real
# listeners: the network display service and the Icecast/Traktor listener.
#
#   - applying the same port repeatedly, and switching ports back and forth,
#     leaks no sockets and always leaves exactly the new port open
#   - applying a port that is in use (or an invalid host) fails with a
#     message, keeps the previous listener running and leaves the settings
#     unchanged
#   - Icecast: a stale port from the read thread does not undo an Apply

import os
import socket
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print('ok - ' + message)


def free_port():
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(('127.0.0.1', 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def distinct_ports(count):
    ports = set()
    while len(ports) < count:
        ports.add(free_port())
    return list(ports)


def is_open(port):
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.settimeout(0.3)
    try:
        return probe.connect_ex(('127.0.0.1', port)) == 0
    finally:
        probe.close()


def wait_closed(port, timeout=5.0):
    deadline = time.monotonic() + timeout
    while is_open(port) and time.monotonic() < deadline:
        time.sleep(0.05)
    return not is_open(port)


def open_fds():
    for directory in ('/proc/self/fd', '/dev/fd'):
        if os.path.isdir(directory):
            return len(os.listdir(directory))
    return None  # Windows: not measured


def http_ok(port):
    try:
        with urllib.request.urlopen('http://127.0.0.1:{0}/now-playing'.format(port), timeout=3) as response:
            return response.status == 200
    except Exception:
        return False


def occupy(port, host='127.0.0.1'):
    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind((host, port))
    blocker.listen(1)
    return blocker


def test_network_service():
    try:
        import aiohttp  # noqa: F401
    except ImportError:
        print('aiohttp not installed: network display part skipped')
        return

    from bin.core.listeners import ListenerConfig
    from bin.network import BeamNetworkService

    service = BeamNetworkService()
    commits = []
    port_a, port_b, port_busy = distinct_ports(3)
    config_a = ListenerConfig(True, '127.0.0.1', port_a)
    config_b = ListenerConfig(True, '127.0.0.1', port_b)

    try:
        result = service.apply_config(config_a, commits.append)
        check(result.ok and result.active == config_a and is_open(port_a) and http_ok(port_a)
              and commits == [config_a], 'apply starts the network display and commits after the bind')

        baseline_fds = open_fds()
        for _ in range(5):
            result = service.apply_config(config_a, commits.append)
            assert result.ok and not result.changed
        check(is_open(port_a) and len(commits) == 6, 'applying the same settings again does not restart the service')

        for _ in range(3):
            result = service.apply_config(config_a, commits.append, force=True)
            assert result.ok and result.changed and is_open(port_a), result
        check(http_ok(port_a), 'forced re-apply rebinds the same port')

        for _ in range(4):
            for current, previous in ((config_b, config_a), (config_a, config_b)):
                result = service.apply_config(current, commits.append)
                assert result.ok and result.active == current, result
                assert is_open(current.port) and wait_closed(previous.port), (current, previous)
        check(http_ok(port_a), 'switching ports back and forth leaves only the new port open')

        if baseline_fds is not None:
            leaked = open_fds() - baseline_fds
            check(leaked <= 2, 'no sockets leaked across {0} restarts ({1:+d} fds)'.format(11, leaked))

        blocker = occupy(port_busy)
        try:
            commits_before = list(commits)
            result = service.apply_config(ListenerConfig(True, '127.0.0.1', port_busy), commits.append)
            check(not result.ok and 'in use' in result.message, 'a busy port fails with: ' + result.message)
            check(result.active == config_a and service.active_listener() == config_a and http_ok(port_a),
                  'the previous listener is running again after the failed apply')
            check(commits == commits_before, 'settings are not committed when the apply fails')
        finally:
            blocker.close()

        result = service.apply_config(ListenerConfig(True, 'not a host!', port_b), commits.append)
        check(not result.ok and not result.changed and http_ok(port_a),
              'an invalid host is rejected before the running listener is touched')

        result = service.apply_config(ListenerConfig(False, '127.0.0.1', port_a), commits.append)
        check(result.ok and result.active is None and wait_closed(port_a) and commits[-1].enabled is False,
              'disabling stops the service and releases its port')

        blocker = occupy(port_busy)
        try:
            result = service.apply_config(ListenerConfig(True, '127.0.0.1', port_busy), commits.append)
            check(not result.ok and result.active is None and not service.is_running(),
                  'enabling on a busy port fails cleanly from the stopped state')
        finally:
            blocker.close()
    finally:
        service.stop()


def test_icecast():
    from bin.modules import icecastmodule

    if icecastmodule.create_request_handler is None:
        # traktor_nowplaying is optional; any handler exercises the socket logic.
        import http.server

        def create_request_handler(callbacks=None):
            return http.server.BaseHTTPRequestHandler
        icecastmodule.create_request_handler = create_request_handler

    port_a, port_b, port_busy = distinct_ports(3)
    saved = []

    result = icecastmodule.apply_port(port_a, saved.append)
    check(result.ok and saved == [port_a] and not is_open(port_a),
          'Icecast idle: the port is checked and saved, not bound')

    # The Icecast listener binds all interfaces, so the blocker does too.
    blocker = occupy(port_busy, '')
    try:
        result = icecastmodule.apply_port(port_busy, saved.append)
        check(not result.ok and saved == [port_a], 'Icecast idle: a busy port is refused and not saved')
    finally:
        blocker.close()

    try:
        icecastmodule.run(4, [], port=port_a)
        check(is_open(port_a), 'Icecast listener runs on the saved port')

        result = icecastmodule.apply_port(port_b, saved.append)
        check(result.ok and is_open(port_b) and wait_closed(port_a) and saved[-1] == port_b,
              'Icecast apply moves the running listener')

        icecastmodule.run(4, [], port=port_a)  # read thread still holds the old setting
        check(is_open(port_b) and not is_open(port_a), 'a stale port from the read thread does not undo the apply')
        icecastmodule.run(4, [], port=port_b)
        check(icecastmodule.run.appliedPort is None, 'the read thread catches up with the applied port')

        for _ in range(3):
            for current, previous in ((port_a, port_b), (port_b, port_a)):
                result = icecastmodule.apply_port(current, saved.append)
                assert result.ok and is_open(current) and wait_closed(previous), result
                icecastmodule.run(4, [], port=current)
        check(is_open(port_b), 'Icecast port switching back and forth works')

        blocker = occupy(port_busy, '')
        try:
            saved_before = list(saved)
            result = icecastmodule.apply_port(port_busy, saved.append)
            check(not result.ok and is_open(port_b) and saved == saved_before,
                  'Icecast busy port: listener stays on the old port, setting unchanged')
        finally:
            blocker.close()
    finally:
        with icecastmodule._listener_lock:
            icecastmodule._stop_listener()


def main():
    temp_home = tempfile.mkdtemp(prefix='beam-listener-')
    for variable in ('HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA'):
        os.environ[variable] = temp_home
    os.chdir(ROOT)

    from bin.beamsettings import beamSettings
    beamSettings.loadConfig()
    # Failed binds are expected here; keep their error lines out of the
    # smoke-runner output, which treats ERROR lines as failures.
    import logging
    logging.getLogger().setLevel(logging.CRITICAL)

    test_network_service()
    test_icecast()
    print('Listener apply smoke test passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
