# Backend structure

Every app is laid out the same way and every layer has one job. If you are unsure where something goes, the answer is in the table below; if it is not, decide, then add it here.

## Repository layout

```
config/            settings, root URLs, WSGI/ASGI
apps/
  core/            cross-cutting pieces: BaseModel, authentication, exceptions, schema extensions, health, background threads and the sweeper
  accounts/        user profiles, admins, referrals, /api/me
  subscribers/     newsletter subscribers
  payments/        story requests, donations, refunds
  stories/         user stories, AI story generation, image search, social previews, sitemap
  messaging/       inbox, outbox, sending email; receivers.py handles the Brevo webhooks (Anymail signals)
integrations/      outbound HTTP clients, one module per provider
  http.py          the only place that performs HTTP (timeouts, error translation, test seam)
  exceptions.py    IntegrationError (502), IntegrationNotConfiguredError (500)
  <provider>.py    gemini, groq, unsplash, paystack (email goes through Anymail, see decision 0007)
  tests/
conftest.py        project-wide pytest fixtures
docs/              this documentation
```

New Django apps are created only for a new business domain, never for a single feature or helper.

## Inside an app

Files exist only when they have content. The full set:

```
apps/<domain>/
  models.py
  selectors.py      reads
  services.py       writes and business rules
  serializers.py    input validation and output shape
  views.py          HTTP only
  urls.py
  exceptions.py     domain errors (subclass ApplicationError)
  constants.py      fixed data and enums shared by several layers
  prompts.py        AI prompt text (stories)
  templates/<app>/  HTML/XML for non-JSON responses
  admin.py
  migrations/
  tests/
    test_models.py
    test_selectors.py
    test_services.py
    test_views.py
```

## Layer rules

| Layer | Does | Never |
|---|---|---|
| **models** | Fields, `Meta` (table name, indexes, constraints), `__str__`, invariants that must hold on every save | Business workflows, HTTP, calling services |
| **selectors** | Read queries: `get_*` / `list_*` functions returning instances or querysets; `select_related`/`prefetch_related` live here | Write to the database |
| **services** | Business logic and writes: keyword-only, typed functions named `<verb>_<noun>` (`create_subscriber`, `refund_donation`); `transaction.atomic` around multi-row writes; raise domain exceptions | Touch `request`, serializers or `Response` |
| **serializers** | `<Name>InputSerializer` validates request data; `<Name>OutputSerializer` shapes responses | Save models, contain business rules (`create`/`update` are not used) |
| **views** | One `APIView` per endpoint: authenticate, check permissions, validate input, call one service or selector, serialize output | Query the ORM directly, contain logic, call integrations |
| **integrations** | One module per external provider, plain keyword-only functions; call `integrations.http.request` with an explicit timeout; read their own settings; raise `IntegrationError` (with `upstream_status`) or `IntegrationNotConfiguredError` | Know about Django models, requests or business rules (retries and fallbacks are service logic) |
| **exceptions** | Domain errors subclass `apps.core.exceptions.ApplicationError` with `status_code`, `default_code`, `default_message` | Return responses |

Dependency direction: `views → services/selectors → models, integrations`. Nothing points back up.

Slow work never runs in a request. Save a row, then start it with `transaction.on_commit` and `background.run_in_background`, and make sure `apps/core/sweeper.py` can pick it up again after a restart.

## View shape

```python
class SubscriberListView(APIView):
    permission_classes = (AllowAny,)

    @extend_schema(request=SubscriberInputSerializer, responses={201: SubscriberOutputSerializer})
    def post(self, request):
        serializer = SubscriberInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        subscriber = create_subscriber(**serializer.validated_data)
        return Response(SubscriberOutputSerializer(subscriber).data, status=status.HTTP_201_CREATED)
```

Every view sets `permission_classes` explicitly and documents itself with `@extend_schema`. Views import the service module (`from apps.<domain> import services`) and call `services.<function>`.

Non-JSON responses for crawlers (HTML previews, XML sitemap) are Django `View`s that validate input with a serializer, call a service and `render` a template from `templates/<app>/`.

## Models

- Every model inherits `apps.core.models.BaseModel` (UUID `id`, `created_at`). Override `id` only when it comes from elsewhere (`UserProfile.id` is the auth user id).
- Ported tables keep their original `db_table` and column names.
- Every field that holds one of a fixed set of values is a nested `TextChoices`, never a bare `TextField` with a default string. Add a `CheckConstraint` as well so the database rejects a typo, not only the API.

## URLs

- Each app has `urls.py` with `app_name`, included under `/api/` in `config/urls.py`.
- Paths are lowercase, plural nouns, kebab-case, trailing slash: `/api/story-requests/`, `/api/story-requests/<uuid:pk>/`.
- One endpoint per operation; no `action` flags that switch behaviour (exception: ported `billing-actions`, whose actions share one form).
- JSON keys in requests and responses are snake_case. AI-generated content is passed through untouched.

## Naming

| Thing | Pattern |
|---|---|
| View | `<Resource><Action>View`: `SubscriberListView`, `DonationDetailView` |
| Serializer | `<Resource>InputSerializer`, `<Resource>OutputSerializer` |
| Service | `<verb>_<noun>`: `create_story_request` |
| Selector | `get_<noun>`, `list_<nouns>` |
| Exception | `<Problem>Error`: `StoryNotFoundError` |
| Test | `test_<behaviour>` describing the outcome, not the method |

## Comments

Only for a *why* the code cannot show. History, intent and decisions belong in these docs or in an ADR.
