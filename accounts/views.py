from drf_spectacular.utils import extend_schema
from rest_framework import generics, viewsets
from rest_framework.exceptions import PermissionDenied

from core.permissions import ADMIN_ROLES, RolePermission

from .models import Role, User
from .serializers import MeSerializer, UserSerializer

class MeView(generics.RetrieveAPIView):
                                                                         
    serializer_class = MeSerializer

    def get_object(self):
        return self.request.user

@extend_schema(description="Super Admin manages all users. Branch Admin manages Staff in their own branches.")
class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()                                                            
    serializer_class = UserSerializer
    permission_classes = [RolePermission]
    read_roles = ADMIN_ROLES
    write_roles = ADMIN_ROLES

    def get_queryset(self):
        user = self.request.user
        qs = User.objects.prefetch_related("branches")
        if user.is_super_admin:
            return qs
                                                                      
        return qs.filter(branches__in=user.branch_ids).distinct()

    def _ensure_can_manage(self, target):
        actor = self.request.user
        if actor.is_super_admin:
            return
        if target.pk == actor.pk:
            raise PermissionDenied("Use your own profile endpoints; you cannot modify your own role or branches.")
        if target.role != Role.STAFF:
            raise PermissionDenied("Branch Admins can only manage Staff users.")

    def update(self, request, *args, **kwargs):
                                                                  
        self._ensure_can_manage(self.get_object())
        return super().update(request, *args, **kwargs)

    def perform_destroy(self, instance):                                                             
           
        self._ensure_can_manage(instance)
        if instance.pk == self.request.user.pk:
            raise PermissionDenied("You cannot deactivate yourself.")
        instance.is_active = False
        instance.save(update_fields=["is_active"])
