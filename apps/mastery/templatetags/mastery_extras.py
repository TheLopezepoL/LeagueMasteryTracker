from django import template

register = template.Library()


@register.filter
def intdot(value: object) -> str:
    try:
        n = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return str(value)
    return f'{n:,}'.replace(',', '.')
