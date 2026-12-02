from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.utils.functional import cached_property


class Role(models.TextChoices):
    SUPER_ADMIN = "SUPER_ADMIN", "Super Admin"
    BRANCH_ADMIN = "BRANCH_ADMIN", "Branch Admin"
    STAFF = "STAFF", "Staff"


class PharmacyUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
                                                                                    
        extra_fields.setdefault("role", Role.SUPER_ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):                                                                                                                                                                                                 
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STAFF, db_index=True)
    branches = models.ManyToManyField("branches.Branch", related_name="users", blank=True)

    objects = PharmacyUserManager()

    class Meta:
        ordering = ["username"]
        constraints = [
                                                                           
            models.CheckConstraint(condition=models.Q(role__in=Role.values), name="user_role_valid"),
        ]

    @property
    def is_super_admin(self) -> bool:
        return self.role == Role.SUPER_ADMIN

    @property
    def is_branch_admin(self) -> bool:
        return self.role == Role.BRANCH_ADMIN

    @cached_property
    def branch_ids(self) -> set[int]:
                                                                                      
        return set(self.branches.values_list("id", flat=True))

    def has_branch_access(self, branch) -> bool:
        if self.is_super_admin:
            return True
        branch_id = getattr(branch, "pk", branch)
        return branch_id in self.branch_ids

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"
