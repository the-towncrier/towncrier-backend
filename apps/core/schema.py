from drf_spectacular.extensions import OpenApiAuthenticationExtension


class NeonJWTAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "apps.core.authentication.NeonJWTAuthentication"
    name = "NeonJWT"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
