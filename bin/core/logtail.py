#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
# "tail -f" reader for the Beam log file, used by the log viewers. It only
# reads the file at the path it is given, so nothing it does can affect what
# gets logged. It remembers the byte offset already shown and reads only the
# new bytes on each poll, so the whole file is never re-read.

import logging
import os

# How much of the file to show on first open (tail, not the whole file).
INITIAL_TAIL_BYTES = 256 * 1024
INITIAL_MAX_LINES = 1000

FILE_NOT_FOUND_MESSAGE = 'Log file not found yet.'

# poll() results
RESET = 'reset'          # replace the view with `text`
APPEND = 'append'        # append `text`
NOT_FOUND = 'not_found'  # show FILE_NOT_FOUND_MESSAGE (reported once until the file appears)


class LogTail:

    def __init__(self, path):
        self.path = path
        self._offset = 0
        self._initialized = False
        self._reported_not_found = False

    def poll(self):
        """(action, text) for the view, or None when there is nothing new."""
        if not os.path.isfile(self.path):
            return self._not_found()

        if not self._initialized:
            return self._load_initial()

        try:
            size = os.path.getsize(self.path)
        except OSError:
            return None  # temporarily unavailable; retry next tick

        # Truncated or rotated: the old offset is meaningless.
        if size < self._offset:
            self._offset = 0
        if size == self._offset:
            return None

        try:
            with open(self.path, 'rb') as handle:
                handle.seek(self._offset)
                data = handle.read()
                self._offset += len(data)
        except OSError:
            return None
        if not data:
            return None
        return APPEND, data.decode('utf-8', errors='replace')

    def _not_found(self):
        if self._reported_not_found:
            return None
        self._reported_not_found = True
        return NOT_FOUND, FILE_NOT_FOUND_MESSAGE + '\n'

    def _load_initial(self):
        try:
            with open(self.path, 'rb') as handle:
                handle.seek(0, os.SEEK_END)
                size = handle.tell()
                read_size = min(size, INITIAL_TAIL_BYTES)
                handle.seek(size - read_size)
                data = handle.read()
            self._offset = size
        except OSError as error:
            logging.error(error, exc_info=True)
            return self._not_found()

        lines = data.decode('utf-8', errors='replace').splitlines()
        # The tail may start mid-line; drop the partial first line.
        if read_size < size and lines:
            lines = lines[1:]
        if len(lines) > INITIAL_MAX_LINES:
            lines = lines[-INITIAL_MAX_LINES:]

        self._initialized = True
        self._reported_not_found = False
        text = '\n'.join(lines)
        if lines:
            text += '\n'
        return RESET, text
