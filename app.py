"""
app.py
-----------------------------------------------------------------------
Smart Campus AI Decision Support and Automation System
GRAPHICAL USER INTERFACE - entry point (right-click > Run 'app' in PyCharm)

    python app.py

The command-line version is still available:  python main.py
-----------------------------------------------------------------------
"""

import os
import sys

PROJECT_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
if PROJECT_DIRECTORY not in sys.path:
    sys.path.insert(0, PROJECT_DIRECTORY)


def main():
    """
    Function: main
    Purpose : Check that PySide6 and aima-python are available, then open
              the main window. Problems are explained, not crashed on.
    """
    os.chdir(PROJECT_DIRECTORY)
    try:
        import PySide6  # noqa: F401  (only checking that it exists)
    except ImportError:
        print("PySide6 is not installed. Run:  pip install -r requirements.txt")
        return
    try:
        import aima_bridge
    except ImportError as error:
        print(error)
        return
    print(f"Using {aima_bridge.describe()}")
    from qt_ui.main_window import run
    sys.exit(run())


if __name__ == "__main__":
    main()
