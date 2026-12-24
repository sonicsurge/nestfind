"""Gunicorn loads this file by itself when it starts in the backend folder.

The Next.js server keeps idle connections to Django for 4 seconds and reuses them.
Gunicorn closes them after 2 seconds by default, so a request sent in between hit a
closed connection and failed. Django must be the side that waits longer.
"""

keepalive = 15
