"""
Copy this file into the PythonAnywhere Web tab WSGI file
(/var/www/YOURNAME_pythonanywhere_com_wsgi.py).

Replace YOURNAME. Do not put SECRET_KEY or OPENAI_API_KEY here.
Create /home/YOURNAME/adaptive-learning-ai/.env on the server instead.
That file is not part of Git. Use a new SECRET_KEY, DEBUG=False,
ALLOWED_HOSTS=YOURNAME.pythonanywhere.com and
CSRF_TRUSTED_ORIGINS=https://YOURNAME.pythonanywhere.com.
"""

import sys

path = "/home/YOURNAME/adaptive-learning-ai"
if path not in sys.path:
    sys.path.insert(0, path)

from config.wsgi import application  # noqa: E402,F401
