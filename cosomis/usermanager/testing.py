"""Test helpers shared across apps."""

# Fields RequireCompleteProfileMiddleware requires before a signed-in user may
# browse the portal; spread into test users that are not about the profile.
COMPLETE_PROFILE = {"first_name": "Test", "last_name": "User", "phone": "+228 90 00 00 00"}
