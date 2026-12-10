"""Read-only queries over stations and places used by the planner."""

from .models import Place
from .normalization import city_key_candidates


def find_place(city: str, state: str) -> Place | None:
    """Return the place for a city name in a state, trying the same variants as the data import."""
    keys = city_key_candidates(city)
    places = {
        place.name_key: place for place in Place.objects.filter(state=state, name_key__in=keys)
    }
    return next((places[key] for key in keys if key in places), None)
