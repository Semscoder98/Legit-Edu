from django.conf import settings
from .models import Category, Post


def sidebar_context(request):
    theme_override = (request.GET.get('theme') or '').strip().lower()
    if theme_override in ('slate', 'classic'):
        active_theme = theme_override
    else:
        active_theme = getattr(settings, 'SITE_THEME', 'slate')

    return {
        'site_theme': active_theme,
        'all_categories': Category.objects.all(),
        'popular_posts': Post.objects.filter(status='published').order_by('-views')[:5],
        'recent_posts': Post.objects.filter(status='published').order_by('-created_at')[:5],
    }
