from rest_framework import serializers

from apps.accounts.models import Admin, Referral, UserProfile


class MeOutputSerializer(serializers.Serializer):
    id = serializers.CharField()
    email = serializers.EmailField(allow_null=True)
    name = serializers.CharField(allow_null=True)
    admin_role = serializers.CharField(allow_null=True)


class AdminCreateInputSerializer(serializers.Serializer):
    email = serializers.EmailField()
    name = serializers.CharField(allow_blank=True, default="")
    role = serializers.ChoiceField(choices=Admin.Role.choices, default=Admin.Role.ADMIN)


class AdminRoleInputSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=Admin.Role.choices)


class AdminOutputSerializer(serializers.ModelSerializer):
    invite_status = serializers.SerializerMethodField()

    class Meta:
        model = Admin
        fields = ("id", "email", "name", "role", "created_at", "invite_status")

    def get_invite_status(self, admin) -> str | None:
        invite = getattr(admin, "invite", None)
        return invite.status if invite else None


class AdminInviteOutputSerializer(serializers.Serializer):
    email = serializers.EmailField()
    name = serializers.CharField()
    role = serializers.CharField()


class AdminInviteAcceptInputSerializer(serializers.Serializer):
    password = serializers.CharField(min_length=8, max_length=128, trim_whitespace=False)


class AdminInviteAcceptOutputSerializer(serializers.Serializer):
    email = serializers.EmailField()


class UserProfileSyncInputSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = ("name", "avatar_url", "referred_by", "status")


class UserProfileUpdateInputSerializer(serializers.Serializer):
    token_balance = serializers.IntegerField(required=False)
    status = serializers.ChoiceField(choices=UserProfile.Status.choices, required=False)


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
