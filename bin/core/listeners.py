#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# Apply a new configuration to a network listener (the network display, the
# Icecast/Traktor listener) as one transaction:
#
#   1. validate the new host/port
#   2. stop the running listener and wait until its socket is really closed
#   3. bind the new listener and wait for the bind result
#   4. only then write the new values to the settings (commit)
#
# If the bind fails, the previous listener is started again and the settings
# are left untouched, so a typo or a port in use never leaves Beam without a
# listener or with settings that do not match what is running.
#
# The listener itself is abstracted as two callables (start/stop), so the same
# transaction serves the aiohttp network service and the socketserver-based
# Icecast listener. Run it off the UI thread (Scheduler.run_in_worker): it
# blocks while sockets close and bind.
#
# History: live per-field restarts leaked the network display port and let the
# port drift between profiles (23692db); enable/disable did not start or stop
# the service cleanly (a1a1f56). Hence an explicit, staged Apply.

import errno
import ipaddress
import logging
import re
import socket
import time
from dataclasses import dataclass, replace
from typing import Callable, Optional

ALL_INTERFACES = ('', '0.0.0.0', '::')

_HOSTNAME_RE = re.compile(r'^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$')
_ADDRESS_IN_USE = {errno.EADDRINUSE, 48, 98, 10048}
_ADDRESS_NOT_AVAILABLE = {errno.EADDRNOTAVAIL, 49, 99, 10049}


@dataclass(frozen=True)
class ListenerConfig:
    enabled: bool
    host: str
    port: int

    def normalized(self):
        host = str(self.host or '').strip()
        try:
            port = int(self.port)
        except (TypeError, ValueError):
            port = self.port
        return replace(self, enabled=bool(self.enabled), host=host, port=port)

    def address(self):
        return '{0}:{1}'.format(self.host or '0.0.0.0', self.port)


@dataclass(frozen=True)
class ApplyResult:
    ok: bool
    message: str
    active: Optional[ListenerConfig]  # what is running after the apply (None: stopped)
    changed: bool = False             # True if the listener was restarted or stopped


def validate_listener_config(config):
    """List of human-readable problems (empty if the config can be applied)."""
    errors = []
    try:
        port = int(config.port)
        if not 1 <= port <= 65535:
            errors.append('Port must be between 1 and 65535.')
    except (TypeError, ValueError):
        errors.append('Port must be a number.')

    host = str(config.host or '').strip()
    if host not in ALL_INTERFACES:
        try:
            ipaddress.ip_address(host)
        except ValueError:
            if not _HOSTNAME_RE.match(host):
                errors.append("'{0}' is not a valid host name or IP address.".format(host))
    return errors


def describe_bind_error(error, config):
    code = getattr(error, 'errno', None)
    if code in _ADDRESS_IN_USE:
        return 'Port {0} is in use by another program.'.format(config.port)
    if code in _ADDRESS_NOT_AVAILABLE:
        return "Address '{0}' does not belong to this computer.".format(config.host)
    if isinstance(error, socket.gaierror):
        return "Host '{0}' could not be resolved.".format(config.host)
    if code in (errno.EACCES, 13, 10013):
        # Windows reports a port held by another program (our exclusive probe,
        # or a socket bound with SO_EXCLUSIVEADDRUSE) and ports reserved by
        # Windows (Hyper-V/WSL excluded ranges) as WSAEACCES, not as in use.
        if _is_unprivileged_port(config.port):
            return 'Port {0} is in use by another program or reserved by the system.'.format(config.port)
        return 'Permission denied for port {0} (ports below 1024 may need admin rights).'.format(config.port)
    return 'Could not listen on {0}: {1}'.format(config.address(), error)


def _is_unprivileged_port(port):
    try:
        return int(port) >= 1024
    except (TypeError, ValueError):
        return False


def _probe_host(host):
    return '' if host in ALL_INTERFACES else host


def port_is_free(host, port):
    """True if a listener could bind host:port right now."""
    return check_port_available(ListenerConfig(True, host, port)) is None


def check_port_available(config):
    """None if config's port can be bound, otherwise a message."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind((_probe_host(config.host), int(config.port)))
        return None
    except OSError as error:
        return describe_bind_error(error, config)
    finally:
        probe.close()


def wait_until_port_free(host, port, timeout=3.0, interval=0.05):
    deadline = time.monotonic() + timeout
    while True:
        if port_is_free(host, port):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(interval)


def apply_listener(new_config, active, start, stop, commit,
                   wait_free: Callable = wait_until_port_free, force=False):
    """Move a listener from `active` (running config or None) to `new_config`.

    start(config) -> None on success or an error message; it must return only
                     once the socket is bound (or the bind failed).
    stop()        -> True once the listener and its socket are gone.
    commit(config)   writes the applied values to the settings; called only
                     after the listener is in the new state.
    force            restart even if `new_config` is already running.
    """
    new_config = new_config.normalized()

    errors = validate_listener_config(new_config) if new_config.enabled else []
    if errors:
        return ApplyResult(False, errors[0], active)

    if not new_config.enabled:
        if active is not None and not stop():
            return ApplyResult(False, 'The listener did not stop. Restart Beam to free port {0}.'.format(active.port), active)
        commit(new_config)
        return ApplyResult(True, 'Stopped.', None, changed=active is not None)

    if active is not None and active == new_config and not force:
        commit(new_config)
        return ApplyResult(True, 'Listening on {0}.'.format(new_config.address()), active)

    if active is not None:
        if not stop():
            return ApplyResult(False, 'The listener did not stop. Restart Beam to free port {0}.'.format(active.port), active)
        if not wait_free(active.host, active.port):
            # Not fatal: binding the new address reports any real conflict.
            logging.warning('Listener on %s still looked busy after stopping.', active.address())

    error = start(new_config)
    if error is None:
        commit(new_config)
        return ApplyResult(True, 'Listening on {0}.'.format(new_config.address()), new_config, changed=True)

    logging.error('Listener apply failed for %s: %s', new_config.address(), error)
    restored = None
    if active is not None:
        restore_error = start(active)
        if restore_error is None:
            restored = active
        else:
            logging.error('Could not restore listener on %s: %s', active.address(), restore_error)
            error = '{0} The previous listener on {1} could not be restarted either.'.format(error, active.address())
    return ApplyResult(False, error, restored, changed=restored is None and active is not None)
