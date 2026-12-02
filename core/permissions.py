   
                          

                                                                      
                              

                               
                                             
                               
                                                           
                                                                              

                                                                                 
                                                            
                                         
   
from rest_framework.permissions import SAFE_METHODS, BasePermission

from accounts.models import Role

ALL_ROLES = frozenset(Role.values)
ADMIN_ROLES = frozenset({Role.SUPER_ADMIN, Role.BRANCH_ADMIN})


class RolePermission(BasePermission):
    message = "Your role is not allowed to perform this action."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated and user.is_active):
            return False
                                                                                                                                
        if not hasattr(view, request.method.lower()):
            return True

        action_roles = getattr(view, "action_roles", {}) or {}
        action = getattr(view, "action", None)
        if action in action_roles:
            allowed = action_roles[action]
        elif request.method in SAFE_METHODS:
            allowed = getattr(view, "read_roles", ALL_ROLES)
        else:
            allowed = getattr(view, "write_roles", frozenset())
        return user.role in allowed
