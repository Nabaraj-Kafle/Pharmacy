                                                                           
from rest_framework.exceptions import PermissionDenied

class BranchScopedQuerysetMixin:
                                                                                  
    branch_field = "branch"

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_super_admin:
            return qs
        return qs.filter(**{f"{self.branch_field}__in": user.branch_ids})

def ensure_branch_access(user, branch):
                                                                                     
    if not user.has_branch_access(branch):
        raise PermissionDenied("You do not have access to this branch.")
