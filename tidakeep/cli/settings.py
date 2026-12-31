"""
App directory, auth file and config used by the CLI.

Importing this module creates the app directory and reads `config.toml`,
which is why `tidakeep.core` never imports it.
"""

from tidakeep.core.constants import CONFIG_FILENAME
from tidakeep.core.settings import create_app_path, load_config_file

APP_PATH = create_app_path()
CONFIG = load_config_file(APP_PATH / CONFIG_FILENAME)
print(CONFIG)
