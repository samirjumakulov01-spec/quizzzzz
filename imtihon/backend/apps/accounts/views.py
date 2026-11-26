from django.db import transaction
from django.utils.translation import gettext as _
from rest_framework import generics, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.administration.services import log_activity
from apps.core.throttles import AuthRateThrottle
from apps.core.validators import validate_image_upload

from . import services
from .serializers import (
    EmailTokenObtainPairSerializer,
    LogoutSerializer,
    MeUpdateSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UserPreferenceSerializer,
    UserSerializer,
)


def _tokens_for(user):
    refresh = EmailTokenObtainPairSerializer.get_token(user)
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.register_user(**serializer.validated_data)
        log_activity(user, "auth.register", target=user, request=request)
        return Response({**_tokens_for(user), "user": UserSerializer(user).data}, status=status.HTTP_201_CREATED)


class LoginView(TokenObtainPairView):
    serializer_class = EmailTokenObtainPairSerializer
    throttle_classes = [AuthRateThrottle]

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == 200:
            from .models import User

            user = User.objects.filter(pk=response.data["user"]["id"]).first()
            log_activity(user, "auth.login", request=request)
        return response


class RefreshView(TokenRefreshView):
    throttle_classes = [AuthRateThrottle]


class LogoutView(APIView):
    """Blacklists the refresh token so it can no longer mint access tokens."""

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            token = RefreshToken(serializer.validated_data["refresh"])
            if str(token.get("user_id")) != str(request.user.pk):
                return Response({"detail": _("Token does not belong to this user.")}, status=400)
            token.blacklist()
        except TokenError:
            return Response({"detail": _("Invalid or expired token.")}, status=400)
        log_activity(request.user, "auth.logout", request=request)
        return Response(status=status.HTTP_205_RESET_CONTENT)


class MeView(APIView):
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = MeUpdateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data)


class AvatarView(APIView):
    parser_classes = [MultiPartParser]

    def post(self, request):
        file = request.FILES.get("avatar")
        if not file:
            return Response({"detail": _("No file uploaded.")}, status=400)
        validate_image_upload(file)
        profile = request.user.profile
        profile.avatar = file
        profile.save(update_fields=["avatar", "updated_at"])
        return Response(UserSerializer(request.user).data)


class PreferenceView(generics.RetrieveUpdateAPIView):
    serializer_class = UserPreferenceSerializer
    http_method_names = ["get", "patch", "put"]

    def get_object(self):
        return self.request.user.preferences


class PasswordChangeView(APIView):
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            request.user.set_password(serializer.validated_data["new_password"])
            request.user.save(update_fields=["password", "updated_at"])
            services.blacklist_all_tokens(request.user)
        log_activity(request.user, "auth.password_change", request=request)
        return Response({**_tokens_for(request.user), "detail": _("Password changed.")})


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.request_password_reset(serializer.validated_data["email"])
        return Response({"detail": _("If the e-mail exists, a reset link has been sent.")})


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        with transaction.atomic():
            user.set_password(serializer.validated_data["new_password"])
            user.save(update_fields=["password", "updated_at"])
            services.blacklist_all_tokens(user)
        log_activity(user, "auth.password_reset", request=request)
        return Response({"detail": _("Password has been reset.")})


class DeleteAccountView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not request.user.check_password(request.data.get("password", "")):
            return Response({"detail": _("Password is incorrect.")}, status=400)
        user = request.user
        user.is_active = False
        user.save(update_fields=["is_active", "updated_at"])
        services.blacklist_all_tokens(user)
        log_activity(user, "auth.deactivate", request=request)
        return Response(status=204)
