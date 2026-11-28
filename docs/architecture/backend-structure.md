# Backend structure

Every app is laid out the same way and every layer has one job. If you are unsure where something goes, the answer is in the table below; if it is not, decide, then add it here.

## Repository layout

```
config/            settings, root URLs, WSGI/ASGI
apps/
  core/            cross-cutting pieces: BaseModel, authentication, exceptions, schema extensions, health
  accounts/        user profiles, admins, referrals, /api/me
  subscribers/     newsletter subscribers
  payments/        story requests, donations, refunds
  stories/         user stories
  messaging/       inbox, outbox, email
integrations/      outbound HTTP clients, one module per provider (created with the first one)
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
| **integrations** | One client per external provider (`integrations/gemini.py`, …), explicit timeouts, translate failures into `IntegrationError` | Know about Django models or requests |
| **exceptions** | Domain errors subclass `apps.core.exceptions.ApplicationError` with `status_code`, `default_code`, `default_message` | Return responses |

Dependency direction: `views → services/selectors → models, integrations`. Nothing points back up.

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

Every view sets `permission_classes` explicitly and documents itself with `@extend_schema`.

## Models

- Every model inherits `apps.core.models.BaseModel` (UUID `id`, `created_at`). Override `id` only when it comes from elsewhere (`UserProfile.id` is the auth user id).
- Ported tables keep their original `db_table` and column names.
- Choice fields use nested `TextChoices` plus a `CheckConstraint` when the database must enforce them.

## URLs

- Each app has `urls.py` with `app_name`, included under `/api/` in `config/urls.py`.
- Paths are lowercase, plural nouns, kebab-case, trailing slash: `/api/story-requests/`, `/api/story-requests/<uuid:pk>/`.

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
