"""Anki-managed configuration, with deck selection by name."""
from aqt import mw
from aqt.qt import (QCheckBox, QDialog, QDialogButtonBox, QLabel, QListWidget,
                    QListWidgetItem, Qt, QVBoxLayout)
from aqt.utils import showInfo

PACKAGE = __name__.split('.')[0]


def get_config():
    raw = mw.addonManager.getConfig(PACKAGE) or {}
    ids = raw.get('deck_ids', [])
    return {
        'enabled': raw.get('enabled') is True,
        'deck_ids': {x for x in ids if type(x) is int} if isinstance(ids, list) else set(),
        'ignore_initial_case': raw.get('ignore_initial_case', True) is not False,
    }


def selected(card, config):
    if not config['enabled'] or not config['deck_ids'] or not mw.col:
        return False
    # Use the actual card's home deck, not the deck clicked in the overview.
    did = card.current_deck_id()
    decks = {d.id: d.name for d in mw.col.decks.all_names_and_ids(include_filtered=False)}
    name = decks.get(did)
    if name is None:
        return False
    return any(did == parent or (parent in decks and name.startswith(decks[parent] + '::'))
               for parent in config['deck_ids'])


def open_settings():
    if not mw.col or mw.state == 'review':
        showInfo('Sal del repaso y abre una colección antes de cambiar la configuración.')
        return
    conf = get_config()
    dialog = QDialog(mw)
    dialog.setWindowTitle('Anki Binary Grading')
    dialog.resize(520, 460)
    layout = QVBoxLayout(dialog)
    enabled = QCheckBox('Activar evaluación binaria')
    enabled.setChecked(conf['enabled'])
    initial = QCheckBox('Ignorar capitalización de la primera letra')
    initial.setChecked(conf['ignore_initial_case'])
    layout.addWidget(enabled)
    layout.addWidget(initial)
    label = QLabel('Selecciona los mazos. Los submazos de un padre seleccionado quedan incluidos automáticamente, aunque no estén marcados.')
    label.setWordWrap(True)
    layout.addWidget(label)
    listing = QListWidget(dialog)
    for deck in mw.col.decks.all_names_and_ids(include_filtered=False):
        item = QListWidgetItem(deck.name)
        item.setData(Qt.ItemDataRole.UserRole, int(deck.id))
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if deck.id in conf['deck_ids'] else Qt.CheckState.Unchecked)
        listing.addItem(item)
    layout.addWidget(listing)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        ids = [listing.item(i).data(Qt.ItemDataRole.UserRole) for i in range(listing.count())
               if listing.item(i).checkState() == Qt.CheckState.Checked]
        mw.addonManager.writeConfig(PACKAGE, {'enabled': enabled.isChecked(), 'deck_ids': ids,
                                               'ignore_initial_case': initial.isChecked()})
