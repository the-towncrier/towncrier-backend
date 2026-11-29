from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.accounts import services


class Command(BaseCommand):
    help = "Create the super admin from SUPER_ADMIN_EMAIL and SUPER_ADMIN_PASSWORD as a verified Neon Auth user."

    def handle(self, *args, **options):
        if not settings.SUPER_ADMIN_EMAIL or not settings.SUPER_ADMIN_PASSWORD:
            raise CommandError("Set SUPER_ADMIN_EMAIL and SUPER_ADMIN_PASSWORD in .env.")
        admin = services.seed_super_admin(
            email=settings.SUPER_ADMIN_EMAIL, password=settings.SUPER_ADMIN_PASSWORD, name="Super Admin"
        )
        self.stdout.write(self.style.SUCCESS(f"Super admin ready: {admin.email}"))
