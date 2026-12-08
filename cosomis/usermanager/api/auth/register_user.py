from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from usermanager.api.auth.login import CheckUserSerializer
from usermanager.access import can_use_admin_tools
from usermanager.bulk_registration import register_users_from_excel


class RegisterUsersByUploadingExcelAPIView(APIView):
    throttle_classes = ()
    permission_classes = ()
    serializer_class = CheckUserSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data

        # Groupe « Outils d'administration » ET e-mail autorisé ; superutilisateurs refusés (usermanager/access.py)
        if not can_use_admin_tools(user):
            return Response(
                {"error": "You are not authorized to register users via this API."},
                status=status.HTTP_403_FORBIDDEN
            )

        # récupérer le fichier envoyé
        file = request.FILES.get('file')
        organization_type = request.POST.get('organization_type')

        if not file:
            return Response(
                {"error": "Aucun fichier envoyé"},
                status=status.HTTP_400_BAD_REQUEST
            )

        result, error = register_users_from_excel(file, organization_type)
        if error:
            return Response({"error": error, **result}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        return Response(result, status=status.HTTP_201_CREATED)
