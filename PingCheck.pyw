# Double-click this file to run PingCheck with Python (no console window).
import sys

from pingcheck import main, report_error

try:
    sys.exit(main())
except Exception:
    report_error(*sys.exc_info())     # pythonw has no console: show the error instead
    sys.exit(1)
