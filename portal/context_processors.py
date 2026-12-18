from .models import Announcement

def active_announcements(request):
    return {'announcements': Announcement.objects.filter(is_active=True).order_by('-created_at')[:3]}
