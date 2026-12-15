from aqt import gui_hooks, mw
from . import reviewer, settings

mw.addonManager.setConfigAction(__name__, settings.open_settings)
reviewer.install()
