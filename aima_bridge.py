"""
aima_bridge.py
-----------------------------------------------------------------------
Single place where the project loads the AIMA library
(https://github.com/aimacode/aima-python).

Every AI module of the project imports AIMA through this file:

    from aima_bridge import aima_search, aima_logic, aima_csp, aima_learning

It supports both layouts of the aima-python repository:
  * NEW layout (2025+): algorithms live in the package  aima/search.py ...
  * OLD layout       : algorithms are flat files     search.py, logic.py ...

Where it looks for aima-python (first match wins):
  1. an already importable `aima` package (pip install -e . / PyCharm
     content root / project placed inside the aima-python folder)
  2. the folder named in the AIMA_PATH environment variable
  3. this project's folder, its parent folders, and an `aima-python`
     folder next to / inside them, in the home folder, PycharmProjects,
     Desktop, Documents and Downloads
-----------------------------------------------------------------------
"""

import importlib
import importlib.util
import os
import sys
import types

PROJECT_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
AIMA_MODULE_NAMES = ("search", "csp", "logic", "learning", "utils")


class AimaNotFoundError(ImportError):
    """Raised when the aima-python repository cannot be located."""


def _missing_feature(module_name):
    """
    Function: _missing_feature
    Purpose : Build a module-level __getattr__ for a stand-in module: any
              attribute is a placeholder that explains what is missing if
              it is ever called (this project never calls them).
    """
    def lookup(attribute):
        """
        Function: lookup
        Purpose : Return a placeholder for one missing attribute.
        """
        if attribute.startswith("__"):
            raise AttributeError(attribute)

        def placeholder(*args, **kwargs):
            """
            Function: placeholder
            Purpose : Fail clearly if a notebook-only helper is used.
            """
            raise ImportError(f"{module_name}.{attribute} needs '{module_name}': pip install {module_name}")
        return placeholder
    return lookup


def _install_optional_stubs():
    """
    Function: _install_optional_stubs
    Purpose : Some AIMA files import notebook / SVM helpers at the top
              (IPython, ipythonblocks, qpsolvers) that this project never
              uses. If one of them is not installed, a small stand-in
              module is registered so that logic.py and learning.py still
              import. If they are installed, nothing changes.
    """
    for module_name in ("IPython", "IPython.display", "ipythonblocks", "qpsolvers"):
        top_level = module_name.split(".")[0]
        if module_name in sys.modules or importlib.util.find_spec(top_level) is not None:
            continue
        stub = types.ModuleType(module_name)
        stub.__getattr__ = _missing_feature(top_level)
        sys.modules[module_name] = stub
        if "." in module_name:
            setattr(sys.modules[top_level], module_name.split(".")[1], stub)


def _candidate_directories():
    """
    Function: _candidate_directories
    Purpose : Build the ordered list of folders that may contain the
              aima-python repository.
    Returns : list of absolute folder paths (duplicates removed)
    """
    home = os.path.expanduser("~")
    candidates = []
    if os.environ.get("AIMA_PATH"):
        candidates.append(os.environ["AIMA_PATH"])
    folder = PROJECT_DIRECTORY
    for _ in range(4):                       # this folder and three parents
        candidates += [folder, os.path.join(folder, "aima-python"),
                       os.path.join(folder, "aima-python-master")]
        folder = os.path.dirname(folder)
    for base in (home, os.path.join(home, "PycharmProjects"), os.path.join(home, "Desktop"),
                 os.path.join(home, "Documents"), os.path.join(home, "Downloads")):
        candidates += [os.path.join(base, "aima-python"), os.path.join(base, "aima-python-master")]
    unique = []
    for path in candidates:
        path = os.path.abspath(path)
        if path not in unique:
            unique.append(path)
    return unique


def _import_package_layout():
    """
    Function: _import_package_layout
    Purpose : Import the AIMA modules from the new `aima` package.
    Returns : dict module_name -> module
    """
    return {name: importlib.import_module(f"aima.{name}") for name in AIMA_MODULE_NAMES}


def _import_flat_layout():
    """
    Function: _import_flat_layout
    Purpose : Import the AIMA modules from the old flat layout (search.py,
              logic.py ... directly in the repository root).
    Returns : dict module_name -> module
    """
    return {name: importlib.import_module(name) for name in AIMA_MODULE_NAMES}


def _forget_aima_modules():
    """
    Function: _forget_aima_modules
    Purpose : After a failed import attempt, remove half-imported AIMA
              modules so the next folder is tried cleanly.
    """
    for name in list(sys.modules):
        if name == "aima" or name.startswith("aima.") or name in AIMA_MODULE_NAMES + ("agents", "probabilistic_learning"):
            del sys.modules[name]


def load_aima():
    """
    Function: load_aima
    Purpose : Locate aima-python, import search / csp / logic / learning /
              utils and report where they came from.
    Returns : (modules_dict, layout_name, folder_path)
    Raises  : AimaNotFoundError with setup instructions
    """
    _install_optional_stubs()
    if not os.environ.get("AIMA_PATH") and importlib.util.find_spec("aima") is not None:
        try:
            modules = _import_package_layout()
            return modules, "package (aima/...)", os.path.dirname(os.path.dirname(modules["search"].__file__))
        except (ImportError, OSError):
            _forget_aima_modules()

    import_problems = []
    for folder in _candidate_directories():
        if os.path.isfile(os.path.join(folder, "aima", "search.py")):
            sys.path.insert(0, folder)
            try:
                return _import_package_layout(), "package (aima/...)", folder
            except (ImportError, OSError) as error:
                hint = ("  -> run 'git submodule init' and 'git submodule update' inside aima-python "
                        "to download aima-data") if isinstance(error, OSError) else ""
                import_problems.append(f"{folder}: {error}{hint}")
                sys.path.remove(folder)
                _forget_aima_modules()
        elif os.path.isfile(os.path.join(folder, "search.py")) and \
                os.path.isfile(os.path.join(folder, "logic.py")):
            sys.path.append(folder)          # appended so it never hides project modules
            try:
                return _import_flat_layout(), "flat (search.py, logic.py ...)", folder
            except (ImportError, OSError) as error:
                hint = ("  -> run 'git submodule init' and 'git submodule update' inside aima-python "
                        "to download aima-data") if isinstance(error, OSError) else ""
                import_problems.append(f"{folder}: {error}{hint}")
                sys.path.remove(folder)
                _forget_aima_modules()

    details = ("\n  Import problems:\n    " + "\n    ".join(import_problems)) if import_problems else ""
    raise AimaNotFoundError(
        "Could not find the aima-python library.\n"
        "  Fix it in ONE of these ways:\n"
        "   a) put the SmartCampusAI folder inside your aima-python folder, or\n"
        "   b) put aima-python next to the SmartCampusAI folder, or\n"
        "   c) set the environment variable AIMA_PATH to your aima-python folder\n"
        "      (PyCharm: Run > Edit Configurations > Environment variables).\n"
        "  Then install its requirements:  pip install -r requirements.txt" + details)


_MODULES, AIMA_LAYOUT, AIMA_LOCATION = load_aima()
aima_search = _MODULES["search"]
aima_csp = _MODULES["csp"]
aima_logic = _MODULES["logic"]
aima_learning = _MODULES["learning"]
aima_utils = _MODULES["utils"]


def describe():
    """
    Function: describe
    Purpose : One-line description of the loaded AIMA library (shown in the
              UI header and the CLI banner).
    """
    return f"aima-python [{AIMA_LAYOUT}] at {AIMA_LOCATION}"
