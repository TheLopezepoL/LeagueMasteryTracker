from datetime import datetime, timezone as dt_tz
from typing import Any

from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import FormView, TemplateView

from apps.core.exceptions import (
    DataDragonException,
    PlayerNotFoundException,
    RateLimitExceededException,
    RiotAPIException,
    RiotServerException,
    UnauthorizedException,
)
from apps.mastery.forms import RiotIDForm
from apps.mastery.services.data_dragon import get_champion_map
from apps.mastery.services.riot_api import (
    fetch_match_batch,
    get_all_champion_masteries,
    get_puuid_by_riot_id_cached,
    get_recent_matches_for_champion,
    set_cached_match_batch,
)


class IndexView(FormView):
    template_name = 'mastery/index.html'
    form_class = RiotIDForm

    def form_valid(self, form: RiotIDForm) -> HttpResponse:
        game_name, tag_line = form.cleaned_data['riot_id']
        url = reverse(
            'mastery:list',
            kwargs={'game_name': game_name, 'tag_line': tag_line},
        )
        return HttpResponseRedirect(url)


class MasteryListView(TemplateView):
    template_name = 'mastery/mastery_list.html'

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        game_name: str = kwargs['game_name']
        tag_line: str = kwargs['tag_line']
        context['game_name'] = game_name
        context['tag_line'] = tag_line

        try:
            puuid = get_puuid_by_riot_id_cached(game_name, tag_line)
            masteries = get_all_champion_masteries(puuid)
            champion_map = get_champion_map()
        except PlayerNotFoundException:
            context['error'] = f'No player found for {game_name}#{tag_line}.'
            return context
        except UnauthorizedException:
            context['error'] = 'Riot API key is invalid or missing.'
            return context
        except RateLimitExceededException as exc:
            context['error'] = (
                f'Rate limit exceeded. Try again in {exc.retry_after} seconds.'
            )
            return context
        except RiotServerException:
            context['error'] = 'Riot servers are currently unavailable.'
            return context
        except RiotAPIException:
            context['error'] = 'An error occurred while contacting the Riot API.'
            return context
        except DataDragonException:
            context['error'] = 'Could not load champion data from Data Dragon.'
            return context

        enriched: list[dict[str, Any]] = []
        for entry in masteries:
            champion_id = entry['championId']
            champion = champion_map.get(champion_id, {})
            points_since = entry.get('championPointsSinceLastLevel', 0)
            points_until = entry.get('championPointsUntilNextLevel', 0)
            enriched.append({
                'champion_id': champion_id,
                'champion_name': champion.get('name', f'Champion {champion_id}'),
                'champion_icon': champion.get('icon_url', ''),
                'champion_roles': champion.get('roles', []),
                'champion_level': entry['championLevel'],
                'champion_points': entry['championPoints'],
                'points_since_last_level': points_since,
                'points_until_next_level': points_until,
                'points_for_next_level': points_since + points_until,
                'sort_points_progress': -points_until,
                'marks_earned': entry.get('tokensEarned', 0),
                'marks_required': entry.get('markRequiredForNextLevel', 0),
            })
        enriched.sort(
            key=lambda c: (c['champion_level'], c['champion_points']),
            reverse=True,
        )
        context['masteries'] = enriched
        context['available_roles'] = [
            'Assassin', 'Fighter', 'Mage', 'Marksman', 'Support', 'Tank',
        ]
        if enriched:
            context['level_min'] = min(m['champion_level'] for m in enriched)
            context['level_max'] = max(m['champion_level'] for m in enriched)
        else:
            context['level_min'] = 0
            context['level_max'] = 0
        return context


class ChampionMatchesView(TemplateView):
    template_name = 'mastery/champion_matches.html'

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        game_name: str = kwargs['game_name']
        tag_line: str = kwargs['tag_line']
        champion_id: int = kwargs['champion_id']
        context['game_name'] = game_name
        context['tag_line'] = tag_line
        context['champion_id'] = champion_id

        try:
            champion_map = get_champion_map()
            puuid = get_puuid_by_riot_id_cached(game_name, tag_line)
            raw_matches = get_recent_matches_for_champion(
                puuid, champion_id, count=40, search_pool=40,
            )
        except PlayerNotFoundException:
            context['error'] = f'No player found for {game_name}#{tag_line}.'
            return context
        except UnauthorizedException:
            context['error'] = 'Riot API key is invalid or missing.'
            return context
        except RateLimitExceededException as exc:
            context['error'] = (
                f'Rate limit exceeded. Try again in {exc.retry_after} seconds.'
            )
            return context
        except RiotServerException:
            context['error'] = 'Riot servers are currently unavailable.'
            return context
        except RiotAPIException:
            context['error'] = 'An error occurred while contacting the Riot API.'
            return context
        except DataDragonException:
            context['error'] = 'Could not load champion data from Data Dragon.'
            return context

        champion = champion_map.get(champion_id, {})
        context['champion_name'] = champion.get('name', f'Champion {champion_id}')
        context['champion_icon'] = champion.get('icon_url', '')
        context['champion_splash'] = champion.get('splash_url', '')

        now = timezone.now()
        matches: list[dict[str, Any]] = []
        for m in raw_matches:
            info = m['info']
            p = m['participant']
            kills = p.get('kills', 0)
            deaths = p.get('deaths', 0)
            assists = p.get('assists', 0)
            cs = p.get('totalMinionsKilled', 0) + p.get('neutralMinionsKilled', 0)
            duration_s = info.get('gameDuration', 0)
            ts_ms = info.get('gameStartTimestamp', 0)
            matches.append({
                'match_id': m['match_id'],
                'when': _humanize_ago(ts_ms, now),
                'win': p.get('win', False),
                'kills': kills,
                'deaths': deaths,
                'assists': assists,
                'kda': (
                    f'{(kills + assists):.1f}'
                    if deaths == 0
                    else f'{(kills + assists) / deaths:.2f}'
                ),
                'cs': cs,
                'damage': p.get('totalDamageDealtToChampions', 0),
                'duration_min': duration_s // 60,
                'duration_sec': duration_s % 60,
                'queue': info.get('gameMode', ''),
            })
        context['matches'] = matches
        return context


def _humanize_ago(timestamp_ms: int, now: Any) -> str:
    if not timestamp_ms:
        return 'unknown'
    then = datetime.fromtimestamp(timestamp_ms / 1000, tz=dt_tz.utc)
    delta_s = int((now - then).total_seconds())
    if delta_s < 0:
        return 'just now'
    if delta_s < 60:
        return f'{delta_s} second{"s" if delta_s != 1 else ""} ago'
    minutes = delta_s // 60
    if minutes < 60:
        return f'{minutes} minute{"s" if minutes != 1 else ""} ago'
    hours = minutes // 60
    if hours < 24:
        return f'{hours} hour{"s" if hours != 1 else ""} ago'
    days = hours // 24
    if days < 7:
        return f'{days} day{"s" if days != 1 else ""} ago'
    weeks = days // 7
    if weeks < 5:
        return f'{weeks} week{"s" if weeks != 1 else ""} ago'
    months = days // 30
    if months < 12:
        return f'{months} month{"s" if months != 1 else ""} ago'
    years = days // 365
    return f'{years} year{"s" if years != 1 else ""} ago'


class WarmMatchesView(View):
    """Background-warm endpoint: fetches the recent match batch for a RiotID
    and caches it so subsequent champion clicks return instantly."""

    def get(self, request: Any, game_name: str, tag_line: str) -> JsonResponse:
        try:
            puuid = get_puuid_by_riot_id_cached(game_name, tag_line)
            batch = fetch_match_batch(puuid, count=40)
            set_cached_match_batch(puuid, batch)
        except PlayerNotFoundException:
            return JsonResponse({'status': 'error', 'reason': 'not_found'}, status=404)
        except UnauthorizedException:
            return JsonResponse({'status': 'error', 'reason': 'unauthorized'}, status=401)
        except RateLimitExceededException as exc:
            return JsonResponse(
                {'status': 'error', 'reason': 'rate_limited',
                 'retry_after': exc.retry_after},
                status=429,
            )
        except RiotServerException:
            return JsonResponse({'status': 'error', 'reason': 'riot_down'}, status=502)
        except RiotAPIException:
            return JsonResponse({'status': 'error', 'reason': 'riot_error'}, status=502)
        return JsonResponse({'status': 'ok', 'count': len(batch)})
