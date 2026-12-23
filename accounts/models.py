from django.contrib.auth.models import User
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver


class Profile(models.Model):
    TARGET_EXAM_CHOICES = [
        ('jamb', 'JAMB (UTME)'),
        ('waec', 'WAEC (WASSCE)'),
        ('neco', 'NECO (SSCE)'),
        ('post-utme', 'Post-UTME Screening'),
        ('direct-entry', 'Direct Entry (DE)'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    bio = models.TextField(blank=True)
    photo = models.ImageField(upload_to="authors", blank=True, null=True, default="authors/default.png")
    website = models.URLField(blank=True)
    twitter = models.CharField(max_length=100, blank=True)
    facebook = models.CharField(max_length=100, blank=True)

    # Student Academic Profile fields
    phone_number = models.CharField(max_length=25, blank=True, default='')
    target_exam = models.CharField(
        max_length=20, choices=TARGET_EXAM_CHOICES, default='jamb', blank=True
    )
    target_institution = models.CharField(max_length=160, blank=True, default='')
    intended_course = models.CharField(max_length=160, blank=True, default='')

    def __str__(self):
        return f'{self.user.username} Profile'


@receiver(post_save, sender=User)
def create_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.get_or_create(user=instance)


@receiver(post_save, sender=User)
def save_profile(sender, instance, **kwargs):
    profile, _ = Profile.objects.get_or_create(user=instance)
    profile.save()
