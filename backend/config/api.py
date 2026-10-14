from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

def success(data=None, message='', status=200):
    return Response({'succes': True, 'message': message, 'donnees': data}, status=status)

def failure(message, status=400, code='validation'):
    return Response({'succes': False, 'message': message, 'erreur': {'code': code}}, status=status)

def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is not None:
        response.data = {'succes': False, 'message': 'La demande ne peut pas être traitée.',
                         'erreur': {'code': getattr(exc, 'default_code', 'validation'),
                                    'details': response.data}}
    return response
