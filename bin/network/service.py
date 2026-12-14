import asyncio
import json
import logging
import os
import threading
from concurrent.futures import TimeoutError as FutureTimeoutError
from copy import deepcopy

from bin.beamsettings import beamSettings
from bin.beamutils import getBeamHomePath
from bin.core.listeners import ListenerConfig, apply_listener, describe_bind_error
from bin.mutagenutils import readCoverArtData
from bin.network.events import build_event
from bin.network.schema import empty_snapshot, snapshot_from_display_data

try:
    from aiohttp import web
except ImportError:
    web = None


# Seconds a stopping server waits for open requests before closing them.
SHUTDOWN_TIMEOUT = 1.0


def _runner_takes_shutdown_timeout():
    """True if AppRunner accepts shutdown_timeout (aiohttp 3.9+).

    aiohttp 3.8 (e.g. Ubuntu 22.04's python3-aiohttp) takes it on TCPSite
    instead. It does not reject it on AppRunner, but passes it on to every
    connection handler, so every request fails while the port is bound.
    """
    import inspect
    try:
        return 'shutdown_timeout' in inspect.signature(web.BaseRunner.__init__).parameters
    except (TypeError, ValueError):
        return False


class BeamNetworkService(object):

    def __init__(self):
        self._lock = threading.RLock()
        self._clients = set()
        self._loop = None
        self._thread = None
        self._runner = None
        self._site = None
        self._shutdown_future = None
        self._started = False
        self._stopping = False
        self._available = web is not None
        self._sequence = 0
        # Address requested by the last start(); the one actually bound once the
        # bind succeeded (None while stopped or if the bind failed).
        self._bind_config = None
        self._active_config = None
        self._bind_ready = threading.Event()
        self._bind_error = None
        self._latest_snapshot = empty_snapshot(beamSettings)
        self._latest_serialized = json.dumps(self._latest_snapshot, sort_keys=True)

    def _reset_runtime_state(self):
        self._clients = set()
        self._runner = None
        self._site = None
        self._shutdown_future = None
        self._thread = None
        self._loop = None
        self._started = False
        self._stopping = False
        self._active_config = None

    @staticmethod
    def configured_listener():
        """The listener the settings ask for."""
        return ListenerConfig(
            beamSettings.getNetworkServiceEnabled(),
            beamSettings.getNetworkServiceHost(),
            beamSettings.getNetworkServicePort(),
        )

    def is_running(self):
        return self._active_config is not None

    def active_listener(self):
        """ListenerConfig bound right now, or None."""
        return self._active_config

    def client_count(self):
        return len(self._clients)

    def start(self, config=None):
        """Start the listener in the background (does not wait for the bind).

        Without `config`, uses the settings and does nothing when the network
        display is disabled.
        """
        if config is None:
            config = self.configured_listener()
            if not config.enabled:
                return

        if not self._available:
            logging.warning('Beam network service disabled: aiohttp is not installed.')
            return

        if self._started:
            return

        try:
            self._started = True
            self._stopping = False
            self._bind_config = config.normalized()
            self._bind_error = None
            self._bind_ready.clear()
            self._thread = threading.Thread(target=self._run_server, name='BeamNetworkService', daemon=True)
            self._thread.start()
        except Exception as e:
            self._reset_runtime_state()
            logging.error('Beam network service failed to start.', exc_info=True)

    def start_and_wait(self, config, timeout=5.0):
        """Start on `config` and wait for the bind. None on success, else a message."""
        if not self._available:
            return 'The network display needs the aiohttp package, which is not installed.'
        if self._started:
            return 'The network display is already running.'

        self.start(config)
        thread = self._thread
        if not self._bind_ready.wait(timeout):
            return 'Timed out starting the network display on {0}.'.format(config.address())
        if self._bind_error is not None:
            # The server thread is unwinding; let it release everything first.
            if thread is not None:
                thread.join(timeout=5)
            return self._bind_error
        return None

    def apply_config(self, new_config, commit, force=False):
        """Move the running service to `new_config` (see bin/core/listeners.py).

        Blocking: call from a worker thread. `commit(config)` writes the values
        to the settings once the service runs on them.
        """
        return apply_listener(
            new_config,
            self.active_listener(),
            start=self.start_and_wait,
            stop=self.stop,
            commit=commit,
            force=force,
        )

    def stop(self):
        """Stop the service. True once it is fully stopped and its port released."""
        if not self._started:
            return True

        loop = self._loop
        thread = self._thread

        if loop is None or thread is None:
            self._reset_runtime_state()
            return True

        self._stopping = True

        if loop is not None and loop.is_running():
            try:
                future = asyncio.run_coroutine_threadsafe(self._shutdown(), loop)
                self._shutdown_future = future
                future.result(timeout=5)
            except FutureTimeoutError:
                logging.error(
                    'Beam network service graceful shutdown timed out; '
                    'server may still hold the port.'
                )
            except Exception as e:
                logging.error(e, exc_info=True)
            finally:
                self._shutdown_future = None

        if thread.is_alive():
            thread.join(timeout=5)

        if thread.is_alive():
            # Keep _started=True so start() does not spawn a second listener.
            self._started = True
            self._stopping = False
            logging.error(
                'Beam network service thread did not stop within timeout; '
                'port may still be held. Relaunch Beam to recover.'
            )
            return False

        # The server thread's own finally clause also resets runtime state once it
        # unwinds; doing it here guarantees a clean slate for an immediate restart.
        self._reset_runtime_state()
        return True

    def publish_display_state(self, display_data):
        if not self._started:
            return False

        snapshot = snapshot_from_display_data(display_data, beamSettings)
        serialized = json.dumps(snapshot, sort_keys=True)

        with self._lock:
            if serialized == self._latest_serialized:
                return False

            self._latest_snapshot = snapshot
            self._latest_serialized = serialized
            self._sequence += 1
            event = build_event('state.updated', self._sequence, deepcopy(snapshot))

        if self._loop is not None and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self._broadcast(event), self._loop)

        return True

    def get_state_document(self):
        with self._lock:
            return {
                'protocolVersion': self._latest_snapshot['protocolVersion'],
                'schemaVersion': self._latest_snapshot['schemaVersion'],
                'sequence': self._sequence,
                'snapshot': deepcopy(self._latest_snapshot),
            }

    def _loop_exception_handler(self, loop, context):
        # On Windows the ProactorEventLoop logs a ConnectionResetError
        # (WinError 10054) from _ProactorBasePipeTransport._call_connection_lost
        # whenever a browser tab reloads or closes its socket abruptly. It is
        # harmless transport teardown noise, so swallow it; defer anything else
        # to the default handler.
        exception = context.get('exception')
        if isinstance(exception, (ConnectionResetError, ConnectionAbortedError)):
            return
        loop.default_exception_handler(context)

    def _run_server(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.set_exception_handler(self._loop_exception_handler)

        app = web.Application()
        app.router.add_get('/', self._handle_index)
        app.router.add_get('/now-playing', self._handle_now_playing)
        app.router.add_get('/events', self._handle_events)
        app.router.add_get('/media/background/current', self._handle_background)
        app.router.add_get('/media/background/{layer}', self._handle_background)
        app.router.add_get('/media/cover-art/current', self._handle_cover_art)
        app.router.add_static('/static/', self._get_static_directory())

        if _runner_takes_shutdown_timeout():
            runner_options, site_options = {'shutdown_timeout': SHUTDOWN_TIMEOUT}, {}
        else:
            runner_options, site_options = {}, {'shutdown_timeout': SHUTDOWN_TIMEOUT}
        self._runner = web.AppRunner(app, **runner_options)
        config = self._bind_config or self.configured_listener()
        bound = False

        try:
            self._loop.run_until_complete(self._runner.setup())
            self._site = web.TCPSite(
                self._runner,
                config.host,
                config.port,
                # Without SO_REUSEADDR a just-stopped listener lingers in
                # TIME_WAIT and the same port cannot be rebound on an immediate
                # restart (e.g. after changing the port or relaunching Beam),
                # which is what leaves "old" ports apparently still held.
                reuse_address=True,
                **site_options,
            )
            self._loop.run_until_complete(self._site.start())
            bound = True
            self._active_config = config
            self._bind_ready.set()
            logging.info('Beam network service listening on http://{0}'.format(config.address()))
            self._loop.run_forever()
        except Exception as e:
            if not bound:
                # Expected for a busy port or a bad host: one clear line, no traceback.
                self._bind_error = describe_bind_error(e, config)
                logging.error('Beam network service could not start: %s', self._bind_error)
            else:
                logging.error('Beam network service failed while running.', exc_info=True)
        finally:
            self._active_config = None
            if not bound:
                self._bind_ready.set()
            try:
                if self._runner is not None:
                    self._loop.run_until_complete(asyncio.wait_for(self._runner.cleanup(), timeout=3))
            except Exception as e:
                logging.error(e, exc_info=True)
            try:
                self._loop.close()
            finally:
                self._reset_runtime_state()

    async def _shutdown(self):
        await self._finish_accepted_connections()
        clients = list(self._clients)
        # WebSocketResponse.close() sends a close frame and then waits (up to
        # ~10s by default) for the peer's acknowledgement. A browser tab that
        # went to sleep or vanished never acks, so closing clients serially can
        # outlast stop()'s 5s join window - the loop never reaches loop.stop(),
        # the server thread stays alive, and its port is never released. Bound
        # each close so teardown always completes promptly.
        if clients:
            await asyncio.gather(
                *(self._close_client(client, code=1001, message=b'Beam network service shutting down') for client in clients),
                return_exceptions=True,
            )
        self._clients.clear()

        site = self._site
        if site is not None:
            try:
                await site.stop()
            except Exception as e:
                logging.error(e, exc_info=True)
            finally:
                self._site = None

        runner = self._runner
        if runner is not None:
            try:
                await asyncio.wait_for(runner.cleanup(), timeout=3)
            except Exception as e:
                logging.error(e, exc_info=True)
            finally:
                self._runner = None

        current_task = asyncio.current_task()
        pending_tasks = [
            task for task in asyncio.all_tasks(self._loop)
            if task is not current_task and not task.done()
        ]
        for task in pending_tasks:
            task.cancel()
        if pending_tasks:
            await asyncio.gather(*pending_tasks, return_exceptions=True)

        # Stop run_forever() only after aiohttp teardown has completed.
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon(self._loop.stop)

    @staticmethod
    async def _finish_accepted_connections():
        """Let connections that were just accepted finish their setup.

        asyncio accepts a socket at once but sets up its transport (and the
        aiohttp handler) in a task that runs a few loop turns later. If the
        server closes first, that setup fails silently on Python < 3.12
        (asyncio's Server._attach asserts the server is open) and leaves the
        socket open, holding the port, until garbage collection. Giving these
        tasks their turns before closing lets aiohttp see the connections and
        close them in its shutdown.
        """
        for _ in range(3):
            await asyncio.sleep(0)

    async def _close_client(self, client, code=1001, message=b''):
        try:
            await asyncio.wait_for(client.close(code=code, message=message), timeout=2)
        except Exception as e:
            logging.error(e, exc_info=True)

    async def _broadcast(self, event_document):
        clients = list(self._clients)

        for client in clients:
            if client.closed:
                self._clients.discard(client)
                continue

            try:
                await client.send_json(event_document)
            except Exception as e:
                logging.error(e, exc_info=True)
                self._clients.discard(client)

    async def _handle_index(self, request):
        return web.FileResponse(os.path.join(self._get_static_directory(), 'index.html'))

    async def _handle_now_playing(self, request):
        return web.json_response(self.get_state_document())

    async def _handle_events(self, request):
        websocket = web.WebSocketResponse(heartbeat=30)
        await websocket.prepare(request)

        self._clients.add(websocket)
        await websocket.send_json(build_event('session.hello', self._sequence, self.get_state_document()['snapshot']))

        try:
            async for message in websocket:
                if message.type == web.WSMsgType.ERROR:
                    logging.error(websocket.exception(), exc_info=True)
        finally:
            self._clients.discard(websocket)

        return websocket

    def _get_snapshot_background_path(self, layer_name):
        background_data = self._latest_snapshot.get('background', {})
        if layer_name == 'base':
            layer_data = background_data.get('base', {})
            return layer_data.get('currentPath', '') or layer_data.get('sourcePath', '')
        if layer_name == 'overlay':
            layer_data = background_data.get('overlay', {})
            return layer_data.get('currentPath', '') or layer_data.get('sourcePath', '')
        return background_data.get('sourcePath', '')

    def _get_snapshot_background_layer(self, layer_name):
        background_data = self._latest_snapshot.get('background', {})
        if layer_name == 'base':
            return background_data.get('base', {}) or {}
        if layer_name == 'overlay':
            return background_data.get('overlay', {}) or {}

        overlay_layer = background_data.get('overlay', {}) or {}
        if overlay_layer.get('available') and str(overlay_layer.get('mode', '')).lower() == 'replace':
            return overlay_layer
        return background_data.get('base', {}) or {}

    async def _handle_background(self, request):
        layer_name = request.match_info.get('layer', 'current')
        requested_path = request.query.get('path', '')
        requested_kind = str(request.query.get('kind', '')).strip().lower()

        if requested_path:
            layer_data = {
                'kind': requested_kind,
            }
            background_path = requested_path
        else:
            with self._lock:
                layer_data = self._get_snapshot_background_layer(layer_name)
                background_path = self._get_snapshot_background_path(layer_name)

        if str(layer_data.get('kind', '')).lower() == 'coverart' and background_path:
            image_bytes, mime_type = readCoverArtData(background_path)
            if image_bytes:
                return web.Response(
                    body=image_bytes,
                    content_type=mime_type or 'application/octet-stream',
                    headers={'Cache-Control': 'no-store'},
                )

        if background_path and os.path.isfile(background_path):
            return web.FileResponse(background_path)

        raise web.HTTPNotFound()

    async def _handle_cover_art(self, request):
        with self._lock:
            cover_art_path = self._latest_snapshot.get('coverArt', {}).get('sourcePath', '')

        if not cover_art_path:
            raise web.HTTPNotFound()

        image_bytes, mime_type = readCoverArtData(cover_art_path)
        if not image_bytes:
            raise web.HTTPNotFound()

        return web.Response(
            body=image_bytes,
            content_type=mime_type or 'application/octet-stream',
            headers={'Cache-Control': 'no-store'},
        )

    def _get_static_directory(self):
        return os.path.join(getBeamHomePath(), beamSettings.getNetworkServiceWebRoot())
