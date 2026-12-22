"""Support for interface with an ElkoEP Lara devices."""
import asyncio
from datetime import timedelta
import logging
from urllib.parse import urlparse
from typing import Dict

import voluptuous as vol

try:
    from . import LaraClient
except Exception:
    from elkoep_lara import LaraClient

__version__ = '0.2.1'

from homeassistant.components.media_player import (
    PLATFORM_SCHEMA,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.const import (
    CONF_CUSTOMIZE,
    CONF_FILENAME,
    CONF_HOST,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_USERNAME,
    CONF_TIMEOUT,
    STATE_OFF,
    STATE_PAUSED,
    STATE_PLAYING,
)
import homeassistant.helpers.config_validation as cv

_LOGGER = logging.getLogger(__name__)

DEFAULT_NAME = "Lara Radio"
DEFAULT_USER = "admin"
DEFAULT_PASS = "elkoep"

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
        vol.Optional(CONF_USERNAME, default=DEFAULT_USER): cv.string,
        vol.Optional(CONF_PASSWORD, default=DEFAULT_PASS): cv.string,
        vol.Optional(CONF_TIMEOUT, default=5): cv.positive_int,
    }
)


def setup_platform(hass, config, add_entities, discovery_info=None):
    """Set up the ElkoEP Lara platform."""
    if discovery_info is not None:
        host = urlparse(discovery_info[1]).hostname
    else:
        host = config.get(CONF_HOST)

    if host is None:
        _LOGGER.error("No Lara host configured")
        return False

    name = config.get(CONF_NAME)
    user = config.get(CONF_USERNAME)
    password = config.get(CONF_PASSWORD)
    timeout = config.get(CONF_TIMEOUT)

    add_entities(
        [LaraDevice(host, name, user, password, timeout)],
        True,
    )
    return True


class LaraDevice(MediaPlayerEntity):
    """Representation of an ElkoEP Lara Device."""

    _attr_media_content_type = MediaType.CHANNEL
    _attr_supported_features = (
        MediaPlayerEntityFeature.NEXT_TRACK
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.PREVIOUS_TRACK
        | MediaPlayerEntityFeature.VOLUME_MUTE
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.SELECT_SOURCE
        | MediaPlayerEntityFeature.PLAY
    )

    def __init__(self, host, name, user, password, timeout):
        """Initialize the Lara device."""
        self._name = name
        self._host = host
        self._user = user
        self._password = password
        self._timeout = timeout

        self._lara = LaraClient(host, name=name, user=user, password=password)
        self._state = STATE_OFF
        self._volume = 0.0

    @property
    def unique_id(self):
        """Return unique ID based on host."""
        return f"elkoep_lara_{self._host.replace('.', '_')}"

    @property
    def name(self):
        return self._name

    @property
    def state(self):
        return self._state

    @property
    def volume_level(self):
        return self._volume

    @property
    def is_volume_muted(self):
        return False

    @property
    def source(self):
        if not self._lara.initialized:
            return None
        st = getattr(self._lara, "station", "")
        if isinstance(st, str):
            clean = st.replace("\x00", "").strip()
            return clean if len(clean) > 0 else None
        return None

    @property
    def source_list(self):
        """Return cleaned station list within recorder limits."""
        if not self._lara.initialized:
            return []
        stations = []
        raw_list = getattr(self._lara, "stations", [])
        for item in raw_list:
            if isinstance(item, str):
                cleaned = item.replace("\x00", "").strip()
                if len(cleaned) > 1 and cleaned not in stations:
                    stations.append(cleaned[:30])
        return stations[:40]

    @property
    def media_title(self):
        return self.source

    def update(self):
        """Retrieve the latest data from Lara."""
        try:
            if not self._lara.initialized:
                res = self._lara.init()
                if res != 0:
                    self._state = STATE_OFF
                    return

            if self._lara.SendLoadStatusPacket() == 0:
                if self._lara.playing:
                    self._state = STATE_PLAYING
                else:
                    self._state = STATE_PAUSED
                self._volume = self._lara.volume_level
            else:
                self._state = STATE_OFF
        except Exception as err:
            _LOGGER.debug("Lara update failed: %s", err)
            self._state = STATE_OFF

    def volume_up(self):
        self._lara.volume_up()

    def volume_down(self):
        self._lara.volume_down()

    def set_volume_level(self, volume):
        self._volume = volume
        self._lara.volume_set(int(volume * 100))

    def mute_volume(self, mute):
        self._lara.volume_mute()

    def media_play(self):
        self._lara.play()
        self._state = STATE_PLAYING

    def media_pause(self):
        self._lara.pause()
        self._state = STATE_PAUSED

    def media_play_pause(self):
        if self._state == STATE_PLAYING:
            self.media_pause()
        else:
            self.media_play()

    def select_source(self, source):
        if source in self.source_list:
            idx = self._lara.stations.index(source)
            self._lara.select_station(idx)

    def media_next_track(self):
        self._lara.next()

    def media_previous_track(self):
        self._lara.previous()