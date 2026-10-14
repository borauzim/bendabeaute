from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView
from .models import Coiffure


class PhotoCoiffureView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, pk):
        coiffure = get_object_or_404(Coiffure, pk=pk, actif=True)
        if not coiffure.photo:
            raise Http404
        try:
            response = FileResponse(coiffure.photo.open('rb'))
        except FileNotFoundError:
            raise Http404
        response['Content-Disposition'] = 'inline'
        return response
