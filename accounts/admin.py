from django.contrib import admin
from .models import Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = (
        'user',
        'full_name',
        'email',
        'target_exam',
        'target_institution',
        'intended_course',
        'phone_number',
    )
    list_filter = ('target_exam',)
    search_fields = (
        'user__username',
        'user__first_name',
        'user__last_name',
        'user__email',
        'target_institution',
        'intended_course',
    )

    @admin.display(description='Full Name')
    def full_name(self, obj):
        return obj.user.get_full_name() or '—'

    @admin.display(description='Email')
    def email(self, obj):
        return obj.user.email or '—'
