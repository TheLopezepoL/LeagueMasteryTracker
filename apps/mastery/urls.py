from django.urls import path

from apps.mastery.views import (
    ChampionMatchesView,
    IndexView,
    MasteryListView,
    WarmMatchesView,
)

app_name = 'mastery'

urlpatterns = [
    path('', IndexView.as_view(), name='index'),
    path(
        'mastery/<str:game_name>/<str:tag_line>/',
        MasteryListView.as_view(),
        name='list',
    ),
    path(
        'mastery/<str:game_name>/<str:tag_line>/warm/',
        WarmMatchesView.as_view(),
        name='warm_matches',
    ),
    path(
        'mastery/<str:game_name>/<str:tag_line>/<int:champion_id>/',
        ChampionMatchesView.as_view(),
        name='champion_matches',
    ),
]
