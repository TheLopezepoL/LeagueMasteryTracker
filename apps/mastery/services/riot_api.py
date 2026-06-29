from urllib.parse import quote

import httpx
from decouple import config
from django.core.cache import cache

from apps.core.exceptions import (
    PlayerNotFoundException,
    RateLimitExceededException,
    RiotAPIException,
    RiotServerException,
    UnauthorizedException,
)

RIOT_API_KEY = config('RIOT_API_KEY')
RIOT_REGION = config('RIOT_REGION')
RIOT_PLATFORM = config('RIOT_PLATFORM')

PUUID_CACHE_TTL = 3600
MATCH_BATCH_CACHE_TTL = 600


def _get_headers() -> dict[str, str]:
    return {'X-Riot-Token': RIOT_API_KEY}


def _handle_response(response: httpx.Response) -> None:
    code = response.status_code
    if 200 <= code < 300:
        return
    if code == 404:
        raise PlayerNotFoundException('Player not found.')
    if code in (401, 403):
        raise UnauthorizedException('API key is invalid, missing, or blacklisted.')
    if code == 429:
        retry_after = int(response.headers.get('Retry-After', '1'))
        raise RateLimitExceededException(retry_after, 'Rate limit exceeded.')
    if code in (500, 502, 503, 504):
        raise RiotServerException(f'Riot API server error: {code}.')
    raise RiotAPIException(f'Riot API error: {code}.')


def get_puuid_by_riot_id(game_name: str, tag_line: str) -> str:
    url = (
        f'https://{RIOT_REGION}.api.riotgames.com/riot/account/v1/'
        f'accounts/by-riot-id/{quote(game_name, safe="")}/{quote(tag_line, safe="")}'
    )
    with httpx.Client(timeout=10.0) as client:
        response = client.get(url, headers=_get_headers())
    _handle_response(response)
    return response.json()['puuid']


def get_all_champion_masteries(puuid: str) -> list[dict]:
    url = (
        f'https://{RIOT_PLATFORM}.api.riotgames.com/lol/champion-mastery/v4/'
        f'champion-masteries/by-puuid/{quote(puuid, safe="")}'
    )
    with httpx.Client(timeout=10.0) as client:
        response = client.get(url, headers=_get_headers())
    _handle_response(response)
    return response.json()


def get_match_ids_by_puuid(puuid: str, count: int = 20) -> list[str]:
    url = (
        f'https://{RIOT_REGION}.api.riotgames.com/lol/match/v5/matches/by-puuid/'
        f'{quote(puuid, safe="")}/ids?start=0&count={count}'
    )
    with httpx.Client(timeout=10.0) as client:
        response = client.get(url, headers=_get_headers())
    _handle_response(response)
    return response.json()


def get_match_detail(match_id: str) -> dict:
    url = (
        f'https://{RIOT_REGION}.api.riotgames.com/lol/match/v5/matches/'
        f'{quote(match_id, safe="")}'
    )
    with httpx.Client(timeout=10.0) as client:
        response = client.get(url, headers=_get_headers())
    _handle_response(response)
    return response.json()


def get_recent_matches_for_champion(
    puuid: str,
    champion_id: int,
    count: int = 5,
    search_pool: int = 30,
) -> list[dict]:
    batch = get_or_fetch_match_batch(puuid, count=search_pool)
    filtered = [
        m for m in batch
        if m['participant'].get('championId') == champion_id
    ]
    return filtered[:count]


def get_puuid_by_riot_id_cached(game_name: str, tag_line: str) -> str:
    key = f'riot_puuid:{game_name.lower()}#{tag_line.lower()}'
    cached = cache.get(key)
    if cached:
        return cached
    puuid = get_puuid_by_riot_id(game_name, tag_line)
    cache.set(key, puuid, timeout=PUUID_CACHE_TTL)
    return puuid


def fetch_match_batch(puuid: str, count: int = 30) -> list[dict]:
    match_ids = get_match_ids_by_puuid(puuid, count=count)
    results: list[dict] = []
    for match_id in match_ids:
        try:
            detail = get_match_detail(match_id)
        except RateLimitExceededException:
            raise
        except RiotAPIException:
            continue
        info = detail.get('info', {})
        for p in info.get('participants', []):
            if p.get('puuid') == puuid:
                results.append({
                    'match_id': match_id,
                    'info': info,
                    'participant': p,
                })
                break
    return results


def _match_batch_cache_key(puuid: str) -> str:
    return f'riot_matches:{puuid}'


def get_cached_match_batch(puuid: str) -> list[dict] | None:
    return cache.get(_match_batch_cache_key(puuid))


def set_cached_match_batch(puuid: str, matches: list[dict]) -> None:
    cache.set(
        _match_batch_cache_key(puuid), matches, timeout=MATCH_BATCH_CACHE_TTL,
    )


def get_or_fetch_match_batch(puuid: str, count: int = 30) -> list[dict]:
    cached = get_cached_match_batch(puuid)
    if cached is not None:
        return cached
    batch = fetch_match_batch(puuid, count=count)
    set_cached_match_batch(puuid, batch)
    return batch
