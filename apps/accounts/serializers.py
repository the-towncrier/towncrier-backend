from rest_framework import serializers

from apps.accounts.models import Admin, Referral, UserProfile


class MeOutputSerializer(serializers.Serializer):
    id = serializers.CharField()
    email = serializers.EmailField(allow_null=True)
    name = serializers.CharField(allow_null=True)


class AdminLoginInputSerializer(serializers.Serializer):
    email = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False)


class AdminCreateInputSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)
    name = serializers.CharField(allow_blank=True, default="")
    role = serializers.ChoiceField(choices=Admin.Role.choices, default=Admin.Role.ADMIN)


class AdminRoleInputSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=Admin.Role.choices)


class AdminRoleLookupInputSerializer(serializers.Serializer):
    email = serializers.CharField()


class AdminRoleLookupOutputSerializer(serializers.Serializer):
    role = serializers.CharField(allow_null=True)


class AdminOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Admin
        fields = ("id", "email", "name", "role", "created_at")


class UserProfileSyncInputSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = ("email", "name", "avatar_url", "token_balance", "referral_code", "referred_by", "status")


class UserProfileUpdateInputSerializer(serializers.Serializer):
    token_balance = serializers.IntegerField(required=False)
    status = serializers.CharField(required=False)


class UserProfileListInputSerializer(serializers.Serializer):
    referral_code = serializers.CharField(required=False)


class UserProfileOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = (
            "id",
            "email",
            "name",
            "avatar_url",
            "token_balance",
            "referral_code",
            "referred_by",
            "status",
            "last_active_at",
            "created_at",
            "updated_at",
        )


class ReferralInputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Referral
        fields = ("referrer_code", "referrer_user_id", "referrer_email", "referred_email", "tokens_awarded", "status")


class ReferralOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Referral
        fields = (
            "id",
            "referrer_code",
            "referrer_user_id",
            "referrer_email",
            "referred_email",
            "tokens_awarded",
            "status",
            "created_at",
        )
