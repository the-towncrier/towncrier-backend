# Adding an endpoint

A worked recipe. Follow the steps in order; each one starts with a test.

Example: `POST /api/subscribers/` creates a newsletter subscriber.

## 1. Contract test (`apps/subscribers/tests/test_views.py`)

```python
@pytest.mark.django_db
def test_subscribe_creates_an_active_subscriber(api_client):
    response = api_client.post("/api/subscribers/", {"email": "reader@example.com"}, format="json")

    assert response.status_code == 201
    assert response.json()["email"] == "reader@example.com"
```

Run it; it fails with 404.

## 2. Service test, then service (`tests/test_services.py`, `services.py`)

```python
def create_subscriber(*, email: str) -> NewsletterSubscriber:
    return NewsletterSubscriber.objects.create(email=email.strip().lower())
```

Rules and side effects (welcome email, duplicate handling) are added here, each with its own service test.

## 3. Serializers (`serializers.py`)

```python
class SubscriberInputSerializer(serializers.Serializer):
    email = serializers.EmailField()


class SubscriberOutputSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    status = serializers.CharField()
    created_at = serializers.DateTimeField()
```

## 4. View (`views.py`)

Validate, call the service, serialize. Nothing else. See the view shape in [../architecture/backend-structure.md](../architecture/backend-structure.md).

## 5. URL (`urls.py`)

```python
app_name = "subscribers"

urlpatterns = [
    path("subscribers/", SubscriberListView.as_view(), name="subscriber-list"),
]
```

Include the app in `config/urls.py` under `api/` if it is not already.

## 6. Errors

Domain failures are exceptions in `exceptions.py`, raised by the service. Add a test for each one at the service level and one at the view level for its status code. See [../architecture/errors.md](../architecture/errors.md).

## 7. Finish

Run the definition-of-done checks in [AGENTS.md](../../AGENTS.md). If the endpoint replaces a frontend call, update [../port/status.md](../port/status.md).
