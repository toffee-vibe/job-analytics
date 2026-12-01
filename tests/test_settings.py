from job_analytics.application.commands import UpdateTelegramSettings, UpdateTelegramSettingsHandler
from job_analytics.application.queries import TelegramSettingsHandler, TelegramSettingsQuery


class MemorySettings:
    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value):
        self.data[key] = value


def test_save_and_read_settings():
    settings = MemorySettings()
    UpdateTelegramSettingsHandler(settings)(UpdateTelegramSettings(
        channels=("forpython", " my_channel "), template='{"title": "(.+)"}'))
    saved = TelegramSettingsHandler(settings)(TelegramSettingsQuery())
    assert saved["channels"] == ["forpython", "my_channel"]
    assert saved["template"] == '{"title": "(.+)"}'


def test_empty_settings():
    assert TelegramSettingsHandler(MemorySettings())(TelegramSettingsQuery()) == {
        "channels": [], "template": ""}
