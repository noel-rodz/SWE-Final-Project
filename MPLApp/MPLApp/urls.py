from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView

from accounts import views as account_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path("accounts/", include("django.contrib.auth.urls")),
    path("accounts/", include("accounts.urls")),
    # Short link to your own profile (same page as /accounts/profile/).
    path("profile/", RedirectView.as_view(pattern_name="profile"), name="profile_short"),
    path("u/<str:username>/", account_views.profile, name="user_profile"),
    path("", include("MPLsite.urls")),
]

# Serve uploaded files while developing (DEBUG=True).
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
