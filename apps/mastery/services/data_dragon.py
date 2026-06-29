import httpx

from apps.core.exceptions import DataDragonException

_VERSIONS_URL = 'https://ddragon.leagueoflegends.com/api/versions.json'
_CHAMPION_DATA_URL = (
    'https://ddragon.leagueoflegends.com/cdn/{version}/data/en_US/champion.json'
)
_ICON_URL = (
    'https://ddragon.leagueoflegends.com/cdn/{version}/img/champion/{image}'
)
_SPLASH_URL = (
    'https://ddragon.leagueoflegends.com/cdn/img/champion/splash/{champion_id}_0.jpg'
)

_cached_version: str | None = None
_cached_champion_map: dict[int, dict[str, object]] | None = None


def _fetch_json(url: str) -> dict:
    with httpx.Client(timeout=10.0) as client:
        response = client.get(url)
    if response.status_code != 200:
        raise DataDragonException(
            f'Data Dragon request failed: {response.status_code} for {url}'
        )
    return response.json()


def get_latest_version() -> str:
    global _cached_version
    if _cached_version is None:
        versions = _fetch_json(_VERSIONS_URL)
        if not isinstance(versions, list) or not versions:
            raise DataDragonException('Data Dragon versions response was empty.')
        _cached_version = versions[0]
    return _cached_version


def get_champion_map() -> dict[int, dict[str, object]]:
    global _cached_champion_map
    if _cached_champion_map is not None:
        return _cached_champion_map

    version = get_latest_version()
    payload = _fetch_json(_CHAMPION_DATA_URL.format(version=version))
    data = payload.get('data', {})

    champion_map: dict[int, dict[str, object]] = {}
    for entry in data.values():
        champion_id = int(entry['key'])
        tags = entry.get('tags', []) or []
        champion_map[champion_id] = {
            'name': entry['name'],
            'icon_url': _ICON_URL.format(version=version, image=entry['image']['full']),
            'splash_url': _SPLASH_URL.format(champion_id=entry['id']),
            'roles': tags,
            'role': tags[0] if tags else 'Unknown',
        }
    _cached_champion_map = champion_map
    return champion_map
