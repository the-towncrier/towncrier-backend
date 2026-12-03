from django.core.management.base import BaseCommand

from apps.messaging import services


class Command(BaseCommand):
    help = "Point Brevo's delivery-status and inbound webhooks at a public base URL (a tunnel or the deployed backend)."

    def add_arguments(self, parser):
        parser.add_argument("base_url", help="For example https://abc.trycloudflare.com")

    def handle(self, *args, base_url, **options):
        for name, action in services.configure_brevo_webhooks(base_url=base_url):
            self.stdout.write(self.style.SUCCESS(f"{name}: {action}"))
