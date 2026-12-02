from rest_framework import viewsets

from accounts.models import Role
from core.permissions import ALL_ROLES, RolePermission

from .models import Branch
from .serializers import BranchSerializer


class BranchViewSet(viewsets.ModelViewSet):
    queryset = Branch.objects.all()                                                            
    serializer_class = BranchSerializer
    permission_classes = [RolePermission]
    read_roles = ALL_ROLES
    write_roles = {Role.SUPER_ADMIN}

    def get_queryset(self):
        user = self.request.user
        qs = Branch.objects.all()
        if user.is_super_admin:
            return qs
        return qs.filter(id__in=user.branch_ids)
